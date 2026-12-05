# Optional providers and future adapters

Version 0.1.0 makes no requests to these providers and contains no unused API-key fields. Its five Emergency WA feeds function without a paid account.

## Weather Chaser district and local FBI

The public [fire danger pages](https://theweatherchaser.com/fire) display district numerical FBI information. This does not establish permission to collect it automatically. [Terms A.5](https://theweatherchaser.com/tc) require prior written consent for programmatic extraction; other subscription terms also restrict automated and embedded access. No scraper or undocumented endpoint is included.

Before implementing an adapter, obtain a permitted feed/API and written scope for automated collection, storage and any redistribution. Then capture a permitted sample with district and local identifiers, forecast dates, issue/revision timestamps and units. Test district versus local values separately, absent values, zero FBI, revised forecasts and timezone rollover. Do not infer official ratings from numerical FBI bands: the issued rating may differ. A subscription alone is not treated as automation consent.

## BOM observations

[BOM Weather Data Services](https://www.bom.gov.au/catalogue/data-feeds.shtml) documents designated machine-readable data products, including observation services. The [copyright notice](https://www.bom.gov.au/other/copyright.shtml) and product-specific terms must be reviewed for the intended deployment. The free anonymous service describes non-commercial restrictions, so permission cannot be assumed for every theatre, business or public redistribution scenario.

No BOM HTTP JSON or private web-application endpoint was tested or enabled. A future adapter needs a specifically permitted station/product, a successful sample retrieval and a validated timestamp/unit schema. It must distinguish station observation time from retrieval time; absent temperature/humidity/wind must remain missing rather than zero. Station coordinates and observing height matter when interpreting conditions at a venue. BOM observations do not produce a substitute official fire danger rating.

## DataQuoll / SLIP

The initial user has applied for a DataQuoll key. No key, account access, product schema, endpoint or rate-limit agreement was available for validation. Do not paste a key into source, fixture data or an issue report.

When the API contract is available, implement a separate opt-in adapter with:

1. Explicit, allowlisted product URLs and documented usage rights, attribution and rate limits.
2. Runtime password-type configuration or an appropriate mounted secret; no query-string secrets, logging of credentials, or inclusion in CSV/SQLite snapshots.
3. Redacted permitted fixtures covering authentication failure, pagination, truncation, coordinates/CRS, missing data and source timestamps.
4. Persistent per-provider scheduling and independent availability, with empty versus failed response semantics.
5. Separate entity names/source attribution. Do not merge a second source into official warning state without tested precedence and deduplication rules.

There are intentionally no nonfunctional adapter switches. Add configuration options and discovery entities only when an adapter is implemented, permitted and tested.
