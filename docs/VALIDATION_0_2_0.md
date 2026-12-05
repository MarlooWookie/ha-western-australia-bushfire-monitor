# Local validation report

Release **0.2.1** changes Configuration-tab labels and documentation only, plus version metadata. YAML/JSON parsing, local documentation links and archive integrity were checked. The build and runtime results below apply to 0.2.0; no new container builds or physical-host acceptance tests were run for this wording update.

Date: **5 December 2026, Australia/Perth**. Release: **0.2.0 experimental**.

## Feed checks

The initial release's same-day checks found all five supplied Emergency WA endpoints returned HTTP 200 XML and parsed successfully from private saved captures: 70 incidents, 10 warnings, 24 LGA fire-ban entries and 98 district/date rating records. All 10 CAP alerts had equal issue/expiry timestamps; their boundary indicator remains unknown. This settings update used the saved data and synthetic fixtures, with no further provider polling. See [feed evidence](FEED_VALIDATION.md) for response hashes and limitations, and the [original validation report](VALIDATION_0_1_0.md). No live provider prose or captured raw feed files are included in the deliverable.

## Automated checks

| Check | Result |
|---|---|
| Python unit/regression tests | **101 passed** on Python 3.14.6 |
| Ruff lint | Passed |
| Browser JavaScript syntax | Passed with Node syntax check |
| Settings persistence, legacy migration, clearing selections and validation | Passed |
| Ingress peer/user restrictions, CSRF protection and request validation | Passed with local HTTP test server |
| Home Assistant location response validation/token isolation | Passed with mocked internal API response |
| ARM64 Docker build | Passed, `linux/arm64`, Home Assistant label `aarch64` |
| AMD64 Docker build | Passed, `linux/amd64`, Home Assistant label `amd64` |
| ARM64 MQTT/service smoke test | Passed against isolated Mosquitto 2.0.22 |
| AMD64 MQTT/service smoke test | Passed against isolated Mosquitto 2.0.22 |
| Discovery and Home Assistant birth resynchronisation | Passed at MQTT protocol level |
| Automatic reconnect after broker-forced disconnect | Passed on both image architectures |
| Unknown availability, retained configuration cleanup, non-retained state | Passed on both image architectures |
| Live per-area discovery and removal of obsolete area/radius entities | Passed on both image architectures against real MQTT broker |
| Real service startup, graceful stop, unexpected-death Last Will | Passed on both image architectures |
| Startup cooldown | Zero external feed attempts during service smoke checks |
| SQLite restart, original-body deduplication, pruning, CSV and WAL backup | Passed in regression tests |
| Saved live capture → parser → SQLite → metric calculation | Passed offline in the initial release; current synthetic regression suite also passed |
| Internal Markdown links and JSON syntax | Passed |
| Source review for credentials and deployment-specific identity | No real credentials or hardcoded theatre coordinates; blank credential defaults and synthetic test values only |

## Browser acceptance

Manually exercised the actual setup page in a local browser: imported a synthetic Home Assistant location, searched district and council lists, selected two of each, saved, and reloaded to confirm persistence. Selected chips remained visible while searching. This used a local-only test server with injected sample location and test access settings; production still requires the Supervisor ingress peer and an identified Home Assistant user. The real Supervisor-to-Core location request remains a field-pilot check.

## Build identities

Base manifest: `python:3.14.6-alpine3.24@sha256:26730869004e2b9c4b9ad09cab8625e81d256d1ce97e72df5520e806b1709f92`.

- Local ARM64 image ID: `sha256:8cf028407080a8558558cafcdad34654cd8c74d07b3f97075771749f8f39499b`
- Local AMD64 image ID: `sha256:7959676f51c2af7fadb498509d837fb9cf865dd22e2db39643078900f5e20fa9`

These identify the locally tested builds, not publicly hosted images. Rebuilding may change provenance metadata and the resulting image ID.

## Not verified in this environment

- Physical Raspberry Pi 5 / Home Assistant OS installation, real ingress embedding and location import, Supervisor configuration form, actual HA entity rendering, host backup/restore and add-on upgrade. Container and MQTT tests do not replace that field pilot.
- Real theatre coordinates, district assignment or broker credentials. The example deliberately requires local completion.
- Weather Chaser automation consent/API, a permitted BOM observation product, and DataQuoll authentication or product formats. No runtime integration is enabled for them.
- Live empty-feed, partial-day/cancelled-ban, normal-expiry CAP or CAP update/cancel examples. Synthetic cases are tested where implemented; unsupported forms stay unknown or fail parsing.
- GitHub-hosted CI execution or any public release. The workflow is included, but has not run remotely and cannot publish images as configured.

The repository is ready for review and a local experimental HAOS pilot. Publication and production readiness are separate steps described in [PUBLISHING.md](PUBLISHING.md).
