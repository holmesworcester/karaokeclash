"""Parameterized rhythm-fitting algorithm and key-frame audio warping for .oke loops and duets.

Maps a recorded vocal phrase onto a target song's carrier rhythm using four
clean, author-facing parameters (no hand-edited per-word nudges):

- ``warp``: ``"tempo"`` (bar-phase lock to backing) or ``"natural"`` (source speed)
- ``shift``: ``"auto"`` or explicit bar offset (e.g. ``+1/16``, ``-1 beat``)
- ``fit``: ``0.0..1.0`` fraction to bend each vocal attack toward its DP-matched carrier target
- ``articulation``: ``0.0..1.0`` tradeoff between carrier coverage (0) and attack alignment (1)
- ``max_stretch``: ``> 1.0`` singability bound on local inter-word compression/expansion
"""
from dataclasses import dataclass
import ctypes
from functools import lru_cache
from itertools import pairwise
import math
from pathlib import Path
from statistics import median
import subprocess

import numpy as np

import song_builder_audio as audio
from lyric_censor import match_token

RATE = 48000
_BINS_PER_BAR = 64


@dataclass(frozen=True)
class CarrierProfile:
    period: float
    attacks: list  # list of (phase_bars, strength) sorted by phase in [0, period)
    coverage: np.ndarray  # length = round(period * bins_per_bar), values in [0, 1]
    bins_per_bar: int = _BINS_PER_BAR
    wrapped: bool = True

    def mean_coverage(self, a: float, b: float) -> float:
        if len(self.coverage) == 0 or b <= a:
            return 0.0
        n = len(self.coverage)
        lo = int(math.floor(a * self.bins_per_bar))
        hi = max(lo + 1, int(math.ceil(b * self.bins_per_bar)))
        if self.wrapped:
            idx = np.arange(lo, hi) % n
            return float(self.coverage[idx].mean())
        lo_c = max(0, lo)
        hi_c = min(n, hi)
        if hi_c <= lo_c:
            return 0.0
        return float(self.coverage[lo_c:hi_c].mean())

    def unwrapped_attacks(self, lo: float, hi: float) -> list:
        """Return [(phase, strength, idx), ...] covering [lo, hi]."""
        if not self.attacks:
            return []
        if not self.wrapped:
            return [(phi, s, i) for i, (phi, s) in enumerate(self.attacks) if lo <= phi <= hi]
        out = []
        p = self.period
        k_lo = math.floor(lo / p) - 1
        k_hi = math.ceil(hi / p) + 1
        for k in range(k_lo, k_hi + 1):
            base = k * p
            for i, (phi, s) in enumerate(self.attacks):
                pos = base + phi
                if lo <= pos <= hi:
                    out.append((pos, s, (k, i)))
        out.sort(key=lambda item: item[0])
        return out

    def coverage_edges(self, lo: float, hi: float) -> list:
        """Return phases where carrier coverage rises steeply (good for chord entries)."""
        if len(self.coverage) < 4:
            return []
        c = self.coverage
        prev = np.roll(c, 1) if self.wrapped else np.concatenate(([0.0], c[:-1]))
        rises = np.flatnonzero((c - prev) >= 0.25)
        if not len(rises):
            return []
        phases = [int(r) / self.bins_per_bar for r in rises]
        if not self.wrapped:
            return [phi for phi in phases if lo <= phi <= hi]
        out = []
        p = self.period
        for k in range(math.floor(lo / p) - 1, math.ceil(hi / p) + 2):
            for phi in phases:
                pos = k * p + phi
                if lo <= pos <= hi:
                    out.append(pos)
        return sorted(out)


@dataclass(frozen=True)
class FitResult:
    placed: list
    target: list
    fitted: list
    shift: float
    metrics: dict


def _cluster_notes(tracks, bars, spans, cluster_sec=0.035):
    """Collect simultaneous carrier notes inside spans as (onset_sec, end_sec, weight)."""
    raw = []
    for track in tracks:
        for a, b, pitch, vel in track.get("notes", ()):
            if b <= a or vel <= 0:
                continue
            mid_bar = math.floor(audio.bar_phase(bars, (a + b) / 2))
            if any(lo <= mid_bar < hi for lo, hi in spans):
                raw.append((a, b, pitch, vel))
    raw.sort(key=lambda item: item[0])
    events = []
    for a, b, pitch, vel in raw:
        if events and a - events[-1][0] <= cluster_sec:
            events[-1][1] = max(events[-1][1], b)
            events[-1][2].add(pitch)
            events[-1][3] = max(events[-1][3], vel)
        else:
            events.append([a, b, {pitch}, vel])
    return [
        (a, b, (1.0 + 0.25 * min(4, len(pitches) - 1)) * (0.6 + 0.4 * (vel / 127.0)))
        for a, b, pitches, vel in events
    ]


def _peak_attacks(points, period, wrapped=True, bins_per_bar=_BINS_PER_BAR, min_rel=0.18):
    """Find crisp recurring attack peaks via Gaussian kernel density (immune to chaining)."""
    if not points or period <= 0:
        return []
    n_bins = max(4, round(period * bins_per_bar))
    hist = np.zeros(n_bins, dtype=np.float64)
    for phi, w in points:
        pos = (phi % period) if wrapped else phi
        if not (0.0 <= pos <= period):
            continue
        idx = int(round(pos * bins_per_bar))
        if wrapped:
            idx %= n_bins
        else:
            idx = min(n_bins - 1, max(0, idx))
        hist[idx] += w

    # Narrow Gaussian smoothing (sigma ~ 0.9 bins = ~1/70 bar) resolves 16ths without chaining.
    radius = 3
    offsets = np.arange(-radius, radius + 1, dtype=np.float64)
    kernel = np.exp(-0.5 * (offsets / 0.9) ** 2)
    kernel /= kernel.sum()
    if wrapped:
        padded = np.concatenate((hist[-radius:], hist, hist[:radius]))
    else:
        padded = np.pad(hist, radius, mode="constant")
    smooth = np.convolve(padded, kernel, mode="valid")
    peak_max = float(np.max(smooth))
    if peak_max <= 0:
        return []

    # Local maxima with minimum separation of 3 bins (~1/21 bar).
    candidates = []
    for i in range(n_bins):
        left = smooth[(i - 1) % n_bins] if wrapped else (smooth[i - 1] if i > 0 else 0.0)
        right = smooth[(i + 1) % n_bins] if wrapped else (smooth[i + 1] if i + 1 < n_bins else 0.0)
        if smooth[i] >= left and smooth[i] > right and smooth[i] >= min_rel * peak_max:
            candidates.append((smooth[i], i))
    # Greedy non-maximum suppression by peak height.
    candidates.sort(key=lambda item: -item[0])
    chosen = []
    min_sep = 3
    for val, idx in candidates:
        if wrapped:
            too_close = any(min((idx - c) % n_bins, (c - idx) % n_bins) < min_sep for _, c in chosen)
        else:
            too_close = any(abs(idx - c) < min_sep for _, c in chosen)
        if not too_close:
            chosen.append((val, idx))

    attacks = []
    for val, idx in chosen:
        # Sub-bin centroid over +/-1 bin neighborhood.
        num = 0.0
        den = 0.0
        for d in (-1, 0, 1):
            j = (idx + d) % n_bins if wrapped else idx + d
            if 0 <= j < n_bins:
                w = smooth[j]
                num += (idx + d) * w
                den += w
        center = (num / den) if den > 0 else float(idx)
        phi = (center / bins_per_bar) % period if wrapped else max(0.0, min(period, center / bins_per_bar))
        attacks.append((phi, float(min(1.0, val / peak_max))))
    attacks.sort(key=lambda item: item[0])
    return attacks


