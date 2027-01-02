# Agent Brief — Option A: Per-Track 2D Song Wavetable + Transient Bank (DWTS / PolyDDSP)

## Mission
Build and verify a standalone prototype in `/mnt/storage/holmes-wt/karaokeclash/prototypes/track-2d-wavetable/` that **keeps per-instrument MIDI tracks** (so you can solo/mute/re-voice individual instruments and transpose cleanly), but **sacrifices reverse-engineering a classic hardware saw/pulse/DX7 oscillator recipe** in favor of **fitting a high-expressivity, song-specific 2D wavetable + stereo attack-transient bank per track** routed through meaningful musical synth knobs!

## Why This Approach Exists
In our pure-synth `synth-match-v3` experiments:
- The **macro synth knobs** (4-pole causal resonant ladder cutoff/Q, FM depth, stereo unison, sidechain pump, tempo delay, reverb, envelope) feel genuinely musical and fun to tweak.
- However, forcing 5 basic oscillators (`saw/pulse/sub/fm/tiny-wt`) to recreate complex studio-mastered multi-layered patches from scratch created a **fidelity ceiling** (averaging oscillators into gray mud, collapsing unison width, failing when one MIDI track contains dark bass notes on `C2` and bright lead notes on `Eb3`).
- Option A solves the timbre ceiling by letting each MIDI track learn a **rich 2D song-specific wavetable** (harmonic evolution from attack → body → sustain, PLUS register zones so low vs. high notes can have distinct spectra!) and a **stereo filtered noise/click transient bank**, while feeding that rich sound source through the exact same meaningful synth FX & modulation rack!

## Explicit Scope & Isolation Rules
- **Work ONLY in:**
  - Code: `/mnt/storage/holmes-wt/karaokeclash/prototypes/track-2d-wavetable/`
  - Rendered audio + Tailscale HTML: `/mnt/storage/holmes-karaoke/tracks/track-2d-wavetable/`
- **DO NOT touch:**
  - `/mnt/storage/holmes-wt/karaokeclash/prototypes/synth-match/`
  - `/mnt/storage/holmes-wt/karaokeclash/prototypes/synth-match-v3/`
  - `/mnt/storage/holmes-wt/karaokeclash/prototypes/whole-song-wavetable/`
  - Any git-tracked files in `/mnt/storage/holmes-wt/karaokeclash` (keep untracked).
- **You MAY import or copy read-only helpers** from `/mnt/storage/holmes-wt/karaokeclash/prototypes/synth-match-v3/` (`hit_snap.py` for classical onset snapping, vocal-bleed gate, and drum-stem BPM estimation; causal bilinear OLA ladder filter; review page styling).
- **Non-Goals:**
  - Do NOT waste optimization cycles trying to identify which classic synth family (`saw` vs `pulse` vs `DX7`) produced the song — the learned 2D wavetable dictionary IS the oscillator!
  - Never improvise drumbeats — always preserve each song's exact original drum stem.

## Literature Foundations
- **Shan, Hantrakul, Chen, Avent, & Trevelyan (ByteDance / UNC, ICASSP 2022)** — *"Differentiable Wavetable Synthesis (DWTS)"*: replaces/augments additive banks with a **compact learnable dictionary of `M` single-period wavetables** (`M = 8..16`) blended via time-varying attention weights, with frequency-dependent anti-aliasing. Fits complex real-world timbres in **one-shot from ~4 seconds of audio** with clean pitch transposition and fast rendering.
- **Engel et al. (Google Magenta, ICLR 2020)** — *"DDSP: Differentiable Digital Signal Processing"*: harmonic oscillator + filtered noise synthesis trained end-to-end with multi-scale spectral loss.
- **Baker, Climent, & Chen (CMMR 2023)** — *"PolyDDSP: A Lightweight and Polyphonic Differentiable Digital Signal Processing Library"*: extends DDSP/wavetable synthesis to polyphonic multi-voice MIDI/pitch-tracked music.

## Core Architecture to Build (First Stab Design)
1. **Per-Track Differentiable 2D Wavetable Bank (`TrackWavetableSynth`, GPU PyTorch):**
   - **Dictionary of `M = 8` anti-aliased stereo wavetables** parameterized directly in the **Fourier harmonic domain** (`H = 48` harmonics with per-harmonic amplitude AND stereo phase/L-R offset, strictly bandlimited to `< 0.47 * sr` per note pitch so zero aliasing ever occurs!).
   - **2D Interpolation Coordinates (Why "2D" Matters!):**
     - **Axis 1 — Note-Age Envelope Morph (`0 ms → 25 ms → 120 ms → sustain`):** smoothly morphs across wavetable slices from bright/metallic/plucky attack into warm sustain!
     - **Axis 2 — Pitch Register Morph (`low < 130 Hz` ↔ `mid` ↔ `high > 400 Hz`):** solves the *Sweet Dreams* trap automatically — low bass notes (`C2`) read a dark fat bass wavetable while high lead notes (`Eb3/C4`) in the *same* MIDI track read a snarling bright lead wavetable!
   - **Per-Note Stereo Unison & Chorus (`unison_voices=3..5`, learnable `detune_cents`, `stereo_spread`)** applied cleanly across the wavetable output so wide EDM/80s chords stay genuinely wide (matching real `Side/Mid` ratio `0.29–0.41`!).
   - **Dedicated Per-Note Stereo Attack-Transient / Filtered-Noise Bank (`5–45 ms`):**
     - Learnable 16-band filtered stereo noise burst shaped by fast attack-decay envelope (`tau in [4, 45] ms`) + optional micro pitch-drop transient — captures glassy EDM pluck clicks, DX7 tine hammer clicks, and acoustic pick noise that pure harmonics miss!
   - **Meaningful Macro Tweak Rack on Top (Frozen at Neutral or Fitted Smoothly):**
     - Exact bilinear causal zero-padded OLA 4-pole resonant ladder LP + HP (`fc`, `res`, beat-synced automation curves), saturation drive, kick-locked sidechain ducker, tempo-synced ping-pong delay, and lush stereo hall reverb (`up to 3.2 s`).
     - At fitted neutral (`tweak = 0`), the learned 2D wavetables + transient bank + FX match the original recording closely; when the user turns **Cutoff, Resonance, Acid 303, DX7 FM-post-mod, Unison Detune, Pluck/Pad Envelope, or Sidechain Pump**, the real song's instruments respond cleanly and musically!
