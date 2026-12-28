# Notes

## What the research found

- Contour, graphic mark and linearity carry his drawings (https://www.theartstory.org/artist-schiele-egon.htm).
- Seen only as excerpts in a search, not read at the source: his line grew sharper in 1910, with more angles and bends
  than Klimt's (https://medium.com/everything-art/the-development-of-schieles-line-c525937a2b3e), and the mime Erwin Osen
  sat for him with odd, exaggerated gestures.
- The rest comes from looking at the scans: one wiry line, broken where the crayon skips the paper.
- Figures stand on bare paper, without a floor or a room, and often in a halo of white gouache. Paint is patchy and
  stops short of the line. Clothes are blocks, stripes and checks.
- The Met has high-resolution scans in the public domain. Wikimedia Commons refused our requests that day.

## What is his

Four heads of clothed adults, the hills and the texture of the gouache. See CREDITS.md. Nudes, half-dressed figures and
pictures of children were left out from the start.

## What is ours

- The bodies, hands, clothes and poses. `figure.gd` draws limbs with a halo, paint and a broken line, and hangs them on
  37 bones. The line is redrawn eight times a second, as in hand animation, while the motion runs at full rate. The whole
  figure is paper, too: the shader turns, wrings and bends it further than a body can go.
- `steps.gd` is the step book. The one with the hat sweeps and spins, the suit snaps into right angles and splits, the
  mime sinks, unfolds and lies down, the red hair kicks and jumps. Each keeps time in their own way.
- Two in one row who sing together dance as a pair, hand in hand over the border, for six beats of every other phrase.
- A window as wide as the screen gets a troupe behind the words. They do each step half a beat after the last in line.
- What answers a singer: folded at rest, breathing, with a look up that gets longer as the turn comes near; up a step
  with every count while a great hand counts on its fingers; an arm thrown out, a chalk echo and paint for every hit; a
  leap once around in a burst of paint for a good line. Paint stays longer as the streak grows.
- The mouth in the drawing opens with the voice.

## To know

- The paper is painted once into a texture. Each figure is one mesh and one draw. With four windows a frame takes about
  3.8 ms of CPU time, `flight` 3.7 on the same busy machine (median, 960x540): the lyrics 1.3, the four dancers 0.4.
- Limbs and skirts pass behind the words under one soft dark cloud. `_stand` moves a dancer so that the face never does.
- The ground rises with the crowd's band, and those who stand on it shrink a little.
- A song faster than about 158 beats a minute gets half the poses.
