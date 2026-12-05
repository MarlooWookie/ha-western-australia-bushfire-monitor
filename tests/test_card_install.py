from contextlib import contextmanager
import json
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from wa_bushfire_monitor.card_install import (
    BUNDLE,
    FILENAME,
    LEGACY_PATH,
    RESOURCE_PATH,
    CardInstaller,
    InstallError,
    ha_session,
    owned_resource,
)


class ResourceAPI:
    def __init__(self, resources=None, mode="storage"):
        self.resources = resources or []
        self.mode = mode
        self.calls = []
        self.fail = False

    @contextmanager
    def session(self):
        if self.fail:
            raise OSError("DO-NOT-EXPOSE-TOKEN")
        yield self.command

    def command(self, kind, **data):
        self.calls.append((kind, data))
        if kind == "lovelace/info":
            return {"resource_mode": self.mode}
        if kind == "lovelace/resources":
            return [dict(r) for r in self.resources]
        if kind == "lovelace/resources/create":
            self.resources.append({"id": "created", "url": data["url"], "type": data["res_type"]})
        elif kind == "lovelace/resources/update":
            item = next(r for r in self.resources if r["id"] == data["resource_id"])
            item.update(url=data["url"], type=data["res_type"])
        elif kind == "lovelace/resources/delete":
            self.resources = [r for r in self.resources if r["id"] != data["resource_id"]]
        else:
            raise AssertionError(kind)


@pytest.fixture
def installer(tmp_path):
    api = ResourceAPI()
    return CardInstaller(root=tmp_path, session=api.session), api


def test_bundled_module_matches_source():
    assert BUNDLE.read_bytes() == (Path(__file__).parents[1] / "frontend" / FILENAME).read_bytes()


def test_install_idempotent_and_atomic(installer):
    cards, api = installer
    cards.sync()
    assert cards.status()["state"] == "installed"
    assert "restart Home Assistant once" in cards.status()["message"]
    target = cards.root / "www" / "wa-bushfire-monitor" / FILENAME
    assert target.read_bytes() == BUNDLE.read_bytes()
    assert target.stat().st_mode & 0o777 == 0o644
    assert target.parent.stat().st_mode & 0o777 == 0o755
    before = target.stat().st_mtime_ns
    cards.sync()
    assert target.stat().st_mtime_ns == before
    assert sum(k == "lovelace/resources/create" for k, _ in api.calls) == 1
    assert len(api.resources) == 1 and api.resources[0]["type"] == "module"
    assert not list(target.parent.glob(".card-*"))


def test_upgrade_migrates_legacy_and_only_removes_own_duplicates(tmp_path):
    unrelated = {"id": "keep", "url": "/local/another-card.js", "type": "module"}
    remote = {"id": "remote", "url": "https://other.example" + RESOURCE_PATH, "type": "module"}
    api = ResourceAPI(
        [
            unrelated.copy(),
            remote.copy(),
            {"id": "legacy", "url": LEGACY_PATH + "?v=0.1.0", "type": "module"},
            {"id": "duplicate", "url": RESOURCE_PATH + "?v=old", "type": "js"},
        ]
    )
    cards = CardInstaller(root=tmp_path, session=api.session)
    cards.sync()
    assert cards.status()["state"] == "installed"
    assert len(api.resources) == 3
    assert unrelated in api.resources and remote in api.resources
    assert next(r for r in api.resources if r["id"] == "legacy")["url"] == cards.status()["resource_url"]
    bundle = tmp_path / "new-bundle.js"
    bundle.write_bytes(BUNDLE.read_bytes() + b"\n// upgrade\n")
    old_url = cards.status()["resource_url"]
    cards.bundle = bundle
    cards.sync()
    assert cards.status()["resource_url"] != old_url
    assert len(api.resources) == 3


def test_yaml_resources_get_instructions_without_config_edit(tmp_path):
    config = tmp_path / "configuration.yaml"
    config.write_text("lovelace:\n  resource_mode: yaml\n")
    api = ResourceAPI(mode="yaml")
    cards = CardInstaller(root=tmp_path, session=api.session)
    cards.sync()
    assert cards.status()["state"] == "yaml"
    assert cards.status()["resource_url"].startswith(RESOURCE_PATH)
    assert api.calls == [("lovelace/info", {})]
    assert config.read_text() == "lovelace:\n  resource_mode: yaml\n"
    assert (tmp_path / "www" / "wa-bushfire-monitor" / FILENAME).exists()


