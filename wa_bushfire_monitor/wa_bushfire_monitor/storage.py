"""Persistent attempts, immutable snapshots, and content-addressed original bodies."""

import csv
import gzip
import hashlib
import json
from pathlib import Path
import sqlite3

from .config import FEEDS


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=30)
        self.db.row_factory = sqlite3.Row
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, 1):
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
            PRAGMA user_version=1;
        """)
        with self.db:
            for source in FEEDS:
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
            self.db.execute(
                "DELETE FROM bodies WHERE sha256 NOT IN (SELECT sha256 FROM snapshots) AND sha256 NOT IN (SELECT sha256 FROM attempts WHERE sha256 IS NOT NULL)"
            )

    def backup(self, target):
        """SQLite online backup includes committed WAL pages."""
        target = Path(target)
        if target.resolve() == self.path.resolve() or target.exists():
            raise ValueError("Backup target must be a new file")
        with sqlite3.connect(target) as destination:
            self.db.backup(destination)

    def export(self, target, table="snapshots", since=0):
        if table not in {"snapshots", "attempts"}:
            raise ValueError("Export table must be snapshots or attempts")
        time_column = "fetched_at" if table == "snapshots" else "started_at"
        rows = self.db.execute(f"SELECT * FROM {table} WHERE {time_column}>=? ORDER BY id", (since,))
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
