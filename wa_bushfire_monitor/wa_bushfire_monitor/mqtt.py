"""MQTT discovery with per-entity availability and expiring, non-retained state."""

import json
import logging
from threading import Event

import paho.mqtt.client as mqtt

from . import __version__
from .config import FEEDS
from .metrics import radius_key, area_key

LOG = logging.getLogger(__name__)


def entities(config):
    definitions = {
        "nearest_incident_km": ("Nearest listed incident", "sensor", "km"),
        "warning_area": ("Inside listed bushfire warning area", "binary_sensor", None),
        "warning_level": ("Listed bushfire warning level", "sensor", None),
        "cap_warning_area": ("Inside CAP bushfire warning area", "binary_sensor", None),
        "fire_danger_today": ("Fire danger today (single district)", "sensor", None),
        "fire_danger_tomorrow": ("Fire danger tomorrow (single district)", "sensor", None),
        "total_fire_ban": ("Total fire ban in selected councils", "binary_sensor", None),
        "collector_health": ("Collector health", "sensor", None),
    }
    if config.research_enabled:
        definitions.update(
            research_collection_status=("Research collection status", "sensor", None),
            research_last_success=("Research last success", "sensor", None),
            research_days_collected=("Research days collected", "sensor", "d"),
            research_missing_days=("Research missing days", "sensor", "d"),
            research_completeness=("Research completeness", "sensor", "%"),
            research_max_fbi=("Research maximum FBI", "sensor", None),
            research_database_size=("Research database size", "sensor", "B"),
            research_last_backup=("Research last backup", "sensor", None),
        )
    definitions.update(
        {radius_key(r): (f"Listed incidents within {r:g} km", "sensor", "incidents") for r in config.radii_km}
    )
    definitions.update({f"{s}_health": (f"{s.replace('_', ' ').title()} feed health", "sensor", None) for s in FEEDS})
    for district in config.districts:
        for day in ("today", "tomorrow"):
            definitions[area_key("district", district) + "_" + day] = (f"{district} fire danger {day}", "sensor", None)
    for government in config.governments:
        definitions[area_key("government", government) + "_ban"] = (
            f"{government} total fire ban",
            "binary_sensor",
            None,
        )
    return definitions


def card_metadata(config):
    """Stable presentation hints: cards need neither entity-name guessing nor registry access."""
    result = {
        "nearest_incident_km": {"kind": "nearest-incident", "label": "Reported incident"},
        "warning_level": {"kind": "bushfire-warning", "label": "At your location"},
        "collector_health": {"kind": "feed-health", "label": "All feeds", "preferred": "yes"},
        "total_fire_ban": {"kind": "fire-ban", "label": "Selected councils", "legacy": "yes"},
    }
    for source, label in {
        "warnings": "Warnings",
        "incidents": "Incidents",
        "total_fire_bans": "Fire bans",
        "fire_danger_ratings": "Fire danger",
        "capau": "CAP warnings",
    }.items():
        result[source + "_health"] = {"kind": "feed-health", "label": label}
    for radius in config.radii_km:
        result[radius_key(radius)] = {"kind": "nearby-incidents", "label": f"Within {radius:g} km"}
    for district in config.districts:
        for day in ("today", "tomorrow"):
            meta = {"kind": "fire-danger", "label": district, "period": day.title()}
            result[area_key("district", district) + "_" + day] = meta
            if len(config.districts) == 1:
                result["fire_danger_" + day] = {**meta, "legacy": "yes"}
    for government in config.governments:
        result[area_key("government", government) + "_ban"] = {"kind": "fire-ban", "label": government}
    return {
        key: {**meta, "instance": config.instance_id, "location": config.location_name} for key, meta in result.items()
    }


