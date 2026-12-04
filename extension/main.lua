local ws, api, cfg, session, timer
local queue={}
local connected=false
local last_attempt=0
local cache, order = {}, {}
local function plain(v)
  if type(v)~='table' and type(v)~='userdata' then return v end
  local out={}
  for k,x in pairs(v) do out[k]=plain(x) end
  if next(out)==nil then for i=1,#v do out[i]=plain(v[i]) end end
  return out
end
function init(plugin)
  cfg=dofile(plugin.path .. '/config.lua')
  api=dofile(plugin.path .. '/operations.lua')
  session=tostring(os.time()) .. '-' .. tostring(math.random(1,2147483647))
  ws=WebSocket{url='ws://127.0.0.1:' .. cfg.port,deflate=false,minreconnectwait=1,maxreconnectwait=10,
    onreceive=function(kind,data,err)
      if kind==WebSocketMessageType.OPEN then
        connected=true
        ws:sendText(json.encode{protocol=1,token=cfg.token,session_id=session})
      elseif kind==WebSocketMessageType.CLOSE then
        connected=false
      elseif kind==WebSocketMessageType.TEXT then
        local ok,req=pcall(function() return plain(json.decode(data)) end)
        if not ok or not req.id then return end
        if req.protocol~=1 or req.session_id~=session then return end
        if cache[req.id] then ws:sendText(cache[req.id]);return end
        queue[#queue+1]=req
      end
    end}
  timer=Timer{interval=0.02,ontick=function()
        if not connected then
          if os.time()-last_attempt>=3 then
            last_attempt=os.time()
            pcall(function() ws:connect() end)
          end
          return
        end
        local req=table.remove(queue,1)
        if not req then return end
        -- Execute on the editor timer, outside the WebSocket receive callback.
        local args=req.args or {}
        local result
        local ok
        ok,result=pcall(function()
          if req.expires_at and os.time()>req.expires_at then error('EXPIRED_REQUEST',0) end
          if req.operation=='request_status' then
            local encoded=cache[args.request_id]
            if encoded then return {found=true,response=plain(json.decode(encoded))} end
            return {found=false}
          end
          if args.path then
            local path=args.path:gsub('\\','/'):lower()
            local root=cfg.root:gsub('\\','/'):lower() .. '/'
            if path:sub(1,#root)~=root or path:find('/%.%./') or path:find(':',3,true) then error('PATH_DENIED',0) end
          end
          return api.execute(req.operation,args,req.target,req.revision)
        end)
        local response={id=req.id,ok=ok}
        if ok then response.result=result else response.error=tostring(result) end
        local encoded=json.encode(response)
        cache[req.id]=encoded;order[#order+1]=req.id
        if #order>256 then cache[table.remove(order,1)]=nil end
        pcall(function() ws:sendText(encoded) end)
    end}
  timer:start()
  ws:connect()
end
function exit(plugin)
  if timer then timer:stop();timer=nil end
  if ws then ws:close();ws=nil end
end
