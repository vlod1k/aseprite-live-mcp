-- Shared bounded document access; all pixels use the document's native format.
local H={clipboard=nil}
function H.fail(message) error(message,0) end
function H.integer(v,lo,hi)
  if type(v)~='number' or v%1~=0 or v<lo or v>hi then H.fail('INVALID_ARGUMENT') end
  return v
end
function H.find(s,id,list)
  for _,l in ipairs(list or s.layers) do
    if tostring(l.uuid)==id then return l end
    if l.isGroup then local found=H.find(s,id,l.layers);if found then return found end end
  end
end
function H.tree(list)
  local out={}
  for i,l in ipairs(list) do
    local item={index=i,layer_id=tostring(l.uuid),name=l.name,visible=l.isVisible,editable=l.isEditable,
                raster=l.isImage and not l.isTilemap and not l.isReference,opacity=l.opacity,blend=tostring(l.blendMode)}
    if l.isGroup then item.children=H.tree(l.layers) end
    out[#out+1]=item
  end
  return out
end
function H.layer(s,a)
  if a.layer_id then
    local l=H.find(s,a.layer_id);if not l then H.fail('NO_LAYER') end;return l
  end
  return s.layers[H.integer(a.layer or 1,1,#s.layers)]
end
function H.editable(s,l,raster)
  local p=l
  while p~=s do if not p.isEditable then H.fail('LOCKED_LAYER') end;p=p.parent end
  if raster and (l.isGroup or l.isReference or l.isTilemap or l.isBackground) then H.fail('UNSUPPORTED_LAYER') end
end
function H.subtree_editable(s,l)
  H.editable(s,l,false)
  if l.isGroup then for _,child in ipairs(l.layers) do H.subtree_editable(s,child) end end
end
function H.consume(bytes)
  if H.spent then
    H.spent=H.spent+bytes
    if H.spent>256*1024*1024 then H.fail('BATCH_MEMORY_LIMIT') end
  end
end
function H.parse(h)
  if type(h)~='string' or not h:match('^#%x%x%x%x%x%x%x%x$') then H.fail('INVALID_COLOR') end
  return tonumber(h:sub(2,3),16),tonumber(h:sub(4,5),16),tonumber(h:sub(6,7),16),tonumber(h:sub(8,9),16)
end
function H.hex(r,g,b,a) return string.format('#%02x%02x%02x%02x',r,g,b,a) end
function H.palette(s)
  if #s.palettes~=1 then H.fail('ANIMATED_PALETTE_UNSUPPORTED') end
  return s.palettes[1]
end
function H.decode(s,v,background)
  local pc=app.pixelColor
  if s.colorMode==ColorMode.INDEXED then
    if v==s.transparentColor and not background then return 0,0,0,0 end
    local p=H.palette(s)
    if v>=#p then H.fail('INVALID_PALETTE_INDEX') end
    local c=p:getColor(v);return c.red,c.green,c.blue,c.alpha
  elseif s.colorMode==ColorMode.GRAYSCALE then
    local g=pc.grayaV(v);return g,g,g,pc.grayaA(v)
  end
  return pc.rgbaR(v),pc.rgbaG(v),pc.rgbaB(v),pc.rgbaA(v)
end
function H.encode(s,h)
  local r,g,b,a=H.parse(h)
  if s.colorMode==ColorMode.RGB then return app.pixelColor.rgba(r,g,b,a) end
  if s.colorMode==ColorMode.GRAYSCALE then return app.pixelColor.graya(math.floor(.2126*r+.7152*g+.0722*b+.5),a) end
  if s.colorMode~=ColorMode.INDEXED then H.fail('UNSUPPORTED_COLOR_MODE') end
  if a==0 then return s.transparentColor end
  local p=H.palette(s);local best,score=nil,math.huge
  for i=0,#p-1 do
    local c=p:getColor(i)
    if i~=s.transparentColor and c.alpha>0 then
      local d=(r-c.red)^2+(g-c.green)^2+(b-c.blue)^2+2*(a-c.alpha)^2
      if d<score then score=d;best=i end
    end
  end
  if not best then H.fail('NO_VISIBLE_PALETTE_COLOR') end
  return best
end
function H.pixel_hex(s,v) return H.hex(H.decode(s,v)) end
function H.image(s,w,h)
  if w*h>4194304 then H.fail('CEL_SIZE_LIMIT') end
  H.consume(w*h*8)
  local im=Image(w,h,s.colorMode)
  if s.colorMode==ColorMode.INDEXED then im:clear(s.transparentColor) end
  return im
end
function H.canvas(s,l,frame)
  H.editable(s,l,true)
  local cel=l:cel(H.integer(frame or 1,1,#s.frames))
  if cel then
    for _,other in ipairs(l.cels) do
      if other.frameNumber~=cel.frameNumber and other.image.id==cel.image.id then H.fail('LINKED_CEL_UNSUPPORTED') end
    end
  end
  local ox,oy=0,0;local w,h=s.width,s.height
  if cel then
    ox=math.min(0,cel.position.x);oy=math.min(0,cel.position.y)
    w=math.max(w,cel.position.x+cel.image.width)-ox;h=math.max(h,cel.position.y+cel.image.height)-oy
  end
  local im=H.image(s,w,h)
  if cel then im:drawImage(cel.image,Point(cel.position.x-ox,cel.position.y-oy),255,BlendMode.SRC) end
  return im,cel,ox,oy
end
function H.assign(s,l,frame,im,cel,ox,oy)
  if cel then cel.image=im;cel.position=Point(ox,oy)
  else s:newCel(l,frame or 1,im,Point(ox,oy)) end
end
function H.bounds(s,a)
  local x,y=H.integer(a.x or 0,0,s.width-1),H.integer(a.y or 0,0,s.height-1)
  local w,h=H.integer(a.width or 1,1,s.width-x),H.integer(a.height or 1,1,s.height-y)
  if w*h>262144 then H.fail('PIXEL_LIMIT') end
  return x,y,w,h
end
function H.capture(s,l,a)
  local x,y,w,h=H.bounds(s,a)
  local cel=l:cel(H.integer(a.frame or 1,1,#s.frames))
  local image=Image(w,h,ColorMode.RGB)
  H.consume(w*h*8)
  local mask=a.respect_selection and {} or nil
  for py=0,h-1 do for px=0,w-1 do
    local ax,ay=x+px,y+py
    if mask then mask[py*w+px+1]=s.selection:contains(ax,ay) end
    if cel and ax>=cel.position.x and ay>=cel.position.y and ax<cel.position.x+cel.image.width and ay<cel.position.y+cel.image.height
       and (not a.respect_selection or s.selection:contains(ax,ay)) then
      local r,g,b,alpha=H.decode(s,cel.image:getPixel(ax-cel.position.x,ay-cel.position.y),l.isBackground)
      image:drawPixel(px,py,app.pixelColor.rgba(r,g,b,alpha))
    end
  end end
  return image,mask
end
return H
