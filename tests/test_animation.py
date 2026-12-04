"""Animation contracts against the installed Aseprite API, plus artifact validation."""

from test_advanced import run_lua


def test_frames_tags_atomic_undo_and_links(tmp_path):
    run_lua(
        tmp_path,
        """
local d=api.execute('create_sprite',{width=8,height=8},nil,nil);local s=app.sprite
api.execute('draw',{pixels={{0,0,'#ff0000ff'}}},s.id,nil)
local a=api.execute('edit_animation',{operations={
 {kind='duplicate_frame',frame=1},
 {kind='create_frame',frame=3},
 {kind='set_duration',frame=2,duration_ms=170},
 {kind='set_tag',name='walk',from_frame=1,to_frame=3,direction='ping_pong',repeats=0}
}},s.id,nil)
assert(#a.frames==3 and a.frames[2].duration_ms==170)
assert(a.tags[1].direction=='ping_pong' and a.tags[1].to_frame==3)
assert(s.layers[1]:cel(2) and s.layers[1]:cel(2).image:getPixel(0,0)==app.pixelColor.rgba(255,0,0,255))
local rev=a.revision
s.tags[1].name='changed'
assert(api.execute('get_animation',{},s.id,nil).revision>rev,'tag changes must invalidate revision')
local ok=pcall(function() api.execute('edit_animation',{operations={
 {kind='set_duration',frame=1,duration_ms=333},{kind='delete_frame',frame=99}
}},s.id,nil) end)
assert(not ok and math.floor(s.frames[1].duration*1000+0.5)==100,'transaction rollback')
api.execute('edit_animation',{operations={{kind='delete_tag',name='changed'}}},s.id,nil)
assert(#s.tags==0)
api.execute('undo',{},s.id,nil);assert(#s.tags==1)
api.execute('edit_animation',{operations={{kind='delete_frame',frame=3},{kind='delete_frame',frame=2}}},s.id,nil)
ok=pcall(function() api.execute('edit_animation',{operations={{kind='delete_frame',frame=1}}},s.id,nil) end)
assert(not ok and #s.frames==1)
""",
    )


def test_artifact_timing_layout_and_no_clobber(tmp_path):
    from PIL import Image

    from aseprite_mcp.animation import build_artifacts, playback
    from aseprite_mcp.storage import Workspace

    assert playback([1, 2, 3], "ping_pong") == [1, 2, 3, 2]
    assert playback([1, 2, 3], "ping_pong_reverse") == [3, 2, 1, 2]
    frames = [Image.new("RGBA", (4, 3), (i * 30, 0, 0, 255)) for i in range(8)]
    metadata = {
        "frames": [{"frame": i + 1, "duration_ms": 100 + i * 10} for i in range(8)],
        "tags": [],
    }
    files, manifest = build_artifacts(frames, metadata, "unity", columns=3)
    assert manifest["frames"][3]["rect"] == {"x": 0, "y": 3, "w": 4, "h": 3}
    assert manifest["frames"][0]["unity_rect"]["y"] == 6
    assert manifest["frames"][0]["pivot"] == {"x": 0.5, "y": 0.5}
    storage = Workspace(tmp_path)
    target = storage.publish_bundle(files, "bundle")
    assert (target / "sheet.png").is_file() and (target / "manifest.json").is_file()
    import pytest

    with pytest.raises(FileExistsError):
        storage.publish_bundle({"sheet.png": b"bad"}, "bundle")
    assert (target / "sheet.png").read_bytes() == files["sheet.png"]
    files, _ = build_artifacts(frames, metadata, "gif")
    from io import BytesIO

    with Image.open(BytesIO(files["animation.gif"])) as gif:
        assert gif.n_frames == 8 and gif.info["loop"] == 0
        for i in range(8):
            gif.seek(i)
            assert gif.info["duration"] == 100 + i * 10


