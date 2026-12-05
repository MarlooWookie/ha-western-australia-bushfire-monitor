"""Run inside the built image on an isolated network with host 'broker'.

No real feeds are requested. See docs/DEVELOPMENT.md for invocation.
"""

from dataclasses import asdict, replace
import json
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import time

import paho.mqtt.client as mqtt

from wa_bushfire_monitor.config import Config
from wa_bushfire_monitor.metrics import derive
from wa_bushfire_monitor.mqtt import Publisher, discovery
from wa_bushfire_monitor.storage import Store


def wait(predicate, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if predicate():
            return
        time.sleep(0.05)
    raise AssertionError("Timed out waiting for MQTT condition")


def main():
    messages = queue.Queue()
    listener = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="smoke_listener")
    listener.on_message = lambda c, u, m: messages.put((m.topic, m.payload, m.retain))
    listener.connect("broker")
    listener.subscribe("#", qos=1)
    listener.loop_start()
    observed = []

    def received(topic, payload=None):
        while not messages.empty():
            observed.append(messages.get_nowait())
        return any(t == topic and (payload is None or p == payload) for t, p, _ in observed)

    def discard_messages():
        observed.clear()
        while not messages.empty():
            messages.get_nowait()

    try:
        with tempfile.TemporaryDirectory() as directory:
            config = Config.from_dict(
                {"latitude": -31, "longitude": 116, "mqtt_host": "broker", "instance_id": "smoke"}
            )
            store = Store(Path(directory) / "monitor.sqlite3")
            publisher = Publisher(config, store)
            publisher.start()
            wait(publisher.connected.is_set)
            publisher.publish(derive(config, store, time.time()))
            wait(lambda: received("wa_bushfire/smoke/availability", b"online"))
            assert received("wa_bushfire/smoke/total_fire_ban/availability", b"offline")
            for topic in discovery(config):
                assert received(topic)
            state = next(json.loads(p) for t, p, _ in observed if t == "wa_bushfire/smoke/state")
            assert state["values"]["incidents_within_5km"] is None
            listener.publish("homeassistant/status", "online", qos=1).wait_for_publish()
            wait(publisher.resync.is_set)
            publisher.publish(derive(config, store, time.time()))
            assert not publisher.resync.is_set()
            # Live setup changes add per-area entities without restarting MQTT.
            before = config
            config = replace(
                config,
                fire_districts=("Swan Inland North", "Swan Coastal North"),
                local_governments=("Shire of Mundaring", "City of Kalamunda"),
            )
            publisher.config = config
            publisher.resync.set()
            publisher.publish(derive(config, store, time.time()))
            for topic in set(discovery(config)) - set(discovery(before)):
                wait(lambda: received(topic))
            # A duplicate client ID makes the broker disconnect the publisher.
            # It must reconnect and rediscover without replacing the Publisher.
            duplicate = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="smoke_collector")
            duplicate.connect("broker")
            duplicate.loop_start()
            wait(lambda: not publisher.connected.is_set())
            duplicate.disconnect()
            duplicate.loop_stop()
            wait(publisher.connected.is_set, seconds=20)
            assert publisher.resync.is_set()
            publisher.publish(derive(config, store, time.time()))
            discard_messages()
            publisher.stop()
            wait(lambda: received("wa_bushfire/smoke/availability", b"offline"))

            # Reconfigure radii and confirm obsolete retained discovery is removed.
            config2 = replace(
                config,
                radii_km=(5,),
                fire_districts=("Swan Inland North",),
                local_governments=("Shire of Mundaring",),
            )
            publisher = Publisher(config2, store)
            publisher.start()
            wait(publisher.connected.is_set)
            publisher.publish(derive(config2, store, time.time()))
            deleted = set(discovery(config)) - set(discovery(config2))
            for topic in deleted:
                wait(lambda: received(topic, b""))
            publisher.stop()
            store.close()

            # A newly subscribing HA instance must not receive old state as retained.
            late_messages = []
            late = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="late_listener")
            late.on_message = lambda c, u, m: late_messages.append((m.topic, m.payload))
            late.connect("broker")
            late.subscribe("wa_bushfire/smoke/#", qos=1)
            late.loop_start()
            wait(lambda: any(t.endswith("/availability") for t, _ in late_messages))
            time.sleep(0.2)
            assert not any(t.endswith("/state") for t, _ in late_messages)
            late.disconnect()
            late.loop_stop()

            # Exercise the actual service entry point during its cooldown: zero HTTP requests.
            options = Path(directory) / "options.json"
            options.write_text(json.dumps(asdict(replace(config, instance_id="service_smoke"))))
            database = Path(directory) / "service.sqlite3"
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "wa_bushfire_monitor",
                    "run",
                    "--options",
                    str(options),
                    "--database",
                    str(database),
                ]
            )
            try:
                wait(lambda: received("wa_bushfire/service_smoke/availability", b"online"))
                process.terminate()
                assert process.wait(timeout=15) == 0
                check = Store(database)
                assert check.db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0] == 0
                check.close()
                assert (Path(directory) / "status.json").exists()
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()

            # Abrupt service death must trigger the retained Last Will.
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "wa_bushfire_monitor",
                    "run",
                    "--options",
                    str(options),
                    "--database",
                    str(database),
                ]
            )
            try:
                observed.clear()
                while not messages.empty():
                    messages.get_nowait()
                wait(lambda: received("wa_bushfire/service_smoke/availability", b"online"))
                discard_messages()
                process.kill()
                process.wait()
                wait(lambda: received("wa_bushfire/service_smoke/availability", b"offline"))
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
    finally:
        listener.disconnect()
        listener.loop_stop()
    print(
        "MQTT discovery, availability, HA birth, automatic reconnect, discovery cleanup, non-retained state, service startup/shutdown and Last Will passed"
    )


if __name__ == "__main__":
    main()
