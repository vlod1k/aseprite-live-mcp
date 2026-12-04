"""Complete tagged source and game bundles; derived raster examples remain native MCP output."""

import argparse
import asyncio
import hashlib
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

from mcp import Client, StdioServerParameters
from phase5_art import TRIALS, build
from phase5_trials import TraceClient, save_image, validate_run
from PIL import Image

DURATIONS = {
    "walk": [110, 85, 90, 95, 110, 85, 90, 95],
    "attack": [100, 160, 80, 60, 90, 180],
    "fire": [80, 70, 80, 90, 80, 70, 80, 90],
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


async def main(run):
    validate_run(run)
    root = Path(__file__).resolve().parents[1]
    directory = root / ".runtime/phase5" / run
    assets = root / ".runtime/assets"
    prefix = f"phase5/{run}"
    if (directory / "final.json").exists():
        raise RuntimeError("Final already exists; no replay")
    if (assets / prefix / "knight/final.aseprite").exists():
        raise RuntimeError("Partial final exists; inspect trace/state before recovery")
    env = dict(os.environ, PYTHONPATH=str(root / "src"), ASEPRITE_MCP_ROOT=str(assets))
    async with Client(
        StdioServerParameters(command=sys.executable, args=["-m", "aseprite_mcp.server"], env=env),
        read_timeout_seconds=45,
    ) as client:
        t = TraceClient(client, directory / "trace.jsonl", "final")
        for _ in range(30):
            if (await t.call("ping")).structured_content["connected"]:
                break
            await asyncio.sleep(1)
        else:
            raise RuntimeError("No editor connected")
        state = (await t.call("get_editor_state")).structured_content
        docs = {
            name: next(
                s for s in state["sprites"] if s["layers"][0]["name"] == f"phase5-{run}-{name}"
            )
            for name in TRIALS
        }
        k = docs["knight"]
        t.asset = "knight"
        assert k["frames"] == 1
        edits = [{"kind": "create_frame", "frame": i} for i in range(2, 16)]
        edits += [
            {"kind": "set_duration", "frame": i + 2, "duration_ms": ms}
            for i, ms in enumerate(DURATIONS["walk"])
        ]
        edits += [
            {"kind": "set_duration", "frame": i + 10, "duration_ms": ms}
            for i, ms in enumerate(DURATIONS["attack"])
        ]
        edits += [
            {
                "kind": "set_tag",
                "name": tag,
                "from_frame": first,
                "to_frame": last,
                "direction": "forward",
                "repeats": repeats,
            }
            for tag, first, last, repeats in [
                ("idle", 1, 1, 0),
                ("walk", 2, 9, 0),
                ("attack", 10, 15, 1),
            ]
        ]
        k["revision"] = (
            await t.call(
                "edit_animation",
                sprite_id=k["id"],
                expected_revision=k["revision"],
                operations=edits,
            )
        ).structured_content["revision"]
        for name, start in [("walk", 2), ("attack", 10)]:
            for frame in range(TRIALS[name][2]):
                result = (
                    await t.call(
                        "batch_draw",
                        sprite_id=k["id"],
                        expected_revision=k["revision"],
                        frame=start + frame,
                        operations=build(name, 3, frame),
                    )
                ).structured_content
                k["revision"] = result["document"]["revision"]
        exports = {}
        for name, doc in docs.items():
            t.asset = name
            sid, rev = doc["id"], doc["revision"]
            await t.call(
                "save_sprite",
                sprite_id=sid,
                expected_revision=rev,
                path=f"{prefix}/{name}/final.aseprite",
            )
            animated = name in ("knight", "walk", "attack", "fire")
            pivot_y = (
                6 / 64
                if name in ("knight", "walk", "attack")
                else (1 / 32 if name == "fire" else 0.5)
            )
            bundle = (
                await t.call(
                    "export_animation",
                    sprite_id=sid,
                    expected_revision=rev,
                    path=f"{prefix}/{name}/bundle",
                    format="unity" if animated else "png",
                    columns=5 if name == "knight" else 4,
                    pivot_x=0.5,
                    pivot_y=pivot_y,
                )
            ).structured_content
            exports[name] = {
                "bundle": bundle["path"],
                "source": str(assets / prefix / name / "final.aseprite"),
            }
            if animated:
                manifest = bundle["manifest"]
                assert all(
                    f["rect"]["w"] == TRIALS[name][0] and f["rect"]["h"] == TRIALS[name][1]
                    for f in manifest["frames"]
                )
                assert all(
                    f["rect"]["y"] + f["unity_rect"]["y"] + f["rect"]["h"]
                    == manifest["texture_height"]
                    for f in manifest["frames"]
                )
                gif = (
                    await t.call(
                        "export_animation",
                        sprite_id=sid,
                        expected_revision=rev,
                        path=f"{prefix}/{name}/gif",
                        format="gif",
                        tag="walk" if name == "knight" else None,
                    )
                ).structured_content
                exports[name]["gif"] = str(Path(gif["path"]) / "animation.gif")
            preview = await t.call(
                "get_canvas_preview",
                sprite_id=sid,
                expected_revision=rev,
                frame=1,
                scale=1,
                background="alpha",
            )
            save_image(preview, directory / name / "final-1x.png")
        contact = await t.call(
            "get_contact_sheet",
            sprite_id=k["id"],
            expected_revision=k["revision"],
            columns=5,
            scale=3,
        )
        save_image(contact, directory / "knight/final-contact.png")
        # Native private clipboard builds tile maps from the authored tile sheet.
        dungeon = docs["dungeon"]
        maps = {}
        layouts = {
            "seam-repeat": [[0] * 3 for _ in range(3)],
            "seam-variants": [[(x + 2 * y) % 4 for x in range(3)] for y in range(3)],
        }
        room = []
        for y in range(6):
            row = []
            for x in range(8):
                tile = (x * 3 + y * 5) % 4
                if y == 0:
                    tile = 8 if x == 0 else (9 if x == 7 else 4)
                elif y == 5:
                    tile = 10 if x == 0 else (11 if x == 7 else (15 if x == 4 else 5))
                elif x == 0:
                    tile = 6
                elif x == 7:
                    tile = 7
                elif (x, y) in ((2, 2), (5, 2)):
                    tile = 12
                row.append(tile)
            room.append(row)
        layouts["room"] = room
        for label, layout in layouts.items():
            t.asset = "dungeon"
            height, width = len(layout) * 16, len(layout[0]) * 16
            dest = (await t.call("create_sprite", width=width, height=height)).structured_content
            dest = (
                await t.call(
                    "edit_sprite",
                    sprite_id=dest["id"],
                    expected_revision=dest["revision"],
                    operations=[{"kind": "update_layer", "name": f"phase5-{run}-{label}"}],
                )
            ).structured_content
            placements = defaultdict(list)
            for y, row in enumerate(layout):
                for x, tile in enumerate(row):
                    placements[tile].append({"kind": "paste", "x": x * 16, "y": y * 16})
            for tile, pastes in placements.items():
                source = (
                    await t.call(
                        "edit_sprite",
                        sprite_id=dungeon["id"],
                        expected_revision=dungeon["revision"],
                        operations=[
                            {
                                "kind": "copy",
                                "x": tile % 4 * 16,
                                "y": tile // 4 * 16,
                                "width": 16,
                                "height": 16,
                            }
                        ],
                    )
                ).structured_content
                dungeon["revision"] = source["revision"]
                dest = (
                    await t.call(
                        "edit_sprite",
                        sprite_id=dest["id"],
                        expected_revision=dest["revision"],
                        operations=pastes,
                    )
                ).structured_content
            preview = await t.call(
                "get_canvas_preview",
                sprite_id=dest["id"],
                expected_revision=dest["revision"],
                scale=3,
                background="alpha",
            )
            save_image(preview, directory / "dungeon" / f"{label}.png")
            await t.call(
                "save_sprite",
                sprite_id=dest["id"],
                expected_revision=dest["revision"],
                path=f"{prefix}/dungeon/{label}.aseprite",
            )
            maps[label] = layout
        (directory / "dungeon/layouts.json").write_text(
            json.dumps(
                {
                    "tile_size": 16,
                    "coordinate_origin": "top_left",
                    "tile_names": [
                        "floor_a",
                        "floor_b",
                        "floor_c",
                        "floor_d",
                        "north",
                        "south",
                        "west",
                        "east",
                        "northwest",
                        "northeast",
                        "southwest",
                        "southeast",
                        "pillar",
                        "crack",
                        "rubble",
                        "door",
                    ],
                    "maps": maps,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
    technical = {}
    for name in TRIALS:
        path = Path(exports[name]["bundle"])
        manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
        if name in ("knight", "walk", "attack", "fire"):
            with Image.open(path / "sheet.png") as sheet:
                frames = [
                    sheet.crop(
                        (
                            f["rect"]["x"],
                            f["rect"]["y"],
                            f["rect"]["x"] + f["rect"]["w"],
                            f["rect"]["y"] + f["rect"]["h"],
                        )
                    ).convert("RGBA")
                    for f in manifest["frames"]
                ]
            if name == "knight":
                assert {t["name"] for t in manifest["tags"]} == {"idle", "walk", "attack"} and len(
                    frames
                ) == 15
            else:
                assert len({im.tobytes() for im in frames}) == TRIALS[name][2]
            hashes = [hashlib.sha256(im.tobytes()).hexdigest() for im in frames]
            deltas = [
                sum(
                    a != b
                    for a, b in zip(
                        frames[i].get_flattened_data(),
                        frames[(i + 1) % len(frames)].get_flattened_data(),
                        strict=True,
                    )
                )
                for i in range(len(frames))
            ]
            if name in ("walk", "attack"):
                assert all(im.getbbox()[3] == 58 for im in frames)
            with Image.open(exports[name]["gif"]) as gif:
                count = gif.n_frames
                timings = []
                for i in range(count):
                    gif.seek(i)
                    timings.append(gif.info["duration"])
            technical[name] = {
                "frames": len(frames),
                "distinct_rgba": len(set(hashes)),
                "frame_sha256": hashes,
                "durations_ms": [f["duration_ms"] for f in manifest["frames"]],
                "gif_frames": count,
                "gif_durations_ms": timings,
                "adjacent_changed_pixels_including_join": deltas,
                "tags": manifest["tags"],
                "pivot": manifest["frames"][0]["pivot"],
            }
        else:
            with Image.open(path / "frame-001.png") as image:
                colors = image.convert("RGBA").getcolors(image.width * image.height)
                technical[name] = {
                    "size": list(image.size),
                    "unique_rgba": len(colors),
                    "sha256": sha(path / "frame-001.png"),
                }
                if name == "items":
                    silhouettes = [
                        bytes(
                            1 if p else 0
                            for p in image.crop(
                                (i % 5 * 20, i // 5 * 20, i % 5 * 20 + 20, i // 5 * 20 + 20)
                            )
                            .getchannel("A")
                            .get_flattened_data()
                        )
                        for i in range(10)
                    ]
                    assert len(set(silhouettes)) == 10
                    technical[name]["distinct_item_silhouettes"] = 10
                if name == "dungeon":
                    tiles = [
                        image.crop((i * 16, 0, i * 16 + 16, 16)).convert("RGBA") for i in range(4)
                    ]
                    edges = [
                        tuple(
                            list(tile.crop((0, 0, 16, 1)).get_flattened_data())
                            + list(tile.crop((0, 15, 16, 16)).get_flattened_data())
                            + list(tile.crop((0, 0, 1, 16)).get_flattened_data())
                            + list(tile.crop((15, 0, 16, 16)).get_flattened_data())
                        )
                        for tile in tiles
                    ]
                    assert len(set(edges)) == 1
                    technical[name]["floor_variant_borders_match"] = True
        technical[name]["passes"] = [
            {
                "stage": i,
                "preview_sha256": sha(directory / name / f"pass-{i}.png"),
                "source_sha256": sha(assets / prefix / name / f"pass-{i}.aseprite"),
            }
            for i in range(4)
        ]
        assert len({p["preview_sha256"] for p in technical[name]["passes"]}) == 4
    # Sanitize unrelated editor documents in discovery results before retaining the trace.
    records = [
        json.loads(line)
        for line in (directory / "trace.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    for r in records:
        if r["tool"] == "get_editor_state":
            r["structured_content"]["sprites"] = [
                s
                for s in r["structured_content"]["sprites"]
                if s["layers"][0]["name"].startswith(f"phase5-{run}-")
            ]
            r["texts"] = [
                "Discovery output filtered to this trial run; byte measurement is original SDK serialization."
            ]
    (directory / "trace.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8"
    )
    measurements = {
        name: {
            "calls": len(rows := [r for r in records if r["asset"] == name]),
            "elapsed_call_ms": sum(r["elapsed_ms"] for r in rows),
            "input_json_bytes": sum(r["input_json_bytes"] for r in rows),
            "output_json_bytes": sum(r["output_json_bytes"] for r in rows),
            "largest_input_json_bytes": max(r["input_json_bytes"] for r in rows),
            "largest_output_json_bytes": max(r["output_json_bytes"] for r in rows),
        }
        for name in TRIALS
    }
    result = {
        "run": run,
        "status": "passed",
        "calls": len(records),
        "model_tokens": "unavailable",
        "byte_definition": "SDK-serialized name+arguments and CallToolResult JSON, excluding JSON-RPC envelope/framing; image base64 counted in output bytes but omitted from trace; not model tokens",
        "elapsed_definition": "sum of measured call latency, excludes art decisions and idle review time",
        "measurements": measurements,
        "technical": technical,
        "exports": exports,
        "unity_import_playback": "not run",
    }
    (directory / "final.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(
        json.dumps({"status": "passed", "calls": len(records), "per_asset": measurements}, indent=2)
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True)
    args = parser.parse_args()
    asyncio.run(main(args.run))
