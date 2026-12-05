"""Container-only combined startup test with a simulated Supervisor WebSocket API.

Run on an isolated Docker network with alias supervisor and a broker named broker.
No real Home Assistant credentials or Emergency WA requests are used.
"""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread
import time

from websockets.sync.server import serve
from wa_bushfire_monitor.card_install import BUNDLE, FILENAME, RESOURCE_PATH
from wa_bushfire_monitor.storage import Store


def main():
    resources = []
    calls = []

    def handle(ws):
        assert ws.request.path == "/core/websocket"
        ws.send(json.dumps({"type": "auth_required"}))
        assert json.loads(ws.recv()) == {"type": "auth", "access_token": "synthetic-card-test"}
        ws.send(json.dumps({"type": "auth_ok"}))
        for raw in ws:
            command = json.loads(raw)
            kind = command["type"]
            calls.append(kind)
            if kind == "lovelace/info":
                result = {"resource_mode": "storage"}
            elif kind == "lovelace/resources":
                result = resources
            elif kind == "lovelace/resources/create":
                result = {"id": "test-resource", "url": command["url"], "type": command["res_type"]}
                resources.append(result)
            else:
                raise AssertionError(kind)
            ws.send(json.dumps({"id": command["id"], "type": "result", "success": True, "result": result}))

    Path("/homeassistant").mkdir(exist_ok=True)
    target = Path("/homeassistant/www/wa-bushfire-monitor") / FILENAME
    with serve(handle, "0.0.0.0", 80) as server, tempfile.TemporaryDirectory() as directory:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        options = Path(directory) / "options.json"
        options.write_text(json.dumps({"mqtt_mode": "manual", "mqtt_host": "broker", "dashboard_cards": True}))
        database = Path(directory) / "monitor.sqlite3"
        for attempt in range(2):
            before = calls.count("lovelace/resources")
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
                env={**os.environ, "SUPERVISOR_TOKEN": "synthetic-card-test"},
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
            try:
                deadline = time.monotonic() + 20
                while calls.count("lovelace/resources") < before + 2:
                    assert process.poll() is None, "Service exited early"
                    assert time.monotonic() < deadline, "Card registration timed out"
                    time.sleep(0.05)
                assert target.read_bytes() == BUNDLE.read_bytes()
                assert len(resources) == 1 and resources[0]["url"].startswith(RESOURCE_PATH + "?v=")
                assert resources[0]["type"] == "module"
                deadline = time.monotonic() + 40
                while True:
                    status_path = Path(directory) / "status.json"
                    if (
                        status_path.exists()
                        and json.loads(status_path.read_text())["mqtt_connection"]["state"] == "connected"
                    ):
                        break
                    assert time.monotonic() < deadline, "MQTT connection timed out"
                    time.sleep(0.1)
                process.terminate()
                output = process.communicate(timeout=15)[0]
                assert process.returncode == 0, output
                assert b"synthetic-card-test" not in output
                with_store = Store(database)
                assert with_store.db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0] == 0
                with_store.close()
                status = json.loads((Path(directory) / "status.json").read_text())
                assert status["mqtt_connection"]["state"] == "connected", status["mqtt_connection"]
            finally:
                if process.poll() is None:
                    process.kill()
                    process.communicate()
        assert calls.count("lovelace/resources/create") == 1
        server.shutdown()
        thread.join(timeout=5)
    print(
        "Combined startup, real WebSocket auth, card copy/registration, restart idempotence, MQTT and zero feed requests passed"
    )


if __name__ == "__main__":
    main()
