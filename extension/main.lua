local ws,api,cfg,session,timer,engine
local connected=false
local handshaken=false
local generation,opens=0,0
local function connect_once()
  generation=generation+1
  local mine=generation
  local previous=ws;ws=nil
  if previous then pcall(function() previous:close() end) end
  connected=false;handshaken=false
  local candidate
  candidate=WebSocket{url='ws://127.0.0.1:'..cfg.port,deflate=false,minreconnectwait=1,maxreconnectwait=10,
    onreceive=function(kind,data,err)
      if mine~=generation then return end
      if kind==WebSocketMessageType.OPEN then
        connected=true;opens=opens+1
        candidate:sendText(json.encode{protocol=2,token=cfg.token,session_id=session})
      elseif kind==WebSocketMessageType.CLOSE then
        connected=false;handshaken=false
      elseif kind==WebSocketMessageType.TEXT then
        local response,event=engine:receive(data)
        if event=='welcome' then handshaken=true end
        if response then pcall(function() candidate:sendText(response) end) end
      end
    end}
  ws=candidate;candidate:connect()
end
function init(plugin)
  cfg=dofile(plugin.path..'/config.lua');api=dofile(plugin.path..'/operations.lua')
  session=tostring(os.time())..'-'..tostring(math.random(1,2147483647))
  engine=dofile(plugin.path..'/transport.lua'){
    session=session,execute=function(req)
      local args=req.args
      if args.path then
        if type(args.path)~='string' then error('PATH_DENIED',0) end
        local path=args.path:gsub('\\','/'):lower();local root=cfg.root:gsub('\\','/'):lower()..'/'
        if path:sub(1,#root)~=root or path:find('/%.%./') or path:find(':',3,true) then error('PATH_DENIED',0) end
      end
      local result=api.execute(req.operation,args,req.target,req.revision)
      if req.operation=='ping' then result.transport=engine:status();result.transport.socket_generations=generation;result.transport.opens=opens end
      return result
    end}
  timer=Timer{interval=.02,ontick=function()
    if not connected then
      return
    end
    if not handshaken then return end
    local encoded=engine:tick()
    if encoded then pcall(function() ws:sendText(encoded) end) end
  end}
  timer:start();connect_once()
end
function exit(plugin)
  generation=generation+1;connected=false
  if timer then timer:stop();timer=nil end
  if ws then ws:close();ws=nil end
end
