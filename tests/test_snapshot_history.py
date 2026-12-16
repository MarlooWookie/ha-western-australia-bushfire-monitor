import sqlite3

from wa_bushfire_monitor.web import snapshot_history


def test_history_filters_source_and_returns_latest_twenty(tmp_path):
    path = tmp_path / "monitor.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE snapshots(id, source, fetched_at, source_time, payload)")
        db.executemany(
            "INSERT INTO snapshots VALUES (?, ?, ?, ?, ?)",
            [(i, "warnings", i, None, '{"records": []}') for i in range(25)]
            + [(50, "incidents", 50, None, "{}")],
        )
    snapshots = snapshot_history(path, "warnings")
    assert [snapshot["id"] for snapshot in snapshots] == list(range(24, 4, -1))
    assert snapshots[0]["payload"] == {"records": []}
    assert snapshot_history(path, "capau") == []
