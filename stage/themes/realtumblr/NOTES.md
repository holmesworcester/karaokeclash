# Tumblr, for real: the dashboard of late 2013

The person asked for the Tumblr dashboard "with the main photo being the karaoke animation", and then for more realism.
The first answer, `tumblr` (Reblog), stays beside this one: there each page wears its mic's color, here all are slate blue.
That is why `theme.json` says `"color": false`: at rest a window has its color in the GIFs, the heart and the portrait only.

## Research: one season, June to December 2013

- The dashboard's own style sheet, saved on 27 November 2013, for sizes, greys, corners, shadows and type:
  <http://web.archive.org/web/20131127084935/http://assets.tumblr.com/stylesheets/compressed/dashboard.css>
- Screenshots of whole posts that people kept, measured point by point: <https://knowyourmeme.com/memes/my-dash-did-a-thing>
- The header, the post types and the right column in May 2013: <https://www.poynter.org/reporting-editing/2013/a-journalists-guide-to-using-tumblr/>
- Notes and buttons move to the foot of the post on 30 May 2013:
  <https://techcrunch.com/2013/05/30/tumblr-brings-more-ads-to-users-dashboards-rearranges-buttons-teens-freak-out/>

## Taken from it

One slate blue, #2c4762, in every window. A 900 wide panel, 64 portraits, 540 wide cards with a 6 corner, pictures 500 wide
with 10 between them, names in bold 13, text in 14, a 215 column. The posts in between are of the real kinds. A film was cut into
wide GIFs under each other, each with a piece of a sentence in slanted Arial: here each line of the song has its own GIF.

## The pictures

The person asked for "photo styles in the background. 2010s memes or things, behind a color filter perhaps". So the drawn scenes of the
first version (a marble bust, a forest with a triangle, a whale over a city) are gone. There are five kinds of photographs from
2014 to 2017 now, seven of each: shoes, denim, sunglasses, hats, and dogs in blankets with a chick and a llama. A strip is
very low, so it shows two photographs side by side, as a photoset did. No photograph has words in it, which would mix with the lyrics.
The pug in a blanket is a photograph from that time, not a copy of a meme picture.

## Original

The code, the icons, the blog names and every word on the pages. The names are invented; I did not check whether a
blog with one of them exists. No logo, page picture or post was copied: the site's name is set in Besley.

## Two singers

A window over the whole width is too low for a whole post. The eye looks at it from the first GIF down to the notes and the
heart, sets have no tags there, and the portrait comes down beside the card, because it counts in.
`tests/test_stage_dashboard.py` looks at the page in every shape of window.

## How it answers a singer

- At rest the page has its real size and scrolls to its next post every four bars. Before the words it closes in on the GIF set.
- The portrait beside the post counts in, as an animated one could. A reblog badge goes over from one singer to the next.
- The GIF whose line is sung hears the voice: its light rises, and a word that lands sets off the flash. The mic's color is in the GIFs, the
  sung words and the heart, which wakes with the first word that lands. The notes climb.
- Singing in tune turns the arrows green. A good line adds a tag, shakes the tape and puts pixel glasses on the animals.
- GIFs have 12 frames a second, 16 shades, a dither and a loop of eight beats that jumps. A new line cuts to other photographs. With
  words up another set loads in the same place, so that no white paper passes behind them.

## Code

`theme.gd` places the pages and the words, `captions.gd` puts each line on its GIF, `board.gd` is one page and its camera, `frame.gd` what
stands around the posts, `post.gd` a card, `set.gd` a GIF set, `talk.gd` the other posts, `gif.gd` one GIF, `scenes.gd` its photographs and their filter,
`kit.gd` type and icons, `copy.gd` what people wrote, `chant.gd` the crowd.
