"""Sanitized handshake diagnostics for the owned Phase6 editor only."""

import asyncio
import json
import sys
from pathlib import Path

from websockets.exceptions import ConnectionClosed

from aseprite_mcp.bridge import Bridge, BridgeError


class Peer:
    def __init__(self, peer):
        self.peer = peer

    def __getattr__(self, key):
        return getattr(self.peer, key)

    async def recv(self):
        raw = await self.peer.recv()
        data = json.loads(raw)
        print(
            "hello",
            {k: data.get(k) for k in ("protocol", "session_id")},
            file=sys.stderr,
            flush=True,
        )
        return raw

    def __aiter__(self):
        return self

    async def __anext__(self):
        try:
            raw = await self.peer.recv()
        except ConnectionClosed:
            raise StopAsyncIteration
        data = json.loads(raw)
        print(
            "response", {k: data.get(k) for k in ("id", "ok", "error")}, file=sys.stderr, flush=True
        )
        return raw


class DiagnosticBridge(Bridge):
    async def handle(self, ws):
        await super().handle(Peer(ws))


async def main():
    base = Path(".runtime/phase6/compact-measured")
    token = json.loads((base / "assets/.bridge.json").read_text())["token"]
    for cycle in range(3):
        print("server cycle", cycle, flush=True)
        async with DiagnosticBridge(token, port=9900, timeout=5) as bridge:
            await asyncio.wait_for(bridge.ready.wait(), 30)
            try:
                print(await bridge.call("ping", {}), flush=True)
            except BridgeError as error:
                print(type(error).__name__, str(error), flush=True)
            await asyncio.sleep(1)


if __name__ == "__main__":
    if "--stdio" in sys.argv:
        from aseprite_mcp import server

        server.Bridge = DiagnosticBridge
        server.main()
    else:
        asyncio.run(main())
