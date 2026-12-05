# Architecture

```text
Five allowlisted Emergency WA URLs
    → durable scheduling reservation → bounded HTTPS GET
    → strict RSS / EDXL-CAP parser → SQLite transaction
    → location/date/health evaluation → MQTT Discovery + expiring state
                                  ↘ local status.json
SQLite originals + snapshots + attempts → CSV / online backup
```

## Network and scheduling

URLs are constants, not configurable arbitrary endpoints. No page links, redirects, CAP resources or RSS enclosures are followed. The HTTP client uses certificate validation, a descriptive User-Agent, no automatic retry and a four-MiB body ceiling. XML DTDs/entities are prohibited. HTML descriptions are parsed as structure and text, never executed or rendered.

The scheduler writes `next_due` before HTTP I/O. Success and failure both impose at least 300 seconds from completion; the default is 600. Failure backoff grows up to 24 hours. Numeric and HTTP-date Retry-After values can extend that delay without a cap. In-process monotonic guards prevent a wall-clock jump from advancing a request; persisted deadlines and a restart cooldown protect against process restarts. A per-database file lock excludes simultaneous service processes. Separate databases/hosts are not coordinated.

## Storage schema, version 1

| Table | Purpose |
|---|---|
| `attempts` | Start/completion time, status, HTTP code, sanitized error category, associated snapshot and body hash. Interrupted requests are marked on restart. |
| `snapshots` | Immutable normalized statewide data, provider timestamp and retrieval timestamp. Every successful retrieval gets a row, even when unchanged. |
| `bodies` | SHA-256-addressed gzip original response bytes, including parse failures. Not populated when raw retention is disabled. |
| `sources` | Current accepted snapshot, last successful collection, errors, failure count and persisted schedule. |
| `metadata` | MQTT discovery manifest and last daily export date. No passwords. |

SQLite uses WAL and foreign keys. Pruning retains current snapshots and any snapshots referenced by retained attempts; unreferenced bodies are removed. A parser failure preserves the last good snapshot for history but withdraws its live values. Snapshots store statewide provider data, not a historical copy of the location configuration or derived MQTT readings. If changing a site's location/radii during research, separately retain the dated non-secret configuration so historical calculations can be reproduced.

## Geographical and temporal interpretation

Coordinates use latitude/longitude order. Distances use the haversine formula. Warning polygons accept the observed comma-pair syntax and standard GeoRSS whitespace pairs, require closed non-degenerate rings and reject self-intersections. The planar point-in-polygon test is intended for WA areas; it includes boundaries. Dateline-crossing polygons are rejected. It does not calculate distance to a fire perimeter, handle polygon holes or infer shapes from prose.

Each feed's build/distribution time controls freshness separately from successful HTTP receipt. Date-based forecasts/bans use Australia/Perth. RSS item dates are issue times, not expiry times. The current RSS listing is treated as a snapshot; absence of an RSS warning means only “not listed”, not “safe”. CAP Actual/Public messages are parsed with effective/expiry times, circles and polygons. Updates/cancellations suppress references within a returned snapshot. Historical delta-only CAP streams and multi-language selection are not validated; the designated endpoint was observed as a current EDXL distribution.

RSS and CAP are never added together for warning counts and never allowed to cancel each other's indicators. CAP with an absent or contradictory expiry cannot establish that no warning applies. This is particularly relevant to the live sample documented in FEED_VALIDATION.md.

## Availability and failure isolation

The MQTT network loop reconnects independently. Collection continues if the broker is unavailable. Publication waits for acknowledgements; a failed sequence retries discovery and state later. Every entity requires both collector and individual availability, plus a 120-second state expiry. Unknown values have individual availability set offline. Last Will marks the whole device offline after unexpected disconnect; graceful shutdown publishes the same state.

Changing radii removes obsolete discovery topics on the next successful connection. Changing the instance ID or discovery prefix uses the saved manifest to remove former discovery topics; this can create new HA entities and should be avoided after deployment. Broker history is not an archive: SQLite is.

## Setup interface (0.2.0)

The ingress-only HTTP service runs on port 8099 without a host port mapping. Production connections are restricted to the actual Supervisor peer (172.30.32.2); forwarded headers do not bypass that check. API access requires an identified ingress user. Writes additionally require an unpredictable CSRF token and a bounded JSON request. Assets are local, no arbitrary file paths are served, and a restrictive Content Security Policy prevents third-party scripts. The sidebar is shown to administrators; access should still be managed through Home Assistant's ingress permissions.

The Home Assistant location lookup uses only `http://supervisor/core/api/config`, does not follow redirects and returns only the name/coordinates. Supervisor credentials are never exposed to the browser or stored with site preferences. Opening the selection page reads the bundled name catalogue and cached SQLite records, not live Emergency WA endpoints.

`/data/site.json` atomically stores the four editable site fields. It overlays base options and is reloaded at startup; an in-process locked configuration snapshot applies edits on the collector loop. Existing scalar area options migrate into list selections; an explicitly saved empty list clears them. No location is assumed until supplied. Each selected district/council gets stable name-derived MQTT identifiers, independent of list order; removed selections use the existing retained-discovery cleanup. A council-name matcher ignores punctuation but not city/shire/town identity or substrings.

## Automatic MQTT connection

`ManagedPublisher` wraps the existing MQTT publisher. With default broker settings it requests `GET http://supervisor/services/mqtt` using the internal Supervisor token. Requests have a five-second timeout, 64 KiB response limit, no environment proxies and no redirects. Response shape, host, port, TLS and protocol are validated. Credentials stay in memory; only mode/state/help text is exposed in connection status. No fallback to an anonymous broker occurs when service discovery fails.

A monotonic 60-second retry gate limits service lookup while disconnected. Connected publishers use Paho reconnects and do not repeatedly request service credentials. After disconnection, changed service details replace the publisher; unchanged details retain its reconnect loop. Explicit manual options take precedence. The ingress server starts before broker discovery so setup remains reachable without a service provider. Supervisor service discovery traffic is independent of the unchanged Emergency WA feed rate limits.

## Bundled cards

An independent background worker installs the packaged browser module under Home Assistant `www/wa-bushfire-monitor/`. Atomic replacement and a file lock protect updates. It authenticates to the fixed Supervisor WebSocket proxy with the runtime token and uses the Lovelace resource API. It verifies registration, migrates only exact owned local paths, retries failures every minute and reconciles successful installs every five minutes. YAML-managed resources receive instructions instead of configuration edits. Collector and MQTT operation do not depend on card installation. Status is available through the existing authenticated ingress UI.
