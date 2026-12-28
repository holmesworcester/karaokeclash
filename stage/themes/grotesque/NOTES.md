# Faces under the Ledge

One idea: a carved face sleeps in the wall, shoves against it on the count, breaks out and sings.

## What the research found
- Corbels hold up a ledge in a long row, and each is a different creature. Kilpeck in Herefordshire keeps a
  famous set of the 12th century. Big round eyes, simple swelling forms, few details.
  <https://en.wikipedia.org/wiki/Kilpeck_Church>, <https://en.wikipedia.org/wiki/Herefordshire_School>
- Photographs of them, only looked at: <https://www.geograph.org.uk/photo/2782344>,
  <https://www.geograph.org.uk/photo/6602433>, <https://www.geograph.org.uk/photo/6833013>
- Misericords hide under the folding seats of a choir: black oak, polished on the ridges and dark in the hollows.
  Beverley Minster has 68 from 1520, with a fox that preaches to geese. <https://beverleyminster.org.uk>
- The usual company: Green Men with leaves from the mouth, fools who pull their mouths wide, pigs, foxes, owls,
  wild men, monks. A gargoyle is a spout, a grotesque is not.
- Further reading that I link but did not get to read: Bond, Wood Carvings in English Churches,
  <https://www.gutenberg.org/ebooks/43530>

## What I took
- The types, the row under a carved ledge, the two materials (limestone and oak take turns between the mics),
  dirt in hollows, worn ridges, and one low candle that makes shadows crawl.
- Left out: the explicit figures that some churches have, and anything from an altar or a saint.

## What is original
- Every carving and texture. `sculpt.py` models them as solids in numpy (`clay.py`), turns them into nets, and
  bakes the shadow from eight sides, the hollows and the wear into the points. No photograph or scan is used.
- `carving.gd` mixes those eight shadows for wherever the candle is, so a real-time shadow is not needed.
- Each carving also holds three coarser nets for small windows, and loads in its own frame, so opening never stalls.
- Run `python3 sculpt.py` to make all of them again, or `python3 sculpt.py fox` for one.

## How it answers a singer
- Turn near: one eye opens. Count: each beat lights a candle, opens a face and is a shove that cracks the wall.
- Singing: the face fills the window, the mouth follows the voice. Hits knock off chips, held notes pop the eyes.
- During a chant he leans in beside the words, or ducks where they leave no room, and the small faces sing.
- A streak brings more faces through the wall, and the row sings along. Gargoyles spit on the beat.

Font: Grenze by Omnibus-Type, SIL Open Font License, <https://github.com/Omnibus-Type/Grenze>
