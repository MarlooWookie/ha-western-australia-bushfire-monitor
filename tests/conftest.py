from pathlib import Path

import pytest

from wa_bushfire_monitor.config import Config
from wa_bushfire_monitor.parsers import parse, timestamp
from wa_bushfire_monitor.storage import Store

FIXTURES = Path(__file__).parent / "fixtures"
NOW = timestamp("2026-12-05T12:05:00+08:00")


@pytest.fixture
def config():
    return Config.from_dict(
        {"latitude": -31, "longitude": 116, "fire_district": "Test District", "local_government": "Shire of Test"}
    )


@pytest.fixture
def store(tmp_path):
    database = Store(tmp_path / "test.sqlite3")
    yield database
    database.close()


def fixture(name):
    return (FIXTURES / name).read_bytes()


def ingest(store, source, name, now=NOW, body=None):
    body = body if body is not None else fixture(name)
    attempt = store.reserve(source, now)
    assert attempt
    store.finish(attempt, source, now, 600, payload=parse(source, body), body=body, status=200)


def populate(store):
    for source, name in (
        ("incidents", "incidents.xml"),
        ("warnings", "warnings.xml"),
        ("capau", "capau.xml"),
        ("fire_danger_ratings", "ratings.xml"),
        ("total_fire_bans", "bans.xml"),
    ):
        ingest(store, source, name)
