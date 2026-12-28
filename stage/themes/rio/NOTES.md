# Rio at Dusk

A helicopter circles the statue on Corcovado. Each window is a camera of its own, further round the same circle.

## What the research found
- The statue is 30.1 m tall on a base of 8 m, its arms span 28 m, and it looks east over Botafogo at the mouth of the bay:
  https://structurae.net/en/structures/christ-the-redeemer
- The summit is about 700 m high. The 30 m radar heights blunt it to 524 m and the Sugarloaf to 328 m, so both were shaped
  again to their surveyed heights from the map. Heights: https://copernicus-dem-30m.s3.amazonaws.com
- What covers the ground, at 10 m: https://esa-worldcover.org. 110,000 houses, the roads, the coast and the outline of the
  terrace: https://www.openstreetmap.org
- In aerial photographs the mountain is dark forest, the city is pale and stands in the valleys like water, and the far
  ranges are flat shapes that fade into the haze. At night the beaches are the brightest lines.

## What was taken from it
- Heights, houses, roads, coast and forest are where they are. Sugarloaf, Urca, Botafogo, Niteroi and its bridge, Lagoa,
  Copacabana, Ipanema, Dois Irmaos and Tijuca come past in the right order.
- The sun sets where it does in Rio in December, at 247 degrees.

## What is original
- The bake (`bake/`, see `HOW.md` there): a painter casts rays over the whole region from the summit and stores color, sun,
  water and lamps by compass and distance. So 34 km of city cost one mesh and two pictures, sharp near and coarse far.
- The statue: a robe, a mantle that falls from one shoulder, hanging sleeves, a bowed head and open hands, all from formulas.
- The light: land and city keep their own colors. The sky, the floodlight, the searchlights and the frame carry the mic's.
  The four lamps at the statue's feet stand where they flatter each camera: warm from the left, the mic's from the right.
- The flight: a song opens with a glide out of the distance. A turn begins with a close pass by the head and a hand, and a
  good line swings the camera out over the city. Without words it sinks, and the statue stands against the sky.
- The answer to the singer: each word that lands sends a wave of light through the streets, hills and bay in view, and one
  quarter after another stays lit behind it, in its own dusk. The voice is a lamp on the statue and in the searchlights, on
  the camera's side. A good line brings shells, a great wave and the swing outward. Silence leaves the evening calm.

## Good to know
- `theme.gd` directs, `land.gd` builds, `light.gd` holds the shaders. Three and four windows use the `_small` land.
- The fourth channel of `far_color` is water, of `far_glow` and `near_color` sun.
- When the crowd's band comes up, the horizon rises with it, so that the statue stays in sight.
- The core clocks only the main picture. `tick` adds what the cameras cost, so that the governor and the check see it.
- The searchlights and fireworks are imagined. The boats, cars and birds are placed at random where such things are.
