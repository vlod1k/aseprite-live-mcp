"""Built artifacts must work without the development checkout."""

import json
import os
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def distributions(tmp_path_factory):
    output = tmp_path_factory.mktemp("dist")
    subprocess.run(
        ["uv", "--cache-dir", str(ROOT / ".uv-cache"), "build", "--out-dir", str(output)],
        cwd=ROOT,
        check=True,
        capture_output=True,
        timeout=120,
    )
    return next(output.glob("*.whl")), next(output.glob("*.tar.gz"))


def test_wheel_and_sdist_include_runtime_resources_without_private_files(distributions):
    wheel, sdist = distributions
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
        assert "aseprite_mcp/resources/extension/main.lua" in names
        assert "aseprite_mcp/resources/extension/transport.lua" in names
        assert "aseprite_mcp/resources/skills/aseprite-pixel-art/SKILL.md" in names
        assert any(n.endswith("/LICENSE") for n in names)
        assert not any(
            n.endswith(("config.lua", ".bridge.json", "Aseprite.exe")) or "/.runtime/" in n
            for n in names
        )
    with tarfile.open(sdist) as archive:
        names = archive.getnames()
        assert any(n.endswith("/extension/main.lua") for n in names)
        assert not any("/.runtime/" in n or "/.uv-cache/" in n or "/.venv/" in n for n in names)


def test_installed_wheel_reads_resources_outside_checkout(distributions, tmp_path):
    wheel, _ = distributions
    runtime = tmp_path / "runtime"
    subprocess.run(
        ["uv", "venv", "--python", sys.executable, str(runtime)],
        check=True,
        capture_output=True,
        timeout=30,
    )
    python = runtime / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    subprocess.run(
        [
            "uv",
            "--cache-dir",
            str(ROOT / ".uv-cache"),
            "pip",
            "install",
            "--python",
            str(python),
            "--no-deps",
            str(wheel),
        ],
        check=True,
        capture_output=True,
        timeout=30,
    )
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    result = subprocess.run(
        [
            str(python),
            "-c",
            "import json;from aseprite_mcp.resources import bundle_files;print(json.dumps({k:len(bundle_files(k)) for k in ('extension','skill')}))",
        ],
        cwd=tmp_path,
        env=env,
        check=False,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {"extension": 10, "skill": 5}
