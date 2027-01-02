"""Record what is sung. With recording on, every play becomes a take in a folder of its own.

Each mic is saved as it arrives, before the gate and every effect, beside the mix the room heard.
All files in a take start on the same sample. A take ends when the song stops or jumps elsewhere.

With mics armed, only those are saved. Each play to pause is a recording of its own, kept whole.
Arming or releasing a mic mid-song starts another take that `continues` the one before, so a recording can span several.
`parts.json` beside the takes lists the ones each mic plays back, oldest first. overdub.py plays them.
"""
import ctypes as C
from datetime import datetime
import json
import threading
import time
import wave

import numpy as np

from audience import MIC_NAMES
from audio import FP
import karaoke_files

RATE, CHANNELS, ROOM = 48000, 6, 48000
NAMES = (*MIC_NAMES, "Mix")
SILENT = 1e-4  # -80 dBFS. A jack with nothing plugged in stays under this.
SHORTEST = 1.  # A shorter take is a slip on the play button.
BEAT = 24000  # The engine's count for one beat.
parts_lock = threading.Lock()


def take_name(scene):
    name = " — ".join(filter(None, (scene.get("song"), scene.get("arrangement")))) or "No song"
    return karaoke_files.safe_name(name)


def read_parts(folder):
    """The takes that make up each mic's part of this song, oldest first."""
    try:
        parts = json.loads((folder / "parts.json").read_text())
        return {name: [take for take in parts[name] if isinstance(take, str)] for name in MIC_NAMES if parts.get(name)}
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def change_parts(folder, change):
    with parts_lock:
        parts = read_parts(folder)
        change(parts)
        karaoke_files.write_json(folder / "parts.json", {name: takes for name, takes in parts.items() if takes})


def spans(take):
    """Where in the song a take was sung, in beats: one stretch for each time round a loop or change of tempo."""
    marks = [*take["path"], (round(take["seconds"] * RATE), 0, 0)]
    return [(beat, beat + (end - frame) * tempo / (60 * RATE)) for (frame, beat, tempo), (end, *_) in zip(marks, marks[1:])]


def recordings(folder, name):
    """All that this mic has recorded in this song, oldest first. Each is a list of one or more takes."""
    found = []
    for path in sorted((wav.parent for wav in folder.glob(f"*/{name}.wav")), key=lambda p: (p.name[:19], len(p.name), p.name)):
        try:
            take = dict(json.loads((path / "take.json").read_text()), take=path.name)
            spans(take)
        except (OSError, ValueError, KeyError, TypeError):
            continue  # Still being sung, or changed by hand.
        if found and take.get("continues") == found[-1][-1]["take"]:
            found[-1].append(take)
        else:
            found.append([take])
    return found


def overlap(one, other):
    """Whether two recordings cover the same passage. One that starts where the other was paused doesn't."""
    return any(max(a, c) + .02 < min(b, d) for x in one for a, b in spans(x) for y in other for c, d in spans(y))


def choose(folder, name, take, on=True):
    """Have this mic play the recording this take belongs to, or not. Recordings never cover each other:
    the ones that share a passage with it stop playing, and stay stored whole."""
    def change(parts):
        playing, every = parts.get(name, ()), recordings(folder, name)
        chosen = next((r for r in every if any(t["take"] == take for t in r)), None)
        if chosen is None:
            return
        parts[name] = [t["take"] for r in every for t in r if (on if r is chosen else (
            any(t["take"] in playing for t in r) and not (on and overlap(r, chosen))))]

    change_parts(folder, change)


def packed(samples):
    """24-bit PCM, the resolution of the audio interface."""
    whole = np.clip(np.rint(samples.astype("f8") * 8388607), -8388608, 8388607).astype("<i4")
    return whole.reshape(-1, 1).view("u1").reshape(-1, 4)[:, :3].tobytes()


