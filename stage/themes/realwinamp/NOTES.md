# Notes

What was asked for: an earlier theme, "Burned in 2001", made much more real. That one is gone since. It is in git before this one. A PC desktop of about 2001 in
sober colors, a music player in four skins as daring as fans made them then, no pulsing squares, Ryan and Marissa on a wallpaper,
and a stop screen for a singer who has a long rest. Realism goes before color: the mic's color comes from the wallpaper, the skin,
the visualizer and the disc's ground.

## What is made up

The player is called Winamp and the button "start", because that is what the person asked for and what everybody remembers. Both
are names set in our own type, nothing more: the skins with their layouts, the beetle with a loudspeaker on each wing, the desktop,
its icons, its button and the text of the stop screen are drawn for this theme. The blue mic has the player as it came, green on
black in dark steel, and the other three have skins as fans made them. Screenshots of the time gave the manner: sizes, light from
the upper left, what a window of that year is made of (https://guidebookgallery.org). No file of a real system, player or skin is
in here, and none was traced.

## How it works

- `relief.py` paints shapes under one lamp, four times too large. `skins.py` makes the four skins with it (a minute), and
  `parts.py` the desktop. `skins.json` says what moves where in a skin, so `player.gd` knows no skin by name.
- The skins: `car` a car stereo with a booster and a folding screen, `deck` brushed metal with needles, `pod` something alive,
  `steel` dark metal with two corners cut off. The eye of `pod` watches the words and opens with the voice.
- `theme.gd` keeps two sheets: desks at their own points, words at the disc's. Both are enlarged in whole steps. With four windows
  on 1920x1080 a point of the desktop is a point of the screen. The disc's type is in `disc.gd`.
- `desk.gd` puts a desk together. `HOMES` says what each mic has.
- `views.gd`: each picture is made from the last one, as visualizers did it.
- The voice shows in the visualizer, the spectrum, the sliders, the needles and the eye. The karaoke window itself does not move.
- Pointers travel along title bars and over the player, never over the words.
- The note with stars hangs below the karaoke window, right of the icons, so it covers neither words nor pictures.

## The stop screen (`crash.gd`)

- Few words in letters of 16 by 32 points, so that it can be read from the couch.
- It says that somebody rests, never that somebody failed. It comes five seconds into a rest and stays seven seconds or more.
- The desktop is back when the next words appear, and at least eight beats before the entry. The core shows a line eight bars
  ahead, so only rests of about half a minute or longer have one.
- At most half of the windows at once, not in every rest of a mic, not before its first turn or after its last, and not while the
  title is up. All of that is planned from the song's lines, so a seek changes nothing.

## Weak spots

- The photo of Ryan's actor is from 2011. No freely licensed one from the years of the series was found, nor one of both.
