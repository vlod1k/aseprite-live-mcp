return function(H)
  local function paste(s,op,image,mask,source_mask_only)
    local l=H.layer(s,op)
    local x,y=H.integer(op.dx or op.x or 0,0,s.width-1),H.integer(op.dy or op.y or 0,0,s.height-1)
    if x+image.width>s.width or y+image.height>s.height then H.fail('PASTE_OUTSIDE_CANVAS') end
    local im,cel,ox,oy=H.canvas(s,l,op.frame)
    for py=0,image.height-1 do for px=0,image.width-1 do
      if (not mask or mask[py*image.width+px+1]) and (source_mask_only or not op.respect_selection or s.selection:contains(x+px,y+py)) then
        local v=image:getPixel(px,py);local pc=app.pixelColor
        im:drawPixel(x+px-ox,y+py-oy,H.encode(s,H.hex(pc.rgbaR(v),pc.rgbaG(v),pc.rgbaB(v),pc.rgbaA(v))))
      end
    end end
    H.assign(s,l,op.frame,im,cel,ox,oy)
  end
  local function duplicate(s,source,parent)
    H.editable(s,source,false)
    local copy=source.isGroup and s:newGroup() or s:newLayer()
    copy.parent=parent;copy.name=source.name;copy.isVisible=source.isVisible
    if source.isGroup then
      for _,child in ipairs(source.layers) do duplicate(s,child,copy) end
    else
      H.editable(s,source,true)
      copy.opacity=source.opacity;copy.blendMode=source.blendMode
      for _,c in ipairs(source.cels) do
        H.consume(c.image.width*c.image.height*8)
        local cel=s:newCel(copy,c.frameNumber,c.image:clone(),c.position)
        cel.opacity=c.opacity;cel.zIndex=c.zIndex
      end
    end
    return copy
  end
  return function(s,op)
    local k=op.kind
    if k=='copy' then
      local l=H.layer(s,op);if not l.isImage or l.isTilemap then H.fail('UNSUPPORTED_LAYER') end
      local im,mask=H.capture(s,l,op);H.clipboard={image=im,mask=mask}
    elseif k=='paste' then
      if not H.clipboard then H.fail('EMPTY_CLIPBOARD') end
      paste(s,op,H.clipboard.image,H.clipboard.mask)
    elseif k=='scale' or k=='move' then
      local l=H.layer(s,op);local source,mask=H.capture(s,l,op)
      local x,y,w,h=H.bounds(s,op)
      local out=source
      if k=='scale' then
        local tw,th=H.integer(op.target_width,1,2048),H.integer(op.target_height,1,2048)
        if tw*th>262144 then H.fail('PIXEL_LIMIT') end
        out=Image(tw,th,ColorMode.RGB)
        local scaled_mask=mask and {} or nil
        for py=0,th-1 do for px=0,tw-1 do
          local sx,sy=math.floor(px*w/tw),math.floor(py*h/th)
          out:drawPixel(px,py,source:getPixel(sx,sy))
          if scaled_mask then scaled_mask[py*tw+px+1]=mask[sy*w+sx+1] end
        end end
        mask=scaled_mask
      end
      local im,cel,ox,oy=H.canvas(s,l,op.frame)
      local clear=H.encode(s,'#00000000')
      for py=y,y+h-1 do for px=x,x+w-1 do
        if not op.respect_selection or s.selection:contains(px,py) then im:drawPixel(px-ox,py-oy,clear) end
      end end
      H.assign(s,l,op.frame,im,cel,ox,oy)
      paste(s,op,out,mask,true)
    elseif k=='transform' then
      local l=H.layer(s,op);local x,y,w,h=H.bounds(s,op)
      local im,cel,ox,oy=H.canvas(s,l,op.frame);local source=im:clone()
      local nw,nh=w,h
      if op.mode=='rotate_cw' or op.mode=='rotate_ccw' then nw=h;nh=w end
      if x+nw>s.width or y+nh>s.height then H.fail('TRANSFORM_OUTSIDE_CANVAS') end
      local clear=H.encode(s,'#00000000')
      for py=0,h-1 do for px=0,w-1 do
        if not op.respect_selection or s.selection:contains(x+px,y+py) then im:drawPixel(x+px-ox,y+py-oy,clear) end
      end end
      for py=0,nh-1 do for px=0,nw-1 do
        local sx,sy
        if op.mode=='flip_horizontal' then sx=w-1-px;sy=py
        elseif op.mode=='flip_vertical' then sx=px;sy=h-1-py
        elseif op.mode=='rotate_cw' then sx=py;sy=h-1-px
        elseif op.mode=='rotate_ccw' then sx=w-1-py;sy=px
        else H.fail('INVALID_TRANSFORM') end
        if not op.respect_selection or s.selection:contains(x+sx,y+sy) then im:drawPixel(x+px-ox,y+py-oy,source:getPixel(x+sx-ox,y+sy-oy)) end
      end end
      H.assign(s,l,op.frame,im,cel,ox,oy)
    elseif k=='duplicate_layer' then
      local l=H.layer(s,op);local cp=duplicate(s,l,l.parent);cp.stackIndex=l.stackIndex+1
      if op.name then cp.name=op.name end
    elseif k=='merge_down' then
      local l=H.layer(s,op);H.editable(s,l,true)
      if l.stackIndex<=1 then H.fail('NO_LAYER_BELOW') end
      H.editable(s,l.parent.layers[l.stackIndex-1],true)
      local old=app.layer;app.layer=l
      app.command.MergeDownLayer()
      if old and old~=l then app.layer=old end
    elseif k=='select_mask' then
      local rows=op.rows;local width=#rows[1]
      if #rows*width>262144 then H.fail('MASK_LIMIT') end
      H.integer(op.x or 0,0,s.width-width);H.integer(op.y or 0,0,s.height-#rows)
      local mask=Selection()
      for y,row in ipairs(rows) do
        if #row~=width or row:find('[^x%.]') then H.fail('INVALID_MASK') end
        for x=1,width do if row:sub(x,x)=='x' then
          H.integer((op.x or 0)+x-1,0,s.width-1);H.integer((op.y or 0)+y-1,0,s.height-1)
          mask:add(Rectangle((op.x or 0)+x-1,(op.y or 0)+y-1,1,1))
        end end
      end
      s.selection=mask
    elseif k=='move_selection' then
      local mask=Selection();mask:add(s.selection)
      mask.origin=Point(H.integer(op.dx,0,s.width-1),H.integer(op.dy,0,s.height-1))
      local b=mask.bounds;if b.x+b.width>s.width or b.y+b.height>s.height then H.fail('SELECTION_OUTSIDE_CANVAS') end
      s.selection=mask
    elseif k=='outline' or k=='shade' or k=='mirror' then
      local l=H.layer(s,op);local x,y,w,h=H.bounds(s,op)
      local im,cel,ox,oy=H.canvas(s,l,op.frame);local source=im:clone()
      local function alpha(ax,ay)
        if ax<0 or ay<0 or ax>=source.width or ay>=source.height then return 0 end
        local _,_,_,a=H.decode(s,source:getPixel(ax,ay));return a
      end
      local ramp={}
      if k=='shade' then
        H.integer(#op.colors,2,256)
        for _,h in ipairs(op.colors) do ramp[#ramp+1]=H.encode(s,h) end
        if op.direction~='left' and op.direction~='right' and op.direction~='up' and op.direction~='down' then H.fail('INVALID_DIRECTION') end
      end
      for py=0,h-1 do for px=0,w-1 do
        local ax,ay=x+px-ox,y+py-oy
        if not op.respect_selection or s.selection:contains(x+px,y+py) then
          if k=='outline' and alpha(ax,ay)==0 and (alpha(ax-1,ay)>0 or alpha(ax+1,ay)>0 or alpha(ax,ay-1)>0 or alpha(ax,ay+1)>0) then
            im:drawPixel(ax,ay,H.encode(s,op.color))
          elseif k=='shade' and alpha(ax,ay)>0 then
            local f=px/math.max(1,w-1)
            if op.direction=='left' then f=1-f elseif op.direction=='up' then f=1-py/math.max(1,h-1) elseif op.direction=='down' then f=py/math.max(1,h-1) end
            im:drawPixel(ax,ay,ramp[math.floor(f*(#ramp-1)+.5)+1])
          elseif k=='mirror' then
            if op.axis=='horizontal' then
              im:drawPixel(ax,ay,source:getPixel(x+math.min(px,w-1-px)-ox,ay))
            elseif op.axis=='vertical' then
              im:drawPixel(ax,ay,source:getPixel(ax,y+math.min(py,h-1-py)-oy))
            else H.fail('INVALID_AXIS') end
          end
        end
      end end
      H.assign(s,l,op.frame,im,cel,ox,oy)
    elseif k=='remap_colors' then
      if op.respect_selection then H.fail('GLOBAL_REMAP_SELECTION_UNSUPPORTED') end
      local mapping={}
      for from,to in pairs(op.mapping) do mapping[H.hex(H.parse(from))]=H.encode(s,to) end
      local snapshots,seen={},{}
      local function visit(list)
        for _,l in ipairs(list) do
          if l.isGroup then visit(l.layers) else
            H.editable(s,l,true)
            for _,cel in ipairs(l.cels) do
              if not seen[cel.image.id] then
                seen[cel.image.id]=true
                if cel.image.width*cel.image.height>262144 then H.fail('PIXEL_LIMIT') end
                H.consume(cel.image.width*cel.image.height*8)
                snapshots[#snapshots+1]={cel=cel,image=cel.image:clone()}
              end
            end
          end
        end
      end
      visit(s.layers)
      for _,snapshot in ipairs(snapshots) do
        for it in snapshot.image:pixels() do local v=mapping[H.pixel_hex(s,it())];if v then it(v) end end
        snapshot.cel.image=snapshot.image
      end
    else return false end
    return true
  end
end
