-- Bounded stream protocol: exact canonical equality, no custom cryptographic hash.
return function(o)
  local T={queue={},pending={},cache={},order={},bytes=0,pending_bytes=0,high_water=0,client_id=nil,clients={},client_count=0}
  local clock=o.clock or os.time
  local max_entries,ttl,max_bytes=o.max_entries or 256,o.ttl or 600,o.max_cache_bytes or 16777216
  local function plain(v,depth)
    if depth>32 then error('JSON_DEPTH_LIMIT',0) end
    if type(v)~='table' and type(v)~='userdata' then return v end
    -- Native JSON null has nil length; both object and array have a length.
    if type(v)=='userdata' and #v==nil then return nil end
    local out={}
    -- Objects expose pairs; arrays expose ipairs only in Aseprite 1.3.18.6.
    for k,x in pairs(v) do out[k]=plain(x,depth+1) end
    for i,x in ipairs(v) do out[i]=plain(x,depth+1) end
    return out
  end
  local function canonical(v)
    if type(v)~='table' then local s=type(v)..':'..tostring(v);return #s..':'..s end
    local keys={};for k in pairs(v) do keys[#keys+1]=k end
    table.sort(keys,function(a,b) return tostring(a)<tostring(b) end)
    local parts={'{'};for _,k in ipairs(keys) do parts[#parts+1]=canonical(k);parts[#parts+1]=canonical(v[k]) end
    parts[#parts+1]='}';return table.concat(parts,'|')
  end
  local function depth_ok(raw)
    local depth,quoted,escape=0,false,false
    for i=1,#raw do local c=raw:sub(i,i)
      if quoted then
        if escape then escape=false elseif c=='\\' then escape=true elseif c=='"' then quoted=false end
      elseif c=='"' then quoted=true
      elseif c=='{' or c=='[' then depth=depth+1;if depth>32 then return false end
      elseif c=='}' or c==']' then depth=depth-1 end
    end
    return true
  end
  local function reply(id,message) return json.encode{id=id,ok=false,error=message} end
  function T:prune()
    while #self.order>0 do
      local key=self.order[1];local e=self.cache[key]
      if #self.order<=max_entries and self.bytes<=max_bytes and clock()-e.time<ttl then break end
      self.bytes=self.bytes-e.bytes;self.cache[key]=nil;table.remove(self.order,1)
    end
  end
  function T:welcome(client)
    if type(client)~='string' or #client<1 or #client>64 then return false end
    if self.client_id==client then return true end
    -- Retired streams never reopen after their request cache was evicted.
    -- Preserve bounded tombstones rather than forgetting and reexecuting IDs.
    if self.clients[client] or self.client_count>=(o.max_clients or 256) then return false end
    self.clients[client]=true;self.client_count=self.client_count+1
    self.client_id=client;self.high_water=0;return true
  end
  function T:receive(raw)
    if type(raw)~='string' or #raw>4194304 or not depth_ok(raw) then return nil end
    local ok,r=pcall(function() return plain(json.decode(raw),0) end)
    if not ok or type(r)~='table' then return nil end
    if r.ok==true and r.protocol==2 and r.client_id then
      if self:welcome(r.client_id) then return nil,'welcome' end
      return nil
    end
    if type(r.id)~='string' or #r.id<1 or #r.id>64 then return nil end
    if r.protocol~=2 or r.session_id~=o.session or r.client_id~=self.client_id or not self.client_id then return reply(r.id,'INVALID_SESSION_OR_PROTOCOL') end
    if type(r.sequence)~='number' or r.sequence%1~=0 or r.sequence<1 or r.sequence>9007199254740991 or type(r.operation)~='string' or #r.operation>64 or type(r.args)~='table' or type(r.expires_at)~='number' then return reply(r.id,'INVALID_REQUEST') end
    self:prune();local key=r.client_id..':'..r.id
    local fingerprint=canonical{operation=r.operation,args=r.args,target=r.target,revision=r.revision}
    local prior=self.cache[key] or self.pending[key]
    if prior then
      if prior.sequence~=r.sequence or prior.fingerprint~=fingerprint then return reply(r.id,'REQUEST_ID_CONFLICT') end
      return prior.encoded
    end
    if r.sequence<=self.high_water then return reply(r.id,'REQUEST_EXPIRED_OR_EVICTED') end
    if #self.queue>=64 or self.pending_bytes+#raw>4194304 then return reply(r.id,'QUEUE_LIMIT') end
    self.high_water=r.sequence
    local e={request=r,key=key,sequence=r.sequence,fingerprint=fingerprint,request_bytes=#raw}
    self.pending_bytes=self.pending_bytes+#raw
    self.pending[key]=e;self.queue[#self.queue+1]=e;return nil
  end
  function T:tick()
    if self.busy then return nil end
    self:prune();local e=table.remove(self.queue,1);if not e then return nil end;local r=e.request
    self.busy=true
    self.pending_bytes=self.pending_bytes-e.request_bytes
    local ok,result=pcall(function()
      if r.client_id~=self.client_id then error('CLIENT_STREAM_CHANGED',0) end
      if clock()>r.expires_at then error('EXPIRED_REQUEST',0) end
      if r.operation=='request_status' then
        local found=self.cache[tostring(r.args.client_id or r.client_id)..':'..tostring(r.args.request_id)]
        return found and {found=true,response=plain(json.decode(found.encoded),0)} or {found=false}
      end
      return o.execute(r)
    end)
    local response={id=r.id,ok=ok};if ok then response.result=result else response.error=tostring(result):sub(1,2000) end
    local encoded_ok,encoded=pcall(json.encode,response)
    if not encoded_ok or #encoded>4194304 then encoded=reply(r.id,'RESULT_SERIALIZATION_LIMIT') end
    e.request=nil;e.encoded=encoded;e.time=clock();e.bytes=#encoded+#e.fingerprint
    self.pending[e.key]=nil;self.cache[e.key]=e;self.order[#self.order+1]=e.key;self.bytes=self.bytes+e.bytes;self:prune()
    self.busy=false;return encoded
  end
  function T:status() return {pending=#self.queue,cached=#self.order,cache_bytes=self.bytes,high_water=self.high_water,ttl_seconds=ttl} end
  return T
end
