"""Real GUI → stdio MCP Phase 2 test; only creates and edits its own documents."""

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
    calls = 0
    async with Client(
        StdioServerParameters(command=sys.executable, args=["-m", "aseprite_mcp.server"], env=env),
        read_timeout_seconds=30,
    ) as c:

        async def call(name, **args):
            nonlocal calls
            calls += 1
            result = await c.call_tool(name, args)
            if result.is_error:
                raise RuntimeError(f"{name}: {result.content}")
            return result

        for _ in range(30):
            if (await call("ping")).structured_content["connected"]:
                break
            await asyncio.sleep(1)
        else:
            raise RuntimeError("No GUI bridge connection")
        d = (await call("create_sprite", width=24, height=24)).structured_content
        sid = d["id"]
        rev = d["revision"]

        async def edit(operations):
            nonlocal rev
            result = (
                await call(
                    "edit_sprite", sprite_id=sid, expected_revision=rev, operations=operations
                )
            ).structured_content
            rev = result["revision"]
            return result

        d = await edit([{"kind": "create_group", "name": "Art"}])
        group = d["layers"][1]["layer_id"]
        d = await edit([{"kind": "create_layer", "name": "Icon", "parent_id": group}])
        layer = d["layers"][1]["children"][0]["layer_id"]
        drawn = (
            await call(
                "draw_grid",
                sprite_id=sid,
                expected_revision=rev,
                layer_id=layer,
                x=2,
                y=2,
                rows=[".rr.", "rrrr", "rrrr", ".rr.", "..r."],
                legend={"r": "#ff4040ff"},
            )
        ).structured_content
        rev = drawn["document"]["revision"]
        await edit(
            [
                {"kind": "copy", "layer_id": layer, "x": 2, "y": 2, "width": 4, "height": 5},
                {"kind": "paste", "layer_id": layer, "x": 12, "y": 2},
                {
                    "kind": "scale",
                    "layer_id": layer,
                    "x": 12,
                    "y": 2,
                    "width": 4,
                    "height": 5,
                    "target_width": 8,
                    "target_height": 10,
                },
                {
                    "kind": "outline",
                    "layer_id": layer,
                    "x": 10,
                    "y": 0,
                    "width": 12,
                    "height": 14,
                    "color": "#ffffffff",
                },
            ]
        )
        before = (
            await call(
                "get_pixel_data", sprite_id=sid, layer_id=layer, x=10, y=0, width=12, height=14
            )
        ).structured_content
        await edit(
            [
                {
                    "kind": "shade",
                    "layer_id": layer,
                    "x": 12,
                    "y": 2,
                    "width": 8,
                    "height": 10,
                    "colors": ["#802020ff", "#ff8080ff"],
                    "direction": "right",
                }
            ]
        )
        undone = (await call("undo", sprite_id=sid, expected_revision=rev)).structured_content
        rev = undone["revision"]
        check = (
            await call(
                "get_pixel_data", sprite_id=sid, layer_id=layer, x=10, y=0, width=12, height=14
            )
        ).structured_content
        assert check["rows"] == before["rows"], "Undo pixels differed"
        redone = (await call("redo", sprite_id=sid, expected_revision=rev)).structured_content
        rev = redone["revision"]
        failure = await c.call_tool(
            "edit_sprite",
            {
                "sprite_id": sid,
                "expected_revision": rev,
                "operations": [
                    {"kind": "update_layer", "layer_id": layer, "name": "BAD"},
                    {"kind": "delete_layer", "layer": 999},
                ],
            },
        )
        assert failure.is_error
        state = (await call("get_editor_state")).structured_content
        current = next(s for s in state["sprites"] if s["id"] == sid)
        rev = current["revision"]
        assert current["layers"][1]["children"][0]["name"] == "Icon"
        indexed = (
            await call(
                "create_sprite",
                width=8,
                height=8,
                color_mode="indexed",
                palette=["#00000000", "#ff4040ff", "#ffffffff"],
            )
        ).structured_content
        pasted = (
            await call(
                "edit_sprite",
                sprite_id=indexed["id"],
                expected_revision=indexed["revision"],
                operations=[{"kind": "paste", "x": 1, "y": 1}],
            )
        ).structured_content
        data = (
            await call("get_pixel_data", sprite_id=indexed["id"], x=1, y=1, width=4, height=5)
        ).structured_content
        assert data["rows"][0][1] == "#ff4040ff"
        painted = (
            await call(
                "draw_pixels",
                sprite_id=sid,
                expected_revision=rev,
                layer_id=layer,
                pixels=[[0, 18, "#00ff00ff"]],
            )
        ).structured_content
        rev = painted["document"]["revision"]
        await edit(
            [
                {"kind": "select", "x": 0, "y": 18, "width": 1, "height": 1},
                {
                    "kind": "move",
                    "layer_id": layer,
                    "x": 0,
                    "y": 18,
                    "width": 1,
                    "height": 1,
                    "dx": 3,
                    "dy": 18,
                    "respect_selection": True,
                },
            ]
        )
        moved = (
            await call(
                "get_pixel_data", sprite_id=sid, layer_id=layer, x=3, y=18, width=1, height=1
            )
        ).structured_content
        assert moved["rows"] == [["#00ff00ff"]]
        await edit(
            [
                {"kind": "select_mask", "rows": ["x."], "x": 2, "y": 2},
                {
                    "kind": "copy",
                    "layer_id": layer,
                    "x": 2,
                    "y": 2,
                    "width": 2,
                    "height": 1,
                    "respect_selection": True,
                },
                {"kind": "paste", "layer_id": layer, "x": 20, "y": 20},
                {
                    "kind": "transform",
                    "layer_id": layer,
                    "x": 20,
                    "y": 20,
                    "width": 2,
                    "height": 1,
                    "mode": "rotate_cw",
                },
            ]
        )
        await edit(
            [
                {"kind": "select_mask", "rows": ["xx..", "xx..", "..xx", "..xx"], "x": 2, "y": 2},
                {
                    "kind": "mirror",
                    "layer_id": layer,
                    "x": 2,
                    "y": 2,
                    "width": 4,
                    "height": 4,
                    "respect_selection": True,
                },
            ]
        )
        state = (await call("get_editor_state")).structured_content
        assert state["active_id"] == indexed["id"], "inactive edit changed active document"
        extracted = (await call("extract_palette", sprite_id=sid, max_colors=8)).structured_content
        assert extracted["unique_colors"] >= 3
        palette = (await call("get_palette", sprite_id=sid)).structured_content
        assert palette["colors"]
        await edit(
            [
                {
                    "kind": "reduce_colors",
                    "colors": ["#00000000", "#802020ff", "#ff8080ff", "#ffffffff"],
                }
            ]
        )
        await edit([{"kind": "deselect"}])
        preview = await call("get_canvas_preview", sprite_id=sid, scale=12)
        block = next(b for b in preview.content if b.type == "image")
        artifact = root / ".runtime/phase2-preview.png"
        artifact.write_bytes(base64.b64decode(block.data))
        saved = (
            await call(
                "save_sprite",
                sprite_id=sid,
                expected_revision=rev,
                path=f"phase2-{time.time_ns()}.aseprite",
            )
        ).structured_content
        print(
            json.dumps(
                {
                    "gui_phase2": "passed",
                    "calls": calls,
                    "png": str(artifact),
                    "saved": saved["path"],
                    "indexed_id": pasted["id"],
                    "unique_colors": extracted["unique_colors"],
                }
            )
        )


if __name__ == "__main__":
    asyncio.run(main())
