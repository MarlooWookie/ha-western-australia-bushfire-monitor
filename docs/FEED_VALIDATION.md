# Feed validation — 5 December 2026 (Australia/Perth)

Each designated endpoint was fetched once directly over HTTPS during development. All five returned HTTP 200 and `application/xml`. Subsequent parser checks used those saved responses, without repeatedly contacting the provider. The exact response hashes, lengths, roots and HTTP dates are recorded in [feed-validation-evidence.json](feed-validation-evidence.json). Raw live bulletins are deliberately not included in this repository; the original fixtures are synthetic. The 0.4.1 regression update adds minimized observed-format examples; see [6 December investigation](RATING_FIX_0_4_1.md).

## Results

| Endpoint | Observed format | Parsed result |
|---|---|---|
| `https://api.emergency.wa.gov.au/v1/rss/warnings` | RSS 2.0; GeoRSS comma-separated latitude/longitude polygon pairs; WGS84 point fields; HTML description; item GUID and issue time | 10 warning items. No polygon validation errors in this sample. |
| `https://api.emergency.wa.gov.au/v1/rss/incidents` | RSS 2.0; type encoded at start of title; WGS84 latitude/longitude; GUID; description containing custom HTML elements | 70 incidents, including non-fire categories that are not selected by default. |
| `https://api.emergency.wa.gov.au/v1/rss/total-fire-bans` | RSS 2.0; dated bulletin; HTML paragraph introducing LGA list, followed by `li` entries containing a full LGA name and duration | 1 dated bulletin, 24 all-day local government entries. No authoritative negative/no-ban record. |
| `https://api.emergency.wa.gov.au/v1/rss/fire-danger-ratings` | RSS 2.0; dated bulletins; HTML headings and district lists grouped by rating | 2 bulletins, 98 district/date records. Today and tomorrow only in this sample. No numerical FBI. |
| `https://api.emergency.wa.gov.au/v1/capau` | EDXL-DE 1.0 `EDXLDistribution` containing CAP 1.2 alerts in `contentObject/xmlContent/embeddedXMLContent` | 10 alerts, all with `expires` equal to `sent`. These are semantically ambiguous, despite structurally valid XML. |

The observed RSS namespace URIs include `https://www.ogc.org/standard/georss/` and `https://www.w3.org/2003/01/geo/wgs84_pos#`. The parser also handles the usual HTTP namespace variants. The CAP response is **not** an Atom index and does not require fetching individual alert links.

## CAP interpretation

The sample reports active-looking bushfire headlines but gives every alert an expiry equal to its issue time. Treating these timestamps mechanically could incorrectly remove listed warnings. The implementation records the original timestamps, marks them as expiry anomalies, leaves the CAP boundary indicator unknown and preserves the independent RSS boundary indicator. The RSS response itself supplied usable polygons.

Zero-radius CAP circles appeared alongside polygons; they are treated as centroid placeholders, not geographic warning areas. Valid positive-radius circles are supported and tested synthetically, but were not observed live. Normal future expiry, cancellation, update references and Test-status filtering have synthetic tests; those alternate live responses still need field validation.

## Provider limits and terms

[Emergency WA’s About/terms page](https://www.emergency.wa.gov.au/about) specifies a minimum of five minutes between automated requests to each designated feed. That limit overrides the sampled RSS `ttl` of one minute. Automated access is restricted to the designated public feeds. The add-on uses only the five supplied URLs, refuses redirects, and never follows web-page links or discovers private endpoints.

The default polling interval is ten minutes. The hard five-minute floor applies to failures, restarts and manual runtime scheduling as well. Retry-After and error backoff can make intervals longer. Limits can change; review the linked terms before a public release and periodically afterwards.

## Unvalidated formats and limitations

- Empty RSS channels are covered by synthetic fixtures, not a live empty response from this check. A valid empty feed is distinct from a malformed/error page.
- Total Fire Ban partial-day periods, explicit cancellations and authoritative statewide negative declarations have not been observed. Unmatched or unsupported entries yield unknown; the program does not guess an `off` state.
- Rating group wording and district spelling are validated against this sample. Changed bulletin templates may cause a parse failure or missing district reading until a new fixture and parser update are reviewed.
- No automatic district/LGA spatial lookup is included. Users must confirm these against official information. A geographic radius is not a fire weather district.
- Warning polygons with holes, dateline crossing, GML geometry and CAP delta-only streams are not supported as complete spatial coverage.
- The service has not been installed on the theatre’s HAOS instance or a physical Raspberry Pi 5. ARM64 and AMD64 containers are the available local validation environment.
- Weather Chaser local/district FBI automation, BOM observation product formats/access, and DataQuoll endpoints/authentication remain unvalidated for runtime use. See [OPTIONAL_PROVIDERS.md](OPTIONAL_PROVIDERS.md).

These results establish format compatibility for captured responses, not a promise of continued provider availability or completeness. No feed data proves a property is safe.
