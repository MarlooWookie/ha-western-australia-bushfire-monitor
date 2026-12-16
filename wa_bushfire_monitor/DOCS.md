# Installation and operation

## Prerequisites

- Home Assistant OS with an ARM64 or AMD64 host; Raspberry Pi 5 uses ARM64.
- A reachable MQTT broker and the Home Assistant MQTT integration configured with discovery enabled. Your existing Mosquitto add-on can be used.
- Working DNS, internet access to the designated feeds, an accurate system clock and storage for the history database.

The add-on exposes no host ports and requests no privileged host access or Docker socket. Since version 0.2.0, the add-on enables Home Assistant API access solely to read its saved location when you click the import button. It uses the Supervisor-provided token internally; you do not supply a token, and it never reaches the browser. The setup server accepts only the Supervisor ingress peer and requires an identified Home Assistant user for settings access. `/data` persists the database and configuration; `/share` is used only for requested exports. Automatic MQTT credentials are requested internally from the Supervisor and held only in memory. Manual credentials, if used, belong in add-on options, never source code.

## Local trial

1. Copy this complete add-on directory to `/addons/wa_bushfire_monitor` on the HAOS host through a host-access method you already use. A Terminal/SSH add-on may not have that host directory mounted; do not confuse `/config/addons` with `/addons`.
2. Reload the store and install **Western Australia Bushfire Monitor** from local add-ons. Recent Home Assistant versions call add-ons “Apps”; on the supplied theatre installation the menu may still say Add-ons.
3. Leave MQTT settings at their defaults for automatic setup. Coordinates can be omitted: location-based readings remain unavailable until setup is complete.
4. Start **Mosquitto broker**. The monitor automatically requests its registered connection details from Home Assistant; no separate user or password is needed. If the MQTT integration is not already enabled, accept it under **Settings → Devices & services** with discovery enabled. For an external broker, choose manual mode and enter its connection details.
5. Start the add-on and select **Open Web UI**. Choose **Use Home Assistant location**, review the coordinate pair, search and tick your districts/councils, then save. The importer uses Home Assistant’s configured home, not the phone/computer running your browser. Each restart introduces a five-minute cooldown before feed requests. Setup and MQTT discovery work during that cooldown.
6. Check **Settings → Devices & services → MQTT** for the device named by `location_name`. Compare its readings with the official website before using it in a venue workflow.
7. Enable Start on boot and include the add-on in Home Assistant backups. Do not enable unattended upgrades during the initial pilot.

After publication, adding the Git repository URL in the store’s Repositories menu replaces steps 1–2. The repository intentionally has no `image` setting, so Supervisor builds from the supplied Dockerfile.

## Searchable location and area setup

The **Configuration** tab's district and council fields are manual-entry lists, not searchable catalogues. On first setup you may leave them empty, start the add-on, return to **Info**, and select **Open Web UI**. Search and tick your choices there, then select **Save monitoring settings**. The Configuration tab does not mirror selections saved through Open Web UI; continue using Open Web UI for later area changes.

Use **Open Web UI** for these settings. Search narrows each list immediately; checkboxes support multiple selections and selected chips remain visible when you change the search. Remove an area with its × button. The bundled catalogue includes 49 fire weather districts and 139 councils (including the two Indian Ocean territories), plus names observed in collected feeds or already saved. [Catalogue sources](../docs/AREA_CATALOG.md) describe the checked date and corrections.

**Use Home Assistant location** fills the coordinate field for review. Alternatively, paste `latitude, longitude` as a single pair from a map. A Home Assistant system installed at the theatre should use the theatre location; a system installed elsewhere may have a different home configured. There is no automatic address geocoding or geographic district assignment.

The setup page stores only coordinates and selected area names in `/data/site.json`. It leaves MQTT credentials untouched and changes take effect on the collector's next loop. Once saved, this file takes precedence over those same fields in the add-on Configuration tab. Use the setup page for subsequent site edits; clear all chips to remove selections. To return to Configuration-tab-only control, stop the add-on and remove its `/data/site.json` using host access, then start it again.

Upgrading from 0.1.0 preserves your existing coordinates, single district and single council; they appear preselected. Keep the existing add-on folder, slug and instance ID to retain the database and MQTT identity. The product display name is now **Western Australia Bushfire Monitor**; internal identifiers stay unchanged for compatibility.

## Automatic MQTT setup

