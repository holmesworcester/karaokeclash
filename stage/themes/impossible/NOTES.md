# Always upstairs

What one sees: one endless fall through staircases that close on themselves and still climb. Every staircase hangs in the
next larger one, a third of a turn over, so its floor is the other's wall. Around them hares become foxes, then cubes.

## What the research found

- Oscar Reutersvärd drew the first impossible triangle in 1934 and stairs in 1937. Lionel and Roger Penrose found both
  again and published them in 1958. https://en.wikipedia.org/wiki/Penrose_stairs https://en.wikipedia.org/wiki/Penrose_triangle
- One tile that fills the plane belongs to one of 93 kinds, each with a rule for its edges. https://isohedral.ca/
- The tile most like a drawing can be computed: outlines of a kind form a linear space. https://arxiv.org/abs/1912.09605
- Tint-stone lithographs: a flat tone from one stone, black crayon from another, the lights left as bare paper.
  https://elizabethharvey-lee.com/techniques/planographic/colour_lithography.htm
- M. C. Escher died in 1972 and is protected. No print, figure, tile or building of his was copied or used as a model.

## How it works

- `stair.gd` is a real staircase of 18 steps on a square spiral. Seen without perspective, its end lies exactly in
  front of its beginning if a step rises `3 * sqrt(2) * tan(tilt) / 18`. At this tilt all three directions look alike,
  so a third of a turn makes a wall of the floor. `world.gd` hangs eight sizes of it into each other.
- `animals.py` fits a hare and a fox to one lattice (kind IH2) and writes `animals.json`. Hare, fox and six-sided cube
  have the same number of points on every edge, so any blend of them still fits without a gap.
- `plates.gd` rolls that flat pattern up with the complex exponential: a step sideways goes round, a step down goes in.
  One turn is a whole number of tiles, so there is no seam. `(exp(c * z) - 1) / c` is flat at c = 0 and a well at 1.
- The globe is the same plane by stereographic projection. Upside down it is such a well again, so there is no cut.
- `ink.gd` is the print: one ink, the mic's color as the tint stone, bare paper, grain. It only darkens behind the words.

## What is original

Both animals (polygons in `animals.py`), their tiles, the building and all motion. Hares climb by leaps, one to a beat,
and the old sign of three hares that share three ears is an impossible figure. https://en.wikipedia.org/wiki/Three_hares

## How it answers a singer

The count: the four flights have sunk, and each beat brings one back while the pattern winds up. Singing: one falls, a
step a beat, and the voice lights the arches. A hit: the hares leap higher. A long run: foxes and cubes come, the fall
gets faster. A good line: the world rolls over. A very good one: it closes into a globe and opens on the other side.
A handoff (`herd.gd`): the hares run down their stairs, over the border and up the next ones, where down is elsewhere.
Rest: flat, and all sleep. One of several windows shows three hares, larger tiles and a darker pattern.
