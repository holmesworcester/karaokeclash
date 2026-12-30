# Four cathedrals: notes

Whoever sings alone is in Reims. The buildings are medieval, their glass may be from any time. Heights and dates are from the articles on
each cathedral in the French and the English Wikipedia; what is only read from photographs or guessed is marked.

- **Reims**, 1211 to about 1300. The nave is 38 m high and 14.65 m wide. Its wall has an arcade, a dark passage behind four arches, and the
  first bar tracery, which Villard de Honnecourt drew while it was being built. The west wall is lit from top to bottom: a rose of
  12.5 m, about 1270, twelve petals; a gallery; and a rose in the doorway, among rows of figures. Heights in that wall are read from Jacques
  Cellier's drawing of 1583 to 1587 and from photographs. Which figure stands in which niche is a guess.
- **Wells**, begun about 1180, dedicated in 1239. The nave is only 20.4 m high. Its gallery runs on without a break at the piers, which are
  bundles of shafts. The scissor arches of 1338, by William Joy, hold up the tower. Behind them is the Golden Window, about 1340 to 1345,
  a tree of Jesse in seven lights. It is really much farther away and higher, and it is drawn here, not photographed.
- **Amiens**, begun in 1220. The nave is 42.3 m high, its columns 13.85 m. A band of carved leaves runs under the gallery. The north rose,
  about 1300, has a star of five points in the middle, one of them down, and fifteen parts around it. It stands in the transept, and here it
  closes the nave.
- **Notre-Dame**, begun in 1163. The nave is 13 m wide and its vault 33 m high, in six parts over every two bays. An open gallery stands over
  the arcade, and the windows were made taller about 1230. The north rose of about 1250 is 13.1 m across, here 11.5 m, because it
  closes the nave instead of the transept. Sixteen parts, then thirty-two; eighteen lights below.
- Guessed for all four: how far apart the piers stand, and the heights of capitals and sills that no article gives.

## How it works

- In Reims and Wells the eye is near the floor. In Amiens and Notre-Dame it is as high as an organ loft or the gallery, because
  from the floor those roses would hang right behind the words.
- `houses/NAME.gd` has one cathedral's measures and stone, `yard.gd` cuts what they share, `glass.py` draws the walls and windows, and
  `nave.gd` lights them. The roses of Amiens and Notre-Dame, and the lights below them, are photographs of the real glass and stone.
- Each beat of the count lights one part of the end wall: from the ground up in Reims and Wells, from the middle of the rose outwards in the others.
