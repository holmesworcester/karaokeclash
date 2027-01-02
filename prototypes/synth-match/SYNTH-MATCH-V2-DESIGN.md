# Synth-Match v2 Design: High-Fidelity Tweakable Karaoke Synthesis

> **Status:** Updated design spec for v2 implementation (separate work session).  
> **Codebase:** `/mnt/storage/holmes-wt/karaokeclash/prototypes/synth-match/`  
> **v1 Review Page:** `https://desktop.example.ts.net:8444/karaoke/tracks/synth-match/`  
> **Python Env:** `/mnt/storage/holmes-karaoke/private/voice-transform/env/bin/python` (`torch 2.8.0+cpu`, 32-thread Strix Halo CPU; run with `SYNTH_THREADS=10 OMP_NUM_THREADS=10` when parallelizing).

---

## 1. Context, v1 Baseline & Quantitative Residual Diagnosis

### v1 Loss Plateaus (`orig_melodic` vs `rebuilt_melodic`)
| Clip | v1 Init Loss | v1 Final Loss | Step 99→End Delta | Centroid `r` |
|---|---:|---:|---:|---:|
| `sweet-dreams-intro` (`0–32s`) | `1.7636` | `1.1353` | `1.1385 → 1.1353` | `0.906` |
| `sweet-dreams-break` (`88–124s`) | `1.8509` | `1.2057` | `1.2078 → 1.2057` | `0.950` |
| `we-found-love-intro` (`0–28s`) | `1.8357` | `1.1236` | `1.1267 → 1.1236` | `0.671` |
| `we-found-love-build-drop` (`48–84s`) | `1.7946` | `1.2542` | `1.2601 → 1.2542` | `0.915` |

### Quantitative 4-Bucket Residual Breakdown on v1 Clips (`n_fft=1024`, normalized STFT)
Running our residual diagnostic against v1 renders reveals **where** the remaining error actually lives:

| Clip | On-Comb Error Share | Vocal-less SC vs Vocal SC | Freq-Band SC (`<250` / `250–2.5k` / `>2.5k`) | 5 ms Env L1 (`Low` / `Mid` / `High`) |
|---|---:|---:|---|---|
| `sweet-dreams-intro` | `91.3%` | `0.522` vs `0.473` | `0.495` / `0.497` / **`0.640`** | **`0.445`** / `0.301` / `0.348` |
| `sweet-dreams-break` | `95.8%` | `0.560` vs `0.531` | `0.515` / `0.526` / **`0.676`** | **`0.434`** / `0.280` / `0.370` |
| `we-found-love-intro` | `91.0%` | `0.495` vs **`0.592`** (+20%) | **`0.593`** / `0.512` / **`0.655`** | **`0.508`** / `0.298` / `0.301` |
| `we-found-love-build-drop` | `91.6%` | `0.616` vs **`0.680`** (+10%) | `0.531` / `0.628` / **`0.694`** | **`0.448`** / **`0.392`** / **`0.455`** |

