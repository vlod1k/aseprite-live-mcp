# Asset routes

- **Character:** choose camera and body proportions; block head/torso/hips; establish stance; attach equipment to hands; shade armor vs cloth; test silhouette with accessories; retain a shared palette across animation states.
- **Weapon:** grip/guard/blade proportions; leave room for tip; establish a clean diagonal; assign blade plane and reflected edge; add restrained handle bands; test 1× icon readability.
- **Item/icon:** select a distinctive outer contour before emblem/detail. Match apparent size, outline weight and upper-left light across a set. Ten objects need different silhouettes, not ten recolored circles.
- **Tileset:** define tile dimensions and connector conventions; author floors, edges and corners; preserve compatible borders across variants; build 3×3 repeats and a small room using actual tiles. Low-contrast interior variation reduces obvious repetition without breaking seams.
- **Environment:** compose traversable floor, walls and focal structures; keep elevations/perspective and shadow direction consistent. Check corners, door clearances and floor/wall separation at play scale.
- **Effect:** reserve the brightest color for a small core; vary silhouette, secondary masses and timing; keep emission/ground anchor stable if required. Sparks can be deliberately disconnected. Compare loop end to start.
- **Animation:** choose key poses and range/timing first, then breakdowns and material consistency. Use tagged ranges, frame-specific previews, labelled contact sheets and loop exports. Walk and attack need their own temporal checks even when they share one source character.

Use native `draw_grid` for compact pixel layouts; `batch_draw` for explicit line/polygon/ellipse/run masses; `edit_sprite` for local masks, transforms or palette corrections. Preserve layer UUID targeting and new revisions after each call. Never hide poor silhouettes under a procedural texture pass.
