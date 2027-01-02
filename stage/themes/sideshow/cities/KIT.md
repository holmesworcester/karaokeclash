# Writing a city

`<slug>.json` is one square and its landmarks. `<slug>.map.json` holds the real streets and comes from
`scripts/city-scene map <slug>`; never write it by hand.

```json
{
  "name": "Paris",
  "square": "Place du Trocadéro",
  "aliases": ["paree"],
  "at": [48.8623, 2.2885],
  "face": 135,
  "sky": {"low": "#4a2410", "mid": "#141030"},
  "omit": [[48.8584, 2.2945, 90]],
  "landmarks": [
    {"name": "Eiffel Tower", "at": [0, -170], "height": 80, "width": 34, "turn": 0, "parts": []}
  ]
}
```

- `at`: latitude and longitude of the middle of the square, on open ground. `face`: the compass bearing from
  there to the first landmark. The map is turned so that this is straight ahead.
- `aliases`: other spellings that lyrics may use. Never a word that lyrics use for something else ("la", "dam"); put
  such a one in `maybe`, which counts only when it is sung right beside another city. `omit`: [lat, lon, metres] circles where the map's buildings are
  left out, because a landmark from the kit stands for them.
- `crossing`: true only if the middle is a painted street crossing, as at Shibuya. Else it is paved.
- `sky`: the glow at the horizon and above it. It is night. Keep both dark.

## `car`: what the kittens drive

```json
"car": {"kind": "ds", "plate": "510 MIA 75", "plate_color": "#0c0c0e", "plate_ink": "#e8e8e4"}
```

The car this city or country is known for. One of:

| `kind` | What it is |
| --- | --- |
| `lada` | a small square Soviet saloon, cherry red: Russia and its neighbours |
| `ds` | a long French saloon with a white roof and covered back wheels |
| `mini` | a tiny British one with a Union Jack on the roof |
| `cinquecento` | the smallest, Italian, with kittens standing out of its open roof |
| `trabant` | the little East German one |
| `daf` | a small Dutch one, orange, with a bicycle on the roof |
| `sahin` | a white Turkish saloon, lowered, with a blue bead on the mirror |
| `passat` | a square saloon as an orange and white Middle Eastern taxi |
| `trueno` | a white and black Japanese coupé with pop-up lamps and a tofu shop's name |
| `gusheshe` | a red South African coupé, the one that spins at shows there |
| `ute` | an Australian muscle car with a load bed |
| `mustang`, `nova` | American muscle: a dark green fastback, a green coupé with white stripes |
| `impala` | a candy-colored lowrider on gold wire wheels that hops: Los Angeles, Mexico |
| `cadillac` | pink, open, with fins: Memphis, Havana |
| `checker`, `patrol` | New York's old yellow taxi, an old black and white with a loudspeaker on its roof |
| `pickup` | a big truck with longhorns on its hood and kittens in the bed: Texas |

Leave `car` out if none of them belongs there, and the city gets its country's, or the convertible from Oakland.
`plate` is what the plate says: at most 11 signs, in the local pattern, with a cat's word in it if one fits.
`paint` and `second` are other colors, as #rrggbb. `"inside": true` films most of it from within the car.
No maker's name or badge is ever drawn. A new kind is a list of numbers in `garage.gd`; add it to `CARS` in
`scripts/city-scene` and here. `godot --path stage res://tools/car_shot.tscn -- --cities=SLUG --out=DIR --alone`
draws a city's car from all sides.

## `street`: what is shown

The pit normally shows the square **as it stands**: every building from the map at its true place and size. No
landmark is made by hand there, except one far off on the skyline. The `street` block says how it looks, judged
from photos of the square:

```json
"street": {
  "walls": ["#d8c8a4", "#c8b48e"], "roofs": ["#5a626e"],
  "roof": "mansard", "window": "tall", "bay": 2.2, "towers": "stone",
  "sky": {"low": "#48304a", "mid": "#141c40"},
  "backdrop": ["Eiffel Tower"]
}
```

- `walls`, `roofs`: the usual colors, used where the map names none. `roof`: `flat`, `hipped`, `gabled`, `mansard`
  (the usual roof where the map names none). `window`: `sash`, `tall`, `gothic`, `glass`. `bay`: metres from one
  window to the next. `towers`: `glass`, or `stone` where tall buildings are old ones.
- `screens`: only for a square with video hoardings: within how many metres they hang (Shibuya, Times Square).
- `backdrop`: at most one name from `landmarks`: the tower or building that says which country this is. The engine
  stands it far off, small, just over the roofs. Leave it out if the map already has it near the square.
- `hero`: optional `[x, y, z]` the cameras look at, for a famous building that the map itself has nearby.

The landmarks you model below are used for the backdrop, so the one named there matters most.

## Space

Meters. The car spins at (0,0,0). `-z` is ahead, `+x` is right, `y` is up. A ring of parked cars and the crowd
fill the circle of radius 19, so **nothing may stand closer than 25 m** to the middle.

A landmark's `at` is `[x, z]` in the scene. Its `height` and `width` are the size it has in the scene and must match
its parts: the cameras aim by them. Its parts are placed relative to it, with y = 0 at the ground.

**Composition matters more than true distance.** Shrink and move landmarks so that they read from the square:

- The first landmark: straight ahead, `x` between -20 and 20, `z` between -90 and -220, and its height 0.3 to 0.45
  times its distance. Taller and its top leaves the picture; lower and nobody sees it.
