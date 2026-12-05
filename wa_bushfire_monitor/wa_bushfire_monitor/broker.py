"""Supervisor MQTT discovery with in-memory credentials and manual compatibility."""

from dataclasses import dataclass, field, replace
import json
import logging
import os
from threading import Event
import time
import urllib.request

from .collector import NoRedirect
from .mqtt import Publisher

LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class Connection:
    host: str
    port: int
    username: str = field(default="", repr=False)
    password: str = field(default="", repr=False)
    tls: bool = False
    protocol: str = "3.1.1"

    def apply(self, config):
        return replace(
            config,
            mqtt_host=self.host,
            mqtt_port=self.port,
            mqtt_username=self.username,
            mqtt_password=self.password,
            mqtt_tls=self.tls,
        )


def supervisor_connection():
    token = os.environ.get("SUPERVISOR_TOKEN")
    if not token:
        raise ValueError("Supervisor unavailable")
    request = urllib.request.Request("http://supervisor/services/mqtt", headers={"Authorization": f"Bearer {token}"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(request, timeout=5) as response:
        raw = response.read(65537)
    if len(raw) > 65536:
        raise ValueError("Invalid MQTT service response")
    envelope = json.loads(raw)
    if not isinstance(envelope, dict) or envelope.get("result") != "ok":
        raise ValueError("MQTT service unavailable")
    data = envelope.get("data")
    if not isinstance(data, dict):
        raise ValueError("Invalid MQTT service response")
    host, port = data.get("host"), data.get("port")
    username, password = data.get("username", ""), data.get("password", "")
    tls, protocol = data.get("ssl", False), data.get("protocol", "3.1.1")
    if (
        not isinstance(host, str)
        or not host
        or len(host) > 253
        or any(c.isspace() or c in "/@?#" for c in host)
        or type(port) is not int
        or not 1 <= port <= 65535
        or not isinstance(username, str)
        or not isinstance(password, str)
        or (password and not username)
        or type(tls) is not bool
        or protocol not in ("3.1", "3.1.1")
    ):
        raise ValueError("Invalid MQTT service response")
    return Connection(host, port, username, password, tls, protocol)


def uses_supervisor(config):
    # Preserve explicitly entered settings when upgrading older installations.
    return config.mqtt_mode == "auto" and not (
        config.mqtt_username
        or config.mqtt_password
        or config.mqtt_host != "core-mosquitto"
        or config.mqtt_port != 1883
        or config.mqtt_tls
    )


class ManagedPublisher:
    def __init__(self, config, store, *, resolver=supervisor_connection, factory=Publisher, clock=time.monotonic):
        self.config, self.store = config, store
        self.resolver, self.factory, self.clock = resolver, factory, clock
        self.resync = Event()
        self.publisher = None
        self.connection = None
        self.next_attempt = 0
        self.phase = "waiting"

    def start(self):
        self.refresh()

    def refresh(self):
        if self.publisher:
            self.publisher.config = self.connection.apply(self.config)
            if self.publisher.connected.is_set():
                return
        if self.clock() < self.next_attempt:
            return
        self.next_attempt = self.clock() + 60
        try:
            connection = (
                self.resolver()
                if uses_supervisor(self.config)
                else Connection(
                    self.config.mqtt_host,
                    self.config.mqtt_port,
                    self.config.mqtt_username,
                    self.config.mqtt_password,
                    self.config.mqtt_tls,
                )
            )
            if self.publisher is None or connection != self.connection:
                self.stop()
                publisher = self.factory(connection.apply(self.config), self.store, protocol=connection.protocol)
                publisher.resync = self.resync
                publisher.start()
                self.connection, self.publisher = connection, publisher
            self.phase = "connecting"
        except (OSError, ValueError, TypeError):
            self.phase = "waiting"
            LOG.warning("MQTT setup unavailable; retrying in 60 seconds. Setup and feed collection remain available.")

    def status(self):
        automatic = uses_supervisor(self.config)
        publisher = self.publisher
        if publisher and publisher.connected.is_set():
            state = "connected"
            message = (
                "Connected automatically to Home Assistant's MQTT broker."
                if automatic
                else "Connected using your manual MQTT settings."
            )
        elif self.phase == "connecting":
            state = "connecting"
            message = (
                "Connecting to MQTT. Check that the broker is running. For manual settings, also check your login."
            )
        else:
            state = "waiting"
            message = (
                "Waiting for Home Assistant's MQTT service. Install or start Mosquitto broker; we retry automatically."
                if automatic
                else "Check your MQTT settings in the add-on Configuration tab, then save and restart."
            )
        return {"state": state, "mode": "auto" if automatic else "manual", "message": message}

    def publish(self, state):
        if self.publisher:
            self.publisher.publish(state)

    def stop(self):
        if self.publisher:
            try:
                self.publisher.stop()
            except (OSError, RuntimeError):
                LOG.warning("MQTT disconnected before shutdown was acknowledged")
            finally:
                self.publisher = None
