# The endless floor: notes

## What the research found

- Casino carpets are loud mainly because pattern hides stains and wear, and because one plain color would make a vast
  room look like a warehouse. That they trick people into playing is a tale without evidence.
  https://www.casino.org/news/vegas-myths-re-busted-casino-carpets-are-designed-to-trick-you-into-gambling-more/
  and https://www.reviewjournal.com/life/watch-where-you-step
- Two schools of casino design: a low maze of machines (Friedman), and high rooms with plants and running water (Thomas).
  https://en.wikipedia.org/wiki/Bill_Friedman and
  https://gizmodo.com/how-casinos-use-design-psychology-to-get-you-to-gamble-1667182023
- No clocks and no windows: https://www.casino.org/news/vegas-myths-busted-casinos-sunlight-and-clocks-to-trick-gamblers/
- Indoor skies are plaster vaults with painted clouds, lit from behind the cornice so that they pass through a day.
  https://colorkinetics.com/global/showcase/caesars-palace-forum-shops
- Photos found through https://openverse.org were looked at for light and pattern: curling leaves and beaded medallions in
  carpets, black cabinets with bright faces, amber columns, warm windows under a teal sky. None is used here.

## What it took from that

Low halls open into high ones, so each archway is a small surprise. The painted sky is bright at its edges, where the
lamps are. Carpets stay under the words. The street clock has no hands, the gondolas and card tables have nobody, and the
reels turn by themselves.

## What is original

Everything. `art.py` draws all pictures from its own geometry (`python3 art.py` makes them again). `halls.gd` builds the
halls and `*.gdshader` lights them. No real casino, machine, sign or sculpture was copied. The type is Righteous and
Limelight, both SIL OFL, with their licenses in `stage/fonts`.

## How it works

- Every window has its own eye on the same five meshes. `pane` marks its rectangle in the stencil, and all windows are in
  one 3D pass. Halls are 32 metres and end in the same arch. Further halves are plainer, the last is only a shell.
- `light.webp` is lamplight and neon on every floor, baked by `art.py`. Walls, marble and brass read it too.
- `dusk` follows heat: the sky turns, the far floor curls, cards whirl. `power` follows the voice, `pay` a hit.
- The fountain: the middle jet is the voice, the outer rings are the beat.
- A great line is a `wonder` of 7 seconds: a chandelier comes down, reels and cards agree, the painted sky opens.
- `quiet` turns the house lights down behind the words. Three and four windows have no bloom: halos do its work.
