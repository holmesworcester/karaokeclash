---
name: mimic-a-sound
description: Make a voice, robot, instrument or effect sound like the one on a record, for a karaoke song or the live desk. Use when asked to match, copy, recreate or get closer to a recorded sound, to reverse-engineer its effects, or to run a listening game about which version is closer.
---

# Mimic a sound

You can't hear. The person can, and the tools in `$listen-and-judge` can stand in for them on most things. Use the tools until they have nothing left to say, then ask the person. Every fault a tool could have caught wastes their ears and their patience.

## 1. Choose the reference

- Find the most exposed moment of the target: an intro, a break, a line with nothing else playing. Four seconds of that beats a whole song with a band on top. Cut it from the master in lossless form, in stereo.
- Use the same words, notes and timing for the attempt. Different words make every measure noisier.
- Keep two or more singers through the whole job: the person's own takes and a clean test voice. A setting that only works on one of them is fitted to that singer.

## 2. Take the record apart before building

Measure; don't guess from what the original artist is said to have used. Look at `ear.py --picture` for each of these:

- **Second voices.** Run `scripts/find_double.py`. It reports retuned copies in each ear, with cents and delay. If there is one, work out its delay over time and subtract it, so you have the dry sound to match. Both ears should then give nearly the same result; a difference of −10 dB or lower means the finding is right.
- **Level.** Does the sound follow the singer's volume or hold its own? Vocoders and talk boxes on records are usually squeezed flat, with short dips before consonants. If so, take the level from the record as chart data and never from the singer.
- **Gaps.** How deep, how long, and before which consonants. Reverb or a slow leveller fills them in.
- **Reverb.** Clean gaps don't rule it out: it can sit only in the top. Follow 8 to 13 kHz for 0.2 seconds after each s, in the middle and at the sides. A straight line falling on both, with the sides nearly as loud, is a room, and its slope is the ring time.
- **Breath between the overtones.** In a held note, compare the level halfway between two overtones with the overtones themselves, band by band. Too little sounds dry and close; people call the difference “space” or “reverb”. To tell it from a room, look in the cleanest gaps: breath stops with the voice, a room can fall only 60 dB in its ring time. Match its loudness against the whole note, not the overtones beside it, or a bright attempt gets too much. Check that it swells once a cycle: a steady hiss is heard as a second sound on top of the voice (Hermes, 1991).
- **Consonants.** How loud each s, t and k is against the vowels. Weak ones are quiet, not absent; removing them makes words unreadable.
- **Pitch.** Slides into notes, how far, how long, and whether notes land on the beat or late.
- **Overtones in step or not.** If every overtone peaks at once you get a click each pitch cycle and near-silence between: that is crackle. Smooth records have the upper overtones scattered. A chain of allpass filters does it; it must stretch with the note, because low notes leave more time between clicks.
- **Top end.** Whether it changes with the vowel or stays put.

## 3. Build, one cause at a time

- Fix causes, not symptoms. Dropouts at every word join were one wrong decision about level, not nine glitches.
- Move words in time; don't stretch them. Stretching erases consonants.
- Fit the tone against the dry reference. Match a consonant's tone apart from a vowel's. Match loudness on the vowels only, so brightness and hiss stay audible as differences.
- Try all of the singer's takes through the finished effect and let the speech recogniser choose. A take that reads well dry may not read well as a robot.
- Keep it buildable live: only past samples, a few ms of delay, and anything the singer can't supply (notes, slides, level) in the chart.

## 4. Check before anyone listens

Run `judge.py` with `--words`. Don't show a version until:

- holes and clicks are no worse than the reference's, and each remaining spike has been looked at;
- the recogniser reads every word it can read in the reference;
- every measure is within about two steps, or you can say why not;
- most of the learned models put it closer than the last version shown;
- you have looked at the picture. A new kind of fault shows there first.

Then compare with the last version shown. If any measure got worse, say so or fix it.

An automatic tuner will buy a better total by making one measure worse. Read every measure, not the total, and stop when the gains are smaller than the difference between two singers.

## 5. Ask the person

- Play the record and the best version side by side and ask for the **biggest difference**. One sentence from them is worth more than twenty choices between near-identical versions.
- For a listening game, give each quality two ends that both go too far, one on each side of the record, and close in. Measure that the ends really are on either side. Small steps around one guess all sound equally wrong.
- Match loudness, or the louder one wins.
- Don't offer choices that share a fault. Fix the fault first.
- Write down what they said, in their words, next to the clip they heard.

