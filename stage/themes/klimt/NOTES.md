# Notes

## What I read
- The Kiss: rectangles on the man's robe, rounds and flowers on the woman's, and gold leaf after the mosaics of
  Ravenna. https://news.artnet.com/art-world/gustav-klimt-the-kiss-three-things-1947156 and
  https://arthistory.hku.hk/w2/fantasies/gustav-klimt/the-kiss
- Faces and hands are painted from life, the clothes are flat ornament. That is the rule of this theme: skin never moves.
- Landscapes: square, found with a cardboard viewfinder and a telescope, hardly any sky.
  https://artsandculture.google.com/story/YgVBq0mWg7exJQ and https://www.europeana.eu/en/blog/gustav-klimt-and-attersee
- The lake is almost nothing but turquoise strokes. https://www.leopoldmuseum.org/en/collection/highlights/145

## What I took
- Nine public domain scans, see `CREDITS.md`. Four figures were cut out by hand-drawn outlines, 32 flowers one by one.
- Birch Forest, Blooming Poppies, Attersee and Cottage Garden were each split into a far and a near layer, along his brushstrokes.
  What a near thing hid was filled from the same height of the same picture. The birches and the lake are mirrored.
- The portrait of Emilie Flöge ends in the middle of her hair. The top of her head was finished from its own strokes.
- The skin in the Kiss was made warmer, because the scan is cool.
- From the Stoclet frieze only the idea of a tree of spirals, from Fritza Riedler's portrait only that of a mosaic halo.

## What is original
- Each robe is cut along its ornament into loose pieces with gold backs, fewer and larger ones for small windows. At rest it
  is the painting. On every beat one wave leaves the heart, and a landed word sends a ring of light.
- After a finished line the robe takes off as one ribbon, shoulder first, winds into a golden spiral that parts around the
  line being sung, and dresses the figure again from the hem up. Dark cloth stays on all the time. In the Kiss it is
  embroidered in gold with both bodies, the man's rectangles and the woman's circles, traced from the painting.
- The sunflowers turn their heads to whoever sings, in any window, and make room when there are words.
- The tree is drawn by a shader. Each beat of the count uncoils one low spiral and a part of the crown.
- The meadow opens in rings below the word that landed. The halo opens with the voice.
- When the crowd chants, meadow, sunflowers and the spirals of the count climb onto its band and get smaller.

## Files
- `theme.gd` words, frame, numbers, title. `painting.gd` one window. `tree.gd` the tree. `garden.gd` the sunflowers.
- `*.robe`: little-endian; number of corners, number of indices, then places, picture places, two sets of four floats, indices.
- `*-still.webp`: white where a figure keeps still. `*-near.webp`: the near layer of a landscape.
