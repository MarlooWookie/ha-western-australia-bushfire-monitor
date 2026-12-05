# Development and tests

Python 3.14 is the container runtime. Runtime dependencies are `defusedxml` and `paho-mqtt`; parsers, storage and geographical calculations otherwise use the standard library. Tests never request live feeds.

From the repository root:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
.venv/bin/ruff check .
```

## Build

```sh
docker build --platform linux/arm64 --build-arg BUILD_ARCH=aarch64 --build-arg BUILD_VERSION=0.3.0 -t wa-bushfire-monitor:test-arm64 wa_bushfire_monitor
docker build --platform linux/amd64 --build-arg BUILD_ARCH=amd64 --build-arg BUILD_VERSION=0.3.0 -t wa-bushfire-monitor:test-amd64 wa_bushfire_monitor
docker run --rm --platform linux/arm64 wa-bushfire-monitor:test-arm64 python -m wa_bushfire_monitor --help
docker run --rm --platform linux/amd64 wa-bushfire-monitor:test-amd64 python -m wa_bushfire_monitor --help
```

Docker Desktop or QEMU/binfmt support is needed to run a non-native architecture. A build under emulation does not substitute for a physical Raspberry Pi/HAOS deployment test. The image uses the standard Python base, not S6, so the add-on retains `init: true`. The current [Home Assistant container guide](https://contributors.home-assistant.io/apps/guides/dockerfile/) permits this. There is no obsolete `build.yaml` or `BUILD_FROM` fallback dependency.

## Isolated MQTT smoke test

Run a throwaway broker without publishing a host port. These commands create only a test network and containers; use distinct names if they already exist.

```sh
docker network create wa-bushfire-monitor-test
docker run -d --rm --name wa-bushfire-monitor-test-broker --network wa-bushfire-monitor-test --network-alias broker -v "$PWD/tests/mosquitto.conf:/mosquitto/config/mosquitto.conf:ro" eclipse-mosquitto:2.0.22
docker run --rm --platform linux/arm64 --network wa-bushfire-monitor-test -e PYTHONPATH=/app -v "$PWD/tests:/tests:ro" wa-bushfire-monitor:test-arm64 python /tests/mqtt_smoke.py
docker stop wa-bushfire-monitor-test-broker
docker network rm wa-bushfire-monitor-test
```

Repeat the test with the AMD64 image/platform if available. The test checks actual broker delivery, live per-area discovery, retained discovery cleanup after area/radius changes, Home Assistant birth handling, per-entity unknown availability, non-retained state, the real service entry point, graceful shutdown, persistent startup cooldown and unexpected-death Last Will. The service is stopped during its initial cooldown, so it makes no external feed requests. This is a broker-level test, not a full Home Assistant UI acceptance test.

## Automatic MQTT service smoke test

`tests/mqtt_auto_smoke.py` runs the actual monitor against a simulated Supervisor HTTP service and a real password-protected Mosquitto broker. It first returns an unavailable service, then waits for the production 60-second retry to discover it. No Emergency WA requests are made. The credentials in these commands are public test values only.

From the repository root, with both images built:

```sh
mkdir -p /tmp/wa-bushfire-mqtt-test
docker run --rm -v /tmp/wa-bushfire-mqtt-test:/test eclipse-mosquitto:2.0.22 mosquitto_passwd -b -c /test/passwords smoke synthetic-test-only
docker network create wa-bushfire-auto-test
docker run -d --rm --name wa-bushfire-auto-broker --network wa-bushfire-auto-test --network-alias broker -v /tmp/wa-bushfire-mqtt-test:/test:ro -v "$PWD/tests/mosquitto_auth.conf:/mosquitto/config/mosquitto.conf:ro" eclipse-mosquitto:2.0.22
docker run --rm --platform linux/arm64 --network wa-bushfire-auto-test --network-alias supervisor -e PYTHONPATH=/app -v "$PWD/tests:/tests:ro" wa-bushfire-monitor:test-arm64 python /tests/mqtt_auto_smoke.py
docker run --rm --platform linux/amd64 --network wa-bushfire-auto-test --network-alias supervisor -e PYTHONPATH=/app -v "$PWD/tests:/tests:ro" wa-bushfire-monitor:test-amd64 python /tests/mqtt_auto_smoke.py
docker stop wa-bushfire-auto-broker
docker network rm wa-bushfire-auto-test
```

Run the two architecture tests sequentially so each simulated Supervisor owns its network alias. Unit tests additionally cover changed service credentials after a disconnect, manual override precedence, TLS/protocol selection, malformed/oversized responses and secret redaction. Actual Supervisor registration/permissions still need a Home Assistant OS pilot.

## Offline feed inspection

Use a previously saved sample to debug parsing without increasing provider traffic:

```sh
PYTHONPATH=wa_bushfire_monitor .venv/bin/python -m wa_bushfire_monitor inspect incidents tests/fixtures/incidents.xml
```

The result is parsed JSON, not a live hazard assessment. Never replace synthetic fixtures with real bulletins without checking their redistribution licence. To validate a new live format, make at most one request per feed per five minutes, respect longer Retry-After headers and keep the response private. Add a synthetic regression fixture that reproduces the structure, not provider warning prose.

## Tests cover

- Actual-format RSS namespaces and comma-pair polygons; dated HTML rating/ban groups; EDXL/CAP wrappers.
- Empty versus malformed feeds, XML entity protection, missing timestamps, invalid geometry and source clock errors.
- Distances, polygon boundaries and self-intersection rejection.
- Perth dates, unmatched districts/LGAs, partial-day bans and CAP expiry/cancel/update/test semantics.
- Persistent rate reservations, restart cooldown, monotonic clock guards, Retry-After/backoff, old snapshot preservation and redacted failures.
- Unchanged retrieval history, raw-body deduplication, pruning, CSV formula protection, consistent WAL backups and database reopening.
- Config validation, generic entity identities and per-entity availability/expiry.
- Missing-location behaviour, multiple districts/councils, stable per-area identities, and legacy single-area migration.
- Atomic site settings, request size/type checks, ingress peer/user restrictions, CSRF and internal Home Assistant location response validation.

## Runtime boundaries

The five source URLs are fixed. Do not add a provider by changing the parser to accept arbitrary JSON or guessing at fields. Validate a permitted live response, add synthetic fixtures, define freshness/empty semantics and implement separate source health first. DataQuoll keys and broker passwords must never appear in test samples, source, logs or exports.
