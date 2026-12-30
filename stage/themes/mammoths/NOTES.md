# Mammoth Works: notes

## Where the idea comes from
- David Macaulay's book on machines (1988, technical text by Neil Ardley): large playful diagrams in which woolly
  mammoths work the machines or suffer them. https://en.wikipedia.org/wiki/The_Way_Things_Work and an interview of 1989,
  https://booksforkeeps.co.uk/article/authorgraph-55-david-macaulay/
- Neither page describes the pen, the colors or the method. The look is what we saw in pictures of the book: loose ink
  lines, hatching, very thin washes on bare paper, tiny people beside huge timbers, a text that stays serious.
- Only technique and humor were taken. No page, character, layout or sentence of the book is here, nothing is traced,
  and the pictures looked at stay outside the repository. All drawings are original.

## The machines, and what they really did
A shaft under the floor drives them all, and the singer's voice turns it. All teeth have one size (8.72 units).
1. Press. Two people ink the type with leather balls, a bar turns the screw, the bed rolls out on rails. Here a word is
   one pull. The type shows what has been sung, never more. https://en.wikipedia.org/wiki/Printing_press
2. Phonograph. Needle, diaphragm, horn; the glass shows the singer's own voice. The stone records are ours.
   https://en.wikipedia.org/wiki/Phonograph
3. Bombe, Bletchley Park, 1940. True: 36 sets of three drums in three banks of twelve, all top drums in step, the middle
   one a letter on for each full turn of the top one, wire brushes, cables at the back, three indicator drums at the
   right of the middle bank, a sudden stop to be read by a person. Sources differ on when the middle drum steps. Ours:
   the speed, the hands on the drums, the plugs for words, the paper tape, and the mammoth.
   https://www.codesandciphers.org.uk/virtualbp/tbombe/thebmb.htm https://tnmoc.org/bh-10-bombe-description
   https://en.wikipedia.org/wiki/Bombe
4. Trebuchet. The throw is a simulation of beam, hinged box and sling that lets go at 70 degrees, kept as two tables
   (`RISE`, `ON`) and played two and a half times as fast. https://en.wikipedia.org/wiki/Trebuchet
   Ours: the bent beam, the mattress that stops it, and everything after that. It stands at the bottom left. From the
   release on `flight.gd` draws the mammoth over all windows and under all words, off the top of the screen in at most
   a second. It throws at the end of a line and when the count runs out, and for the others while its own singer rests.
   Later the mammoth comes down from the top of the screen, behind the hills of any window. Nobody is hurt, or hurries.

## How it is built
- A pen written in Python (cairo, numpy) keeps three pigments apart: warm brown, the mic's color, ink. `pieces.gdshader`
  mixes them thinly, so one set of pieces serves all four colors. Behind words the drawing fades to bare paper; `bold`
  says how much stays. The letters are in LETTERS.md.
- One singer has all four machines on one long floor. The view moves on in a gap after 9 seconds, or after 26 at the
  end of a line. A machine never changes in the middle of a line.
- Every loop counts with whole numbers: one that added up lengths once took all the memory of the computer.
