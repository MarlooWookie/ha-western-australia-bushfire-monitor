import pytest

from wa_bushfire_monitor.geometry import contains, coordinate, distance_km, parse_polygon


def test_distance():
    assert distance_km((-31, 116), (-31, 116)) == 0
    assert distance_km((-31, 116), (-32, 116)) == pytest.approx(111.195, abs=0.01)


def test_inside_outside_and_boundary():
    ring = parse_polygon("-32,115 -31,115 -31,116 -32,116 -32,115")
    assert contains((-31.5, 115.5), ring)
    assert contains((-31, 115.5), ring)
    assert contains((-32, 115), ring)
    assert not contains((-30, 115.5), ring)
    assert contains((-31.5, 115.5), list(reversed(ring)))


def test_standard_space_pairs():
    assert len(parse_polygon("-32 115 -31 115 -31 116 -32 115")) == 4


@pytest.mark.parametrize(
    "text",
    [
        "",
        "-32 115 -31",
        "-32,115 -31,115 -31,116",
        "NaN,115 -31,115 -31,116 NaN,115",
        "-32,115 -31,116 -32,116 -31,115 -32,115",
        "-32,115 -31,115 -30,115 -32,115",
    ],
)
def test_invalid_polygons(text):
    with pytest.raises((ValueError, TypeError)):
        parse_polygon(text)


@pytest.mark.parametrize("lat,lon", [(0, 0), (91, 116), (-31, 181), (float("nan"), 116), (-31, float("inf"))])
def test_invalid_points(lat, lon):
    with pytest.raises(ValueError):
        coordinate(lat, lon)
