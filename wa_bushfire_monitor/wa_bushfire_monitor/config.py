"""Configuration contains no deployment-specific coordinates or credentials."""

from dataclasses import dataclass, field
import math
import re

FEEDS = {
    "warnings": "https://api.emergency.wa.gov.au/v1/rss/warnings",
    "incidents": "https://api.emergency.wa.gov.au/v1/rss/incidents",
    "total_fire_bans": "https://api.emergency.wa.gov.au/v1/rss/total-fire-bans",
    "fire_danger_ratings": "https://api.emergency.wa.gov.au/v1/rss/fire-danger-ratings",
    "capau": "https://api.emergency.wa.gov.au/v1/capau",
}
MIN_INTERVAL = 300
MAX_BYTES = 4 * 1024 * 1024
ATTRIBUTION = (
    "© State of Western Australia acting through the Department of Fire and Emergency "
    "Services. For current information go to www.emergency.wa.gov.au."
)


@dataclass(frozen=True)
class Config:
    latitude: float
    longitude: float
    location_name: str = "WA Bushfire Monitor"
    instance_id: str = "wa_bushfire"
    radii_km: tuple[float, ...] = (5, 10, 20)
    fire_district: str = ""
    local_government: str = ""
    incident_types: tuple[str, ...] = ("Bushfire", "Fire", "Report of Smoke")
    poll_seconds: int = 600
    stale_seconds: int = 1800
    retention_days: int = 365
    retain_raw: bool = True
    export_daily: bool = False
    mqtt_host: str = "core-mosquitto"
    mqtt_port: int = 1883
    mqtt_username: str = field(default="", repr=False)
    mqtt_password: str = field(default="", repr=False)
    mqtt_tls: bool = False
    discovery_prefix: str = "homeassistant"

    @classmethod
    def from_dict(cls, data):
        if set(data) - set(cls.__dataclass_fields__):
            raise ValueError("Unrecognised configuration option")
        data = dict(data)
        for name in ("radii_km", "incident_types"):
            if name in data:
                data[name] = tuple(data[name])
        cfg = cls(**data)
        for name, lower, upper in (("latitude", -90, 90), ("longitude", -180, 180)):
            value = getattr(cfg, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{name} must be a configured number")
            if not math.isfinite(value) or not lower <= value <= upper:
                raise ValueError(f"Invalid {name}")
        if not re.fullmatch(r"[a-z0-9_]{1,40}", cfg.instance_id):
            raise ValueError("instance_id must contain lowercase letters, digits or underscores")
        if not re.fullmatch(r"[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*", cfg.discovery_prefix):
            raise ValueError("Invalid discovery_prefix")
        for name, low, high in (
            ("poll_seconds", MIN_INTERVAL, 86400),
            ("stale_seconds", 600, 172800),
            ("retention_days", 1, 3650),
            ("mqtt_port", 1, 65535),
        ):
            value = getattr(cfg, name)
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"Invalid {name}")
        if cfg.stale_seconds < 2 * cfg.poll_seconds:
            raise ValueError("stale_seconds must be at least twice poll_seconds")
        if (
            not 1 <= len(cfg.radii_km) <= 8
            or any(
                isinstance(r, bool) or not isinstance(r, (int, float)) or not math.isfinite(r) or not 0.1 <= r <= 500
                for r in cfg.radii_km
            )
            or len(set(cfg.radii_km)) != len(cfg.radii_km)
        ):
            raise ValueError("Use 1–8 distinct radii between 0.1 and 500 km")
        allowed = {"Bushfire", "Fire", "Report of Smoke", "Burn Off", "Structure Fire", "Vehicle Fire"}
        if not cfg.incident_types or not set(cfg.incident_types) <= allowed:
            raise ValueError("Invalid incident_types")
        for name in ("mqtt_tls", "retain_raw", "export_daily"):
            if type(getattr(cfg, name)) is not bool:
                raise ValueError(f"Invalid {name}")
        for name in (
            "location_name",
            "fire_district",
            "local_government",
            "mqtt_host",
            "mqtt_username",
            "mqtt_password",
        ):
            if not isinstance(getattr(cfg, name), str):
                raise ValueError(f"Invalid {name}")
        if not cfg.mqtt_host.strip() or not cfg.location_name.strip():
            raise ValueError("mqtt_host and location_name cannot be empty")
        return cfg
