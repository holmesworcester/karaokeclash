# Ducks

## What research found
- Body shape changes how a breed walks (Aylesbury, mallard, Indian Runner). https://link.springer.com/article/10.1038/s42003-024-06592-w
- Webbed feet of walking mallards, and a thesis on duck legs: https://doaj.org/article/84b7e3c689b64c1ba1300c7bc112d9db ,
  https://dash.harvard.edu/entities/publication/b6d59f24-05dc-4d0f-b23b-396adc1868db
- Wide hips make a waddle, a stiff-legged roll over the standing foot: https://pmc.ncbi.nlm.nih.gov/articles/PMC2978950
- Dabblers tip up and keep treading to stay down: https://mdc.mo.gov/blogs/discover-nature-notes/dabblers-vs-divers ,
  https://www.audubon.org/birds/mallard
- Head and tail shakes: https://web.stanford.edu/group/stanfordbirds/text/essays/Duck_Displays.html
- Ducklings by age, from down to first flight (US Geological Survey):
  https://webarchive.library.unt.edu/web/20081105013130/http://www.npwrc.usgs.gov/resource/birds/ageduck/index.htm
- Flocks that are walked along roads: https://news.yahoo.com/farmers-herd-hundreds-ducks-between-153103532.html

## "Polish rainbow ducks"
No breed of that name turned up. The many-colored duck people know in Poland is the mandarin, "mandarynka", an Asian duck
that lives in parks there: https://www.national-geographic.pl/przyroda/trudno-oderwac-od-niej-wzrok-mandarynka-to-prawdziwy-klejnot-wsrod-ptakow/ .
So the ice belongs to mandarins, and black Cayugas with a green and purple gloss walk among the white Pekins.

## What was taken
Photos under CC0, listed in `CREDITS.md`: one from the side for each kind of duck, two of open wings, four panoramas, clay and ice.

## How a photo becomes a duck
Each bird was cut out, its spine followed from the tail over the neck to the tip of the bill, and its skin unrolled along that line:
`birds/*.webp` has the skin in the upper half and the loose feathers around the outline in the lower one. `birds.json` has the outline.
`duck.gd` rolls it up again into one round body, the same on both sides. `rig.gd` bends the neck, opens the bill, walks, swims, beats
the wings and changes the photo's light only where the body has turned away from it. `places/*.webp` are the panoramas as the theme's
own camera would see them, blurred by distance and tinted to the mic's color. `scenery.gd` lays clay, ice and water in front of them.

## What is original
The movement, the flock's rules, the four grounds and the stunts. Red has a clay road, gold a reed bed, green a pond, blue the ice.
Who rests, sleeps. Awake everybody travels, faster with the voice and with a row of good words. A big bird crosses its window with its
young in a line behind it, and half a lap later comes the next big one. On water and ice they push on each beat and glide to the next; on
land each foot swings just as far as the ground moves (`gait`). On the ice they slide on their bellies every second bar. At each handoff,
and after every second line, five fly to another window: a run-up, legs tucked in, down on the heels. After a very good line, but seldom,
comes a stunt: a herd across all windows, a landing, a pond that tips up at once, ten bowled over, or two ducklings that ride.
`tests/test_stage_ducks.py` measures it: a third of a window in a second at least, and no large bird stays on one spot for two beats.
Font: Paytone One, SIL Open Font License, see `stage/fonts/PaytoneOne.OFL.txt`.
