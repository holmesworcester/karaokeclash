"""Voice plug-ins. Any VST3 effect on this machine, Windows ones too, each in a process of its own.

The engine never waits for one. A mic whose plug-in stalls or stops goes dry, and the desk starts it again."""
import ctypes
import math
import os
from pathlib import Path
import re
import time

from dial import Dial


PLUGIN_VOICE = -7
MIDI_CHOIR = "Auto-Tune · Force MIDI × "
STARTING, READY, STOPPED = 1, 2, 3
RESTARTS = 3  # In a minute. One that keeps stopping stays off.


def bridge():
    """Where Wine, yabridge and the Windows plug-ins are."""
    if folder := os.environ.get("KARAOKE_BRIDGE"):
        return Path(folder)
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home()/".config")/"karaokeclash/bridge"
    return Path(config.read_text(encoding="utf-8").strip()) if config.is_file() else None


def installed():
    """Name every plug-in without running any. A native build comes before a Windows one."""
    linux = [Path.home()/".vst3", Path("/usr/local/lib/vst3"), Path("/usr/lib/vst3")]
    linux += [Path(p) for p in os.environ.get("VST3_PATH", "").split(":") if p]
    found = {}
    for root in linux:
        for path in sorted(root.rglob("*.vst3")):
            if (path/"Contents/x86_64-linux").is_dir():
                found.setdefault(path.stem, path)
    if (home := bridge()) and (home/"xdg/yabridge").is_dir():
        # Old plug-ins are one file. Newer ones are a folder with that file inside.
        windows = home/"prefix/drive_c/Program Files/Common Files/VST3"
        for path in sorted(windows.rglob("*.vst3")):
            if (path/"Contents/x86_64-win").is_dir() or (path.is_file() and "Contents" not in path.parts):
                found.setdefault(path.stem, path)
    return dict(sorted(found.items(), key=lambda row: row[0].casefold()))


def is_windows(path):
    return not (path/"Contents/x86_64-linux").is_dir()


def slug(name):
    """A plug-in's own name for a control, as .oke writes it. LPC Order is lpc_order and Allow C# is allow_c_sharp."""
    name = re.sub(r"\b([A-G])#", r"\1 sharp", name)
    return re.sub(r"[^a-z0-9]+", "_", name.casefold()).strip("_") or "control"


