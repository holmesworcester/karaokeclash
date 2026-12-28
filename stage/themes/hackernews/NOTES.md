# Notes

## What the research found
- The site's own style sheet, <https://news.ycombinator.com/news.css>, and its copy from June 2009 in the Wayback Machine,
  <https://web.archive.org/web/20090601000000id_/http://ycombinator.com/news.css>, agree on almost everything: Verdana, 10pt titles,
  8pt addresses, 7pt small print, 9pt comments; #ff6600, #f6f6ef, #828282, white for the section you are in.
- The page itself in 2007 and 2009 (same archive): a table with 2 points of padding, an 18-point square with a 1-point white
  border, rows of 10 and 5 points as gaps, a 10-point arrow, comments moved in by 40 points for each answer.
- A public domain screenshot from 2015, <https://commons.wikimedia.org/wiki/File:Hacker_News.png>. It was taken on Linux without
  Verdana, so its letters are Liberation Sans. It gave the rhythm of the rows, not the type.
- The type was compared letter by letter with a page of my own text that Chrome set in real Verdana with the site's own sizes.

## The type, and what still differs
- DejaVu Sans has Verdana's widths to a thousandth in most letters and digits. `letters.py` changes the rest: serifs on I and J, a bar
  on j, wider space, brackets, dashes and stops. A line of 59 characters comes out 1917 points wide instead of 1916.
- Still different: the tails of Q and y, the dot on i (a little higher), slightly smaller commas, and no pair kerning.
- At this zoom the letters are smooth, as in a browser that is zoomed in. The pixels and colored edges of the small sizes of
  that time are in the crowd's chant, where each letter is about fifteen pixels tall.

## What was taken from the page
Its proportions. One number, the size of the title, sets everything else as on the real page. The colors are the page's
too, except that orange became the mic's color and the beige takes a tint of it. No art and no name
of the site is used. The mark is built as the site's is, as the person who asked for the theme wanted: plain letters in an
orange square with a thin white border, but the letters are HN. It is the one thing that has the same color in every window.
The border keeps it apart from the red and the gold bar. The name and the sections are made up too, but for "new" and "submit",
the two plain words between the odd ones. Those two stay the longest where the bar is short.

With four singers they have to be there for the whole song. So the number beside them has five digits at most: a hit brings up
to 99 points, and less the closer the number is to 100,000. And where short lines zoom the page in, the bar stays as it is.
`tests/test_stage_heckler.py` sings four minutes to see it.

## What is original
- The lyric is the title. The post that is sung is number 1, the next one number 2, and ranks roll over as the song goes on.
- The count is four vote arrows, clicked one a beat by a pointer. Then the pointer drags over the words, and the browser's text
  selection is the light: white on the mic's color, for gold black on gold, because white needs a gold so dark that it is brown.
- Every hit is a vote: points and comments roll up like a mileage counter and are set larger the larger they get. Nothing else
  moves behind the words. Columns of climbing arrows did once, and they were distracting.
- In the rests the page zooms out to the comments, nested as in a real thread, and they arrive through the page's own ten grays.
- Before the first singer the song itself is the post.
- All names, titles and comments are invented. None of the ten names had an account on the site on 27 December 2026.
