# Open mic, slow modem

The request: Slashdot in very large type on a very small screen, as in a photo of a page on a QNX machine, with the
karaoke words as the title of a story and a clip-art microphone as the topic icon.

## What the research found

- The front page as archived on [December 15, 2003](https://web.archive.org/web/20031215000000/http://slashdot.org/):
  black behind a white page, `#006666` for the story bars, menu heads and links, `#CCCCCC` for the chosen section.
  The title is Arial or Helvetica, bold, white, `size=4`, flush left on the bar, whose top left corner is a 13x16 GIF
  of a curve. Below it "Posted by", then "from the … dept.", with the topic icon (59 to 81 px wide) floating right.
- [Retooling Slashdot with Web Standards](https://alistapart.com/article/slashdot/) on how those tables were built.
- The photo: about 516x387 dots, dithered, type without soft edges, round embossed buttons, a globe that turns while
  the page loads.

## What it takes from there

- The order of the page, the bar with one round corner, the wording of the lines around a story, comments with a score.
- The whole picture is drawn on 270 lines and enlarged in whole steps. Teal becomes the color of the mic.
- Sung words are selected text: dark letters on a pale block, with a dotted frame around the words that were hit.
- A mic that is about to sing loads like an interlaced GIF, one pass a beat, while the status bar fills four blocks.
- Hits are "+1" votes that raise the score of a comment. Nothing ever goes down.

## What is original

- Every story, department, poll, link, comment and commenter. The jokes play on the habits of the site; none is quoted.
- Only the bylines are real: the handles of those who posted around 2000, from the site's own list of authors in
  [2000](https://web.archive.org/web/20001216153600/http://slashdot.org/authors.pl) and
  [2002](https://web.archive.org/web/20020923120856/http://slashdot.org/authors.pl). Nothing is quoted from them.
- All pictures. Small Python programs trace solid shapes (microphone, disc, mug, cat, tambourine, speaker, mirror ball,
  lighter, headphones, buttons, globe) and dither them to about twenty inks. Magenta in them stands for the mic's color.
- The head of the site is set in a free typeface that resembles the old one. No file of the site is in this folder.

## How it is built

- `ink.gd` colors, type and clip art. `posts.gd` the copy. `page.gd` the front page at rest. `site.gd` one mic's window.
  `titles.gd` the words. `theme.gd` the two sheets of 270 lines, the title of the song, the hand-over. `chant.gd` the crowd.
- The microphone stays in its column, also in its somersault after a good line, so it never gets behind the words.
