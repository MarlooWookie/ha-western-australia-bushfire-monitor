"""Service, offline feed inspection, and local data export commands."""

import argparse
from datetime import datetime, timedelta
import fcntl
import json
import logging
import os
from pathlib import Path
import signal
import sqlite3
import sys
from threading import Event, Thread
import time

from .collector import Collector
from .config import BOM_FBI_SOURCE, FEEDS
from .metrics import PERTH, derive
from .broker import ManagedPublisher
from .card_install import CardInstaller
from .parsers import parse
from .storage import Store
from .research import ResearchEngine, research_status
from .settings import Settings
from .web import make_server

LOG = logging.getLogger(__name__)


def run(args):
    os.umask(0o077)
    Path(args.database).parent.mkdir(parents=True, exist_ok=True)
    settings = Settings(args.options, Path(args.database).with_name("site.json"))
    config = settings.current()
    with Path(args.database + ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("A collector already uses this database") from None
        store = Store(args.database)
        store.startup(time.time())
        publisher = ManagedPublisher(config, store)
        research = ResearchEngine(config, store)
        research.backfill_existing()
        collector = Collector(config, store, research=research)
        stop = Event()
        for signum in (signal.SIGTERM, signal.SIGINT):
            signal.signal(signum, lambda *_: stop.set())
        cards = CardInstaller(config.dashboard_cards)
        web = make_server(
            settings,
            args.database,
            connection_status=publisher.status,
            card_status=cards.status,
            research_status=lambda: research_status(config, store, time.time()),
        )
        web_thread = Thread(target=web.serve_forever, daemon=True)
        web_thread.start()
        card_thread = Thread(target=cards.run, args=(stop,), daemon=True)
        card_thread.start()
        publisher.start()
        last_publish, last_maintenance = 0, 0
        LOG.info("Collector started; initial five-minute feed cooldown is active")
        try:
            while not stop.is_set():
                updated = settings.current()
                if updated != config:
                    config = updated
                    collector.config = config
                    publisher.config = config
                    research.config = config
                    research.backfill_existing()
                    publisher.resync.set()
                changed = False
                publisher.refresh()
                sources = (*FEEDS, BOM_FBI_SOURCE) if config.bom_district_fbi else FEEDS
                for source in sources:
                    if stop.is_set():
                        break
                    changed = collector.poll(source) or changed
                    # Refresh availability between requests even when a provider is slow.
                    if time.monotonic() - last_publish >= 30 or publisher.resync.is_set():
                        publish_status(config, store, publisher, args.database, research)
                        last_publish = time.monotonic()
                if research.poll_bom():
                    changed = True
                if changed:
                    publish_status(config, store, publisher, args.database, research)
                    last_publish = time.monotonic()
                if time.monotonic() - last_maintenance >= 3600:
                    try:
                        maintenance(config, store, args.export_directory, args.database)
                        store.metadata("research_maintenance", {"status": "ok", "last_success": time.time()})
                    except (OSError, sqlite3.Error):
                        store.metadata("research_maintenance", {"status": "failed", "last_error": "database_write"})
                        LOG.warning("Research maintenance failed; collection will continue")
                    last_maintenance = time.monotonic()
                stop.wait(1)
        finally:
            web.shutdown()
            web.server_close()
            web_thread.join(timeout=5)
            card_thread.join(timeout=5)
            publisher.stop()
            store.close()


def publish_status(config, store, publisher, database, research=None):
    state = derive(config, store, time.time())
    if research and research.capture_due(state):
        state = derive(config, store, time.time())
    state["mqtt_connection"] = publisher.status()
    path = Path(database).with_name("status.json")
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(state, indent=2, allow_nan=False))
    temp.replace(path)
    publisher.publish(state)


def maintenance(config, store, export_directory, database=None):
    if config.export_daily:
        today = datetime.now(PERTH).date()
        if store.metadata("last_export_date") != today.isoformat():
            target = Path(export_directory)
            target.mkdir(parents=True, exist_ok=True)
            since = datetime.combine(today - timedelta(days=1), datetime.min.time(), PERTH).timestamp()
            tables = ["snapshots", "attempts"]
            if config.research_enabled:
                tables += [
                    "fire_weather_forecasts", "weather_observations", "incident_revisions",
                    "warning_revisions", "fire_bans", "research_snapshots",
                ]
            for table in tables:
                path = target / f"{today.isoformat()}-{table}.csv"
                if not path.exists():
                    temporary = path.with_suffix(".tmp")
                    temporary.unlink(missing_ok=True)
                    store.export(temporary, table, since)
                    temporary.replace(path)
            store.metadata("last_export_date", today.isoformat())
    if config.research_enabled and config.backup_daily and database:
        today = datetime.now(PERTH).date().isoformat()
        if store.metadata("last_research_backup") != today:
            directory = Path(database).with_name("backups")
            directory.mkdir(parents=True, exist_ok=True)
            target = directory / f"research-{today}.sqlite3"
            if not target.exists():
                store.backup(target)
            store.metadata("last_research_backup", today)
            backup_cutoff = datetime.now(PERTH).date() - timedelta(days=config.retention_days)
            for candidate in directory.glob("research-????-??-??.sqlite3"):
                try:
                    backup_date = datetime.strptime(candidate.stem.removeprefix("research-"), "%Y-%m-%d").date()
                except ValueError:
                    continue
                if backup_date < backup_cutoff:
                    candidate.unlink()
    store.prune(time.time() - config.retention_days * 86400)


def main():
    parser = argparse.ArgumentParser(description="Western Australia Bushfire Monitor")
    commands = parser.add_subparsers(dest="command", required=True)
    service = commands.add_parser("run")
    service.add_argument("--options", default="/data/options.json")
    service.add_argument("--database", default="/data/monitor.sqlite3")
    service.add_argument("--export-directory", default="/share/wa-bushfire-monitor")
    inspect = commands.add_parser("inspect", help="Parse a local feed file without network access")
    inspect.add_argument("source", choices=FEEDS)
    inspect.add_argument("file")
    for name in ("export", "backup"):
        sub = commands.add_parser(name)
        sub.add_argument("--database", default="/data/monitor.sqlite3")
        sub.add_argument("--output", required=True)
        if name == "export":
            sub.add_argument(
                "--table",
                choices=(
                    "snapshots", "attempts", "fire_weather_forecasts", "weather_observations",
                    "incident_revisions", "warning_revisions", "fire_bans", "research_snapshots",
                ),
                default="snapshots",
            )
            sub.add_argument("--since", type=float, default=0, help="UTC Unix timestamp, inclusive")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        if args.command == "run":
            run(args)
        elif args.command == "inspect":
            print(json.dumps(parse(args.source, Path(args.file).read_bytes()), indent=2, allow_nan=False))
        else:
            os.umask(0o077)
            if not Path(args.database).is_file():
                raise ValueError("Database does not exist")
            store = Store(args.database)
            try:
                if args.command == "export":
                    store.export(args.output, args.table, args.since)
                else:
                    store.backup(args.output)
            finally:
                store.close()
    except (ValueError, TypeError, OSError, json.JSONDecodeError) as error:
        # Do not include option contents, paths, credentials or downloaded text.
        LOG.error(
            "Unable to complete %s (%s); check configuration, input and permissions", args.command, type(error).__name__
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
