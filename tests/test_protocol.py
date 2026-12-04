import os
import sys

from mcp import Client, StdioServerParameters


async def test_stdio_discovery_ping_and_rejected_grid(tmp_path):
    env = dict(os.environ, PYTHONPATH="src", ASEPRITE_MCP_ROOT=str(tmp_path), ASEPRITE_MCP_PORT="0")
    async with Client(
        StdioServerParameters(command=sys.executable, args=["-m", "aseprite_mcp.server"], env=env)
    ) as client:
        tools = await client.list_tools()
        assert {
            "ping",
            "draw_grid",
            "batch_draw",
            "get_canvas_preview",
            "save_sprite",
            "edit_sprite",
            "get_pixel_data",
            "get_palette",
            "extract_palette",
            "generate_palette_ramp",
            "get_animation",
            "edit_animation",
            "set_active_frame",
            "get_contact_sheet",
            "compare_frames",
            "export_animation",
            "analyze_sprite",
            "detect_visual_issues",
            "create_checkpoint",
            "list_checkpoints",
            "restore_checkpoint",
            "compare_checkpoints",
        } <= {t.name for t in tools.tools}
        result = await client.call_tool("ping", {})
        assert result.structured_content["connected"] is False
        result = await client.call_tool(
            "draw_grid", {"sprite_id": 1, "expected_revision": 0, "rows": ["x"], "legend": {}}
        )
        assert result.is_error
        result = await client.call_tool(
            "edit_animation",
            {"sprite_id": 1, "expected_revision": 0, "operations": [{"kind": "set_duration"}]},
        )
        assert result.is_error
        result = await client.call_tool(
            "generate_palette_ramp", {"start": "#000000ff", "end": "#ffffffff", "steps": 3}
        )
        assert result.structured_content["colors"] == ["#000000ff", "#808080ff", "#ffffffff"]
        result = await client.call_tool(
            "edit_sprite",
            {"sprite_id": 1, "expected_revision": 0, "operations": [{"kind": "scale"}]},
        )
        assert result.is_error
