from email.utils import formatdate
import gzip
import json
import sqlite3

import pytest

from wa_bushfire_monitor.collector import Collector, Response, retry_delay, NoRedirect
from wa_bushfire_monitor.metrics import derive
from wa_bushfire_monitor.storage import Store, _csv_safe
from conftest import NOW, fixture, ingest


def test_rate_limit_and_restart(config, store):
    wall, mono, calls = [NOW], [1], []

    def transport(url):
        calls.append(url)
        return Response(200, {}, fixture("empty.xml"))

    collector = Collector(config, store, transport, lambda: wall[0], lambda: mono[0])
    assert collector.poll("incidents")
    assert not collector.poll("incidents")
    wall[0] += 100000  # Wall-clock jump must not bypass the monotonic guard.
    assert not collector.poll("incidents")
    assert len(calls) == 1
    store.startup(wall[0])
    restarted = Collector(config, store, transport, lambda: wall[0])
    assert not restarted.poll("incidents")


def test_reservation_survives_crash(store):
    attempt = store.reserve("warnings", NOW)
    assert attempt
    second = Store(store.path)
    try:
        assert second.reserve("warnings", NOW + 299) is None
        second.startup(NOW + 301)
        assert second.reserve("warnings", NOW + 400) is None
        assert second.state("warnings")["last_error"] == "interrupted"
        assert second.db.execute("SELECT status FROM attempts WHERE id=?", (attempt,)).fetchone()[0] == "interrupted"
    finally:
        second.close()


@pytest.mark.parametrize(
    "status,header,delay", [(429, "3600", 3600), (503, "10", 600), (503, formatdate(NOW + 7200, usegmt=True), 7200)]
)
def test_backoff_retry_after(config, store, status, header, delay):
    collector = Collector(config, store, lambda _: Response(status, {"retry-after": header}, b""), lambda: NOW)
    assert collector.poll("incidents")
    assert store.state("incidents")["next_due"] == NOW + delay
    assert store.state("incidents")["last_error"] == f"http_{status}"


def test_failure_never_replaces_good_snapshot_with_zero(config, store):
    ingest(store, "incidents", "incidents.xml")
    collector = Collector(config, store, lambda _: Response(200, {}, b"<html>Error</html>"), lambda: NOW + 600)
    collector.poll("incidents")
    assert len(store.snapshot("incidents")["payload"]["records"]) == 3
    assert derive(config, store, NOW + 600)["values"]["incidents_within_5km"] is None
    assert store.state("incidents")["last_error"] == "parse_error"


def test_transport_error_does_not_persist_secret(config, store):
    def transport(_):
        raise ConnectionError("secret: DO-NOT-STORE")

    Collector(config, store, transport, lambda: NOW).poll("warnings")
    assert store.state("warnings")["last_error"] == "transport_error"
    assert "DO-NOT-STORE" not in "\n".join(store.db.iterdump())


def test_future_source_timestamp_rejected(config, store):
    body = fixture("empty.xml").replace(b"12:00:00", b"15:00:00")
    Collector(config, store, lambda _: Response(200, {}, body), lambda: NOW).poll("incidents")
    assert store.snapshot("incidents") is None
    assert store.state("incidents")["last_error"] == "future_source_timestamp"


def test_unchanged_response_has_two_snapshots_one_body(store):
    ingest(store, "incidents", "empty.xml")
    ingest(store, "incidents", "empty.xml", NOW + 600)
    assert store.db.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0] == 2
    assert store.db.execute("SELECT COUNT(*) FROM bodies").fetchone()[0] == 1
    assert gzip.decompress(store.db.execute("SELECT gzip_body FROM bodies").fetchone()[0]) == fixture("empty.xml")


def test_backup_and_export_wal(store, tmp_path):
    ingest(store, "incidents", "empty.xml")
    backup = tmp_path / "backup.sqlite3"
    store.backup(backup)
    with sqlite3.connect(backup) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0] == 1
    for table in ("snapshots", "attempts"):
        path = tmp_path / (table + ".csv")
        store.export(path, table)
        assert "incidents" in path.read_text()
        with pytest.raises(FileExistsError):
            store.export(path, table)


def test_prune_keeps_current_snapshot(store):
    ingest(store, "incidents", "empty.xml")
    ingest(store, "incidents", "incidents.xml", NOW + 600)
    store.prune(NOW + 10000)
    assert store.db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0] == 0
    assert store.db.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0] == 1
    assert store.db.execute("SELECT COUNT(*) FROM bodies").fetchone()[0] == 1
    assert len(store.snapshot("incidents")["payload"]["records"]) == 3


def test_raw_can_be_disabled(config, store):
    from dataclasses import replace

    Collector(
        replace(config, retain_raw=False), store, lambda _: Response(200, {}, fixture("empty.xml")), lambda: NOW
    ).poll("incidents")
    assert store.db.execute("SELECT COUNT(*) FROM bodies").fetchone()[0] == 0
    assert store.snapshot("incidents")["sha256"]


def test_reopen_and_database_version(store, tmp_path):
    ingest(store, "incidents", "empty.xml")
    reopened = Store(store.path)
    assert reopened.snapshot("incidents")["payload"]["records"] == []
    reopened.close()
    target = tmp_path / "future.sqlite3"
    with sqlite3.connect(target) as db:
        db.execute("PRAGMA user_version=99")
    with pytest.raises(ValueError):
        Store(target)


def test_csv_formula_protection():
    assert _csv_safe(' =HYPERLINK("example")').startswith("'")
    assert _csv_safe(-5) == -5
    assert _csv_safe(json.dumps({"payload": "=cmd"})).startswith("{")


def test_retry_date_invalid_and_redirect():
    assert retry_delay("bad", NOW) == 0
    assert retry_delay("-1", NOW) == 0
    assert NoRedirect().redirect_request(None, None, 302, None, None, "https://invalid.example") is None
