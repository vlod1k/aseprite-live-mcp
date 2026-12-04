-- Original implementation. Only allowlisted operations; no code evaluation.
local M = {}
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
  local layers, fingerprint = {}, {s.width,s.height,#s.frames}
  local function visit(list,expose)
  for i,l in ipairs(list) do
    if expose then layers[#layers+1]={index=i,name=l.name,visible=l.isVisible,raster=not l.isGroup and not l.isTilemap and not l.isReference} end
    fingerprint[#fingerprint+1]=l.name .. tostring(l.isVisible) .. tostring(l.opacity) .. tostring(l.blendMode) .. tostring(l.stackIndex)
    if l.isGroup then visit(l.layers,false) else
    for _,c in ipairs(l.cels) do
      fingerprint[#fingerprint+1]=table.concat({c.frameNumber,c.image.id,c.image.version,c.position.x,c.position.y,c.opacity,c.zIndex}, ':')
    end
  end
  end
  end
  visit(s.layers,true)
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
handlers.ping=function() return {version=tostring(app.version),api_version=app.apiVersion,ui=app.isUIAvailable} end
handlers.get_editor_state=function()
  local sprites={}
  for _,s in ipairs(app.sprites) do sprites[#sprites+1]=describe(s) end
  return {sprites=sprites,active_id=app.sprite and app.sprite.id or 0}
end
handlers.create_sprite=function(a)
  local w,h=integer(a.width,1,2048),integer(a.height,1,2048)
  return describe(Sprite(w,h,ColorMode.RGB))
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
handlers.draw=function(a,s)
  if s.colorMode ~= ColorMode.RGB then fail('UNSUPPORTED_COLOR_MODE: RGB required') end
  local li=integer(a.layer or 1,1,#s.layers)
  local frame=integer(a.frame or 1,1,#s.frames)
  local layer=s.layers[li]
  if layer.isGroup or layer.isTilemap or layer.isReference or not layer.isEditable then fail('UNSUPPORTED_LAYER') end
  if #a.pixels > 262144 then fail('PIXEL_LIMIT') end
  local parsed={}
  for _,p in ipairs(a.pixels) do
    local x,y=integer(p[1],0,s.width-1),integer(p[2],0,s.height-1)
    if type(p[3])~='string' or not p[3]:match('^#%x%x%x%x%x%x%x%x$') then fail('INVALID_COLOR') end
    local h=p[3]
    parsed[#parsed+1]={x,y,app.pixelColor.rgba(tonumber(h:sub(2,3),16),tonumber(h:sub(4,5),16),tonumber(h:sub(6,7),16),tonumber(h:sub(8,9),16))}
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
  local img=Image(w,h,ColorMode.RGB)
  if cel then img:drawImage(cel.image,Point(cel.position.x-ox,cel.position.y-oy)) end
  for _,p in ipairs(parsed) do img:drawPixel(p[1]-ox,p[2]-oy,p[3]) end
  app.transaction('MCP draw',function()
    if cel then cel.image=img;cel.position=Point(ox,oy)
    else s:newCel(layer,frame,img,Point(0,0)) end
  end)
  app.refresh()
  return {pixels=#parsed,document=describe(s)}
end
handlers.edit=function(a,s)
  if s.colorMode~=ColorMode.RGB then fail('UNSUPPORTED_COLOR_MODE') end
  if #a.operations<1 or #a.operations>128 then fail('EDIT_LIMIT') end
  local function rgba(h)
    if type(h)~='string' or not h:match('^#%x%x%x%x%x%x%x%x$') then fail('INVALID_COLOR') end
    return Color{r=tonumber(h:sub(2,3),16),g=tonumber(h:sub(4,5),16),b=tonumber(h:sub(6,7),16),a=tonumber(h:sub(8,9),16)}
  end
  local original=Selection();original:add(s.selection)
  local ok,err=pcall(function() app.transaction('MCP edits',function()
    for _,op in ipairs(a.operations) do
      local kind=op.kind
      if kind=='create_layer' or kind=='create_group' then
        local l=kind=='create_group' and s:newGroup() or s:newLayer()
        l.name=op.name or 'MCP Layer'
      elseif kind=='update_layer' or kind=='delete_layer' then
        local l=s.layers[integer(op.layer or 1,1,#s.layers)]
        local parent=op.parent and s.layers[integer(op.parent,1,#s.layers)] or nil
        if kind=='delete_layer' then
          if #s.layers<=1 then fail('LAST_LAYER') end
          s:deleteLayer(l)
        else
          if op.name then l.name=op.name end
          if op.opacity then if l.isGroup then fail('GROUP_OPACITY_UNSUPPORTED') end;l.opacity=integer(op.opacity,0,255) end
          if op.visible~=nil then l.isVisible=op.visible end
          if op.stack_index then l.stackIndex=integer(op.stack_index,1,#s.layers) end
          if op.blend then
            local modes={NORMAL=true,MULTIPLY=true,SCREEN=true,OVERLAY=true,DARKEN=true,LIGHTEN=true}
            if not modes[op.blend] or l.isGroup then fail('UNSUPPORTED_BLEND') end
            l.blendMode=BlendMode[op.blend]
          end
          if op.parent then
            if not parent.isGroup or parent==l then fail('INVALID_PARENT') end
            l.parent=parent
          end
        end
      elseif kind=='set_palette' then
        integer(#op.colors,1,256)
        local p=Palette(#op.colors)
        for i,h in ipairs(op.colors) do p:setColor(i-1,rgba(h)) end
        s:setPalette(p)
      elseif kind=='select' or kind=='deselect' then
        if kind=='deselect' then s.selection:deselect()
        else
          local x,y=integer(op.x,0,s.width-1),integer(op.y,0,s.height-1)
          local w,h=integer(op.width,1,s.width-x),integer(op.height,1,s.height-y)
          s.selection:select(Rectangle(x,y,w,h))
        end
      elseif kind=='transform' or kind=='flood_fill' or kind=='replace_color' then
        local layer=s.layers[integer(op.layer or 1,1,#s.layers)]
        if layer.isGroup or layer.isTilemap or layer.isReference or not layer.isEditable then fail('UNSUPPORTED_LAYER') end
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
        local img=Image(iw,ih,ColorMode.RGB);img:drawImage(cel.image,Point(cel.position.x-ox,cel.position.y-oy))
        local source=img:clone()
        if kind=='replace_color' then
          local from,to=rgba(op.source_color).rgbaPixel,rgba(op.color).rgbaPixel
          for py=y,y+h-1 do for px=x,x+w-1 do
            if source:getPixel(px-ox,py-oy)==from then img:drawPixel(px-ox,py-oy,to) end
          end end
        elseif kind=='flood_fill' then
          local from,to=source:getPixel(x-ox,y-oy),rgba(op.color).rgbaPixel
          local queue={{x,y}};local head=1;local seen={}
          while head<=#queue do
            local p=queue[head];head=head+1
            local px,py=p[1],p[2]
            local key=py*s.width+px
            if not seen[key] and px>=x and py>=y and px<x+w and py<y+h then
              seen[key]=true
              if source:getPixel(px-ox,py-oy)==from then
                img:drawPixel(px-ox,py-oy,to)
                queue[#queue+1]={px-1,py};queue[#queue+1]={px+1,py}
                queue[#queue+1]={px,py-1};queue[#queue+1]={px,py+1}
              end
            end
          end
        else
        if (op.mode=='rotate_cw' or op.mode=='rotate_ccw') and w~=h then fail('ROTATION_REQUIRES_SQUARE') end
        for py=0,h-1 do for px=0,w-1 do
          local sx,sy
          if op.mode=='flip_horizontal' then sx=w-1-px;sy=py
          elseif op.mode=='flip_vertical' then sx=px;sy=h-1-py
          elseif op.mode=='rotate_cw' then sx=py;sy=w-1-px
          elseif op.mode=='rotate_ccw' then sx=h-1-py;sy=px
          else fail('INVALID_TRANSFORM') end
          img:drawPixel(x+px-ox,y+py-oy,source:getPixel(x+sx-ox,y+sy-oy))
        end end
        end
        cel.image=img;cel.position=Point(ox,oy)
      else fail('UNKNOWN_EDIT') end
    end
  end) end)
  if not ok then s.selection=original;error(err,0) end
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
  elseif op~='ping' and op~='get_editor_state' and op~='create_sprite' and op~='open_sprite' then fail('TARGET_REQUIRED') end
  if s and (op=='edit' or op=='draw') then
    local active=app.sprite
    app.sprite=s
    local ok,result=pcall(function() return handler(args,s) end)
    app.sprite=active
    if not ok then error(result,0) end
    return result
  end
  return handler(args,s)
end
return M
