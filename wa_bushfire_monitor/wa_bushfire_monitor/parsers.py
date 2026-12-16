"""Strict, offline parsers for formats observed from the five designated feeds.

HTML descriptions are parsed as text/structure, never rendered or executed.
Unknown shapes fail closed: they are not interpreted as an empty feed.
"""

from datetime import datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
import re

from defusedxml import ElementTree as ET

from .config import MAX_BYTES
from .geometry import coordinate, parse_polygon

CAP = "{urn:oasis:names:tc:emergency:cap:1.2}"
EDXL = "{urn:oasis:names:tc:emergency:EDXL:DE:1.0}"
GEO_NAMES = {"https://www.w3.org/2003/01/geo/wgs84_pos#", "http://www.w3.org/2003/01/geo/wgs84_pos#"}
GEORSS_NAMES = {"https://www.ogc.org/standard/georss/", "http://www.georss.org/georss"}


def timestamp(text):
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    except ValueError:
        dt = parsedate_to_datetime(text.strip())
    if dt.tzinfo is None:
        raise ValueError("Timestamp has no timezone")
    return dt.timestamp()


def clean(text):
    return " ".join((text or "").split())


def text_at(node, path):
    return clean(node.findtext(path, ""))


def extensions(node, namespaces, name):
    return [child for child in node if child.tag in {f"{{{ns}}}{name}" for ns in namespaces}]


