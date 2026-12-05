-- Original implementation. Only allowlisted operations; no code evaluation.
local M = {}
local folder=debug.getinfo(1,'S').source:sub(2):match('^(.*[/\\])')
local H=dofile(folder .. 'document.lua')
local advanced=dofile(folder .. 'advanced.lua')(H)
local palettes=dofile(folder .. 'palette_ops.lua')(H)
local revisions = {}
local function fail(message) error(message, 0) end
local function integer(v, lo, hi)
  if type(v) ~= 'number' or v % 1 ~= 0 or v < lo or v > hi then fail('INVALID_ARGUMENT') end
  return v
end
local function sprite(id)
  for _, s in ipairs(app.sprites) do if s.id == id then return s end end
  fail('NO_DOCUMENT')
end
local function describe(s)
  local layers, fingerprint = {}, {s.width,s.height,#s.frames,tostring(s.colorMode),s.transparentColor}
  fingerprint[#fingerprint+1]='tilesets:'..#s.tilesets
  for ti=1,#s.tilesets do
    local tiles=s.tilesets[ti]
    fingerprint[#fingerprint+1]=table.concat({'tileset',ti,tiles.name,tiles.baseIndex,#tiles},':')
    for i=0,#tiles-1 do
      local im=tiles:tile(i).image
      fingerprint[#fingerprint+1]=table.concat({i,im.id,im.version,im.width,im.height},':')
    end
  end
  local function visit(list,expose)
  for i,l in ipairs(list) do
    if expose then layers[#layers+1]={index=i,name=l.name,visible=l.isVisible,raster=not l.isGroup and not l.isTilemap and not l.isReference} end
    fingerprint[#fingerprint+1]=tostring(l.uuid) .. l.name .. tostring(l.isVisible) .. tostring(l.isEditable) .. tostring(l.opacity) .. tostring(l.blendMode) .. tostring(l.stackIndex) .. tostring(l.isBackground)
    if l.isTilemap then
      for ti=1,#s.tilesets do
        if s.tilesets[ti]==l.tileset then fingerprint[#fingerprint+1]='binding:'..ti;break end
      end
    end
    if l.isGroup then visit(l.layers,false) else
    for _,c in ipairs(l.cels) do
      fingerprint[#fingerprint+1]=table.concat({c.frameNumber,c.image.id,c.image.version,c.position.x,c.position.y,c.opacity,c.zIndex}, ':')
    end
  end
  end
  end
  visit(s.layers,false)
  layers=H.tree(s.layers)
  local sb=s.selection.bounds
  if sb.width*sb.height>4194304 then fail('SELECTION_SIZE_LIMIT') end
  fingerprint[#fingerprint+1]=table.concat({sb.x,sb.y,sb.width,sb.height},':')
  local bits={}
  for y=sb.y,sb.y+sb.height-1 do
    local byte,n=0,0
    for x=sb.x,sb.x+sb.width-1 do
      byte=byte*2+(s.selection:contains(x,y) and 1 or 0);n=n+1
      if n==8 then bits[#bits+1]=string.char(byte);byte=0;n=0 end
    end
    if n>0 then bits[#bits+1]=string.char(byte) end
  end
  fingerprint[#fingerprint+1]=table.concat(bits)
  for i=1,#s.frames do fingerprint[#fingerprint+1]=s.frames[i].duration end
  for _,t in ipairs(s.tags) do
    fingerprint[#fingerprint+1]=table.concat({t.name,t.fromFrame.frameNumber,t.toFrame.frameNumber,tostring(t.aniDir),t.repeats},':')
  end
  for pi=1,#s.palettes do
    local p=s.palettes[pi]
    for i=0,#p-1 do fingerprint[#fingerprint+1]=p:getColor(i).rgbaPixel end
  end
  local key=table.concat(fingerprint,'|')
  local old=revisions[s.id]
  if not old then old={key=key,n=0}; revisions[s.id]=old
  elseif old.key ~= key then old.key=key;old.n=old.n+1 end
  return {id=s.id,width=s.width,height=s.height,filename=s.filename,modified=s.isModified,
          revision=old.n,frames=#s.frames,layers=layers,color_mode=tostring(s.colorMode)}
end
local handlers = {}
handlers.draw_compact=dofile(folder .. 'compact.lua')(H,describe)
local animation=dofile(folder .. 'animation.lua')(H,describe)
local visual=dofile(folder .. 'visual.lua')(H,describe,animation)
handlers.visual_state=visual.state
handlers.visual_preview=visual.preview
handlers.checkpoint_snapshot=visual.checkpoint
handlers.restore_checkpoint=visual.restore
handlers.get_animation=function(a,s) return animation.get(s) end
handlers.edit_animation=animation.edit
handlers.animation_snapshot=animation.snapshot
handlers.export_tileset=animation.tileset
handlers.set_active_frame=function(a,s)
  local frame=integer(a.frame,1,#s.frames)
  app.sprite=s;app.frame=s.frames[frame];return animation.get(s)
end
handlers.ping=function() return {version=tostring(app.version),api_version=app.apiVersion,ui=app.isUIAvailable} end
handlers.get_editor_state=function()
  local sprites={}
  for _,s in ipairs(app.sprites) do sprites[#sprites+1]=describe(s) end
  return {sprites=sprites,active_id=app.sprite and app.sprite.id or 0}
end
handlers.create_sprite=function(a)
  local w,h=integer(a.width,1,2048),integer(a.height,1,2048)
  local modes={rgb=ColorMode.RGB,indexed=ColorMode.INDEXED,grayscale=ColorMode.GRAYSCALE}
  local mode=modes[a.color_mode or 'rgb'];if not mode then fail('UNSUPPORTED_COLOR_MODE') end
  local colors=a.palette
  if mode==ColorMode.INDEXED and not colors then colors={'#00000000','#000000ff','#ffffffff'} end
  local p
  if colors then
    integer(#colors,mode==ColorMode.INDEXED and 2 or 1,256)
    p=Palette(#colors)
    for i,h in ipairs(colors) do local r,g,b,alpha=H.parse(h);p:setColor(i-1,Color{r=r,g=g,b=b,a=alpha}) end
    if mode==ColorMode.INDEXED and p:getColor(0).alpha~=0 then fail('INDEX_ZERO_MUST_BE_TRANSPARENT') end
  end
  local s=Sprite(w,h,mode)
  if p then app.transaction('MCP initial palette',function() s:setPalette(p) end) end
  return describe(s)
end
handlers.set_active_sprite=function(a,s) app.sprite=s; return describe(s) end
handlers.open_sprite=function(a) local s=app.open(a.path); if not s then fail('OPEN_FAILED') end; return describe(s) end
handlers.close_sprite=function(a,s)
  if s.isModified then fail('UNSAVED_DOCUMENT: save a copy before closing') end
  s:close();return {closed=true}
end
handlers.save_copy=function(a,s)
  if app.fs.isFile(a.path) then fail('FILE_EXISTS') end
  s:saveCopyAs(a.path);return {saved=true,document=describe(s)}
end
handlers.preview=function(a,s)
  local frame=integer(a.frame or 1,1,#s.frames)
  local img=Image(s.width,s.height,ColorMode.RGB)
  img:drawSprite(s,frame)
  img:saveAs(a.path)
  return {width=s.width,height=s.height,frame=frame,revision=describe(s).revision}
end
handlers.get_palette=function(a,s) return palettes.get(s) end
handlers.extract_palette=function(a,s) return palettes.extract(s,a.max_colors) end
handlers.get_pixel_data=function(a,s)
  local l=H.layer(s,a);if not l.isImage or l.isTilemap then fail('UNSUPPORTED_LAYER') end
  local image=H.capture(s,l,a);local rows={}
  for y=0,image.height-1 do
    local row={}
    for x=0,image.width-1 do local v=image:getPixel(x,y);local pc=app.pixelColor
      row[#row+1]=H.hex(pc.rgbaR(v),pc.rgbaG(v),pc.rgbaB(v),pc.rgbaA(v))
    end
    rows[#rows+1]=row
  end
  return {rows=rows,width=image.width,height=image.height,revision=describe(s).revision}
end
handlers.draw=function(a,s)
  local frame=integer(a.frame or 1,1,#s.frames)
  local layer=H.layer(s,a)
  H.editable(s,layer,true)
  if #a.pixels > 262144 then fail('PIXEL_LIMIT') end
  local parsed={}
  for _,p in ipairs(a.pixels) do
    local x,y=integer(p[1],0,s.width-1),integer(p[2],0,s.height-1)
    if type(p[3])~='string' or not p[3]:match('^#%x%x%x%x%x%x%x%x$') then fail('INVALID_COLOR') end
    local h=p[3]
    if not a.respect_selection or s.selection:contains(x,y) then parsed[#parsed+1]={x,y,H.encode(s,h)} end
  end
  local cel=layer:cel(frame)
  if cel then
    for _,other in ipairs(layer.cels) do
      if other.frameNumber~=frame and other.image.id==cel.image.id then fail('LINKED_CEL_UNSUPPORTED') end
    end
  end
  local ox,oy=0,0
  local w,h=s.width,s.height
  if cel then
    ox=math.min(0,cel.position.x);oy=math.min(0,cel.position.y)
    w=math.max(w,cel.position.x+cel.image.width)-ox
    h=math.max(h,cel.position.y+cel.image.height)-oy
  end
  if w*h>4194304 then fail('CEL_SIZE_LIMIT') end
  local img=H.image(s,w,h)
  if cel then img:drawImage(cel.image,Point(cel.position.x-ox,cel.position.y-oy),255,BlendMode.SRC) end
  for _,p in ipairs(parsed) do img:drawPixel(p[1]-ox,p[2]-oy,p[3]) end
  app.transaction('MCP draw',function()
    if cel then cel.image=img;cel.position=Point(ox,oy)
    else s:newCel(layer,frame,img,Point(0,0)) end
  end)
  app.refresh()
  return {pixels=#parsed,document=describe(s)}
end
handlers.edit=function(a,s)
  if #a.operations<1 or #a.operations>128 then fail('EDIT_LIMIT') end
  local original=Selection();original:add(s.selection)
  local original_clipboard=H.clipboard
  local ok,err=pcall(function() app.transaction('MCP edits',function()
    for _,op in ipairs(a.operations) do
      local kind=op.kind
      if kind=='reduce_colors' then
        palettes.reduce(s,op)
      elseif advanced(s,op) then
        -- Advanced operations share this transaction and private clipboard checkpoint.
      elseif kind=='create_layer' or kind=='create_group' then
        local l=kind=='create_group' and s:newGroup() or s:newLayer()
        l.name=op.name or 'MCP Layer'
        if op.parent_id or op.parent then
          local p=op.parent_id and H.find(s,op.parent_id) or s.layers[integer(op.parent,1,#s.layers)]
          if not p or not p.isGroup then fail('INVALID_PARENT') end
          H.editable(s,p,false);l.parent=p
        end
      elseif kind=='update_layer' or kind=='delete_layer' then
        local l=H.layer(s,op);H.editable(s,l,false)
        local parent=op.parent_id and H.find(s,op.parent_id) or (op.parent and s.layers[integer(op.parent,1,#s.layers)] or nil)
        if kind=='delete_layer' then
          H.subtree_editable(s,l)
          if l.parent==s and #s.layers<=1 then fail('LAST_LAYER') end
          s:deleteLayer(l)
        else
          if op.name then l.name=op.name end
          if op.opacity then if l.isGroup then fail('GROUP_OPACITY_UNSUPPORTED') end;l.opacity=integer(op.opacity,0,255) end
          if op.visible~=nil then l.isVisible=op.visible end
          if op.stack_index then l.stackIndex=integer(op.stack_index,1,#l.parent.layers) end
          if op.blend then
            local modes={NORMAL=true,MULTIPLY=true,SCREEN=true,OVERLAY=true,DARKEN=true,LIGHTEN=true}
            if not modes[op.blend] or l.isGroup then fail('UNSUPPORTED_BLEND') end
            l.blendMode=BlendMode[op.blend]
          end
          if op.parent or op.parent_id then
            if not parent or not parent.isGroup or parent==l then fail('INVALID_PARENT') end
            H.editable(s,parent,false)
            l.parent=parent
          end
        end
      elseif kind=='set_palette' then
        palettes.set(s,op.colors)
      elseif kind=='select' or kind=='deselect' then
        if kind=='deselect' then s.selection:deselect()
        else
          local x,y=integer(op.x,0,s.width-1),integer(op.y,0,s.height-1)
          local w,h=integer(op.width,1,s.width-x),integer(op.height,1,s.height-y)
          s.selection:select(Rectangle(x,y,w,h))
        end
      elseif kind=='flood_fill' or kind=='replace_color' then
        local layer=H.layer(s,op);H.editable(s,layer,true)
        local cel=layer:cel(integer(op.frame or 1,1,#s.frames))
        if not cel then fail('NO_CEL') end
        for _,c in ipairs(layer.cels) do if c.frameNumber~=cel.frameNumber and c.image.id==cel.image.id then fail('LINKED_CEL_UNSUPPORTED') end end
        local x,y=integer(op.x,0,s.width-1),integer(op.y,0,s.height-1)
        local w,h=integer(op.width,1,s.width-x),integer(op.height,1,s.height-y)
        if w*h>262144 then fail('PIXEL_LIMIT') end
        local ox=math.min(0,cel.position.x);local oy=math.min(0,cel.position.y)
        local iw=math.max(s.width,cel.position.x+cel.image.width)-ox
        local ih=math.max(s.height,cel.position.y+cel.image.height)-oy
        if iw*ih>4194304 then fail('CEL_SIZE_LIMIT') end
        local img=H.image(s,iw,ih);img:drawImage(cel.image,Point(cel.position.x-ox,cel.position.y-oy),255,BlendMode.SRC)
        local source=img:clone()
        if kind=='replace_color' then
          local from,to=H.hex(H.parse(op.source_color)),H.encode(s,op.color)
          for py=y,y+h-1 do for px=x,x+w-1 do
            if H.pixel_hex(s,source:getPixel(px-ox,py-oy))==from and (not op.respect_selection or s.selection:contains(px,py)) then img:drawPixel(px-ox,py-oy,to) end
          end end
        elseif kind=='flood_fill' then
          H.consume(w*h*384)
          local from,to=source:getPixel(x-ox,y-oy),H.encode(s,op.color)
          local queue={{x,y}};local head=1;local seen={}
          while head<=#queue do
            local p=queue[head];head=head+1
            local px,py=p[1],p[2]
            local key=py*s.width+px
            if not seen[key] and px>=x and py>=y and px<x+w and py<y+h and (not op.respect_selection or s.selection:contains(px,py)) then
              seen[key]=true
              if source:getPixel(px-ox,py-oy)==from then
                img:drawPixel(px-ox,py-oy,to)
                queue[#queue+1]={px-1,py};queue[#queue+1]={px+1,py}
                queue[#queue+1]={px,py-1};queue[#queue+1]={px,py+1}
              end
            end
          end
        end
        cel.image=img;cel.position=Point(ox,oy)
      else fail('UNKNOWN_EDIT') end
    end
  end) end)
  if not ok then s.selection=original;H.clipboard=original_clipboard;error(err,0) end
  app.refresh();return describe(s)
end
handlers.undo=function(a,s) app.sprite=s;app.command.Undo();return describe(s) end
handlers.redo=function(a,s) app.sprite=s;app.command.Redo();return describe(s) end
function M.execute(op,args,target,revision)
  local handler=handlers[op]
  if not handler then fail('UNKNOWN_OPERATION') end
  local s=nil
  if target then
    s=sprite(target)
    if revision ~= nil and describe(s).revision ~= revision then fail('STATE_CONFLICT') end
  elseif op~='ping' and op~='get_editor_state' and op~='create_sprite' and op~='open_sprite' and op~='restore_checkpoint' then fail('TARGET_REQUIRED') end
  if s and (op=='edit' or op=='draw' or op=='draw_compact' or op=='edit_animation' or op=='export_tileset') then
    local active=app.sprite
    app.sprite=s
    H.spent=0
    local ok,result=pcall(function() return handler(args,s) end)
    H.spent=nil
    app.sprite=active
    if not ok then error(result,0) end
    return result
  end
  return handler(args,s)
end
return M
