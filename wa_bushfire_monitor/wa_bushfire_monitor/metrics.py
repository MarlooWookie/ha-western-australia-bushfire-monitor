"""Derived local indicators with explicit unknown, stale and failed states."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .config import ATTRIBUTION, FEEDS
from .geometry import contains, distance_km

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


def derive(config, store, now):
    today = datetime.fromtimestamp(now, PERTH).date()
    point = (config.latitude, config.longitude)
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
    notes = {}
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
        if not missing and not unfamiliar:
            distances = [distance_km(point, r["point"]) for r in selected]
            for radius in config.radii_km:
                values[radius_key(radius)] = sum(d <= radius for d in distances)
            if distances:
                values["nearest_incident_km"] = round(min(distances), 2)
    if records["warnings"] is not None:
        values["warning_area"], values["warning_level"] = _warning_metrics(records["warnings"], point)
    if records["capau"] is not None:
        values["cap_warning_area"] = _cap_inside(records["capau"], point, now)
        notes["cap_expiry_anomalies"] = sum(i["expiry_anomaly"] for r in records["capau"] for i in r["infos"])
    if records["fire_danger_ratings"] is not None and config.fire_district:
        for key, day in (("fire_danger_today", today), ("fire_danger_tomorrow", today + timedelta(days=1))):
            matches = [
                r
                for r in records["fire_danger_ratings"]
                if r["date"] == day.isoformat() and r["district"].casefold() == config.fire_district.strip().casefold()
            ]
            if len(matches) == 1 and matches[0]["issued"] is not None and matches[0]["issued"] <= now + 120:
                values[key] = matches[0]["rating"]
    if records["total_fire_bans"] is not None and config.local_government:
        matches = [
            r
            for r in records["total_fire_bans"]
            if r["date"] == today.isoformat()
            and r["local_government"].casefold() == config.local_government.strip().casefold()
        ]
        if any(
            r["period"].casefold() == "all day" and r["issued"] is not None and r["issued"] <= now + 120
            for r in matches
        ):
            values["total_fire_ban"] = True
        # Absence from this positive-only feed is not proof of no ban. Partial-day
        # text and cancellation formats need samples before they can be interpreted.
    values.update({f"{source}_health": state for source, state in health.items()})
    degraded = any(v != "ok" for v in health.values()) or any(notes.values())
    values["collector_health"] = "degraded" if degraded else "ok"
    return {
        "values": values,
        "sources": {
            s: {
                "health": health[s],
                "last_success": store.state(s)["last_success"],
                "last_error": store.state(s)["last_error"],
                "source_time": (store.snapshot(s) or {}).get("source_time"),
            }
            for s in FEEDS
        },
        "diagnostics": notes,
        "attribution": ATTRIBUTION,
        "computed_at": now,
    }
