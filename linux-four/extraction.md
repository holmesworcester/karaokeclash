# Full recording extraction

Save an `extraction` object in `analysis.json`. Use the exact edition's recording clock, starting at audio sample zero, including silence and pickups. Full, Main and Teaser can have different clocks. The publisher attaches the extraction to Full and projects the additional lyric lanes onto each practice cut.

* `parts` is an object keyed by a stable part ID. Each entry has a `role` and can have a human-readable `label`, a lossless `audio` stem, a single-part `midi`, independent word-timed `rows` in the main lyric format, and a `source` describing how the part was obtained and checked. Media values are filenames in this job. Keep an audio-only or MIDI-only part when that is the available evidence. Put the untouched whole-mix model MIDI in `rawMidi`.
* With the local analysis Python, run `split_dettato.py NATIVE.mid JOB` from the desk’s linux-four tools. Merge its JSON output into the extraction and attach any corresponding stems. It exports each Dettato instrument, consolidates GM drums and keeps the original MIDI. Its generic voice part is an estimate with unresolved singers.
* Keep the complete vocal guide and accompaniment. Use the available local instrument separator on the master and retain bass, guitar, keyboards, other accompaniment, and any other distinguishable parts. Use role `instrument` with a specific label, or `accompaniment` for the whole bed. Keep one `percussion` part with the aligned drum stem and a separate GM percussion MIDI (channel 10). Preserve drum pitches and performed attack times. Keep sweeps and other unpitched effects in the audio.
* Vocal roles are `lead-vocal`, `lead-harmony`, `backing-vocal`, `backing-vocal-loop`, and `mixed-vocals`. Keep each duet lead under its own ID. A lead harmony doubles the lead's words and phrasing in unison or harmony. Set its `follows` to the lead ID for default display grouping and keep its own evidence and timings. Set `separateLyrics` to true to send the part to its own singer lane and exclude it from generated harmonies. An independent chant, response, or ad-lib gets a backing part. Give a recurring sung line that functions as accompaniment its own backing-vocal-loop part and time its words on each occurrence, including overlaps with the lead. In *Stronger* this is the Daft Punk sample. In *Doin’ It Right* it is the recurring vocoder line. An ordinary repeated chorus alone is insufficient evidence for this role.
* Identify the part singing the primary karaoke `rows` in `lyricPart`. Give other singers their own `rows` where the words or timing differ. Keep wordless voices in audio and MIDI. During ambiguous passages retain the combined guide or overlapping estimates and describe uncertainty in `source`. Compare the sung phrase against the separated stem before assigning a singer. Lyrics and pitched notes can have different attacks and releases.
* During Add Song, read the job’s `detected-bars.json` before choosing Main or Teaser. It contains Beat This predictions on the full recording clock. Choose phrase indices on the accepted grid. If you correct the grid, keep the raw measurement and record the full revised array in `analysis.json` as `downbeats`, with the musical evidence in `gridReview`.
* The existing `downbeats` array holds bar boundaries in recording seconds. When individual beats are measured, keep them as `extraction.beats` in recording seconds with a `beatSource`. Keep the model's performed note times. Any quantized score is a derivative.
* `regions` is an ordered list of objects with `kind`, integer `startMs` and exclusive `endMs`. Use `intro`, `verse`, `pre-chorus`, `chorus`, `bridge`, `instrumental`, `outro` or the actual section type. Record each occurrence. The publisher labels successive verses Verse 1, Verse 2, and so on. Keep partial bars and pickups. Check automatic labels against lyric changes, downbeats and changes in arrangement. Include `source` for model estimates or reviewed labels. Leave uncertain spans unlabelled or mark them `unknown`.

### Routing a backing phrase

The live harmonizer and the distinct-vocal split use the same ownership rule for each sung passage. When the backing singer sings the lead's words with the same phrasing, route the measured phrase to `lead-harmony` and set `follows` to that lead's part ID. When the backing singer answers later, even with identical words, or sings an independent line over the lead, route that phrase to the distinct-vocal split. If a singer switches roles between verse and chorus, divide the performances at the change. Each phrase takes one route. Keep uncertain passages in the combined guide for review. Overlap in pitch or time alone cannot establish that the words match.

