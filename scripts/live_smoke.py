"""Opt-in real GUI + stdio smoke test. Creates its own new sprite only."""

import asyncio
import base64
import json
import os
import sys
import time
from pathlib import Path

from mcp import Client, StdioServerParameters


async def main():
    root = Path(__file__).resolve().parents[1]
    env = dict(
        os.environ, PYTHONPATH=str(root / "src"), ASEPRITE_MCP_ROOT=str(root / ".runtime/assets")
    )
    async with Client(
        StdioServerParameters(command=sys.executable, args=["-m", "aseprite_mcp.server"], env=env),
        read_timeout_seconds=20,
    ) as c:

        async def call(name, **args):
            result = await c.call_tool(name, args)
            if result.is_error:
                raise RuntimeError(f"{name}: {result.content}")
            return result

        for _ in range(30):
            ping = await call("ping")
            if ping.structured_content["connected"]:
                break
            await asyncio.sleep(1)
        else:
            raise RuntimeError("GUI extension did not connect in 30 seconds")
        print("GUI:", json.dumps(ping.structured_content))
        created = (await call("create_sprite", width=16, height=16)).structured_content
        sid = created["id"]
        drawn = (
            await call(
                "draw_grid",
                sprite_id=sid,
                expected_revision=created["revision"],
                rows=[
                    "rrrr....gggg",
                    "rrrr....gggg",
                    "............",
                    "....bbbb....",
                    "....bbbb....",
                ],
                legend={"r": "#ff0000ff", "g": "#00ff00ff", "b": "#0000ffff"},
            )
        ).structured_content
        rev = drawn["document"]["revision"]
        undone = (await call("undo", sprite_id=sid, expected_revision=rev)).structured_content
        redone = (
            await call("redo", sprite_id=sid, expected_revision=undone["revision"])
        ).structured_content
        conflict = await c.call_tool(
            "draw_pixels",
            {
                "sprite_id": sid,
                "expected_revision": created["revision"],
                "pixels": [[0, 0, "#ffffffff"]],
            },
        )
        assert conflict.is_error, "stale revision accepted"
        image = await call("get_canvas_preview", sprite_id=sid, scale=16)
        block = next(block for block in image.content if block.type == "image")
        (root / ".runtime/live-preview.png").write_bytes(base64.b64decode(block.data))
        path = f"smoke-{time.time_ns()}.aseprite"
        saved = (
            await call(
                "save_sprite", sprite_id=sid, expected_revision=redone["revision"], path=path
            )
        ).structured_content
        reopened = (await call("open_sprite", path=path)).structured_content
        assert reopened["width"] == 16 and reopened["height"] == 16
        duplicate = await c.call_tool(
            "save_sprite", {"sprite_id": sid, "expected_revision": redone["revision"], "path": path}
        )
        assert duplicate.is_error, "existing file overwritten"
        print(
            json.dumps(
                {
                    "saved": saved["path"],
                    "reopened_id": reopened["id"],
                    "png": str(root / ".runtime/live-preview.png"),
                    "undo_redo": True,
                    "stale_revision_rejected": True,
                    "overwrite_rejected": True,
                }
            )
        )


if __name__ == "__main__":
    asyncio.run(main())
