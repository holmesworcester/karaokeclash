A dating app for every mic, made for No Scrubs: all of them are tomcats, all photos are clichés, and everybody is swiped right.

| File | What it does |
| --- | --- |
| `swipes.gd` | When a mic swipes: every one, two or four beats while it sings (about a second apart), and on every sung "no", which takes the swipe of the beat beside it |
| `deck.gd` | One window: the pile, the paw, how a card leaves, and idle mics that look through one tom's photos |
| `card.gd` | One photo on its card: frame in the mic's color, his name and age, stamp |
| `tom.gd` | A paper doll on springs. Five things can happen to him: slosh, splat, lean, fall, and the trick with the tablecloth |
| `shelf.gd` | Reads the layers of a photo on a worker, keeps twelve photos at most, and deals the next one from the menu |
| `hearts.gd` | Halves of broken hearts for words that land |

**The switch.** On, which is the default, every swipe gets a red NO. Off, only a sung "no" gets one. A song sets it with
`theme_extra = on` or `off`. A sung "no" always has its own swipe, a larger stamp and a harder throw.

**The song.** `examples/continuous-mix/10b-no-scrubs-meow.oke` plays No Scrubs with its riff and pads through the
Cat Meow formant voice, with this theme on the screen.

**The art** is rendered in Blender from the `swipe-cats` repository: `toms/shoot-all` takes the photos, each layer by itself
(background, tail, body, arms, head with four faces, whatever he holds or wears), and `toms/pack.py` writes `art/`.
The blink, the shock and the glance are only the part of the head that changes, drawn over the calm one.
To add a photo, dress a set in one of the `toms/photos*.py` and add its name to a tom in `toms/profiles.py`. All art is original. There is no logo of any app in it.

**Where the clichés come from**
- InsideHook, "10 Photos You, A Man, Should Not Put in a Dating App Profile"
- Smithsonian on profile photos with tigers, KQED on mountain tops, LADbible and Ranker on men with fish
- datingnews.com, a study of photos that count as red flags; swipestats.io; Bored Panda's collections
- The gold-plated rifle: seen by a friend of the person who asked for this theme

**The cast.** Twenty toms with 71 photos. A profile is a name and an age in cat years as a vet would write them, and no other text.
Everybody has one photo with a fish or with a can of tuna, and its name starts with `fish` or `tuna`.

`shelf.gd` deals: in every eight cards of a singer two hold a fish and one a can (`MENU`), each time another cat.
The photo that has waited longest is next, no photo is in two windows, and nobody gets the tom an idle mic is looking at.
With four singers there are more cards than toms, so one tom may be in two windows with different photos.
