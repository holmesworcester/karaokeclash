"""Portable Song Builder controls. Starting values are in native desk units."""
import math

# Stable desk ID, caption, lower bound, upper bound, factory value.
CONTROLS = {
    "dj.filter": ("Filter", -100, 100, 0),
    **{f"dj.eq.{band}": (band.title() + " EQ", 0, 200, 100) for band in ("low", "mid", "high")},
}
# A singer reaches the compressor near SUNG_DB, so it takes about 4 dB off and puts `makeup` back.
COMP = (("threshold", "Threshold dB", -36, -8, -26), ("ratio", "Ratio", 1, 16, 3),
        ("attack", "Attack ms", 1, 100, 8), ("release", "Release ms", 30, 800, 100),
        ("makeup", "Makeup dB", 0, 24, 14), ("room_floor", "Room floor dB", -75, -25, -66))
SUNG_DB = -20
# The automatic level belongs to the mic and whoever holds it, so no song, mix or .oke file has it.
GAIN = (-12, 48)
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
        ("values.4", "Delay time", 0, 11, 2), ("values.5", "Feedback", 0, 85, 30),
        ("values.6", "Delay mix", 0, 100, 23), ("values.7", "Phrase echo", 0, 100, 57),
    ):
        CONTROLS[f"mic.{lane}.{key}"] = (f"Mic {lane} · {label}", low, high, default)


def without_lift(mix):
    """Older mixes made the compressor even out the singers too, with up to 45 dB of lift. Their
    numbers would mean something else now, so those mics take today's compressor."""
    old = tuple(key.removesuffix("max_lift") for key in mix if key.endswith(".compressor.max_lift"))
    return {key: value for key, value in mix.items() if not key.startswith(old) or key.endswith("room_floor")}


def octaves(hz):
    """A frequency knob counts semitones up from 20 Hz, so every octave is the same turn."""
    return 12 * math.log2(hz / 20)


# The engine knows these by the same names. Each one is off at its resting value.
MIC_EFFECTS = (
    # Strip key, label, unit, lowest, highest, resting value, hint.
    ("throat", "Throat", "st", -12, 12, 0, "Throat length. Right is longer and deeper, left is shorter and smaller. The note stays."),
    ("filter_low", "Low cut", "Hz", 0, 120, 0, "Take away everything below this. 24 dB an octave."),
    ("filter_high", "High cut", "Hz", 0, 120, 120, "Take away everything above this. 24 dB an octave."),
    ("filter_resonance", "Resonance", "dB", 0, 24, 0, "Let the high cut ring at its edge. The voice below it steps back."),
    ("filter_presence", "Presence", "dB", 0, 12, 0, "Lift the voice around 2.5 kHz, like a phone or a small radio."),
    ("drive", "Drive", "dB", 0, 24, 0, "Break up the voice. It follows how loud this mic is."),
    ("double", "Double", "%", 0, 100, 0, "A copy of the voice on each side. At 100% they sing without the one in the middle."),
    ("flange", "Flange", "%", -100, 100, 0, "A sweep through the voice, once a bar. Below zero the copy is upside down."),
    ("flange_time", "Flange hold", "ms", 0, 5, 0, "Stand still here instead of sweeping."),
    ("delay_low_cut", "Echo low cut", "Hz", 0, 120, 0, "Take the lows out of the echo."),
    ("delay_tone", "Echo tone", "Hz", 0, 120, 120, "Take the highs out of the echo."),
    ("delay_pan", "Echo pan", "%", -100, 100, 0, "Put the echo to one side. The voice stays where it is."),
    ("reverb_time", "Reverb time", "s", 0, 5, 0, "Ring this long in a wide hall. Off is the short room."),
    ("reverb_low_cut", "Reverb low cut", "Hz", 0, 120, 0, "Keep everything below this out of the reverb. The voice itself stays whole."),
    ("pan", "Pan", "%", -100, 100, 0, "Where this mic sits between the speakers, with everything on it."),
)

# Each sets the amount, the time and the low cut. The room keeps its name while you turn the amount.
# "Stronger robot" was measured on the robot that opens the record: a haze that rings about a second on its
# s sounds, as loud at the sides as in the middle, with nothing under it.
REVERB_PRESETS = {
    "Short room": dict(reverb=18, reverb_time=0, reverb_low_cut=0),
    "Stronger robot": dict(reverb=15, reverb_time=2.5, reverb_low_cut=round(octaves(4000), 3)),
}


def reverb_preset(time, low_cut):
    """The preset these two dials are on, or None."""
    return next((name for name, p in REVERB_PRESETS.items()
                 if abs(p["reverb_time"]-time) < .05 and abs(p["reverb_low_cut"]-low_cut) < .5), None)


