"""Bounded artifact construction from a revision-pinned live editor snapshot."""

import json
import math
from io import BytesIO
from typing import Literal

from PIL import Image, ImageDraw
from pydantic import BaseModel, ConfigDict, Field, model_validator


class AnimationEdit(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal[
        "create_frame", "duplicate_frame", "delete_frame", "set_duration", "set_tag", "delete_tag"
    ]
    frame: int = Field(default=1, ge=1, le=256)
    duration_ms: int | None = Field(default=None, ge=1, le=65535)
    name: str | None = Field(default=None, min_length=1, max_length=128)
    from_frame: int | None = Field(default=None, ge=1, le=256)
    to_frame: int | None = Field(default=None, ge=1, le=256)
    direction: Literal["forward", "reverse", "ping_pong", "ping_pong_reverse"] = "forward"
    repeats: int = Field(default=0, ge=0, le=65535)

    @model_validator(mode="after")
    def required(self):
        if self.kind == "set_duration" and self.duration_ms is None:
            raise ValueError("set_duration requires duration_ms")
        if self.kind in ("set_tag", "delete_tag") and self.name is None:
            raise ValueError("tag operations require name")
        if self.kind == "set_tag" and (
            self.from_frame is None or self.to_frame is None or self.from_frame > self.to_frame
        ):
            raise ValueError("set_tag requires an ordered from_frame/to_frame range")
        return self


def playback(indices, direction):
    sequence = list(indices)
    if direction in ("reverse", "ping_pong_reverse"):
        sequence.reverse()
    if direction in ("ping_pong", "ping_pong_reverse"):
        sequence += sequence[-2:0:-1]
    if direction not in ("forward", "reverse", "ping_pong", "ping_pong_reverse"):
        raise ValueError("Invalid playback direction")
    return sequence


def png(image):
    stream = BytesIO()
    image.save(stream, format="PNG")
    return stream.getvalue()


def build_artifacts(
    images, metadata, format, columns=8, pivot_x=0.5, pivot_y=0.5, direction="forward", gif_loops=0
):
    if not images or not 1 <= columns <= 256 or not 0 <= pivot_x <= 1 or not 0 <= pivot_y <= 1:
        raise ValueError("Invalid columns, pivot or empty animation")
    width, height = images[0].size
    if any(im.size != (width, height) for im in images) or width * height * len(images) > 16777216:
        raise ValueError("Animation pixel budget exceeded or inconsistent frame dimensions")
    records = metadata["frames"]
    if len(records) != len(images):
        raise ValueError("Frame metadata mismatch")
    indices = [f["frame"] for f in records]
    sequence = playback(indices, direction)
    manifest = {
        "schema": "aseprite-live.animation.v1",
        "width": width,
        "height": height,
        "coordinate_origin": "top_left",
        "frames": [],
        "tags": metadata["tags"],
        "playback": sequence,
        "direction": direction,
        "gif_loops": gif_loops,
        "source_revision": metadata.get("revision"),
        "loop_range": {"from_frame": indices[0], "to_frame": indices[-1]},
    }
    files = {}
    columns = min(columns, len(images))
    sheet_height = math.ceil(len(images) / columns) * height
    if format in ("sprite_sheet", "unity"):
        if columns * width * sheet_height > 16777216:
            raise ValueError("Sheet pixel budget exceeded")
        sheet = Image.new("RGBA", (columns * width, sheet_height))
    for i, (im, record) in enumerate(zip(images, records, strict=True)):
        item = dict(record)
        if format in ("sprite_sheet", "unity"):
            x, y = (i % columns) * width, (i // columns) * height
            sheet.paste(im, (x, y))
            item.update(
                rect={"x": x, "y": y, "w": width, "h": height},
                unity_rect={"x": x, "y": sheet_height - y - height, "w": width, "h": height},
                pivot={"x": pivot_x, "y": pivot_y},
            )
        elif format == "png":
            item["file"] = f"frame-{record['frame']:03d}.png"
            files[item["file"]] = png(im)
        manifest["frames"].append(item)
    if format in ("sprite_sheet", "unity"):
        files["sheet.png"] = png(sheet)
        manifest.update(
            texture="sheet.png",
            texture_width=sheet.width,
            texture_height=sheet.height,
            unity_coordinate_origin="bottom_left",
            pivot_units="normalized_bottom_left",
        )
    elif format == "gif":
        if not 0 <= gif_loops <= 65535:
            raise ValueError("gif_loops must be 0..65535")
        # GIF has binary transparency and 10 ms ticks. Reserve palette index 255.
        encoded = []
        for im in images:
            frame = im.convert("RGB").quantize(colors=255)
            frame.putpalette(frame.getpalette()[:765] + [0, 0, 0])
            mask = im.getchannel("A").point(lambda alpha: 255 if alpha < 128 else 0)
            frame.paste(255, mask=mask)
            frame.info["transparency"] = 255
            encoded.append(frame)
        order = [indices.index(index) for index in sequence]
        durations = [max(10, records[i]["duration_ms"] // 10 * 10) for i in order]
        stream = BytesIO()
        encoded[order[0]].save(
            stream,
            format="GIF",
            save_all=True,
            append_images=[encoded[i] for i in order[1:]],
            duration=durations,
            loop=gif_loops,
            transparency=255,
            disposal=2,
            optimize=False,
        )
        files["animation.gif"] = stream.getvalue()
        manifest.update(
            gif_durations_ms=durations,
            gif_alpha_threshold=128,
            gif_timing="floor to 10ms, minimum 10ms; identical adjacent frames may coalesce",
        )
    elif format != "png":
        raise ValueError("Unknown export format")
    files["manifest.json"] = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")
    return files, manifest


def contact_sheet(images, records, columns=8, scale=2):
    if not 1 <= columns <= 32 or not 1 <= scale <= 8:
        raise ValueError("columns 1..32, scale 1..8 required")
    w, h = images[0].size
    columns = min(columns, len(images))
    cell_w, cell_h = max(w * scale, 100), h * scale + 20
    size = (cell_w * columns, cell_h * math.ceil(len(images) / columns))
    if size[0] * size[1] > 16777216:
        raise ValueError("Contact sheet pixel budget exceeded")
    sheet = Image.new("RGBA", size, "#303030ff")
    draw = ImageDraw.Draw(sheet)
    for i, (im, record) in enumerate(zip(images, records, strict=True)):
        x, y = i % columns * cell_w, i // columns * cell_h
        # Alternating checker squares expose transparent regions.
        for cy in range(0, h * scale, 8):
            for cx in range(0, w * scale, 8):
                draw.rectangle(
                    (
                        x + cx,
                        y + cy,
                        x + min(cx + 7, w * scale - 1),
                        y + min(cy + 7, h * scale - 1),
                    ),
                    fill="#808080" if (cx // 8 + cy // 8) % 2 else "#b0b0b0",
                )
        sheet.alpha_composite(im.resize((w * scale, h * scale), Image.Resampling.NEAREST), (x, y))
        draw.text(
            (x + 2, y + h * scale + 3),
            f"#{record['frame']} {record['duration_ms']}ms",
            fill="white",
        )
    return sheet


def compare(images):
    a, b = images
    changed = alpha_changed = 0
    overlay = Image.new("RGBA", a.size)
    bounds = []
    for y in range(a.height):
        for x in range(a.width):
            p, q = a.getpixel((x, y)), b.getpixel((x, y))
            p = p if p[3] else (0, 0, 0, 0)
            q = q if q[3] else (0, 0, 0, 0)
            if p != q:
                changed += 1
                alpha_changed += p[3] != q[3]
                overlay.putpixel((x, y), (255, 0, 255, 255))
                if not bounds:
                    bounds = [x, y, x + 1, y + 1]
                else:
                    bounds = [
                        min(bounds[0], x),
                        min(bounds[1], y),
                        max(bounds[2], x + 1),
                        max(bounds[3], y + 1),
                    ]
    return overlay, {
        "changed_pixels": changed,
        "alpha_changed_pixels": alpha_changed,
        "bounds": bounds or None,
    }
