return function(H)
  local P={}
  local function walk(list,out)
    out=out or {}
    for _,l in ipairs(list) do if l.isGroup then walk(l.layers,out) else out[#out+1]=l end end
    return out
  end
  function P.get(s)
    local colors={};local p=H.palette(s)
    for i=0,#p-1 do local c=p:getColor(i);colors[#colors+1]=H.hex(c.red,c.green,c.blue,c.alpha) end
    return {colors=colors,transparent_index=s.transparentColor}
  end
  function P.set(s,colors)
    H.integer(#colors,1,256)
    local p=Palette(#colors)
    for i,h in ipairs(colors) do local r,g,b,a=H.parse(h);p:setColor(i-1,Color{r=r,g=g,b=b,a=a}) end
    if s.colorMode==ColorMode.INDEXED then
      H.palette(s)
      if s.transparentColor>=#colors then H.fail('PALETTE_TRANSPARENCY_MISMATCH') end
      local budget=0
      for _,l in ipairs(walk(s.layers)) do
        H.editable(s,l,true)
        for _,cel in ipairs(l.cels) do
          budget=budget+cel.image.width*cel.image.height;if budget>1048576 then H.fail('PIXEL_LIMIT') end
          for it in cel.image:pixels() do if it()>=#colors then H.fail('PALETTE_INDEX_WOULD_BE_LOST') end end
        end
      end
    end
    s:setPalette(p)
  end
  function P.extract(s,max_colors)
    max_colors=H.integer(max_colors or 32,1,256)
    local histogram={};local budget=0
    for _,l in ipairs(walk(s.layers)) do
      if l.isTilemap or l.isReference then H.fail('UNSUPPORTED_LAYER') end
      for _,cel in ipairs(l.cels) do
        budget=budget+cel.image.width*cel.image.height
        if budget>1048576 then H.fail('PIXEL_LIMIT') end
        for it in cel.image:pixels() do
          local r,g,b,a=H.decode(s,it(),l.isBackground);local h=H.hex(r,g,b,a)
          histogram[h]=(histogram[h] or 0)+1
        end
      end
    end
    local sorted={};for h,count in pairs(histogram) do sorted[#sorted+1]={color=h,count=count} end
    table.sort(sorted,function(a,b) if a.count==b.count then return a.color<b.color end;return a.count>b.count end)
    local colors,counts={},{}
    for i=1,math.min(max_colors,#sorted) do colors[i]=sorted[i].color;counts[i]=sorted[i].count end
    return {colors=colors,counts=counts,unique_colors=#sorted,truncated=#sorted>max_colors,sampled_pixels=budget}
  end
  function P.reduce(s,op)
    if op.respect_selection then H.fail('GLOBAL_REDUCE_SELECTION_UNSUPPORTED') end
    local colors=op.colors;H.integer(#colors,2,256)
    local parsed={}
    for _,h in ipairs(colors) do local r,g,b,a=H.parse(h);parsed[#parsed+1]={r,g,b,a} end
    if s.colorMode==ColorMode.INDEXED then
      if s.transparentColor>=#colors or parsed[s.transparentColor+1][4]~=0 then H.fail('PALETTE_TRANSPARENCY_MISMATCH') end
    end
    local any=false;for _,p in ipairs(parsed) do if p[4]>0 then any=true end end
    if not any then H.fail('NO_VISIBLE_PALETTE_COLOR') end
    local snapshots={};local budget=0
    for _,l in ipairs(walk(s.layers)) do
      H.editable(s,l,true)
      for _,cel in ipairs(l.cels) do
        budget=budget+cel.image.width*cel.image.height;if budget>1048576 then H.fail('PIXEL_LIMIT') end
        H.consume(cel.image.width*cel.image.height*128)
        local pixels={}
        for it in cel.image:pixels() do pixels[#pixels+1]={H.decode(s,it())} end
        snapshots[#snapshots+1]={cel=cel,width=cel.image.width,height=cel.image.height,pixels=pixels}
      end
    end
    local palette=Palette(#colors)
    for i,p in ipairs(parsed) do palette:setColor(i-1,Color{r=p[1],g=p[2],b=p[3],a=p[4]}) end
    s:setPalette(palette)
    for _,snapshot in ipairs(snapshots) do
      local im=H.image(s,snapshot.width,snapshot.height)
      for i,p in ipairs(snapshot.pixels) do
        local h='#00000000'
        if p[4]>0 then
          local score,best=math.huge,1
          for j,q in ipairs(parsed) do
            if q[4]>0 then
              local d=(p[1]-q[1])^2+(p[2]-q[2])^2+(p[3]-q[3])^2+2*(p[4]-q[4])^2
              if d<score then score=d;best=j end
            end
          end
          h=colors[best]
        end
        im:drawPixel((i-1)%im.width,math.floor((i-1)/im.width),H.encode(s,h))
      end
      snapshot.cel.image=im
    end
  end
  return P
end
