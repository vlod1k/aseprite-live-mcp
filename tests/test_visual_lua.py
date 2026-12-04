import json

from test_advanced import run_lua


def test_isolated_preview_and_checkpoint_restore_preserve_source(tmp_path):
    run_lua(
        tmp_path,
        """
api.execute('create_sprite',{width=8,height=8},nil,nil);local s=app.sprite
api.execute('draw',{pixels={{0,0,'#ff0000ff'}}},s.id,nil)
local g=s:newGroup();local l=s:newLayer();l.parent=g
local im=Image(8,8,ColorMode.RGB);im:drawPixel(3,2,app.pixelColor.rgba(0,255,0,255));s:newCel(l,1,im)
app.layer=l;s.selection:select(Rectangle(3,2,1,1))
local before=api.execute('get_editor_state',{},nil,nil).sprites[1]
local count=#app.sprites
api.execute('visual_preview',{path=OUTPUT..'/isolated.png',layer_id=tostring(g.uuid),frame=1,crop={x=2,y=1,width=3,height=3}},s.id,before.revision)
assert(#app.sprites==count and app.sprite==s and app.layer==l,'temporary copy leaked or active state changed')
assert(api.execute('get_editor_state',{},nil,nil).sprites[1].revision==before.revision,'preview mutated source')
local view=Image{fromFile=OUTPUT..'/isolated.png'}
assert(view.width==3 and view.height==3 and app.pixelColor.rgbaG(view:getPixel(1,1))==255)
assert(view:getPixel(0,0)==0)
local cp=api.execute('checkpoint_snapshot',{path=OUTPUT},s.id,before.revision)
assert(cp.selection.rows[1]=='x' and cp.active_layer_path[1]==2 and cp.active_layer_path[2]==1)
local restored=api.execute('restore_checkpoint',{path=OUTPUT..'/document.aseprite',selection=cp.selection,active_frame=1,active_layer_path=cp.active_layer_path},nil,nil)
assert(restored.document.id~=s.id and app.sprite.id==restored.document.id and #app.sprites==count+1)
assert(app.sprite.selection:contains(3,2) and not app.sprite.selection:contains(2,2))
assert(app.layer.name==l.name and app.sprite.filename~=OUTPUT..'/document.aseprite')
assert(s.selection:contains(3,2) and s.layers[1]:cel(1).image:getPixel(0,0)==app.pixelColor.rgba(255,0,0,255))
""".replace("OUTPUT", json.dumps(tmp_path.as_posix())),
    )


def test_preview_visibility_palette_frame_undo_revision(tmp_path):
    run_lua(
        tmp_path,
        """
api.execute('create_sprite',{width=4,height=4,color_mode='indexed'},nil,nil);local s=app.sprite
api.execute('draw',{pixels={{0,0,'#ffffffff'}}},s.id,nil)
local r=api.execute('visual_state',{},s.id,nil).document.revision
app.transaction(function() local p=Palette(s.palettes[1]);p:setColor(2,Color{r=255,g=0,b=0});s:setPalette(p) end)
assert(api.execute('visual_state',{},s.id,nil).document.revision>r)
r=api.execute('visual_state',{},s.id,nil).document.revision
api.execute('undo',{},s.id,r)
assert(api.execute('visual_state',{},s.id,nil).document.revision>r)
r=api.execute('visual_state',{},s.id,nil).document.revision
app.transaction(function() s.layers[1].isVisible=false end)
assert(api.execute('visual_state',{},s.id,nil).document.revision>r)
api.execute('visual_preview',{path=OUTPUT..'/hidden.png',layer_id=tostring(s.layers[1].uuid)},s.id,nil)
assert(Image{fromFile=OUTPUT..'/hidden.png'}:getPixel(0,0)==0,'hidden target should stay hidden')
""".replace("OUTPUT", json.dumps(tmp_path.as_posix())),
    )
