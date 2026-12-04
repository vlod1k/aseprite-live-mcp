# Phase 1 implementation ledger

Approved: user requested Phase 1 on 2026-12-04. Execute inline in the new repository, branch phase1; no existing product code to isolate.

1. Environment + contracts: pyproject, config/path policy, schemas, grid/raster compilation. Tests reject escaping paths, malformed colors/grid, excess operations and bounds before edits.
2. Transport: bridge/client.py, versioned authenticated WS session, serialized requests, bounded status cache, disconnect/timeout semantics. Test against real local WS peer, never claim that peer is Aseprite.
3. Lua: extension/main.lua and operations.lua. Real Aseprite batch harness tests create/draw/read/rollback/Undo. GUI and batch results recorded separately.
4. MCP: server.py tools for state/documents/drawing/preview/history; actual stdio client tests initialize/discover/call and errors. Pillow nearest-neighbor and persistent PNG fallback.
5. Install + live test: PowerShell extension installer, doctor and config; actual GUI WS roundtrip, MCP image and save/reopen. Check Codex tool availability; if a new connection requires restarting the chat, report the exact remaining gate.
6. Run full pytest/Ruff; independent review and fixes; update README/PLAN with measured results and remaining limitations.

Ruling: implement original code; no upstream code copied, so no borrowed code provenance pending. Existing projects informed the architecture only.
Ruling: no additional plan approval requested: user explicitly authorized execution of the already reviewed Phase 1.

## Progress

- Planning and audit inputs read. Managed Python 3.14 found; uv cache placed inside workspace.
- Original implementation added; SDK 2.3.0, Pydantic/WebSockets/Pillow locked with uv. Extension installed and Codex MCP registered on port 9879.
- 13 pytest tests passed (latest run 3.06 s), Ruff check and format check passed. Includes real Aseprite batch API, actual stdio MCP and local WS. Tests have distinct failure modes; not all 13 are GUI tests.
- Real GUI + SDK client smoke passed: create/grid/Undo/Redo/preview/save/reopen, stale revision refusal, no-clobber refusal. Files created only inside .runtime/assets.
- Independent review reproduced off-canvas loss, incomplete opacity revision, linked frame edits and stale session IDs. Fixed and covered with real batch/WS regression tests. Follow-up found nested layer address ambiguity; only root layers are now exposed as targets while recursive fingerprint remains.
- GUI preview callback initially timed out. Dispatch moved outside WS receive to Timer. Graceful server shutdown did not reconnect reliably; Timer now explicitly retries when disconnected. Separate Codex client successfully connected after SDK client shutdown.
- Installed Codex CLI 0.166.0 called MCP get_editor_state/get_canvas_preview and received PNG ImageContent. Its description identified green top-right and blue below-left; it missed red. Raw pixel audit confirmed red/green/blue and transparency; visual interpretation is fallible.
- Codex client emitted warnings about existing features.rmcp_client and unrelated runtime paths; they did not prevent successful MCP image delivery. No unrelated user configuration was edited.
- Final recovery fix: disconnect marks the original request unresolved; request_status queries Lua's bounded response cache without repeating the mutation. Regression test simulates response loss and reconnect in the same editor session; it is a WS peer test, not a GUI fault-injection claim. If a response was evicted, outcome remains unknown rather than being re-executed.
- Remaining limitations are explicit in README: RGB/root raster only, linked cels rejected, save-copy leaves source dirty, no overwrite/discard, bounded in-memory request cache without durable journal/TTL, no aggregate open-document quota or automatic artifact cleanup. These are release hardening/advanced work, not claimed implemented features.
