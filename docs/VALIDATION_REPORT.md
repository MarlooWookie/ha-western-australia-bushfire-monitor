# Local validation report

Date: **5 December 2026, Australia/Perth**. Release: **0.3.0 experimental**.

## Automatic MQTT setup

Both release images were run against a simulated Supervisor HTTP service and a real authenticated Mosquitto 2.0.22 broker. The actual monitor process started with no coordinates or broker credentials. An initial HTTP 503 did not stop the service. After the broker service became available, the monitor retried after 60 seconds, obtained the synthetic credentials, connected and published MQTT discovery without a restart.

The test verified no credentials in options, status, logs or SQLite discovery metadata, no generated site override file, graceful termination and zero external feed attempts during the startup cooldown. The simulated endpoint checked the request path and bearer token. This validates the application path but does not replace a real Supervisor/HAOS installation test.

## Automated checks

| Check | Result |
|---|---|
| Python unit/regression suite | **119 passed**, Python 3.14.6 |
| Ruff lint and browser JavaScript syntax | Passed |
| ARM64 and AMD64 Docker builds | Passed |
| Automatic authenticated MQTT setup | Passed on both architectures |
| Missing service → delayed recovery without restart | Passed on both architectures |
| Existing manual MQTT service smoke | Passed on both architectures |
| Discovery, Home Assistant birth, broker disconnect/reconnect | Passed on both architectures |
| Live per-area discovery and obsolete entity cleanup | Passed on both architectures |
| Per-entity availability, non-retained state, shutdown and Last Will | Passed on both architectures |
| Changed service credentials after disconnection | Passed with injected service responses/publisher in unit test |
| Manual override precedence and explicit manual mode | Passed in unit tests |
| Internal API validation, bounded response, no redirect/proxy, TLS/protocol selection | Passed in unit tests |
| Connection-status API authentication and credential exclusion | Passed |
| JSON/YAML, local documentation links and ZIP integrity | Passed during packaging |

## Build identities

Base manifest: `python:3.14.6-alpine3.24@sha256:26730869004e2b9c4b9ad09cab8625e81d256d1ce97e72df5520e806b1709f92`.

- Local ARM64 image: `sha256:a293c7506021f50db60d80b92d73c92fb0e03ce9d4a7bd7db29bc71f6d13d8b8`
- Local AMD64 image: `sha256:f7817a4e5546bebea136136f5f1ccd87aacafb2756fd7ecc941a57df7fd56ba0`

These are locally tested images, not public registry releases.

## Feed validation and earlier UI checks

No new provider requests were made for this release. The five Emergency WA endpoints were validated earlier on the same day; [feed evidence](FEED_VALIDATION.md) records response hashes, actual formats and limitations. CAP expiry contradictions remain unknown; no ban declaration remains unavailable rather than false. Optional Weather Chaser, BOM observations and DataQuoll integrations remain inactive and unvalidated for runtime use.

The setup page's search, multi-selection, synthetic location import and persistence were manually tested for 0.2.0. See the [previous report](VALIDATION_0_2_0.md). The user subsequently reported that 0.2.0 starts and the searchable page works on their installation.

## Remaining limitations

- Automatic MQTT service registration and credentials have not yet been tested against the user's real Supervisor, nor has the new release been installed on a physical Raspberry Pi 5. No changes were made to their Home Assistant instance.
- The new connection-status panel has HTTP/unit and JavaScript syntax checks, but its visual browser check was blocked by automatic approval review because the browser tool's usage limit was reached. No substitute browser automation was used.
- TLS negotiation and live broker credential rotation were not exercised end-to-end; response selection and rotation logic were tested with mocks. Existing TLS certificate verification remains enabled.
- Home Assistant must already have a broker provider such as Mosquitto. The add-on does not install it or silently configure Home Assistant's MQTT integration; the user may need to confirm that discovered integration once.
- GitHub CI and public distribution have not been run by this agent. Publication still requires approval.