2. **Perceptual Loss That Rewards Wide, Crisp Timbres (Not Gray Mud!):**
   - **Do NOT rely solely on narrowband bin-wise L1 STFT** (which crushed `unison_mix` to `7%` in v3!).
   - Combine:
     - **Dominant 64-band differentiable Mel-spectrogram magnitude + log-magnitude loss** (averages narrowband unison beating so lush wide stereo wavetables & reverb tails win!).
     - **Explicit Mid + Side Mel-band stereo width loss** (so wide stereo tracks actually achieve original `Side/Mid` width!).
     - **Dedicated Attack-window (`0–40 ms` post-onset) + 5 ms sub-band RMS envelope loss** (so plucks and transients stay razor-sharp).
     - **Vocal-less frame + 2D TF vocal bleed mask** (reusing the verified v3 strategy) + **Cauchy/robust downweighting** of outlier dirty/unexplained frames.
   - *(Optional bonus)* Anchor-note micro-alignment: align verified notes to local audio peaks (`±20 ms`) and give extra weight to clean, high-harmonic-purity solo frames!

## Environment & Disk Rules
- **GPU Python venv (AMD Radeon 8060S `gfx1151`):** `/mnt/storage/holmes-wt/venv-rocm-gfx1151/bin/python`
- Set `TMPDIR=/mnt/storage/holmes-tmp`. Check `df -h / /mnt/storage` before big runs; never write build/cache artifacts to `~/.cache`.

## Benchmark Clips to Fit, Compare Against v3, and Verify
Run on the exact same clips as `synth-match-v3` (and automatically pull `v3` renders from `/mnt/storage/holmes-karaoke/tracks/synth-match-v3/<clip>/` for same-playhead **Original vs v3 vs Option A (2D Wavetable)** A/B!):
1. `we-found-love-intro` (`0–28s`, Rihanna & Calvin Harris — *We Found Love*)
2. `we-found-love-build-drop` (`48–84s`, *We Found Love* build + sidechained drop)
3. `sweet-dreams-intro` (`0–32s`, Eurythmics — *Sweet Dreams* — key test of 2D register morph on `C2` bass vs `Eb3` lead!)
4. `let-us-dance-dx7` (`6–42s`, Beverly Glenn-Copeland — *Let Us Dance* — key test of 2D attack→sustain morph for 1986 DX7 tine/kalimba!)
5. *(Bonus organic timbre test)* `no-scrubs-pluck` (`0–32s`, TLC — *No Scrubs* — acoustic guitar/harpsichord pluck where classic saw/pulse fails!)

## Deliverables & Acceptance Criteria
1. **Realistic Unit Tests (`test_track_2d_wavetable.py`)** — all passing on GPU:
   - **Register-split recovery test:** Synthetic 1-track MIDI with dark bass on `C2` (`H2=-18 dB`) and bright snarling lead on `Eb3` (`H2=+3 dB`) → verify the 2D wavetable recovers both registers simultaneously (`< 2.5 dB` harmonic error on both)!
   - **Attack-to-sustain morph + transient click recovery test:** Synthetic glassy pluck (sharp `15 ms` high-freq noise/tine burst + warm body) → verify Mel + Attack-window loss recovers both attack brightness and sustain warmth cleanly.
   - **Anti-aliasing & wide stereo unison test:** Verify high notes (`MIDI 90+`) stay strictly alias-free and wide supersaw targets preserve real `Side/Mid` width under Mel-band loss (no collapse to mono!).
   - **JSON/checkpoint round-trip test:** Verify saving and reloading fitted 2D wavetables + FX parameters reproduces the rendered audio (`rel_err < 1%`) and supports remix/tweak presets cleanly.
2. **Fitting + Remix Pipeline (`fit_wavetable.py`, `render_remixes.py`, `run_experiments.py`)**:
   - Fit each clip in **~2–5 min on Radeon 8060S GPU**.
   - Render 5+ remix presets per clip (`dx7_fm`, `acid_303`, `juno_84`, `mega_build`, `heavy_pump`) proving that the fitted 2D wavetable tracks remain richly tweakable AND allow soloing/muting individual instruments!
3. **Live Tailscale A/B Review Page (`build_review_page.py` -> `/mnt/storage/holmes-karaoke/tracks/track-2d-wavetable/index.html`)**:
   - Served at `https://desktop.example.ts.net:8444/karaoke/tracks/track-2d-wavetable/` (verify `HTTP/2 200` via `curl -fsSI`).
   - Same-playhead switching: **Original vs Synth-Match v3 vs Option A (2D Wavetable)** (Synths-Only, +Drums, +Vocals, Residual, Per-Track Solos) + 5 Remixes + Live WebAudio Playground.
4. **Direct Listening Verification:** Listen directly (`read_file`) to `orig_melodic`, `v3`, and `Option A` on all benchmark clips and report honestly whether the 2D wavetable closes the subjective gap against Original while keeping meaningful per-track tweakability.
