"""Mic settings in .oke. Resolve names and units without opening GTK or a plug-in."""
import math
from pathlib import Path
import re

from performance_controls import (CHORD_DIALS, CHORD_SOUNDS, COMP, CONTROLS, DYNAMICS, MIC_EFFECTS, REAL_VOCODER,
                                  REVERB_PRESETS, TALK_BOX, VOCODER_PARAMS, VOCODER_PRESETS, octaves)
from song_voice_presets import VOICE_IDS
from song_builder_audio import saved_lead_words
from song_parts import team
from oke_instruments import parse_backing_xy_assignment
import crowd
import stage_effects
import word_effects


# Values are the same units as the canonical desk controls. A, B, C, D are
# stored as logical singers 0..3 until playback assigns them physical lanes.
SWITCHES = {"hold_notes": "midi_hold", "mute": "mute", "pulse": "pulse.enabled",
            "delay": "delay.enabled", "compressor": "compressor.enabled",
            "pitch.formants": "preserve_formants", "chord.formants": "chord.formants"}
DIALS = {
    "volume": ("volume", "%", 0, 200),
    "retune": ("retune_ms", "ms", 0, 400),
    "harmony_level": ("harmony_level_db", "dB", -60, 12),
    "harmony_pan": ("harmony_pan", "%", -100, 100),
    "harmony_width": ("harmony_width", "%", 0, 100),
    "pitch.shift": ("semitones", "st", -12, 12),
    "pitch.wet": ("pitch_wet", "%", 0, 100),
}
for key, _, unit, low, high, _ in CHORD_DIALS:
    DIALS["chord." + key] = ("chord." + key, unit.strip(), low, high)
VOCODER = ("wet", "consonants", "attack", "release", "formant", "harmonics", None, "glide")
for i, name in enumerate(VOCODER):
    if name:
        _, unit, low, high, _ = VOCODER_PARAMS[i]
        DIALS["vocoder." + name] = (f"vocoder.{i}", unit.strip(), low, high)
for name, widget in {
    "reverb": "reverb", "width": "stereo_width", "lead": "lead",
    "tal.source": "tal_source_level", "tal.wet": "vocoder.0", "plugin.source": "tal_source_level",
    "pulse.depth": "values.0", "pulse.length": "values.1", "pulse.blend": "values.2",
    "pulse.tone": "values.3", "pulse.echo": "values.7",
    "delay.feedback": "values.5", "delay.mix": "values.6",
}.items():
    _, low, high, _ = CONTROLS["mic.1." + widget]
    DIALS[name] = (widget, "%", low, high)
for key, _, low, high, _ in COMP:
    unit = {"attack": "ms", "release": "ms", "ratio": ""}.get(key, "dB")
    DIALS["compressor." + key] = ("compressor." + key, unit, low, high)
OFF = {"reverb": 0, "harmony_level": -60}
for key, _, low, high, _, off in DYNAMICS:
    DIALS[key.removesuffix("_db")] = (key, "dB", low, high)
    OFF[key.removesuffix("_db")] = off
for key, _, unit, low, high, off, _ in MIC_EFFECTS:
    DIALS[key.replace("_", ".", 1)] = (key, unit, low, high)
    OFF[key.replace("_", ".", 1)] = off
for key, _, unit, low, high, _, _ in TALK_BOX:
    DIALS[key.replace("_", ".", 1)] = (key, unit, low, high)
for key, _, unit, low, high, _, _ in REAL_VOCODER:
    DIALS["real_vocoder." + key.removeprefix("realvoc_")] = (key, unit, low, high)