def discovery(config):
    base = f"wa_bushfire/{config.instance_id}"
    result = {}
    hints = card_metadata(config)
    for key, (name, component, unit) in entities(config).items():
        payload = {
            "name": name,
            "unique_id": f"{config.instance_id}_{key}",
            "state_topic": f"{base}/state",
            "value_template": "{% set v = value_json.get('values', {}).get('" + key + "') %}"
            "{{ v if v is not none and (v is not string or v | trim != '') else 'unknown' }}",
            "availability": [{"topic": f"{base}/availability"}, {"topic": f"{base}/{key}/availability"}],
            "availability_mode": "all",
            "expire_after": 120,
            "device": {
                "identifiers": [config.instance_id],
                "name": config.location_name,
                "manufacturer": "Western Australia Bushfire Monitor community",
                "model": "Emergency WA feed monitor",
                "sw_version": __version__,
            },
            "origin": {"name": "Western Australia Bushfire Monitor", "sw_version": __version__},
            "json_attributes_topic": f"{base}/attributes",
        }
        if component == "binary_sensor":
            payload.update(payload_on="ON", payload_off="OFF")
            payload["value_template"] = (
                "{% set v = value_json.get('values', {}).get('" + key + "') %}"
                "{{ 'ON' if v is sameas true else 'OFF' if v is sameas false else 'unknown' }}"
            )
        if key.startswith("district_") or key in {"fire_danger_today", "fire_danger_tomorrow"}:
            payload["json_attributes_template"] = (
                "{% set detail = value_json.get('rating_diagnostics', {}).get('" + key + "', {}) %}"
                "{{ dict(value_json, **detail) | tojson }}"
            )
        if key in hints:
            # Literal JSON strings are safe in Jinja; no user text is executable template code.
            hint = json.dumps(hints[key], ensure_ascii=True)
            payload["json_attributes_template"] = (
                "{% set detail = value_json.get('rating_diagnostics', {}).get('" + key + "', {}) %}"
                "{{ dict(dict(value_json, **detail), bushfire_card=" + hint + ") | tojson }}"
            )
        if unit:
            # MQTT numeric sensors require the literal None sentinel for unknown.
            payload["value_template"] = payload["value_template"].replace("else 'unknown'", "else 'None'")
            payload["unit_of_measurement"] = unit
        if key.endswith("health") or key == "cap_warning_area" or key.startswith("research_"):
            payload["entity_category"] = "diagnostic"
        result[f"{config.discovery_prefix}/{component}/{config.instance_id}/{key}/config"] = payload
    return result


class Publisher:
    def __init__(self, config, store, *, protocol="3.1.1"):
        self.config, self.store = config, store
        self.base = f"wa_bushfire/{config.instance_id}"
        self.connected, self.resync = Event(), Event()
        self.client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"{config.instance_id}_collector",
            protocol=mqtt.MQTTv31 if protocol == "3.1" else mqtt.MQTTv311,
        )
        self.client.max_queued_messages_set(200)
        self.client.reconnect_delay_set(min_delay=5, max_delay=120)
        if config.mqtt_username:
            self.client.username_pw_set(config.mqtt_username, config.mqtt_password)
        if config.mqtt_tls:
            self.client.tls_set()  # OS trust store; certificate and hostname verification stay enabled.
        self.client.will_set(f"{self.base}/availability", "offline", qos=1, retain=True)
        self.client.on_connect = self._connect
        self.client.on_disconnect = self._disconnect
        self.client.on_message = self._message

    def _connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            LOG.warning("MQTT connection rejected")
            return
        client.subscribe(f"{self.config.discovery_prefix}/status", qos=1)
        self.connected.set()
        self.resync.set()

    def _disconnect(self, client, userdata, flags, reason_code, properties):
        self.connected.clear()

    def _message(self, client, userdata, message):
        if message.payload == b"online":
            self.resync.set()

    def start(self):
        self.client.connect_async(self.config.mqtt_host, self.config.mqtt_port, keepalive=30)
        self.client.loop_start()

    def _send(self, topic, payload, retain=False):
        info = self.client.publish(topic, payload, qos=1, retain=retain)
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            raise ConnectionError("MQTT publish not queued")
        info.wait_for_publish(timeout=5)
        if not info.is_published():
            raise ConnectionError("MQTT publish not acknowledged")

    def publish(self, state):
        if not self.connected.is_set():
            return
        # Fail closed even if an upstream/legacy snapshot supplies blank strings.
        state = {
            **state,
            "values": {
                key: None if isinstance(value, str) and not value.strip() else value
                for key, value in state["values"].items()
            },
        }
        try:
            if self.resync.is_set():
                self._send(f"{self.base}/availability", "offline", True)
                configs = discovery(self.config)
                previous = self.store.metadata("mqtt_discovery") or {"topics": [], "base": self.base}
                if previous["base"] != self.base:
                    self._send(previous["base"] + "/availability", "offline", True)
                for topic in set(previous["topics"]) - set(configs):
                    self._send(topic, "", True)
                for topic, payload in configs.items():
                    self._send(topic, json.dumps(payload), True)
                self.store.metadata("mqtt_discovery", {"topics": list(configs), "base": self.base})
                self.resync.clear()
            for key, value in state["values"].items():
                self._send(f"{self.base}/{key}/availability", "offline" if value is None else "online", True)
            self._send(f"{self.base}/attributes", json.dumps({k: v for k, v in state.items() if k != "values"}))
            self._send(f"{self.base}/state", json.dumps(state, allow_nan=False))
            self._send(f"{self.base}/availability", "online", True)
        except (ConnectionError, RuntimeError, ValueError):
            LOG.warning("MQTT publish incomplete; discovery will retry on the next cycle")
            self.resync.set()

    def stop(self):
        try:
            if self.connected.is_set():
                self._send(f"{self.base}/availability", "offline", True)
        finally:
            self.client.disconnect()
            self.client.loop_stop()
