# Western Australia dashboard cards

Bundled with add-on **0.4.0**, experimental. These are six reusable custom cards in Home Assistant's **Add card** picker, with visual sensor selectors. Add any combination to your own dashboards. Each copy can use a different district, council, radius or forecast day. No full-dashboard template or YAML editing is required after resource installation.

The cards use the monitor's existing MQTT sensors. They make no feed requests and contain no credentials, external scripts or package dependencies. They follow Home Assistant's theme and offer sensor details and an Emergency WA link.

## Install with the add-on

The six cards are included in add-on **0.4.0**. No separate download, repository or HACS installation is needed.

1. Install or update the add-on, then start it. Leave **Install dashboard cards** enabled in Configuration.
2. Open **Open Web UI** and check **Cards for your dashboards**. The installer copies the bundled module and registers it with Home Assistant automatically. Temporary API failures are retried without stopping monitoring.
3. If this is the first time Home Assistant's `www` folder has been created, restart Home Assistant once so it can serve the file. Open Web UI includes a reminder.
4. Reload Home Assistant in each browser or Companion app. Open your dashboard → **Edit dashboard → Add card**, then search **Western Australia**.
5. Choose a card and select its sensor. Repeat for each district, council, forecast day or radius you want to display.

The add-on needs writable access to Home Assistant's configuration folder. It writes its card module and lock file only under `www/wa-bushfire-monitor/`, and registers resources using Home Assistant's API. It does not edit dashboard layouts, `configuration.yaml` or internal `.storage` files.

### YAML-managed resources

If you explicitly manage dashboard resources in YAML, the file is still installed automatically. Open Web UI shows the exact resource entry to add to your existing `lovelace.resources` list. Reload resources after saving. Do not register the file twice. A newly created `www` folder still needs a one-time Home Assistant restart.

## Available cards

| Card picker entry | Sensor to select |
|---|---|
| Western Australia · Fire danger | A selected district's today **or** tomorrow fire danger sensor. Add one card for each district/day you want. |
| Western Australia · Total Fire Ban | A council's ban binary sensor, or the combined selected-councils indicator. |
| Western Australia · Bushfire warning | The listed bushfire warning **level** sensor, not the warning-area binary sensor. |
| Western Australia · Nearby incidents | The listed incident count for your chosen radius. |
| Western Australia · Nearest incident | The nearest listed incident distance sensor, in kilometres. |
| Western Australia · Monitoring health | Collector health or a feed-health sensor. |

The sensor selector searches Home Assistant entities. Use sensors belonging to the Bushfire Monitor device; unrelated sensors may share the same state values. The original sensor name stays visible below the reading so users can see which district, day, council or radius is selected. Give your sensor a descriptive name if you rename it in Home Assistant.

A card starts with **Sensor not available** until you select a sensor. No real sensor is guessed for you, and no simulated reading is shown in the picker preview. Selecting a sensor creates a live preview.

## Meaning and limitations

Fire danger categories have labelled colours. Missing/unavailable readings stay visibly unavailable, never zero or an all-clear. A ban is declared only for an `on` reading; `off` means **Ban not confirmed** because the monitor does not establish authoritative no-ban status. Zero incidents means none listed within that radius, not no risk. Distances refer to incident points, not fire edges. Passing monitoring checks describe data collection, not location safety.

Cards display the selected sensor's state; source freshness and MQTT expiry are enforced by the monitor/integration, not independently recomputed in the browser. The card does not turn an unavailable sensor into a cached valid reading. Forecasts for multiple districts should use per-district sensors; the legacy generic forecast is unavailable when several districts are selected.

## Update or troubleshoot

- Update and start the add-on to update the bundled cards. UI-managed resource URLs receive a content hash automatically; YAML-managed resources need the updated entry shown in Open Web UI. Reload each browser/device. Existing dashboard configurations remain.
- If cards are missing from the picker, check the installer status in Open Web UI. Its resource URL should serve JavaScript on your Home Assistant origin. If it returns 404 after creating `www`, restart Home Assistant once, then reload the browser.
- If the card is present but has no data, check that its sensor exists and has a reading under the MQTT device. New monitor starts have a five-minute feed cooldown.
- The card pack is experimental. Automated tests cover registration, state interpretation, card update behaviour and editor events using a lightweight DOM test harness. Appearance and editor integration on a running Home Assistant installation still require a pilot check; they have not been verified in a real frontend here.

Manual YAML remains available, for example:

```yaml
type: custom:western-australia-fire-danger
entity: sensor.replace_with_your_district_today_sensor
name: Fire danger today
show_details: true
```

Other card types use the suffixes `fire-ban`, `bushfire-warning`, `nearby-incidents`, `nearest-incident` and `feed-health` after `custom:western-australia-`.

References: [Home Assistant resource registration](https://contributors.home-assistant.io/frontend/custom-ui/resources/) and [custom-card editor and picker](https://contributors.home-assistant.io/frontend/custom-ui/card-editor/).

Disabling automatic installation or uninstalling the add-on leaves installed card files and resources in place so existing dashboards do not break. Remove those resources and `www/wa-bushfire-monitor/` manually only when no dashboards use them. Legacy manually installed resource registrations are migrated; the old file is left untouched. Include Home Assistant configuration in backups.