def carrier_profile(bars, tracks, spans, period=None):
    """Build a rhythmic attack + coverage profile for a repeating loop or continuous span."""
    events = _cluster_notes(tracks, bars, spans)
    if period is not None:
        p = float(period)
        n_bins = max(4, round(p * _BINS_PER_BAR))
        cov_accum = np.zeros(n_bins, dtype=np.float64)
        # Support both integer bar periods and sub-bar periods (e.g. 0.5 bars = 2 beats).
        pass_ranges = []
        for lo, hi in spans:
            span_len = hi - lo
            n_sub = max(1, int(math.ceil(span_len / p - 1e-9)))
            for k in range(n_sub):
                a_p = lo + k * p
                pass_ranges.append((a_p, min(float(hi), a_p + p)))
        n_passes = max(1, len(pass_ranges))
        folded = []
        for a, b, w in events:
            pa = audio.bar_phase(bars, a)
            pb = audio.bar_phase(bars, b)
            origin = next((start for start, stop in pass_ranges if start - 1e-6 <= pa < stop), None)
            if origin is None:
                continue
            rel_a = (pa - origin) % p
            rel_dur = max(1.0 / _BINS_PER_BAR, min(p, pb - pa))
            folded.append((rel_a, w))
            i0 = int(math.floor(rel_a * _BINS_PER_BAR)) % n_bins
            span_bins = max(1, int(math.ceil(rel_dur * _BINS_PER_BAR)))
            for step in range(min(n_bins, span_bins)):
                cov_accum[(i0 + step) % n_bins] += 1.0
        cov = np.clip(cov_accum / n_passes, 0.0, 1.0)
        attacks = _peak_attacks(folded, p, wrapped=True, min_rel=0.20)
        return CarrierProfile(period=p, attacks=attacks, coverage=cov, wrapped=True)

    # Unwrapped continuous span (e.g. continuous duet)
    first, end = spans[0][0], spans[-1][1]
    count = max(1, end - first)
    n_bins = count * _BINS_PER_BAR
    cov = np.zeros(n_bins, dtype=np.float64)
    rel_points = []
    for a, b, w in events:
        rel_a = audio.bar_phase(bars, a) - first
        rel_b = audio.bar_phase(bars, b) - first
        if rel_b <= 0 or rel_a >= count:
            continue
        rel_points.append((max(0.0, rel_a), w))
        i0 = max(0, int(math.floor(rel_a * _BINS_PER_BAR)))
        i1 = min(n_bins, max(i0 + 1, int(math.ceil(rel_b * _BINS_PER_BAR))))
        if i1 > i0:
            cov[i0:i1] = 1.0
    attacks = _peak_attacks(rel_points, float(count), wrapped=False, min_rel=0.22)
    return CarrierProfile(period=float(count), attacks=attacks, coverage=cov, wrapped=False)


def _read_mono_slice(path, start, duration):
    raw = subprocess.check_output(
        [
            "ffmpeg", "-nostdin", "-v", "error",
            *(["-ss", f"{start:.6f}"] if start > 0 else []),
            "-t", f"{max(0.01, duration):.6f}",
            "-i", str(path),
            "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-",
        ]
    )
    return np.frombuffer(raw, "<f4")


def detect_acoustic_onsets(source, lo, hi, *, min_sep=0.14):
    """Detect syllable P-centers (vowel-rise perceptual beats) on the vocal stem.

    Anchoring on the steep vowel rise (~55% of local peak) rather than the quiet
    consonant edge lets leading consonants ("sh-", "d-", "t-") naturally anticipate
    the beat by ~25-40 ms so the perceptual hit lands dead on the downbeat.
    """
    guide = source.get("_stems", {}).get("guide")
    if not guide or not Path(guide).is_file() or hi <= lo + 0.05:
        return []
    cut_start = float(source.get("cutStart", 0.0))
    # Read strictly from [lo, hi] so a loud preceding word outside the phrase
    # (e.g. selecting "shake dat ting" mid-phrase) never masks the first syllable.
    t0 = max(0.0, lo + cut_start)
    wav = _read_mono_slice(guide, t0, hi - lo)
    hop = RATE // 200  # 5 ms
    win = RATE // 50   # 20 ms
    n = (len(wav) - win) // hop + 1
    if n < 6:
        return []
    rms = np.array([
        float(np.sqrt(np.mean(wav[i * hop : i * hop + win].astype(np.float64) ** 2) + 1e-12))
        for i in range(n)
    ])
    peak = float(np.max(rms))
    if peak < 1e-4:
        return []
    sm = np.convolve(rms, np.array([0.25, 0.5, 0.25]), mode="same")
    # Pad frame 0 with silence floor so an opening attack right at `lo` has strong positive flux.
    log_e = np.log(sm + 0.02 * peak)
    log_pad = np.concatenate(([math.log(0.02 * peak)], log_e))
    flux = np.maximum(0.0, np.diff(log_pad))
    min_frames = max(1, int(round(min_sep / (hop / RATE))))
    cands = []
    for i in range(0, len(flux) - 2):
        t = lo + i * (hop / RATE)
        if t > hi - 0.05:
            continue
        left = flux[i - 1] if i > 0 else 0.0
        if flux[i] > 0.14 and flux[i] >= left and flux[i] >= flux[i + 1]:
            after_pk = float(np.max(sm[i : min(len(sm), i + 14)]))
            if after_pk >= 0.28 * peak:
                cands.append((flux[i], i))
    chosen = []
    for fl, idx in sorted(cands, key=lambda x: -x[0]):
        if all(abs(idx - ci) >= min_frames for _, ci, _ in chosen):
            # Locate the syllable's perceptual beat (P-center): first frame crossing
            # 55% of the local syllable peak (center of the consonant->vowel rise).
            seg = sm[idx : min(len(sm), idx + 14)]
            local_pk = float(np.max(seg))
            cross = np.flatnonzero(seg >= 0.55 * local_pk)
            p_idx = idx + (int(cross[0]) if len(cross) else 0)
            t_att = lo + p_idx * (hop / RATE)
            if lo <= t_att <= hi - 0.04:
                chosen.append((fl, idx, t_att))
    return sorted(t for _, _, t in chosen)


