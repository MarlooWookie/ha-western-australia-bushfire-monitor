"""Real-response-derived rating structure through MQTT and rendered Jinja templates."""

from dataclasses import replace
import json
from unittest.mock import Mock

from jinja2 import Environment
import pytest

from conftest import fixture
from wa_bushfire_monitor.collector import Collector, Response
from wa_bushfire_monitor.metrics import area_key, derive, _cap_inside
from wa_bushfire_monitor.mqtt import discovery, Publisher
from wa_bushfire_monitor.parsers import parse, timestamp, district_name

BODY = fixture("ratings_observed_2026_12_06.xml")
NOW = timestamp("2026-12-06T14:14:00+08:00")


def collect(config, store, body=BODY, now=NOW):
    collector = Collector(config, store, transport=lambda _: Response(200, {}, body), clock=lambda: now)
    assert collector.poll("fire_danger_ratings")


def render(template, state):
    return Environment().from_string(template).render(value_json=state)


def test_original_template_reproduces_blank():
    assert render("{{ value_json.values.fire_danger_today }}", {"values": {"fire_danger_today": "High"}}) == ""


def test_observed_two_day_forecast_all_districts_and_templates(config, store):
    collect(config, store)
    parsed = parse("fire_danger_ratings", BODY)
    assert len(parsed["records"]) == 98
    names = parsed["diagnostics"]["available_fire_districts"]
    assert len(names) == 49
    for name in names:
        cfg = replace(config, fire_district=name)
        state = derive(cfg, store, NOW)
        for suffix in ["today", "tomorrow"]:
            key = area_key("district", name) + "_" + suffix
            expected = next(
                r["rating"]
                for r in parsed["records"]
                if r["district"] == name and r["date"] == ("2026-12-06" if suffix == "today" else "2026-12-07")
            )
            assert state["values"][key] == expected
            definition = next(d for d in discovery(cfg).values() if d["unique_id"] == cfg.instance_id + "_" + key)
            assert render(definition["value_template"], state) == expected
            attrs = json.loads(
                render(definition["json_attributes_template"], {k: v for k, v in state.items() if k != "values"})
            )
            assert attrs["feed_items_received"] == 2
            assert attrs["ratings_parsed"] == 98
            assert attrs["matched_district_name"] == name
            assert attrs["forecast_issue_time"] == "2026-12-06T04:35:00+08:00"
            assert attrs["missing_reason"] is None
        assert state["sources"]["fire_danger_ratings"]["retrieval_status"] == "ok"
        assert state["sources"]["fire_danger_ratings"]["semantic_status"] == "ok"
        assert state["sources"]["fire_danger_ratings"]["district_matching"] == "matched"


@pytest.mark.parametrize(
    "name",
    [
        "  SWAN  INLAND\tNORTH ",
        "Fire Weather District: Swan Inland North",
        "Swan Inland North Fire Weather District",
        "Swan Inland North (Fire Weather District)",
    ],
)
def test_district_formatting_without_identity_changes(config, store, name):
    collect(config, store)
    cfg = replace(config, fire_district=name)
    key = area_key("district", name) + "_today"
    assert derive(cfg, store, NOW)["values"][key] == "High"
    assert district_name(name) == "swan inland north"
    assert district_name("Swan Inland South") != district_name(name)
    assert district_name("Swan Inland") != district_name(name)


def test_no_rating_is_explicit_missing_is_not(config, store):
    collect(config, store)
    state = derive(replace(config, fire_district="Perth Inner"), store, NOW)
    assert state["values"]["fire_danger_today"] == "No Rating"
    assert state["rating_diagnostics"]["fire_danger_today"]["rating_extraction_status"] == "official_no_rating"
    state = derive(replace(config, fire_district="Not a District"), store, NOW)
    assert state["values"]["fire_danger_today"] is None
    assert state["rating_diagnostics"]["fire_danger_today"]["missing_reason"] == "district_not_found"
    assert state["sources"]["fire_danger_ratings"]["health"] == "district_unmatched"
    assert state["sources"]["fire_danger_ratings"]["retrieval_status"] == "ok"


