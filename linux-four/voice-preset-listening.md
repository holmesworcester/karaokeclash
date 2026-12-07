# What changed in the voice presets

The member called “Doin’ It Right” very close and “Fragments of Time” pretty good after the comparisons switched to matched performances. The member still heard a mismatch in the earlier “O Judge” phrase even after its levels matched. The revised take below is awaiting their listening judgment.

## How we compared

We used the same words or vowels, register, chord changes, bends and entrances as the reference passage. We fed an independently recorded human voice into the desk. Singing the phrase differently, using a heavily tuned guide or starting a solo without its musical context made it hard to tell whether the patch was improving. The dry performances come from covers, individual spoken words or recorded sustained vowels. The reference clips include stem estimates and exposed passages from mixes. For example, some bass synth remains in the Daft Punk chant reference.

Original, desk and dry mic each have their own level-matched stereo WAV and can switch at the same playhead. The review exports 48 kHz, 24-bit PCM. A 48 kHz export preserves the engine output. It cannot restore treble lost in a 22.05 kHz speech generator or remove artifacts already present in a cover. We kept the lower-rate neural reconstruction as a separate experiment.

## Changes we could hear or measure

| Passage | Change that mattered | What the rendered audio showed |
| --- | --- | --- |
| Daft Punk, “Doin’ It Right” | Flatten the modulator’s level before vocoding, soften its top end, then restore a narrow consonant band. Tune the carrier harmonics for the bass and upper notes separately. This brought the words forward without bringing back the whole dry singer. | Spectral centroid was 610 Hz in the recording and 621 Hz on the desk. The mean spectral error was 1.49 dB. Waveform correlation against the studio reference was 0.58 over the scored window. The close listening result still leaves audible differences. |
| Daft Punk, “Fragments of Time” | Follow the wordless talk-box solo after Todd Edwards’s chorus. Use one upper-note carrier, smooth the driver’s top end and let vibrato appear on the hold. A hard polyphonic carrier obscured the change of mouth shape. | The sustained A measured 440.5 Hz in the recording and 441.5 Hz on the desk. The desk still had less high-frequency energy. |
| Imogen Heap, “Hide and Seek” | Follow the DigiTech harmonizer arrangement with Chorale. Balance the harmony against the sung lead, soften upper partials on the vowel and preserve a separate consonant path. Listen to the held “seek” for fast level fluctuations that sound rattly. | Upper harmonics relative to the body of “hide” were −27.0 dB in the recording and −28.1 dB on the desk. Fast level variation on “seek” was 9.2% and 9.4%. Release timing still differed, and the member hasn’t confirmed the timbre. |
| Laurie Anderson, “O Superman” | Keep the “ha” on its own mic. In the chord mic, retain the sung fundamental and the consonant edge, soften the signal driving TAL, and shorten its release. The comparison singer dips into “judge” and then returns to the chord. | The voiced onset measured 193 Hz in the reference, 208 Hz in the previous take and 192 Hz in the revision. The unwanted 950–1,500 Hz ringing relative to the 175–225 Hz voice band went from +2.2 dB to −23.6 dB. The reference measured −25.6 dB. |
| Kraftwerk, “The Voice of Energy” | Compress and EQ speech into a fixed carrier near 57.3 Hz. Retain short consonants while reducing the original singer’s pitched component. | Harmonics of the carrier accounted for 66.9% of the reference’s 400–2,200 Hz energy and 63.8% on the desk. The desk still had a lower overall spectral centroid. |

For Kanye West’s “Love Lockdown”, pitch correction on a solo vocal is the relevant mechanism. The preset uses Tunelet. The listening session established no comparable approval for that patch. The classic hardware-inspired presets are desk approximations. Engine choices and source attributions live in the [preset catalog](song_voice_presets.py).

## Why “O Judge” needed another pass

The old take matched the average volume of the word while the synth kept ringing through its first 100 ms. A whole-clip spectrum hid this because the repeated “ha” dominates much of the excerpt. We measured the start of the consonant, the following vowel and the held note separately.

Two changes contributed. The independent performance now holds the opening “O” longer and moves down to the pitch of the voiced consonant. The mic preset blends that sung body and a filtered consonant with TAL. The preset also compensates for TAL’s octave offset, so performers enter notes at the pitches they hear. A replay of the earlier TAL preset on the revised mic still produced a pitch near 208 Hz on the consonant. The new preset on that same mic produced 192 Hz. The first consonant now arrives 16 ms early. Its 2.3–3.5 kHz edge relative to the pitched body measured −13.0 dB in the reference and −12.7 dB in the revision. The whole word is 3.0 dB quieter than “O” on the desk and 2.9 dB quieter on the record. The prepared performance supplies the pitch dip. A live singer controls it with their voice.

## What reaches the live mic

A comparison exposed a missing piece. The approved chant audition used per-note oscillator amplitudes and phases, while the ordinary preset used a generic carrier. The desk now carries those oscillator settings by MIDI pitch for the Daft Punk chant, VC-10 and microKORG patches. Repeated notes can rotate through several timbres. Chords outside the calibrated set use the preset’s ordinary synth. The performer supplies the voice and its timing.

We replayed the same human recordings and scores through the live mic selection, then compared the stereo WAVs with the approved desk auditions. “Doin’ It Right” differed by at most one 24-bit PCM step. “Fragments of Time” matched sample for sample. These figures compare two desk paths. The table above compares the desk with the records.

Run `mise run test-song-builder` for the editor and fold rules, and `mise run test-song-builder-desk` for native routing. On a machine with the reference recordings, `mise run review-song-voices` rebuilds the listening page and writes the spectrum, timing, word balance and live-preset measurements to `build/evidence/song-voices/measurements.json`.
