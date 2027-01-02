# Agent Brief — Option B: Whole-Song Wavetable / Harmonic+Residual Resynthesis (No MIDI)

## Mission
Build and verify a standalone prototype in `/mnt/storage/holmes-wt/karaokeclash/prototypes/whole-song-wavetable/` that **sacrifices MIDI transcription and per-instrument extraction** in exchange for:
1. **Near-transparent studio fidelity at neutral (`tweak = 0`)** on any karaoke backing track (`orig_melodic = backing - drums`).
2. **Genuinely musical, synth-level transformations** (DX7 FM phase modulation, 7-voice supersaw unison, Acid 303 causal resonant ladder, Juno hollow square + sub, razor staccato pluck, ambient cathedral pad) operating **directly on the tracked partial wavetable + residual representation** — not just post-FX EQ/reverb on raw audio.

## Explicit Scope & Isolation Rules
- **Work ONLY in:**
  - Code: `/mnt/storage/holmes-wt/karaokeclash/prototypes/whole-song-wavetable/`
  - Rendered audio + Tailscale HTML: `/mnt/storage/holmes-karaoke/tracks/whole-song-wavetable/`
- **DO NOT touch:**
  - `/mnt/storage/holmes-wt/karaokeclash/prototypes/synth-match/`
  - `/mnt/storage/holmes-wt/karaokeclash/prototypes/synth-match-v3/`
  - `/mnt/storage/holmes-wt/karaokeclash/prototypes/track-2d-wavetable/`
  - Any git-tracked files in `/mnt/storage/holmes-wt/karaokeclash` (keep this prototype completely untracked).
- **Non-Goals:**
  - Do NOT load `backing-only.mid` or Dettato MIDI.
  - Do NOT try to guess per-instrument saw/pulse/FM presets or separate overlapping instruments beyond frequency bands or optional Demucs stems.
  - Never improvise drumbeats — always preserve each song's exact original drum stem (`drums.wv` / `drums.wav`).

## Literature Foundations
- **McAulay & Quatieri (1986)** — *"Speech Analysis/Synthesis Based on a Sinusoidal Representation"* (IEEE TASSP): STFT spectral peak picking, parabolic frequency refinement, birth/death partial tracking, and cubic-phase interpolation for click-free exact phase matching.
- **Serra (1989) & Serra & Smith (1990)** — *"Spectral Modeling Synthesis (SMS): A Sound Analysis/Synthesis System Based on a Deterministic plus Stochastic Decomposition"* (Stanford Ph.D. / Computer Music Journal): splits complex audio into tracked sinusoidal partials + exact stochastic/transient residual (`r(t) = x(t) - s(t)`).
- **Serra & Bonada (1998)** — *"Sound Transformations Based on the SMS High Level Attributes"*: musical timbre/envelope/pitch transformations directly on the sinusoidal + residual plane.
- **Klingbeil (2009)** — *SPEAR (Sinusoidal Partial Editing Analysis and Resynthesis)*: polyphonic MQ partial analysis/resynthesis.

## Starter Code Already Scaffolded
Two GPU-accelerated PyTorch modules are already drafted in this folder as a first stab — audit, test, refine, and complete them:
1. `analyzer.py`:
   - `load_audio_stereo(...)` (`sr=44100`)
   - `analyze_whole_song(...)`: 2-pass stereo GPU peak detection (`n_fft=2048, hop=256`, exact fractional-frequency DTFT for exact amplitude/phase), McAulay-Quatieri slot-reusing partial linker, vectorized GPU MQ cubic-phase neutral synthesis (`s_neutral`), exact sample-domain residual (`r = x - s_neutral`), melodic onset-flux envelopes (`onset_fast`, `onset_med`, `onset_peaks_s`), and drum-stem BPM + kick envelope extraction.
2. `synth_engine.py`:
   - `SynthKnobs` dataclass with exact neutral identity fast-path (`is_neutral() -> tonal_neutral + residual`).
   - Partial-level oscillator transforms directly on tracked partials: onset-enveloped **DX7 FM phase modulation** (`fm_index`, `fm_env_index`, `fm_ratio` with Nyquist rolloff), **multi-voice stereo supersaw detuned unison** (bass-tapered below `145 Hz` so low-end stays tight mono), **phase-locked odd/even harmonics, sub-octave (`0.5×`) & shimmer octave (`2×`)**, **partial-trajectory pad smearing** (`env_smear`, zero phase-vocoder metallic artifacts!), and **pitch shift**.
   - Post-partial **staccato onset pluck gate**, **analog drive**, exact **bilinear causal zero-padded OLA 4-pole resonant ladder LP + 2-pole HP** (with onset-env + beat-synced LFO), **tempo-synced ping-pong delay**, **dual-band pre-delayed stereo hall reverb**, **kick-locked sidechain ducker**, and **stereo width + RMS loudness matching**.
   - `get_showcase_presets()`: 6 presets (`dx7_fm`, `acid_303`, `trance_supersaw`, `juno_84`, `razor_pluck`, `ambient_pad`).

