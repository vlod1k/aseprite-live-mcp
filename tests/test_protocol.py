import os
import sys

from mcp import Client, StdioServerParameters


async def test_stdio_discovery_ping_and_rejected_grid(tmp_path):
    env = dict(os.environ, PYTHONPATH="src", ASEPRITE_MCP_ROOT=str(tmp_path), ASEPRITE_MCP_PORT="0")
    async with Client(
        StdioServerParameters(command=sys.executable, args=["-m", "aseprite_mcp.server"], env=env)
    ) as client:
        tools = await client.list_tools()
        assert {"ping", "draw_grid", "batch_draw", "get_canvas_preview", "save_sprite"} <= {
            t.name for t in tools.tools
        }
        result = await client.call_tool("ping", {})
        assert result.structured_content["connected"] is False
        result = await client.call_tool(
            "draw_grid", {"sprite_id": 1, "expected_revision": 0, "rows": ["x"], "legend": {}}
        )
        assert result.is_error