def refine_vocal_onsets(source, words, lo, hi):
    """Trim leading silence and trailing next-word bleed, and locate true syllable attacks.

    Falls back cleanly to raw lyric-sheet word starts if no audio stem exists on disk.
    """
    raw_starts = [w[1] for w in words]
    guide = source.get("_stems", {}).get("guide")
    if not guide or not Path(guide).is_file() or hi <= lo + 0.02:
        return lo, hi, list(raw_starts)
    cut_start = float(source.get("cutStart", 0.0))
    samples = _read_mono_slice(guide, lo + cut_start, hi - lo)
    if not words:
        return lo, hi, list(raw_starts)
    hop = RATE // 200  # 5 ms frames
    n = len(samples) // hop
    if n < 4:
        return lo, hi, list(raw_starts)
    frames = samples[: n * hop].reshape(n, hop)
    rms = np.sqrt(np.mean(frames.astype(np.float64) ** 2, axis=1))
    phrase_peak = float(np.max(rms))
    if phrase_peak <= 1e-5:
        return lo, hi, list(raw_starts)

    # Trim dead silence before the first audible consonant (keep 20 ms pre-roll).
    active = np.flatnonzero(rms >= 0.10 * phrase_peak)
    trim_start = lo
    if len(active):
        first_active = lo + max(0, int(active[0]) - 4) * (hop / RATE)
        if first_active > lo + 0.05 and first_active < words[0][2] + 0.02:
            trim_start = min(first_active, words[0][2] - 0.015)

    log_rms = np.log(rms + 0.01 * phrase_peak)
    flux = np.maximum(0.0, np.diff(log_rms, prepend=log_rms[0]))
    attacks = []
    for idx, (_, wa, wb) in enumerate(words):
        start = max(wa, trim_start) if idx == 0 else wa
        if wb - start < 0.04:
            attack = start
        else:
            f0 = max(0, min(n - 1, int(round((start - lo) * RATE / hop))))
            f1 = max(f0 + 1, min(n, int(round((wb - lo) * RATE / hop))))
            seg_rms = rms[f0:f1]
            seg_flux = flux[f0:f1]
            w_peak = float(np.max(seg_rms))
            if w_peak < 0.05 * phrase_peak:
                attack = start
            elif seg_rms[0] < 0.20 * w_peak:
                # Word starts in silence or a dip: jump to where energy rises.
                hits = np.flatnonzero(seg_rms >= 0.22 * w_peak)
                offset = max(0, int(hits[0]) - 3) if len(hits) else 0
                attack = start + offset * (hop / RATE)
            else:
                # Check if the word starts on the decaying tail of the previous syllable,
                # dipping into a trough before a crisp new attack inside the first 65%.
                search_end = max(2, int(len(seg_rms) * 0.65))
                sub_rms = seg_rms[:search_end]
                trough = int(np.argmin(sub_rms))
                if trough >= 2 and sub_rms[trough] < 0.35 * seg_rms[0]:
                    post_flux = seg_flux[trough:search_end]
                    if len(post_flux) and float(np.max(post_flux)) > 0.25:
                        rise = trough + int(np.argmax(post_flux))
                        attack = start + max(0, rise - 2) * (hop / RATE)
                    else:
                        attack = start
                else:
                    attack = start
        attack = min(attack, max(start, wb - 0.015))
        if attacks and attack <= attacks[-1] + 0.012:
            attack = max(start, attacks[-1] + 0.012)
        attacks.append(attack)

    # If the first word itself started on the decaying tail of an earlier word
    # (e.g. selecting "shake dat ting" mid-phrase), start the clip cleanly at its attack.
    if attacks[0] > trim_start + 0.03:
        trim_start = max(lo, attacks[0] - 0.020)

    # Trim trailing bleed from the following word (Whisper often includes the next word's
    # attack inside the final 100-150 ms of the last word box, causing a seam glitch).
    trim_end = hi
    last_att = attacks[-1]
    if hi - last_att >= 0.22:
        tail_lo = max(last_att + 0.14, hi - 0.26)
        f0 = max(0, min(n - 2, int(round((tail_lo - lo) * RATE / hop))))
        tail_rms = rms[f0:]
        if len(tail_rms) >= 8:
            # Smooth slightly (15 ms) so single-frame consonant dips don't false-trigger.
            smooth_tail = np.convolve(tail_rms, np.ones(3) / 3.0, mode="same")
            trough_rel = int(np.argmin(smooth_tail[:-4]))
            trough_val = float(smooth_tail[trough_rel])
            post_peak = float(np.max(smooth_tail[trough_rel + 2 :]))
            # Detect a strong new onset erupting in the final ~180 ms after a clear valley.
            if (hi - (lo + (f0 + trough_rel) * (hop / RATE))) <= 0.19:
                if post_peak >= max(1.85 * trough_val, 0.45 * phrase_peak) and trough_val < 0.45 * phrase_peak:
                    trim_end = lo + (f0 + trough_rel) * (hop / RATE)
    # Also trim trailing dead silence / room floor (keep 25 ms natural decay).
    f_end = max(1, min(n, int(round((trim_end - lo) * RATE / hop))))
    active_end = np.flatnonzero(rms[:f_end] >= 0.13 * phrase_peak)
    if len(active_end):
        last_sound = lo + min(f_end, int(active_end[-1]) + 5) * (hop / RATE)
        if last_sound < trim_end - 0.03 and last_sound > last_att + 0.08:
            trim_end = last_sound

    return trim_start, trim_end, attacks


def _attack_error(phases, unwrapped):
    if not phases or not unwrapped:
        return 0.0
    c_pos = np.array([c for c, _, _ in unwrapped], dtype=np.float64)
    errs = [float(np.min(np.abs(c_pos - p))) for p in phases]
    return float(np.mean(errs))