def test_eight_live_frames_snapshot_and_native_tileset(tmp_path):
    import json

    from PIL import Image

    run_lua(
        tmp_path,
        """
local d=api.execute('create_sprite',{width=8,height=6},nil,nil);local s=app.sprite
local ops={}
for i=2,8 do ops[#ops+1]={kind='create_frame',frame=i} end
api.execute('edit_animation',{operations=ops},s.id,nil)
for i=1,8 do
 api.execute('draw',{frame=i,pixels={{i-1,2,string.format('#%02x0000ff',i*30)}}},s.id,nil)
 api.execute('edit_animation',{operations={{kind='set_duration',frame=i,duration_ms=70+i*10}}},s.id,nil)
end
api.execute('edit_animation',{operations={{kind='set_tag',name='cycle',from_frame=1,to_frame=8,direction='reverse'}}},s.id,nil)
local a=api.execute('animation_snapshot',{path=OUTPUT,from_frame=1.0,to_frame=8.0},s.id,nil)
assert(#a.files==8 and a.frames[8].duration_ms==150)
assert(a.tags[1].direction=='reverse')
local l=s.layers[1]
app.frame=s.frames[1];app.command.NewFrame{content='cellinked'}
assert(#api.execute('get_animation',{},s.id,nil).frames[1].linked_cels==1)
local ok,err=pcall(function() api.execute('draw',{frame=2,pixels={{0,0,'#ffffffff'}}},s.id,nil) end)
assert(not ok and tostring(err):find('LINKED_CEL'))
api.execute('create_sprite',{width=8,height=8},nil,nil);local ts=app.sprite
local tiles=ts:newTileset(Rectangle(0,0,4,4),3)
tiles:tile(1).image:drawPixel(0,0,app.pixelColor.rgba(255,0,0,255))
app.command.NewLayer{name='Tiles',tilemap=true,ask=false,gridBounds=Rectangle(0,0,4,4)}
app.layer.tileset=tiles
api.execute('export_tileset',{path=OUTPUT},ts.id,nil)
""".replace("OUTPUT", json.dumps(tmp_path.as_posix())),
    )
    for i in range(1, 9):
        with Image.open(tmp_path / f"{i}.png") as image:
            assert image.size == (8, 6)
            assert image.getpixel((i - 1, 2)) == (i * 30, 0, 0, 255)
            assert image.getpixel((0, 0))[3] == 0
    assert (tmp_path / "sheet.png").is_file()
    assert json.loads((tmp_path / "aseprite.json").read_text())


def test_animation_indices_locks_and_foreign_target(tmp_path):
    run_lua(
        tmp_path,
        """
api.execute('create_sprite',{width=4,height=4},nil,nil);local s=app.sprite
api.execute('edit_animation',{operations={{kind='create_frame',frame=2},{kind='create_frame',frame=3}}},s.id,nil)
api.execute('draw',{frame=2,pixels={{1,1,'#ffffffff'}}},s.id,nil)
api.execute('edit_animation',{operations={{kind='duplicate_frame',frame=2}}},s.id,nil)
assert(s.layers[1]:cel(3).image:getPixel(1,1)==app.pixelColor.rgba(255,255,255,255))
api.execute('edit_animation',{operations={{kind='create_frame',frame=1}}},s.id,nil)
assert(not s.layers[1]:cel(1) and s.layers[1]:cel(4),'indices must shift')
api.execute('set_active_frame',{frame=4},s.id,nil);assert(app.frame.frameNumber==4)
api.execute('create_sprite',{width=4,height=4},nil,nil);local other=app.sprite
api.execute('edit_animation',{operations={{kind='set_duration',frame=4,duration_ms=200}}},s.id,nil)
assert(app.sprite==other and app.frame.frameNumber==1)
local ok=pcall(function() api.execute('set_active_frame',{frame=99},s.id,nil) end)
assert(not ok and app.sprite==other,'invalid frame must not change active document')
s.layers[1].isEditable=false
ok=pcall(function() api.execute('edit_animation',{operations={{kind='delete_frame',frame=1}}},s.id,nil) end)
assert(not ok and #s.frames==5 and app.sprite==other)
""",
    )


