<p align="center"><img src="assets/western-australia-bushfire-monitor-logo-master.png" alt="Western Australia Bushfire Monitor logo" width="160"></p>

# Western Australia Bushfire Monitor

A local, open-source Home Assistant OS add-on (also called an app) for designated **Emergency WA** feeds, location-aware MQTT sensors and persistent research snapshots. Generic WA branding; usable for homes, venues and community organisations. The initial deployment is a theatre, but no theatre name, address or credentials are built in. Its original WA-shaped flame and monitoring mark is community branding and is not an Emergency WA or government logo.

**Version 0.5.1 — experimental.** ARM64 (`aarch64`, including Raspberry Pi 5) and AMD64 (`amd64`). Live monitoring works independently from the optional historical research engine. Automatic MQTT and research collection on a physical HAOS host remain acceptance steps.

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

## Install from this repository

You need **Home Assistant OS** on an ARM64 or AMD64 device. Raspberry Pi 5 is supported. No HACS installation is needed.

1. In Home Assistant, open **Settings → Add-ons → Add-on Store**. On newer versions, this is **Settings → Apps → Install app**.
2. Open the **⋮** menu and select **Repositories**.
3. Paste the repository address below, select **Add**, then close the repository dialog:

   ```text
   https://github.com/MarlooWookie/ha-western-australia-bushfire-monitor
   ```

4. Find **Western Australia Bushfire Monitor** in the store and select **Install**. If it does not appear, refresh the store and search again. The image is built on your Home Assistant device, so installation may take several minutes.
5. If you do not already have it, install **Mosquitto broker** from the official store. Start Mosquitto and enable **Start on boot**. Existing Mosquitto installations can be reused.
6. Start **Western Australia Bushfire Monitor**. Leave its MQTT settings at their defaults for automatic connection; no separate username or password is needed.
7. From the add-on's **Info** tab, select **Open Web UI**. Choose **Use Home Assistant location**, or paste a coordinate pair for the property you want to monitor.
8. Search and tick your **fire weather districts** and **local governments**, then select **Save monitoring settings**. For MQTT, collection or research options, use **Connection and advanced settings** in Open Web UI. Restart the add-on after saving advanced settings.
9. Under **Settings → Devices & services**, configure the discovered **MQTT** integration if it is not already set up. Keep MQTT discovery enabled. The monitor's device and sensors then appear under MQTT.
10. Enable **Start on boot** for the monitor and include it in your Home Assistant backups.

Each restart has a **five-minute delay before requesting feeds**. Setup remains available during that time, and sensors may initially show unavailable. Open Web UI shows the MQTT connection status. Location and area changes made there apply without restarting; areas are not automatically inferred from your coordinates.

For an external MQTT broker or existing manual credentials, see the [configuration guide](wa_bushfire_monitor/DOCS.md).

### Updating

When a new version is available, back up the add-on, open its page and select **Update**. If the update is not shown, use the store's **Check for updates** option and reopen the add-on page. Keep the same repository and installation to preserve settings and history; uninstalling is not part of an update.

### Local installation for development

Alternatively, copy the `wa_bushfire_monitor` folder to `/addons/wa_bushfire_monitor` on your Home Assistant OS host, refresh the store and install it from local add-ons. This requires host filesystem access; the ordinary `/config` File editor view is not the local add-ons folder. See [installation and configuration](wa_bushfire_monitor/DOCS.md) and [publishing instructions](docs/PUBLISHING.md).

## Cards for your own dashboards

The add-on includes and automatically installs seven **Western Australia dashboard cards**. The full **Bushfire dashboard** discovers the installation, district and incident sensors automatically and adds useful Home Assistant Recorder charts without entity IDs. Six smaller cards remain available for fire danger, fire bans, bushfire warnings, nearby incidents, nearest incident and monitoring health.

[Add cards to your dashboard](docs/CARDS.md). No separate card download or HACS installation is required. Installation uses writable Home Assistant configuration access and its resource API. A newly created `www` folder requires a one-time Home Assistant restart; YAML-managed resources require the entry shown in Open Web UI. Live Home Assistant frontend verification remains a pilot step.

## Browse and export feed history

In Home Assistant, open the **Western Australia Bushfire Monitor** add-on and select **Open Web UI**. Expand **Collected feed history**, choose an Emergency WA feed, and select **Load latest snapshots**. You can expand any of the latest 20 saved snapshots to inspect its parsed contents. The date range is shown in Perth time.

- **Download JSON** includes the full parsed contents and metadata of the loaded snapshots.
- **Download CSV report** includes one row per loaded snapshot with its ID, UTC retrieval time, and record count.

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
- [Dashboard installation and card meanings](docs/DASHBOARD.md)
- [Example dashboard](examples/dashboard.yaml)
- [Historical research collection](docs/RESEARCH.md)

## Licence and attribution

Software and synthetic test fixtures: [MIT](LICENSE). Provider data is excluded from that licence; see [third-party notices](THIRD_PARTY_NOTICES.md). No government logos or provider imagery are bundled, and no government endorsement is implied.

© State of Western Australia acting through the Department of Fire and Emergency Services. For current information go to www.emergency.wa.gov.au.

### Updating from 0.4.0

Version 0.4.1 fixes blank MQTT sensor states and adds fire danger extraction diagnostics. Update/restart the existing add-on without deleting MQTT entities. See [investigation and upgrade notes](docs/RATING_FIX_0_4_1.md).

### Updating to 0.4.2

All bundled cards use compact readings and icons. Start with **Western Australia · Bushfire dashboard** for an automatic overview and 24-hour, 7-day or 30-day incident trends. The smaller-card editors list readable district/council/radius names and select a single suitable source automatically. For Fire Danger, choose **Layout → Wide forecast**, then **Today and tomorrow** or **Five days — when published**. The validated RSS contained two days; extra dates remain **Not issued** until present.

Update and restart the existing add-on, then reload each Home Assistant browser/app. Existing MQTT entities and selected card entities remain. See [card setup](docs/CARDS.md).

### Optional research collection in 0.5.0

Research collection is off by default. Enable it in add-on Configuration and optionally enter BOM station WMO identifiers. The theatre example uses Bickley `95610`, Gooseberry Hill `94615` and Perth Airport `94151`. Existing live sensors and unique IDs are unchanged. See [research setup, data semantics and blocked sources](docs/RESEARCH.md).

### Fire Behaviour Index display in 0.5.1

The Fire Danger card editor now offers **Category only**, **FBI number**, and **Category and FBI**. It displays only an FBI supplied by a validated source. The current Emergency WA RSS feed provides category ratings but no numeric FBI, so FBI modes show **FBI unavailable** until such a source is configured.

Known CAP records whose expiry equals their issue time remain unusable for CAP warning-area calculations and are retained in diagnostics. They no longer make the overall Monitoring card report a failure when the independent RSS warning feed and all collection sources are healthy.