def fit_word_phases(
    profile: CarrierProfile,
    attacks_bar,
    starts_bar,
    ends_bar,
    *,
    fit: float = 0.6,
    articulation: float = 0.5,
    shift=0.0,
    max_stretch: float = 1.65,
    max_delta: float = 0.25,
):
    """Parameter-driven phase-shift + order-preserving DP alignment + convex fit blend.

    All positions are in target-song bars relative to the pass downbeat.
    """
    n = len(attacks_bar)
    if n == 0:
        return FitResult([], [], [], 0.0, {})
    art = float(np.clip(articulation, 0.0, 1.0))
    fit = float(np.clip(fit, 0.0, 1.0))
    max_stretch = max(1.05, float(max_stretch))
    p_raw = [float(x) for x in attacks_bar]
    s_raw = [float(x) for x in starts_bar]
    e_raw = [float(x) for x in ends_bar]

    lo_bound = min(s_raw) - 1.0
    hi_bound = max(e_raw) + 1.0
    unwrapped = profile.unwrapped_attacks(lo_bound, hi_bound)

    downbeat_anchored = (
        abs(p_raw[0]) <= 0.04
        and any(abs(c_phi) <= 0.03 and c_str >= 0.50 for c_phi, c_str, _ in unwrapped)
    )

    # 1. Choose whole-phrase shift (explicit or automatic).
    if shift == "auto":
        # When the phrase starts on the downbeat and the carrier has a strong downbeat
        # attack, keep auto-shift within micro-groove (+/- 0.025 bars) so dense strums
        # never yank beat 1 onto the 2nd sixteenth. Otherwise allow +/- 1/8 bar.
        max_auto = 0.025 if downbeat_anchored else min(0.125, profile.period * 0.25)
        steps = max(1, int(round(max_auto * 32)))
        candidates = {round(k / 32.0, 6) for k in range(-steps, steps + 1)}
        for c_phi, _, _ in unwrapped:
            d = c_phi - p_raw[0]
            if -max_auto <= d <= max_auto:
                candidates.add(round(d, 6))
        c_pos = np.array([c for c, _, _ in unwrapped], dtype=np.float64)
        c_str = np.array([s for _, s, _ in unwrapped], dtype=np.float64)
        sigma = 0.045
        best_shift, best_val = 0.0, -math.inf
        for delta in sorted(candidates):
            if len(c_pos):
                att_sum = 0.0
                for p in p_raw:
                    dists = (c_pos - (p + delta)) / sigma
                    att_sum += float(np.max(c_str * np.exp(-0.5 * dists * dists)))
                att_score = att_sum / n
            else:
                att_score = 0.0
            cov_score = sum(
                profile.mean_coverage(sa + delta, sb + delta) for sa, sb in zip(s_raw, e_raw)
            ) / n
            val = art * att_score + (1.0 - art) * cov_score - 0.18 * abs(delta)
            if val > best_val + 1e-9 or (abs(val - best_val) <= 1e-9 and abs(delta) < abs(best_shift)):
                best_val = val
                best_shift = delta
        chosen_shift = float(best_shift)
    else:
        chosen_shift = float(shift or 0.0)

    placed = [x + chosen_shift for x in p_raw]
    starts = [x + chosen_shift for x in s_raw]
    ends = [x + chosen_shift for x in e_raw]
    durs = [max(0.03, b - a) for a, b in zip(starts, ends)]

    # Re-fetch unwrapped attacks around shifted range.
    unwrapped = profile.unwrapped_attacks(min(starts) - 0.6, max(ends) + 0.6)
    cov_edges = profile.coverage_edges(min(starts) - 0.6, max(ends) + 0.6) if art < 0.7 else []

    if fit <= 0.0 or (not unwrapped and not cov_edges):
        cov_val = sum(profile.mean_coverage(a, b) for a, b in zip(starts, ends)) / n
        err_val = _attack_error(placed, unwrapped)
        return FitResult(
            placed=placed,
            target=list(placed),
            fitted=list(placed),
            shift=chosen_shift,
            metrics=dict(
                shiftBars=chosen_shift,
                meanErrorBeforeBars=err_val,
                meanErrorAfterBars=err_val,
                coverageBefore=cov_val,
                coverageAfter=cov_val,
                maxStretch=1.0,
                snappedWords=0,
                totalWords=n,
            ),
        )

    # 2. Order-preserving DP alignment with elastic rhythm preservation.
    cand_lists = []
    anchor_first = (
        abs(p_raw[0]) <= 0.04
        and abs(placed[0]) <= 0.04
        and any(abs(c_phi) <= 0.03 and c_str >= 0.50 for c_phi, c_str, _ in unwrapped)
    )
    for i, p in enumerate(placed):
        # State tuple: (phase, strength, attack_id)
        cands = [(p, 0.0, None)]
        for c_phi, c_str, c_id in unwrapped:
            if i == 0 and anchor_first:
                if abs(c_phi) <= 0.03:
                    cands.append((c_phi, c_str, c_id))
            elif abs(c_phi - p) <= max_delta:
                cands.append((c_phi, c_str, c_id))
        for edge_phi in cov_edges:
            if i == 0 and anchor_first and abs(edge_phi) > 0.03:
                continue
            if abs(edge_phi - p) <= max_delta and all(abs(edge_phi - x[0]) > 0.015 for x in cands):
                cands.append((edge_phi, 0.35, ("edge", round(edge_phi, 4))))
        cand_lists.append(cands)

    def node_score(i, cand):
        t, strength, _ = cand
        att_bonus = art * 1.25 * strength
        cov_bonus = (1.0 - art) * 0.90 * profile.mean_coverage(t, t + durs[i])
        disp_pen = 0.50 * ((t - placed[i]) / 0.125) ** 2
        return att_bonus + cov_bonus - disp_pen

    dp = [[node_score(0, c) for c in cand_lists[0]]]
    back = [[-1] * len(cand_lists[0])]

    for i in range(1, n):
        orig_dt = placed[i] - placed[i - 1]
        prev_cands = cand_lists[i - 1]
        curr_cands = cand_lists[i]
        prev_dp = dp[i - 1]
        row_dp = [-math.inf] * len(curr_cands)
        row_back = [-1] * len(curr_cands)
        for j, cand in enumerate(curr_cands):
            t_curr, _, id_curr = cand
            n_sc = node_score(i, cand)
            best_sc = -math.inf
            best_k = -1
            for k, p_cand in enumerate(prev_cands):
                if prev_dp[k] == -math.inf:
                    continue
                t_prev, _, id_prev = p_cand
                new_dt = t_curr - t_prev
                if orig_dt < 1e-3:
                    if new_dt < -1e-4 or new_dt > 0.03:
                        continue
                    rhythm_pen = 0.0
                else:
                    min_dt = min(orig_dt, max(0.004, orig_dt / max_stretch))
                    max_dt = max(orig_dt, orig_dt * max_stretch)
                    if new_dt < min_dt - 1e-9 or new_dt > max_dt + 1e-9:
                        continue
                    if id_curr is not None and id_curr == id_prev and orig_dt >= 0.06:
                        continue
                    ratio = new_dt / orig_dt
                    rhythm_pen = 0.75 * (math.log(ratio) ** 2)
                sc = prev_dp[k] + n_sc - rhythm_pen
                if sc > best_sc:
                    best_sc = sc
                    best_k = k
            row_dp[j] = best_sc
            row_back[j] = best_k
        dp.append(row_dp)
        back.append(row_back)

    best_last = int(np.argmax(dp[-1]))
    baseline_score = sum(node_score(i, cand_lists[i][0]) for i in range(n))
    if dp[-1][best_last] <= baseline_score + 1e-6:
        target = list(placed)
        snapped = 0
    else:
        chosen_idx = [0] * n
        cur = best_last
        for i in range(n - 1, -1, -1):
            chosen_idx[i] = cur
            cur = back[i][cur]
            if cur < 0 and i > 0:
                chosen_idx = [0] * n
                break
        target = [cand_lists[i][chosen_idx[i]][0] for i in range(n)]
        snapped = sum(1 for i in range(n) if cand_lists[i][chosen_idx[i]][2] is not None)

    # 3. Convex blend toward target controlled by fit (0..1).
    fitted = [(1.0 - fit) * p + fit * t for p, t in zip(placed, target)]

    # Metrics for diagnostics & tests.
    ratios = [
        (fitted[i] - fitted[i - 1]) / (placed[i] - placed[i - 1])
        for i in range(1, n)
        if placed[i] - placed[i - 1] >= 1e-3
    ]
    max_used = max((max(r, 1.0 / r) for r in ratios if r > 0), default=1.0)
    cov_before = sum(profile.mean_coverage(a, b) for a, b in zip(starts, ends)) / n
    cov_after = sum(
        profile.mean_coverage(f, f + d) for f, d in zip(fitted, durs)
    ) / n
    return FitResult(
        placed=placed,
        target=target,
        fitted=fitted,
        shift=chosen_shift,
        metrics=dict(
            shiftBars=round(chosen_shift, 4),
            meanErrorBeforeBars=round(_attack_error(placed, unwrapped), 4),
            meanErrorAfterBars=round(_attack_error(fitted, unwrapped), 4),
            coverageBefore=round(cov_before, 4),
            coverageAfter=round(cov_after, 4),
            maxStretch=round(max_used, 3),
            snappedWords=snapped,
            totalWords=n,
        ),
    )


