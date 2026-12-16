"""One request per scheduled attempt, with durable throttling and no redirects."""

from dataclasses import dataclass
from email.utils import parsedate_to_datetime
import logging
import time
import urllib.error
import urllib.request

from . import __version__
from .config import BOM_FBI_SOURCE, FEEDS, MAX_BYTES
from .parsers import parse, RatingParseError

LOG = logging.getLogger(__name__)
BOM_FBI_URL = "ftp://ftp.bom.gov.au/anon/gen/fwo/IDW15100.xml"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@dataclass
class Response:
    status: int
    headers: dict
    body: bytes


def fetch(url):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": f"WA-Bushfire-Monitor/{__version__} (Home Assistant; designated feeds)",
            "Accept": "application/xml, application/rss+xml, text/xml",
            "Accept-Encoding": "identity",
        },
    )
    opener = urllib.request.build_opener(NoRedirect())
    try:
        response = opener.open(request, timeout=20)
    except urllib.error.HTTPError as error:
        with error:
            return Response(error.code, {k.lower(): v for k, v in error.headers.items()}, b"")
    with response:
        headers = {k.lower(): v for k, v in response.headers.items()}
        if int(headers.get("content-length", "0")) > MAX_BYTES:
            raise ValueError("Response too large")
        data = bytearray()
        deadline = time.monotonic() + 30
        while True:
            if time.monotonic() > deadline:
                raise TimeoutError("Response deadline exceeded")
            chunk = getattr(response, "read1", response.read)(min(65536, MAX_BYTES + 1 - len(data)))
            if not chunk:
                break
            data.extend(chunk)
            if len(data) > MAX_BYTES:
                raise ValueError("Response too large")
        return Response(getattr(response, "status", None) or 200, headers, bytes(data))


def retry_delay(value, now):
    if not value:
        return 0
    try:
        return max(0, int(value))
    except ValueError:
        try:
            return max(0, parsedate_to_datetime(value).timestamp() - now)
        except (ValueError, TypeError, OverflowError):
            return 0


class Collector:
    def __init__(self, config, store, transport=fetch, clock=time.time, monotonic=time.monotonic, research=None):
        self.config, self.store, self.transport, self.clock = config, store, transport, clock
        self.monotonic = monotonic
        self.next_monotonic = {}
        self.research = research

    def poll(self, source):
        if self.monotonic() < self.next_monotonic.get(source, 0):
            return False
        attempt = self.store.reserve(source, self.clock())
        if attempt is None:
            return False
        response, payload, body, error = None, None, None, None
        parse_diagnostics = {}
        try:
            response = self.transport(BOM_FBI_URL if source == BOM_FBI_SOURCE else FEEDS[source])
            if response.status != 200:
                error = f"http_{response.status}"
            else:
                body = response.body
                payload = parse(source, body)
                parse_diagnostics = payload.get("diagnostics", {})
                if payload["source_time"] is not None and payload["source_time"] > self.clock() + 120:
                    payload, error = None, "future_source_timestamp"
        except Exception as exc:
            # Never persist exception strings, which can contain URLs or credentials.
            error = "parse_error" if response is not None else "transport_error"
            if isinstance(exc, RatingParseError):
                parse_diagnostics = exc.diagnostics
            LOG.warning("%s: %s (%s)", source, error, type(exc).__name__)
        now = self.clock()
        delay = self.config.poll_seconds
        if source == BOM_FBI_SOURCE:
            delay = max(delay, 3600)
        if error:
            failures = self.store.state(source)["failures"]
            delay = max(delay, min(86400, 300 * 2 ** min(8, failures + 1)))
        if response:
            delay = max(delay, retry_delay(response.headers.get("retry-after"), now))
        snapshot_id = self.store.finish(
            attempt,
            source,
            now,
            delay,
            payload=payload,
            body=body,
            status=response.status if response else None,
            error=error,
            retain_raw=self.config.retain_raw,
        )
        if snapshot_id is not None and self.research is not None and source != BOM_FBI_SOURCE:
            try:
                self.research.ingest_emergency(source, payload, now)
                self.store.finish_research("emergency:" + source, now, self.config.poll_seconds)
                self.store.metadata("research_ingest_" + source, {"status": "ok", "last_success": now})
            except Exception as exc:
                # Research normalization must never stop live monitoring or replace its snapshot.
                self.store.finish_research("emergency:" + source, now, self.config.poll_seconds, "database_write")
                self.store.metadata("research_ingest_" + source, {"status": "failed", "last_error": "database_write"})
                LOG.warning("%s: research normalization failed (%s)", source, type(exc).__name__)
        if source == "fire_danger_ratings" and not parse_diagnostics:
            parse_diagnostics = {"feed_items_received": None, "ratings_parsed": 0, "available_fire_districts": []}
        previous = self.store.metadata("diagnostics_" + source) or {}
        self.store.metadata(
            "diagnostics_" + source,
            {
                **parse_diagnostics,
                "retrieval_status": "ok" if response and response.status == 200 else "failed",
                "http_status": response.status if response else None,
                "last_retrieval_success": now
                if response and response.status == 200
                else previous.get("last_retrieval_success"),
                "semantic_status": (
                    parse_diagnostics.get("semantic_status", "ok")
                    if payload is not None
                    else "parse_error"
                    if error == "parse_error"
                    else error
                ),
            },
        )
        self.next_monotonic[source] = self.monotonic() + max(300, delay)
        LOG.info("%s: %s; next check in %.0fs", source, error or "collected", delay)
        return True
