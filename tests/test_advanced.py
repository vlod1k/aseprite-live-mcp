"""Real Aseprite batch regression tests for Phase 2, not GUI evidence."""

import subprocess
from pathlib import Path

import pytest
from test_lua import EXE


def run_lua(tmp_path, body):
    if not EXE.is_file():
        pytest.skip("Aseprite not installed")
    module = Path("extension/operations.lua").resolve().as_posix()
    script = tmp_path / "advanced.lua"
    script.write_text(
        f'local api=dofile("{module}")\n' + body + '\nprint("ADVANCED_OK")', encoding="utf-8"
    )
    result = subprocess.run(
        [str(EXE), "-b", "--script", str(script)], capture_output=True, timeout=30, check=False
    )
    assert result.returncode == 0 and b"ADVANCED_OK" in result.stdout, result.stdout + result.stderr


def test_uuid_nested_layer_and_ancestor_lock(tmp_path):
    run_lua(
        tmp_path,
        """
local d=api.execute('create_sprite',{width=8,height=8},nil,nil);local s=app.sprite
local g,child
app.transaction(function() g=s:newGroup();child=s:newLayer();child.parent=g end)
local uid=tostring(child.uuid)
local state=api.execute('get_editor_state',{},nil,nil).sprites[1]
assert(state.layers[2].children[1].layer_id==uid)
api.execute('draw',{layer_id=uid,pixels={{1,2,'#ff0000ff'}}},s.id,nil)
assert(child:cel(1).image:getPixel(1,2)==app.pixelColor.rgba(255,0,0,255))
app.transaction(function() g.isEditable=false end)
local ok=pcall(function() api.execute('draw',{layer_id=uid,pixels={{0,0,'#ffffffff'}}},s.id,nil) end)
assert(not ok,'locked ancestor must reject draw')
""",
    )


def test_private_clipboard_scale_and_failure_rollback(tmp_path):
    run_lua(
        tmp_path,
        """
local d=api.execute('create_sprite',{width=8,height=8},nil,nil);local s=app.sprite
api.execute('draw',{pixels={{0,0,'#ff0000ff'},{1,0,'#00ff00ff'}}},s.id,nil)
api.execute('edit',{operations={{kind='copy',x=0,y=0,width=2,height=1}}},s.id,nil)
api.execute('draw',{pixels={{0,0,'#0000ffff'}}},s.id,nil)
api.execute('edit',{operations={{kind='paste',x=2,y=2}}},s.id,nil)
assert(s.layers[1]:cel(1).image:getPixel(2,2)==app.pixelColor.rgba(255,0,0,255),'copy was not snapshot')
api.execute('edit',{operations={{kind='scale',x=2,y=2,width=2,height=1,target_width=4,target_height=2}}},s.id,nil)
local im=s.layers[1]:cel(1).image
assert(im:getPixel(2,2)==app.pixelColor.rgba(255,0,0,255))
assert(im:getPixel(3,3)==app.pixelColor.rgba(255,0,0,255))
assert(im:getPixel(4,3)==app.pixelColor.rgba(0,255,0,255))
app.command.Undo()
assert(s.layers[1]:cel(1).image:getPixel(4,3)==0)
local before=s.layers[1]:cel(1).image:clone()
local ok=pcall(function() api.execute('edit',{operations={{kind='copy',x=0,y=0,width=1,height=1},{kind='delete_layer',layer=99}}},s.id,nil) end)
assert(not ok and before:isEqual(s.layers[1]:cel(1).image))
api.execute('edit',{operations={{kind='paste',x=5,y=5}}},s.id,nil)
assert(s.layers[1]:cel(1).image:getPixel(5,5)==app.pixelColor.rgba(255,0,0,255),'failed copy leaked into clipboard')
""",
    )


def test_indexed_grayscale_and_palette_remap(tmp_path):
    run_lua(
        tmp_path,
        """
local s=Sprite(4,4,ColorMode.INDEXED)
local p=Palette(3);p:setColor(0,Color{r=0,g=0,b=0,a=0});p:setColor(1,Color{r=255,g=0,b=0});p:setColor(2,Color{r=0,g=255,b=0});s:setPalette(p)
api.execute('draw',{pixels={{0,0,'#ff0000ff'},{1,0,'#00ff00ff'},{2,0,'#00000000'}}},s.id,nil)
assert(s.layers[1]:cel(1).image:getPixel(0,0)==1)
assert(s.layers[1]:cel(1).image:getPixel(1,0)==2)
assert(s.layers[1]:cel(1).image:getPixel(2,0)==0)
api.execute('edit',{operations={{kind='remap_colors',mapping={['#fe0000ff']='#00ff00ff'}},{kind='replace_color',x=0,y=0,width=1,height=1,source_color='#fe0000ff',color='#00ff00ff'}}},s.id,nil)
assert(s.layers[1]:cel(1).image:getPixel(0,0)==1,'inexact source color replaced an unrelated palette entry')
local ok=pcall(function() api.execute('edit',{operations={{kind='set_palette',colors={'#00000000','#ff0000ff'}}}},s.id,nil) end)
assert(not ok and #s.palettes[1]==3,'indexed palette truncation lost a used index')
api.execute('edit',{operations={{kind='remap_colors',mapping={['#ff0000ff']='#00ff00ff'}}}},s.id,nil)
assert(s.layers[1]:cel(1).image:getPixel(0,0)==2)
local g=Sprite(2,2,ColorMode.GRAYSCALE)
api.execute('draw',{pixels={{0,0,'#808080ff'}}},g.id,nil)
assert(app.pixelColor.grayaV(g.layers[1]:cel(1).image:getPixel(0,0))==128)
""",
    )


