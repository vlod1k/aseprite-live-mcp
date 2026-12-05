"""One authenticated editor connection, serialized commands, no mutation retries."""

import asyncio
import hmac
import json
import logging
import math
import re
import secrets
import time
import uuid

from mcp.server.mcpserver.exceptions import ToolError
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

PROTOCOL = 2
READS = {
    "ping",
    "get_editor_state",
    "request_status",
    "visual_state",
    "visual_preview",
    "preview",
    "get_pixel_data",
    "get_animation",
    "get_palette",
    "extract_palette",
    "animation_snapshot",
}


class BridgeError(ToolError):
    def __init__(self, message, request_id=None):
        super().__init__(message)
        self.request_id = request_id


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
        self.client_id = uuid.uuid4().hex
        self.sequence = 0
        self._completed_meta = {}
        self.historical_unknown = []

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
            max_queue=4,
            compression=None,
        )
        self.port = self.listener.sockets[0].getsockname()[1]
        return self

    async def __aexit__(self, *exc):
        self.listener.close()
        await self.listener.wait_closed()

    async def handle(self, ws):
        try:
            deadline = time.monotonic() + 3
            for _ in range(5):
                hello = json.loads(
                    await asyncio.wait_for(ws.recv(), max(0.001, deadline - time.monotonic()))
                )
                # Native WebSocket can flush an old buffered reply before its
                # OPEN callback sends hello. Discard at most four such frames;
                # none authenticate a connection or resolve any request.
                if (
                    isinstance(hello, dict)
                    and "protocol" not in hello
                    and isinstance(hello.get("id"), str)
                    and type(hello.get("ok")) is bool
                ):
                    continue
                break
            if (
                not isinstance(hello, dict)
                or hello.get("protocol") != PROTOCOL
                or not isinstance(hello.get("token"), str)
                or not hmac.compare_digest(hello["token"], self.token)
                or not isinstance(hello.get("session_id"), str)
                or not 1 <= len(hello["session_id"]) <= 128
                or self.ws is not None
            ):
                await ws.close(1008, "Handshake rejected")
                return
            if self.session != hello["session_id"]:
                self.historical_unknown.extend(
                    {
                        "request_id": rid,
                        "editor_session": self.session,
                        "outcome": "unknown_previous_editor_session",
                    }
                    for rid in self.unresolved
                )
                self.historical_unknown = self.historical_unknown[-16:]
                self.unresolved.clear()
                self.handles.clear()
                self.native_handles.clear()
                self.sequence = 0
            self.ws, self.session = ws, hello["session_id"]
            self.ready.set()
            await ws.send(
                json.dumps({"ok": True, "protocol": PROTOCOL, "client_id": self.client_id})
            )
            async for raw in ws:
                response = json.loads(raw)
                if not isinstance(response, dict):
                    raise TypeError("Invalid response")
                future = self.pending.get(response.get("id"))
                request_id = response.get("id")
                if (
                    type(response.get("ok")) is not bool
                    or not isinstance(request_id, str)
                    or (response["ok"] and not isinstance(response.get("result"), dict))
                    or (not response["ok"] and not isinstance(response.get("error"), str))
                ):
                    raise ValueError("Malformed response")
                if request_id not in self.pending and request_id not in self.unresolved:
                    continue
                if future is not None and future.done():
                    continue
                if isinstance(request_id, str):
                    self.unresolved.discard(request_id)
                    self.remember(request_id, response)
                if future is not None and not future.done():
                    future.set_result(response)
        except (ValueError, TypeError, RecursionError, TimeoutError, OSError, ConnectionClosed):
            # Never log incoming handshake data (contains secret).
            logging.getLogger(__name__).warning("Bridge peer disconnected or sent invalid input")
        finally:
            if self.ws is ws:
                self.ws = None
                self.ready.clear()
                for future in self.pending.values():
                    if not future.done():
                        future.set_exception(BridgeError("OUTCOME_UNKNOWN: editor disconnected"))

    async def call(self, operation: str, args: dict, target=None, revision=None, *, on_submit=None):
        async with self.lock:
            if self.ws is None:
                try:
                    await asyncio.wait_for(self.ready.wait(), self.timeout)
                except TimeoutError:
                    raise BridgeError("DISCONNECTED: start Aseprite with the extension") from None
            if self.unresolved and operation not in READS:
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
            next_sequence = self.sequence + 1
            payload = json.dumps(
                {
                    "protocol": PROTOCOL,
                    "client_id": self.client_id,
                    "sequence": next_sequence,
                    "session_id": self.session,
                    "id": request_id,
                    "operation": operation,
                    "args": args,
                    "target": target,
                    "revision": revision,
                    "expires_at": math.ceil(time.time() + self.timeout),
                }
            )
            if len(payload.encode()) > 4 * 1024 * 1024:
                raise ValueError("Request exceeds 4 MiB")
            future = asyncio.get_running_loop().create_future()
            self.pending[request_id] = future
            self.sequence = next_sequence
            received = False
            submitted = False
            try:
                if on_submit:
                    on_submit(request_id)
                submitted = True
                await self.ws.send(payload)
                response = await asyncio.wait_for(future, self.timeout)
                received = True
                if not response.get("ok"):
                    raise BridgeError(str(response.get("error", "EDITOR_ERROR")))
                return self.qualify(response.get("result", {}))
            except TimeoutError:
                self.unresolved.add(request_id)
                raise BridgeError(
                    f"OUTCOME_UNKNOWN: request {request_id}; read state before editing", request_id
                ) from None
            except asyncio.CancelledError as error:
                if submitted and not received:
                    self.unresolved.add(request_id)
                    error.request_id = request_id
                raise
            except (BridgeError, ConnectionClosed):
                if not received:
                    self.unresolved.add(request_id)
                    raise BridgeError(
                        f"OUTCOME_UNKNOWN: request {request_id}; inspect request_status", request_id
                    ) from None
                raise
            finally:
                self.pending.pop(request_id, None)

    def request_status(self):
        self.prune()
        return {
            "session_id": self.session,
            "unresolved": sorted(self.unresolved),
            "completed": list(self.completed.values())[-16:],
            "historical_unknown": self.historical_unknown,
        }

    def prune(self):
        while self.completed:
            key = next(iter(self.completed))
            stamp, _ = self._completed_meta[key]
            if (
                len(self.completed) <= 256
                and sum(n for _, n in self._completed_meta.values()) <= 16777216
                and time.monotonic() - stamp < 600
            ):
                break
            self.completed.pop(key)
            self._completed_meta.pop(key)

    def remember(self, key, response):
        self.completed[key] = response
        self._completed_meta[key] = (time.monotonic(), len(json.dumps(response).encode()))
        self.prune()

    async def refresh_status(self):
        if self.connected:
            for request_id in list(self.unresolved):
                result = await self.call("request_status", {"request_id": request_id})
                if result.get("found"):
                    response = result.get("response")
                    if (
                        result.get("found") is not True
                        or not isinstance(response, dict)
                        or response.get("id") != request_id
                        or type(response.get("ok")) is not bool
                        or (response["ok"] and not isinstance(response.get("result"), dict))
                        or (not response["ok"] and not isinstance(response.get("error"), str))
                    ):
                        raise BridgeError("INVALID_RESPONSE: corrupt cached request result")
                    self.unresolved.discard(request_id)
                    self.remember(request_id, response)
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