def test_http_success_is_not_parse_success(config, store):
    collect(config, store, BODY.replace(b"High Fire Danger Ratings", b"Unexpected Fire Danger Ratings"))
    state = derive(replace(config, fire_district="Swan Inland North"), store, NOW)
    source = state["sources"]["fire_danger_ratings"]
    assert source["retrieval_status"] == "ok" and source["http_status"] == 200
    assert source["semantic_status"] == "parse_error"
    assert source["feed_items_received"] == 2 and source["ratings_parsed"] == 0
    assert source["health"] == "failed"
    assert state["rating_diagnostics"]["fire_danger_today"]["missing_reason"] == "parse_error"


def test_empty_feed_distinct_from_failed_parse(config, store):
    body = fixture("empty.xml").replace(b"Sat, 05 Dec 2026 12:00:00 +0800", b"Sun, 06 Dec 2026 14:14:00 +0800")
    collect(config, store, body)
    state = derive(config, store, NOW)
    assert state["sources"]["fire_danger_ratings"]["health"] == "empty_feed"
    assert state["rating_diagnostics"]["fire_danger_today"]["missing_reason"] == "empty_feed"
    assert state["sources"]["fire_danger_ratings"]["feed_items_received"] == 0


def test_perth_rollover_target_date_not_issue_date(config, store):
    now = timestamp("2026-12-06T16:01:00Z")  # 00:01 on December 7 in Perth.
    body = BODY.replace(b"Sun, 06 Dec 2026 14:13:17 +0800", b"Mon, 07 Dec 2026 00:01:00 +0800")
    collect(config, store, body, now)
    state = derive(replace(config, fire_district="Swan Inland North"), store, now)
    assert state["values"]["fire_danger_today"] == "High"
    assert state["rating_diagnostics"]["fire_danger_today"]["forecast_target_date"] == "2026-12-07"
    assert state["values"]["fire_danger_tomorrow"] is None
    assert state["rating_diagnostics"]["fire_danger_tomorrow"]["missing_reason"] == "forecast_date_not_found"
    assert state["sources"]["fire_danger_ratings"]["health"] == "forecast_incomplete"


def test_stale_snapshot_never_returns_rating(config, store):
    collect(config, store)
    state = derive(replace(config, fire_district="Swan Inland North"), store, NOW + 3600)
    assert state["values"]["fire_danger_today"] is None
    assert state["rating_diagnostics"]["fire_danger_today"]["missing_reason"] == "source_stale"


@pytest.mark.parametrize("value", [None, "", "   "])
def test_templates_never_render_empty_or_off_for_missing(config, value):
    for definition in discovery(config).values():
        key = definition["unique_id"][len(config.instance_id) + 1 :]
        expected = "None" if definition.get("unit_of_measurement") else "unknown"
        assert render(definition["value_template"], {"values": {key: value}}) == expected
        assert render(definition["value_template"], {"values": {}}) == expected


def test_templates_preserve_zero_and_false(config):
    configs = discovery(config)
    count = next(v for v in configs.values() if v["unique_id"].endswith("incidents_within_5km"))
    ban = next(v for v in configs.values() if v["unique_id"].endswith("_total_fire_ban"))
    assert render(count["value_template"], {"values": {"incidents_within_5km": 0}}) == "0"
    assert render(ban["value_template"], {"values": {"total_fire_ban": False}}) == "OFF"
    assert render(ban["value_template"], {"values": {"total_fire_ban": True}}) == "ON"