# These can move while a word is sung. The engine glides them from sample to sample.
MOVES = ("volume", "filter.low", "filter.high", "filter.resonance", "filter.presence", "drive", "double", "flange", "pan", "throat")
# The first six keep their places on the dial, which saved mixes refer to.
DELAY_TIMES = ("1/32", "1/16", "1/8", "1/8.", "1/4", "1/2", "1/8t", "1/16.", "1/4t", "1/4.", "1/2.", "1/1")
# Mic tone has no dial on the desk. The values go straight to the engine and
# last as long as the arrangement. Zero is off. Order matches desk_mic_tone.
TONE = ("highpass", "lowpass", "delay.highpass", "delay.lowpass", "delay.pingpong", "tune.notes", "tune.follow")
# None of these can hold a single word. These do the same job there.
WORD_TONE = {"highpass": "filter.low", "lowpass": "filter.high", "delay.highpass": "delay.low_cut",
             "delay.lowpass": "delay.tone", "delay.pingpong": "delay.pan"}
NOTES = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5, "F#": 6,
         "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11}

# Plug-in names are looked up in the actual host at playback. Host-owned
# routing, MIDI CCs and momentary Panic have no authored setting.
TAL = {
    "output": "volume", "carrier": "carrier volume", "mod": "mod volume",
    "ess": "esserintensity", "release": "enveloperelease", "pulse": "pulsevolume",
    "saw": "sawvolume", "noise": "noisevolume", "sub": "suboscvolume",
    "sub_octave": "suboscoctave", "sync": "oscsync", "portamento": "_portamento",
    "pulse_tune": "pulsetune", "saw_tune": "sawtune", "pulse_fine": "pulsefinetune",
    "saw_fine": "sawfinetune", "transpose": "osctranspose", "voices": "polymode",
    "bypass": "Bypass", "unknown": "unknown", "compand": "compand", "chorus": "chorus",
    "harmonics": "harmonics", "tune": "tune",
    **{f"eq[{i+1}]": f"vocoderband{i:02}" for i in range(11)},
}
VOICES = {"plugin": -7, "dry": 0, "autotune": 0, "autoharmony": 0, "vocoder": 1, "hold": -1, "tal": -3, "talkbox": -8,
          "real_vocoder": -9, "chord": -6, "chord.tunelet": -2, "chord.chorale": -4, "pitch": -5, **VOICE_IDS}
CARRIERS = {VOICES[k] for k in ("vocoder", "hold", "tal", "talkbox", "plugin", "chord", "chord.tunelet", "chord.chorale")}
TRACK = r'(?:"[^"]+"|\w+)'
DRUM_KITS_OKE = {"707": 0, "tr-707": 0, "909": 1, "tr-909": 1, "808": 2, "tr-808": 2}
DRUM_DIALS = {
    "drums.kick": (0, 150, "%"),
    "drums.kick.tune": (-7, 7, "st"),
    "drums.kick.decay": (0, 100, "%"),
    "drums.kick.attack": (0, 100, "%"),
    "drums.snare": (0, 150, "%"),
    "drums.snare.tune": (-7, 7, "st"),
    "drums.snare.snappy": (0, 100, "%"),
    "drums.snare.decay": (0, 100, "%"),
    "drums.hat": (0, 150, "%"),
    "drums.hat.tone": (0, 100, "%"),
    "drums.hat.decay": (0, 100, "%"),
    "drums.hat.metal": (0, 100, "%"),
    "drums.orig": (0, 100, "%"),
    "drums.gate": (0, 100, "%"),
    "drums.glue": (0, 100, "%"),
}
DRUM_KEYS = {"drums.studio", "drums.kit", "drums.mood", *DRUM_DIALS}
BACKING_KEYS = {"backing.mute"}

MIC_KEYS = set(DIALS) | set(SWITCHES) | DRUM_KEYS | BACKING_KEYS | {
    "compressor.max_lift", "real_vocoder.stems",
    "sound", "voice", "plugin", "autoharmony", "autotune", "engine", "chord.sound", "vocoder.preset", "reverb.preset", "delay.time", "delay.hold",
    *TONE, *stage_effects.KEYS,
}


def number(text, unit, low, high):
    match = re.fullmatch(r"([+-]?(?:\d+(?:\.\d+)?|\.\d+))\s*" + re.escape(unit), text)
    if match and math.isfinite(value := float(match[1])) and low <= value <= high:
        return value
    raise ValueError(f"expected {low}{unit} to {high}{unit}")


