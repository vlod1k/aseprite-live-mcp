import subprocess
from pathlib import Path

from test_lua import EXE

from aseprite_mcp.graphics import compile_operations, compile_texture


def test_compact_geometry():
    result = compile_operations(
        [
            {
                "kind": "polygon",
                "x": 0,
                "y": 0,
                "points": [[0, 0], [2, 0], [0, 2]],
                "color": "#ff0000ff",
            }
        ],
        4,
        4,
    )
    assert [0, 0, "#ff0000ff"] in result
    result = compile_operations(
        [{"kind": "runs", "x": 0, "y": 0, "runs": [[1, 2, 2]], "color": "#00ff00ff"}], 4, 4
    )
    assert result == [[1, 2, "#00ff00ff"], [2, 2, "#00ff00ff"]]


def test_texture_uses_only_declared_palette():
    result = compile_texture(2, 2, ["#000000ff", "#ffffffff"], "checker")
    assert result == [
        [0, 0, "#000000ff"],
        [1, 0, "#ffffffff"],
        [0, 1, "#ffffffff"],
        [1, 1, "#000000ff"],
    ]
    assert {p[2] for p in compile_texture(8, 8, ["#000000ff", "#ffffffff"], "dither")} == {
        "#000000ff",
        "#ffffffff",
    }


def test_real_phase2_transaction_and_rollback(tmp_path):
    module = Path("extension/operations.lua").resolve().as_posix()
    script = tmp_path / "phase2.lua"
    script.write_text(
        f'''local api=dofile("{module}")
local d=api.execute('create_sprite',{{width=8,height=8}},nil,nil)
local s=app.sprite
api.execute('edit',{{operations={{{{kind='create_layer',name='Ink'}}}}}},d.id,nil)
assert(#s.layers==2 and s.layers[2].name=='Ink')
api.execute('edit',{{operations={{{{kind='update_layer',layer=2,name='Body',opacity=100}},{{kind='select',x=1,y=1,width=2,height=2}}}}}},d.id,nil)
assert(s.layers[2].name=='Body' and s.layers[2].opacity==100 and s.selection:contains(1,1))
app.command.Undo()
assert(s.layers[2].name=='Ink' and s.layers[2].opacity==255)
local ok=pcall(function() api.execute('edit',{{operations={{{{kind='update_layer',layer=2,name='Bad'}},{{kind='delete_layer',layer=99}}}}}},d.id,nil) end)
assert(not ok and s.layers[2].name=='Ink')
api.execute('edit',{{operations={{{{kind='set_palette',colors={{'#00000000','#ff0000ff'}}}}}}}},d.id,nil)
assert(#s.palettes[1]==2 and s.palettes[1]:getColor(1).red==255)
api.execute('draw',{{layer=2,pixels={{{{1,1,'#ff0000ff'}}}}}},d.id,nil)
api.execute('edit',{{operations={{{{kind='transform',layer=2,x=0,y=0,width=4,height=4,mode='flip_horizontal'}}}}}},d.id,nil)
assert(s.layers[2]:cel(1).image:getPixel(2,1)==app.pixelColor.rgba(255,0,0,255))
api.execute('edit',{{operations={{{{kind='replace_color',layer=2,x=0,y=0,width=8,height=8,source_color='#ff0000ff',color='#00ff00ff'}}}}}},d.id,nil)
assert(s.layers[2]:cel(1).image:getPixel(2,1)==app.pixelColor.rgba(0,255,0,255))
api.execute('edit',{{operations={{{{kind='flood_fill',layer=2,x=2,y=1,width=1,height=1,color='#0000ffff'}}}}}},d.id,nil)
assert(s.layers[2]:cel(1).image:getPixel(2,1)==app.pixelColor.rgba(0,0,255,255))
local other=Sprite(2,2,ColorMode.RGB)
local n=#s.layers
local ok=pcall(function() api.execute('edit',{{operations={{{{kind='create_layer',name='ROLLBACK'}},{{kind='delete_layer',layer=99}}}}}},d.id,nil) end)
assert(not ok and #s.layers==n,'inactive sprite mutation was not rolled back')
assert(app.sprite==other,'active document was not restored')
local state=api.execute('get_editor_state',{{}},nil,nil)
local before
for _,item in ipairs(state.sprites) do if item.id==d.id then before=item.revision end end
local changed=api.execute('edit',{{operations={{{{kind='select',x=0,y=0,width=1,height=1}}}}}},d.id,before)
assert(changed.revision>before,'selection did not invalidate revision')
print('PHASE2_OK')
''',
        encoding="utf-8",
    )
    r = subprocess.run(
        [str(EXE), "-b", "--script", str(script)], capture_output=True, timeout=30, check=False
    )
    assert r.returncode == 0 and b"PHASE2_OK" in r.stdout, r.stdout + r.stderr
