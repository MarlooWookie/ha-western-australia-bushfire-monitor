"""Configuration contains no deployment-specific coordinates or credentials."""

from dataclasses import dataclass, field
import math
import re

BOM_FBI_SOURCE = "bom_district_fbi"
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
    latitude: float | None = None
    longitude: float | None = None
    location_name: str = "Western Australia Bushfire Monitor"
    instance_id: str = "wa_bushfire"
    radii_km: tuple[float, ...] = (5, 10, 20)
    fire_district: str = ""
    local_government: str = ""
    fire_districts: tuple[str, ...] = ()
    local_governments: tuple[str, ...] = ()
    incident_types: tuple[str, ...] = ("Bushfire", "Fire", "Report of Smoke")
    poll_seconds: int = 600
    stale_seconds: int = 1800
    retention_days: int = 365
    retain_raw: bool = True
    export_daily: bool = False
    mqtt_mode: str = "auto"
    dashboard_cards: bool = True
    bom_district_fbi: bool = False
    research_enabled: bool = False
    bom_stations: tuple[str, ...] = ()
    bom_poll_seconds: int = 1800
    research_snapshot_times: tuple[str, ...] = ("08:00", "12:00", "17:00", "22:00")
    significant_rain_mm: float = 1.0
    backup_daily: bool = True
    mqtt_host: str = "core-mosquitto"
    mqtt_port: int = 1883
    mqtt_username: str = field(default="", repr=False)
    mqtt_password: str = field(default="", repr=False)
    mqtt_tls: bool = False
    discovery_prefix: str = "homeassistant"

    @classmethod
    def from_dict(cls, data, *, allow_unconfigured=False):
        if set(data) - set(cls.__dataclass_fields__):
            raise ValueError("Unrecognised configuration option")
        data = dict(data)
        for name in (
            "radii_km", "incident_types", "fire_districts", "local_governments",
            "bom_stations", "research_snapshot_times",
        ):
            if name in data:
                if not isinstance(data[name], (list, tuple)):
                    raise ValueError(f"{name} must be a list")
                data[name] = tuple(data[name])
        cfg = cls(**data)
        if cfg.mqtt_mode not in ("auto", "manual"):
            raise ValueError("mqtt_mode must be auto or manual")
        for name, lower, upper in (("latitude", -90, 90), ("longitude", -180, 180)):
            value = getattr(cfg, name)
            if allow_unconfigured and cfg.latitude is None and cfg.longitude is None:
                continue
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
            ("bom_poll_seconds", 1800, 86400),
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
        for name in (
            "mqtt_tls", "retain_raw", "export_daily", "dashboard_cards", "bom_district_fbi",
            "research_enabled", "backup_daily",
        ):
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
        for name in ("fire_districts", "local_governments"):
            names = getattr(cfg, name)
            if len(names) > 30 or any(not isinstance(n, str) or not n.strip() or len(n) > 100 for n in names):
                raise ValueError(f"Invalid {name}; choose at most 30 areas")
            if len({n.strip().casefold() for n in names}) != len(names):
                raise ValueError(f"Duplicate {name}")
        if (
            len(cfg.bom_stations) > 20
            or any(not isinstance(value, str) or not re.fullmatch(r"\d{5}", value) for value in cfg.bom_stations)
            or len(set(cfg.bom_stations)) != len(cfg.bom_stations)
        ):
            raise ValueError("BOM stations must be distinct five-digit WMO identifiers")
        if (
            not 1 <= len(cfg.research_snapshot_times) <= 12
            or any(not isinstance(value, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value) for value in cfg.research_snapshot_times)
            or len(set(cfg.research_snapshot_times)) != len(cfg.research_snapshot_times)
        ):
            raise ValueError("Research snapshot times must be distinct 24-hour HH:MM values")
        if (
            isinstance(cfg.significant_rain_mm, bool)
            or not isinstance(cfg.significant_rain_mm, (int, float))
            or not math.isfinite(cfg.significant_rain_mm)
            or not 0.1 <= cfg.significant_rain_mm <= 100
        ):
            raise ValueError("significant_rain_mm must be between 0.1 and 100")
        return cfg

    @property
    def districts(self):
        return self.fire_districts or ((self.fire_district.strip(),) if self.fire_district.strip() else ())

    @property
    def governments(self):
        return self.local_governments or ((self.local_government.strip(),) if self.local_government.strip() else ())

    @property
    def has_location(self):
        return self.latitude is not None and self.longitude is not None