class PluginControls:
    """The plug-in on one mic, with a dial for each of its own parameters."""

    def __init__(self, desk, lane):
        self.desk, self.lane = desk, lane
        self.name = self.cue = ""  # The one loaded, and the one the arrangement asks for.
        self.score = None  # Ordinary playlist scores have no .oke cues.
        self.message = ""
        self.params, self.dials, self.by_slug = [], [], {}
        self.stops = []
        self.phase = "off"  # Then starting, live, or waiting to start again.

    @property
    def strip(self):
        return self.desk.strips[self.lane]

    @property
    def saved(self):
        return self.strip["plugin_params"].setdefault(self.name, {})

    @property
    def notice(self):
        """For the status line, while a song or the mic wants this plug-in."""
        return self.message if self.cue or self.score or self.strip["voice"] == PLUGIN_VOICE else ""

    def follow_score(self, anchor, slot, count):
        """Use the currently selected MIDI track without changing the saved room or song voice."""
        score = (anchor, slot, count) if count else None
        if self.score == score:
            return
        self.score = score
        if score:
            # desk_export_notes writes start, end, pitch, lead, pan and velocity.
            notes = ((ctypes.c_int * 6) * count)()
            size = self.desk.audio.call("export_notes", anchor.encode(), slot,
                                        ctypes.cast(notes, ctypes.POINTER(ctypes.c_int)), count)
            self.select(MIDI_CHOIR + str(polyphony(notes[:min(count, size)])))

    def call(self, name, *args):
        return self.desk.audio.call("plugin" + name, self.lane, *args)

    def select(self, name):
        if name == self.name and not (name.startswith(MIDI_CHOIR) and self.phase == "off"):
            return
        for dial in self.dials:
            if dial:
                dial.destroy()  # MIDI mapping keeps the assignment for next time.
        self.params, self.dials, self.by_slug = [], [], {}
        self.name, self.stops = name, []
        self.start()

    def start(self):
        path = antares_path() if self.name.startswith(MIDI_CHOIR) else installed().get(self.name)
        if path and self.name.startswith(MIDI_CHOIR):
            path = f"midi-choir:{self.name.split()[-1]}:{path}"
        if path and self.call("", os.fsencode(path), int(self.desk.offline)):
            self.phase = "starting"
            self.show(f"Starting {self.name}")
        else:
            self.call("", None, 0)
            self.phase = "off"
            self.show(f"{self.name} is not installed" if self.name else "")

    def poll(self):
        """Run with the desk's tick. Finish a start, or notice a stop and begin again."""
        if self.name.startswith(MIDI_CHOIR) and not (self.cue or self.score or self.desk.preparing_version):
            self.select("")
        wanted = self.cue or self.strip["plugin"]
        if wanted != self.name and wanted and self.strip["voice"] == PLUGIN_VOICE:
            self.select(wanted)
        if self.phase == "waiting":
            if time.monotonic() >= self.stops[-1] + .5:
                self.start()
        elif self.phase != "off":
            state = self.call("_state")
            if state == STOPPED:
                self.stopped()
            elif state == READY and self.phase == "starting":
                self.open()

    def stopped(self):
        now = time.monotonic()
        self.stops = [t for t in self.stops if now - t < 60] + [now]
        if self.phase == "live" and len(self.stops) <= RESTARTS:
            self.phase = "waiting"
            self.show(f"{self.name} stopped. Starting it again")
        else:
            why = self.call("_message").decode(errors="replace")
            self.phase = "off"
            self.show(f"{self.name} did not start" + (f": {why}" if why else ""))

    def open(self):
        if not self.dials:
            for i in range(self.call("_count")):
                info = self.call("_info", i).contents
                self.params.append(type(info).from_buffer_copy(info))
            # A continuous read-only parameter is a meter; discrete ones (like Auto-Tune's Classic/Modern Algorithm) are mode switches.
            self.dials = [None if (p.flags & 2) and p.steps == 0 else self.dial(i, p) for i, p in enumerate(self.params)]
        for i, dial in enumerate(self.dials):
            if dial:
                self.call("_set", i, dial.get_value())
        self.call("_play")
        self.phase = "live"
        self.show("")

    def show(self, message):
        self.message = message
        if hasattr(self.desk, "chains_view"):
            self.desk.chains_view.mic_chains[self.lane].rebuild()

    def dial(self, index, param):
        title = param.name.decode(errors="replace")
        key = base = slug(title)
        count = 1
        while key in self.by_slug or key in ("source", "reset"):  # plugin.source is the dry mic.
            count += 1
            key = f"{base}_{count}"
        self.by_slug[key] = index

        shown = [None, ""]

        def display(value):
            """The plug-in's own words for a setting. Ask once for each move."""
            if shown[0] != value:
                text = self.call("_display", index, value).decode(errors="replace")
                if not text:
                    return f"{100 * value:.1f}%"
                shown[:] = value, re.sub(r"(\.\d\d)\d+", r"\1", text)  # Some show seven decimals.
            return shown[1]
        value = self.saved.get(str(param.id), param.initial)
        dial = Dial(title, 0, 1, value, param.initial, "", step=1 / param.steps if param.steps > 0 else .001,
                    formatter=display)
        dial.midi_discrete = param.steps > 0
        dial.set_name(f"mic.{self.lane + 1}.plugin.{slug(self.name)}.{key}")
        dial.connect("value-changed", lambda w: self.store(index, w.get_value()))
        self.desk.midi_map.register(dial)
        return dial

    def store(self, index, value):
        param = self.params[index]
        if abs(value - param.initial) < 1e-6:
            self.saved.pop(str(param.id), None)
        else:
            self.saved[str(param.id)] = value
        self.call("_set", index, value)
        self.desk.save()

    def snapshot(self):
        return {name: dict(values) for name, values in self.strip["plugin_params"].items()}

    def restore(self, before):
        """Put back the room's own settings after an arrangement."""
        self.cue = ""
        values = before.get(self.name, {})
        for param, dial in zip(self.params, self.dials):
            if dial:
                dial.set_value(values.get(str(param.id), param.initial))
        self.strip["plugin_params"] = {name: dict(values) for name, values in before.items()}

    def settings(self, values):
        """Turn an arrangement's names into this plug-in's own controls."""
        if values.get("plugin.reset"):
            yield from ((f"plugin.{i}", p.initial) for i, p in enumerate(self.params) if self.dials[i])
        for key, value in values.items():
            if not key.startswith("plugin.") or key == "plugin.reset":
                continue
            index = self.by_slug.get(key[7:])
            if index is None:
                raise ValueError(f"{self.name} has no {key[7:]}. It has {', '.join(self.by_slug)}")
            if isinstance(value, str):
                found = self.call("_value", index, value.encode())
                if found < 0:
                    raise ValueError(f'{self.name} has no "{value}" for {key[7:]}')
                value = found
            yield f"plugin.{index}", value


