-- Compact wire representations, painted only into a detached native image.
return function(H,describe)
  return function(a,s)
    local frame=H.integer(a.frame or 1,1,#s.frames)
    local layer=H.layer(s,a)
    local im,cel,ox,oy=H.canvas(s,layer,frame)
    local count,budget=0,0
    local function paint(x,y,c)
      H.integer(x,0,s.width-1);H.integer(y,0,s.height-1)
      budget=budget+1;if budget>262144 then H.fail('PIXEL_LIMIT') end
      if not a.respect_selection or s.selection:contains(x,y) then
        im:drawPixel(x-ox,y-oy,c);count=count+1
      end
    end
    if a.rows then
      H.integer(#a.rows,1,262144)
      local width=utf8.len(a.rows[1]);H.integer(width,1,262144)
      if width*#a.rows>262144 then H.fail('PIXEL_LIMIT') end
      local palette={}
      for k,v in pairs(a.legend) do
        if utf8.len(k)~=1 or k=='.' then H.fail('INVALID_LEGEND') end
        palette[k]=H.encode(s,v)
      end
      local x,y=H.integer(a.x or 0,-9007199254740991,9007199254740991),H.integer(a.y or 0,-9007199254740991,9007199254740991)
      for row,line in ipairs(a.rows) do
        if utf8.len(line)~=width then H.fail('INVALID_GRID') end
        local column=0
        for _,code in utf8.codes(line) do
          local symbol=utf8.char(code)
          if symbol~='.' then
            local c=palette[symbol];if c==nil then H.fail('UNKNOWN_SYMBOL') end
            paint(x+column,y+row-1,c)
          elseif a.replace_transparent then paint(x+column,y+row-1,H.encode(s,'#00000000')) end
          column=column+1
        end
      end
    else
      H.integer(#a.operations,1,512)
      for _,op in ipairs(a.operations) do
        if op.kind~='runs' then H.fail('INVALID_COMPACT_OPERATION') end
        H.integer(#op.runs,0,4096)
        local c=H.encode(s,op.color)
        for _,run in ipairs(op.runs) do
          if #run~=3 then H.fail('INVALID_RUN') end
          local x,y,n=H.integer(run[1],0,s.width-1),H.integer(run[2],0,s.height-1),H.integer(run[3],1,s.width)
          if x+n>s.width or budget+n>262144 then H.fail('PIXEL_LIMIT_OR_BOUNDS') end
          for px=x,x+n-1 do paint(px,y,c) end
        end
      end
    end
    app.transaction('MCP compact draw',function() H.assign(s,layer,frame,im,cel,ox,oy) end)
    app.refresh()
    return {pixels=count,document=describe(s)}
  end
end
