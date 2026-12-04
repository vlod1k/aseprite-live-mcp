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
  return handler(args,s)
end
return M
