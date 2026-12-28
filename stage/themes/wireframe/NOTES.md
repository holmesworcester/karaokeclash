# Wireframe

A cabinet from 1980 whose tube draws with a beam instead of a raster. Each mic is one tube and drives one tank.

## What the research found
- A photograph of a real vector screen of the time, looked at closely: thin, hard lines with a halo only a few widths
  wide, glass that is tinted and never black, a soft patch of room light near the top. This set the amount of glow.
  <https://commons.wikimedia.org/wiki/File:Vectrex_Spike.jpg>
- The beam goes only where it draws, so a real one has no scan lines. <https://en.wikipedia.org/wiki/Vector_monitor>
  The faint ones here are a choice: they put the letters and the picture on the same glass.
- A slot mask is upright slots in threes, every other three half a slot lower.
  <https://commons.wikimedia.org/wiki/File:Shadow_mask_vs_aperture_grille.jpg>
- A mask must follow the screen's points, not the curve, or it makes moire. <https://docs.libretro.com/shader/crt_royale>
- The tank game of 1980 has a volcano. <https://en.wikipedia.org/wiki/Battlezone_(1980_video_game)>

## What this theme takes from it
- `beam.gd` is a display list, as in those machines: every line is two points in a small texture, and one shader projects,
  bends, clips and draws them. Dark cards in the same list fill the solids, so near things hide far ones.
- One gun and one phosphor: more drive makes the color brighter, then paler. Only the rim shows a slight color fringe.
- The words are painted in grays and a shader turns those into the phosphor, with the same scan lines, mask, fringe and
  bulge (up to 5 points at 960x540). Sung is over twice as bright as due. Red and blue get a slightly lighter phosphor.
- The battle runs behind the words. In a soft cloud around each line it has a ceiling, a quarter of the dimmest word's light,
  so a blast cannot outshine them. A second singer's lines lean, because a tube has only one color.
- The ground rises when the crowd's band comes up. A tube that closes falls to a line, then to a dot.
- The glass bulges by 1.6 and 3 percent. A small sheet holds the tight halo and a short afterglow. No flicker.

## Told without words
- Next: the tube brightens, the turret swings round, the radar pings, the first target comes down the road.
- Count: the sight shuts by a quarter on each beat. The number in it is extra. Then it snaps open and the guns go off.
- A good line: a chain of hits, rocks from the volcano, a wave in the land, the squadron overhead, the great walker shot down.
- A walker over the road and a saucer across the tube pass every eight bars, in quiet windows too.
- Time: posts stand one beat apart and arches one bar apart. A small wave crosses the land on each bar.

## Original
The tank, targets, squadron, land, city, volcano, sight, dials and layout were drawn for this theme. Nothing was traced
or copied. The words are VT323 (OFL), a little fatter: of nine faces it read best when small and blurred.

## Cost
`lab check`, busy machine: 0.21 ms (one window) to 0.49 ms (four). It does not count the halo sheet, about 0.1 ms.
