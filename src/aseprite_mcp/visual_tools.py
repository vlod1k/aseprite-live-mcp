"""Visual feedback and checkpoint MCP tools; all live pixels originate in Aseprite."""

import base64
import json
import shutil
import uuid
from io import BytesIO
from typing import Any, Literal

from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult, ImageContent, TextContent
from PIL import Image

from .bridge import BridgeError
from .checkpoints import Checkpoints
from .feedback import analyze, detect, image_diff
from .visual import PreviewRegion, VisualService


def content(data, metadata):
    return CallToolResult(
        content=[
            TextContent(type="text", text=json.dumps(metadata, ensure_ascii=False)),
            ImageContent(type="image", data=base64.b64encode(data).decode(), mime_type="image/png"),
        ]
    )


def register_visual(mcp, bridge, storage, read_only):
    visual = VisualService(bridge, storage)
    checkpoints = Checkpoints(storage)

    @mcp.tool(annotations=read_only)
    async def get_canvas_preview(
        sprite_id: int,
        frame: int = 1,
        scale: int = 4,
        layer_id: str | None = None,
        crop: PreviewRegion | None = None,
        background: Literal["alpha", "checker", "contrast"] = "alpha",
        expected_revision: int | None = None,
    ) -> CallToolResult:
        """Composited explicit frame or isolated layer/group; crop in canvas coordinates, source visibility respected. Nearest scale, alpha/checker/auto black-or-white contrast. Persistent PNG equals ImageContent. Cache revision+all options; 32 private PNGs/64MiB retained, fallback paths may expire. Optional revision pin. Max output 2048/side, 4M pixels. Isolated rendering uses a temporary copy, source unchanged; rejects copies over 256MiB estimated."""
        try:
            data, meta = await visual.preview(
                sprite_id, frame, scale, layer_id, crop, background, expected_revision
            )
            return content(data, meta)
        except ValueError as error:
            raise ToolError(str(error)) from None

    async def feedback(sprite_id, frame, layer_id, crop, expected_revision, threshold, heuristic):
        try:
            image, meta, state = await visual.raw(
                sprite_id, frame, layer_id, crop, expected_revision, pixel_limit=262144
            )
            report = detect(image, threshold) if heuristic else analyze(image, threshold)
            return dict(
                report,
                source=meta,
                coordinate_origin="crop_local; add source.crop.x/y for canvas coordinates",
                document_palette=state.get("palettes", []) if not heuristic else None,
            )
        except ValueError as error:
            raise ToolError(str(error)) from None

    @mcp.tool(structured_output=True, annotations=read_only)
    async def analyze_sprite(
        sprite_id: int,
        frame: int = 1,
        layer_id: str | None = None,
        crop: PreviewRegion | None = None,
        expected_revision: int | None = None,
        alpha_threshold: int = 1,
    ) -> dict[str, Any]:
        """Observe composited RGBA palette frequency, silhouette, 4-connected components and exact-color clusters, alpha coverage, sRGB swatch contrast (not accessibility). 262144 pixels max; alpha threshold1..255; up to64 largest groups,32 colors. Source palettes included. No diagnosis or edits; use crop for larger art. Coordinates relative to crop origin."""
        return await feedback(
            sprite_id, frame, layer_id, crop, expected_revision, alpha_threshold, False
        )

    @mcp.tool(structured_output=True, annotations=read_only)
    async def detect_visual_issues(
        sprite_id: int,
        frame: int = 1,
        layer_id: str | None = None,
        crop: PreviewRegion | None = None,
        expected_revision: int | None = None,
        alpha_threshold: int = 1,
    ) -> dict[str, Any]:
        """Heuristic candidates ONLY: small disconnected components, 1..2-pixel exact-color clusters (often intentional highlights), aligned stair-step color boundaries that may be banding. Coordinates/bounds supplied, max128 candidates; false positives/negatives expected. No automatic corrections. Max262144 source pixels."""
        return await feedback(
            sprite_id, frame, layer_id, crop, expected_revision, alpha_threshold, True
        )

    @mcp.tool(structured_output=True)
    async def create_checkpoint(sprite_id: int, expected_revision: int) -> dict[str, Any]:
        """Capture .aseprite+frame PNG+selection sidecar+recovery metadata/hashes into an atomic new managed bundle. 8 checkpoints/128MiB global retention; oldest valid bundles evicted, IDs reported. Corrupt bundles preserved and block creation until recovery. Source unchanged. If source inactive, context defaults to frame1/root layer1 and is labelled. No Undo history saved. Selection <=262144 pixels; clone estimate <=256MiB."""
        directory = storage.resolve(f".staging/checkpoint-{uuid.uuid4().hex}")
        directory.mkdir(parents=True)
        completed = False
        try:
            try:
                meta = await bridge.call(
                    "checkpoint_snapshot",
                    {"path": directory.as_posix()},
                    sprite_id,
                    expected_revision,
                )
                completed = True
            except BridgeError as error:
                completed = not str(error).startswith("OUTCOME_UNKNOWN")
                raise
            meta["selection"]["rows"] = meta["selection"].get("rows") or []
            paths = {name: directory / name for name in ("document.aseprite", "preview.png")}
            if sum(p.stat().st_size for p in paths.values()) > checkpoints.max_bytes:
                raise ValueError("Checkpoint byte quota exceeded")
            with Image.open(paths["preview.png"]) as image:
                if image.width * image.height > 4194304:
                    raise ValueError("Checkpoint preview size exceeded")
                image.verify()
            return checkpoints.publish({name: p.read_bytes() for name, p in paths.items()}, meta)
        except ValueError as error:
            raise ToolError(str(error)) from None
        finally:
            if completed:
                shutil.rmtree(directory)

    @mcp.tool(structured_output=True, annotations=read_only)
    def list_checkpoints() -> dict[str, Any]:
        """List durable checkpoint IDs, timestamps, bytes/quota and integrity/recovery errors. Invalid bundles preserved; no document mutation."""
        return checkpoints.list()

    @mcp.tool(structured_output=True)
    async def restore_checkpoint(checkpoint_id: str) -> dict[str, Any]:
        """Verify checkpoint hashes and restore as NEW unsaved sprite, including selection and captured frame/layer path. Never replace/close user's source. No original Undo history. Temporary staging preserved if outcome unknown."""
        staging = None
        completed = False
        try:
            files, meta = checkpoints.load(checkpoint_id)
            if (
                not isinstance(meta.get("active_frame"), int)
                or not 1 <= meta["active_frame"] <= 256
                or not isinstance(meta.get("active_layer_path"), list)
                or not 1 <= len(meta["active_layer_path"]) <= 128
                or any(type(i) is not int or i < 1 for i in meta["active_layer_path"])
            ):
                raise ValueError("Checkpoint integrity: invalid active context")
            staging = storage.publish(
                files["document.aseprite"], f".staging/restore-{uuid.uuid4().hex}.aseprite"
            )
            try:
                result = await bridge.call(
                    "restore_checkpoint",
                    {
                        "path": staging.as_posix(),
                        "selection": meta["selection"],
                        "active_frame": meta["active_frame"],
                        "active_layer_path": meta["active_layer_path"],
                    },
                )
                completed = True
            except BridgeError as error:
                completed = not str(error).startswith("OUTCOME_UNKNOWN")
                raise
            return dict(result, checkpoint_id=checkpoint_id)
        except (ValueError, OSError) as error:
            raise ToolError(str(error)) from None
        finally:
            if completed and staging:
                staging.unlink(missing_ok=True)

    @mcp.tool(annotations=read_only)
    def compare_checkpoints(checkpoint_a: str, checkpoint_b: str) -> CallToolResult:
        """Exact difference of each checkpoint's CAPTURED-frame PNG plus metadata change summary. Reports captured frame indices; does not infer other-frame pixel changes. Handles differing canvas sizes, ignores invisible RGB, max1M union pixels. Persistent magenta diff + ImageContent. File hash difference alone is not proof of visible change."""
        try:
            fa, a = checkpoints.load(checkpoint_a)
            fb, b = checkpoints.load(checkpoint_b)
            with (
                Image.open(BytesIO(fa["preview.png"])) as ia,
                Image.open(BytesIO(fb["preview.png"])) as ib,
            ):
                overlay, stats = image_diff(ia, ib)

            def geometry(meta):
                return {
                    k: meta.get("document", {}).get(k)
                    for k in ("width", "height", "color_mode", "frames")
                }

            def animation(meta):
                return {k: meta.get("animation", {}).get(k) for k in ("frames", "tags")}

            changes = {
                "geometry_changed": geometry(a) != geometry(b),
                "layers_changed": a.get("document", {}).get("layers")
                != b.get("document", {}).get("layers"),
                "animation_changed": animation(a) != animation(b),
                "palettes_changed": a.get("palettes") != b.get("palettes"),
                "selection_changed": a["selection"] != b["selection"],
                "active_context_changed": (a.get("active_frame"), a.get("active_layer_path"))
                != (b.get("active_frame"), b.get("active_layer_path")),
                "file_bytes_differ": a["sha256"]["document.aseprite"]
                != b["sha256"]["document.aseprite"],
            }
            data, meta = visual.artifact(
                overlay,
                dict(
                    stats,
                    changes=changes,
                    checkpoint_a=checkpoint_a,
                    checkpoint_b=checkpoint_b,
                    captured_frames=[a.get("active_frame"), b.get("active_frame")],
                    scope="captured-frame pixels + listed metadata only",
                ),
            )
            return content(data, meta)
        except (ValueError, OSError) as error:
            raise ToolError(str(error)) from None
