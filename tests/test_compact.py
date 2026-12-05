import json

import pytest
from test_advanced import run_lua

from aseprite_mcp.graphics import compile_grid


def test_compact_validation_preserves_unicode_and_runs_without_pixel_expansion():
    from aseprite_mcp.graphics import compact_runs, validate_grid

    assert validate_grid(["α."], {"α": "#FF0000FF"}) == {"α": "#ff0000ff"}
    with pytest.raises(ValueError):
        validate_grid(["α?"], {"α": "#ff0000ff"})
    ops = [{"kind": "runs", "x": 0, "y": 0, "runs": [[0, 0, 512]] * 512, "color": "#FF0000FF"}]
    assert compact_runs(ops, 512, 512)[0]["color"] == "#ff0000ff"
    with pytest.raises(ValueError):
        compact_runs(ops, 511, 512)
    ops[0]["runs"].append([0, 0, 1])
    with pytest.raises(ValueError):
        compact_runs(ops, 512, 512)


@pytest.mark.parametrize("mode", ["RGB", "GRAYSCALE", "INDEXED"])
def test_compact_grid_matches_raw_with_offset_selection_and_undo(tmp_path, mode):
    rows = ["α.r", "rα."]
    legend = {"α": "#ff0000ff", "r": "#808080ff"}
    pixels = compile_grid(rows, legend, True)
    run_lua(
        tmp_path,
        f"""
local a=Sprite(8,6,ColorMode.{mode});local b=Sprite(8,6,ColorMode.{mode})
local function setup(s)
  if s.colorMode==ColorMode.INDEXED then
    local p=Palette(3);p:setColor(0,Color{{r=255,g=0,b=0}});p:setColor(1,Color{{r=128,g=128,b=128}});p:setColor(2,Color{{a=0}});s:setPalette(p);s.transparentColor=2
  end
  local im=Image(2,2,s.colorMode);im:clear(s.colorMode==ColorMode.INDEXED and 2 or 0)
  s.layers[1]:cel(1).image=im;s.layers[1]:cel(1).position=Point(-1,-1)
  s.selection:select(Rectangle(1,1,2,2))
end
setup(a);setup(b)
local pixels=json.decode([==[{json.dumps([[x + 1, y + 1, c] for x, y, c in pixels])}]==])
api.execute('draw',{{pixels=pixels,respect_selection=true}},b.id,nil)
app.sprite=a
local before=a.layers[1]:cel(1).image:clone()
api.execute('draw_compact',{{rows=json.decode([==[{json.dumps(rows, ensure_ascii=False)}]==]),legend=json.decode([==[{json.dumps(legend)}]==]),x=1,y=1,replace_transparent=true,respect_selection=true}},a.id,nil)
assert(a.layers[1]:cel(1).image:isEqual(b.layers[1]:cel(1).image),'raw mismatch')
app.command.Undo();assert(a.layers[1]:cel(1).image:isEqual(before),'one Undo')
app.command.Redo()
local expected=a.layers[1]:cel(1).image:clone()
local ok=pcall(function() api.execute('draw_compact',{{rows={{'rr','r?'}},legend={{r='#ffffffff'}}}},a.id,nil) end)
assert(not ok and a.layers[1]:cel(1).image:isEqual(expected),'invalid last symbol mutated')
""",
    )


def test_compact_runs_order_bounds_and_stale_revision(tmp_path):
    run_lua(
        tmp_path,
        """
local d=api.execute('create_sprite',{width=8,height=4},nil,nil);local s=app.sprite
local a={operations={{kind='runs',color='#ff0000ff',runs={{1,1,4}}},{kind='runs',color='#00ff00ff',runs={{2,1,2}}}}}
local result=api.execute('draw_compact',a,s.id,d.revision)
local im=s.layers[1]:cel(1).image:clone()
assert(im:getPixel(1,1)==app.pixelColor.rgba(255,0,0,255))
assert(im:getPixel(2,1)==app.pixelColor.rgba(0,255,0,255))
assert(not pcall(function() api.execute('draw_compact',a,s.id,d.revision) end))
a.operations[2].runs={{7,1,2}}
assert(not pcall(function() api.execute('draw_compact',a,s.id,nil) end))
assert(im:isEqual(s.layers[1]:cel(1).image))
s.layers[1].isEditable=false
assert(not pcall(function() api.execute('draw_compact',a,s.id,nil) end))
""",
    )


def test_compact_skip_negative_grid_origin_and_linked_cels(tmp_path):
    run_lua(
        tmp_path,
        """
local d=api.execute('create_sprite',{width=4,height=4},nil,nil);local s=app.sprite
api.execute('draw_compact',{rows={'.r'},legend={r='#ff0000ff'},x=-1,y=0},s.id,nil)
assert(s.layers[1]:cel(1).image:getPixel(0,0)==app.pixelColor.rgba(255,0,0,255))
app.sprite=s;app.frame=s.frames[1];app.command.NewFrame{content='cellinked'}
local before=s.layers[1]:cel(1).image:clone()
assert(not pcall(function() api.execute('draw_compact',{rows={'r'},legend={r='#ffffffff'}},s.id,nil) end))
assert(before:isEqual(s.layers[1]:cel(1).image))
""",
    )


def test_compact_grid_through_native_json_transport(tmp_path):
    from pathlib import Path

    transport = Path("extension/transport.lua").resolve().as_posix()
    run_lua(
        tmp_path,
        f"""
local d=api.execute('create_sprite',{{width=32,height=32}},nil,nil)
local q=dofile('{transport}'){{session='s',execute=function(r) return api.execute(r.operation,r.args,r.target,r.revision) end}}
q:receive('{{"ok":true,"protocol":2,"client_id":"c"}}')
local r={{protocol=2,session_id='s',client_id='c',sequence=1,id='r',operation='draw_compact',target=d.id,revision=d.revision,expires_at=os.time()+10}}
local raw=json.encode(r)
raw=raw:gsub('"client_id":', '"args":{{"rows":["rr","rr"],"legend":{{"r":"#3a8bcdff"}},"x":0,"y":0,"layer":1,"frame":1,"layer_id":null,"respect_selection":false,"replace_transparent":false}},"client_id":')
local immediate=q:receive(raw);assert(not immediate,tostring(immediate)..raw)
local response=q:tick();assert(json.decode(response).ok,response)
assert(app.sprite.layers[1]:cel(1).image:getPixel(1,1)==app.pixelColor.rgba(58,139,205,255),'wire pixels missing')
""",
    )
