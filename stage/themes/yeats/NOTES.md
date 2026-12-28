# Strand race: notes

Asked for: "the art of Yeats". Read as Jack B. Yeats (1871 to 1957), the painter, with the world of his
brother W. B. Yeats behind him: Sligo, a table mountain, the host that rides out of the hills.

## What the research found

- The Cuala Press printed his broadsides from 1908 to 1915 on a hand press, three pictures to an issue, two of them
  colored by hand. Pirates, circus, travel, horses and country races come back all the time.
  https://ardmore.library.villanova.edu/jack-butler-yeats/a-broadside , https://omeka.conncoll.edu/exhibits/show/cuala
  The pages have a fat slab title, a heavy black rule around each picture, black line and two or three flat tints.
- Late in life he laid paint on with a knife, left bare canvas between the slabs and cut details with the brush's handle.
  https://www.waterman.co.uk/artworks/4720-jack-b-yeats-the-tide-receding-1946/
- One color rules a late picture, and figures are a few hard strokes against a huge sky and sea.
  https://madegooddesigns.com/jack-butler-yeats/
- Horses still race on the beach at Laytown when the tide is out: https://en.wikipedia.org/wiki/Laytown_Racecourse
- Ben Bulben is a table with steep, fluted sides: https://en.wikipedia.org/wiki/Benbulbin

## What this takes from it

Period and technique only: print and paint, a rule, slab type, a race on a strand, one ruling color per window.
His pictures are protected in Europe to the end of 2027. None is copied, traced or in this folder, and no verse is quoted.

## What is original

- Every picture. `python3 bake.py` draws them all: `horse.py` and `scene.py` cut them in wood and lay them on with
  `knife.py`, a small palette knife with streaks, ridges, a dry end and light from the upper left.
- The horse is rigged. Its stride follows joints traced from Muybridge (see `CREDITS.md`). At ease, pawing, rearing and
  leaping are our own poses.
- Each slab of paint has a time at which it arrives. The live shader shows those whose time has come, so a window
  turns from print to paint stroke by stroke, driven by the hits of its singer (`ride.gd`).

## How it moves

A stride is a beat, and the sand moves exactly one stride under it. Every hit lays a slab on the sand. A good line
brings one more pale rider along, up to six in a wide window. A starting post counts 4 3 2 1 and is left behind.
