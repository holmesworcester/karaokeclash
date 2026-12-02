"""Fit the attacks of a written vocal passage to the singer on one recording."""

from bisect import bisect_left, bisect_right

import numpy as np


def sung_reference(notes, times, frequencies, *, tolerance=0.78, search_ms=90):
    """Return supported written attacks in milliseconds, and the fraction of each pitch heard.

    The pitch tracker can help place a changed pitch. A continuous fundamental cannot locate
    a new consonant on the same pitch, so retain the independent score's attack there.
    """
    times = np.asarray(times) * 1000
    hz = np.asarray(frequencies)
    if times.shape != hz.shape or times.ndim != 1 or np.any(np.diff(times) <= 0):
        raise ValueError("Pitch estimates must share an increasing frame clock")
    midi = 69 + 12 * np.log2(np.maximum(hz, 1) / 440)
    matches = []
    previous = None
    for start, end, key, *dynamics in sorted(notes):
        if end <= start:
            raise ValueError("Written notes must have positive duration")
        match = (hz > 0) & (abs(midi - key) <= tolerance)
        inset = min(40, (end - start) * 0.14)
        a, b = np.searchsorted(times, [start + inset, end - inset])
        core = match[a:b]
        fraction = float(core.mean()) if len(core) else 0.0
        if fraction < 0.25 or core.sum() < 3:
            previous = None
            continue
        same = previous is not None and previous[2] == key and start - previous[1] < 110
        lo, hi = np.searchsorted(times, [start - search_ms, start + min(search_ms, (end - start) * 0.4)])
        # Use a voiced transition, not a continuing pitch from the preceding word.
        rising = (
            np.flatnonzero(
                match[lo:hi] & ~np.r_[False if lo == 0 else match[lo - 1], match[lo : hi - 1]]
            )
            if hi > lo
            else []
        )
        onset = start
        if len(rising) and not same:
            index = min((lo + i for i in rising), key=lambda i: abs(times[i] - start))
            if np.all(match[index : index + 3]):
                onset = round(times[index])
        voiced = np.flatnonzero(match[a:b])
        first = times[a + voiced[0]]
        if first - onset > max(75, inset + 40) and not same:
            onset = round(first)
        last = times[a + voiced[-1]]
        release = end if end - last < 100 else min(end, round(last + 40))
        if release - onset >= 40:
            matches.append(([int(onset), int(release), key, *dynamics], fraction))
            previous = (start, end, key)
    for (first, _), (second, _) in zip(matches, matches[1:]):
        first[1] = min(first[1], second[0])
    return [(note, quality) for note, quality in matches if note[1] - note[0] >= 35]


def complete_sung_line(written, performed, *, guard_ms=85):
    """Keep unique performed phrases outside the notes already accounted for by the score."""
    result = [list(n) for n in written]
    result.sort()
    starts = [n[0] for n in result]
    ends = [n[1] for n in result]
    performed = sorted(performed)
    # A singer can hold the final syllable well beyond a reference arranger's release.
    # Extend only the outer notes of the same written pitch, keeping all internal attacks.
    for a, b, key, *_ in performed:
        left, right = bisect_right(ends, a), bisect_left(starts, b)
        if left >= right:
            continue
        first, last = result[left], result[right - 1]
        if first[2] == key:
            prior = result[left - 1][1] if left else 0
            first[0] = min(first[0], max(prior, a))
        if last[2] == key:
            following = result[right][0] if right < len(result) else b
            last[1] = max(last[1], min(following, b))
    starts = [n[0] for n in result]
    extra = []
    for a, b, key, *rest in sorted(performed):
        if b - a < 65:
            continue
        i = bisect_left(starts, a)
        before = result[i - 1][1] if i else -guard_ms
        after = starts[i] if i < len(starts) else b + guard_ms
        lo, hi = max(a, before + guard_ms), min(b, after - guard_ms)
        if hi - lo >= max(65, 0.60 * (b - a)):
            extra.append([lo, hi, key, *rest])
    return sorted(result + extra)


def map_score_sections(notes, downbeats, sections):
    """Project score notes in fractional bars to milliseconds on the recording.

    Each section gives its first and ending recording bar, then its first score bar.
    A pickup can extend before the first downbeat. Ties end at an edit boundary.
    """
    grid = np.asarray(downbeats, dtype=float)
    if grid.ndim != 1 or len(grid) < 2 or not np.isfinite(grid).all() or np.any(np.diff(grid) <= 0):
        raise ValueError("Recording downbeats must increase")
    bars = np.arange(len(grid))
    notes = sorted(notes)
    result = []

    def millis(bar):
        seconds = grid[0] + bar * (grid[1] - grid[0]) if bar < 0 else np.interp(bar, bars, grid)
        return max(0, round(1000 * seconds))

    prior_end = 0
    for first, end, source in sections:
        if not prior_end <= first < end <= len(grid) - 1:
            raise ValueError("Recording sections must be ordered and inside the bar grid")
        prior_end = end
        lower = source - grid[0] / (grid[1] - grid[0]) if first == 0 else source
        upper = source + end - first
        for a, b, *rest in notes:
            if a >= upper:
                break
            if b <= lower:
                continue
            start = millis(first + max(a, lower) - source)
            stop = millis(first + min(b, upper) - source)
            if stop > start:
                result.append([start, stop, *rest])
    return sorted(result)


def main():
    import argparse
    import json
    from pathlib import Path

    parser = argparse.ArgumentParser(description="Align a written part with an edited recording.")
    parser.add_argument("arrangement", type=Path, help="JSON with notes in bars, sections and downbeats in seconds")
    parser.add_argument("output", type=Path, help="Recording-timed notes in milliseconds")
    parser.add_argument("--voice", type=Path, help="Isolated singer for checking a monophonic part")
    parser.add_argument("--performed", type=Path, help="Measured vocal notes in milliseconds for alternate phrases")
    args = parser.parse_args()
    if args.performed and not args.voice:
        parser.error("--performed requires --voice")
    score = json.loads(args.arrangement.read_text())
    notes = map_score_sections(score["notes"], score["downbeats"], score["sections"])
    if args.voice:
        import parselmouth
        from catalog_rhythm import samples

        rate = 16000
        pitch = parselmouth.Sound(samples(args.voice, rate), rate).to_pitch_ac(
            time_step=.01, pitch_floor=90, pitch_ceiling=850
        )
        times, hz = pitch.xs(), pitch.selected_array["frequency"]
        notes = [n for n, _ in sung_reference(notes, times, hz)]
        if args.performed:
            measured = json.loads(args.performed.read_text())
            performed = [n for n, quality in sung_reference(measured, times, hz) if quality >= .42]
            notes = complete_sung_line(notes, performed)
    args.output.write_text(json.dumps(notes))


if __name__ == "__main__":
    main()