def build_warpmap(src_anchors, dst_anchors, src_dur, dst_dur):
    """Build strictly increasing piecewise-linear keyframe pairs in seconds."""
    pairs = [(0.0, 0.0)]
    for s, d in zip(src_anchors, dst_anchors):
        if 0.005 < s < src_dur - 0.005 and 0.005 < d < dst_dur - 0.005:
            if s > pairs[-1][0] + 0.005 and d > pairs[-1][1] + 0.005:
                pairs.append((float(s), float(d)))
    pairs.append((float(src_dur), float(dst_dur)))
    return [p[0] for p in pairs], [p[1] for p in pairs]


def eval_warpmap(t, src_kf, dst_kf):
    return float(np.interp(float(t), src_kf, dst_kf))


@lru_cache(maxsize=1)
def _librubberband():
    for candidate in ("/usr/lib/x86_64-linux-gnu/librubberband.so.3", "librubberband.so.3", "librubberband.so.2"):
        try:
            lib = ctypes.CDLL(candidate)
        except OSError:
            continue
        if not hasattr(lib, "rubberband_set_key_frame_map"):
            continue
        c_vp = ctypes.c_void_p
        c_u = ctypes.c_uint
        c_up = ctypes.POINTER(c_u)
        c_fpp = ctypes.POINTER(ctypes.POINTER(ctypes.c_float))
        lib.rubberband_new.restype = c_vp
        lib.rubberband_new.argtypes = [c_u, c_u, ctypes.c_int, ctypes.c_double, ctypes.c_double]
        lib.rubberband_delete.argtypes = [c_vp]
        lib.rubberband_set_max_process_size.argtypes = [c_vp, c_u]
        lib.rubberband_set_expected_input_duration.argtypes = [c_vp, c_u]
        lib.rubberband_set_key_frame_map.argtypes = [c_vp, c_u, c_up, c_up]
        lib.rubberband_study.argtypes = [c_vp, c_fpp, c_u, ctypes.c_int]
        lib.rubberband_process.argtypes = [c_vp, c_fpp, c_u, ctypes.c_int]
        lib.rubberband_available.restype = ctypes.c_int
        lib.rubberband_available.argtypes = [c_vp]
        lib.rubberband_retrieve.restype = c_u
        lib.rubberband_retrieve.argtypes = [c_vp, c_fpp, c_u]
        return lib
    return None


