"""Phase 4 GUI gate through standard MCP. Only creates its own fixtures/artifacts."""

import asyncio
import base64
import json
import os
import sys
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
        read_timeout_seconds=45,
    ) as client:

        async def call(name, **args):
            nonlocal calls
            calls += 1
            if os.environ.get("ASEPRITE_SMOKE_TRACE"):
                print(f"{calls}: {name}", flush=True)
            result = await client.call_tool(name, args)
            if result.is_error:
                raise RuntimeError(f"{name}: {result.content}")
            return result

        def image(result):
            data = base64.b64decode(next(c.data for c in result.content if c.type == "image"))
            meta = json.loads(result.content[0].text)
            assert Path(meta["path"]).read_bytes() == data, "fallback differs from ImageContent"
            return data, meta

        for _ in range(30):
            if (await call("ping")).structured_content["connected"]:
                break
            await asyncio.sleep(1)
        else:
            raise RuntimeError("No live GUI connected")
        d = (await call("create_sprite", width=16, height=16)).structured_content
        sid, revision = d["id"], d["revision"]

        async def edit(ops):
            nonlocal revision
            d = (
                await call("edit_sprite", sprite_id=sid, expected_revision=revision, operations=ops)
            ).structured_content
            revision = d["revision"]
            return d

        d = await edit([{"kind": "create_group", "name": "Fixture"}])
        group = d["layers"][1]["layer_id"]
        d = await edit([{"kind": "create_layer", "name": "Shape", "parent_id": group}])
        layer = d["layers"][1]["children"][0]["layer_id"]
        pixels = [[x, y, "#486898ff"] for y in range(5, 9) for x in range(4, 8)]
        pixels += [[0, 0, "#486898ff"], [5, 6, "#ffffffff"]]
        for y in range(3):
            pixels += [
                [x, y + 1, "#e0a040ff" if x < 10 + y else "#805028ff"] for x in range(8 + y, 12 + y)
            ]
        d = (
            await call(
                "draw_pixels",
                sprite_id=sid,
                expected_revision=revision,
                layer_id=layer,
                pixels=pixels,
            )
        ).structured_content
        revision = d["document"]["revision"]
        a = (
            await call(
                "edit_animation",
                sprite_id=sid,
                expected_revision=revision,
                operations=[{"kind": "create_frame", "frame": 2}],
            )
        ).structured_content
        revision = a["revision"]

        async def preview(**args):
            return image(
                await call(
                    "get_canvas_preview", sprite_id=sid, scale=8, background="checker", **args
                )
            )

        original, meta = await preview(frame=1)
        assert not meta["cache_hit"]
        repeated, meta = await preview(frame=1)
        assert meta["cache_hit"] and original == repeated
        second, meta = await preview(frame=2)
        assert not meta["cache_hit"] and second != original
        await edit([{"kind": "update_layer", "layer_id": layer, "visible": False}])
        hidden, meta = await preview(frame=1)
        assert not meta["cache_hit"] and hidden != original
        d = (await call("undo", sprite_id=sid, expected_revision=revision)).structured_content
        revision = d["revision"]
        undone, meta = await preview(frame=1)
        assert not meta["cache_hit"] and undone == original
        cropped, meta = image(
            await call(
                "get_canvas_preview",
                sprite_id=sid,
                frame=1,
                scale=8,
                layer_id=group,
                crop={"x": 4, "y": 5, "width": 4, "height": 4},
                background="contrast",
            )
        )
        (root / ".runtime/phase4-crop.png").write_bytes(cropped)
        (root / ".runtime/phase4-preview.png").write_bytes(original)
        analysis = (
            await call("analyze_sprite", sprite_id=sid, frame=1, expected_revision=revision)
        ).structured_content
        issues = (
            await call("detect_visual_issues", sprite_id=sid, frame=1, expected_revision=revision)
        ).structured_content
        assert analysis["components"]["count"] >= 2 and analysis["classification"] == "observation"
        kinds = {c["kind"] for c in issues["candidates"]}
        assert {
            "disconnected_component",
            "small_color_cluster",
            "aligned_color_boundaries",
        } <= kinds
        assert not issues["automatic_correction"]
        await edit([{"kind": "select_mask", "x": 4, "y": 5, "rows": ["x.x", ".x.", "xxx"]}])
        await call("set_active_frame", sprite_id=sid, expected_revision=revision, frame=1)
        cp1 = (
            await call("create_checkpoint", sprite_id=sid, expected_revision=revision)
        ).structured_content
        d = (
            await call(
                "draw_pixels",
                sprite_id=sid,
                expected_revision=revision,
                layer_id=layer,
                frame=1,
                pixels=[[0, 1, "#ff0000ff"]],
            )
        ).structured_content
        revision = d["document"]["revision"]
        cp2 = (
            await call("create_checkpoint", sprite_id=sid, expected_revision=revision)
        ).structured_content
        _, difference = image(
            await call(
                "compare_checkpoints",
                checkpoint_a=cp1["checkpoint_id"],
                checkpoint_b=cp2["checkpoint_id"],
            )
        )
        assert difference["changed_pixels"] == 1 and difference["changes"]["file_bytes_differ"]
        before = (await call("get_editor_state")).structured_content
        restored = (
            await call("restore_checkpoint", checkpoint_id=cp1["checkpoint_id"])
        ).structured_content
        restored_id = restored["document"]["id"]
        assert restored_id != sid and not restored["undo_history_restored"]
        restored_pixels, _ = image(
            await call(
                "get_canvas_preview", sprite_id=restored_id, frame=1, scale=8, background="checker"
            )
        )
        assert restored_pixels == original
        cp3 = (
            await call(
                "create_checkpoint",
                sprite_id=restored_id,
                expected_revision=restored["document"]["revision"],
            )
        ).structured_content
        p1 = Path(cp1["preview_path"]).parent
        p3 = Path(cp3["preview_path"]).parent
        assert json.loads((p1 / "selection.json").read_text()) == json.loads(
            (p3 / "selection.json").read_text()
        )
        m1 = json.loads((p1 / "metadata.json").read_text())
        m3 = json.loads((p3 / "metadata.json").read_text())
        assert (
            m1["active_layer_path"] == m3["active_layer_path"]
            and m1["active_frame"] == m3["active_frame"]
        )
        after = (await call("get_editor_state")).structured_content
        assert len(after["sprites"]) == len(before["sprites"]) + 1
        source = next(s for s in after["sprites"] if s["id"] == sid)
        assert source["revision"] == revision
        # Palette changes invalidate cached indexed rendering too.
        indexed = (
            await call("create_sprite", width=4, height=4, color_mode="indexed")
        ).structured_content
        iid, ir = indexed["id"], indexed["revision"]
        drawn = (
            await call(
                "draw_pixels", sprite_id=iid, expected_revision=ir, pixels=[[1, 1, "#ffffffff"]]
            )
        ).structured_content
        ir = drawn["document"]["revision"]
        white, _ = image(await call("get_canvas_preview", sprite_id=iid, scale=8))
        changed = (
            await call(
                "edit_sprite",
                sprite_id=iid,
                expected_revision=ir,
                operations=[
                    {"kind": "set_palette", "colors": ["#00000000", "#000000ff", "#ff0000ff"]}
                ],
            )
        ).structured_content
        ir = changed["revision"]
        red, meta = image(await call("get_canvas_preview", sprite_id=iid, scale=8))
        assert not meta["cache_hit"] and white != red
        await call("undo", sprite_id=iid, expected_revision=ir)
        again, meta = image(await call("get_canvas_preview", sprite_id=iid, scale=8))
        assert not meta["cache_hit"] and again == white
        inventory = (await call("list_checkpoints")).structured_content
        assert not inventory["invalid"]
        result = {
            "status": "passed",
            "calls": calls,
            "checkpoints": [cp1["checkpoint_id"], cp2["checkpoint_id"], cp3["checkpoint_id"]],
            "components": analysis["components"]["count"],
            "candidate_kinds": sorted(kinds),
            "difference": difference,
            "preview": str(root / ".runtime/phase4-preview.png"),
        }
        (root / ".runtime/phase4-result.json").write_text(
            json.dumps(result, indent=2), encoding="utf-8"
        )
        print(json.dumps(result, indent=2))


asyncio.run(main())
