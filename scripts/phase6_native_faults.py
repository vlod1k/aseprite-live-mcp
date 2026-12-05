"""Opt-in native GUI fault injection. Connect only to an owned benchmark profile."""

import argparse
import asyncio
import json
import os
import subprocess
import time
from pathlib import Path

from aseprite_mcp.bridge import Bridge, BridgeError
from aseprite_mcp.storage import Workspace


class DroppingPeer:
    def __init__(self, peer, bridge):
        self.peer, self.bridge = peer, bridge

    def __getattr__(self, key):
        return getattr(self.peer, key)

    async def responses(self):
        async for raw in self.peer:
            data = json.loads(raw)
            if self.bridge.drop and data.get("id") in self.bridge.pending:
                self.bridge.drop = False
                self.bridge.dropped = data
                await self.peer.close()
                break
            yield raw

    def __aiter__(self):
        return self.responses()


class FaultBridge(Bridge):
    drop = False
    dropped = None

    async def handle(self, peer):
        await super().handle(DroppingPeer(peer, self))


def restart_owned(base):
    meta = json.loads((base / "editor.json").read_text())
    script = base / "restart-owned.ps1"
    script.write_text("""param([int]$OwnedProcessId,[string]$ExpectedExe,[string]$ExpectedStartup)
$owned=Get-CimInstance Win32_Process -Filter "ProcessId=$OwnedProcessId"
if(-not $owned -or $owned.ExecutablePath -ne $ExpectedExe -or -not $owned.CommandLine.Contains($ExpectedStartup)){throw 'Owned editor identity mismatch'}
Stop-Process -Id $OwnedProcessId
""")
    subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-File",
            str(script),
            str(meta["pid"]),
            meta["exe"],
            meta["startup"],
        ],
        check=True,
        capture_output=True,
    )
    with (base / "restarted-editor.log").open("wb") as log:
        process = subprocess.Popen(
            [meta["exe"], "--script", meta["startup"]],
            env=dict(os.environ, ASEPRITE_USER_FOLDER=meta["profile"]),
            stdout=log,
            stderr=subprocess.STDOUT,
        )
    meta["pid"] = process.pid
    (base / "editor.json").write_text(json.dumps(meta))


async def run(base, port, cycles, restart=False):
    token = json.loads((base / "assets/.bridge.json").read_text())["token"]
    events = []
    async with FaultBridge(token, port=port, timeout=10) as bridge:
        await asyncio.wait_for(bridge.ready.wait(), 30)
        doc = await bridge.call("create_sprite", {"width": 64, "height": 64})
        sid = doc["id"]
        for cycle in range(cycles):
            bridge.drop = True
            began = time.perf_counter()
            try:
                await bridge.call(
                    "edit",
                    {"operations": [{"kind": "create_layer", "name": f"fault-{cycle}"}]},
                    sid,
                )
            except BridgeError as error:
                assert str(error).startswith("OUTCOME_UNKNOWN"), str(error)
            else:
                raise AssertionError("Fault did not discard response")
            assert bridge.dropped["ok"] is True, bridge.dropped
            await asyncio.wait_for(bridge.ready.wait(), 30)
            status = await bridge.refresh_status()
            assert not status["unresolved"] and not bridge.pending
            states = await bridge.call("get_editor_state", {})
            current = next(d for d in states["sprites"] if d["id"] == sid)
            assert len(current["layers"]) == cycle + 2, "double commit or missing layer"
            events.append(
                {
                    "cycle": cycle + 1,
                    "layers": len(current["layers"]),
                    "elapsed_ms": (time.perf_counter() - began) * 1000,
                    "pending": len(bridge.pending),
                    "unresolved": len(bridge.unresolved),
                }
            )
            print(f"native reconnect {cycle + 1}/{cycles}: exactly one layer committed", flush=True)
        # Check revision stability after editor idle, then stale rejection.
        current = await bridge.call(
            "draw_compact", {"rows": ["r" * 64] * 64, "legend": {"r": "#ff0000ff"}}, sid
        )
        revision = current["document"]["revision"]
        await asyncio.sleep(0.2)
        states = await bridge.call("get_editor_state", {})
        idle = next(d for d in states["sprites"] if d["id"] == sid)
        events.append({"idle_revision_before": revision, "idle_revision_after": idle["revision"]})
        print("idle revisions", revision, idle["revision"], flush=True)
        await bridge.call("undo", {}, sid, idle["revision"])
        try:
            await bridge.call("draw", {"pixels": [[0, 0, "#00ff00ff"]]}, sid, idle["revision"])
        except BridgeError as error:
            assert "STATE_CONFLICT" in str(error)
        else:
            raise AssertionError("Stale revision accepted after Undo")
        events.append(
            {
                "stale_after_undo": "rejected",
                "transport": (await bridge.call("ping", {}))["transport"],
            }
        )
        storage = Workspace(base / "assets")
        bridge.drop = True
        try:
            with storage.staging.stage(bridge, "save") as job:
                path = job.file("document.aseprite")
                await job.call("save_copy", {"path": path.as_posix()}, sid)
        except BridgeError as error:
            assert str(error).startswith("OUTCOME_UNKNOWN")
        else:
            raise AssertionError("Save response was not dropped")
        assert path.is_file() and storage.staging.status()["jobs"]
        await asyncio.wait_for(bridge.ready.wait(), 30)
        await bridge.refresh_status()
        cleaned = await storage.staging.cleanup(bridge)
        assert len(cleaned["removed"]) == 1 and not cleaned["jobs"]
        events.append({"unknown_save_cleanup": "cache_proven_completed", "remaining_jobs": 0})
        if restart:
            old_session = bridge.session
            bridge.drop = True
            try:
                await bridge.call(
                    "edit",
                    {"operations": [{"kind": "create_layer", "name": "before-editor-restart"}]},
                    sid,
                )
            except BridgeError as error:
                assert str(error).startswith("OUTCOME_UNKNOWN")
            request_id = next(iter(bridge.unresolved))
            await asyncio.to_thread(restart_owned, base)
            deadline = time.monotonic() + 30
            while bridge.session == old_session or not bridge.connected:
                assert time.monotonic() < deadline, "Editor restart handshake timeout"
                await asyncio.sleep(0.1)
            try:
                await bridge.call("draw", {"pixels": [[0, 0, "#ffffffff"]]}, sid)
            except BridgeError as error:
                assert "STALE_SESSION" in str(error)
            else:
                raise AssertionError("Old editor handle accepted")
            status = bridge.request_status()
            assert any(r["request_id"] == request_id for r in status["historical_unknown"])
            assert not bridge.pending and not bridge.unresolved
            events.append(
                {
                    "editor_restart": "passed",
                    "old_handle": "rejected",
                    "old_unknown": "reported_historically_not_replayed",
                }
            )
    (base / "native-faults.json").write_text(json.dumps(events, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--cycles", type=int, default=10)
    parser.add_argument("--restart", action="store_true")
    args = parser.parse_args()
    base = Path(args.profile).resolve()
    assert base.is_relative_to(Path(".runtime/phase6").resolve())
    assert json.loads((base / "editor.json").read_text())["port"] == args.port
    asyncio.run(run(base, args.port, args.cycles, args.restart))
