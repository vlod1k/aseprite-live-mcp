"""Installed-wheel live release replay. No batch fallback or unknown-outcome retries.

Start a dedicated prepared Aseprite profile separately. Run stages 0..3 with
visual inspection between them, or omit --stage for deterministic CI replay.
"""

import argparse
import asyncio
import hashlib
import json
import os
import uuid
from pathlib import Path

from mcp import Client, StdioServerParameters
from phase5_art import build
from phase5_trials import TraceClient, save_image


async def execute(manifest, output, stages):
    record = json.loads(manifest.read_text(encoding="utf-8"))
    if record["state"] != "installed":
        raise ValueError("Requires an installed manifest")
    output.mkdir(parents=True, exist_ok=True)
    ledger = output / "run.json"
    if ledger.exists():
        run = json.loads(ledger.read_text(encoding="utf-8"))
    else:
        if stages[0] != 0:
            raise ValueError("Start with stage 0")
        run = {"id": uuid.uuid4().hex, "completed": -1}
        ledger.write_text(json.dumps(run), encoding="utf-8")
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env.update(ASEPRITE_MCP_ROOT=record["workspace"], ASEPRITE_MCP_PORT=str(record["port"]))
    params = StdioServerParameters(
        command=record["python"], args=["-m", "aseprite_mcp.server"], env=env
    )
    async with Client(params, read_timeout_seconds=75) as client:
        trace = TraceClient(client, output / "trace.jsonl", stages[0])
        for _ in range(60):
            if (await trace.call("ping")).structured_content["connected"]:
                break
            await asyncio.sleep(1)
        else:
            raise RuntimeError("No authenticated editor. Check native permission prompt")
        marker = "phase7-" + run["id"]
        state = (await trace.call("get_editor_state")).structured_content
        docs = [d for d in state["sprites"] if d["layers"][0]["name"] == marker]
        if docs:
            doc = docs[0]
        elif stages[0] == 0 and run["completed"] == -1:
            doc = (await trace.call("create_sprite", width=64, height=64)).structured_content
            doc = (
                await trace.call(
                    "edit_sprite",
                    sprite_id=doc["id"],
                    expected_revision=doc["revision"],
                    operations=[{"kind": "update_layer", "name": marker}],
                )
            ).structured_content
            animation = (
                await trace.call(
                    "edit_animation",
                    sprite_id=doc["id"],
                    expected_revision=doc["revision"],
                    operations=[{"kind": "create_frame", "frame": i} for i in range(2, 16)],
                )
            ).structured_content
            doc["revision"] = animation["revision"]
        else:
            raise RuntimeError("Source missing; inspect state instead of replaying mutations")
        sid, rev = doc["id"], doc["revision"]
        prefix = "phase7/" + run["id"]
        for stage in stages:
            if stage != run["completed"] + 1:
                raise ValueError("Stage already completed or out of order; no replay")
            trace.stage = stage
            # A persistent marker prevents implicit retry after a partial/unknown run.
            with (output / f"stage-{stage}.started").open("x") as stream:
                stream.write("Inspect trace and editor if this stage did not finish")
            for frame in range(15):
                name, index = (
                    ("knight", 0)
                    if frame == 0
                    else (("walk", frame - 1) if frame <= 8 else ("attack", frame - 9))
                )
                trace.asset = name
                drawn = (
                    await trace.call(
                        "batch_draw",
                        sprite_id=sid,
                        expected_revision=rev,
                        frame=frame + 1,
                        operations=build(name, stage, index),
                    )
                ).structured_content
                rev = drawn["document"]["revision"]
            if stage == 3:
                durations = [100, 110, 85, 90, 95, 110, 85, 90, 95, 100, 160, 80, 60, 90, 180]
                edits = [
                    {"kind": "set_duration", "frame": i + 1, "duration_ms": ms}
                    for i, ms in enumerate(durations)
                ] + [
                    {
                        "kind": "set_tag",
                        "name": name,
                        "from_frame": a,
                        "to_frame": b,
                        "repeats": repeats,
                    }
                    for name, a, b, repeats in [
                        ("idle", 1, 1, 0),
                        ("walk", 2, 9, 0),
                        ("attack", 10, 15, 1),
                    ]
                ]
                rev = (
                    await trace.call(
                        "edit_animation",
                        sprite_id=sid,
                        expected_revision=rev,
                        operations=edits,
                    )
                ).structured_content["revision"]
            trace.asset = "preview"
            for scale in (1, 4):
                save_image(
                    await trace.call(
                        "get_canvas_preview",
                        sprite_id=sid,
                        expected_revision=rev,
                        frame=1,
                        scale=scale,
                        background="checker",
                    ),
                    output / f"pass-{stage}-{scale}x.png",
                )
            save_image(
                await trace.call(
                    "get_contact_sheet",
                    sprite_id=sid,
                    expected_revision=rev,
                    columns=5,
                    scale=2,
                ),
                output / f"pass-{stage}-contact.png",
            )
            await trace.call(
                "save_sprite",
                sprite_id=sid,
                expected_revision=rev,
                path=f"{prefix}/pass-{stage}.aseprite",
            )
            measured = (
                await trace.call(
                    "analyze_sprite",
                    sprite_id=sid,
                    expected_revision=rev,
                    frame=1,
                )
            ).structured_content
            (output / f"pass-{stage}-metrics.json").write_text(
                json.dumps(measured, indent=2), encoding="utf-8"
            )
            if stage == 3:
                await trace.call(
                    "export_animation",
                    sprite_id=sid,
                    expected_revision=rev,
                    path=f"{prefix}/unity",
                    format="unity",
                    columns=5,
                    pivot_x=0.5,
                    pivot_y=6 / 64,
                )
                bundle = Path(record["workspace"]) / prefix / "unity"
                sheet = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
                assert len(sheet["frames"]) == 15
                assert [f["duration_ms"] for f in sheet["frames"]] == durations
                assert {t["name"] for t in sheet["tags"]} == {"idle", "walk", "attack"}
                from PIL import Image

                with Image.open(bundle / "sheet.png") as image:
                    hashes = []
                    for f in sheet["frames"]:
                        r, u = f["rect"], f["unity_rect"]
                        assert (r["w"], r["h"]) == (64, 64)
                        assert r["y"] + u["y"] + 64 == image.height
                        assert f["pivot"] == {"x": 0.5, "y": 6 / 64}
                        hashes.append(
                            hashlib.sha256(
                                image.crop((r["x"], r["y"], r["x"] + 64, r["y"] + 64)).tobytes()
                            ).hexdigest()
                        )
                assert len(set(hashes[1:9])) == 8
                assert len(set(hashes[9:])) == 6
                run["validation"] = {
                    "frames": 15,
                    "walk_distinct": 8,
                    "attack_distinct": 6,
                    "rects_pivots_timing": "passed",
                    "unity_import": "not_run",
                }
            run.update(completed=stage, asset_prefix=prefix)
            ledger.write_text(json.dumps(run, indent=2), encoding="utf-8")
            print(f"stage {stage}: native MCP previews/source saved", flush=True)
    rows = [
        json.loads(s) for s in (output / "trace.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    summary = {
        "calls": len(rows),
        "model_tokens": "unavailable",
        "elapsed_call_ms": sum(r["elapsed_ms"] for r in rows),
        "input_json_bytes": sum(r["input_json_bytes"] for r in rows),
        "output_json_bytes": sum(r["output_json_bytes"] for r in rows),
        "largest_input_json_bytes": max(r["input_json_bytes"] for r in rows),
        "byte_definition": "SDK JSON excluding JSON-RPC framing; not model tokens",
    }
    (output / "measurements.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--stage", type=int, choices=range(4))
    args = parser.parse_args()
    asyncio.run(
        execute(
            args.manifest, args.output, [args.stage] if args.stage is not None else list(range(4))
        )
    )
