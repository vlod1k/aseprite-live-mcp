"""Read-only local diagnostics; live editor/PNG checks require explicit flags."""

import argparse
import asyncio
import json
import os
import platform
import subprocess
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from .deployment import checked, digest, load_manifest, lua_config, owner, read_token
from .discovery import check_port, probe
from .install import defaults
from .registration import CodexRegistration


def finish(checks):
    status = (
        "failed"
        if any(c["status"] == "failed" for c in checks)
        else "warning"
        if any(c["status"] == "warning" for c in checks)
        else "passed"
    )
    return {"status": status, "read_only_documents": True, "checks": checks}


def inspect_install(manifest, *, registration=None, check_executable=True):
    checks = []

    def add(name, status, detail):
        checks.append({"check": name, "status": status, "detail": detail})

    try:
        record = load_manifest(manifest)
    except (OSError, ValueError, TypeError, KeyError):
        add(
            "manifest",
            "failed",
            "Missing or invalid install manifest; run installer or pass --manifest",
        )
        return finish(checks)
    add("manifest", "passed", record["state"])
    add(
        "runtime_interpreter",
        "passed"
        if Path(sys.executable).resolve() == Path(record["python"]).resolve()
        else "warning",
        {"current": sys.executable, "configured": record["python"], "doctor_module": __file__},
    )
    if record["state"] != "installed":
        add(
            "installation_state",
            "failed",
            "Install incomplete/removed; inspect manifest before repair",
        )
    add(
        "protocol",
        "passed" if record.get("protocol") == 2 else "failed",
        "Expected private protocol2",
    )
    try:
        workspace = checked(record["workspace"])
        token = read_token(workspace / ".bridge.json")
        extension = next(t for t in record["targets"] if t["kind"] == "extension")
        expected = lua_config(workspace, token, record["port"])
        actual = checked(Path(extension["root"]) / "config.lua").read_bytes()
        add(
            "bridge_config",
            "passed" if actual == expected else "failed",
            "Token/root/port config comparison; values redacted",
        )
        add(
            "workspace_access",
            "passed" if os.access(workspace, os.R_OK | os.W_OK) else "failed",
            "Current-process access check; no write probe performed",
        )
    except (OSError, ValueError, TypeError, KeyError, StopIteration):
        add("bridge_config", "failed", "Missing/malformed private configuration; contents redacted")
    for target in record["targets"]:
        try:
            root = checked(target["root"])
            valid = owner(root, record["installation_id"], target["kind"])
            mismatched = [
                name
                for name, expected in target["files"].items()
                if not checked(root / name).is_file()
                or digest(checked(root / name).read_bytes()) != expected
            ]
            add(
                target["kind"] + "_files",
                "passed" if valid and not mismatched else "failed",
                {"owner_matches": valid, "mismatched": mismatched},
            )
        except (OSError, ValueError):
            add(target["kind"] + "_files", "failed", "Missing or linked resource root")
    for package, expected in (
        ("aseprite-live-mcp", "0.1.0"),
        ("mcp", "2.3.0"),
        ("pillow", "12.3.0"),
        ("pydantic", "2.14.4"),
        ("websockets", "16.1.1"),
    ):
        try:
            actual = version(package)
        except PackageNotFoundError:
            add(package, "failed", "Distribution not installed")
            continue
        add(
            package,
            "passed" if actual == expected else "warning",
            {"installed": actual, "tested": expected},
        )
    add("python", "passed" if sys.version_info >= (3, 12) else "failed", platform.python_version())
    if check_executable:
        try:
            capabilities = probe(record["aseprite_exe"])
            add("aseprite", "passed" if capabilities["tested"] else "warning", capabilities)
        except (OSError, ValueError, TypeError, subprocess.SubprocessError):
            add("aseprite", "failed", "Executable/capability probe failed")
    else:
        add("aseprite", "not_run", "Executable probe disabled")
    if record.get("registration"):
        if registration is None:
            add("codex", "not_run", "Registration CLI not requested/available")
        else:
            try:
                matches = (
                    registration.get(record["registration"]["name"])
                    == record["registration"]["entry"]
                )
            except (OSError, ValueError, subprocess.SubprocessError):
                matches = False
            add(
                "codex",
                "passed" if matches else "failed",
                "Only the managed entry compared; environment values redacted",
            )
    add("gui_handshake", "not_run", "Pass --live; do not run a competing client on the same port")
    add("native_png", "not_run", "Pass --live --preview; writes only private staging/cache files")
    return finish(checks)


async def live_check(manifest, *, preview=False, timeout=10):
    from .bridge import Bridge, BridgeError
    from .storage import Workspace
    from .visual import VisualService

    checks = []

    def add(name, status, detail):
        checks.append({"check": name, "status": status, "detail": detail})

    try:
        record = load_manifest(manifest)
        check_port(record["port"])
        token = read_token(checked(Path(record["workspace"]) / ".bridge.json"))
        async with Bridge(token, port=record["port"], timeout=timeout) as bridge:
            try:
                await asyncio.wait_for(bridge.ready.wait(), timeout)
            except TimeoutError:
                add(
                    "gui_handshake",
                    "failed",
                    "No authenticated GUI handshake. Start Aseprite with installed profile and grant its loopback prompt",
                )
                return checks
            ping = await bridge.call("ping", {})
            add(
                "gui_handshake",
                "passed",
                {
                    "version": ping.get("version"),
                    "api_version": ping.get("api_version"),
                    "protocol": 2,
                },
            )
            state = await bridge.call("get_editor_state", {})
            add("gui_state", "passed", {"open_documents": len(state["sprites"])})
            if preview:
                active = next((d for d in state["sprites"] if d["id"] == state["active_id"]), None)
                if active is None:
                    add(
                        "native_png",
                        "not_run",
                        "No active sprite; doctor does not create documents",
                    )
                else:
                    service = VisualService(bridge, Workspace(Path(record["workspace"])))
                    from io import BytesIO

                    from PIL import Image

                    data, _ = await service.preview(
                        active["id"], scale=1, expected_revision=active["revision"]
                    )
                    with Image.open(BytesIO(data)) as image:
                        width, height = image.size
                        image.verify()
                    add(
                        "native_png",
                        "passed",
                        {"bytes": len(data), "width": width, "height": height},
                    )
    except (OSError, ValueError, TypeError, KeyError, BridgeError, TimeoutError):
        add(
            "live_check",
            "failed",
            "Live check failed or outcome unknown. Inspect native permissions/request_status; never infer rollback",
        )
    return checks


def main(argv=None):
    state, _ = defaults()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=state / "install.json")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--timeout", type=float, default=10)
    parser.add_argument("--no-register", action="store_true")
    args = parser.parse_args(argv)
    if args.preview and not args.live:
        parser.error("--preview requires --live")
    if not 1 <= args.timeout <= 60:
        parser.error("--timeout must be1..60 seconds")
    try:
        registration = None if args.no_register else CodexRegistration()
    except FileNotFoundError:
        registration = None
    report = inspect_install(args.manifest, registration=registration)
    if args.live and report["status"] != "failed":
        checks = asyncio.run(live_check(args.manifest, preview=args.preview, timeout=args.timeout))
        names = {c["check"] for c in checks}
        report = finish([c for c in report["checks"] if c["check"] not in names] + checks)
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 1 if report["status"] == "failed" else 0


if __name__ == "__main__":
    sys.exit(main())
