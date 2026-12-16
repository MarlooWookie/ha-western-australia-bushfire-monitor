from dataclasses import asdict, replace
from http.client import HTTPConnection
import json
import threading
from unittest.mock import patch

import pytest

from conftest import NOW, populate
from wa_bushfire_monitor.config import Config
from wa_bushfire_monitor.metrics import area_key, derive
from wa_bushfire_monitor.mqtt import discovery
from wa_bushfire_monitor.settings import Settings, home_location, site_values
from wa_bushfire_monitor.web import area_catalog, make_server


@pytest.fixture
def settings(config, tmp_path):
    options = tmp_path / "options.json"
    options.write_text(json.dumps(asdict(replace(config, mqtt_password="DO-NOT-EXPOSE"))))
    return Settings(options, tmp_path / "site.json")


def test_legacy_migration_and_explicit_clear(settings):
    assert site_values(settings.current())["fire_districts"] == ["Test District"]
    data = {"latitude": -31.5, "longitude": 116.1, "fire_districts": [], "local_governments": []}
    settings.save(data)
    assert settings.current().districts == ()
    assert settings.current().governments == ()
    assert "DO-NOT-EXPOSE" not in settings.site_path.read_text()
    assert "DO-NOT-EXPOSE" in settings.options_path.read_text()
    reloaded = Settings(settings.options_path, settings.site_path)
    assert reloaded.current().districts == ()
    assert reloaded.current().latitude == -31.5
    assert settings.site_path.stat().st_mode & 0o777 == 0o600


def test_incident_distances_persist_and_reject_invalid_values(settings):
    data = site_values(settings.current())
    assert settings.save(data | {"radii_km": [20]})["radii_km"] == [20]
    assert Settings(settings.options_path, settings.site_path).current().radii_km == (20,)
    with pytest.raises(ValueError):
        settings.save(data | {"radii_km": [0]})
    assert settings.current().radii_km == (20,)


def test_invalid_save_keeps_previous_config(settings):
    before = settings.current()
    with pytest.raises(ValueError):
        settings.save(site_values(before) | {"latitude": 200})
    assert settings.current() == before
    assert not settings.site_path.exists()
    with pytest.raises(ValueError):
        settings.save(site_values(before) | {"mqtt_password": "injected"})


@pytest.mark.parametrize(
    "changes",
    [
        {"latitude": -31},
        {"fire_districts": "string"},
        {"fire_districts": ["A", "a"]},
        {"local_governments": [""]},
        {"fire_districts": list(map(str, range(31)))},
    ],
)
def test_invalid_setup(changes):
    with pytest.raises(ValueError):
        Config.from_dict(changes, allow_unconfigured=True)


def test_multi_area_metrics_and_stable_entity_ids(config, store):
    populate(store)
    config = replace(
        config,
        fire_districts=("Test District", "Other District", "Missing District"),
        local_governments=("Shire of Test", "City of Example", "Unknown Council"),
    )
    values = derive(config, store, NOW)["values"]
    assert values[area_key("district", "Test District") + "_today"] == "High"
    assert values[area_key("district", "Other District") + "_today"] == "No Rating"
    assert values[area_key("district", "Missing District") + "_today"] is None
    assert values["fire_danger_today"] is None  # No undisclosed aggregate of different areas.
    assert values[area_key("government", "Shire of Test") + "_ban"] is True
    assert values[area_key("government", "Unknown Council") + "_ban"] is None
    assert values["total_fire_ban"] is True
    assert set(discovery(config)) == set(
        discovery(replace(config, fire_districts=tuple(reversed(config.fire_districts))))
    )
    assert len(set(discovery(config)) - set(discovery(replace(config, fire_districts=("Test District",))))) == 4


def test_unconfigured_location_does_not_claim_zero(config, store):
    populate(store)
    values = derive(replace(config, latitude=None, longitude=None), store, NOW)["values"]
    assert values["incidents_within_5km"] is None
    assert values["warning_area"] is None
    assert values["cap_warning_area"] is None
    assert values["fire_danger_today"] == "High"
    assert values["collector_health"] == "degraded"


def test_catalog_is_offline_and_preserves_saved_names(config, store):
    catalog = area_catalog(store.path, config)
    assert len(catalog["local_governments"]) >= 139
    assert "City of Kalamunda" in catalog["local_governments"]
    assert "Shire of Mundaring" in catalog["local_governments"]
    assert "Swan Inland North" in catalog["fire_districts"]
    assert "Test District" in catalog["fire_districts"]


def test_home_location_uses_only_internal_api_and_redacts_token(monkeypatch):
    monkeypatch.setenv("SUPERVISOR_TOKEN", "DO-NOT-EXPOSE")

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, limit):
            return b'{"latitude":-31,"longitude":116,"location_name":"Home","secret":"hidden"}'

    class Opener:
        def open(self, request, timeout):
            assert request.full_url == "http://supervisor/core/api/config"
            assert request.get_header("Authorization") == "Bearer DO-NOT-EXPOSE"
            return Response()

    with patch("wa_bushfire_monitor.settings.urllib.request.build_opener", return_value=Opener()):
        assert home_location() == {"latitude": -31, "longitude": 116, "name": "Home"}


