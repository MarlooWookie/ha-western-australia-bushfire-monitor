# Western Australia Bushfire Monitor

A local, open-source Home Assistant OS add-on (also called an app) for designated **Emergency WA** feeds, location-aware MQTT sensors and persistent research snapshots. Generic WA branding; usable for homes, venues and community organisations. The initial deployment is a theatre, but no theatre name, address or credentials are built in.

**Version 0.3.0 — experimental.** ARM64 (`aarch64`, including Raspberry Pi 5) and AMD64 (`amd64`). Built and tested locally on both architectures; installation on a physical HAOS host remains an acceptance step. Nothing has been published externally.

This is supplementary monitoring. A zero count means no matching incidents were listed in a successfully parsed, fresh feed. It does not establish that a location is safe. Continue checking [Emergency WA](https://www.emergency.wa.gov.au/) and official instructions.

## What is included

- All five official endpoints: warnings, incidents, total-fire-bans, fire-danger-ratings RSS and CAP-AU.
- A setup page with a **Use Home Assistant location** button and searchable multi-select lists for districts and local governments.
- Separate MQTT readings for every selected area; configurable distance thresholds and incident types.
- Distances to incident points and containment in listed bushfire warning polygons.
- Automatic MQTT connection through Home Assistant’s registered broker service; MQTT Discovery, availability and reconnects.
- Persistent SQLite attempts, normalized snapshots and optionally compressed original responses; CSV export and consistent database backup.
- Restart-safe polling, a five-minute minimum per feed, Retry-After handling and exponential backoff.
- Offline fixtures, unit tests, real MQTT smoke tests, Docker build and CI that **does not publish images**.

## Install

For a local trial, copy the `wa_bushfire_monitor` folder to `/addons/wa_bushfire_monitor` on your Home Assistant OS host, refresh the add-on store and install the local add-on. This requires host filesystem access; the ordinary `/config` File editor view is not the local add-ons folder.

After you choose to publish the repository, users can add its Git URL through the add-on/app store’s **Repositories** menu. This version builds its image on the host; it has no placeholder registry dependency. See [installation and configuration](wa_bushfire_monitor/DOCS.md) and [publishing instructions](docs/PUBLISHING.md).

Start Mosquitto broker, then start this add-on and select **Open Web UI**. With default MQTT settings it connects automatically; no separate login is needed. If MQTT is not already configured in Home Assistant, accept its discovered integration under Settings → Devices & services. Copy Home Assistant’s saved location or paste a coordinate pair, search and tick your areas, and save. No restart is needed for site changes. Areas are not inferred from coordinates. The initial feed cooldown is five minutes; setup remains available during it.

## Data boundaries

| Indicator | Behaviour |
|---|---|
| Incident counts | Zero only with a fresh, valid list and usable coordinates for every selected incident. Missing coordinates or unfamiliar incident types produce unavailable counts. |
| Nearest incident | Distance to a reported point, not a fire perimeter. Unavailable if the selected list is empty or incomplete. |
| RSS warning area | Uses listed bushfire polygons; a missing or invalid polygon prevents a negative conclusion. Separate from smoke alerts. |
| CAP warning area | A separate diagnostic entity. Observed issue/expiry contradictions produce unknown. Never clears RSS warnings. |
| Fire danger | District/date categories from RSS. Missing district/date is unknown; an explicit “No Rating” is preserved. No numeric FBI is inferred. |
| Total Fire Ban | True only for a matching, current, all-day declaration. Absence, partial-day text or unvalidated cancellation formats remain unknown. |

Weather Chaser district/local FBI, BOM observations and DataQuoll are **not active integrations in this release**. Weather Chaser automation requires written consent; a permitted BOM product and the DataQuoll API contract still need validation. See [optional providers](docs/OPTIONAL_PROVIDERS.md).

## Documentation

- [Configuration, entities, export and troubleshooting](wa_bushfire_monitor/DOCS.md)
- [Feed validation evidence and limitations](docs/FEED_VALIDATION.md)
- [Local test and build report](docs/VALIDATION_REPORT.md)
- [Architecture and data model](docs/ARCHITECTURE.md)
- [Development and testing](docs/DEVELOPMENT.md)
- [Local trial and publication checklist](docs/PUBLISHING.md)
- [Theatre pilot configuration](examples/theatre-options.json)
- [Example dashboard](examples/dashboard.yaml)

## Licence and attribution

Software and synthetic test fixtures: [MIT](LICENSE). Provider data is excluded from that licence; see [third-party notices](THIRD_PARTY_NOTICES.md). No government logos or provider imagery are bundled, and no government endorsement is implied.

© State of Western Australia acting through the Department of Fire and Emergency Services. For current information go to www.emergency.wa.gov.au.
