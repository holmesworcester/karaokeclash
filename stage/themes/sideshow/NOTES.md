# Sideshow

A sideshow driven by kittens: a wet crossing in Oakland at two in the morning, or a famous square in another city.
Everything is built in 3D from code: no models and no textures come from outside. Only the streets are real data. All windows look at the same pit, each through a camera of its own.

| File | What it has |
| --- | --- |
| `theme.gd` | Puts it together: lights, signs, windows, words, the title as a freeway sign, and how much it may cost |
| `ride.gd` | The car they drive: how it slides, leans and steers against the slide, its seven kittens, smoke and rubber |
| `garage.gd` | The local car of each city as lists of numbers, its cabin, and the cameras inside it |
| `car.gd` | The bodies, wheels and paint of all four kinds of car |
| `kitten.gd` | One kitten with shells of fur, posed by its shader; and the night's light for whatever has fur |
| `ring.gd` | The crowd, and twelve parked cars. The long ones hop on the beat |
| `eye.gd` | Who holds each camera, and when it cuts |
| `lot.gd` | Sky, wet asphalt, downtown, port, bridge, train and neon |
| `smoke.gd` | Tire smoke, sparks, fireworks, shine, beams and skid marks |
| `solids.gd` | Builds meshes |
| `cities.gd` | Which city the pit is in: the names it hears in the lyrics, and at which bar |
| `town.gd` | One city around the pit, from its map and its landmarks |
| `hills.gd` | Land at its true shape by day: ground, sun, woods, houses, Sutro Tower, bridges and fog (San Francisco) |
| `street.gd` | One square as it stands: every building, road and roof from the map, no made landmarks |
| `kit.gd` | The shapes that landmarks are made of |
| `cities/` | A square and its landmarks (`<slug>.json`), its streets (`<slug>.map.json`), and `KIT.md` |
| `chant.gd` | The crowd's shout, stamped on a license plate |

What the music does:

- Every word that lands gives gas: the car kicks, spits fire and shoves its tail out. A held note does more.
- A line sung well sends fireworks over the roofs.
- While a mic sings, its camera stays close to the car. In between it goes back to the crowd and the city. It cuts on bar lines.
- Every singer has another camera angle. No two windows have the same shot, and a camera that is about to cut looks for
  a side of the pit, or a distance, that the others do not have (`_pick` in `eye.gd`). When the city changes one window
  gets the view the place is known for, each singer in turn, and the others look elsewhere. With more than one window
  up, one of them may take a far shot even while its singer sings.
- The neon under the car, the smoke and the phones have the color of the mic in whose window they are seen. A shader
  finds its window by the nearest camera (`window_of`).
- Every 16 bars the car swings round and goes the other way.
- **Single screen** switch (`theme.json` `switch`, opt-in): keeps one full-screen 3D camera across the entire pit (with underglow and smoke following the active singer's color) and places 2–4 mics' lyrics in the corners behind translucent scrims with mic-colored accent bars.

What keeps it cheap: the crowd stands in sectors, so a camera leaves out those behind it. Far kittens have fewer shells
of fur, and the ones in puddles have one. These windows are pictures of their own, which the governor does not measure,
so `_mind_the_gpu` does.

The two photographs on the hoarding, `meow.webp` and `sit.webp`, are read from `../kittens/cats`. They are by D Coetzee
(CC0); see `../kittens/CREDITS.md`.

## Cities

- A song whose lyrics name three or more cities is a tour: the pit jumps to each one on the bar where it is sung,
  starting with the first. "The Sound of San Francisco" is why. Otherwise a city in the song's title sets the
  place, and without one it stays in Oakland.
- `KARAOKE_CITY=rome` (the desk's environment) or `--city=rome` (the stage) holds one city for every song.
- New cities: `scripts/city-scene new Rome Sydney "Mexico City"`. It finds each place, takes reference photos from
  Wikipedia, has `claude -p` model the landmarks, fetches the streets from OpenStreetMap and renders, and the
  modeller looks at the renders and corrects them. It needs the network, `claude` logged in and `xvfb-run`.
  Look at the pictures it names before you keep a city.
- Where OpenStreetMap has few buildings (Baghdad has six round Tahrir Square), plain made-up houses fill the ring.
- Every city is shown as it stands (`street.gd`): the `street` block in its file and `<slug>.street.json` from
  `scripts/city-scene street SLUG`. A famous building is there if the map has its shape, as London's does. One
  national tower or building may stand far off on the skyline (`backdrop`).
- `KARAOKE_CITY_LOOK=models` (or `--look=models`) shows the older version: made landmarks, moved close.
- No sign names the city: the crowd chants it.
- Every city has a local car (`"car"` in its file, `cities/KIT.md` lists them), and Oakland keeps the convertible. In
  Moscow two cuts of three are from inside the car (`"inside": true`). The parked cars are the same everywhere.
  A car's shape takes 0.1-0.3 s, so it is made on another core (`Garage.ahead`), and the rest within a frame.
  `godot --path stage res://tools/car_shot.tscn -- --cities=rome --out=DIR --alone` draws a car from all sides.
- To draw on the graphics card under `xvfb-run`, set `MESA_VK_WSI_DEBUG=sw`. Without it the engine draws in software
  and takes minutes.
- `scripts/city-scene shot SLUG --out DIR` draws stills. `mise run test-city-sideshow` checks every city.
- San Francisco has two places, both in afternoon sun (`hills.gd`, data by `scripts/city-scene hills SLUG`):
  `san-francisco` is part of the way down the north side of Twin Peaks, with the peak and Sutro Tower over the pit, and
  `san-francisco-market` is Market Street at 9th, by Civic Center, with Sutro Tower at the end of the street. San
  Francisco is the hill, and `KARAOKE_CITY=san-francisco-market` makes it Market Street. At Montgomery and Kearny the
  towers hide Sutro, so it is at 9th.
  Ground from the open terrarium elevation tiles, streets, houses and woods from OpenStreetMap, patchy fog on mapped
  paths, and the Mission and downtown clear. The camera moves are written in the city's file (`cities/KIT.md`).
- Each takes about 0.8 s to build, once. At 1080p on this machine's graphics card a frame took 3.7-6.6 ms on the hill
  and 3.0-3.8 ms on Market Street, against 2.5 ms in Paris; with four windows 7.1-8.8, 6.0-6.3 and 4.6 ms.
- By day there is less dusk behind the words, which turned the sky grey, and more shadow round each letter.
  Run stills by hand with `--alone`, or the
  stage listens on standard input for the desk and may quit early or not at all.