def warp_audio_keyframes(samples, src_kf_sec, dst_kf_sec, sample_rate=RATE):
    """Warp mono float32 audio through exact key-frame timestamps using librubberband R2 offline."""
    x = np.ascontiguousarray(samples, dtype=np.float32).reshape(-1)
    if len(x) < 16:
        return x
    src_len = len(x)
    dst_len = max(16, int(round(dst_kf_sec[-1] * sample_rate)))
    lib = _librubberband()
    if lib is None:
        # Uniform linear fallback if librubberband is unavailable on a host.
        idx = np.linspace(0, src_len - 1, dst_len)
        return np.interp(idx, np.arange(src_len), x).astype(np.float32)

    # Convert key-frames to strictly increasing uint32 frame indices.
    s_frames = [0]
    d_frames = [0]
    for s_sec, d_sec in zip(src_kf_sec[1:-1], dst_kf_sec[1:-1]):
        sf = int(round(s_sec * sample_rate))
        df = int(round(d_sec * sample_rate))
        if s_frames[-1] < sf < src_len and d_frames[-1] < df < dst_len:
            s_frames.append(sf)
            d_frames.append(df)
    s_frames.append(src_len)
    d_frames.append(dst_len)

    src_arr = np.asarray(s_frames, dtype=np.uint32)
    dst_arr = np.asarray(d_frames, dtype=np.uint32)
    # R2 Faster offline engine fully supports setKeyFrameMap with FormantPreserved + PitchHighQuality.
    opts = 0x00000000 | 0x01000000 | 0x02000000
    block = 4096
    state = lib.rubberband_new(sample_rate, 1, opts, dst_len / src_len, 1.0)
    if not state:
        raise RuntimeError("Failed to initialize librubberband")
    try:
        lib.rubberband_set_max_process_size(state, block)
        lib.rubberband_set_expected_input_duration(state, src_len)
        lib.rubberband_set_key_frame_map(
            state,
            len(src_arr),
            src_arr.ctypes.data_as(ctypes.POINTER(ctypes.c_uint)),
            dst_arr.ctypes.data_as(ctypes.POINTER(ctypes.c_uint)),
        )
        for pos in range(0, src_len, block):
            chunk = np.ascontiguousarray(x[pos : pos + block])
            in_ptr = (ctypes.POINTER(ctypes.c_float) * 1)(chunk.ctypes.data_as(ctypes.POINTER(ctypes.c_float)))
            lib.rubberband_study(state, in_ptr, len(chunk), int(pos + block >= src_len))
        chunks = []
        for pos in range(0, src_len, block):
            chunk = np.ascontiguousarray(x[pos : pos + block])
            in_ptr = (ctypes.POINTER(ctypes.c_float) * 1)(chunk.ctypes.data_as(ctypes.POINTER(ctypes.c_float)))
            lib.rubberband_process(state, in_ptr, len(chunk), int(pos + block >= src_len))
            while True:
                avail = lib.rubberband_available(state)
                if avail <= 0:
                    break
                buf = np.empty(avail, dtype=np.float32)
                out_ptr = (ctypes.POINTER(ctypes.c_float) * 1)(buf.ctypes.data_as(ctypes.POINTER(ctypes.c_float)))
                got = lib.rubberband_retrieve(state, out_ptr, avail)
                if got == 0:
                    break
                chunks.append(buf[:got])
    finally:
        lib.rubberband_delete(state)

    out = np.concatenate(chunks) if chunks else np.zeros(dst_len, dtype=np.float32)
    if len(out) < dst_len:
        out = np.pad(out, (0, dst_len - len(out)))
    else:
        out = out[:dst_len].copy()
    # Gentle 4 ms edge taper to prevent clicks at clip boundaries.
    fade = min(len(out) // 4, int(round(0.004 * sample_rate)))
    if fade > 0:
        ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
        out[:fade] *= ramp
        out[-fade:] *= ramp[::-1]
    return out


def parse_shift(text):
    """Parse shift setting: 'auto', '0', '+1/16', '-1/8', '+1 beat', '-0.5 beats'."""
    text = text.strip()
    if text == "auto":
        return "auto"
    if text in ("0", "+0", "-0"):
        return 0.0
    import re
    if m := re.fullmatch(r'([+-]?\d+)\s*/\s*([1-9]\d*)', text):
        return int(m[1]) / int(m[2])
    if m := re.fullmatch(r'([+-]?\d+(?:\.\d+)?)\s*beats?', text):
        return float(m[1]) / 4.0
    if m := re.fullmatch(r'([+-]?\d+(?:\.\d+)?)\s*bars?', text):
        return float(m[1])
    raise ValueError(f"Unsupported shift value {text!r}")


def fit_loop_section(source, section, loop, lead, tracks, spans):
    """Fit a single-mic repeating loop (bar or beat period) onto its target carrier rhythm."""
    words = section["words"]
    starts = section["lineStarts"]
    lo = words[0][1]
    hi = max(w[2] for w in words)
    trim_start, trim_end, raw_attacks = refine_vocal_onsets(source, words, lo, hi)
    clip_src_start = trim_start
    clip_src_end = trim_end
    if clip_src_end <= clip_src_start + 0.05:
        clip_src_start, clip_src_end = lo, hi

    def src_phase(t):
        return audio.song_phase(source, t)

    # Prefer true acoustic syllable P-centers from the vocal stem when available so
    # shifted or collided Whisper word boxes (e.g. a silent leading word box)
    # never corrupt the audio warp map. Guard against missing the opening syllable.
    acoustic = detect_acoustic_onsets(source, clip_src_start, clip_src_end)
    if len(acoustic) >= 2 and acoustic[0] <= raw_attacks[0] + 0.14:
        fit_attacks = acoustic
        # Keep up to 55 ms consonant pre-roll before the first vowel P-center.
        if fit_attacks[0] > clip_src_start + 0.065:
            clip_src_start = max(lo, fit_attacks[0] - 0.055)
        fit_ends = [
            fit_attacks[i + 1] if i + 1 < len(fit_attacks) else clip_src_end
            for i in range(len(fit_attacks))
        ]
    else:
        fit_attacks = raw_attacks
        fit_ends = [min(clip_src_end, w[2]) for w in words]

    origin = round(src_phase(fit_attacks[0]))
    src_bar_attacks = [src_phase(t) - origin for t in fit_attacks]
    src_bar_starts = list(src_bar_attacks)
    src_bar_ends = [src_phase(t) - origin for t in fit_ends]

    # Target bar duration across active spans.
    bar_durs = [
        lead["bars"][b + 1] - lead["bars"][b]
        for a, b_hi in spans
        for b in range(a, b_hi)
        if b + 1 < len(lead["bars"])
    ]
    bar_sec = float(median(bar_durs)) if bar_durs else 2.0
    if not math.isfinite(bar_sec) or bar_sec <= 0:
        raise ValueError("Target bars must have positive duration")
    period_beats = loop.period_beats or (loop.period * 4)
    sub_period_bars = period_beats / 4.0
    cycle_bars = loop.period
    n_subs = max(1, round((cycle_bars * 4) / period_beats))

    if loop.warp == "natural":
        src_diffs = np.diff(source["bars"]) if len(source.get("bars", ())) >= 2 else np.array([])
        src_bar_sec = float(median(src_diffs)) if len(src_diffs) else bar_sec
        if not math.isfinite(src_bar_sec) or src_bar_sec <= 0:
            raise ValueError("Source bars must have positive duration")
        scale = src_bar_sec / bar_sec
        base_attacks = [x * scale for x in src_bar_attacks]
        base_starts = [x * scale for x in src_bar_starts]
        base_ends = [x * scale for x in src_bar_ends]
    else:
        # Tempo-locked bar-phase placement; gently scale only if phrase exceeds period.
        span_bars = max(src_bar_ends) - min(0.0, min(src_bar_starts))
        scale = min(1.0, (sub_period_bars - 0.02) / span_bars) if span_bars > sub_period_bars - 0.02 else 1.0
        base_attacks = [x * scale for x in src_bar_attacks]
        base_starts = [x * scale for x in src_bar_starts]
        base_ends = [x * scale for x in src_bar_ends]

    profile = carrier_profile(lead["bars"], tracks, spans, period=sub_period_bars)
    fit_val = 0.0 if loop.fit is None else loop.fit
    art_val = 0.5 if loop.articulation is None else loop.articulation
    shift_val = 0.0 if loop.shift is None else loop.shift
    max_stretch = loop.max_stretch or 1.65

    res = fit_word_phases(
        profile,
        base_attacks,
        base_starts,
        base_ends,
        fit=fit_val,
        articulation=art_val,
        shift=shift_val,
        max_stretch=max_stretch,
    )

    # Convert fitted bar phases into target seconds relative to pass downbeat.
    dst_attack_sec = [ph * bar_sec for ph in res.fitted]
    # Clip pickup: preserve natural lead-in before first syllable attack.
    lead_in_src = max(0.0, fit_attacks[0] - clip_src_start)
    base_speed = (
        (clip_src_end - clip_src_start)
        / max(0.05, (max(base_ends) - min(base_starts)) * bar_sec)
    )
    lead_in_dst = lead_in_src / max(0.5, min(2.0, base_speed))
    pickup_sec = dst_attack_sec[0] - lead_in_dst

    # Compute tail duration after last syllable attack, clamped so consecutive passes never collide.
    tail_src = max(0.04, clip_src_end - fit_attacks[-1])
    if len(dst_attack_sec) >= 2 and fit_attacks[-1] > fit_attacks[-2] + 0.02:
        local_rate = (dst_attack_sec[-1] - dst_attack_sec[-2]) / (fit_attacks[-1] - fit_attacks[-2])
        local_rate = float(np.clip(local_rate, 1.0 / max_stretch, max_stretch))
    else:
        local_rate = 1.0 / max(0.5, min(2.0, base_speed))
    tail_dst = tail_src * local_rate

    # Bound clip duration by the median target pass duration (not min(), which lets
    # one short outlier bar squash the final word across the entire song).
    max_clip_dur = sub_period_bars * bar_sec - 0.02
    dst_dur = min(max_clip_dur, (dst_attack_sec[-1] - pickup_sec) + tail_dst)
    dst_dur = max(dst_dur, (dst_attack_sec[-1] - pickup_sec) + 0.03)
    if dst_dur > max_clip_dur and max_clip_dur > 0.1:
        squeeze = max_clip_dur / dst_dur
        dst_attack_sec = [pickup_sec + (t - pickup_sec) * squeeze for t in dst_attack_sec]
        dst_dur = max_clip_dur

    src_dur = clip_src_end - clip_src_start
    if src_dur <= 0:
        raise ValueError("Fitted loop clip has zero duration")
    src_anchors = [t - clip_src_start for t in fit_attacks]
    dst_anchors = [t - pickup_sec for t in dst_attack_sec]
    src_kf, dst_kf = build_warpmap(src_anchors, dst_anchors, src_dur, dst_dur)

    word_offsets = []
    single_sheet = []
    for idx, ((text, wa, wb), attack_t) in enumerate(zip(words, raw_attacks)):
        sa = max(0.0, attack_t - clip_src_start)
        next_attack = raw_attacks[idx + 1] if idx + 1 < len(raw_attacks) else min(wb, clip_src_end)
        sb_raw = min(wb, clip_src_end, max(attack_t + 0.015, next_attack))
        sb = min(src_dur, max(sa + 0.01, sb_raw - clip_src_start))
        da = eval_warpmap(sa, src_kf, dst_kf)
        db = max(da + 0.015, min(dst_dur, eval_warpmap(sb, src_kf, dst_kf)))
        word_offsets.append([da, db])
        single_sheet.append([text, max(clip_src_start, attack_t), min(clip_src_end, max(attack_t + 0.015, sb_raw))])

    clips = []
    sheet = []
    lines = []
    for sub in range(n_subs):
        accent_beats = sub * period_beats
        clips.append(
            dict(
                start=0.0,
                end=dst_dur,
                offset=pickup_sec + (accent_beats / 4.0) * bar_sec,
                accentBeats=accent_beats,
                pickup=pickup_sec,
                sourceStart=clip_src_start,
                sourceEnd=clip_src_end,
                warpMap=[src_kf, dst_kf],
                fitMetrics=res.metrics,
                wordOffsets=[list(pair) for pair in word_offsets],
            )
        )
        base_idx = len(sheet)
        for st in starts:
            lines.append(base_idx + st)
        sheet.extend(list(w) for w in single_sheet)

    return dict(
        section,
        id=f"{section['id']}-fit-{loop.mic}",
        originPhase=origin,
        start=clip_src_start,
        end=clip_src_end,
        cycleBars=cycle_bars,
        fitRate=1.0,
        words=sheet,
        lineStarts=lines,
        clips=clips,
        text=" ".join(w[0] for w in single_sheet),
    )


def syllables(source, word, count):
    """Where a recorded word's syllables begin. Listen for each one near its even share of the word."""
    _, a, b = word
    heard = detect_acoustic_onsets(source, a, b, min_sep=.06) if count > 1 else []
    share = (b - a) / count
    found = [a]
    for even in (a + share * i for i in range(1, count)):
        near = [t for t in heard if abs(t - even) < .4 * share and t > found[-1] + .05]
        found.append(min(near, key=lambda t: abs(t - even)) if near else even)
    return found


def each_attack(section, lead, tracks, first, end):
    """Repeat a single word on the actual score clock, including changes within a bar."""
    if len(section["words"]) != 1:
        raise ValueError("place = each attack needs one recorded word")
    _, start, stop = section["words"][0]
    origin = lead["bars"][first]
    lo, hi = max(0., origin), min(lead["seconds"], lead["bars"][end])
    # Merge slightly staggered chord notes into one singable entrance.
    notes = [(max(lo, a), b) for track in tracks for a, b, _, v in track["notes"]
             if v > 0 and a < hi and b > max(a, lo)]
    attacks = audio.chord_onsets(notes, cluster_s=.085)
    clips, lines = [], []
    last = -math.inf
    for at, following in pairwise([*attacks, hi]):
        # A small bank of reusable lengths keeps rehearsal decoding cheap. Only
        # shorten the sample, never move an attack to accommodate the word.
        room = following - at
        if room < .03:
            continue
        length = min(stop - start, math.floor((room - .012) * 50) / 50)
        if length < .015:
            continue
        if not lines or at - last > .6 or len(clips) - lines[-1] >= 4:
            lines.append(len(clips))
        last = at
        clips.append(dict(start=0., end=length, offset=at-origin, sourceStart=start, sourceEnd=stop,
                          warpMap=[[0., stop-start], [0., length]], wordOffsets=[[0., length]]))
    if not clips:
        raise ValueError("No singable carrier attacks in this passage")
    return dict(section, id=f"{section['id']}-attacks-{first}", cycleBars=end-first, fitRate=1.,
                words=section["words"] * len(clips), lineStarts=lines, clips=clips)


def place_on_attacks(source, quoted, loop, lead, tracks, spans):
    """Sing each written word or syllable on the carrier's next attack. Every quote is a clip of its own."""
    period = loop.period_beats / 4
    attacks = [phase for phase, _ in carrier_profile(lead["bars"], tracks, spans, period=period).attacks]
    written = [item.split("-") for item in loop.place.split()]
    needed = sum(map(len, written))
    if needed != len(attacks):
        at = " ".join(f"{round(phase * 16, 1):g}" for phase in attacks)
        raise ValueError(f"The carrier has {len(attacks)} attacks every {loop.period_beats} beats, on sixteenths {at}. "
                         f"place has {needed}. Split a word with - or skip an attack with .")
    bar = float(median(lead["bars"][i+1] - lead["bars"][i] for a, b in spans for i in range(a, b)))
    entries = iter(attacks)
    wanted = [(item, [next(entries) for _ in item]) for item in written]
    wanted = [(item, phases) for item, phases in wanted if item != ["."]]

    # Match the written words in order. A word that isn't written falls between its neighbours.
    takes = []
    for section in quoted:
        rows, marks, heads = [], [], []
        for word in section["words"]:
            phases = [None]
            if wanted and "".join(map(match_token, wanted[0][0])) == match_token(word[0]):
                phases = wanted.pop(0)[1]
            heads.append(len(rows))
            rows += [[word[0], a, b] for a, b in pairwise([*syllables(source, word, len(phases)), word[2]])]
            marks += phases
        lo, hi, heard = refine_vocal_onsets(source, rows, section["start"], section["end"])
        anchors = [(t, phase) for t, phase in zip(heard, marks) if phase is not None]
        if not anchors:
            raise ValueError(f"place has no word of {section['label']!r}, or has it out of order")
        takes.append((section, lo, hi, [heard[i] for i in heads], anchors))
    if wanted:
        raise ValueError(f"{'-'.join(wanted[0][0])!r} in place isn't the next word of the loop")

    # Open each quote at its recorded speed, but only halfway back to the attack before it.
    openings = []
    for i, (_, lo, _, _, anchors) in enumerate(takes):
        before = takes[i-1][4][-1][1] - (0 if i else period)
        openings.append(min(anchors[0][0] - lo, .5 * (anchors[0][1] - before) * bar))
    clips, sheet, lines = [], [], []
    repeats = round(loop.period / period)
    for repeat in range(repeats):
        for i, (section, _, hi, starts, anchors) in enumerate(takes):
            (first, attack), (last, final) = anchors[0], anchors[-1]
            following = (i + 1) % len(takes)
            until = takes[following][4][0][1] + (0 if following else period)
            # The last syllable may hurry a little. A longer one is cut where the next quote opens.
            tail = min(hi - last, (until - final) * bar - openings[following] - .01)
            begin, end = first - openings[i], min(hi, last + 1.3 * tail)
            length = openings[i] + (final - attack) * bar + tail
            times = build_warpmap([t - begin for t, _ in anchors],
                                  [openings[i] + (phase - attack) * bar for _, phase in anchors], end - begin, length)
            offsets = []
            lines += [len(sheet) + first_word for first_word in section["lineStarts"] if first_word or not i]
            for (text, _, stop), start in zip(section["words"], starts):
                if start >= end - .015:
                    raise ValueError(f"There is no room for {text!r} after the last attack in place")
                a, b = max(begin, start), min(end, max(stop, start + .015))
                offsets.append([eval_warpmap(a - begin, *times), eval_warpmap(b - begin, *times)])
                sheet.append([text, a, b])
            beats = (repeat * period + attack) * 4
            whole = math.floor(beats + 1e-6)
            pickup = (beats - whole) / 4 * bar - openings[i]
            clips.append(dict(start=0., end=length, accentBeats=whole, pickup=pickup, offset=whole / 4 * bar + pickup,
                              sourceStart=begin, sourceEnd=end, warpMap=list(times), wordOffsets=offsets))
    return dict(quoted[0], id=f"{quoted[0]['id']}-placed-{loop.mic}", cycleBars=loop.period, fitRate=1.,
                start=min(c["sourceStart"] for c in clips), end=max(c["sourceEnd"] for c in clips),
                words=sheet, lineStarts=lines, clips=clips,
                text=" ".join(text for text, _, _ in sheet[:len(sheet) // repeats]))


def place_on_beats(source, quoted, loop, lead, spans):
    """Place each joined quote at its listed beat with zero internal rhythm warping.

    Each quote plays at pure uniform speed (`warp = natural` keeps 1.0x source speed;
    `warp = tempo` or default scales uniformly by source_bpm / target_bpm). Each quote's
    strong beat (nearest half-bar in the source) lands on the specified beat, preserving
    its natural pickup and internal swing untouched.
    """
    period_bars = loop.period_beats / 4.0
    bar = float(median(lead["bars"][i + 1] - lead["bars"][i] for a, b in spans for i in range(a, b)))
    src_diffs = np.diff(source["bars"]) if len(source.get("bars", ())) >= 2 else np.array([])
    src_bar = float(median(src_diffs)) if len(src_diffs) else bar
    scale = 1.0 if loop.warp == "natural" else (bar / src_bar)
    shift_beats = (loop.shift * 4.0) if isinstance(loop.shift, (int, float)) else 0.0

    prepared = []
    for section, beat in zip(quoted, loop.place_beats):
        words = section["words"]
        src_lo = words[0][1]
        src_hi = max(w[2] for w in words)
        anchor_phase = round(audio.song_phase(source, src_lo + 0.20) * 2.0) / 2.0
        anchor_t = audio.song_time(source, anchor_phase)
        # Keep the natural pickup if the quote opens just before a strong beat; otherwise anchor at src_lo.
        pickup_src = max(0.0, anchor_t - src_lo)
        if pickup_src > 0.65 * (src_bar / 2.0):
            pickup_src = 0.0
        target_beat = beat + shift_beats
        prepared.append((section, src_lo, src_hi, pickup_src, target_beat))

    clips, sheet, lines = [], [], []
    repeats = max(1, round(loop.period / period_bars))
    period_sec = period_bars * bar
    for repeat in range(repeats):
        for i, (section, src_lo, src_hi, pickup_src, target_beat) in enumerate(prepared):
            start_sec = (repeat * period_bars + target_beat / 4.0) * bar - pickup_src * scale
            nxt = (i + 1) % len(prepared)
            nxt_repeat = repeat + (1 if nxt == 0 else 0)
            _, _, _, nxt_pickup, nxt_beat = prepared[nxt]
            nxt_start_sec = (nxt_repeat * period_bars + nxt_beat / 4.0) * bar - nxt_pickup * scale
            raw_src_dur = max(0.05, src_hi - src_lo)
            max_dur = max(0.05, (nxt_start_sec - start_sec) - 0.015)
            dur = min(raw_src_dur * scale, max_dur)
            used_src_dur = dur / scale
            src_end = src_lo + used_src_dur
            offsets = []
            lines += [len(sheet) + first_word for first_word in section["lineStarts"] if first_word or not i]
            for text, a, b in section["words"]:
                wa = max(0.0, min(dur - 0.01, (a - src_lo) * scale))
                wb = max(wa + 0.01, min(dur, (b - src_lo) * scale))
                offsets.append([wa, wb])
                sheet.append([text, a, min(b, src_end)])
            abs_beat = repeat * loop.period_beats + target_beat
            whole = math.floor(abs_beat + 1e-6)
            pickup = (abs_beat - whole) / 4.0 * bar - pickup_src * scale
            clips.append(dict(
                start=0.0,
                end=dur,
                accentBeats=whole,
                pickup=pickup,
                offset=whole / 4.0 * bar + pickup,
                sourceStart=src_lo,
                sourceEnd=src_end,
                warpMap=[[0.0, used_src_dur], [0.0, dur]],
                wordOffsets=offsets,
            ))
    return dict(
        quoted[0],
        id=f"{quoted[0]['id']}-beats-{loop.mic}",
        cycleBars=loop.period,
        fitRate=1.0,
        start=min(c["sourceStart"] for c in clips),
        end=max(c["sourceEnd"] for c in clips),
        words=sheet,
        lineStarts=lines,
        clips=clips,
        text=" ".join(text for text, _, _ in sheet[: len(sheet) // repeats]),
    )


def fit_duet_warpmap(source, turns, lo, hi, downbeat, stop, lead, tracks, first, end, loop):
    """Compute a piecewise-linear warpmap bending continuous-duet entrances to the song's chords."""
    count = end - first
    target_dur = lead["bars"][end] - lead["bars"][first]
    if target_dur <= 0 or stop <= downbeat:
        raise ValueError("The duet bars have zero duration")
    speed = (stop - downbeat) / target_dur
    base_dur = (hi - lo) / speed
    pickup = (lo - downbeat) / speed

    # Use one anchor per duet turn (first word of each call/reply line) so
    # internal call-and-response overlaps remain coherent while entrances bend to chords.
    anchor_times = []
    anchor_ends = []
    for line in turns:
        t0 = line[0]["start"]
        t1 = max(w["end"] for w in line)
        if anchor_times and t0 <= anchor_times[-1] + 0.05:
            continue
        anchor_times.append(t0)
        anchor_ends.append(t1)

    if not anchor_times:
        return [0.0, hi - lo], [0.0, base_dur], pickup, base_dur, {}

    def base_bar(t):
        return (t - downbeat) / (stop - downbeat) * count

    base_attacks = [base_bar(t) for t in anchor_times]
    base_ends = [base_bar(t) for t in anchor_ends]
    profile = carrier_profile(lead["bars"], tracks, [(first, end)], period=None)
    fit_val = 0.0 if loop.fit is None else loop.fit
    art_val = 0.35 if loop.articulation is None else loop.articulation
    shift_val = 0.0 if loop.shift is None else loop.shift
    max_stretch = loop.max_stretch or 1.45

    res = fit_word_phases(
        profile,
        base_attacks,
        base_attacks,
        base_ends,
        fit=fit_val,
        articulation=art_val,
        shift=shift_val,
        max_stretch=max_stretch,
    )

    bar_sec = target_dur / count
    dst_attack_sec = [ph * bar_sec for ph in res.fitted]
    new_pickup = pickup + res.shift * bar_sec
    src_dur = hi - lo
    # Keep total duration close to target span; adjust end by last anchor shift.
    last_shift = dst_attack_sec[-1] - (base_attacks[-1] * bar_sec)
    dst_dur = max(0.1, min(target_dur - new_pickup + 0.25, base_dur + last_shift - res.shift * bar_sec))
    src_anchors = [t - lo for t in anchor_times]
    dst_anchors = [t - new_pickup for t in dst_attack_sec]
    src_kf, dst_kf = build_warpmap(src_anchors, dst_anchors, src_dur, dst_dur)
    return src_kf, dst_kf, new_pickup, dst_dur, res.metrics
