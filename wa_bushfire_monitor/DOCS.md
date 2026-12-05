# Installation and operation

## Prerequisites

- Home Assistant OS with an ARM64 or AMD64 host; Raspberry Pi 5 uses ARM64.
- A reachable MQTT broker and the Home Assistant MQTT integration configured with discovery enabled. Your existing Mosquitto add-on can be used.
- Working DNS, internet access to the designated feeds, an accurate system clock and storage for the history database.

The add-on exposes no ports and requests no privileged host access, Docker socket, Supervisor API token or Home Assistant API token. `/data` persists the database and configuration; `/share` is used only for requested exports. MQTT credentials are supplied in add-on options, never source code.

## Local trial

1. Copy this complete add-on directory to `/addons/wa_bushfire_monitor` on the HAOS host through a host-access method you already use. A Terminal/SSH add-on may not have that host directory mounted; do not confuse `/config/addons` with `/addons`.
2. Reload the store and install **WA Bushfire Monitor** from local add-ons. Recent Home Assistant versions call add-ons “Apps”; on the supplied theatre installation the menu may still say Add-ons.
3. Configure the options below. Enter real coordinates; the `null` defaults deliberately prevent accidental monitoring of a sample location.
4. Enter an existing MQTT user/password or create a dedicated broker user. `core-mosquitto:1883` is the usual internal Mosquitto add-on address. The add-on does not automatically obtain Supervisor-managed credentials.
5. Start the add-on. Each restart introduces a five-minute cooldown before feed requests. MQTT discovery and missing/stale health entities appear during that cooldown.
6. Check **Settings → Devices & services → MQTT** for the device named by `location_name`. Compare its readings with the official website before using it in a venue workflow.
7. Enable Start on boot and include the add-on in Home Assistant backups. Do not enable unattended upgrades during the initial pilot.

After publication, adding the Git repository URL in the store’s Repositories menu replaces steps 1–2. The repository intentionally has no `image` setting, so Supervisor builds from the supplied Dockerfile.

## Options

| Option | Meaning and default |
|---|---|
| `latitude`, `longitude` | Required decimal WGS84 coordinates. South latitude is negative. No default site. |
| `location_name` | MQTT device display name; default `WA Bushfire Monitor`. |
| `instance_id` | Stable lowercase identifier, default `wa_bushfire`. Unique on your MQTT broker. Keep it unchanged after installation. |
| `radii_km` | 1–8 distinct thresholds, 0.1–500 km; default `[5, 10, 20]`. |
| `incident_types` | Default `Bushfire`, `Fire`, `Report of Smoke`. May also include `Burn Off`, `Structure Fire`, `Vehicle Fire`. |
| `fire_district` | Exact official district name, case-insensitive. Blank disables matching. |
| `local_government` | Full official name such as `Shire of Mundaring`. Exact case-insensitive match; blank disables matching. |
| `poll_seconds` | All five feeds, default 600 seconds; minimum 300. Requests are sequential, never parallel retries. |
| `stale_seconds` | Default 1800; must be at least twice the polling interval. Applies independently to last successful retrieval and feed publication time. |
| `retention_days` | Default 365; 1–3650. Old attempts and snapshots are pruned hourly. Current snapshots remain for diagnosis even when stale. |
| `retain_raw` | Default true. Store compressed originals once per SHA-256 content hash. |
| `export_daily` | Default false. Produce daily recent CSVs under `/share/wa-bushfire-monitor/`. |
| `mqtt_host`, `mqtt_port` | Default `core-mosquitto`, `1883`. |
| `mqtt_username`, `mqtt_password` | Broker credentials. Password uses the HA password field; neither is logged or exported. |
| `mqtt_tls` | Default false for the internal broker. Set true and the appropriate port for TLS; system CA and hostname checks remain enabled. Custom private CA files are not supported in 0.1.0. |
| `discovery_prefix` | Default `homeassistant`; must match HA’s MQTT discovery prefix. |

Use one collector for these feeds on a shared network. Multiple independent installs, scripts and manual curl checks can collectively exceed provider limits even when each individual instance is throttled. Do not lower the minimum in source code. Provider limits can change: [Emergency WA terms](https://www.emergency.wa.gov.au/about).

## Entities and unknown states

Home Assistant assigns actual entity IDs. Use the MQTT device page to select them rather than assuming names from examples.

- Listed incident count at each radius and nearest listed incident distance.
- RSS bushfire warning area and warning level: Advice, Watch and Act, Emergency Warning, or No listed warning.
- CAP warning-area diagnostic, independent of RSS.
- Today/tomorrow fire danger categories for the configured district.
- Total Fire Ban listed today. This release can assert `on`; it cannot establish an authoritative `off` from a positive-only feed.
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

- **No device:** check MQTT integration, credentials, host, port and discovery prefix. Broker failure does not stop collection. Keep credentials out of diagnostic screenshots and issue reports.
- **Missing readings after start:** wait for the five-minute cooldown. Then inspect feed-health entities and add-on logs. HTTP failures are recorded with status codes without response text or secret URLs.
- **Stale despite HTTP success:** the source’s publication timestamp is old. Receipt of cached XML is not freshness. Avoid raising the stale threshold merely to hide the problem.
- **Fire ban unavailable:** expected unless the exact configured local government has a current all-day declaration. It is not an “off” reading.
- **CAP unavailable:** observed equal issue/expiry timestamps are deliberately not treated as an all-clear. RSS is separate.
- **Unknown rating:** check the district spelling and date coverage. The live RSS sample had two days, not four; no numeric FBI was included.
- **Invalid configuration:** both Supervisor and the program validate options. Check minimum polling, stale threshold, distinct radii and required numeric coordinates.
- **Upgrade:** back up first, keep the same add-on identity and `/data`, install the new version and verify MQTT discovery. Schema version 1 is supported; newer unknown DB versions are rejected. Do not downgrade a database without a compatible backup.

For the theatre pilot, confirm coordinates, the applicable fire district and local government, then compare at least one day of snapshots against official information. Test an internet outage, broker restart and host reboot. Unknown or unavailable states should prompt a manual official check; they should never automatically reopen a venue or cancel a closure.
