"""Place a looping source on the desk's continuous musical clock."""
import bisect
from dataclasses import dataclass
import math
from statistics import median


def recording_bpm(recording):
    """Whole BPM for the library and queue, independent of the live transport."""
    tempo = recording.get("reviewedBpm") or recording.get("bpm")
    if not tempo or not math.isfinite(tempo) or tempo <= 0:
        return None
    # Batch imports measured individual beats on a 50 Hz grid. Average over
    # four bars only when most spans agree to within half a frame per beat.
    # This preserves the chosen pulse if downbeats run at half or double time.
    bars = recording.get("downbeats", ())
    if recording.get("playlist") and not recording.get("reviewedBpm") and len(bars) >= 9:
        period = 60 / tempo
        spans = [(b - a) / 16 for a, b in zip(bars, bars[4:])]
        if sum(abs(s - period) <= .01 for s in spans) > len(spans) / 2:
            tempo = 60 / median(spans)
    return int(tempo + .5)


def bar_grid_bpm(bars):
    """Representative tempo of a four-beat grid, without flattening its timing."""
    if len(bars) < 2:
        return None
    seconds = median(b-a for a, b in zip(bars, bars[1:]))
    return 240 / seconds if seconds > 0 else None


def native_grid(song):
    """The C clock API uses negative lengths for an eighth-note grid."""
    if song.get("eighths"):
        return song["eighths"], -len(song["eighths"])
    grid = song.get("downbeats", [])
    return grid, len(grid)


def grid_position(song, value, inverse=False):
    """Convert between fractional bars and recording seconds on the runtime's grid."""
    if not math.isfinite(value):
        return 0.0
    grid, count = native_grid(song)
    scale = 8 if count < 0 else 1
    if grid and len(grid) >= 2:
        if inverse:
            value *= scale
        i = math.floor(value) if inverse else bisect.bisect_right(grid, value) - 1
        i = max(0, min(len(grid) - 2, i))
        length = grid[i + 1] - grid[i]
        if length > 0:
            return grid[i] + (value - i) * length if inverse else (i + (value - grid[i]) / length) / scale
    bpm = song.get("bpm", 120)
    if not bpm or not math.isfinite(bpm) or bpm <= 0:
        bpm = 120
    origin, bar = song.get("beat_zero", 0), 240 / bpm
    return origin + value * bar if inverse else (value - origin) / bar


def launch_origin(choice, bar):
    """Teaser/Main share bar phase even when launched halfway through a bar."""
    if choice not in ("teaser", "main"):
        return bar
    if abs(bar - round(bar)) < .00005:
        return round(bar)
    return math.floor(bar)


def entry_downbeat(song, region):
    """First measured bar downbeat inside `region`, as seconds offset from `region['start']`."""
    start = float(region.get("start", 0.0))
    end = float(region.get("end", 0.0))
    if end <= start + 0.05:
        return 0.0
    bars = song.get("downbeats") or region.get("downbeats") or ()
    for b in bars:
        if math.isfinite(b) and start - 1e-6 <= b < end - 0.05:
            return max(0.0, float(b) - start)
    beat_zero = song.get("beat_zero", region.get("beat_zero", 0.0))
    if beat_zero is not None and math.isfinite(beat_zero) and start < beat_zero < end - 0.05:
        return max(0.0, float(beat_zero) - start)
    return 0.0


def exit_downbeat(song, region, min_elapsed=0.0):
    """Last complete bar downbeat inside `region` after `min_elapsed`, as seconds from `region['start']`."""
    start = float(region.get("start", 0.0))
    end = float(region.get("end", 0.0))
    if end <= start:
        return 0.0
    lo = start + max(0.0, float(min_elapsed))
    hi = end - 0.015
    if hi <= lo:
        return max(0.0, end - start - 0.015)
    bars = song.get("downbeats") or region.get("downbeats") or ()
    last = None
    for b in bars:
        if math.isfinite(b) and lo < b <= hi:
            last = float(b)
    if last is not None:
        return max(0.0, last - start)
    bpm = song.get("bpm") or region.get("bpm") or 120.0
    if math.isfinite(bpm) and bpm > 0:
        bar_len = 240.0 / float(bpm)
        origin = float(song.get("beat_zero", region.get("beat_zero", 0.0)) or 0.0)
        k = math.floor((hi - origin) / bar_len)
        cand = origin + k * bar_len
        if lo < cand <= hi:
            return max(0.0, cand - start)
    return max(0.0, hi - start)


@dataclass
class ClipClock:
    region: dict
    origin: float = 0.0  # global bar at the beginning of this pass
    after_pickup: "ClipClock | None" = None

    def convert(self, value, inverse=False):
        r = self.region
        first = grid_position(r, r["start"])
        bars = grid_position(r, r["end"]) - first
        # A sample-rounded four-bar clip still occupies exactly four musical bars.
        if abs(bars - round(bars)) < 0.00005 and round(bars) > 0:
            bars = round(bars)
        length = r["end"] - r["start"]
        if length <= 0 or bars <= 0:
            return 0.0 if inverse else self.origin
        if inverse:
            laps, phase = divmod(value - self.origin, bars)
            return laps * length + grid_position(r, first + phase, inverse=True) - r["start"]
        laps, phase = divmod(value, length)
        return self.origin + laps * bars + grid_position(r, r["start"] + phase) - first

    def bar(self, seconds):
        return self.convert(seconds)

    def seconds(self, bar):
        return self.convert(bar, inverse=True)

    def next_edge(self, elapsed, interval):
        if interval == "cycle":
            length = self.region["end"] - self.region["start"]
            if length <= 0:
                return elapsed
            return (math.floor(elapsed / length) + 1) * length
        step = float(interval)
        if not math.isfinite(step) or step <= 0:
            return elapsed
        return self.seconds((math.floor(self.bar(elapsed) / step + 1e-9) + 1) * step)
