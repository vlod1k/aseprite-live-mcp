import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))


@pytest.mark.parametrize("stage", [0, 1, 2, 3])
def test_trial_drafts_are_valid_bounded_native_tool_arguments(stage):
    from phase5_art import TRIALS, build

    from aseprite_mcp.graphics import compile_operations

    for name, (w, h, frames) in TRIALS.items():
        for frame in range(frames):
            ops = build(name, stage, frame)
            pixels = compile_operations(ops, w, h)
            assert pixels and len(ops) <= 512


async def test_trial_trace_retains_measurements_without_image_base64_or_retry(tmp_path):
    from mcp.types import CallToolResult, ImageContent
    from phase5_trials import TraceClient

    class Client:
        count = 0

        async def call_tool(self, name, arguments):
            self.count += 1
            return CallToolResult(
                content=[ImageContent(type="image", data="YWJj", mime_type="image/png")]
            )

    client = Client()
    tracer = TraceClient(client, tmp_path / "trace.jsonl", stage=0)
    await tracer.call("get_canvas_preview", sprite_id=1)
    import json

    record = json.loads((tmp_path / "trace.jsonl").read_text())
    assert (
        record["input_json_bytes"] > 0
        and record["output_json_bytes"] > 0
        and record["elapsed_ms"] >= 0
    )
    assert "YWJj" not in (tmp_path / "trace.jsonl").read_text()
    assert record["images"][0]["bytes"] == 3 and client.count == 1


def test_trial_run_id_cannot_escape_runtime_directory():
    from phase5_trials import validate_run

    for bad in ("../outside", "x/y", "C:other", "", r"x\y"):
        with pytest.raises(ValueError):
            validate_run(bad)
    assert validate_run("iron-ember") == "iron-ember"


async def test_transport_failure_is_recorded_and_never_replayed(tmp_path):
    import json

    from phase5_trials import TraceClient

    class Client:
        count = 0

        async def call_tool(self, *args):
            self.count += 1
            raise TimeoutError("unknown outcome")

    client = Client()
    tracer = TraceClient(client, tmp_path / "trace.jsonl", stage=1)
    with pytest.raises(TimeoutError):
        await tracer.call("batch_draw", sprite_id=1)
    record = json.loads((tmp_path / "trace.jsonl").read_text())
    assert client.count == 1 and record["is_error"] and record["client_exception"] == "TimeoutError"
