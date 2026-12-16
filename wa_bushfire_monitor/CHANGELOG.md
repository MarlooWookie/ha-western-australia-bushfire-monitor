# Changelog

## 0.5.7 — 2026-12-16

- Use Open Web UI for connection, collection, research and dashboard settings. Save advanced changes and restart the add-on to apply them.

- Move location, fire districts, councils, incident distances and BOM FBI opt-in into Open Web UI. Remove their duplicate Configuration fields and explain invalid distances with examples.

## 0.5.6 — 2026-12-16

- Explain the optional BOM Fire Behaviour Index feed in Home Assistant Configuration.
- Add an incident distance field in Open Web UI that accepts one number or a comma-separated list.

## 0.5.5 — 2026-12-16

- Add optional numeric district FBI from Bureau of Meteorology product IDW15100. Enable `bom_district_fbi` in Configuration for personal or internal organisational use under the [BOM FTP terms](https://www.bom.gov.au/catalogue/anon-ftp.shtml).

- Keep the category visible on its own in Category and FBI mode when the numeric FBI is missing.

## 0.5.4 — 2026-12-16

- Tap a reading on the Bushfire dashboard to open its Home Assistant entity details and recorded history.

- Use one export button per format. Open the native share sheet where file sharing is supported and offer a direct download otherwise.
- Put feed history first in Open Web UI, with snapshot selection, searchable records, and optional raw JSON. Group connection details and monitoring settings under expandable sections.

## 0.5.3 — 2026-12-16

- Serve history exports as named CSV and JSON attachments through Home Assistant Ingress.

## 0.5.2 — 2026-12-14

- Browse the latest 20 saved snapshots per Emergency WA feed in Open Web UI and download the displayed batch as JSON.
- Show the loaded snapshot date range in Perth time and download a CSV report of retrieval times and record counts.

## 0.5.1 — 2026-12-12

- Added Fire Danger card display choices for category, supplied FBI number, or both.
- Added per-day FBI support to compact and wide forecasts without deriving numbers from rating categories.
- Show `FBI unavailable` when the selected source has no validated numeric FBI.
- Keep known equal issue/expiry CAP timestamp anomalies in CAP diagnostics without incorrectly degrading the overall Monitoring card when the primary warning feed and other sources are healthy.
- Replace the misleading “Start the add-on” empty-card message with “No sensor found · Check the MQTT device”.
- Add an automatic full-width Bushfire dashboard with current conditions, five-day forecast slots, all configured incident radii and Recorder-backed incident/distance trends.
- Add readable installation, district and history-range controls; the dashboard requires no entity IDs and never charts missing readings as zero.
- Add original WA-shaped flame and monitoring branding with Home Assistant-ready `icon.png` and `logo.png` assets; no government or Emergency WA marks are used.
- Preserved existing card configuration, MQTT unique IDs and the category-only default.

## 0.5.0 — 2026-12-12

- Added an optional research engine while keeping live monitoring independent.
- Added schema migration 2 with normalized fire-weather revisions, BOM observations, incident and warning revisions, bans, research snapshots, daily summaries, locations and event-ready tables.
- Added validated BOM IDW60801 observation collection for multiple five-digit WMO stations at a minimum 30-minute interval.
- Added 08:00, 12:00, 17:00 and 22:00 AWST research snapshots, daily online backups, expanded CSV exports and collection diagnostics.
- Calculate daily temperature, humidity, gust, cumulative-since-9am rainfall and dry-day statistics without summing repeated rainfall observations.
- Added research diagnostic MQTT entities without changing existing unique IDs or entity definitions.
- FBI, local-area fire weather, location forecasts, movement bans, road incidents, event imports and the historical web dashboard remain disabled until their source formats and access conditions are validated.

## 0.4.2 — 2026-12-07

- Redesigned all six dashboard cards with compact readings, meaningful icons, responsive text and tap-to-open details.
- Added readable district, council, radius and feed choices; automatically select a single suitable sensor. Existing explicit selections and MQTT identities remain unchanged.
- Added optional wide Fire Danger layout for today/tomorrow or five dates. Only published, validated ratings are shown; missing dates say Not issued and unavailable data stays unavailable.
- Added five-day forecast attributes from the existing RSS snapshot without extra requests or entities. Two days have been observed in the live feed; five-day support is covered with synthetic tests.
- Simplified the optional native dashboard example and installation instructions.

## 0.4.1 — 2026-12-06

- Fixed MQTT template dictionary-method collision causing blank sensor states; all sensors now use explicit dictionary lookup.
- Added blank-state protection, numeric unknown handling and per-entity forecast diagnostics.
- Separated HTTP retrieval, semantic parsing, district matching and target-date coverage diagnostics.
- Validated the current two-day RSS for all 49 listed districts; normalized whitespace, case and explicit district labels without changing entity identities.
- Distinguished explicit No Rating from missing, malformed, stale or unmatched forecasts.
- Explained CAP expiry anomalies with timestamp reason counts and examples; reject expiry at/before effective time.
- Added observed-response regression fixtures, rendered Jinja tests and published-release identity comparisons.

## 0.4.0 — 2026-12-05

- Bundled six reusable dashboard cards with visual sensor selection in the add-on.
- Automatically install and register cards at startup, with content-based updates and legacy resource migration.
- Added installer status and YAML-resource guidance in Open Web UI.
- Added scoped configuration-folder access, atomic card writes and retry isolation from monitoring.
- Added installer regression tests and card behaviour tests.

## 0.3.0 — 2026-12-05

- Added automatic MQTT setup through Home Assistant's registered broker service, with credentials held only in memory.
- Added connection status and next-step guidance in Open Web UI.
- Kept setup and collection running while MQTT is unavailable; retry service discovery every 60 seconds while disconnected.
- Preserved existing custom broker settings and added explicit manual mode.
- Added service-response validation, credential refresh and authenticated broker regression tests.

## 0.2.1 — 2026-12-05

- Labelled Configuration-tab area fields as manual entry and clarified the steps to open searchable selection.
- Explained that Open Web UI selections are saved separately and do not appear in the Configuration-tab lists.
- Documentation and labels only; monitoring and setup behaviour are unchanged.

## 0.2.0 — 2026-12-05

- Added ingress setup page with Home Assistant location import and coordinate-pair paste.
- Added searchable multi-select districts and councils with saved selection chips.
- Added separate MQTT entities per selected area and live configuration application.
- Preserved legacy single-area options, database identity and existing MQTT identifiers.
- Added offline area-name catalogue, setup access checks and upgrade instructions.
- Renamed the display name to Western Australia Bushfire Monitor.

## 0.1.0 — 2026-12-05

- Initial experimental Western Australia Bushfire Monitor add-on for aarch64 and amd64.
- Five designated Emergency WA sources, strict parsing and source-health tracking.
- Configurable site, incident radii, district and local government; MQTT Discovery.
- SQLite collection history, compressed originals, CSV exports and online backup.
- Persistent rate limiting, retry backoff, unavailable states and CAP expiry-anomaly handling.
- Synthetic fixtures, container builds, MQTT smoke tests and non-publishing CI.
- Optional Weather Chaser/BOM/DataQuoll providers documented but not enabled or claimed as validated.