@pytest.fixture
def server(settings, store):
    srv = make_server(
        settings,
        store.path,
        address=("127.0.0.1", 0),
        allowed_peers={"127.0.0.1"},
        location_reader=lambda: {"latitude": -31, "longitude": 116, "name": "Test home"},
        card_status=lambda: {"state": "installed", "message": "Cards installed."},
        connection_status=lambda: {"state": "connected", "mode": "auto", "message": "Connected automatically."},
        research_status=lambda: {"enabled": True, "status": "ok", "days_collected": 3},
    )
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield srv
    srv.shutdown()
    srv.server_close()
    thread.join()


def request(server, method, path, data=None, headers=None):
    conn = HTTPConnection(*server.server_address)
    conn.request(method, path, json.dumps(data) if data is not None else None, headers or {})
    response = conn.getresponse()
    result = response.status, response.read(), dict(response.getheaders())
    conn.close()
    return result


@pytest.mark.parametrize("extension", ["csv", "json"])
def test_history_attachment(server, store, extension):
    with store.db:
        store.db.executemany(
            "INSERT INTO snapshots(id,source,fetched_at,sha256,payload) VALUES(?,?,?,?,?)",
            [(i, "warnings", i, "hash", '{"records": []}') for i in (1, 2)],
        )
    path = f"/api/history.{extension}?source=warnings&id=1"
    assert request(server, "GET", path)[0] == 403
    headers = {"X-Remote-User-Id": "test-user"}
    status, body, response_headers = request(server, "GET", path, headers=headers)
    assert status == 200
    assert response_headers["Content-Disposition"] == f'attachment; filename="bushfire-warnings-snapshots.{extension}"'
    if extension == "json":
        assert [entry["id"] for entry in json.loads(body)["snapshots"]] == [1]
    else:
        assert body.decode().splitlines() == [
            "snapshot_id,retrieved_at_utc,record_count", "1,1970-01-01T00:00:01+00:00,0"
        ]
    assert request(server, "GET", path + "&id=99", headers=headers)[0] == 404


def test_http_advanced_settings_password_is_write_only(server, settings):
    path = "/api/advanced"
    headers = {"X-Remote-User-Id": "test-user"}
    assert request(server, "GET", path)[0] == 403
    status, body, _ = request(server, "GET", path, headers=headers)
    assert status == 200 and b"DO-NOT-EXPOSE" not in body
    assert "mqtt_password" not in json.loads(body)
    data = {"mqtt_mode": "manual", "mqtt_host": "test-broker", "mqtt_password": "NEW-TEST-PASSWORD"}
    assert request(server, "POST", path, data, headers)[0] == 403
    headers |= {"X-CSRF-Token": json.loads(body)["csrf"], "Content-Type": "application/json"}
    status, body, _ = request(server, "POST", path, data, headers)
    assert status == 200 and b"NEW-TEST-PASSWORD" not in body
    assert settings.current().mqtt_host != "test-broker"
    settings.save(site_values(settings.current()) | {"radii_km": [20]})
    restarted = Settings(settings.options_path, settings.site_path)
    assert restarted.current().mqtt_host == "test-broker"
    assert restarted.current().mqtt_password == "NEW-TEST-PASSWORD"
    assert restarted.current().radii_km == (20,)
    assert "mqtt_password" not in restarted.advanced_values()


def test_http_read_save_and_csrf(server, settings):
    headers = {"X-Remote-User-Id": "test-user"}
    status, raw, response_headers = request(server, "GET", "/api/settings", headers=headers)
    assert status == 200 and b"DO-NOT-EXPOSE" not in raw
    assert response_headers["Cache-Control"] == "no-store"
    token = json.loads(raw)["csrf"]
    data = site_values(settings.current()) | {"fire_districts": ["Swan Inland North", "Swan Coastal North"]}
    assert request(server, "POST", "/api/settings", data, headers)[0] == 403
    headers |= {"X-CSRF-Token": token, "Content-Type": "application/json"}
    assert request(server, "POST", "/api/settings", data, headers)[0] == 200
    assert settings.current().districts == ("Swan Inland North", "Swan Coastal North")
    assert request(server, "POST", "/api/settings", data | {"latitude": 999}, headers)[0] == 400
    assert request(server, "GET", "/api/home-location", headers=headers)[0] == 200
    status, body, _ = request(server, "GET", "/api/connection", headers=headers)
    assert status == 200 and json.loads(body)["state"] == "connected"
    assert b"DO-NOT-EXPOSE" not in body
    status, body, _ = request(server, "GET", "/api/cards", headers=headers)
    assert status == 200 and json.loads(body)["state"] == "installed"
    status, body, _ = request(server, "GET", "/api/research", headers=headers)
    assert status == 200 and json.loads(body)["days_collected"] == 3


def test_http_requires_identity_and_allowlisted_path(server):
    assert request(server, "GET", "/api/settings")[0] == 403
    assert request(server, "GET", "/api/home-location")[0] == 403
    assert request(server, "GET", "/api/connection")[0] == 403
    assert request(server, "GET", "/api/cards")[0] == 403
    assert request(server, "GET", "/api/research")[0] == 403
    assert request(server, "GET", "/../../options.json")[0] == 404
    status, body, headers = request(server, "GET", "/")
    assert status == 200
    assert b"Use Home Assistant location" in body
    assert "script-src 'self'" in headers["Content-Security-Policy"]


def test_direct_connections_denied(settings, store):
    server = make_server(settings, store.path, address=("127.0.0.1", 0))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        # Spoofing forwarded headers cannot replace the actual peer check.
        assert (
            request(
                server, "GET", "/api/settings", headers={"X-Remote-User-Id": "admin", "X-Forwarded-For": "172.30.32.2"}
            )[0]
            == 403
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
