# Changelog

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
