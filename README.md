# Karaoke Playground 4 for Linux

The current Linux app has one shared song library, four microphone strips, five selectable audio sources and a separate 2×2 singer display. This checkout supplies the operator and audience interfaces and the native loop transport.

GitHub carries the desk source and karaoke preparation skill. The runtime and recording-specific data are provisioned separately. On a prepared machine, `scripts/desk-data store` saves the local charts, model and reference fixtures into the user's desk data directory. On a new checkout, run `scripts/desk-data link /path/to/desk-assets` (or set `KARAOKE_DESK_ASSETS`) to use that library. The installer fetches the pinned Basic Pitch model when needed. The source-only CI task builds the native desk and exercises the controls with synthetic recordings. The provisioned Framework runs the full library suite, including a four-mic Chord Tune callback budget check, using the same Mise tasks as a workstation. With PipeWire, `pw-cli`, the installed Get Low vocal and the Doin’ It Right backing score, `mise run test-desk` also opens a private 48 kHz JACK graph and measures the bass in the live Chorale return. The scheduled and manually dispatched installed-library job retains the measured pitches if the progression check fails.

## Install and open

Install the runtime dependencies and build tools on Ubuntu 26.04 x86-64:

```sh
sudo apt install curl cmake make g++ nodejs rustc patch libasound2t64 libfreetype6 libjack-jackd2-dev pipewire-jack pipewire-bin python3-gi-cairo gir1.2-gtk-3.0 python3-numpy python3-mido python3-scipy python3-onnxruntime ffmpeg mesa-vulkan-drivers
```