def frequency(text):
    match = re.fullmatch(r"(\d+(?:\.\d+)?|\.\d+)\s*(k?)Hz", text)
    if match and 20 <= (hz := float(match[1]) * (1000 if match[2] else 1)) <= 20000:
        return round(octaves(hz), 3)
    raise ValueError("expected 20Hz to 20kHz")


def choice(value, options):
    if value not in options:
        raise ValueError("choose " + ", ".join(options))
    return value


def tal_value(key, value):
    if key == "voices":
        return int(choice(value, ("mono", "poly")) == "poly")
    if key == "transpose":
        steps = ("-1", "0", "+1", "+2")
        return steps.index(choice(value, steps)) / 3
    if key == "bypass" or (key == "sync" and value in ("on", "off")):
        return int(choice(value, ("on", "off")) == "on")
    if key.startswith("eq[") or key in ("tune", "saw_fine", "pulse_fine"):
        return (number(value, "", -1, 1) + 1) / 2
    if key in ("pulse_tune", "saw_tune") and not value.endswith("%"):
        return (number(value, "st", -12, 12) + 12) / 24
    return number(value, "%", 0, 100) / 100


def plugin_value(value):
    """A share of the control's range, or the plug-in's own text for a value in quotes."""
    if re.fullmatch(r'"[^"]+"', value):
        return value[1:-1]
    if value in ("on", "off"):
        return int(value == "on")
    return number(value, "%", 0, 100) / 100


def tone_value(key, value):
    if key in ("delay.pingpong", "tune.follow"):
        return int(choice(value, ("on", "off")) == "on")
    if value == "off":
        return 0
    if key == "tune.notes":
        return sum({1 << NOTES[choice(note, NOTES)] for note in value.split()})
    return number(value, "Hz", 20, 20000)


def backing_mute_names(value):
    raw = value.strip()
    if raw.casefold() in ("off", "none"):
        return ()
    parts = [p.strip() for p in raw.split(",")]
    names = []
    for p in parts:
        if not p:
            raise ValueError('expected instrument names like "Fast synth", "Piano" or off')
        if len(p) >= 2 and p[0] == '"' and p[-1] == '"':
            p = p[1:-1].strip()
        elif not re.fullmatch(r"[\w][\w .+-]*", p):
            raise ValueError('expected instrument names like "Fast synth", "Piano" or off')
        if not p:
            raise ValueError('expected instrument names like "Fast synth", "Piano" or off')
        norm = " ".join(p.casefold().split())
        if norm not in names:
            names.append(norm)
    return tuple(names)


