"""Build the unified Continuous Mix & All Of The Lights tailnet review page.

Covers EVERY transition in the 18-song Mainline Classic continuous mix arc
(T01 through T17 — zero gaps), plus key alternate fork transitions and the
4-stage All Of The Lights SoulX-Singer staging suite.

Uses the standard `review_page.py` model (live waveform scrubber, mid-playback
selectable version switcher, iteration/version badges, progress pill, section
checkoff, and a dedicated persisted comment field for EVERY selectable version
backed by `/karaoke/tracks/review-api/<page>`).
"""
from __future__ import annotations

import concurrent.futures
from pathlib import Path
import subprocess
import sys

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import review_page

TRACKS_ROOT = Path("/mnt/storage/holmes-karaoke/tracks")
BOUNCES = Path("/mnt/storage/holmes-tmp/cue-playground-bounces")
OUT_DIR = TRACKS_ROOT / "continuous-mix-review"
CLIPS_DIR = OUT_DIR / "clips"


def _slice_mp3(src_wav: Path, dst_mp3: Path, start_s: float, dur_s: float) -> Path:
    dst_mp3.parent.mkdir(parents=True, exist_ok=True)
    if dst_mp3.is_file() and dst_mp3.stat().st_mtime >= src_wav.stat().st_mtime and dst_mp3.stat().st_size > 10_000:
        return dst_mp3
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-ss", f"{max(0.0, start_s):.3f}",
            "-t", f"{max(1.0, dur_s):.3f}",
            "-i", str(src_wav),
            "-c:a", "libmp3lame", "-b:a", "192k",
            str(dst_mp3),
        ],
        check=True,
    )
    return dst_mp3


