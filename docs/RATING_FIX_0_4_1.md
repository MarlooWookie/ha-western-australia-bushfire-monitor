# Blank fire danger readings: investigation and fix

Release **0.4.1**, 6 December 2026 (Australia/Perth).

## Confirmed defect

The previous discovery template used `{{ value_json.values.KEY }}`. In Jinja, attribute lookup takes priority over dictionary lookup, so `values` resolves to the dictionary method. The subsequent key is undefined and renders as an empty string. A regression test reproduces the blank using a valid `High` payload. This explains how parsing, source health and MQTT could succeed while Home Assistant displayed blank readings. The template affects other numeric and binary entities too, so the correction applies to all discovery templates.

The replacement uses explicit dictionary lookup, handles missing/null/blank values, preserves numeric zero and false, and never renders an empty state. Blank values supplied to Publisher are converted to null and their availability is set offline. Numeric MQTT sensors use Home Assistant's documented `None` unknown sentinel; text/binary templates use `unknown`, with per-entity availability controlling the displayed unavailable state. Only discovery-removal messages intentionally use MQTT empty payloads, never sensor states.

## Live response validation

One HTTPS request was made to each of the [official fire danger RSS](https://api.emergency.wa.gov.au/v1/rss/fire-danger-ratings) and [CAP feed](https://api.emergency.wa.gov.au/v1/capau). The existing five-minute minimum and ten-minute runtime default remain unchanged. All subsequent checks replay saved responses offline. [Hashes, HTTP dates and sizes](rating-fix-evidence-2026-12-06.json) identify the inspected originals; raw originals are not shipped.

The rating response was RSS 2.0 with two dated items, HTML paragraphs naming the rating and target date, and following district lists. It contained **98 records: 49 districts for 6 December and 49 for 7 December**. The original parser could extract these records; the principal fault was downstream in the state template. Swan Inland North matched exactly and had `High` for both dates in this saved response. This is historical test evidence, not a current forecast recommendation.

Item publication time was **6 December 2026 at 04:35 +08:00** for both days; channel build time was **14:13:17 +08:00**. Forecast dates come from item titles and must agree with each rating group. Publication date is not substituted for forecast date. Local today/tomorrow uses `Australia/Perth`; a regression crosses 16:00 UTC into the next Perth day. No inference is made that RSS contains all four days advertised by the website.

Matching now normalizes whitespace, case and explicit `Fire Weather District:` prefixes or `Fire Weather District` suffixes. It preserves geographical qualifiers and rejects duplicate normalized district/day records. All 49 observed districts are exercised for both days; no district is hardcoded in runtime logic. Existing identity generation is intentionally unchanged.

An explicitly listed No Fire Danger Ratings group yields `No Rating` and `official_no_rating`. Missing district/date/issue time, unsupported ratings, malformed XML, stale snapshots and unavailable sources never substitute No Rating or zero. Unknown rating groups fail the whole bulletin rather than silently accepting partial extraction.

## Diagnostics

Individual rating attributes expose item/parsed counts, available district names, matched name, target date, issue timestamp and Perth-formatted issue time, extraction status and missing reason. Shared source attributes separate HTTP retrieval (`retrieval_status`, `http_status`, `last_retrieval_success`) from semantic parsing (`semantic_status`, `last_success`) and selection (`district_matching`, `missing_forecasts`). A fresh but unmatched feed is `district_unmatched`; missing target dates/issues are `forecast_incomplete`; a valid zero-item rating feed is `empty_feed`.

When a new attempt fails parsing, prior snapshots remain in SQLite history but their ratings are unavailable. Current-attempt item counts are null if the XML cannot be inspected, and accepted rating count is zero. Snapshot timestamps identify any retained historical matching context. Old pre-upgrade snapshots may have unknown item counts/legacy status until the next successful poll.

## CAP findings

The captured CAP response contained **14 Actual/Public alerts with 14 information blocks**. Every `expires` value equalled its alert's `sent` timestamp; `onset` also used that time. ISO offsets and fractional seconds parse correctly, and equivalent `+08:00`/`Z` values compare equally. The 14 anomalies are present in the source, not caused by UTC/Perth conversion.

The fix retains conservative handling, adds reason counts and bounded timestamp examples, and also rejects expiry at/before effective time. Valid intervals use `effective <= now < expires`; exact expiry is not active. Tests cover that boundary and same-instant timestamps with different offsets. Contradictory intervals cannot establish an all-clear. RSS warnings and danger ratings remain independent of CAP. Minimal CAP fixtures remove actual identities, warning prose and locations.

From 0.5.1, these known provider-content anomalies remain visible in CAP diagnostics and keep the CAP warning-area entity unavailable, but do not by themselves mark the overall collector unhealthy. The independent RSS warning feed continues to determine its own health and warning entities.

## Validation and upgrade

- 156 Python tests, including real-response-derived forecasts, Jinja rendering, diagnostics and malformed/stale cases.
- Seven card behaviour tests.
- A frozen baseline from the 0.4.0 image verifies **115 discovery definitions** across all 49 districts: names, unique IDs, topics and availability definitions are unchanged.
- ARM64 and AMD64 image builds; real broker pipeline tests render received discovery templates and attributes and verify stale transitions.

Publish the prepared 0.4.1 files to the existing repository, then update and restart the existing add-on. Discovery is refreshed automatically on connection. Do not delete the MQTT device or recreate entities. Wait through the usual five-minute startup cooldown and retrieval time, then inspect the sensor state and new diagnostic attributes. Keep your existing configured district spelling to preserve its hashed identity; normalization affects matching, not identity generation.

The fix has not been deployed to the user's HAOS instance from this environment. Jinja and real MQTT tests exercise the failing path, but final confirmation in the installed Home Assistant instance remains necessary. Optional providers, numerical FBI and unvalidated feed variants remain outside this release.

References: [Jinja attribute/item lookup](https://jinja.palletsprojects.com/en/stable/templates/#variables) and [Home Assistant MQTT sensor states and templates](https://www.home-assistant.io/integrations/sensor.mqtt/).