def test_publisher_blanks_are_null_and_unavailable(config, store):
    publisher = Publisher(config, store)
    publisher.connected.set()
    publisher._send = Mock()
    original = {"values": {"fire_danger_today": "", "fire_danger_tomorrow": "  ", "incidents_within_5km": 0}}
    publisher.publish(original)
    sent = {c.args[0]: c.args[1] for c in publisher._send.call_args_list}
    assert sent[publisher.base + "/fire_danger_today/availability"] == "offline"
    assert sent[publisher.base + "/incidents_within_5km/availability"] == "online"
    values = json.loads(sent[publisher.base + "/state"])["values"]
    assert values["fire_danger_today"] is None and values["fire_danger_tomorrow"] is None
    assert original["values"]["fire_danger_today"] == ""


def test_cap_offsets_fractional_seconds_and_expiry_boundary():
    issued = "2026-12-06T13:06:16.015+08:00"
    utc = "2026-12-06T05:06:16.015Z"
    assert timestamp(issued) == timestamp(utc)
    body = (
        fixture("capau.xml")
        .replace(b"2026-12-05T11:00:00+08:00", issued.encode())
        .replace(b"2026-12-05T18:00:00+08:00", utc.encode())
    )
    rec = parse("capau", body)["records"][0]
    assert rec["infos"][0]["expiry_anomaly_reason"] == "expiry_equals_issue"
    assert _cap_inside([rec], (-31, 116), timestamp(issued)) is None
    body = body.replace(utc.encode(), b"2026-12-06T05:10:00Z")
    rec = parse("capau", body)["records"][0]
    assert not rec["infos"][0]["expiry_anomaly"]
    assert _cap_inside([rec], (-31, 116), timestamp("2026-12-06T05:09:59Z")) is True
    assert _cap_inside([rec], (-31, 116), timestamp("2026-12-06T05:10:00Z")) is False


def test_cap_expiry_must_follow_effective_time():
    body = fixture("capau.xml").replace(
        b"<cap:onset>", b"<cap:effective>2026-12-05T19:00:00+08:00</cap:effective><cap:onset>"
    )
    info = parse("capau", body)["records"][0]["infos"][0]
    assert info["expiry_anomaly_reason"] == "expiry_not_after_effective"


def test_observed_cap_fourteen_anomalies_are_source_timestamps(config, store):
    body = fixture("cap_expiry_observed_2026_12_06.xml")
    parsed = parse("capau", body)
    assert len(parsed["records"]) == 14
    infos = [i for r in parsed["records"] for i in r["infos"]]
    assert len(infos) == 14
    assert all(i["expiry_anomaly_reason"] == "expiry_equals_issue" for i in infos)
    assert all(timestamp(i["issued_raw"]) == timestamp(i["expires_raw"]) for i in infos)
    attempt = store.reserve("capau", NOW)
    store.finish(attempt, "capau", NOW, 600, payload=parsed, body=body, status=200)
    state = derive(config, store, NOW)
    assert state["diagnostics"]["cap_expiry_anomalies"] == 14
    assert state["sources"]["capau"]["cap_expiry_anomaly_reasons"] == {"expiry_equals_issue": 14}
    assert state["values"]["cap_warning_area"] is None


def test_malformed_response_does_not_mislabel_old_snapshot_counts(config, store):
    collect(config, store)
    collect(config, store, b"<not-valid-xml", NOW + 600)
    state = derive(replace(config, fire_district="Swan Inland North"), store, NOW + 600)
    assert state["values"]["fire_danger_today"] is None
    source = state["sources"]["fire_danger_ratings"]
    assert source["retrieval_status"] == "ok"
    assert source["semantic_status"] == "parse_error"
    assert source["feed_items_received"] is None
    assert source["ratings_parsed"] == 0
    assert source["available_fire_districts"] == []
    assert source["last_success"] == NOW
    assert source["last_retrieval_success"] == NOW + 600


