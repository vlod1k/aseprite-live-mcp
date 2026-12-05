"""Manifest-owned deployment; user assets and unrelated settings stay outside it."""

import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

from .discovery import check_port
from .resources import bundle_files

MARKER = ".aseprite-mcp-owner.json"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checked(path):
    path = Path(path).absolute()
    for parent in (path, *path.parents):
        if parent.is_symlink() or parent.is_junction():
            raise ValueError("LINKED_INSTALL_PATH: refusing reparse traversal")
    return path.resolve()


def atomic(path, data):
    checked(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".mcp-install-", dir=path.parent)
    try:
        if path.name in (".bridge.json", "config.lua"):
            secure(Path(temp))
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        checked(path)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def secure(path):
    if os.name == "nt":
        identity = subprocess.check_output(["whoami", "/user", "/fo", "csv", "/nh"]).decode(
            "ascii", errors="replace"
        )
        match = re.search(r"S-1-\d+(?:-\d+)+", identity)
        if not match:
            raise ValueError("Unable to determine current user SID")
        subprocess.run(
            ["icacls", str(path), "/inheritance:r", "/grant:r", f"*{match[0]}:(F)"],
            capture_output=True,
            check=True,
            timeout=10,
        )
    else:
        os.chmod(path, 0o600)


def read_token(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    token = data.get("token") if isinstance(data, dict) else None
    if not isinstance(token, str) or not re.fullmatch("[0-9a-f]{64}", token):
        raise ValueError("INVALID_TOKEN_FILE")
    return token


def load_manifest(path):
    path = checked(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    if (
        not isinstance(data, dict)
        or data.get("schema") != 1
        or not re.fullmatch(r"[0-9a-f]{32}", str(data.get("installation_id", "")))
        or not isinstance(data.get("targets"), list)
        or not 1 <= len(data["targets"]) <= 2
        or any(not isinstance(t, dict) for t in data["targets"])
        or data.get("state") not in ("installing", "installed", "partial", "removed", "failed")
        or any(
            not isinstance(data.get(key), str) or not Path(data[key]).is_absolute()
            for key in ("profile", "workspace", "python")
        )
        or type(data.get("port")) is not int
        or not 1 <= data["port"] <= 65535
    ):
        raise ValueError("INVALID_INSTALL_MANIFEST")
    profile = checked(data["profile"])
    for target in data["targets"]:
        kind = target.get("kind")
        if not isinstance(target.get("root"), str) or not Path(target["root"]).is_absolute():
            raise ValueError("INVALID_INSTALL_MANIFEST: target root")
        root = checked(target.get("root", ""))
        if kind == "extension":
            if root != profile / "extensions/aseprite-live-mcp":
                raise ValueError("INVALID_INSTALL_MANIFEST: extension root")
        elif kind == "skill":
            if root.name != "aseprite-pixel-art":
                raise ValueError("INVALID_INSTALL_MANIFEST: skill root")
        else:
            raise ValueError("INVALID_INSTALL_MANIFEST: kind")
        allowed = set(bundle_files(kind)) | ({"config.lua"} if kind == "extension" else set())
        for hashes in (target.get("files"), target.get("previous_files", {})):
            if (
                not isinstance(hashes, dict)
                or set(hashes) - allowed
                or any(not re.fullmatch("[0-9a-f]{64}", str(v)) for v in hashes.values())
            ):
                raise ValueError("INVALID_INSTALL_MANIFEST: file allowlist")
    for registered in (data.get("registration"), data.get("previous_registration")):
        if registered and (
            not isinstance(registered, dict)
            or registered.get("name") != "aseprite_live"
            or not owns_registration(registered.get("entry"), checked(data["workspace"]))
            or registered["entry"].get("command") != data.get("python")
        ):
            raise ValueError("INVALID_INSTALL_MANIFEST: registration")
    return data


def owner(root, installation_id, kind):
    marker = checked(root / MARKER)
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return data == {"installation_id": installation_id, "kind": kind}


def lua_config(root, token, port):
    # UTF-8 literals, not JSON \u escapes (which Lua doesn't support).
    return f"return {{token={json.dumps(token)},port={port},root={json.dumps(root.as_posix(), ensure_ascii=False)}}}\n".encode()


def owns_registration(entry, workspace):
    return (
        isinstance(entry, dict)
        and entry.get("args") == ["-m", "aseprite_mcp.server"]
        and isinstance(entry.get("env"), dict)
        and set(entry["env"]) <= {"ASEPRITE_MCP_ROOT", "ASEPRITE_MCP_PORT", "PYTHONPATH"}
        and entry["env"].get("ASEPRITE_MCP_ROOT") == str(workspace)
    )


def deploy(
    *,
    workspace,
    profile,
    manifest,
    port=9896,
    skill_dir=None,
    registration=None,
    port_check=check_port,
    aseprite_exe=None,
):
    workspace, profile, manifest = map(checked, (workspace, profile, manifest))
    port_check(port)
    previous = load_manifest(manifest) if manifest.exists() else None
    if previous and (
        previous["profile"] != str(profile) or previous["workspace"] != str(workspace)
    ):
        raise ValueError("INSTALL_MANIFEST_TARGET_MISMATCH")
    if (
        previous
        and previous["state"] != "removed"
        and (
            (skill_dir is None and any(t["kind"] == "skill" for t in previous["targets"]))
            or (registration is None and previous.get("registration"))
        )
    ):
        raise ValueError("OWNED_COMPONENT_OPT_OUT: uninstall existing components before opting out")
    installation_id = previous["installation_id"] if previous else uuid.uuid4().hex
    token_file = checked(workspace / ".bridge.json")
    if token_file.exists():
        token = read_token(token_file)
    else:
        token = secrets.token_hex(32)
    payloads = {
        "extension": (
            profile / "extensions/aseprite-live-mcp",
            dict(bundle_files("extension"), **{"config.lua": lua_config(workspace, token, port)}),
        )
    }
    if skill_dir is not None:
        skill = checked(skill_dir)
        if skill.name != "aseprite-pixel-art":
            raise ValueError("Skill directory must end in aseprite-pixel-art")
        payloads["skill"] = (skill, bundle_files("skill"))
    targets = []
    for kind, (root, files) in payloads.items():
        checked(root)
        old = (
            next((x for x in previous["targets"] if x["kind"] == kind), None) if previous else None
        )
        if old and old["root"] != str(root):
            raise ValueError("INSTALL_MANIFEST_TARGET_MISMATCH")
        if root.exists() and any(root.iterdir()):
            if old and owner(root, installation_id, kind):
                for name, expected in old["files"].items():
                    path = checked(root / name)
                    accepted = {expected, old.get("previous_files", {}).get(name)}
                    if path.exists() and digest(path.read_bytes()) not in accepted:
                        raise ValueError("MODIFIED_OWNED_FILE: update refused")
                for name in set(files) - old["files"].keys():
                    if (root / name).exists():
                        raise ValueError("UNMANAGED_INSTALL_FILE")
            else:
                # Adopt only an exact earlier install, never a lookalike/user edit.
                if (
                    kind != "extension"
                    or {p.name for p in root.iterdir()} != set(files)
                    or any(
                        digest(checked(root / name).read_bytes()) != digest(data)
                        for name, data in files.items()
                    )
                ):
                    raise ValueError("UNMANAGED_INSTALL_DESTINATION")
        target = {
            "kind": kind,
            "root": str(root),
            "files": {n: digest(d) for n, d in files.items()},
        }
        if old and previous["state"] != "removed":
            # Keep both versions until the whole upgrade commits. Never bless
            # arbitrary current bytes as owned when recovering a partial upgrade.
            if old.get("previous_files") and old["files"] != target["files"]:
                raise ValueError("RECOVERY_PAYLOAD_CHANGED: finish the pending version first")
            target["previous_files"] = old.get("previous_files", old["files"])
        targets.append(target)
    name = "aseprite_live"
    entry = {
        "command": sys.executable,
        "args": ["-m", "aseprite_mcp.server"],
        "env": {"ASEPRITE_MCP_ROOT": str(workspace), "ASEPRITE_MCP_PORT": str(port)},
    }
    current = registration.get(name) if registration else None
    prior_entry = previous.get("registration") if previous else None
    expected_current = prior_entry["entry"] if prior_entry else entry
    journal = previous.get("previous_registration") if previous else None
    if current and current != expected_current and (not journal or current != journal["entry"]):
        raise ValueError("REGISTRATION_NOT_OWNED: refusing to replace existing entry")
    record = {
        "schema": 1,
        "installation_id": installation_id,
        "state": "installing",
        "workspace": str(workspace),
        "profile": str(profile),
        "port": port,
        "protocol": 2,
        "python": sys.executable,
        "aseprite_exe": str(aseprite_exe) if aseprite_exe else None,
        "targets": targets,
        "registration": {"name": name, "entry": entry} if registration else None,
    }
    if prior_entry and previous["state"] != "removed":
        record["previous_registration"] = journal or prior_entry
    atomic(manifest, json.dumps(record, ensure_ascii=False, indent=2).encode("utf-8"))
    workspace.mkdir(parents=True, exist_ok=True)
    try:
        try:
            fd = os.open(token_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            actual = read_token(token_file)
            if actual != token:
                token = actual
                config = lua_config(workspace, token, port)
                payloads["extension"][1]["config.lua"] = config
                targets[0]["files"]["config.lua"] = digest(config)
                atomic(manifest, json.dumps(record, ensure_ascii=False, indent=2).encode("utf-8"))
            secure(token_file)
        else:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                secure(token_file)
                json.dump({"token": token}, stream)
                stream.flush()
                os.fsync(stream.fileno())
        for kind, (root, files) in payloads.items():
            root.mkdir(parents=True, exist_ok=True)
            atomic(
                root / MARKER,
                json.dumps({"installation_id": installation_id, "kind": kind}).encode(),
            )
            for name, data in files.items():
                atomic(root / name, data)
        if registration:
            registration.add(record["registration"]["name"], entry)
            if registration.get(record["registration"]["name"]) != entry:
                raise ValueError("REGISTER_VERIFY_FAILED: Codex entry did not match after add")
        record["state"] = "installed"
        record.pop("previous_registration", None)
        for target in targets:
            target.pop("previous_files", None)
        atomic(manifest, json.dumps(record, ensure_ascii=False, indent=2).encode("utf-8"))
    except (OSError, ValueError):
        record["state"] = "failed"
        atomic(manifest, json.dumps(record, ensure_ascii=False, indent=2).encode("utf-8"))
        raise
    return record


def uninstall(manifest, *, registration=None):
    manifest = checked(manifest)
    record = load_manifest(manifest)
    removed = []
    preserved = []
    registered = record.get("registration")
    if registered:
        if registration is None:
            preserved.append("Codex registration: CLI not supplied")
        else:
            current = registration.get(registered["name"])
            prior = record.get("previous_registration")
            if current == registered["entry"] or (prior and current == prior["entry"]):
                registration.remove(registered["name"])
            elif current is not None:
                preserved.append("Codex registration modified; preserved")
    for target in record["targets"]:
        root = checked(target["root"])
        if not root.exists():
            continue
        if not owner(root, record["installation_id"], target["kind"]):
            preserved.append(str(root))
            continue
        for name, expected in target["files"].items():
            path = checked(root / name)
            accepted = {expected, target.get("previous_files", {}).get(name)}
            if path.is_file() and digest(path.read_bytes()) in accepted:
                path.unlink()
                removed.append(str(path))
            elif path.exists():
                preserved.append(str(path))
        directories = {
            parent
            for name in target["files"]
            for parent in Path(name).parents
            if str(parent) != "."
        }
        foreign = []

        def inspect(folder, *, root=root, foreign=foreign, directories=directories):
            for path in folder.iterdir():
                relative = path.relative_to(root)
                if path.name == MARKER and folder == root:
                    continue
                if path.is_symlink() or path.is_junction():
                    foreign.append(path)
                elif path.is_dir():
                    if relative not in directories:
                        foreign.append(path)
                    else:
                        inspect(path)
                elif path.is_file():
                    foreign.append(path)

        inspect(root)
        preserved.extend(str(p) for p in foreign if str(p) not in preserved)
        if not foreign:
            (root / MARKER).unlink()
            for relative in sorted(directories, key=lambda p: len(p.parts), reverse=True):
                path = checked(root / relative)
                if path.exists():
                    path.rmdir()
            root.rmdir()
    record["state"] = "partial" if preserved else "removed"
    atomic(manifest, json.dumps(record, ensure_ascii=False, indent=2).encode("utf-8"))
    return {
        "state": record["state"],
        "removed": removed,
        "preserved": preserved,
        "workspace_preserved": record["workspace"],
    }