def assignment(key, value):
    if key == "backing.mute":
        return {"backing.muted": backing_mute_names(value)}
    if key.startswith("backing."):
        parsed = parse_backing_xy_assignment(key, value)
        if parsed is not None:
            return parsed
        raise ValueError(f"unknown backing setting {key!r}")
    if key == "real_vocoder.stems":
        raw = value.strip()
        if raw.casefold() in ("auto", "melodic", "all"):
            return {"realvoc_stems": 0}
        if re.fullmatch(r"\d+", raw):
            mask = int(raw)
            if 0 <= mask <= 255:
                return {"realvoc_stems": mask}
            raise ValueError("expected stem bitmask 0 to 255, melodic, or stem names")
        return {"realvoc_stems": backing_mute_names(raw)}
    if key == "drums.studio":
        return {"drums.enabled": choice(value, ("on", "off")) == "on"}
    if key == "drums.mood":
        from drum_moods import drum_mood_values
        return drum_mood_values(value)
    if key == "drums.kit":
        kit_id = DRUM_KITS_OKE[choice(value.lower(), tuple(DRUM_KITS_OKE))]
        return {"drums.kit": kit_id, "drums.enabled": True}
    if key in DRUM_DIALS:
        lo, hi, unit = DRUM_DIALS[key]
        if unit == "st":
            cleaned = value.strip()
            if cleaned.endswith(" semitones"):
                cleaned = cleaned[:-10].strip() + " st"
            elif cleaned.endswith(" semitone"):
                cleaned = cleaned[:-9].strip() + " st"
            elif not cleaned.endswith("st"):
                cleaned = cleaned + " st"
            return {key: number(cleaned, "st", lo, hi)}
        if value == "off":
            return {key: 0.0}
        return {key: number(value, "%", lo, hi)}
    if key in stage_effects.KEYS:
        return stage_effects.assignment(key, value)
    if key == "compressor.max_lift":
        # Old desk snapshots included this knob. Gain now belongs to the
        # physical mic. Reopening an arrangement must never set its calibration.
        number(value, "dB", 0, 48)
        return {}
    if key in TONE:
        return {"tone." + key: tone_value(key, value)}
    if key in SWITCHES:
        return {SWITCHES[key]: choice(value, ("on", "off")) == "on"}
    if key in DIALS:
        widget, unit, lo, hi = DIALS[key]
        if value == "off" and key in OFF:
            return {widget: OFF[key]}
        if unit == "Hz":
            return {widget: frequency(value)}
        if key == "volume" and value.endswith("dB"):
            db = number(value, "dB", -math.inf, 20 * math.log10(hi / 100))
            return {widget: 100 * 10 ** (db / 20)}
        if key == "compressor.ratio":
            value = value.removesuffix(":1")
        if key == "tal.wet":
            widget = "tal.wet"  # Skip this return if the plug-in is unavailable.
        return {widget: number(value, unit, lo, hi)}
    if key.startswith("tal.") and key[4:] in TAL:
        return {"tal." + TAL[key[4:]]: tal_value(key[4:], value)}
    if key == "plugin":
        if not re.fullmatch(r'"[^"/]+"', value):
            raise ValueError("expected the name of an installed plug-in in quotes")
        return {"plugin": value[1:-1]}
    if key.startswith("plugin."):
        if not re.fullmatch(r"plugin\.\w+", key):
            raise ValueError("expected a control such as plugin.lpc_order")
        return {key: plugin_value(value)}
    if key == "delay.time":
        return {"values.4": DELAY_TIMES.index(choice(value, DELAY_TIMES))}
    if key == "engine":
        return {"vocal_engine": choice(value, ("tunelet", "rubberband"))}
    if key in ("autoharmony", "autotune"):
        value = key if choice(value, ("on", "off")) == "on" else (
            "autotune" if key == "autoharmony" else "dry")
        key = "voice"
    if key == "voice":
        if value.startswith('"') and value.endswith('"'):
            from audio import VOICES as characters
            value = value[1:-1]
            if value in characters[2:]:
                return {"voice": characters.index(value), "vocal_mode": "off"}
        choice(value, VOICES)
        return {"voice": VOICES[value], "vocal_mode": value if value.startswith("auto") else "off"}
    if key == "chord.sound":
        values = CHORD_SOUNDS[choice(value.strip('"'), CHORD_SOUNDS)]
        return {"chord." + k: v for k, v in zip([d[0] for d in CHORD_DIALS] + ["formants"], values)}
    if key == "vocoder.preset":
        presets = {"Balanced": [p[-1] for p in VOCODER_PARAMS], **VOCODER_PRESETS}
        values = presets[choice(value.strip('"'), presets)]
        return {f"vocoder.{i}": values[i] for i, name in enumerate(VOCODER) if name}
    if key == "reverb.preset":
        return dict(REVERB_PRESETS[choice(value.strip('"'), REVERB_PRESETS)])
    raise ValueError("unknown mic setting")


def move(key, value, word):
    """`3.4kHz -> 700Hz` goes from one value to the other over the words it belongs to."""
    if key not in MOVES and not key.startswith("fx."):
        raise ValueError("-> works with " + ", ".join(MOVES) + " and one effect such as fx.glitch")
    if not word:
        raise ValueError('-> needs words to move over. Put it under on "word"')
    ends = [assignment(key, end.strip()) for end in value.split("->")]
    if len(ends) != 2:
        raise ValueError("expected one start and one end")
    return {name: [start, ends[1][name]] for name, start in ends[0].items()}


