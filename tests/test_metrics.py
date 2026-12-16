from dataclasses import replace
from datetime import datetime, timedelta, timezone

from wa_bushfire_monitor.metrics import derive, _cap_inside, source_health
from wa_bushfire_monitor.parsers import parse, timestamp
from conftest import NOW, fixture, ingest, populate


def test_local_metrics(config, store):
    populate(store)
    result = derive(config, store, NOW)
    values = result["values"]
    assert values["incidents_within_5km"] == 1
    assert values["nearest_incident_km"] == 0
    assert values["warning_area"] is True
    assert values["warning_level"] == "Watch and Act"
    assert values["cap_warning_area"] is True
    assert values["fire_danger_today"] == "High"
    assert values["fire_danger_tomorrow"] == "Extreme"
    assert values["total_fire_ban"] is True
    assert values["collector_health"] == "ok"


def test_missing_is_not_zero(config, store):
    result = derive(config, store, NOW)["values"]
    assert result["incidents_within_5km"] is None
    assert result["total_fire_ban"] is None
    assert result["incidents_health"] == "missing"


def test_bom_fbi_requires_opt_in_matching_category_and_unexpired_forecast(config, store):
    populate(store)
    issued = datetime.fromtimestamp(NOW, timezone.utc)
    day = derive(config, store, NOW)["rating_diagnostics"]["fire_danger_today"]["forecast_target_date"]
    expiry = issued + timedelta(seconds=60)
    body = f"""<product><amoc><identifier>IDW15100</identifier>
      <issue-time-utc>{issued.isoformat()}</issue-time-utc><expiry-time>{expiry.isoformat()}</expiry-time>
      </amoc><forecast><area type="fire-district" description="Test District">
      <forecast-period start-time-local="{day}T00:00:00+08:00">
        <element type="fire_behaviour_index">34</element><text type="fire_danger">High</text>
      </forecast-period></area></forecast></product>""".encode()
    ingest(store, "bom_district_fbi", None, body=body)

    def fbi(settings, now):
        return derive(settings, store, now)["rating_diagnostics"]["fire_danger_today"]["fire_behaviour_index"]

    enabled = replace(config, bom_district_fbi=True)
    assert fbi(config, NOW) is None
    assert fbi(enabled, NOW) == 34
    assert fbi(enabled, NOW + 60) is None
    ingest(store, "bom_district_fbi", None, now=NOW + 600, body=body.replace(b">High<", b">Extreme<"))
    assert fbi(enabled, NOW) is None


def test_valid_empty_incidents_is_zero(config, store):
    ingest(store, "incidents", "empty.xml")
    result = derive(config, store, NOW)["values"]
    assert result["incidents_within_5km"] == 0
    assert result["nearest_incident_km"] is None


def test_missing_location_does_not_undercount(config, store):
    body = fixture("incidents.xml").replace(b"<geo:lat>-32</geo:lat>", b"<geo:lat/>")
    ingest(store, "incidents", None, body=body)
    result = derive(config, store, NOW)
    assert result["values"]["incidents_within_5km"] is None
    assert result["diagnostics"]["incidents_without_location"] == 1


def test_unknown_incident_type_does_not_claim_zero(config, store):
    body = fixture("incidents.xml").replace(b"Bushfire", b"Unvalidated Fire")
    ingest(store, "incidents", None, body=body)
    assert derive(config, store, NOW)["values"]["incidents_within_5km"] is None


def test_stale_source_even_with_fresh_fetch(config, store):
    ingest(store, "incidents", "empty.xml", now=NOW + 3600)
    result = derive(config, store, NOW + 3600)["values"]
    assert result["incidents_health"] == "stale"
    assert result["incidents_within_5km"] is None


def test_old_item_is_not_stale_when_current_feed_lists_it(config, store):
    body = fixture("incidents.xml").replace(b"Sat, 05 Dec 2026 11:00:00", b"Fri, 04 Dec 2026 11:00:00")
    ingest(store, "incidents", None, body=body)
    assert derive(config, store, NOW)["values"]["incidents_within_5km"] == 1


