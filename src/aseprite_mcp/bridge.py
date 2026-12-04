"""One authenticated editor connection, serialized commands, no mutation retries."""

import asyncio
import hmac
import json
import logging
import re
import secrets
import time
import uuid

from mcp.server.mcpserver.exceptions import ToolError
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed


class BridgeError(ToolError):
    pass


class Bridge:
    def __init__(self, token: str, port: int = 9876, timeout: float = 10):
        self.token, self.port, self.timeout = token, port, timeout
        self.ws = None
        self.pending = {}
        self.lock = asyncio.Lock()
        self.session = None
        self.unresolved = set()
        self.completed = {}
        self.handles = {}
        self.native_handles = {}
        self.ready = asyncio.Event()

    @property
    def connected(self):
        return self.ws is not None

    async def __aenter__(self):
        self.listener = await serve(
            self.handle,
            "127.0.0.1",
            self.port,
            origins=[None, re.compile(r"ws://127\.0\.0\.1:[0-9]+")],
            max_size=4 * 1024 * 1024,
            ping_interval=20,
            ping_timeout=20,
        )
        self.port = self.listener.sockets[0].getsockname()[1]
        return self

    async def __aexit__(self, *exc):
        self.listener.close()
        await self.listener.wait_closed()

    async def handle(self, ws):
        try:
            hello = json.loads(await asyncio.wait_for(ws.recv(), 3))
            if (
                not isinstance(hello, dict)
                or hello.get("protocol") != 1
                or not isinstance(hello.get("token"), str)
                or not hmac.compare_digest(hello["token"], self.token)
                or not isinstance(hello.get("session_id"), str)
                or self.ws is not None
            ):
                await ws.close(1008, "Handshake rejected")
                return
            if self.session != hello["session_id"]:
                self.unresolved.clear()
            self.ws, self.session = ws, hello["session_id"]
            self.ready.set()
            await ws.send(json.dumps({"ok": True, "protocol": 1}))
            async for raw in ws:
                response = json.loads(raw)
                if not isinstance(response, dict):
                    raise TypeError("Invalid response")
                future = self.pending.get(response.get("id"))
                request_id = response.get("id")
                if isinstance(request_id, str):
                    self.unresolved.discard(request_id)
                    self.completed[request_id] = response
                    if len(self.completed) > 256:
                        self.completed.pop(next(iter(self.completed)))
                if future is not None and not future.done():
                    future.set_result(response)
        except (ValueError, TypeError, TimeoutError, OSError, ConnectionClosed):
            # Never log incoming handshake data (contains secret).
            logging.getLogger(__name__).warning("Bridge peer disconnected or sent invalid input")
        finally:
            if self.ws is ws:
                self.ws = None
                self.ready.clear()
                for future in self.pending.values():
                    if not future.done():
                        future.set_exception(BridgeError("OUTCOME_UNKNOWN: editor disconnected"))

    async def call(self, operation: str, args: dict, target=None, revision=None):
        async with self.lock:
            if self.ws is None:
                try:
                    await asyncio.wait_for(self.ready.wait(), self.timeout)
                except TimeoutError:
                    raise BridgeError("DISCONNECTED: start Aseprite with the extension") from None
            if self.unresolved and operation not in ("ping", "get_editor_state", "request_status"):
                raise BridgeError(
                    "OUTCOME_UNKNOWN: an earlier request is unresolved; inspect request_status"
                )
            if target is not None:
                document = self.handles.get(target)
                if document is None or document[0] != self.session:
                    raise BridgeError(
                        "STALE_SESSION: refresh document handles with get_editor_state"
                    )
                target = document[1]
            request_id = str(uuid.uuid4())
            payload = json.dumps(
                {
                    "protocol": 1,
                    "session_id": self.session,
                    "id": request_id,
                    "operation": operation,
                    "args": args,
                    "target": target,
                    "revision": revision,
                    "expires_at": int(time.time() + self.timeout),
                }
            )
            if len(payload.encode()) > 4 * 1024 * 1024:
                raise ValueError("Request exceeds 4 MiB")
            future = asyncio.get_running_loop().create_future()
            self.pending[request_id] = future
            received = False
            try:
                await self.ws.send(payload)
                response = await asyncio.wait_for(future, self.timeout)
                received = True
                if not response.get("ok"):
                    raise BridgeError(str(response.get("error", "EDITOR_ERROR")))
                return self.qualify(response.get("result", {}))
            except TimeoutError:
                self.unresolved.add(request_id)
                raise BridgeError(
                    f"OUTCOME_UNKNOWN: request {request_id}; read state before editing"
                ) from None
            except (BridgeError, ConnectionClosed):
                if not received:
                    self.unresolved.add(request_id)
                    raise BridgeError(
                        f"OUTCOME_UNKNOWN: request {request_id}; inspect request_status"
                    ) from None
                raise
            finally:
                self.pending.pop(request_id, None)

    def request_status(self):
        return {
            "session_id": self.session,
            "unresolved": sorted(self.unresolved),
            "completed": list(self.completed.values())[-16:],
        }

    async def refresh_status(self):
        if self.connected:
            for request_id in list(self.unresolved):
                result = await self.call("request_status", {"request_id": request_id})
                if result.get("found"):
                    self.unresolved.discard(request_id)
                    self.completed[request_id] = result["response"]
        return self.request_status()

    def qualify(self, value):
        if isinstance(value, list):
            return [self.qualify(item) for item in value]
        if isinstance(value, dict):
            result = {k: self.qualify(v) for k, v in value.items()}
            for key in ("id", "active_id"):
                native = result.get(key)
                if type(native) is int and native > 0:
                    pair = (self.session, native)
                    if pair not in self.native_handles:
                        handle = secrets.randbelow(2**52) + 1
                        self.native_handles[pair] = handle
                        self.handles[handle] = pair
                    result[key] = self.native_handles[pair]
            return result
        return value