def test_missing_issue_and_unrecognised_rating_fail_closed(config, store):
    body = BODY.replace(b"Sun, 06 Dec 2026 04:35:00 +0800", b"")
    collect(config, store, body)
    state = derive(replace(config, fire_district="Swan Inland North"), store, NOW)
    assert state["values"]["fire_danger_today"] is None
    assert state["rating_diagnostics"]["fire_danger_today"]["missing_reason"] == "missing_issue_timestamp"
    with pytest.raises(ValueError):
        parse("fire_danger_ratings", BODY.replace(b"High Fire Danger Ratings", b"Severe Fire Danger Ratings"))


def test_duplicate_normalised_district_rejected():
    with pytest.raises(ValueError):
        parse("fire_danger_ratings", BODY.replace(b"Swan Inland South", b"Fire Weather District: SWAN  INLAND NORTH"))


def test_all_district_discovery_identities_match_published_0_4_0():
    from wa_bushfire_monitor.config import Config

    names = sorted({r["district"] for r in parse("fire_danger_ratings", BODY)["records"]})
    config = Config(fire_districts=tuple(names), local_governments=("Shire of Mundaring",))
    identity = {
        topic: {
            k: v
            for k, v in payload.items()
            if k in ["name", "unique_id", "state_topic", "availability", "availability_mode"]
        }
        for topic, payload in discovery(config).items()
    }
    assert identity == json.loads(fixture("discovery_identity_0_4_0.json"))


def test_card_metadata_selectors_do_not_depend_on_entity_names(config):
    from wa_bushfire_monitor.mqtt import card_metadata

    config = replace(config, location_name='Theatre "{{ 7 * 7 }}"')
    hints = card_metadata(config)
    assert {m["kind"] for m in hints.values()} == {
        "fire-danger",
        "fire-ban",
        "bushfire-warning",
        "nearby-incidents",
        "nearest-incident",
        "feed-health",
    }
    for payload in discovery(config).values():
        key = payload["unique_id"][len(config.instance_id) + 1 :]
        if key not in hints:
            continue
        attrs = json.loads(render(payload["json_attributes_template"], {}))
        assert attrs["bushfire_card"] == hints[key]
        assert attrs["bushfire_card"]["location"] == config.location_name
    assert hints["incidents_within_5km"]["label"] == "Within 5 km"
    assert hints["collector_health"]["preferred"] == "yes"


def test_wide_forecast_only_shows_published_dates(config, store):
    collect(config, store)
    config = replace(config, fire_district="Swan Inland North")
    state = derive(config, store, NOW)
    upcoming = state["rating_diagnostics"]["fire_danger_today"]["upcoming_forecasts"]
    assert len(upcoming) == 5
    assert [r["rating"] for r in upcoming] == ["High", "High", None, None, None]
    assert [r["status"] for r in upcoming] == ["ok", "ok", "not_issued", "not_issued", "not_issued"]
    assert upcoming[-1]["date"] == "2026-12-10"
    stale = derive(config, store, NOW + 3600)["rating_diagnostics"]["fire_danger_today"]["upcoming_forecasts"]
    assert all(r["rating"] is None and r["status"] == "unavailable" for r in stale)
    assert state["sources"]["fire_danger_ratings"]["health"] == "ok"


def test_wide_forecast_accepts_additional_days_if_issued(config, store):
    import xml.etree.ElementTree as ET

    root = ET.fromstring(BODY)
    channel = root.find("channel")
    # Synthetic extensions to the real-format fixture; not a claim of live five-day coverage.
    for day in (8, 9, 10):
        item = ET.fromstring(ET.tostring(channel.findall("item")[1]))
        item.find("title").text = item.findtext("title").replace("December 7", f"December {day}")
        item.find("description").text = item.findtext("description").replace("7 December", f"{day} December")
        channel.append(item)
    collect(config, store, ET.tostring(root))
    state = derive(replace(config, fire_district="Swan Inland North"), store, NOW)
    assert all(
        r["rating"] == "High" and r["status"] == "ok"
        for r in state["rating_diagnostics"]["fire_danger_today"]["upcoming_forecasts"]
    )