def test_missing_feed_timestamp(config, store):
    body = fixture("empty.xml").replace(b"Sat, 05 Dec 2026 12:00:00 +0800", b"")
    ingest(store, "incidents", None, body=body)
    assert derive(config, store, NOW)["values"]["incidents_health"] == "missing_timestamp"


def test_clock_rollback(config, store):
    ingest(store, "incidents", "incidents.xml")
    assert source_health(store, "incidents", NOW - 3600, 1800) == "clock_error"


def test_missing_district_not_no_rating(config, store):
    ingest(store, "fire_danger_ratings", "ratings.xml")
    assert derive(replace(config, fire_district="No Such District"), store, NOW)["values"]["fire_danger_today"] is None
    assert (
        derive(replace(config, fire_district="Other District"), store, NOW)["values"]["fire_danger_today"]
        == "No Rating"
    )


def test_no_listed_ban_is_unknown(config, store):
    ingest(store, "total_fire_bans", "bans.xml")
    assert (
        derive(replace(config, local_government="Shire of Elsewhere"), store, NOW)["values"]["total_fire_ban"] is None
    )


def test_partial_day_ban_is_unknown(config, store):
    ingest(store, "total_fire_bans", None, body=fixture("bans.xml").replace(b"All day", b"12 noon to 5pm"))
    assert derive(config, store, NOW)["values"]["total_fire_ban"] is None


def test_perth_day_rollover(config, store):
    # A new feed wrapper can still contain yesterday's dated bulletin.
    then = timestamp("2026-12-06T00:05:00+08:00")
    body = fixture("bans.xml").replace(b"Sat, 05 Dec 2026 12:00:00", b"Sun, 06 Dec 2026 00:00:00")
    ingest(store, "total_fire_bans", None, body=body, now=then)
    assert derive(config, store, then)["values"]["total_fire_ban"] is None


def test_warning_no_geometry_cannot_clear(config, store):
    body = fixture("warnings.xml").replace(b"georss:polygon", b"georss:unsupported")
    ingest(store, "warnings", None, body=body)
    assert derive(config, store, NOW)["values"]["warning_area"] is None


def test_cap_anomaly_cannot_clear_rss_warning(config, store):
    ingest(store, "warnings", "warnings.xml")
    ingest(store, "capau", None, body=fixture("capau.xml").replace(b"18:00:00", b"11:00:00"))
    values = derive(config, store, NOW)["values"]
    assert values["cap_warning_area"] is None
    assert values["warning_area"] is True


def test_cap_timestamp_anomaly_does_not_degrade_otherwise_healthy_monitor(config, store):
    populate(store)
    body = fixture("capau.xml").replace(b"18:00:00", b"11:00:00")
    ingest(store, "capau", None, body=body, now=NOW + 600)
    state = derive(config, store, NOW + 600)
    assert state["diagnostics"]["cap_expiry_anomalies"] == 1
    assert state["values"]["cap_warning_area"] is None
    assert state["values"]["warning_area"] is True
    assert state["values"]["collector_health"] == "ok"


def test_cap_expired_and_future():
    records = parse("capau", fixture("capau.xml"))["records"]
    assert _cap_inside(records, (-31, 116), NOW + 86400) is False
    assert _cap_inside(records, (-31, 116), NOW - 7200) is False


def test_cap_cancel_and_update_references():
    records = parse("capau", fixture("capau.xml"))["records"]
    for message_type in ("Cancel", "Update"):
        new = {
            "id": "new",
            "sender": "synthetic.invalid",
            "message_type": message_type,
            "references": [["synthetic.invalid", "cap1"]],
            "infos": [],
        }
        assert _cap_inside(records + [new], (-31, 116), NOW) is False


def test_cap_test_status_not_operational():
    body = fixture("capau.xml").replace(b"<cap:status>Actual", b"<cap:status>Test")
    assert parse("capau", body)["records"] == []
