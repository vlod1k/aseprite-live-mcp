"""Allowlisted original runtime resources, including installed-wheel access."""

from importlib.resources import files
from pathlib import Path

EXTENSION = (
    "main.lua",
    "operations.lua",
    "document.lua",
    "advanced.lua",
    "palette_ops.lua",
    "animation.lua",
    "visual.lua",
    "transport.lua",
    "compact.lua",
    "package.json",
)
SKILL = (
    "SKILL.md",
    "references/benchmarks.md",
    "references/checklist.md",
    "references/craft.md",
    "references/workflows.md",
)


def bundle_files(kind: str) -> dict[str, bytes]:
    if kind not in ("extension", "skill"):
        raise ValueError("Unknown resource bundle")
    names = EXTENSION if kind == "extension" else SKILL
    relative = "extension" if kind == "extension" else "skills/aseprite-pixel-art"
    packaged = files("aseprite_mcp").joinpath("resources", *relative.split("/"))
    if all(packaged.joinpath(*name.split("/")).is_file() for name in names):
        return {name: packaged.joinpath(*name.split("/")).read_bytes() for name in names}
    checkout = Path(__file__).resolve().parents[2] / relative
    if not all((checkout / name).is_file() for name in names):
        raise FileNotFoundError("Runtime resource bundle missing; reinstall a complete wheel")
    return {name: (checkout / name).read_bytes() for name in names}