class Blocks(HTMLParser):
    """Capture paragraph and list item text, respecting inline HTML."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.blocks = []
        self.active = None
        self.parts = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag in {"p", "li"}:
            if self.active:
                self.blocks.append((self.active, clean(" ".join(self.parts))))
            self.active, self.parts = tag, []

    def handle_endtag(self, tag):
        if tag == self.active:
            self.blocks.append((tag, clean(" ".join(self.parts))))
            self.active, self.parts = None, []

    def handle_data(self, data):
        if self.active:
            self.parts.append(data)


RATINGS = {"Catastrophic", "Extreme", "High", "Moderate", "No Rating"}


def district_name(name):
    """Normalize presentation only; never strip directional/region qualifiers."""
    value = clean(name).casefold()
    value = re.sub(r"^fire weather district\s*:\s*", "", value)
    value = re.sub(r"\s+(?:\(fire weather district\)|fire weather district)$", "", value)
    return value.strip()


class RatingParseError(ValueError):
    def __init__(self, diagnostics):
        super().__init__("Rating structure could not be validated")
        self.diagnostics = diagnostics


def _date_title(title, prefix):
    if not title.casefold().startswith(prefix.casefold()):
        raise ValueError("Unrecognised dated bulletin title")
    return datetime.strptime(title[len(prefix) :], "%B %d, %Y").date().isoformat()


def _rating_records(items):
    records = []
    for item in items:
        day = _date_title(text_at(item, "title"), "Fire Danger Ratings for ")
        issued = timestamp(text_at(item, "pubDate"))
        current = None
        found = 0
        for tag, text in Blocks(item.findtext("description", "")).blocks:
            if tag == "p":
                current = None
                match = re.fullmatch(
                    r"(Catastrophic|Extreme|High|Moderate|No|No Rating) Fire Danger Ratings have been forecast "
                    r"for the following Fire Weather Districts for (\d{1,2} [A-Za-z]+ \d{4}):",
                    text,
                    re.IGNORECASE,
                )
                if match:
                    if datetime.strptime(match[2], "%d %B %Y").date().isoformat() != day:
                        raise ValueError("Rating dates disagree")
                    current = "No Rating" if match[1].casefold() in {"no", "no rating"} else match[1].title()
                elif "fire danger ratings" in text.casefold() and "forecast for" in text.casefold():
                    raise ValueError("Unrecognised rating group")
            elif tag == "li" and current:
                if not district_name(text):
                    raise ValueError("Empty rating district")
                records.append({"date": day, "district": text, "rating": current, "issued": issued})
                found += 1
        if not found:
            raise ValueError("No recognised rating groups")
    if len({(r["date"], district_name(r["district"])) for r in records}) != len(records):
        raise ValueError("Duplicate district/date rating")
    return records


def _ban_records(items):
    records = []
    for item in items:
        day = _date_title(text_at(item, "title"), "Total Fire Ban for ")
        issued = timestamp(text_at(item, "pubDate"))
        active, found = False, 0
        for tag, text in Blocks(item.findtext("description", "")).blocks:
            if tag == "p":
                match = re.fullmatch(
                    r"A Total Fire Ban has been declared for (\d{1,2} [A-Za-z]+ \d{4}) "
                    r"for the local government districts listed below:",
                    text,
                )
                active = bool(match)
                if match and datetime.strptime(match[1], "%d %B %Y").date().isoformat() != day:
                    raise ValueError("Ban dates disagree")
            elif tag == "li" and active:
                match = re.fullmatch(r"((?:Shire|City|Town) of .+?) - (.+)", text)
                if not match:
                    raise ValueError("Unrecognised local government ban entry")
                records.append({"date": day, "local_government": match[1], "period": match[2], "issued": issued})
                found += 1
        if not found:
            raise ValueError("No recognised ban entries")
    return records


def _event_records(items, source):
    records, seen = [], set()
    for item in items:
        ident, title = text_at(item, "guid"), text_at(item, "title")
        if not ident or not title or ident in seen:
            raise ValueError("Missing or duplicate event identity")
        seen.add(ident)
        rec = {
            "id": ident,
            "title": title,
            "link": text_at(item, "link"),
            "issued": timestamp(text_at(item, "pubDate")),
            "point": None,
            "polygons": [],
            "geometry_error": False,
        }
        if source == "incidents":
            match = re.match(r"^(.+?) \(", title)
            if not match:
                raise ValueError("Unrecognised incident title")
            rec["kind"] = match[1]
        else:
            rec["kind"] = "Bushfire" if title.lower().startswith("bushfire ") else "Other"
            rec["level"] = warning_level(title)
        lat, lon = extensions(item, GEO_NAMES, "lat"), extensions(item, GEO_NAMES, "long")
        if lat and lon:
            try:
                rec["point"] = coordinate(lat[0].text, lon[0].text)
            except (ValueError, TypeError):
                rec["geometry_error"] = True
        for poly in extensions(item, GEORSS_NAMES, "polygon"):
            if clean(poly.text):
                try:
                    rec["polygons"].append(parse_polygon(poly.text))
                except (ValueError, TypeError):
                    rec["geometry_error"] = True
        records.append(rec)
    return records


def warning_level(title):
    title = title.casefold()
    for token, level in (
        ("emergency warning", "Emergency Warning"),
        ("watch and act", "Watch and Act"),
        ("advice", "Advice"),
    ):
        if token in title:
            return level
    return "Unknown"


def _cap(root):
    if root.tag != EDXL + "EDXLDistribution":
        raise ValueError("Expected EDXLDistribution containing CAP 1.2 alerts")
    built = timestamp(text_at(root, EDXL + "dateTimeSent"))
    if text_at(root, EDXL + "distributionStatus") != "Actual":
        raise ValueError("Non-actual CAP distribution")
    objects = root.findall(EDXL + "contentObject")
    alerts = []
    for obj in objects:
        nested = obj.findall(f"{EDXL}xmlContent/{EDXL}embeddedXMLContent/{CAP}alert")
        if not nested:
            raise ValueError("Unrecognised EDXL content object")
        alerts.extend(nested)
    records, seen = [], set()
    for alert in alerts:
        ident = text_at(alert, CAP + "identifier")
        sender = text_at(alert, CAP + "sender")
        if not ident or not sender or (sender, ident) in seen:
            raise ValueError("Missing or duplicate CAP identity")
        seen.add((sender, ident))
        status, kind = text_at(alert, CAP + "status"), text_at(alert, CAP + "msgType")
        if status != "Actual" or text_at(alert, CAP + "scope") != "Public":
            continue
        if kind not in {"Alert", "Update", "Cancel"}:
            raise ValueError("Unsupported CAP message type")
        refs = []
        for ref in text_at(alert, CAP + "references").split():
            parts = ref.split(",")
            if len(parts) != 3:
                raise ValueError("Malformed CAP references")
            refs.append([parts[0], parts[1]])
        sent = timestamp(text_at(alert, CAP + "sent"))
        infos = alert.findall(CAP + "info")
        if kind != "Cancel" and not infos:
            raise ValueError("CAP message has no information")
        rec = {"id": ident, "sender": sender, "issued": sent, "message_type": kind, "references": refs, "infos": []}
        for info in infos:
            polygons, circles, bad = [], [], False
            for area in info.findall(CAP + "area"):
                for poly in area.findall(CAP + "polygon"):
                    try:
                        polygons.append(parse_polygon(poly.text or ""))
                    except (ValueError, TypeError):
                        bad = True
                for circle in area.findall(CAP + "circle"):
                    try:
                        center, radius = (circle.text or "").split()
                        center = coordinate(*center.split(","))
                        radius = float(radius)
                        if not 0 <= radius <= 2000:
                            raise ValueError("Bad circle radius")
                        # Observed radius 0 is a centroid placeholder, not a warning area.
                        if radius > 0:
                            circles.append([center, radius])
                    except (ValueError, TypeError):
                        bad = True
            title = text_at(info, CAP + "headline")
            expires = timestamp(text_at(info, CAP + "expires"))
            effective = timestamp(text_at(info, CAP + "effective")) or timestamp(text_at(info, CAP + "onset")) or sent
            anomaly_reason = (
                "missing_expiry"
                if expires is None
                else "missing_issue_timestamp"
                if sent is None
                else "expiry_equals_issue"
                if expires == sent
                else "expiry_before_issue"
                if expires < sent
                else "expiry_not_after_effective"
                if effective is not None and expires <= effective
                else None
            )
            rec["infos"].append(
                {
                    "event": text_at(info, CAP + "event"),
                    "title": title,
                    "level": warning_level(title),
                    "effective": effective,
                    "expires": expires,
                    "expiry_anomaly": anomaly_reason is not None,
                    "expiry_anomaly_reason": anomaly_reason,
                    "issued_raw": text_at(alert, CAP + "sent"),
                    "expires_raw": text_at(info, CAP + "expires"),
                    "polygons": polygons,
                    "circles": circles,
                    "geometry_error": bad,
                }
            )
        records.append(rec)
    return {"source_time": built, "records": records}


def parse(source, body):
    if len(body) > MAX_BYTES:
        raise ValueError("Feed exceeds size limit")
    root = ET.fromstring(body, forbid_dtd=True)
    if source == "bom_district_fbi":
        from .bom_fbi import parse_district_forecast

        return parse_district_forecast(root)
    if source == "capau":
        return _cap(root)
    if root.tag != "rss" or root.attrib.get("version") != "2.0":
        raise ValueError("Expected RSS 2.0")
    channels = root.findall("channel")
    if len(channels) != 1 or not text_at(channels[0], "title"):
        raise ValueError("Missing RSS channel")
    channel = channels[0]
    if any(
        child.tag
        not in {
            "title",
            "link",
            "description",
            "language",
            "pubDate",
            "lastBuildDate",
            "docs",
            "generator",
            "managingEditor",
            "webMaster",
            "ttl",
            "item",
            "copyright",
            "image",
            "category",
            "cloud",
            "rating",
            "skipHours",
            "skipDays",
            "textInput",
        }
        and not child.tag.startswith("{")
        for child in channel
    ):
        raise ValueError("Unrecognised RSS channel structure")
    built = timestamp(text_at(channel, "lastBuildDate") or text_at(channel, "pubDate"))
    items = channel.findall("item")
    if source in {"warnings", "incidents"}:
        records = _event_records(items, source)
    elif source == "fire_danger_ratings":
        diagnostics = {
            "feed_items_received": len(items),
            "ratings_parsed": 0,
            "available_fire_districts": [],
            "semantic_status": "parse_error",
        }
        try:
            records = _rating_records(items)
        except (ValueError, TypeError, OverflowError) as exc:
            raise RatingParseError(diagnostics) from exc
        diagnostics.update(
            ratings_parsed=len(records),
            available_fire_districts=sorted({r["district"] for r in records}),
            semantic_status="ok" if records else "empty_feed",
        )
        return {"source_time": built, "records": records, "diagnostics": diagnostics}
    elif source == "total_fire_bans":
        records = _ban_records(items)
    else:
        raise ValueError("Unknown source")
    return {"source_time": built, "records": records}