Three clear empirical conclusions:
1. **High-frequency shimmer & transient envelopes are the biggest Axis-2 bottleneck:** `>2.5 kHz` spectral error (`0.64–0.69`) and fast 5 ms low/high RMS envelope error (`0.43–0.51`, peaking across all 3 bands on `we-found-love-build-drop`) directly quantify the smeared post-mix filter, missing kick sidechain pumping, narrow 3-voice unison, and missing bright stereo delay.
2. **Vocals degrade synth fit by +10% to +20% on dense pop/EDM mixes** (*We Found Love* intro `0.495 → 0.592`, build/drop `0.616 → 0.680`), amplified by vocal-bleed notes (`electric guitar` playing Rihanna's vocal melody from `0:08.3`).
3. **Axis 1 vs Axis 2 separation:**
   - **Axis 1 (Upstream MIDI / Non-Note Events — §7, separate workstream):** Continuous pitch risers & noise sweeps (*We Found Love* build `0:05–0:19`), missing `synth strings` MIDI (*Sweet Dreams* break `0:15–0:28`), merged drop chords+lead (`590` notes on one track), and upstream vocal-bleed transcription.
   - **Axis 2 (Scope of v2):** Synth/FX expressivity, vocal-mud defense in our pipeline, DSP/loss/gradient trap fixes, and escaping local basins.

---

## 2. Core Principle: Karaoke Tweakability Over 6-Octave Generality

Because karaoke modification stays within **one song** (0 to ±3–4 semitones key shift) and prioritizes **faithful baseline + dramatic musical tweakability** over a general-purpose 6-octave sampler preset:

1. **Register-matched shaping is a feature, not overfitting.** Pairing musical synth primitives with a **lightly regularized 16-harmonic wavetable** and a **smooth fixed-Hz zero-mean/zero-tilt body EQ** pushes the neutral patch much closer to the record while still transposing cleanly by ±4 semitones (oscillators shift with pitch; body EQ & filters stay anchored in Hz—no chipmunk shift).
2. **Note-level micro-refinement is safe.** Small bounded per-note gate/duration trims and velocity deltas fix Dettato note-off overshoot without warping the global ADSR.
3. **Hierarchy & stage-locking protect tweakability.** Core tweakable primitives (per-voice ladder filter, supersaw, dual-timescale FM, kick sidechain, delay, chorus, reverb) are fit *first* so EQ, wavetable, or reverb never cannibalize filter cutoff or `amp_release`.

---

## 3. Critical Optimization & DSP Traps (Audited from v1 Code)

Every item below was verified in `super_synth.py`, `loss.py`, `fit_song.py`, or local library scans and **must** be addressed in v2:

| # | Trap | Where / Why It Bites | Required v2 Guardrail |
|---|---|---|---|
| 1 | **100,000-rad Phase Washboard** | `super_synth.py` integrates `base_phase` across the entire 36 s clip (`~10⁵ rad`, cast to `float32`) and multiplies by `det_up` / `pitch_mult`; combined with PolyBLEP's `-2/dt` edge slope (`~480`), gradients wrt `unison_detune` & `fine_cents` hit millions and oscillate thousands of times per cent. Same washboard hits `chorus_rate` over 36 s. | Reset oscillator phase **per note** (`2π·f·note_age + phi_0[note_idx, k]`) with deterministic per-note random initial phases `phi_0` (prevents 7-voice laser clicks). Screen `unison_detune` and `chorus_rate` coarsely in basin search and clamp gradient steps. |
| 2 | **`n_fft=256` Filter Bin Quantization & Time-Aliasing** | Running per-voice LP at `n_fft=256` (`24 kHz`) gives `Δf = 93.75 Hz` (0 bins under 94 Hz, 3 bins under 300 Hz!) and wraps 40–80 ms resonant tails around a 10.7 ms frame. Real `|H(jw)|` also pre-rings backward before attacks. | Use **Causal Zero-Padded Overlap-Add (`win=256, hop=64, n_fft=1024`)** with the **complex causal** ladder transfer function $H(j\omega) = \frac{1+k}{(1+j\omega/\omega_c)^4+k}$ and full 1024-sample tail OLA (no synthesis window truncation): `2.67 ms` agility, `23.4 Hz` bass precision, zero pre-ringing, zero wraparound. |
| 3 | **Unnormalized STFT & High-Freq / Side Bias in `loss.py`** | `torch.stft(..., normalized=False)` shifts the `+1e-3` log floor by 18 dB between `n_fft=256` and `2048`. Linear FFT puts 50% of bins in `6–12 kHz`, starving bass/warmth. `Side` log-loss chases Demucs stereo swirl on mono bass. `lin_diff` ignores quiet builds/tails. | Set `normalized=True`; add **Mel / log-frequency weighting** `1/(f + f0)`; SNR-gate `Side` loss by target stereo energy; add **5–10 ms 3-band (Low/Mid/High) time-domain RMS envelope L1 loss** for plucks & sidechain pumping. |
| 4 | **Filter & Tail Cannibalization** | Unlocking Body EQ / Wavetable on step 0 lets EQ mimic a dark LP filter (killing Cutoff knob responsiveness). Unlocking Reverb/Delay on step 0 lets reverb steal `amp_release`. | **Stage-lock:** Phase 1a (first ~40 steps) fits dry core synth only (EQ flat, wavetable off, delay/reverb muted/low). Phase 1b unlocks delay/reverb, then regularized wavetable + **zero-mean, zero-tilt** Body EQ (subtract mean & log-f linear slope so brightness stays in LP/HP). |
| 5 | **Dead-Zone / Starved Gradients** | Parameters behind near-zero gates (`formant_mix≈0`, `unison_mix≈0`, collapsed `osc_logits` softmax) or narrow non-overlapping formant peaks receive ~0 gradient. | Initialize mix gates in active middle zone (`0.2–0.4`), temperature-anneal `osc_logits` softmax (`T: 2.0 → 1.0`), and **coarse-to-fine Q-anneal** resonant formants (`Q_max: 1.2 → 6.0`). |
| 6 | **GM Track-Label Bias** | Scanning *Let Us Dance* (100% Yamaha DX7) showed Dettato split DX7 voices across 6 GM labels (`synth lead`, `electric piano`, `acoustic guitar`, `accordion`, `electric guitar`, `trumpet`). | Basin tournament must be **GM-label-blind**: every track competes across all synth families freely (label is at most a weak tie-breaker). |
| 7 | **Hardcoded `120 BPM` MIDI Tempo Header** | Every inspected `backing-only.mid` in the library has a dummy `120.0 BPM` tempo header regardless of real song tempo (`93–138 BPM`). | **Never** derive delay taps or beat grids from `backing-only.mid` tempo! Measure true BPM from `drums.wav` onset-envelope autocorrelation / tempogram (or track metadata). |
| 8 | **Nonlinear Aliasing, Gradient Spikes & Credit-Assignment Drift** | High FM index/feedback or `tanh` drive at `24 kHz` folds harmonics and spikes gradients. Joint Adam can mute one overlapping synth and warp another. | Apply Nyquist soft-rolloff on FM modulation depth (`max(0, 1 - ratio*f/nyquist)`), `clip_grad_norm_(..., 2.0)`, optional 2× oversampling around FM+drive; keep light aux-stem guidance in Phase 1 and anneal `aux_stem_weight → 0.0` in Phase 2. |

---

## 4. Part A — Vocal-Mud Defense (Pipeline-Level)

### A1. Vocal-Bleed Rejection Gate (`hit_snap.py`)
Update `verify_and_snap_track(...)` to accept `vocal_audio: np.ndarray | None = None`:
- For each candidate note `(t_on, dur, f0)`, compute harmonic-band energy (`f0, 2f0, 3f0`) on `[t_on, t_on + min(dur, 0.15s)]` in both `melodic = backing - drums` (`E_mel`) and `vocal` (`E_vox`).
- Compute `vox_ratio = E_vox / (E_mel + 1e-8)` and short-window envelope correlation `r_vox` between vocal and melodic band envelopes at `f0`.
- Reject the note as **vocal bleed** when `vox_ratio > vox_reject_ratio` (e.g. `1.5`, calibrated on `we-found-love-intro` where `electric guitar` is bleed vs real synth chords) **and** melodic energy lacks an independent transient.
- **Track-level bleed guard:** If a track has `< 5%` of its notes during vocal-less spans *and* `> 60%` of its vocal-span notes trigger the bleed flag, mute/drop the phantom track and log `dropped_vocal_bleed` in `TrackSnapStats`.

### A2. Lock Base Patches From Vocal-Less Spans (`fit_song.py`)
- **v1 Bugfix:** Apply `vocal_gain` to `vocal_np` inside `fit_song.py` (`vocal_np = v_raw[:n_samples] * vocal_gain`)—v1 only applied it in `render_remixes.py`, causing quiet guide vocals (*Sweet Dreams*) to under-trigger vocal masking.
- **Phase 1 (Vocal-Less Base Patch Learning):** For any synth with `>= 8` notes or `>= 2.0 s` active time inside vocal-less spans, crop/mask Phase 1 strictly to **vocal-less windows** (`vocal_floor_weight = 0.0`) → **3–4× faster per step** and zero vocal contamination.
  - Fallback: tracks active *only* under vocals use the 2D TF vocal mask (§A3).
- **Phase 2 (Macro Automation Curves):** Soft-anchor base patches (`lambda_anchor * ||theta - theta_clean||^2`) while optimizing smooth beat-synced automation curves over the full clip.

### A3. 2D Time-Frequency Vocal Mask + Upgraded Loss (`loss.py`)
Extend `WeightedMultiResSTFTLoss.forward(...)` with:
1. **`normalized=True` STFT** across `fft_sizes = (256, 512, 1024, 2048)` so all scales share one dB floor.
2. **2D TF Vocal Reliability Mask:** Given stereo `vocal_audio`, compute `mv = _stft_mag(v_ch, n_fft)` and form
   $$M(f, t) = \frac{1}{1 + \alpha \cdot \frac{m_v(f, t)^2}{m_t(f, t)^2 + \epsilon}}$$
   (`alpha = 2.0` in Phase 2/3). Sub-bass (`<200 Hz`) and high shimmer (`>4 kHz`) keep near-1.0 weight during vocals while vocal-dominated bins are ignored.
3. **Log-Frequency (Mel-like) Weighting:** Multiply bin weights by $w_f \propto (f + f_0)^{-1}$ (e.g. `f0 = 350 Hz`, normalized to mean 1) so bass and midrange octaves match high frequencies in perceptual weight.
4. **SNR-Gated Side Channel:** Scale Side-channel loss weight by target stereo ratio `mt_side / (mt_mid + mt_side + eps)` so mono synths don't chase Demucs stereo noise.
5. **Fast 3-Band Time-Domain RMS Envelope L1 Loss (`hop = 5 ms`):** Low (`30–250 Hz`), Mid (`250–2500 Hz`), High (`>2500 Hz`) directly supervises sharp pluck transients and 1/4-note kick sidechain ducking.
6. **Clean Metrics:** Log `full_mix_loss`, `vocalless_loss`, and the **4-bucket residual diagnostic** (§6A) in `result.json`.

---

## 5. Part B — Synth & FX Expressivity Upgrades (`super_synth.py`)

Signal chain order:
```text
Oscillators (7-Voice Supersaw + PWM Pulse + Sub + Dual-Timescale DX7 FM + Noise + Reg. 16-Harmonic Wavetable)
  → Per-Voice Amp ADSR (with per-note vel & smooth softplus gate-trim)
  → Per-Voice Causal Zero-Padded 4-Pole Ladder LP (win=256, hop=64, n_fft=1024, complex H(jw))
  → Sum Voices to Stereo [2, T]
  → Track 2-Pole HP + Parallel Dual-Peak Formant & Zero-Mean/Zero-Tilt 10-Band Body EQ (n_fft=1024)
  → Soft-Clip Drive (with optional 2× oversampling)
  → Juno Stereo BBD Chorus
  → Tempo-Synced Stereo Ping-Pong Delay (fixed musical tap bank from measured drum BPM)
  → DDSP Shaped-Noise Stereo Reverb (with learnable pre-delay & HF damping)
  → Kick-Driven Sidechain Ducker (gain + subtle optional LP duck)
  → Post-FX Macro Curve Gain
```

### B1. Per-Voice Causal Zero-Padded Ladder LP
- Batch all `V` stereo voice lanes (`[V*2, T]`), slice with `256`-sample Hann analysis window (`hop=64` = `2.67 ms`), zero-pad to `n_fft=1024` (`23.4 Hz` bin spacing, `42.7 ms` impulse tail), multiply by **complex causal** 4-pole ladder $H(j\omega)$, `irfft(1024)`, and overlap-add full 1024-sample tails (`fold` divided by Hann analysis overlap constant `2.0`).
- Per-voice cutoff modulation: `filt_env_oct * exp(-note_age[v] / filt_dec) + vel_to_filt * (vel[v] - 0.5) + keytrack * (midi[v] - 60) / 12.0 + curve_lp_oct(t)`.

### B2. Dual-Timescale DX7 FM Bank (Unlocked by *Let Us Dance*)
- Replace single-decay 5-ratio FM with two fixed-ratio operator tiers (zero frequency-washboard gradients, with Nyquist soft-rolloff on each ratio):
  - **Body FM tier:** ratios `(1.0, 2.0, 3.0, 4.0)` with `fm_body_decay` (`40 ms – 2.0 s`) + `fm_feedback`.
  - **Transient Tine / Wood / Bell tier:** ratios `(3.5, 7.0, 11.0, 14.0)` with fast `fm_atk_decay` (`15 – 140 ms`).
  - `3.5` delivers woody DX7 marimba/kalimba/percussive attacks; `11.0` & `14.0` deliver classic DX7 E-piano tines and crystalline bells.

### B3. Kick-Driven Sidechain Pumping
- Extract `kick_env(t) ∈ [0, 1]` from `drums.wav` (`40–110 Hz` zero-phase bandpass → rectify → `3 ms` peak tracker → normalized peak with noise-floor gate so drum-less sections stay strictly `0.0`).
- Learnable `sidechain_depth ∈ [0, 0.92]` and `sidechain_release_ms ∈ [45, 340]` (differentiable exponential decay kernel convolved with kick onset impulses via FFT), plus optional beat-synced `curve_sidechain_scale`.

### B4. 7-Voice Stereo Supersaw + Tempo-Synced Ping-Pong Delay + Bright Reverb
- **7-Voice JP-8000 Supersaw:** Detune ratios `[-1.0, -0.62, -0.28, 0.0, +0.28, +0.62, +1.0]` scaled by `unison_detune_cents ∈ [0, 45]` with alternating L/R stereo spread and **deterministic per-note random initial phases `phi_0[note_idx, k]`**.
- **Tempo-Synced Stereo Ping-Pong Delay:** Measure true `bpm` from `drums.wav` onset autocorrelation (fallback: beat grid; **never** MIDI dummy 120 BPM). Fixed musical tap bank `[1/16, 1/8, dotted-1/8, 1/4]` beats, 3 ping-pong echoes per tap (`L→R→L`), 4 smooth tap mix weights, learnable feedback decay (`0–0.65`) and delay LP damping (`800–9000 Hz`).
- **Reverb Upgrade:** Learnable pre-delay (`0–50 ms` via linear tap interpolation) and frequency-dependent HF decay damping for bright glossy EDM halls vs dark vintage rooms.

### B5. Dual-Peak Formant + Zero-Mean/Zero-Tilt Body EQ + Regularized Wavetable
- **Dual-Peak Formant (`n_fft=1024`):** `F1 ∈ [250, 1200] Hz`, `F2 ∈ [900, 3200] Hz`, `Q1, Q2` annealed `1.2 → 6.0`, active-zone init on `formant_mix`.
- **10-Band Log-Spaced Body EQ (`80 Hz – 10 kHz`):** Clamped `±9 dB`, L2 + smoothness penalty, **projected to zero-mean and zero linear log-frequency slope** so overall gain and brightness tilt remain owned by `base_gain` and the LP/HP filters.
- **16-Harmonic Band-Limited Wavetable:** $\sum_{k=1}^{16} c_k \sin(k\phi + \psi_k)$ with Nyquist rolloff `k*f < 0.45*sr`; unlocked in Phase 1b with light L2 regularization keeping core oscillators + filter dominant.

### B6. Smooth Per-Note Gate/Duration Trim
- Store `time_since_off_signed = t - n.end` inside `VoicePack` (negative while held, positive after note-off).
- Compute `eff_rel_age = F.softplus((time_since_off_signed - note_dur_delta[note_idx]) * 400.0) / 400.0` with `note_dur_delta` clamped to `[-0.12s, +0.06s]` and L2-regularized toward `0.0`. Fully smooth, vectorized, no `VoicePack` repacking.

---

## 6. Part C — Basin Detection, Escaping Local Minima & Schedule (`fit_song.py`)

### C1. Basin-vs-Ceiling Diagnostic (Automatic After Every Fit)
Log a 4-bucket diagnostic in `result.json`:
1. **Non-MIDI Energy Share:** Target spectral error where no MIDI note/tail is active (Axis 1 ceiling).
2. **Off-Comb vs On-Comb Harmonic Error** (split by Low/Mid `<2.5 kHz` vs High `>2.5 kHz`): isolates pure synth/basin error from bleed/missing notes.
3. **5 ms 3-Band RMS Envelope L1:** directly tracks pluck attack/decay & sidechain pumping fidelity.
4. **Cross-Start Basin Spread** (during dev/ablation runs): high variance across starts = basin trap; zero variance with high on-comb error = expressivity or MIDI ceiling.

### C2. Hybrid Basin Search (Rugged Macro-Knobs Outside, Smooth Gradients Inside)
Split parameters by landscape geometry: ~8 rugged/non-convex macro-knobs (`osc` family, FM Bessel lobe, formant centers, unison detune scale, delay subdivision, chorus rate) searched via structured multi-start; ~100+ smooth knobs solved by Adam/L-BFGS.

**Phase 0 — GM-Label-Blind Coordinate Tournament + Successive Halving (on 6–12 s Vocal-Less Slice):**
1. **16 Diverse Archetypes** across 4 families:
   - *Subtractive/Analog:* `juno_pluck`, `juno_pad`, `moog_sub_bass`, `acid_303_bass`, `bright_brass_stab`, `string_machine`
   - *Supersaw/EDM:* `edm_supersaw_pluck`, `edm_supersaw_lead`, `benassi_buzz_saw`
   - *DX7/FM:* `dx7_epiano_tine`, `dx7_kalimba_marimba`, `dx7_fm_bell`, `dx7_fm_bass`
   - *Formant/Plucked:* `hollow_choir_formant`, `percussive_piano`, `clean_guitar_pluck`
2. **Fast Gain + LP/HP Calibration Before Ranking:** For each candidate archetype, run ~10 fast gradient steps updating *only* `{gain, base_lp, base_hp}` (so a dark supersaw isn't disqualified on step 0 for starting too bright/quiet).
3. **2-Pass Coordinate Multi-Track Screening:** Hold other tracks at their current best while screening Track `i`, then repeat a second pass once all tracks have rough patches.
4. **Enforced Family Diversity + Hyperband Prune:** Promote **Top-3 diverse families** per track (e.g. best Subtractive/Supersaw, best FM, best Formant/Plucked) → run 30 Adam steps on the vocal-less slice (~1–2 s CPU) with softmax temperature `T: 2.0 → 1.0` and wide formant `Q_max = 1.5` → keep winner (or Top-2 if within 3%).

### C3. Three-Phase Optimization + Mid-Run Basin-Escape Probes
1. **Phase 1 — Clean Base-Patch Fit (Vocal-Less Slices, ~140 steps):**
   - *Phase 1a (steps 0–45):* Dry core only (Body EQ flat, wavetable off, delay/reverb muted/low) so filter cutoff and `amp_decay`/`amp_release` lock cleanly without cannibalization; anneal `osc_logits` temperature `2.0 → 1.0` and formant `Q_max: 1.2 → 6.0`.
   - *Mid-Run Basin-Escape Probe (step ~55):* For any track whose Low/Mid on-comb error remains high, test 2–3 targeted jumps (jump FM index past Bessel zero `β ≈ 2.8`, swap saw↔pulse, try alternate `(F1, F2)` vowel pair) + 15 polish steps; keep strict improvements only.
   - *Phase 1b (steps 45–140):* Unlock tempo-synced delay & bright reverb, then zero-mean/zero-tilt Body EQ & regularized 16-harmonic wavetable. Aux stem guidance `0.35 → 0.10`.
2. **Phase 2 — Full-Clip Macro Curves + 2D TF Vocal Mask (~120 steps):**
   - Soft-anchor base patches toward Phase 1 clean weights; unlock beat-synced curves (`lp_oct`, `hp_oct`, `res`, `fm_scale`, `drive`, `reverb`, `delay`, `gain`) + `note_gain_delta` / `note_dur_delta`.
   - Anneal `aux_stem_weight → 0.0` completely by step 80.
3. **Phase 3 — Low-LR Fine Polish (~40 steps / optional L-BFGS):**
   - Low LR (`0.006`), `aux_stem_weight = 0.0`, polishing joint mix balance, stereo width, and envelope tightness.

---

## 7. Part D — Axis 1 Backlog (Tracked Separately, Out of Scope for v2)

1. **Continuous pitch risers & noise-sweep FX** (*We Found Love* build `0:05–0:19`): requires pitch-contour / riser detection + a dedicated differentiable riser/noise-sweep lane outside discrete MIDI.
2. **Missing / collapsed MIDI tracks:**
   - *Sweet Dreams* break (`0:15–0:28`): `synth strings` has 0 MIDI notes in `backing-only.mid`.
   - *We Found Love* drop (`0:19–0:35`): Dettato merged chopped chords + high drop lead melody into one `synth lead` track (`590` notes); skyline/register splitting would give each its own patch & filter envelope.
3. **Upstream Dettato vocal-bleed suppression:** passing vocal stems or cleaner separations upstream before MIDI transcription.

---

## 8. Part E — Benchmark Matrix, Tests & Execution Checklist

### Tier 0 — Synthetic Ground-Truth Self-Recovery Suite (`test_synth_match.py`)
True achievable loss is `0.0`, making **basin traps 100% unmistakable**:
1. `test_self_recovery_dx7_kalimba_crosses_bessel_basin`: known dual-timescale FM patch (`3.5` wood + `11.0` tine + `β=2.7`); verify tournament + probes recover it (`SC < 0.12`).
2. `test_self_recovery_acid_303_causal_sweep`: resonant 4-pole ladder sweep through `120–1200 Hz`; verify zero pre-ringing, sharp bass resonance recovery, and cutoff curve `r > 0.92`.
3. `test_self_recovery_sidechained_supersaw_pluck`: 7-voice supersaw + per-voice filter pluck + 1/4-note kick sidechain + tempo-synced ping-pong delay; verify `sidechain_depth > 0.35`, sharp `<40 ms` pluck decay, and filter build `r > 0.90`.
4. `test_vocal_bleed_gate_drops_vocal_melody_keeps_real_synth` & `test_2d_tf_vocal_mask_ignores_vocal_band_keeps_bass_and_highs`.
5. `test_stage_locking_prevents_eq_filter_and_reverb_release_cannibalization`: verify zero-mean/zero-tilt EQ stays neutral on overall tilt and moving `base_lp` on a fitted patch shifts spectral centroid dramatically.
6. `test_differentiable_finite_gradients_and_patch_roundtrip`: finite, bounded gradients (no `10⁶` phase-washboard spikes!) across all v2 modules + JSON patch round-trip (`< 8%` waveform error).

### Tier 1 — 6-Song Dev Stress-Test Matrix (All Verified Ready in `/mnt/storage/holmes-karaoke/Karaoke/Songs`)
*(All 6 have full 6-stem `.wv` files + `backing-only.mid`; clip windows chosen to include both clean vocal-less spans and vocal/transition spans.)*

| # | Song | Candidate Clip Window | What It Stress-Tests |
|---|---|---|---|
| 1 | **Eurythmics — *Sweet Dreams*** | `0–32s` (intro) & `88–124s` (break) | v1→v2 baseline, 80s analog riff, hollow formant choir, quiet guide vocal |
| 2 | **Rihanna & Calvin Harris — *We Found Love*** | `0–28s` (intro) & `48–84s` (build/drop) | v1→v2 baseline, EDM plucks, kick sidechain, build/drop curves, vocal-bleed gate |
| 3 | **Beverly Glenn-Copeland — *Let Us Dance*** | `6–42s` (`23s` pure DX7 intro + `13s` vocal) | True 1986 Yamaha DX7 FM (dual-timescale tine/kalimba ratios, Bessel basins, GM-label-blind search across 6 mislabeled tracks) |
| 4 | **New Order — *Confusion (Pump Panel Remix)*** *(or **Benassi — Satisfaction**, `16–52s`)* | `80–116s` or `168–204s` (2 clean MIDI tracks!) | Screaming 303 resonant sweeps / hard drive + causal zero-padded ladder LP + kick sidechain |
| 5 | **Alice DJ — *Better Off Alone (UK Short Cut)*** | `28–60s` (`17s` pure riff + `15s` chorus; 3 clean MIDI tracks!) | Clean-MIDI control for trance supersaw pluck + drum-BPM tempo-synced stereo delay + bright hall reverb |
| 6 | **TLC — *No Scrubs*** | `0–32s` (`7s` clean intro + `25s` dense R&B vocals) | Acoustic-ish plucked transient + regularized wavetable/body EQ + short vocal-less span + heavy 2D vocal masking |

### Tier 2 — Held-Out Generalization Set (Run Cold After v2 Lock, Never Hand-Tuned)
- **New Order — *Blue Monday (2)***
- **Kylie Minogue — *Can't Get You Out of My Head***
- **Bicep — *Glue***
- **Michael Jackson — *Billie Jean***

### Acceptance Criteria & Operational Checklist
- **Quantitative:** Beat v1 `full_mix_loss`, `vocalless_loss`, High-band SC, and 5 ms RMS Env L1 across all 4 baseline clips, with clean convergence on Tier 1 + Tier 2 held-out clips.
- **Audible + Tweakability:** Verify by direct listening (`Original` vs `v1` vs `v2`) and confirm live remix/slider edits (`dx7_fm`, `acid_303`, `juno_84`, `mega_build`, `heavy_pump`) remain dramatic and musical.
- **Review Page:** Preserve v1 MP3s under `/mnt/storage/holmes-karaoke/tracks/synth-match/v1/` and publish **Original vs v1 vs v2** same-playhead A/B/C comparisons at `https://desktop.example.ts.net:8444/karaoke/tracks/synth-match/` (verified HTTP 200 via `curl -fsSI`).
- **Disk & Worktree Rules (per `/home/holmes/AGENTS.md`):** Keep all build/output/temp files (`TMPDIR=/mnt/storage/holmes-tmp`) on `/mnt/storage`; check `df -h / /mnt/storage` before batch runs; keep zero-delay PCM WAVs for WebAudio playback; never improvise drumbeats; if implementing on a dedicated git worktree branch, run the full test suite and commit the completed work on that same branch before handoff.
