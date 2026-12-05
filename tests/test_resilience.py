import asyncio
import json

import pytest
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

from aseprite_mcp.bridge import Bridge, BridgeError


async def hello(peer, session="test"):
    await peer.send(json.dumps({"protocol": 2, "token": "a" * 64, "session_id": session}))
    await peer.recv()


async def test_cancel_after_send_blocks_mutation_until_actual_reply():
    async with Bridge("a" * 64, port=0) as bridge, connect(f"ws://127.0.0.1:{bridge.port}") as peer:
        await hello(peer)
        task = asyncio.create_task(bridge.call("draw", {}))
        request = json.loads(await peer.recv())
        task.cancel()
        with pytest.raises(asyncio.CancelledError) as canceled:
            await task
        assert canceled.value.request_id == request["id"]
        assert request["id"] in bridge.unresolved
        with pytest.raises(BridgeError, match="OUTCOME_UNKNOWN"):
            await bridge.call("draw", {})
        await peer.send(json.dumps({"id": request["id"], "ok": True, "result": {"pixels": 1}}))
        for _ in range(50):
            if not bridge.unresolved:
                break
            await asyncio.sleep(0.001)
        assert not bridge.unresolved and not bridge.pending


async def test_corrupt_response_is_unknown_not_fake_success():
    async with Bridge("a" * 64, port=0) as bridge, connect(f"ws://127.0.0.1:{bridge.port}") as peer:
        await hello(peer)
        task = asyncio.create_task(bridge.call("draw", {}))
        request = json.loads(await peer.recv())
        await peer.send(json.dumps({"id": request["id"], "ok": "yes", "result": {"pixels": 1}}))
        with pytest.raises(BridgeError, match="OUTCOME_UNKNOWN"):
            await task
        assert request["id"] in bridge.unresolved and not bridge.pending


async def test_hundred_reconnects_recover_commits_without_replay():
    commits = 0
    async with Bridge("a" * 64, port=0, timeout=0.3) as bridge:
        for cycle in range(100):
            async with connect(f"ws://127.0.0.1:{bridge.port}") as peer:
                await hello(peer, "continuous-editor")
                task = asyncio.create_task(bridge.call("draw", {}))
                request = json.loads(await peer.recv())
                commits += 1
                await peer.close()
                with pytest.raises(BridgeError, match="OUTCOME_UNKNOWN"):
                    await task
            async with connect(f"ws://127.0.0.1:{bridge.port}") as peer:
                await hello(peer, "continuous-editor")
                task = asyncio.create_task(bridge.refresh_status())
                status = json.loads(await peer.recv())
                assert status["operation"] == "request_status"
                reply = {"id": request["id"], "ok": True, "result": {"commits": commits}}
                await peer.send(
                    json.dumps(
                        {
                            "id": status["id"],
                            "ok": True,
                            "result": {"found": True, "response": reply},
                        }
                    )
                )
                assert not (await task)["unresolved"] and not bridge.pending
        assert commits == 100 and not bridge.pending and not bridge.unresolved


async def test_corrupt_cached_status_cannot_resolve_unknown_mutation():
    async with (
        Bridge("a" * 64, port=0, timeout=0.03) as bridge,
        connect(f"ws://127.0.0.1:{bridge.port}") as peer,
    ):
        await hello(peer)
        task = asyncio.create_task(bridge.call("draw", {}))
        original = json.loads(await peer.recv())
        with pytest.raises(BridgeError, match="OUTCOME_UNKNOWN"):
            await task
        task = asyncio.create_task(bridge.refresh_status())
        status = json.loads(await peer.recv())
        await peer.send(
            json.dumps(
                {
                    "id": status["id"],
                    "ok": True,
                    "result": {
                        "found": True,
                        "response": {"id": original["id"], "ok": "yes", "result": {}},
                    },
                }
            )
        )
        with pytest.raises(BridgeError, match="INVALID_RESPONSE"):
            await task
        assert original["id"] in bridge.unresolved


async def test_delayed_duplicate_response_preserves_first_result():
    async with Bridge("a" * 64, port=0) as bridge, connect(f"ws://127.0.0.1:{bridge.port}") as peer:
        await hello(peer)
        task = asyncio.create_task(bridge.call("draw", {}))
        request = json.loads(await peer.recv())
        for value in (1, 999):
            await peer.send(
                json.dumps({"id": request["id"], "ok": True, "result": {"pixels": value}})
            )
        assert (await task)["pixels"] == 1
        await asyncio.sleep(0.01)
        assert bridge.completed[request["id"]]["result"]["pixels"] == 1


async def test_reconnect_buffered_orphan_reply_before_hello_is_not_authenticated():
    async with Bridge("a" * 64, port=0) as bridge, connect(f"ws://127.0.0.1:{bridge.port}") as peer:
        await peer.send(json.dumps({"id": "old-request", "ok": True, "result": {}}))
        await hello(peer)
        assert bridge.connected and not bridge.completed and not bridge.pending


async def test_auth_origin_depth_and_frame_limits_preserve_editor_connection():
    async with Bridge("a" * 64, port=0, timeout=0.03) as bridge:
        url = f"ws://127.0.0.1:{bridge.port}"
        with pytest.raises(InvalidStatus):
            async with connect(url, origin="https://untrusted.invalid"):
                pass
        for raw in (
            "invalid",
            "[" * 2000 + "]" * 2000,
            json.dumps({"protocol": 2, "token": "я", "session_id": "bad"}),
            "x" * (4194304 + 1),
        ):
            async with connect(url) as peer:
                await peer.send(raw)
                with pytest.raises(ConnectionClosed):
                    await peer.recv()
            assert not bridge.connected and not bridge.pending and not bridge.unresolved
        async with connect(url) as peer:
            await hello(peer)
            original = bridge.ws
            async with connect(url) as duplicate:
                await duplicate.send(
                    json.dumps({"protocol": 2, "token": "a" * 64, "session_id": "other"})
                )
                with pytest.raises(ConnectionClosed):
                    await duplicate.recv()
            assert bridge.ws is original and bridge.connected


async def test_disconnect_before_send_and_cancel_before_lock_have_no_unknown_request():
    async with Bridge("a" * 64, port=0, timeout=0.01) as bridge:
        with pytest.raises(BridgeError, match="DISCONNECTED"):
            await bridge.call("draw", {})
        async with bridge.lock:
            task = asyncio.create_task(bridge.call("draw", {}))
            await asyncio.sleep(0)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        assert not bridge.pending and not bridge.unresolved