For example, two overlapping lyric parts can share one recording clock.

```json
{
  "lyricPart": "singer",
  "parts": {
    "singer": {"role": "lead-vocal", "audio": "lead.wav", "midi": "lead.mid"},
    "choir": {"role": "lead-harmony", "follows": "singer", "audio": "choir.flac", "midi": "choir.mid"},
    "sample": {"role": "backing-vocal-loop", "rows": [[["again"], [[1250, 1590]]]], "midi": "sample.mid"},
    "kit": {"role": "percussion", "audio": "drums.wav", "midi": "percussion.mid"}
  },
  "regions": [{"kind": "verse", "startMs": 620, "endMs": 16280}]
}
```

### Reviewed parts

The extractor rewrites `analysis.json`. Keep parts that a person made or checked in `parts/<recording>/parts.json`, beside the `recordings` folder. The desk and Song Builder read them over the automatic parts, and a new extraction leaves them alone.

```json
{
  "sha256": "the sha256 in this recording's source.json",
  "parts": {
    "nate": {"role": "lead-vocal", "label": "Nate Ruess", "rows": [[["I'm"], [[74048, 74213]]]], "audio": "nate.wv"},
    "nate-harmony": {"role": "lead-harmony", "follows": "nate", "phraseSpansMs": [[125860, 126869]], "intervalsMs": [[125860, 126100, [4]]]},
    "robot": {"role": "backing-vocal-loop", "label": "Robot", "rows": [[["Doing"], [[337, 694]]]], "midi": "robot.mid", "audio": "robot.wv"}
  }
}
```

* Times are milliseconds on this recording's clock. Media files sit in the same folder and start at audio sample zero.
* A `lead-harmony` part needs `follows`. Its `intervalsMs` rows hold up to four semitone offsets from that lead. They remain the autoharmony targets for the lead even when another singer takes the part. `lead` means the main singer.
* A part needs `rows` or, for a harmony, `phraseSpansMs` before a singer can take it. It needs `midi` before a vocoder can play it.
* `backing` is optional. It names the accompaniment without this part, for a voice that the separator left in the instruments. `.oke` uses it when somebody sings the part.
* The desk refuses parts whose `sha256` differs from the recording.

`linux-four/copy_song_parts.py` copies the parts of older desk songs. It measures the offset between the two copies first and stops if they disagree.

## Reviewing a possible bridge

1. Map the recurring verse, pre-chorus and chorus passages on the full recording. Use timed lyrics to find repeated phrases and the bar grid to locate their entrances. For an instrumental passage, follow the melody, chords and groove.
2. Audition the passage between its neighbors. A pre-chorus regularly leads from a verse into the hook. A bridge interrupts an established cycle and sets up a return. Compare lead phrasing, harmony, bass movement, drum activity and instrumentation across those transitions. Reused words can serve either function. Position late in the song, unique words or a gap in the vocals alone provide insufficient evidence.
3. Record the supported label for this edition. Keep an uncertain inference marked as estimated. For a MIDI Zone review, store the ordered region list under the edition ID in `midi-zone/section-reviews.json`. Use full-recording milliseconds for the region boundaries. Check that shorter cuts sharing the backing contain only the intersecting regions and retain their occurrence numbers.
4. Audition the loop entrance and exit. The lyric region preserves the sung timing, while the player loops the surrounding measured bars. Check that the pickup is audible and that the loop returns before the next section starts.

In September’s *Cry for You*, the repeated lead-in functions as a pre-chorus after each of the first two verses. Its later return between Chorus 2 and Chorus 3 has sparser bass and drums. The reviewed Bridge 1 lyric region spans 157468–170552 ms. The enclosing eight bars play from 155.935 to 170.704 seconds. The review uses existing transcriptions and listening checks. A dedicated bridge classifier is optional. The automatic lyric fallback can suggest repetitions, while assigning the bridge label here required comparing the surrounding sections.

## Scripted song-analysis environment

