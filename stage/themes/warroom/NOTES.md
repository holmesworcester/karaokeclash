# Situation room

One idea: a command hall takes a song dead seriously. What comes over the horizon is the next word, and it goes off as a flower.

## What I looked at

Photographs of real halls, made by the US government and marked public domain on Wikimedia Commons (none is in this folder):

- https://commons.wikimedia.org/wiki/File:AirDefenceOpsCenter1.jpg, SpaceDefenceOpsCenter1.jpg, SpaceSurveillanceCenter1.jpg:
  rows of consoles seen from behind, round scopes, fields of square lit buttons, amber among white.
- https://commons.wikimedia.org/wiki/File:Eidophor_display_Mission_Control_Center_Houston.jpg and
  Mission_Operations_Control_Room_during_Apollo_9.jpg: a wall made of several screens with dark seams, and people as dark backs.
- https://commons.wikimedia.org/wiki/File:Iconorama5a.png and https://en.wikipedia.org/wiki/Iconorama: a wall map centered on a
  pole with a fine grid, drawn by a machine that scratched lines into a coated slide, and a small column of alarm levels.
- https://commons.wikimedia.org/wiki/File:NTDS_console.jpg: range rings and simple signs for each track.

## What I took

- The hall from the back row, the wall of screens, the buttons, the pen that draws the map at the start of a song.
- The round map projection. Each window looks at one ocean, so the words lie on open water.
- The alarm column. Here it climbs from 5 to 1 for good singing only, and never as a punishment.

## What is my own

- Two triangles per word leave the corners a bar early and meet on the beat. A hit opens a flower there, a line one as wide as the sea.
- The voice runs out along the ledge as a wave, and through the desks: it fills their buttons and lifts them as it passes.
- For the best lines the crew throws its arms and papers up and turns round to stare at us, and two squadrons leave the map.
- The chief stands with coffee while nobody sings, raises both arms for the count and conducts the song.
- Four lamps and two keys count in, and rise with the chief when the crowd chants. The status board has never had anything to report.

No set, screen, sign, name or line from any film was copied or looked at. No city, flag or country is named, nothing is ever destroyed,
and the triangles start in the sea and end in the sky.

## How it is made

- `hall.gd` is one window's hall, `shapes.gd` builds desks and people, `looks.gd` holds the shaders, `theme.gd` ties them to the song.
- All windows share one 3D scene. Each hall projects itself into its own window, so four windows cost one pass.
- `seas.py` bakes `seas.png` from Natural Earth's coastlines: `python3 -I seas.py ne_110m_land.geojson seas.png`.
