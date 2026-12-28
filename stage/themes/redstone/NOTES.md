# Redstone Wall

One unified Minecraft Overworld scene centered on a colossal Redstone Lamp Karaoke Building.

## How it works
- `atlas.gd` generates a 16x16 nearest-neighbor pixel-art texture atlas of original Minecraft-style blocks (grass, dirt, stone, stone bricks, polished deepslate, cobblestone, oak logs/planks/leaves, Redstone Lamps on and off, stained glass, wool, concrete, Redstone Block, Observers, Note Blocks, Sticky Pistons, Copper Bulbs, Redstone Dust, Repeaters, Comparators, Redstone Torches, Glowstone, Sea Lanterns, Iron Blocks, and Beacons).
- `builder.gd` constructs the 3D voxel building and Overworld surroundings (deep stone-brick piers and side walls, crenelated battlements, grass/water & redstone-clock courtyard, oak trees at multiple depths, drifting blocky clouds, animated 3D sticky pistons, climbing redstone torch towers, 3x3 iron-pyramid roof beacons, and 3D blocky particles), while the camera smoothly orbits in yaw and pitch to reveal the voxel depth.
- `mobs.gd` builds articulated 3D Minecraft Creepers (prowling, nodding, puffing on hits), Sheep (grazing grass and bouncing on beats, both white and dyed in mic colors), and Endermen (tall pitch-black figures with glowing purple eyes carrying Redstone or Grass blocks, emitting purple Ender particles and teleporting on big line completions).
- `wall.gdshader` drives each singer's recessed Redstone Lamp display matrix behind colored stained glass and an exposed bottom circuit bus of repeaters, comparators, copper bulbs, observers, and glowing redstone dust. Landed words send outward Redstone Lamp shockwaves with instant turn-on and an authentic ~0.2s lamp-off persistence tail.
- `words.gd` renders each singer's lyrics, beat-count lamps, long-note bars, stepped Redstone Dust runner, and countdown directly into a per-bay Redstone Lamp framebuffer (`SubViewport`), which `wall.gdshader` samples at whole-lamp cell centers so every letter pixel is literally an individual 16x16 Minecraft Redstone Lamp block on the 3D rotating wall (with switched-OFF moat lamps around glyphs for contrast). Because the words live solidly in the 3D world (no `words_on_top()`), `core/lens.gd` protects them with clear glass.
- `chant.gd` drops chunky 3D-extruded Redstone Lamp and Redstone Dust blocks from above for crowd shouts.

## Multi-singer layout
- Each active singer owns a color-coded bay (stained glass over Redstone Lamps + matching colored wool circuit backing) embedded inside the same continuous Minecraft building, framed by sky, clouds, beacons, and the foreground redstone terrace.
