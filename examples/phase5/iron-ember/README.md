# Iron & Ember — real Aseprite MCP trials

Seven authored examples made in live Aseprite through344 MCP calls. Raster files here are native previews/exports, copied without repainting. See [evidence.json](evidence.json), [trace.jsonl](trace.jsonl) and [iterations.json](iterations.json). The trace omits image base64/secrets/unrelated documents; recorded original SDK JSON byte sizes still include returned image base64. Model tokens are unavailable.

Every asset folder contains draft0 and passes1–3 as PNG + editable `.aseprite`, measured color/shape reports, final `source.aseprite`, `native-1x.png`, and a bundle. Pixel coordinates use top-left; Unity rects/pivots use bottom-left. Score explanations and remaining flaws are in iterations.json; these are practical trials, not a claim of flawless production art.

| Trial | Native final preview | Files |
| --- | --- | --- |
| Sword32 | ![Sword](sword/pass-3.png) | [Source](sword/source.aseprite), [PNG](sword/bundle/frame-001.png) |
| Knight64 | ![Knight](knight/pass-3.png) | [15-frame source](knight/source.aseprite), [Unity manifest](knight/bundle/manifest.json), [sheet](knight/bundle/sheet.png) |
| Walk8 | ![Walk](walk/pass-3.png) | [Source](walk/source.aseprite), [GIF](walk/animation.gif), [manifest](walk/bundle/manifest.json) |
| Attack6 | ![Attack](attack/pass-3.png) | [Source](attack/source.aseprite), [GIF](attack/animation.gif), [manifest](attack/bundle/manifest.json) |
| Dungeon16tiles | ![Room](dungeon/room.png) | [Tiles source](dungeon/source.aseprite), [3×3 repeat](dungeon/seam-repeat.png), [variants](dungeon/seam-variants.png), [layout](dungeon/layouts.json) |
| Items10 | ![Items](items/pass-3.png) | [Source](items/source.aseprite), [native100×40 PNG](items/bundle/frame-001.png) |
| Fire8 | ![Fire](fire/pass-3.png) | [Source](fire/source.aseprite), [GIF](fire/animation.gif), [manifest](fire/bundle/manifest.json) |

The knight contains idle1, walk2..9, attack10..15. Canvas64×64; normalized bottom-left pivot(0.5,0.09375), corresponding to top-left boundary(32,58). GIF is an inspection loop, including attack. Source tags/durations, not GIF looping, determine intended game-state behavior. Import/playback in Unity was not run.

The dungeon is a raster tilesheet, not a native tilemap document. Floor variants share border pixels; exact repetition remains visible in large rooms. Walk is a guarded march with restrained arms. Attack has modest torso rotation. Fire sparks are intentional isolated pixels. Do not remove all detector candidates automatically.
