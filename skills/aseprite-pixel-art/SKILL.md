---
name: aseprite-pixel-art
description: Use when creating, animating, reviewing or improving pixel-art sprites, icons, weapons, characters, tilesets, environments or effects through the live Aseprite MCP.
---

# Aseprite pixel art

Make readable game assets in the live editor. The connected agent makes artistic decisions; MCP supplies deterministic editing, images and measurements. Do not substitute an external image generator or offline PNG painting for requested MCP work.

## Working cycle

1. Establish brief, pixel dimensions, intended camera/view, style, materials and target display size. Infer routine choices from context; ask only when the answer changes the asset. For animation, fix canvas, ground line, pivot, frame ranges, contact/impact poses and timing first.
2. Choose a compact shared palette: dark chromatic outline, hue-shifted shadows, midtones, selective light accents. Assign a material role to each color; avoid a new color for each incidental pixel.
3. Block the silhouette and major proportions. Preview at 1× for recognition and nearest-neighbor enlargement for edge rhythm. Do not polish an unreadable outline.
4. Build connected planes and light clusters with a consistent key light. Distinguish metal, cloth, leather, stone and flame by shape and contrast, not random texture.
5. Read the actual MCP image before deciding the next edit. Name a visible weakness, change its cause, then compare the result. Candidate-defect tools are hypotheses: deliberate glints, sparks and texture may be isolated pixels. Do not erase them automatically.
6. Recheck the intended scale, silhouette, style and animation loop/impact. Export new filenames and retain the editable `.aseprite`. Report remaining weaknesses and untested integration honestly. Acceptance trials also require explicit1–5 readability/palette/coherence scores with reasons, separate from measured gates.

Load [craft.md](references/craft.md) for composition, clustering, AA/dither, light and perspective. Load [workflows.md](references/workflows.md) for the relevant asset type. Before delivery use [checklist.md](references/checklist.md). For seven-trial acceptance, telemetry and iteration evidence use [benchmarks.md](references/benchmarks.md); ordinary small edits do not require the full benchmark.

## Live-editor contract

Read `get_editor_state`; use current sprite handles and `expected_revision`. Layer UUIDs address nested layers; frame indices must be reread after structural edits. Draw with grid/RLE or bounded batches, then obtain preview. Use `get_contact_sheet` and GIF for temporal checks. Avoid opening a second client on the same bridge port.

After `OUTCOME_UNKNOWN`, inspect `request_status` and state. Never replay a mutation merely because the caller timed out. Preserve other documents. Checkpoint restore creates a new document and does not restore Undo history. Save/export is a new copy, not permission to discard the original dirty editor document.

For Unity bundles keep constant frame dimensions and an explicit normalized bottom-left pivot. `rect` is top-left; `unity_rect` is bottom-left. Use export `direction`/tag timing consciously. A manifest is not proof of Unity import or playback; test those separately when available. GIF has binary alpha and 10 ms timing, so report its export limitations.
