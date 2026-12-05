"""Install the bundled card module and register it through Home Assistant's API."""

from contextlib import contextmanager
import fcntl
import hashlib
import json
import logging
import os
from pathlib import Path
import tempfile
from threading import Lock
from urllib.parse import urlsplit

from websockets.sync.client import connect

LOG = logging.getLogger(__name__)
FILENAME = "western-australia-bushfire-cards.js"
RESOURCE_PATH = "/local/wa-bushfire-monitor/" + FILENAME
LEGACY_PATH = "/local/" + FILENAME
BUNDLE = Path(__file__).with_name("cards") / FILENAME


class InstallError(Exception):
    """A redacted installer error."""


@contextmanager
def ha_session():
    token = os.environ.get("SUPERVISOR_TOKEN")
    if not token:
        raise InstallError("Home Assistant API unavailable")
    # Fixed internal endpoint, no browser tokens, redirects or environment proxy.
    with connect(
        "ws://supervisor/core/websocket",
        proxy=None,
        open_timeout=5,
        close_timeout=2,
        max_size=1024 * 1024,
        compression=None,
    ) as ws:

        def receive():
            message = json.loads(ws.recv(timeout=5))
            if not isinstance(message, dict):
                raise InstallError("Invalid API response")
            return message

        if receive().get("type") != "auth_required":
            raise InstallError("Unexpected API handshake")
        ws.send(json.dumps({"type": "auth", "access_token": token}))
        if receive().get("type") != "auth_ok":
            raise InstallError("Home Assistant authentication failed")
        sequence = 0

        def command(kind, **fields):
            nonlocal sequence
            sequence += 1
            ws.send(json.dumps({"id": sequence, "type": kind, **fields}))
            result = receive()
            if result.get("id") != sequence or result.get("type") != "result" or result.get("success") is not True:
                # Do not surface response bodies, tokens or other resource URLs.
                raise InstallError("Home Assistant rejected the card resource request")
            return result.get("result")

        yield command


def owned_resource(item):
    if not isinstance(item, dict) or not isinstance(item.get("url"), str):
        return False
    url = urlsplit(item["url"])
    return not url.scheme and not url.netloc and url.path in (RESOURCE_PATH, LEGACY_PATH)


def ensure_directory(path):
    if path.is_symlink():
        raise InstallError("Card destination must not be a symbolic link")
    try:
        path.mkdir(mode=0o755)
    except FileExistsError:
        if not path.is_dir():
            raise InstallError("Card directory is not available") from None
    else:
        path.chmod(0o755)  # Service umask is private; this public JS directory must be readable.


def write_bundle(folder, payload):
    target = folder / FILENAME
    if target.is_symlink():
        raise InstallError("Card destination must not be a symbolic link")
    if target.is_file() and target.read_bytes() == payload:
        return
    fd, name = tempfile.mkstemp(prefix=".card-", dir=folder)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fchmod(stream.fileno(), 0o644)
            os.fsync(stream.fileno())
        os.replace(name, target)
    finally:
        Path(name).unlink(missing_ok=True)


class CardInstaller:
    def __init__(self, enabled=True, *, root=Path("/homeassistant"), bundle=BUNDLE, session=ha_session):
        self.enabled, self.root, self.bundle, self.session = enabled, Path(root), Path(bundle), session
        self.lock = Lock()
        self._status = {"state": "pending", "message": "Preparing the bundled dashboard cards…"}

    def status(self):
        with self.lock:
            return dict(self._status)

    def set_status(self, state, message, **extra):
        with self.lock:
            self._status = {"state": state, "message": message, **extra}

    def sync(self):
        if not self.enabled:
            self.set_status(
                "disabled",
                "Automatic card installation is disabled in add-on Configuration. Previously installed cards are kept.",
            )
            return
        try:
            self.install()
        except Exception:
            # Keep feed collection running and never print sensitive API exception bodies.
            self.set_status(
                "retrying",
                "Cards are not ready yet. Check Home Assistant is running and the add-on has configuration-folder access. Retrying automatically in one minute.",
            )
            LOG.warning("Bundled card installation incomplete; retrying without stopping monitoring")

    def install(self):
        if not self.root.is_dir():
            raise InstallError("Home Assistant configuration is not mounted")
        payload = self.bundle.read_bytes()
        if not payload or len(payload) > 1024 * 1024:
            raise InstallError("Invalid bundled card file")
        url = RESOURCE_PATH + "?v=" + hashlib.sha256(payload).hexdigest()[:16]
        www = self.root / "www"
        new_www = not www.exists()
        ensure_directory(www)
        folder = www / "wa-bushfire-monitor"
        ensure_directory(folder)
        # Only our namespace is touched. The lock coordinates duplicate instances.
        fd = os.open(folder / ".install.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            write_bundle(folder, payload)
            with self.session() as command:
                info = command("lovelace/info")
                if not isinstance(info, dict):
                    raise InstallError("Invalid resource mode")
                if info.get("resource_mode") == "yaml":
                    self.set_status(
                        "yaml",
                        "Cards are bundled and copied. Your dashboard resources are managed in YAML; add the resource shown below to your existing resources list, then reload resources.",
                        resource_url=url,
                    )
                    return
                if info.get("resource_mode") != "storage":
                    raise InstallError("Unsupported resource mode")
                resources = command("lovelace/resources")
                if not isinstance(resources, list):
                    raise InstallError("Invalid resources response")
                matches = [r for r in resources if owned_resource(r)]
                if any(not isinstance(r.get("id"), str) or not r["id"] for r in matches):
                    raise InstallError("Invalid resource identifier")
                if matches:
                    primary = next((r for r in matches if r["url"] == url), matches[0])
                    if primary["url"] != url or primary.get("type") != "module":
                        command("lovelace/resources/update", resource_id=primary["id"], url=url, res_type="module")
                    # Remove duplicate registrations of this exact card pack only.
                    for item in matches:
                        if item["id"] != primary["id"]:
                            command("lovelace/resources/delete", resource_id=item["id"])
                else:
                    command("lovelace/resources/create", url=url, res_type="module")
                verified = command("lovelace/resources")
                matching = [r for r in verified if owned_resource(r)] if isinstance(verified, list) else []
                if len(matching) != 1 or matching[0].get("url") != url or matching[0].get("type") != "module":
                    raise InstallError("Card registration was not verified")
        message = "Cards installed. Reload Home Assistant in your browser, then Edit dashboard → Add card → search Western Australia."
        if new_www:
            message += " The www folder was just created: restart Home Assistant once so it can serve the cards."
        else:
            message += (
                " If www was first created during this installation, a one-time Home Assistant restart may be needed."
            )
        self.set_status("installed", message, resource_url=url)

    def run(self, stop):
        while not stop.is_set():
            self.sync()
            stop.wait(300 if self.status()["state"] in {"installed", "disabled", "yaml"} else 60)
