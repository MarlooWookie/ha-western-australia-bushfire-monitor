"""Numeric district forecasts from Bureau of Meteorology product IDW15100."""

from datetime import datetime
from zoneinfo import ZoneInfo

PERTH = ZoneInfo("Australia/Perth")


def parse_district_forecast(root):
    if root.tag != "product" or root.findtext("amoc/identifier") != "IDW15100":
        raise ValueError("Expected BOM IDW15100")
    issued = datetime.fromisoformat(root.findtext("amoc/issue-time-utc", ""))
    expires = datetime.fromisoformat(root.findtext("amoc/expiry-time", ""))
    if issued.tzinfo is None or expires.tzinfo is None or expires <= issued:
        raise ValueError("Invalid BOM issue or expiry time")
    records = []
    for area in root.findall("forecast/area[@type='fire-district']"):
        district = area.get("description", "").strip()
        for period in area.findall("forecast-period"):
            raw = period.findtext("element[@type='fire_behaviour_index']", "").strip()
            rating = period.findtext("text[@type='fire_danger']", "").strip()
            if not district or not rating or not raw.isascii() or not raw.isdecimal():
                continue
            start = datetime.fromisoformat(period.get("start-time-local", ""))
            if start.tzinfo is None:
                raise ValueError("Missing BOM forecast timezone")
            records.append({
                "district": district, "date": start.astimezone(PERTH).date().isoformat(),
                "rating": rating, "fbi": int(raw),
            })
    if not records:
        raise ValueError("No numeric district forecasts")
    return {"source_time": issued.timestamp(), "expires": expires.timestamp(), "records": records}
