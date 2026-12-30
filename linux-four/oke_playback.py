"""Apply .oke sound cues to the live desk on the recording clock."""
from bisect import bisect_right

from oke_sounds import DIALS, SWITCHES, TAL, VOICES
from performance_controls import MIC_EFFECTS, REAL_VOCODER, TALK_BOX
from plugin_controls import PLUGIN_VOICE, wanted
import stage_effects
import word_effects


DIAL_KEYS = {key for key, *_ in DIALS.values()} - {"lead"} | {"values.4"}
SWITCH_KEYS = set(SWITCHES.values()) - {"midi_hold"}
# The inline power buttons and discrete selectors mirror these.
MIRRORED = SWITCH_KEYS | {"gate_db", "limiter_db", "reverb", "tal.polymode", "tal.oscsync", "tal.osctranspose",
                          "drums.enabled", "drums.kit", "backing.muted"}
MIRRORED |= {key for key, *_ in (*MIC_EFFECTS, *TALK_BOX, *REAL_VOCODER)} | {"realvoc_stems"}


def room_key(key):
    """A plug-in's own controls are saved for the room together."""
    return "tal_params" if key.startswith("tal.") else "plugin_params" if key.startswith("plugin.") else key


class MicCues:
    """Keep one ordered set of steps per property. Knobs stay live between steps."""

    def __init__(self, desk, events):
        self.desk = desk
        self.tracks = {}
        self.position = {}
        self.times = set()
        self.initial = {}
        self.crowd = []
        self.plugins = wanted(events)
        words, looks = {}, {}
        for event in events:
            if "crowd" in event:
                self.crowd.append(event["crowd"])
                continue
            lane = (event["mic"] or 4) - 1
            if "until" in event:
                heard, seen = stage_effects.split(event["values"])
                if heard:
                    words.setdefault(lane, []).append(dict(event, values=dict(self.settings(lane, heard))))
                if seen:
                    looks.setdefault(lane, []).append(dict(event, values=seen))
                continue
            sample = round(event["time"] * 48000)
            self.times.add(sample)
            for key, value in self.settings(lane, event["values"]):
                track = self.tracks.setdefault((lane, key), [])
                track.append((sample, value))
        # The audio thread holds these itself. They never move a knob.
        self.words = {lane: word_effects.flatten(rows) for lane, rows in words.items()}
        self.looks = {lane: word_effects.flatten(rows) for lane, rows in looks.items()}
        self.times = sorted(self.times)
        self.cursor = 0

    def __bool__(self):
        return bool(self.tracks or self.words or self.looks or self.crowd)

    def settings(self, lane, values):
        """Name the desk's own controls for one mic, with or without its plug-ins."""
        plugin = self.desk.plugin_panels[lane]
        if plugin.dials:
            yield from plugin.settings(values)
        panel = self.desk.tal_panels[lane]
        available = self.desk.audio.call("tal_ready", lane)
        if values.get("tal.reset") and available:
            defaults = {"tal." + p.name.decode(): p.initial for p in panel.params
                        if p.name.decode() in TAL.values()}
            values = {**defaults, **values}
        for key, value in values.items():
            if key in ("tal.reset", "compressor.max_lift"):
                continue
            if not available:
                if key.startswith("tal.") or key == "tal_source_level":
                    continue
                if key == "voice" and value == VOICES["tal"]:
                    value = VOICES["vocoder"]
            if key == "tal.wet":
                key = "vocoder.0"
            if key == "voice" and value == PLUGIN_VOICE and plugin.phase != "live":
                value = VOICES["dry"]
            if key == "plugin" or key.startswith("plugin."):
                continue
            if key.startswith("tal.") and key[4:].encode() not in panel.by_name:
                raise ValueError(f"Unavailable TAL parameter {key[4:]}")
            yield key, value

    def start(self, rack, lanes, seconds):
        # The rack already restores its dials and the builder restores the
        # voice and robot patch. Extend its room snapshot for the other keys.
        for lane, panel in enumerate(self.desk.plugin_panels):
            panel.cue = self.plugins.get(lane, "")
        for lane, key in self.tracks:
            saved = room_key(key)
            ident = f"mic.{lane+1}.{saved}"
            rack.suspended.add(ident)
            if ident not in rack.active and saved not in lanes[lane]:
                lanes[lane][saved] = self.desk.get_lane_control(lane, saved)
            self.initial.setdefault((lane, key), self.desk.get_lane_control(lane, key))
        self.apply(seconds)

    def replace(self, rack, lanes, seconds):
        """Release deleted automation and keep knobs untouched by this edit."""
        previous = rack.cues
        changed = set()
        backing_changed = False
        if previous:
            for target, value in previous.initial.items():
                lane, key = target
                rack.suspended.discard(f"mic.{lane+1}.{room_key(key)}")
                if key.startswith("plugin.") and self.plugins != previous.plugins:
                    continue  # Its number means another control now. The room's values go back together.
                if target not in self.tracks:
                    self.desk.set_lane_control(lane, key, value)
                    if key.startswith(("drums.", "backing.")) and (key in MIRRORED or key.startswith("backing.")):
                        backing_changed = True
                    elif key in MIRRORED:
                        changed.add(lane)
                else:
                    self.initial[target] = value
                    if self.tracks[target] == previous.tracks[target]:
                        self.position[target] = previous.position.get(target, 0)
                    else:
                        self.position[target] = -1
        rack.cues = self if self else None
        self.cursor = -1
        self.start(rack, lanes, seconds)
        if hasattr(self.desk, "chains_view"):
            if backing_changed:
                self.desk.chains_view.backing_chain.rebuild()
            for lane in changed:
                self.desk.chains_view.mic_chains[lane].rebuild()

    def apply(self, seconds):
        sample = round(seconds * 48000)
        cursor = bisect_right(self.times, sample)
        if cursor == self.cursor:
            return
        self.cursor = cursor
        changed = set()
        backing_changed = False
        for target, steps in self.tracks.items():
            index = bisect_right(steps, sample, key=lambda step: step[0])
            if index == self.position.get(target, 0):
                continue
            self.position[target] = index
            value = steps[index-1][1] if index else self.initial[target]
            lane, key = target
            if value is None:  # A two-player handoff releases the previous part's knob.
                value = self.initial[target]
            if key.startswith("plugin.") and self.desk.plugin_panels[lane].name != self.plugins.get(lane):
                continue  # The next take's plug-in is already loading.
            self.desk.set_lane_control(lane, key, value)
            if key.startswith(("drums.", "backing.")) and key in MIRRORED:
                backing_changed = True
            elif key in MIRRORED:
                changed.add(lane)
        if hasattr(self.desk, "chains_view"):
            if backing_changed:
                self.desk.chains_view.backing_chain.rebuild()
            for lane in changed:
                self.desk.chains_view.mic_chains[lane].rebuild()
