# Cathedral: notes

## What the research found

- The high Gothic elevation has three storeys, arcade, triforium and clerestory, and Chartres set the pattern:
  <https://en.wikipedia.org/wiki/Classic_Gothic>.
- Girona has the widest Gothic nave, about 23 m: <https://en.wikipedia.org/wiki/Girona_Cathedral>. A screen is wide, so
  this nave is 20 m wide and 31 m high, near that shape rather than Cologne's narrow one.
- Tracery is nothing but arcs and straight lines: <https://emis.dsd.sztaki.hu/journals/NNJ/conferences/N1996-Artmann.html>.
  For an equilateral arch of half span a, over two arches of half span a/2, the circle that touches all of them has the
  radius a/2 and stands a * sqrt(5)/2 above the springing. I worked that out, and `traceried` repeats it inside itself.
- Glass around 1200 is cobalt blue and copper ruby, medallions on a lattice within a border, on iron bars:
  <https://en.wikipedia.org/wiki/Stained_glass_windows_of_Chartres_Cathedral>.
- Frederick H. Evans (1853 to 1943) photographed Ely: <https://www.artic.edu/artworks/215585> and
  <https://www.artic.edu/artworks/215584>. They show what makes stone look Gothic: bundles of thin shafts, mouldings that
  run side by side, ribs that fan out of one capital, dark piers in front of a bright end, and a pulpit stair on a pier.
- The great winged altars are 11 to 13 m tall: <https://en.wikipedia.org/wiki/Veit_Stoss_altarpiece_in_Krak%C3%B3w>.
  Strasbourg's pulpit was carved about 1485: <https://en.wikipedia.org/wiki/Hans_Meiger_of_Werde>.

## What is taken from it

The storeys, the tierceron vault, the winged altar, the rood screen, twelvefold roses, the palette, and pictures from two
real altarpieces (see `CREDITS.md`). No building is copied, and the measures are mine.

## What is original

The endless dark nave, where only glass, gold and flames give light. On each beat of the count one of the altar's four
wings swings open, and a quarter of the nave lights up behind it. Inside stands the rose. When a line lands, a twist and a
wave of light run through the stone from there to the singer. The altar comes up to whoever sings, and sinks back into the
dark afterwards. A pulpit, a rood screen, carved stalls and side chapels pass in turns. The candles answer the voice.

## How it works

- `glass.py` draws the windows, the rose, the wings' outsides and the stone. A picture says how much light comes through
  glass of the mic's color, of its accent and of pale glass, so one window serves four colors.
- `mason.gd` cuts mouldings, `works.gd` builds the furniture from them, and `nave.gd` stands it all in endless rows.
- The light on the floor and the piers is the real pattern: each point looks back along the sunbeam to its window.
- All naves share one picture and one pass. Each has its own perspective, made in the vertex shader, and its own slice of
  the depths. A ring drawn first closes that slice outside its window, so nothing spills over and hidden stone costs nothing.
