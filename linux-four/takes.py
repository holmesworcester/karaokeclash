"""Record what is sung. With recording on, every play becomes a take in a folder of its own.

Each mic is saved as it arrives, before the gate and every effect, beside the mix the room heard.
All files in a take start on the same sample. A take ends when the song stops or jumps elsewhere.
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


def packed(samples):
    """24-bit PCM, the resolution of the audio interface."""
    whole = np.clip(np.rint(samples.astype("f8") * 8388607), -8388608, 8388607).astype("<i4")
    return whole.reshape(-1, 1).view("u1").reshape(-1, 4)[:, :3].tobytes()


class Take:
    def __init__(self, folder, position, scene):
        scene = dict(scene)
        name = " — ".join(filter(None, (scene.get("song"), scene.get("arrangement")))) or "No song"
        started = datetime.now().astimezone()
        parent, self.folder, n = folder / karaoke_files.safe_name(name), None, 1
        while self.folder is None:
            path = parent / (f"{started:%Y-%m-%d %H.%M.%S}" + (f" ({n})" if n > 1 else ""))
            try:
                path.mkdir(parents=True)
                self.folder = path
            except FileExistsError:
                n += 1
        self.info = dict(scene, started=started.isoformat(timespec="seconds"), position=round(position, 3))
        self.frames, self.peaks, self.files = 0, np.zeros(CHANNELS), []
        for i, name in enumerate(NAMES):
            file = wave.open(str(self.folder / (name + ".wav")), "wb")
            file.setnchannels(2 if i == 4 else 1)
            file.setsampwidth(3)
            file.setframerate(RATE)
            self.files.append(file)

    def write(self, audio):
        # writeframes corrects the header each time, so a crash still leaves files that open.
        for i, file in enumerate(self.files):
            file.writeframes(packed(audio[:, 4:] if i == 4 else audio[:, i]))
        self.frames += len(audio)
        self.peaks = np.maximum(self.peaks, np.abs(audio).max(0))

    def close(self):
        """Finish the files and return what was kept, or None for a take too short to be one."""
        for file in self.files:
            file.close()
        paths = [self.folder / (name + ".wav") for name in NAMES]
        if self.frames < SHORTEST * RATE:
            for path in paths:
                path.unlink()
            self.folder.rmdir()
            return None
        for path, peak in zip(paths[:4], self.peaks):
            if peak < SILENT:
                path.unlink()
        level = {name: round(20 * np.log10(peak), 1) for name, peak in zip(MIC_NAMES, self.peaks) if peak >= SILENT}
        self.info.update(seconds=round(self.frames / RATE, 3), mic_peaks_db=level)
        (self.folder / "take.json").write_text(json.dumps(self.info, ensure_ascii=False, indent=2) + "\n")
        return self.folder


class TakeRecorder:
    def __init__(self, desk, folder):
        self.desk, self.folder = desk, folder
        self.active = False
        self.saved, self.error = [], ""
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

    def sync(self, scene):
        """The desk calls this on each tick, so a new take is named for the song that is really playing."""
        if self.active and not self.fresh.is_set():
            self.scene = scene()
            self.fresh.set()

    def run(self):
        out = np.zeros((ROOM, CHANNELS), "f4")
        take, number = None, 0
        while True:
            last = self.stopping.is_set()
            try:
                singing = self.desk.audio.call("recording")  # Read first: its sound is already in the ring.
                while True:
                    this, position = C.c_uint(), C.c_double()
                    frames = self.desk.audio.call("record_read", out.ctypes.data_as(FP), ROOM,
                                                  C.byref(this), C.byref(position))
                    if not frames:
                        break
                    if take is None or this.value != number:
                        self.finish(take)
                        take, number = None, this.value
                        self.fresh.clear()
                        self.fresh.wait(1)
                        take = Take(self.folder, position.value, self.scene)
                    take.write(out[:frames])
                if take is not None and (last or singing != number):
                    take, done = None, take
                    self.finish(done)
            except OSError as error:
                self.active, take = False, None
                self.desk.audio.call("record", False)
                while self.desk.audio.call("record_read", out.ctypes.data_as(FP), ROOM,
                                           C.byref(this), C.byref(position)):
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
            self.saved.append(folder)

    def close(self):
        """Save the take in progress before the engine goes away."""
        if self.thread is not None:
            self.desk.audio.call("record", False)
            self.stopping.set()
            self.thread.join(10)