def hold(value, word):
    """`until "we"` stays as written here. Every held word looks for its own end."""
    if not (match := re.fullmatch(r'until ("[^"]+")', value)):
        raise ValueError('expected until "word"')
    if not word:
        raise ValueError('it needs a word to hold. Put it under on "word"')
    return {"delay_hold": match[1]}


def read_value(key, value, line, *, word=False):
    try:
        if key == "delay.hold":
            return hold(value, word)
        return move(key, value, word) if "->" in value else assignment(key, value)
    except ValueError as error:
        raise ValueError(f"Line {line}: {key} = {value}, {error}") from error


def import_file(directory, filename):
    """Imports are beside the piece, then under the library's Sounds or Chants."""
    from karaoke_files import root
    if not directory or not re.fullmatch(r'[\w .-]+\.(sound|chant|oke)', filename):
        raise ValueError("Expected a local sound or chant filename")
    choices = [Path(directory)]
    if filename.endswith((".sound", ".chant")):
        kind = "Sounds" if filename.endswith(".sound") else "Chants"
        for parent in [Path(directory), *Path(directory).parents]:
            if parent.name == "Arrangements":
                choices.append(parent.parent / kind)
                break
        if library := root():
            choices.append(library / kind)
    for folder in choices:
        path = folder / filename
        if not folder.is_symlink() and not path.is_symlink() and path.is_file():
            return path
    raise ValueError(f"Cannot find {filename}")


def definitions(lines, directory=None):
    """Consume sound blocks, retaining source line numbers for the regular parser."""
    sounds = {}
    current = None
    for i, raw in enumerate(lines):
        if not raw.strip() or raw.lstrip().startswith("//"):
            continue
        if not raw.startswith(" "):
            current = None
        if m := re.fullmatch(r"sound ([\w-]+)", raw):
            current = m[1]
            if current in sounds:
                raise ValueError(f"Line {i+1}: Duplicate sound {current}")
            sounds[current] = {}
        elif m := re.fullmatch(r'import ([\w-]+) from "([\w .-]+\.(?:sound|oke))"', raw):
            name, filename = m.groups()
            if not directory or name in sounds:
                raise ValueError(f"Line {i+1}: Invalid or duplicate sound import {name}")
            try:
                path = import_file(directory, filename)
                library = definitions([line.rstrip() for line in path.read_text(encoding="utf-8").splitlines()])
                sounds[name] = library[name]
            except (OSError, KeyError, ValueError) as error:
                raise ValueError(f"Line {i+1}: Cannot import {name} from {filename}: {error}") from error
        elif current:
            m = re.fullmatch(r"  ([\w.\[\]]+) = (.+)", raw)
            if not m:
                raise ValueError(f"Line {i+1}: Expected a mic setting inside sound {current}")
            sounds[current].update(read_value(m[1], m[2], i+1))
        else:
            continue
        lines[i] = ""
    for name, values in sounds.items():
        if not values:
            raise ValueError(f"Empty sound {name}")
        if values.get("voice") == VOICES["tal"]:
            values["tal.reset"] = True
        if values.get("voice") == VOICES["plugin"]:
            values["plugin.reset"] = True
    return sounds


