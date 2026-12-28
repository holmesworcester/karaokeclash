# Rate my mic: notes

**What the research found** (the rating site as archived in 2001, 2002 and 2003)
- Page source: https://web.archive.org/web/20010330223743/http://hotornot.com:80/,
  https://web.archive.org/web/20020124053238/http://www.hotornot.com:80/,
  https://web.archive.org/web/20030608192624/http://hotornot.com:80/. Screenshots:
  https://www.webdesignmuseum.org/all-websites/hot-or-not-2002 and https://blog.photofeeler.com/hot-or-not/
- Text is Verdana at 10, 13, 18, 24 and 32 pixels; menus and buttons are Arial at 13. Links are plain #0000ff with a line under them.
- An amber box (#ffcc33, black border, 468 wide) with ten buttons between NOT and HOT, and a bar of ten colors, blue to red.
- On the left the last picture, small: "Official Rating", "based on 190 votes", "You rated".
- A band "How It Works" on top, menus "Show me", keywords, a login box, "What Users Say".

**The type.** Verdana may not be shipped. DejaVu Sans is its nearest free relative but runs wider, so `type.gd` gives it
Verdana's widths, letter by letter, and its I and J with bars, in memory only: the font files are as released. Set over the
2002 screenshot, the lines compared end on the same pixel or one beside it. Still different: details of single letters, bold at
10 pixels is a little lighter, and there are no colored ClearType edges. The menus are Liberation Sans, which has Arial's widths.

**What is taken:** the site's name in plain type, its layout, colors, sizes and short labels. No picture, logo file, user name
or post is copied. Each page wears its mic's color where the site was white.

**What is original:** six contestants built in code (microphone, disco ball, tape machine, tambourine, fern, lamp) with
stick-on eyes and plastic lips, their snapshots, keywords and testimonials, and every line of copy about karaoke. No person
is shown, rated or named.

**How it answers a singer**
- Nobody sings: the page stands at its top and the contestant dozes under a dim lamp.
- The count: the hand clicks the dots, the page moves up a notch with each beat, and the camera's timer shows 4 3 2 1.
- Singing: the contestant wakes, leans on the beat and moves its lips with the voice. The flash lights the room and its eyes turn red.
- A hit: the hand picks 8, 9 or 10, the number flies into the average, and the votes go up. Neither ever falls.
- A good line: on the bar line the next picture loads in coarse steps, and the old one flies to the small frame.
- The handoff: there is one hand, on the lead singer's page. In a long rest it crosses to another page with a pointer trail.
- The room chants: letters in the colors from NOT to HOT on the amber of the box.

**Cost:** each window draws its contestant in a view of its own, which `lab check` does not count.
