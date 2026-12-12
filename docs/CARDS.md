# Western Australia dashboard cards

Bundled with add-on **0.5.1**, experimental. One automatic overview dashboard and six reusable cards for your own dashboards; no separate repository, HACS installation or runtime dependencies.

## Add a card

1. Update/start the add-on with **Install dashboard cards** enabled.
2. Check **Cards for your dashboards** in **Open Web UI**. Installation and resource registration are automatic. Temporary API failures are retried.
3. If Home Assistant's `www` directory was created for the first time, restart Home Assistant once. Otherwise reload the browser or Companion app.
4. Open your dashboard → **Edit dashboard → Add card** and search **Western Australia**.
5. Choose a card. A single suitable source is selected automatically. If there are several choices, select a readable district, council, radius or feed from the editor dropdown.

You do not need to find an entity ID. Fire danger defaults to Today when only one district is available. Monitoring defaults to overall collector health. Existing saved selections are preserved. Several installations or districts require an explicit choice.

## Automatic Bushfire dashboard

Choose **Western Australia · Bushfire dashboard** for the ready-built view. It discovers entities through the add-on's MQTT metadata; its editor uses readable installation and fire-weather-district names rather than entity IDs.

The dashboard includes:

- today's fire danger plus up to five published forecast dates;
- current listed warning, fire-ban state and nearest reported incident;
- every configured incident radius; and
- Recorder history for the widest incident radius and nearest-incident distance.

Choose a 24-hour, 7-day or 30-day history range. Charts use Home Assistant's authenticated local history API and make no outside request. They appear after Home Assistant Recorder has retained at least two valid numeric readings. Missing, unavailable and malformed values are excluded rather than plotted as zero. Fire-danger categories remain forecast tiles because they are categories, not a continuous measurement. FBI is charted nowhere unless an official numeric value is actually supplied.

| Card | Shows | Editor choice |
|---|---|---|
| Fire danger | Issued category and district | District and day |
| Total Fire Ban | Declared, Not confirmed or Unavailable | Council |
| Bushfire warning | Warning level, None listed or Unavailable | Location |
| Incidents | Listed incident count | Radius |
| Nearest incident | Distance in kilometres | Location |
| Monitoring | Collection status and a short issue when available | Feed |

Tap a reading for sensor details. The small external-link icon opens Emergency WA on the hazard cards. Icons, colour and text work together; colour is never the only indicator. Cards follow Home Assistant's theme.

## Wide Fire Danger card

In the card editor choose **Layout → Wide forecast**. Choose **Today and tomorrow** or **Five days — when published**. In Sections dashboards this requests the full 12-column width; Compact requests six columns. Dates wrap into additional rows on phones. Other dashboard layouts control the available width.

Use **Show** to choose **Category only**, **FBI number**, or **Category and FBI**. Category only remains the default for existing cards. An FBI number is displayed only when the selected sensor carries a validated numeric `fire_behaviour_index`; the card does not convert rating bands into a number. With the current Emergency WA category-only feed, FBI modes display **FBI unavailable**.

Five days means today plus the next four days, using Australia/Perth dates. Both today's and tomorrow's district sensors carry the same upcoming forecast attributes. The validated RSS response contained two days, not five. The card never generates ratings for absent dates and makes no additional feed requests.

- **No Rating**: the provider explicitly issued that category.
- **Not issued**: the fresh, matched feed has no rating for that date.
- **Unavailable**: the source, matching, parsing or selected sensor cannot provide a trustworthy value.

An unavailable selected sensor withdraws all displayed forecast values. Forecast freshness is enforced by the monitor and MQTT availability. Extra missing dates do not degrade collector health beyond the existing today/tomorrow checks.

## Updates and troubleshooting

Update/start the add-on and reload each browser/device. Resource URLs receive a content hash automatically. Existing card types, entity IDs and explicit sensor choices remain valid; do not delete MQTT entities. The old `show_details` setting is accepted but no longer adds explanatory paragraphs.

If a card says **No sensor found · Check the MQTT device**, it has not found an entity carrying the metadata required for that card type. This does not prove the add-on is stopped. Check that the add-on is running, its MQTT device/entities exist, the relevant location or area is configured, and the browser has loaded the current card resource. Then reopen the card editor. New starts have a five-minute feed cooldown. If the card is missing from the picker, check installation status in Open Web UI. A new `www` folder may need a Home Assistant restart to resolve a 404.

For YAML-managed dashboard resources, add the exact resource entry shown in Open Web UI to your existing `lovelace.resources`. Do not register it twice. Manual card YAML is optional:

```yaml
type: custom:western-australia-fire-danger
entity: sensor.replace_with_your_district_today_sensor
view: forecast
forecast_days: 2
```

The automatic view uses `custom:western-australia-bushfire-dashboard`. Other card suffixes are `fire-ban`, `bushfire-warning`, `nearby-incidents`, `nearest-incident` and `feed-health` after `custom:western-australia-`.

## Meaning and installation boundaries

Ban `off` is shown as **Not confirmed**, not an authoritative absence of a ban. Zero incidents means none listed within the chosen radius. Distance is to a reported incident point, not a fire edge. Monitoring status describes collection, not location safety. These explanations belong here and in sensor details rather than filling each card.

The installer writes only under `www/wa-bushfire-monitor/` and registers resources through Home Assistant's API. It does not edit dashboards or `.storage`. Uninstalling leaves installed resources/files in place so dashboards do not break; remove them only after removing their cards. Include Home Assistant configuration in backups.

Automated checks include real-browser light/dark and narrow-width previews with Home Assistant element stubs. The actual Home Assistant picker/editor and Sections resizing still need a pilot check on your installation.

Design references: [native Tile card](https://www.home-assistant.io/dashboards/tile/), [Mushroom](https://github.com/piitaya/lovelace-mushroom), and [Home Assistant custom-card layout](https://contributors.home-assistant.io/frontend/custom-ui/card/). No third-party card code is bundled.
