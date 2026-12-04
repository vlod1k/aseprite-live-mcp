"""Standard MCP tools backed exclusively by the live editor bridge."""

import base64
import logging
import uuid
from contextlib import asynccontextmanager
from io import BytesIO
from typing import Any

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult, ImageContent, TextContent, ToolAnnotations
from PIL import Image

from .bridge import Bridge
from .config import load_config
from .edits import validate_edits
from .graphics import color, compile_grid, compile_operations, compile_texture
from .storage import Workspace


def build_server():
    root, token, port = load_config()
    storage = Workspace(root)
    bridge = Bridge(token, port)

    @asynccontextmanager
    async def lifespan(server):
        async with bridge:
            yield None

    mcp = MCPServer(
        "aseprite-live",
        lifespan=lifespan,
        instructions="Live Aseprite. Read state first; mutations require sprite_id and expected_revision. "
        "RGB raster layers only. Never retry a mutation after OUTCOME_UNKNOWN; inspect state. "
        "Save writes a new copy and leaves the original document filename/modified flag unchanged.",
    )

    read_only = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)

    @mcp.tool(structured_output=True, annotations=read_only)
    async def ping() -> dict[str, Any]:
        """Check bridge connection without modifying the editor."""
        return {
            "connected": bridge.connected,
            "editor": await bridge.call("ping", {}) if bridge.connected else None,
        }

    @mcp.tool(structured_output=True, annotations=read_only)
    async def request_status() -> dict[str, Any]:
        """Inspect unresolved and recent request results; never retry an unknown mutation."""
        return await bridge.refresh_status()

    @mcp.tool(structured_output=True, annotations=read_only)
    async def get_editor_state() -> dict[str, Any]:
        """List open sprites, active ID, layers and revisions."""
        return await bridge.call("get_editor_state", {})

    @mcp.tool(structured_output=True)
    async def create_sprite(width: int, height: int) -> dict[str, Any]:
        """Create a new unsaved RGB sprite, maximum 2048 per side."""
        if (
            type(width) is not int
            or type(height) is not int
            or not 1 <= width <= 2048
            or not 1 <= height <= 2048
        ):
            raise ValueError("Dimensions must be integers 1..2048")
        return await bridge.call("create_sprite", {"width": width, "height": height})

    @mcp.tool(structured_output=True)
    async def set_active_sprite(sprite_id: int) -> dict[str, Any]:
        """Activate an open sprite by its current session ID."""
        return await bridge.call("set_active_sprite", {}, sprite_id)

    @mcp.tool(structured_output=True)
    async def open_sprite(path: str) -> dict[str, Any]:
        """Open a workspace-relative .aseprite, .ase or .png file."""
        p = storage.resolve(path)
        if p.suffix.lower() not in (".aseprite", ".ase", ".png") or not p.is_file():
            raise ValueError("Expected an existing sprite file")
        return await bridge.call("open_sprite", {"path": p.as_posix()})

    @mcp.tool(structured_output=True)
    async def close_sprite(sprite_id: int, expected_revision: int) -> dict[str, Any]:
        """Close only an unmodified document; never silently discard edits."""
        return await bridge.call("close_sprite", {}, sprite_id, expected_revision)

    async def state(sprite_id):
        states = await bridge.call("get_editor_state", {})
        for s in states.get("sprites", []):
            if s["id"] == sprite_id:
                return s
        raise ValueError("NO_DOCUMENT")

    async def draw(sprite_id, expected_revision, pixels, layer, frame):
        if len(pixels) > 262144:
            raise ValueError("Pixel budget exceeded")
        normalized = []
        for p in pixels:
            if len(p) != 3 or type(p[0]) is not int or type(p[1]) is not int:
                raise ValueError("Pixel must be [integer x, integer y, #RRGGBBAA]")
            normalized.append([p[0], p[1], color(p[2])])
        return await bridge.call(
            "draw",
            {"pixels": normalized, "layer": layer, "frame": frame},
            sprite_id,
            expected_revision,
        )

    @mcp.tool(structured_output=True)
    async def draw_pixels(
        sprite_id: int, expected_revision: int, pixels: list[list], layer: int = 1, frame: int = 1
    ) -> dict[str, Any]:
        """Atomically paint [x,y,#RRGGBBAA] pixels on one RGB raster layer/frame."""
        return await draw(sprite_id, expected_revision, pixels, layer, frame)

    @mcp.tool(structured_output=True)
    async def draw_grid(
        sprite_id: int,
        expected_revision: int,
        rows: list[str],
        legend: dict[str, str],
        x: int = 0,
        y: int = 0,
        replace_transparent: bool = False,
        layer: int = 1,
        frame: int = 1,
    ) -> dict[str, Any]:
        """Paint a symbol matrix in one Undo step. Dot skips pixels unless replace_transparent=true."""
        pixels = compile_grid(rows, legend, replace_transparent)
        return await draw(
            sprite_id,
            expected_revision,
            [[px + x, py + y, c] for px, py, c in pixels],
            layer,
            frame,
        )

    @mcp.tool(structured_output=True)
    async def batch_draw(
        sprite_id: int,
        expected_revision: int,
        operations: list[dict],
        layer: int = 1,
        frame: int = 1,
    ) -> dict[str, Any]:
        """Atomic pixel/line/rectangle/ellipse/erase operations. Bounds are strict; colors #RRGGBBAA."""
        s = await state(sprite_id)
        pixels = compile_operations(operations, s["width"], s["height"])
        return await draw(sprite_id, expected_revision, pixels, layer, frame)

    @mcp.tool(annotations=read_only)
    async def get_canvas_preview(sprite_id: int, frame: int = 1, scale: int = 4) -> CallToolResult:
        """Return the composited selected frame as MCP PNG plus persistent workspace PNG path."""
        s = await state(sprite_id)
        if not 1 <= scale <= 16 or max(s["width"], s["height"]) * scale > 2048:
            raise ValueError("Preview size exceeds limit")
        name = f".previews/{uuid.uuid4().hex}.png"
        path = storage.resolve(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        meta = await bridge.call(
            "preview", {"path": path.as_posix(), "frame": frame}, sprite_id, s["revision"]
        )
        with Image.open(path) as original:
            original.load()
            image = original.resize(
                (original.width * scale, original.height * scale), Image.Resampling.NEAREST
            )
            buffer = BytesIO()
            image.save(buffer, format="PNG")
        data = buffer.getvalue()
        if len(data) > 16 * 1024 * 1024:
            raise ValueError("PNG size limit exceeded")
        return CallToolResult(
            content=[
                TextContent(type="text", text=str(dict(meta, path=str(path)))),
                ImageContent(
                    type="image", data=base64.b64encode(data).decode(), mime_type="image/png"
                ),
            ]
        )

    @mcp.tool(structured_output=True)
    async def save_sprite(sprite_id: int, expected_revision: int, path: str) -> dict[str, Any]:
        """Save a NEW .aseprite copy within workspace. Never overwrite. Does not mark live document clean."""
        target = storage.resolve(path)
        if target.suffix.lower() not in (".aseprite", ".ase"):
            raise ValueError("Save requires .aseprite or .ase")
        if target.exists():
            raise ToolError("FILE_EXISTS: refusing to overwrite an existing file")
        name = f".staging/{uuid.uuid4().hex}.aseprite"
        staging = storage.resolve(name)
        staging.parent.mkdir(parents=True, exist_ok=True)
        result = await bridge.call(
            "save_copy", {"path": staging.as_posix()}, sprite_id, expected_revision
        )
        data = staging.read_bytes()
        if len(data) < 128 or data[4:6] != b"\xe0\xa5":
            raise ValueError("Invalid Aseprite output")
        saved = storage.publish(data, path)
        staging.unlink()
        return dict(result, path=str(saved))

    @mcp.tool(structured_output=True)
    async def draw_texture(
        sprite_id: int,
        expected_revision: int,
        width: int,
        height: int,
        palette: list[str],
        style: str = "checker",
        x: int = 0,
        y: int = 0,
        layer: int = 1,
        frame: int = 1,
    ) -> dict[str, Any]:
        """Draw checker, brick, palette gradient or Bayer dither texture in one Undo. Palette #RRGGBBAA, 2..32 colors; max 262144 pixels."""
        pixels = compile_texture(width, height, palette, style)
        return await draw(
            sprite_id,
            expected_revision,
            [[px + x, py + y, c] for px, py, c in pixels],
            layer,
            frame,
        )

    @mcp.tool(structured_output=True)
    async def edit_sprite(
        sprite_id: int, expected_revision: int, operations: list[dict]
    ) -> dict[str, Any]:
        """Transactional layer/palette/selection/region edits. Kinds: create_layer/create_group, update_layer (name/opacity/visible/stack_index/parent/blend), delete_layer, set_palette(colors), select(x,y,width,height), deselect, transform(layer,frame,x,y,width,height,mode=flip_horizontal|flip_vertical|rotate_cw|rotate_ccw). Root layer indices are resolved sequentially; reread state after structural changes. RGB only."""
        return await bridge.call(
            "edit", {"operations": validate_edits(operations)}, sprite_id, expected_revision
        )

    @mcp.tool(structured_output=True)
    async def undo(sprite_id: int, expected_revision: int) -> dict[str, Any]:
        """Undo one editor action for the explicit sprite."""
        return await bridge.call("undo", {}, sprite_id, expected_revision)

    @mcp.tool(structured_output=True)
    async def redo(sprite_id: int, expected_revision: int) -> dict[str, Any]:
        """Redo one editor action for the explicit sprite."""
        return await bridge.call("redo", {}, sprite_id, expected_revision)

    return mcp


def main():
    logging.basicConfig(level=logging.INFO)
    build_server().run()


if __name__ == "__main__":
    main()