## 6. When they name something the tools missed

Do this before fixing the sound:

1. Add a measure that catches it, or widen one. Check that it flags the clip they heard and stays quiet on the record against itself.
2. Add the fault to `faults.py` at four strengths and run `prove.py`.
3. Then fix the sound and run everything again.

## Worked example: the robot in “Stronger”

The first 4.6 seconds of the record are the robot alone. What it turned out to be, by measurement: a copy 6 cents sharp in the left ear (4 to 13 ms late) and one 6 cents flat in the right (19 to 30 ms), 4 to 6 dB down; flat level with 20 dB dips about 30 ms long before some consonants; upper overtones out of step above about 1.5 kHz; notes that start two semitones low and slide up in 60 ms; a small reverb only above about 4 kHz, ringing 0.9 seconds; breath 20 to 24 dB under the overtones, about 9 dB under them at the top, sent through the same doubling.

That last one was first written down as “no reverb”, because the gaps are clean. The person heard it first. They then said it still felt more spacious, “if it is reverb”. It mostly wasn't: it was the breath, which every measure here had missed. The first try was “too much breath”: 3 to 12 dB too loud above 3.5 kHz and steadier than the record's.

What the person said, and what the tools now report for the same clip:

| They said | The tools say |
|---|---|
| “they have no consonants”, “the record has more treble” | hiss 7.3 dB off, treble −2.3 dB |
| “it sounds like two voices in the record” | sides +6.9; `find_double.py` finds ±6 cents in the record, none in ours |
| “your version is way cracklier” | crackle +3.2 dB; roughness about double |
| “there are obvious glitches” | 361 ms of holes, with their times |

Each of those cost a round of their time, because the measure was built afterwards. The scripts for that job are in `/mnt/storage/holmes-wt/kanye-karaoke/voice-take/match` on the Framework.

## Recurring faults to catch before anyone listens

These have cost multiple rounds across different songs (*Stronger*, *I Love You Always Forever × Freek-A-Leek*):

- **TAL-Vocoder-2 internal saturation ("too distorted, doesn't sound friendly").** Driving TAL's input stages hard (`tal.carrier >= 65%`, `tal.mod >= 55%`, `tal.saw >= 70%`, high `tal.ess`, short `tal.release <= 8%`) overdrives its analog-modeled filterbank and pushes `ear.py` `crackle` to `+3 dB` or higher—even when chord pitch clarity looks great. On both *Stronger* and *I Love You Always Forever*, `crackle ≈ +3.2 dB` drew an immediate "way cracklier / too distorted, not friendly" rejection. **Fix:** keep internal drive gentle (`tal.carrier = 35–42%`, `tal.mod = 30–36%`, `tal.saw`/`tal.pulse` `40–52%`, `tal.ess = 8–16%`, `tal.release = 18–25%`) and make up gain at `tal.output` or mic `volume` (which dropped `crackle` from `+3.2 dB` to `-0.9..0.0 dB` while keeping `+18–21 dB` pitch specificity). Never default or show a "clean/friendly" synth with `crackle > +2 dB`.
- **Vague harmonics and muddy chord pitch.** Dropping close-voiced chords with `tal.transpose = -1` (pushing `C3-E3-G3` down into muddy `C2-E2-G2`), turning on `tal.chorus` (a threshold switch in TAL: off below `50%`, on at `50%+`), and scooping `tal.eq[3..7]` smear chord pitches together (`+14 dB` chord-vs-non-chord contrast). Keep true octave (`tal.transpose = 0` or `+1`), set `tal.chorus = 0%` (use L/R mic pan and ping-pong delay for stereo width without pitch smear), and keep midrange EQ focused (`+19 to +23 dB` pitch specificity).
- **False rests from a single Demucs stem.** HT-Demucs can split single beats of a rhythm synth between `guitar.wav` and `other.wav`, making one stem look empty on that beat (e.g., Beat 1 and Beat 3 of Bar 17 in *I Love You Always Forever*). Always cross-check against `all-parts.mid` (Dettato) and `guitar + other` or the untouched master before writing rests or chord voicings.
- **Unnecessary acapella splicing.** If a vocal loop already fits the bar cleanly (e.g., *Ms. New Booty*'s 4-bar chorus stretched 1.07×), tempo-match it as one continuous clip instead of slicing and pasting extra words onto bar endings; let rhythmic delay bridge the natural breath.
