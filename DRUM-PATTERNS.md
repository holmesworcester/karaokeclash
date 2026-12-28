# Drum Pattern Rule

Do **not** improvise drumbeats.

Whenever replacing, layering, or synthesizing drums for a karaoke arrangement, transition, or drum-kit demo:

1. **Copy an existing drum pattern from a known song**—either the target song itself (reproducing its exact kick/snare/hat hits) or an explicitly chosen reference track—**exactly or almost exactly**.
2. **Never invent ad-hoc fills, stray ghost hits, or freehand drum grooves.** If a beat change or genre flip is needed (e.g., a Liquid DnB drop or an 80s 707 swap), transcribe and reproduce the concrete beat pattern from a named reference recording rather than improvising one.
3. **Verify exact hit fidelity against the source:** Compare the reproduced drum track side-by-side (separate A/B tracks) against the original drum stem (`drums.wv`) to confirm zero stray snares, zero invented offbeat kicks, and tight leading-edge phase alignment.

## Studio Merge Drums & Drum Moods (Live Desk + `.oke`)

In the live desk, **Studio Drums** lives on the **Backing** track device chain (`Filter · EQ Three · Studio Drums · Ceiling`). It reproduces only the active song's verified exact Kick/Snare hits (never improvised beats) and lets you blend drum-machine punch with the original track's organic >150 Hz cymbals, percussion, and room air.

### Curated Drum Moods

| Mood (`drums.mood`) | Desk Label | Kit | Kick | Snare | Orig >150 | Snare Gate | Bus Glue | Best For |
|---|---|---|---:|---:|---:|---:|---:|---|
| `studio` | Studio | TR-707 | 85% | 68% | 90% | 25% | 30% | Transparent balanced Studio Merge default |
| `dark-80s` | 80s Dark | TR-707 | 100% | 85% | 85% | 60% | 40% | *Sweet Dreams*, *Blue Monday* — dry 707 + 80s gated snare |
| `club-909` | Club 909 | TR-909 | 115% | 90% | 90% | 20% | 55% | *Can't Get You Out of My Head*, *We Found Love* — four-on-the-floor knock |
| `hiphop-808` | 808 Boom | TR-808 | 120% | 80% | 80% | 10% | 45% | *Stronger*, *Doin' It Right* — deep 808 sub-boom + crisp dry snare |
| `stark` | Stark Machine | TR-707 | 105% | 90% | 0% | 15% | 25% | Spacious, stark drum-machine-only karaoke room |
| `arena` | Arena Gate | TR-909 | 110% | 105% | 95% | 85% | 70% | *Bitter Sweet Symphony*, *Two Weeks* — wide gated finale lift |

### `.oke` Syntax (Song Start + Bar/Lyric Cues + `bounce-oke`)

```oke
A leads SweetDreams.full
  drums.mood = dark-80s
  drums.gate = 70%          // Override any single dial on top of a mood
  at bar 17
    drums.mood = club-909   // Switch moods mid-song on a bar or lyric cue
  at bar 33
    drums.mood = stark      // Drop original drum bed to 0% for a stark break
  at bar 41
    drums.studio = off      // Bypass Studio Merge (bit-exact original backing)
```

Supported keys inside `A leads ...` (and under `at bar N` / `at "words"` / `after "words"`):
- `drums.mood = studio | dark-80s | club-909 | hiphop-808 | stark | arena` (auto-enables Studio Drums; sets Kit + all 15 knobs)
- `drums.studio = on | off`
- `drums.kit = 707 | 909 | 808` (also accepts `tr-707`, `tr-909`, `tr-808`; auto-enables Studio Drums)
- **Kick:** `drums.kick = 0%..150% | off`, `drums.kick.tune = -7 st..+7 st`, `drums.kick.decay = 0%..100%`, `drums.kick.attack = 0%..100%`
- **Snare:** `drums.snare = 0%..150% | off`, `drums.snare.tune = -7 st..+7 st`, `drums.snare.snappy = 0%..100%`, `drums.snare.decay = 0%..100%`
- **Hats (CH/OH with authentic 4 ms choke):** `drums.hat = 0%..150% | off`, `drums.hat.tone = 0%..100%`, `drums.hat.decay = 0%..100%`, `drums.hat.metal = 0%..100%`
- **Bus / Studio Merge:** `drums.orig = 0%..100% | off`, `drums.gate = 0%..100% | off`, `drums.glue = 0%..100% | off`