## Critical Quality Check ("No Cheating on Tonal Capture")
Because `s_neutral + r == x` mathematically even if `s_neutral = 0`, you MUST verify and optimize **genuine tonal capture**:
- Measure and report `tonal_capture_pct = 100 * (1 - ||x - s_neutral||^2 / ||x||^2)` on every song!
- Target **`>= 70–85%` tonal energy capture** on real synth/pop songs (if pass 1+2 falls short on dense chords, tune `pass_peaks`, `n_fft`/multi-res low+high passes, or tracking tolerance — and keep `tonal_only.mp3` exposed on the review page so a listener can verify pure partial quality directly!).
- Listen directly (`read_file` on rendered `.mp3`/`.wav`) to `orig_melodic`, `tonal_only`, `residual_only`, and all 6 presets (`_melodic` and `_full`) to catch any buzzing, aliasing, clickiness, phase cancellations, or overly harsh/quiet presets, and iterate until they genuinely sound awesome!

## Environment & Disk Rules
- **GPU Python venv (AMD Radeon 8060S `gfx1151`):** `/mnt/storage/holmes-wt/venv-rocm-gfx1151/bin/python`
- Set `TMPDIR=/mnt/storage/holmes-tmp`. Never write large files or caches to `/` or `~/.cache`.

## Benchmark Clips to Render & Verify
Use the exact clips from `/mnt/storage/holmes-karaoke/Karaoke/Songs` (for direct A/B against `synth-match-v3`):
1. `we-found-love-intro`: `Rihanna & Calvin Harris — We Found Love` (`t0=0.0, dur=28.0`, `backing.wv`, `drums.wv`, `mdx-karaoke2-.../lead.flac`)
2. `we-found-love-build-drop`: same song (`t0=48.0, dur=36.0`)
3. `sweet-dreams-intro`: `Eurythmics — Sweet Dreams` (`t0=0.0, dur=32.0`, `backing.wav`, `drums.wav`, `cuts/1/Sweet Dreams - Guide.m4a`, `vocal_gain=2.2`)
4. `let-us-dance-dx7`: `Beverly Glenn-Copeland — Let Us Dance` (`t0=6.0, dur=36.0`, `backing.wv`, `drums.wv`, `guide.wv`)
5. *(Bonus non-synth stress test)* `no-scrubs-pluck`: `TLC — No Scrubs` (`t0=0.0, dur=32.0`, `backing.wv`, `drums.wv`, `guide.wv` — organic harpsichord/acoustic guitar!)

## Deliverables & Acceptance Criteria
1. **Realistic Unit Tests (`test_whole_song_wavetable.py`)** — all passing on Radeon 8060S GPU:
   - Synthetic stereo vibrato chord + attack noise: verify `tonal_capture_pct > 90%`, neutral `SNR > 80 dB`, pure `tonal_only` matches clean chord (`SNR > 25 dB`), and zero hop-boundary click spikes.
   - DX7 FM test: verify Bessel FM sidebands appear cleanly without near-Nyquist aliasing.
   - Supersaw unison test: verify `Side/Mid` stereo width rises markedly above `300 Hz` while `< 120 Hz` stays tight mono.
   - Causal 4-pole ladder test: verify zero pre-ringing and sharp resonant peak at `44.1 kHz`.
   - Pluck vs Pad-Smear test: verify measurable opposite shifts in sustain-to-peak energy ratio.
2. **Batch Runner (`run_demo.py`)** rendering all clips + `result.json` metrics (`tonal_capture_pct`, `neutral_snr_db`, `bpm`, per-preset stereo/spectral stats) + zero-delay PCM WAVs (`tonal_only.wav`, `residual_only.wav`, `drums_only.wav`, `vocal_only.wav`).
3. **Interactive Tailscale Review Page (`build_review_page.py` -> `/mnt/storage/holmes-karaoke/tracks/whole-song-wavetable/index.html`)**:
   - Served at `https://desktop.example.ts.net:8444/karaoke/tracks/whole-song-wavetable/` (verify `HTTP/2 200` via `curl -fsSI`).
   - Same-playhead A/B switching across: **Original**, **Neutral Resynth**, **Pure Tonal Wavetable Only**, **Residual Only**, and all **6 Synth Worlds** (both Synths-Only and Full Mix with Original Drums + Vocals).
   - Live browser WebAudio playground letting the user crossfade Tonal/Residual, sweep LP/HP resonance, toggle delay/reverb/pump, and mix drums/vocals live!
4. **Direct Listening Verification:** Listen to the rendered clips directly before reporting back, and report concrete findings on where Option B excels vs. where it still shows artifacts or limitations.
