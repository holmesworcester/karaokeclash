"""Record what is sung. With recording on, every play becomes a take in a folder of its own.

Each mic is saved as it arrives, before the gate and every effect, beside the mix the room heard.
All files in a take start on the same sample. A take ends when the song stops or jumps elsewhere.

With a mic armed, only the armed mics are saved, and what they sang becomes their part of the song.
`parts.json` beside the takes lists each mic's recordings, oldest first. overdub.py plays them back.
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


def packed(samples):
    """24-bit PCM, the resolution of the audio interface."""
    whole = np.clip(np.rint(samples.astype("f8") * 8388607), -8388608, 8388607).astype("<i4")
    return whole.reshape(-1, 1).view("u1").reshape(-1, 4)[:, :3].tobytes()


class Take:
    def __init__(self, folder, position, scene, lanes=range(4), armed=()):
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
        self.frames, self.peaks, self.files, self.path = 0, np.zeros(CHANNELS), {}, []
        for i in (*lanes, 4):
            name = NAMES[i]
            file = wave.open(str(self.folder / (name + ".wav")), "wb")
            file.setnchannels(2 if i == 4 else 1)
            file.setsampwidth(3)
            file.setframerate(RATE)
            self.files[i] = file

    def write(self, audio, place, step):
        beat, tempo = place / BEAT, step * 120
        if self.path:
            frame, first, before = self.path[-1]
            on = tempo == before and abs(first * BEAT + (self.frames - frame) * step - place) < step
        if not self.path or not on:
            self.path.append([self.frames, beat, tempo])
        # writeframes corrects the header each time, so a crash still leaves files that open.
        for i, file in self.files.items():
            file.writeframes(packed(audio[:, 4:] if i == 4 else audio[:, i]))
        self.frames += len(audio)
        self.peaks = np.maximum(self.peaks, np.abs(audio).max(0))

    def close(self):
        """Finish the files and return what was kept, or None for a take too short to be one."""
        for file in self.files.values():
            file.close()
        paths = {i: self.folder / (NAMES[i] + ".wav") for i in self.files}
        if self.frames < SHORTEST * RATE:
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
        if self.sung:
            change_parts(self.folder.parent, lambda parts: [
                parts.setdefault(name, []).append(self.folder.name) for name in self.sung])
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
        """Other mics are recording now, so the take ends here and another begins."""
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
                    this, place = C.c_uint(), (C.c_double * 4)()
                    frames = self.desk.audio.call("record_read", out.ctypes.data_as(FP), ROOM,
                                                  C.byref(this), place)
                    if not frames:
                        break
                    position, beat, step, song = place
                    if take is None or this.value != number or song != track:
                        if this.value != number:
                            take = self.finish(take)
                        number, track = this.value, song
                        self.on_track(song)
                        # An edit reloads the same song under the singer. Another song is another take.
                        if take is not None and take.name != take_name(self.scene):
                            take = self.finish(take)
                        if take is None:
                            take = Take(self.folder, position, self.scene, *self.desk.overdub.recording())
                    take.write(out[:frames], beat, step)
                if take is not None and (last or singing != number):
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

    def finish(self, take):
        if take is None:
            return
        lost = self.desk.audio.call("record_lost")
        if lost:
            take.info["lost_seconds"] = round(lost / RATE, 3)
        if folder := take.close():
            self.quiet = [NAMES[i] for i in take.armed if NAMES[i] not in take.sung]
            self.saved.append(folder)

    def close(self):
        """Save the take in progress before the engine goes away."""
        if self.thread is not None:
            self.desk.audio.call("record", False)
            self.stopping.set()
            self.thread.join(10)