def test_api_failure_retries_without_secrets_or_duplicates(installer, caplog):
    cards, api = installer
    api.fail = True
    cards.sync()
    assert cards.status()["state"] == "retrying"
    assert "DO-NOT-EXPOSE-TOKEN" not in json.dumps(cards.status()) + caplog.text
    api.fail = False
    cards.sync()
    assert cards.status()["state"] == "installed"
    assert len(api.resources) == 1


def test_disabled_and_missing_mount_do_not_write(tmp_path):
    root = tmp_path / "absent"
    cards = CardInstaller(False, root=root)
    cards.sync()
    assert cards.status()["state"] == "disabled" and not root.exists()
    cards.enabled = True
    cards.sync()
    assert cards.status()["state"] == "retrying" and not root.exists()


@pytest.mark.parametrize("location", ["www", "folder", "file", "lock"])
def test_symlinks_are_rejected(installer, tmp_path, location):
    cards, api = installer
    outside = tmp_path / "outside"
    outside.mkdir()
    sentinel = outside / "original"
    sentinel.write_text("keep")
    www = tmp_path / "www"
    folder = www / "wa-bushfire-monitor"
    if location == "www":
        www.symlink_to(outside)
    else:
        www.mkdir()
        if location == "folder":
            folder.symlink_to(outside)
        else:
            folder.mkdir()
            (folder / (FILENAME if location == "file" else ".install.lock")).symlink_to(sentinel)
    cards.sync()
    assert cards.status()["state"] == "retrying"
    assert sentinel.read_text() == "keep"
    assert api.calls == []


def test_registration_must_be_verified(installer):
    cards, api = installer
    original = api.command

    def command(kind, **data):
        if kind == "lovelace/resources/create":
            return None  # An acknowledgement alone is not proof it persisted.
        return original(kind, **data)

    api.command = command
    cards.sync()
    assert cards.status()["state"] == "retrying"


def test_only_exact_local_resource_paths_are_owned():
    for url in [RESOURCE_PATH + "?v=a", LEGACY_PATH]:
        assert owned_resource({"url": url})
    for url in [
        "https://example.org" + RESOURCE_PATH,
        "//example.org" + RESOURCE_PATH,
        "/local/other.js",
        "/local/prefix" + FILENAME,
    ]:
        assert not owned_resource({"url": url})


def test_websocket_auth_command_and_limits(monkeypatch):
    monkeypatch.setenv("SUPERVISOR_TOKEN", "PRIVATE-TOKEN")
    ws = Mock()
    ws.recv.side_effect = map(
        json.dumps,
        [
            {"type": "auth_required"},
            {"type": "auth_ok"},
            {"id": 1, "type": "result", "success": True, "result": {"resource_mode": "storage"}},
        ],
    )

    @contextmanager
    def connection(*args, **kwargs):
        assert args == ("ws://supervisor/core/websocket",)
        assert kwargs["proxy"] is None and kwargs["max_size"] == 1024 * 1024
        yield ws

    with patch("wa_bushfire_monitor.card_install.connect", connection):
        with ha_session() as command:
            assert command("lovelace/info") == {"resource_mode": "storage"}
    assert json.loads(ws.send.call_args_list[0].args[0]) == {"type": "auth", "access_token": "PRIVATE-TOKEN"}
    assert json.loads(ws.send.call_args_list[1].args[0]) == {"id": 1, "type": "lovelace/info"}
    assert all(c.kwargs == {"timeout": 5} for c in ws.recv.call_args_list)


def test_no_token_opens_no_connection(monkeypatch):
    monkeypatch.delenv("SUPERVISOR_TOKEN", raising=False)
    with patch("wa_bushfire_monitor.card_install.connect") as connect:
        with pytest.raises(InstallError):
            with ha_session():
                pass
        connect.assert_not_called()
