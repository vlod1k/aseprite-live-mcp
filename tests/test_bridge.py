import asyncio
import json

import pytest
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from aseprite_mcp.bridge import Bridge, BridgeError


async def test_auth_request_disconnect_reconnect():
    bridge = Bridge("a" * 64, port=0, timeout=0.15)
    async with bridge:
        url = f"ws://127.0.0.1:{bridge.port}"
        async with connect(url) as bad:
            await bad.send(json.dumps({"token": "wrong", "protocol": 1}))
            with pytest.raises(ConnectionClosed):
                await bad.recv()
        assert not bridge.connected
        for _ in range(2):
            async with connect(url, origin=url) as peer:
                await peer.send(
                    json.dumps({"token": "a" * 64, "protocol": 1, "session_id": "test"})
                )
                assert json.loads(await peer.recv())["ok"]
                task = asyncio.create_task(bridge.call("ping", {}))
                request = json.loads(await peer.recv())
                await peer.send(
                    json.dumps({"id": request["id"], "ok": True, "result": {"pong": True}})
                )
                assert await task == {"pong": True}
                task = asyncio.create_task(bridge.call("draw", {}))
                delayed = json.loads(await peer.recv())
                with pytest.raises(BridgeError, match="OUTCOME_UNKNOWN"):
                    await task
                with pytest.raises(BridgeError, match="OUTCOME_UNKNOWN"):
                    await bridge.call("draw", {})
                assert bridge.request_status()["unresolved"]
                await peer.send(json.dumps({"id": delayed["id"], "ok": True, "result": {}}))
                await asyncio.sleep(0.02)
                assert not bridge.request_status()["unresolved"]
            await asyncio.sleep(0.02)
        with pytest.raises(BridgeError, match="DISCONNECTED"):
            await bridge.call("ping", {})


async def test_editor_restart_invalidates_document_handles():
    bridge = Bridge("a" * 64, port=0)
    async with bridge:
        url = f"ws://127.0.0.1:{bridge.port}"
        async with connect(url) as peer:
            await peer.send(json.dumps({"token": "a" * 64, "protocol": 1, "session_id": "old"}))
            await peer.recv()
            task = asyncio.create_task(bridge.call("create_sprite", {}))
            req = json.loads(await peer.recv())
            await peer.send(
                json.dumps({"id": req["id"], "ok": True, "result": {"id": 3, "revision": 0}})
            )
            handle = (await task)["id"]
        await asyncio.sleep(0.02)
        async with connect(url) as peer:
            await peer.send(json.dumps({"token": "a" * 64, "protocol": 1, "session_id": "new"}))
            await peer.recv()
            with pytest.raises(BridgeError, match="STALE_SESSION"):
                await bridge.call("draw", {}, handle, 0)