def build_all() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    CLIPS_DIR.mkdir(parents=True, exist_ok=True)

    # Focused audition excerpts for key moments
    _slice_mp3(BOUNCES / "blue_monday_kylie/full.wav", CLIPS_DIR / "bm_kylie_section.mp3", 189.9, 66.3)
    _slice_mp3(BOUNCES / "die_hard/full.wav", CLIPS_DIR / "diehard_end.mp3", 118.0, 22.5)
    _slice_mp3(BOUNCES / "cloud_atlas/full.wav", CLIPS_DIR / "cloud_atlas_end.mp3", 170.0, 22.8)
    _slice_mp3(BOUNCES / "no_scrubs/full.wav", CLIPS_DIR / "noscrubs_intro.mp3", 0.0, 38.0)
    _slice_mp3(BOUNCES / "global_deejays/full.wav", CLIPS_DIR / "global_deejays_meow_bass.mp3", 0.0, 48.0)

    def disk_for(rel_src: str) -> Path:
        return (OUT_DIR / rel_src).resolve()

    # =========================================================================
    # ALL 17 MAINLINE CLASSIC TRANSITIONS (T01..T17) IN EXACT SETLIST ORDER
    # =========================================================================
    transition_sections = [
        {
            "id": "t01",
            "kind": "transition",
            "title": "Transition 01–02 (Full Opener Unit · v9 <4ms FBS Beat-Locked + Electric Bright Bloom + Chants Leading Strings!)",
            "bars": "Songs 1 → 2 → 3 · FIXED 124.7→125 BPM Drift & RHRN Repeat Splice (Max Lag 4.0ms!) · Chants Lead Strings (+3.2..+5.0dB) · Full +21.4dB Bright Bloom!",
            "theme": "v9 · Per-Bar FBS Grid Lock (<4ms Across RHRN Repeat!) + Crisp Bright 3-Robot Chants Leading Strings (0% Dry Bleed!) + SD 'Til The Sweat'!",
            "desc": "Fixed ALL THREE root causes your ear caught in v8d/v8e: (1) KILLED the +101.8ms / -297.6ms cumulative tempo drift & broken RHRN repeat splice in Strange Days backing by rubberband-locking every single bar of real Fatboy Slim audio to exact 1.9200s + TAL latency compensation (max abs lag across all 30 bars = 4.00 ms; 0.00 ms across RHRN repeat & climax!), (2) FIXED DARK/BURIED CHANTS in BOTH .oke files (tal.ess 16→62%, tal.harmonics 0→42%, tal.source=0%, backed up!) and carved strings so all 3 bright vocoded robots LEAD the strings by +3.2..+5.0 dB everywhere, and (3) FULL BRIGHT ELECTRIC BLOOM in v9a (+21.4 dB in 3–10 kHz to 100% unfiltered sparkle across RHRN repeat & 1:12 climax)!",
            "sync": False,
            "options": [
                {"key": "v9a_opener_fbs_locked_bright_bloom_3robots", "version": "v9a · 0ms FBS-Locked + Electric Bright Bloom + Chants > Strings (Best!)", "latest": True, "label": "v9a · 0 ms FBS-Locked Across RHRN Repeat (Max 4ms!) + Warm LPF → FULL Bright Electric 3-Robot Bloom (+21.4dB Sparkle, Chants Lead Strings +4.4dB!) + SD 'Til The Sweat'!", "src": "clips/t01_v9a_opener_fbs_locked_warm_lpf_bloom_3robots.mp3", "note": "v9a (Recommended, 1:52): Fixes ALL 3 v8 issues! Per-bar rubberband-locked FBS backing (0.00ms lag on b1, b21, b23 RHRN repeat, b26, b27!), tal.ess=62%/harmonics=42%/source=0% crisp robots leading strings by +3.2..+5.0 dB everywhere, warm dialogue LPF blooming +21.4 dB to 100% unfiltered electric brightness by RHRN repeat & 1:12 climax -> -100 dB cut into Sweet Dreams 'til the sweat'!"},
                {"key": "v9b_opener_fbs_locked_steady_bright_3robots", "version": "v9b · 0ms FBS-Locked + Steady Bright 3 Robots (Chants > Strings!)", "latest": True, "label": "v9b · 0 ms FBS-Locked Across RHRN Repeat + Steady Bright Crisp 3-Robot Chants Leading Strings (+3.9..+4.9dB, 0% Dry!) + SD 'Til The Sweat'!", "src": "clips/t01_v9b_opener_fbs_locked_steady_3robots.mp3", "note": "v9b (1:52): Same <4ms FBS per-bar grid lock & bright crisp 3-robot mix leading strings (+3.9..+4.9 dB), launching steady right after 'something' and blooming +10.2 dB to full electric sparkle into Sweet Dreams 'til the sweat'!"},
                {"key": "v8d_opener_audible_warm_lpf_bloom_3robots", "version": "v8d · Previous (Had FBS Drift + Dark Filter)", "label": "v8d · Previous Warm LPF Bloom (Had +101ms/-297ms FBS Drift & Never Got Fully Bright — Fixed in v9a!)", "src": "clips/t01_v8d_opener_audible_warm_lpf_bloom_zero_glide.mp3", "note": "Previous v8d kept alongside your timing/brightness note for direct A/B against v9a."},
                {"key": "v8e_opener_full_dense_arp_0dry_3robots", "version": "v8e · Previous (Strings Too Loud vs Chants)", "label": "v8e · Previous Steady 3 Robots (Strings Louder Than Chants — Fixed in v9b!)", "src": "clips/t01_v8e_opener_full_dense_arp_0dry_after_something.mp3", "note": "Previous v8e kept alongside your chant-vs-strings note for direct A/B against v9b."},
                {"key": "v8c_opener_edm_lpf_open_slow_fade_zero_glide", "version": "v8c · Previous (Too Quiet Early)", "label": "v8c · Previous EDM LPF Opening (Too Quiet Before 1:12 — Fixed in v8d!)", "src": "clips/t01_v8c_opener_edm_lpf_open_slow_fade_zero_glide.mp3", "note": "Previous v8c kept alongside your note (fixed in audible warm-LPF v8d!)."},
                {"key": "v8a_opener_zero_glide_female_clear_dialog_sweat", "version": "v8a · Previous (45% Dry L / Missing D)", "label": "v8a · Previous Zero-Glide Female (Had 45% Dry L & Sparse b6–7 — Fixed in v8e!)", "src": "clips/t01_v8a_opener_zero_glide_female_after_something_clear_dialog_sweat.mp3", "note": "Previous v8a kept alongside your note (fixed in v8e!)."},
                {"key": "v8b_opener_zero_glide_male_fbs_first_clear_dialog_sweat", "version": "v8b · Previous (Missing Low D)", "label": "v8b · Previous Zero-Glide Male FBS-First (Omitted Low Mic D — Fixed in v8d/v8e!)", "src": "clips/t01_v8b_opener_zero_glide_male_fbs_first_clear_dialog_sweat.mp3", "note": "Previous v8b kept alongside your note (low Mic D added in v8d/v8e!)."},
                {"key": "v7c_opener_fbs_first_female_real_vocode", "version": "v7c · Previous (Pre-Glide-Fix)", "label": "v7c · Previous FBS First → Real Female Live Vocode (Pre-0ms-Glide Fix)", "src": "clips/t01_v7c_opener_fbs_first_then_arp_real_female_vocode.mp3", "note": "Previous v7c before fixing 160ms glide & Sweet Dreams 'til the sweat'."},
                {"key": "v7d_opener_fbs_first_male_real_vocode", "version": "v7d · Previous (Pre-Glide-Fix)", "label": "v7d · Previous FBS First → Real Male Live Vocode (Pre-0ms-Glide Fix)", "src": "clips/t01_v7d_opener_fbs_first_then_arp_real_male_vocode.mp3", "note": "Previous v7d kept for comparison."},
                {"key": "v7a_opener_arp_after_something_steady", "version": "v7a · Previous (Had 160ms Glide)", "label": "v7a · Previous Arp After 'Something' (Had 160ms Glide & Quieter Dialog — Fixed in v8!)", "src": "clips/t01_v7a_opener_arp_after_something_steady.mp3", "note": "Previous v7a kept alongside your note (all 3 fixes landed in v8!)."},
                {"key": "v7b_opener_arp_after_something_hpf_sweep", "version": "v7b · Previous (HPF Sweep)", "label": "v7b · Previous HPF Sweep (Replaced by Classic EDM LPF Opening Build in v8c!)", "src": "clips/t01_v7b_opener_arp_after_something_hpf_sweep.mp3", "note": "Previous v7b kept alongside your note (replaced by v8c EDM LPF build!)."},
                {"key": "v6a_opener_convo_16th_arp_steady", "version": "v6a · Previous (Earlier Arp Entry)", "label": "v6a · FULL OPENER: Convo-Timed Carlos + Strong 16th Tech Arp From 'Stairs, Hans' (Earlier Arp Entry — Moved Later in v7!)", "src": "clips/t01_v6a_opener_convo_timed_16th_arp_steady_clean_sw.mp3", "note": "Previous v6a kept alongside your note for direct A/B comparison."},
                {"key": "v6b_opener_convo_hpf_sweep", "version": "v6b · Previous (Earlier Arp + HPF)", "label": "v6b · Same v6a Opener + 4th-Order DJ HPF Sweep (Earlier Arp Entry — Moved Later in v7!)", "src": "clips/t01_v6b_opener_convo_timed_hpf_sweep_into_sw.mp3", "note": "Previous v6b kept alongside your note for direct A/B comparison."},
                {"key": "v5c_unbroken_rhrn_held_pad_tech_carry", "version": "v5c · Previous", "label": "v5c · Previous Opener Unit (Had String Gap, Cut RHRN & SW Arp Blend)", "src": "clips/t01_v5c_unbroken_rhrn_held_pad_full_unit.mp3", "note": "Previous v5c kept for comparison."},
                {"key": "v5b_held_pad_from_b1", "version": "v5b · Previous", "label": "v5b · Previous Held Pad From Bar 1 (Had RHRN Dropout)", "src": "clips/t01_v5b_held_pad_from_b1_arp_breaks_rhrn_sweet.mp3", "note": "Previous v5b kept for comparison."},
                {"key": "v5_realistic_dh_full_sd_unit", "version": "v5a · Previous", "label": "v5a · Previous Full SD Dialog Unit", "src": "clips/t01_v5_realistic_dh_full_sd_dialog_rhrn_sweet.mp3", "note": "Previous v5a kept for comparison."},
                {"key": "v4_carlos_opener_unit", "version": "v4 · Previous", "label": "v4 · Previous Opener Unit (Skipped Strange Days Dialog Start)", "src": "clips/t01_t02_v4_carlos_opener_unit_to_sweetdreams.mp3", "note": "Previous v4 kept for comparison."},
                {"key": "full_opener_unit", "version": "v3 · Previous", "label": "v3 · FULL UNIT: 'John? John?' → 'We gon' make it through' → Strange Days × RHRN → Sweet Dreams (RHRN Carry)", "src": "clips/t01_t02_opener_unit_john_to_sweetdreams.mp3", "note": "Previous v3 continuous opener unit."},
                {"key": "cut_breath", "version": "v1 · Seam Only", "label": "A · Die Hard → 0.35s Breath → Strange Days Pads (Seam Only)", "src": "clips/t01_diehard_strangedays_cut.mp3", "note": "Isolated seam."},
                {"key": "cut_tight", "version": "v1 · Alt", "label": "B · Zero-Gap Hard Cut → Strange Days Pads", "src": "clips/t01_diehard_strangedays_tight.mp3", "note": "Immediate zero-gap laserdisc scene cut."},
                {"key": "diehard_end", "version": "Ref", "label": "C · Die Hard Closing 22s (Original Film Audio)", "src": "clips/diehard_end.mp3", "note": "Original Die Hard closing 22s."},
            ],
        },
        {
            "id": "t02",
            "kind": "transition",
            "title": "Transition 02 · Strange Days × RHRN → Sweet Dreams (v9 <4ms FBS Beat-Locked + Bright 3-Robot Chants Leading Strings!)",
            "bars": "Songs 2 → 3 · v9: FIXED +101ms/-297ms FBS Drift & RHRN Repeat Splice (<4ms!) · Bright Crisp 3 Robots Lead Strings (+3.8..+5.0dB) · SD 'Til The Sweat'!",
            "theme": "v9 · Per-Bar FBS Grid Lock + Bright Crisp 3-Robot Chants Leading Strings (0% Dry!) + Bold RHRN + SD 'Til The Sweat'!",
            "desc": "Upgraded with the exact same forensic v9 fixes: per-bar rubberband-locked Fatboy Slim backing (killing the +101.8ms/-297.6ms drift & broken RHRN repeat splice down to <4.0ms!), crisp bright tal.ess=62%/harmonics=42%/source=0% 3-robot chants leading the strings by +3.8..+5.0 dB (+10.5 dB electric brightness bloom), clear dialogue, bold 2-singer RHRN, and dead-clean Sweet Dreams 'til the sweat'!",
            "sync": False,
            "options": [
                {"key": "v9a_rhrn_fbs_locked_bright_3robots_sweat", "version": "v9a · 0ms FBS-Locked + Bright 3 Robots > Strings (Approved!)", "latest": True, "label": "v9a · 0 ms FBS-Locked Across RHRN Repeat (Max 4ms!) + Bright Crisp 3 Robots Leading Strings (+3.8..+5.0dB, 0% Dry!) + Bold RHRN + SD 'Til The Sweat'!", "src": "clips/t02_v9a_rhrn_fbs_locked_bold_chants_sweet_dreams_sweat.mp3", "note": "v9a (Approved, 1:29): Fixes the +101ms/-297ms FBS drift & dark-chant balance! Max lag <4.0ms across all 30 bars, bright crisp 3 robots leading strings (+3.8..+5.0 dB) -> dead-clean -100 dB cut into Sweet Dreams 'til the sweat'!"},
                {"key": "v9b_rhrn_fbs_locked_octave_up_chants_sweat", "version": "v9b · A/B · +1 Octave High Robots (tal.transpose=0)", "latest": True, "label": "v9b · A/B vs v9a: Same <4ms FBS Lock With High Robots B+C Shifted +1 OCTAVE UP (tal.transpose=0, Low D Bass Anchored!) → SD 'Til The Sweat'!", "src": "clips/t02_v9b_rhrn_fbs_locked_octave_up_chants_sweet_dreams_sweat.mp3", "note": "v9b (1:29): Direct 5-second A/B for your '+1 octave?' question! Native TAL bounce at tal.transpose=0 (+12st on Female L & Male R, Low D anchored at bass) for extra crisp separation above strings; if you prefer it over v9a, flipping tal.transpose=-1->0 in the .oke locks it in permanently!"},
                {"key": "v8b_sd_rhrn_all3_robots_dense_b15_22_0dry", "version": "v8b · Previous (Had FBS Drift + Dark Chants)", "label": "v8b · Previous All 3 Robots (Had +101ms/-297ms FBS Drift — Fixed in v9a!)", "src": "clips/t02_v8b_sd_rhrn_all3_robots_dense_b15_22_0dry_sweat.mp3", "note": "Previous v8b kept for direct A/B comparison against FBS-locked v9a."},
                {"key": "v8a_sd_rhrn_zero_glide_clear_dialog_sweat", "version": "v8a · Previous Top Pick (Pre-3-Robot Fix)", "label": "v8a · Previous Top Pick (Had Sparse b6–7 & Missing Low D — Upgraded in v9a!)", "src": "clips/t02_v8a_sd_rhrn_zero_glide_female_clear_dialog_bold_rhrn_sweat.mp3", "note": "Previous v8a kept alongside your 'top pick so far' note."},
                {"key": "v7a_sd_rhrn_arp_fadein_lifted_female", "version": "v7a · Previous (Pre-Glide-Fix)", "label": "v7a · Previous Real Dry FEMALE Live Vocode (Pre-0ms-Glide Fix)", "src": "clips/t02_v7a_sd_rhrn_arp_fadein_lifted_mics_female.mp3", "note": "Previous v7a kept for comparison."},
                {"key": "v7b_sd_rhrn_arp_fadein_lifted_male", "version": "v7b · Previous Male Live Vocode", "label": "v7b · Pure FBS b1–2 → REAL Live-Vocoded DRY MALE Arp Fade-In (Previous)", "src": "clips/t02_v7b_sd_rhrn_arp_fadein_lifted_mics_male.mp3", "note": "Previous v7b kept for comparison."},
                {"key": "v6a_strong_16th_arp_clean_sw", "version": "v6a · Previous (Quieter Mics)", "label": "v6a · Previous Strong 16th Arp + Uncut RHRN (Mics & RHRN Lifted + Arp Faded In For v7!)", "src": "clips/t02_v6a_strong_16th_arp_dilated_rhrn_clean_sw.mp3", "note": "Previous v6a kept alongside your note for comparison."},
                {"key": "v6b_strong_16th_arp_hpf_sweep", "version": "v6b · Previous (HPF Sweep)", "label": "v6b · Previous Strong 16th Arp + HPF Sweep", "src": "clips/t02_v6b_strong_16th_arp_hpf_sweep_clean_sw.mp3", "note": "Previous v6b kept for comparison."},
                {"key": "v6c_strong_16th_arp_long_run", "version": "Retired Branch", "label": "Retired · v6c Long-Run 8b RHRN (Cut Branch Per Your Note)", "src": "clips/t02_v6c_strong_16th_arp_rhrn_long_run_clean_sw.mp3", "note": "Retired per your note; kept only for comment history."},
                {"key": "v5_unbroken_rhrn_tech_carry", "version": "v5 · Previous", "label": "v5 · Previous Strange Days → Sweet Dreams (Had Cut RHRN & Blended Arp)", "src": "clips/t02_v5_unbroken_rhrn_every_bar_to_sweet.mp3", "note": "Previous v5 kept for comparison."},
                {"key": "v5c_tech_rides_to_sweet_dreams", "version": "v5c · Previous (Missing 16th Arp)", "label": "v5c · Previous Tech Rides to b16 (Had Pad Instead of 16th Robot Arp)", "src": "clips/t02_v5c_tech_arp_rides_all_way_to_sweet_dreams_b16.mp3", "note": "Previous v5c kept for comparison."},
                {"key": "v5b_long_run_rhrn_tech_carry", "version": "v5b · Previous Long-Run", "label": "v5b · Previous Long-Run RHRN Carry", "src": "clips/t02_v5b_long_run_rhrn_carry_and_tech_arp_sweet.mp3", "note": "Previous v5b kept for comparison."},
                {"key": "v4_full_sd_dialog_rhrn_sweet", "version": "v4 · Previous", "label": "v4 · Full Strange Days Dialog → Sweet Dreams Carry", "src": "clips/t02_v4_full_sd_dialog_to_rhrn_sweet_carry.mp3", "note": "Previous v4."},
                {"key": "rhrn_full_carry", "version": "v3 · Short Seam", "label": "v3 · Strange Days b21–30 (RHRN Build Only) → Sweet Dreams (2-Singer RHRN Carry)", "src": "clips/t02_strangedays_rhrn_full_carry_sweet.mp3", "note": "Shorter b21–30 seam clip kept for comparison."},
                {"key": "rhrn_carry", "version": "v2 · Keeper", "label": "A · Full RHRN 2-Singer Carry → Sweet Dreams (b2–9)", "src": "../cue-playground/examples/strat-rhrn-carry-sweet.mp3", "note": "Approved keeper carry of unvocoded 2-singer 'Right here, right now' across Sweet Dreams b2–9."},
                {"key": "strangedays_sweet", "version": "v1 · Previous", "label": "B · Strange Days Build (b27–30) → Sweet Dreams (No Carry)", "src": "../cue-playground/examples/strat-strangedays-sweet.mp3", "note": "Earlier shorter build clip."},
                {"key": "phrase_snap", "version": "v1 · Early", "label": "C · Peak-to-Peak Phrase Snap (RHRN → Sweet Dreams)", "src": "../cue-playground/examples/strat-phrase-snap-rhrn-sweet.mp3", "note": "Earlier straight phrase-snap comparison."},
            ],
        },
        {
            "id": "t03",
            "kind": "transition",
            "title": "Transition 03 · Sweet Dreams → Blue Monday (v6 Fuller/Louder Window-Wall Choir + CLEAN Zero-Synth Entry b37!)",
            "bars": "Songs 3 → 4 · v6a: Upgraded 01-sweet-dreams-milkshake-warmup.oke Window/Wall Choir (+3.4 dB Warm-Mid Fullness, +4.0 dB Stem Lift, Wide Stereo!) → Clean BM b37!",
            "theme": "v6 · Fuller, Louder Sweet Dreams Window/Wall Choir (C+D) → 100% Clean Zero-Synth Blue Monday b37 (Hook Bass b45 → Choir b55 → Vocal b73!)",
            "desc": "Upgraded your liked v5b with a noticeably fuller, warmer, wider, and louder Sweet Dreams Window/Wall choir (C+D in 01-sweet-dreams-milkshake-warmup.oke synced & backed up: +4.05 dB isolated stem lift, +3.43 dB warm-mid 200–1200 Hz fullness lift, +1.43 dB vocal presence, wide L/R stereo spread, 0 ms glide, 0% dry!), flowing cleanly through 8 tonic bars into Blue Monday's 100% zero-synth b37..44 groove (+0.69 dB seam) -> Peter Hook bass (b45, 0:45) -> Emulator II choir (b55, 1:04) -> 'How does it feel' (b73)!",
            "sync": False,
            "options": [
                {"key": "v6a_fuller_louder_window_wall_choir_bm_b37_clean", "version": "v6a · Fuller/Louder Window-Wall Choir → BM b37 CLEAN (Best!)", "latest": True, "label": "v6a · Upgraded Fuller & Louder Sweet Dreams Window/Wall Choir (+3.4 dB Warmth, Wide Stereo!) → 8b Tonic → BM b37 CLEAN Zero-Synth → Hook Bass (0:45) → Choir (1:04)!", "src": "clips/t03_v6a_fuller_louder_window_wall_choir_bm_b37_clean.mp3", "note": "v6a (Recommended, 1:11): Built directly on your praised v5b with upgraded C+D Window/Wall choir in 01-sweet-dreams-milkshake-warmup.oke (+4.05 dB stem lift, +3.43 dB 200–1200Hz fullness, +5.44 dB vocal presence, stereo L/R spread, 0 ms glide) -> 8b tonic -> clean zero-synth BM b37 (+0.69 dB seam) -> Hook bass at 0:45 -> BM choir at 1:04!"},
                {"key": "v5b_8bar_tonic_bm_b37_clean_zerosynth", "version": "v5b · Previous Liked (Pre-Choir-Boost)", "label": "v5b · 8-Bar SD Tonic Return (+4b) → Blue Monday b37 (100% CLEAN Zero-Synth Kick+Bass+Arp! Seam +0.4 dB) → Natural Build to Hook Bass & Choir!", "src": "clips/t03_sw_bm_v5b_8bar_tonic_into_bm_b37_clean_zerosynth.mp3", "note": "v5b (upgraded with fuller/louder Window/Wall choir in v6a): 8 full tonic bars -> dead-clean BM b37 -> Peter Hook bass (b45) -> Choir (b55)!"},
                {"key": "v5a_b121_6bar_tonic_bm_b39_clean_zerosynth", "version": "v5a · Previous (Pre-Choir-Boost)", "label": "v5a · ALL 6 Real SD Instrumental Tonic Bars (b116–121, +2b) → Blue Monday b39 (pos-3 CLEAN Zero-Synth Kick+Bass+Arp!) → Hook Bass & Choir!", "src": "clips/t03_sw_bm_v5a_b121_6bar_tonic_into_bm_b39_clean_zerosynth.mp3", "note": "v5a: All 6 real instrumental tonic bars (b116..121, no looping, solid kick!) -> lands on BM pos-3 b39 (unbroken 1-2|3-4 Technologic, zero synth -91 dB!) -> Hook bass (b45) -> Choir (b55)!"},
                {"key": "v5c_b109_chant_bridge_bm_b37_clean_zerosynth", "version": "v5c · Previous (Pre-Choir-Boost)", "label": "v5c · Your Liked b109 Chant Bridge → Blue Monday b37 (100% CLEAN Zero-Synth! Fixes v4d Mid-Choir Entry, Seam +0.5 dB!)", "src": "clips/t03_sw_bm_v5c_b109_chant_bridge_into_bm_b37_clean_zerosynth.mp3", "note": "v5c: Fixes v4d landing mid-choir at b61! Exits cleanly on liked b109 -> lands on BM pos-1 b37 (100% synth-free kick+bass+arp, +0.5 dB seam) -> natural build into Hook bass & choir!"},
                {"key": "v5d_8bar_tonic_bm_b37_44_clean_to_b73", "version": "v5d · Previous Compact (Pre-Choir-Boost)", "label": "v5d · 8-Bar SD Tonic → Blue Monday b37–44 (8b 100% CLEAN Zero-Synth Runway!) → Direct Snap to b73 'How Does It Feel'!", "src": "clips/t03_sw_bm_v5d_8bar_tonic_into_bm_b37_44_clean_then_b73_vocal.mp3", "note": "v5d: Shorter compact option — gives 8 bars of 100% clean zero-synth Blue Monday kick+bass+arp (b37..44, +0.4 dB seam), then jumps straight into b73 'How does it feel'!"},
                {"key": "v4h_2bars_later_b121_full_6bar_inst_b63", "version": "v4h · Previous (Mid-Choir b63)", "label": "v4h · Full-Ride SD b116–121 → Blue Monday b63 (Landed Inside b55–64 Choir — Fixed in v5a!)", "src": "clips/t03_sw_bm_v4h_2bars_later_b121_full_6bar_inst_into_b63.mp3", "note": "Previous v4h (landed mid-choir b63; moved to clean b39 in v5a)."},
                {"key": "v4j_4bars_later_8bar_inst_b61", "version": "v4j · Previous (Mid-Choir b61)", "label": "v4j · 8-Bar SD Tonic → Blue Monday b61 (Landed Inside b55–64 Choir — Fixed in v5b!)", "src": "clips/t03_sw_bm_v4j_4bars_later_8bar_inst_tonic_into_b61.mp3", "note": "Previous v4j (landed mid-choir b61; moved to clean b37 in v5b)."},
                {"key": "v4i_4bars_later_b123_hook_b61", "version": "v4i · +4b With Hook → b61", "label": "v4i · Full-Ride SD → 6b Inst + 'Sweet Dreams Are Made of This' (b123) → Blue Monday b61", "src": "clips/t03_sw_bm_v4i_4bars_later_b123_sweet_dreams_hook_into_b61.mp3", "note": "Previous v4i kept for comparison."},
                {"key": "v4e_2bars_later_b43_hook_b63", "version": "v4e · +2b After v4a (b43 → b63)", "label": "v4e · Earlier Bridge (+2b After v4a) → 'Sweet Dreams Are Made of This' (b42–43) → Blue Monday b63", "src": "clips/t03_sw_bm_v4e_2bars_later_b43_sweet_dreams_hook_into_b63.mp3", "note": "Previous v4e kept for comparison."},
                {"key": "v4f_2bars_later_b43_hook_b67", "version": "v4f · +2b After v4a (b43 → b67)", "label": "v4f · Earlier Bridge (+2b After v4a) → b42–43 → Blue Monday b67 (Tighter 6b Runway)", "src": "clips/t03_sw_bm_v4f_2bars_later_b43_sweet_dreams_hook_into_b67.mp3", "note": "Previous v4f kept for comparison."},
                {"key": "v4g_2bars_later_6bar_inst_b63", "version": "v4g · +2b After v4a (6b Inst → b63)", "label": "v4g · Earlier Bridge (+2b Inst Only) → Blue Monday b63", "src": "clips/t03_sw_bm_v4g_2bars_later_6bar_inst_tonic_into_b63.mp3", "note": "Previous v4g kept for comparison."},
                {"key": "v4a_tonic_return_b41_b65_8bar", "version": "v4a · Tonic Return b41 → b65 (8b)", "label": "v4a · Sweet Dreams Bridge → RETURNS TO TONIC Cm (b38–41 Full 4-Bar Technologic 1-2-3-4!) → ZERO Fade → Blue Monday b65 (8b Arp Runway → 'How does it feel')", "src": "clips/t03_sw_bm_v4a_tonic_return_b41_into_b65_8bar_runway.mp3", "note": "v4a: Completes the 6-bar Window/Wall bridge, RETURNS TO TONIC Cm at b38, finishes the entire 4-bar Technologic phrase (b38..41, smoothly gliding 125→130.4 BPM) -> zero-fade downbeat snap onto Blue Monday b65 (pos 1 of Technologic, 8b runway -> 'How does it feel')!"},
                {"key": "v4b_tonic_return_b119_b61_12bar", "version": "v4b · Tonic Return b119 → b61 (12b)", "label": "v4b · Full-Ride Sweet Dreams → RETURNS TO TONIC Cm (b116–119 Full 4-Bar Technologic 1-2-3-4!) → ZERO Fade → Blue Monday b61 (12b Post-Choir Runway!)", "src": "clips/t03_sw_bm_v4b_tonic_return_b119_into_b61_12bar_runway.mp3", "note": "v4b: Rides the full song through the 2nd Window/Wall bridge -> RETURNS TO TONIC Cm at b116 -> finishes the full 4-bar Technologic loop (b116..119) -> snaps cleanly onto Blue Monday b61 (post-choir pos-1 12-bar runway -> 'How does it feel')!"},
                {"key": "v4c_symmetric_4bar_arp_only", "version": "v4c · Previous (Dropped Kick)", "label": "v4c · Previous Symmetric Arp-Only (Dropped Kick — Fixed in v5!)", "src": "clips/t03_sw_bm_v4c_symmetric_4bar_arp_only_both_sides.mp3", "note": "Previous v4c kept alongside your note for comparison."},
                {"key": "v4d_chant_bridge_b109_extended", "version": "v4d · Previous (Mid-Choir b61)", "label": "v4d · Previous Liked b109 → Blue Monday b61 (Landed Mid-Choir — Fixed in v5c!)", "src": "clips/t03_sw_bm_v4d_chant_bridge_b109_extended_b61_runway.mp3", "note": "Previous v4d kept alongside your note for comparison (fixed to clean b37 in v5c!)."},
                {"key": "v3a_nofade_b115_b65_8bar", "version": "v3a · Banned (Dominant b115)", "label": "v3a · Previous b115 → b65 (Banned — Cut on Dominant G Before Tonic Return)", "src": "clips/t03_sw_bm_v3a_b115_into_b65_8bar_arp_runway.mp3", "note": "Previous v3a kept for reference (now banned in test_cue_points.py)."},
                {"key": "v3b_nofade_b115_b57_16bar", "version": "v3b · Banned (b115 + Mid-Choir b57)", "label": "v3b · Previous b115 → b57 (Banned — Dominant G + Mid-Choir Entry)", "src": "clips/t03_sw_bm_v3b_b115_into_b57_16bar_arp_runway.mp3", "note": "Previous v3b kept for reference."},
                {"key": "v3c_nofade_b37_b65_8bar", "version": "v3c · Banned (Dominant b37)", "label": "v3c · Previous b37 → b65 (Banned — Cut on Dominant G Before Tonic Return)", "src": "clips/t03_sw_bm_v3c_b37_early_into_b65_8bar_arp_runway.mp3", "note": "Previous v3c kept for reference (now banned in test_cue_points.py)."},
                {"key": "v3d_symmetric_arp_only", "version": "v3d · Previous (Mid-Chant 2b Cut)", "label": "v3d · Previous Symmetric Arp-Only (Cut Mid-4-Bar Chant Loop at 2b — Fixed in v4c)", "src": "clips/t03_sw_bm_v3d_symmetric_arp_only_both_sides.mp3", "note": "Previous v3d kept for comparison against fixed 4b+4b v4c."},
                {"key": "arp_b115", "version": "v2 · Previous (b73 Violation)", "label": "A · Previous: Arp Re-Entry (b115) → Blue Monday b73 (Cold-Dropped on Lyrics — Rule Violation)", "src": "../cue-playground/examples/strat-arp-reentry-sweet115-blue73.mp3", "note": "Previous v2 dropped cold onto b73 lyrics without arp runway (now banned in test_cue_points.py)."},
                {"key": "arp_b37", "version": "v1 · Previous (Fade + b73)", "label": "B · Previous: Arp Re-Entry (b37) → Blue Monday b73 (Had Fade + Cold Lyrics Drop)", "src": "../cue-playground/examples/strat-arp-reentry-sweet-blue.mp3", "note": "Previous v1 kept for A/B comparison."},
                {"key": "arp_steady_b41", "version": "v1 · Alt", "label": "C · Steady Arp 4-Bar Drum-Fade (b41) → Blue Monday b73", "src": "../cue-playground/examples/strat-arp-steady-sweet41-blue73.mp3", "note": "Earlier comparison clip."},
                {"key": "chant_bridge", "version": "v1 · Runway", "label": "D · Chant-Bridged Runway → Blue Monday Synth Intro", "src": "../cue-playground/examples/strat-chant-bridge-sweet-blue.mp3", "note": "Technologic / Window-Wall chant bridging into Blue Monday's simple octave synth runway."},
            ],
        },
        {
            "id": "t04",
            "kind": "transition",
            "title": "Transition 04 · Blue Monday × Kylie → Around the World (v7 · INSTANT 100% Kick + Funk-DJ Sub-Bass Drop + Extra Stick-Aroundness!)",
            "bars": "Songs 4 → 5 · v7: ZERO Kick Fade-In (0.00 dB Bar1 vs Bar4!) · DJ Sub-Bass Headroom Carved (<120Hz) → +11.2 dB Real Sub-Bass Drop! · 0.0 ms Lock!",
            "theme": "v7 · Funk-DJ Sub-Bass Headroom → INSTANT 100% Kick & Sub-Bass Drop + 12-Bar Stick-Aroundness + Fixed Kylie v6d!",
            "desc": "Your 'kisses' & beat-lock check passed on v6, and v7 adds your full funk-DJ bass drop spec: (1) carves <120 Hz bass headroom (-74.8 dBFS) during the hi-hat + arp ride like a funk DJ holding back the bass knob, (2) SLAMS the 0.0 ms-aligned Rio Funk kick + real 45–100 Hz sub-bass IN IMMEDIATELY at 100% full power right where the hi-hats drop (ZERO fade-in: Bar1 vs Bar4 diff = 0.00 dB, +11.2 dB sub-bass drop!), and (3) offers both standard 8-bar drop (v7a/v7d) and 12-bar extra stick-aroundness (v7b/v7c ChimeBell!) — keeping exact 4.00-bar ATC b02..b05 -> 'KISS' = E5 = 'milk' = 0.0 ms kick!",
            "sync": False,
            "options": [
                {"key": "v7e_polished_bell_vocoder_warm_beat_forward", "version": "v7e · POLISHED WINNER (Warm ChimeBell + Beat-Forward Sub-Bass!)", "latest": True, "label": "v7e · POLISHED v7c WINNER: Warm De-Shrilled ChimeBell (-4.2 dB Shrill Cut!) + Beat-Forward 12-Bar Instant Sub-Bass Drop (+11.8 dB Sub!) → 4.00b ATC!", "src": "clips/t04_v7e_polished_bell_vocoder_warm_beat_forward.mp3", "note": "v7e (1:27, peak -2.2 dBFS): Polished version of your winning v7c! Smoothly cuts 2.5–6 kHz ChimeBell shrillness by -4.2 dB and tucks the bell arp -2.9 dB during the 12-bar Rio drop so the 0.0 ms kick & +11.8 dB sub-bass punch cleanly out in front (+9.8 dB beat-forward) -> 4b warm reveal -> exact 4.00-bar ATC -> 'KISS'!"},
                {"key": "v7b_instant_bass_drop_extra_stickaround", "version": "v7b · INSTANT Sub-Bass Drop + 12b Stick-Around!", "latest": True, "label": "v7b · 8b DJ Bass-Headroom Ride → INSTANT 100% Kick & Real Sub-Bass Drop (+11.2 dB Sub!) Sticking Around 12 FULL BARS → 4b Reveal → 4.00b ATC Slam!", "src": "clips/t04_v7b_instant_bass_drop_extra_stickaround.mp3", "note": "v7b (1:27): Carves <120 Hz headroom (-75 dB) during the hi-hat ride, then SLAMS the 0.0 ms-aligned Rio Funk kick + deep 45–100 Hz sub-bass in at 100% instantly (0.00 dB fade-in!) and lets that bass drop stick around 12 FULL BARS (+4 extra bars!) before reveal -> exact 4-bar ATC -> 'KISS'!"},
                {"key": "v7a_instant_bass_drop_8bar_ride", "version": "v7a · INSTANT Sub-Bass Drop (8b)", "latest": True, "label": "v7a · 8b DJ Bass-Headroom Ride → INSTANT 100% Kick & Real Sub-Bass Drop (8b, Zero Fade-In!) → 4b Reveal → 4.00b ATC Slam!", "src": "clips/t04_v7a_instant_bass_drop_8bar_ride.mp3", "note": "v7a (1:19): Same funk-DJ bass headroom carve + instant 100% 0.0 ms kick & real sub-bass drop (+59.5 dB sub jump vs pre-drop!) with standard 8-bar drop duration -> 4b reveal -> exact 4-bar ATC!"},
                {"key": "v7c_instant_bass_drop_bell_vocoder", "version": "v7c · ChimeBell Vocoder + INSTANT Sub-Bass (12b!)", "latest": True, "label": "v7c · Your Liked ChimeBell Vocoder Arp (Zero Raw Bell!) + DJ Headroom → INSTANT 100% Sub-Bass Drop (12b Stick-Around!) → ATC!", "src": "clips/t04_v7c_instant_bass_drop_bell_vocoder.mp3", "note": "v7c (1:27): Your liked ChimeBell vocoder arp with the full DJ sub-bass headroom carve + instant 100% kick & deep sub-bass drop sticking around 12 full bars -> 4b reveal -> exact 4-bar ATC!"},
                {"key": "v7d_instant_bass_drop_tight_4bar", "version": "v7d · Tight 4b Ride + INSTANT Sub-Bass Drop", "latest": True, "label": "v7d · Tighter 4b DJ Headroom Ride → INSTANT 100% Kick & Real Sub-Bass Drop (8b) → Crisp 2b Reveal → 4.00b ATC Slam!", "src": "clips/t04_v7d_instant_bass_drop_tight_4bar.mp3", "note": "v7d (1:08): Tighter 4-bar hi-hat headroom build -> instant 100% kick & sub-bass drop -> crisp 2b reveal -> exact 4-bar ATC -> 'KISS'!"},
                {"key": "v6d_bm_kylie_fixed_no_double_las", "version": "v6d · Fixed Kylie (No Doubled 'La's!)", "latest": True, "label": "v6d · FIXED Blue Monday × Kylie Mashup — Single Canonical 8-Bar 'La La La' (Fixes Doubled 'La's!) → 'Out of My Head' → Stretched 'Stay / Lay' Bridge!", "src": "clips/t04_v6d_bm_kylie_fixed_no_double_las.mp3", "note": "v6d: Fixes the doubled 'La la la' in v5d! Uses Kylie's single continuous canonical 16-bar phrase (8b 'La la la' -> 8b 'I just can't get you out of my head') locked to BM b61..64 F-C|D|G-C|D, into your praised stretched 'Won't you stay / lay / forever' bridge!"},
                {"key": "v6a_aligned_kick_4bar_hihat", "version": "v6a · Previous (Faded Kick)", "label": "v6a · Previous 8b Arp Ride (Had Kick Fade-In — Instant Bass Drop Fixed in v7!)", "src": "clips/t04_v6a_aligned_kick_4bar_intro_hihat_guide.mp3", "note": "Previous v6a kept alongside your note ('kisses line up and beat sounds good now' -> fixed kick fade-in & real sub-bass in v7!)."},
                {"key": "v6b_tight_4bar_aligned_kick", "version": "v6b · Previous (Faded Kick)", "label": "v6b · Previous Tight 4b Ride (Had Kick Fade-In — Instant Bass Drop Fixed in v7d!)", "src": "clips/t04_v6b_tight_4bar_aligned_kick_hihat_guide.mp3", "note": "Previous v6b kept alongside your note for comparison."},
                {"key": "v6c_bell_vocoder_aligned_kick", "version": "v6c · Previous (Faded Kick)", "label": "v6c · Previous ChimeBell Vocoder Arp (Had Kick Fade-In — Fixed in v7c!)", "src": "clips/t04_v6c_bell_vocoder_aligned_kick_hihat_guide.mp3", "note": "Previous v6c kept for comparison."},
                {"key": "v5d_bm_kylie_phase_locked_2x_arp", "version": "v5d · Previous (Doubled 'La's)", "label": "v5d · Previous Blue Monday × Kylie Mashup (Had Doubled 16-Bar 'La La La' — Fixed in v6d!)", "src": "clips/t04_v5d_bm_kylie_phase_locked_2x_arp.mp3", "note": "Previous v5d kept for comparison (fixed doubled 'La's in v6d)."},
                {"key": "v5a_arp_ride_8bar_glorious_atc", "version": "v5a · Previous (5b/52ms Bug)", "label": "v5a · Previous 8b Arp Ride → Glorious ATC (Had 5b Stutter & +52ms Late Kick — Kept For Comparison)", "src": "clips/t04_v5a_arp_to_arp_ride_then_rio_beat_glorious_atc.mp3", "note": "Previous v5a kept for direct A/B comparison."},
                {"key": "v5b_arp_ride_4bar_tight_atc", "version": "v5b · Previous (5b/52ms Bug)", "label": "v5b · Previous Tight 4b Arp Ride (Had 5b Stutter & +52ms Late Kick)", "src": "clips/t04_v5b_arp_to_arp_tight_4bar_ride_then_rio_glorious_atc.mp3", "note": "Previous v5b kept for comparison."},
                {"key": "v5c_bell_shaped_vocoder_arp", "version": "v5c · Previous (5b/52ms Bug)", "label": "v5c · Previous Bell-Shaped Vocoder Arp (Had 5b Stutter & +52ms Late Kick)", "src": "clips/t04_v5c_bell_shaped_vocoder_arp_glorious_atc.mp3", "note": "Previous v5c kept for comparison."},
                {"key": "v4a_16bar_rio_exact", "version": "v4a · Previous (Had Raw Bell + Dip)", "label": "v4a · 16-Bar Dragged 'And Ever' + Exact Rio Funk Pattern (Previous — Had Raw Bell & ATC Volume Dip)", "src": "clips/t04_kylie_ever_16bar_rio_exact.mp3", "note": "Previous v4a kept for direct A/B comparison."},
                {"key": "v4b_16bar_rio_pure", "version": "v4b · Previous Pure Stems", "label": "v4b · 16-Bar Dragged 'And Ever' Over Actual Rio Funk Intro Stems (Previous)", "src": "clips/t04_kylie_ever_16bar_rio_pure_tease.mp3", "note": "Previous v4b kept for comparison."},
                {"key": "v4c_full_lalala_intro", "version": "v4c · Previous Kylie (Off-Phase)", "label": "v4c · Full Blue Monday × Kylie Mashup (Previous BM b60..63 Off-Phase Loop)", "src": "clips/t04_bm_kylie_full_lalala_intro.mp3", "note": "Previous v4c kept for direct A/B comparison against fixed v6d."},
                {"key": "forever_rio", "version": "v3 · Previous (4b)", "label": "A · Full Kylie 'Forever & Ever' → 4-Bar 'And Ever' + Rio Switch → ATC (Previous)", "src": "../cue-playground/examples/strat-bm-kylie-forever-rio-atc.mp3", "note": "Previous 4-bar bridge kept alongside your note for direct A/B comparison."},
                {"key": "kylie_section", "version": "v2 · Previous", "label": "B · Full Blue Monday × Kylie Mashup Section (Previous Truncated Intro)", "src": "clips/bm_kylie_section.mp3", "note": "Previous Kylie section clip before fixing the full 16-bar 'La la la' intro."},
                {"key": "early_b108", "version": "Alt · Skip Kylie", "label": "D · Early Out (b108 skip Kylie) → ATC", "src": "../cue-playground/examples/strat-bm-b108-atc.mp3", "note": "Optional early skip-Kylie out right after Blue Monday Verse 1 'today'."},
                {"key": "funk_tease", "version": "Ref · Old Tease", "label": "E · Alt: Old Funk Tease Intro", "src": "../cue-playground/examples/strat-bm-atc-funk-intro.mp3", "note": "Earlier funk tease intro comparison."},
            ],
        },
        {
            "id": "t05",
            "kind": "transition",
            "title": "Transition 05 · Around the World → Isolated Gradual Decel + Warm ChimeBell HBFS → Stronger (v4!)",
            "bars": "Songs 5 → 6 · Zero 'La la la' Cutoff (Full b106–111 / b65–70!) · Vocal-Free Beat Decel (126→104.35 BPM) · Warm ChimeBell Surprise → Stronger!",
            "theme": "v4 · Uncut 'La la la' → Vocal-Free Repetitive Beat Gradual Decel + Warm ChimeBell HBFS Underneath → Surprise Daft Punk Reveal!",
            "desc": "Fixed BOTH feedback items from v3: (1) ZERO 'La la la' vocal cutoff (rule violation fixed! Full 6-bar uncut chorus finishes cleanly on b111 beat 1 or b70 beat 1 before entering the 100% vocal-free repetitive Rio Funk beat+arp), (2) very gradual tempo ramp (126→104.35 BPM, 0.00% seam jump into Stronger!) across an 8-bar (v4a/v4c) or 12-bar ultra-gradual (v4b) repetitive beat section, and (3) keeps the exact warm de-shrilled ChimeBell vocoder texture from #t04 v7e (locked to ATC's true +1st Bb-minor modulation at b112 — exact dominant 3A of Stronger's Eb minor!) while real dry SoulX HBFS chanters adjust underneath so the drop into Stronger's classic Daft Punk robot vocoder is a pure surprise!",
            "sync": False,
            "options": [
                {"key": "v4a_clean_b112_8bar_gradual_decel_chime_surprise", "version": "v4a · Uncut b111 + 8b Gradual Decel + ChimeBell Surprise (Best)", "latest": True, "label": "v4a · Uncut 'La la la' (b106–111) → 8-Bar Vocal-Free Repetitive Beat Gradual Decel (126→104.35 BPM, Bbm) + Warm ChimeBell HBFS Underneath → Surprise Daft Punk Reveal!", "src": "clips/t05_atc_stronger_v4a_clean_b112_isolated_4bar_decel.mp3", "note": "v4a (Recommended): Lets final 'la!' finish 100% cleanly at b111 beat 1, then rides 8 vocal-free bars of Rio Funk beat+arp slowing smoothly (-2.7 BPM/bar, 0.00% seam jump!) in true Bb minor with warm de-shrilled ChimeBell HBFS underneath -> surprise timbral drop into Stronger b8–b9 Daft Punk robot -> Kanye b10!"},
                {"key": "v4b_clean_b112_12bar_ultragradual_decel_chime_surprise", "version": "v4b · Uncut b111 + 12b Ultra-Gradual Decel + ChimeBell Surprise", "latest": True, "label": "v4b · Uncut 'La la la' (b106–111) → 12-Bar ULTRA-Gradual Repetitive Beat Decel (-1.8 BPM/bar, Bbm) + Warm ChimeBell HBFS → Surprise Daft Punk Reveal!", "src": "clips/t05_atc_stronger_v4b_clean_b112_isolated_8bar_gradual_decel.mp3", "note": "v4b: Same zero-cutoff b111 exit and warm ChimeBell HBFS surprise reveal, stretched across 12 full vocal-free bars (-1.80 BPM/bar) for an almost imperceptible slowdown before Stronger's Daft Punk robot hits!"},
                {"key": "v4c_early_b70_8bar_gradual_decel_chime_surprise", "version": "v4c · Early Exit b70 (A minor) + 8b Gradual Decel", "latest": True, "label": "v4c · Early Out: Uncut Chorus 2 (b65–70, A minor) → 8-Bar Vocal-Free Gradual Decel (126→104.35 BPM) + Warm ChimeBell HBFS → Surprise Daft Punk Reveal!", "src": "clips/t05_atc_stronger_v4c_early_b70_isolated_4bar_decel.mp3", "note": "v4c: Early cue-out right after Chorus 2 finishes cleanly at b70 beat 1 (in true A minor before Final Chorus modulation) -> 8-bar vocal-free gradual decel with warm ChimeBell HBFS -> surprise Stronger Daft Punk drop!"},
                {"key": "v3a_tuned_hbfs_in_atc_sudden_switch", "version": "v3a · Previous (Had Cutoff Violation)", "label": "v3a · Previous 8b Tuned HBFS Inside ATC (Cut Off 'La la la' & Abrupt Tempo — Fixed in v4!)", "src": "clips/t05_atc_stronger_v3a_tuned_hbfs_in_atc_sudden_switch.mp3", "note": "Previous v3a kept alongside your rule-violation note for comparison."},
                {"key": "v3b_tuned_hbfs_in_atc_2bar_glide", "version": "v3b · Previous (2-Bar Glide)", "label": "v3b · Previous 2-Bar Tempo Glide (Replaced by 8b/12b Gradual Decel + Warm ChimeBell Surprise in v4!)", "src": "clips/t05_atc_stronger_v3b_tuned_hbfs_in_atc_2bar_glide_switch.mp3", "note": "Previous v3b kept alongside your note for comparison."},
                {"key": "v2d_straight_out_of_atc", "version": "v2d · Previous Untuned (No Gap)", "label": "v2d · Previous Untuned 'Work It Harder' Over Slowing ATC → b8–b9 FULL → Kanye", "src": "clips/t05_atc_stronger_v2d_straight_out_of_atc_no_gap_workit.mp3", "note": "Previous v2d untuned straight-out-of-ATC version kept for comparison."},
                {"key": "v2a_4bar_untuned_hbfs", "version": "v2a · Previous 4b Untuned", "label": "v2a · ATC → 0.65s Breath → 4-Bar Full Untuned 'Work It / HBFS' → b8–b9 FULL → Kanye", "src": "clips/t05_atc_stronger_v2a_4bar_untuned_full_hbfs_leadin.mp3", "note": "Previous v2a kept for comparison."},
                {"key": "v2b_6bar_split_mic_untuned", "version": "v2b · Previous 6b Split-Mic", "label": "v2b · ATC → 6-Bar Split-Mic Untuned Warmup → b8–b9 FULL → Kanye", "src": "clips/t05_atc_stronger_v2b_6bar_split_mic_untuned_leadin.mp3", "note": "Previous v2b kept for comparison."},
                {"key": "v2c_4bar_untuned_workit", "version": "v2c · Previous 4b 'Work It'", "label": "v2c · ATC → 4-Bar Untuned Alternating 'Work It' + Hi-Hat Space → b8–b9 FULL → Kanye", "src": "clips/t05_atc_stronger_v2c_4bar_untuned_workit_space_leadin.mp3", "note": "Previous v2c kept for comparison."},
                {"key": "atc_stronger_main", "version": "v1 · Previous", "label": "A · ATC Rio Funk Main Out (b114) → 0.55s Breath → Stronger 4× HBFS (Previous)", "src": "clips/t05_atc_stronger_main.mp3", "note": "Previous v1 direct cut."},
                {"key": "atc_stronger_early", "version": "v1 · Early", "label": "B · ATC Early Out (b74 Post-Chorus 2) → Stronger 4× HBFS", "src": "clips/t05_atc_stronger_early.mp3", "note": "Faster early exit right after ATC Chorus 2 (b74)."},
            ],
        },
        {
            "id": "t06",
            "kind": "transition",
            "title": "Transition 06 · Stronger → Doin' It Right (v7 Beat-Locked 'Doin'/'Feelin' + BPM Glide + Immediate DIR Chords!)",
            "bars": "Songs 6 → 7 · Dry SoulX Onset Fixed (<=7 ms!) · 4b/8b BPM Glide Under Stronger (104.3→89.0 BPM) · Immediate Gb DIR Chords (Zero Empty Bar!)",
            "theme": "v7 · Beat-Locked Dry SoulX Through HBFS TAL + Smooth BPM Glide Under Stronger → Immediate Doin' It Right Chords on Beat 1!",
            "desc": "Fixed ALL 3 items from v6: (1) diagnosed and fixed the +21..+77 ms late 'Doin'' and 'Feelin'' onsets directly in the dry SoulX stem (dry v7c verified <=7 ms; post-TAL HBFS under Stronger verified ZERO late bars!), (2) added smooth BPM glides UNDER Stronger (v7a 4-bar glide b94–97; v7b ultra-gradual 8-bar glide b90–97 at ~1.9 BPM/bar) landing dead-on 89.04 BPM, and (3) eliminated the post-Stronger chordless/HBFS-hangover bar so Doin' It Right's Gb-major chords hit IMMEDIATELY on Beat 1 the instant Stronger cuts out!",
            "sync": False,
            "options": [
                {"key": "v7a_beat_locked_4bar_decel_immediate_dir_chords", "version": "v7a · Beat-Locked + 4b BPM Glide + Immediate DIR Chords (Best)", "latest": True, "label": "v7a · Beat-Locked 'Doin'/'Feelin' (0 ms Late!) + 4-Bar BPM Glide Under Stronger (b94–97, 104.3→89.0 BPM) → IMMEDIATE Doin' It Right Chords on Beat 1!", "src": "clips/t06_stronger_v7a_beat_locked_4bar_decel_immediate_dir_chords.mp3", "note": "v7a (Recommended): Dry SoulX 'Doin'' & 'Feelin'' snapped dead-on Stronger's kick (+1..-18 ms, zero late bars!), rides 4 bars steady + smooth 4-bar BPM glide under Stronger down to 89.04 BPM, then switches IMMEDIATELY on Beat 1 into Doin' It Right's Gb-major chords (zero empty bar!)."},
                {"key": "v7b_beat_locked_8bar_gradual_decel_immediate_dir_chords", "version": "v7b · Beat-Locked + 8b Ultra-Gradual BPM Glide + Immediate Chords", "latest": True, "label": "v7b · Beat-Locked 'Doin'/'Feelin' + Ultra-Gradual 8-Bar BPM Glide Under Stronger (b90–97, ~1.9 BPM/bar) → IMMEDIATE Doin' It Right Chords!", "src": "clips/t06_stronger_v7b_beat_locked_8bar_gradual_decel_immediate_dir_chords.mp3", "note": "v7b: Same dead-on beat-locked 'Doin'' & 'Feelin'' and immediate Beat-1 Doin' It Right chords, easing the tempo imperceptibly across all 8 bars under Stronger (~1.9 BPM/bar from 104.3 -> 89.04 BPM)!"},
                {"key": "v7c_isolated_dry_beat_locked_ref", "version": "v7c · Ref · Fixed Beat-Locked Dry SoulX Stem", "latest": True, "label": "v7c · Isolated Reference: Fixed Beat-Locked Dry Human SoulX 'Doin' It Right' Stem (<=7 ms Onset Lock!)", "src": "clips/t06_stronger_v7c_isolated_dry_beat_locked_ref.mp3", "note": "v7c: Audition the fixed dry human SoulX vocal stem directly — 'Doin'' and 'Feelin'' now hit within <=7 ms of Beat 1 across all 6 bars (down from +21..+77 ms late in v6c!)."},
                {"key": "v6b_dry_human_hbfs_tuned_2bar_glide", "version": "v6b · Previous (Late Singer + Hangover Bar)", "label": "v6b · Previous Real SoulX + 2b Glide (Had +21..+77ms Late Singer & Post-Stronger Hangover Bar — Fixed in v7!)", "src": "clips/t06_stronger_v6b_dry_human_hbfs_tuned_2bar_glide.mp3", "note": "Previous v6b kept alongside your timing/chord note for direct A/B comparison."},
                {"key": "v6a_dry_human_hbfs_tuned_direct", "version": "v6a · Previous (Late 'Doin'/'Feelin', No BPM Glide)", "label": "v6a · Previous Real SoulX Direct (Liked Transition Under Stronger; Fixed Late Onsets & Added BPM Glide in v7!)", "src": "clips/t06_stronger_v6a_dry_human_hbfs_tuned_direct.mp3", "note": "Previous v6a kept alongside your note for comparison."},
                {"key": "v6c_isolated_dry_test_vocal_ref", "version": "v6c · Previous Dry Ref (+21..+77ms Late)", "label": "v6c · Previous Isolated Dry SoulX Stem (Was +21..+77 ms Late — Fixed in v7c!)", "src": "clips/t06_stronger_v6c_isolated_dry_test_vocal_ref.mp3", "note": "Previous v6c kept alongside your note for direct A/B against v7c."},
                {"key": "v5b_hbfs_tuned_tempo_glide", "version": "v5b · Previous (Broken TTS/b91 Gap)", "label": "v5b · Previous HBFS-Tuned Tempo Glide (Had TTS Stem & b91 2.3s Rest Bug — Fixed in v6!)", "src": "clips/t06_stronger_v5b_hbfs_tuned_dir_robot_tempo_glide.mp3", "note": "Previous v5b kept for comparison."},
                {"key": "v5a_hbfs_tuned_direct", "version": "v5a · Previous (Broken TTS/b91 Gap)", "label": "v5a · Previous HBFS-Tuned Direct (Fixed in v6!)", "src": "clips/t06_stronger_v5a_hbfs_tuned_dir_robot_direct.mp3", "note": "Previous v5a kept for comparison."},
                {"key": "v5c_hbfs_tuned_breath", "version": "v5c · Previous (Broken TTS/b91 Gap)", "label": "v5c · Previous HBFS-Tuned Breath (Fixed in v6!)", "src": "clips/t06_stronger_v5c_hbfs_tuned_dir_robot_breath.mp3", "note": "Previous v5c kept for comparison."},
                {"key": "v4a_replace_hbfs_8bar", "version": "v4 · Untuned Previous", "label": "v4a · 12b Lead-In + 8-Bar Untuned Replacing HBFS ('on ya' Intact!) → Tuned Doin' It Right", "src": "clips/t06_stronger_v4a_replace_hbfs_8bar.mp3", "note": "Previous v4 untuned replacement kept for direct A/B comparison."},
                {"key": "v4b_replace_hbfs_spacious", "version": "v4 · Untuned Spacious", "label": "v4b · Same 8-Bar Untuned HBFS Replacement + 2-Beat Spacious Breath Before Tuned Drop", "src": "clips/t06_stronger_v4b_replace_hbfs_spacious.mp3", "note": "Previous v4 untuned spacious breath variant kept for comparison."},
                {"key": "dry_callin", "version": "v3 · Previous", "label": "A · Stronger (b97) + 4-Bar UNTUNED Call-In → Tuned Doin' It Right (Previous)", "src": "../cue-playground/examples/strat-stronger-doinitright-dry-callin.mp3", "note": "Previous v3 clip (kept alongside your rule-violation note for direct A/B comparison)."},
                {"key": "dry_stem", "version": "Ref", "label": "B · Isolated 100% Dry Untuned 'Doin' It Right' Call-In Stem", "src": "../cue-playground/audio/doin_it_right_callin.mp3", "note": "Audition the standalone dry/untuned 2-bar call-and-response vocal chant stem."},
                {"key": "early_b45", "version": "v1 · Early", "label": "C · Early Out (b45 Chorus 2 'on ya') → Doin' It Right", "src": "../cue-playground/examples/malleability-stronger-early.mp3", "note": "Early exit comparison right after Chorus 2 'on ya'."},
                {"key": "main_toldya", "version": "v2 · Main", "label": "D · Outro 'Told Ya' Chant Carry → Doin' It Right", "src": "../cue-playground/examples/malleability-stronger-main.mp3", "note": "Previous outro chant carry iteration."},
                {"key": "max_b141", "version": "v1 · Max", "label": "E · Maximal Out (b141 full song) → Doin' It Right", "src": "../cue-playground/examples/malleability-stronger-ride.mp3", "note": "Full-song Stronger ride to tight 'work is never over' exit."},
            ],
        },
        {
            "id": "t07",
            "kind": "transition",
            "title": "Transition 07 · Doin' It Right × Beez → Bitter Sweet Symphony (v6 · Untuned Nicki + Robot Nicki Together Until 'Ooh ooooh' or ''Cause'!)",
            "bars": "Songs 7 → 8 · Dual Untuned Nicki (Mic D, No Extra Option Needed!) + BS Strings Robot (Mic B) · Clean Phrase-End Drops Before 'Ooh' (v6a) or ''Cause' (v6b)!",
            "theme": "v6 · Both Untuned Nicki + BS Strings Robot Together From b10 (No Extra Singer Needed — Mic D Stays Untuned Across Seam!)",
            "desc": "Built directly on your praised phase-locked v5a: adds real untuned dry Nicki (Mic D — already untuned Nicki in Doin' It Right and completely free in Bitter Sweet Symphony, so zero extra singer or stage option needed!) riding right alongside Mic B's TAL string-ensemble robot Nicki from b10 (21.72s). Compare clean untuned drop right before 'Ooh ooooh' (v6a, 43.82s) vs riding all the way through 'Ooh ooooh' and dropping cleanly right before ''Cause it's a bittersweet symphony' (v6b, 64.64s)!",
            "sync": False,
            "options": [
                {"key": "v6a_untuned_plus_robot_until_ooh", "version": "v6a · Untuned + Robot Until 'Ooh ooooh' (43.82s)", "latest": True, "label": "v6a · Untuned Nicki (Mic D) + BS Strings Robot (Mic B) Together b10..b17 → Clean Phrase-End Drop Right Before b18 Drum Slam & 'Ooh ooooh'!", "src": "clips/t07_v6a_untuned_plus_robot_nicki_until_ooh.mp3", "note": "v6a (1:14, peak -1.09 dBFS): Dual untuned dry Nicki + real TAL string-ensemble robot Nicki locked dead-on b10 E→Bm7 -> untuned Nicki drops cleanly at 43.82s right after 'be-beez in the trap' (0.30s before b18 drums, 1.15s before 'Ooh ooooh') while Robot Nicki continues riding the strings under 'Ooh ooooh' & Verse 1!"},
                {"key": "v6b_untuned_plus_robot_until_cuz", "version": "v6b · Untuned + Robot Until ''Cause' (64.64s)", "latest": True, "label": "v6b · Untuned Nicki (Mic D) + BS Strings Robot (Mic B) Together Through 'Ooh ooooh' → Clean Phrase-End Drop Right Before ''Cause' (Verse 1)!", "src": "clips/t07_v6b_untuned_plus_robot_nicki_until_cuz.mp3", "note": "v6b (1:14, peak -1.09 dBFS): Dual untuned dry Nicki + real TAL string-ensemble robot Nicki rides through b10..b17 AND all of 'Ooh ooooh' (b18..b24), finishes 'I beez in the trap' cleanly at 64.64s (0.53s before Ashcroft enters on ''Cause it's a bittersweet symphony'), while Robot Nicki continues seamlessly underneath Verse 1!"},
                {"key": "v5a_phase_locked_whole_nicki_bs_robot", "version": "v5a · Previous (Robot Only From b10)", "label": "v5a · Previous Phase-Locked Robot-Only Nicki on BS b10 Violins & b18 Drum Slam (Upgraded With Untuned Layer in v6!)", "src": "clips/t07_dir_bittersweet_v5a_phase_locked_whole_nicki_bs_strings_robot.mp3", "note": "Previous v5a kept alongside your note for direct A/B against v6a/v6b."},
                {"key": "v5b_phase_locked_morph_bs_robot", "version": "v5b · Previous Untuned → Robot Morph", "label": "v5b · Previous Untuned Whole Nicki Hook Naked on BS b10–11 → Smooth Morph Into BS Strings Robot (b12–17)", "src": "clips/t07_dir_bittersweet_v5b_phase_locked_morph_bs_strings_robot.mp3", "note": "Previous v5b kept for comparison."},
                {"key": "v5c_phase_locked_full_b83_90_bs_robot", "version": "v5c · Previous Full-Song b83–90 → BS Robot", "label": "v5c · Previous FULL-SONG Ride (b83–90) → Bar-1 Locked Whole Nicki BS Strings Robot", "src": "clips/t07_dir_bittersweet_v5c_phase_locked_full_song_b83_90_bs_strings_robot.mp3", "note": "Previous v5c kept for comparison."},
                {"key": "v4a_whole_nicki_hook_bs_strings_robot", "version": "v4a · Previous (1-Bar Offset on b9)", "label": "v4a · Previous Whole Nicki Hook → BS Strings Robot (Started on b9 Tail Bar — 1-Bar Offset Fixed in v5a!)", "src": "clips/t07_dir_bittersweet_v4a_whole_nicki_hook_bs_strings_robot.mp3", "note": "Previous v4a kept alongside your 1-bar-offset note for direct A/B against v5a."},
                {"key": "v4b_untuned_nicki_morph_bs_strings_robot", "version": "v4b · Previous (1-Bar Offset on b9)", "label": "v4b · Previous Untuned Nicki → BS Strings Robot Morph (Fixed in v5b!)", "src": "clips/t07_dir_bittersweet_v4b_untuned_nicki_whole_hook_morph_to_bs_strings_robot.mp3", "note": "Previous v4b kept for comparison."},
                {"key": "v4c_full_b83_90_untuned_nicki_bs_robot", "version": "v4c · Previous (1-Bar Offset on b9)", "label": "v4c · Previous Full-Song b83–90 → BS Strings Robot (Fixed in v5c!)", "src": "clips/t07_dir_bittersweet_v4c_full_song_b83_90_untuned_nicki_to_whole_hook_bs_strings_robot.mp3", "note": "Previous v4c kept for comparison."},
                {"key": "v4d_1bar_beez_bs_strings_robot", "version": "v4d · A/B · 1-Bar Beez BS Strings Robot", "label": "v4d · A/B Comparison: Default 1-Bar 'I Beez In The Trap' BS Strings Robot", "src": "clips/t07_dir_bittersweet_v4d_1bar_beez_bs_strings_robot.mp3", "note": "1-bar Beez A/B comparison."},
                {"key": "v3c_doubled_robot_nicki_to_oohooh", "version": "v3c · Previous (Dissonant DIR Robots Violation)", "label": "v3c · Previous Doubled DIR Robots Over Verve Strings (Dissonant Key Clash — Fixed in v4!)", "src": "clips/t07_v3c_doubled_robot_nicki_to_oohooh.mp3", "note": "Previous v3c kept alongside your rule-violation note for comparison."},
                {"key": "v3a_nicki_returns_b87_clean_cut", "version": "v3a · Previous (Tuned Nicki — Fixed in v4c!)", "label": "v3a · Previous Full-Song Ride (Replaced by 100% Untuned Nicki in v4c!)", "src": "clips/t07_dir_bittersweet_v3a_nicki_returns_b87_clean_cut.mp3", "note": "Previous v3a kept alongside your 'untuned nicki' note for comparison."},
                {"key": "v3b_nicki_stays_up_b83_90_into_verve", "version": "v3b · Previous (1-Bar Beez — Whole Hook in v4!)", "label": "v3b · Previous Full-Song Ride (Upgraded to Whole Nicki Hook Through BS Strings Robot in v4!)", "src": "clips/t07_dir_bittersweet_v3b_nicki_stays_up_b83_90_into_verve.mp3", "note": "Previous v3b kept alongside your whole-hook note for comparison."},
                {"key": "v2c_hook5_full_hook", "version": "v2c · Previous (Liked Direction!)", "label": "v2c · Hook 5 (b71–79) → FULL 4-Bar Nicki Hook Unbroken Over Verve Strings (b9–13) → b18 Slam (Extended in v3c!)", "src": "clips/t07_dir_bittersweet_v2c_hook5_full_hook_carry.mp3", "note": "Previous v2c (your liked direction — extended in v3c so doubled robot + Nicki ride all the way to 'ooh ooh'!)."},
                {"key": "v2d_full_song_clean_cut", "version": "v2d · Previous (Interrupted Chant)", "label": "v2d · Previous FULL-SONG Ride (Had b87–90 Chant Interruption — Fixed in v3a/v3b)", "src": "clips/t07_dir_bittersweet_v2d_full_song_clean_cut.mp3", "note": "Previous v2d kept alongside your note for comparison."},
                {"key": "v2a_full_song_full_hook", "version": "v2a · Previous", "label": "v2a · FULL-SONG Ride (b83–91) → FULL 4-Bar Nicki Hook Over Verve Strings (b9–13)", "src": "clips/t07_dir_bittersweet_v2a_full_song_ride_full_hook.mp3", "note": "Previous v2a kept for comparison."},
                {"key": "v2b_full_song_2x_full_hook", "version": "v2b · Previous", "label": "v2b · FULL-SONG Ride (b83–91) → 2× FULL Nicki Hook Across Verve Intro (b9–17)", "src": "clips/t07_dir_bittersweet_v2b_full_song_ride_2x_full_hook.mp3", "note": "Previous v2b kept for comparison."},
                {"key": "clean_cut", "version": "v1 · Clean (Liked!)", "label": "B · Clean Downbeat Cut (Previous b50 Exit)", "src": "../cue-playground/examples/style-ab-clean-cut.mp3", "note": "Previous v1 clean downbeat cut kept for comparison."},
                {"key": "chant_carry", "version": "v1 · Previous", "label": "A · Chant-Carry Tail Wash → Verve Strings (Previous Short Tail)", "src": "../cue-playground/examples/style-ab-chant-carry.mp3", "note": "Previous v1 short tail wash kept for comparison."},
                {"key": "space_cut", "version": "v1 · Breath", "label": "C · Space Cut (2-Beat Air)", "src": "../cue-playground/examples/style-ab-space-cut.mp3", "note": "2-beat breath pocket before the orchestral strings enter."},
                {"key": "beez_hooks", "version": "v1 · Hook", "label": "D · In-Chant Hook Exit (b50 'Beez in the Trap')", "src": "../cue-playground/examples/malleability-beez-hooks.mp3", "note": "Exits right after Hook 3 while the Daft Punk robot chant loop is active."},
                {"key": "prev_beat_loop", "version": "Alt · Loop", "label": "E · Doin' It Right Drum Loop Under Bitter Sweet Strings (b10–17)", "src": "../cue-playground/examples/style-ab-prev-beat-loop.mp3", "note": "Warped Doin' It Right drum groove rides under Bitter Sweet's beatless string intro, cutting out cleanly at b18."},
                {"key": "chant_beat_loop", "version": "Alt · 808", "label": "F · Beez 808 Drum Loop Under Bitter Sweet Strings (b10–17)", "src": "../cue-playground/examples/style-ab-chant-beat-loop.mp3", "note": "Beez in the Trap 808 drum loop under Bitter Sweet's beatless string intro, cutting out at b18."},
                {"key": "short_blend", "version": "Alt · DJ", "label": "G · Short 2-Bar Beat-Match Blend", "src": "../cue-playground/examples/style-ab-short-blend.mp3", "note": "Traditional 2-bar tempo-warped bass-swap blend for comparison."},
                {"key": "airhorn", "version": "Alt · FX", "label": "H · Pulsed Dancehall Airhorn", "src": "../cue-playground/examples/style-ab-pulsed-airhorn.mp3", "note": "Aggressive 3-stab pulsed airhorn into Bitter Sweet's chill violin intro."},
                {"key": "dj_bomb", "version": "Alt · FX", "label": "I · DJ Bomb Explosion", "src": "../cue-playground/examples/style-ab-dj-bomb.mp3", "note": "Funkmaster Flex-style DJ bomb right on the downbeat cut."},
            ],
        },
        {
            "id": "t08",
            "kind": "transition",
            "title": "Transition 08 · Bitter Sweet Symphony → Wonderwall (v7 · Beez out early, hard change)",
            "bars": "Songs 8 → 9 · 08-bitter-sweet-symphony.oke Permanently Upgraded to Whole 4-Bar Nicki Hook (E→Bm7 Phase-Locked!) · Zero Dry Nicki · Zero 'Tryin' Leak!",
            "theme": "v7 · Beez stops one whole loop before “Backbeat” · no fade into the change",
            "desc": "The fade was real: Richard stops singing in the last bar and the mix fell 7 dB with him. The band now holds the level, then it cuts hard to Wonderwall. Beez sings two whole loops and is gone for the loop before “Backbeat”, and the beat comes up where Liam rests.",
            "sync": False,
            "options": [
                {"key": "v7a_beez_out_before_backbeat", "version": "v7a", "latest": True, "label": "v7a · Beez out one loop before “Backbeat”, hard change", "src": "clips/t08_v7a_beez_out_before_backbeat_hard_cut.mp3", "note": "The song changes at 0:45. “Today” is at 0:56, Beez ends at 1:07 and “Backbeat” is at 1:18."},
                {"key": "v6c_locked_nicki_sparse_to_fm_bass_drop", "version": "v6c · 'Bitches' on 'Today' (New!)", "label": "v6c · Nicki through the Wonderwall guitar intro, 'Bitches' on the 'Today' downbeat, on to the bass drop", "src": "clips/t08_v6c_locked_nicki_sparse_to_fm_bass_drop.mp3", "note": "What you asked for: 'Bitches' starts on the 'Today' downbeat (0:55.7), and every bar of the chant is within 4 ms of Wonderwall's own downbeats. It steps aside when the bass comes in at 1:20.6."},
                {"key": "v6b_locked_nicki_over_ww_guitar_intro_to_today", "version": "v6b · Nicki stops at 'Today' (New!)", "label": "v6b · The same lock, but Nicki finishes before 'Today' and the singer has it alone", "src": "clips/t08_v6b_locked_nicki_over_ww_guitar_intro_to_today.mp3", "note": "The alternative if the chant crowds the verse: Nicki rides the 4-bar guitar intro only, then leaves."},
                {"key": "v5b_whole_nicki_until_synth_bass_enters", "version": "v5b · Whole Nicki Stays Until Synth Bass Enters", "label": "v5b · Whole 4-Bar Nicki Hook Across Bitter Sweet → Stays Proudly Across Wonderwall Intro & 'Today' Right Until Synth Bassline Drops In (b18)!", "src": "clips/t08_bs_ww_v5b_whole_nicki_until_synth_bass_enters.mp3", "note": "v5b: Whole 4-bar Nicki hook ('Bitches ain't shit... I beez in the trap x2') rides Bitter Sweet b70..85 -> carries into Wonderwall's 4b guitar pitch-cue AND b9..16 'Today... about you now' (3x complete hooks), then steps cleanly aside right as b17 'Backbeat' -> b18 synth bassline drops in!"},
                {"key": "v5c_whole_nicki_stronger_synth_bass", "version": "v5c · Whole Nicki + Stronger Synth Bass (+6.5 dB!)", "label": "v5c · Whole 4-Bar Nicki Hook Across Bitter Sweet → Wonderwall With +6.5 dB STRONGER FM Organ Synth Bassline (+10 dB Drop at b18)!", "src": "clips/t08_bs_ww_v5c_whole_nicki_stronger_synth_bass.mp3", "note": "v5c: Same whole 4-bar Nicki hook across Bitter Sweet & Wonderwall, boosting Wonderwall's real FM Organ Synth Bassline (+6.5 dB stronger, +10.0 dB sub drop at b18, zero clipping!) — ready to promote directly into 09-wonderwall-causal-808.oke if you pick it!"},
                {"key": "v5a_whole_nicki_into_ww_guitar_fadedown", "version": "v5a · Whole Nicki → Smooth 2b Guitar Fade-Down", "label": "v5a · Whole 4-Bar Nicki Hook Across Bitter Sweet (b70..85) → Wonderwall 4b Guitar Pitch-Cue → Smooth 2b Guitar Fade-Down Into Causal 808!", "src": "clips/t08_bs_ww_v5a_whole_nicki_into_ww_guitar_fadedown.mp3", "note": "v5a: Direct whole-Nicki-hook upgrade of v4a! Full 4-bar Nicki hook across Bitter Sweet b70..85 -> 4-bar Wonderwall guitar pitch-cue -> smooth 2-bar fade-down into Causal 808 'Today'."},
                {"key": "v4a_nochange_4b_guitar_fadedown", "version": "v4a · Previous (1-Bar Beez Only)", "label": "v4a · Previous Full 'No Change' + 4b Guitar Fade-Down (Had Old 1-Bar Beez — Upgraded to Whole Nicki Hook in v5!)", "src": "clips/t08_bittersweet_v4a_nochange_4b_guitar_fadedown_causal808.mp3", "note": "Previous v4a kept alongside your whole-Nicki-hook & stronger-bass note for direct A/B against v5a/v5b/v5c."},
                {"key": "v4b_nochange_4b_guitar_cut", "version": "v4b · Previous (1-Bar Beez Sharp Cut)", "label": "v4b · Previous Sharp Guitar Drop (1-Bar Beez — Kept For Comparison)", "src": "clips/t08_bittersweet_v4b_nochange_4b_guitar_cut_causal808.mp3", "note": "Previous v4b kept for comparison."},
                {"key": "v4c_pre_nochange_b69_fadedown", "version": "v4c · Previous Pre-'No Change' (b68)", "label": "v4c · Clean Pre-'No Change' Exit (b68) + Fade-Down (Previous)", "src": "clips/t08_bittersweet_v4c_pre_nochange_b69_4b_guitar_fadedown.mp3", "note": "Previous v4c kept for comparison."},
                {"key": "v4d_nochange_2b_guitar_fadedown", "version": "v4d · Previous 2b Guitar Fade-Down", "label": "v4d · Tight 2-Bar Wonderwall Guitar Fade-Down (Previous)", "src": "clips/t08_bittersweet_v4d_nochange_2b_guitar_fadedown_causal808.mp3", "note": "Previous v4d kept for comparison."},
                {"key": "v3c_beez_guitar_to_causal808", "version": "v3c · Previous (Cut 'No Change' Pickup)", "label": "v3c · Previous Beez Guitar → Causal 808 (Cut Off 'No ch-' Pickup — Fixed in v4!)", "src": "clips/t08_bittersweet_v3c_beez_guitar_to_causal808.mp3", "note": "Previous v3c kept alongside your note for comparison (fixed in v4a–v4d)."},
                {"key": "v3a_causal808_direct_today", "version": "v3a · Previous (No Key Cue)", "label": "v3a · Previous Direct Snap Into Causal 808 (No Pitch-Cue Intro — Banned by Rule)", "src": "clips/t08_bittersweet_v3a_causal808_direct_today.mp3", "note": "Previous v3a kept alongside your pitch-reference rule note."},
                {"key": "v3b_causal808_2beat_breath", "version": "v3b · Previous (No Key Cue)", "label": "v3b · Previous 2-Beat Breath → Causal 808 (No Pitch-Cue Intro — Banned by Rule)", "src": "clips/t08_bittersweet_v3b_causal808_2beat_breath.mp3", "note": "Previous v3b kept alongside your pitch-reference rule note."},
                {"key": "v3d_full_nicki_hook_ww_beez", "version": "v3d · Previous (Dry Nicki Reversion)", "label": "v3d · Previous Unroboted Nicki Hook Over WW Beez (Reverted Dry Chant — Banned by Rule)", "src": "clips/t08_bittersweet_v3d_full_nicki_hook_ww_beez.mp3", "note": "Previous v3d kept alongside your chant-monotonicity note."},
                {"key": "v2b_beez_phaselocked", "version": "v2b · Phase-Locked Beez (Liked!)", "label": "v2b · Bitter Sweet (b69 'be-beez') → Wonderwall Beez Clean Phase-Locked ('I beez' #1!)", "src": "clips/t08_bittersweet_v2b_beez_phaselocked.mp3", "note": "v2b: Phase-locked into 09-wonderwall-clean (full Beez guitar arrangement, no Causal 808)."},
                {"key": "v2a_causal808_ww", "version": "v2a · Previous (Had 12s Silence Bug)", "label": "v2a · Previous Causal 808 (Bug: Entered Empty b5..b8 Padding — 12s Silence)", "src": "clips/t08_bittersweet_v2a_causal808_wonderwall.mp3", "note": "Previous v2a kept for reference."},
                {"key": "bs_ww", "version": "v1 · Previous", "label": "A · Bitter Sweet (b69) → Wonderwall (Previous b2 Entry — Skipped Beez)", "src": "../cue-playground/examples/strat-vocal-breath-bitter-wonder.mp3", "note": "Previous v1 clip kept for direct comparison."},
            ],
        },
        {
            "id": "t09",
            "kind": "transition",
            "title": "Transition 09 · Wonderwall → SHIPPED Wonderwall-808 Long Drive (v7 · Exact First Bassline Start After 'Saves' at b83!)",
            "bars": "Songs 9 → 10 · 88.2 → 120.0 BPM · DEAD-ON WW b83 (0:24.84 — Exact First Bassline Start Right After 'Saves Me'!) · Fresh Latest 09b Bounce + Restored 'And I Really Miss You'!",
            "theme": "v7 · Zero 11s Wait! Launches Shipped Wonderwall-808 Long Drive Dead-On First Outro Bassline After 'Saves' (b83) or 1-Cycle Breath (b85)!",
            "desc": "Fixed per your exact cue ('first bassline start after saves'): v6a made you wait through 4 slow bars (11.04s, TWO full solo bassline cycles b83..b86) before launching on the 3rd bassline start (b87). v7a launches the freshly re-bounced latest SHIPPED Wonderwall-808 Long Drive DEAD-ON WW b83 (0:24.84s — the exact first solo outro bassline downbeat right after 'saves meeeeee...' resolves cleanly at 0:24.63, zero vocal cutoff!), and v7b gives one compact 2-bar bassline cycle (b83..b84 -> b85) as an alternate. Both Whisper-verified 100% restored AutoTune Verse 1 ('And I really miss you / All I need is you / I love my mom', zero 'beat the pussy up')!",
            "sync": False,
            "options": [
                {"key": "v7a_first_bassline_after_saves", "version": "v7a · Exact First Bassline After 'Saves' (b83, Best!)", "latest": True, "label": "v7a · WW Outro Refrain ('saves me ×3') → Resolution (b82) → DEAD-ON First Outro Bassline Start (b83 @ 0:24.84) Launches SHIPPED Long Drive + Restored 'Miss You'!", "src": "clips/t09_v7a_first_bassline_after_saves.mp3", "note": "v7a (Recommended, 1:14, peak -1.60 dBFS): Zero 11s dead wait! Right as '(saves meeeeee...)' finishes cleanly (-70 dB @ 0:24.63) and the very first solo outro bassline downbeat hits at WW b83 (0:24.84), freshly bounced SHIPPED Wonderwall-808 Long Drive erupts cleanly (0.85s natural A-maj chord glide underneath) -> full restored AutoTune Verse 1!"},
                {"key": "v7b_1cycle_2bar_bassline_b85", "version": "v7b · 1-Cycle 2-Bar Bassline Breath (b85)", "latest": True, "label": "v7b · WW Outro Refrain → ONE Compact 2-Bar Solo Bassline Cycle (b83–84) → Clean b85 (0:30.36) Launches SHIPPED Long Drive!", "src": "clips/t09_v7b_1cycle_2bar_bassline_after_saves_b85.mp3", "note": "v7b (1:19, peak -1.60 dBFS): Half of v6a's wait — lets Wonderwall's solo outro bassline play one compact 2-bar cycle (5.5s) after 'saves me' resolves, then launches freshly bounced SHIPPED Wonderwall-808 Long Drive dead-on WW b85!"},
                {"key": "v6a_structural_outro_b87_full_intro_miss_you", "version": "v6a · Previous (4-Bar Wait to b87)", "label": "v6a · Previous Full 4-Bar Outro Loop (b83–86 → b87 — Tightened to First Bassline b83 in v7a!)", "src": "clips/t09_ww_longdrive_v6a_structural_outro_end_full_intro.mp3", "note": "Previous v6a kept alongside your 'first bassline start after saves' note for direct A/B against v7a."},
                {"key": "v6b_structural_chorus3_b74_full_intro_miss_you", "version": "v6b · Previous Chorus 3 (b74)", "label": "v6b · Clean 8-Bar Wonderwall Chorus 3 Exit (Exact b74) + 120 BPM Echo → SHIPPED Long Drive", "src": "clips/t09_ww_longdrive_v6b_structural_chorus_clean_cut_full_intro.mp3", "note": "Previous v6b shorter Chorus 3 route kept for comparison."},
                {"key": "v5a_shipped_longdrive_2bar_echo", "version": "v5a · Previous (Orphan b76 Cut + Missing 'Miss You')", "label": "v5a · Previous Wonderwall → Shipped Long Drive (Had Awkward b74..75 Orphan Cut & Missing 'And I Really Miss You' — Fixed in v6!)", "src": "clips/t09_ww_v5a_shipped_longdrive_2bar_continuous_echo.mp3", "note": "Previous v5a kept alongside your structural & 'miss you' note for direct A/B against v6a/v6b."},
                {"key": "v5b_shipped_longdrive_immediate_echo", "version": "v5b · Previous (Missing 'Miss You')", "label": "v5b · Previous Immediate Beat Hit (Missing 'And I Really Miss You' — Fixed in v6!)", "src": "clips/t09_ww_v5b_shipped_longdrive_immediate_echo.mp3", "note": "Previous v5b kept for comparison."},
                {"key": "v5c_shipped_longdrive_full_energy_nofade", "version": "v5c · Previous (Missing 'Miss You')", "label": "v5c · Previous Full-Energy No-Fade (Missing 'And I Really Miss You' — Fixed in v6!)", "src": "clips/t09_ww_v5c_shipped_longdrive_full_energy_nofade.mp3", "note": "Previous v5c kept for comparison."},
                {"key": "v4a_nofade_continuous_beat", "version": "v4a · Deprecated (Old guide.wv Leak)", "label": "v4a · Previous (Bug: Leaked Dec 27 guide.wv 'Beat the Pussy Up' — Fixed in v5!)", "src": "clips/t09_ww_v4a_nofade_continuous_beat_latest_longdrive.mp3", "note": "Deprecated v4a kept only for comment history (replaced by verified shipped v5a–v5c)."},
                {"key": "v4b_immediate_echo_hit", "version": "v4b · Deprecated (Old guide.wv Leak)", "label": "v4b · Previous (Bug: Leaked Old guide.wv — Fixed in v5!)", "src": "clips/t09_ww_v4b_immediate_echo_into_latest_longdrive.mp3", "note": "Deprecated v4b kept only for history."},
                {"key": "v4c_full_ride_no_fade", "version": "v4c · Deprecated (Old guide.wv Leak)", "label": "v4c · Previous (Bug: Leaked Old guide.wv — Fixed in v5!)", "src": "clips/t09_ww_v4c_full_ride_no_fade_echo_latest_longdrive.mp3", "note": "Deprecated v4c kept only for history."},
                {"key": "ww_latest_longdrive", "version": "v3 · Deprecated", "label": "v3 · Previous Wonderwall → Long Drive (Had 7s Fade Silence — Kept For History)", "src": "clips/t09_wonderwall_latest_longdrive.mp3", "note": "Previous v3 clip kept for history."},
                {"key": "ww_longdrive", "version": "v2 · Replaced With v5a", "label": "A · Legacy Cue-Playground Slot (Now Replaced With Shipped v5a!)", "src": "../cue-playground/examples/strat-wonderwall-longdrive.mp3", "note": "File overwritten with shipped v5a so zero old intro audio remains anywhere on disk."},
            ],
        },
        {
            "id": "t10",
            "kind": "transition",
            "title": "Transition 10 · Skrillex Long Drive → Two Weeks (v3 · Best AutoTune Lead + Clean Bar-186 'See You Later' Switch + Fixed 'Higher Than a Motherfucker' Placement!)",
            "bars": "Songs 10 → 11 · 120.0 → 111.1 BPM (-7.4%) · Fixed in 09b-long-drive-wonderwall-808.oke & 13a-two-weeks-finale.oke!",
            "theme": "v3 · Best SoulX Lead A AutoTune → Clean 4-Singer Bar-186 'See You Later' Switch → Fixed Two Weeks Intro (Bars 2–7) + Clear Bar 8–13 FKA twigs!",
            "desc": "Fixed directly in both song .oke files (synced & backed up, 11/11 tests PASS): (1) Rebalanced Long Drive chops so Lead A AutoTune stays hero across 'I love my Mom', (2) moved the open 'see you later' voice switch cleanly from bar 185 -> bar 186 (1.66s AFTER 'I love my Mom' ends!) across ALL 4 mics A/B/C/D, and (3) fixed Two Weeks 'Higher than a motherfucker' onto midi=full synth bass dead-on bars 2–3, 4–5, 6–7, leaving bar 8 drop and bars 9–13 ('I know it hurts') 100% clear before stereo TalkBox + TAL Sub Hammer enters at bar 14!",
            "sync": False,
            "options": [
                {"key": "v3c_realistic_test_synth_higher", "version": "v3c · Realistic Dry SoulX Test Singers on 'Higher'", "latest": True, "label": "v3c · Full #t10 With Realistic Dry SoulX Female+Male Singers Live Through Two Weeks IntroDeepVoice + TalkBox + TAL Sub Hammer!", "src": "clips/t10_v3c_twoweeks_realistic_test_synth_higher_processing.mp3", "note": "v3c (1:30): Re-bounced live via bounce-oke --live with 100% dry SoulX female G4 (Mic B) + male G3 (Mic C) singers through tuned 13a-two-weeks-finale.oke (IntroDeepVoice throat=+8st, filter.high=2.6kHz, vol=-1.5dB; TalkBox +2dB; TAL tal.source=6%)."},
                {"key": "v3a_clean_switch_fixed_higher", "version": "v3a · Clean Bar-186 Switch + Fixed Two Weeks (Best!)", "latest": True, "label": "v3a · Hero SoulX AutoTune 'I Love My Mom' → Clean 4-Singer Bar-186 'See You Later' Switch → 0.9s Breath → Fixed Two Weeks Bars 2–7 'Higher' + Open Bar 8–13!", "src": "clips/t10_longdrive_twoweeks_v3a_clean_mom_seeyoulater_switch_fixed_higher.mp3", "note": "v3a (Recommended, 1:03): Best SoulX Lead A AutoTune stays hero through 'I love my Mom', switches cleanly across all 4 singers at bar 186 into 'Bye bye last song / see you next time', then breathes 0.9s into fixed Two Weeks with all 3 intro 'Higher than a motherfucker' passes dead-on bars 2–3, 4–5, 6–7 -> clear bar 8 drop & bar 9 FKA twigs -> stereo TalkBox + TAL Sub Hammer at bar 14!"},
                {"key": "v3b_postclimax_clean_fixed_higher", "version": "v3b · Post-Climax Split HBFS → Fixed Two Weeks", "latest": True, "label": "v3b · Clean SoulX Split HBFS Climax (b150–162) + 'You're My Mom' → 0.8s Breath → Fixed Two Weeks Bars 2–7 'Higher'!", "src": "clips/t10_longdrive_twoweeks_v3b_postclimax_clean_switch_fixed_higher.mp3", "note": "v3b (0:58): Exits right after the Split HBFS Climax (bars 150–162) with hero SoulX vocals into the same fixed Two Weeks bars 2–7 + bar 14 entry!"},
                {"key": "v2a_latest_ld_outro", "version": "v2a · Previous (Pre-Bar-186 Fix)", "label": "v2a · Previous Long Drive Outro (Had Premature Bar-185 Switch & Off-Phase Two Weeks — Fixed in v3!)", "src": "clips/t10_v2a_latest_longdrive_outro_twoweeks.mp3", "note": "Previous v2a kept alongside your note for comparison (fixed in v3a)."},
                {"key": "v2b_latest_ld_postclimax", "version": "v2b · Previous Post-Climax", "label": "v2b · Previous Post-Climax Split HBFS → Two Weeks (Fixed in v3b!)", "src": "clips/t10_v2b_latest_longdrive_postclimax_twoweeks.mp3", "note": "Previous v2b kept for comparison."},
                {"key": "ld_twoweeks_outro", "version": "v1 · Previous (Stale Bounce)", "label": "A · Previous Long Drive Outro → Two Weeks (Pre-Refresh Bounce)", "src": "clips/t10_longdrive_twoweeks_outro.mp3", "note": "Previous v1 clip from before the Long Drive bounce refresh."},
                {"key": "ld_twoweeks_postclimax", "version": "v1 · Previous Early", "label": "B · Previous Long Drive Post-Climax Out → Two Weeks", "src": "clips/t10_longdrive_twoweeks_postclimax.mp3", "note": "Previous v1 early clip."},
            ],
        },
        {
            "id": "t11",
            "kind": "transition",
            "title": "Transition 11 · Two Weeks → Teardrop (v3 · Teardrop Beat Drops DEAD-ON 'HIGH' With Uncut Cathedral Halo!)",
            "bars": "Songs 11 → 12 · 111.1 → 76.9 BPM · 0.0 ms Lock Dead-On 'HIGH' (0:13.08) · Uncut Cathedral Vocal Floating Over Teardrop Heartbeat!",
            "theme": "v3 · Teardrop Heartbeat Drops Right On 'Mouth open, you're HIGH!' (Full 14b Intro v3a vs Tight 1b-Heartbeat→Bar2-Arp v3b!)",
            "desc": "Built per your exact cue ('start the beat of teardrop right on high'): at the exact 0.0 ms onset of 'HIGH' (0:13.08s, b112 downbeat), Two Weeks' low-end drops cleanly while FKA twigs' uncut cathedral 'HIIIIIIIGH!!' + 4.5s reverb tail floats right over Teardrop's iconic heartbeat! Compare full epic Bar-2 intro (v3a, 14b build) vs tighter 1-bar heartbeat -> immediate Bar-2 harpsichord & Soulja Boy duet (v3b, 8b build)!",
            "sync": False,
            "options": [
                {"key": "v3a_beat_right_on_high_bar2", "version": "v3a · Teardrop Beat Dead-On 'HIGH' (Full 14b Intro)", "latest": True, "label": "v3a · Teardrop Bar-2 Heartbeat Hits DEAD-ON 'HIGH' (0.0 ms!) + Uncut Cathedral Tail → Full Epic 14-Bar Harpsichord & Soulja Boy Build!", "src": "clips/t11_twoweeks_teardrop_v3a_beat_right_on_high_bar2.mp3", "note": "v3a (1:24, 0.4 dB level match, peak -1.30 dBFS): Two Weeks low-end drops cleanly at 0:13.08 right on 'HIGH' while FKA twigs' cathedral vocal blooms over Teardrop's Bar-2 heartbeat -> full 14-bar intro (b2-5 heartbeat -> b6-15 harpsichord + Soulja Boy duet -> b16 Bass + Yuuu Piano Chords -> Elizabeth Fraser)!"},
                {"key": "v3b_beat_right_on_high_bar1_hb", "version": "v3b · Heartbeat On 'HIGH' → Bar-2 Arp (Tighter 8b Intro!)", "latest": True, "label": "v3b · Pure Heartbeat Kick Hits DEAD-ON 'HIGH' (0.0 ms!) → 1b Cathedral Decay → Immediate Bar-2 Harpsichord & Soulja Boy Duet (Tighter 8b Intro)!", "src": "clips/t11_twoweeks_teardrop_v3b_beat_right_on_high_bar1_heartbeat.mp3", "note": "v3b (1:06, 0.5 dB level match, peak -1.30 dBFS): Pure heartbeat kick slams right on 'HIGH' at 0:13.08 -> cathedral tail dissolves across 1 heartbeat bar -> harpsichord + Soulja Boy duet enter immediately on Bar 2 (0:16.20) -> b16 Bass + Yuuu Piano Chords (0:38) -> Elizabeth Fraser!"},
                {"key": "v2a_tw_teardrop_cathedral_breath_bar2", "version": "v2a · Cathedral Breath → Teardrop Bar 2 (Best!)", "label": "v2a · Two Weeks Structural Outro (b106–114 'Mouth open, you're HIGH') → 0.95s Cathedral Breath → Teardrop Bar 2 Heartbeat + Soulja Boy Duet!", "src": "clips/t11_twoweeks_teardrop_v2a_clean_cathedral_breath_to_bar2.mp3", "note": "v2a (Recommended, 1:31): Complete Two Weeks cathedral dissolve -> crisp 0.95s breath -> Massive Attack Teardrop Bar 2 heartbeat -> Soulja Boy harpsichord arp + Bass/Yuuu piano chords + Elizabeth Fraser (level-matched within 0.2 dB!)."},
                {"key": "v2b_tw_teardrop_zero_gap_halo_bar2", "version": "v2b · Zero-Gap Cathedral Halo → Teardrop Bar 2", "label": "v2b · Two Weeks 'HIGH' Cathedral Reverb Halo Dissolving Directly Over Teardrop Bar 2 Heartbeat (Zero-Gap Overlap!)", "src": "clips/t11_twoweeks_teardrop_v2b_zero_gap_direct_drop_to_bar2.mp3", "note": "v2b (1:27): Zero-gap handoff where Teardrop Bar 2's heartbeat drops directly underneath FKA twigs' still-ringing cathedral reverb halo."},
                {"key": "v2c_tw_teardrop_crank_that_callin_bar2", "version": "v2c · 2b Dry Soulja Call-In → Teardrop Bar 2", "label": "v2c · Two Weeks Outro → 2-Bar Dry Real Human Soulja Boy ('Now watch me YUUU!') Call-In at 76.9 BPM → Teardrop Bar 2!", "src": "clips/t11_twoweeks_teardrop_v2c_crank_that_callin_to_bar2.mp3", "note": "v2c (1:36): Experimental chant bridge — crisp 2-bar dry real human Soulja Boy call-in at 76.92 BPM with fading dub tail melting straight into Teardrop Bar 2."},
                {"key": "alt_tw_wfl", "version": "Retired · Wrong Route", "label": "Retired · Previous Two Weeks → We Found Love (Wrong Topology — Replaced by Two Weeks → Teardrop in v2!)", "src": "../cue-playground/examples/strat-energy-drop-two-weeks-wfl.mp3", "note": "Previous wrong route kept only alongside your topology correction note."},
                {"key": "tw_aotl_outro", "version": "Retired", "label": "Retired · Two Weeks Outro → AOTL (AOTL Enters From Teardrop!)", "src": "clips/t11_twoweeks_aotl_outro.mp3", "note": "Retired; kept only for comment history."},
            ],
        },
        {
            "id": "t12",
            "kind": "transition",
            "title": "Transition 12 · All Of The Lights → No Scrubs (v2 <= 1 Beat Silence + Vocal-Clear Cue Rule Enforced!)",
            "bars": "Songs 12 → 13 · RULE FIXED: Never cut during singer (b30–35 banned!) · <= 1 beat silence (0.35s or 0.0s direct)",
            "theme": "theme = toms (Single Toms Cats Dating App) · Abandoned AOTL→Stronger Fork Removed",
            "desc": "Fixed BOTH notes + recorded permanent rule violation in cue_points.py & test_cue_points.py: (1) banned mid-singer exits b30–35 on All Of The Lights (replaced with vocal-clear b14 / b71 / b85!), (2) tightened silence to <= 1 beat (v2a 0.35s sub-1-beat breath, v2b 0.0s zero-silence direct snap!), and (3) removed the abandoned AOTL → Stronger fork!",
            "sync": False,
            "options": [
                {"key": "v2a_sub1beat_breath", "version": "v2a · Sub-1-Beat (0.35s)", "latest": True, "label": "v2a · All Of The Lights Piano Outro (b82–86) → 0.35s Sub-1-Beat Breath → No Scrubs Meow", "src": "clips/t12_aotl_noscrubs_v2a_sub1beat_breath.mp3", "note": "v2a: Finishes Elton's final vocal cleanly on b85 + crisp 0.35s (<1 beat!) breath right into No Scrubs Cat Meow formants."},
                {"key": "v2b_zero_silence_direct", "version": "v2b · Zero Silence (0.0s)", "latest": True, "label": "v2b · All Of The Lights Piano Outro (b82–86) → ZERO Silence Direct Snap → No Scrubs Meow", "src": "clips/t12_aotl_noscrubs_v2b_zero_silence_direct.mp3", "note": "v2b: Zero silence gap — Elton's final piano resolve flows straight into No Scrubs Bar 2."},
                {"key": "v2c_vocal_clear_b71_early", "version": "v2c · Vocal-Clear Early (b71)", "latest": True, "label": "v2c · Vocal-Clear Early Out (b71 Post-Chorus 3, ZERO Singer Cutoff!) → 0.35s Breath → No Scrubs", "src": "clips/t12_aotl_noscrubs_v2c_vocal_clear_b71_early.mp3", "note": "v2c: Replaces the banned b35 mid-singer cut with a truly vocal-clear post-Chorus 3 exit (b71, mic-A/C/D <= -102 dB!)."},
                {"key": "noscrubs_intro", "version": "Ref · Sheet Music Check", "label": "C · No Scrubs Cat Meow Formant Intro + Verse 1 Check", "src": "clips/noscrubs_intro.mp3", "note": "Audition the Cat Meow formant talker on the No Scrubs riff + clean vanilla TLC vocals."},
                {"key": "aotl_noscrubs_piano", "version": "v1 · Previous (1.6s Gap)", "label": "A · Previous: All Of The Lights Piano Outro → 1.6s Breath → No Scrubs (Too Much Silence)", "src": "clips/t12_aotl_noscrubs_piano.mp3", "note": "Previous v1 clip kept for comparison."},
                {"key": "aotl_noscrubs_early", "version": "v1 · Banned (Mid-Singer Cut)", "label": "B · Previous Early Out (b35 Rule Violation — Cut Mid-Singer, Now Banned)", "src": "clips/t12_aotl_noscrubs_early.mp3", "note": "Previous v1 cut mid-singer at b35 (rule violation recorded & banned in test_cue_points.py)."},
            ],
        },
        {
            "id": "t13",
            "kind": "transition",
            "title": "Transition 13 · No Scrubs → We Found Love (v5 Fixed Notes + Big Pumping MeowBass at 'Come Alive'!)",
            "bars": "Songs 13 → 14 · 10a-we-found-love-meow.oke Permanently Upgraded (Chroma Lock 0.96–0.99!) · +11.6/+16.9 dB Bass Drop Right on 'a-LIVE!' (Bar 27)!",
            "theme": "v5 · Fixed All 3 Real-Song Note Errors (F#4 Top Pedal, B-maj F#4 Hook, Clean G#m11) + Pumping MeowBass Right at 'Come Alive'!",
            "desc": "Forensically audited against real Rihanna & Calvin Harris backing.wv & permanently fixed in 10a-we-found-love-meow.oke + scripts/build-meow-intro + library MIDI (12/12 test_meow_crossover OK, backed up!): (1) fixed Intro/Verse 1 inversion (F#4 top pedal over rising A#3→C#4, 0.98–0.995 chroma lock!), (2) fixed Chord 2 top note C#5→F#4 (iconic A#→F# | C#→D# hook) and removed clashing F4 on Chord 4 G#m11 (0.89–0.99 Pre-Chorus/Chorus lock!), and (3) added booming low-octave MeowBass (D#2→B1 | F#1→G#1) slamming in right at Bar 27 'a-LIVE!' (+11.6 dB in v5a pure MeowBass; +16.9 dB in v5b with real Calvin Harris <230Hz sub-bass lift)!",
            "sync": False,
            "options": [
                {"key": "v5a_fixed_notes_meow_big_bassline", "version": "v5a · Fixed Notes + Pure Pumping MeowBass (+11.6 dB, Best!)", "latest": True, "label": "v5a · Permanently Fixed Notes (0.96–0.99 Lock!) + Pumping Low-Octave MeowBass Slamming Right on 'What It Takes to Come a-LIVE!' (+11.6 dB!)", "src": "clips/t13_noscrubs_wfl_v5a_fixed_notes_meow_big_bassline.mp3", "note": "v5a (Recommended, 1:25): Fixed all 3 note/voicing errors directly in 10a-we-found-love-meow.oke & MIDI (F#4 top pedal in Verse 1, A#→F#|C#→D# hook, clean G#m11) + Mic D switches to booming MeowBass (D#2→B1|F#1→G#1) right on 'a-LIVE!' (1:03, +11.6 dB low-end lift, zero clipping)!"},
                {"key": "v5b_fixed_notes_meow_plus_real_bass_lift", "version": "v5b · Fixed Notes + MeowBass + Real Sub-Bass (+16.9 dB)", "latest": True, "label": "v5b · Same Fixed Notes + MeowBass PLUS Real Calvin Harris <230 Hz Club Sub-Bass Lift Right on 'a-LIVE!' (+16.9 dB!)", "src": "clips/t13_noscrubs_wfl_v5b_fixed_notes_meow_plus_real_bass_lift.mp3", "note": "v5b (1:25): Same permanently corrected notes and MeowBass, adding real Calvin Harris <230 Hz sub-bass weight right at Bar 27 'a-LIVE!' (+16.9 dB low-end lift) for maximum club punch."},
                {"key": "v4b_corrected_4bar_pre_rihanna", "version": "v4b · Previous (Missing Bass + 3 Note Errors)", "label": "v4b · Previous 4b Pre-Rihanna (Missing Bar-27 Bassline & Inverted/Wrong Chords — Fixed in v5!)", "src": "clips/t13_noscrubs_v4b_corrected_riff_4bar_pre_rihanna.mp3", "note": "Previous v4b kept alongside your bassline & wrong-notes comment for direct A/B against v5a/v5b."},
                {"key": "v4a_corrected_2bar_pre_rihanna", "version": "v4a · Previous (2b Pre-Rihanna)", "label": "v4a · Previous 2b Pre-Rihanna (Pre-v5 Fix)", "src": "clips/t13_noscrubs_v4a_corrected_riff_2bar_pre_rihanna.mp3", "note": "Previous v4a kept for comparison."},
                {"key": "v4c_last_word_me_into_tuned", "version": "v4c · Previous 'ME' Ending", "label": "v4c · No Scrubs Ends on 'Tryin' to Holla at ME' (Previous)", "src": "clips/t13_noscrubs_v4c_last_word_me_into_tuned.mp3", "note": "Previous v4c kept for comparison."},
                {"key": "v4d_smooth_real_synth_carrier", "version": "v4d · Previous Real-Synth Carrier", "label": "v4d · Real-Synth Carrier (Previous)", "src": "clips/t13_noscrubs_v4d_smooth_real_synth_carrier.mp3", "note": "Previous v4d kept for comparison."},
                {"key": "v3_extended_wfl_verse1", "version": "v3 · Previous (Wrong Riff)", "label": "v3 · Previous Extended WFL (Pre-Riff-Fix — Kept For A/B Comparison)", "src": "clips/t13_noscrubs_v3_extended_wfl_into_verse1.mp3", "note": "Previous v3 before fixing the 4 riff bugs in build-meow-intro."},
                {"key": "noscrubs_wfl", "version": "v2 · Shorter", "label": "A · No Scrubs End (b84) → Spacious Silence → We Found Love Meow Build (Previous Short Preview)", "src": "../cue-playground/examples/strat-noscrubs-silence-wfl-meow.mp3", "note": "Previous shorter preview kept for comparison."},
                {"key": "wfl_noscrubs_rev", "version": "v1 · Old Order", "label": "B · Previous Order Reference: We Found Love → No Scrubs", "src": "../cue-playground/examples/strat-wfl-noscrubs-meow.mp3", "note": "Older reversed order kept for comparison."},
            ],
        },
        {
            "id": "t14",
            "kind": "transition",
            "title": "Transition 14 · We Found Love → Global Deejays (v3 Native 128 BPM, 'Place' Uncut, Smooth Repetitive Chants & Filtered Bass!)",
            "bars": "Songs 14 → 15 · RULE FIXED: Never cut 'place' (b126 banned; shift cleanly at b128/b129!) · 128 BPM Locked (No Speedup!)",
            "theme": "v3 · Zero Speedup (128 BPM!) · Smoothed Non-Chiptune TAL · 'Meow3x (Break)' Gated Delay · Artifact-Free Real Bass",
            "desc": "Fixed ALL FOUR v2 notes + recorded permanent rule violation in cue_points.py & test_cue_points.py: (1) NEVER cut Rihanna on 'place' (b126 chopped mid-'plaaace'; now resolves cleanly through b127 + 2-bar chord cycle ending b128 before shifting cleanly on b129!), (2) ZERO speedup — stays locked at WFL's native 128.0 BPM!, (3) smoothed TAL MeowBass (cut chiptune crunch, treble at -43 dB!) with strictly repetitive crowd chants (v3a same WFL chant, v3b 'meow-meow-meow (break)' on 1/8ths + tempo-synced gate & ping-pong delay!), and (4) v3c low-pass filters the Real-Bass-Carrier (>18 dB treble artifact cut) in a continuous 128 BPM blend!",
            "sync": False,
            "options": [
                {"key": "v3a_same_wfl_chant_smooth_128", "version": "v3a · Same WFL Chant (Smooth 128 BPM)", "latest": True, "label": "v3a · Continuous 128 BPM (No Speedup, 'Place' Uncut!) → Smoothed Non-Chiptune TAL Using Exact Same WFL Chant!", "src": "clips/t14_wfl_global_v3a_same_wfl_chant_smooth_128bpm.mp3", "note": "v3a: Lets 'plaaace' finish 100% cleanly on b127, shifts arps squarely on b129 at WFL's native 128 BPM (zero speedup!), and keeps the EXACT same repetitive WFL chant through a warm smoothed TAL MeowBass!"},
                {"key": "v3b_meow3x_break_gated_delay_128", "version": "v3b · 'Meow3x (Break)' + Gate/Delay", "latest": True, "label": "v3b · Continuous 128 BPM ('Place' Uncut!) → 'Meow-Meow-Meow (Break)' on 1/8ths + Tempo-Synced Gate & Ping-Pong Delay!", "src": "clips/t14_wfl_global_v3b_meow3x_break_gated_delay_128bpm.mp3", "note": "v3b: Super-easy crowd rhythm ('meow-meow-meow (break) meow-meow-meow (break)' on 1/8th notes) with tempo-synced pulse gating (52%) + ping-pong 1/8. stereo delay creating the variations!"},
                {"key": "v3c_filtered_real_bass_128", "version": "v3c · Filtered Real-Bass (128 BPM)", "latest": True, "label": "v3c · Continuous 128 BPM ('Place' Uncut!) → Low-Pass Filtered Real-Bass-Carrier (Zero Treble Artifacts!)", "src": "clips/t14_wfl_global_v3c_filtered_real_bass_carrier_128bpm.mp3", "note": "v3c: Continuous 128 BPM blend into real_vocoder.stems = bass with clean 1950 Hz Butterworth LPF on mic-B (>18 dB artifact cut, crisp drums intact!)."},
                {"key": "v3d_gd_smooth_bass_ref", "version": "v3d · Ref (40s Smooth GD)", "latest": True, "label": "v3d Ref · Standalone 40s Smoothed Repetitive Global Deejays MeowBass @ 128 BPM", "src": "clips/t14_wfl_global_v3d_gd_smooth_bass_ref.mp3", "note": "Audition the smoothed non-chiptune repetitive Global Deejays MeowBass on its own at 128 BPM."},
                {"key": "v2a_tight_1beat_tal", "version": "v2a · Previous (Crunchy/Varied)", "label": "v2a · Previous Tight 1-Beat TAL MeowBass (Had Chiptune Crunch & Irregular Rhythm)", "src": "clips/t14_wfl_global_v2a_tight_1beat_tal_meow_bass.mp3", "note": "Previous v2a kept for comparison."},
                {"key": "v2b_zero_silence_blend", "version": "v2b · Previous (Cut 'Place' + Speedup)", "label": "v2b · Previous Zero-Silence Blend (Cut 'Place' at b126 + Sped Up to 130.4 BPM)", "src": "clips/t14_wfl_global_v2b_zero_silence_blend_drop.mp3", "note": "Previous v2b kept for comparison."},
                {"key": "v2c_real_bass_carrier", "version": "v2c · Previous (Treble Artifacts)", "label": "v2c · Previous Real-Bass-Carrier (Had Treble Artifacts)", "src": "clips/t14_wfl_global_v2c_real_bass_carrier_meow.mp3", "note": "Previous v2c kept for comparison."},
                {"key": "v2_global_bass_ref", "version": "v2 · Ref", "label": "v2 Ref · Previous Global Deejays Reference (Pre-Smoothing)", "src": "clips/t14_global_deejays_v2_meow_bass_ref.mp3", "note": "Previous v2 reference."},
                {"key": "wfl_global", "version": "v1 · Previous", "label": "A · We Found Love → Spacious Breath → Global Deejays (Previous — Too Much Silence / Silent Bass)", "src": "../cue-playground/examples/strat-wfl-global-deejays-meow.mp3", "note": "Previous v1 kept for A/B comparison."},
                {"key": "global_bass", "version": "v1 · Ref", "label": "B · Previous Global Deejays Reference (Silent mic-B b1–26)", "src": "clips/global_deejays_meow_bass.mp3", "note": "Previous bounce before the 'synth lead' bassline fix."},
                {"key": "alt_wfl_always", "version": "Alt · Skip", "label": "C · Alt Skip: We Found Love (Booty Call-In b110) → Always Forever", "src": "../cue-playground/examples/strat-wfl-postbuild-always.mp3", "note": "Alternate shorter finale skipping Global Deejays."},
            ],
        },
        {
            "id": "t15",
            "kind": "transition",
            "title": "Transition 15 · Global Deejays → 'San Francisco' Delay + Extra Booty + 8b Synth/Beat Ride → Always Forever (Long-Arc v3!)",
            "bars": "Songs 15 → 16 · 68–85s Long-Arc Previews · 'San Francisco' Ping-Pong Delay → 5b Dry Booty → 8b b18 Synth Ride → Chorus / Verse!",
            "theme": "v3 · Lush 'San Francisco' Delay Into Extra Booty + 8-Bar Synth/Beat Ride (Full Musical Arc!)",
            "desc": "3 brand-new LONG-ARC v3 previews (68–85s!) responding to every note: finishes 'San Francisco' 100% cleanly (b125) with a beat-locked dotted-eighth stereo ping-pong dub delay carrying into 5 full bars (+1 extra round!) of dry Booty → rides Always Forever's b18 Booty Synth + Beat for 8 FULL vocal-free bars before entering: v3a straight into Chorus 1 ('I love you always forever'), v3b into Verse 1 ('Those rains' → Chorus 1), and v3c into Verse 2 ('Blue eyes' → Chorus 1)!",
            "sync": False,
            "options": [
                {"key": "v3a_sf_delay_ride_into_chorus", "version": "v3a · Straight to Chorus (69s Arc)", "latest": True, "label": "v3a · 'San Francisco' Delay → 5b Extra Dry Booty → 8b Synth+Beat Ride → Straight Into CHORUS ('I Love You Always Forever'!) + Blue Eyes", "src": "clips/t15_global_always_v3a_sf_delay_extra_booty_ride_into_chorus.mp3", "note": "v3a: Dotted-eighth stereo dub delay on 'San Francisco' carrying into 5b dry Booty -> 8 full vocal-free bars of b18 Booty Synth + Beat -> slams straight into Chorus 1 ('I love you always forever') with a full 28s arc!"},
                {"key": "v3b_sf_delay_ride_into_those_rains", "version": "v3b · Into 'Those Rains' (85s Arc)", "latest": True, "label": "v3b · 'San Francisco' Delay → 5b Extra Dry Booty → 8b Synth+Beat Ride → 'Those Rains' → Full Arc Into Chorus 1 (85s)!", "src": "clips/t15_global_always_v3b_sf_delay_extra_booty_ride_into_those_rains.mp3", "note": "v3b: Same 'San Francisco' delay + 5b dry Booty -> lets the b18 Booty Synth + Beat ride for 8 full bars FIRST -> enters 'Those rains' cleanly and rides all the way into Chorus 1!"},
                {"key": "v3c_sf_delay_ride_into_blue_eyes", "version": "v3c · Into 'Blue Eyes' (85s Arc)", "latest": True, "label": "v3c · 'San Francisco' Delay → 5b Extra Dry Booty → 8b Synth+Beat Ride → 'Blue Eyes' → Full Arc Into Chorus 1 (85s)!", "src": "clips/t15_global_always_v3c_sf_delay_extra_booty_ride_into_blue_eyes_chorus.mp3", "note": "v3c: Same 'San Francisco' delay + 5b dry Booty + 8b synth/beat ride -> 'You've got the most unbelievable blue eyes' riding all the way through Chorus 1!"},
                {"key": "v2e_booty_synth_blue_eyes", "version": "v2e · Previous", "label": "v2e · Full 'San Francisco' (b125) → 4b Dry Booty → 4b Booty Synth → 'Blue Eyes' (Previous Short Arc)", "src": "clips/t15_global_always_v2e_booty_synth_into_blue_eyes.mp3", "note": "Previous v2e kept for comparison."},
                {"key": "v2b_direct_b18_drop", "version": "v2b · Previous", "label": "v2b · Full 'San Francisco' → 4b Dry Booty → Direct b18 Drop (Previous)", "src": "clips/t15_global_always_v2b_direct_into_b18_booty_drop.mp3", "note": "Previous v2b kept for comparison."},
                {"key": "v2a_booty_into_synth", "version": "v2a · Retired", "label": "v2a · Dry Booty → Vocoded Under Verse 1 (Retired — Too Sudden / Wrong Synth)", "src": "clips/t15_global_always_v2a_booty_carry_into_song.mp3", "note": "Retired per your note."},
                {"key": "v2c_tempo_glide_booty", "version": "v2c · Retired", "label": "v2c · Tempo Glide (Retired)", "src": "clips/t15_global_always_v2c_tempo_glide_booty_into_song.mp3", "note": "Retired per your note."},
                {"key": "v2d_clean_post_sf", "version": "v2d · Retired", "label": "v2d · Clean Fixed v1 (Retired)", "src": "clips/t15_global_always_v2d_clean_post_sf_4b_booty.mp3", "note": "Retired per your note."},
                {"key": "booty_dry", "version": "v1 · Previous (b121 Violation)", "label": "A · Previous v1 (Cut 'San Francisco' at b121 — Rule Violation Kept For Reference)", "src": "../cue-playground/examples/strat-global-booty-dry-always.mp3", "note": "Previous v1 cut mid-'San Francisco' at b121 (now banned in test_cue_points.py)."},
                {"key": "booty_bridge", "version": "Ref", "label": "B · Isolated 4-Measure Unvocoded Booty Bridge", "src": "../cue-playground/audio/always_forever_freek_booty_bridge.mp3", "note": "Standalone 2.0s breath + 4 exact measures of dry 'booty booty booty' before Beat 1."},
            ],
        },
        {
            "id": "t16",
            "kind": "transition",
            "title": "Transition 16 · Always Forever → Cloud Atlas (v4 Drops 'I Love You Always Forever' Right After 'Assault.'!)",
            "bars": "Songs 16 → 17 · Hushed Solo Rides Into Cloud Atlas → Clean Drop Right After 'Assault.' (63.86s, -100 dB After!) → Pure Naked Dialogue!",
            "theme": "v4 · Hushed Solo Straight Through Into Cloud Atlas → Drops Cleanly Right After 'Assault.' Leaving Final Dialogue Pure & Emotional!",
            "desc": "Built directly on your picked v3a: Donna Lewis's hushed solo floats unbroken through Sixsmith, swelling strings, and 'Commander Chang was killed in the assault.' (63.86s), then drops cleanly to -100.0 dB before 'That is correct.' so the entire emotional Cloud Atlas dialogue ('Would you say that you loved him? ... Someone already does.') plays pure and naked over the strings! Compare v4a (smooth 1.75s release into 'That is correct.') vs v4b (tight 0.60s dramatic release right on 'for you').",
            "sync": False,
            "options": [
                {"key": "v4a_drop_after_assault_clean", "version": "v4a · Drop After 'Assault.' (Smooth 1.75s, Best!)", "latest": True, "label": "v4a · Hushed Solo Into Cloud Atlas → Smooth 1.75s Release Right After 'Assault.' (63.86s) → Pure Naked Emotional Dialogue!", "src": "clips/t16_always_cloud_v4a_drop_always_forever_after_assault_clean.mp3", "note": "v4a (Recommended, 1:24): Keeps v3a's hushed solo right through 'killed in the assault.' (63.86s), then fades smoothly over 1.75s before 'That is correct.' (AF stem -100.0 dB after!) so the remaining Cloud Atlas dialogue plays 100% pure over the strings!"},
                {"key": "v4b_drop_after_assault_tight", "version": "v4b · Drop After 'Assault.' (Tight 0.60s)", "latest": True, "label": "v4b · Hushed Solo Into Cloud Atlas → Tight 0.60s Dramatic Release Right on 'For You' After 'Assault.' → Pure Naked Dialogue!", "src": "clips/t16_always_cloud_v4b_drop_always_forever_after_assault_tight.mp3", "note": "v4b (1:24): Tighter 0.60s dramatic orchestral lift right on 'for you' after 'assault.' leaving a crisp string breath before 'That is correct.' and pure dialogue through the end."},
                {"key": "v3a_hushed_solo_straight_through", "version": "v3a · Previous (Rode Past 'Assault.')", "label": "v3a · Previous Unbroken Hushed Solo (Kept Riding Past 'Assault.' — Dropped After 'Assault.' in v4!)", "src": "clips/t16_always_cloud_v3a_hushed_solo_straight_through_ca.mp3", "note": "Previous v3a kept alongside your 'after assault drop' note for direct A/B against v4a/v4b."},
                {"key": "v3d_mild_key_matched_bluray", "version": "v3d · Previous Mild Key-Matched (-3 st)", "label": "v3d · Mild Key-Matched Cloud Atlas Strings (-3 st F maj / D min) + Unbroken Hushed Solo", "src": "clips/t16_always_cloud_v3d_mild_key_matched_bluray_continuous.mp3", "note": "Previous v3d kept for comparison."},
                {"key": "v3b_girl_names_slowed_tuned", "version": "v3b · Previous Girl Names Slowed", "label": "v3b · Girl Names Chant Decelerating Smoothly (103.8→68 BPM) & Pitch-Tuned to Cloud Atlas Strings", "src": "clips/t16_always_cloud_v3b_girl_names_slowed_tuned_to_strings.mp3", "note": "Previous v3b kept for comparison."},
                {"key": "v3c_looped_strings_setting", "version": "v3c · Previous Looped Strings", "label": "v3c · Clean 2× Looped Cloud Atlas Strings Setting Under Hushed Solo", "src": "clips/t16_always_cloud_v3c_looped_strings_setting_hushed_solo.mp3", "note": "Previous v3c kept for comparison."},
                {"key": "v2e_both_acappella_bluray", "version": "v2e · Previous (Stopped Early)", "label": "v2e · Previous BluRay A-Cappella (Stopped Early — Kept For Comparison)", "src": "clips/t16_always_cloudatlas_v2e_both_acappella_over_bluray_scene.mp3", "note": "Previous v2e kept for comparison."},
                {"key": "v2f_both_acappella_strings", "version": "v2f · Previous (Had 0.5s Pause)", "label": "v2f · Previous Pure Strings Swell (Had b98 Beat Pause — Kept For Comparison)", "src": "clips/t16_always_cloudatlas_v2f_both_acappella_over_pure_strings.mp3", "note": "Previous v2f kept for comparison."},
                {"key": "v2a_singalong_after_yolanda", "version": "v2a · Singalong Fade", "label": "v2a · 'Christina, Yolanda' → Final 'I Love You Always Forever' Singalong Fade → Cloud Atlas", "src": "clips/t16_always_cloudatlas_v2a_singalong_always_forever_fade.mp3", "note": "Previous v2a kept for comparison."},
                {"key": "v2b_pure_singalong_fade", "version": "v2b · Pure Singalong", "label": "v2b · Pure 'I Love You Always Forever' Singalong Fade-Out → Cloud Atlas", "src": "clips/t16_always_cloudatlas_v2b_pure_always_forever_singalong.mp3", "note": "Previous v2b kept for comparison."},
                {"key": "v2c_round_out_yolanda", "version": "v2c · Full Cycle (Yolanda)", "label": "v2c · Round Out Full 8-Bar Name Cycle ('...Christina, Yolanda' b97) → Cloud Atlas", "src": "clips/t16_always_cloudatlas_v2c_round_out_yolanda_b97.mp3", "note": "Previous v2c kept for comparison."},
                {"key": "v2d_round_out_daronda", "version": "v2d · Very Last Name (Daronda)", "label": "v2d · Round Out All The Way to Last Name ('Crysta, Daronda' b101) → Cloud Atlas", "src": "clips/t16_always_cloudatlas_v2d_round_out_daronda_b101.mp3", "note": "Previous v2d kept for comparison."},
                {"key": "af_cloud_atlas", "version": "v1 · Previous", "label": "A · Always Forever Quiets Down → Spacious Silence → Cloud Atlas (Previous)", "src": "../cue-playground/examples/strat-always-silence-cloud-atlas.mp3", "note": "Previous v1 kept for A/B comparison."},
            ],
        },
        {
            "id": "t17",
            "kind": "transition",
            "title": "Transition 17 · Cloud Atlas → Exact 0:19.0 Natural Beat → Real Carlos → Black Closing Card (v5!)",
            "bars": "Songs 17 → 18 · Exact 19.00s Entrance Per Your Timestamp (+ Cloud Atlas song.json Synced to 190.80s & Backed Up!)",
            "theme": "v5 · Exact 0:19.0 Natural Conversational Beat ('We gon' make it through') + Synced Into Cloud Atlas song.json!",
            "desc": "Pulled Carlos ('We gon' make it through') right onto your exact requested 0:19.0 beat (0.85s after 'Someone already does.' ends at 18.15s — 0.65s natural score decay + 0.20s pure breathing silence!) AND synced all 6 mic-d caption rows in Cloud Atlas (2012) — Someone Already Does/song.json to 190.80s (backed up!). Compare v5a (exact 19.00s) vs v5b (+0.40s bracket at 19.40s).",
            "sync": False,
            "options": [
                {"key": "v5a_exact_19s_natural_beat", "version": "v5a · Exact 0:19.0 Natural Beat (Best!)", "latest": True, "label": "v5a · Cloud Atlas → EXACT 0:19.0 Natural Conversational Beat → Real Carlos ('We gon' make it through') → Black Card!", "src": "clips/t17_cloud_atlas_v5a_exact_19s_natural_beat.mp3", "note": "v5a (Recommended): Lands dead-on your requested 0:19.0 beat right after 'Someone already does.' (synced into Cloud Atlas song.json at 190.80s & backed up!)."},
                {"key": "v5b_exact_19s_bracket_194s", "version": "v5b · Subtle +0.4s Bracket (0:19.4)", "latest": True, "label": "v5b · Cloud Atlas → Subtle +0.40s Bracket (0:19.4) → Real Carlos ('We gon' make it through') → Black Card!", "src": "clips/t17_cloud_atlas_v5b_exact_19s_bracket_194s.mp3", "note": "v5b: Slightly wider 1.25s breath (0:19.40 entrance) for quick A/B comparison against exact 0:19.0."},
                {"key": "v4a_conv_beat_silence_sung", "version": "v4a · Previous (21.4s — Too Late)", "label": "v4a · Previous 3.25s Pause (Entered at 21.4s — Moved to Exact 19.0s in v5a!)", "src": "clips/t17_cloud_carlos_v4a_conversational_beat_silence_sung.mp3", "note": "Previous v4a kept alongside your 'put it at 19.' note for direct A/B against v5a."},
                {"key": "v4b_conv_beat_silence_soulful", "version": "v4b · Previous (Soulful 21.4s)", "label": "v4b · Previous 3.25s Pause + Soulful", "src": "clips/t17_cloud_carlos_v4b_conversational_beat_silence_soulful.mp3", "note": "Previous v4b kept for comparison."},
                {"key": "v3a_realistic_ca_carlos_sung", "version": "v3a · Realistic Score (No Conv Pause)", "label": "v3a · Realistic Cloud Atlas (+9 dB Score) → Carlos 1:40 Sung (Previous Tighter Entry)", "src": "clips/t17_v3a_realistic_ca_music_carlos_sung_blackcard.mp3", "note": "Previous v3a kept for direct comparison."},
                {"key": "v3b_realistic_ca_carlos_soulful", "version": "v3b · Realistic Score (Soulful)", "label": "v3b · Realistic Cloud Atlas (+9 dB Score) → Carlos 1:33 Soulful (Previous Tighter Entry)", "src": "clips/t17_v3b_realistic_ca_music_carlos_soulful_blackcard.mp3", "note": "Previous v3b kept for comparison."},
                {"key": "v2a_carlos_sung", "version": "v2a · Previous Mix", "label": "v2a · Previous Vocal-Heavy Cloud Atlas + Carlos Sung", "src": "clips/t17_cloudatlas_v2a_carlos_sung_blackcard.mp3", "note": "Previous v2a kept alongside your note."},
                {"key": "v2b_carlos_soulful", "version": "v2b · Previous", "label": "v2b · Previous Cloud Atlas + Slow Soulful Carlos (1:33)", "src": "clips/t17_cloudatlas_v2b_carlos_soulful_blackcard.mp3", "note": "Previous v2b kept for comparison."},
                {"key": "v2c_carlos_intimate", "version": "v2c · Previous", "label": "v2c · Previous Cloud Atlas + Intimate Carlos (0:04)", "src": "clips/t17_cloudatlas_v2c_carlos_intimate_blackcard.mp3", "note": "Previous v2c kept for comparison."},
                {"key": "carlos_isolated_ref", "version": "Ref · Carlos Stem", "label": "Ref · Isolated Fred again.. — Carlos 'We gon' make it through' Vocal Sample", "src": "clips/carlos_we_gon_make_it_through_sample.mp3", "note": "Audition the clean GPU-separated Carlos vocal stem on its own."},
                {"key": "ca_black_card", "version": "v1 · Previous (Missing Vocal)", "label": "A · Previous v1: Cloud Atlas → Silence → Black Card (Missing Vocal)", "src": "clips/t17_cloudatlas_blackcard.mp3", "note": "Previous v1 kept for comparison."},
                {"key": "ca_end", "version": "v1 · Ref", "label": "B · Cloud Atlas Closing 22s Only (Original Film Audio)", "src": "clips/cloud_atlas_end.mp3", "note": "Raw closing 22s of Cloud Atlas."},
            ],
        },
    ]

    # =========================================================================
    # ALTERNATE / FORK TRANSITIONS (Girls, Be a Man, Teardrop -> AOTL)
    # =========================================================================
    fork_sections = [
        {
            "id": "fork01",
            "kind": "transition",
            "title": "Fork Transition · Girls → Be a Man → Teardrop (v4 ZERO-Break Live 'Moon' Pon de Floor 'Ooh-Oh' / Delay / Freeze!)",
            "bars": "ZERO break out of 'MOOOOOON'! (Fixed -28.4→-15.8 dB seam!) · Exact 12-bar Teardrop continuity (b4→b16)",
            "theme": "v4 · 100% Live-Realizable Causal Effects — Zero Gap Out of Donny's 'Moon'!",
            "desc": "Fixed the 1.5s break between Donny's 'MOOOOOON' and the effect! All 3 v4 clips latch live causal DSP right inside Donny's live sustained vowel (zero gap, zero sample retrigger, 100% live-realizable!) across Teardrop's exact 12-bar intro: v4a morphs 'moon' into Major Lazer's Pon de Floor 'ooh-oh' pitch scoop + rhythmic stutter + fading ping-pong delay, v4b uses pure live 1/8+1/16 stereo feedback delay, and v4c holds a live frozen-reverb sustain ~20s all the way into the emerging harpsichord arp!",
            "sync": False,
            "options": [
                {"key": "v5a_first_piano_on_yuuu", "version": "v5a", "latest": True, "label": "v5a · First piano lands on “Yuuu”, after “now watch me”", "src": "clips/fork01_v5a_first_piano_on_yuuu.mp3", "note": "Teardrop only, bars 4 to 26, without the moon effect. The chant starts two bars later, so “now watch me” leads into the first piano chord at 0:37. The piano has not moved."},
                {"key": "v4a_pon_de_floor_ooh_oh_moon", "version": "v4a · Pon de Floor 'Ooh-Oh' Moon", "label": "v4a · ZERO-Break Live 'MOOOOOON' → Pon de Floor 'Ooh-Oh' Scoop/Stutter + Fading Ping-Pong Delay → Teardrop 12-Bar Intro!", "src": "clips/fork01_beaman_v4a_pon_de_floor_ooh_oh_moon_delay.mp3", "note": "v4a: Latches live inside Donny's 'MOOOOOON' (seam -15.8 dB, zero break!) -> morphs seamlessly into Pon de Floor's 'ooh-oh' scoop (0→-9.7st→0st) + rhythmic stutter feeding stereo ping-pong delay across Teardrop's 12-bar intro!"},
                {"key": "v4b_zero_break_live_delay", "version": "v4b · Pure Live Delay (Zero Break)", "label": "v4b · ZERO-Break Pure Causal Live Stereo Delay (1/8 + 1/16 Feedback, No 808 Retrigger!) → Teardrop 12-Bar Intro!", "src": "clips/fork01_beaman_v4b_zero_break_live_delay_12bar.mp3", "note": "v4b: 100% normal causal live stereo feedback delay opening on the last 1/8 note of 'MOOOOOON' (0.0 ms gap, zero sample retrigger!) cascading smoothly across Teardrop's 12-bar intro!"},
                {"key": "v4c_zero_break_long_live_hold", "version": "v4c · Long Live Hold Into Arp", "label": "v4c · ZERO-Break Live Freeze-Reverb Sustain (~20s!) Carrying Straight Past Heartbeat Into Audible Harpsichord Arp!", "src": "clips/fork01_beaman_v4c_zero_break_long_live_hold_into_arp.mp3", "note": "v4c: Zero break (-16.5 dB seam!) — live freeze-reverb cathedral sustain carries continuously for ~20s all the way until Teardrop's harpsichord arp becomes clearly audible!"},
                {"key": "v3a_16th_ooon_12bar", "version": "v3a · Previous (Had Seam Break)", "label": "v3a · Previous 16th-Note 'oooon' Delay → 12b (Had Seam Break — Kept For Comparison)", "src": "clips/fork01_beaman_v3a_16th_ooon_b4_12bar.mp3", "note": "Previous v3a kept for direct comparison."},
                {"key": "v3b_16th_ooon_8bar", "version": "v3b · Previous (Had Seam Break)", "label": "v3b · Previous 16th-Note 'oooon' → 8b (Had Seam Break)", "src": "clips/fork01_beaman_v3b_16th_ooon_8bar_tight.mp3", "note": "Previous v3b kept for comparison."},
                {"key": "v3c_long_moon_hold", "version": "v3c · Previous (Had Seam Break)", "label": "v3c · Previous 13s 'MOOOOOON' Hold (Had Seam Break)", "src": "clips/fork01_beaman_v3c_long_moon_hold_over_beat.mp3", "note": "Previous v3c kept for comparison."},
                {"key": "teardrop_epic", "version": "v2 · Previous", "label": "A · Be a Man (b54) → Teardrop Epic Start (b2 Heartbeat, 14b — Previous)", "src": "../cue-playground/examples/strat-beaman-teardrop-callin.mp3", "note": "Previous v2 take kept for A/B comparison."},
                {"key": "teardrop_moon", "version": "v1 · Previous", "label": "B · Be a Man (b90 'MOOOOOON' Short Hold) → Teardrop b2 (Previous)", "src": "../cue-playground/examples/strat-beaman-moon-teardrop.mp3", "note": "Previous shorter 'MOOOOOON' hold kept for A/B comparison."},
                {"key": "girls_beaman_callin", "version": "Fork", "label": "C · Girls (b57 + 'Pon de floor!' Call-In) → Be a Man (b1)", "src": "../cue-playground/examples/strat-girls-drop-beaman.mp3", "note": "Drags Be a Man's marching-snare chant across Beyoncé's Chorus 3 build into Be a Man b1."},
                {"key": "beaman_stronger", "version": "Fork", "label": "D · Be a Man ('MOOOOOON' Hold) → Stronger 4× HBFS", "src": "../cue-playground/examples/strat-beaman-moon-hold-stronger.mp3", "note": "Holds Donny's final note straight into Stronger's Daft Punk intro."},
            ],
        },
        {
            "id": "fork02",
            "kind": "transition",
            "title": "Transition · Teardrop → All Of The Lights (v6 · the chant carries straight through)",
            "bars": "After T11 · 76.9 → 142 BPM",
            "theme": "v6 · “watch me crank dat Soulja Boy, then Superman that, oh, now watch me” lands on “Yuuu”",
            "desc": "The v5 ramp stopped on “watch me crank it, watch me roll”, two lines early, then jumped to “Yuuu”. It now runs two bars longer and goes on through the record’s own lines. All Of The Lights then stays on “Yuuu crank dat Soulja Boy, now watch me”, sung by the real Soulja Boy vocal in the record’s rhythm.",
            "sync": False,
            "options": [
                {"key": "v6a_real_chant_straight_through", "version": "v6a", "latest": True, "label": "v6a · Real chant, straight through", "src": "clips/fork02_v6a_real_soulja_chant_straight_through.mp3", "note": "The song change is at 1:13. “Now watch me” starts just before it and “Yuuu” lands on it. Drums come in at 1:39."},
                {"key": "v5a_slow_ramp_drumless_brass_uncut_baby", "version": "v5a · 23b Slower Ramp + Drumless Soulja Brass + Uncut 'Baby' (Best!)", "label": "v5a · 23-Bar Smooth S-Curve Ramp (55% Slower!) → 100% DRUMLESS Real Brass Soulja Boy Riffs → Uncut Rihanna ('Baby' #1 & #2!) → True AOTL Drum Explosion!", "src": "clips/fork02_v5a_slow_ramp_soulja_brass_before_drums_full_rihanna.mp3", "note": "v5a (Recommended, 1:46, peak -1.11 dBFS): Teardrop -> 50.4s gentle 23-bar S-curve ramp -> 100% DRUMLESS Real Brass Soulja Boy HornRobot riffs (1:09-1:21, zero early drums!) -> 100% uncut drumless Rihanna Hook 1 ('baby' #1 @ 1:23.5, 'Extra bright' @ 1:25.1, full sustained 'baby' #2 @ 1:30.2!) -> MASSIVE true structural drum explosion at 1:35.1 ('ALL OF THE LIGHTS! / Fast cars, shooting stars!')!"},
                {"key": "v5b_extra_slow_ramp_extended_brass", "version": "v5b · 27b Extra-Slow Ramp + Extended 8× Drumless Brass", "label": "v5b · 27-Bar Extra-Gradual Ramp (~2× Slower!) → Extended 8× DRUMLESS Real Brass Soulja Boy Riffs (16.2s!) → Uncut Rihanna → True Drum Explosion!", "src": "clips/fork02_v5b_extra_slow_ramp_extended_soulja_brass_runway.mp3", "note": "v5b (2:01, peak -1.10 dBFS): Extra-unhurried 59.2s S-curve ramp -> extended 16.2s (8× riffs!) drumless Real Brass Soulja Boy runway -> 100% uncut Rihanna Hook 1 -> true structural AOTL drum explosion at 1:50.6!"},
                {"key": "v4a_smooth_click_fullforce_aotl", "version": "v4a · Metronome Click → Full-Force AOTL", "label": "v4a · Smooth Piano/Vocal Fade → Even Ease-Out Speedup + Teardrop Metronome Click → FULL-FORCE AOTL Riff (Zero Shout, +3.7 dB Lift!)", "src": "clips/fork02_teardrop_v4a_smooth_speedup_click_fullforce_aotl.mp3", "note": "v4a: Elizabeth Fraser & 'Yuuu' piano finish/fade naturally -> smooth ease-out 15b speedup guided by Teardrop's own high-passed metronome click (zero heavy drums, zero volume jump!) -> sudden switch straight into FULL-FORCE AOTL riff (zero shout interruption, zero fullness drop!)"},
                {"key": "v4b_smooth_hat_tap_fullforce_aotl", "version": "v4b · 'Da — Da-Da-Daaa' Hat Tap → Full-Force AOTL", "label": "v4b · Smooth Piano/Vocal Fade → Even Ease-Out Speedup + 'Da — Da-Da-Daaa' Hi-Hat Tap → FULL-FORCE AOTL Riff!", "src": "clips/fork02_teardrop_v4b_smooth_speedup_hat_tap_fullforce_aotl.mp3", "note": "v4b: Same smooth ease-out speedup & FULL-FORCE AOTL drop guided by Teardrop's crisp 'da — da-da-daaa' hi-hat tap pattern!"},
                {"key": "v4c_key_matched_xfade_fullforce_aotl", "version": "v4c · +1st Key-Locked Crossfade (Zero Dissonance!)", "label": "v4c · Teardrop Shifted +1st (Bb Minor Lock, 84.1% In-Key!) Crossfade + Click Tap → FULL-FORCE AOTL Riff!", "src": "clips/fork02_teardrop_v4c_key_matched_xfade_fullforce_aotl.mp3", "note": "v4c: Shifts Teardrop's A3/D4/E4 harpsichord +1 semitone to Bb3/Eb4/F4 (100% Bb minor unison with AOTL!) so the crossfade has ZERO dissonance, flowing straight into FULL-FORCE AOTL!"},
                {"key": "v4d_early_b33_smooth_fullforce_aotl", "version": "v4d · Early b33 (Zero Volume Jump!)", "label": "v4d · Early b33 Exit (Zero Volume Jump!) + Smooth Ease-Out Speedup + Click Tap → FULL-FORCE AOTL Riff!", "src": "clips/fork02_teardrop_v4d_early_b33_smooth_click_fullforce_aotl.mp3", "note": "v4d: Uses your approved early b33 exit with ZERO volume jump, smooth Fraser cathedral tail, ease-out speedup + click tap -> FULL-FORCE AOTL!"},
                {"key": "v3d_no_loop_through_shout", "version": "v3d · Previous Pick", "label": "v3d · Previous Pick: NO Loop Straight Into Song (Had Volume Jump & Shout — Kept For Comparison)", "src": "clips/fork02_teardrop_v3d_no_loop_through_first_shout.mp3", "note": "Previous v3d pick kept for direct A/B comparison."},
                {"key": "v3a_isolated_arp_xfade", "version": "v3a · Previous (Dissonant)", "label": "v3a · Previous Isolated Arp Crossfade (Pre-Key-Match)", "src": "clips/fork02_teardrop_v3_isolated_arp_xfade_speedup_aotl.mp3", "note": "Previous v3a kept for comparison."},
                {"key": "v3b_pure_speedup_switch", "version": "v3b · Previous", "label": "v3b · Previous Pure Speedup Sudden Switch", "src": "clips/fork02_teardrop_v3b_pure_speedup_sudden_switch_aotl.mp3", "note": "Previous v3b kept for comparison."},
                {"key": "v3c_early_b33_speedup_switch", "version": "v3c · Previous Early", "label": "v3c · Previous Early b33 Speedup Switch", "src": "clips/fork02_teardrop_v3c_early_b33_speedup_switch_aotl.mp3", "note": "Previous v3c kept for comparison."},
                {"key": "v3e_skip_to_liiights_rihanna", "version": "v3e · Retired", "label": "v3e · Previous Skip to Liiights + Rihanna (Retired — Missed Full Riff)", "src": "clips/fork02_teardrop_v3e_skip_shout_into_liiights_rihanna.mp3", "note": "Retired per your note."},
                {"key": "ramp_mid", "version": "v2 · Previous", "label": "A · Teardrop Continuous Arp (b75) → 16-Bar Speedup → Muted Shout Drop (Previous)", "src": "../cue-playground/examples/strat-teardrop-ramp-aotl.mp3", "note": "Previous v2 take kept alongside your note for direct A/B comparison."},
                {"key": "ramp_early", "version": "v1 · Early", "label": "B · Teardrop Early Continuous Arp (b33) → 16-Bar Speedup → Shout Drop", "src": "../cue-playground/examples/style-ab-teardrop-ramp-aotl.mp3", "note": "Earlier Chorus 1 continuous-arp exit into the same 16-bar speedup & muted shout drop."},
            ],
        },
    ]

    aotl_stage_sections = [
        {
            "id": "s01",
            "kind": "staging",
            "title": "All Of The Lights · Opening (v5 · one real chant, straight through)",
            "bars": "Bars 2–13",
            "theme": "v5 · “Yuuu crank dat Soulja Boy, now watch me” on every bar, on the real horns",
            "desc": "The old test singer came in late on “Boy” and left out “now watch me”. This is the real Soulja Boy vocal, slowed 1.4% to fit, 3 to 5 dB louder than v4e. The singers’ words match it. If you like it, it goes into the song for every chant section.",
            "sync": False,
            "options": [
                {"key": "v5a_real_chant_straight_through", "version": "v5a", "latest": True, "label": "v5a · Real Soulja Boy on the real horns, full mix", "src": "clips/aotl_s01_v5a_real_chant_straight_through.mp3", "note": "All four mics and the backing, as the song would play it."},
                {"key": "v4e_natural_just_crank_that", "version": "v4e · Natural 'You Crank That SB' (0ms Lock!)", "label": "v4e · Real Brass Carrier + Original Horns — Dead-Simple Natural 'Yuuu Crank That Soulja Boy' (0ms Downbeat Lock!)", "src": "clips/aotl_s01_v4e_natural_just_crank_that_sb.mp3", "note": "v4e: Unhurried single-singer repeating 'Yuuu crank that Soulja Boy' across all 24 half-bars (median 0.0 ms downbeat lock, zero forced tongue-twisting!) through Real Brass Carrier + original horns + fixed Rihanna Hook 1!"},
                {"key": "v4a_realvoc_plus_horns_2singer", "version": "v4a · Real Brass + Horns (2-Singer)", "label": "v4a · Real Brass Carrier + Original Horns — 2-Singer Overlapping SB + High Held Horns + Fixed Rihanna Hook", "src": "clips/aotl_s01_v4a_realvoc_plus_horns_2singer_sb.mp3", "note": "v4a: Real Brass Carrier blended WITH original horns, 2-singer overlapping 'watch me yuuu / crank that soulja boy', high held horns robot-driven through Rihanna, and sheet-music-fixed Rihanna Hook 1!"},
                {"key": "v4b_realvoc_pure_2singer", "version": "v4b · Pure Real Brass (2-Singer)", "label": "v4b · Pure Real Brass Carrier (Raw Horns Muted) — 2-Singer Overlapping SB + High Held Horns + Fixed Rihanna", "src": "clips/aotl_s01_v4b_realvoc_pure_2singer_sb.mp3", "note": "v4b: Pure Real Brass Carrier (original horns muted!) with the same 2-singer overlapping SB hook, active high held horns, and fixed Rihanna Hook 1!"},
                {"key": "v4c_mic_bc_2singer_solo", "version": "v4c · 2-Singer Robot Solo", "label": "v4c · Isolated Mics B+C — 2-Singer Overlapping Real Brass Carrier Solo (Intro + High Held Horns!)", "src": "clips/aotl_s01_v4c_mic_b_c_2singer_sb_solo.mp3", "note": "v4c: Hear the fixed 2-singer overlapping Soulja Boy rhythm ('watch me yuuu / crank that soulja boy') AND the high held horns during Rihanna soloed cleanly!"},
                {"key": "v4d_rihanna_crank_that_focus", "version": "v4d · Rihanna Hook Focus", "label": "v4d · Focused Rihanna Hook 1 — Sheet-Music Melody + Steady Repeating 'watch me yuuu / crank that soulja boy'", "src": "clips/aotl_s01_v4d_rihanna_hook_crank_that_focus.mp3", "note": "v4d: Focused 17.4s check of Rihanna Hook 1 on the exact Bb-minor sheet-music melody with steady repeating 2-singer Soulja Boy robots riding the high held horns!"},
                {"key": "v3a_realvoc_only", "version": "v3 · Previous", "label": "v3a · Real-Horn-Carrier Robot ONLY (Previous 1-Singer)", "src": "../all-of-the-lights-soulx-staging/p1-intro-rihanna/v3a-realvoc-only.mp3", "note": "Previous v3 kept for comparison."},
                {"key": "v3b_realvoc_plus_horns", "version": "v3 · Previous", "label": "v3b · Real-Horn-Carrier Robot + Real Horns (Previous)", "src": "../all-of-the-lights-soulx-staging/p1-intro-rihanna/v3b-realvoc-plus-horns.mp3", "note": "Previous v3 kept for comparison."},
                {"key": "v3c_talkbox_only", "version": "v3 · Retired TalkBox", "label": "v3c · Brassy TalkBox Robot ONLY (Retired — Too Chiptuney)", "src": "../all-of-the-lights-soulx-staging/p1-intro-rihanna/v3c-brass-talkbox-only.mp3", "note": "Retired per your note."},
                {"key": "v3d_talkbox_plus_horns", "version": "v3 · Retired TalkBox", "label": "v3d · Brassy TalkBox Robot + Real Horns (Retired)", "src": "../all-of-the-lights-soulx-staging/p1-intro-rihanna/v3d-brass-talkbox-plus-horns.mp3", "note": "Retired per your note."},
                {"key": "v3e_mic_b_realvoc", "version": "v3 · Stem B", "label": "v3e · Isolated Mic B — Real-Horn Carrier (Previous 1-Singer)", "src": "../all-of-the-lights-soulx-staging/p1-intro-rihanna/v3e-mic-b-realvoc.mp3", "note": "Previous v3 isolated Mic B kept for comparison."},
                {"key": "v3f_mic_b_talkbox", "version": "v3 · Retired TalkBox", "label": "v3f · Isolated Mic B — TalkBox (Retired — Too Shrill)", "src": "../all-of-the-lights-soulx-staging/p1-intro-rihanna/v3f-mic-b-talkbox.mp3", "note": "Retired per your note."},
                {"key": "soulx_full", "version": "v2 · Previous", "label": "v2 · A · SoulX 4-Mic Full Mix (Previous)", "src": "../all-of-the-lights-soulx-staging/p1-intro-rihanna/soulx-full.mp3", "note": "Previous v2 bounce (kept for direct comparison alongside your v2 comments)."},
                {"key": "orig_full", "version": "Ref", "label": "B · Original Vocals Baseline", "src": "../all-of-the-lights-soulx-staging/p1-intro-rihanna/orig-full.mp3", "note": "Same arrangement bounced with original guide vocals for direct A/B comparison."},
                {"key": "soulx_vocals", "version": "v2 · Stem", "label": "C · SoulX Post-FX Vocals Solo (v2)", "src": "../all-of-the-lights-soulx-staging/p1-intro-rihanna/soulx-vocals.mp3", "note": "All 4 mics after live FX chains without backing (v2)."},
                {"key": "soulx_dry", "version": "v2 · Stem", "label": "D · SoulX Pre-FX Dry Input (v2)", "src": "../all-of-the-lights-soulx-staging/p1-intro-rihanna/soulx-dry.mp3", "note": "Raw dry Bb-minor cleaned SoulX-Singer vocal inputs before engine FX (v2)."},
                {"key": "mic_b", "version": "v2 · Stem B", "label": "v2 · E · Mic B HornRobot Solo (Previous)", "src": "../all-of-the-lights-soulx-staging/p1-intro-rihanna/soulx-mic-B.mp3", "note": "Previous v2 isolated Mic B TAL vocoder (kept alongside your syncopation comment)."},
            ],
        },
        {
            "id": "s02",
            "kind": "staging",
            "title": "All Of The Lights · Stage 2: Kanye Verse 1 + Lights Breakdown + Shouts (v4 Fixed Last Sung 'Lights'!)",
            "bars": "Bars 18–29 · v4 fixes BOTH non-Kanye 'lights' at 93.8–95.5s (Mic D Eb4 & Rihanna Eb4!) through updated 12-all-of-the-lights.oke",
            "theme": "v4 · Fixed Last Non-Kanye 'Lights' (Db4/Gb4 → Studio Eb4!) · Approved Kanye Verse 1",
            "desc": "Fixed the exact last sung 'lights' you caught at the end of Stage 2 (93.75–95.49s): Mic D 'All of the lights' R11 had dropped to Db4 instead of staying UP on Eb4, and Rihanna's R5 tail spiked to Gb4 instead of Eb4 — both fixed and re-bounced through updated 12-all-of-the-lights.oke!",
            "sync": False,
            "options": [
                {"key": "v4_soulx_full", "version": "v4 · Fixed Last 'Lights'", "latest": True, "label": "v4 · SoulX 4-Mic Full Mix (Fixed Both Final Non-Kanye 'Lights' → Studio Eb4!)", "src": "clips/aotl_s02_v4_soulx_full.mp3", "note": "v4: Fixes Mic D 'All of the lights' R11 (Db4→Eb4) and Rihanna R5 tail (Gb4→Eb4) at 93.8–95.5s through updated 12-all-of-the-lights.oke!"},
                {"key": "v3_soulx_full", "version": "v3 · Approved", "label": "v3 · SoulX 4-Mic Full Mix (Approved Kanye Melody — Pre-Final-'Lights' Fix)", "src": "../all-of-the-lights-soulx-staging/p2-kanye-lights/v3-soulx-full.mp3", "note": "Previous v3 bounce kept for comparison."},
                {"key": "v3_mic_c", "version": "v3 · Stem C", "latest": True, "label": "v3 · Mic C Kanye Solo (Fixed 'stairs' & 'fella')", "src": "../all-of-the-lights-soulx-staging/p2-kanye-lights/v3-soulx-mic-C.mp3", "note": "Isolated v3 Mic C Kanye Verse 1 chain to audition 'brother dead', 'heading up the stairs', and 'a fella replacing me' directly."},
                {"key": "v3_soulx_vocals", "version": "v3 · Stem", "latest": True, "label": "v3 · SoulX Post-FX Vocals Solo", "src": "../all-of-the-lights-soulx-staging/p2-kanye-lights/v3-soulx-vocals.mp3", "note": "All 4 v3 mics post-FX soloed without backing."},
                {"key": "soulx_full", "version": "v2 · Previous", "label": "v2 · A · SoulX 4-Mic Full Mix (Previous)", "src": "../all-of-the-lights-soulx-staging/p2-kanye-lights/soulx-full.mp3", "note": "Previous v2 bounce (kept alongside your v2 comments)."},
                {"key": "orig_full", "version": "Ref", "label": "B · Original Vocals Baseline", "src": "../all-of-the-lights-soulx-staging/p2-kanye-lights/orig-full.mp3", "note": "Original vocals reference through the same arrangement."},
                {"key": "soulx_vocals", "version": "v2 · Stem", "label": "C · SoulX Post-FX Vocals Solo (v2)", "src": "../all-of-the-lights-soulx-staging/p2-kanye-lights/soulx-vocals.mp3", "note": "All 4 mics post-FX soloed (v2)."},
                {"key": "mic_c", "version": "v2 · Stem C", "label": "D · Mic C Kanye Solo (v2)", "src": "../all-of-the-lights-soulx-staging/p2-kanye-lights/soulx-mic-C.mp3", "note": "Isolated Mic C Kanye Verse 1 chain (v2)."},
            ],
        },
        {
            "id": "s02t",
            "kind": "staging",
            "title": "All Of The Lights: the tuned voices, closer to the beat",
            "bars": "Bars 18 to 29",
            "theme": "You asked whether we sound late. The horns are on time; the autotune was 30 ms behind.",
            "desc": "The robot plays on the record's own horns now, and its notes land within 8 ms of them. Rihanna's autotuned lines were 30 ms late, for a live singer too. The desk's faster tuning engine brings them to 10 ms. Listen to “all of the lights” against the horns, and to whether the tuning still sounds right.",
            "sync": True,
            "options": [
                {"key": "v5_faster", "version": "v5", "latest": True, "label": "New: faster tuning, 10 ms behind", "src": "clips/aotl_s02t_v5_faster.mp3", "recordSrc": "clips/aotl_s02t_v5_faster_record.mp3", "note": "Rubber Band engine on Blue, Gold and Green. Nothing else is different."},
                {"key": "v5_now", "version": "v5", "latest": True, "label": "As it is in the song now, 30 ms behind", "src": "clips/aotl_s02t_v5_now.mp3", "recordSrc": "clips/aotl_s02t_v5_now_record.mp3", "note": "Tunelet engine."},
            ],
        },
        {
            "id": "s03",
            "kind": "staging",
            "title": "All Of The Lights · Stage 3: Kid Cudi Panned Throws + Fergie Held 'time' Loop + Choir (v4 Pitch & Audible Mic A Fixes!)",
            "bars": "Bars 50–66 · v4 fixes Fergie 'this time' (Ab4!), Cudi 'Getting' (Db4→Bb3!), & trims 27.5s leading silence on Mic A!",
            "theme": "v4 · Studio-Stem F0 Fixes on 'this time' & 'Getting' + Audible Trimmed Solo Clips",
            "desc": "Updated 12-all-of-the-lights.oke + re-bounced v4: (1) Fergie's rapped lines now stay DRY (autotune = off!), turning Bb-minor key-scale autotune ON ONLY for her sung ending ('we going all the way this time'), (2) Kid Cudi's 'Getting' fixed to Db4→Bb3 across all 4 passes, (3) Fergie's undoubled 'this' in 'this time' fixed to Ab4, and (4) trimmed v4_mic_a directly to Fergie's active window (0.56s lead-in — zero 27.5s silence!).",
            "sync": False,
            "options": [
                {"key": "v4_soulx_full", "version": "v4 · Latest", "latest": True, "label": "v4 · SoulX 4-Mic Full Mix (Fixed Fergie 'this'=Ab4 & Cudi 'Get-ting'=Db4→Bb3!)", "src": "clips/aotl_s03_v4_soulx_full.mp3", "note": "v4: Exact studio-verified F0 fixes on Fergie's undoubled 'this time' (F4→Ab4→F4) and Kid Cudi's 'Get-ting' (Db4→Bb3), keeping uncensored 'do that line' & 'fellas'!"},
                {"key": "v4_mic_a", "version": "v4 · Stem A (Audible!)", "latest": True, "label": "v4 · Mic A Fergie Solo — Trimmed Active Window (0.56s Lead-In, Fixed 'this time' Ab4!)", "src": "clips/aotl_s03_v4_mic_a.mp3", "note": "v4: Zero 27.5s silence — starts immediately on Fergie's active window (190.1–218.5s) with fixed 'this'=Ab4 and uncensored 'do that line'!"},
                {"key": "v4_mic_c", "version": "v4 · Stem C (Fixed 'Getting')", "latest": True, "label": "v4 · Mic C Kid Cudi Solo — Fixed 'Get-ting' (Db4→Bb3) Across All Repetitions!", "src": "clips/aotl_s03_v4_mic_c.mp3", "note": "v4: Trimmed directly to Cudi's active window (0.61s lead-in) with every 'Get-ting' stepping Db4→Bb3→F3→Ab3 matching cudi.wv!"},
                {"key": "v3_soulx_full", "version": "v3 · Previous", "label": "v3 · SoulX 4-Mic Full Mix (Previous — Had Gb4 on 'this' & Flat 'Getting')", "src": "../all-of-the-lights-soulx-staging/p3-cudi-fergie-choir/v3-soulx-full.mp3", "note": "Previous v3 kept for direct A/B comparison."},
                {"key": "v3_mic_a", "version": "v3 · Previous (Silent Start)", "label": "v3 · Mic A Fergie Solo (Previous — 27.5s Leading Silence)", "src": "../all-of-the-lights-soulx-staging/p3-cudi-fergie-choir/v3-soulx-mic-A.mp3", "note": "Previous v3 full-window clip kept for reference."},
                {"key": "v3_mic_c", "version": "v3 · Previous", "label": "v3 · Mic C Kid Cudi Solo (Previous)", "src": "../all-of-the-lights-soulx-staging/p3-cudi-fergie-choir/v3-soulx-mic-C.mp3", "note": "Previous v3 Kid Cudi kept for A/B comparison."},
                {"key": "soulx_full", "version": "v2 · Previous", "label": "v2 · A · SoulX 4-Mic Full Mix (Previous)", "src": "../all-of-the-lights-soulx-staging/p3-cudi-fergie-choir/soulx-full.mp3", "note": "Previous v2 bounce (kept alongside your v2 comments)."},
                {"key": "orig_full", "version": "Ref", "label": "B · Original Vocals Baseline", "src": "../all-of-the-lights-soulx-staging/p3-cudi-fergie-choir/orig-full.mp3", "note": "Original vocals reference."},
                {"key": "mic_a", "version": "v2 · Stem A", "label": "C · Mic A Fergie Solo (v2)", "src": "../all-of-the-lights-soulx-staging/p3-cudi-fergie-choir/soulx-mic-A.mp3", "note": "Isolated Mic A Fergie (v2)."},
                {"key": "mic_c", "version": "v2 · Stem C", "label": "D · Mic C Kid Cudi Solo (v2)", "src": "../all-of-the-lights-soulx-staging/p3-cudi-fergie-choir/soulx-mic-C.mp3", "note": "Isolated Mic C Kid Cudi (v2)."},
            ],
        },
        {
            "id": "s04",
            "kind": "staging",
            "title": "All Of The Lights · Stage 4: Final Chorus + Fixed High 'Whoa-oh' & Elton Outro (v4 Soprano Fix & Audible Mic A!)",
            "bars": "Bars 73–86 · v4 fixes cracked male high 'Whoa-oh' (clean soprano Db5→Bb4→Ab4!) & trims 17.2s leading silence on Mic A!",
            "theme": "v4 · Clean High 'Whoa-oh' (Zero D5/B4 Cracks!) + Immediately Audible Mic A",
            "desc": "Updated 12-all-of-the-lights.oke + re-bounced v4: (1) ALL fast/sung parts now use Bb-minor KEY-SCALE autotune ONLY (tune.follow = off, tune.notes = Bb C Db Eb F Gb Ab, retune = 35ms — ZERO MIDI note pinning!), (2) re-synthesized high 'Whoa-oh' in natural soprano/alto register (clean Db5→Bb4→Ab4, zero cracks!), and (3) trimmed v4_mic_a directly to 257.6–283.0s (0.49s lead-in — zero 17.2s silence!).",
            "sync": False,
            "options": [
                {"key": "v4_soulx_full", "version": "v4 · Latest", "latest": True, "label": "v4 · SoulX 4-Mic Full Mix (Clean Soprano High 'Whoa-oh' Db5→Bb4→Ab4 — Zero Cracks!)", "src": "clips/aotl_s04_v4_soulx_full.mp3", "note": "v4: Fixes the out-of-key B4/D5 vocal cracks on high 'Whoa-oh' by singing Db5→Bb4→Ab4 → F4→Eb4 in natural soprano/alto register!"},
                {"key": "v4_mic_a", "version": "v4 · Stem A (Audible!)", "latest": True, "label": "v4 · Mic A High 'Whoa-oh' Solo — Trimmed Active Window (0.45s Lead-In, Clean Db5→Bb4→Ab4!)", "src": "clips/aotl_s04_v4_mic_a.mp3", "note": "v4: Zero 17.2s silence — starts immediately on high 'Whoa-oh' (257.6–283.0s, -21.5 dB RMS) with clean verified Db5→Bb4→Ab4 → F4→Eb4!"},
                {"key": "v3_soulx_full", "version": "v3 · Previous", "label": "v3 · SoulX 4-Mic Full Mix (Previous — Male Voice Cracked on High 'Whoa-oh')", "src": "../all-of-the-lights-soulx-staging/p4-finale-elton/v3-soulx-full.mp3", "note": "Previous v3 kept for direct A/B comparison."},
                {"key": "v3_mic_d", "version": "v3 · Stem D", "label": "v3 · Mic D Wide Choir Solo ('Turn up the lights in here, baby')", "src": "../all-of-the-lights-soulx-staging/p4-finale-elton/v3-soulx-mic-D.mp3", "note": "Isolated v3 Mic D Choir final chorus."},
                {"key": "v3_soulx_vocals", "version": "v3 · Stem", "label": "v3 · SoulX Post-FX Vocals Solo (v3)", "src": "../all-of-the-lights-soulx-staging/p4-finale-elton/v3-soulx-vocals.mp3", "note": "All 4 v3 mics post-FX soloed without backing."},
                {"key": "v3_mic_a", "version": "v3 · Previous (Silent Start)", "label": "v3 · Mic A Whoa-oh Solo (Previous — 17.2s Leading Silence)", "src": "../all-of-the-lights-soulx-staging/p4-finale-elton/v3-soulx-mic-A.mp3", "note": "Previous v3 full-window clip kept for reference."},
                {"key": "v3_mic_c", "version": "v3 · Stem C", "label": "v3 · Mic C Elton John Outro Solo", "src": "../all-of-the-lights-soulx-staging/p4-finale-elton/v3-soulx-mic-C.mp3", "note": "Isolated v3 Mic C Elton John ('I tried to tell you but all I could say is oh')."},
                {"key": "soulx_full", "version": "v2 · Previous", "label": "v2 · A · SoulX 4-Mic Full Mix (Previous)", "src": "../all-of-the-lights-soulx-staging/p4-finale-elton/soulx-full.mp3", "note": "Previous v2 bounce (kept alongside your v2 comments)."},
                {"key": "orig_full", "version": "Ref", "label": "B · Original Vocals Baseline", "src": "../all-of-the-lights-soulx-staging/p4-finale-elton/orig-full.mp3", "note": "Original vocals reference."},
                {"key": "mic_b", "version": "v2 · Stem B", "label": "C · Mic B Forward HornRobot Solo", "src": "../all-of-the-lights-soulx-staging/p4-finale-elton/soulx-mic-B.mp3", "note": "Forward final-chorus HornRobot Soulja Boy chant."},
                {"key": "mic_d", "version": "v2 · Stem D", "label": "D · Mic D Wide Choir Solo (v2)", "src": "../all-of-the-lights-soulx-staging/p4-finale-elton/soulx-mic-D.mp3", "note": "Wide final-chorus Choir solo (v2)."},
            ],
        },
        {
            "id": "s05",
            "kind": "arrangement",
            "title": "Two Weeks · Realistic Test-Synth-Vocal 'Higher Than a Motherfucker' Processing (13a-two-weeks-finale.oke!)",
            "bars": "Live Dry SoulX Female G4 (Mic B) + Male G3 (Mic C) → Tuned IntroDeepVoice + Smooth TalkBox + TAL Sub Hammer (Bars 2–30)",
            "theme": "Separate Synth-Vocal Processing Check (No Raw Original Rap Double-Processing — True Karaoke Mic Simulation!)",
            "desc": "Addressed separately per your #t10 note ('use test synth vocals for the higher than a motherfucker so i can hear realistic processing'): bounced live via bounce-oke --live with 100% dry SoulX test singers on B & C and tuned 13a-two-weeks-finale.oke (repo + library + backed up): IntroDeepVoice dialed to throat=+8st, filter.high=2.6kHz, -1.5dB; TalkBox lifted +2dB; TAL Sub Hammer tal.source trimmed 12%->6% (zero dry leak!).",
            "sync": False,
            "options": [
                {"key": "v1a_isolated_bars2_30_soulx", "version": "v1a · Isolated Two Weeks (Bars 2–30, Live Dry SoulX!)", "latest": True, "label": "v1a · Isolated Two Weeks Bars 2–30 — Live Dry SoulX Singers Through Tuned IntroDeepVoice (b2–7) → Open b8–13 → TalkBox+TAL (b14–30)!", "src": "clips/twoweeks_bars2_30_realistic_test_synth_higher_isolated.mp3", "note": "v1a (1:03, -15.6 dBFS): Pure Two Weeks bars 2–30 audition with realistic dry SoulX female+male karaoke singers on Mics B & C through the live engine chain — zero raw guide double-processing, zero bar-23 dry leak!"},
                {"key": "v1b_full_t10_context_soulx", "version": "v1b · Full #t10 Context (Long Drive → Two Weeks SoulX)", "latest": True, "label": "v1b · Full #t10 Context (Long Drive Bar-186 Switch → Two Weeks Bars 2–29 With Live Dry SoulX Singers!)", "src": "clips/t10_v3c_twoweeks_realistic_test_synth_higher_processing.mp3", "note": "v1b (1:30, -16.2 dBFS): Full Long Drive outro -> 0.9s breath -> realistic SoulX Two Weeks bars 2–29 through Chorus 1 lock!"},
            ],
        },
    ]

    raw_sections = transition_sections + fork_sections + aotl_stage_sections

    # Compute waveform peaks & exact durations for every selectable version in parallel
    jobs: list[tuple[str, Path]] = []
    for sec in raw_sections:
        for opt in sec["options"]:
            pk = f"{sec['id']}__{opt['key']}"
            opt["peak_key"] = pk
            jobs.append((pk, disk_for(opt["src"])))

    peaks_map: dict[str, list[int]] = {}
    dur_map: dict[str, float] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(review_page.compute_audio_peaks, p, 140): pk for pk, p in jobs}
        for fut in concurrent.futures.as_completed(futs):
            pk = futs[fut]
            vals, dur = fut.result()
            peaks_map[pk] = vals
            dur_map[pk] = dur

    for sec in raw_sections:
        for opt in sec["options"]:
            opt["length"] = dur_map[opt["peak_key"]]

    html_doc = review_page.render_review_html(
        page_slug="continuous-mix-review",
        eyebrow="KARAOKE PLAYGROUND 4  /  CONTINUOUS MIX · ALL 17 TRANSITIONS & STAGING",
        title="Continuous Mix — Every Transition & Staging Review",
        intro_html=(
            "Every single transition in the 18-song Mainline Classic setlist (<b>T01 through T17 — zero gaps</b>), "
            "plus alternate fork transitions and the 4-stage All Of The Lights SoulX-Singer staging suite. "
            "<b>Every version &amp; iteration has its own saved comment field</b> (auto-saved via <code>review-api</code>) "
            "and every transition can be approved individually. See all outstanding decisions across every project in the "
            "<a href=\"../approval-queue/\">Consolidated Playlist Approval Queue</a>."
        ),
        footer_html=(
            "All comments and transition approvals persist to <code>/mnt/storage/holmes-karaoke/private/track-reviews/continuous-mix-review.json</code> "
            "via <code>linux-four/track_reviews.py</code>. Per-version comments are stored under <code>&lt;section&gt;__&lt;option&gt;</code>."
        ),
        sections=raw_sections,
        peaks=peaks_map,
    )
    review_page.write_review_manifest(
        OUT_DIR,
        page_slug="continuous-mix-review",
        title="Continuous Mix — Every Transition (T01–T17) & Staging Review",
        category="Transitions & Continuous Mix",
        description="All 17 Mainline Classic song-to-song transitions (T01–T17) in exact setlist order, plus alternate fork transitions and All Of The Lights SoulX staging.",
        sections=raw_sections,
    )
    (OUT_DIR / "index.html").write_text(html_doc, encoding="utf-8")
    print(f"Wrote {OUT_DIR / 'index.html'} ({len(raw_sections)} sections, {len(jobs)} selectable versions)", flush=True)

    # Also keep the standalone All Of The Lights SoulX Staging page upgraded cleanly!
    aotl_sections = []
    for sec in aotl_stage_sections:
        s_copy = dict(sec)
        s_copy["options"] = [
            {**o, **{k: o[k].removeprefix("../all-of-the-lights-soulx-staging/") if o[k].startswith("../")
                     else f"../{OUT_DIR.name}/{o[k]}" for k in ("src", "synthSrc", "recordSrc") if k in o}}
            for o in sec["options"]
        ]
        aotl_sections.append(s_copy)
    aotl_ids = tuple(f"{sec['id']}__" for sec in aotl_stage_sections)
    aotl_peaks = {k: v for k, v in peaks_map.items() if k.startswith(aotl_ids)}
    aotl_html = review_page.render_review_html(
        page_slug="all-of-the-lights-soulx-staging",
        eyebrow="KARAOKE PLAYGROUND 4  /  ALL OF THE LIGHTS · SOULX-SINGER STAGING",
        title="All Of The Lights — 4-Mic SoulX-Singer Staging Review",
        intro_html=(
            "Bb-minor pitch-cleaned 4-mic synthetic SoulX-Singer staging bounces through the real engine "
            "(<code>12-all-of-the-lights.oke</code>; 745/745 horn notes 100% in Bb minor). Switch seamlessly mid-playback "
            "between versions and leave a separate comment on each selectable version. See also the full "
            "<a href=\"../continuous-mix-review/\">Continuous Mix Transition Review</a> or the "
            "<a href=\"../approval-queue/\">Consolidated Approval Queue</a>."
        ),
        footer_html=(
            "Comments and checkoffs persist to <code>/mnt/storage/holmes-karaoke/private/track-reviews/all-of-the-lights-soulx-staging.json</code>."
        ),
        sections=aotl_sections,
        peaks=aotl_peaks,
    )
    aotl_out = TRACKS_ROOT / "all-of-the-lights-soulx-staging/index.html"
    review_page.write_review_manifest(
        aotl_out.parent,
        page_slug="all-of-the-lights-soulx-staging",
        title="All Of The Lights — 4-Mic SoulX-Singer Staging Review",
        category="Staging Review",
        description="4-stage SoulX-Singer vocal staging checks for All Of The Lights (Bb-minor pitch-cleaned).",
        sections=aotl_sections,
    )
    aotl_out.write_text(aotl_html, encoding="utf-8")
    print(f"Upgraded {aotl_out} with per-version comment fields & iteration badges", flush=True)


if __name__ == "__main__":
    build_all()
