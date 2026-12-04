-- Explicit, bounded animation operations; frame wrappers never survive an insertion.
return function(H,describe)
  local A={}
  local function fail(s) error(s,0) end
  local function integer(v,lo,hi) return H.integer(v,lo,hi) end
  local dirs={forward=AniDir.FORWARD,reverse=AniDir.REVERSE,ping_pong=AniDir.PING_PONG,ping_pong_reverse=AniDir.PING_PONG_REVERSE}
  local function tag(s,name)
    local found
    for _,t in ipairs(s.tags) do if t.name==name then if found then fail('AMBIGUOUS_TAG') end;found=t end end
    return found
  end
  function A.get(s)
    local frames,tags={},{}
    for i,f in ipairs(s.frames) do
      local links={}
      local function visit(layers)
        for _,l in ipairs(layers) do
          if l.isGroup then visit(l.layers) else
            local c=l:cel(i)
            if c then for _,other in ipairs(l.cels) do
              if other.frameNumber~=i and other.image.id==c.image.id then
                links[#links+1]={layer_id=tostring(l.uuid),frame=other.frameNumber}
              end
            end end
          end
        end
      end
      visit(s.layers)
      frames[#frames+1]={frame=i,duration_ms=math.floor(f.duration*1000+0.5),linked_cels=links}
    end
    for _,t in ipairs(s.tags) do
      local direction
      for k,v in pairs(dirs) do if v==t.aniDir then direction=k end end
      tags[#tags+1]={name=t.name,from_frame=t.fromFrame.frameNumber,to_frame=t.toFrame.frameNumber,direction=direction,repeats=t.repeats}
    end
    return {frames=frames,tags=tags,active_frame=app.sprite==s and app.frame.frameNumber or nil,revision=describe(s).revision,width=s.width,height=s.height}
  end
  function A.edit(a,s)
    integer(#a.operations,1,128)
    app.transaction('MCP animation',function()
      for _,o in ipairs(a.operations) do
        local k=o.kind
        if k=='create_frame' or k=='duplicate_frame' or k=='delete_frame' then
          for _,l in ipairs(s.layers) do H.subtree_editable(s,l) end
          if k=='delete_frame' then
            if #s.frames<=1 then fail('LAST_FRAME') end
            s:deleteFrame(s.frames[integer(o.frame,1,#s.frames)])
          else
            if #s.frames>=256 then fail('FRAME_LIMIT') end
            if k=='create_frame' then s:newEmptyFrame(integer(o.frame,1,#s.frames+1))
            else s:newFrame(s.frames[integer(o.frame,1,#s.frames)]) end
          end
        elseif k=='set_duration' then
          s.frames[integer(o.frame,1,#s.frames)].duration=integer(o.duration_ms,1,65535)/1000
        elseif k=='set_tag' or k=='delete_tag' then
          if type(o.name)~='string' or #o.name<1 or #o.name>128 then fail('INVALID_TAG_NAME') end
          local t=tag(s,o.name)
          if k=='delete_tag' then if not t then fail('NO_TAG') end;s:deleteTag(t)
          else
            local first,last=integer(o.from_frame,1,#s.frames),integer(o.to_frame,1,#s.frames)
            if first>last or not dirs[o.direction or 'forward'] then fail('INVALID_TAG_RANGE_OR_DIRECTION') end
            if t then
              -- Set endpoints in an order that never temporarily reverses the range.
              if first>t.toFrame.frameNumber then t.toFrame=s.frames[last];t.fromFrame=s.frames[first]
              else t.fromFrame=s.frames[first];t.toFrame=s.frames[last] end
            else t=s:newTag(first,last);t.name=o.name end
            t.aniDir=dirs[o.direction or 'forward'];t.repeats=integer(o.repeats or 0,0,65535)
          end
        else fail('UNKNOWN_ANIMATION_EDIT') end
      end
    end)
    app.refresh();return A.get(s)
  end
  function A.snapshot(a,s)
    local first,last=integer(a.from_frame or 1,1,#s.frames),integer(a.to_frame or #s.frames,1,#s.frames)
    if first>last then fail('INVALID_FRAME_RANGE') end
    if s.width*s.height*(last-first+1)>16777216 then fail('ANIMATION_PIXEL_LIMIT') end
    local result=A.get(s);result.files={}
    for i=first,last do
      local img=Image(s.width,s.height,ColorMode.RGB);img:drawSprite(s,i)
      local path=a.path..'/'..string.format('%d.png',i)
      if app.fs.isFile(path) then fail('FILE_EXISTS') end
      img:saveAs(path);result.files[#result.files+1]={frame=i,path=path}
    end
    return result
  end
  function A.tileset(a,s)
    if #s.tilesets==0 then fail('NO_TILESET') end
    local tiles
    local function visit(layers)
      for _,l in ipairs(layers) do
        if l.isGroup then visit(l.layers)
        elseif l.isTilemap then
          if tiles and tiles~=l.tileset then fail('MULTIPLE_TILESETS_UNSUPPORTED') end
          tiles=l.tileset
        end
      end
    end
    visit(s.layers)
    if not tiles then fail('NO_REFERENCED_TILESET') end
    local pixels,total_width=0,0
    for i=0,#tiles-1 do
      local im=tiles:tile(i).image
      pixels=pixels+im.width*im.height;total_width=total_width+im.width
      if pixels>16777216 or total_width>16384 or im.height>16384 then fail('TILESET_SIZE_LIMIT') end
    end
    if app.fs.isFile(a.path..'/sheet.png') or app.fs.isFile(a.path..'/aseprite.json') then fail('FILE_EXISTS') end
    app.command.ExportSpriteSheet{ui=false,recent=false,askOverwrite=true,
      type=SpriteSheetType.HORIZONTAL,textureFilename=a.path..'/sheet.png',
      dataFilename=a.path..'/aseprite.json',dataFormat=SpriteSheetDataFormat.JSON_ARRAY,
      fromTilesets=true,openGenerated=false,listTags=true,trim=false,ignoreEmpty=false,mergeDuplicates=false}
    if not app.fs.isFile(a.path..'/sheet.png') or not app.fs.isFile(a.path..'/aseprite.json') then fail('TILESET_EXPORT_FAILED') end
    return {revision=describe(s).revision}
  end
  return A
end
