"""Apply .oke sound cues to the live desk on the recording clock."""
from bisect import bisect_right

from oke_sounds import DIALS, SWITCHES, TAL, VOICES


DIAL_KEYS = {key for key, *_ in DIALS.values()} - {"lead"} | {"values.4"}
SWITCH_KEYS = set(SWITCHES.values()) - {"midi_hold"}


class MicCues:
    """Keep one ordered set of steps per property. Knobs stay live between steps."""

    def __init__(self, desk, events):
        self.desk = desk
        self.tracks = {}
        self.position = {}
        self.times = set()
        self.initial = {}
        for event in events:
            sample = round(event["time"] * 48000)
            self.times.add(sample)
            lane = (event["mic"] or 4) - 1
            values = event["values"]
            panel = desk.tal_panels[lane]
            available = desk.audio.call("tal_ready", lane)
            if values.get("tal.reset") and available:
                defaults = {"tal." + p.name.decode(): p.initial for p in panel.params
                            if p.name.decode() in TAL.values()}
                values = {**defaults, **values}
            for key, value in values.items():
                if key == "tal.reset":
                    continue
                if not available:
                    if key.startswith("tal.") or key == "tal_source_level":
                        continue
                    if key == "voice" and value == VOICES["tal"]:
                        value = VOICES["vocoder"]
                if key == "tal.wet":
                    key = "vocoder.0"
                if key.startswith("tal.") and key[4:].encode() not in panel.by_name:
                    raise ValueError(f"Unavailable TAL parameter {key[4:]}")
                track = self.tracks.setdefault((lane, key), [])
                track.append((sample, value))
        self.times = sorted(self.times)
        self.cursor = 0

    def start(self, rack, lanes, seconds):
        # The rack already restores its dials and the builder restores the
        # voice and robot patch. Extend its room snapshot for the other keys.
        for lane, key in self.tracks:
            room_key = "tal_params" if key.startswith("tal.") else key
            ident = f"mic.{lane+1}.{room_key}"
            rack.suspended.add(ident)
            if ident not in rack.active and room_key not in lanes[lane]:
                lanes[lane][room_key] = self.desk.get_lane_control(lane, room_key)
            self.initial.setdefault((lane, key), self.desk.get_lane_control(lane, key))
        self.apply(seconds)

    def replace(self, rack, lanes, seconds):
        """Release deleted automation and keep knobs untouched by this edit."""
        previous = rack.cues
        changed = set()
        if previous:
            for target, value in previous.initial.items():
                lane, key = target
                room_key = "tal_params" if key.startswith("tal.") else key
                rack.suspended.discard(f"mic.{lane+1}.{room_key}")
                if target not in self.tracks:
                    self.desk.set_lane_control(lane, key, value)
                    if key in SWITCH_KEYS or key in ("gate_db", "limiter_db", "reverb", "tal.polymode",
                                                     "tal.oscsync", "tal.osctranspose"):
                        changed.add(lane)
                else:
                    self.initial[target] = value
                    if self.tracks[target] == previous.tracks[target]:
                        self.position[target] = previous.position.get(target, 0)
                    else:
                        self.position[target] = -1
        rack.cues = self if self.tracks else None
        self.cursor = -1
        self.start(rack, lanes, seconds)
        if changed and hasattr(self.desk, "chains_view"):
            for lane in changed:
                self.desk.chains_view.mic_chains[lane].rebuild()

    def apply(self, seconds):
        sample = round(seconds * 48000)
        cursor = bisect_right(self.times, sample)
        if cursor == self.cursor:
            return
        self.cursor = cursor
        changed = set()
        for target, steps in self.tracks.items():
            index = bisect_right(steps, sample, key=lambda step: step[0])
            if index == self.position.get(target, 0):
                continue
            self.position[target] = index
            value = steps[index-1][1] if index else self.initial[target]
            lane, key = target
            self.desk.set_lane_control(lane, key, value)
            if key in SWITCH_KEYS or key in ("gate_db", "limiter_db", "reverb", "tal.polymode",
                                              "tal.oscsync", "tal.osctranspose"):
                changed.add(lane)
        # The inline power buttons and discrete selectors are mirrors.
        if hasattr(self.desk, "chains_view"):
            for lane in changed:
                self.desk.chains_view.mic_chains[lane].rebuild()
