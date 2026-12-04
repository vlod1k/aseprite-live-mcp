"""Real GUI -> standard stdio MCP animation gate. Creates only its own documents."""

import asyncio
import base64
import json
import os
import sys
import time
from io import BytesIO
from pathlib import Path

from mcp import Client, StdioServerParameters
from PIL import Image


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
            result = await client.call_tool(name, args)
            if result.is_error:
                raise RuntimeError(f"{name}: {result.content}")
            return result

        for _ in range(30):
            if (await call("ping")).structured_content["connected"]:
                break
            await asyncio.sleep(1)
        else:
            raise RuntimeError("No live GUI connected")
        document = (await call("create_sprite", width=16, height=16)).structured_content
        sid, revision = document["id"], document["revision"]
        animation = (
            await call(
                "edit_animation",
                sprite_id=sid,
                expected_revision=revision,
                operations=[{"kind": "create_frame", "frame": i} for i in range(2, 9)]
                + [
                    {"kind": "set_duration", "frame": i, "duration_ms": 70 + i * 10}
                    for i in range(1, 9)
                ]
                + [
                    {
                        "kind": "set_tag",
                        "name": "bounce",
                        "from_frame": 1,
                        "to_frame": 8,
                        "direction": "forward",
                    }
                ],
            )
        ).structured_content
        revision = animation["revision"]
        for frame in range(1, 9):
            x, y = frame, [7, 5, 3, 2, 2, 3, 5, 7][frame - 1]
            pixels = [
                [px, py, "#ffb44aff"]
                for py in range(y, y + 4)
                for px in range(x, x + 4)
                if (px - x, py - y) not in ((0, 0), (3, 0), (0, 3), (3, 3))
            ]
            pixels += [[px, 13, "#687888ff"] for px in range(1, 15)]
            pixels += [[x + 1, y, "#fff0c8ff"], [x + 2, y + 3, "#c45c28ff"]]
            drawn = (
                await call(
                    "draw_pixels",
                    sprite_id=sid,
                    expected_revision=revision,
                    frame=frame,
                    pixels=pixels,
                )
            ).structured_content
            revision = drawn["document"]["revision"]
        await call("set_active_frame", sprite_id=sid, expected_revision=revision, frame=8)
        preview = await call("get_canvas_preview", sprite_id=sid, frame=3, scale=1)
        data = base64.b64decode(next(c.data for c in preview.content if c.type == "image"))
        with Image.open(BytesIO(data)) as image:
            assert image.getpixel((4, 3)) == (255, 240, 200, 255), "explicit preview frame ignored"
        contact = await call(
            "get_contact_sheet", sprite_id=sid, expected_revision=revision, columns=4, scale=4
        )
        contact_path = root / ".runtime/phase3-contact.png"
        contact_path.write_bytes(
            base64.b64decode(next(c.data for c in contact.content if c.type == "image"))
        )
        diff = await call(
            "compare_frames", sprite_id=sid, expected_revision=revision, frame_a=1, frame_b=3
        )
        assert json.loads(diff.content[0].text)["changed_pixels"] > 0
        suffix = str(time.time_ns())
        outputs = {}
        for format in ("unity", "gif", "png", "sprite_sheet"):
            output = (
                await call(
                    "export_animation",
                    sprite_id=sid,
                    expected_revision=revision,
                    path=f"phase3-{suffix}-{format}",
                    format=format,
                    tag="bounce",
                    columns=4,
                )
            ).structured_content
            outputs[format] = output["path"]
            manifest = output["manifest"]
            assert len(manifest["frames"]) == 8 and manifest["tags"][0]["name"] == "bounce"
            assert [f["duration_ms"] for f in manifest["frames"]] == list(range(80, 160, 10))
        with Image.open(Path(outputs["gif"]) / "animation.gif") as gif:
            assert gif.n_frames == 8 and gif.info["loop"] == 0
            for i in range(8):
                gif.seek(i)
                assert gif.info["duration"] == 80 + i * 10
                assert gif.convert("RGBA").getpixel((0, 0))[3] == 0
        with Image.open(Path(outputs["unity"]) / "sheet.png") as sheet:
            assert sheet.size == (64, 32)
            crops = [
                sheet.crop((i % 4 * 16, i // 4 * 16, i % 4 * 16 + 16, i // 4 * 16 + 16)).tobytes()
                for i in range(8)
            ]
            assert len(set(crops)) == 8
        rejected = await client.call_tool(
            "export_animation",
            {
                "sprite_id": sid,
                "expected_revision": revision,
                "path": f"phase3-{suffix}-unity",
                "format": "unity",
            },
        )
        assert rejected.is_error
        rejected = await client.call_tool(
            "edit_animation",
            {
                "sprite_id": sid,
                "expected_revision": revision,
                "operations": [
                    {"kind": "set_duration", "frame": 1, "duration_ms": 333},
                    {"kind": "delete_frame", "frame": 99},
                ],
            },
        )
        assert rejected.is_error
        final = (await call("get_animation", sprite_id=sid)).structured_content
        assert final["frames"][0]["duration_ms"] == 80 and final["active_frame"] == 8
        saved = (
            await call(
                "save_sprite",
                sprite_id=sid,
                expected_revision=final["revision"],
                path=f"phase3-{suffix}.aseprite",
            )
        ).structured_content
        result = {
            "status": "passed",
            "calls": calls,
            "frames": 8,
            "contact": str(contact_path),
            "exports": outputs,
            "save": saved,
        }
        (root / ".runtime/phase3-result.json").write_text(
            json.dumps(result, indent=2), encoding="utf-8"
        )
        print(json.dumps(result, indent=2))


asyncio.run(main())
