"""Narrow Codex CLI registration. Never rewrite a whole configuration file."""

import json
import os
import shutil
import subprocess


class CodexRegistration:
    def __init__(self, executable=None):
        self.executable = executable or shutil.which("codex.exe" if os.name == "nt" else "codex")
        if not self.executable:
            raise FileNotFoundError("CODEX_NOT_FOUND: install Codex CLI or use --no-register")
        if os.name == "nt" and not str(self.executable).lower().endswith(".exe"):
            raise ValueError("Pass the native Codex.exe; batch/shell launchers are not accepted")

    def get(self, name):
        r = subprocess.run(
            [str(self.executable), "mcp", "get", name, "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=20,
            check=False,
        )
        if r.returncode:
            if "No MCP server named" in r.stderr:
                return None
            raise ValueError("CODEX_READ_FAILED: configuration could not be inspected")
        data = json.loads(r.stdout)
        t = data.get("transport", {})
        if t.get("type") != "stdio":
            return {"foreign_transport": t.get("type")}
        if (
            not data.get("enabled", True)
            or t.get("cwd")
            or t.get("env_vars")
            or data.get("enabled_tools")
            or data.get("disabled_tools")
        ):
            return {"customized": True}
        return {"command": t["command"], "args": t.get("args", []), "env": t.get("env") or {}}

    def add(self, name, entry):
        args = [str(self.executable), "mcp", "add", name]
        for key, value in entry["env"].items():
            args += ["--env", f"{key}={value}"]
        args += ["--", entry["command"], *entry["args"]]
        if subprocess.run(args, capture_output=True, timeout=20, check=False).returncode:
            raise ValueError("CODEX_REGISTER_FAILED")

    def remove(self, name):
        if subprocess.run(
            [str(self.executable), "mcp", "remove", name],
            capture_output=True,
            timeout=20,
            check=False,
        ).returncode:
            raise ValueError("CODEX_REMOVE_FAILED")