def test_transparent_gif_and_comparison():
    from io import BytesIO

    import pytest
    from PIL import Image

    from aseprite_mcp.animation import AnimationEdit, build_artifacts, compare

    a = Image.new("RGBA", (2, 1), (255, 0, 0, 0))
    b = Image.new("RGBA", (2, 1), (0, 255, 0, 0))
    b.putpixel((1, 0), (0, 0, 255, 255))
    _, stats = compare([a, b])
    assert stats == {"changed_pixels": 1, "alpha_changed_pixels": 1, "bounds": [1, 0, 2, 1]}
    meta = {
        "frames": [{"frame": 1, "duration_ms": 17}, {"frame": 2, "duration_ms": 99}],
        "tags": [],
    }
    files, manifest = build_artifacts([a, b], meta, "gif", direction="reverse")
    assert manifest["playback"] == [2, 1] and manifest["gif_durations_ms"] == [90, 10]
    with Image.open(BytesIO(files["animation.gif"])) as gif:
        assert gif.convert("RGBA").getpixel((0, 0))[3] == 0
        assert gif.convert("RGBA").getpixel((1, 0)) == (0, 0, 255, 255)
        gif.seek(1)
        assert gif.convert("RGBA").getpixel((1, 0))[3] == 0
    with pytest.raises(ValueError):
        AnimationEdit(kind="set_tag", name="bad", from_frame=8, to_frame=1)
    with pytest.raises(ValueError):
        AnimationEdit(kind="set_duration")
    with pytest.raises(ValueError):
        AnimationEdit(kind="set_duration", duration_ms=65536)


def test_tileset_rejects_unattached_and_multiple_sets(tmp_path):
    import json

    run_lua(
        tmp_path,
        """
api.execute('create_sprite',{width=8,height=8},nil,nil);local s=app.sprite
s:newTileset(Rectangle(0,0,4,4),2)
local ok=pcall(function() api.execute('export_tileset',{path=OUTPUT},s.id,nil) end)
assert(not ok,'unattached tilesets must fail explicitly')
app.command.NewLayer{name='A',tilemap=true,ask=false,gridBounds=Rectangle(0,0,4,4)}
app.command.NewLayer{name='B',tilemap=true,ask=false,gridBounds=Rectangle(0,0,4,4)}
ok=pcall(function() api.execute('export_tileset',{path=OUTPUT},s.id,nil) end)
assert(not ok,'multiple referenced tilesets must fail explicitly')
""".replace("OUTPUT", json.dumps(tmp_path.as_posix())),
    )


def test_tileset_edits_and_binding_invalidate_revision(tmp_path):
    import json

    run_lua(
        tmp_path,
        """
api.execute('create_sprite',{width=8,height=8},nil,nil);local s=app.sprite
local a=s:newTileset(Rectangle(0,0,4,4),2)
local b=s:newTileset(Rectangle(0,0,4,4),2)
app.command.NewLayer{name='Tiles',tilemap=true,ask=false,gridBounds=Rectangle(0,0,4,4)}
local layer=app.layer;layer.tileset=a
local revision=api.execute('get_animation',{},s.id,nil).revision
local im=a:tile(1).image:clone();im:drawPixel(0,0,app.pixelColor.rgba(255,0,0,255))
app.transaction(function() a:tile(1).image=im end)
local current=api.execute('get_animation',{},s.id,nil).revision
assert(current>revision,'tile pixels must invalidate revision')
local ok,err=pcall(function() api.execute('export_tileset',{path=OUTPUT},s.id,revision) end)
assert(not ok and tostring(err):find('STATE_CONFLICT'),'stale tile export must fail before writing')
api.execute('undo',{},s.id,current)
assert(a:tile(1).image:getPixel(0,0)==0,'Undo tile image')
revision=api.execute('get_animation',{},s.id,nil).revision
app.transaction(function() layer.tileset=b end)
assert(api.execute('get_animation',{},s.id,nil).revision>revision,'tileset binding must invalidate revision')
""".replace("OUTPUT", json.dumps(tmp_path.as_posix())),
    )
