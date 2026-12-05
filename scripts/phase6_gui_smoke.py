"""Owned-profile MCP integration. Native permission dialogs are handled in UI."""

import asyncio
import json
import os
import sys
import time
import uuid
from pathlib import Path

from mcp import Client, StdioServerParameters


async def run(base, port):
    trace = []
    env = dict(os.environ, ASEPRITE_MCP_ROOT=str(base / "assets"), ASEPRITE_MCP_PORT=str(port))
    params = StdioServerParameters(command=sys.executable, args=[__file__, "--server"], env=env)
    async with Client(params, read_timeout_seconds=75) as client:

        async def call(name, args, error=False):
            print("smoke:", name, flush=True)
            start = time.perf_counter()
            result = await client.call_tool(name, args)
            trace.append(
                {
                    "tool": name,
                    "elapsed_ms": (time.perf_counter() - start) * 1000,
                    "error": result.is_error,
                    "output_bytes": len(result.model_dump_json().encode()),
                }
            )
            assert result.is_error == error, result.content
            return result.structured_content

        for _ in range(300):
            if (await client.call_tool("ping", {})).structured_content["connected"]:
                break
            await asyncio.sleep(0.1)
        else:
            raise RuntimeError("No owned editor connection")
        doc = await call("create_sprite", {"width": 64, "height": 64})
        sid = doc["id"]
        other = await call("create_sprite", {"width": 8, "height": 8})
        drawn = await call(
            "draw_grid",
            {
                "sprite_id": sid,
                "expected_revision": doc["revision"],
                "rows": ["r" * 64] * 64,
                "legend": {"r": "#3a8bcdff"},
            },
        )
        states = await call("get_editor_state", {})
        assert states["active_id"] == other["id"], "drawing changed active foreign tab"
        rev = drawn["document"]["revision"]
        await call("undo", {"sprite_id": sid, "expected_revision": rev})
        await call(
            "draw_pixels",
            {"sprite_id": sid, "expected_revision": rev, "pixels": [[0, 0, "#ffffffff"]]},
            error=True,
        )
        states = await call("get_editor_state", {})
        rev = next(d["revision"] for d in states["sprites"] if d["id"] == sid)
        drawn = await call(
            "draw_grid",
            {
                "sprite_id": sid,
                "expected_revision": rev,
                "rows": ["r" * 64] * 64,
                "legend": {"r": "#3a8bcdff"},
            },
        )
        rev = drawn["document"]["revision"]
        await call("get_canvas_preview", {"sprite_id": sid, "frame": 1, "scale": 1})
        prefix = "phase6-smoke-" + uuid.uuid4().hex
        await call(
            "save_sprite",
            {"sprite_id": sid, "expected_revision": rev, "path": prefix + ".aseprite"},
        )
        checkpoint = await call("create_checkpoint", {"sprite_id": sid, "expected_revision": rev})
        await call("restore_checkpoint", {"checkpoint_id": checkpoint["checkpoint_id"]})
        animation = await call(
            "edit_animation",
            {
                "sprite_id": sid,
                "expected_revision": rev,
                "operations": [{"kind": "duplicate_frame", "frame": 1}],
            },
        )
        await call(
            "export_animation",
            {
                "sprite_id": sid,
                "expected_revision": animation["revision"],
                "path": prefix,
                "format": "sprite_sheet",
            },
        )
        stages = await call("get_staging_status", {})
        assert not stages["jobs"] and not stages["invalid"], stages
        await call("cleanup_staging", {})
        (base / "gui-smoke.json").write_text(
            json.dumps(
                {
                    "profile": "owned",
                    "timeout_seconds": 45,
                    "permission_dialog_time_included_in_smoke_not_performance": True,
                    "inactive_target_preserved": True,
                    "stale_after_undo": "rejected",
                    "staging_after_completed_writes": stages,
                    "calls": trace,
                },
                indent=2,
            )
        )
        print("GUI_SMOKE_PASSED", flush=True)


if __name__ == "__main__":
    if "--server" in sys.argv:
        from aseprite_mcp import server
        from aseprite_mcp.bridge import Bridge

        class PermissionSetupBridge(Bridge):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **dict(kwargs, timeout=45))

        server.Bridge = PermissionSetupBridge
        server.main()
    else:
        base = Path(sys.argv[1]).resolve()
        assert base.is_relative_to(Path(".runtime/phase6").resolve())
        port = json.loads((base / "editor.json").read_text())["port"]
        asyncio.run(run(base, port))
