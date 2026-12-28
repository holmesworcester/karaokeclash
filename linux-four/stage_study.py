"""Learn from each recorded vocal when its words truly start and which notes they hold."""
from collections import OrderedDict
from concurrent.futures import CancelledError, ThreadPoolExecutor
import ctypes as C
import os
import threading

import numpy as np

from test_singing import rehearsal_vocal


def sheet(pane, song):
    """Every timed word of this window, as {role: [(start ms, end ms)]}."""
    return {slot: sorted({tuple(span) for _, spans in rows for span in spans})
            for slot, (_, rows, *_) in enumerate(pane.lanes(song, False))}


def study(lib, pcm, spans):
    """Give each written (start, end) in ms its real start and end in seconds, and its notes."""
    if not len(pcm) or not spans:
        return {}
    count, room = len(spans), 12 * len(spans)
    times, notes = (C.c_double * (3*count))(), (C.c_double * (4*room))()
    flat = (C.c_double * (2*count))(*(t / 1000 for span in spans for t in span))
    pcm = np.ascontiguousarray(pcm, "<i2")
    found = lib.desk_stage_study(pcm.ctypes.data_as(C.POINTER(C.c_int16)), len(pcm), flat, count, times, notes, room)
    held = [[] for _ in spans]
    for i in range(found):
        word, start, stop, pitch = notes[4*i:4*i+4]
        held[int(word)].append((start, stop, round(pitch, 2)))
    return {span: (times[3*i], times[3*i+1], held[i]) for i, span in enumerate(spans)}


class Studies:
    """One background thread, well below the sound and the desk. The stage uses the sheet until it is done."""

    def __init__(self, lib):
        self.lib = lib
        self.pool = ThreadPoolExecutor(max_workers=1, initializer=self.step_back)
        self.known, self.jobs = OrderedDict(), {}
        self.cancel = threading.Event()

    @staticmethod
    def step_back():
        # On Linux niceness belongs to a thread. One that is already further back may not come forward.
        thread = threading.get_native_id()
        if os.getpriority(os.PRIO_PROCESS, thread) < 12:
            os.setpriority(os.PRIO_PROCESS, thread, 12)

    def learn(self, song, spans):
        pcm = rehearsal_vocal(song, self.cancel)
        result = {}
        for role, words in spans.items():
            if self.cancel.is_set():
                raise CancelledError
            result.update({(role, *span): value for span, value in study(self.lib, pcm, words).items()})
        return result

    def want(self, pane, song):
        """Start on a song that is on its way to a singer."""
        key = id(song)
        if key in self.known or key in self.jobs or self.cancel.is_set():
            return
        self.jobs[key] = song, self.pool.submit(self.learn, song, sheet(pane, song))

    def collect(self):
        for key, (song, job) in list(self.jobs.items()):
            if job.done():
                del self.jobs[key]
                try:
                    learned = job.result()
                except (OSError, ValueError, KeyError, CancelledError):
                    learned = {}  # No vocal to learn from. The lyric sheet still works.
                except Exception:  # noqa: BLE001 - ffmpeg failures must never reach the desk.
                    learned = {}
                self.known[key] = song, learned
                while len(self.known) > 12:
                    self.known.popitem(last=False)

    def words(self, song):
        entry = self.known.get(id(song))
        return entry[1] if entry and entry[0] is song else {}

    def close(self):
        self.cancel.set()
        self.pool.shutdown(wait=False, cancel_futures=True)
