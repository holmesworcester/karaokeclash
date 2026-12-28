# Slashdot, for real

The request: a version of the Slashdot theme that keeps strictly to the photo it was asked for with, and in which the
text changes just enough to be karaoke. The first version, `slashdot`, stays as it is.

## What the research found

- The photo is a small copy of a screenshot of 640 by 480 dots in 13 colors, on the page about the
  [QNX demo disk](http://toastytech.com/guis/qnxdemo.html): the browser Voyager, from a system on one floppy disk.
- Measured in it: teal `#007b6b`, greys `#c6c6c6`, `#8c8c8c` and `#5a5a5a`, yellow, two blues and one red. Teal covers
  13.6% of it. Headlines are 19 dots high in rows of 21, the first row set in by 13 for the round corner; text is 15 in
  rows of 17; the menu is 97 dots wide in rows of 15; title bar 21, menu bar 31, buttons 34, the ball 48.
- What the photo cuts off comes from the page as archived on
  [December 15, 2003](https://web.archive.org/web/20031215000000/http://slashdot.org/). A visited link was black there.

## What it takes from there

- Every part at its size and place in dots, two points of a 1080 line screen to a dot. One singer has all of it, also
  while singing. Where singers share the screen, the page of whoever sings is in a window without buttons and motto.
- The headline is the line that is sung, and the headlines below it are the lines that follow.
- Singing selects the text, white and color the other way round, and nothing else marks the place. A word that was hit
  is a visited link: black. "4 more" in the menu goes up by one.
- The count-in fills the bullets of a list, and the status line says how much of the document is there.
- The mic's color is where the photo has teal, and nowhere else. The greys of the browser stay grey.
  At rest a window has a little less of it than other themes must have, so `theme.json` says `"color": false`.

## What is original

- Every story, department, link and commenter, and the motto's second half. No text of the site is used but the names
  of its sections.
- Only the bylines are real: the handles of those who posted around 2000, as in `../slashdot`, whose notes name the
  sources. Nothing is quoted from them. The song's artist stands in the story under its name.
- All pictures, from small Python programs that light solid shapes and reduce them to the 13 colors. Magenta in
  `topic.png` stands for the mic's color. The microphone lies where the photo has a flag, and a small one is on the
  ball that turns while something loads, where the photo has the letters of QNX.

## How it is built

- `browser.gd` one window. `titles.gd` the words. `posts.gd` the small print. `theme.gd` the size of a dot, and what the
  words wear. `chant.gd` the crowd. Type and colors come from `../slashdot/ink.gd`, the pointer from `../slashdot/site.gd`.
