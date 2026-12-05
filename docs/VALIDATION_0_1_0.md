# Local validation report

Date: **5 December 2026, Australia/Perth**. Release: **0.1.0 experimental**.

## Feed checks

All five supplied Emergency WA endpoints returned HTTP 200 XML and were parsed successfully from private saved captures. The parser found 70 incidents, 10 warnings, 24 LGA fire-ban entries and 98 district/date rating records. All 10 CAP alerts had equal issue/expiry timestamps; their boundary indicator remains unknown. See [feed evidence](FEED_VALIDATION.md) for response hashes and limitations. No live provider prose or captured raw feed files are included in the deliverable.

## Automated checks

| Check | Result |
|---|---|
| Python unit/regression tests | **87 passed** on Python 3.14.6 |
| Ruff lint | Passed |
| ARM64 Docker build | Passed, `linux/arm64`, Home Assistant label `aarch64` |
| AMD64 Docker build | Passed, `linux/amd64`, Home Assistant label `amd64` |
| ARM64 MQTT/service smoke test | Passed against isolated Mosquitto 2.0.22 |
| AMD64 MQTT/service smoke test | Passed against isolated Mosquitto 2.0.22 |
| Discovery and Home Assistant birth resynchronisation | Passed at MQTT protocol level |
| Automatic reconnect after broker-forced disconnect | Passed on both image architectures |
| Unknown availability, retained configuration cleanup, non-retained state | Passed on both image architectures |
| Real service startup, graceful stop, unexpected-death Last Will | Passed on both image architectures |
| Startup cooldown | Zero external feed attempts during service smoke checks |
| SQLite restart, original-body deduplication, pruning, CSV and WAL backup | Passed in regression tests |
| Saved live capture → parser → SQLite → metric calculation | Passed offline; SQLite integrity check returned `ok` |
| Internal Markdown links and JSON syntax | Passed |
| Source review for credentials and deployment-specific identity | No real credentials or hardcoded theatre coordinates; blank credential defaults and synthetic test values only |

## Build identities

Base manifest: `python:3.14.6-alpine3.24@sha256:26730869004e2b9c4b9ad09cab8625e81d256d1ce97e72df5520e806b1709f92`.

- Local ARM64 image ID: `sha256:fdd06ebe2e808216a85257c76ee6d975125603e86ef6504de67aa6ed625b7e3c`
- Local AMD64 image ID: `sha256:4338bc75acfccb5cab4bfacb6beb319e5a7a03f227faf8abcac49e811493f48b`

These identify the locally tested builds, not publicly hosted images. Rebuilding may change provenance metadata and the resulting image ID.

## Not verified in this environment

- Physical Raspberry Pi 5 / Home Assistant OS installation, Supervisor configuration form, actual HA entity rendering, host backup/restore and add-on upgrade. Container and MQTT tests do not replace that field pilot.
- Real theatre coordinates, district assignment or broker credentials. The example deliberately requires local completion.
- Weather Chaser automation consent/API, a permitted BOM observation product, and DataQuoll authentication or product formats. No runtime integration is enabled for them.
- Live empty-feed, partial-day/cancelled-ban, normal-expiry CAP or CAP update/cancel examples. Synthetic cases are tested where implemented; unsupported forms stay unknown or fail parsing.
- GitHub-hosted CI execution or any public release. The workflow is included, but has not run remotely and cannot publish images as configured.

The repository is ready for review and a local experimental HAOS pilot. Publication and production readiness are separate steps described in [PUBLISHING.md](PUBLISHING.md).
