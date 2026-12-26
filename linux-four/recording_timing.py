"""Recording seconds are immutable. This sidecar is derived from the full mix."""
from bisect import bisect_right
from hashlib import sha256
import json
import math
import os
from pathlib import Path
from statistics import median
import subprocess
import tempfile

import numpy as np

SCHEMA = 1


def timing_path(zone, key):
    if not key or Path(key).name != key:
        raise ValueError("Invalid recording ID")
    return Path(zone).parent.parent / "private" / "recording-timing" / (key + ".json")


def fingerprint(seconds, bars, identity):
    return sha256(json.dumps([seconds, bars, identity], separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def publish(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8") as f:
        temp = Path(f.name)
        try:
            json.dump(data, f, separators=(",", ":"), allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
            f.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def read_timing(path, seconds, grid, identity, *, for_review=False):
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_bytes())
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    if not isinstance(data, dict) or data.get("schema") != SCHEMA or data.get("input") != fingerprint(seconds, grid, identity):
        return None
    if for_review:
        return data
    # Evidence is useful in review. A saved take needs only the accepted clock.
    return {k:v for k,v in data.items() if k not in ("detected", "evidence", "history", "rawBars")}


def attacks(path):
    """Transient evidence independent of the neural beat and downbeat probabilities."""
    from scipy.fft import rfft
    from scipy.ndimage import gaussian_filter1d
    from scipy.signal import find_peaks
    raw = subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", "-threads", "1",
                                   "-i", str(path), "-map", "0:a:0", "-ac", "1", "-ar", "8000",
                                   "-f", "f32le", "-"])
    audio = np.pad(np.frombuffer(raw, "<f4"), 128)
    frames = np.lib.stride_tricks.sliding_window_view(audio, 256)[::80]
    power = np.log1p(60 * np.abs(rfft(frames * np.hanning(256).astype("f4"), axis=1)))
    flux = np.maximum(0, power[2:] - power[:-2])
    onset = np.r_[0., .5 * flux[:, :5].mean(axis=1) + flux[:, 5:].mean(axis=1), 0.]
    env = gaussian_filter1d(onset / np.maximum(.03, gaussian_filter1d(onset, 60)), 1)
    return find_peaks(env, distance=10, prominence=.45, height=1.2)[0] / 100


def distance(points, times):
    if not len(points):
        return np.full(len(times), np.inf)
    points = np.asarray(points)
    i = np.searchsorted(points, times)
    return np.minimum(abs(points[np.maximum(i - 1, 0)] - times),
                      abs(points[np.minimum(i, len(points) - 1)] - times))


def runs(mask):
    return np.flatnonzero(np.diff(np.r_[False, mask, False])).reshape(-1, 2)


def repairs(down, beats, peaks):
    """Only change internal boundaries between two matching pairs of four-count bars."""
    if not len(beats) or not len(peaks):
        return []
    indexes = np.searchsorted(beats, down)
    if indexes[-1] >= len(beats) or not np.array_equal(beats[indexes], down):
        return []  # An edited grid wins over the model.
    counts = np.diff(indexes)
    edits = []
    for i, j in runs(counts != 4):
        if i < 2 or j + 2 > len(counts) or not (np.all(counts[i-2:i] == 4) and np.all(counts[j:j+2] == 4)):
            continue
        span = counts[i:j]
        total = span.sum()
        if total % 4 or total > 16 or np.all(span == 3) or (len(span) > 1 and max(span) > 3):
            continue
        measured = beats[indexes[i-2]:indexes[j+2]+1]
        ideal = np.linspace(measured[0], measured[-1], len(measured))
        if max(abs(ideal - measured)) > .05000001:
            continue
        supported = distance(peaks, ideal) <= .05500001
        if min(group.mean() for group in (supported[:8], supported[8:-8], supported[-8:])) < .70:
            continue
        old, new = set(down[i+1:j]), set(measured[12:-9:4])
        edits.append(dict(start=down[i], end=down[j], remove=sorted(old - new), add=sorted(new - old),
                          reason="Steady pulse and matching four-count neighbors"))
    return edits


def drifting(grid, beats, peaks):
    """Find a trend across uninterrupted beats. A constant phase offset is not drift."""
    if len(beats) < 25 or not len(peaks):
        return []
    beats = beats[(beats >= grid[0]) & (beats <= grid[-1])]
    phase = np.interp(beats, grid, np.arange(len(grid))) * 4
    residual = phase - np.arange(len(phase))
    hit = distance(peaks, beats) <= .055
    result = []
    for i, j in runs(abs(np.diff(phase) - 1) < .19):
        for width in (24, 48, 96, 160):
            if j - i < width:
                break
            values = np.lib.stride_tricks.sliding_window_view(residual[i:j+1], width+1)
            shift = np.median(values[:, -4:], axis=1) - np.median(values[:, :4], axis=1)
            x = np.arange(width+1) - width / 2
            norm = np.linalg.norm(x) * np.maximum(.001, np.linalg.norm(values - values.mean(1)[:, None], axis=1))
            trend = abs(values @ x) / norm
            for k in np.flatnonzero((abs(shift) >= .25) & (trend >= .90)):
                a, b = i+k, i+k+width
                if hit[a:b+1].mean() >= .70:
                    result.append((beats[a], beats[b], float(shift[k])))
    # Merge overlapping windows without counting a gradual change many times.
    merged = []
    for a, b, delta in sorted(result):
        if merged and a <= merged[-1][1]:
            prev = merged.pop()
            a, b, delta = prev[0], max(b, prev[1]), max(delta, prev[2], key=abs)
        merged.append([a, b, round(delta, 3)])
    return merged


def signature(value):
    try:
        n, d = map(int, value.split("/"))
    except (AttributeError, ValueError) as e:
        raise ValueError("Use a meter such as 3/4 or 6/8") from e
    if not 1 <= n <= 16 or d not in (2, 4, 8):
        raise ValueError("Unsupported meter")
    return n, d


def validate_grid(grid, seconds, *, extended=False):
    if (len(grid) < 2 or not all(math.isfinite(t) for t in grid)
            or any(b - a < .001 for a, b in zip(grid, grid[1:]))
            or (not extended and (grid[0] < 0 or grid[-1] > seconds+.05))):
        raise ValueError("Expected increasing recording times")
    return list(grid)


def analyze(seconds, accepted, identity, observation, peaks, *, legacy=False, review=None):
    """Keep detection, approved edits, and the playback clock separate."""
    validate_grid(accepted, seconds, extended=legacy)
    down = np.array(accepted, dtype=float)
    beats = np.asarray(observation.get("beats", []), dtype=float)
    peaks = np.asarray(peaks)
    if not np.isfinite(beats).all() or np.any(np.diff(beats) <= 0):
        raise ValueError("Beat observations must increase")
    edits = [] if legacy or accepted != observation.get("downbeats") else repairs(down, beats, peaks)
    values = set(accepted)
    for edit in edits:
        values.difference_update(edit["remove"])
        values.update(edit["add"])
    review = review or {}
    if review:
        values = validate_grid(review["bars"], seconds, extended=legacy)
        existing = set(zip(accepted, accepted[1:]))
        if (any(b-a < .18 and (a,b) not in existing for a,b in zip(values,values[1:]))
                or values[0] != accepted[0] or values[-1] != accepted[-1]):
            raise ValueError("Keep both end anchors and at least 180 ms between bars")
    if review:
        edits = [e for e in edits if all(x in values for x in e["add"]) and not any(x in values for x in e["remove"])]
    grid = sorted(values)
    original = list(grid)
    if not legacy:
        head, tail = grid[1] - grid[0], grid[-1] - grid[-2]
        grid = ([grid[0]-head*i for i in range(math.ceil(grid[0]/head), 0, -1)] + grid +
                [grid[-1]+tail*i for i in range(1, math.ceil((seconds-grid[-1])/tail)+1)])
    if len(grid) > 10000:
        raise ValueError("Unusable grid density")
    meters = review.get("meters", {})
    confirmed = set(review.get("approved", []))
    if not set(meters).issubset({str(i) for i in range(len(grid)-1)}) or not confirmed.issubset(range(len(grid)-1)):
        raise ValueError("Invalid bar number")
    even = review.get("evenBars", [])
    if not isinstance(even, list) or any(type(i) is not int or not meters.get(str(i)) for i in even):
        raise ValueError("Even spacing requires a reviewed meter for each bar")
    even = set(even)
    pulse, starts, status, meter = [grid[0]], [0], [], []
    lengths = np.diff(grid)
    drifts = drifting(grid, beats, peaks) if legacy else []
    for i, (a, b) in enumerate(zip(grid, grid[1:])):
        mark = meters.get(str(i))
        n, denominator = signature(mark or "4/4")
        actual = beats[(beats > a+.06) & (beats < b-.06)]
        ideal = np.linspace(a, b, n+1)
        points = ideal
        label = "steady"
        if a < original[0] or b > original[-1]:
            label = "edge"
        elif len(actual) == n-1 and (not len(actual) or max(abs(actual-ideal[1:-1])) <= min(.085, (b-a)/n*.22)):
            # A steady count can outlast the drums. Only an explicit review
            # overrides plausible detections inside the bar.
            if i not in even:
                points = np.r_[a, actual, b]
            if any(e["start"] <= a and b <= e["end"] for e in edits):
                label = "repaired"
        elif len(actual) in (n-2, n) and i and i+1 < len(lengths) and (
                max(abs(lengths[i]/lengths[[i-1, i+1]]-1)) <= .08 and
                sum(distance(actual, ideal[1:-1]) <= .065) == min(n-1, len(actual))):
            label = "interpolated"
        else:
            label = "count"
        if any(x < b and y > a for x, y, _ in drifts):
            label = "drift"
        if mark or i in confirmed:
            label = "verified"
        meter.append(mark)
        pulse.extend(points[1:].tolist())
        starts.append(len(pulse)-1)
        status.append(label)
    for i in np.flatnonzero(abs(np.diff(np.log(lengths))) >= math.log(1.2)-1e-8):
        for j in (int(i), int(i)+1):
            if status[j] not in ("verified", "drift", "edge"):
                status[j] = "jump"
    return dict(schema=SCHEMA, input=fingerprint(seconds, accepted, identity), rawBars=accepted, bars=grid,
                accepted=original, changes=edits, pulses=pulse, starts=starts, meter=meter,
                status=status, drift=drifts, review=review,
                sourceBpm=(60/median(np.diff(beats)) if len(beats)>1 else None),
                bpm=round(60/median(np.diff(pulse)), 4))


def timing_stamp(zone, key):
    """The current timing revision invalidates match caches, never archived snapshots."""
    path = timing_path(zone, key)
    return path.stat().st_mtime_ns if path.exists() else 0


def unsafe(song, first, end):
    timing = song.get("timing")
    if not timing:
        return False
    labels = timing["status"]
    for i in range(max(0, first), min(end, len(labels))):
        if labels[i] in ("jump", "count", "drift", "edge"):
            return True
        if labels[i] == "interpolated" and any(
                labels[j] not in ("steady", "repaired", "verified")
                for j in (i-1,i+1) if 0 <= j < len(labels)):
            return True
    return False


def compatible(song, first, end, meter="4/4"):
    timing = song.get("timing")
    return not timing or (not unsafe(song, first, end) and all(
        (v or "4/4") == meter for v in timing["meter"][first:end]))


def passage_meter(song, first, end):
    if unsafe(song, first, end):
        return None
    if not song.get("timing"):
        return "4/4"
    values = {v or "4/4" for v in song["timing"]["meter"][first:end]}
    return values.pop() if len(values) == 1 else None


def preserve_speed(timing):
    """Keep a single rate through unresolved jumps, drift or sustained ambiguous counts."""
    labels = timing["status"]
    return ("jump" in labels or "drift" in labels or
            any(a == b == "count" for a,b in zip(labels, labels[1:])))


def clock_bpm(timing):
    source_bpm = timing.get("sourceBpm")
    if (preserve_speed(timing) and isinstance(source_bpm, (int, float))
            and not isinstance(source_bpm, bool) and math.isfinite(source_bpm) and source_bpm > 0):
        bpm = float(source_bpm)
        while bpm > 200:
            bpm /= 2
        while bpm < 50:
            bpm *= 2
        return bpm
    spans = [(b-a)*signature(m or "4/4")[1]/(4*signature(m or "4/4")[0])
             for a,b,m in zip(timing["bars"],timing["bars"][1:],timing["meter"]) if b > a]
    if not spans:
        raise ValueError("Timing has no positive bar intervals")
    return 60 / median(spans)


def playback_grid(timing, bpm, original=False):
    """Seconds per eighth note for the native transport. Never warp unresolved jumps."""
    if original or preserve_speed(timing):
        # Native clock extrapolates linearly past the last point.
        start = timing["bars"][0]
        return [start, start + 30/bpm]
    frames = [timing["pulses"][0]]
    for i, m in enumerate(timing["meter"]):
        n, d = signature(m or "4/4")
        offset = timing["starts"][i]
        for j in range(n):
            a, b = timing["pulses"][offset+j:offset+j+2]
            frames.extend(a + (b-a) * k / (8//d) for k in range(1, 8//d+1))
    return frames


def attach(song, timing, original=False):
    if timing:
        song["timing"] = timing
        song["bpm"] = clock_bpm(timing)
        song["tempoOriginal"] = bool(original or preserve_speed(timing))
        song["eighths"] = playback_grid(timing, song["bpm"], original)
    return song


def at_phase(timing, pos):
    """Convert a fractional written bar to recording seconds, including pickups."""
    if not math.isfinite(pos):
        raise ValueError("Phase must be finite")
    starts = timing["starts"]
    if len(starts) < 2:
        raise ValueError("Timing has fewer than two bar starts")
    i = min(max(0, math.floor(pos)), len(starts)-2)
    base, stop = starts[i:i+2]
    if stop <= base:
        raise ValueError("Timing bar has no pulses")
    t = (pos-i)*(stop-base)
    k = min(max(math.floor(t), 0), stop-base-1)
    a,b = timing["pulses"][base+k:base+k+2]
    return a+(b-a)*(t-k)


def phase_at(timing, seconds):
    if not math.isfinite(seconds):
        raise ValueError("Seconds must be finite")
    starts = timing["starts"]
    if len(starts) < 2:
        raise ValueError("Timing has fewer than two bar starts")
    i = min(max(0, bisect_right(timing["bars"],seconds)-1), len(starts)-2)
    base, stop = starts[i:i+2]
    if stop <= base:
        raise ValueError("Timing bar has no pulses")
    k = min(max(base, bisect_right(timing["pulses"], seconds)-1),stop-1)
    a,b = timing["pulses"][k:k+2]
    if b <= a:
        return float(i + (k - base) / (stop - base))
    return i + (k-base+(seconds-a)/(b-a))/(stop-base)
