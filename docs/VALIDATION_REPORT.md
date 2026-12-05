# Local validation report

Date: **5 December 2026, Australia/Perth**. Release: **0.4.0 experimental**.

## Combined add-on and dashboard cards

The runtime image includes all six card types. Both ARM64 and AMD64 images passed a combined startup test against a simulated Supervisor WebSocket API and a real Mosquitto broker. The actual service authenticated, copied the bundled module, registered and verified a JavaScript module resource, connected to MQTT, stopped gracefully, and restarted without duplicate registration. No Emergency WA requests were made during these checks.

## Automated checks

- **133 Python tests passed** in the ARM64 container with Python 3.14.6 and pytest 9.0.2.
- **7 JavaScript card tests passed**, using a lightweight DOM harness.
- Ruff and setup-page JavaScript syntax checks passed.
- Both architecture Docker builds and combined startup tests passed.
- Installer tests cover atomic writes, matching bundled source, idempotence, content-hash upgrades, legacy migration, duplicate cleanup limited to owned local paths, symbolic-link rejection, missing mount/API, retry recovery, disabled installation, YAML resources, verified registration and credential redaction.
- Ingress card-status tests cover authenticated access and rejection without identity.
- Archive packaging validates local documentation links, JSON/YAML, ZIP integrity and exclusion of local secrets/data.

## Limits and remaining pilot checks

The WebSocket API is simulated; actual Supervisor permissions, HAOS mounting, browser resource loading, the Add card picker, visual editor and visual appearance require a real Home Assistant pilot. The card tests are not a browser rendering test. ARM64 testing was local Docker, not a physical Raspberry Pi 5 deployment. First-time creation of Home Assistant's `www` folder requires one Home Assistant restart. YAML-managed resources require the resource entry shown by Open Web UI.

The five official Emergency WA feeds retain their previously validated formats and documented limitations; no new live feed validation was performed for this packaging change. See [feed validation](FEED_VALIDATION.md). Numeric FBI, optional Weather Chaser/BOM observations and DataQuoll remain unvalidated/inactive; see [optional providers](OPTIONAL_PROVIDERS.md). Missing, stale and zero readings retain their distinct meanings.

Earlier MQTT service-discovery validation is recorded in [0.3.0 validation](VALIDATION_0_3_0.md). No external publication was performed.
