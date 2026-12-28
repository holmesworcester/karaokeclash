# The letters of Mammoth Works

One alphabet, twice. Every letter is a machine or a part of one that has that shape already: A is a pair of compasses, H a
windlass, M a weight on a rope over two pulleys, U a magnet, X a windmill, 0 a driving chain.

## For the crowd
- `art/letters.webp` holds the drawings, cut into 169 parts, as three pigments (warm brown, the mic's color, ink) that
  `letters.gdshader` mixes. `art/letters.json` says for each letter how wide it is, how much room it needs on both sides
  while it works, and for each part where it is, its pivot and its motion. A letter is 100 units high.
- `letters.gd` hangs in the crowd's own sheet and draws a letter wherever `core/crowd.gd` has laid one out. The theme adds
  it in `_ready` and takes it away when it goes. Each word is a group of its own, so that it can turn to glass as a whole.
- `MammothShout.ttf` is the font that the crowd measures with. The drawn letters are only room in it. Whatever has no
  drawing, such as a bracket, is there as a plain letter and is painted by `chant.gd`.
- E, L, O, S and T have a second form for every other time that they come in a shout. Accents are small parts of their own.
- The letters take the four mics' colors in turn.
- All motion is a function of the beat (`moved` in `letters.gd`): wheels turn in a quick step that starts on the beat, and
  pistons, weights and nuts are at their end on it.

## For the lyrics
- `MammothParts.ttf` has the same skeletons as a plain, sturdy slab: cut corners like a bolt's head, nuts for dots, rivets,
  and an o with low teeth that are nearly gone at the size of four windows. 147 characters with kerning. Besley steps in
  for all others. Lines sit at the same height as in Besley.
- `TYPE` in `theme.gd` is its name and its size next to Besley's. It is narrower than Besley, so it can be 6% larger before
  any line gets wider: of 70 lines the tightest one allows 6.2%, and half of them allow 9.6%. `["BesleyBold", 1.0]` goes back.
- Compared with Besley as pictures with blur and noise, 35 pixels high: a letter is still nearest to itself in 94.9% of the
  cases, in Besley in 94.1%. At the same size as Besley it would be 92.6%. This is a rough measure, not a test with readers.

## Colors on light paper
Dark ink `(0.125, 0.085, 0.075)` before a word is sung, 16 to 1 on the paper `(0.984, 0.972, 0.940)`. Sung words take the
mic's hue at full strength, as dark as it needs to be for 5 to 1. Gold leans to orange, because a dark yellow is olive.
The rim is bare paper, 0.24 wide, and keeps drawings away from the words. The dots of the count have a rim of ink.
`_look` and `deep` in `theme.gd` do this.
The color of the paper is written in `theme.gd`, `letters.gdshader`, `chant.gd` and `washes.gdshaderinc`: keep them the same.

## Credits
Both fonts and all the drawings were made for this theme with a small pen written in Python (cairo, numpy, shapely), and
fontTools put the outlines into the files. No letter is copied or traced from a book or from another font. Besley Bold was
measured for its height and its width, and is only the fallback.
