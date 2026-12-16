"""Derived local indicators with explicit unknown, stale and failed states."""

from datetime import datetime, timedelta
import hashlib
import math
import re
from zoneinfo import ZoneInfo

from .config import ATTRIBUTION, FEEDS
from .geometry import contains, distance_km
from .parsers import RATINGS, district_name

PERTH = ZoneInfo("Australia/Perth")
LEVELS = {"No listed warning": 0, "Advice": 1, "Watch and Act": 2, "Emergency Warning": 3, "Unknown": -1}
KNOWN_INCIDENTS = {
    "Bushfire",
    "Fire",
    "Report of Smoke",
    "Burn Off",
    "Structure Fire",
    "Vehicle Fire",
    "Hazardous Materials",
    "Active Alarm",
    "Road Crash",
    "Rescue",
    "Storm",
    "Flood",
    "Other",
}


def area_key(kind, name):
    normalized = name.strip().casefold()
    slug = re.sub(r"[^a-z0-9]+", "_", normalized).strip("_")[:40]
    return f"{kind}_{slug}_{hashlib.sha256(normalized.encode()).hexdigest()[:10]}"


def government_name(name):
    # Accommodate documented hyphen/slash/space spelling variants, not substrings.
    return re.sub(r"[^a-z0-9]", "", name.casefold())


def radius_key(radius):
    return f"incidents_within_{radius:g}km".replace(".", "_")


def source_health(store, source, now, stale_seconds):
    state, snap = store.state(source), store.snapshot(source)
    if snap is None:
        return "failed" if state["last_error"] else "missing"
    built = snap["source_time"]
    if built is None:
        return "missing_timestamp"
    if built > now + 120 or snap["fetched_at"] > now + 120:
        return "clock_error"
    if now - built > stale_seconds or now - snap["fetched_at"] > stale_seconds:
        return "stale"
    if state["last_error"]:
        return "failed"
    return "ok"


def _warning_metrics(records, point):
    found, incomplete = [], False
    for record in records:
        if record["kind"] != "Bushfire":
            continue
        hit = any(contains(point, ring) for ring in record["polygons"])
        if hit:
            found.append(record["level"])
        if not record["polygons"] or record["geometry_error"]:
            incomplete = True
    inside = True if found else (None if incomplete else False)
    level = None if incomplete or "Unknown" in found else max(found, key=LEVELS.get, default="No listed warning")
    return inside, level


def _cap_inside(records, point, now):
    # Updates/cancellations supersede referenced messages within this snapshot.
    removed = {tuple(ref) for r in records if r["message_type"] in {"Update", "Cancel"} for ref in r["references"]}
    incomplete, hit = False, False
    for rec in records:
        if (rec["sender"], rec["id"]) in removed or rec["message_type"] == "Cancel":
            continue
        for info in rec["infos"]:
            if info["event"].casefold() != "bushfire":
                continue
            if info["expiry_anomaly"]:
                incomplete = True
                continue
            if info["effective"] is None:
                incomplete = True
                continue
            if not info["effective"] <= now < info["expires"]:
                continue
            hit = (
                hit
                or any(contains(point, ring) for ring in info["polygons"])
                or any(distance_km(point, center) <= radius for center, radius in info["circles"])
            )
            incomplete = incomplete or info["geometry_error"] or not (info["polygons"] or info["circles"])
    return True if hit else None if incomplete else False


def _forecast(records, district_records, day, health, semantic_status, now):
    matches = [r for r in district_records if r["date"] == day.isoformat()]
    match = matches[0] if len(matches) == 1 else None
    reason = None
    if health != "ok":
        reason = "parse_error" if semantic_status == "parse_error" else "source_" + health
    elif not records:
        reason = "empty_feed"
    elif not district_records:
        reason = "district_not_found"
    elif not matches:
        reason = "forecast_date_not_found"
    elif len(matches) != 1:
        reason = "ambiguous_district_date"
    elif match.get("issued") is None:
        reason = "missing_issue_timestamp"
    elif match["issued"] > now + 120:
        reason = "future_issue_timestamp"
    elif match.get("rating") not in RATINGS:
        reason = "invalid_rating"
    raw_fbi = match.get("fbi") if match else None
    fbi = raw_fbi if isinstance(raw_fbi, (int, float)) and not isinstance(raw_fbi, bool) and math.isfinite(raw_fbi) and raw_fbi >= 0 else None
    return {
        "date": day.isoformat(),
        "rating": match["rating"] if not reason else None,
        "fbi": fbi if not reason else None,
        "status": "not_issued" if reason == "forecast_date_not_found" else "unavailable" if reason else "ok",
        "missing_reason": reason,
        "issued": match.get("issued") if match else None,
    }


