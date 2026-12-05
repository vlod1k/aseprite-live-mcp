"""Manifest install/uninstall CLI; no user image or whole-config replacement."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from .deployment import deploy, uninstall
from .discovery import discover, probe
from .registration import CodexRegistration


def defaults():
    state = (
        Path(os.environ.get("LOCALAPPDATA", str(Path.home() / ".local/state")))
        / "aseprite-live-mcp"
    )
    profile = Path(
        os.environ.get(
            "ASEPRITE_USER_FOLDER",
            str(Path(os.environ.get("APPDATA", str(Path.home() / ".config"))) / "Aseprite"),
        )
    )
    return state, profile


def main(argv=None):
    state, profile = defaults()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", nargs="?", choices=("install", "uninstall", "discover"), default="install"
    )
    parser.add_argument(
        "--workspace",
        type=Path,
        default=Path(os.environ.get("ASEPRITE_MCP_ROOT", str(state / "assets"))),
    )
    parser.add_argument("--profile", type=Path, default=profile)
    parser.add_argument("--manifest", type=Path, default=state / "install.json")
    parser.add_argument(
        "--port", type=int, default=int(os.environ.get("ASEPRITE_MCP_PORT", "9896"))
    )
    parser.add_argument("--aseprite-exe", type=Path, default=os.environ.get("ASEPRITE_EXE"))
    parser.add_argument(
        "--skill-dir", type=Path, default=Path.home() / ".agents/skills/aseprite-pixel-art"
    )
    parser.add_argument("--no-skill", action="store_true")
    parser.add_argument("--no-register", action="store_true")
    parser.add_argument("--codex-exe")
    args = parser.parse_args(argv)
    try:
        if args.action == "discover":
            exe = discover(args.aseprite_exe)
            result = {"aseprite_exe": str(exe), "capabilities": probe(exe)}
        else:
            registration = None if args.no_register else CodexRegistration(args.codex_exe)
            if args.action == "uninstall":
                result = uninstall(args.manifest, registration=registration)
            else:
                exe = discover(args.aseprite_exe)
                capabilities = probe(exe)
                result = deploy(
                    workspace=args.workspace,
                    profile=args.profile,
                    manifest=args.manifest,
                    port=args.port,
                    skill_dir=None if args.no_skill else args.skill_dir,
                    registration=registration,
                    aseprite_exe=exe,
                )
                result = dict(result, aseprite_capabilities=capabilities)
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return 2 if result.get("state") == "partial" else 0
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        message = (
            str(error)
            if isinstance(error, (ValueError, FileNotFoundError))
            else type(error).__name__
        )
        print(json.dumps({"state": "error", "message": message[:500]}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
