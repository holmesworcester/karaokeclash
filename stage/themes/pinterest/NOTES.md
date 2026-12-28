# Wall of pins: notes

## What the research found

- The site's own stylesheet of 29 February 2012 and its front page of 1 March 2012, both in the Wayback Machine:
  https://web.archive.org/web/20120229012915/http://passets-cdn.pinterest.com/css/pinboard_004429e7.css and
  https://web.archive.org/web/20120301005443/http://pinterest.com/
- A pin is 222 points wide: a photo of 192 with 15 of white around it, white, shadow `0 1px 3px rgba(34,25,25,.4)`, no round corners.
- Caption 11 points in #211922, counts in #8c7e7e ("338 likes  5 comments  2067 repins"), a grey row (#f2f0f0) with a
  30 point picture and "**Somebody** onto **Some Board**", comments below it with a line of #d9d4d4 between.
- Header 44 points of #faf7f7 with the search field on the left, the script name in the middle and "Add +", "About" on the right.
  Below it 33 points of categories. "Scroll to Top" hangs half off the lower right corner. The ground is a paper texture.
- With the mouse over a photo, "Repin", "Like" and "Comment" show up at its top. Things for sale have a price strip on the corner.
- People pinned mason jars, wreaths, braids, owls, cupcakes, macarons and "Keep calm" posters, with short breathless captions.

## What was taken from it

The measures and the greys above, with three liberties: captions are 13 points, so that a joke can be read from the sofa, the white
and the greys have a tint of the mic's color, and the linen ground is that color. Four columns in a quarter window of a
1080-line screen are the site at its true size. There is no browser window around it, because that would cost the words a line.

## What is original

- The lines run through the photos. When lines come, the pins move together (`wall.gd`): each column hangs its photos where the lines
  cross it and its captions between them, and one tall photo may carry two lines. The words themselves never move.
- Behind the letters a photo is in the mic's color at night (`paper.gd`), with one soft change of tone. The shade belongs to the line
  and not to the pin, so pins can come and go under words that stay readable (`lines.gd`, `ground.gd`).
- The karaoke wipe goes through the pictures. A photo waits in shades of the mic's color and takes on its own colors as the light
  crosses it, most of all where there is a voice, and the captions join in. A wave of paper rides under the light.
- A line sung well brings new pictures on the bar line, at most once in four bars: the columns roll on one after the other while
  somebody sings, and all pins fly to new columns when nobody does.
- Four pushpins count the singer in, one for each photo. A word that lands pins a photo, and the likes and repins in the site's bar go up.
- One humpback, two thirds of the screen long, swims over the whole board, borders and all (`whale.gd`): 12 seconds across the upper
  half, 3 seconds of rest, and back across the lower one. Only the words, their dots and the crowd are in front of it.
- It is one photo on a strip that bends, with the tail on the bar. It blows bubbles for a long note (`bubbles.gd`), and pins rock as the
  tail goes by. Its skin is grey enough that no window takes it for another mic's color; `tests/test_stage_pinterest.py` measures that.
- All captions, people, boards and posters. The shout of the crowd is cut from glossy photo paper (`chant.gd`).

`photos.webp` holds all photos on one sheet, and `sheet.gd` prints every pin once when the theme opens.
