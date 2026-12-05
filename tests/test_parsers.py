import pytest
from defusedxml.common import DefusedXmlException

from wa_bushfire_monitor.parsers import parse, timestamp
from conftest import fixture


def test_observed_namespace_and_coordinate_order():
    result = parse("incidents", fixture("incidents.xml"))
    assert len(result["records"]) == 3
    assert result["records"][0]["point"] == (-31, 116)
    assert result["source_time"] == timestamp("2026-12-05T04:00:00Z")


def test_legacy_georss_namespace():
    body = fixture("warnings.xml").replace(b"https://www.ogc.org/standard/georss/", b"http://www.georss.org/georss")
    assert len(parse("warnings", body)["records"][0]["polygons"]) == 1


def test_ratings_html_groups():
    records = parse("fire_danger_ratings", fixture("ratings.xml"))["records"]
    assert [(r["date"], r["district"], r["rating"]) for r in records] == [
        ("2026-12-05", "Test District", "High"),
        ("2026-12-05", "Other District", "No Rating"),
        ("2026-12-06", "Test District", "Extreme"),
    ]


def test_bans_only_read_government_list():
    records = parse("total_fire_bans", fixture("bans.xml"))["records"]
    assert [r["local_government"] for r in records] == ["Shire of Test", "City of Example"]


@pytest.mark.parametrize("source,name", [("fire_danger_ratings", "ratings.xml"), ("total_fire_bans", "bans.xml")])
def test_title_and_body_dates_must_agree(source, name):
    with pytest.raises(ValueError):
        parse(source, fixture(name).replace(b"December 5, 2026", b"December 4, 2026"))


@pytest.mark.parametrize("source,name", [("fire_danger_ratings", "ratings.xml"), ("total_fire_bans", "bans.xml")])
def test_changed_html_is_not_zero(source, name):
    body = fixture(name).replace(b"have been forecast", b"are predicted").replace(b"has been declared", b"exists")
    with pytest.raises(ValueError):
        parse(source, body)


@pytest.mark.parametrize("source", ["warnings", "incidents", "total_fire_bans", "fire_danger_ratings"])
def test_valid_empty_feed(source):
    assert parse(source, fixture("empty.xml"))["records"] == []


@pytest.mark.parametrize(
    "body",
    [
        b"<html><body>Error</body></html>",
        b"<rss version='2.0'/>",
        b"<rss version='2.0'><channel><title>x</title><entries/></channel></rss>",
    ],
)
def test_wrong_structures_rejected(body):
    with pytest.raises(ValueError):
        parse("incidents", body)


def test_xml_entities_rejected():
    with pytest.raises(DefusedXmlException):
        parse(
            "incidents",
            b'<!DOCTYPE rss [<!ENTITY x SYSTEM "file:///etc/passwd">]><rss version="2.0"><channel><title>&x;</title></channel></rss>',
        )


def test_duplicate_events_rejected():
    with pytest.raises(ValueError):
        parse("incidents", fixture("incidents.xml").replace(b"<guid>two</guid>", b"<guid>one</guid>"))


def test_bad_coordinate_is_unknown():
    record = parse("incidents", fixture("incidents.xml").replace(b"<geo:lat>-31</geo:lat>", b"<geo:lat>NaN</geo:lat>"))[
        "records"
    ][0]
    assert record["point"] is None
    assert record["geometry_error"]


def test_bad_polygon_is_incomplete():
    body = fixture("warnings.xml").replace(b"-31.1,115.9</georss:polygon>", b"-31.2,115.9</georss:polygon>")
    record = parse("warnings", body)["records"][0]
    assert record["geometry_error"] and not record["polygons"]


def test_cap_edxl_wrapper_and_zero_circle():
    rec = parse("capau", fixture("capau.xml"))["records"][0]
    assert rec["id"] == "cap1"
    assert rec["infos"][0]["circles"] == []
    assert not rec["infos"][0]["expiry_anomaly"]


def test_observed_cap_expiry_anomaly():
    rec = parse("capau", fixture("capau.xml").replace(b"18:00:00", b"11:00:00"))["records"][0]
    assert rec["infos"][0]["expiry_anomaly"]


def test_cap_unknown_envelope_not_empty():
    with pytest.raises(ValueError):
        parse("capau", b'<feed xmlns="http://www.w3.org/2005/Atom"/>')


def test_timestamp_needs_timezone():
    with pytest.raises(ValueError):
        timestamp("2026-12-05T12:00:00")
