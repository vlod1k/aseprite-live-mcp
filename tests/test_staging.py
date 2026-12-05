import asyncio
import json

import pytest

from aseprite_mcp.bridge import BridgeError
from aseprite_mcp.storage import Workspace


class Editor:
    client_id = "client"
    session = "editor"
    connected = True

    def __init__(self, outcome="ok"):
        self.outcome = outcome

    async def call(self, operation, args, target=None, revision=None, on_submit=None):
        if operation == "request_status":
            return {
                "found": self.outcome == "ok",
                "response": {"id": args["request_id"], "ok": True, "result": {}},
            }
        if on_submit:
            on_submit("request")
        if self.outcome == "unknown":
            raise BridgeError("OUTCOME_UNKNOWN: fixture", "request")
        if self.outcome == "error":
            raise BridgeError("STATE_CONFLICT")
        return {}


async def test_staging_cleanup_preserves_unknown_and_recovers_only_proven_completion(tmp_path):
    from aseprite_mcp.staging import Staging

    stages = Staging(Workspace(tmp_path))
    editor = Editor("unknown")
    with pytest.raises(BridgeError), stages.stage(editor, "preview") as job:
        job.file("preview.png").write_bytes(b"own")
        await job.call("visual_preview", {})
    assert len(stages.status()["jobs"]) == 1
    assert not (await stages.cleanup(editor))["removed"]
    editor.session = "other"
    editor.outcome = "ok"
    assert not (await stages.cleanup(editor))["removed"]
    editor.session = "editor"
    assert len((await stages.cleanup(editor))["removed"]) == 1
    assert not stages.status()["jobs"]


async def test_staging_known_error_and_local_failure_clean_but_foreign_files_survive(tmp_path):
    from aseprite_mcp.staging import Staging

    stages = Staging(Workspace(tmp_path))
    with pytest.raises(BridgeError), stages.stage(Editor("error"), "preview") as job:
        job.file("preview.png").write_bytes(b"own")
        await job.call("visual_preview", {})
    assert not stages.status()["jobs"]
    with stages.stage(Editor(), "preview") as job:
        (job.directory / "user.txt").write_text("preserve")
    assert (job.directory / "user.txt").read_text() == "preserve"
    assert stages.status()["invalid"]
    with pytest.raises(ValueError, match="STAGING"), stages.stage(Editor(), "preview"):
        pass


def test_staging_quota_and_corrupt_lease_do_not_delete_legacy(tmp_path):
    from aseprite_mcp.staging import Staging

    stages = Staging(Workspace(tmp_path), max_jobs=1)
    legacy = tmp_path / ".staging/old-user.png"
    legacy.write_bytes(b"legacy")
    with stages.stage(Editor(), "preview") as job:
        with pytest.raises(ValueError, match="STAGING"), stages.stage(Editor(), "preview"):
            pass
        lease = json.loads((job.directory / ".lease.json").read_text())
        assert lease["kind"] == "preview"
    assert legacy.read_bytes() == b"legacy"


def test_staging_byte_admission_and_corrupt_metadata_are_fail_closed(tmp_path):
    from aseprite_mcp.staging import Staging

    stages = Staging(Workspace(tmp_path), max_bytes=1024)
    with pytest.raises(ValueError, match="STAGING"), stages.stage(Editor(), "preview"):
        pass
    stages = Staging(Workspace(tmp_path))
    job = stages.stage(Editor(), "preview")
    job.__enter__()
    lease = job.directory / ".lease.json"
    lease.write_text("{broken")
    assert stages.status()["invalid"]
    lease.write_text("[]")
    assert stages.status()["invalid"]
    with pytest.raises(ValueError, match="STAGING"), stages.stage(Editor(), "preview"):
        pass


async def test_staging_junction_preserves_target_and_blocks_root(tmp_path):
    import os
    import subprocess

    from aseprite_mcp.staging import Staging

    if os.name != "nt":
        pytest.skip("Windows junction probe")
    stages = Staging(Workspace(tmp_path))
    outside = tmp_path / "foreign"
    outside.mkdir()
    (outside / "keep.txt").write_text("preserve")
    script = tmp_path / "junction.ps1"
    script.write_text(
        "param([string]$Link,[string]$Target)\nNew-Item -ItemType Junction -Path $Link -Target $Target | Out-Null"
    )
    link = stages.root / ("j-" + "a" * 32)
    await asyncio.to_thread(
        subprocess.run,
        ["powershell", "-NoProfile", "-File", str(script), str(link), str(outside)],
        check=True,
        capture_output=True,
    )
    assert link.is_junction()
    assert stages.status()["invalid"]
    await stages.cleanup(Editor())
    assert (outside / "keep.txt").read_text() == "preserve"
    link.rmdir()  # Remove only the junction itself, never its target.
    job = stages.stage(Editor(), "preview")
    job.__enter__()
    job.directory.rename(job.directory.with_name("preserved-lease"))
    await asyncio.to_thread(
        subprocess.run,
        ["powershell", "-NoProfile", "-File", str(script), str(job.directory), str(outside)],
        check=True,
        capture_output=True,
    )
    job.__exit__(None, None, None)
    assert not (outside / ".lease.json").exists(), "cleanup wrote through replaced junction"
    job.directory.rmdir()


def test_parallel_publication_race_never_replaces_winner(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    storage = Workspace(tmp_path)
    barrier = Barrier(8)

    def publish(i):
        barrier.wait()
        try:
            storage.publish(str(i).encode(), "race.png")
            return i
        except FileExistsError:
            return None

    with ThreadPoolExecutor(max_workers=8) as pool:
        winners = [v for v in pool.map(publish, range(8)) if v is not None]
    assert len(winners) == 1
    assert (tmp_path / "race.png").read_bytes() == str(winners[0]).encode()
