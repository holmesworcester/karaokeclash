# Proposed routing for songs with multiple lyric parts

This is the plan for an opt-in split on a song. The member's approval and confirmation of the routing rule with the auto-harmonies thread are pending.

## One owner for each sung passage

Use the extraction roles in `extraction.md`. Compare the words and their phrasing on the recording clock with vocal activity in the stems. A second melody in a MIDI track alone cannot identify who sang which words.

* A different lyric, an independently timed answer, or a duet partner taking a verse belongs to an assignable lead. This includes a response that repeats the caller's words after the call. Preserve the stable extraction ID and its musical role, including `backing-vocal-loop` for recurring samples.
* A second voice singing the same words with the lead belongs to auto-harmonies. Link it to the singer it doubles using `lead-harmony` and `follows`. A singer can answer in a verse and double the lead in a chorus. Classify the spans separately, with one owner for each performance of a phrase.
* Keep unresolved voices on the combined guide for review. A stem filename, shared pitch, repeated refrain, pan position or conflicting transcript is insufficient by itself. Use aligned part-specific words when available. For a combined guide, compare independently transcribed and aligned voice candidates with the master before assigning words or notes.

## Desk and builder

Keep the words and single-part MIDI together under the recording's existing `extraction.parts` ID. Project both from the Full clock into each cut and repeat. Use a guide on that clock when available. A part identifies the performance across cuts and mic reassignments.

The song-builder branch selects `sourceSong`, `section` and `voice` for each placement on mics 1–3. It currently takes notes from the chosen voice and words from the whole section. For a recording with resolved parts, the chosen voice should supply the section's words as well. Preserve the existing voice references in saved takes. Assigning a part should be an operator choice.

Proposed audience default for a resolved song is one view with a singer name and colour on each line. Split view groups the selected voices into two areas of the same singer window on the same transport. Save that choice per song. Give the layout selector and each mic's part selector stable dotted GTK names for MIDI mapping.

## Acceptance on the installed recordings

| Recording | Check |
| --- | --- |
| P!nk feat. Nate Ruess, *Just Give Me a Reason* | Separate guides and word charts. In Full, Nate is active at 79.3 s and P!nk answers at 83.0 s. Check their overlap near 84.2 s and a same-word chorus passage as the harmony control. |
| The Offspring, *Pretty Fly (For a White Guy)* | The installed Main chart puts the call and its answer in one row. Its first call starts at 0.015 s and its first response at 2.520 s on the cut clock. Check ownership within that row and again after the loop wraps. |
| Kanye West, *Stronger* | The lead and Daft Punk sample have separate guides and timed charts. At 26.5 s in Full both have active words. Check both at once, then change views and swap mics. |

Before implementing, short mono PCM renders of the existing guides confirmed the source material. On *Just Give Me a Reason*, the 1.6 s window at 79.3 s measured −18.7 dBFS RMS for Nate and digital silence for P!nk. The 0.9 s window at 83.0 s measured −20.5 dBFS for P!nk and −60.1 dBFS for Nate. On *Stronger*, the 0.85 s window at 26.5 s measured −15.5 dBFS for the lead and −23.2 dBFS for the sample. These are guide measurements. Desk acceptance requires the rendered mic output and audience frames.

Verify against independently reviewed line and note landmarks, with any questionable passage identified explicitly. Check each line's owner, attack and release in both layouts, including simultaneous words, a seek and a loop wrap. Render individual mic outputs with the native desk and compare their notes, rests and timing to the corresponding vocal references. Run deterministic cases in PRs and the real-song cases on the provisioned runner using named Mise tasks. Use a private test desk and read-only recording sources.
