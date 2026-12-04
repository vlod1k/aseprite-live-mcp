# Phase 2 — implementation ledger

User authorized Phase 2. Continue on phase1 branch; preserve existing tested MVP.

Tasks: (1) compact polygon/path/RLE/pattern drawing; (2) transactional layer/palette/selection commands; (3) region transforms and readback-based fill/replace; (4) palette-constrained drawing workflows; (5) real Aseprite Undo/rollback tests, MCP discovery and documentation.

Tests precede implementation. New tools use explicit sprite handles and expected_revision. Unsupported operations and color modes fail before edits. No arbitrary Lua. Install only after checks; no automatic restart of user editor.

## Verified increment

Implemented polygon/path/RLE, palette-constrained checker/brick/gradient/dither, transactional layer/group creation/deletion/property edits, palette assignment, rectangular selection, flips/square quarter-turns, bounded fill/color replacement.

16 tests passed, including original suite and real Aseprite batch transaction/rollback/Undo tests. Independent review reproduced inactive-document rollback failure, missing selection revision and reorder/reparent index ambiguity. Fixed target activation/restoration, exact bounded selection mask fingerprint and pre-resolved parent. Remaining Phase 2 scope is listed explicitly in README. Phase 2 is in progress, not complete.
