"""MCP animation adapter; no offline fallback for live snapshots."""

import base64
import json
import shutil
import uuid
from typing import Any, Literal

from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult, ImageContent, TextContent
from PIL import Image

from .animation import AnimationEdit, build_artifacts, compare, contact_sheet, png


def register_animation(mcp, bridge, storage, read_only):
    @mcp.tool(structured_output=True, annotations=read_only)
    async def get_animation(sprite_id: int) -> dict[str, Any]:
        """List 1-based frame indices, milliseconds, linked cels, tags/direction/repeats and revision. Re-read indices after structural edits."""
        return await bridge.call("get_animation", {}, sprite_id)

    @mcp.tool(structured_output=True)
    async def edit_animation(
        sprite_id: int, expected_revision: int, operations: list[AnimationEdit]
    ) -> dict[str, Any]:
        """One Undo transaction, max 128 edits/256 frames. create_frame inserts EMPTY at frame; duplicate_frame copies source immediately after it; delete_frame rejects last frame; set_duration uses milliseconds. set_tag creates/replaces a uniquely named range; delete_tag removes it. Returned indices replace previous indices. Structural edits reject locked layers. Linked cels are reported; pixel drawing into them remains rejected."""
        if not 1 <= len(operations) <= 128:
            raise ToolError("INVALID_ARGUMENT: operations must contain 1..128 edits")
        return await bridge.call(
            "edit_animation",
            {"operations": [o.model_dump(exclude_none=True) for o in operations]},
            sprite_id,
            expected_revision,
        )

    @mcp.tool(structured_output=True)
    async def set_active_frame(
        sprite_id: int, expected_revision: int, frame: int
    ) -> dict[str, Any]:
        """Activate the explicit sprite and its 1-based frame. Does not change animation data."""
        return await bridge.call("set_active_frame", {"frame": frame}, sprite_id, expected_revision)

    async def snapshot(sprite_id, revision, first=1, last=None):
        staging = storage.resolve(f".staging/animation-{uuid.uuid4().hex}")
        staging.mkdir(parents=True)
        # If the bridge reports OUTCOME_UNKNOWN, keep its private directory: the
        # editor might still be writing. Never race it by deleting the directory.
        result = await bridge.call(
            "animation_snapshot",
            {"path": staging.as_posix(), "from_frame": first, "to_frame": last},
            sprite_id,
            revision,
        )
        try:
            files = result["files"]
            if not isinstance(files, list) or not 1 <= len(files) <= 256:
                raise ToolError("INVALID_SNAPSHOT")
            images = []
            for record in files:
                path = staging / f"{record['frame']}.png"
                with Image.open(path) as image:
                    if image.size != (result["width"], result["height"]):
                        raise ToolError("INVALID_SNAPSHOT_SIZE")
                    images.append(image.convert("RGBA"))
            wanted = {f["frame"] for f in files}
            result["frames"] = [f for f in result["frames"] if f["frame"] in wanted]
            result["tags"] = result.get("tags") or []
            return images, result
        finally:
            shutil.rmtree(staging)

    def image_result(image, metadata):
        data = png(image)
        if len(data) > 16 * 1024 * 1024:
            raise ToolError("IMAGE_SIZE_LIMIT")
        path = storage.publish(data, f".previews/{uuid.uuid4().hex}.png")
        return CallToolResult(
            content=[
                TextContent(type="text", text=json.dumps(dict(metadata, path=str(path)))),
                ImageContent(
                    type="image", data=base64.b64encode(data).decode(), mime_type="image/png"
                ),
            ]
        )

    @mcp.tool(annotations=read_only)
    async def get_contact_sheet(
        sprite_id: int,
        expected_revision: int,
        from_frame: int = 1,
        to_frame: int | None = None,
        columns: int = 8,
        scale: int = 2,
    ) -> CallToolResult:
        """Labelled composited frames and milliseconds on a transparency checker. Persistent PNG + ImageContent. Up to 16M source/output pixels; columns 1..32, scale 1..8."""
        images, meta = await snapshot(sprite_id, expected_revision, from_frame, to_frame)
        try:
            return image_result(
                contact_sheet(images, meta["frames"], columns, scale),
                {"revision": meta["revision"], "frames": meta["frames"]},
            )
        except ValueError as error:
            raise ToolError("INVALID_ARGUMENT: " + str(error)) from None

    @mcp.tool(annotations=read_only)
    async def compare_frames(
        sprite_id: int, expected_revision: int, frame_a: int, frame_b: int
    ) -> CallToolResult:
        """Exact composited RGBA difference, invisible RGB ignored at alpha=0. Magenta changed pixels, bounding box [left,top,right,bottom), alpha-change count. No heuristic motion analysis."""
        images, meta = await snapshot(
            sprite_id, expected_revision, min(frame_a, frame_b), max(frame_a, frame_b)
        )
        indices = [f["frame"] for f in meta["frames"]]
        if images[0].width * images[0].height > 1048576:
            raise ToolError("COMPARE_PIXEL_LIMIT: max 1M pixels")
        overlay, result = compare([images[indices.index(frame_a)], images[indices.index(frame_b)]])
        return image_result(
            overlay, dict(result, revision=meta["revision"], frame_a=frame_a, frame_b=frame_b)
        )

    @mcp.tool(structured_output=True)
    async def export_animation(
        sprite_id: int,
        expected_revision: int,
        path: str,
        format: Literal["png", "gif", "sprite_sheet", "unity", "tileset"] = "sprite_sheet",
        from_frame: int = 1,
        to_frame: int | None = None,
        tag: str | None = None,
        columns: int = 8,
        pivot_x: float = 0.5,
        pivot_y: float = 0.5,
        direction: Literal["forward", "reverse", "ping_pong", "ping_pong_reverse"] = "forward",
        gif_loops: int = 0,
    ) -> dict[str, Any]:
        """Export into a NEW workspace-relative directory, atomically on Windows; never overwrite. Formats: png sequence, gif, sprite_sheet, unity (PNG+JSON normalized pivot and bottom-left rects), tileset (native ExportSpriteSheet). Tag selects its range and direction; otherwise explicit inclusive range. GIF loops explicit: 0 infinite, n additional repeats, independent of Aseprite tag.repeats. GIF alpha threshold 128, timings floored to 10ms/min10; manifest keeps source timings. PNGs preserve RGBA. No trimming; empty frames kept. Unity importer not supplied. Tileset uses native defaults and rejects range/tag options."""
        target = storage.resolve(path)
        if target.exists():
            raise ToolError("FILE_EXISTS")
        if (
            not 1 <= columns <= 256
            or not 0 <= pivot_x <= 1
            or not 0 <= pivot_y <= 1
            or not 0 <= gif_loops <= 65535
        ):
            raise ToolError("INVALID_ARGUMENT: columns, pivot or gif_loops out of range")
        if format == "tileset":
            if tag is not None or from_frame != 1 or to_frame is not None:
                raise ToolError("INVALID_ARGUMENT: tilesets do not accept frame ranges or tags")
            staging = storage.resolve(f".staging/tileset-{uuid.uuid4().hex}")
            staging.mkdir(parents=True)
            await bridge.call(
                "export_tileset", {"path": staging.as_posix()}, sprite_id, expected_revision
            )
            try:
                with Image.open(staging / "sheet.png") as image:
                    image.verify()
                metadata = json.loads((staging / "aseprite.json").read_text(encoding="utf-8"))
                files = {
                    name: (staging / name).read_bytes() for name in ("sheet.png", "aseprite.json")
                }
                destination = storage.publish_bundle(files, path)
            finally:
                shutil.rmtree(staging)
            return {"path": str(destination), "files": list(files), "metadata": metadata}
        if tag is not None:
            if from_frame != 1 or to_frame is not None:
                raise ToolError("INVALID_ARGUMENT: select either a tag or a frame range")
            meta = await bridge.call("get_animation", {}, sprite_id, expected_revision)
            tags = [t for t in (meta.get("tags") or []) if t["name"] == tag]
            if len(tags) != 1:
                raise ToolError("NO_TAG_OR_AMBIGUOUS_TAG")
            from_frame, to_frame, direction = (
                tags[0]["from_frame"],
                tags[0]["to_frame"],
                tags[0]["direction"],
            )
        images, meta = await snapshot(sprite_id, expected_revision, from_frame, to_frame)
        try:
            files, manifest = build_artifacts(
                images, meta, format, columns, pivot_x, pivot_y, direction, gif_loops
            )
            destination = storage.publish_bundle(files, path)
        except (ValueError, FileExistsError) as error:
            raise ToolError("EXPORT_FAILED: " + str(error)) from None
        return {"path": str(destination), "files": list(files), "manifest": manifest}
