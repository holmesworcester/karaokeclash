# Why we shelved MIDI repeat correction

**Decision, 29 December 2026.** Keep **Fill repeats** off by default. We wanted to use repetitions within a song to recover instrument notes that Dettato misses under singing. The test that mattered was whether a singer could grab one coherent part, even if Dettato gave it the wrong name.

A repeating bass line can identify the same passage twice. It tells us very little about whether the lead should enter both times. The cautious rules rarely helped. The aggressive rule spread parts across sections, making the arrangement more uniform.

## How the arrangement changed

In Fischerspooner’s *Emerge* at 1:44.8–1:52.8, the original MIDI had 40 synth bass attacks and no synth lead. **Fill repeats** kept the bass and added 175 synth lead attacks. The result went from 40 attacks to 215 without any requirement for evidence of a lead in that passage.

The side-by-side demos deliberately showed the most changed eight seconds of each song. Across the full, unmodified playlist, the switch added 233,115 notes to 1,098,721 (+21.2%) and changed 536 of 539 recordings. Those counts measure the extent of the edits. We had no independent score for those recordings.

## What the “clean reference” meant

We took one active passage of roughly 15 seconds per song, favoring quiet vocals. We ran Dettato 2.0.1 on the separated backing, added singing from elsewhere in the same recording at its original relative level, then transcribed both the mix and the backing after a second Demucs separation. An early control repeated separation without adding vocals.

The **reference** was Dettato’s first pass on that exact backing. It could contain vocal bleed and transcription errors. This measured how well we could restore lost detections. A real note missed by the first pass would count as an unmatched addition.

We matched notes one-to-one by pitch and onset within 80 ms, excluding the first and last 300 ms, vocals and drums. This score ignores duration, instrument names and grouping. For **grabbing**, we picked the best single lane for each reference part after seeing the answer. Its F1 score balances how much of the part survived against how cleanly it was isolated.

## Early tests

**Trust quieter repeats.** On the first 20 songs, both the mix and the re-separated backing missed the same 292 reference notes. We aligned similar bars by their spectra. Taking the closest bar recovered 99 notes in 1,116 proposals. Favoring quieter vocals recovered 92 in 1,190. Requiring three supporting bars plus local evidence recovered 24 in 28.

**Vote on names.** We tried relabeling notes individually and voting by part. A Bayesian vote by bar favored keeping the name when both local passes agreed. It fixed 89 labels and broke none on the first 20 songs, then fixed none and broke 70 on 12 new songs. A single wrong decision could relabel dozens of notes. Renaming also left merged parts together.

**Split lanes.** We regrouped with an eight-note minimum instead of 30 and disabled merging by instrument name. Splitting the original lanes along those boundaries removed wanted notes along with the contamination. Across 53 parts in 32 songs, 11 improved and 17 worsened. Mean best-lane F1 fell from 79.2% to 76.5%. On Adele’s *Hello* it fell from 80.8% to 58.5%.

## Three ways to fill gaps

- **Back off on weak repeats.** We searched two-second windows outside the excerpt and an eight-second buffer. We checked waveform, spectrum and nearby MIDI matches, required two distinct returns and at least 70% weighted agreement, and aligned parts using shared notes. A separate deletion trial removed 82 notes, including 23 reference matches. We dropped deletion.
- **Learn the confidence.** We fitted Bayesian logistic regression using repeat agreement, harmonic evidence and local Dettato onset and frame scores, leaving one song out at a time. At a 0.5 cutoff, 22 parts improved and 24 worsened.
- **Assume repeats are identical.** The desk’s MIDI-only rule pools instruments and matches pitches and attacks on a 32-position bar grid. Matching neighbors can bridge a gap. A note seen in two or more distinct bars and at least a third of the matching group can fill every missing occurrence in the most common lane. Only original detections vote. No local audio evidence is required.

## How many lost notes came back?

On 48 recordings, the re-separated backing retained 5,904 of 6,808 reference notes. The denominator here is **904 gaps in that pass alone**. The desk test inserted each masked excerpt into the song’s backing MIDI, ran the switch on the whole song and scored only the excerpt.

| Method | Added | Recovered | Unmatched | Share of gaps recovered | Mean change in best-lane F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Conservative audio checks | 56 | 45 | 11 | 5.0% | +0.26 percentage points |
| Bayesian score | 200 | 111 | 89 | 12.3% | +0.20 percentage points |
| Fill repeats | 1,815 | 231 | 1,584 | 25.6% | Unmeasured |

The conservative rule changed nine songs. Using the original backing, we estimated that 230 gaps had strong harmonic and MIDI support elsewhere under our audio criteria. The search found candidates for 220 of those and rejected 175. Lowering the vote to 50% recovered 56 notes with 14 unmatched. All 11 gains came from the original 20 development songs. Relaxing several checks recovered 75 with 56 unmatched.

## Why we stopped

**Only 12.7% of the desk additions matched a missing reference note.** These were exploratory comparisons on reused clips. Repetition gave us candidates, but we never established a reliable way to distinguish a masked note from an intentional rest. Reconsider this only with evidence for the specific part at the destination and a gain on independently reviewed, held-out parts that include real rests and arrangement changes.

The [desk implementation](linux-four/repeat_fill.py) and [tests](tests/test_repeat_fill.py) remain available for comparison. The session switch leaves source MIDI and saved arrangements unchanged.