The GTK Add Song button and `karaoke-playground-4 --add-song RECORDING` select `dettato-stem-vocals-v1`. Optional custom review uses the same baseline. Full stores this identifier in `extraction.plan`, the native MIDI in `rawMidi` and the vocal-inclusive performance in `arrangementMidi`. A practice cut retains its own projected `all-parts.mid`. All note and word endpoints follow the accepted bar map through cuts and repeats. Word timings and raw MIDI preserve their performed offsets.

The Framework's CPU environment is provisioned under `$KARAOKE_DATA/private`. On another machine use Python 3.12 with CPU PyTorch and torchaudio 2.8, Dettato 2.0.1, Demucs 4.0.1, NumPy, SciPy, ONNX Runtime and num2words. Set `KARAOKE_ANALYSIS_PYTHON` to that environment's Python. `KARAOKE_SONG_MODELS` selects the directory with optional extra Python packages under `packages/` and the torch model cache under `torch/`. Its default is `$KARAOKE_DATA/private/song-analysis`. Demucs uses `htdemucs_6s`; multilingual alignment uses torchaudio's MMS_FA. English alignment uses `scripts/align.py` and `build/models/{align.onnx,vocab.json}` in the local karaoke-is-all-you-need checkout selected by `KARAOKE_SKILL_TOOLS`. Its `scripts/models.py` provisions the alignment weights. The Linux desk installer supplies Basic Pitch, Beat This and the independent Whisper recognizer.

Set `KARAOKE_DETTATO_HOME` to the Dettato installation with its four weight directories under `weights/`: `dettato`, `dettato-evidence`, `dettato-grouper` and `dettato-drums`, each containing `config.json` and `model.safetensors`. The default root is `$KARAOKE_DATA/private/dettato-2.0.1`. On a fresh host also install FFmpeg, Node.js, and yt-dlp for title and video-site imports. The named desk test exercises dispatch, recovery and publication; `mise run test-transcript-audit` exercises unprompted CPU recognition and comparison against deliberately altered lyrics.

Use `mise run test-scripted-add-song` on the provisioned Linux desk for a fresh full-model import with Codex unavailable. The scheduled and manually dispatched installed-library CI job invokes it. The runner uses the private English Firework master and synced sheet, or the paths in `KARAOKE_TEST_RECORDING` and `KARAOKE_TEST_LRC` for an English reference with a sung passage in its opening 38 seconds. The test retains the worker log and counts in `build/evidence/scripted-import/`. Audio and lyrics stay local.


### Section loops and published MIDI

New imports keep one source-clock performance. Its `lyricRegions` preserves each occurrence and its evidence. Edition LRC headings such as `[Verse 2]` and `[Bridge]` take precedence. Without headings, the scripted pass detects recurring runs of whole lyric lines. A unique passage between returning choruses is a bridge candidate when its instrument activity differs from earlier verses. These labels are estimates. Unresolved passages keep a generic label. Per-lane `lyricPatterns` records each repeated phrase and its original word timings. Older rendered cuts project the source occurrences through their cut and repeat maps.

The live desk uses the exported Full song section and lyric section boundaries in `desk-library.json`. It reads the MIDI Zone directory under `$KARAOKE_DATA/tracks/midi-zone` or the directory in `KARAOKE_MIDI_ZONE`. New imports can play their sections directly from their own manifest before a web export.

The MIDI Zone publisher keeps current pipeline arrangements and Dettato editions. An existing song defaults to Dettato with vocals when available. Daft Punk and Kanye West’s *Stronger* retain their earlier choices. Each removed catalog manifest and its content-addressed MIDI assets are saved under `$KARAOKE_DATA/private/midi-zone/arrangement-archive`. The song manifest under `songs/<edition-id>/` maps former cut and arrangement labels to the MIDI files under `assets/`. Pass `--archive PATH` to select another private directory. A MIDI-only entry without an eligible score is kept there until a new score is available.

For an installed library, run the section stage again with `PYTHONPATH=linux-four:$KARAOKE_RUNTIME/linux-four /usr/bin/python3 linux-four/backfill_sections.py "$KARAOKE_DATA/tracks/midi-zone" "$KARAOKE_DATA/private/midi-zone/arrangement-archive"`, followed by `node midi-zone/export-patterns.mjs "$KARAOKE_DATA/tracks/midi-zone"`. This uses the installed words, MIDI and bars, preserves reviewed sections, and refreshes the desk index. Instrumentals without timed words keep Full song available.

