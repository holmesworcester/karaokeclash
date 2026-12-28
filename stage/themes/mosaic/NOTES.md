# Ten Thousand Stones

The ask: "Also ancient greek mosaic".

## What the research found

- Pebble floors at Pella, about 300 BC: the Stag Hunt, signed by Gnosis. River pebbles in cement, light figures on a dark ground, shading
  by tone, a floral border inside a wave border. https://en.wikipedia.org/wiki/Stag_Hunt_Mosaic
- Opus vermiculatum: rows of tiny stones that follow the outline, and a halo of ground-colored rows round each figure. The earliest known
  is from Thmuis, about 200 BC. https://en.wikipedia.org/wiki/Opus_vermiculatum
- Delos: 354 floors, most from the late 2nd and early 1st century BC. Stones of about 8 mm, under 4 mm in the fine parts. Dolphins, theatre
  masks with ivy, Dionysos on a big cat, waves and meanders. https://en.wikipedia.org/wiki/Mosaics_of_Delos

Photos on Wikimedia Commons (Houses of the Dolphins, the Masks and the Trident, Stag Hunt) were only looked at. None is in this folder.

## What I took

The craft: rows that run with the form, the halo, dark mortar, stones that sit a little uneven and so glitter, the Greek key, the running
wave, and the stock figures of these floors: masks, dolphins, octopus, panther with vine leaves, owl with an olive branch, winged horse.

## What is original

Every figure. `figures.py` holds the drawings as curves and `setter.py` lays the stones, about 1000 to 1600 a figure. No picture was
traced or copied. To set them again: `python3 -B figures.py` (needs numpy, scipy and Pillow, about 70 seconds).

## How it plays

- Resting: an animal fills the floor, and every 32 beats all floors tumble into the next one.
- A turn coming: the animal breaks up and lands as a theatre mask, the floor warms, the key fills from the foot up, and two round stones
  count down.
- Singing: the mouth opens with the voice, the brows rise with the pitch, the eyes follow the words, stones fly out of the mouth, and each
  beat runs over the floor as a ring.
- A good line: gold rings, leaping dolphins, a laurel that grows and turns to gold. Nothing is ever written.
- Wide windows: two chariots race through the surf toward the mask, and jump at a finished line.
- While the crowd chants the floor rises onto its band, and the face looks out between the lines.
- Behind the lyrics every stone shows its dull side, so the picture goes on there and the words still win.

The font is Alegreya Sans Black (SIL OFL).
