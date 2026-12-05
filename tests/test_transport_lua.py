from pathlib import Path

from test_advanced import run_lua


def test_native_session_cache_dedup_ttl_and_eviction_cannot_reexecute(tmp_path):
    module = Path("extension/transport.lua").resolve().as_posix()
    run_lua(
        tmp_path,
        f'''local factory=dofile("{module}")
local now,n=1000,0
local q=factory{{session='s',clock=function() return now end,ttl=5,max_entries=2,execute=function(req) n=n+1;return {{n=n}} end}}
q:welcome('client')
local function req(id,seq,delta) return {{id=id,sequence=seq,client_id='client',protocol=2,session_id='s',operation='draw',args={{delta=delta or 1}},expires_at=now+10}} end
local one=req('one',1)
assert(q:receive(json.encode(one))==nil);assert(q:receive(json.encode(one))==nil)
assert(json.decode(q:tick()).result.n==1 and n==1)
assert(json.decode(q:receive(json.encode(one))).result.n==1 and n==1)
assert(json.decode(q:receive(json.encode(req('one',1,99)))).error=='REQUEST_ID_CONFLICT' and n==1)
local a=req('collision',2);a.args={{a='x|string:b|string:y'}}
q:receive(json.encode(a));q:tick()
local b=req('collision',2);b.args={{a='x',b='y'}}
assert(json.decode(q:receive(json.encode(b))).error=='REQUEST_ID_CONFLICT','canonical collision')
for i=3,4 do assert(q:receive(json.encode(req('r'..i,i)))==nil);q:tick() end
assert(json.decode(q:receive(json.encode(one))).error=='REQUEST_EXPIRED_OR_EVICTED' and n==4)
now=1006
assert(json.decode(q:receive(json.encode(req('r4',4)))).error=='REQUEST_EXPIRED_OR_EVICTED' and n==4)
local expired=req('expired',5);expired.expires_at=1005
q:receive(json.encode(expired));assert(json.decode(q:tick()).error=='EXPIRED_REQUEST' and n==4)
q:receive(json.encode(req('old-stream',6)));q:welcome('new-client')
assert(json.decode(q:tick()).error=='CLIENT_STREAM_CHANGED' and n==4)
''',
    )


def test_socket_generation_connects_once_and_ignores_stale_callbacks(tmp_path):
    folder = Path("extension").resolve().as_posix()
    run_lua(
        tmp_path,
        f"""
local actual=dofile;local clock=1000;os.time=function() return clock end
local sockets={{}};local timer
WebSocket=function(options)
 local socket={{options=options,connects=0}}
 function socket:connect() self.connects=self.connects+1 end
 function socket:close() self.closed=true end
 function socket:sendText(text) self.last=text end
 sockets[#sockets+1]=socket;return socket
end
Timer=function(options) timer=options;return {{start=function() end,stop=function() end}} end
dofile=function(path)
 if path:find('config.lua',1,true) then return {{root='C:/test',token=string.rep('a',64),port=1}} end
 if path:find('operations.lua',1,true) then return {{execute=function() return {{}} end}} end
 return actual(path)
end
actual('{folder}/main.lua');init{{path='{folder}'}}
timer.ontick();timer.ontick()
assert(#sockets==1 and sockets[1].connects==1,'connect called repeatedly before OPEN')
sockets[1].options.onreceive(WebSocketMessageType.OPEN,'')
sockets[1].options.onreceive(WebSocketMessageType.CLOSE,'')
clock=1004;timer.ontick()
assert(#sockets==1 and sockets[1].connects==1,'manual reconnect competed with native reconnect')
sockets[1].options.onreceive(WebSocketMessageType.OPEN,'')
exit()
local last=sockets[1].last
sockets[1].options.onreceive(WebSocketMessageType.OPEN,'')
assert(sockets[1].last==last and sockets[1].closed,'late callback after exit')
""",
    )


def test_native_corrupt_input_and_queue_limits_never_execute(tmp_path):
    module = Path("extension/transport.lua").resolve().as_posix()
    run_lua(
        tmp_path,
        f"""
local n=0
local q=dofile('{module}'){{session='s',execute=function() n=n+1;return {{}} end}}
q:receive('{{"ok":true,"protocol":2,"client_id":"c"}}')
for _,raw in ipairs({{'invalid','[]','null',string.rep('[',100)..string.rep(']',100),string.rep('x',4194305)}}) do assert(q:receive(raw)==nil) end
assert(q:tick()==nil and n==0)
for i=1,65 do
 local raw=json.encode{{id='r'..i,sequence=i,protocol=2,session_id='s',client_id='c',operation='draw',args={{}},expires_at=os.time()+10}}
 local result=q:receive(raw)
 if i<=64 then assert(not result) else assert(json.decode(result).error=='QUEUE_LIMIT') end
end
assert(q:status().pending==64 and n==0)
""",
    )


def test_retired_client_cannot_resurrect_evicted_request(tmp_path):
    module = Path("extension/transport.lua").resolve().as_posix()
    run_lua(
        tmp_path,
        f"""
local n=0
local q=dofile('{module}'){{session='s',max_entries=1,max_clients=2,execute=function() n=n+1;return {{}} end}}
assert(q:welcome('a'))
local function request(id,seq) return json.encode{{id=id,sequence=seq,protocol=2,client_id='a',session_id='s',operation='draw',args={{}},expires_at=os.time()+10}} end
q:receive(request('one',1));q:tick();q:receive(request('two',2));q:tick()
assert(n==2);assert(q:welcome('b'));assert(not q:welcome('a'),'retired client resurrected')
assert(json.decode(q:receive(request('one',1))).ok==false and n==2)
assert(not q:welcome('c'),'client quota must preserve tombstones')
""",
    )


def test_native_modal_callback_cannot_reenter_execution(tmp_path):
    module = Path("extension/transport.lua").resolve().as_posix()
    run_lua(
        tmp_path,
        f"""
local n=0;local q
q=dofile('{module}'){{session='s',execute=function(r)
 n=n+1
 assert(q:tick()==nil,'nested UI loop executed a second operation')
 return {{n=n}}
end}}
q:welcome('c')
for i=1,2 do q:receive(json.encode{{id='r'..i,sequence=i,protocol=2,session_id='s',client_id='c',operation='draw',args={{}},expires_at=os.time()+10}}) end
assert(json.decode(q:tick()).result.n==1 and n==1)
assert(json.decode(q:tick()).result.n==2 and n==2)
""",
    )