# Fields as in MIC_EFFECTS. These rest where the robot sounds like the one on "Stronger".
TALK_BOX = (
    ("talkbox_consonants", "Consonants", "dB", -12, 12, 0, "How loud the s, t and k are."),
    ("talkbox_treble", "Treble", "dB", -12, 12, 0, "The robot's own top end, above 2 kHz."),
    ("talkbox_smooth", "Smooth", "%", 0, 100, 100, "At 0% the robot buzzes and crackles."),
    ("talkbox_double", "Second voice", "%", 0, 150, 100, "The two copies beside the robot, a little sharp and a little flat."),
    ("talkbox_dips", "Dips", "%", 0, 150, 100, "How far the robot drops before a word that starts with a consonant."),
    ("talkbox_scoop", "Scoop", "st", -12, 12, 0, "Each word starts this far off its note, then slides to it."),
)

# Real-instrument-driven robot vocoder dials (backed directly by real song stems).
REAL_VOCODER = (
    ("realvoc_wet", "Dry / Wet", "%", 0, 100, 100, "At 100% only the real-instrument vocoder is heard."),
    ("realvoc_richness", "Richness", "%", 0, 100, 65, "Pitch-locked upper harmonics and band leveling so warm instruments carry clear vowels."),
    ("realvoc_hold", "Hold", "%", 0, 100, 60, "Adaptive chord sustain bridging staccato gaps so syllables never cut out."),
    ("realvoc_clarity", "Clarity", "%", 0, 100, 65, "Crisp consonants and pitch-neutral formant-edge presence so every word stays clear."),
    ("realvoc_attack", "Attack", "ms", 1, 40, 4, "How quickly syllables open the vocoder bands."),
    ("realvoc_release", "Release", "ms", 8, 160, 24, "How quickly vocoder bands follow speech articulation."),
)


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


# Field order matches desk_rubber_chord.
CHORD_DIALS = (
    ("wet", "Dry / Wet", "%", 0, 100, "0% is the original mic. 100% is the chord alone."),
    ("voices", "Voices", "", 1, 4, "Maximum voices. Fewer voices keep the notes nearest your voice."),
    ("tone", "Chord tone", " dB", -12, 9, "Cut or boost the top end of the chord above 1.6 kHz."),
    ("detune", "Detune", " ct", 0, 25, "Spread two or more voices in cents and across the stereo field."),
    ("drive", "Drive", " dB", 0, 24, "Soft saturation on the chord before adding your original mic."),
)
CHORD_SOUNDS = {
    #              wet   voices  tone   cents   drive  keep formants
    "Original":      (100,  4,     0,      0,      0,    True),
    "Clear stack":   ( 90,  3,     3,      4,      6,    True),
    "Close duet":    ( 85,  2,     1,      3,      0,    True),
    "Soft backing":  ( 35,  3,    -5,      8,      0,    True),
    "Warm choir":    ( 95,  4,    -4,      7,     12,    True),
    "Wide shimmer":  (100,  4,     4,     16,      0,    True),
    "Robot solo":    (100,  1,     2,      0,     16,    False),
    "Bright robot":  (100,  3,     6,      0,     12,    False),
    "Dark robot":    (100,  2,    -9,      5,     18,    False),
    "Overdrive":     (100,  4,    -2,     22,     24,    False),
}


VOCODER_PARAMS = (
    ("Dry / Wet", "%", 0, 100, 100),
    ("Consonants", "%", 0, 100, 50),
    ("Vocal attack", " ms", 1, 80, 5),
    ("Release", " ms", 0, 300, 40),
    ("Formant shift", " st", -12, 12, 0),
    ("Carrier harmonics", "%", 0, 100, 55),
    ("Synth register", "", -2, 1, 0),
    ("Glide", " ms", 0, 240, 100),
)
VOCODER_HINTS = (
    "At 100% only the speech-shaped carrier is heard while a carrier note plays.",
    "Resynthesize S, F and T sounds with noise in the upper speech bands.",
    "How quickly a syllable opens the frequency bands.",
    "Vocal envelope release. At 0 ms the bands fall immediately.",
    "Move the vowel resonances up or down while keeping the carrier notes.",
    "Blend a rounded saw with a brighter saw and pulse for clearer speech.",
    "Transpose the synthesized chord together.",
    "Bend connected MIDI melody notes. Zero plays the original scored attacks.",
)
VOCODER_PRESETS = {
    "Tight speech": [100, 75, 2, 20, 0, 80, 0, 100],
    "Vowel stack": [100, 38, 5, 64, 0, 88, 0, 100],
    "Smooth vowels": [100, 30, 12, 95, -2, 35, 0, 100],
}