On a new installation, leave `mqtt_mode: auto`, host `core-mosquitto`, port `1883`, TLS off, and username/password empty. The monitor reads the broker service from Home Assistant and uses the supplied host, port, credentials, TLS setting and MQTT protocol. It never writes those credentials to options, site settings, SQLite, exports or browser responses.

Open Web UI shows whether MQTT is waiting, connecting or connected. Without a registered broker, setup and feed collection keep running. Start Mosquitto; the monitor retries automatically every 60 seconds while disconnected. It also rereads service credentials after a disconnect, allowing recovery when the registered password changes. A broker connection does not prove Home Assistant has accepted the MQTT integration: confirm that integration once if sensors do not appear.

Existing nonempty credentials, a different host/port or TLS enabled are treated as manual overrides even in auto mode, preserving earlier installations. To switch an existing installation to automatic setup, clear both credentials, restore the defaults above, save and restart. To use a broker outside Home Assistant or intentionally connect anonymously, select `mqtt_mode: manual`. MQTT option changes require a restart; location/area changes in Open Web UI do not.

This uses the [official service discovery API](https://contributors.home-assistant.io/apps/guides/services-discovery/), declared as `mqtt:want`. It does not install/start Mosquitto, create Home Assistant users, alter the MQTT integration or request broad Supervisor administration permissions.

## Options

| Option | Meaning and default |
|---|---|
| `latitude`, `longitude` | Optional manual WGS84 coordinates. Prefer the setup-page importer. Without both coordinates, location-based entities stay unavailable. |
| `location_name` | MQTT device display name; default `Western Australia Bushfire Monitor`. |
| `instance_id` | Stable lowercase identifier, default `wa_bushfire`. Unique on your MQTT broker. Keep it unchanged after installation. |
| `radii_km` | In **Open Web UI → Monitoring settings**, enter one distance or a comma-separated list. This saved value takes priority over Configuration. In Configuration YAML use a list, such as `[20]`. The default is `[5, 10, 20]`. |
| `bom_district_fbi` | Optional numeric district forecasts from the Bureau of Meteorology. Enable for personal or internal organisational use under the [BOM FTP terms](https://www.bom.gov.au/catalogue/anon-ftp.shtml). Save and restart. |
| `incident_types` | Default `Bushfire`, `Fire`, `Report of Smoke`. May also include `Burn Off`, `Structure Fire`, `Vehicle Fire`. |
| `fire_districts` | List of districts. Prefer searchable selection in Open Web UI. |
| `local_governments` | List of full council names. Prefer searchable selection in Open Web UI. Punctuation differences such as hyphens/slashes are normalized for matching. |
| `fire_district`, `local_government` | Legacy single-area options retained for upgrades. New installations use plural lists. |
| `poll_seconds` | All five feeds, default 600 seconds; minimum 300. Requests are sequential, never parallel retries. |
| `stale_seconds` | Default 1800; must be at least twice the polling interval. Applies independently to last successful retrieval and feed publication time. |
| `retention_days` | Default 365; 1–3650. Old attempts and snapshots are pruned hourly. Current snapshots remain for diagnosis even when stale. |
| `retain_raw` | Default true. Store compressed originals once per SHA-256 content hash. |
| `export_daily` | Default false. Produce daily recent CSVs under `/share/wa-bushfire-monitor/`. |
| `mqtt_mode` | Default `auto`; use the registered MQTT service unless custom broker settings were entered. `manual` uses the fields below directly. |
| `mqtt_host`, `mqtt_port` | Default `core-mosquitto`, `1883`. Leave unchanged for automatic setup. |
| `mqtt_username`, `mqtt_password` | Leave empty for automatic setup. Manual credentials take precedence; neither is logged or exported. |
| `mqtt_tls` | Default false for the internal broker. Set true and the appropriate port for TLS; system CA and hostname checks remain enabled. Custom private CA files are not supported in this release. |
| `discovery_prefix` | Default `homeassistant`; must match HA’s MQTT discovery prefix. |

Use one collector for these feeds on a shared network. Multiple independent installs, scripts and manual curl checks can collectively exceed provider limits even when each individual instance is throttled. Do not lower the minimum in source code. Provider limits can change: [Emergency WA terms](https://www.emergency.wa.gov.au/about).

## Entities and unknown states

Home Assistant assigns actual entity IDs. Use the MQTT device page to select them rather than assuming names from examples.

- Listed incident count at each radius and nearest listed incident distance.
- RSS bushfire warning area and warning level: Advice, Watch and Act, Emergency Warning, or No listed warning.
- CAP warning-area diagnostic, independent of RSS.
- Today/tomorrow fire danger entities for each selected district. The original generic today/tomorrow entities are retained for compatibility, but are unavailable when several districts are selected; they do not silently aggregate differing ratings.
- A Total Fire Ban entity for each selected council and an any-selected-council indicator. These can assert `on`; missing or unsupported declarations stay unavailable, never an authoritative `off`.
- Health per feed and overall collector health.

Per-feed states are `missing`, `missing_timestamp`, `failed`, `stale`, `clock_error`, or `ok`. A recent HTTP failure immediately makes dependent readings unavailable, while the last good snapshot remains in SQLite. A successful retry restores them only if the data is fresh. Old incident issue times do not by themselves make a current statewide list stale: a long-running incident may still be listed legitimately.

`collector_health` reports collection/geometry/CAP issues. An `ok` collector does not guarantee that your district or LGA has a published value. Every entity also carries diagnostic attributes and source timestamps. All operational state expires after 120 seconds without publication. MQTT Last Will and graceful shutdown mark the collector offline. State is not retained; discovery and availability are retained, and discovery is republished when Home Assistant announces it is online.

The warning-area test uses RSS polygons, including their boundary. It ignores centroid points as substitutes for warning boundaries. CAP expiry contradictions remain unknown. Non-bushfire warnings, smoke warning boundaries, evacuation routes and local harvest/vehicle movement bans are outside this release.

## Storage and exports

The database is `/data/monitor.sqlite3` inside the container. Do not copy an actively written SQLite file alone: WAL pages can contain newer commits. Include the add-on in HA backups, stop it before a manual file copy, or use the online backup command.

For occasional exports, run these commands **inside the add-on container** using a host administration method. The standard Terminal/SSH add-on is a different container; its `/data` is not this database.

```sh
python -m wa_bushfire_monitor export --table snapshots --output /share/wa-bushfire-snapshots.csv
python -m wa_bushfire_monitor export --table attempts --output /share/wa-bushfire-attempts.csv
python -m wa_bushfire_monitor backup --output /share/wa-bushfire-backup.sqlite3
```

Output files must not already exist. `--since` accepts a UTC Unix timestamp. CSV snapshots contain parsed JSON, source and receipt times, and original-body hashes; attempt CSVs include failures. Neither contains MQTT credentials. An SQLite backup contains compressed originals when enabled. Retain attribution and check data licensing before sharing exports; the software’s MIT licence does not relicense feed data.

For an easier routine export, enable `export_daily`. The first maintenance pass each Perth day exports from the start of the previous day through export time. These recent windows may overlap; deduplicate by snapshot/attempt ID. It does not backfill missed export days, but retained history can be exported manually. Daily CSV files are not automatically deleted: move/archive them regularly. Database pruning reuses SQLite pages rather than immediately shrinking the file. Monitor host disk space; storage needs depend on feed size and activity.

## Troubleshooting and first deployment

- **No device:** check the connection status in Open Web UI. For auto setup, start Mosquitto and accept Home Assistant’s discovered MQTT integration. For manual setup, check credentials, host, port and discovery prefix. Broker failure does not stop collection. Keep credentials out of diagnostic screenshots and issue reports.
- **Missing readings after start:** wait for the five-minute cooldown. Then inspect feed-health entities and add-on logs. HTTP failures are recorded with status codes without response text or secret URLs.
- **Stale despite HTTP success:** the source’s publication timestamp is old. Receipt of cached XML is not freshness. Avoid raising the stale threshold merely to hide the problem.
- **Fire ban unavailable:** expected unless the exact configured local government has a current all-day declaration. It is not an “off” reading.
- **CAP unavailable:** observed equal issue/expiry timestamps are deliberately not treated as an all-clear. RSS is separate.
- **Unknown rating:** check the district spelling and date coverage. The live RSS sample had two days, not four; no numeric FBI was included.
- **Invalid configuration:** both Supervisor and the program validate options. Check minimum polling, stale threshold, distinct radii and both-or-neither numeric coordinates.
- **Upgrade:** back up first, keep the same add-on identity and `/data`, install the new version and verify MQTT discovery. Schema version 1 is supported; newer unknown DB versions are rejected. Do not downgrade a database without a compatible backup.

For the theatre pilot, confirm coordinates, the applicable fire district and local government, then compare at least one day of snapshots against official information. Test an internet outage, broker restart and host reboot. Unknown or unavailable states should prompt a manual official check; they should never automatically reopen a venue or cancel a closure.

## Bundled dashboard cards

Version 0.4.0 includes six reusable cards. Leave `dashboard_cards: true`, start the add-on and check **Cards for your dashboards** in Open Web UI. Reload Home Assistant, then use **Edit dashboard → Add card → Western Australia**. Choose the sensor for each card. See [card instructions](../docs/CARDS.md).

The add-on mounts Home Assistant configuration at `/homeassistant` with write access, writes only its own `www/wa-bushfire-monitor/` files, and registers the module through the internal API. It does not edit dashboard layouts or internal storage files. A newly created `www` folder needs a one-time Home Assistant restart. YAML-managed resources require the entry displayed in Open Web UI. Disabling installation leaves existing files/resources intact. Save Configuration changes and restart the add-on to apply this option.

## Blank fire danger sensors: upgrade to 0.4.1

An MQTT template in earlier releases used `value_json.values`, which collides with Python's dictionary `values` method. Version 0.4.1 uses explicit dictionary lookup for all entities and republishes discovery on startup. Update and restart the existing add-on; do not delete/recreate MQTT devices or entities. Unique IDs, discovery topics and names remain unchanged. Allow the normal five-minute startup cooldown plus retrieval time for new feeds.

Each fire danger sensor exposes `feed_items_received`, `ratings_parsed`, `available_fire_districts`, `matched_district_name`, `forecast_target_date`, `forecast_issue_timestamp` (Unix seconds), `forecast_issue_time` (Perth ISO time), `rating_extraction_status` and `missing_reason`. The shared `sources.fire_danger_ratings` attributes distinguish retrieval status, HTTP status, semantic status, district matching and missing forecasts. `last_success` means accepted parsing; `last_retrieval_success` tracks HTTP 200 separately. Unknown item counts are null, not zero. On a parse failure, the old snapshot is retained for history but cannot produce an available rating; its timestamp is shown separately.

An explicit provider “No Fire Danger Ratings” group maps to **No Rating** with `official_no_rating`. It is not used as a fallback. Missing district/day/issue timestamp, invalid rating, failed/stale sources and malformed feeds remain unavailable with a reason. Forecast dates come from the bulletin title, cross-checked against each rating group; today/tomorrow use Australia/Perth, independently of the publication day. District matching normalizes whitespace/case and explicit Fire Weather District labels; it never drops North/South/Coastal/Inland qualifiers or uses substring matching.

CAP diagnostic counts count information blocks. The response checked on 6 December contained 14 blocks with expiry equal to issue time. `cap_expiry_anomaly_reasons` and `cap_expiry_examples` explain these cases. Such data cannot establish an active valid interval or an all-clear. RSS bushfire warnings and fire danger forecasts remain independent. See [investigation evidence](../docs/RATING_FIX_0_4_1.md).

## Compact dashboard cards

After updating, reload the Home Assistant browser/app. Search **Western Australia** in **Add card**. A single suitable sensor is chosen automatically; otherwise choose a readable district, council, radius or feed. Tap the reading for details.

Fire Danger offers **Layout → Wide forecast** with two or five days. Five days includes today; unpublished dates show **Not issued**. The observed official RSS contains two days, so a five-day selection does not guarantee five available ratings. Existing entities and card selections are preserved.

Use **Show** in the Fire Danger card editor to choose **Category only**, **FBI number**, or **Category and FBI**. Numeric FBI values are displayed only when supplied by a validated source. The current Emergency WA RSS has no FBI number, so FBI modes show **FBI unavailable** rather than estimating one from the category.

## Optional historical research

Version 0.5.0 can retain normalized Emergency WA revisions, collect multiple official BOM observation stations, create four AWST research snapshots, calculate daily weather summaries, export CSVs and make daily SQLite backups. It is disabled by default and failures do not stop live monitoring.

For the theatre pilot enable **Historical research collection** and enter station identifiers `95610`, `94615` and `94151`. Keep the observation interval at 1800 seconds or longer. Fire danger ratings are retained as issued categories; the add-on does not derive FBI values. The repository's `docs/RESEARCH.md` lists exact semantics and sources that remain blocked.
