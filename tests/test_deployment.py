import json

import pytest


class Registration:
    def __init__(self):
        self.entry = None
        self.calls = []

    def get(self, name):
        return self.entry

    def add(self, name, entry):
        self.entry = entry
        self.calls.append(("add", name))

    def remove(self, name):
        self.entry = None
        self.calls.append(("remove", name))


def options(tmp_path):
    return {
        "workspace": tmp_path / "assets с пробелами",
        "profile": tmp_path / "profile",
        "manifest": tmp_path / "state/install.json",
        "port": 19999,
        "skill_dir": tmp_path / "skills/aseprite-pixel-art",
        "port_check": lambda port: None,
    }


def test_install_uninstall_reinstall_preserves_assets_and_unrelated_files(tmp_path):
    from aseprite_mcp.deployment import deploy, uninstall

    args = options(tmp_path)
    registration = Registration()
    installed = deploy(**args, registration=registration)
    workspace = args["workspace"]
    (workspace / "art.aseprite").write_bytes(b"user art")
    extension = args["profile"] / "extensions/aseprite-live-mcp"
    config = (extension / "config.lua").read_text(encoding="utf-8")
    assert ("add", "aseprite_live") in registration.calls
    assert "assets с пробелами" in config and "\\u" not in config
    assert (
        installed["state"] == "installed"
        and registration.entry["env"]["ASEPRITE_MCP_PORT"] == "19999"
    )
    assert json.loads(args["manifest"].read_text())["installation_id"] not in config
    assert (
        json.loads((workspace / ".bridge.json").read_text())["token"]
        not in args["manifest"].read_text()
    )
    (extension / "personal.txt").write_text("keep")
    result = uninstall(args["manifest"], registration=registration)
    assert registration.entry is None and (workspace / "art.aseprite").read_bytes() == b"user art"
    assert (extension / "personal.txt").read_text() == "keep"
    assert not (extension / "main.lua").exists()
    assert result["preserved"]
    (extension / "personal.txt").unlink()
    deploy(**args, registration=registration)
    assert (extension / "main.lua").exists()


def test_foreign_destination_and_registration_are_not_overwritten(tmp_path):
    from aseprite_mcp.deployment import deploy

    args = options(tmp_path)
    extension = args["profile"] / "extensions/aseprite-live-mcp"
    extension.mkdir(parents=True)
    (extension / "main.lua").write_text("user script")
    with pytest.raises(ValueError, match="UNMANAGED"):
        deploy(**args, registration=Registration())
    assert (extension / "main.lua").read_text() == "user script"
    assert not (args["workspace"] / ".bridge.json").exists()
    (extension / "main.lua").unlink()
    registration = Registration()
    registration.entry = {"command": "other", "args": [], "env": {}}
    with pytest.raises(ValueError, match="REGISTRATION"):
        deploy(**args, registration=registration)
    assert not (extension / "config.lua").exists()


def test_modified_owned_files_and_registration_survive_uninstall(tmp_path):
    from aseprite_mcp.deployment import deploy, uninstall

    args = options(tmp_path)
    registration = Registration()
    deploy(**args, registration=registration)
    extension = args["profile"] / "extensions/aseprite-live-mcp"
    (extension / "main.lua").write_text("user modification")
    registration.entry = dict(registration.entry, env={"different": "value"})
    result = uninstall(args["manifest"], registration=registration)
    assert (extension / "main.lua").read_text() == "user modification"
    assert registration.entry["env"] == {"different": "value"}
    assert result["state"] == "partial" and result["preserved"]


def test_invalid_manifest_cannot_delete_arbitrary_path(tmp_path):
    from aseprite_mcp.deployment import uninstall

    manifest = tmp_path / "install.json"
    victim = tmp_path / "user.png"
    victim.write_bytes(b"keep")
    manifest.write_text(
        json.dumps({"schema": 1, "targets": [{"root": str(tmp_path), "files": {"user.png": "x"}}]})
    )
    with pytest.raises(ValueError):
        uninstall(manifest, registration=Registration())
    assert victim.read_bytes() == b"keep"


@pytest.mark.parametrize(
    "field,value", [("targets", [None]), ("registration", [1]), ("profile", None)]
)
def test_malformed_manifest_has_actionable_error(tmp_path, field, value):
    from aseprite_mcp.deployment import deploy, load_manifest

    args = options(tmp_path)
    record = deploy(**args)
    record[field] = value
    args["manifest"].write_text(json.dumps(record))
    with pytest.raises(ValueError, match="INVALID_INSTALL_MANIFEST"):
        load_manifest(args["manifest"])


def test_uninstall_preserves_foreign_empty_directory(tmp_path):
    from aseprite_mcp.deployment import deploy, uninstall

    args = options(tmp_path)
    deploy(**args)
    foreign = args["profile"] / "extensions/aseprite-live-mcp/user-folder"
    foreign.mkdir()
    result = uninstall(args["manifest"])
    assert foreign.is_dir() and result["state"] == "partial"


def test_token_created_during_install_is_reused_without_clobber(tmp_path, monkeypatch):
    from aseprite_mcp import deployment

    args = options(tmp_path)
    original = deployment.atomic
    token_file = args["workspace"] / ".bridge.json"

    def interleave(path, data):
        if path == args["manifest"] and not token_file.exists():
            token_file.parent.mkdir(parents=True, exist_ok=True)
            token_file.write_text(json.dumps({"token": "b" * 64}))
        return original(path, data)

    monkeypatch.setattr(deployment, "atomic", interleave)
    deployment.deploy(**args)
    config = (args["profile"] / "extensions/aseprite-live-mcp/config.lua").read_text(
        encoding="utf-8"
    )
    assert "b" * 64 in config
    assert json.loads(token_file.read_text())["token"] == "b" * 64


