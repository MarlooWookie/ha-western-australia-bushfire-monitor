"""Isolated real-service smoke with a simulated Supervisor and authenticated broker.

Run on a private Docker network with --network-alias supervisor and broker DNS.
The username/password below are public, synthetic test credentials only.
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread
import time

import paho.mqtt.client as mqtt

from mqtt_smoke import wait
from wa_bushfire_monitor.storage import Store


def main():
    available = False
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            assert self.path == "/services/mqtt"
            assert self.headers.get("Authorization") == "Bearer synthetic-supervisor-token"
            calls.append(time.monotonic())
            self.send_response(200 if available else 503)
            self.end_headers()
            self.wfile.write(
                json.dumps(
                    {
                        "result": "ok",
                        "data": {
                            "host": "broker",
                            "port": 1883,
                            "ssl": False,
                            "protocol": "3.1.1",
                            "username": "smoke",
                            "password": "synthetic-test-only",
                        },
                    }
                ).encode()
            )

    server = ThreadingHTTPServer(("0.0.0.0", 80), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    received = []
    listener = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="auto_test_listener")
    listener.username_pw_set("smoke", "synthetic-test-only")
    listener.on_message = lambda c, u, m: received.append((m.topic, m.payload))
    listener.connect("broker")
    listener.subscribe("#", qos=1)
    listener.loop_start()
    try:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            options = root / "options.json"
            options.write_text(json.dumps({"instance_id": "auto_smoke"}))
            database = root / "monitor.sqlite3"
            with (root / "service.log").open("w+") as log:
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
                    ],
                    env=os.environ | {"SUPERVISOR_TOKEN": "synthetic-supervisor-token"},
                    stdout=log,
                    stderr=log,
                )
                try:
                    status = root / "status.json"
                    wait(status.exists)
                    assert json.loads(status.read_text())["mqtt_connection"]["state"] == "waiting"
                    assert process.poll() is None
                    print("Service stays running without an MQTT provider; waiting for automatic retry", flush=True)
                    available = True
                    wait(
                        lambda: any(t == "wa_bushfire/auto_smoke/availability" and p == b"online" for t, p in received),
                        seconds=75,
                    )
                    assert len(calls) == 2 and calls[1] - calls[0] >= 59
                    assert any(t.startswith("homeassistant/sensor/auto_smoke/") for t, _ in received)
                    assert json.loads(status.read_text())["mqtt_connection"]["mode"] == "auto"
                    process.terminate()
                    assert process.wait(timeout=15) == 0
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.wait()
                log.flush()
                log.seek(0)
                visible = log.read() + status.read_text() + options.read_text()
                assert "synthetic-supervisor-token" not in visible
                assert "synthetic-test-only" not in visible
                assert not (root / "site.json").exists()
                store = Store(database)
                assert store.db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0] == 0
                assert "synthetic-test-only" not in json.dumps(store.metadata("mqtt_discovery"))
                store.close()
    finally:
        listener.disconnect()
        listener.loop_stop()
        server.shutdown()
        server.server_close()
        thread.join()
    print(
        "Automatic authenticated MQTT, delayed provider recovery, discovery, no persisted credentials and zero feed requests passed"
    )


if __name__ == "__main__":
    main()
