# What changed in the voice presets

The member called “Doin’ It Right” very close and “Fragments of Time” pretty good after the comparisons switched to matched performances. The “O Judge” phrase in “O Superman” still sounds wrong to them. Retain those listening judgments alongside the measurements.

## How we compared

We used the same words or vowels, register, chord changes, bends and entrances as the reference passage. We fed an independently recorded human voice into the desk. Singing the phrase differently, using a heavily tuned guide or starting a solo without its musical context made it hard to tell whether the patch was improving. The dry performances come from covers, individual spoken words or recorded sustained vowels. The reference clips include stem estimates and exposed passages from mixes. For example, some bass synth remains in the Daft Punk chant reference.

Original, desk and dry mic each have their own level-matched stereo WAV and can switch at the same playhead. The review exports 48 kHz, 24-bit PCM. A 48 kHz export preserves the engine output. It cannot restore treble lost in a 22.05 kHz speech generator or remove artifacts already present in a cover. We kept the lower-rate neural reconstruction as a separate experiment.

## Changes we could hear or measure

| Passage | Change that mattered | What the rendered audio showed |
| --- | --- | --- |
| Daft Punk, “Doin’ It Right” | Flatten the modulator’s level before vocoding, soften its top end, then restore a narrow consonant band. Tune the carrier harmonics for the bass and upper notes separately. This brought the words forward without bringing back the whole dry singer. | Spectral centroid was 610 Hz in the recording and 621 Hz on the desk. The mean spectral error was 1.49 dB. Waveform correlation against the studio reference was 0.58 over the scored window. The close listening result still leaves audible differences. |
| Daft Punk, “Fragments of Time” | Follow the wordless talk-box solo after Todd Edwards’s chorus. Use one upper-note carrier, smooth the driver’s top end and let vibrato appear on the hold. A hard polyphonic carrier obscured the change of mouth shape. | The sustained A measured 440.5 Hz in the recording and 441.5 Hz on the desk. The desk still had less high-frequency energy. |
| Imogen Heap, “Hide and Seek” | Follow the DigiTech harmonizer arrangement with Chorale. Balance the harmony against the sung lead, soften upper partials on the vowel and preserve a separate consonant path. Listen to the held “seek” for fast level fluctuations that sound rattly. | Upper harmonics relative to the body of “hide” were −27.0 dB in the recording and −28.1 dB on the desk. Fast level variation on “seek” was 9.2% and 9.4%. Release timing still differed, and the member hasn’t confirmed the timbre. |
| Laurie Anderson, “O Superman” | Put the VP-330-style chord voice and the captured “ha” loop on separate mics. Control the onset of “judge” independently from its held level. Preserve the breath attack on the pulse. | “Judge” relative to “O” measured −2.9 dB in the recording and −2.8 dB on the desk. The first 100 ms measured −11.2 and −11.0 dB. Those fixes addressed the level jump. The member still hears a timbre mismatch. |
| Kraftwerk, “The Voice of Energy” | Compress and EQ speech into a fixed carrier near 57.3 Hz. Retain short consonants while reducing the original singer’s pitched component. | Harmonics of the carrier accounted for 66.9% of the reference’s 400–2,200 Hz energy and 63.8% on the desk. The desk still had a lower overall spectral centroid. |

For Kanye West’s “Love Lockdown”, pitch correction on a solo vocal is the relevant mechanism. The preset uses Tunelet. The listening session established no comparable approval for that patch. The classic hardware-inspired presets are desk approximations. Engine choices and source attributions live in the [preset catalog](song_voice_presets.py).

## What reaches the live mic

A comparison exposed a missing piece. The approved chant audition used per-note oscillator amplitudes and phases, while the ordinary preset used a generic carrier. The desk now carries those oscillator settings by MIDI pitch for the Daft Punk chant, VC-10 and microKORG patches. Repeated notes can rotate through several timbres. Chords outside the calibrated set use the preset’s ordinary synth. The performer supplies the voice and its timing.

We replayed the same human recordings and scores through the live mic selection, then compared the stereo WAVs with the approved desk auditions. “Doin’ It Right” differed by at most one 24-bit PCM step. “Fragments of Time” matched sample for sample. These figures compare two desk paths. The table above compares the desk with the records.

Run `mise run test-song-builder` for the editor and fold rules, and `mise run test-song-builder-desk` for native routing. On a machine with the reference recordings, `mise run review-song-voices` rebuilds the listening page and writes the spectrum, timing, word balance and live-preset measurements to `build/evidence/song-voices/measurements.json`.
