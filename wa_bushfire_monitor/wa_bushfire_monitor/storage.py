"""Persistent attempts, immutable snapshots, and content-addressed original bodies."""

import csv
from datetime import datetime
import gzip
import hashlib
import json
from pathlib import Path
import sqlite3
from zoneinfo import ZoneInfo

from .config import BOM_FBI_SOURCE, FEEDS


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=30)
        self.db.row_factory = sqlite3.Row
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, 1, 2):
            raise ValueError("Unsupported database version; restore a compatible backup")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS bodies (
                sha256 TEXT PRIMARY KEY, gzip_body BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS snapshots (
                id INTEGER PRIMARY KEY, source TEXT NOT NULL, fetched_at REAL NOT NULL,
                source_time REAL, sha256 TEXT NOT NULL, payload TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS snapshot_source_time ON snapshots(source, fetched_at);
            CREATE TABLE IF NOT EXISTS attempts (
                id INTEGER PRIMARY KEY, source TEXT NOT NULL, started_at REAL NOT NULL,
                finished_at REAL, status TEXT NOT NULL, http_status INTEGER,
                error TEXT, snapshot_id INTEGER REFERENCES snapshots(id), sha256 TEXT);
            CREATE INDEX IF NOT EXISTS attempt_time ON attempts(started_at);
            CREATE TABLE IF NOT EXISTS sources (
                source TEXT PRIMARY KEY, next_due REAL NOT NULL DEFAULT 0,
                failures INTEGER NOT NULL DEFAULT 0, current_id INTEGER REFERENCES snapshots(id),
                last_error TEXT, last_attempt REAL, last_success REAL);
            CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS research_sources (
                source TEXT PRIMARY KEY, next_due REAL NOT NULL DEFAULT 0,
                failures INTEGER NOT NULL DEFAULT 0, last_attempt REAL,
                last_success REAL, last_error TEXT);
            CREATE TABLE IF NOT EXISTS research_attempts (
                id INTEGER PRIMARY KEY, source TEXT NOT NULL, started_at REAL NOT NULL,
                finished_at REAL NOT NULL, status TEXT NOT NULL, http_status INTEGER,
                error TEXT, sha256 TEXT);
            CREATE TABLE IF NOT EXISTS research_payloads (
                id INTEGER PRIMARY KEY, source TEXT NOT NULL, fetched_at REAL NOT NULL,
                source_time REAL, sha256 TEXT NOT NULL, payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS fire_weather_forecasts (
                id INTEGER PRIMARY KEY, revision_hash TEXT NOT NULL UNIQUE,
                source TEXT NOT NULL, scope TEXT NOT NULL, area TEXT NOT NULL,
                target_date TEXT NOT NULL, issued_at REAL, retrieved_at REAL NOT NULL,
                lead_hours REAL, fbi REAL, rating TEXT, details TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS fire_weather_area_date
                ON fire_weather_forecasts(scope, area, target_date, issued_at);
            CREATE TABLE IF NOT EXISTS weather_observations (
                id INTEGER PRIMARY KEY, station_id TEXT NOT NULL, station_name TEXT NOT NULL,
                observed_at REAL NOT NULL, local_time TEXT NOT NULL, retrieved_at REAL NOT NULL,
                air_temp REAL, apparent_temp REAL, dew_point REAL, relative_humidity REAL,
                wind_direction TEXT, wind_speed_kmh REAL, wind_gust_kmh REAL,
                rain_since_9am_mm REAL, pressure_hpa REAL, details TEXT NOT NULL,
                UNIQUE(station_id, observed_at));
            CREATE INDEX IF NOT EXISTS weather_station_time
                ON weather_observations(station_id, observed_at);
            CREATE TABLE IF NOT EXISTS incidents (
                source TEXT NOT NULL, incident_id TEXT NOT NULL, first_observed REAL NOT NULL,
                last_observed REAL NOT NULL, PRIMARY KEY(source, incident_id));
            CREATE TABLE IF NOT EXISTS incident_revisions (
                id INTEGER PRIMARY KEY, revision_hash TEXT NOT NULL UNIQUE,
                source TEXT NOT NULL, incident_id TEXT NOT NULL, observed_at REAL NOT NULL,
                issued_at REAL, kind TEXT, title TEXT, latitude REAL, longitude REAL,
                details TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS warning_revisions (
                id INTEGER PRIMARY KEY, revision_hash TEXT NOT NULL UNIQUE,
                source TEXT NOT NULL, warning_id TEXT NOT NULL, observed_at REAL NOT NULL,
                issued_at REAL, expires_at REAL, level TEXT, title TEXT, geometry TEXT,
                details TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS fire_bans (
                id INTEGER PRIMARY KEY, revision_hash TEXT NOT NULL UNIQUE,
                source TEXT NOT NULL, local_government TEXT NOT NULL, target_date TEXT NOT NULL,
                period TEXT, issued_at REAL, observed_at REAL NOT NULL, details TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS location_forecasts (
                id INTEGER PRIMARY KEY, revision_hash TEXT NOT NULL UNIQUE,
                source TEXT NOT NULL, location TEXT NOT NULL, target_time REAL NOT NULL,
                issued_at REAL, retrieved_at REAL NOT NULL, details TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS movement_bans (
                id INTEGER PRIMARY KEY, revision_hash TEXT NOT NULL UNIQUE,
                source TEXT NOT NULL, local_government TEXT NOT NULL,
                starts_at REAL, ends_at REAL, observed_at REAL NOT NULL, details TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS road_incidents (
                id INTEGER PRIMARY KEY, revision_hash TEXT NOT NULL UNIQUE,
                source TEXT NOT NULL, external_id TEXT NOT NULL, observed_at REAL NOT NULL,
                starts_at REAL, ends_at REAL, latitude REAL, longitude REAL, details TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS research_snapshots (
                id INTEGER PRIMARY KEY, local_date TEXT NOT NULL, scheduled_time TEXT NOT NULL,
                scheduled_at REAL NOT NULL, captured_at REAL NOT NULL, recovered INTEGER NOT NULL,
                payload TEXT NOT NULL, UNIQUE(local_date, scheduled_time));
            CREATE TABLE IF NOT EXISTS daily_summaries (
                station_id TEXT NOT NULL, local_date TEXT NOT NULL, observations INTEGER NOT NULL,
                min_temp REAL, max_temp REAL, min_humidity REAL, max_gust_kmh REAL,
                rainfall_mm REAL, consecutive_dry_days INTEGER, days_since_significant_rain INTEGER,
                completeness TEXT NOT NULL, PRIMARY KEY(station_id, local_date));
            CREATE TABLE IF NOT EXISTS monitored_locations (
                location_id TEXT PRIMARY KEY, name TEXT NOT NULL, latitude REAL, longitude REAL,
                fire_district TEXT, local_government TEXT, enabled INTEGER NOT NULL DEFAULT 1);
            CREATE TABLE IF NOT EXISTS scheduled_events (
                id INTEGER PRIMARY KEY, external_id TEXT, source TEXT NOT NULL DEFAULT 'manual',
                title TEXT NOT NULL, starts_at REAL NOT NULL, ends_at REAL,
                location_id TEXT REFERENCES monitored_locations(location_id), details TEXT NOT NULL,
                UNIQUE(source, external_id));
            DROP VIEW IF EXISTS collection_runs;
            CREATE VIEW collection_runs AS
                SELECT id,source,started_at,finished_at,status,http_status,error,snapshot_id,sha256 FROM attempts
                UNION ALL
                SELECT id+1000000000,source,started_at,finished_at,status,http_status,error,NULL,sha256 FROM research_attempts;
            DROP VIEW IF EXISTS source_payloads;
            CREATE VIEW source_payloads AS
                SELECT snapshots.id,snapshots.source,snapshots.fetched_at,snapshots.source_time,
                       snapshots.sha256,snapshots.payload,bodies.gzip_body
                FROM snapshots LEFT JOIN bodies USING(sha256)
                UNION ALL
                SELECT research_payloads.id+1000000000,research_payloads.source,
                       research_payloads.fetched_at,research_payloads.source_time,
                       research_payloads.sha256,research_payloads.payload,bodies.gzip_body
                FROM research_payloads LEFT JOIN bodies USING(sha256);
            PRAGMA user_version=2;
        """)
        with self.db:
            for source in (*FEEDS, BOM_FBI_SOURCE):
                self.db.execute("INSERT OR IGNORE INTO sources(source) VALUES(?)", (source,))

    def close(self):
        self.db.close()

    def state(self, source):
        return dict(self.db.execute("SELECT * FROM sources WHERE source=?", (source,)).fetchone())

    def snapshot(self, source):
        row = self.db.execute(
            "SELECT snapshots.* FROM sources JOIN snapshots ON current_id=id WHERE sources.source=?", (source,)
        ).fetchone()
        if not row:
            return None
        result = dict(row)
        result["payload"] = json.loads(result["payload"])
        return result

    def startup(self, now):
        # On every process restart delay all requests by at least five minutes.
        # Keeps requests safe even if the previous process died during HTTP I/O.
        with self.db:
            self.db.execute("UPDATE sources SET next_due=MAX(next_due, ?)", (now + 300,))
            self.db.execute(
                "UPDATE sources SET last_error='interrupted' WHERE source IN (SELECT source FROM attempts WHERE status='running')"
            )
            self.db.execute(
                "UPDATE attempts SET status='interrupted', finished_at=?, error='interrupted' WHERE status='running'",
                (now,),
            )

    def reserve(self, source, now):
        """Commit the rate-limit reservation before making any network request."""
        with self.db:
            changed = self.db.execute(
                "UPDATE sources SET next_due=?,last_attempt=? WHERE source=? AND next_due<=?",
                (now + 360, now, source, now),
            ).rowcount
            if not changed:
                return None
            return self.db.execute(
                "INSERT INTO attempts(source,started_at,status) VALUES(?,?,'running')", (source, now)
            ).lastrowid

    def finish(self, attempt, source, now, delay, *, payload=None, body=None, status=None, error=None, retain_raw=True):
        digest = hashlib.sha256(body).hexdigest() if body is not None else None
        with self.db:
            if body is not None and retain_raw:
                self.db.execute("INSERT OR IGNORE INTO bodies VALUES(?,?)", (digest, gzip.compress(body, mtime=0)))
            snapshot_id = None
            if payload is not None:
                snapshot_id = self.db.execute(
                    "INSERT INTO snapshots(source,fetched_at,source_time,sha256,payload) VALUES(?,?,?,?,?)",
                    (source, now, payload["source_time"], digest, json.dumps(payload, allow_nan=False)),
                ).lastrowid
                self.db.execute(
                    "UPDATE sources SET current_id=?,failures=0,last_error=NULL,last_success=? WHERE source=?",
                    (snapshot_id, now, source),
                )
            else:
                self.db.execute("UPDATE sources SET failures=failures+1,last_error=? WHERE source=?", (error, source))
            self.db.execute("UPDATE sources SET next_due=? WHERE source=?", (now + max(300, delay), source))
            self.db.execute(
                "UPDATE attempts SET finished_at=?,status=?,http_status=?,error=?,snapshot_id=?,sha256=? WHERE id=?",
                (now, "ok" if payload is not None else "error", status, error, snapshot_id, digest, attempt),
            )
        return snapshot_id

    def reserve_research(self, source, now, interval):
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO research_sources(source) VALUES(?)", (source,))
            changed = self.db.execute(
                "UPDATE research_sources SET next_due=?,last_attempt=? WHERE source=? AND next_due<=?",
                (now + interval, now, source, now),
            ).rowcount
        return bool(changed)

    def finish_research(self, source, now, interval, error=None, http_status=None, sha256=None):
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO research_sources(source) VALUES(?)", (source,))
            started = self.db.execute("SELECT last_attempt FROM research_sources WHERE source=?", (source,)).fetchone()[0]
            self.db.execute(
                "INSERT INTO research_attempts(source,started_at,finished_at,status,http_status,error,sha256) VALUES(?,?,?,?,?,?,?)",
                (source, started or now, now, "error" if error else "ok", http_status, error, sha256),
            )
            if error:
                self.db.execute(
                    "UPDATE research_sources SET failures=failures+1,last_error=?,next_due=? WHERE source=?",
                    (error, now + interval, source),
                )
            else:
                self.db.execute(
                    "UPDATE research_sources SET failures=0,last_error=NULL,last_success=?,next_due=? WHERE source=?",
                    (now, now + interval, source),
                )

    def store_research_payload(self, source, now, body, payload, retain_raw=True):
        digest = hashlib.sha256(body).hexdigest()
        with self.db:
            if retain_raw:
                self.db.execute("INSERT OR IGNORE INTO bodies VALUES(?,?)", (digest, gzip.compress(body, mtime=0)))
            self.db.execute(
                "INSERT INTO research_payloads(source,fetched_at,source_time,sha256,payload) VALUES(?,?,?,?,?)",
                (source, now, payload.get("source_time"), digest, json.dumps(payload, allow_nan=False)),
            )
        return digest

    def metadata(self, key, value=None):
        if value is not None:
            with self.db:
                self.db.execute(
                    "INSERT INTO metadata VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (key, json.dumps(value)),
                )
        row = self.db.execute("SELECT value FROM metadata WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def prune(self, cutoff):
        with self.db:
            self.db.execute("DELETE FROM attempts WHERE started_at<? AND status!='running'", (cutoff,))
            self.db.execute(
                "DELETE FROM snapshots WHERE fetched_at<? AND id NOT IN (SELECT current_id FROM sources WHERE current_id IS NOT NULL) AND id NOT IN (SELECT snapshot_id FROM attempts WHERE snapshot_id IS NOT NULL)",
                (cutoff,),
            )
            self.db.execute("DELETE FROM research_attempts WHERE started_at<?", (cutoff,))
            self.db.execute("DELETE FROM research_payloads WHERE fetched_at<?", (cutoff,))
            self.db.execute(
                "DELETE FROM bodies WHERE sha256 NOT IN (SELECT sha256 FROM snapshots) AND sha256 NOT IN (SELECT sha256 FROM attempts WHERE sha256 IS NOT NULL) AND sha256 NOT IN (SELECT sha256 FROM research_payloads)"
            )
            for table, column in (
                ("fire_weather_forecasts", "retrieved_at"),
                ("weather_observations", "retrieved_at"),
                ("incident_revisions", "observed_at"),
                ("warning_revisions", "observed_at"),
                ("fire_bans", "observed_at"),
                ("location_forecasts", "retrieved_at"),
                ("movement_bans", "observed_at"),
                ("road_incidents", "observed_at"),
                ("research_snapshots", "captured_at"),
            ):
                self.db.execute(f"DELETE FROM {table} WHERE {column}<?", (cutoff,))
            cutoff_date = datetime.fromtimestamp(cutoff, ZoneInfo("Australia/Perth")).date().isoformat()
            self.db.execute("DELETE FROM daily_summaries WHERE local_date<?", (cutoff_date,))
            self.db.execute(
                "DELETE FROM incidents WHERE NOT EXISTS (SELECT 1 FROM incident_revisions WHERE incident_revisions.source=incidents.source AND incident_revisions.incident_id=incidents.incident_id)"
            )

    def backup(self, target):
        """SQLite online backup includes committed WAL pages."""
        target = Path(target)
        if target.resolve() == self.path.resolve() or target.exists():
            raise ValueError("Backup target must be a new file")
        with sqlite3.connect(target) as destination:
            self.db.backup(destination)

    def export(self, target, table="snapshots", since=0):
        allowed = {
            "snapshots": "fetched_at", "attempts": "started_at",
            "fire_weather_forecasts": "retrieved_at", "weather_observations": "retrieved_at",
            "incident_revisions": "observed_at", "warning_revisions": "observed_at",
            "fire_bans": "observed_at", "research_snapshots": "captured_at",
        }
        if table not in allowed:
            raise ValueError("Unsupported export table")
        rows = self.db.execute(f"SELECT * FROM {table} WHERE {allowed[table]}>=? ORDER BY rowid", (since,))
        # CSV contains normalized JSON and hashes; raw originals stay in the DB.
        with Path(target).open("x", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow([column[0] for column in rows.description])
            for row in rows:
                writer.writerow([_csv_safe(value) for value in row])


def _csv_safe(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value