def part_settings(lines, start, sounds, mics, *, named=False, carriers=None, splits=None):
    """Collect settings belonging to this part. Let the caller parse musical instructions.

    A sung part also gets its `carriers`: [first bar, mic or None, track names], and its later
    `splits`: [first bar, "lines" or "unison", line]."""
    groups = []
    carried = set()
    cue, line = "start", start
    for i in range(start, len(lines)):
        raw = lines[i]
        if not raw.strip() or raw.lstrip().startswith("//"):
            continue
        if not raw.startswith("  "):
            break
        if raw.startswith(("  at ", "  after ")):
            if not re.fullmatch(r'  (?:at (?:start|bar [1-9]\d*)|(?:at|after) "[^"]+"(?: #[1-9]\d*)?)', raw):
                raise ValueError(f'Line {i+1}: Expected at bar N, at "words" or after "words"')
            cue, line = raw[2:], i+1
            groups.append((cue, line, {}))
            lines[i] = ""
            continue
        if raw.startswith("  on "):
            if not word_effects.CUE.fullmatch(raw[2:]):
                raise ValueError(f'Line {i+1}: Expected on "word", on "first" ... "last" or on every "word". '
                                 'Separate several with commas')
            cue, line = raw[2:], i+1
            groups.append((cue, line, {}))
            lines[i] = ""
            continue
        nested = raw.startswith("    ")
        if not nested:
            cue, line = "start", start
        m = re.fullmatch(r"  (?:  )?(?:([A-D])\.)?([\w.\[\]]+) = (.+)", raw)
        if not m:
            if nested and cue != "start":
                raise ValueError(f"Line {i+1}: Expected a mic setting")
            continue
        singer, key, value = m.groups()
        if key == "carrier" and carriers is not None:
            if singer and "ABCD".index(singer) not in mics:
                raise ValueError(f"Line {i+1}: {singer} is outside this part")
            at = re.fullmatch(r"start|at start|at bar (\d+)", cue)
            if not at or not re.fullmatch(rf"{TRACK}(?: \+ {TRACK})*", value):
                raise ValueError(f'Line {i+1}: Expected carrier = "Track name" for the whole part or under at bar N')
            carriers.append([int(at[1] or 1)-1, singer and "ABCD".index(singer),
                             [name.strip('"') for name in re.findall(TRACK, value)]])
            carried.add(line)
            lines[i] = ""
            continue
        if key == "split" and nested and splits is not None:
            at = re.fullmatch(r"at bar (\d+)", cue)
            if singer or not at or value not in ("lines", "unison"):
                raise ValueError(f"Line {i+1}: Expected split = lines or split = unison under at bar N")
            splits.append([int(at[1])-1, value, i+1])
            carried.add(line)
            lines[i] = ""
            continue
        if not nested and not singer:
            # Leave carrier, fit, stem levels and legacy quoted presets to their original parser.
            if key not in MIC_KEYS and not key.startswith(("tal.", "plugin.", "backing.")):
                continue
            if named and key == "sound" and value.startswith('"'):
                continue
        if nested and cue == "start":
            raise ValueError(f"Line {i+1}: Indent mic settings by two spaces or put them under a cue")
        if singer and "ABCD".index(singer) not in mics:
            raise ValueError(f"Line {i+1}: {singer} is outside this part")
        if key == "sound":
            if value not in sounds:
                raise ValueError(f"Line {i+1}: Unknown sound {value}")
            values = sounds[value]
        else:
            values = read_value(key, value, i+1, word=nested and cue.startswith("on "))
        if not nested:
            if not groups or groups[0][0] != "start":
                groups.insert(0, ("start", start, {}))
            group = groups[0][2]
        else:
            group = groups[-1][2]
        group.setdefault(singer, {}).update(values)
        lines[i] = ""
    settings = []
    for cue, line, group in groups:
        if not group and line in carried:
            continue
        if not group:
            raise ValueError(f"Line {line}: Empty sound cue")
        targets = {}
        for mic in mics:
            values = {**group.get(None, {}), **group.get("ABCD"[mic], {})}
            if values and cue.startswith("on "):
                if dkey := next((k for k in values if k.startswith(("drums.", "backing."))), None):
                    raise ValueError(f'Line {line}: {dkey} can\'t change on one word. Use at bar N or at "words"')
                if key := next((k for k in TONE if "tone." + k in values), None):
                    instead = f". Use {WORD_TONE[key]}" if key in WORD_TONE else ""
                    raise ValueError(f"Line {line}: {key} can't change on one word{instead}")
                if key := next((k for k in stage_effects.SCREEN if k in values), None):
                    raise ValueError(f"Line {line}: {key} can't change on one word. Put it under at bar N")
                word_effects.with_switches(values, VOICES["pitch"])
                if values.get("voice", 0) > 2:
                    raise ValueError(f"Line {line}: A Voice Changer character can't change on one word")
            if values:
                targets[str(mic)] = values
        settings.append(dict(cue=cue, line=line, targets=targets))
    return settings


def normalized(value):
    return "".join(re.findall(r"\w+", value.casefold()))


