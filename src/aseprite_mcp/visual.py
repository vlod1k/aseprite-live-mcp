"""Revision-aware preview cache with bounded private on-disk retention."""

import re
import uuid
from collections import OrderedDict

from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from .animation import png
from .bridge import BridgeError
from .feedback import decorate


class PreviewRegion(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    width: int = Field(ge=1, le=2048)
    height: int = Field(ge=1, le=2048)


class VisualService:
    def __init__(self, bridge, storage, max_count=32, max_bytes=64 * 1024 * 1024):
        self.bridge, self.storage = bridge, storage
        self.max_count, self.max_bytes = max_count, max_bytes
        self.directory = storage.resolve(".visual-cache")
        self.directory.mkdir(parents=True, exist_ok=True)
        self.cache = OrderedDict()
        self.prune()

    def prune(self):
        files = sorted(
            (
                p
                for p in self.directory.iterdir()
                if re.fullmatch(r"v-[0-9a-f]{32}\.png", p.name)
                and p.is_file()
                and not p.is_symlink()
            ),
            key=lambda p: p.stat().st_mtime_ns,
        )
        total = sum(p.stat().st_size for p in files)
        while files and (len(files) > self.max_count or total > self.max_bytes):
            path = files.pop(0)
            total -= path.stat().st_size
            path.unlink()
        while len(self.cache) > self.max_count:
            self.cache.popitem(last=False)

    async def state(self, sprite_id, expected_revision=None):
        state = await self.bridge.call("visual_state", {}, sprite_id, expected_revision)
        if expected_revision is not None and state["document"]["revision"] != expected_revision:
            raise ValueError("STATE_CONFLICT")
        return state

    async def raw(
        self,
        sprite_id,
        frame=1,
        layer_id=None,
        crop=None,
        expected_revision=None,
        state=None,
        pixel_limit=4194304,
    ):
        state = state or await self.state(sprite_id, expected_revision)
        doc = state["document"]
        region = (
            crop.model_dump()
            if crop
            else {"x": 0, "y": 0, "width": doc["width"], "height": doc["height"]}
        )
        if (
            not 1 <= frame <= doc["frames"]
            or region["x"] + region["width"] > doc["width"]
            or region["y"] + region["height"] > doc["height"]
            or region["width"] * region["height"] > pixel_limit
        ):
            raise ValueError("Invalid frame/crop or pixel budget exceeded")
        path = self.storage.resolve(f".staging/visual-{uuid.uuid4().hex}.png")
        path.parent.mkdir(parents=True, exist_ok=True)
        completed = False
        try:
            try:
                result = await self.bridge.call(
                    "visual_preview",
                    {"path": path.as_posix(), "frame": frame, "layer_id": layer_id, "crop": region},
                    sprite_id,
                    doc["revision"],
                )
                completed = True
            except BridgeError as error:
                completed = not str(error).startswith("OUTCOME_UNKNOWN")
                raise
            with Image.open(path) as source:
                if source.size != (region["width"], region["height"]):
                    raise ValueError("Invalid snapshot dimensions")
                image = source.convert("RGBA")
            return image, dict(result, crop=region), state
        finally:
            if completed:
                path.unlink(missing_ok=True)

    async def preview(
        self,
        sprite_id,
        frame=1,
        scale=4,
        layer_id=None,
        crop=None,
        background="alpha",
        expected_revision=None,
    ):
        state = await self.state(sprite_id, expected_revision)
        doc = state["document"]
        w, h = (crop.width, crop.height) if crop else (doc["width"], doc["height"])
        if not 1 <= scale <= 16 or max(w, h) * scale > 2048:
            raise ValueError("Preview size exceeds limit")
        key = (sprite_id, doc["revision"], frame, layer_id, str(crop), background, scale)
        if key in self.cache:
            meta = self.cache.pop(key)
            path = self.storage.resolve(meta["relative_path"])
            if path.is_file():
                path.touch()
                self.cache[key] = meta
                return path.read_bytes(), dict(meta, cache_hit=True)
        image, meta, _ = await self.raw(sprite_id, frame, layer_id, crop, state=state)
        data = png(decorate(image, background, scale))
        if len(data) > min(self.max_bytes, 16 * 1024 * 1024):
            raise ValueError("Preview byte budget exceeded")
        relative = f".visual-cache/v-{uuid.uuid4().hex}.png"
        path = self.storage.publish(data, relative)
        meta = dict(
            meta, path=str(path), relative_path=relative, background=background, scale=scale
        )
        self.cache[key] = meta
        self.prune()
        return data, dict(meta, cache_hit=False)

    def artifact(self, image, metadata):
        data = png(image)
        if len(data) > min(self.max_bytes, 16 * 1024 * 1024):
            raise ValueError("Preview byte budget exceeded")
        relative = f".visual-cache/v-{uuid.uuid4().hex}.png"
        path = self.storage.publish(data, relative)
        self.prune()
        return data, dict(metadata, path=str(path))
