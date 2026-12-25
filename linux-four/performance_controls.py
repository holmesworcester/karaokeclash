"""Portable Song Builder controls. Starting values are in native desk units."""
import math

# Stable desk ID, caption, lower bound, upper bound, factory value.
CONTROLS = {
    "dj.filter": ("Filter", -100, 100, 0),
    **{f"dj.eq.{band}": (band.title() + " EQ", 0, 200, 100) for band in ("low", "mid", "high")},
}
COMP = (("threshold", "Threshold dB", -36, -8, -8), ("ratio", "Ratio", 1, 16, 8),
        ("attack", "Attack ms", 1, 100, 8), ("release", "Release ms", 30, 800, 100),
        ("max_lift", "Max lift dB", 0, 48, 45), ("room_floor", "Room floor dB", -75, -25, -66))
DYNAMICS = (("gate_db", "Gate dB", -80, -12, -68, -80), ("limiter_db", "Limiter dB", -36, 0, -1, 0))
for key, label, low, high, default in COMP:
    CONTROLS["mic.all.compressor." + key] = (label, low, high, default)
    CONTROLS["mic.backing.compressor." + key] = ("Backing mics · " + label, low, high, default)
for key, label, low, high, default, _ in DYNAMICS:
    CONTROLS["mic.all." + key] = (label, low, high, default)
    CONTROLS["mic.backing." + key] = ("Backing mics · " + label, low, high, default)
CONTROLS["mic.backing.reverb"] = ("Backing mics · Reverb", 0, 65, 0)
for lane in range(1, 5):
    for key, label, low, high, default in COMP:
        CONTROLS[f"mic.{lane}.compressor.{key}"] = (f"Mic {lane} · {label}", low, high, default)
    for key, label, low, high, default, _ in DYNAMICS:
        CONTROLS[f"mic.{lane}.{key}"] = (f"Mic {lane} · {label}", low, high, default)
    for key, label, low, high, default in (
        ("reverb", "Reverb", 0, 65, 0), ("lead", "Vocal lead", 0, 100, 70),
        ("values.0", "Pulse depth", 0, 100, 100), ("values.1", "Pulse length", 10, 100, 52),
        ("values.2", "Lead blend", 0, 100, 90), ("values.3", "Tone", 0, 100, 44),
        ("tal_source_level", "TAL source vocal", 0, 100, 0),
        ("vocoder.0", "Dry / wet", 0, 100, 100), ("vocoder.1", "Consonants", 0, 100, 50),
        ("vocoder.2", "Vocal attack ms", 1, 80, 5), ("vocoder.3", "Vocal release ms", 0, 300, 40),
        ("vocoder.4", "Formant shift", -12, 12, 0), ("vocoder.5", "Carrier harmonics", 0, 100, 55),
        ("vocoder.7", "Glide ms", 0, 240, 100), ("stereo_width", "Stereo width", 0, 100, 100),
        ("values.4", "Delay time", 0, 5, 2), ("values.5", "Feedback", 0, 85, 30),
        ("values.6", "Delay mix", 0, 100, 23), ("values.7", "Phrase echo", 0, 100, 57),
    ):
        CONTROLS[f"mic.{lane}.{key}"] = (f"Mic {lane} · {label}", low, high, default)

def validate_controls(controls):
    from desk_midi import valid
    if not isinstance(controls, list) or len(controls) > len(CONTROLS):
        raise ValueError("Choose each performance knob once")
    seen = set()
    for row in controls:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            raise ValueError("Choose a performance knob")
        key = row["id"]
        if key in seen or key not in CONTROLS:
            raise ValueError("Unknown or duplicate performance knob")
        seen.add(key)
        _, lo, hi, _ = CONTROLS[key]
        v = row.get("value")
        if type(v) not in (int, float) or not math.isfinite(v) or not lo <= v <= hi:
            raise ValueError(f"Starting value for {key} must be between {lo} and {hi}")
        if "mapping" in row and not (isinstance(row["mapping"], dict) and valid(row["mapping"])):
            raise ValueError("Invalid MIDI assignment")
