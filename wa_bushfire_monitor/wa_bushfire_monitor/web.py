"""Small ingress-only setup interface. No public listener mapping or external assets."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from contextlib import closing
import csv
from datetime import datetime, timezone
from io import StringIO
import json
from pathlib import Path
import secrets
import sqlite3
from urllib.parse import parse_qs, urlsplit

from .settings import home_location, site_values
from .config import FEEDS

ASSETS = Path(__file__).with_name("static")


def snapshot_history(database, source, ids=()):
    filter_ids = " AND id IN (" + ",".join("?" for _ in ids) + ")" if ids else ""
    with closing(sqlite3.connect(f"{Path(database).resolve().as_uri()}?mode=ro", uri=True)) as db:
        rows = db.execute(
            "SELECT id, fetched_at, source_time, payload FROM snapshots "
            "WHERE source=?" + filter_ids + " ORDER BY fetched_at DESC, id DESC LIMIT 20",
            (source, *ids),
        )
        return [
            {"id": row_id, "fetched_at": fetched, "source_time": issued, "payload": json.loads(payload)}
            for row_id, fetched, issued, payload in rows
        ]


def area_catalog(database, config):
    catalog = json.loads(Path(__file__).with_name("areas.json").read_text())
    districts, governments = set(catalog["fire_districts"]), set(catalog["local_governments"])
    # Cached data only: opening setup never triggers an Emergency WA request.
    try:
        with sqlite3.connect(f"{Path(database).resolve().as_uri()}?mode=ro", uri=True) as db:
            rows = db.execute(
                "SELECT snapshots.source,payload FROM sources JOIN snapshots ON current_id=id WHERE sources.source IN ('fire_danger_ratings','total_fire_bans')"
            )
            for source, payload in rows:
                records = json.loads(payload)["records"]
                if source == "fire_danger_ratings":
                    districts.update(r["district"] for r in records)
                else:
                    governments.update(r["local_government"] for r in records)
    except (sqlite3.Error, ValueError, KeyError):
        pass
    districts.update(config.districts)
    governments.update(config.governments)
    return {
        "fire_districts": sorted(districts),
        "local_governments": sorted(governments),
        "checked": catalog["checked"],
    }


def make_server(
    settings,
    database,
    *,
    address=("0.0.0.0", 8099),
    allowed_peers=frozenset({"172.30.32.2"}),
    require_identity=True,
    location_reader=home_location,
    connection_status=None,
    card_status=None,
    research_status=None,
):
    csrf = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # Do not log ingress session paths, location, tokens or request bodies.

        def setup(self):
            super().setup()
            self.connection.settimeout(15)

        def send_body(self, status, body, content_type="application/json", filename=None):
            self.send_response(status)
            self.send_header("Content-Type", content_type + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'self'",
            )
            self.end_headers()
            self.wfile.write(body)

        def send_json(self, status, data):
            self.send_body(status, json.dumps(data, allow_nan=False).encode())

        def permitted(self, api=False):
            if self.client_address[0] not in allowed_peers:
                self.send_json(403, {"error": "Open setup through Home Assistant's Open Web UI button"})
                return False
            if api and require_identity and not self.headers.get("X-Remote-User-Id"):
                self.send_json(
                    403, {"error": "No Home Assistant user was identified. Reopen the add-on from Home Assistant."}
                )
                return False
            return True

        def do_GET(self):
            path = urlsplit(self.path).path
            if not self.permitted(api=path.startswith("/api/")):
                return
            if path == "/api/settings":
                self.send_json(200, site_values(settings.current()) | {"csrf": csrf})
            elif path == "/api/advanced":
                self.send_json(200, settings.advanced_values() | {"csrf": csrf})
            elif path == "/api/areas":
                self.send_json(200, area_catalog(database, settings.current()))
            elif path in {"/api/history", "/api/history.csv", "/api/history.json"}:
                query = parse_qs(urlsplit(self.path).query)
                source = query.get("source", [""])[0]
                if source not in FEEDS:
                    self.send_json(400, {"error": "Choose a supported feed"})
                    return
                try:
                    if path == "/api/history":
                        self.send_json(200, {"source": source, "snapshots": snapshot_history(database, source)})
                        return
                    ids = query.get("id", [])
                    if not 1 <= len(ids) <= 20 or any(
                        not value.isascii() or not value.isdecimal() or len(value) > 18 for value in ids
                    ) or len(set(ids)) != len(ids):
                        self.send_json(400, {"error": "Load snapshots before downloading"})
                        return
                    snapshots = snapshot_history(database, source, tuple(map(int, ids)))
                    if len(snapshots) != len(ids):
                        self.send_json(404, {"error": "Some snapshots are no longer available. Reload history."})
                        return
                    if path.endswith(".json"):
                        body = json.dumps({"source": source, "snapshots": snapshots}, allow_nan=False, indent=2)
                        self.send_body(200, body.encode(), filename=f"bushfire-{source}-snapshots.json")
                    else:
                        output = StringIO(newline="")
                        writer = csv.writer(output)
                        writer.writerow(("snapshot_id", "retrieved_at_utc", "record_count"))
                        for snapshot in snapshots:
                            timestamp = datetime.fromtimestamp(snapshot["fetched_at"], timezone.utc)
                            records = snapshot["payload"].get("records")
                            writer.writerow((snapshot["id"], timestamp.isoformat(), len(records) if isinstance(records, list) else ""))
                        self.send_body(200, output.getvalue().encode(), "text/csv", f"bushfire-{source}-snapshots.csv")
                except (sqlite3.Error, ValueError):
                    self.send_json(503, {"error": "Snapshot history is unavailable"})
            elif path == "/api/cards":
                self.send_json(
                    200,
                    card_status()
                    if card_status
                    else {"state": "unknown", "message": "Card installation status is not available."},
                )
            elif path == "/api/connection":
                self.send_json(
                    200,
                    connection_status()
                    if connection_status
                    else {"state": "unknown", "mode": "unknown", "message": "Connection status is not available."},
                )
            elif path == "/api/research":
                self.send_json(
                    200,
                    research_status()
                    if research_status
                    else {"enabled": False, "status": "unavailable"},
                )
            elif path == "/api/home-location":
                try:
                    self.send_json(200, location_reader())
                except Exception:
                    self.send_json(
                        503,
                        {
                            "error": "Cannot read Home Assistant's location. Check that Home Assistant is running, or paste coordinates below."
                        },
                    )
            elif path in {"/", "/app.js", "/history.js", "/advanced.js", "/style.css"}:
                filename, content_type = {
                    "/": ("index.html", "text/html"),
                    "/app.js": ("app.js", "text/javascript"),
                    "/history.js": ("history.js", "text/javascript"),
                    "/advanced.js": ("advanced.js", "text/javascript"),
                    "/style.css": ("style.css", "text/css"),
                }[path]
                self.send_body(200, (ASSETS / filename).read_bytes(), content_type)
            else:
                self.send_json(404, {"error": "Not found"})

        def do_POST(self):
            if not self.permitted(api=True):
                return
            path = urlsplit(self.path).path
            if path not in {"/api/settings", "/api/advanced"}:
                self.send_json(404, {"error": "Not found"})
                return
            if not secrets.compare_digest(self.headers.get("X-CSRF-Token", ""), csrf):
                self.send_json(403, {"error": "Reopen setup before saving"})
                return
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                self.send_json(415, {"error": "Expected JSON"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 16384:
                    self.send_json(413, {"error": "Settings request is too large or empty"})
                    return
                data = json.loads(self.rfile.read(length))
                if path == "/api/advanced":
                    settings.save_advanced(data)
                    self.send_json(200, {"saved": True})
                    return
                result = settings.save(data)
            except (ValueError, TypeError, KeyError, UnicodeError):
                if path == "/api/advanced":
                    self.send_json(400, {"error": "Check the advanced settings. The stale threshold must be at least twice the feed check interval."})
                    return
                self.send_json(
                    400,
                    {
                        "error": "Check coordinates and area selections. Use both coordinates or leave both empty; choose at most 30 of each area type."
                    },
                )
                return
            except OSError:
                self.send_json(500, {"error": "Could not save settings. Check available storage."})
                return
            self.send_json(200, result)

    return ThreadingHTTPServer(address, Handler)