def test_duplicate_merge_and_mask_preserve_other_pixels(tmp_path):
    run_lua(
        tmp_path,
        """
local d=api.execute('create_sprite',{width=8,height=8},nil,nil);local s=app.sprite
api.execute('draw',{pixels={{0,0,'#ff0000ff'}}},s.id,nil)
api.execute('edit',{operations={{kind='duplicate_layer',layer=1,name='Copy'}}},s.id,nil)
assert(#s.layers==2 and s.layers[2].name=='Copy')
api.execute('draw',{layer=2,pixels={{1,0,'#00ff00ff'}}},s.id,nil)
assert(s.layers[1]:cel(1).image:getPixel(1,0)==0)
api.execute('edit',{operations={{kind='merge_down',layer=2}}},s.id,nil)
assert(#s.layers==1 and s.layers[1]:cel(1).image:getPixel(1,0)==app.pixelColor.rgba(0,255,0,255))
app.command.Undo();assert(#s.layers==2)
api.execute('edit',{operations={{kind='select_mask',rows={'x.','.x'},x=0,y=0}}},s.id,nil)
api.execute('draw',{layer=2,respect_selection=true,pixels={{0,0,'#0000ffff'},{1,0,'#0000ffff'}}},s.id,nil)
assert(s.layers[2]:cel(1).image:getPixel(0,0)==app.pixelColor.rgba(0,0,255,255))
assert(s.layers[2]:cel(1).image:getPixel(1,0)==app.pixelColor.rgba(0,255,0,255))
""",
    )


def test_readback_outline_shading_reduce_and_undo(tmp_path):
    run_lua(
        tmp_path,
        """
local d=api.execute('create_sprite',{width=8,height=8},nil,nil);local s=app.sprite
api.execute('draw',{pixels={{3,3,'#ff0000ff'},{4,3,'#00ff00ff'}}},s.id,nil)
local data=api.execute('get_pixel_data',{x=3,y=3,width=2,height=1},s.id,nil)
assert(data.rows[1][1]=='#ff0000ff' and data.rows[1][2]=='#00ff00ff')
api.execute('edit',{operations={{kind='outline',x=0,y=0,width=8,height=8,color='#000000ff'}}},s.id,nil)
assert(s.layers[1]:cel(1).image:getPixel(2,3)==app.pixelColor.rgba(0,0,0,255))
app.command.Undo();assert(s.layers[1]:cel(1).image:getPixel(2,3)==0)
api.execute('edit',{operations={{kind='reduce_colors',colors={'#00000000','#ffffffff'}}}},s.id,nil)
assert(s.layers[1]:cel(1).image:getPixel(3,3)==app.pixelColor.rgba(255,255,255,255))
assert(s.layers[1]:cel(1).image:getPixel(0,0)==0)
app.command.Undo()
api.execute('edit',{operations={{kind='shade',x=3,y=3,width=2,height=1,colors={'#800000ff','#ff8080ff'},direction='right'}}},s.id,nil)
assert(s.layers[1]:cel(1).image:getPixel(3,3)==app.pixelColor.rgba(128,0,0,255))
assert(s.layers[1]:cel(1).image:getPixel(4,3)==app.pixelColor.rgba(255,128,128,255))
local palette=api.execute('get_palette',{},s.id,nil)
assert(#palette.colors>0)
local extracted=api.execute('extract_palette',{max_colors=2},s.id,nil)
assert(#extracted.colors==2 and extracted.truncated)
""",
    )


