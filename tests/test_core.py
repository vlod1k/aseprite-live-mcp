import pytest

from aseprite_mcp.graphics import compile_grid, compile_operations
from aseprite_mcp.storage import Workspace


def test_grid_transparency_is_explicit():
    assert compile_grid(["r."], {"r": "#ff0000ff"}, False) == [[0, 0, "#ff0000ff"]]
    assert compile_grid(["r."], {"r": "#ff0000ff"}, True)[1] == [1, 0, "#00000000"]


@pytest.mark.parametrize(
    "rows,legend", [(["rr", "r"], {"r": "#ff0000ff"}), (["x"], {}), (["r"], {"r": "red"})]
)
def test_invalid_grid_never_partially_compiles(rows, legend):
    with pytest.raises(ValueError):
        compile_grid(rows, legend, False)


def test_batch_compiles_line_rectangle_ellipse_erase():
    pixels = compile_operations(
        [{"kind": "line", "x": 0, "y": 0, "x2": 2, "y2": 0, "color": "#ff0000ff"}], 3, 3
    )
    assert pixels == [[0, 0, "#ff0000ff"], [1, 0, "#ff0000ff"], [2, 0, "#ff0000ff"]]
    for kind in ["rectangle", "ellipse", "erase"]:
        assert compile_operations(
            [{"kind": kind, "x": 0, "y": 0, "width": 2, "height": 2, "color": "#ffffffff"}], 3, 3
        )


def test_batch_rejects_out_of_canvas_and_unknown_operations():
    for op in [
        {"kind": "pixel", "x": 3, "y": 0, "color": "#ff0000ff"},
        {"kind": "eval", "x": 0, "y": 0},
    ]:
        with pytest.raises(ValueError):
            compile_operations([op], 3, 3)


def test_paths_reject_escape_ads_and_existing_outputs(tmp_path):
    policy = Workspace(tmp_path)
    for name in ["../escape.png", "file.png:secret", "//server/share/x", "CON.png"]:
        with pytest.raises(ValueError):
            policy.resolve(name)
    (tmp_path / "existing.png").write_bytes(b"original")
    with pytest.raises(FileExistsError):
        policy.publish(b"new", "existing.png")
    assert (tmp_path / "existing.png").read_bytes() == b"original"
    assert policy.publish(b"new", "new.png").read_bytes() == b"new"


def test_symlink_escape_is_rejected(tmp_path):
    outside = tmp_path.parent / (tmp_path.name + "-outside")
    outside.mkdir()
    try:
        (tmp_path / "link").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("Windows symlink privilege unavailable")
    with pytest.raises(ValueError):
        Workspace(tmp_path).resolve("link/x.png")
