---
name: listen-and-judge
description: Compare how two recordings sound and say what differs, by how much and at what second, using models of human hearing. Use before showing anyone a rendered voice, robot, mix or effect, when asked whether something sounds right, glitchy, crackly, dull, thin, doubled or close to a record, or when choosing between versions.
---

# Listen and judge

You can't hear audio. These tools stand in for ears. They are good at saying what is different and where. They are not good at saying what someone will like. Use them to remove every fault they can find, then ask the person.

## Run it

```bash
S=.agents/skills/listen-and-judge/scripts
python3 $S/judge.py record.wav mine.wav --words "what should be sung" --picture cmp.png
python3 $S/ear.py record.wav a.wav b.wav --start 0 --end 4.6     # the ear model alone, a few seconds a clip
python3 $S/prove.py record.wav                                   # are the measures trustworthy on this material?
```

The first file is the reference. The attempt should have the same words and timing; it is lined up to within a quarter of a second and matched for loudness on the vowels. Four to ten seconds works best. Always open the picture.

## Read it

`ear.py` gives eleven numbers, all 0 when the clips sound the same:

| Measure | Means | People say |
|---|---|---|
| tone | average difference across the ear's 40 places in held notes, dB | “different voice”, “hollow”, “boxy” |
| treble | + brighter, − duller, dB | “muffled”, “harsh” |
| hiss | how far s, t, k and breath are off, dB | “no consonants”, “lispy” |
| gaps | + the quiet moments are filled in, − too empty, dB | “washy”, “choppy” |
| crackle | + buzz and clicking inside held notes, − too glassy, dB | “crackly”, “gritty”, “smooth” |
| waver | slow beating and tremble, dB | “wobbly”, “static” |
| sides | + narrower or less doubled, − wider | “two voices”, “chorus”, “thin” |
| pitch | sung note, cents | “out of tune” |
| holes | ms where the attempt drops out | “glitchy”, “cuts out” |
| spikes | ms where its top end shoots over the reference | “spitty”, “ticks” |
| clicks | extra ticks and bad joins | “glitchy”, “pops” |

`holes`, `spikes` and `clicks` come with their times. `judge.py` adds:

- **Roughness**, from the hearing model in the ECMA-418-2 standard. Compare with the reference's own figure. A second opinion on crackle.
- **Words**: the share a speech recogniser hears, over three hearings. Compare with the reference's share, never with 100%.
- **Learned models**, below.

It says which listeners it did not hear from. Don't report on those.

## Does it hurt?

`hurts.py` looks at one voice alone, with no reference. Run it on every robot before anyone hears it.

```bash
python3 $S/hurts.py out/mic-B.wav out/mic-C.wav --start 126 --end 131
```

There are two ways to hurt, and each needs its own fix:

- **Shrill**: high `sharp` and `bite`. Too much at 2 to 5.5 kHz. Turn the top down.
- **Overdriven**: high `rough`, low `flat`. The synth is hotter than its limiter. Turn the synth down; an EQ cut after it only muffles the damage. `bounce-oke` names the singer and says by how many dB.

On Hips Don't Lie the user called both kinds shrill. The first talk box had `bite` -2.5 dB. Its replacement measured -28 dB and hurt more, with `rough` up from 0.21 to 0.37 and `flat` down from 10.4 to 6.8 dB. It was 18 dB over. That is one song and one listener, so there is no pass mark: compare versions of the same part. A low part reads rougher than a high one even when clean.

Sources: [Kumar et al. 2012](https://pmc.ncbi.nlm.nih.gov/articles/PMC3505833) on unpleasant sounds, [Arnal et al. 2015](https://pmc.ncbi.nlm.nih.gov/articles/PMC4562283) on roughness and screams, [DIN 45692 sharpness](https://pub.dega-akustik.de/DAGA_2017/data/articles/000299.pdf).

## The learned models

Seven distances from the reference, 0 = identical. Compare attempts with each other on one model; the scales have nothing to do with each other.

| Key | What it is | Use it for |
|---|---|---|
| `clap_style` | statistics of Microsoft CLAP's layers; best of 18 representations at predicting which of two sounds people call closer (73.5%, single instrument notes) | overall likeness of timbre |
| `zimtohrli` | Google's model of the ear, built for small differences | nearly identical clips; timing and singer move it too |
| `clap` | what kind of sound it is | gross differences |
| `fx`, `afx` | encoders trained to recognise audio effects | whether the processing matches; stereo width swamps them, so match `sides` first |
| `cdpam` | trained on just-noticeable differences in speech | artefacts; mono |
| `jtfs` | time-frequency scattering, a cut-down setting | texture; the weakest witness here |

They say nearer or further, never why. Believe them when most agree and the gap is bigger than timing alone can cause: a 50 ms shift moves `clap` by up to 0.04, `cdpam` by 0.02 and `jtfs` by 0.06, and `fx` hardly at all. `fx` and `afx` react most clearly to chorus and crackle, but for a low-pass they say only that there is one, not how strong. On four versions of the “Stronger” robot, six of the seven put the latest one closest; `jtfs` preferred the first, by less than its own timing error. **Test a model's taste before believing it.** When the models like a change, run the same change against a clip that you know doesn't have it. On “Stronger” they moved closer to the record with every amount of reverb and further from a dry robot with every amount, so the record does have some. If they had liked it on both, it would have meant nothing.

In the published test the best model picks the same sound as people about three times in four, and a plain MFCC comparison does nearly as well, so none of them outranks a person or a named fault from `ear.py`.

Asking an audio-language model which clip is better is not worth it yet: in a 2026 test on music the best agreed with experts 67% of the time, where guessing gets 50%, and several followed the order the clips came in ([paper](https://arxiv.org/html/2610.13247v1)).

## Trust it only as far as it has been tested

`prove.py` puts thirteen known faults into a clip at four strengths and shows which measure notices, how soon, and what else moves. Harmless changes (volume, a 2 ms move, faint noise, half a dB of treble, re-saving) must not register. Run it once on any new kind of material.

Known limits:

- A dropout shorter than about 20 ms doesn't count as a hole; look at the picture.
- `treble` misses changes under about 2 dB. `tone` between two different singers never reaches 0: 3 to 4 dB is normal for a good match.
- Everything assumes the same words at the same time. It can't compare different phrases.
- A tone correction fitted on the same clip will flatter it. Check a second singer.
- No measure knows what is musical, funny or good.

When a person hears something these missed, add the fault to `faults.py`, make a measure catch it, and rerun `prove.py` before fixing the sound. `mise run test-listening` runs the same check in CI.

## Set up

`ear.py` and `prove.py` need Python with NumPy and SciPy, and ffmpeg; pictures need Matplotlib. `scripts/install-transcript-model` builds the speech recogniser; a larger Whisper model in `KARAOKE_WHISPER_MODEL` reads robots better. The roughness standard and learned models live in `/mnt/storage/holmes-karaoke/private/listening` (or `KARAOKE_LISTENING`); its `NOTES.md` has sources, versions and licences. They are for judging here, not for shipping: some licences are research-only.
