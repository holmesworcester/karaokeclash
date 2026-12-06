# Full recording extraction

Save an `extraction` object in `analysis.json`. Use the exact edition's recording clock, starting at audio sample zero, including silence and pickups. Full, Main and Teaser can have different clocks. The publisher attaches the extraction to Full and projects the additional lyric lanes onto each practice cut.

* `parts` is an object keyed by a stable part ID. Each entry has a `role` and can have a human-readable `label`, a lossless `audio` stem, a single-part `midi`, independent word-timed `rows` in the main lyric format, and a `source` describing how the part was obtained and checked. Media values are filenames in this job. Keep an audio-only or MIDI-only part when that is the available evidence. Put the untouched whole-mix model MIDI in `rawMidi`.
* With the local analysis Python, run `split_dettato.py NATIVE.mid JOB` from the desk’s linux-four tools. Merge its JSON output into the extraction and attach any corresponding stems. It exports each Dettato instrument, consolidates GM drums and keeps the original MIDI. Its generic voice part is an estimate with unresolved singers.
* Keep the complete vocal guide and accompaniment. Use the available local instrument separator on the master and retain bass, guitar, keyboards, other accompaniment, and any other distinguishable parts. Use role `instrument` with a specific label, or `accompaniment` for the whole bed. Keep one `percussion` part with the aligned drum stem and a separate GM percussion MIDI (channel 10). Preserve drum pitches and performed attack times. Keep sweeps and other unpitched effects in the audio.
* Vocal roles are `lead-vocal`, `lead-harmony`, `backing-vocal`, `backing-vocal-loop`, and `mixed-vocals`. Keep each duet lead under its own ID. A lead harmony doubles the lead's words and phrasing in unison or harmony. Set its `follows` to the lead ID for default display grouping and keep its own evidence and timings. Set its optional `separateLyrics` flag to true when that harmony should have its own visible words. An independent chant, response, or ad-lib gets a backing part. Give a recurring sung line that functions as accompaniment its own backing-vocal-loop part and time its words on each occurrence, including overlaps with the lead. In *Stronger* this is the Daft Punk sample. In *Doin’ It Right* it is the recurring vocoder line. An ordinary repeated chorus alone is insufficient evidence for this role.
* Identify the part singing the primary karaoke `rows` in `lyricPart`. Give other singers their own `rows` where the words or timing differ. Keep wordless voices in audio and MIDI. During ambiguous passages retain the combined guide or overlapping estimates and describe uncertainty in `source`. Compare the sung phrase against the separated stem before assigning a singer. Lyrics and pitched notes can have different attacks and releases.
* The existing `downbeats` array holds bar boundaries in recording seconds. When individual beats are measured, keep them as `extraction.beats` in recording seconds with a `beatSource`. Keep the model's performed note times. Any quantized score is a derivative.
* `regions` is an ordered list of objects with `kind`, integer `startMs` and exclusive `endMs`. Use `intro`, `verse`, `pre-chorus`, `chorus`, `bridge`, `instrumental`, `outro` or the actual section type. Record each occurrence. The publisher labels successive verses Verse 1, Verse 2, and so on. Keep partial bars and pickups. Check automatic labels against lyric changes, downbeats and changes in arrangement. Include `source` for model estimates or reviewed labels. Leave uncertain spans unlabelled or mark them `unknown`.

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
