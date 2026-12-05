"""One read-only fresh CLI vision check against an installed owned profile.

Uses the caller's existing Codex authentication, ignoring their config for this
invocation only. Never copies credentials or modifies global MCP registration.
Start the prepared editor first; no document mutation is requested here.
"""

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    record = json.loads(args.manifest.read_text(encoding="utf-8"))
    args.output.mkdir(parents=True, exist_ok=True)
    # JSON string quoting is valid for these TOML basic strings; no shell involved.
    quote = json.dumps
    config = (
        "mcp_servers={phase7={command="
        + quote(record["python"])
        + ',args=["-m","aseprite_mcp.server"],env={ASEPRITE_MCP_ROOT='
        + quote(record["workspace"])
        + ",ASEPRITE_MCP_PORT="
        + quote(str(record["port"]))
        + "}}}"
    )
    executable = shutil.which("codex.exe" if os.name == "nt" else "codex")
    if not executable:
        raise FileNotFoundError("Native Codex CLI required")
    prompt = (
        "Release verification only, read-only. Use the phase7 MCP: get_editor_state, then "
        "get_canvas_preview of the open knight sprite frame1 scale4. Inspect the returned "
        "ImageContent yourself. In your final answer describe visible subject, shield color "
        "and emblem, armor and weapon, plus sprite dimensions/frame count from state. "
        "No shell commands, other tools, file edits or document mutations. Do not infer "
        "image appearance from filenames. Report failure if no actual image was received."
    )
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    # Do not inherit a test CODEX_HOME lacking the caller's auth; the caller
    # deliberately chooses their auth home before invoking this opt-in script.
    command = [
        executable,
        "exec",
        "--ignore-user-config",
        "--ephemeral",
        "--skip-git-repo-check",
        "--sandbox",
        "read-only",
        "--json",
        "-c",
        config,
        "-C",
        str(args.output.resolve()),
        "-o",
        str((args.output / "answer.txt").resolve()),
        prompt,
    ]
    with (
        (args.output / "events.jsonl").open("x", encoding="utf-8") as out,
        (args.output / "stderr.txt").open("x", encoding="utf-8") as err,
    ):
        result = subprocess.run(command, env=env, stdout=out, stderr=err, timeout=180, check=False)
    print(json.dumps({"exit_code": result.returncode, "output": str(args.output)}))
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
