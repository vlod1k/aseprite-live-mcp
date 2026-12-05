import json
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path("scripts/runtime.ps1").resolve()


def invoke(mode, state):
    result = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-File",
            str(SCRIPT),
            "-Mode",
            mode,
            "-StateDirectory",
            str(state),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@pytest.mark.skipif(os.name != "nt", reason="Windows runtime lifecycle")
def test_runtime_inventory_cleanup_preserves_unknown_and_workspace(tmp_path):
    state = tmp_path / "state"
    runtime = state / "runtime"
    runtime.mkdir(parents=True)
    owner = {"schema": 1, "id": "a" * 32, "root": str(runtime.resolve())}
    (state / "runtime-owner.json").write_text(json.dumps(owner))
    (runtime / ".aseprite-mcp-runtime-owner").write_text(owner["id"])
    (runtime / "python.exe").write_bytes(b"owned fixture")
    (state / "assets").mkdir()
    (state / "assets/user.png").write_bytes(b"user art")
    assert invoke("Snapshot", state)["state"] == "snapshotted"
    (runtime / "personal.txt").write_text("preserve")
    assert invoke("Verify", state)["state"] == "partial"
    result = invoke("Cleanup", state)
    assert result["state"] == "partial" and (runtime / "personal.txt").read_text() == "preserve"
    assert not (runtime / "python.exe").exists()
    assert (state / "assets/user.png").read_bytes() == b"user art"


@pytest.mark.skipif(os.name != "nt", reason="Windows runtime lifecycle")
def test_runtime_complete_cleanup_and_tampered_root_refusal(tmp_path):
    state = tmp_path / "state"
    runtime = state / "runtime"
    runtime.mkdir(parents=True)
    owner = {"schema": 1, "id": "b" * 32, "root": str(runtime.resolve())}
    (state / "runtime-owner.json").write_text(json.dumps(owner))
    (runtime / ".aseprite-mcp-runtime-owner").write_text(owner["id"])
    (runtime / "Scripts").mkdir()
    (runtime / "Scripts/python.exe").write_bytes(b"fixture")
    invoke("Snapshot", state)
    forged = dict(owner, root=str(tmp_path / "outside"))
    (state / "runtime-owner.json").write_text(json.dumps(forged))
    rejected = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-File",
            str(SCRIPT),
            "-Mode",
            "Cleanup",
            "-StateDirectory",
            str(state),
        ],
        capture_output=True,
        timeout=30,
        check=False,
    )
    assert rejected.returncode != 0 and (runtime / "Scripts/python.exe").exists()
    (state / "runtime-owner.json").write_text(json.dumps(owner))
    assert invoke("Cleanup", state)["state"] == "removed" and not runtime.exists()
