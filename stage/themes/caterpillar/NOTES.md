# Hungry pages: notes

Asked for: the spirit of a well-known picture book from 1969 about a caterpillar that eats too much.

## What the research found
- Eric Carle painted white tissue paper with acrylics, kept the sheets in drawers sorted by color, and cut his pictures
  from them. https://carlemuseum.org/about/about-eric-carle/artistic-process
- The book began with a hole punch and a stack of paper: the holes made him think of a bookworm. His editor asked for a
  caterpillar instead, and he answered "butterfly". He pasted the shapes on white paper, and thought of a hole as a part
  of the design. No printer in the United States could make the holes.
  https://www.penguin.co.uk/discover/articles/making-eric-carle-very-hungry-caterpillar-story-behind

## What this takes from it

Technique and the one idea: painted tissue cut with a knife, much white, and a book that is really eaten. The book is
protected: no picture, animal, meal, layout or sentence of it is here. Reference pictures were only looked at.

## What is original
- All the paper. A script paints it stroke by stroke with a brush of single hairs (washes, combing, dabs, scrubbing, a
  dipped rug), and a second one cuts it along short straight lines and glues it with a hairline of white at the cut.
- Four caterpillars: a striped one, a tufted one, a looper that measures the page in arches, and one with a fringe and a
  bad temper. The food is what a karaoke bar serves late at night.
- Four pairs of wings, and somebody who looks out of the parcel before it bursts.

## How it works

- A page is a picture of its own (`page.gd`). `paper.gdshader` cuts the bites out of it, with the thickness of the board,
  and `flap.gdshader` turns it round its spine with the next page showing through its holes.
- A word that lands is a bite: food first, then the edge of the page, then the sheet, never where a line is or will soon
  be. A hole that would be in the way of a new line closes before the line comes.
- `walker.gd`: one wave a beat runs from tail to head. The way leads out of a hole, along the floor, up the side and
  along the top edge, upside down.
- `calm.gdshader` turns whatever is behind the words into a quiet shade of the page.
- `flyer.gd`: a caterpillar that has eaten enough and has been up the side wraps itself up at the end of a full line,
  bursts open on a bar line, flies for two bars and leaves an egg.
- Count-in: four whole plates, a bite a beat, and scraps out of the hole in the color of whoever sang last.
- Old holes close before a new plate lands on them. The page turns in a gap of 1.35 seconds, while no words are up if
  the gap has such a moment. A long rest turns to the leaf under the moon.
- The governor does not measure the pages. With them, four windows take about 0.37 ms at 960x540.