### Separate backing MIDI in Song Builder

Choose **Instruments from backing + separate vocals** in the MIDI arrangement menu. The original arrangement remains the default. Dettato reads the vocal-removed backing and any residual track labeled voice is excluded. The playlist version uses its existing isolated-guide transcription. MIDI Zone editions use a separate Basic Pitch pass on the guide, with an empty vocal lane list for instrumentals without a guide. Percussion retains channel 10. A saved version keeps its own notes.

Run the following from the project root with the provisioned Linux analysis environment, FFmpeg, Basic Pitch and the desk runtime. Choose the worker count to fit available RAM and CPU.

```sh
PYTHONPATH="$PWD/linux-four:$KARAOKE_RUNTIME/linux-four" OPENBLAS_NUM_THREADS=1 \
  /usr/bin/python3 linux-four/backing_midi.py --library "$KARAOKE_DATA" --workers 2
```

Each completed backing-only.mid is published atomically beside the backing. Run the command again to pick up missing recordings. Failures return a nonzero exit code. After replacing audio, move its previous backing-only.mid aside and move any affected edition's private/backing-midi/<edition>.json aside before rerunning. The builder can cache song data for up to two minutes.

For a timing check run `/usr/bin/python3 linux-four/midi_edges.py BACKING_AUDIO backing-only.mid` on matching full clocks. Positive values mean MIDI is late. This screens 70–350 ms notes in the C4–B6 range with a 40 ms Hann window every 2 ms. It uses the 35% peak amplitude crossing at the fundamental and omits indistinct edges or ones moving over 36 ms between the 20% and 50% thresholds. Dense chords, overtones and doubled parts can mask a note. Treat the results as candidates for review. Soundfont release tails, Hold, glide and gate sustain are separate playback effects.

### Sheet music lookup and harmonic verification

During both scripted Add Song (`scripted_song.py`) and batch extraction (`playlist_extraction.py`), `sheet_music.ingest_sheet_music` checks for sheet music and audits Dettato's accompaniment MIDI against `backing.wav`:

1. **Companion sidecars & local shelf:** Looks beside the input recording and in `$KARAOKE_SHEET_MUSIC_DIR` (default `$KARAOKE_DATA/private/sheet-music/`) for `.mxl`, `.musicxml`, `.xml`, `.mid`, `.midi`, `.chords.json`, `.chords.txt`, `.cho`, or `.chordpro`.
2. **Offline chord corpora (ChoCo + Hooktheory):** If no local sidecar/shelf score verifies, queries `$KARAOKE_CHORD_CORPORA_DB` (default `$KARAOKE_DATA/private/sheet-music/chord-corpora.sqlite3`, built by `scripts/install-chord-corpora` with ~46k ChoCo v1.0.0 + Hooktheory entries) and audio-verifies candidate progressions against `backing.wav` (timed alignment via `midi_reference.align` or 12-transposition sliding bar-chroma verification).
3. **Audio verification:** MusicXML and MIDI scores are aligned to `backing.wav` via `midi_reference.align` and accepted only when chroma correlation clears `0.42` (saved to `sheet-music-aligned.mid`). Chord sheets are tested across all 12 transpositions against bar chroma and accepted when correlation clears `0.62` with ≥75% bar agreement (saved to `sheet-music-chords.json`).
4. **Public metadata reference:** When online (not `KARAOKE_SHEET_MUSIC_OFFLINE=1` or `KARAOKE_LYRICS_OFFLINE=1`), queries Songsterr's public REST API for matching canonical instrumentation and chord availability, recording the reference in `sheet-music.json`.
5. **Dettato dissonance audit:** Screens every polyphonic non-drum track for simultaneous minor-2nd crunches and wide octave-scream outliers; flagged tracks get audio-cleaned score JSONs under `cleaned-scores/` while leaving `dettato-raw.mid` untouched.

