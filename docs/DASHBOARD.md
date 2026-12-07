# Add the bushfire dashboard example

For individual cards in Home Assistant’s **Add card** picker with visual sensor selection, use the [bundled cards](CARDS.md). This page describes the alternative YAML example built from standard cards.

The [dashboard example](../examples/dashboard.yaml) uses Home Assistant's built-in Markdown, Grid and Entities cards. No HACS cards or themes are required. It follows the dashboard's light/dark theme and uses two columns with separate cards for forecasts, warnings, bans and nearby incidents.

## Install

1. Open **Settings → Devices & services → MQTT** and find the monitor device. Open each relevant entity and copy its entity ID from its settings.
2. Download or open `examples/dashboard.yaml`. Replace its example entity IDs with your actual IDs. Names depend on your device name and installation history; these examples are not guaranteed to match.
3. For fire danger, use the **today and tomorrow sensors for a specific selected district**, and put that district's name in the two card titles. If you monitor several districts, duplicate those two cards for each district. The generic single-district sensors are unavailable when several districts are selected.
4. For fire bans, use the combined selected-councils indicator, or duplicate the ban card for each council using its individual sensor and name in the title.
5. Open the dashboard you want to edit, select **Edit dashboard → Add card → Manual**, paste the complete YAML and save. Create a separate dashboard first if you want to keep your existing overview untouched.
6. Check each card against the MQTT device's entity readings. If a card says unavailable unexpectedly, check its entity ID first. Remove distance cards for radii you have not configured, or duplicate one and update both the entity and title for another radius.

The add-on installs the reusable custom cards automatically, but does not insert or replace dashboard layouts. This optional native-card YAML example must be pasted or edited separately. No add-on restart is required for dashboard changes.

## What the presentation means

Cards show short readings with icons. Missing readings stay Unavailable. No Rating is an issued category. Fire bans distinguish Declared from Not confirmed. Zero is shown only for a numeric zero. Distance refers to an incident point, not a fire perimeter. See [card meanings](CARDS.md) for details.

This native YAML example needs manual entity IDs. For automatic selection and readable dropdowns, use the bundled custom cards instead. No live Home Assistant visual acceptance test has been performed for this example.