- A second one: off to the left or right (for example `at: [-110, -90]`), a third farther off. Up to four.
- Far hills or mountains: `z` near -350 to -450.

## Parts

Each part is `{"k": kind, "at": [x, y, z], "c": "#rrggbb", ...}`. `at` is the foot of the shape (the middle for
`ball` and `wheel`).

| `k` | Needs | Is |
| --- | --- | --- |
| `box` | `size` [w,h,d], `top` (share of the width up there, default 1) | a block; `"windows": true` for rows of windows |
| `tower` | as `box` | a block with lit windows |
| `cyl` | `r`, `h`, `r2` (top radius), `sides` | column, cone, spire; `sides: 4, r2: 0` is a pyramid (r is to a corner) |
| `dome` | `r`, `h`, `onion`, `sides` | dome or onion dome |
| `lathe` | `profile` [[radius,y],...], `sides` | any turned shape |
| `ball` | `r` | a sphere |
| `beam` | `from`, `to`, `r` | a strut: lattice towers, ribs, braces |
| `tube` | `points`, `r`, `closed` | a curved strut: arches, the legs of a tower |
| `prism` | `outline` [[x,y],...], `depth` | any flat silhouette with thickness: gables, pediments, mountains, statues, roofs |
| `arch` | `size` [w,h,d], `opening` [width, height] | a wall with a round-headed doorway |
| `wheel` | `r`, `spokes`, `cabins`, `cabin` (color) | a big wheel |
| `cables` | `from`, `to`, `sag`, `deck` (y), `lights` | suspension cables with lamps |
| `screen` | `size` [w,h], `power` | a glowing hoarding facing +z that changes on the beat |
| `text` | `text`, `size` (letter height), `lamp`, `font` | glowing letters facing +z. Fonts: Anton, Bungee, LilitaOne, BarlowCondensed |
| `clock` | `r` | a lit clock face facing +z |
| `palm`, `tree` | `h` | |

Light: everything is floodlit; `"glow": 1.4` is brighter, `0.4` dimmer. `"lamp": 3` makes it shine by itself
(windows, beacons, gilding that sparkles). `stripes`: a list of colors round a `dome` or `lathe`, with `turns`
(how many stripes) and `twist`.

Repeats, on any part: `"row": [n, dx, dy, dz]`; `"ring": [n, radius]` around `at` (`from` turns the ring, in
degrees); `"mirror": "x"` or `"z"` adds the mirror image about the landmark's middle. `turn` is about y and `tilt`
about z, in degrees.

## What makes it recognizable

Get the silhouette right first, then the two or three features that everybody draws: the lattice and the flare of the
Eiffel Tower, the clock faces and pointed roof of Big Ben, the colored twisted domes of St Basil's, the green
quadriga over six columns of the Brandenburg Gate. Use the building's own colors, floodlit. 40 to 300 parts per
city is normal. Add its own street furniture in the near ring (radius 26 to 45, to the sides): palms, neon signs,
red phone boxes, lanterns. Words on signs name the place or are cat puns, like `LE MEOW`.

## The true shape of the land

A city with a `"hills"` block is shown in daylight with the real land round it, out to `far` metres (`scripts/city-scene
hills SLUG` writes `<slug>.hills.json`, `.lights.png` and `.fog.png`; `hills.gd` draws them). San Francisco has two:
below the top of Twin Peaks, and Market Street.

- `at`: where the pit is. On a hill, choose open ground *below* the top, so that the hill and the tower stand over it.
  `streets`: how far out the small streets go. `grass`: the two greens or golds of open ground, for the season.
- `street`: true where the pit is in a street. What is within 340 m then comes from `<slug>.street.json`, so make that
  first (`city-scene street SLUG`). Houses throw real shadows, from `<slug>.roofs.png`.
- `towers`: a three-legged broadcast mast (`at`, `height`, `turn`). `bridges`: one hung between `ends`, with `towers`
  at those shares of the way. `groves`: `[lat, lon, metres]` circles of trees where the map has no wood but there is one.
- `fog`: the paths it takes in from the ocean, each a row of `[lat, lon, half width in metres, top in metres above the
  sea, how thick from 0 to 1]`. Where no path goes it is sunny.
- `views`: the camera's moves, taken in turn, and never the same one in two windows. `at` and `up` (metres above the sea) are what it is about. The rest are
  pairs, from the start of the move to its end: `dist` metres back from the middle of the pit and `high` above it;
  `swing`, degrees round from where the car is right in front of `at` (180 is the far side); `tilt`, degrees up; `lens`,
  the height of the picture in degrees. `hold` instead of `lens` keeps the car the same size however far back the
  camera goes, so that what is behind it grows. `bars` is how long it takes, and `busy` lets it be used while somebody
  sings. Inside the crowd, stay within 9.5 m. The tests fly every move and say where one goes through a house.

The sun is in the west, 22 degrees up, in three places that must agree: `SUN` in `city_hills.py`, `lot.gd`, `hills.gd`.

## More than one place in a city

A spec with `"spot_of": "<slug>"` is another place in that city. The pit goes there only when it is asked for:
`KARAOKE_CITY=san-francisco-market` makes San Francisco Market Street, also on a tour. `street.boulevard` lays streetcar
tracks, wires, old streetcars and three-globed lamps along a wide street.
