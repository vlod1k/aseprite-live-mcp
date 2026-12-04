"""Resumable live-MCP art trials. Pixel designs are tool arguments, never offline PNGs."""

import argparse
import asyncio
import base64
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

from mcp import Client, StdioServerParameters
from phase5_art import TRIALS, build


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def validate_run(run):
    if not re.fullmatch("[a-z0-9][a-z0-9_-]{0,63}", run):
        raise ValueError("Run ID must be a plain lowercase name")
    return run


class TraceClient:
    def __init__(self, client, path, stage):
        self.client, self.path, self.stage = client, path, stage
        self.asset = "setup"

    async def call(self, name, **arguments):
        started = time.perf_counter()
        try:
            result = await self.client.call_tool(name, arguments)
        except Exception as error:
            # A missing response does not imply rollback. Record once and propagate.
            record = {
                "asset": self.asset,
                "stage": self.stage,
                "tool": name,
                "arguments": arguments,
                "elapsed_ms": (time.perf_counter() - started) * 1000,
                "input_json_bytes": len(json_bytes({"name": name, "arguments": arguments})),
                "output_json_bytes": 0,
                "images": [],
                "texts": [],
                "structured_content": None,
                "is_error": True,
                "client_exception": type(error).__name__,
            }
            with self.path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(record) + "\n")
            raise
        images = []
        for c in result.content:
            if c.type == "image":
                data = base64.b64decode(c.data)
                images.append({"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
        record = {
            "asset": self.asset,
            "stage": self.stage,
            "tool": name,
            "arguments": arguments,
            "elapsed_ms": (time.perf_counter() - started) * 1000,
            "input_json_bytes": len(json_bytes({"name": name, "arguments": arguments})),
            "output_json_bytes": len(result.model_dump_json(by_alias=True).encode()),
            "images": images,
            "is_error": result.is_error,
            "structured_content": result.structured_content,
            "texts": [c.text for c in result.content if c.type == "text"],
        }
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
        if result.is_error:
            raise RuntimeError(f"{name}: {result.content}; not retried")
        return result


def save_image(result, path):
    data = base64.b64decode(next(c.data for c in result.content if c.type == "image"))
    with path.open("xb") as stream:
        stream.write(data)


async def execute(run, stage):
    validate_run(run)
    root = Path(__file__).resolve().parents[1]
    directory = root / ".runtime/phase5" / run
    directory.mkdir(parents=True, exist_ok=True)
    env = dict(
        os.environ, PYTHONPATH=str(root / "src"), ASEPRITE_MCP_ROOT=str(root / ".runtime/assets")
    )
    async with Client(
        StdioServerParameters(command=sys.executable, args=["-m", "aseprite_mcp.server"], env=env),
        read_timeout_seconds=45,
    ) as client:
        trace = TraceClient(client, directory / "trace.jsonl", stage)
        for _ in range(30):
            if (await trace.call("ping")).structured_content["connected"]:
                break
            await asyncio.sleep(1)
        else:
            raise RuntimeError("No editor connected")
        state = (await trace.call("get_editor_state")).structured_content
        for name, (width, height, frames) in TRIALS.items():
            trace.asset = name
            marker = f"phase5-{run}-{name}"
            matches = [s for s in state["sprites"] if s["layers"][0]["name"] == marker]
            if matches:
                doc = matches[0]
            else:
                if stage:
                    raise RuntimeError(f"Missing source {marker}")
                doc = (
                    await trace.call("create_sprite", width=width, height=height)
                ).structured_content
                doc = (
                    await trace.call(
                        "edit_sprite",
                        sprite_id=doc["id"],
                        expected_revision=doc["revision"],
                        operations=[{"kind": "update_layer", "name": marker}],
                    )
                ).structured_content
                if frames > 1:
                    a = (
                        await trace.call(
                            "edit_animation",
                            sprite_id=doc["id"],
                            expected_revision=doc["revision"],
                            operations=[
                                {"kind": "create_frame", "frame": i} for i in range(2, frames + 1)
                            ],
                        )
                    ).structured_content
                    doc["revision"] = a["revision"]
            sid, revision = doc["id"], doc["revision"]
            out = directory / name
            out.mkdir(exist_ok=True)
            if (out / f"pass-{stage}.png").exists():
                raise RuntimeError("Existing pass; refusing to overwrite/replay")
            for frame in range(frames):
                result = (
                    await trace.call(
                        "batch_draw",
                        sprite_id=sid,
                        expected_revision=revision,
                        frame=frame + 1,
                        operations=build(name, stage, frame),
                    )
                ).structured_content
                revision = result["document"]["revision"]
            if stage == 3 and frames > 1:
                durations = {
                    "walk": [110, 85, 90, 95, 110, 85, 90, 95],
                    "attack": [100, 160, 80, 60, 90, 180],
                    "fire": [80, 70, 80, 90, 80, 70, 80, 90],
                }[name]
                edits = [
                    {"kind": "set_duration", "frame": i + 1, "duration_ms": ms}
                    for i, ms in enumerate(durations)
                ]
                edits.append(
                    {
                        "kind": "set_tag",
                        "name": {"walk": "walk", "attack": "attack", "fire": "burn"}[name],
                        "from_frame": 1,
                        "to_frame": frames,
                        "direction": "forward",
                        "repeats": 1 if name == "attack" else 0,
                    }
                )
                revision = (
                    await trace.call(
                        "edit_animation",
                        sprite_id=sid,
                        expected_revision=revision,
                        operations=edits,
                    )
                ).structured_content["revision"]
            preview = (
                await trace.call(
                    "get_contact_sheet",
                    sprite_id=sid,
                    expected_revision=revision,
                    columns=4,
                    scale=3,
                )
                if frames > 1
                else await trace.call(
                    "get_canvas_preview",
                    sprite_id=sid,
                    expected_revision=revision,
                    scale=4 if width <= 64 else 3,
                    background="checker",
                )
            )
            save_image(preview, out / f"pass-{stage}.png")
            await trace.call(
                "save_sprite",
                sprite_id=sid,
                expected_revision=revision,
                path=f"phase5/{run}/{name}/pass-{stage}.aseprite",
            )
            measured = (
                await trace.call(
                    "analyze_sprite", sprite_id=sid, expected_revision=revision, frame=1
                )
            ).structured_content
            (out / f"pass-{stage}-metrics.json").write_text(
                json.dumps(measured, indent=2), encoding="utf-8"
            )
            print(f"{name}: pass{stage} saved", flush=True)
    records = [
        json.loads(line)
        for line in (directory / "trace.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    summary = {
        "run": run,
        "last_stage": stage,
        "calls": len(records),
        "model_tokens": "unavailable",
        "byte_definition": "SDK-serialized name+arguments and CallToolResult JSON, excluding JSON-RPC envelope/framing; not model tokens",
        "per_asset": {
            name: {
                "calls": len(rows := [r for r in records if r["asset"] == name]),
                "elapsed_call_ms": sum(r["elapsed_ms"] for r in rows),
                "input_json_bytes": sum(r["input_json_bytes"] for r in rows),
                "output_json_bytes": sum(r["output_json_bytes"] for r in rows),
                "largest_input_json_bytes": max((r["input_json_bytes"] for r in rows), default=0),
                "largest_output_json_bytes": max((r["output_json_bytes"] for r in rows), default=0),
            }
            for name in TRIALS
        },
    }
    (directory / "measurements.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True)
    parser.add_argument("--stage", type=int, choices=range(4), required=True)
    args = parser.parse_args()
    asyncio.run(execute(args.run, args.stage))
