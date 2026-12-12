from dataclasses import replace
import json
import sqlite3
from datetime import datetime

import pytest

from conftest import FIXTURES, NOW, fixture
from conftest import ingest
from wa_bushfire_monitor.parsers import parse
from wa_bushfire_monitor.research import ResearchEngine, parse_bom_observations, research_status
from wa_bushfire_monitor.collector import Response
from wa_bushfire_monitor.storage import Store
from wa_bushfire_monitor.metrics import PERTH, _forecast


def test_bom_observed_format_and_cumulative_rain(store, config):
    rows = parse_bom_observations((FIXTURES / "bom_observations.json").read_bytes(), "95610")
    assert rows[0]["station_name"] == "Test Station"
    assert rows[0]["wind_gust_kmh"] == 32
    assert rows[0]["pressure_hpa"] == 1012.3
    with pytest.raises(ValueError):
        parse_bom_observations((FIXTURES / "bom_observations.json").read_bytes(), "94151")

    engine = ResearchEngine(replace(config, research_enabled=True, significant_rain_mm=1), store, clock=lambda: NOW)
    with store.db:
        for row in rows:
            store.db.execute(
                "INSERT INTO weather_observations(station_id,station_name,observed_at,local_time,retrieved_at,air_temp,apparent_temp,dew_point,relative_humidity,wind_direction,wind_speed_kmh,wind_gust_kmh,rain_since_9am_mm,pressure_hpa,details) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (row["station_id"], row["station_name"], row["observed_at"], row["local_time"], NOW, row["air_temp"], row["apparent_temp"], row["dew_point"], row["relative_humidity"], row["wind_direction"], row["wind_speed_kmh"], row["wind_gust_kmh"], row["rain_since_9am_mm"], row["pressure_hpa"], json.dumps(row["details"])),
            )
    engine.update_daily_summaries("95610")
    summary = store.db.execute("SELECT * FROM daily_summaries").fetchone()
    assert summary["rainfall_mm"] == 2.4  # Maximum cumulative since 9am, never 2.4 + 1.8.
    assert summary["max_temp"] == 31.2
    assert summary["min_humidity"] == 28


def test_emergency_revisions_deduplicate_and_keep_distinct_changes(store, config):
    engine = ResearchEngine(replace(config, research_enabled=True), store)
    payload = parse("fire_danger_ratings", fixture("ratings.xml"))
    engine.ingest_emergency("fire_danger_ratings", payload, NOW)
    engine.ingest_emergency("fire_danger_ratings", payload, NOW + 60)
    assert store.db.execute("SELECT COUNT(*) FROM fire_weather_forecasts").fetchone()[0] == len(payload["records"])
    changed = json.loads(json.dumps(payload))
    changed["records"][0]["rating"] = "Extreme"
    engine.ingest_emergency("fire_danger_ratings", changed, NOW + 120)
    assert store.db.execute("SELECT COUNT(*) FROM fire_weather_forecasts").fetchone()[0] == len(payload["records"]) + 1
    assert store.db.execute("SELECT COUNT(fbi) FROM fire_weather_forecasts").fetchone()[0] == 0


def test_awst_snapshots_recovery_and_status(store, config):
    cfg = replace(config, research_enabled=True, research_snapshot_times=("08:00", "12:00"))
    engine = ResearchEngine(cfg, store, clock=lambda: NOW)
    assert engine.capture_due({"values": {"fire_danger_today": "High"}}, NOW) == 1
    assert engine.capture_due({}, NOW) == 0
    row = store.db.execute("SELECT * FROM research_snapshots ORDER BY scheduled_time").fetchone()
    assert row["scheduled_time"] == "12:00"
    assert row["recovered"] == 0
    status = research_status(cfg, store, NOW)
    assert status["days_collected"] == 1
    assert status["missing_days"] == 0


def test_schema_has_research_contract(store):
    names = {row[0] for row in store.db.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view')")}
    assert {
        "collection_runs", "source_payloads", "fire_weather_forecasts", "weather_observations",
        "incidents", "incident_revisions", "warning_revisions", "fire_bans", "movement_bans",
        "road_incidents", "research_snapshots", "daily_summaries", "monitored_locations",
        "scheduled_events",
    } <= names
    assert store.db.execute("PRAGMA user_version").fetchone()[0] == 2


def test_enabling_research_backfills_retained_accepted_snapshots(store, config):
    ingest(store, "fire_danger_ratings", "ratings.xml")
    engine = ResearchEngine(replace(config, research_enabled=True), store)
    assert engine.backfill_existing() == 1
    assert store.db.execute("SELECT COUNT(*) FROM fire_weather_forecasts").fetchone()[0] > 0
    assert engine.backfill_existing() == 0


def test_research_retention_prunes_normalized_history(store, config):
    engine = ResearchEngine(replace(config, research_enabled=True), store)
    engine.ingest_emergency("fire_danger_ratings", parse("fire_danger_ratings", fixture("ratings.xml")), NOW)
    assert store.db.execute("SELECT COUNT(*) FROM fire_weather_forecasts").fetchone()[0] > 0
    store.prune(NOW + 1)
    assert store.db.execute("SELECT COUNT(*) FROM fire_weather_forecasts").fetchone()[0] == 0


def test_bom_worker_reserves_persists_raw_and_reports_semantic_success(store, config):
    calls = []
    body = (FIXTURES / "bom_observations.json").read_bytes()
    cfg = replace(config, research_enabled=True, bom_stations=("95610",))

    def transport(url):
        calls.append(url)
        return Response(200, {}, body)

    engine = ResearchEngine(cfg, store, transport=transport, clock=lambda: NOW)
    assert engine.poll_bom()
    assert not engine.poll_bom()
    assert len(calls) == 1
    assert store.db.execute("SELECT COUNT(*) FROM weather_observations").fetchone()[0] == 2
    assert store.db.execute("SELECT COUNT(*) FROM research_payloads").fetchone()[0] == 1
    assert store.db.execute("SELECT COUNT(*) FROM bodies").fetchone()[0] == 1
    run = store.db.execute("SELECT * FROM research_attempts").fetchone()
    assert run["status"] == "ok" and run["http_status"] == 200


def test_version_one_database_migrates_in_place(tmp_path):
    path = tmp_path / "version-one.sqlite3"
    with sqlite3.connect(path) as database:
        database.execute("PRAGMA user_version=1")
    migrated = Store(path)
    try:
        assert migrated.db.execute("PRAGMA user_version").fetchone()[0] == 2
        assert migrated.db.execute("SELECT COUNT(*) FROM research_snapshots").fetchone()[0] == 0
    finally:
        migrated.close()


def test_fbi_is_passed_through_only_when_source_supplies_a_number():
    day = datetime.fromtimestamp(NOW, PERTH).date()
    base = {"date": day.isoformat(), "district": "Test", "rating": "High", "issued": NOW - 3600}
    assert _forecast([base], [base], day, "ok", "ok", NOW)["fbi"] is None
    supplied = {**base, "fbi": 37}
    assert _forecast([supplied], [supplied], day, "ok", "ok", NOW)["fbi"] == 37
    invalid = {**base, "fbi": "37"}
    assert _forecast([invalid], [invalid], day, "ok", "ok", NOW)["fbi"] is None
