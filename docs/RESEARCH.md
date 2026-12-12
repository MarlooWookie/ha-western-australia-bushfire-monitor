# Historical research collection

Version 0.5.0 adds an optional research engine to the existing add-on. Live monitoring continues when research collection is disabled or when a research source fails.

## Enable it

Set `research_enabled: true`. For the theatre pilot, use these official BOM station identifiers:

```yaml
bom_stations:
  - "95610" # Bickley
  - "94615" # Gooseberry Hill
  - "94151" # Perth Airport
bom_poll_seconds: 1800
research_snapshot_times: ["08:00", "12:00", "17:00", "22:00"]
significant_rain_mm: 1.0
backup_daily: true
export_daily: true
```

The BOM adapter uses the official `IDW60801` 72-hour station JSON product. The product updates every 30 minutes, so the add-on rejects shorter configured intervals. It checks the product ID, station WMO identifier, envelope, timestamps and non-empty observations before accepting a response. The three theatre feeds were inspected once on 12 December 2026; tests use a synthetic format fixture rather than redistributing live observations.

## What is collected now

- Every distinct fire danger rating revision from the designated Emergency WA RSS feed, including issue, retrieval, target date and lead time. The current feed supplies district rating categories, not FBI values.
- Material revisions of incidents, warnings, CAP-AU warnings and Total Fire Bans from the existing permitted feeds.
- BOM station observations: temperature, apparent temperature, dew point, humidity, wind direction/speed/gust, rainfall since 9am and pressure when supplied.
- Four configurable research snapshots per AWST day. A snapshot up to one hour late is marked recovered and retains both scheduled and capture times. Older missed slots remain missing; current conditions are never backdated into them.
- Daily station minimum/maximum temperature, minimum humidity, maximum gust, rainfall, consecutive dry days and days since significant rainfall.

`rain_trace` is cumulative rainfall since 9am. A daily summary uses the maximum valid cumulative value in the 9am-to-9am reporting period. Repeated observations are never added together.

The primary SQLite database lives under `/data`, uses WAL and schema migrations, and survives add-on updates/restarts. Identical raw source bodies are compressed and stored once. Normalized revisions use content hashes for duplicate suppression. A failure in research normalization is recorded separately and cannot replace the live snapshot.

Daily online backups are written to `/data/backups`. Optional daily CSVs are written under `/share/wa-bushfire-monitor`. The CLI `export` command accepts `fire_weather_forecasts`, `weather_observations`, `incident_revisions`, `warning_revisions`, `fire_bans` and `research_snapshots` in addition to the original tables.

## Status entities

When research is enabled, MQTT discovery adds collection status, last success, days collected, missing days, completeness, maximum FBI, database size and last backup entities. `research_max_fbi` remains unavailable until a validated FBI source is configured; fire danger categories are never converted into FBI numbers.

## Sources still blocked

The following adapters are intentionally absent rather than inferred from web pages or undocumented endpoints:

- District and local-area FBI plus detailed fire-weather parameters. The official public material explains FBI and displays district information, but a permitted structured feed containing the requested fields has not been validated.
- Weather Chaser. No permission for automated collection or redistributable fixture was established.
- BOM point/location forecasts. A specific permitted product and format still need validation.
- Harvest and Vehicle Movement Bans. DFES directs users to individual local governments; no statewide structured feed was validated.
- Road incidents. A Main Roads open dataset exists, but its live feature schema, revision identifiers, update schedule and licence attribution still need fixture validation.
- Calendar/CSV/iCal imports, threshold analysis UI and the historical Ingress dashboard. The database has monitored-location and scheduled-event tables so these can be added after reliable collection has accumulated data.

Missing records and missing days remain separate from low ratings, zero FBI and zero incidents. HTTP success alone is never counted as semantic success.

## Provider limits and attribution

Emergency WA automation is restricted to designated RSS, CAP-AU or SLIP feeds and at most one request per feed every five minutes. Existing durable reservations and backoff continue to enforce this. See [Emergency WA terms](https://www.emergency.wa.gov.au/about).

BOM automated observation products are available through its [public data services](https://www.bom.gov.au/catalogue/data-feeds.shtml) for personal or organisational use subject to the [BOM copyright notice](https://www.bom.gov.au/other/copyright.shtml); this project does not redistribute provider payloads. The [observation field guide](https://www.bom.gov.au/catalogue/observations/about.shtml) defines rainfall since 9am and other measurements.
