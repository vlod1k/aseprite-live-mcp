"""Copy verified native MCP outputs into a reviewable repository example, without repainting."""

import argparse
import json
import re
from pathlib import Path

from phase5_art import TRIALS, P
from phase5_finalize import sha


def package(run):
    if not re.fullmatch("[a-z0-9][a-z0-9_-]{0,63}", run):
        raise ValueError("Invalid run ID")
    root = Path(__file__).resolve().parents[1]
    source = root / ".runtime/phase5" / run
    assets = root / ".runtime/assets/phase5" / run
    target = root / "examples/phase5" / run
    if target.exists():
        raise ValueError("Example already exists; refusing overwrite")
    result = json.loads((source / "final.json").read_text(encoding="utf-8"))
    assert result["status"] == "passed" and result["model_tokens"] == "unavailable"
    iterations = json.loads((root / "docs/phase5-iterations.json").read_text(encoding="utf-8"))

    def copy(src, dst):
        path = target / dst
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(src.read_bytes())
        assert sha(src) == sha(path)

    def portable(value):
        if isinstance(value, dict):
            return {k: portable(v) for k, v in value.items()}
        if isinstance(value, list):
            return [portable(v) for v in value]
        if isinstance(value, str):
            for old in (str(root).replace("\\", "\\\\"), str(root), root.as_posix()):
                value = value.replace(old, "<workspace>")
        return value

    for name in TRIALS:
        assert len(iterations[name]["iterations"]) == 3
        for stage in range(4):
            assert (
                sha(source / name / f"pass-{stage}.png")
                == result["technical"][name]["passes"][stage]["preview_sha256"]
            )
            assert (
                sha(assets / name / f"pass-{stage}.aseprite")
                == result["technical"][name]["passes"][stage]["source_sha256"]
            )
            copy(source / name / f"pass-{stage}.png", f"{name}/pass-{stage}.png")
            copy(assets / name / f"pass-{stage}.aseprite", f"{name}/pass-{stage}.aseprite")
            copy(source / name / f"pass-{stage}-metrics.json", f"{name}/pass-{stage}-metrics.json")
        copy(assets / name / "final.aseprite", f"{name}/source.aseprite")
        copy(source / name / "final-1x.png", f"{name}/native-1x.png")
        for file in (assets / name / "bundle").iterdir():
            copy(file, f"{name}/bundle/{file.name}")
        if (assets / name / "gif/animation.gif").is_file():
            copy(assets / name / "gif/animation.gif", f"{name}/animation.gif")
    copy(source / "knight/final-contact.png", "knight/contact.png")
    for label in ("seam-repeat", "seam-variants", "room"):
        copy(source / "dungeon" / f"{label}.png", f"dungeon/{label}.png")
        copy(assets / "dungeon" / f"{label}.aseprite", f"dungeon/{label}.aseprite")
    copy(source / "dungeon/layouts.json", "dungeon/layouts.json")
    copy(root / "docs/phase5-iterations.json", "iterations.json")
    result["wall_elapsed_trace_write_to_final_json_ms"] = (
        (source / "final.json").stat().st_mtime_ns - (source / "trace.jsonl").stat().st_birthtime_ns
    ) / 1000000
    result["wall_elapsed_definition"] = (
        "first trace write -> final.json write, includes intervening review/authoring and other trials; not per-asset labor"
    )
    (target / "evidence.json").write_text(json.dumps(portable(result), indent=2), encoding="utf-8")
    trace = (source / "trace.jsonl").read_text(encoding="utf-8")
    for old in (str(root).replace("\\", "\\\\"), str(root), root.as_posix()):
        trace = trace.replace(old, "<workspace>")
    # This file contains measurements/hashes and tool arguments, never client configuration.
    token = json.loads((root / ".runtime/assets/.bridge.json").read_text())["token"]
    assert token not in trace
    (target / "trace.jsonl").write_text(trace, encoding="utf-8")
    (target / "palette.json").write_text(
        json.dumps(
            {
                "roles": P,
                "actual_used_swatches": "See per-pass metrics.palette.frequent; native RGB palette defaults are not the used-color count.",
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Packaged native outputs: {target}; {len(list(target.rglob('*')))} entries")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True)
    args = parser.parse_args()
    package(args.run)
