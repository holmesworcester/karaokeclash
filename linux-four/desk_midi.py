"""Hardware MIDI input and desk mappings. All control writes run on the GTK thread."""
from collections.abc import MutableMapping
import ctypes as C
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import math


class Packet(C.Structure):
    _fields_ = [("when", C.c_uint64), ("cycle_end", C.c_uint64), ("received", C.c_uint64),
                ("data", C.c_ubyte * 3)]


class MidiInput:
    """Receive from each JACK output independently, including PipeWire's ALSA MIDI bridge."""
    def __init__(self, lib):
        self.lib = lib
        for name, result, args in (
            ("open", C.c_void_p, []), ("close", None, [C.c_void_p]),
            ("scan", C.c_int, [C.c_void_p]), ("source", C.c_char_p, [C.c_void_p, C.c_int]),
            ("read", C.c_int, [C.c_void_p, C.c_char_p, C.POINTER(Packet), C.c_int]),
            ("now", C.c_uint64, []),
        ):
            function = getattr(lib, "desk_midi_" + name)
            function.argtypes, function.restype = args, result
        self.handle = None
        self.sources = {}
        self.buffer = (Packet * 4096)()
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="MIDI discovery")
        self.scan_job = None
        self.pending = []

    def close(self):
        handle, job = self.handle, self.scan_job
        def retire():
            opened = job.result()[0] if job else handle
            if opened:
                self.lib.desk_midi_close(opened)
        if handle or job:
            self.worker.submit(retire)
        self.handle = self.scan_job = None
        self.sources.clear()
        self.pending.clear()

    def shutdown(self):
        self.close()
        self.worker.shutdown(wait=True)

    def probe(self, handle):
        handle = handle or self.lib.desk_midi_open()
        count = self.lib.desk_midi_scan(handle) if handle else -1
        if count < 0:
            return handle, None
        ports = [p for i in range(count) if (p := self.lib.desk_midi_source(handle, i))]
        return handle, {p.decode(errors="replace"): p for p in ports}

    def scan(self):
        if self.scan_job is None:
            self.scan_job = self.worker.submit(self.probe, self.handle)

    def collect_scan(self):
        if self.scan_job and self.scan_job.done():
            job = self.scan_job
            self.scan_job = None
            try:
                self.handle, sources = job.result()
            except Exception:
                self.close()
                return
            if sources is None:
                self.close()
            else:
                self.sources = sources

    def read(self):
        cutoff = self.lib.desk_midi_now() if len(self.sources) > 1 else None
        lost = set()
        for name, port in self.sources.items():
            n = self.lib.desk_midi_read(self.handle, port, self.buffer, len(self.buffer))
            if n < 0:
                lost.add(name)
            for i in range(n):
                pkt = self.buffer[i]
                event = decode(name, *pkt.data)
                if event:
                    self.pending.append((pkt.when, pkt.cycle_end, pkt.received, event))
        # Separate JACK clients can run in either order within one period. Wait
        # for that period to finish before delivering events from multiple ports.
        events, waiting = [], []
        for packet in sorted(self.pending, key=lambda p: p[0]):
            _, end, received, event = packet
            if event.source[0] in lost or event.source[0] not in self.sources:
                continue
            if cutoff is not None and end > cutoff:
                waiting.append(packet)
            else:
                events.append((received, event))
        self.pending = waiting
        return events, lost


@dataclass(frozen=True)
class Event:
    source: tuple
    value: int

    @property
    def kind(self):
        return self.source[2]


def decode(device, status, a, b):
    kind, ch = status >> 4, (status & 15) + 1
    if kind in (8, 9):
        return Event((device, ch, "note", a), b if kind == 9 else 0)
    if kind == 11:
        return Event((device, ch, "cc", a), b)
    if kind == 14:
        return Event((device, ch, "bend", 0), a + (b << 7))


MODES = {
    "cc": {"absolute": "Absolute", "twos": "Relative · two’s complement",
           "offset": "Relative · binary offset", "sign": "Relative · sign/magnitude"},
    "note": {"toggle": "Toggle", "momentary": "Momentary"},
    "bend": {"absolute": "Absolute"},
}


def source_label(source, short=False):
    device, ch, kind, number = source
    name = {"cc": f"CC {number}", "note": f"Note {number}", "bend": "Bend"}[kind]
    if kind == "cc" and number == 1 and not short:
        name += " (mod wheel)"
    return f"{ch}·{name}" if short else f"{device} · Ch {ch} · {name}"


def valid(mapping):
    try:
        device, ch, kind, number = mapping["source"]
        return (isinstance(device, str) and bool(device) and type(ch) is int and 1 <= ch <= 16
                and kind in MODES and mapping["mode"] in MODES[kind]
                and type(number) is int and 0 <= number <= 127
                and all(0 <= mapping[k] <= 1 for k in ("min", "max")))
    except (KeyError, TypeError, ValueError):
        return False


