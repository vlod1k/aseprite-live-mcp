# Seven-trial evidence protocol

Trials: sword32, knight64, walk8, attack, stone dungeon, ten items, fire. Knight delivery must contain walk/attack tags and fixed-size Unity rectangles/pivot. Create every asset via real live MCP. A script may generate tool arguments; final raster files must originate from editor rendering/export, not an offline renderer.

For each trial retain draft and three later substantive improvement passes. For every pass save actual before/after previews and record observed weakness → concrete edit → visible result. Review each image before deciding the next pass. Scaling a preview, renaming or writing a longer report does not count as an artistic improvement. A final version may still have weaknesses; do not manufacture a perfect score.

Keep `.aseprite`, PNG/GIF/sheet as appropriate, palette, timing/tags/pivot and a sanitized MCP trace. Record actual call count, elapsed time, serialized tool-input/output JSON bytes and largest payload. Define what the byte measurement includes (SDK result serialization is not full wire traffic). Tool images may be logged by SHA-256/byte size instead of repeating base64. Never log bridge secrets or environment tokens. Model tokens are `unavailable` unless the actual client exposes token accounting; JSON length is not a token counter.

Separate technical gates (dimensions, distinct frames, timings, borders, rectangles, palette counts) from a subjective 1–5 score with reasons for readability/palette/coherence. Walk: contacts and ground reference; attack: anticipation/impact/recovery and pivot; dungeon: 3×3 seam repeat plus corner map; items: distinct silhouettes with common scale/light; fire: changing mass and loop join.

The seven-trial test is an artistic acceptance exercise, not performance certification or proof of engine import. Report elapsed/bytes/calls as observations. Mark Unity import/playback not run unless actually exercised.
