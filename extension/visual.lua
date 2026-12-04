-- Readback and recovery operate on explicit documents, never on a user's source clone.
return function(H,describe,animation)
  local V={}
  local function path_to(layers,target,prefix)
    for i,l in ipairs(layers) do
      local p={table.unpack(prefix or {})};p[#p+1]=i
      if l==target then return p end
      if l.isGroup then local found=path_to(l.layers,target,p);if found then return found end end
    end
  end
  local function budget(s)
    local bytes=s.width*s.height*8
    local function visit(layers)
      for _,l in ipairs(layers) do
        if l.isGroup then visit(l.layers) else
          for _,c in ipairs(l.cels) do bytes=bytes+c.image.width*c.image.height*8 end
        end
      end
    end
    visit(s.layers)
    for ti=1,#s.tilesets do local ts=s.tilesets[ti];for i=0,#ts-1 do
      local im=ts:tile(i).image;bytes=bytes+im.width*im.height*8
    end end
    if bytes>268435456 then H.fail('SNAPSHOT_MEMORY_LIMIT') end
    return bytes
  end
  function V.state(a,s)
    local palettes={}
    for pi=1,#s.palettes do local p=s.palettes[pi]
      local colors={}
      for i=0,#p-1 do local c=p:getColor(i);colors[#colors+1]=H.hex(c.red,c.green,c.blue,c.alpha) end
      local f=p.frame
      palettes[#palettes+1]={frame=type(f)=='number' and f or f.frameNumber,colors=colors}
    end
    return {document=describe(s),animation=animation.get(s),palettes=palettes}
  end
  function V.preview(a,s)
    local f=H.integer(a.frame or 1,1,#s.frames)
    local c=a.crop or {x=0,y=0,width=s.width,height=s.height}
    local x,y=H.integer(c.x,0,s.width-1),H.integer(c.y,0,s.height-1)
    local w,h=H.integer(c.width,1,s.width-x),H.integer(c.height,1,s.height-y)
    if w*h>4194304 then H.fail('PREVIEW_PIXEL_LIMIT') end
    if app.fs.isFile(a.path) then H.fail('FILE_EXISTS') end
    local target=a.layer_id and H.find(s,a.layer_id) or nil
    if a.layer_id and not target then H.fail('NO_LAYER') end
    local old,oldframe,oldlayer=app.sprite,app.frame,app.layer
    local copy
    local ok,result=xpcall(function()
      local source=s
      if target then
        budget(s);local path=path_to(s.layers,target)
        copy=Sprite(s);source=copy
        local list=copy.layers
        for depth,index in ipairs(path) do
          for i,l in ipairs(list) do if i~=index then l.isVisible=false end end
          local chosen=list[index]
          if depth<#path then list=chosen.layers end
        end
      end
      local image=Image(w,h,ColorMode.RGB);image:drawSprite(source,f,Point(-x,-y));image:saveAs(a.path)
      return {revision=describe(s).revision,frame=f,crop={x=x,y=y,width=w,height=h},layer_id=a.layer_id}
    end,debug.traceback)
    if copy then copy:close() end
    app.sprite=old
    if old then if oldframe then app.frame=oldframe end;if oldlayer then app.layer=oldlayer end end
    if not ok then error(result,0) end
    return result
  end
  function V.checkpoint(a,s)
    local estimate=budget(s)
    if s.width*s.height>4194304 then H.fail('PREVIEW_PIXEL_LIMIT') end
    local b=s.selection.bounds
    if b.width*b.height>262144 then H.fail('CHECKPOINT_SELECTION_LIMIT') end
    local selection={x=b.x,y=b.y,width=b.width,height=b.height,rows={}}
    for y=b.y,b.y+b.height-1 do
      local row={};for x=b.x,b.x+b.width-1 do row[#row+1]=s.selection:contains(x,y) and 'x' or '.' end
      selection.rows[#selection.rows+1]=table.concat(row)
    end
    local active=app.sprite==s
    local frame=active and app.frame.frameNumber or 1
    local layer=active and app.layer or s.layers[1]
    local state=V.state({},s)
    state.selection=selection;state.active_frame=frame
    state.context_source=active and 'active_editor' or 'default_first_frame_layer'
    state.active_layer_path=path_to(s.layers,layer) or {1};state.estimated_native_bytes=estimate
    if app.fs.isFile(a.path..'/document.aseprite') or app.fs.isFile(a.path..'/preview.png') then H.fail('FILE_EXISTS') end
    s:saveCopyAs(a.path..'/document.aseprite')
    V.preview({path=a.path..'/preview.png',frame=frame},s)
    return state
  end
  function V.restore(a)
    local q=a.selection
    local w,h=H.integer(q.width,0,2048),H.integer(q.height,0,2048)
    H.integer(q.x,-32768,32767);H.integer(q.y,-32768,32767)
    if w*h>262144 or #q.rows~=h then H.fail('INVALID_SELECTION') end
    for _,row in ipairs(q.rows) do if #row~=w or row:find('[^x.]') then H.fail('INVALID_SELECTION') end end
    local old,loaded,copy=app.sprite,nil,nil
    local ok,result=pcall(function()
      loaded=app.open(a.path);if not loaded then H.fail('OPEN_FAILED') end
      budget(loaded);copy=Sprite(loaded);loaded:close();loaded=nil
      local frame=H.integer(a.active_frame,1,#copy.frames)
      local layers=copy.layers;local layer
      for _,i in ipairs(a.active_layer_path) do layer=layers[H.integer(i,1,#layers)];layers=layer.layers end
      local mask=Selection()
      for y,row in ipairs(q.rows) do
        local x=1
        while x<=w do
          if row:sub(x,x)=='x' then local first=x;repeat x=x+1 until x>w or row:sub(x,x)~='x'
            mask:add(Rectangle(q.x+first-1,q.y+y-1,x-first,1))
          else x=x+1 end
        end
      end
      copy.selection=mask;app.sprite=copy;app.frame=copy.frames[frame];if layer then app.layer=layer end
      return {document=describe(copy),active_frame=frame,selection_restored=true,undo_history_restored=false}
    end)
    if loaded then loaded:close() end
    if not ok then if copy then copy:close() end;app.sprite=old;error(result,0) end
    return result
  end
  return V
end
