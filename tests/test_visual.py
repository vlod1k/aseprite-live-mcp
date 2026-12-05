import pytest
from PIL import Image


async def test_cache_uses_revision_and_all_options_and_disk_matches(tmp_path):
    from aseprite_mcp.storage import Workspace
    from aseprite_mcp.visual import VisualService

    class Bridge:
        calls = 0
        revision = 1
        client_id = "fixture"
        session = "fixture"

        async def call(self, op, args, target=None, revision=None, on_submit=None):
            if on_submit:
                on_submit("fixture-request")
            if op == "visual_state":
                return {
                    "document": {"revision": self.revision, "width": 4, "height": 4, "frames": 2}
                }
            assert op == "visual_preview"
            self.calls += 1
            Image.new("RGBA", (4, 4), (255, 0, 0, 128)).save(args["path"])
            return {"revision": self.revision, "frame": args["frame"]}

    bridge = Bridge()
    service = VisualService(bridge, Workspace(tmp_path), max_count=2)
    a, meta = await service.preview(1, frame=1, scale=2, background="checker")
    assert not meta["cache_hit"]
    b, meta = await service.preview(1, frame=1, scale=2, background="checker")
    assert meta["cache_hit"] and bridge.calls == 1
    assert a == b
    from pathlib import Path

    assert Path(meta["path"]).read_bytes() == a
    bridge.revision += 1
    await service.preview(1, frame=1, scale=2, background="checker")
    await service.preview(1, frame=2, scale=2, background="alpha")
    assert bridge.calls == 3 and len(list((tmp_path / ".visual-cache").glob("v-*.png"))) == 2
    with pytest.raises(ValueError):
        await service.preview(1, expected_revision=1)


def test_preview_budget_rejected_before_render(tmp_path):
    from aseprite_mcp.visual import PreviewRegion

    with pytest.raises(ValueError):
        PreviewRegion(x=-1, y=0, width=2, height=2)


@pytest.mark.parametrize(
    "message,retained", [("STATE_CONFLICT", False), ("OUTCOME_UNKNOWN: pending", True)]
)
async def test_staging_cleanup_distinguishes_known_and_unknown_outcome(tmp_path, message, retained):
    from pathlib import Path

    from aseprite_mcp.bridge import BridgeError
    from aseprite_mcp.storage import Workspace
    from aseprite_mcp.visual import VisualService

    class Bridge:
        client_id = "fixture"
        session = "fixture"

        async def call(self, op, args, target=None, revision=None, on_submit=None):
            if on_submit:
                on_submit("fixture-request")
            if op == "visual_state":
                return {"document": {"revision": 1, "width": 4, "height": 4, "frames": 1}}
            Path(args["path"]).write_bytes(b"pending")
            raise BridgeError(message)

    service = VisualService(Bridge(), Workspace(tmp_path))
    with pytest.raises(BridgeError):
        await service.raw(1)
    assert bool(list((tmp_path / ".staging/managed").glob("j-*/preview.png"))) == retained
