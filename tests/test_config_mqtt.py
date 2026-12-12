from dataclasses import asdict
from pathlib import Path

import pytest
import yaml

from wa_bushfire_monitor.config import Config
from wa_bushfire_monitor.mqtt import discovery, entities


@pytest.mark.parametrize(
    "changes",
    [
        {"poll_seconds": 299},
        {"latitude": None},
        {"latitude": float("nan")},
        {"radii_km": [0]},
        {"radii_km": [5, 5]},
        {"radii_km": []},
        {"instance_id": "bad/#"},
        {"discovery_prefix": "homeassistant/#"},
        {"stale_seconds": 600},
        {"mqtt_tls": "false"},
        {"incident_types": ["unknown"]},
        {"mqtt_port": 0},
        {"some_secret": "value"},
        {"bom_stations": ["Bickley"]},
        {"bom_stations": ["95610", "95610"]},
        {"bom_poll_seconds": 1799},
        {"research_snapshot_times": ["8am"]},
        {"significant_rain_mm": 0},
    ],
)
def test_invalid_options(config, changes):
    options = asdict(config)
    options.update(changes)
    with pytest.raises(ValueError):
        Config.from_dict(options)


def test_default_addon_options_match_runtime():
    root = Path(__file__).parents[1]
    addon = yaml.safe_load((root / "wa_bushfire_monitor/config.yaml").read_text())
    options = addon["options"] | {"latitude": -31, "longitude": 116}
    Config.from_dict(options)
    assert set(options) <= set(addon["schema"]) == set(Config.__dataclass_fields__)
    assert Config.from_dict(addon["options"], allow_unconfigured=True).has_location is False
    assert addon["ingress"] and addon["homeassistant_api"]
    assert "ports" not in addon
    assert set(addon["arch"]) == {"aarch64", "amd64"}
    assert addon["init"] is True


def test_discovery_all_entities_expire_and_have_two_availability_checks(config):
    configs = discovery(config)
    assert len(configs) == len(entities(config))
    assert len({c["unique_id"] for c in configs.values()}) == len(configs)
    for topic, payload in configs.items():
        assert payload["expire_after"] == 120
        assert len(payload["availability"]) == 2
        assert payload["availability_mode"] == "all"
        assert topic.startswith("homeassistant/")
        assert "password" not in str(payload)


def test_fractional_radius_entity_ids(config):
    from dataclasses import replace

    assert "incidents_within_2_5km" in entities(replace(config, radii_km=(2.5,)))


def test_config_repr_does_not_leak_credentials(config):
    from dataclasses import replace

    assert "topsecret" not in repr(replace(config, mqtt_password="topsecret"))
