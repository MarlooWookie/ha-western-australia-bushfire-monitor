from dataclasses import replace
import json
from threading import Event
from unittest.mock import Mock, patch

import pytest

from wa_bushfire_monitor.broker import Connection, ManagedPublisher, supervisor_connection, uses_supervisor


def response(payload):
    result = Mock()
    result.__enter__ = Mock(return_value=result)
    result.__exit__ = Mock(return_value=None)
    result.read.return_value = json.dumps(payload).encode()
    return result


def test_supervisor_request_and_private_credentials(monkeypatch, config):
    monkeypatch.setenv("SUPERVISOR_TOKEN", "TOKEN-PRIVATE")
    data = {
        "host": "core-mosquitto",
        "port": 8883,
        "ssl": True,
        "username": "managed-user",
        "password": "PRIVATE-PASSWORD",
        "protocol": "3.1",
    }
    with patch("wa_bushfire_monitor.broker.urllib.request.build_opener") as build:
        build.return_value.open.return_value = response({"result": "ok", "data": data})
        connection = supervisor_connection()
        req = build.return_value.open.call_args.args[0]
        assert req.full_url == "http://supervisor/services/mqtt"
        assert req.get_header("Authorization") == "Bearer TOKEN-PRIVATE"
        assert build.return_value.open.call_args.kwargs["timeout"] == 5
        assert build.return_value.open.return_value.read.call_args.args == (65537,)
        assert build.call_args.args[0].proxies == {}
        assert type(build.call_args.args[1]).__name__ == "NoRedirect"
    assert connection.tls and connection.protocol == "3.1"
    assert connection.apply(config).mqtt_password == "PRIVATE-PASSWORD"
    assert "PRIVATE-PASSWORD" not in repr(connection)
    assert config.mqtt_password == ""


@pytest.mark.parametrize(
    "payload",
    [
        [],
        {"result": "error", "message": "private"},
        {"result": "ok", "data": None},
        {"result": "ok", "data": {"host": "broker", "port": True}},
        {"result": "ok", "data": {"host": "http://broker", "port": 1883}},
        {"result": "ok", "data": {"host": "broker", "port": 1883, "ssl": "false"}},
        {"result": "ok", "data": {"host": "broker", "port": 1883, "protocol": "5"}},
        {"result": "ok", "data": {"host": "broker", "port": 1883, "password": "secret"}},
    ],
)
def test_invalid_service_response_does_not_fall_back(monkeypatch, payload):
    monkeypatch.setenv("SUPERVISOR_TOKEN", "test")
    with patch("wa_bushfire_monitor.broker.urllib.request.build_opener") as build:
        build.return_value.open.return_value = response(payload)
        with pytest.raises(ValueError):
            supervisor_connection()


def test_no_token_and_oversized_response(monkeypatch):
    monkeypatch.delenv("SUPERVISOR_TOKEN", raising=False)
    with patch("wa_bushfire_monitor.broker.urllib.request.build_opener") as build:
        with pytest.raises(ValueError):
            supervisor_connection()
        build.assert_not_called()
        monkeypatch.setenv("SUPERVISOR_TOKEN", "test")
        result = response({})
        result.read.return_value = b" " * 65537
        build.return_value.open.return_value = result
        with pytest.raises(ValueError):
            supervisor_connection()


@pytest.mark.parametrize(
    "override",
    [
        {"mqtt_mode": "manual"},
        {"mqtt_username": "existing"},
        {"mqtt_password": "existing"},
        {"mqtt_host": "other-broker"},
        {"mqtt_port": 8883},
        {"mqtt_tls": True},
    ],
)
def test_existing_settings_are_preserved(config, store, override):
    config = replace(config, **override)
    resolver = Mock(side_effect=AssertionError("Should not request Supervisor"))
    factory = Mock()
    factory.return_value.connected = Event()
    managed = ManagedPublisher(config, store, resolver=resolver, factory=factory)
    managed.start()
    assert not uses_supervisor(config)
    assert factory.call_args.args[0] == config
    assert managed.status()["mode"] == "manual"
    resolver.assert_not_called()
    managed.stop()


def test_wait_retry_rotation_and_live_site_update(config, store, caplog):
    ticks = [0]
    first = Connection("broker", 1883, "test-user", "FIRST-PRIVATE")
    second = replace(first, password="SECOND-PRIVATE")
    resolver = Mock(side_effect=[OSError("SECRET-ERROR"), first, second])
    factory = Mock()
    clients = []

    def create(config, store, **kwargs):
        client = Mock(config=config, connected=Event())
        clients.append(client)
        return client

    factory.side_effect = create
    managed = ManagedPublisher(config, store, resolver=resolver, factory=factory, clock=lambda: ticks[0])
    managed.start()
    assert managed.status()["state"] == "waiting"
    factory.assert_not_called()
    ticks[0] = 59
    managed.refresh()
    assert resolver.call_count == 1
    ticks[0] = 60
    managed.refresh()
    clients[0].connected.set()
    assert managed.status()["state"] == "connected"
    assert clients[0].config.mqtt_password == "FIRST-PRIVATE"
    managed.config = replace(config, fire_districts=("Swan Inland North",))
    ticks[0] = 120
    managed.refresh()
    assert clients[0].config.districts == ("Swan Inland North",)
    assert clients[0].config.mqtt_password == "FIRST-PRIVATE"
    assert resolver.call_count == 2  # No service polling while connected.
    clients[0].connected.clear()
    managed.refresh()
    clients[0].stop.assert_called_once()
    assert clients[1].config.mqtt_password == "SECOND-PRIVATE"
    assert clients[1].resync is managed.resync
    managed.publish({"values": {}})
    clients[1].publish.assert_called_once_with({"values": {}})
    assert all(
        secret not in json.dumps(managed.status()) + caplog.text
        for secret in ("SECRET-ERROR", "FIRST-PRIVATE", "SECOND-PRIVATE")
    )
    managed.stop()
    clients[1].stop.assert_called_once()
    assert managed.publisher is None


def test_default_service_mode_and_invalid_mode(config):
    assert uses_supervisor(config)
    from wa_bushfire_monitor.config import Config

    with pytest.raises(ValueError):
        Config.from_dict({"mqtt_mode": "unexpected"}, allow_unconfigured=True)
