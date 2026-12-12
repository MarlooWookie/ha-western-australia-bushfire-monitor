"""Optional research collection built on validated public feeds and the primary SQLite store."""

from datetime import datetime, time as local_time, timedelta, timezone
import hashlib
import json
import logging
from zoneinfo import ZoneInfo

from .collector import fetch

LOG = logging.getLogger(__name__)
BOM_PRODUCT = "IDW60801"
PERTH = ZoneInfo("Australia/Perth")


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _hash(source, value):
    return hashlib.sha256((source + "\n" + _json(value)).encode()).hexdigest()


def _number(value):
    if value in (None, "", "-"):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result


def parse_bom_observations(body, station_id):
    """Parse the documented IDW60801 72-hour JSON product and reject mismatched stations."""
    data = json.loads(body)
    observations = data.get("observations")
    if not isinstance(observations, dict) or not isinstance(observations.get("data"), list):
        raise ValueError("Invalid BOM observation envelope")
    headers = observations.get("header")
    if not isinstance(headers, list) or len(headers) != 1 or headers[0].get("ID") != BOM_PRODUCT:
        raise ValueError("Unexpected BOM observation product")
    rows = []
    for item in observations["data"]:
        if str(item.get("wmo")) != station_id:
            raise ValueError("BOM station identifier mismatch")
        try:
            observed = datetime.strptime(item["aifstime_utc"], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
            local = datetime.strptime(item["local_date_time_full"], "%Y%m%d%H%M%S").replace(tzinfo=PERTH)
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError("Invalid BOM observation timestamp") from error
        rows.append(
            {
                "station_id": station_id,
                "station_name": str(item.get("name") or headers[0].get("name") or station_id)[:100],
                "observed_at": observed.timestamp(),
                "local_time": local.isoformat(),
                "air_temp": _number(item.get("air_temp")),
                "apparent_temp": _number(item.get("apparent_t")),
                "dew_point": _number(item.get("dewpt")),
                "relative_humidity": _number(item.get("rel_hum")),
                "wind_direction": str(item.get("wind_dir"))[:8] if item.get("wind_dir") not in (None, "-") else None,
                "wind_speed_kmh": _number(item.get("wind_spd_kmh")),
                "wind_gust_kmh": _number(item.get("gust_kmh")),
                "rain_since_9am_mm": _number(item.get("rain_trace")),
                "pressure_hpa": _number(item.get("press_msl") if item.get("press_msl") is not None else item.get("press")),
                "details": item,
            }
        )
    if not rows:
        raise ValueError("BOM observation product is empty")
    return rows


class ResearchEngine:
    def __init__(self, config, store, transport=fetch, clock=None):
        self.config, self.store, self.transport = config, store, transport
        self.clock = clock or (lambda: datetime.now(timezone.utc).timestamp())

    def backfill_existing(self):
        """Normalize retained accepted snapshots once when research is first enabled."""
        if not self.config.research_enabled or self.store.metadata("research_backfill_schema") == 2:
            return 0
        count = 0
        rows = self.store.db.execute(
            "SELECT source,fetched_at,payload FROM snapshots ORDER BY id"
        ).fetchall()
        for row in rows:
            self.ingest_emergency(row["source"], json.loads(row["payload"]), row["fetched_at"])
            count += 1
        self.store.metadata("research_backfill_schema", 2)
        return count

    def ingest_emergency(self, source, payload, retrieved_at):
        if not self.config.research_enabled:
            return
        records = payload.get("records", [])
        with self.store.db:
            if source == "fire_danger_ratings":
                for record in records:
                    details = dict(record)
                    revision = _hash(source, details)
                    lead = (datetime.fromisoformat(record["date"]).replace(tzinfo=PERTH).timestamp() - record["issued"]) / 3600 if record.get("issued") else None
                    self.store.db.execute(
                        "INSERT OR IGNORE INTO fire_weather_forecasts(revision_hash,source,scope,area,target_date,issued_at,retrieved_at,lead_hours,fbi,rating,details) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                        (revision, source, "district", record["district"], record["date"], record.get("issued"), retrieved_at, lead, None, record.get("rating"), _json(details)),
                    )
            elif source == "incidents":
                for record in records:
                    incident_id = str(record["id"])
                    self.store.db.execute(
                        "INSERT INTO incidents(source,incident_id,first_observed,last_observed) VALUES(?,?,?,?) ON CONFLICT(source,incident_id) DO UPDATE SET last_observed=excluded.last_observed",
                        (source, incident_id, retrieved_at, retrieved_at),
                    )
                    point = record.get("point") or (None, None)
                    self.store.db.execute(
                        "INSERT OR IGNORE INTO incident_revisions(revision_hash,source,incident_id,observed_at,issued_at,kind,title,latitude,longitude,details) VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (_hash(source, record), source, incident_id, retrieved_at, record.get("issued"), record.get("kind"), record.get("title"), point[0], point[1], _json(record)),
                    )
            elif source in {"warnings", "capau"}:
                for record in records:
                    if source == "warnings":
                        warnings = [(record, record.get("level"), record.get("title"), None, record.get("polygons", []))]
                    else:
                        warnings = [(info, info.get("level"), info.get("title"), info.get("expires"), info.get("polygons", [])) for info in record.get("infos", [])]
                    for index, (detail, level, title, expires, polygons) in enumerate(warnings):
                        warning_id = str(record.get("id", "unknown")) + (f":{index}" if source == "capau" else "")
                        material = {"record": record, "detail": detail}
                        self.store.db.execute(
                            "INSERT OR IGNORE INTO warning_revisions(revision_hash,source,warning_id,observed_at,issued_at,expires_at,level,title,geometry,details) VALUES(?,?,?,?,?,?,?,?,?,?)",
                            (_hash(source, material), source, warning_id, retrieved_at, record.get("issued"), expires, level, title, _json(polygons), _json(material)),
                        )
            elif source == "total_fire_bans":
                for record in records:
                    self.store.db.execute(
                        "INSERT OR IGNORE INTO fire_bans(revision_hash,source,local_government,target_date,period,issued_at,observed_at,details) VALUES(?,?,?,?,?,?,?,?)",
                        (_hash(source, record), source, record["local_government"], record["date"], record.get("period"), record.get("issued"), retrieved_at, _json(record)),
                    )

    def poll_bom(self):
        if not self.config.research_enabled:
            return False
        changed = False
        for station_id in self.config.bom_stations:
            now = self.clock()
            source = "bom:" + station_id
            if not self.store.reserve_research(source, now, self.config.bom_poll_seconds):
                continue
            error, response, digest = None, None, None
            try:
                url = f"https://www.bom.gov.au/fwo/{BOM_PRODUCT}/{BOM_PRODUCT}.{station_id}.json"
                response = self.transport(url)
            except Exception as exc:
                error = "transport_error"
                LOG.warning("%s: %s (%s)", source, error, type(exc).__name__)
            try:
                if error:
                    continue
                if response.status != 200:
                    error = f"http_{response.status}"
                else:
                    rows = parse_bom_observations(response.body, station_id)
                    digest = self.store.store_research_payload(
                        source,
                        now,
                        response.body,
                        {
                            "source_time": max(row["observed_at"] for row in rows),
                            "station_id": station_id,
                            "observations_received": len(rows),
                        },
                        self.config.retain_raw,
                    )
                    with self.store.db:
                        for row in rows:
                            self.store.db.execute(
                                "INSERT OR IGNORE INTO weather_observations(station_id,station_name,observed_at,local_time,retrieved_at,air_temp,apparent_temp,dew_point,relative_humidity,wind_direction,wind_speed_kmh,wind_gust_kmh,rain_since_9am_mm,pressure_hpa,details) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                (row["station_id"], row["station_name"], row["observed_at"], row["local_time"], now, row["air_temp"], row["apparent_temp"], row["dew_point"], row["relative_humidity"], row["wind_direction"], row["wind_speed_kmh"], row["wind_gust_kmh"], row["rain_since_9am_mm"], row["pressure_hpa"], _json(row["details"])),
                            )
                    self.update_daily_summaries(station_id)
                    changed = True
            except Exception as exc:
                error = "parse_error"
                LOG.warning("%s: %s (%s)", source, error, type(exc).__name__)
            finally:
                self.store.finish_research(
                    source,
                    now,
                    self.config.bom_poll_seconds,
                    error,
                    response.status if response else None,
                    digest,
                )
        return changed

    def update_daily_summaries(self, station_id):
        rows = self.store.db.execute(
            "SELECT * FROM weather_observations WHERE station_id=? ORDER BY observed_at", (station_id,)
        ).fetchall()
        grouped = {}
        for row in rows:
            local = datetime.fromtimestamp(row["observed_at"], PERTH)
            reporting_date = (local.date() if local.time() >= local_time(9) else local.date() - timedelta(days=1)).isoformat()
            grouped.setdefault(reporting_date, []).append(row)
        dry_streak = 0
        last_significant = None
        with self.store.db:
            self.store.db.execute(
                "INSERT INTO monitored_locations(location_id,name,latitude,longitude,fire_district,local_government,enabled) VALUES(?,?,?,?,?,?,1) ON CONFLICT(location_id) DO UPDATE SET name=excluded.name,latitude=excluded.latitude,longitude=excluded.longitude,fire_district=excluded.fire_district,local_government=excluded.local_government,enabled=1",
                (self.config.instance_id, self.config.location_name, self.config.latitude, self.config.longitude, self.config.districts[0] if len(self.config.districts) == 1 else None, self.config.governments[0] if len(self.config.governments) == 1 else None),
            )
            for date, values in sorted(grouped.items()):
                def values_for(name):
                    return [row[name] for row in values if row[name] is not None]
                rain = max(values_for("rain_since_9am_mm"), default=None)
                if rain is not None and rain >= self.config.significant_rain_mm:
                    dry_streak, last_significant = 0, date
                else:
                    dry_streak += 1
                days_since = (datetime.fromisoformat(date).date() - datetime.fromisoformat(last_significant).date()).days if last_significant else None
                self.store.db.execute(
                    "INSERT INTO daily_summaries VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(station_id,local_date) DO UPDATE SET observations=excluded.observations,min_temp=excluded.min_temp,max_temp=excluded.max_temp,min_humidity=excluded.min_humidity,max_gust_kmh=excluded.max_gust_kmh,rainfall_mm=excluded.rainfall_mm,consecutive_dry_days=excluded.consecutive_dry_days,days_since_significant_rain=excluded.days_since_significant_rain,completeness=excluded.completeness",
                    (station_id, date, len(values), min(values_for("air_temp"), default=None), max(values_for("air_temp"), default=None), min(values_for("relative_humidity"), default=None), max(values_for("wind_gust_kmh"), default=None), rain, dry_streak, days_since, "partial" if len(values) < 24 else "observed"),
                )

    def capture_due(self, state, now=None):
        if not self.config.research_enabled:
            return 0
        now = now if now is not None else self.clock()
        local = datetime.fromtimestamp(now, PERTH)
        captured = 0
        with self.store.db:
            for scheduled in self.config.research_snapshot_times:
                hour, minute = map(int, scheduled.split(":"))
                due = datetime.combine(local.date(), local_time(hour, minute), PERTH)
                # Never manufacture an old research sample from current conditions.
                # A collection up to one hour late is retained and explicitly marked recovered.
                if local < due or now - due.timestamp() > 3600:
                    continue
                changed = self.store.db.execute(
                    "INSERT OR IGNORE INTO research_snapshots(local_date,scheduled_time,scheduled_at,captured_at,recovered,payload) VALUES(?,?,?,?,?,?)",
                    (local.date().isoformat(), scheduled, due.timestamp(), now, int(now - due.timestamp() > 300), _json(state)),
                ).rowcount
                captured += changed
        return captured


def research_status(config, store, now):
    if not config.research_enabled:
        return {"enabled": False, "status": "disabled"}
    sources = [dict(row) for row in store.db.execute("SELECT * FROM research_sources ORDER BY source")]
    days = store.db.execute("SELECT COUNT(DISTINCT local_date) FROM research_snapshots").fetchone()[0]
    first = store.db.execute("SELECT MIN(local_date) FROM research_snapshots").fetchone()[0]
    today = datetime.fromtimestamp(now, PERTH).date()
    expected = (today - datetime.fromisoformat(first).date()).days + 1 if first else 0
    missing = max(0, expected - days)
    last_success = max((row["last_success"] or 0 for row in sources), default=0) or None
    max_fbi = store.db.execute("SELECT MAX(fbi) FROM fire_weather_forecasts").fetchone()[0]
    local = datetime.fromtimestamp(now, PERTH)
    due_today = sum(
        datetime.combine(local.date(), local_time(*map(int, scheduled.split(":"))), PERTH) <= local
        for scheduled in config.research_snapshot_times
    )
    captured_today = store.db.execute(
        "SELECT COUNT(*) FROM research_snapshots WHERE local_date=?", (today.isoformat(),)
    ).fetchone()[0]
    missed_collections = max(0, due_today - captured_today)
    maintenance = store.metadata("research_maintenance") or {}
    failed = any(row["last_error"] for row in sources) or maintenance.get("status") == "failed"
    return {
        "enabled": True,
        "status": "degraded" if failed or missing or missed_collections else "ok",
        "last_success": last_success,
        "days_collected": days,
        "missing_days": missing,
        "missed_scheduled_collections": missed_collections,
        "completeness": round(days / expected * 100, 1) if expected else 0.0,
        "max_fbi": max_fbi,
        "database_size": store.path.stat().st_size if store.path.exists() else 0,
        "last_backup": store.metadata("last_research_backup"),
        "sources": sources,
        "maintenance": maintenance,
    }
