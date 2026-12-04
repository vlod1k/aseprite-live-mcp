"""Real batch API checks; deliberately not described as live GUI coverage."""

import os
import subprocess
from pathlib import Path

import pytest

EXE = Path(
    os.environ.get(
        "ASEPRITE_EXE", r"C:\Program Files (x86)\Steam\steamapps\common\Aseprite\Aseprite.exe"
    )
)


def test_real_aseprite_undo_rollback_and_cel_offset(tmp_path):
    if not EXE.is_file():
        pytest.skip("Aseprite not installed")
    module = Path("extension/operations.lua").resolve().as_posix()
    script = tmp_path / "check.lua"
    script.write_text(
        f'''local api = dofile("{module}")
local a = api.execute("create_sprite", {{width=8,height=8}}, nil, nil)
local id = a.id
api.execute("draw", {{pixels={{{{2,3,"#ff0000ff"}}}}}}, id, nil)
local s = app.sprite
assert(s.layers[1]:cel(1).image:getPixel(2,3) == app.pixelColor.rgba(255,0,0,255))
app.command.Undo()
assert(not s.layers[1]:cel(1) or s.layers[1]:cel(1).image:getPixel(2,3) == 0)
app.command.Redo()
assert(s.layers[1]:cel(1).image:getPixel(2,3) == app.pixelColor.rgba(255,0,0,255))
local before = s.layers[1]:cel(1).image:clone()
local ok = pcall(function() api.execute("draw", {{pixels={{{{1,1,"#ffffffff"}},{{99,99,"#ffffffff"}}}}}}, id, nil) end)
assert(not ok)
assert(before:isEqual(s.layers[1]:cel(1).image))
local cel = s.layers[1]:cel(1)
app.transaction(function() cel.position=Point(1,1) end)
api.execute("draw", {{pixels={{{{0,0,"#00ff00ff"}}}}}}, id, nil)
assert(cel.position.x == 0 and cel.position.y == 0)
assert(cel.image:getPixel(0,0) == app.pixelColor.rgba(0,255,0,255))
local rev=api.execute("get_editor_state",{{}},nil,nil).sprites[1].revision
app.transaction(function() cel.opacity=100 end)
local stale=pcall(function() api.execute("draw",{{pixels={{{{0,0,"#ffffffff"}}}}}},id,rev) end)
assert(not stale, "cel opacity must invalidate revision")
app.transaction(function()
  local wide=Image(10,8,ColorMode.RGB)
  wide:drawPixel(0,0,app.pixelColor.rgba(255,255,255,255))
  cel.image=wide;cel.position=Point(-1,0)
end)
api.execute("draw",{{pixels={{{{0,0,"#ffffffff"}}}}}},id,nil)
assert(cel.position.x == -1 and cel.image.width == 10, "off-canvas pixels lost")
app.sprite=s
app.command.NewFrame{{content='cellinked'}}
local linked=pcall(function() api.execute("draw",{{pixels={{{{0,0,"#ffffffff"}}}}}},id,nil) end)
assert(not linked,"linked cel edit must be rejected")
local group,child
app.transaction(function() group=s:newGroup();child=s:newLayer();child.parent=group end)
local layers=api.execute("get_editor_state",{{}},nil,nil).sprites[1].layers
assert(#layers==#s.layers,"nested layer exposed as root layer")
local temp=Sprite(2,2,ColorMode.RGB)
api.execute("draw",{{pixels={{{{0,0,"#ff0000ff"}}}}}},temp.id,nil)
temp:newEmptyFrame()
api.execute("draw",{{frame=2,pixels={{{{0,0,"#00ff00ff"}}}}}},temp.id,nil)
api.execute("preview",{{path="{(tmp_path / "frame1.png").as_posix()}",frame=1}},temp.id,nil)
api.execute("preview",{{path="{(tmp_path / "frame2.png").as_posix()}",frame=2}},temp.id,nil)
print("ASEPRITE_TEST_OK")
''',
        encoding="utf-8",
    )
    result = subprocess.run(
        [str(EXE), "-b", "--script", str(script)], capture_output=True, timeout=30, check=False
    )
    assert result.returncode == 0, result.stderr
    assert b"ASEPRITE_TEST_OK" in result.stdout, result.stdout + result.stderr
    from PIL import Image

    with Image.open(tmp_path / "frame1.png") as image:
        assert image.convert("RGBA").getpixel((0, 0)) == (255, 0, 0, 255)
    with Image.open(tmp_path / "frame2.png") as image:
        assert image.convert("RGBA").getpixel((0, 0)) == (0, 255, 0, 255)
