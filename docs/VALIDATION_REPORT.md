# Local validation report

Release **0.4.2**, 7 December 2026, Australia/Perth.

- 159 Python tests passed, including readable discovery metadata, actual Jinja rendering, five-day forecast attributes, missing/stale values and unchanged MQTT identities.
- 16 JavaScript card tests passed: all six card types, automatic selection, multiple installations, preserved selections, editor events, wide layouts and unavailable forecast handling.
- Local Chromium previews cover light/dark themes, 390px and 320px phone widths, long rating text, all six cards, both forecast layouts and tap-to-open entity details. Home Assistant elements are stubs; this is not a real HA frontend acceptance test.
- Five-day success uses synthetic extended fixtures. The saved real feed has two days; no extra live requests were made for this release.

See [previous pipeline validation](VALIDATION_0_4_1.md) and [card installation](CARDS.md). The real Home Assistant editor, resource reload and Sections layout remain pilot acceptance checks. Nothing has been published or deployed to the user's HAOS host by the assistant.
