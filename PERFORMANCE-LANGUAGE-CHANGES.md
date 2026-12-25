# Review notes for the `.oke` revision

For the current importer and proposed syntax, see [Writing a performance](PERFORMANCE-LANGUAGE.md). The [Sweet Dreams migration](PERFORMANCE-LANGUAGE.md#migrate-without-moving-the-music) shows which settings stay in the performance and which move to the recording edition.

## Follow-up after the first arrangement

The design now uses optional recording aliases, explicit word masks, one-based musical positions and separate controls for timing, carrier activity and singer turns. A backing cut can leave a chant running. A reply can overlap the caller. A live choice honors the cues singers have already seen. The [acceptance checks](PERFORMANCE-LANGUAGE.md#checks-for-the-first-implementation) cover these cases.

The rest of this file records the earlier review, before the desk could import the first arrangement.

## Original comparison

These notes compare the earlier revision with the draft on local `main` at `2be7db0` and record the decisions made after reviewing `f8e4203`. The proposal is on `oke-loops-tempo-key`. No parser, audio engine or application changes are included.

## What changes for an author

| Earlier assumption | Revised rule |
| --- | --- |
| A quote selects a whole labeled section. | A quote selects exactly those words. Use a range for more, or a label to find an instrumental passage. |
| The author must resolve ambiguous matches. | Choose a complete match automatically. Optional qualifiers steer it. Pin the chosen occurrence in the take. |
| `A sings` advances the backing. | Write `A leads` for the usual backing and lead together. Use `lyrics` for a different lyrical lead. `A sings` runs an independent vocal once. |
| An accompaniment normally ends with the current passage. | `B loops` continues until replaced, stopped or given an ending. The old indented `+` is unnecessary. |
| All carriers stay on their original source. | A role such as `bass` follows backing changes. `bass from "…"` stays attached to a particular recording. |
| The transition might change key automatically. | One `transpose` offset moves pitched material together. A cut does not imply automatic harmonic matching. |
| Gentle and Tight need preset time windows. | Fit controls how far to move toward an alignment. Articulation controls what the matcher optimizes. Shift is independent. |

The main example is a useful test of the design. D can take the backing, sing A’s previous words and change B’s melody on beat three. B never needs to restart the chant. Changing any one of those decisions should leave the others intact.

## Evidence from the local library

The measurements below come from the full cuts in MIDI Zone and the finished playlist entries, using the word and section readers in `linux-four/song_builder_audio.py` and `linux-four/song_builder_playlist.py`. No playback was required.

- All 609 catalog entries yielded timing metadata. Of 244,573 timed lead words, 62,960 (25.7%) had onsets outside every labeled section across 318 recordings. Another 183 onsets belonged to several sections. This supersedes the earlier partial count.
- The playlist reader reported 10,873 of 61,048 observed bars with a beat count other than four. The count alone cannot establish a time signature. Keep the distinction between known meter and the desk’s fallback clock.
- In `milkshake-e60cc3`, the opening pickup of the matched phrase starts 221–263 ms before the downbeat across eight occurrences. The second word starts anywhere from 47 ms early to 5 ms late. The source phrasing survives without a cutoff for classifying early words.
- In `technologic-cd4715`, the first four words of the teaser occupy about 0.46 bars in the full recording. The next identical fragment begins 16 bars later. The first eight words include a 102 ms onset interval. Song Builder’s 125 ms suggestion constraint cannot be a universal playback rule.
- In `get-low-970afa`, the teaser’s complete text recurs at intervals of roughly 32, 28, 28 and 24 bars. Those are distances between appearances in the song. The first matching excerpt lasts about four bars.

## Decisions from review

1. **Loop length.** Honor the explicit period, then reviewed material, then a local repeating pattern. An isolated phrase gives a provisional span. Keep pickup and release times even where two cue intervals overlap.
2. **Competing loops.** Use a bar boundary for an unqualified live transpose change. Name a particular loop when its boundary matters. A long loop elsewhere has no veto.
3. **New backing.** Cut at the authored position. Apply the incoming offset then. Do not postpone the entrance to accommodate a different part.
4. **Early carriers.** Compute lead-in against the upcoming entrance in musical time through any tempo ramp. An early carrier keeps the shared transpose in force until the cut.
5. **Late choices.** Preserve the scheduled cut. When there is no usable outgoing transition, keep the current tempo into the next backing and use a complete incoming span when available.
6. **Pitch shifting.** The existing backing path in `native/engine.cpp` uses `TempoWarp` to preserve pitch while changing speed. The live pitch effect in `native/FourMixer.h` processes a mic. Stereo backing transposition still needs quality, timing and processing-load measurements.
7. **Syntax.** Assign values with `=`, ramp with `->`, and use verbs for actions. A dollar sign references a declared choice. An unqualified lyric cue uses the backing. A performer-qualified cue follows that singer.
8. **Consistency.** A handoff splits responsibility on one timeline. When voices overlap, the proposed solo fallback gives the primary line priority. A duet and an ensemble must be jointly playable. Later written and live effect changes start from the value currently sounding.

## Still to validate

- Compare untouched, phase-shifted and fitted versions of the same passage, including a blind listening pass and an actual singer. Check for lost breaths, displaced accents, difficult joins and cues that move after a singer has already seen them.
- Test a held vowel across a carrier change. Current precomputed parts cannot by themselves establish that the running voice survives a live change.
- Try the proposed voice allocation with real duets. Decide how to express two singers trading a single fast part after testing handoffs by phrase, line and bar.
- Use the [behavioral checks](PERFORMANCE-LANGUAGE.md#checks-for-the-first-implementation) when an implementation exists. The examples describe expected behavior. No playback implementation has been tested.

Interface design and recording effect automation are outside this revision.
