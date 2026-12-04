import pytest

from aseprite_mcp.edits import validate_edits
from aseprite_mcp.palettes import generate_palette


def test_generate_endpoints_and_limited_steps():
    assert generate_palette("#000000ff", "#ffffffff", 3) == ["#000000ff", "#808080ff", "#ffffffff"]
    with pytest.raises(ValueError):
        generate_palette("red", "#ffffffff", 3)


@pytest.mark.parametrize(
    "operation",
    [
        {"kind": "scale"},
        {"kind": "select_mask", "rows": ["x", "xx"]},
        {"kind": "remap_colors", "mapping": {"red": "blue"}},
        {"kind": "reduce_colors", "colors": ["#ffffffff"]},
    ],
)
def test_edit_validation_rejects_bad_inputs(operation):
    with pytest.raises(ValueError):
        validate_edits([operation])