class ScopedBindings(MutableMapping):
    """Route edits to the active version or to the room's persistent controls."""
    def __init__(self, room, local, keys):
        self.room, self.local, self.keys_in_version = room, local, keys

    def bank(self, key):
        return self.local if key in self.keys_in_version else self.room

    def __getitem__(self, key):
        return self.bank(key)[key]

    def __setitem__(self, key, value):
        self.bank(key)[key] = value

    def __delitem__(self, key):
        del self.bank(key)[key]

    def __iter__(self):
        return iter((self.room.keys() - self.keys_in_version) | (self.local.keys() & self.keys_in_version))

    def __len__(self):
        return sum(1 for _ in self)


class Mappings:
    def __init__(self, session, save):
        entries = session.get("midi_mappings")
        self.entries = session["midi_mappings"] = {
            k: v for k, v in entries.items() if valid(v)
        } if isinstance(entries, dict) else {}
        # The former transport shortcuts controlled the fourth microphone.
        for old, current in (("desk.lead_vocal_mode", "mic.4.vocal_mode"), ("desk.harmony_mix", "mic.4.harmony_mix")):
            if old in self.entries:
                self.entries.setdefault(current, self.entries.pop(old))
        self.save = save
        self.room = self.entries
        self.version_keys = set()
        self.controls = {}
        self.ramps = {}
        self.held = set()
        self.learning = False
        self.armed = None

    def use_version(self, bindings=None, keys=()):
        self.mode(self.learning)
        self.version_keys = set(keys)
        self.entries = (ScopedBindings(self.room, bindings, self.version_keys)
                        if bindings is not None else self.room)

    def mode(self, enabled):
        for key in list(self.held):
            self.release(key)
        self.ramps.clear()
        self.armed = None
        self.learning = enabled

    def release(self, key):
        if key in self.held:
            self.held.remove(key)
            entry, control = self.entries.get(key), self.controls.get(key)
            if entry and control and entry["mode"] == "momentary":
                control.write(entry["min"])

    def disconnect(self, name):
        for key in list(self.held):
            entry = self.entries.get(key)
            if not entry or entry["source"][0] in (name, "*"):
                self.release(key)

    def clear(self, key):
        self.release(key)
        self.ramps.pop(key, None)
        if self.entries.pop(key, None):
            self.save()

    def event(self, event, now):
        if self.learning:
            if self.armed and (event.kind != "note" or event.value):
                key, self.armed = self.armed, None
                self.entries[key] = dict(source=list(event.source), mode=next(iter(MODES[event.kind])),
                                         min=0., max=1.)
                self.save()
                return key
            return
        if event.kind == "cc" and event.source[3] in (120, 123, 124, 125, 126, 127):
            for key in list(self.held):
                entry = self.entries.get(key)
                if not entry:
                    self.held.discard(key)
                    continue
                source = entry["source"]
                if source[0] in ("*", event.source[0]) and source[1:3] == [event.source[1], "note"]:
                    self.release(key)
        def matches(entry):
            device, *address = entry["source"]
            return device in ("*", event.source[0]) and tuple(address) == event.source[1:]
        snapshot = list(self.entries.items())
        version_match = any(key in self.entries and matches(self.entries[key]) for key in self.version_keys)
        for key, entry in snapshot:
            if (key not in self.entries or not matches(entry) or key not in self.controls
                    or (version_match and key not in self.version_keys)):
                continue
            c = self.controls[key]
            if not c.available():
                self.release(key)
                continue
            lo, hi, mode = entry["min"], entry["max"], entry["mode"]
            raw = event.value
            if event.kind == "note":
                if not raw:
                    self.release(key)
                elif key not in self.held:
                    self.held.add(key)
                    target = (lo if mode == "toggle" and abs(c.read()-hi) < abs(c.read()-lo) else hi)
                    if c.action:
                        c.trigger()
                    else:
                        c.write(target)
            else:
                if mode == "absolute":
                    target = lo + (hi-lo) * raw / (16383 if event.kind == "bend" else 127)
                else:
                    delta = (raw - 64 if mode == "offset" else
                             -(raw & 63) if mode == "sign" and raw >= 64 else
                             raw - 128 if mode == "twos" and raw >= 64 else raw)
                    if c.action:
                        if delta*(hi-lo) > 0:
                            c.trigger()
                        continue
                    current = self.ramps[key][1] if key in self.ramps else c.read()
                    step = max(c.increment(), abs(hi-lo)/127)
                    target = min(max(lo, hi), max(min(lo, hi), current + math.copysign(step, hi-lo)*delta))
                if c.action:
                    if target >= .5 and key not in self.held:
                        self.held.add(key)
                        c.trigger()
                    elif target < .5:
                        self.release(key)
                elif c.smooth:
                    self.ramps[key] = (c.read(), target, now)
                else:
                    c.write(target)

    def advance(self, now):
        # Interpolate from the current position. Retargeting a moving fader
        # never jumps back to the previous message or queues obsolete values.
        for key, (origin, target, start) in list(self.ramps.items()):
            c = self.controls.get(key)
            fraction = min(1., max(0., (now-start)/.024))
            if c and c.available():
                c.write(origin + fraction*(target-origin))
            if fraction == 1. or not c or not c.available():
                self.ramps.pop(key, None)
