"""Local site preferences and an allowlisted Home Assistant location lookup."""

from dataclasses import asdict
import json
import os
from pathlib import Path
import threading
import urllib.request

from .collector import NoRedirect
from .config import Config

AREA_FIELDS = {"latitude", "longitude", "fire_districts", "local_governments"}
SITE_FIELDS = AREA_FIELDS | {"radii_km", "bom_district_fbi"}
ADVANCED_FIELDS = set(Config.__dataclass_fields__) - SITE_FIELDS - {"fire_district", "local_government"}


def site_values(config):
    return {
        "latitude": config.latitude,
        "longitude": config.longitude,
        "fire_districts": list(config.districts),
        "local_governments": list(config.governments),
        "radii_km": list(config.radii_km),
        "bom_district_fbi": config.bom_district_fbi,
    }


class Settings:
    def __init__(self, options_path, site_path):
        self.options_path, self.site_path = Path(options_path), Path(site_path)
        self.lock = threading.RLock()
        self.base = json.loads(self.options_path.read_text())
        self.overrides = json.loads(self.site_path.read_text()) if self.site_path.exists() else {}
        self.config = self._resolve(self.overrides)

    def _resolve(self, overrides):
        if not isinstance(overrides, dict) or set(overrides) - (SITE_FIELDS | ADVANCED_FIELDS):
            raise ValueError("Invalid site settings")
        options = self.base | overrides
        # Explicit new lists (including empty lists) supersede legacy single areas.
        if "fire_districts" in overrides:
            options["fire_district"] = ""
        if "local_governments" in overrides:
            options["local_government"] = ""
        return Config.from_dict(options, allow_unconfigured=True)

    def current(self):
        with self.lock:
            return self.config

    def save(self, data):
        if not isinstance(data, dict) or not AREA_FIELDS <= data.keys() <= SITE_FIELDS:
            raise ValueError("Submit location and both area lists")
        for key in ("fire_districts", "local_governments"):
            if isinstance(data[key], list):
                data[key] = [s.strip() if isinstance(s, str) else s for s in data[key]]
        with self.lock:
            if "bom_district_fbi" not in data and self.config.bom_district_fbi != self.base.get("bom_district_fbi", False):
                data["bom_district_fbi"] = self.config.bom_district_fbi
            if "radii_km" not in data and tuple(self.base.get("radii_km", (5, 10, 20))) != self.config.radii_km:
                data["radii_km"] = list(self.config.radii_km)
            active_options = {key: asdict(self.config)[key] for key in ADVANCED_FIELDS}
            config = self._resolve(active_options | data)
            self._write(self.overrides | data)
            self.config = config
            return site_values(config)

    def advanced_values(self):
        with self.lock:
            saved = asdict(self._resolve(self.overrides))
            return {key: saved[key] for key in ADVANCED_FIELDS - {"mqtt_password"}}

    def save_advanced(self, data):
        if not isinstance(data, dict) or set(data) - ADVANCED_FIELDS:
            raise ValueError("Unknown setting")
        with self.lock:
            self._write(self.overrides | data)

    def _write(self, overrides):
        self._resolve(overrides)
        temporary = self.site_path.with_suffix(".tmp")
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump(overrides, stream, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(self.site_path)
        self.overrides = overrides


def home_location():
    token = os.environ.get("SUPERVISOR_TOKEN")
    if not token:
        raise ValueError("Home Assistant location is available when installed as an add-on")
    request = urllib.request.Request("http://supervisor/core/api/config", headers={"Authorization": f"Bearer {token}"})
    # Fixed internal URL; no redirects, user tokens or credentials in browser responses.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(request, timeout=10) as response:
        raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise ValueError("Home Assistant response is too large")
        data = json.loads(raw)
    checked = Config.from_dict({"latitude": data.get("latitude"), "longitude": data.get("longitude")})
    return {
        "latitude": checked.latitude,
        "longitude": checked.longitude,
        "name": str(data.get("location_name", "Home Assistant"))[:100],
    }
