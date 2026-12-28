# Boar and Tortoise: notes

## What the research found
- The big-nose line of Franco-Belgian comics is about movement: tube limbs without elbows or knees, round feet, dust and
  stars. Its neighbor, the clear line, keeps one even stroke. https://en.wikipedia.org/wiki/Marcinelle_school ,
  https://comicsforum.org/2016/09/22/marcinelle-school/ , https://en.wikipedia.org/wiki/Ligne_claire
- The small signs of the trade have names: speed lines, sweat drops, circling stars, dust at the heels.
  https://en.wikipedia.org/wiki/The_Lexicon_of_Comicana
- The carnyx is a war trumpet of bronze with an animal's head; the finds of Tintignac have boars.
  https://en.wikipedia.org/wiki/Carnyx , https://archaeology.org/news/2012/12/12/121211-carnyx-tintignac-france/
- Legionaries in a tortoise lap their shields like roof tiles. https://en.wikipedia.org/wiki/Testudo_formation ,
  https://en.wikipedia.org/wiki/Scutum , and a relief: Commons, "Roman turtle formation on trajan column.jpg"
- Gauls limed and combed back their hair, wore checked cloaks and neck rings, and lived under steep thatch.
  https://exploringcelticciv.web.unc.edu/?p=539 , Commons, "Reconstitution d'une maison gauloise du IIIe siècle
  avant notre ère.jpg"
- The goose is there for the geese that woke the Capitol. That story is from memory, not from a page read for this.

## What was taken
The grammar only: ink that is thin toward the light and thick away from it, one flat tone and one crescent of shade,
rubber limbs, anticipation, a smear of two or three frames, a held contact, then dust. No picture above was used.

## What is original
- Every drawing. `art/cast.py` draws them as SVG with the small inking library `art/ink.py`; run it to redraw them.
  Each mic's color is put into the SVG when the theme loads.
- The cast: a grandmother with a ladle, a thin trumpeter, a boar who rams, a goose with a neck like a spring, and a
  cohort that would rather be elsewhere. The game around the words:
  - each word is a blow, down exactly on the word: the shield folds, keeps its dent, and the man sinks a little further;
  - a line ends in one of three gags for each hero (`gags.gd`), and the better the line, the better the gag. While the
    song hurries on it stays below the words, and one more man climbs the hill. In a rest the whole hill goes up at once,
    and it is over before the next word;
  - the count-in is a wall of four shields, of whom one runs on each beat;
  - after at least two launches a long rest is a banquet, where the legionary gets a mug too.
- The mic's color is in the sky, the shields, the crests and the clothes. Grass, thatch, wood and skin have their own.
  The dots in the sky and the paper (`art/paper.py` makes it) are those of cheap color printing.
- The camera (`_aim` in `panel.gd`): heroes duck under the words. Over the crowd's band it is close on hero and man.
- The invented sounds are written only while the desk's callouts are on.

## Type
Boogaloo (words) and Londrina Solid Black (sounds, title), both SIL OFL 1.1, from https://github.com/google/fonts
