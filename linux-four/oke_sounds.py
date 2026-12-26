"""Mic settings in .oke. Resolve names and units without opening GTK or a plug-in."""
import math
from pathlib import Path
import re

from lyric_censor import match_token
from performance_controls import (CHORD_DIALS, CHORD_SOUNDS, COMP, CONTROLS, DYNAMICS,
                                  VOCODER_PARAMS, VOCODER_PRESETS)
from song_voice_presets import VOICE_IDS
from song_builder_audio import saved_lead_words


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
    "tal.source": "tal_source_level", "tal.wet": "vocoder.0",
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
DELAY_TIMES = ("1/32", "1/16", "1/8", "1/8.", "1/4", "1/2")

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
VOICES = {"dry": 0, "autotune": 0, "autoharmony": 0, "vocoder": 1, "hold": -1, "tal": -3,
          "chord": -6, "chord.tunelet": -2, "chord.chorale": -4, "pitch": -5, **VOICE_IDS}
CARRIERS = {VOICES[k] for k in ("vocoder", "hold", "tal", "chord", "chord.tunelet", "chord.chorale")}
MIC_KEYS = set(DIALS) | set(SWITCHES) | {
    "sound", "voice", "autoharmony", "autotune", "engine", "chord.sound", "vocoder.preset", "delay.time",
}


def number(text, unit, low, high):
    match = re.fullmatch(r"([+-]?(?:\d+(?:\.\d+)?|\.\d+))\s*" + re.escape(unit), text)
    if match and math.isfinite(value := float(match[1])) and low <= value <= high:
        return value
    raise ValueError(f"expected {low}{unit} to {high}{unit}")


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


def assignment(key, value):
    if key in SWITCHES:
        return {SWITCHES[key]: choice(value, ("on", "off")) == "on"}
    if key in DIALS:
        widget, unit, lo, hi = DIALS[key]
        if value == "off" and key in OFF:
            return {widget: OFF[key]}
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
    raise ValueError("unknown mic setting")


def read_value(key, value, line):
    try:
        return assignment(key, value)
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
    return sounds


def part_settings(lines, start, sounds, mics, *, named=False):
    """Collect settings belonging to this part. Let the caller parse musical instructions."""
    groups = []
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
        nested = raw.startswith("    ")
        if not nested:
            cue, line = "start", start
        m = re.fullmatch(r"  (?:  )?(?:([A-D])\.)?([\w.\[\]]+) = (.+)", raw)
        if not m:
            if nested and cue != "start":
                raise ValueError(f"Line {i+1}: Expected a mic setting")
            continue
        singer, key, value = m.groups()
        if not nested and not singer:
            # Leave carrier, fit, stem levels and legacy quoted presets to their original parser.
            if key not in MIC_KEYS and not key.startswith("tal."):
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
            values = read_value(key, value, i+1)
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
        if not group:
            raise ValueError(f"Line {line}: Empty sound cue")
        targets = {}
        for mic in mics:
            values = {**group.get(None, {}), **group.get("ABCD"[mic], {})}
            if values:
                targets[str(mic)] = values
        settings.append(dict(cue=cue, line=line, targets=targets))
    return settings


def normalized(value):
    return "".join(re.findall(r"\w+", value.casefold()))


def _at_words(cue, words):
    when, phrase, occurrence = re.fullmatch(r'(at|after) "([^"]+)"(?: #(\d+))?', cue).groups()
    text = [match_token(w["text"]) for w in words]
    wanted = [match_token(word) for word in phrase.split()]
    if not wanted or not all(wanted):
        return None
    remaining = int(occurrence or 1)
    for i in range(len(text)-len(wanted)+1):
        if text[i:i+len(wanted)] == wanted:
            remaining -= 1
            if remaining == 0:
                return words[i]["start"] if when == "at" else words[i+len(wanted)-1]["end"]
    return None


def timeline(lead, draft, score, blocks):
    """Resolve cues on the performed recording clock, independently of display advance."""
    bars = lead["bars"]
    full = [(0, len(bars)-1, None)]
    levels = draft["okeLevels"]
    for row in [levels, *levels.get("singers", [])]:
        if settings := row.pop("micSettings", None):
            blocks.append((settings, [row.get("mic", 0)], full))
    if not blocks:
        return []
    sheets = {0: saved_lead_words(lead)}
    for mic, sheet in zip(draft.get("leadMics", [])[1:], lead.get("otherLeads", [])):
        sheets[mic] = sheet["words"]
    choices = {option["mic"] for option in draft.get("chantOptions", [])}
    events = []
    first = {}
    for part in draft["parts"]:
        mic = part["mic"]
        first[mic] = min(first.get(mic, part["startBar"]), part["startBar"])
    for settings, mics, spans in blocks:
        for group in settings:
            cue = group["cue"]
            found = False
            for a, b, pickup in spans:
                entry = max(0., bars[a]+pickup) if pickup is not None else 0.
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
                    words = sheets.get(mics[0])
                    if words is None:
                        words = [w for w in score["words"] if w["mic"] in mics
                                 and entry <= w["start"] < bars[b]]
                    t = _at_words(cue, words)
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
    return sorted(events, key=lambda event: event["time"])


def follow_guide(draft, lead):
    """A continuous guide can move the lead's words after the initial arrangement."""
    cues = draft.get("micCues", [])
    for event in cues:
        if cue := event.pop("guideCue", None):
            at = _at_words(cue, lead["leadWords"])
            if at is None:
                raise ValueError(f"No match for {cue} in continuous guide")
            event["time"] = max(0., at)
    cues.sort(key=lambda event: event["time"])
