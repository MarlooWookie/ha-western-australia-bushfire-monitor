"""Real broker + rendered discovery templates, offline observed rating fixture."""

import json
from pathlib import Path
from threading import Event
import tempfile
import paho.mqtt.client as mqtt
from jinja2 import Environment
from wa_bushfire_monitor.collector import Collector, Response
from wa_bushfire_monitor.config import Config
from wa_bushfire_monitor.metrics import derive
from wa_bushfire_monitor.mqtt import Publisher
from wa_bushfire_monitor.parsers import timestamp
from wa_bushfire_monitor.storage import Store


def main():
    received = {}
    connected = Event()
    delivered = Event()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    def on_connect(c, *_):
        c.subscribe("#", qos=1)

    def on_message(c, u, m):
        received[m.topic] = m.payload
        if m.topic == "wa_bushfire/rating_test/availability" and m.payload == b"online":
            delivered.set()

    client.on_connect = on_connect
    client.on_subscribe = lambda *_: connected.set()
    client.on_message = on_message
    client.connect("broker")
    client.loop_start()
    try:
        assert connected.wait(10)
        with tempfile.TemporaryDirectory() as directory:
            config = Config(
                instance_id="rating_test",
                mqtt_host="broker",
                mqtt_mode="manual",
                fire_districts=("Swan Inland North", "Swan Inland South", "Perth Inner"),
            )
            store = Store(Path(directory) / "test.sqlite3")
            publisher = Publisher(config, store)
            try:
                body = (Path(__file__).parent / "fixtures/ratings_observed_2026_12_06.xml").read_bytes()
                now = timestamp("2026-12-06T14:14:00+08:00")
                Collector(config, store, transport=lambda _: Response(200, {}, body), clock=lambda: now).poll(
                    "fire_danger_ratings"
                )
                state = derive(config, store, now)
                publisher.start()
                assert publisher.connected.wait(10)
                publisher.publish(state)
                assert delivered.wait(10)
                delivered.clear()
                payload = json.loads(received[publisher.base + "/state"])
                attrs = json.loads(received[publisher.base + "/attributes"])
                checked = 0
                for topic, raw in list(received.items()):
                    if not topic.startswith("homeassistant/sensor/rating_test/district_") or not topic.endswith(
                        "/config"
                    ):
                        continue
                    definition = json.loads(raw)
                    value = Environment().from_string(definition["value_template"]).render(value_json=payload)
                    detail = json.loads(
                        Environment().from_string(definition["json_attributes_template"]).render(value_json=attrs)
                    )
                    assert value == ("No Rating" if detail["matched_district_name"] == "Perth Inner" else "High")
                    assert detail["ratings_parsed"] == 98 and detail["feed_items_received"] == 2
                    checked += 1
                assert checked == 6
                # A subsequent stale snapshot must take the same entities offline.
                publisher.publish(derive(config, store, now + 3600))
                assert delivered.wait(10)
                for key in state["values"]:
                    if key.startswith("district_"):
                        assert received[publisher.base + "/" + key + "/availability"] == b"offline"
                print(
                    "Ratings RSS → aggregation → real MQTT → rendered discovery templates/attributes passed; stale transition passed"
                )
            finally:
                publisher.stop()
                store.close()
    finally:
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    main()
