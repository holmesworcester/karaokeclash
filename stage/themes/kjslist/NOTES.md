# kjslist

The request: a theme in the old craigslist style, called kjslist, by the rules of the Slashdot and Hacker News themes: the
line that is sung is the title of a post, the type is very realistic, numbers may run wild, and nothing else clutters the page.

## What the research found
- [The front page in January 2008](https://en.wikipedia.org/wiki/File:Craigslist.png): the name in Times, purple because it
  has been visited, a narrow column of links, white cells on `#f4f4f4`, heads on `#dddddd`, small Arial in `#0000ee`.
- [A city's page some years later](https://commons.wikimedia.org/wiki/File:Craigslist_menu.png): the city's name in Times in a
  gray bar, small boxes for its parts, the event calendar with today in `#ffffcc`, which also marks the link for posting.
- **Not checked against a picture:** the pages with the list and with one posting. No capture of them was at hand, so the
  order of their parts, the orange "pic", the form and the box for flagging are from memory of how they were around 2007.

## What was taken from the page
The two typefaces and where each is used, the blue, the purple, the yellow and the cells. Every gray is a tint of the mic's color.

## What is original
- Every section, posting, reply and link. No text, logo or picture of the site is used. The mail addresses have no real domain.
- A title is a plain blue link in Times, and the browser's text selection is the light on it. The line under a word that
  landed is thicker.
- The count goes down in price: $4, $3, $2, $1.
- The asking price is the one thing that goes mad. It starts at $5 and is multiplied by every word that lands, more so for good
  hits in a row, and the seller's terms go along: obo, firm, no lowballers, serious offers only. It never falls.
- Whatever stands in brackets is a neighborhood of San Francisco, where the site began, and nothing else stands in brackets.
- Each hit is a reply, and the newest one stands beside the date. A line sung to the end goes into the best-of, and the list
  under the lines moves on by one.
- In a rest a reader goes from the front page to a section, to a posting and back. The song stands where the city would be, and
  the yellow day of the calendar goes on with the beat.
- There is one hand on the screen, the stage's own, and it is with the lead singer.

## How it is built
`type.gd` the typefaces. `copy.gd` everything that is written: a new posting needs a line there and nothing else. `sheet.gd` the
pages in their own points, painted once and then only moved. `window.gd` one mic's window and the reader. `rows.gd` how the lyrics
are set. `theme.gd` the words. `chant.gd` the crowd, which is one enormous link. Rows and the colors of selected text build on
`../graham`. `tests/test_stage_kjslist.py` measures every page and sings a whole song.