def _at_words(cue, singers, start=0., stop=math.inf):
    when, quoted = cue.split(" ", 1)
    found, nth = word_effects.sung(quoted, singers, start, stop)
    for at, who in found[(nth or 1)-1:][:1]:
        return at if when == "at" else max(singers[key][last]["end"] for key, (_, last) in who.items())
    return None


def _sheets(lead, draft):
    """The words of each natural voice. People who share one mic keep a sheet each, because
    one can start a line while another holds a word."""
    parts = [dict(words=saved_lead_words(lead), singers=lead.get("leadSingers", ())), *lead.get("otherLeads", [])]
    return {mic: [part["words"], *(singer["words"] for singer in part.get("singers", ())[1:])]
            for mic, part in zip([0, *draft.get("leadMics", [])[1:]], parts)}


def _singers(mics, sheets, score):
    """Everybody who sings into these mics, by mic and place in its window."""
    return {(mic, i): sorted(words, key=lambda w: w["start"]) for mic in mics
            for i, words in enumerate(sheets.get(mic) or [[w for w in score["words"] if w["mic"] == mic]])}


def timeline(lead, draft, score, blocks):
    """Resolve cues on the performed recording clock, independently of display advance."""
    bars = lead["bars"]
    full = [(0, len(bars)-1, None)]
    levels = draft["okeLevels"]
    for row in [levels, *levels.get("singers", [])]:
        if settings := row.pop("micSettings", None):
            blocks.append((settings, [0] if row is levels else team(row), full))
    calls = crowd.events(levels.pop("crowd", ()), bars)
    if not blocks:
        return calls
    sheets = _sheets(lead, draft)
    choices = {option["mic"] for option in draft.get("chantOptions", [])}
    events = calls
    first = {}
    for part in draft["parts"]:
        mic = part["mic"]
        first[mic] = min(first.get(mic, part["startBar"]), part["startBar"])
    for settings, mics, spans in blocks:
        for group in settings:
            cue = group["cue"]
            if cue.startswith("on "):
                if mics[0] in choices:
                    raise ValueError(f"Line {group['line']}: Use a bar cue on an interchangeable chant")
                events += _word_events(group, spans, bars, _singers(mics, sheets, score), "continuous" in levels)
                continue
            found = False
            for a, b, pickup in spans:
                entry, leaves = _passage(bars, a, b, pickup)
                if cue in ("start", "at start"):
                    t = entry
                elif cue.startswith("at bar "):
                    bar = a + int(cue.split()[-1]) - 1
                    if bar >= b:
                        continue
                    t = bars[bar]
                else:
                    if mics[0] in choices:
                        raise ValueError(f"Line {group['line']}: Use a bar cue on an interchangeable chant")
                    t = _at_words(cue, _singers(mics, sheets, score), entry, leaves)
                    if t is None:
                        continue
                found = True
                for mic, values in group["targets"].items():
                    # Make the opening patch available for a mic check before its first note.
                    at = 0. if cue == "start" and a == first.get(int(mic), 0) else max(0., t)
                    event = dict(time=at, mic=int(mic), values=values)
                    if mic == "0" and "continuous" in levels and '"' in cue:
                        event["guideCue"] = cue
                    events.append(event)
            if not found:
                raise ValueError(f"Line {group['line']}: No match for {cue} in this part")
    check_plugins(events)
    return sorted(events, key=lambda event: event["time"])


def check_plugins(events):
    """A plug-in takes a moment to start, so a mic keeps the same one all the way through."""
    for mic in {event["mic"] for event in events if "mic" in event}:  # A crowd's chant has none.
        own = [event["values"] for event in events if event.get("mic") == mic]
        names = {values["plugin"] for values in own if "plugin" in values}
        if len(names) > 1:
            raise ValueError(f"{'ABCD'[mic]} uses {' and '.join(sorted(names))}. Use one plug-in for each mic")
        if not names and any(values.get("voice") == VOICES["plugin"] or
                             any(key.startswith("plugin.") for key in values) for values in own):
            raise ValueError(f'{"ABCD"[mic]} needs plugin = "Name" with its plug-in settings')


