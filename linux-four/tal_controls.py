"""Headless canonical TAL-Vocoder-2 VST3 parameter controls by stable plug-in ID."""
import math
import os
from pathlib import Path
import re
import subprocess
import sys

from dial import Dial


# Desk starting points measured on the Red arp and Blue/Green response mics.
# These are independent return and source levels, not a crossfade.
ROBOT_LEVELS = {1: (73, 24), 2: (71, 26), 3: (74, 23)}
ARP_PATCH = {
    "volume": .471, "carrier volume": .743, "mod volume": .486,
    "pulsevolume": .361, "noisevolume": .229, "harmonics": .211,
    "sawvolume": .578, "sawtune": .457, "sawfinetune": 1., "oscsync": 1.,
    "chorus": 1., "enveloperelease": .35, "esserintensity": .859,
    "vocoderband00": .593, "vocoderband01": .307, "vocoderband02": .55,
    "vocoderband05": .636, "vocoderband07": 1., "vocoderband08": 1.,
    "vocoderband09": 1., "vocoderband10": 1.,
}
RESPONSE_PATCH = {"pulsevolume": .487, "noisevolume": .308, "harmonics": .284, "chorus": .686}


TITLES = {
    "volume": "Output volume", "mod volume": "Modulator input", "carrier volume": "Carrier input",
    "harmonics": "Harmonics", "esserintensity": "Ess intensity",
    "enveloperelease": "Envelope release", "compand": "Compand", "chorus": "Chorus",
    "Bypass": "Bypass (mute return)", "unknown": "Unknown (TAL)",
    "noisevolume": "Noise level", "pulsevolume": "Pulse level", "sawvolume": "Saw level",
    "suboscvolume": "Sub oscillator level", "osctranspose": "Transpose", "suboscoctave": "Sub octave",
    "oscsync": "Oscillator sync", "pulsetune": "Pulse tuning", "sawtune": "Saw tuning",
    "pulsefinetune": "Pulse fine tuning", "sawfinetune": "Saw fine tuning", "polymode": "Voices",
    "_portamento": "Portamento", "tune": "Master tuning", "panic": "Panic",
}
OSCILLATORS = {
    "noisevolume", "pulsevolume", "sawvolume", "suboscvolume", "osctranspose",
    "suboscoctave", "oscsync", "pulsetune", "sawtune", "pulsefinetune", "sawfinetune",
    "polymode", "_portamento", "tune", "panic",
}