def test_linked_remap_selection_and_locked_group_safety(tmp_path):
    run_lua(
        tmp_path,
        """
local d=api.execute('create_sprite',{width=4,height=4},nil,nil);local s=app.sprite
api.execute('draw',{pixels={{0,0,'#ff0000ff'},{1,0,'#00ff00ff'}}},s.id,nil)
app.command.NewFrame{content='cellinked'}
api.execute('edit',{operations={{kind='remap_colors',mapping={['#ff0000ff']='#00ff00ff',['#00ff00ff']='#0000ffff'}}}},s.id,nil)
assert(s.layers[1]:cel(1).image:getPixel(0,0)==app.pixelColor.rgba(0,255,0,255),'linked remap cascaded')
assert(s.layers[1]:cel(2).image:getPixel(0,0)==app.pixelColor.rgba(0,255,0,255))
local t=Sprite(4,4,ColorMode.RGB)
api.execute('draw',{pixels={{0,0,'#ff0000ff'},{1,0,'#00ff00ff'}}},t.id,nil)
api.execute('edit',{operations={{kind='select',x=0,y=0,width=1,height=1},{kind='replace_color',x=0,y=0,width=2,height=1,source_color='#00ff00ff',color='#0000ffff',respect_selection=true}}},t.id,nil)
assert(t.layers[1]:cel(1).image:getPixel(1,0)==app.pixelColor.rgba(0,255,0,255),'selection ignored')
local g,c
app.transaction(function() g=t:newGroup();c=t:newLayer();c.parent=g;c.isEditable=false end)
local ok=pcall(function() api.execute('edit',{operations={{kind='delete_layer',layer_id=tostring(g.uuid)}}},t.id,nil) end)
assert(not ok and #g.layers==1,'locked descendant was deleted')
""",
    )


def test_create_native_color_modes(tmp_path):
    run_lua(
        tmp_path,
        """
local d=api.execute('create_sprite',{width=4,height=4,color_mode='indexed'},nil,nil)
assert(app.sprite.colorMode==ColorMode.INDEXED)
api.execute('draw',{pixels={{0,0,'#ffffffff'}}},d.id,nil)
assert(app.sprite.layers[1]:cel(1).image:getPixel(0,0)~=app.sprite.transparentColor)
local g=api.execute('create_sprite',{width=4,height=4,color_mode='grayscale'},nil,nil)
assert(app.sprite.colorMode==ColorMode.GRAYSCALE)
""",
    )


def test_clipboard_mask_holes_and_nonsquare_rotation(tmp_path):
    run_lua(
        tmp_path,
        """
local d=api.execute('create_sprite',{width=8,height=8},nil,nil);local s=app.sprite
api.execute('draw',{pixels={{0,0,'#ff0000ff'},{1,0,'#00ff00ff'},{3,0,'#0000ffff'},{4,0,'#0000ffff'}}},s.id,nil)
api.execute('edit',{operations={{kind='select_mask',rows={'x.'},x=0,y=0},{kind='copy',x=0,y=0,width=2,height=1,respect_selection=true},{kind='paste',x=3,y=0}}},s.id,nil)
assert(s.layers[1]:cel(1).image:getPixel(3,0)==app.pixelColor.rgba(255,0,0,255))
assert(s.layers[1]:cel(1).image:getPixel(4,0)==app.pixelColor.rgba(0,0,255,255),'copy mask hole erased destination')
api.execute('edit',{operations={{kind='transform',x=0,y=0,width=2,height=1,mode='rotate_cw'}}},s.id,nil)
assert(s.layers[1]:cel(1).image:getPixel(0,0)==app.pixelColor.rgba(255,0,0,255))
assert(s.layers[1]:cel(1).image:getPixel(0,1)==app.pixelColor.rgba(0,255,0,255))
assert(s.layers[1]:cel(1).image:getPixel(1,0)==0)
""",
    )


def test_selected_move_and_indexed_background_readback(tmp_path):
    run_lua(
        tmp_path,
        """
local d=api.execute('create_sprite',{width=4,height=4},nil,nil);local s=app.sprite
api.execute('draw',{pixels={{0,0,'#ff0000ff'}}},s.id,nil)
api.execute('edit',{operations={{kind='select',x=0,y=0,width=1,height=1},{kind='move',x=0,y=0,width=1,height=1,dx=2,dy=2,respect_selection=true}}},s.id,nil)
assert(s.layers[1]:cel(1).image:getPixel(2,2)==app.pixelColor.rgba(255,0,0,255),'selected move erased content')
local indexed=Sprite(2,2,ColorMode.INDEXED)
local p=Palette(2);p:setColor(0,Color{r=255,g=0,b=0});p:setColor(1,Color{r=0,g=255,b=0});indexed:setPalette(p)
app.command.BackgroundFromLayer()
indexed.layers[1]:cel(1).image:drawPixel(0,0,0)
local data=api.execute('get_pixel_data',{x=0,y=0,width=1,height=1},indexed.id,nil)
assert(data.rows[1][1]=='#ff0000ff','background opaque index was read as transparent')
api.execute('edit',{operations={{kind='copy',x=0,y=0,width=1,height=1}}},indexed.id,nil)
api.execute('edit',{operations={{kind='paste',x=3,y=3}}},s.id,nil)
assert(s.layers[1]:cel(1).image:getPixel(3,3)==app.pixelColor.rgba(255,0,0,255))
local items=api.execute('get_editor_state',{},nil,nil).sprites
local before
for _,item in ipairs(items) do if item.id==indexed.id then before=item.revision end end
indexed.transparentColor=1
local after
for _,item in ipairs(api.execute('get_editor_state',{},nil,nil).sprites) do if item.id==indexed.id then after=item.revision end end
assert(after>before,'transparent index did not invalidate revision')
""",
    )
