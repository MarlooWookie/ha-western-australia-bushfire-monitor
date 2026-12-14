# Local validation report

Release **0.5.1**, 12 December 2026, Australia/Perth.

- 174 Python tests passed, including version-1 schema migration, research collection, explicit FBI pass-through and separation of CAP content anomalies from overall collection health.
- 22 JavaScript card tests passed, including compact/wide FBI modes, corrected CAP presentation, accurate missing-sensor guidance, dashboard discovery and safe Recorder-history charting.
- App branding includes transparent 128×128 `icon.png`, 250×250 `logo.png` and a 1254×1254 source asset; all use the original generic community mark.
- 16 JavaScript card tests passed: all six card types, automatic selection, multiple installations, preserved selections, editor events, wide layouts and unavailable forecast handling.
- Local Chromium previews cover light/dark themes, 390px and 320px phone widths, long rating text, all six cards, both forecast layouts and tap-to-open entity details. Home Assistant elements are stubs; this is not a real HA frontend acceptance test.
- One official current JSON response was inspected for each configured theatre station: Bickley 95610 (164 observations), Gooseberry Hill 94615 (150) and Perth Airport 94151 (158). Product, WMO and timestamps parsed successfully. Live payloads are not included in the repository.
- The BOM regression fixture is synthetic and reproduces the observed envelope and measurement fields. Rainfall tests verify maximum cumulative since 9am rather than summing observations.
- Research writes use the same WAL database, content-addressed compressed bodies, revision hashes, online backup and retention boundary as live monitoring. Worker failures and maintenance failures remain separate diagnostics.
- ARM64 and AMD64 0.5.1 images built successfully from the pinned Python base and both packaged entry points started successfully.

See [research scope and limitations](RESEARCH.md), [previous card validation](VALIDATION_0_4_2.md) and [card installation](CARDS.md). A physical HAOS research pilot, daily backup rollover, prolonged outage recovery and real MQTT discovery remain acceptance checks. Nothing has been published or deployed to the user's HAOS host by the assistant.
