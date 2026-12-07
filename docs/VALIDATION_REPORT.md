# Local validation report

Release **0.4.1**, 6 December 2026, Australia/Perth.

- 156 Python tests passed, including actual Jinja rendering of discovery templates, all 49 observed districts over two days, Perth midnight rollover, missing/stale/invalid states, CAP timestamp reasons and 115 unchanged discovery identities.
- Seven JavaScript card tests passed; Ruff passed.
- ARM64 and AMD64 runtime images built successfully.
- Ratings pipeline tested against a real local MQTT broker on both architectures, including received discovery templates/attributes and stale transitions. No live feeds are called by these tests.
- One live request each to the rating RSS and CAP endpoints; saved-response inspection found 98 rating records and 14 equal-issue/expiry CAP anomalies.
- Packaging checks validate JSON/YAML, documentation links, ZIP integrity and exclusion of private snapshots/configuration.

See [full investigation and limitations](RATING_FIX_0_4_1.md) and [previous combined-card validation](VALIDATION_0_4_0.md). These changes have not been deployed to the user's HAOS host or published externally by the assistant.
