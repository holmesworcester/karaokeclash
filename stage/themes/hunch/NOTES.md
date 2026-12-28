# Notes on an Open Case

Inspired by Deb Sokolow's way of working; everything here is our own.

## What the research says
- Wikipedia calls her works text-driven narrative drawings, half invented, out of history, politics and humor:
  https://en.wikipedia.org/wiki/Deb_Sokolow
- Erasures and edits stay in sight, so that a drawing shows the time it took and its writer's doubts:
  https://blog.otherpeoplespixels.com/tag/Deb%20Sokolow and https://theseenjournal.org/?p=9067
- Diagrams and flow charts carry the story: https://creativetime.org/programs/archive/2009/comics/ds.html
- The one who looks is drawn in: https://magazine.art21.org/2011/01/13/caution-you-are-being-watched-deb-sokolow-and-you/
- Her gallery: https://westernexhibitions.com/artist/deb-sokolow
- Old drafting manuals: capitals stand between two faint lines and touch both, and the lines may stay.

We read what a web search shows of these texts, not every page in full. None of her pictures was downloaded, copied or used.

## What we took from it
The general manner: a narrator who is too sure, a claim that is painted over, a better word on top, a footnote that takes it
back, plans and arrows, pencil, flat paint, tape. None of her subjects, texts, titles, layouts or letters.

## What is original
- The case: who booked room 4, why the second microphone is warm, where the tambourine went, what the bartender knows.
  Nobody in it exists. The narrator is an "I" who suspects everybody, also "you", and in the end the narrator's own coat.
- A second and a third hand object in the margin: one leans over, one is small and stiff. They do not agree either.
- The hand: `tools/hand.py` draws every line with a pen that shakes, overshoots and runs dry, and writes down when each point
  was drawn. Four grey layers (pencil, paint, and the time of each) become the picture in `kit.gd`.
- The capitals: narrow, a little top-heavy, ruled and filled in. Four versions of each, never the same one twice in a row.

## How it answers
- A word that lands: a stroke of the tally, a line of paint under the word, and the pencil moves on in the case.
- A whole line: a stamp, a circle or an arrow. A long note: one line that wanders through the rooms.
- Loud: the brush, and a broad stroke under the words. Soft: pencil hatching, and a thin one.
- Count-in: STAND, ACT NORMAL, BREATHE, NOW are ticked. Handoff: a painted arrow to the next sheet, "see sheet 3".
- Nobody sings: the narrator writes a statement, corrects it and takes it back, and the others reply.
- The drawing is laid out so that its last piece comes with the last line of the song.

`python3 tools/draw.py . sheets` and `python3 tools/letters.py . ../../fonts` draw everything again (numpy, scipy, cairo, shapely, fonttools).