class TalControls:
    """Headless canonical TAL VST3 dials for one mic, mirrored inline in AudioChainsView."""

    def __init__(self, audio, lane, saved, save, midi_map=None):
        self.audio, self.lane, self.saved, self.save = audio, lane, saved, save
        self.midi_map = midi_map
        self.instrument = None
        self.instrument_dials = []
        self.params = audio.tal_parameters(lane)
        # The host owns routing. Discard fixed host-owned parameters while keeping
        # every editable parameter on its original VST ID.
        self.fixed = {i for i, p in enumerate(self.params) if p.flags & 2}
        self.sliders = {}
        self.by_name = {}
        for index, param in enumerate(self.params):
            key = str(param.id)
            if index in self.fixed:
                saved.pop(key, None)
            elif key in saved:
                audio.call("tal_set", lane, index, saved[key])
        self.ensure_controls()

    def store(self, index, value):
        param = self.params[index]
        key = str(param.id)
        if abs(value - param.initial) < 1e-6:
            self.saved.pop(key, None)
        else:
            self.saved[key] = value
        self.audio.call("tal_set", self.lane, index, value)
        self.save()

    def value(self, i):
        return self.saved.get(str(self.params[i].id), self.params[i].initial)

    def scale(self, index, title):
        param = self.params[index]

        def display(value):
            if param.name == b"polymode":
                return "Poly" if value >= .5 else "Mono"
            if param.name == b"osctranspose":
                idx = max(0, min(3, int(value * 3 + .5))) if math.isfinite(value) else 0
                return ("−1 oct", "Score", "+1 oct", "+2 oct")[idx]
            raw = self.audio.call("tal_display", self.lane, index, value)
            label = raw.decode(errors="replace") if raw else ""
            if param.steps > 0:
                return label
            if re.fullmatch(r"-?\d+\.\d{7}", label):
                return f"{100 * value:.1f}%"
            return label or f"{100 * value:.1f}%"

        dial = Dial(
            title, 0, 1, self.value(index), param.initial, "",
            step=1 / param.steps if param.steps > 0 else .001, formatter=display,
        )
        dial.set_name(f"mic.{self.lane + 1}.tal.{param.id}")
        dial.midi_discrete = param.steps > 0
        if param.name == b"_portamento":
            dial.set_tooltip_text("Choose Mono under Voices to slide smoothly between notes.")
        dial.connect("value-changed", lambda w: self.store(index, w.get_value()))
        self.sliders[index] = dial
        self.by_name[param.name] = dial
        if self.midi_map is not None:
            self.midi_map.register(dial)
        return dial

    def ensure_controls(self):
        if self.sliders or not self.params:
            return
        for i, param in enumerate(self.params):
            if i in self.fixed:
                continue
            name = param.name.decode(errors="replace")
            if name.startswith("MIDI CC "):
                continue
            if name.startswith("vocoderband") and name[11:].isdigit():
                title = f"Band {int(name[11:]) + 1}"
            else:
                title = TITLES.get(name, name)
            self.scale(i, title)

    def build(self, *_):
        self.ensure_controls()

    def robot_patch(self):
        patch = ARP_PATCH if self.lane == 0 else RESPONSE_PATCH
        return {str(p.id): patch[p.name.decode(errors="replace")]
                for p in self.params if p.name.decode(errors="replace") in patch}

    def restore(self, values):
        if not isinstance(values, dict):
            values = {}
        for i, param in enumerate(self.params):
            key = str(param.id)
            if key in self.saved or key in values:
                self.apply_parameter(i, values.get(key, param.initial))

    def apply_parameter(self, index, value):
        if index in self.fixed:
            return
        if abs(self.value(index) - value) <= 1e-6:
            return
        widget = self.sliders.get(index)
        if widget:
            widget.set_value(value)
        if abs(self.value(index) - value) > 1e-6:
            self.store(index, value)

    def reset(self, *_):
        self.restore({})
        self.save()

    def reset_section(self, synth):
        for i, dial in self.sliders.items():
            if (self.params[i].name.decode() in OSCILLATORS) == synth:
                dial.set_value(dial.default)

    def select_instrument(self, path):
        """A local user selection is the only way to load executable plug-in code."""
        module = instrument_module(path)
        if not self.audio.call("instrument", self.lane, os.fsencode(module) if module else None):
            raise ValueError("Cannot load this instrument. Choose a MIDI VST3 synth with no audio inputs.")
        self.instrument = path
        self.instrument_dials = []
        for i in range(self.audio.call("instrument_count", self.lane)):
            p = self.audio.call("instrument_info", self.lane, i).contents
            if p.flags & 2 or p.name.startswith(b"MIDI CC "):
                continue
            title = p.name.decode(errors="replace")
            dial = Dial(title, 0, 1, p.initial, p.initial, "", step=1/p.steps if p.steps > 0 else .001,
                        formatter=lambda v: f"{v*100:.1f}%")
            dial.connect("value-changed", lambda w, idx=i: self.audio.call(
                "instrument_set", self.lane, idx, w.get_value()))
            self.instrument_dials.append((title, dial))


def instrument_module(path):
    """The library inside a VST3 bundle, or the chosen library itself."""
    if not path or not path.is_dir():
        return path
    folder = path / "Contents/x86_64-linux"
    module = folder / (path.stem + ".so")
    if module.is_file():
        return module
    candidates = list(folder.glob("*.so"))
    if len(candidates) != 1:
        raise ValueError("Choose a Linux x86-64 VST3 instrument bundle.")
    return candidates[0]


PROBE = "import ctypes,os,sys; sys.exit(not ctypes.CDLL(sys.argv[1]).desk_is_instrument(os.fsencode(sys.argv[2])))"
_probed = {}  # One answer for each build of a plug-in.


def is_instrument(engine, path):
    """Whether the engine can play this bundle as a synth. Effects and broken plug-ins are not."""
    try:
        module = instrument_module(path)
        key = engine, module, module.stat().st_mtime_ns
        if key not in _probed:
            _probed[key] = subprocess.run([sys.executable, "-c", PROBE, engine, module], timeout=10,
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
        return _probed[key]
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return False


def installed_instruments(engine):
    """List the synths, loading each plug-in only in a process of its own."""
    roots = (Path.home()/".vst3", Path("/usr/local/lib/vst3"), Path("/usr/lib/vst3"))
    return sorted((path for root in roots for path in root.rglob("*.vst3")
                   if (path/"Contents/x86_64-linux").is_dir() and is_instrument(engine, path)),
                  key=lambda p: p.stem.casefold())