Extract the [pinned Linux runtime](https://github.com/holmesworcester/karaokeclash/releases/tag/four-way-linux-clean), then run the installer from this checkout:

```sh
scripts/install-linux-four /path/to/KaraokePlayground-4-linux-x86_64
karaoke-playground-4
```

The desktop application and command use the same checkout. Its mixer builds on first launch. The runtime supplies audio preparation, worker support and the pitch processor. The old eight-list control desk is deprecated. On the Framework, keep the provisioned runtime and media in place. A clean runtime starts with an empty library; use **Add song** or set `KARAOKE_IMPORTS` to existing prepared songs. Scripted preparation uses the local song-analysis environment. Custom preparation also uses a signed-in Codex CLI. Character voices require their local models.

## Live tuning and harmony

Open **…** below a mic fader. The voice selector beside **Hear** chooses an effect. The row below it sets the singer’s automatic tuning.

- For **Autotune**, choose **Autotune** in the mic's voice box, then **Rubber Band** as the engine. Sing a sustained vowel. **Retune** at 0 ms snaps to the nearest note in the active key. At 40 ms it keeps some natural movement. Unknown keys use the chromatic scale.
- For harmonies, press **Harmony** in the **Autotune** box. It is available when the recording has a backing harmony chart. Written intervals and rests follow the song. The **Harmony**, **Pan** and **Spread** knobs control level, position and width.
- To sing the record's exact melody, press **Force to tune**. It is available when the recording's lead has been [measured](PERFORMANCE-LANGUAGE.md#follow-the-recorded-singer). The mic takes the recorded singer's pitch with every slide and all of the vibrato, in the live singer's octave. Harmonies sit on that melody too. Each mic remembers the button, and `mic.N.force_tune` is its MIDI target. Sections without backing voices keep the tuned lead.
- For a MIDI chord, choose **Chord Tune (Rubber Band)** beside **Hear**. Select a scored arrangement and sing or press **Hear**. The chord controls replace the automatic tuning row until you switch voices. Choose **Sound → Clear stack** to start.

The engine for automatic vocals defaults to Tunelet. The desk saves it per mic, including in presets and MIDI mapping under `mic.1.vocal_engine` through `mic.4.vocal_engine`. Song Builder’s **Lead tuning engine** can set an engine for the lead mics on version load. **Use each mic’s setting** respects individual choices and is the default for older versions.

Rubber Band follows the singer’s measured pitch using the short analysis window. By default it keeps formants and renders up to four harmony voices per mic. Shifts beyond two octaves fold by whole octaves. Pitch detection and the chosen retune time affect how quickly a new note settles.

### Listening to Chord Tune (Rubber Band)

With the song stopped, press **Hear** to try the assigned notes without the backing. Toggle **Compare dry** while singing or using **Test vocal**. This bypasses just Chord Tune with a 6 ms crossfade. The mic gate, limiter and other effects stay in place. Click **Dry only** to return. Switching voice or reopening the desk clears the comparison.

**Sound** offers ten starting points. **Original** keeps the previous chord sound. Try **Clear stack** or **Close duet** for distinct words, **Soft backing** for a prominent natural lead, **Warm choir** or **Wide shimmer** for a spread chord, and **Robot solo**, **Bright robot**, **Dark robot** or **Overdrive** for stronger coloration.

- **Dry / Wet** blends the gated mic and the tuned chord. **Chord level** adjusts the chord alone. At 100% wet a missing score gives silence.
- **Voices** limits the stack to the nearest one to four available notes. **Detune** separates them by up to 25 cents either side of the score and spreads centered voices across the stereo field. The score and register determine which notes are available.
- **Chord tone** cuts or boosts treble. **Drive** adds soft saturation. Clearing **Keep formants** lets the vowel resonances move with the notes.
- The desk remembers these settings per mic. The **Rubber Band chord** preset group stores the six sound controls. MIDI targets use `mic.N.chord.` followed by `sound`, `compare`, `wet`, `voices`, `tone`, `detune`, `drive` or `formants`.

### Fixed pitch shift

Open **…** under a mic fader. In the voice selector beside **Hear**, choose **Pitch Shift (Rubber Band)**. Each mic starts at +3 semitones, 100% wet with formants preserved. Adjust **Semitones** from −12 to +12. Reduce **Wet %** to add the original voice. Clear **Preserve formants** to shift the vowel resonances too. Choose **Dry** to exit the effect. The desk saves these controls per mic and exposes them to MIDI and presets. Pitch Shift works with live input, Hear and Test vocal. It uses a fixed interval independent of the score.

### Standalone JACK client

Run `scripts/karaoke-live-pitch 3` to shift one microphone up three semitones, or use `-3` to shift down. The command prints two JACK port names. In the PipeWire patchbay, route your microphone to `KaraokePitch:mic` and route `KaraokePitch:shifted` to the desk mic input you want. Disconnect the direct connection from that microphone to that desk input if you want to hear only the shifted voice. Ctrl+C closes the monitor. Each instance has its own ports.

The desk and standalone client share a private build of Rubber Band 4.0.0 using curl, tar, patch, g++ and JACK headers. The monitor uses the R2 engine with formant preservation and a 512-sample analysis window at 48 kHz. It can run alongside an open desk. The short window trades low-frequency resolution for faster vocal attacks.

Run `mise run test-live-pitch` to measure the pitch shift and the delay of word envelopes between two synchronized JACK inputs. The test uses PipeWire, pw-link, the ALSA spoken channel check from alsa-utils, FFmpeg and system Python with NumPy and SciPy. Set `KARAOKE_PITCH_TEST_VOICE` to use a local recording and `KARAOKE_PITCH_TEST_PERIOD` to select the audio period in frames. On a provisioned desk, `mise run test-live-pitch -- --desk` measures the built-in Pitch Shift voice against the same desk mic in bypass. Measurements and server logs are in `build/evidence/live-pitch/`. With the desk mixer in both paths, shifting speech up and down three semitones added 10.0–10.25 ms at a 128-frame period. A recorded sung vowel measured 11.25 ms in both directions at a 256-frame period. These are digital signal delays. Measuring microphone-to-headphone latency additionally requires a hardware loopback.

## Operator desk

On one display the operator desk opens first. Choose **Audience** to open the singer window. With a second display connected, the singer window opens fullscreen there. **F11** toggles fullscreen.

Press **Tab** or use the two icons at the top right to switch between **Audio chains** and **Playlist**. Playlist opens the Compose screen. The backing and four mic rows stay on the left in both views.

Use the two icons beside search to switch libraries. Your search carries over and matches only the song title in the **Song** or **Source** column. Each library remembers its own selection.

- The record icon opens **Originals**. Select a recording to read its timed lyrics and instrumental passages in the middle. The number beside its title opens every arrangement that uses it, including as a chant. Different recordings with the same title and artist retain their own lyrics and timing.
- The stacked tracks icon opens **Arrangements**. Select a result to read the saved `.oke` text. The preview marks reconstructed text for older Song Builder scores. Opening one plays its saved score.

One click previews silently. Double-click a row or press **Enter** to play it in the editor on the right. Opening an original puts a single reference such as `A leads SweetDreams.full` in the editor. Original recordings stay read-only. To build a new arrangement, drag a row or preview heading into the editor. Drag a lyric line for a quoted source reference, or a block of arrangement text for its instructions.

Edit on the right. Pause and press **Play** to hear your changes. **New** starts a fresh document. **Save** (Ctrl+S) writes a named arrangement to the `pieces` directory beside the desk session. **Save As** (Ctrl+Shift+S) creates a separate copy. Save edits you want to keep before opening another performance. Chant choices stay within one arrangement.

The desk also reads saved Song Builder arrangements at `KARAOKE_SONG_BUILDER_DB`, defaulting to `$KARAOKE_DATA/private/song-builder/versions.sqlite3`. Each take recalls its backing, mic parts, MIDI and audience lyrics together. The desk checks for newly completed recordings every 15 seconds and reads the archived stems in place. The full MIDI score is available as soon as the recording appears. Reopen the song to use **Instruments from backing** when separate transcription finds pitched notes.

Use the microphone-and-play icon beside mute and solo on a mic row to switch that mic between live input and its test vocal. Use **All mics → Test vocals** to switch the group. All mics also holds master mute, the output ceiling, the shared compressor and the current performance knobs. **MIDI Map** learns hardware keys, CC and pitch bend. Global mappings and mic levels stay with the desk when the song changes.

**Timed test vocals.** For an English song with a vocal guide and timed words, run `scripts/fit-test-vocals "/path/to/song"` for the lead. Run it again with `--part red` or another part name from `parts/parts.json` for each additional mic. The offline voice reads each line in context and holds vowels for the written durations. Give separately timed syllables their own cues. Use repeated `--pronounce "LY=lee"` options for unusual spellings and `--voice /path/to/voice.bin` to choose a Kokoro speaker.

Open a fresh desk session and select **Test vocals**. A take is shared by arrangements with the same guide and cues. The desk keeps the recording for normal playback and falls back to it if the words or timing change. To undo a take, run the same command with `--remove`. To audition the original takes together, launch the desk with `KARAOKE_TEST_VOCALS=original`.

To set up rendering, install the desk runtime, espeak-ng and the system Python packages for NumPy, SciPy, pip and ONNX Runtime. Run `scripts/install-connected-speech` once. This prepares the offline model to render the whole line with the desired timing. You can raise or lower the speaker’s register before tuning with `--register 1.2` or `--register 0.9`. The original word-by-word method remains available with `--stretch` and on machines with only the basic speech model. Playback needs only the rendered WAV.

The timing and playback tests run in `mise run test-song-builder-desk`. The scheduled and manually dispatched `mise run test-desk` task prepares the full model and tests a line with three separate attacks, a rest and a long hold.

**SoulX singing auditions.** Set up the timed speech voice first. `scripts/install-soulx` installs the optional singing renderer in the private data directory. The Framework uses its existing Python 3.12 PyTorch and torchaudio installation in `private/voice-transform/gpu`. For another installation, set `KARAOKE_TORCH_PYTHON` to that interpreter. Setup also needs system pip, curl, git and about 5 GB of free space. The installer checks the official checkpoint before loading it. Inference runs locally and takes the GPU lock for one phrase at a time. Use `--device cpu` for CPU rendering.

To audition a passage, choose an English part with a MIDI file and a timed speech take. Give the reference and audition intervals in milliseconds from the start of the recording. For example, the Red mic of Long Drive uses the following command with `song` set to its four-singer folder.

```sh
scripts/sing-test-vocals "$song" --part red --reference 54600..59080 --span 64140..75130 \
  --phones 'reeeeee-=R-IY1' --phones 'ly=L-IY0'
KARAOKE_TEST_VOCALS=soulx scripts/karaoke-playground-4
```

Choose **Test vocals** in the fresh desk. The selected phrase replaces the speech in an alternate take, leaving the rest of the song and the default take alone. Use **Force MIDI** to hear the sung input through the scored effect. Restart without the environment setting to hear just the speech version. The same setting works with `scripts/bounce-oke`. A part without a sung take uses its normal test vocal.

The dry voice follows the written pitch with the longest overlap per cue. The effect still receives the entire chord. Adjust unusual English syllables with `--phones WORD=ARPABET` using hyphens between sounds. Omit `--span` to process the whole part. Use `--output FILE.wav` to keep a separate dry mic on the recording clock with silence outside the excerpt. Each invocation builds from the timed speech reference. Re-render after changing a score. A reference, score, pronunciation or inference setting change invalidates the affected phrase cache.

PR checks run the timing, chord and playback tests in `mise run test-song-builder-desk`. The scheduled and manually dispatched installed-library job runs `mise run test-soulx` on the Framework. It provisions both models, renders a short CPU exercise, checks replay and retains the log on failure.

Each voice goes through its gate, voice effect, compressor and limiter, followed by delay, reverb and its fader. Each mic has an **Auto level** switch (`A` under its fader, MIDI IDs `mic.1.auto_level` through `mic.4.auto_level`) that starts on and is remembered per mic. While **Auto level** and **Comp** are on and the mic has words to sing, the desk adjusts that mic’s gain in real time as people switch mics or change their singing stance—handling much quieter singers, louder handoffs and lean-in/lean-back changes within a second or two of singing. It holds still between lines so rests and others in the speakers never turn a mic up, and a mic turns up only for a voice that stands out from the room and the backing, so an unused mic stays put. At any time, words or not, it turns down a mic that is far too loud, and one that squeals. A squeal is one pitch held exactly, or a second of perfectly even sound between lines. The desk turns that mic down for up to a third of a second and listens: a squeal dies, and the mic then stays 3 dB under that level, coming up again by 3 dB a minute. A person carries on, and the gain goes straight back. Turning **A** off on a mic holds that mic at its calibrated default level (`gain_db` in `mic-defaults.json`) without moving automatically. The compressor then evens out single words and adds a fixed **Makeup**. **Auto level** in the Comp device shows how far each singer is being turned. The desk remembers each mic’s level and switch state for next time, and no song or `.oke` file can change them. Test vocals skip auto-leveling, because they already arrive at target level.

Each fader’s track is also that mic’s level meter. It shows the input peak from −60 to 0 dBFS, before the fader and effects, and holds the last peak for about a second. Set the interface gain so singing fills more than half the track: yellow starts at −9 dBFS and red at −3 dBFS.

The mics connect when the desk opens and stay silent until a song is playing. The square under each fader mutes that mic: lit is on, empty is muted. A muted mic’s level turns grey, and its character voice keeps running so it returns at once. The desk remembers mutes. MIDI control IDs are `mic.1.mute` through `mic.4.mute`.

Each mic has **Gate** and **Limiter** beside **Delay**. Both work independently of **Comp**, start off, and switch off on double-click. They save per mic.

- **Gate** silences the live input before voice effects between phrases. It belongs to the mic and the room, so songs never move or remember it. A song that writes a `gate` gets a second one, which hears the singer after **Auto level**. Start at −48 dB and raise the threshold until the room goes quiet. Lower it if soft words disappear. The raw meter still shows room sound. The gate opens over 5 ms, holds for 250 ms and fades over 60 ms. It cannot separate background noise from singing while open. Test vocals and prerecorded samples bypass the input gate.
- **Limiter** caps the voice before its delay, reverb and fader, so the fader changes only the volume. Try −12 dB. Lower the ceiling for stronger limiting. The master limiter still protects the combined output. The **Master** fader beside Backing sets how loud the room is, before that limiter. See [AUDIO-SETUP.md](AUDIO-SETUP.md) for the wiring and every level.

The four mic faders use `mic.1.volume` through `mic.4.volume` (0–200%, unity at 100%). Linked backing controls use `mic.backing.reverb` and `mic.backing.compressor.{threshold,ratio,attack,release,makeup,room_floor}`. A linked dial reads **Mixed** when its mics differ. The existing `mic.all.compressor.*` controls in **Desk settings → All mics** apply to all four mics.

The desk CI runs the Compose and audio chain tests in `mise run test-source-desk` and the editor playback tests in `mise run test-song-builder-desk`. For a focused run with GTK 3, Xvfb, xdotool and the Linux desk build dependencies, use `mise run test-desk-chains`. Run `mise run test-desk-playlist` for GTK gestures and native output on synthetic recordings. `mise run test-installed-playlist` exercises the same desk and its separate audience window on the installed library. The provisioned Song Builder library test saves a version in the browser with a desk already open, plays its mic parts and measures the rendered output.

The **record button**, the circle at the top right, saves what the room sings. It is red while on and starts off each time the desk opens. While it is red, every play is a take of its own. A take ends when the song stops, ends or jumps to another place, and a loop keeps going in one take. Pressing the button mid-song starts a take there, or ends one. Takes go to `Takes/<song — arrangement>/<date and time>/` in the karaoke library, as 24-bit 48 kHz WAV files that all start on the same sample:

- `Red.wav`, `Gold.wav`, `Green.wav` and `Blue.wav` hold each mic as it arrives, before the gate and every effect. A mic that heard nothing has no file.
- `Mix.wav` is what the room heard.
- `take.json` has the song, tempo, voices, loudest level on each mic and where in the song the take starts.

A take under one second is dropped as a slip. An hour with all four mics uses about 3 GB. If the disk fills up, the button turns itself off and says why. The MIDI control ID is `desk.record`. Takes are recordings, so no backup includes them.

To **record a song in layers**, use the round **arm** button under each mic’s fader. Arm every mic that is singing, press the record button, play and sing. All the armed mics record together, each into its own file. To add a part later, turn those arms off, arm another mic and do it again. Say Red sang first: Red’s recording now plays while Gold records, through Red’s own effects, fader and mute, as if Red were still singing. Carry on until every part is there, then turn the last arm off and play to hear all of them. `Mix.wav` of the last pass already has the whole song.

- While any mic is armed, only armed mics are recorded, and the other live mics are silent so they don’t pick up the singer. Each arm button stays on until you press it again, so turn it off if that singer is done. Arming or releasing a mic mid-song starts another take, and whoever was already singing loses nothing.
- The **play** button beside it is green while a mic plays its recording. Click it for the live mic. A desk opens with every mic live and keeps the recordings, so one click brings each back.
- **Every play to pause is a recording of its own**, stored whole. No recording covers, changes or deletes another.
- A mic plays its newest recording, along with any it made elsewhere in the song, such as the verse before a pause. An older recording of the same passage stops playing and stays stored.
- Right-click or hold either button for the list of everything that mic has recorded in this song. The lit ones play. Click one to play it or leave it out.
- Recordings hold the raw mic, so a new voice, effect or tempo applies to them too. They belong to the song and arrangement by name.

`parts.json` beside the takes lists the takes each mic plays back, oldest first. In `take.json`, `armed` names the armed mics, `continues` names the take it carries straight on from and `path` gives the frame, beat and tempo wherever the song looped or changed speed. The MIDI control IDs are `mic.N.arm` and `mic.N.recording`.

Each session writes `~/.local/state/karaoke-playground-four/sessions/session-*.jsonl`, and the newest 40 are kept. A line a minute records dropouts, callback timing, mic peaks and machine load. Song, tempo, voice, mute and device changes are logged as they happen. A `problem` line covers audio dropouts, late character voices, clipping mics, a lost audio server and missing real-time priority, with the song, position, settings and load at that moment. A `busiest` line then names the programs using the most CPU. `desk too slow` means the desk’s own work overran its callback. `audio held up` means the audio thread was kept waiting. A large `memory_pages_scanned` beside it points to the kernel freeing or compacting memory, which can stall even real-time audio. Nothing in the log is audio, and it stays on this computer.

**Backing DJ** shapes the recorded backing, drums and MIDI accompaniment during playback. Turn **Filter** left for low-pass, right for high-pass, or double-click to return to open. **Low**, **Mid** and **High** each range from Kill through 0 dB to +6 dB. Each dial ramps over 25 ms. Live singers, vocal effects and the rehearsal guide have their own signal path. For hardware mapping, the GTK control IDs are `dj.filter` (−100…100) and `dj.eq.low`, `dj.eq.mid`, `dj.eq.high` (0…200, unity at 100).

Each mic has one voice selection. **Vocoder Clear** plays the assigned notes and rests on the desk’s own synthesizer.
Live mics stay silent while playback is stopped and follow the song clock when you press **Play**. For **Sweet Dreams**, the carrier follows the right-hand synth arpeggio from the recording’s MIDI, including the instrumental breaks.
**Homer Simpson** and the other characters apply character conversion. **Technologic Vanilla**
applies its pitch shift. **Vocoder Hold** sustains the carrier until the next note or chord.
**Chord Tune (Chorale VST3)** uses the free Linux x86-64 Chorale 1.2.0 plug-in to sing up to four simultaneous notes from the score. The desk sends MIDI notes, sets the plug-in fully wet and uses its 2,048-sample Studio mode (about 43 ms at 48 kHz) for low voices. Version 1.2.0 tracks low sung notes that dropped out in 1.3.0. The launcher requests 256 frames (5.3 ms) per audio callback to accommodate four harmonized mics at once. Set `KARAOKE_PERIOD` to override the request. **Harmony…** sets the level, register and stereo width. Install the bundle on an existing desk with `scripts/install-chorale-vst3` and reopen the desk. [Chorale release](https://github.com/rithulkamesh/chorale/releases/tag/v1.2.0)

All four mics start in **Autotune** with **Harmony** on. Each mic’s box has both and a retune time. **Retune** ranges from 0 to 400 ms. At 40 ms the pitch correction travels halfway to its target in 40 ms. This falls in Antares’ 30–50 ms range for natural correction. At 0 ms it snaps as soon as the engine has a pitch estimate. The controls have stable MIDI mapping IDs including `mic.1.vocal_mode` and `mic.1.retune_ms`. [Antares retune guidance](https://help.antarestech.com/hc/en-us/articles/42858099043092-AutoTune-Best-Practices)

Song Builder’s **Lead vocal** selector saves a default with each version. The desk applies it to each lead mic in the saved arrangement. Two singers can both use Autoharmony and change their modes independently. Leads singing together share the chart. A singer with separate lyrics uses their own chart when available. To double the primary singer on a spare mic in a saved arrangement, choose **Autotune** on that mic and press **Harmony**. With **Harmony** off it corrects the lead alone. **Dry** bypasses both automatic effects. **Autoharmony** is the default for new and older versions. Desk changes take effect live, and reopening a version recalls its saved choice.

Press **Harmony** in either singer’s **Autotune** box. Its knobs set that singer’s backing level and stereo position. **Harmony** goes from mute to +12 dB relative to the original backing level. **Pan** moves the harmony left or right. **Spread** adds short, fixed stereo delays to spread the backing around the lead. A mono output retains the direct harmony. For a more audible pop backing, try **+3 dB**, **Center**, and **80% width**. The desk initially uses **0 dB**, **Center**, and **0% width**, and remembers the controls per mic. MIDI targets are `mic.N.harmony_level_db`, `mic.N.harmony_pan`, and `mic.N.harmony_width` (N is 1–4).

**Autoharmony** tunes the lead and adds up to four voices using the selected tuning engine where the recording has backing singers doubling the lead’s words. Add Song compares timed lyrics on the lead and backing stems and saves the intervals between their pitches on each cut’s clock. The live voices enter at their written interval and use the mic’s **Retune** time to settle onto the in-key pitch. At the 40 ms default they retain some of the singer’s vibrato. Written interval changes and rests follow the recording clock. The effective key follows the cut through repeats and key changes, with an operator-provided key taking precedence. Responses and independently sung lyrics have their own extraction roles. Older songs need a backing-harmony chart before this switch adds voices.

Run `mise run test-source-desk` for the native mic, toggle, note gates and retune measurements. On a provisioned desk, `mise run test-recorded-harmonies` checks an actual soloist against the independently annotated alto in the Choral Singing Dataset. It also checks the octave leap and descending harmony in Night Panther’s “Fire” against the separate studio vocal from MedleyVox. The pop regression also measures near-silent 10 ms frames, level-envelope error and isolated impulses while both recorded singers are audible. Short consonants retain their note while the stem has energy. Reprocessing a song updates its extracted note chart. The test downloads six checksummed reference files and leaves listening renders and measured pitches under `build/evidence/live-harmonies/`.

To review an isolated render, run `python3 tests/harmony_matching.py lead.wav studio-backing.wav generated-backing.wav --delay-ms 35`. Supply the measured processing delay for that engine. Add `--words words.json` for word-ending losses, with rows such as `[["players",572,1172]]` timed in milliseconds on the lead file. Add `--mono-backing` when each backing recording contains a single voice. The report prints timestamps for missing consonant energy, pitch offset and excess pitch swing, and exits nonzero for listening findings. The recorded test writes `pop-articulation-pitch.json`, lists the remaining local pitch errors and checks for new regressions.

**Chord Tune (Tunelet)** keeps the original harmony engine, including its glide control. Previous Chord Tune selections reopen on Tunelet. All three engines follow the live mic, **Hear**, and **Test vocal**. Rubber Band can mix in the unshifted lead. **Harmony… → Vocal MIDI** defaults to **Score harmony**. It places the written parts in a fixed vocal register for the arrangement, retaining up to four voices as the singer changes pitch. On irregular syllables or large downward shifts, Chorale analyzes short aligned cycles of the mic waveform. Clear vowels within its comfortable shift range reach the plug-in directly. The desk smooths each returned harmony voice over successive periods of its MIDI pitch, letting new note attacks and the original unvoiced consonants through. **Near singer** selects the nearest scored pitch class to the sung note and can add a quieter second voice. **Speech range** moves instrumental notes by octaves into C3–B4 and merges duplicates. **Score pitch** sings in the written octaves. TAL has its own vocoder entry.

**Vocoder volume** follows the mic fader, including mute. The built-in vocoder, Vocoder Hold, Song Builder and TAL automatically compress each singer’s input at 20:1 toward −23 dBFS RMS (−24 dBFS for TAL). The input compressor respects **Room floor** and stays active when **Compress all mics** is off. The meter and dry vocal keep their original levels.

**Force MIDI**, the microphone-and-padlock button in the top bar, sits beside the two-people button. Turn it on to sing Classic Vocoder, Vocoder Hold, TAL and Talk Box parts through Antares AutoTune. It follows the selected score on ordinary playlist tracks and reloads saved arrangements at the current position. The switch stays on for this session until you turn it off. Saved sounds and arrangements stay intact. For an offline mix use `scripts/bounce-oke FILE.oke OUT_DIR --force-midi`.

Each distinct simultaneous pitch gets its own tuned copy of the mic. Unisons share a copy. A score with wide chords can take several seconds to load and needs more CPU during play. Each mic has one plug-in slot. A part using a different plug-in on the same mic needs its own lane. The desk reports missing controls or startup errors.

The Windows bridge needs an activated AutoTune Advanced VST3 in its Wine prefix. Verified with Advanced 1.0.0.725, Wine 11 and yabridge 5.1.1. The host enables MIDI Perform, disables Octave Sync and sets Retune Speed to 0 ms. A Pro VST3 with Target Notes and Retune Speed is also detected but untested. Keep an X11 display available for Advanced. The desktop supplies one and `scripts/bounce-oke` uses Xvfb. With a 256-frame callback at 48 kHz, a voice tuned by AutoTune Advanced comes about 10 ms after an untuned mic (Rubber Band 12 ms, Tunelet 36 ms), measured on January 1, 2027 by giving `scripts/bounce-oke --live` the same dry voice for each. A Force MIDI chord was noted at about 63 ms when it was added, or 74 ms for a mic with more than four simultaneous pitches.

While the desk is open it holds `private/gpu-turn/desk.lock`, and song imports wait for it. Each session's log in `~/.local/state/karaoke-playground-four/sessions` records sound dropouts as they happen, and once a minute the screen's average and lowest frame rate.

Run `mise run test-song-builder-desk` to check both control layouts with the test effect. On a Linux runner provisioned with `scripts/install-plugin-bridge FOLDER` and an activated Windows AutoTune Advanced installation, `mise run test-plugin-bridge` also checks the actual pitches of a chord and a single note through the desk.

**TAL Vocoder** runs the live mic, **Hear** sample or **Test vocal** through TAL‑Vocoder‑2 3.0.4 VST3. The selected MIDI arrangement plays TAL’s own synth. The singer shapes its sound. The backing recording stays on the backing channel. On each TAL pane, **Source vocal** adds the selected vocal directly to the mix. Set it to 0% for the vocoded sound alone. **Wet level** sets the level of the vocoded voice and scored bass together. The source stays audible at its chosen level during score gaps and when the plug-in is unavailable. Building the Linux desk requires rustc and patch for the pinned Tunelet v0.2.0 source. The Linux installer provisions the vendor’s x64 plug-in. Existing installations can run `scripts/install-tal-vst3` and reopen the desk. [TAL‑Vocoder‑2](https://tal-software.com/products/tal-vocoder)

On ordinary songs with a playable MIDI score, Red, Blue and Green start in **TAL Vocoder** with the [same levels as the arp arrangements](PERFORMANCE-LANGUAGE.md#adjust-the-default-robot-sound). Gold keeps its own voice. An empty MIDI arrangement or missing plug-in leaves the room voice in place. When you change the voice, TAL controls or mix on a scored playlist song, the desk remembers them for that score and mic. Following another mic borrows its notes while keeping your own sound. Outside the playlist an explicit voice selection stays with the mic.

**Talk Box** is a second robot, after the one that opens “Stronger”. It holds one even level while somebody sings and drops for a moment before each word that starts with a consonant. Pick it from the voice menu in **Audio chains**, or [write it in the file](PERFORMANCE-LANGUAGE.md#sing-through-the-talk-box). `mise run test-talk-box` measures it, and checks that it never uses sound that hasn't come in yet.

Select **TAL Vocoder** on a mic to see its rotary controls directly on the pane. Use the **Vocoder**, **Oscillators**, **EQ** and **MIDI** tabs. Start in **Oscillators** with Saw level at 90%, Pulse, Sub and Noise at zero, and Transpose at Score. Select **Voices → Mono** for smooth **Portamento** on a single melody. **Poly** plays chords and follows the desk’s **Glide** in semitone steps. In TAL, any positive **Lead** setting includes the extra melody at normal note strength. Set it to zero to remove the line. The **MIDI carrier** monitor previews the notes with the desk synth. Listen to the wet return to hear TAL edits. Bypass mutes the wet return. **Reset** restores this pane’s starting patch. Older presets keep their editable settings and ignore obsolete input routing.

The **XY pad** appears at the top of the mic window when you select TAL Vocoder. Drag right to add Pulse, Noise and Harmonics. Drag up to bring Source vocal forward and lower Wet level. Release to hold the blend. Arrow keys move one axis at a time, with Shift for small steps. A hollow dot marks a custom blend made with the individual dials. For a recorded singer, choose **Extracted** beside **Test vocal** under the pad and switch on **Test vocal**. The pad only changes the current settings.

To play several controls with one pedal, press **Ctrl+M**. Select **Pulse level**, move the pedal, and set **Min %** and **Max %** to 0 and 60. Repeat on the same pedal for **Noise level** (0 to 38) and **Vocoder → Harmonics** (0 to 35). Leave Map Mode. Try pressing into a sustained vowel and lifting before the next word. Keep some peak headroom.

Each pane starts on **MIDI → All parts**. The selector lists the focused score, additional instruments, original score and earlier extraction when the recording has them. Switch during playback to hear the new arrangement on the same beat. The MIDI monitor, harmony and vocoder follow that pane’s choice through tempo changes and practice cuts.

Reviewed multitrack imports also offer **Lead melody**, **Accompaniment**, and **Previous all parts** when those scores are available. **All parts** includes the isolated singer’s transcribed notes. Its Glide dial follows that singer through the chords. Drag **Glide** down to **0 ms** on the mic pane to play each pitch as scored. With the dials folded away, open **Vocoder…** on that pane.

For imports with a scored backing vocal, **All parts** includes the chant or harmony. Select **Backing vocals** to hear that line on its own, or **Instruments** for the accompaniment. Add Song accepts `backingVocalNotesMs` in the recording analysis and fits those notes to each practice cut and repeat.

For duets and call-and-response songs, select a lyric colour on each mic to sing its words and MIDI. **Split lyrics** switches between combined lines and two areas in the same singer pane. The desk saves the view per song. [Independent vocal parts](linux-four/distinct-vocals.md)

Use **Presets… → Whole pane** to name and recall a sound on any mic. For a local preset, choose an effect or individual control in the same menu, or right-click its dial. **Save preset** creates a name and **Update preset** replaces that name for the selected controls. Recalling a preset preserves song assignments, mic routing and the transport. Pulse, Delay and Comp retain their settings while bypassed.

**Glide** connects the moving riff, and **Lead** blends in a separately scored vocal melody. The desk matches prepared recordings and practice cuts to their instrumental parts by PCM landmarks. The ATC carrier plays its written arrangement. “A Real Hero” and Ann Lee’s “2 Times” follow the isolated bass. Prepared parts also cover the Joyce Manor guitars, Semisonic chord changes, La Prohibida keyboards, Owl City arpeggio, Eiffel 65 riff, Daft Punk scores and the DJ Quicksilver Radio Mix.

For a backing without a score, the desk subtracts the drum stem, checks pitch and onset estimates against sustained spectral peaks, and rejects moving sweeps and overtones that track a lower note. It caches the result beside the backing. **Stereo width** in the vocoder settings scales each key’s measured left/right placement in the MIDI monitor and the sung effect. When monitoring MIDI on a pane, its **Glide** dial appears inline. Set it to 0 ms on the pane whose ♫ button is active to hear discrete attacks. Each pane saves its own value. Zero stereo width centers the carrier. **Carrier harmonics** controls brightness in Clear and Hold. [Spotify Basic Pitch](https://github.com/spotify/basic-pitch)

Run `karaoke-playground-4 --prepare-carriers` to prepare an installation ahead of a session. The scheduled **Installed song carriers** workflow and `mise run audit-carriers` use the provisioned Framework desk, its runtime configuration and private playback WAVs. The audit checks inferred notes for stable pitch evidence, measures coverage of sustained chord tones on another time grid, and compares prepared arrangements against their recording-specific scores. Spliced excerpts with a mapped original recording also use the source passage before tempo adjustment. Per-backing measurements go to `build/evidence/carriers.json`.

### Checking the gaps between notes

For an edition with a rebuilt backing score, select **Instruments from backing** in the desktop MIDI arrangement menu. The desk reads the matching backing-only.mid on the recording clock, including when you start at a section. Existing arrangements keep their saved selections.

For a short, separated sound, choose **Vocoder Clear**, turn off **Hold notes** and set **Glide** and **Release** to 0 ms. On TAL, turn off **Hold notes**, set **Glide** to 0 ms and lower **Envelope release** in the Vocoder tab. Listen to **MIDI carrier** first. If the gap is already filled there, check the score, the extra Lead line, and the controls that join notes.

| What you hear | Where to check |
| --- | --- |
| A chord carries through the rest | **Hold notes** holds the chord until the next attack. TAL now follows this switch. **Vocoder Hold** and Chord Tune deliberately sustain chords. |
| Short gaps disappear or pitches slide | Positive **Glide** can connect repeated notes and slide the upper melody across gaps up to 160 ms. The score can also contain overlapping notes, loop ties, or a repeating break fill. |
| The vowel lingers over a sounding chord | On each mic, **Release** sets the built-in vocal envelope time constant from 0 to 300 ms. Balanced uses 40 ms. Zero removes falling-envelope smoothing. The analysis filters still ring briefly, and very short settings can reduce vocal level. This dial also controls the built-in scored bass and Song Builder vocal envelope. |
| A saved arrangement fills a gap | Song Builder **Hold** can stretch notes through rests. **Sustain** extends vocal gates. Automatic matches can select Hold, 110 ms of sustain, or echo. These are separate from the per-mic release. |
| A second sound continues | Check **Lead**, **Source vocal**, dry/wet mix, TAL chorus and portamento, delay feedback, Pulse phrase echo, and room reverb. TAL has its own envelope and the desk allows a 12 ms quiet interval before fading the TAL return over 2 ms. |
| A pitch or level changes slowly | Retune time, pitch tracking, harmony processing and compressor recovery can smooth transitions. The vocoder input compressor has a 150 ms gain recovery. These controls do not extend MIDI notes. |

Song Builder’s web **MIDI release** controls the written SoundFont previews. The desktop synthesizer has its own signal path.

Selecting **Vocoder Clear** or **Vocoder Hold** opens the preset, synth register, stereo width and sound-shaping dials directly on that mic’s pane. **Glide** defaults to 100 ms. The upper MIDI line slides into the next pitch across short gaps while held chord tones ring. Set it to 0 ms for the score’s original articulation. The **Lead** dial on the mic sets the level of a separately scored vocal melody when available.
Choose **Tight speech** for rap, **Smooth vowels** for longer notes or **Vowel stack** for a brighter carrier.
At **100% Dry / Wet**, the singer’s changing vowel shape controls the sound of the carrier. **Consonants**
adds speech-shaped high-frequency noise, **Formant shift** moves the vowel resonances, and
**Carrier harmonics** blends a rounded sawtooth for sustained vowels with a brighter sawtooth and pulse for speech. **Synth register** can lower an entire chord into a speech-friendly range. **Vocal attack** and **Release** set how quickly
the sound opens and closes around each syllable. The desk saves these settings per mic.
**Dry** passes the voice through. Assigning songs and following
another mic preserve each mic’s voice selection. The same choices apply to **Test vocal**
and the live mic. Pulse, delay, compression, and reverb are independent controls.

Each singer sees up to four closely spaced lines. During playback, the countdown
and word highlighting lead the music by 300 ms at any room tempo. Change
`LYRIC_ADVANCE_MS` in `linux-four/audience.py` to adjust this lead or set it to
zero. Paused previews, recorded vocals, MIDI and saved word times stay on the
recording clock. Read down the four lines, then return to the top. New lyrics replace
finished phrases in place, so a line stays where you first saw it. During an
intro or instrumental break, a countdown at the top shows the time to that
singer’s next entrance. It clears on the pickup.

Choose **Alternate bars** on the mic that should sing first, then select its partner.
Both audience panes use the first mic’s lyric selection, falling back to its partner’s
selection or the backing. Playing a playlist row updates the shared song.
**Sing** marks the current singer. **Next bar** cues the partner. The microphones stay
live with separate inputs, voice effects and levels. Choose **Unbind panes** from either
strip to return to individual lyric selections.

The first assigned song becomes the audio source. Press the **♫** button at the upper right of a slot’s controls to select its
backing loop. The selected note stays pressed. Each mic plays its vocal anchor song when assigned and otherwise
uses its lyric song. **Follow Red** borrows Red’s vocal score and keeps the selected pane’s own backing. A following pane with no song supplies silent backing. **Space** toggles playback on the desk or audience display.
The gray fader just left of the red mic adjusts the instrumental from 0 to 200%. Start at 100% for the original level. Click the square below it to mute the instrumental while the song clock, live mics, guide and test vocals continue. The square goes dark when muted. Click it again to return to the displayed level. The meter shows the signal before the fader and turns gray while muted. The desk remembers the level and mute across songs and restarts. MIDI targets are `backing.volume` and `backing.mute`.

Each pane has its own backing setting. **Full** plays the complete vocal-removed backing when its note is selected. **Stripped** plays percussion only. **Stripped + MIDI** plays that same stereo drum stem alongside the selected MIDI arrangement on the same transport. **MIDI carrier** plays the pane’s vocoder synth directly. Select the pane’s ♫ button and press **Play** to hear the notes with the microphone off. The status line names the score, including a score borrowed with **Follow**. You can switch back to **Full** at the same position for comparison. **Mute backing** silences the accompaniment. The transport keeps running, and live or test vocals continue through that mic’s effects. **Mute all** silences the room output.
Enable **Hold notes** beside the MIDI arrangement to sustain the pane’s carrier across rests until the next note or chord. You can toggle it during playback, and pane presets remember it.
Across all songs, whoever sings or raps stands 6 dB further in front of the music than the song has them. It is easier to sing to and lets the room hear the person. Most of it comes from turning the music down 4 dB, so a loud song isn't squashed at the output; the voices go up 2 dB. Robots, chord voices and plug-in voices, which play a song's notes, stay with the music. A mic that changes voice mid-song changes with it. The gold record at the top right, **Emulate studio mics**, plays each song's own balance instead. On most of the pop records we measured, the voice is 3 to 4 dB quieter than the music. It starts switched off, the desk remembers the choice, and no song can change it. MIDI target: `desk.studio_mics`. `scripts/bounce-oke` renders the same way, and `--studio-mics` switches it on there.

The **BPM** box beside the playback scrubber sets the tempo for the whole room. Drag it up or down, use its arrows, or click it and type a number, then press Enter. Hold Shift for 0.1 BPM steps. It starts at 126 and remembers your setting. Backings and rehearsal vocals stretch to that tempo while keeping their pitch. All four panes share the same bar clock. Arrow taps move one bar inside that pane’s loop on the selected launch interval. Changing tempo keeps queued switches on their musical boundary.

Each imported cut carries `backing.wav`, `drums.wav`, and its separate `guide.wav`
in the cut’s audio directory. Legacy catalog mixes live under
`$KARAOKE_DATA/private/linux-four/playback/<song>/`.

Toggle **Test vocal** on an assigned mic to hear its vocal through that strip. The menu beside the button selects the source. **Extracted** plays the recorded vocal. **Computer** sings the timed lyrics even when a recording exists. **Auto** prefers the recording and falls back to the computer voice. You can switch during playback, and each mic remembers its own choice.

Use **Test level** next to the source menu to match the test singer to the live mic. The desk remembers a separate value for each mic across songs and restarts. The dial reduces the test vocal after the effects and mic limiter. It leaves the live mic, **Hear** sample and backing at their usual levels. Double-click to restore 100%.

Test uses the lyric edition on that singer’s screen, or the mic’s Hear song when only Hear is assigned. The optional English Kokoro voice speaks each line in context and fits its words to the song’s cues and score. Synthesis runs on the CPU, leaving the GPU available for character effects. Each strip applies its own pitch, voice, pulse, delay, compression and reverb settings. Toggle **Test vocal** off to restore that pane’s physical input.

The character voices share the graphics card with the local AI that sorts e-mail (`llm-triage`). While that is off or idle, they can sing. While it works, they can't. If Homer can't sing when the desk opens, a dialog says why. A computer without the voices never shows it.

Homer converts the physical microphone, extracted guides and computer-sung test lyrics through the same live worker. The Framework GPU runs one character strip at a time. A second character strip passes its direct vocal, shows that the GPU is in use and takes over when the first strip releases it.

While the GPU warms up, the mic window says **Warming GPU · direct vocal**. Wait for **GPU live** and a rising converted count before trying the voice. Homer counts model packets and filtered mic packets separately for each selection. **GPU behind** shows the percentage of filtered mic packets in the last second. Five or more filtered packets in that window trigger the warning. The session log records the warning and recovery. **Late** counts packets the mixer missed entirely.

On the Framework, live character conversion shares power with the CPU. While a character is active, the desk limits its background `karaoke-backing-midi.service` to one CPU’s worth of time. This uses the current user’s writable cgroup v2 `cpu.max` and leaves preconfigured quotas alone. The service keeps transcribing and regains its previous budget when the worker stops.

Homer plays the character model’s waveform. The stable mic setting uses the previous 400 ms of the singer’s voice and 10 ms of actual right context to guide each conversion and reduces random changes between short windows. If the GPU misses a packet, the desk briefly filters the current mic with the last measured tone. Homer’s software monitor delay is 45 ms fast and 90 ms stable. **Hear** plays an example captured through the stable live setting.

Every character voice closes between phrases, so the model has no chance to mumble over room noise. It opens when the mic rises above that mic’s **Room floor** (−48 dB by default), and its playout delay lets it open before the first consonant. Only audio above Room floor extends the 250 ms hold. Raise Room floor if the character talks while nobody is singing. Lower it, or turn up the interface gain, if quiet words go missing.

### Install the neural test voice

Install the CPU runtime and fetch the pinned model and US English Echo voice once (326 MB). For an extracted release, use the default below. For a checkout runtime, set `KARAOKE_DATA` to its media directory. On the Framework this is `/mnt/storage/holmes-karaoke`.

```sh
sudo apt install python3-onnxruntime espeak-ng
scripts/install-speech-model "${KARAOKE_DATA:-${XDG_DATA_HOME:-$HOME/.local/share}/karaoke-playground-4}/private/linux-four/kokoro-v1"
```

Reopen the desk, choose **Computer** on a song with timed lyrics, and enable **Test vocal**. Playback works offline. For a custom model location, pass that directory to the installer and set `KARAOKE_TTS_MODEL_DIR` to the same directory when launching. Installations without the neural voice use the built-in Flite fallback.

### Map a hardware MIDI controller

Click **MIDI Map** or press **Ctrl+M**. Click a highlighted dial, fader, button or selector, then move the hardware control. The desk shows its device, channel and message on hover and in the mapping bar. The selector in the bar also reaches hidden or disabled controls. Leave Map Mode to play. Mappings are saved in the desk session and reconnect by JACK source port name. For an on-screen keyboard example, see the [MIDI key walkthrough](linux-four/midi-guide/README.md).

Knobs, faders and the mod wheel default to absolute CC. For an endless encoder choose its relative format (two’s complement, binary offset or sign/magnitude). Pitch bend uses the full 14-bit range. **Min %** and **Max %** set the endpoints within the desk control’s range. Swap them to reverse direction. Notes default to **Toggle**. Choose **Momentary** for a control that should return on key release. Action buttons such as “next bar” fire once per press. To replace a binding, select the control and move the new source. **Clear** removes just the selected binding.

MIDI uses the same JACK library as the audio engine, including ALSA controllers exposed by PipeWire’s MIDI bridge. The status shows the connected input count and the most recent time from the JACK MIDI callback to desk dispatch. Continuous controls ramp over 24 ms. The audio graph adds its own buffering.

New GTK ranges, buttons and selectors join the mapper through their stable dotted widget name, for example `fader.set_name("mic.1.volume")`. The mapper discovers named controls at startup and when panels appear. Hardware, mouse and presets all use the same widget setters.

Run `mise run test-desk-midi` with the Linux desk build prerequisites, PipeWire, Xvfb, xauth and xdotool. The task builds the transport, starts a private 48 kHz graph, drags the TAL pad over a recorded vocal, sends notes, CCs and pitch bend from virtual controllers, and captures a tone sweep and a recorded vocal at two MIDI levels from the desk return. Measurements, WAVs and the PipeWire log go in `build/evidence/midi-*`. The Linux desk PR workflow runs the same task.

## The singers' screen

The audience window is a game. The bottom row of the dock is its track: the music is on the **Backing** row, and the picture is on **Screen**. In **Audio chains** that row names the theme. Click the name to pick another. One theme covers the whole screen, for every mic. The spark at the top of the desk opens the same menu in both views. Beside the picture, **Next** shows the next theme in the menu and **Random** shows any other one, each once before one comes again. They map to MIDI as `stage.next` and `stage.random`:

| Theme | |
| --- | --- |
| **Classic karaoke** | Plain lines, a color wipe and a count-in. Nothing keeps score. The desk starts here. |
| **Arcade fighter** | A brawler per singer. Each word that lands is a punch. |
| **Casino night** | Words are tiles in a slot machine that spin into place, and lines pay out. |
| **Dance machine** | Arrows on the beat and a paper dancer. |
| **Kawaii game show** | A large puffy friend, flying snacks and stickers. |
| **Glider** | The words fly toward you over hills, a river and snow. Pitch steers a paper glider. |
| **Robots** | Helmeted house music robots with lamps behind black glass, in front of a Sierpinski pyramid that grows on every beat. A parody, not a copy of a real helmet. |
| **Feathers and scales** | A paper theatre of 1519, where the Triple Alliance answers the lizards who came by ship. |
| **The far side of the wall** | An old manor whose lamps count you in. Pigs and children race through the garden while enormous machines go by behind the wall. |
| **Every 76 Years** | One comet returns over the crowds of five ages, from wool to ink to light. Words topple a line of dominoes. |
| **Night garden** | A palace garden through an arch of star tiles. A great bird flies in when a singer is due, and every word that lands lights a tile. |
| **Boar and Tortoise** | A comic album from a Gaul that never was. Every word thumps a legionary, and a line sung well sends him over the horizon. |
| **Midwinter ride** | A midwinter night cut in wood. The chalk horse leaves its hill to gallop with your voice, and an old legend wakes for every mic. |
| **Ink and glass** | Robed figures from Harry Clarke's books of 1919 to 1923. Whoever sings lights the glass behind the ink. |
| **Strand race** | An old Irish handbill of a race on the beach. The better you sing, the more of it turns into wild thick paint. |
| **Golden robes** | Every window is a painting by Gustav Klimt. The faces keep still and the robes come to life. |
| **Always upstairs** | An endless fall through staircases that only go up. Hares turn into foxes, walls into floors, the world into a globe. |
| **Paper Dancers** | Vienna, 1912: four crayon figures, all elbows and long fingers, each with steps of their own. |
| **Ten Thousand Stones** | A Greek floor of little stones that will not lie still. They ripple on the beat, tumble into new pictures and open their mouths to sing. |
| **Rio at Dusk** | A helicopter circles the statue on Corcovado while the evening falls over Rio. The city lights up with every voice. |
| **The hungry maw** | A painted page of hell from about 1440. Each word that lands is a soul who dives into a great singing beast. |
| **Faces under the Ledge** | Stone and oak heads from the dark corners of an old church. They sleep until it is your turn, then shove at the wall, break out of it and sing. |
| **Four Cathedrals** | Reims, Wells, Amiens and Notre-Dame, built from their real measures. The rose windows of Amiens and Notre-Dame are the real glass. The end wall lights up as you count in, and whoever sings alone is in Reims. |
| **The endless floor** | One casino that never ends: slot aisles, an indoor canal, a card room, a fountain court and a pyramid. |
| **Hi-fi catalog** | Each mic is a full-page ad in its own color for a stereo that costs too much. Stripes count you in, needles follow your voice, and the model number goes up. |
| **Pocket computers** | Two big old computers dance on a polished floor, sing with their lids and turn somersaults for a good line. |
| **Wireframe** | A 1980 arcade cabinet that draws with light. Each mic drives a tank across a plain of glowing lines, and every word that lands is a hit. |
| **Ducks** | Hundreds of real-looking ducks on a road, a pond, a reed bed and a frozen lake. They hurry when somebody sings, a big one in each window sings along, and some fly over into the next window. |
| **Single toms** | A dating app for every mic. Twenty tomcats with the photos men post: the truck, the gold-plated rifle, the girlfriend with a blurred face, the yacht, the cockpit, the thumb over the lens. One in four holds a fish. Everybody is swiped right on the beat and gets a red NO, and a sung “no” swipes on its own word and throws him harder. Some hold on, some fall out of the photo. Idle mics look through one tom’s photos. |
| **Kitten chorus** | One screen, one candy floor and dozens of photo-real kittens. They drop in as the meows start, jump on every one, practise tai chi under northern lights, run in circles and at the drop leap off the screen and fall back in from the other side. Paws show the riff’s six hits. Standing stones, the black monolith from 2001 and a row of Easter Island kitties rise behind them, a rainbow road follows, and prismatic yellow diamonds arrive with the word. **Mochi kittens** is the same show with drawn ones. **Diamonds** adds a spray that follows the lead’s voice. |
| **Situation room** | A dark hall, a wall of maps and rows of very serious operators. Every word is a triangle on its way in, and every hit is a flower on the sea. |
| **Not Responding** | A PC of about 2001 for every mic: Winamp as it came, and Winamp in skins. If you do not sing for long, the desktop halts, and it is back before your turn. |
| **Four agents, for real** | Four coding agents in tmux, and a popup over each one where another agent sings your words: warbling, gleaming the cube, takin' 'em to church. |
| **Reblog** | A blog dashboard of about 2012. A singing cat, a marble bust and a whale play as GIFs, and every word that lands is another note. |
| **Tumblr, for real** | A slate blue dashboard of late 2013. The song comes as GIF sets of boots, denim and pugs in blankets, with a line of it on each. |
| **Open mic, slow modem** | A web page of 2003 in very large type on a very small screen. The song is the headline, and singing selects it. |
| **Slashdot, for real** | The same news page in a small old browser, as one saw it in 2003. |
| **Rate my mic** | A rating site from 2001. A microphone, a mirror ball and a fern pose behind the words, and somebody out there keeps clicking 10. |
| **Front page, live!** | Howl, a punk ghost, belts into a mic in the corner of every singer’s front page. The logo stays still as the votes roll in. |
| **Number One Post** | The plainest news page on the web. The title is the line you sing, and the votes never stop. |
| **kjslist** | Free classifieds for singers on a page of about 2007. Your line is the title of a posting, and its asking price goes up with every word you land. In a rest, somebody reads the other ads. |
| **Comment Section** | Each mic has a post of its own, and every line is a comment by its singer. In between, the others argue about it. |
| **How to Sing** | A plain old essay page with a column of purple buttons. The better you sing, the longer the essay gets. |
| **Notes on an Open Case** | Somebody with a pencil is sure that something is going on in this karaoke bar. Each window is a sheet of the case. |
| **Working Late, 1997** | Four office programs that never existed do karaoke on one old desktop: a letter, a painting, a ledger and a slide show. |
| **Wall of pins** | A 2012 pinboard of mason jars and cupcakes. The lines run straight through the photos, and each one lights up as the song passes. |
| **Redstone Wall** | One giant block building whose walls are lamps behind stained glass, with creepers, sheep and endermen in the yard. |
| **Hungry pages** | A picture book of painted tissue paper that gets eaten. Every word is a bite, the pages turn, and a caterpillar that has had enough comes back as a butterfly. |
| **Great room, going dark** | One tall house at bedtime with a great colored room for everybody. It gets darker as the song goes on, and nobody sleeps. |
| **Mammoth Works** | A press, a phonograph with stone records, the Bletchley Park codebreaker and a trebuchet, drawn in pen, each with a mammoth in the works. The trebuchet shoots its mammoth across all the windows and off the top of the screen, and it comes back by parachute, in anybody's window. |
| **Karaoke laserdisc** | Cherry blossoms from a real Japanese laserdisc. The words are the machine letters of the discs made in Asia: white with a hard black edge, and the mic's color wipes across them, so the yellow mic looks most like a disc. Your voice softens the light and shakes petals loose. The **Petals** button beside the theme's name turns those off. |
| **Mario Kart 64** | Four players race a different track for each song, and then Rainbow Road. |
| **GoldenEye slappers** | License to Kill, slappers only, four players. |
| **Rocket League** | Two against two and one very large ball. |
| **Goat Simulator** | Four goats, one town, no plan. |

**Plain lyrics** is the older 2×2 display, which needs no game engine. **Surprise us** picks a theme for each song, and none comes again before all have had a turn. A song keeps its theme while the desk is open. It can pick any theme but **Classic karaoke**, which has `"auto": false` in its `theme.json`. **Windows** shows one to four singers. On **Auto** a singer with a long rest gives the space to the others. With a fixed number, a singer who is due within four bars still gets a window on top of it, because nobody should have to sing without words. Windows change places between lines, not in the middle of one. **Callouts** turns a theme's praise and cue words on or off for every mic, such as "PERFECT!!" and "READY?". On **Auto** each theme decides. The count-in numbers always stay. **Pointer** puts an old white mouse hand on the screen, one for everybody, which points at the lead singer. In an `.oke` that is whoever `leads`. It never covers a word or a dot of the count, and it hides where the crowd's words are. It clicks the count in, runs along under the word being sung and clicks each word that lands. When the lead rests for about four bars or more and somebody else sings, it crosses over to them, and it is back before the lead is counted in. Where the lines are too close together for it, it stands at the end of the line and clicks there. On **Auto** only a theme that asks for it has one.

The words come first, and every theme follows the same rules for them (`linux-four/reading.py`):

- Words are set in lines that hold enough to read ahead. A chart that times each word as its own phrase still shows whole lines.
- Two to four lines are up at once, as many as it takes to show each one about two seconds before its first word. The line to sing is the brightest, and the one after it is dimmer.
- A line stays in its place from when it appears until it has been sung.
- One light runs along the line at the speed of the song: over a dot for each beat of the count-in, through the letters, along the tail of a held note and over dots in a rest. It reaches each word exactly when the word is sung. The plain lyrics run 300 ms ahead instead.
- No cue and no scenery covers a word. An effect bends the picture behind the words and leaves the words alone.
- Only the crowd's chant may stand in front of them, and only for a moment. It comes in short shouts of large words over the middle of the screen. Each word lands on its beat, turns to glass once it has been shouted so that the lines show through, and is gone right after. The lines underneath neither move nor fade.

A mic's color fills its whole window, scenery and main figure alike, with no border around it, with or without words on the screen. There are no labels to read. **Mammoth Works** is the exception: its pages are plain paper, and the color is on the sung words, the mammoth's gear and, very pale, on parts of the machine.

The last five themes play real video, and there the mic's color is in the words alone: full of it before they are sung, and nearly white afterwards. Voices that share a mic are shades of its color. In the games, four mics have a player's window each. With one mic, a voice brings the camera to a player who has something going on. It cuts to another one on a bar line, and backs out to all four in a rest. The words are set in lettering that fits each game and printed into the picture, so that its light and its grain are in them too. The videos are not part of this project. `scripts/get-stage-films` fetches and cuts them (it needs yt-dlp, about 25 GB and an hour or two), and a theme without its film is left off the menu. A song that asks for one gets Classic karaoke instead.

While somebody sings, the engine listens to their mic and marks four things: a word that starts on time, a word in tune in any octave, a long note held to its end, and a line with most of its words. It adapts to a singer who is always a little early or late. A mic that only overhears the singer beside it earns nothing, and neither does a voice that makes sounds without following the words. In a fast song some word is always near, so the engine weighs whether the voice keeps closer to the words than chance would. Nothing is ever marked wrong, and a miss looks like silence. It judges rhythm and pitch, not which word was sung.

Everything about the picture is on the **Screen** row: the theme, **Windows**, **Callouts**, **Pointer** and the effects. Each switch there is for the whole picture. **Hits** turns off the marks for words that land. The other seven are effects: Big, Burst, Shake, Glitch, Echo, Pixel and Mirror. They map to MIDI as `screen.fx.shake` and so on. A mic that has Homer's voice gets a loud candy commercial above its words by itself. **Crowd**, on the same row, puts a chant over everything, in the look of the theme. Pick a call or any chant in the library, how often it comes, or **Shout once**. An arrangement can set all of this [in its `.oke`](PERFORMANCE-LANGUAGE.md#dress-the-singers-screen), and there one mic can have effects of its own, go without a window or go without the commercial.

### How it fits together

Godot 4.7.2 draws the screen in its own low-priority process, inside the audience window. `scripts/install-godot` fetches the pinned copy into `build/godot`, and the installer runs it. The audio engine shares its clock, the voices and the hits through a small block of memory, so the picture follows the sound card. The mic analysis runs on its own thread and the audio callback only copies samples. If Godot is missing or stops, the plain lyrics show within a tick and the desk starts it again.

A character voice needs the GPU on time and a picture can wait. While one is on, the stage keeps itself under 2.5 ms of GPU time per frame by lowering its 3D resolution. If a voice packet is late it steps down at once. A film of 60 pictures a second shows every other one meanwhile. `mise run test-stage-load` measures Homer's deadlines and the audio callback with the stage off and with the heaviest themes.

### Add a theme

Make a folder in `stage/themes` with a `theme.json` (`title`, `about`, `order`, `auto` for **Surprise us**, `callouts` if it writes praise or cue words of its own, and `pointer` if it wants the hand) and a `theme.gd` that extends `res://core/theme.gd`. Override `arranged`, `new_song`, `tick`, `on_beat` and `landed`. `stage/core` supplies the lyrics, count-in, title card, crowd and effects. Paint the words with `text.read`. A `chant.gd` in the same folder says how the crowd's words look and move in this theme: a typeface, one of the arrivals in `stage/core/crowd.gd`, a size, and a few lines of shader that paint the letters. The top of that file lists what the shader can use, such as how deep a point lies inside a letter. Shaders made with `backdrop()` take on each mic's color by themselves. Write cue words only while `stage.callouts` is true. Praise added to `fx` as `text` with its `lane` follows that by itself. The hand follows the lead singer's words by itself too. If something else in window `i` is worth a click, such as a heart or a button, let `pointer_spot(i)` answer with its place on the screen for as long as the hand should be there, and with `null` for the rest of the time. There is no import step: load fonts with `face()` and draw or build everything else in code. Pictures by others need their source and license in the theme's `CREDITS.md`. The new theme appears in the menu, in `.oke` and in the tests.

A theme can also stand in front of a film. Its `film.json` names the videos, the parts to show (`scenes`), the part that nobody may miss (`then`) and, for a split screen, where each player's window is, without the letters around it. `lines` asks for a sharper copy than 1080 lines, which helps when the windows are cropped. `scripts/get-stage-films NAME` cuts the film into `~/.local/share/karaokeclash/films`, or into the folder named in `~/.config/karaokeclash/films` or `KARAOKE_FILM_FOLDER`. `--watch NAME` then writes `watch.json`: how much there is to see of each player, twice a second. The `theme.gd` extends `res://core/couch.gd` for four players or `res://core/cinema.gd` for one picture, and says how the letters are made. ffmpeg decodes the film in a process of its own at a low priority, so a slow disk can make a picture late but cannot hold up the sound. Set `"color": false` in `theme.json`, because the picture keeps its own colors. A page that has to keep the color of the site it shows may do so too (`realtumblr`): then only the test of a silent window skips it. The tests use short stand-in films.

`scripts/film-stage SONG.oke OUT --bars 17..32 --theme fighter --theme robots` films an arrangement with its test vocals and sound, without a screen or sound card. The picture and the audio match to the sample.

## Song requests

**Add song** runs the **Karaoke Playground 4 scripted Add Song pass** by default. The same command is `karaoke-playground-4 --add-song "/path/to/Artist - Title.flac"`. Each new request uses the single current recipe, `dettato-stem-vocals-v1`. It measures Beat This on the full recording, uses available edition-matched stems or separates six HT-Demucs parts, aligns the edition's words and measures releases, runs Dettato once on the whole mix, supplements the voices with Basic Pitch on vocal stems, and measures the singer's exact pitch for [Force to tune](PERFORMANCE-LANGUAGE.md#follow-the-recorded-singer). The desk plays identified song sections on that recording. Full song occupies one selection in the same menu. The scripted pass uses local inference and automated checks throughout. To request targeted LLM attention, enable **Custom preparation with Codex** in Import options or pass `--mode custom --notes "…"`.

An exact local recording can carry a same-basename `.lrc` with `[ar:Artist]`, `[ti:Title]` and optional `[la:en]`. Otherwise the worker looks up a duration- and title-matched synced sheet. The English path uses wav2vec2 CTC; other detected languages use MMS forced alignment with Roman-alphabet lyrics. Supply same-basename `.guide.wav`, `.backing.wav`, `.drums.wav`, `.bass.wav`, `.guitar.wav`, `.piano.wav` and `.other.wav` when available. Optional `.lead.wav`, `.backing-vocals.wav`, `.harmony.wav` and `.vocal-loop.wav` provide named vocal parts. A corresponding part-specific `.lrc` supplies independent words. Ambiguous voices remain on the combined guide. The importer accepts timed or standalone section headings in the edition LRC and keeps headings out of the sung words. The worker saves its model outputs, transcript evidence and recording-relative boundaries in the private job. A retry reuses completed stages.

The playlist extraction script and Add Song compare vocal recognition with published words. They look for an edition sheet, search LRCLIB for plain or synced text, and look up a separately labeled sheet in the local lyrics index or on Genius. The importer compares the words in each labeled passage to the recording's timed transcript to locate verses, choruses and their repeats. Unmatched passages stay unassigned. Short substitutions supported by the surrounding words retain their recorded intervals. For Whisper imports the playlist stores the original recognition in `rows.json`, the singer-facing words and located sections in `analysis.json`, and the source and individual changes in `published-form.json`. The review page lists the sections the importer could locate.

The optional local index uses the ten Parquet shards in `data/` of the `theelderemo/genius-lyrics-cleaned` collection at revision `2a6c82329e467f3a7be78dee6ed2a90b29d78201`. With PyArrow installed, run `scripts/index-labeled-lyrics SHARD_DIRECTORY "$KARAOKE_DATA/private/published-lyrics/index.sqlite3"`. The indexer verifies each shard and publishes the finished database atomically. The importer reads it with Python’s standard library.

**New songs.** The playlist worker and scripted Add Song first transcribe the recording independently. When the strict synced lookup or its alignment fails, both scripts run the same published-word, section and acoustic-recovery steps. They screen synced sheets by artist, title and measured duration. Notes after the name don't count as part of a title: “Bring Him Home - From "Les Misérables"” is “Bring Him Home”. If the artist has no such sheet, they look for the song under any artist, because song lists often credit a film or show. The word-timing model then places up to eight different versions on the isolated vocal and keeps the one it hears best. An English sheet selects the English model, even if the vocal detector reported another language. To be accepted, the sheet has to fit the voice clearly better than its own words in reverse order, over the whole song and in every quarter (`linux-four/voice_fit.py`). That mark was measured on English, so other languages need the recognized words to agree with the sheet in every quarter. Agreement can also confirm an English sheet, but disagreement cannot rule one out, because recognition often mishears singing. A sheet confirmed by the recognized words keeps the words outside its interval. A sheet accepted on the voice alone replaces them, with one exception: where the sheet has no words for at least five seconds, somebody sings and recognition heard words, the recognized words stay in that passage. They can be misheard, but nobody loses the words they had. Words in an alphabet the sheet never uses are dropped as noise. `published-clock.json` lists these passages under `kept`. Both publish the recovered repetitions and section boundaries. If no sheet passes, the published-word corrections and supported section labels are still available.

**No answer is not “no lyrics”.** A catalog answer is reused for a month only if it has a sheet for this recording. Any other answer, even an empty one, is asked for again after a day. If the website or the timing model fails, the playlist worker leaves the song unfinished and tries every five minutes for as long as it takes, because the desk copies a song only once, when it is finished. `error.json` then says `Waiting for published lyrics`.

**Existing playlists.** Run `mise run backfill-playlist-lyrics` from the checkout. This uses the configured Linux runtime, locks each song, resumes previous checks and regenerates the tailnet review page. The same recording-level code processes new and old songs. The default eight workers share three acoustic-model slots. Worker concurrency can be adjusted with `scripts/backfill-playlist-lyrics --workers N`. `published-clock-review.json` records automatic decisions and retry times for temporary failures. `published-clock.json` holds the audio-alignment evidence for an accepted upgrade. A specific candidate can also be reviewed with the playlist launcher's `--one "Artist - Title" --lrclib-id ID`.

**Verification.** PR checks run `mise run test-transcript-audit`. The provisioned Linux runner also runs `mise run test-playlist-lyric-recovery` on the schedule and via manual dispatch. That test requires the original playlist vocals and raw recognition of “Tubthumping” and The Cure's “Close to Me”, the installed song-analysis runtime and models, a labeled reference source and access to LRCLIB. It also needs seven songs that were once finished with misheard words because the song list credited a film or show, or the sheet's title named one, and checks that each finds its published words. It starts in empty jobs. For “Tubthumping” it checks all 28 hook entrances and three “Danny Boy” occurrences and verifies the section labels. For “Close to Me”, which recognition took for Welsh, it checks that the published English words come back. A second run has to reuse the accepted result.

The operator's progress row survives closing the desk. Historical requests retain their original preparation when retried. For model setup and runner requirements see [the song-analysis environment](linux-four/extraction.md#scripted-song-analysis-environment).

During publication the worker runs independent, unprompted multilingual whisper.cpp recognition on the combined vocal guide and any isolated singers with scored words. Full's `transcriptAudit` points to private `transcript-audit.json`. For each audio source the report saves the recognized words, language, match count, heard-only words, and score-only words with their singer lane. Times are milliseconds on the full recording. Ordered matching uses a 1.5-second tolerance for the recognizer; it does not measure sung onset accuracy. Flags leave the word sheet intact and require no listening pass. Retries reuse observations for identical audio, decoder, model and language. The installer provisions the CPU recognizer and multilingual small weights. Existing installations can run `scripts/install-transcript-model`; `KARAOKE_WHISPER_CLI` and `KARAOKE_WHISPER_MODEL` select an alternative local installation. Run `mise run test-transcript-audit` with FFmpeg, espeak-ng and the build prerequisites above to exercise recognition against an altered transcript.

When an import supplies MIDI, the same publisher runs the MIDI Zone detector on the untouched whole-recording MIDI, the vocal-inclusive arrangement and the supplied part MIDIs together when present. Full's `extraction.patternReport` points to `midi-patterns.json`. Its `bars` are the accepted Beat This or corrected boundaries in recording seconds. Hits index these boundaries from zero. MIDI Zone also computes patterns separately for every exported cut and arrangement using its own playback grid. Both paths use the same detector, omit GM channel 10, and retain the performed note times.

The GTK handoff, worker crash, queue and retry tests run in `mise run test-desk` with a local Codex fixture. On Linux with a systemd user manager, run `mise run test-import-scope` to stop a real desk service during preparation and verify the track still arrives. This uses the same GTK, Xvfb and audio runtime prerequisites as the desk suite and runs on the Framework runner weekly and on manual dispatch.

## Loop launches

Each microphone pane has a loop section dropdown between the two bar arrows. Choose **Full song** or an identified section such as **Verse 2**, **Chorus 1** or **Bridge 1**. Sections appear longest first, with chronological order breaking ties. A section plays the surrounding measured bars of the source recording. Full song uses the web player's opening downbeat and plays through the end. A recording with no identified sections offers Full song alone.

Add Song also retains prepared instrument and vocal stems, per-part MIDI, independent word timings, beats and named song regions on the Full recording. Lead-following harmonies stay individually accessible in the extraction data and share the lead lyric display by default. An independent sung backing loop gets its own karaoke lane. The preparation format is documented in [Full recording extraction](linux-four/extraction.md).

The playlist worker also checks its polyphonic vocal MIDI for overlapping notes. It splits the archived vocal guide into lead and backing singers and checks consecutive words against both performances. For suspected overtones it measures whether the upper pitch stays locked to the vibration of the lower note. It writes accepted note intervals to `analysis.json` on the recording clock. Song Builder reads these intervals when creating a version. Each recording has a `harmonyExtraction` status, including successful checks with no qualifying passages. To process an older completed queue, run `python3 linux-four/playlist_harmonies.py /path/to/playlist-extraction/recordings --workers 1` in the provisioned desk environment. The worker keeps the two separated singers as 16-bit stereo FLACs, preserves unrelated metadata and resumes completed checks. Add `--list` to print the songs with current playable charts. The English acoustic alignment uses the same karaoke alignment model as lyric extraction. Other languages and installations without that model use independent recognition on each vocal.
For a built-in desk recording with a matched vocal guide, `python3 linux-four/prepare_backing_harmonies.py --catalog-guide "Sweet Dreams" --language en` measures its chart. Both the desk and Song Builder check the guide and accompaniment stamps before using it.



The recording and its source-clock lyrics stay on the same timeline across section changes. A selected section starts on the surrounding measured downbeat and includes the release of its last sung phrase.

**Next loop** launches at the end of the playing cycle. Choose a bar or fractional-bar interval under **Launch on** to use the next matching global grid line. Tap another loop before the boundary to replace the queued choice. Each pane has its own playhead as soon as you assign a song. Tap **◀** or **▶** beside the section dropdown to move just that pane by one bar, including when it supplies the backing. The arrows on either side of the main timeline move all assigned panes by one bar together. Each wraps inside its own loop and keeps its offset relative to the others. During playback the arrows take effect on the launch grid. While paused they take effect immediately. Repeated arrow taps add up and opposite taps cancel. The operator can see the playing and queued choices while the singer display previews the entrance. Paired panes keep their **Sing** and **Next bar** cues during a transition.

## Verify the desk

Run `mise run test-performance-mix` for the DJ and mic controls. It builds the native engine and measures the GTK desk’s offline stereo render under Xvfb. Use the Linux build dependencies above plus Mise, Xvfb and xauth. Set `KARAOKE_DJ_TEST_RECORDING` to a full-band backing with music at 30–34 seconds to measure its bass and treble attenuation. The scheduled and manual Framework run uses the installed runtime and song library. Failure artifacts contain the test log and measurements.

For routing, tempo and voice changes, run `mise run test-routing`. It uses the installed runtime when available, builds the native engine if needed, and checks the rendered stereo output, catalog loop grids and per-mic controls with short fixtures. The Linux desk pre-commit hook runs this focused suite. To enable it in a fresh checkout with no existing pre-commit hook, run `ln -sr .githooks/pre-commit "$(git rev-parse --git-path hooks/pre-commit)"`. The full desk suite includes these checks on every push and pull request.

These tasks run their tests side by side with `tests/side_by_side.py`, in up to 12 processes that each have a screen and files of their own. It lists each test with its time and prints every failure at the end. `KARAOKE_TESTS_AT_ONCE` sets the number of processes. `test-stage` uses one for every eight cores, because they share the graphics card with whatever is on the screens. Mark a test that measures real time with `@alone`, so that it runs by itself after the others, and one that goes through every theme with `@by_theme`, so that several processes share the themes. To run a few tests, give the script the names that `python3 -m unittest` takes.

On Linux with the app and neural voice dependencies above, python3-scipy, python3-mido, Mise, curl, Xvfb and xauth, run `mise run test-desk`. It fetches the pinned runtime and speech model and exercises the GTK operator desk, singer display and native playback. Set `KARAOKE_RUNTIME` to test against an installed runtime. Set `KARAOKE_DRUM_MODEL` to the local HT-Demucs FT drums ONNX model when importing new songs.


The Framework listening check uses a provisioned Radeon 8060S runner with the local ROCm voice lab, Homer checkpoint, idle-slot service, and a whisper.cpp executable and small English-capable model. Set `KARAOKE_RUNTIME`, `KARAOKE_WHISPER_CLI` and `KARAOKE_WHISPER_MODEL` in the runner environment. Run `mise run test-homer-speech` to build the engine, provision Kokoro, press the operator’s Test vocal button on a missing-stem song, run the mixer at its live callback rate and transcribe the converted packets. The same task replays recorded speech and a held note through the live mixer and checks pitch and packet deadlines on both monitor settings. It also tests quiet speech on mic 2 at the desk’s 256-frame period. The timing reports separate packets returned to the mixer from model conversions and filtered mic audio. Run `mise run test-source-desk` for a simulated stall and recovery, CPU budget restoration and the room-noise check without a GPU. The scheduled and manually dispatched **Framework Homer speech** workflow targets the `karaoke-framework` self-hosted runner label and retains the audio, transcript, timing and log.

Run `mise run test-homer-identity` on the same Framework runner to check character likeness and distortion. The test replays identical microphone inputs at their real playback rate through the shipping stable monitor. It compares them with the earlier RVC voice using the voice lab’s WeSpeaker verifier, two reserved Homer references and the pinned Microsoft DNSMOS P.835 speech-signal model. The lyric reference is the earlier demo the listener preferred. The spoken check and the isolated Falcon singing clip run through the original live converter for their baseline. The verifier must also rank the listener-preferred lyric demo above the rejected version. A material per-clip loss fails the check even when the average improves. The runner also needs the voice lab CPU interpreter (PyTorch, torchaudio and ONNX Runtime), its verifier and reference files. The workflow saves the scores, packet timing and a level-matched blind listening page in `build/evidence/homer-identity-check`. Human listeners can rate likeness and audible artifacts independently before revealing A and B. DNSMOS predicts speech quality and is less informative for singing.

Run `mise run test-stage` for the [singers' screen](#the-singers-screen). It installs the pinned Godot, sings short synthetic takes into the desk under Xvfb, and films them with every theme and effect. It checks that the words show, that a landed word looks different from silence, and that the plain lyrics take over when the screen crashes. The stage also writes down what could be read in every frame, in one, two and four windows with a chant over them. The test fails if a line is late, moves, leaves its window or is covered, or if the light reaches a word at the wrong time. Another test looks at windows with no words and checks that the picture alone shows whose they are. It draws on a GPU with Vulkan, or in software with `mesa-vulkan-drivers`, as in CI. The compared frames are kept in `build/evidence/stage`. `KARAOKE_STAGE_THEMES=2/9` draws only the second of nine parts of the themes, and CI runs the parts side by side. `mise run test-stage-load` needs the Framework runner and Homer's checkpoint. It runs in the **Framework Homer speech** workflow.

### Listening and mimicking

Two skills cover how things sound. [Listen and judge](.agents/skills/listen-and-judge/SKILL.md) compares two recordings through a model of the ear and names each difference and its time. [Mimic a sound](.agents/skills/mimic-a-sound/SKILL.md) is the method for matching a sound on a record. `mise run test-listening` puts known faults into a made-up voice and checks that the tools notice each one; it needs Python with NumPy and SciPy, and ffmpeg.

### MIDI Zone

The private MIDI Zone uses the desk’s song library, editions and cuts. Select a song and a section, then use the arrangement buttons to switch at the current playback time. Each part can be soloed. **Comparison sessions** filters to recordings with experimental extractions, a time-aligned reference recording, a chorus jump and method comparisons. The browser plays the MIDI files directly with a bundled General MIDI soundfont.

Under **Repeated patterns**, the player opens **With lead vocals · longest first** whenever the arrangement has a matching phrase. Choose **Accompaniment only · longest first** to hear instrumental phrases. Both views sort saved matches by the length of one phrase in bars. The [MIDI Zone pattern matching guide](midi-zone/patterns/guide.html) covers the filters, phrase playback, matching rules, and export commands.

Build into a private web root with Node.js, npm, the desk’s Python dependencies and the TimGM6mb soundfont installed. Chrome and Python mido are required for the browser test. The player needs HTTPS or localhost for AudioWorklet. Serve the generated directory and its assets together.

```sh
scripts/build-midi-zone "$PRIVATE_WEB/midi-zone" --experiments "$PRIVATE_DATA/midi-zone/experiments"
mise run test-midi-zone
```

For a comparison, put the chosen arranger’s MIDI files under the names in `midi-zone/reference-sessions.json` in a private directory. Each recipe records the source, lead channel and instrumental roles. Keep the recording, stems, reference files and generated arrangements in private storage. Prepare a separate experiment directory per recording. The audio-analysis Python needs NumPy, SciPy, mido, pyworld and praat-parselmouth. The desk Python uses its ordinary runtime.

```sh
run="$PRIVATE_DATA/midi-zone/experiments/$slug"
"$ANALYSIS_PYTHON" linux-four/prepare_midi_trials.py "$slug" "$source" "$charts" "$run"
PYTHONPATH="$KARAOKE_RUNTIME/linux-four" /usr/bin/python3 linux-four/midi_trials.py "$slug" "$source" "$run"
"$ANALYSIS_PYTHON" linux-four/prepare_midi_trials.py "$slug" "$source" "$charts" "$run" --check-voice
```

The fit searches key, tempo and position, then follows local timing using accompaniment, bass and isolated vocal evidence. Short chart excerpts carry explicit coverage times. The arrangement comparison counts extra and missing pitches separately, with separate results for sparse and dense passages. Agreement with a reference used for fitting can overstate accuracy. The additional lead check uses Praat on the isolated singer, independent of the chart fit, and reports both pitch precision and coverage of confident vocal frames. Listen to repeating instrumental entrances, gaps between vocal phrases, and the same chorus on the recording before choosing a desk default.

For rhythm sessions, check individual attacks against the recording waveform. On a repeated chord, verify that each sounding key retriggers. Check the accented and quiet notes of a fast piano figure separately. Solo the backing voices through introductions, chorus returns and outros to find wordless hooks that the lead-vocal detector skips. Compare rapid lead changes to a second pitch tracker on the isolated voice. The rhythm review follows the performed fundamental at 5 ms intervals and checks repeated written syllables for a dip in vocal level.

The edition recipes in `midi-zone/rhythm-sessions.json` select the acoustic stem and, where available, the reference channel. The piano worker runs the Kong et al. high-resolution piano model via ONNX Runtime. It uses the waveform-input ONNX export with note onset, offset, frame and velocity outputs. Keep the model in private storage. [Model and attribution](https://huggingface.co/LanOss/mobimml-piano-transcription)

Run the rhythm review after the comparison commands above. An edition with no matching chart needs the stem review only. For that edition, prepare `stem-review.json` with `stem_score_review.py`. The model option is needed on the first piano or plucked-string run. Full recordings, sequenced references and model outputs stay in the private library.

```sh
"$ANALYSIS_PYTHON" linux-four/review_song_rhythm.py "$slug" "$source" "$charts" "$run" --piano-model "$PIANO_ONNX"
"$ANALYSIS_PYTHON" linux-four/review_song_rhythm.py "$slug" "$source" "$charts" "$run" --check-against "$published_song/lead-vocal.mid"
python3 linux-four/reviewed_arrangement.py "$published_song" "$staging_song" "$source/export-$slug/analysis.json" "$run/rhythm-parts.json"
```

Check the full MIDI against `rhythm.mid` and verify the per-cut melody and backing vocals before exchanging the staged and live song directories. Rebuild MIDI Zone after the exchange. The previous All parts score stays available for comparison.

For a library-wide MIDI review, start from the MIDI Zone export that listeners actually hear. The inventory preserves each playable edition, its start offset, the current All parts MIDI, the timed vocal phrases and the matching desk backing. Save that inventory and its referenced MIDI assets before changing defaults.

```sh
/usr/bin/python3 linux-four/catalog_review_inventory.py "$PRIVATE_WEB/midi-zone" "$SOURCE_LIBRARY" "$WORK/editions.json"
"$ANALYSIS_PYTHON" linux-four/review_catalog_song.py "$WORK/editions.json" "$WORK/review" --check-harmonics --piano-model "$PIANO_ONNX"
```

The review compares same-pitch attacks across four sections, checks rapid repeats independently, and measures a sung line against Praat on confident lyric frames. Each edition produces its own decision and, where supported, a playable candidate. A single-edition manifest can also use an album-specific MIDI with `--instrument-reference`. A duet can supply aligned 5 ms `f`, `world` and `rms` arrays with `--neural-f0` for agreement between RMVPE and WORLD. The stereo check preserves quiet corroborated repeats and bass when screening upper partials. A crowded mix can hide a genuine note. Check recognizable parts and rests against the recording before promoting the trial.

Use `stage_catalog_review.py` with the published folder, a staging folder, the edition's source-cut metadata and `selected.json`. When an older edition has no MIDI file beside the backing, pass `--previous-files` with a JSON map from each cut ID to the actual exported MIDI. Check Full, Main and Teaser through the desk before replacing the live directory. A reviewed recording with an authored MIDI uses that performance on the native carrier and in the web player.

MIDI Zone reads catalog review sessions under `experiments/by-edition/<library id>/`. Its `review.json` holds `status` (`updated`, `trial` or `retained`), a `findings` list, a `description` and the `recordingLabel`. A session may include `candidate.mid`, `sparse.mid` and `recording.mp3` on the Full clock. Label a vocal-removed reference **Hear recorded backing**. Keep all media and the audit's per-song outputs private.

For a local multi-instrument comparison, run `linux-four/local_midi_model.py AUDIO OUTPUT --bpm BPM --onnx EXPORT_DIR --decoder MT3_INFER_DIR`. The CPU runner requires FFmpeg, NumPy, SciPy, mido and ONNX Runtime. Use the [YourMT3+ ONNX export](https://huggingface.co/ONLY4DarkKnight/YourMT3-plus-onnx/tree/7f0d7c26a90ce1bcff74d3938f84db570a74abab) (encoder, decoder step, vocabulary, ort_infer.py and ymt3_common.py) and the [event decoder](https://github.com/openmirlab/mt3-infer/tree/2ea7d3ebbce9ea7bb65110a779e59ac357f2d7e4). Supply `--bars measured-downbeats.json` when available. Place the MIDI as `yourmt3.mid` in the edition’s private comparison directory and publish MIDI Zone. Use the exact Full recording clock, including its start offset. Trials from an isolated stem or a vocal-removed backing only cover the parts present in that audio.

For a Dettato comparison, run `dettato --device cpu AUDIO -o OUTPUT` with Dettato 2.0.1 in the analysis environment. Use the edition’s complete recording, or mix its aligned backing and vocal stems. Preserve the native MIDI, including the drum channel. The model uses a fixed 120 BPM MIDI clock and MIDI Zone displays the recording’s measured bars.

To include human backing parts, run the command below in the desk analysis environment. Each named stem or reviewed vocal score becomes a separate, soloable MIDI instrument. A combined stem can be named "Voices (lead and backing)". Pass the full vocal stem for wordless parts, repeated chants, harmony and vocal bass. The stem, score and model must share a recording clock. Use `--start SECONDS` without `--whole` for a window of that recording. For a separately edited loop, supply the edited audio and scores on that loop’s clock.

```sh
python linux-four/dettato_voices.py raw.mid dettato.mid --seconds "$duration" --whole \
  --stem "Lead vocal" lead-voice.wav --stem "Backing vocals" background-voices.wav \
  --score "Backing vocals" backing-vocals.mid
```

Under the private experiments directory, put the result in `by-edition/<id>/dettato.mid` and the native MIDI in `dettato-raw.mid`. Use `midi_zone.model_directory(edition_directory, cut_id)` for a practice cut. The optional `dettato.json` records the input, a finding and the note counts by vocal part under `voices`. If the existing recording preview contains only the backing, save the aligned mix with vocals as `dettato-input.mp3` alongside the MIDI. The player offers it on the Dettato versions at the same playhead position. Publishing MIDI Zone exposes both choices beside the reviewed arrangement. Check a backing-vocal Solo against the recording, including its entry, held notes and a return of the hook. [Dettato project](https://github.com/kobimusic/dettato)

For a published score, express each note as `[start_bar, end_bar, pitch, velocity]` in fractional, zero-based bars. Supply the recording's `downbeats` in seconds and its ordered `sections` as `[recording_first_bar, recording_end_bar_exclusive, score_first_bar]`. Run `linux-four/scored_phrases.py arrangement.json notes.json` with the analysis Python. A pickup can start before bar zero. Use `--voice isolated-vocal.wav --performed measured-notes.json` to fit a solo, retain repeated syllables and follow longer performed releases. Map each edition independently. Compare later returns of the hook with the recording. Inspect unusually long MIDI notes against the next audible chord change, especially when an arranger leaves keys held until the end of a track. Check where the chart ends before mapping a coda. Add named reference links as `sources` entries with `title` and `url` in the private review.

Use **Approve beat** above the player to save the current cut’s bar grid. Approved cuts leave the **Beat ambiguous** filter. **Undo beat approval** restores the previous review state. Approvals are shared across browsers and apply only while the cut timing, bar numbers, and bar boundaries match.

The private site proxies its `beat-approvals/` path to the loopback service `linux-four/beat_approvals.py SITE DATABASE --origin HTTPS_ORIGIN` (port 8767 by default). Keep the SQLite database outside the public site so approvals survive library exports. On the desk host, the user service is `karaoke-beat-approvals.service`.

MIDI Zone opens in **Written instruments**, which plays the programs from the selected MIDI. **Synth Vox on lead vocals** voices the sung melody parts as GM Synth Voice and keeps the backing on its written programs, so the line you are practising stands out. **Synth Vox on every part** voices all pitched parts that way. Each choice uses the same notes, stereo pan and playhead, switches during playback, and is remembered in the browser. The piano roll marks the recording's downbeats and the quarter-note beats between them. It uses the desk grid unless the review session supplies a measured `recording-bars.json` for that exact backing and cut. This lets an edited cue begin before the audible downbeat. A section can start with a pickup or partway through a bar.

When a line sounds chopped up, compare the release and the next attack on its isolated stem. For a bending synth bass, `stem_phrasing.py STEM OUTPUT --bent-bass` uses Praat to find the settled pitch. For a repeated vowel, `--syllables` checks the amplitude between syllables. For guitar or synth figures, `--downbeats GRID.json` checks short attacks against nearby repetitions on the measured grid. Audition the resulting part against the recording before making it the default. A by-edition session can retain its earlier cut versions in `cut-history.json` with the corresponding MIDI in `archive/<asset>.mid`.

### Downbeat detection and song matching

Add Song measures the full local recording with the CPU Beat This! small0 model before mapping identified sections onto musical bars. The Linux installer provisions checksum-pinned ONNX weights. A job retains its measured beats, bar starts in seconds and observed beat count between successive downbeats in `detected-bars.json`. The accepted bar grid drives phrase extraction, desk playback and the MIDI Zone bar roll. If the model misses a bar or puts beat one on the backbeat, the import analysis can provide a corrected grid and must record its reasoning in `gridReview`. The desk currently prepares four-beat arrangements. A model beat count by itself does not establish the time signature.

#### Calling Beat This from the song pipeline

The Add Song worker already runs this stage in `linux-four/import_job.py` after it resolves the recording and before it chooses phrase indices. For a separate driver, run the following from the checkout root. Set `RECORDING` to the exact edition's full audio file and `JOB` to its private job directory. The model installer can run once during setup. Detection runs locally on CPU and includes any leading silence or pickup in the timestamps.

```bash
scripts/install-downbeat-model
mkdir -p "$JOB"
PYTHONPATH=linux-four /usr/bin/python3 - "$RECORDING" "$JOB/detected-bars.json" <<'PYTHON'
from pathlib import Path
import sys
from downbeats import BeatTracker
from import_queue import save

recording, output = map(Path, sys.argv[1:])
grid = BeatTracker().measure(recording)
save(output, grid)
PYTHON
```

In a Python batch driver, construct one `BeatTracker()` before the song loop and call `measure(recording)` for each file. The desk's retry path reuses the job's saved measurement. Give a different edition, trim, or speed change its own measurement and job.

| Output field | Meaning |
|---|---|
| `beatSource` | Model identifier for the measurement. |
| `beats` | Detected beats in seconds from the start of the input audio. |
| `downbeats` | Detected bar starts in seconds on the same clock. The first can fall after zero. |
| `beatsPerBar[i]` | Number of detected beat intervals from `downbeats[i]` to `downbeats[i+1]`. Only bounded bars have a count. |

**Phrase selection.** For eight complete bars starting at zero-based index `i`, the start time is `downbeats[i]` and the exclusive end time is `downbeats[i+8]`. This requires nine boundaries. Eight successive counts of four identify a four-beat candidate. Audition beat one and the following bar starts on the recording before accepting the passage. A steady four-count can still start on the wrong beat. Empty or insufficient detections leave the passage unresolved.

**Publication and MIDI.** Keep `detected-bars.json` as the raw observation. Omit `analysis.json`'s `downbeats` field to accept the model grid. To correct it, supply the complete revised array in that field, choose phrase indices on the revised grid, and describe the audible evidence in `gridReview`. The publisher also requires `gridReview` when any detected bar has a count other than four. The published Full cut stores the accepted array in `downbeats` and the raw result in `extraction.detectedGrid`. For `local_midi_model.py --bars`, write the accepted array alone to a JSON file and use MIDI input audio on that same recording clock.

#### Testing the measurement

Run `mise run test-downbeats` for the generated tempo-changing groove and `mise run test-downbeats-gtzan` for 30 GTZAN clips against published bar labels. Both use FFmpeg, Python 3 with NumPy, SciPy and ONNX Runtime, and curl to provision pinned assets. The GTZAN test requires network access on its first run. It reports one-to-one event F1 per recording at 70 ms in `build/evidence/gtzan-downbeats.json`. GTZAN was held out of small0 training.

Run `mise run audit-downbeats` on a provisioned library to analyze each imported Full backing (or its longest available cut). Per-edition JSON in `build/evidence/downbeats` includes predicted beat and bar times, beat counts per bar, agreement with any stored downbeats, and `matchingRuns`. Each run begins at `firstIndex` and ends at the boundary `endIndex` in the model downbeat array. For an eight-bar match, select a run at least eight bars long in each song. Check musical phrasing at both entry points. Catalog agreement is a cross-check whose value depends on the existing grid. To audition the measurements, run `python3 linux-four/downbeat_review.py "$KARAOKE_IMPORTS" build/evidence/downbeats "$PRIVATE_WEB/midi-zone/downbeats"`.

Model and benchmark sources are [Beat This!](https://github.com/CPJKU/beat_this), the [small0 ONNX network](https://huggingface.co/openmirlab/beat-this-onnx), the [log-mel frontend](https://huggingface.co/tuneperfect/beat-this-onnx), and the [GTZAN beat annotations](https://github.com/TempoBeatDownbeat/gtzan_tempo_beat).

### Musical keys for Autotune and harmonies

Add Song measures the complete recording on CPU and writes the recording-level `key` to both the job's `analysis.json` and the published `song.json`. `keySource` is `provided` or `detected`. A saved key keeps its spelling and supplies a fallback when the detector has no key for a passage. The library row's tooltip shows a conflicting estimate. A separately rendered practice cut has its own `keyDetection` on its audio clock. The Full recording clock includes any intro skipped by the transport.

```json
{
  "key": "E major",
  "keySource": "detected",
  "keyChanges": [{"startMs": 192000, "endMs": 192623, "key": "E major"}],
  "keyDetection": {
    "method": "madmom-key-2018/8s-v2",
    "key": "E major",
    "confidence": 0.81,
    "sections": [
      {"startMs": 0, "endMs": 192000, "key": "E major", "confidence": 0.93},
      {"startMs": 192000, "endMs": 260240, "key": "Ab major", "confidence": 0.95}
    ]
  }
}
```

Edit a song’s key in the **Key** lane on the Song Builder timeline. Save a version to freeze its effective `keyTimeline` on the built recording clock. The desk reads that version during playback, including on seeks and loops. Older ordinary catalog recordings use their prepared detection or existing recording metadata.

Intervals include the start and exclude the end. Use the backing position in milliseconds after applying cuts, seeks, tempo changes and loop wraps. Automatic keys use ASCII flats and `major` or `minor`. Silence or insufficient model support yields `Unknown`. The desk uses chromatic tuning when no saved key is available. Autotune follows the active section on the lane’s playback clock. Existing modal keys are supported as provided values. `keyDetection.disagreesWith` gives the saved value when it differs or requires manual interpretation. Confidence is the selected class's pooled model score on a 0–1 scale. A value of 0.8 does not establish 80% empirical accuracy.

The detector scores eight-second blocks with the 2018 madmom key CNN, pools log probabilities by audible duration for the recording key, and penalizes switches to retain sustained tonal sections. Boundaries are approximate. When a supplied bar grid places a downbeat within two seconds of a transition, the estimate snaps to it. On the Tony Moran mix of “My Heart Will Go On,” an offline stereo render through the native desk changed from E major to A-flat major at 192.000 s. The arrangement changes at 192.623 s. The Linux installer provisions the checksum-pinned OpenMIRLab ONNX conversion and spectral filters. The CPJKU/OFAI model and conversion use CC BY-NC-SA 4.0. [Model, credits and license](https://huggingface.co/openmirlab/madmom-onnx/tree/9073d159d6ff8973566ec528e7ec80614d8bf0a9)

#### Detector comparison

The selection set used 13 original playlist editions with independent TheoryTab transcriptions and 90 labeled GTZAN clips. GTZAN used the first ten available labeled clips in filename order for each of nine genres, with the existing pinned GTZAN audio mirror. These are selection-set results, with no guarantee of independence from model training. The CNN led on the larger public sample. Essentia BGate and beat-wise chords each found one additional exact key on the smaller playlist set. Sixty-second CNN pooling scored 53/90 and 9/13, so the pipeline uses eight seconds for both estimates.

| Detector | GTZAN exact | Playlist exact | Playlist relative / parallel / fifth / other |
|---|---:|---:|---:|
| madmom CNN, eight-second pooling | 54/90 (60%) | 9/13 (69%) | 2 / 1 / 1 / 0 |
| Essentia BGate | 51/90 (57%) | 10/13 (77%) | 2 / 0 / 1 / 0 |
| Essentia EDMA | 48/90 (53%) | 9/13 (69%) | 2 / 0 / 1 / 1 |
| Essentia Temperley | 38/90 (42%) | 9/13 (69%) | 2 / 0 / 1 / 1 |
| Dettato MIDI note profile | — | 8/13 (62%) | 3 / 0 / 2 / 0 |
| Triads inferred on measured beats from that MIDI | — | 10/13 (77%) | 3 / 0 / 0 / 0 |

After selection, all four audio methods and a duration-weighted profile of the desk’s existing chord events identified 6/6 additional original-edition backings. These six songs all have major reference keys. Use the benchmark script’s optional `--desk-songs` argument to include them. The 90 public evaluation IDs are pinned in `tests/song-key-gtzan.txt`.

On GTZAN the selected CNN had 6 relative, 9 parallel, 6 fifth and 14 other errors, plus one abstention. “Fifth” counts either direction with the same mode. Enharmonic spellings match. The MIDI comparisons require a transcription. Reference song names, key labels and TheoryTab page slugs are in `tests/song-key-references.tsv`. The benchmark script writes per-track predictions and all confusion counts. [GTZAN key labels](https://github.com/hendriks73/directional_cnns/blob/095b6f524f666005adb138c4e336cf6da1f046e5/annotations/gtzan_key.tsv) · [GTZAN audio](https://huggingface.co/datasets/storylinez/gtzan-music-genre-dataset/tree/ddc37600cb4de661f1b6ba707dfcca45f56af6ee)

For a provisioned desk use `mise run test-song-keys` for the deterministic rendered cadence and hand-key tests. `mise run test-installed-song-key` renders the Tony Moran edition without opening an audio device. The installed render needs the Framework runtime, its prepared playback WAV and native build prerequisites. CI runs the first task on pull requests and the installed task on schedule or manual dispatch. The installed check saves its measured transition to `build/evidence/native-song-key.json`.

For a private library backfill, run the following from the checkout. The runtime supplies desk worker modules. The optional `--follow` pass polls for finished playlist jobs, skips locked jobs and exits after the entire manifest is attached. It can resume from existing results. Each ready playlist master has a measurement in `private/playlist-keys/<recording-folder>.json` before its other extractions are published. Completed batch jobs retain their old automatic MIDI estimate in `previousMidiKey`. Legacy desk backings keep a source-stamped `backing.key.json` alongside the audio.

```sh
scripts/install-key-model
runtime=$(cat ~/.config/karaokeclash/runtime)
OPENBLAS_NUM_THREADS=1 PYTHONPATH="linux-four:$runtime/linux-four" chrt --idle 0 ionice -c3 \
  /usr/bin/python3 linux-four/backfill_song_keys.py "${KARAOKE_DATA:-/mnt/storage/holmes-karaoke}/private" --desk --playlist --follow
```

### Compose a song for four mics

Import the [Sweet Dreams example](examples/sweet-dreams.oke) with `scripts/karaoke-playground-4 --import-oke examples/sweet-dreams.oke --name "Arp · Continuous"`. Press **Test vocals** in **All mics** to hear all four recorded singers. Use the mic faders and mutes to mix them. The [`.oke` guide](PERFORMANCE-LANGUAGE.md) covers duet cues, timing and the supported instructions.

In any saved `.oke` version, **Ctrl+Left** and **Ctrl+Right** skip between the arranged MIDI sections. Press **Ctrl+L** to loop a section while adjusting its mics. Choose **1×** to step through individual passes, or **All loops** to hear the accompaniment parts together. See [Skip and loop sections](PERFORMANCE-LANGUAGE.md#skip-and-loop-sections-on-the-desk) for the controls and `repeat forever`.

For a duet that continues through the hook and into the verse until the arp returns, search **Arrangements** for **Sweet Dreams** and open **Arp · Full hook**. [Sing through each arp break](PERFORMANCE-LANGUAGE.md#sing-through-each-arp-break) shows how to import it and write the two parts.

Each microphone's **Audio chains** strip includes a **Chant** module beside its Gate, Compressor, Voice, Reverb, and Limiter settings. Pick any chant from the curated chants list (or an arrangement's own chant choices), a **bar multiple** (`1/4`, `1/2`, `1`, `2`, `3`, `4`, `6`, `8`, `12`, `16`, `32`, or `Full`), and a **speed multiple** (`1/4×`–`4×`) to experiment on the fly without modifying the song; whatever default is picked automatically is directly selected on the buttons. When importing chants into the library, ignore any single selected line—start on the downbeat of the song's first chorus and keep going forward from there across the bar grid. Choose while paused to replace the whole take, or switch during playback to finish the cues already on screen. See [Switch chants on the desk](PERFORMANCE-LANGUAGE.md#switch-chants-on-the-desk) for details.

These arrangements and both Sweet Dreams examples start their robot mics in **TAL Vocoder** with [separate wet and source levels](PERFORMANCE-LANGUAGE.md#adjust-the-default-robot-sound). Red starts at 73% wet and 24% source. Turn **Source vocal** to 0% to hear just the robot. Changes are local to each version.

Open **Songs**, search for a recording and select its title. Choosing **Most fun** sorts this library by your ratings and stars. Each recording has one song page with its player, arrangement timeline, original parts and lyrics. The song opens with a saved take when one exists. With a new song, you can audition generated same-song options or choose **Start blank**. The library also reads completed playlist extractions from the data directory while the extraction queue runs. A recording needs timed lyrics, sung MIDI and at least one pitched backing part to produce automatic options.

Choose a **Mic** beside **Auto match** to find vocals for its instruments. Picking a recording replaces that mic’s lane in a new working arrangement. Fresh arrangements try the **Chants** playlist independently for each mic. The matcher samples busy and sparse passages and checks every proposed placement against the song’s actual bar clock. A mic can rest where a phrase would be difficult to sing. If no chant fits, the builder offers a same-song arrangement. The browser remembers **Match preferences → Prefer chants**. Saved versions and blank starts open as chosen.

Automatic placements allow ⅔× through 1½× the original sung speed, measured in recording seconds for the words and vocal notes sounding in each passage. The matcher favors entrances on their original beat, returning lyrics, and simple rhythmic repetitions. It compares sung word density with the assigned instruments so one mic can carry a fast figure while another sings a slower hook. Independent entrances under a busy lead and simultaneous opposing pitch movements lower the score. These are estimates of singer difficulty. The tempo limits leave a buffer inside the half-speed and double-speed conditions that delayed familiar-melody identification in a listening experiment. [Tempo and melody identification](https://doi.org/10.1177/0305735616671408)

Open **Match vocals from another song** to audition one recording across the backing mics or target a specific instrument and passage. **Match sections across the song** follows recurring patterns and lyrical sections. **Loop best-fitting section** repeats a single section. **Follow source sections in order** cycles through the recording’s sung sections. Automatic matches require at least 125 milliseconds between sung attacks on the same mic, including loop and section boundaries. Only **Save as version** adds an arrangement to the desk’s saved takes.

Press **Play** on the song to hear the full mix. The player mirrors the desk, with Mic 1 and Mic 2 above Mic 3 and Lead. Each pane highlights its singer’s current word against the same playback clock. A mic counts down rests of a bar or longer until its next direct vocal entrance. The neighboring timeline labels each chunk with the section and source title and follows the playing bar. Under **Original recording**, solo four bars of any available part, play from any verse or chorus, or read the complete timed lyric sheet. Select a saved take to hear it and see its lyrics. The address opens that exact song and take.

Pick a mic and an original-song bar, search the words, then select a lyric section, its vocal line and the instrument parts to cover. **Preview lyrics** plays the selected MIDI and highlights the recording's word sheet. **Hear recorded words** plays the available vocal guide, which can combine multiple singers. Press **Place at bar** to insert the chunk. It extends to the next chunk on that mic or the end of the song. Drag its edges to adjust the boundary. Listen to a loop, the full mix or a mic solo. The mix uses the recording's drum and vocal stems wherever available.

Gated notes require a sung note and a backing pitch at the same time. Gapless holds the carrier through rests. Half and double speed change the placement of syllables against the original bar grid. Glide carries forward on its mic until a later bar changes it. Sustain and beat-synced delay can extend a phrase, with a decay amount and a bar to reset echoes.

The same-song matcher draws its three mic lanes from the lead recording. Musical variation, lyric variety and lyric relationship can be adjusted independently. Coverage counts the written note attacks reproduced at the corresponding pitch and time. Select **Save as version** to create an immutable named take. Open a take, edit it, and save again to create another. The final checkbox marks the particular take for performance.

#### Song and mic voice presets

The [listening notes](linux-four/voice-preset-listening.md) document which edits helped, the measurements behind them and the revised “O Judge” comparison.

Open **Mic voice presets** in the song builder. **Use one voice for the song** overrides the backing and lead mic presets during performance. Turning it off restores each part’s selection, then its mic’s selection, then the original desk sound. **Copy song preset to default parts** skips a part with its own choice or a customized mic, even when that choice sounds like the desk default. **Copy song preset to all parts** writes every existing part. Save as a new version to keep the edits. Older versions open with their original sound.

On the live desk, use the **…** button under a mic fader to open its voice picker. Each mic can use a different preset. **Follow song parts** plays the saved arrangement on a backing mic. A saved song-wide override locks the picker for that version. A named preset on an unscored mic uses C3 as its audition pitch.

**Hear preset with recorded vocal** plays up to six seconds of the selected recording’s vocal guide through the native effect and the placed part’s notes. **Listen** plays the existing Synth Vox arrangement guide. The global switch, selectors and fold buttons have stable HTML IDs beginning with `song-voice-`. The mic and selected-part selectors also publish lane-specific `data-control-id` values.

“Love Lockdown” uses fast single-note Tunelet correction. “Hide and Seek” uses Chorale with up to four written notes. It follows the singer’s pitch to keep the melody above the backing voices. Vowel shaping softens strong upper harmonics and the consonants have their own high-frequency path. “Doin’ It Right” softens the mic treble and compresses the modulator before the filter bank. A narrow parallel speech band keeps the words intelligible. “Fragments of Time” follows the upper note with a single sawtooth carrier, a rounded driver response and delayed vibrato on held notes. Its listening example starts with the end of Todd Edwards’s chorus, before the wordless solo. “The Voice of Energy” uses a fixed carrier near 57.3 Hz, measured from the spacing of the spoken voice’s harmonics. It compresses the microphone before analysis, reinforces speech at the carrier period, and gives the consonants a shorter decay. It works without MIDI notes. “O Superman” uses TAL’s internal synth for the vocal chords, with a filtered return of the sung fundamental and consonants. Enter the sounding MIDI notes. To add the separate Eventide-style pulse, assign **O Superman (ha pulse)** to another mic part and sing one “ha” at its entrance. The desk captures the breath and voiced vowel from that mic, rounds each pulse near middle C and repeats it every beat until the part ends. The opening album clip lets you hear the pulse alone and then under the lead. The VP-330 strings and Juno-style presets also use TAL. The VC-10, EMS 2000, VSM 201 and microKORG styles use the adjustable native filter bank.

The web service needs the Linux desk runtime and both pinned plugins for native auditions. The native Mise task installs them and exercises all presets offline. On the provisioned Framework, `mise run review-song-voices` builds all 13 auditions from `tests/fixtures/song-voice/listening-catalog.json`. Each pair uses the recorded phrase and independently recorded human input. “Doin’ It Right” uses Elliot Wilson’s a cappella performance. “Hide and Seek” uses the lead separated from Anna Dellaria’s acoustic cover with stories. The other excerpts use edited spoken words or VocalSet long tones. The catalog credits each source and describes the edits. Classic presets share the corresponding artist performance. The review verifies pitch and timing in decoded playback audio. Original, Desk and Dry voice have separate 48 kHz, 24-bit WAV players and download links. During playback, **Switch at current time** opens the other take at the same point. The Daft Punk chant, both Korg versions and the talk-box solo include a second render through the live mic selector on the same recording and notes. The WAVs are written directly from normalized floating-point audio. The review checks the “O” and “judge” word levels, the held-vowel harmonics and modulation on “Hide and Seek,” and the fixed-pitch share of the Kraftwerk speech band.

Set `KARAOKE_VOICE_ASSETS` to the prepared media and model directory (default `/mnt/storage/holmes-karaoke/private/voice-preset-references-v3`). `KARAOKE_VOICE_REFERENCES` can select a different catalog. Every published row needs a reference clip, a matched score and both pitch and timing checks. The preparation folder supplies aligned recorded microphones, independent pulse takes for the two-mic arrangement and static carrier scores. Input files are provisioned once and rendered offline. Record-specific clips stay on the tailnet. Scheduled and dispatched checks run the reference comparison. PR checks exercise the native rendering and the browser’s actual audio switch.

On a host provisioned with Piper LibriTTS-R medium, ONNX Runtime, eSpeak NG, Pillow and FFmpeg with Rubber Band, the same review task also renders an independent neural microphone. Set `KARAOKE_NEURAL_SCORES` and `KARAOKE_PIPER_MODEL` to select a private score manifest and local ONNX model. Place the matching Piper JSON beside the model. Each row supplies timed speech or held vowels, a speaker ID and the carrier score. Fractional MIDI keys carry pitch bends, and optional `tempoChanges` apply on the input sample clock. The album audio is used for comparison after rendering. The report includes the raw AI mic, separate lossless original and desk WAVs, sample correlation, residual SNR and multi-resolution spectrogram error. It fits one positive gain and one latency on the opening, then measures the rest with both fixed. The report identifies any performance timing or pitch transcribed from the recording.

The separate neural Doin’ It Right regression starts with one spoken take. A `speechAlignment` recipe maps source syllable times onto the song clock, then applies four bands of EQ before the desk receives the mic. The Hold and Articulated Hold engines accept optional `builderCarrier` rows of note index, harmonic number, analysis band, cosine gain and sine gain. Each harmonic follows the live mic energy in its assigned band. The score stores fixed oscillator settings for each MIDI note. The default carrier handles scores without these rows. On a provisioned host, `tests/song_voice_fit_carrier.py MANIFEST INPUT OUTPUT` refits those settings from the native band responses using an aligned recording or a Piper model as input. The review compares the previous attempt, corrected timing and chords, the vocal EQ and the fitted carrier. A second fit excludes the marked word while retaining its transcribed timing.

Start the web service on the machine hosting the private library:

```sh
/usr/bin/python3 linux-four/song_builder.py --zone "$KARAOKE_DATA/tracks/midi-zone" --port 8769
```

The standalone editor is served at the root of this loopback service. For integration with a private MIDI Zone deployment, mount the service at its adjacent `builder/` route, with that prefix removed by the proxy, and pass `--origin` with the externally visible scheme, host and port. The browser never opens the database file directly. The default store is `$KARAOKE_DATA/private/song-builder/versions.sqlite3`; set `KARAOKE_SONG_BUILDER_DB` to use another location on the host. Each save retains the exact section timing, MIDI, stems and soundfont in this database. Identical assets are stored once. For a consistent backup while the service is running, use SQLite's backup command. The sibling `.media` and `.mixes` directories hold disposable playback caches.

Run `mise run test-song-builder` with system Python (3.11 or later), mido, NumPy, SciPy, libfluidsynth3, TimGM6mb, FFmpeg, Node/npm and Chrome. Set `CHROME_BIN` if Chrome is installed elsewhere. The task generates a tempo-changing fixture and stems, starts an isolated SQLite service, and runs the waveform, arrangement, persistence and browser checks. The provisioned `mise run test-song-builder-library` task uses the private MIDI Zone and its desk stems for Blue, Sweet Dreams, Closing Time, Stand by Me (orchestral) and Bellissima. The library benchmark measures six backing passages. For every ranked donor it checks the 125 ms singer limit on the measured bar clock. On densely played passages it compares the ten highest-ranked suggestions’ word and vocal attacks with the best playable results in the whole ranked pool. The audit tries half, normal and double time at five offsets for the winning and named vocal sections. Its report shows the fastest playable rate and the best word coverage with and without the pace limit. It retains the earlier Technologic and Get Low rank goals as historical results. Both goals are currently unmet. The suite renders a solo-mic audition for each of those two vocals on every passage. Add `--audio` to `tests/song_builder_rhythm_library.py` to render the gated Vox and comparison takes to the evidence directory. CI runs the deterministic suite on pull requests and checks the provisioned library weekly and on manual dispatch. The library task also runs `mise run test-song-builder-playback`. It seeds two complete arrangements per example song in a temporary database, opens each in Chromium, switches takes, and checks the mixed audio and all four lyric clocks. To seed a desk’s shared database, run `/usr/bin/python3 scripts/seed-song-builder-examples.py --zone /path/to/midi-zone --db /path/to/versions.sqlite3 --song all --manifest /path/to/examples.json`. Repeating the command reuses identical takes. Failure metrics are written under `build/evidence/song-builder`.

Choose the saved take beside its playlist row on the desk. Opening the recording uses the same immutable version ID, singer parts, lead lyrics and performance knob assignments that Song Builder saved.

In Song Builder, use the **Key** lane on the bar timeline. Click a bar and select a key. It takes effect there until the next key change. Clear the event to reveal the detected key or earlier correction. Drafts store these edits as `keyEvents` with a zero-based `bar` and a `key` such as `Ab major`. **Save version** at the top right freezes the resolved millisecond spans in `keyTimeline`. The desk reads those spans for everyone using the take.

The song page shows lyric sections and the occurrences of each instrumental pattern beneath the preview. Automatic vocal assignments follow these boundaries, usually holding one phrase for four bars or longer. Short hooks require at least two timed sung entrances on the source voice. In audience preview, a returning singer sees the lyrics two bars before the entrance.

Run `scripts/prepare-song-builder --zone /path/to/midi-zone --watch` at low priority to prepare whole-song match rankings and seekable first-play mixes for finished recordings. Results persist in the builder database and its adjacent previews directory. Changed donor recordings are re-ranked on the next pass.

Open **Songs** to choose a recording. On its song page, choose a lyric section or a particular instrument-pattern occurrence to set the working bars. The center list auditions a phrase. **Place** applies it to the selected microphone within that range. Drag a divider to give a panel more room, drag column edges to resize or headers to reorder, and scroll sideways for more columns. Double-click the four lyric windows to preview full screen and press Escape to return. Shared, Duet and Trio reserve one, two or three windows for lead lyrics. The singer editions of “Just Give Me a Reason” share a backing and carry distinct timed sheets for P!nk and Nate Ruess. Saving a version stores the lead layout with the song.

The performance desk loads the saved backing, scored mic parts and lyrics when you select a version in the playlist. The browser’s Synth Vox lets you hear the target pitches and rhythm in advance. The web service and desk can use the same database path on their host.

Run `mise run test-song-builder-desk` for the isolated operator test. It builds the native mixer, opens the GTK picker under Xvfb and drives the mic callback with timed test input. It needs the Linux x86-64 runtime, C++ and Rust build tools, JACK headers, GTK 3 with Python GI and Cairo, Xvfb and xauth. It can fetch the pinned runtime for CI. The installed-library job also sends a recorded *Closing Time* vocal through the same native callback and verifies that the vocoded output is distinct from the source recording.
