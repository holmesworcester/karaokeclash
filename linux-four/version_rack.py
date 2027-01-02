"""Non-widget per-version sound and MIDI bank recall for the operator desk."""
from copy import deepcopy

from performance_controls import CONTROLS


def independent(key):
    # Linked keys are derived from per-mic controls, which may differ. A Gate dial belongs to the mic and the
    # room: a song asks for a gate of its own through Desk.set_song_gate.
    return not key.startswith(("mic.all.", "mic.backing.")) and not key.endswith(".gate_db")


def calibrated(key):
    """What mic-defaults.json sets. A song remembers it only where it was changed for that song."""
    return key.endswith(".limiter_db") or ".compressor." in key


class VersionRack:
    """Silent controller that saves and restores per-version sounds and MIDI banks."""

    def __init__(self, desk):
        self.desk = desk
        self.scope = None
        self.active = {}
        self.suspended = set()
        self.robot_mics = ()
        self.cues = None

    def capture(self):
        if self.scope is not None:
            saved = self.desk.session["version_sounds"].setdefault(self.scope, {})
            room = self.desk.session.get("version_room_values", {})
            for key, w in self.active.items():
                if independent(key) and key not in self.suspended:
                    value = w.get_value()
                    if calibrated(key) and value == room.get(key):
                        saved.pop(key, None)
                    else:
                        saved[key] = value
            # An ordinary mic can borrow another song's score. Its live
            # levels belong to that score, not to the playlist recording.
            for lane, (_, room) in self.desk.scored_mics.items():
                saved[f"mic.{lane+1}.vocoder.0"] = room["wet"]
                saved[f"mic.{lane+1}.tal_source_level"] = room["source"]
            for mic in self.robot_mics:
                strip = self.desk.strips[mic - 1]
                song = self.desk.songs.get(strip["lyrics"], {})
                if song.get("builderVersion") == self.scope and song.get("builderRobotDefault"):
                    bank = self.desk.session.setdefault("version_robots", {}).setdefault(self.scope, {})
                    state = bank.setdefault(str(mic), {})
                    if song.get("builderDuetHold") and f"mic.{mic}.midi_hold" not in self.suspended:
                        state["midi_hold"] = strip["midi_hold"]
                    if "robotVoice" not in song:
                        continue
                    if f"mic.{mic}.voice" not in self.suspended:
                        state["voice"] = strip["voice"]
                    if f"mic.{mic}.tal_params" not in self.suspended and self.desk.audio.call("tal_ready", mic - 1):
                        state["params"] = dict(strip["tal_params"])

    @staticmethod
    def _expand_authored(rows, targets, backing_mics):
        authored = {}
        for row in rows:
            key = row["id"]
            if key in targets:
                authored[key] = row
            elif key.startswith("mic.backing."):
                suffix = key[len("mic.backing."):]
                for mic in backing_mics:
                    mk = f"mic.{mic}.{suffix}"
                    if mk in targets:
                        authored[mk] = dict(row, id=mk)
            elif key.startswith("mic.all."):
                suffix = key[len("mic.all."):]
                for mic in (1, 2, 3, 4):
                    mk = f"mic.{mic}.{suffix}"
                    if mk in targets:
                        authored[mk] = dict(row, id=mk)
        return authored

    def select(self, scope=None, rows=(), *, title="", backing_mics=(1, 2, 3), robot_mixes=None):
        d = self.desk
        maps = d.midi_map.maps
        maps.use_version()  # Release any held MIDI notes against their old bank.
        self.capture()
        self.suspended.clear()
        self.robot_mics = ()
        self.cues = None
        for lane, panel in enumerate(d.plugin_panels):
            panel.cue = ""
            d.set_song_gate(lane, -80.)
        targets = {key: maps.controls[key].w for key in CONTROLS if key in maps.controls}
        originals = d.session.pop("version_room_values", {})
        for key, value in originals.items():
            if key in targets and independent(key):
                targets[key].set_value(value)

        self.scope = scope
        self.active = targets
        authored = self._expand_authored(rows, targets, backing_mics)
        if scope is not None:
            baseline = {k: w.get_value() for k, w in targets.items() if independent(k)}
            d.session["version_room_values"] = baseline
            saved = dict(d.session.setdefault("version_sounds", {}).get(scope, {}))
            patches = d.session.get("version_robots", {}).get(scope, {})
            # The score gives the starting mix. Moving a dial changes just
            # this take and survives a reload. TAL has a separate dry send.
            for mic, (wet, source) in (robot_mixes or {}).items():
                wet_key, source_key = f"mic.{mic}.vocoder.0", f"mic.{mic}.tal_source_level"
                song = d.songs.get(d.strips[mic - 1]["lyrics"], {})
                if song.get("robotFallback"):
                    # The native fallback has one blend knob. Don't carry a
                    # muted TAL return over to it or record over the TAL mix.
                    self.suspended.update((wet_key, source_key))
                elif ("robotVoice" in song and str(mic) not in patches and
                      saved.get(wet_key) == 100 and saved.get(source_key, 0) == 0):
                    # Older desks wrote the untouched native blend on every open.
                    saved.pop(wet_key)
                    saved.pop(source_key, None)
                if wet_key in targets:
                    targets[wet_key].set_value(wet)
                if source_key in targets:
                    targets[source_key].set_value(source)
            for key, value in saved.items():
                if key in baseline and key not in authored and key not in self.suspended:
                    targets[key].set_value(value)
            for key, row in authored.items():
                if key.endswith(".gate_db"):
                    d.set_song_gate(int(key.split(".")[1]) - 1, row["value"])
                else:
                    targets[key].set_value(row["value"])
            banks = d.session.setdefault("version_midi", {})
            if scope not in banks:
                eligible = authored or targets
                banks[scope] = {k: deepcopy(v) for k, v in maps.room.items() if k in eligible}
                for key, row in authored.items():
                    if row.get("mapping"):
                        banks[scope][key] = deepcopy(row["mapping"])
            maps.use_version(banks[scope], targets)

        d.midi_map.select(None)
        d.midi_map.start()
        self.robot_mics = tuple(robot_mixes or ())

    def refresh_robots(self, force=False):
        pass