def wanted(events):
    """The plug-in each mic needs for a list of cues."""
    names = {}
    for event in events:
        if name := event.get("values", {}).get("plugin"):  # A crowd's chant has no values.
            names[(event["mic"] or 4) - 1] = name
    return names


def ready(desk, events):
    """Start what the cues need. False while one is still starting."""
    names = wanted(events)
    panels = [desk.plugin_panels[lane] for lane in names]
    for lane, name in names.items():
        desk.plugin_panels[lane].cue = name
        desk.plugin_panels[lane].select(name)
        desk.plugin_panels[lane].poll()
    for panel in panels:
        if panel.name.startswith(MIDI_CHOIR) and panel.phase not in ("live", "starting"):
            raise ValueError(panel.message or "Auto-Tune unavailable")
    return not any(panel.phase == "starting" for panel in panels)


def polyphony(notes):
    """Count overlapping distinct pitches. Two instruments in unison share one voice."""
    from collections import Counter
    held = Counter()
    peak = 1
    for _, delta, key in sorted((time, delta, pitch) for start, end, pitch, *_ in notes if end > start
                                for time, delta in ((start, 1), (end, -1))):
        held[key] += delta
        if held[key] == 0:
            del held[key]
        peak = max(peak, len(held))
    return peak


def antares_path():
    candidates = []
    for name, path in installed().items():
        key = slug(name).replace("_", "")
        if is_windows(path) and re.fullmatch(r"autotune(advanced|pro)(x|[0-9]+)?", key):
            candidates.append(("advanced" in key, name, path))
    return max(candidates)[2] if candidates else None


def performance_cues(desk, songs, events):
    """Adapt a copy at playback, including implicit robot parts from older songs."""
    if not getattr(desk, "force_midi", False):
        return events
    from oke_sounds import VOICES
    carriers = {VOICES[k] for k in ("tal", "vocoder", "hold", "talkbox")}
    explicit = {e["mic"] or 4 for e in events if "voice" in e.get("values", {}) and "until" not in e}
    defaults = [dict(mic=s["builderMic"], time=0., values={"voice": VOICES["vocoder"]})
                for s in songs.values() if not s["builderLead"] and s["builderMic"] not in explicit
                and s.get("builderNotes") and not s.get("builderMicVoice")]
    result = []
    existing = wanted(events)
    scores = {s["builderMic"]: s.get("builderNotes", ()) for s in songs.values()}
    names = {}
    for event in [*defaults, *events]:
        values = event.get("values", {})
        if values.get("voice") in carriers:
            if (event["mic"] or 4) - 1 in existing:
                raise ValueError("Force MIDI needs a free plug-in slot on this mic")
            settings = {k: v for k, v in values.items() if not k.startswith("tal.")}
            mic = event["mic"] or 4
            if mic not in names:
                names[mic] = MIDI_CHOIR + str(polyphony(scores.get(mic, ())))
            settings.update(voice=PLUGIN_VOICE, plugin=names[mic], tal_source_level=0., vocal_mode="off")
            event = dict(event, values=settings)
        result.append(event)
    return result
