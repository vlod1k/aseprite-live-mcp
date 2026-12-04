# Phase 2 — implementation ledger

User authorized Phase 2. Continue on phase1 branch; preserve existing tested MVP.

Tasks: (1) compact polygon/path/RLE/pattern drawing; (2) transactional layer/palette/selection commands; (3) region transforms and readback-based fill/replace; (4) palette-constrained drawing workflows; (5) real Aseprite Undo/rollback tests, MCP discovery and documentation.

Tests precede implementation. New tools use explicit sprite handles and expected_revision. Unsupported operations and color modes fail before edits. No arbitrary Lua. Install only after checks; no automatic restart of user editor.

## Verified increment

## Continuation plan (authorized by user)

1. Add shared Lua document helpers for UUID layer addressing, ancestor locks and native RGB/grayscale/indexed conversion; retain root-index compatibility.
2. Complete region copy/paste/move/scale and selection masks with transactional private clipboard state. Test rollback, source snapshot, offset/linked cels and exact nearest-neighbor pixels.
3. Complete nested layer duplicate/merge and palette get/extract/generate/remap/reduce. Explicit nearest RGBA remapping for indexed operations, never write packed RGBA to an indexed Image.
4. Add palette-constrained region outline/shading/symmetry and image readback. Schema validation must reject unsupported combinations.
5. Run full unit/protocol/batch suites, independent review, then real GUI MCP workflow with final extension. Preserve user's open documents. Update status only from observed checks.

Ruling: selection is UI state outside Aseprite document Undo; snapshots restore selection on batch failure. Clipboard copies are immutable raw native-image snapshots and palette/color-mode checked on paste. No system clipboard access.

Implemented polygon/path/RLE, palette-constrained checker/brick/gradient/dither, transactional layer/group creation/deletion/property edits, palette assignment, rectangular selection, flips/square quarter-turns, bounded fill/color replacement.

16 tests passed, including original suite and real Aseprite batch transaction/rollback/Undo tests. Independent review reproduced inactive-document rollback failure, missing selection revision and reorder/reparent index ambiguity. Fixed target activation/restoration, exact bounded selection mask fingerprint and pre-resolved parent. Remaining Phase 2 scope is listed explicitly in README. Phase 2 is in progress, not complete.

## Continuation results

- Implemented UUID-addressed nested layer metadata and operations, ancestor/descendant locks, recursive duplicate and official MergeDownLayer. Root indices remain backward-compatible.
- Added document.lua/advanced.lua/palette_ops.lua, installed by the extension installer. Native RGB/grayscale/indexed encode/decode are explicit; nonzero transparent indices and indexed background readback covered by real batch tests.
- Clipboard stores canonical RGBA plus immutable source mask. Copy/paste, move/scale nearest-neighbor, flips/rectangular 90° rotation, select_mask and move_selection are implemented. Failed edit restores private clipboard and selection. Mask holes preserve destination; selected move transports source pixels instead of deleting them.
- Added get_pixel_data/get_palette/extract_palette/generate_palette_ramp and typed Edit schema. Remap uses exact source colors and applies each shared linked image once. Reduce colors snapshots data before palette replacement and preserves alpha=0. Palette shrinking cannot strand used indices.
- Added outline, directional palette-ramp shading, mirror, mask-aware draw/replace/fill. Existing grid/RLE/polygon/path/textures retained. Conservative 256 MiB batch allocation budget bounds chained image operations.
- Independent review reproduced edge cases (linked remap cascade, ignored masks, locked descendants, selected move, indexed background, missing transparent-index revision). Added failing regressions, fixed them, then reran the full suite. Reviewer rechecked final fixes: no findings in those scenarios; their independent test_advanced.py run passed 9 tests.
- Final full suite: 30 passed; Ruff check and format check clean. Real batch and protocol results are distinct from GUI evidence.
- Final GUI Phase 2 smoke: passed, 28 actual MCP calls. Tested nested layers, clipboard/scale/outline/shade, Undo/Redo pixel equality, invalid-edit rollback, cross-mode indexed paste, selected move, masked copy, non-square rotation, palette reduction, active document preservation, PNG and save. Preview visually inspected; this is a technical fixture, not an artistic-quality benchmark.
- Installation/registration now uses port 9891. Final test editor loaded current modules. Existing user editors/documents were not closed or overwritten.

Functional Phase 2 gate is satisfied for documented operations and limits. Frame-dependent palettes, tilemaps/reference/background editing, arbitrary-angle rotation and complete release resource management remain explicitly unsupported; they are not registered as working operations. Phase 3 animation work has not started.