def derive(config, store, now):
    today = datetime.fromtimestamp(now, PERTH).date()
    point = (config.latitude, config.longitude) if config.has_location else None
    health = {source: source_health(store, source, now, config.stale_seconds) for source in FEEDS}
    values = {radius_key(r): None for r in config.radii_km}
    values.update(
        nearest_incident_km=None,
        warning_area=None,
        warning_level=None,
        cap_warning_area=None,
        fire_danger_today=None,
        fire_danger_tomorrow=None,
        total_fire_ban=None,
    )
    notes = {"location_missing": not config.has_location}
    records = {}
    for source in FEEDS:
        snap = store.snapshot(source)
        records[source] = snap["payload"]["records"] if snap and health[source] == "ok" else None
    if records["incidents"] is not None:
        selected = [r for r in records["incidents"] if r["kind"] in config.incident_types]
        missing = sum(r["point"] is None for r in selected)
        unfamiliar = sum(r["kind"] not in KNOWN_INCIDENTS for r in records["incidents"])
        notes["incidents_without_location"] = missing
        notes["unrecognised_incident_types"] = unfamiliar
        if not missing and not unfamiliar and point is not None:
            distances = [distance_km(point, r["point"]) for r in selected]
            for radius in config.radii_km:
                values[radius_key(radius)] = sum(d <= radius for d in distances)
            if distances:
                values["nearest_incident_km"] = round(min(distances), 2)
    if records["warnings"] is not None and point is not None:
        values["warning_area"], values["warning_level"] = _warning_metrics(records["warnings"], point)
    if records["capau"] is not None:
        values["cap_warning_area"] = _cap_inside(records["capau"], point, now) if point is not None else None
        notes["cap_expiry_anomalies"] = sum(i["expiry_anomaly"] for r in records["capau"] for i in r["infos"])
    rating_snap = store.snapshot("fire_danger_ratings")
    rating_payload = rating_snap["payload"] if rating_snap else {}
    bom_snapshot = store.snapshot("bom_district_fbi") if config.bom_district_fbi else None
    bom_payload = bom_snapshot["payload"] if bom_snapshot else {}
    bom_records = (
        bom_payload.get("records", [])
        if bom_payload.get("source_time", now + 1) <= now < bom_payload.get("expires", 0)
        else []
    )
    rating_records = rating_payload.get("records", [])
    parser_diagnostics = store.metadata("diagnostics_fire_danger_ratings") or rating_payload.get("diagnostics", {})
    rating_diagnostics = {}
    common = {
        "feed_items_received": parser_diagnostics.get("feed_items_received"),
        "ratings_parsed": parser_diagnostics.get("ratings_parsed", len(rating_records) if rating_snap else 0),
        "available_fire_districts": parser_diagnostics.get(
            "available_fire_districts", sorted({r["district"] for r in rating_records})
        ),
        "source_health": health["fire_danger_ratings"],
        "semantic_status": parser_diagnostics.get("semantic_status", "legacy_snapshot" if rating_snap else "missing"),
        "snapshot_fetched_at": rating_snap["fetched_at"] if rating_snap else None,
    }
    matched_districts = set()
    missing_ratings = 0
    for district in config.districts:
        district_records = [r for r in rating_records if district_name(r["district"]) == district_name(district)]
        if district_records:
            matched_districts.add(district)
        upcoming = [
            _forecast(
                rating_records,
                district_records,
                today + timedelta(days=n),
                health["fire_danger_ratings"],
                common["semantic_status"],
                now,
            )
            for n in range(5)
        ]
        for forecast in upcoming:
            if forecast["fbi"] is not None or forecast["missing_reason"]:
                continue
            matches = [
                record for record in bom_records
                if district_name(record["district"]) == district_name(district)
                and record["date"] == forecast["date"]
                and record["rating"].casefold() == forecast["rating"].casefold()
            ]
            if len(matches) == 1:
                forecast["fbi"] = matches[0]["fbi"]
                forecast["fbi_source"] = "Bureau of Meteorology IDW15100"
                forecast["fbi_issue_timestamp"] = bom_payload["source_time"]
        for suffix, day in (("today", today), ("tomorrow", today + timedelta(days=1))):
            key = area_key("district", district) + "_" + suffix
            values[key] = None
            matches = [r for r in district_records if r["date"] == day.isoformat()]
            match = matches[0] if len(matches) == 1 else None
            forecast = upcoming[0 if suffix == "today" else 1]
            reason = forecast["missing_reason"]
            values[key] = forecast["rating"]
            if reason:
                missing_ratings += 1
            detail = {
                **common,
                "requested_district": district,
                "upcoming_forecasts": upcoming,
                "matched_district_name": match["district"]
                if match
                else (district_records[0]["district"] if district_records else None),
                "forecast_target_date": day.isoformat(),
                "forecast_timezone": "Australia/Perth",
                "forecast_issue_timestamp": match.get("issued") if match else None,
                "forecast_issue_time": datetime.fromtimestamp(match["issued"], PERTH).isoformat()
                if match and match.get("issued") is not None
                else None,
                "rating_extraction_status": "unavailable"
                if reason
                else "official_no_rating"
                if values[key] == "No Rating"
                else "ok",
                "missing_reason": reason,
                "fire_behaviour_index": forecast["fbi"],
                "fbi_source": forecast.get("fbi_source"),
                "fbi_issue_timestamp": forecast.get("fbi_issue_timestamp"),
            }
            rating_diagnostics[key] = detail
            # Identity generation is deliberately unchanged from 0.4.0.
            if len(config.districts) == 1:
                values["fire_danger_" + suffix] = values[key]
                rating_diagnostics["fire_danger_" + suffix] = detail
    for suffix, day in (("today", today), ("tomorrow", today + timedelta(days=1))):
        if len(config.districts) != 1:
            rating_diagnostics["fire_danger_" + suffix] = {
                **common,
                "matched_district_name": None,
                "forecast_target_date": day.isoformat(),
                "forecast_issue_timestamp": None,
                "rating_extraction_status": "unavailable",
                "missing_reason": "no_selected_district" if not config.districts else "multiple_selected_districts",
            }
    district_matching = (
        "not_configured"
        if not config.districts
        else "matched"
        if len(matched_districts) == len(config.districts)
        else "partial"
        if matched_districts
        else "unmatched"
    )
    if health["fire_danger_ratings"] == "ok":
        if not rating_records:
            health["fire_danger_ratings"] = "empty_feed"
        elif district_matching in {"partial", "unmatched"}:
            health["fire_danger_ratings"] = "district_unmatched"
        elif missing_ratings:
            health["fire_danger_ratings"] = "forecast_incomplete"
    notes["missing_fire_danger_ratings"] = missing_ratings
    for government in config.governments:
        key = area_key("government", government) + "_ban"
        values[key] = None
        matches = [
            r
            for r in (records["total_fire_bans"] or [])
            if r["date"] == today.isoformat() and government_name(r["local_government"]) == government_name(government)
        ]
        if any(
            r["period"].casefold() == "all day" and r["issued"] is not None and r["issued"] <= now + 120
            for r in matches
        ):
            values[key] = True
            values["total_fire_ban"] = True
        # Missing/unsupported declarations never establish an authoritative off.
    values.update({f"{source}_health": state for source, state in health.items()})
    # Equal issue/expiry CAP timestamps make those individual CAP intervals unusable,
    # but do not mean collection failed. Keep the anomaly visible on CAP diagnostics
    # without making the overall monitor permanently degraded when RSS warnings work.
    degrading_notes = {key: value for key, value in notes.items() if key != "cap_expiry_anomalies"}
    degraded = any(v != "ok" for v in health.values()) or any(degrading_notes.values())
    values["collector_health"] = "degraded" if degraded else "ok"
    if config.research_enabled:
        from .research import research_status

        research = research_status(config, store, now)
        values.update(
            research_collection_status=research["status"],
            research_last_success=research["last_success"],
            research_days_collected=research["days_collected"],
            research_missing_days=research["missing_days"],
            research_completeness=research["completeness"],
            research_max_fbi=research["max_fbi"],
            research_database_size=research["database_size"],
            research_last_backup=research["last_backup"],
        )
    source_details = {}
    for source in FEEDS:
        snap = store.snapshot(source)
        details = dict(store.metadata("diagnostics_" + source) or {})
        details.setdefault("retrieval_status", "unknown_legacy" if snap else "missing")
        details.setdefault("semantic_status", "legacy_snapshot" if snap else "missing")
        if source == "fire_danger_ratings":
            details.update(common)
            details.update(
                district_matching=district_matching,
                missing_forecasts=missing_ratings,
                matched_districts=sorted(matched_districts),
            )
        if source == "capau" and snap:
            infos = [i for r in snap["payload"]["records"] for i in r["infos"]]
            bad = [i for i in infos if i["expiry_anomaly"]]
            reasons = {}
            for info in bad:
                reason = info.get("expiry_anomaly_reason", "legacy_expiry_anomaly")
                reasons[reason] = reasons.get(reason, 0) + 1
            details.update(
                cap_alert_count=len(snap["payload"]["records"]),
                cap_info_count=len(infos),
                cap_expiry_anomalies=len(bad),
                cap_expiry_anomaly_reasons=reasons,
                cap_expiry_examples=[
                    {
                        k: i.get(k)
                        for k in ("issued_raw", "expires_raw", "effective", "expires", "expiry_anomaly_reason")
                    }
                    for i in bad[:3]
                ],
                expiry_validation="anomalies" if bad else "ok",
            )
        source_details[source] = {
            **details,
            "health": health[source],
            "last_success": store.state(source)["last_success"],
            "last_error": store.state(source)["last_error"],
            "source_time": (snap or {}).get("source_time"),
        }
    return {
        "rating_diagnostics": rating_diagnostics,
        "values": values,
        "sources": source_details,
        "diagnostics": notes,
        "attribution": ATTRIBUTION,
        "computed_at": now,
        "selected_areas": {"fire_districts": list(config.districts), "local_governments": list(config.governments)},
        "research": research_status(config, store, now) if config.research_enabled else {"enabled": False, "status": "disabled"},
    }
