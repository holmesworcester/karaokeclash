# Reblog: a blog dashboard of about 2012

The person asked for the Tumblr dashboard "with the main photo being the karaoke animation, in some very tumblr style".

## Research

- The page as it was in January 2012: <https://thenextweb.com/news/popular-publishing-site-tumblr-refreshes-its-dashboard>
- Its style sheet, August 2012, for the measurements:
  <http://web.archive.org/web/20120815053418/http://assets.tumblr.com/stylesheets/compressed/dashboard.css?fd5a00224ccb023475b8a3b62636ead4>
- What people posted there, and GIF sets: <https://cybercultural.com/p/tumblr-2012/>

## Taken from it

Sizes in points of the page: an 880 wide panel with round corners, 64 portraits, 540 wide white cards with a notch and a
2 point foot, 20 between posts, a row of seven post types, a 210 column with the radar and blogs to follow, 13 point bold
grey names, notes, two arrows and a heart. Slate blue became the mic's color. Five habits of those years became the
GIFs: a cat in space, a marble bust at a striped sunset, a triangle in a foggy forest, city lights behind a wet window, and
a whale over a skyline. GIFs had few frames and few colors: these have 15 a second, 15 shades and a dither.

## Original

The layout code, icons, pictures in motion, blog names and every word on the pages. The names are invented; I did not check
whether a blog with one of them exists. No logo, page picture or post was copied: the site's name is set in Besley.

## How it answers a singer

- The page is seen whole at rest, and the post types hop in turn on the beat. A bar before the words the view closes in on the post.
- The count-in is on the back of the portrait beside the post. The next number is up on the beat.
- A word that lands presses the heart: the count climbs and one more portrait drops into the row on the left.
- The voice opens the mouths of the cat and the bust, sends out triangles, lights the windows and carries the whale's song.
- A good line: a heart as large as the picture, and pixel glasses, eye beams or a heart drawn on the wet window.
- Every four bars, on a bar line and not inside a sung line, comes a GIF that no other window has. At rest the page scrolls
  to it. With words up it loads in place, row by row, so that no white paper passes behind them.

## Code

`theme.gd` places the pages and the words. `board.gd` is one page and its camera, `post.gd` one card, `gif.gd` the small picture
that is drawn 15 times a second, one window per frame, `scenes.gd` the five GIFs, `kit.gd` type, icons and colors, `copy.gd` the words on
the pages, `chant.gd` the crowd.