class Take:
    def __init__(self, folder, position, scene, lanes=range(4), armed=(), continues=None):
        scene = {key: value for key, value in scene.items() if key != "track"}
        started = datetime.now().astimezone()
        self.name, self.lanes, self.armed = take_name(scene), lanes, armed
        parent, self.folder, n = folder / self.name, None, 1
        while self.folder is None:
            path = parent / (f"{started:%Y-%m-%d %H.%M.%S}" + (f" ({n})" if n > 1 else ""))
            try:
                path.mkdir(parents=True)
                self.folder = path
            except FileExistsError:
                n += 1
        self.info = dict(scene, started=started.isoformat(timespec="seconds"), position=round(position, 3))
        if continues:
            self.info["continues"] = continues
        self.frames, self.peaks, self.files, self.path = 0, np.zeros(CHANNELS), {}, []
        for i in (*lanes, 4):
            name = NAMES[i]
            file = wave.open(str(self.folder / (name + ".wav")), "wb")
            file.setnchannels(2 if i == 4 else 1)
            file.setsampwidth(3)
            file.setframerate(RATE)
            self.files[i] = file

    def reaches(self, place, step):
        """Whether the song got to `place` just as this take's last frame ended."""
        frame, beat, tempo = self.path[-1]
        return step * 120 == tempo and abs(beat * BEAT + (self.frames - frame) * step - place) < step

    def write(self, audio, place, step):
        if not self.path or not self.reaches(place, step):
            self.path.append([self.frames, place / BEAT, step * 120])
        # writeframes corrects the header each time, so a crash still leaves files that open.
        for i, file in self.files.items():
            file.writeframes(packed(audio[:, 4:] if i == 4 else audio[:, i]))
        self.frames += len(audio)
        self.peaks = np.maximum(self.peaks, np.abs(audio).max(0))

    def close(self, goes_on=False):
        """Finish the files and return what was kept, or None for a take too short to be one.

        A take that goes on in the next, or continues another, is part of a longer one and always stays.
        """
        for file in self.files.values():
            file.close()
        paths = {i: self.folder / (NAMES[i] + ".wav") for i in self.files}
        if self.frames < SHORTEST * RATE and not goes_on and "continues" not in self.info:
            for path in paths.values():
                path.unlink()
            self.folder.rmdir()
            return None
        heard = [i for i in self.lanes if self.peaks[i] >= SILENT]
        for i in self.lanes:
            if i not in heard:
                paths[i].unlink()
        self.info.update(seconds=round(self.frames / RATE, 3),
                         mic_peaks_db={NAMES[i]: round(20 * np.log10(self.peaks[i]), 1) for i in heard},
                         # From this frame on, the song had reached this beat, at this tempo.
                         path=self.path)
        if self.armed:
            self.info["armed"] = [NAMES[i] for i in self.armed]
        (self.folder / "take.json").write_text(json.dumps(self.info, ensure_ascii=False, indent=2) + "\n")
        self.sung = [NAMES[i] for i in self.armed if i in heard]
        for name in self.sung:
            choose(self.folder.parent, name, self.folder.name)
        return self.folder


class TakeRecorder:
    def __init__(self, desk, folder):
        self.desk, self.folder = desk, folder
        self.active = False
        self.saved, self.error, self.quiet = [], "", ()
        self.scene, self.fresh = {}, threading.Event()
        self.stopping, self.thread = threading.Event(), None

    def set_active(self, on):
        if on == self.active:
            return
        self.active, self.error = on, ""
        self.desk.audio.call("record", on)
        if on and self.thread is None:
            self.thread = threading.Thread(target=self.run, name="takes", daemon=True)
            self.thread.start()

    def restart(self):
        """Other mics are armed now, so the take ends here and another carries straight on."""
        if self.active:
            self.desk.audio.call("record", True)

    def sync(self, scene):
        """The desk calls this on each tick, so a new take is named for the song that is really playing."""
        if self.active and not self.fresh.is_set():
            self.scene = scene()
            self.fresh.set()

    def on_track(self, track):
        """Wait up to a second for the desk to say which song this is. It can hear of a change after the engine does."""
        deadline = time.monotonic() + 1
        while (left := deadline - time.monotonic()) > 0:
            self.fresh.clear()
            if self.fresh.wait(left) and self.scene.get("track", track) == track:
                return

    def run(self):
        out = np.zeros((ROOM, CHANNELS), "f4")
        take, number, track = None, 0, 0
        while True:
            last = self.stopping.is_set()
            try:
                singing = self.desk.audio.call("recording")  # Read first: its sound is already in the ring.
                while True:
                    this, place = C.c_uint(), (C.c_double * 5)()
                    frames = self.desk.audio.call("record_read", out.ctypes.data_as(FP), ROOM,
                                                  C.byref(this), place)
                    if not frames:
                        break
                    position, beat, step, song, cut = place
                    if take is None or this.value != number or song != track:
                        before = None
                        if take is not None and this.value != number:
                            # Somebody who was armed on both sides of the cut is singing through it.
                            goes_on = (cut and song == track and take.reaches(beat, step)
                                       and not {*take.armed}.isdisjoint(self.desk.overdub.armed))
                            folder, take = self.finish(take, goes_on), None
                            before = folder.name if goes_on else None
                        number, track = this.value, song
                        self.on_track(song)
                        # An edit reloads the same song under the singer. Another song is another take.
                        if take is not None and take.name != take_name(self.scene):
                            self.finish(take)
                            take = None
                        if take is None:
                            take = Take(self.folder, position, self.scene, *self.desk.overdub.recording(), before)
                    take.write(out[:frames], beat, step)
                # If another take has begun, its first sound closes this one above.
                if take is not None and (last or not singing):
                    take, done = None, take
                    self.finish(done)
            except OSError as error:
                self.active, take = False, None
                self.desk.audio.call("record", False)
                while self.desk.audio.call("record_read", out.ctypes.data_as(FP), ROOM,
                                           C.byref(this), place):
                    pass
                self.error = f"Recording stopped: {error.strerror or error}"
            if last:
                return
            time.sleep(.1)

    def finish(self, take, goes_on=False):
        lost = self.desk.audio.call("record_lost")
        if lost:
            take.info["lost_seconds"] = round(lost / RATE, 3)
        if folder := take.close(goes_on):
            self.quiet = [NAMES[i] for i in take.armed if NAMES[i] not in take.sung]
            self.saved.append(folder)
        return folder

    def close(self):
        """Save the take in progress before the engine goes away."""
        if self.thread is not None:
            self.desk.audio.call("record", False)
            self.stopping.set()
            self.thread.join(10)