def carry_notes(singer):
    """A mic that turns to a carrier voice needs its part's notes from the start of the song.
    A plug-in may not take a carrier, so it only gets the notes a part has."""
    if "sound" in singer:
        return
    natural, voices, robot = {}, set(), False
    for mic in team(singer):
        groups = [(g["cue"], g["targets"].get(str(mic), {}).get("voice")) for g in singer.get("micSettings", ())]
        cues = [cue for cue, voice in groups if voice in CARRIERS]
        voices |= {voice for _, voice in groups if voice in CARRIERS}
        chosen = any(only in (None, mic) for _, only, _ in singer.get("carriers", ()))
        robot |= bool(cues or chosen)
        if all(cue.startswith("on ") for cue in cues) and (cues or not chosen):
            # Everything between those words is still a natural voice.
            natural[str(mic)] = assignment("voice", "autotune")
    if robot:
        singer["sound"] = "desk-clear"
        singer["notesOptional"] = voices == {VOICES["plugin"]} and not singer.get("carriers")
        if natural:
            singer.setdefault("micSettings", []).insert(0, dict(cue="start", line=0, targets=natural))


def _passage(bars, a, b, pickup):
    """When a part sings between two bars. The last bar line is not the end of the recording."""
    return (max(0., bars[a]+pickup) if pickup is not None else 0., bars[b] if b < len(bars)-1 else math.inf)


def _held(event, word, singers, leaves):
    try:
        return word_effects.held(event["values"], event["mic"], word, singers, leaves)
    except ValueError as error:
        raise ValueError(f"Line {event['line']}: {error}") from error


def _word_events(group, spans, bars, singers, continuous):
    """Each singer's own words open the settings written for them."""
    events, missing = [], set(word_effects.items(group["cue"]))
    if group["targets"].get("0", {}).get("voice") in CARRIERS - {VOICES["plugin"]}:
        raise ValueError(f"Line {group['line']}: That voice plays carrier notes, and A has none")
    for a, b, pickup in spans:
        entry, leaves = _passage(bars, a, b, pickup)
        for item, windows in word_effects.windows(group["cue"], singers, bars, entry, leaves).items():
            missing.discard(item)
            for mic, start, end, word in windows:
                if values := group["targets"].get(str(mic)):
                    event = dict(time=start, until=end, mic=mic, values=values, line=group["line"])
                    if mic == 0 and continuous:
                        event["guideCue"] = group["cue"]
                    else:
                        event["values"] = _held(event, word, singers, leaves)
                    events.append(event)
    if missing:
        raise ValueError(f"Line {group['line']}: No match for {', '.join(sorted(missing))} in this part")
    return events


def _follow_words(draft, lead):
    """Find a lead's written words again on the corrected sheet."""
    cues, moved = [], {}
    for event in draft["micCues"]:
        if "until" in event and (cue := event.pop("guideCue", None)):
            moved[cue, event["line"]] = event
        else:
            cues.append(event)
    for (cue, _), event in moved.items():
        singers = _singers([0], _sheets(lead, draft), None)
        found = word_effects.windows(cue, singers, lead["bars"], 0., math.inf)
        if len(found) < len(set(word_effects.items(cue))):
            raise ValueError(f"No match for {cue} in continuous guide")
        cues += [dict(event, time=a, until=b, values=_held(event, word, singers, math.inf))
                 for windows in found.values() for _, a, b, word in windows]
    draft["micCues"] = cues


def follow_guide(draft, lead):
    """A continuous guide can move the lead's words after the initial arrangement."""
    if any("until" in event for event in draft.get("micCues", [])):
        _follow_words(draft, lead)
    cues = draft.get("micCues", [])
    for event in cues:
        if cue := event.pop("guideCue", None):
            at = _at_words(cue, _singers([0], _sheets(lead, draft), None))
            if at is None:
                raise ValueError(f"No match for {cue} in continuous guide")
            event["time"] = max(0., at)
    cues.sort(key=lambda event: event["time"])