def test_interrupted_install_is_recoverable_without_erasing_assets(tmp_path, monkeypatch):
    from aseprite_mcp import deployment

    args = options(tmp_path)
    original = deployment.atomic

    def fail(path, data):
        if path.name == "document.lua":
            raise OSError("injected own install failure")
        return original(path, data)

    monkeypatch.setattr(deployment, "atomic", fail)
    with pytest.raises(OSError):
        deployment.deploy(**args)
    assert json.loads(args["manifest"].read_text())["state"] == "failed"
    (args["workspace"] / "keep.png").write_bytes(b"keep")
    monkeypatch.setattr(deployment, "atomic", original)
    assert deployment.deploy(**args)["state"] == "installed"
    assert (args["workspace"] / "keep.png").read_bytes() == b"keep"


def test_registration_success_must_be_read_back_before_reporting_installed(tmp_path):
    from aseprite_mcp.deployment import deploy

    class NoOpRegistration(Registration):
        def add(self, name, entry):
            pass

    args = options(tmp_path)
    with pytest.raises(ValueError, match="REGISTER_VERIFY"):
        deploy(**args, registration=NoOpRegistration())
    assert json.loads(args["manifest"].read_text())["state"] == "failed"


def test_reinstall_preserves_user_modified_registration(tmp_path):
    from aseprite_mcp.deployment import deploy

    args, registration = options(tmp_path), Registration()
    deploy(**args, registration=registration)
    changed = dict(registration.entry, command="USER-CUSTOM-PYTHON.exe")
    registration.entry = changed
    before = args["manifest"].read_bytes()
    with pytest.raises(ValueError, match="REGISTRATION"):
        deploy(**args, registration=registration)
    assert registration.entry == changed and args["manifest"].read_bytes() == before


def test_reinstall_cannot_silently_drop_owned_components(tmp_path):
    from aseprite_mcp.deployment import deploy

    args, registration = options(tmp_path), Registration()
    deploy(**args, registration=registration)
    before = args["manifest"].read_bytes()
    with pytest.raises(ValueError, match="OWNED_COMPONENT"):
        deploy(**dict(args, skill_dir=None), registration=registration)
    with pytest.raises(ValueError, match="OWNED_COMPONENT"):
        deploy(**args, registration=None)
    assert args["manifest"].read_bytes() == before


def test_interrupted_upgrade_accepts_only_old_or_new_owned_hashes(tmp_path, monkeypatch):
    from aseprite_mcp import deployment

    args = options(tmp_path)
    deployment.deploy(**args)
    original_bundle, original_atomic = deployment.bundle_files, deployment.atomic

    def updated(kind):
        files = dict(original_bundle(kind))
        if kind == "extension":
            for name in ("main.lua", "document.lua"):
                files[name] += b"\n-- owned upgrade\n"
        return files

    def fail(path, data):
        if path.name == "document.lua":
            raise OSError("injected interrupted upgrade")
        original_atomic(path, data)

    monkeypatch.setattr(deployment, "bundle_files", updated)
    monkeypatch.setattr(deployment, "atomic", fail)
    with pytest.raises(OSError):
        deployment.deploy(**args)
    monkeypatch.setattr(deployment, "atomic", original_atomic)
    assert deployment.deploy(**args)["state"] == "installed"
    assert deployment.uninstall(args["manifest"])["state"] == "removed"


def test_interrupted_port_upgrade_retains_registration_ownership(tmp_path, monkeypatch):
    from aseprite_mcp import deployment

    args, registration = options(tmp_path), Registration()
    deployment.deploy(**args, registration=registration)
    original = deployment.atomic

    def fail(path, data):
        if path.name == "document.lua":
            raise OSError("before registration change")
        original(path, data)

    monkeypatch.setattr(deployment, "atomic", fail)
    updated = dict(args, port=19998)
    with pytest.raises(OSError):
        deployment.deploy(**updated, registration=registration)
    monkeypatch.setattr(deployment, "atomic", original)
    assert deployment.deploy(**updated, registration=registration)["state"] == "installed"
    assert registration.entry["env"]["ASEPRITE_MCP_PORT"] == "19998"
    assert deployment.uninstall(args["manifest"], registration=registration)["state"] == "removed"


def test_real_codex_cli_registration_roundtrip_in_isolated_home(tmp_path, monkeypatch):
    import os
    import shutil

    from aseprite_mcp.deployment import deploy, uninstall
    from aseprite_mcp.registration import CodexRegistration

    executable = shutil.which("codex.exe" if os.name == "nt" else "codex")
    if not executable:
        pytest.skip("Native Codex CLI unavailable")
    home = tmp_path / "codex"
    home.mkdir()
    (home / "config.toml").write_text('[mcp_servers.unrelated]\ncommand="sentinel.exe"\n')
    monkeypatch.setenv("CODEX_HOME", str(home))
    registration = CodexRegistration(executable)
    args = options(tmp_path)
    record = deploy(**args, registration=registration)
    assert registration.get("aseprite_live") == record["registration"]["entry"]
    assert registration.get("unrelated")["command"] == "sentinel.exe"
    uninstall(args["manifest"], registration=registration)
    assert registration.get("aseprite_live") is None
    assert registration.get("unrelated")["command"] == "sentinel.exe"
