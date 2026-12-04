"""Strict allowlisted document edits; no Lua or app.command strings."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .graphics import color


class Edit(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal[
        "create_layer",
        "create_group",
        "update_layer",
        "delete_layer",
        "set_palette",
        "select",
        "deselect",
        "transform",
        "flood_fill",
        "replace_color",
        "copy",
        "paste",
        "move",
        "scale",
        "duplicate_layer",
        "merge_down",
        "select_mask",
        "move_selection",
        "remap_colors",
        "reduce_colors",
        "outline",
        "shade",
        "mirror",
    ]
    layer: int = Field(default=1, ge=1)
    layer_id: str | None = Field(default=None, min_length=1, max_length=64)
    name: str | None = Field(default=None, max_length=128)
    opacity: int | None = Field(default=None, ge=0, le=255)
    visible: bool | None = None
    stack_index: int | None = Field(default=None, ge=1)
    parent: int | None = Field(default=None, ge=1)
    parent_id: str | None = Field(default=None, min_length=1, max_length=64)
    blend: Literal["NORMAL", "MULTIPLY", "SCREEN", "OVERLAY", "DARKEN", "LIGHTEN"] | None = None
    colors: list[str] = Field(default_factory=list, max_length=256)
    x: int = Field(default=0, ge=0)
    y: int = Field(default=0, ge=0)
    width: int = Field(default=1, ge=1, le=2048)
    height: int = Field(default=1, ge=1, le=2048)
    frame: int = Field(default=1, ge=1, le=256)
    mode: Literal["flip_horizontal", "flip_vertical", "rotate_cw", "rotate_ccw"] = "flip_horizontal"
    color: str = "#00000000"
    source_color: str = "#00000000"
    respect_selection: bool = False
    rows: list[str] = Field(default_factory=list, max_length=2048)
    mapping: dict[str, str] = Field(default_factory=dict, max_length=256)
    target_width: int | None = Field(default=None, ge=1, le=2048)
    target_height: int | None = Field(default=None, ge=1, le=2048)
    dx: int | None = Field(default=None, ge=0, le=2047)
    dy: int | None = Field(default=None, ge=0, le=2047)
    axis: Literal["horizontal", "vertical"] = "horizontal"
    direction: Literal["left", "right", "up", "down"] = "left"


def validate_edits(operations):
    if not 1 <= len(operations) <= 128:
        raise ValueError("Expected 1..128 edits")
    result = []
    for raw in operations:
        op = Edit.model_validate(raw)
        op.color = color(op.color)
        op.source_color = color(op.source_color)
        if op.respect_selection and op.kind in ("remap_colors", "reduce_colors"):
            raise ValueError("Global palette operations do not accept respect_selection")
        if op.kind == "scale" and (op.target_width is None or op.target_height is None):
            raise ValueError("Scale requires target_width and target_height")
        if op.kind == "move_selection" and (op.dx is None or op.dy is None):
            raise ValueError("move_selection requires dx/dy origin")
        if op.kind == "select_mask":
            if not op.rows or not op.rows[0] or len(op.rows) * len(op.rows[0]) > 262144:
                raise ValueError("Mask empty or exceeds pixel budget")
            if any(len(row) != len(op.rows[0]) or set(row) - {"x", "."} for row in op.rows):
                raise ValueError("Mask must be rectangular x/dot rows")
        if op.kind == "remap_colors":
            if not op.mapping:
                raise ValueError("Mapping cannot be empty")
            op.mapping = {color(k): color(v) for k, v in op.mapping.items()}
        if op.kind in ("shade", "reduce_colors"):
            if not 2 <= len(op.colors) <= 256:
                raise ValueError("Palette needs 2..256 colors")
            op.colors = [color(c) for c in op.colors]
        if op.kind == "set_palette":
            if not op.colors:
                raise ValueError("Palette cannot be empty")
            op.colors = [color(c) for c in op.colors]
        result.append(op.model_dump(exclude_none=True))
    return result
