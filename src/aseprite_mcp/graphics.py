"""Compile bounded drawing descriptions into explicit RGBA pixel patches."""

import re
from typing import Literal

from PIL import Image, ImageDraw
from pydantic import BaseModel, ConfigDict, Field

MAX_PIXELS = 262144


def compile_texture(width: int, height: int, palette: list[str], style: str) -> list[list]:
    if not 1 <= width <= 2048 or not 1 <= height <= 2048 or width * height > MAX_PIXELS:
        raise ValueError("Texture exceeds pixel budget")
    if not 2 <= len(palette) <= 32:
        raise ValueError("Texture needs 2..32 palette colors")
    colors = [color(c) for c in palette]
    if style not in ("checker", "dither", "gradient", "brick"):
        raise ValueError("Unknown texture style")
    bayer = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))
    result = []
    for y in range(height):
        for x in range(width):
            if style == "checker":
                index = (x + y) % len(colors)
            elif style == "brick":
                index = 0 if y % 4 == 0 or (x + (4 if (y // 4) % 2 else 0)) % 8 == 0 else 1
            else:
                level = x / max(1, width - 1) * (len(colors) - 1)
                index = int(level)
                if style == "dither" and level - index > (bayer[y % 4][x % 4] + 0.5) / 16:
                    index = min(index + 1, len(colors) - 1)
            result.append([x, y, colors[index]])
    return result


class Operation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["pixel", "line", "rectangle", "ellipse", "erase", "polygon", "path", "runs"]
    x: int = Field(ge=0, le=2047)
    y: int = Field(ge=0, le=2047)
    x2: int | None = Field(default=None, ge=0, le=2047)
    y2: int | None = Field(default=None, ge=0, le=2047)
    width: int = Field(default=1, ge=1, le=2048)
    height: int = Field(default=1, ge=1, le=2048)
    color: str = "#00000000"
    filled: bool = True
    points: list[list[int]] = Field(default_factory=list, max_length=1024)
    runs: list[list[int]] = Field(default_factory=list, max_length=4096)


def color(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{8}", value):
        raise ValueError("Color must be #RRGGBBAA")
    return value.lower()


def validate_grid(rows: list[str], legend: dict[str, str]) -> dict[str, str]:
    if not rows or not rows[0] or len(rows) * len(rows[0]) > MAX_PIXELS:
        raise ValueError("Grid empty or too large")
    if any(len(row) != len(rows[0]) for row in rows):
        raise ValueError("Grid rows must have equal width")
    if any(len(k) != 1 or k == "." for k in legend):
        raise ValueError("Legend keys must be single characters other than dot")
    palette = {k: color(v) for k, v in legend.items()}
    for row in rows:
        unknown = set(row) - palette.keys() - {"."}
        if unknown:
            raise ValueError(f"Unknown grid symbol: {next(iter(unknown))}")
    return palette


def compact_runs(operations: list[dict], width: int, height: int) -> list[dict]:
    if not 1 <= width <= 2048 or not 1 <= height <= 2048:
        raise ValueError("Canvas limit 2048")
    if not 1 <= len(operations) <= 512:
        raise ValueError("Batch must contain 1..512 operations")
    result, count = [], 0
    for raw in operations:
        op = Operation.model_validate(raw)
        if op.kind != "runs":
            raise ValueError("Expected runs")
        op.color = color(op.color)
        for run in op.runs:
            if len(run) != 3:
                raise ValueError("Run must be [x,y,length]")
            x, y, n = run
            count += n
            if n < 1 or x < 0 or y < 0 or x + n > width or y >= height or count > MAX_PIXELS:
                raise ValueError("Run out of bounds or budget")
        result.append(op.model_dump())
    return result


def compile_grid(rows: list[str], legend: dict[str, str], replace: bool) -> list[list]:
    palette = validate_grid(rows, legend)
    result = []
    for y, row in enumerate(rows):
        for x, symbol in enumerate(row):
            if symbol == ".":
                if replace:
                    result.append([x, y, "#00000000"])
            elif symbol not in palette:
                raise ValueError(f"Unknown grid symbol: {symbol}")
            else:
                result.append([x, y, palette[symbol]])
    return result


def compile_operations(operations: list[dict], width: int, height: int) -> list[list]:
    if not 1 <= width <= 2048 or not 1 <= height <= 2048:
        raise ValueError("Canvas limit 2048")
    if not 1 <= len(operations) <= 512:
        raise ValueError("Batch must contain 1..512 operations")
    result = []
    for raw in operations:
        op = Operation.model_validate(raw)
        c = color(op.color) if op.kind != "erase" else "#00000000"
        if op.kind == "runs":
            for run in op.runs:
                if len(run) != 3:
                    raise ValueError("Run must be [x,y,length]")
                x, y, n = run
                if (
                    n < 1
                    or x < 0
                    or y < 0
                    or x + n > width
                    or y >= height
                    or len(result) + n > MAX_PIXELS
                ):
                    raise ValueError("Run out of bounds or budget")
                result.extend([x + i, y, c] for i in range(n))
            continue
        if op.kind in ("polygon", "path"):
            if len(op.points) < (3 if op.kind == "polygon" else 2):
                raise ValueError("Insufficient points")
            if any(
                len(p) != 2 or not 0 <= p[0] < width or not 0 <= p[1] < height for p in op.points
            ):
                raise ValueError("Point out of canvas")
            left = min(p[0] for p in op.points)
            top = min(p[1] for p in op.points)
            right = max(p[0] for p in op.points)
            bottom = max(p[1] for p in op.points)
            if (right - left + 1) * (bottom - top + 1) + len(result) > MAX_PIXELS:
                raise ValueError("Expanded pixel budget exceeded")
            mask = Image.new("1", (right - left + 1, bottom - top + 1))
            draw = ImageDraw.Draw(mask)
            points = [(x - left, y - top) for x, y in op.points]
            if op.kind == "polygon":
                draw.polygon(points, fill=1 if op.filled else None, outline=1)
            else:
                draw.line(points, fill=1)
            result.extend(
                [x + left, y + top, c]
                for y in range(mask.height)
                for x in range(mask.width)
                if mask.getpixel((x, y))
            )
            continue
        x2 = op.x if op.kind == "pixel" else op.x + op.width - 1
        y2 = op.y if op.kind == "pixel" else op.y + op.height - 1
        if op.kind == "line":
            if op.x2 is None or op.y2 is None:
                raise ValueError("Line requires x2/y2")
            x2, y2 = op.x2, op.y2
        if max(op.x, x2) >= width or max(op.y, y2) >= height:
            raise ValueError("Operation outside canvas")
        left, top = min(op.x, x2), min(op.y, y2)
        right, bottom = max(op.x, x2), max(op.y, y2)
        if (right - left + 1) * (bottom - top + 1) + len(result) > MAX_PIXELS:
            raise ValueError("Expanded pixel budget exceeded")
        mask = Image.new("1", (right - left + 1, bottom - top + 1))
        draw = ImageDraw.Draw(mask)
        bounds = (0, 0, right - left, bottom - top)
        if op.kind == "line":
            draw.line((op.x - left, op.y - top, x2 - left, y2 - top), fill=1)
        elif op.kind == "ellipse":
            draw.ellipse(bounds, fill=1 if op.filled else None, outline=1)
        else:
            draw.rectangle(bounds, fill=1 if op.filled or op.kind == "erase" else None, outline=1)
        result.extend(
            [x + left, y + top, c]
            for y in range(mask.height)
            for x in range(mask.width)
            if mask.getpixel((x, y))
        )
    return result
