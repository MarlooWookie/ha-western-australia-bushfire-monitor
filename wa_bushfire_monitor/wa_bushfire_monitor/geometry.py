"""Small WA geometry helpers. Coordinates are always (latitude, longitude)."""

import math


def coordinate(lat, lon):
    a, b = float(lat), float(lon)
    if not math.isfinite(a) or not math.isfinite(b) or not (-90 <= a <= 90 and -180 <= b <= 180):
        raise ValueError("Invalid coordinate")
    if a == b == 0:
        raise ValueError("Placeholder coordinate")
    return a, b


def distance_km(a, b):
    la, lo, lb, lp = map(math.radians, (*a, *b))
    h = math.sin((lb - la) / 2) ** 2 + math.cos(la) * math.cos(lb) * math.sin((lp - lo) / 2) ** 2
    return 6371.0088 * 2 * math.asin(math.sqrt(min(1, max(0, h))))


def _cross(a, b, c):
    return (b[1] - a[1]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[1] - a[1])


def _on_segment(a, b, p):
    return abs(_cross(a, b, p)) < 1e-10 and all(
        min(a[i], b[i]) - 1e-10 <= p[i] <= max(a[i], b[i]) + 1e-10 for i in (0, 1)
    )


def parse_polygon(text):
    """Support observed comma pairs and standard GeoRSS space pairs; reject bad rings."""
    tokens = text.strip().split()
    if "," in text:
        points = [coordinate(*token.split(",")) for token in tokens]
    else:
        if len(tokens) % 2:
            raise ValueError("Odd polygon ordinate count")
        points = [coordinate(*tokens[i : i + 2]) for i in range(0, len(tokens), 2)]
    if not 4 <= len(points) <= 3000 or points[0] != points[-1] or len(set(points)) < 3:
        raise ValueError("Polygon must be a closed ring")
    if max(p[1] for p in points) - min(p[1] for p in points) > 180:
        raise ValueError("Dateline polygons are unsupported")
    area = sum(a[1] * b[0] - b[1] * a[0] for a, b in zip(points, points[1:]))
    if abs(area) < 1e-12:
        raise ValueError("Degenerate polygon")
    # Reject self-intersection and touching non-adjacent edges rather than guess.
    edges = list(zip(points, points[1:]))
    for i, (a, b) in enumerate(edges):
        if a == b:
            raise ValueError("Duplicate polygon vertex")
        for j in range(i + 2, len(edges)):
            if i == 0 and j == len(edges) - 1:
                continue
            c, d = edges[j]
            if (_cross(a, b, c) * _cross(a, b, d) < 0 and _cross(c, d, a) * _cross(c, d, b) < 0) or any(
                (_on_segment(a, b, c), _on_segment(a, b, d), _on_segment(c, d, a), _on_segment(c, d, b))
            ):
                raise ValueError("Self-intersecting polygon")
    return points


def contains(point, ring):
    """Boundary points count as inside. Rings are validated before storage."""
    y, x = point
    inside = False
    for a, b in zip(ring, ring[1:]):
        if _on_segment(a, b, point):
            return True
        if (a[0] > y) != (b[0] > y):
            crossing = a[1] + (y - a[0]) * (b[1] - a[1]) / (b[0] - a[0])
            if x < crossing:
                inside = not inside
    return inside
