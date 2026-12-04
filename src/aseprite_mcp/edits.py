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
    ]
    layer: int = Field(default=1, ge=1)
    name: str | None = Field(default=None, max_length=128)
    opacity: int | None = Field(default=None, ge=0, le=255)
    visible: bool | None = None
    stack_index: int | None = Field(default=None, ge=1)
    parent: int | None = Field(default=None, ge=1)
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


def validate_edits(operations):
    if not 1 <= len(operations) <= 128:
        raise ValueError("Expected 1..128 edits")
    result = []
    for raw in operations:
        op = Edit.model_validate(raw)
        op.color = color(op.color)
        op.source_color = color(op.source_color)
        if op.kind == "set_palette":
            if not op.colors:
                raise ValueError("Palette cannot be empty")
            op.colors = [color(c) for c in op.colors]
        result.append(op.model_dump(exclude_none=True))
    return result
