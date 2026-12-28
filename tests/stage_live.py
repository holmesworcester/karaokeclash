"""Run the real desk and the real stage together, live, on a private display and without a sound card.

The engine is pumped at the speed of a sound card from this process, so everything else is what a
room gets: shared memory, the embedded window, the small pictures in the dock and the governor.
"""
from contextlib import closing
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

import numpy as np

RATE, BLOCK = 48000, 256


def shot(path):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "x11grab", "-i", os.environ["DISPLAY"], "-frames:v", "1", str(path)], check=True)


class Room:
    """A desk with a song loaded, test singers on and the stage running."""

    def __init__(self, desk, wait):
        from audio import FP
        self.desk, self.wait, self.FP = desk, wait, FP
        self.mix = np.zeros((2, BLOCK), "f4")
        self.stems = np.zeros((10, BLOCK), "f4")
        self.nothing = (FP * 4)()
        self.cost = []

    def run(self, seconds, until=None):
        """Let the room live for a while. Return True as soon as `until` does."""
        from gi.repository import GLib
        context = GLib.MainContext.default()
        call, begin, done, tick = self.desk.audio.call, time.monotonic(), 0, 0.
        while (now := time.monotonic() - begin) < seconds:
            while done < now * RATE:
                started = time.perf_counter()
                call("render_stems", self.nothing, *(x.ctypes.data_as(self.FP) for x in (*self.mix, self.stems)), BLOCK)
                self.cost.append(time.perf_counter() - started)
                done += BLOCK
            if now >= tick:
                self.desk.tick()
                tick = now + .035
            while context.pending():
                context.iteration(False)
            if until and until():
                return True
            time.sleep(.001)
        return not until

    def play(self):
        self.desk.audio.call("transport", 0, 1)


def open_room(source, work, act, stage=True):
    """Call act(room) with `source` ready to play."""
    import karaoke_files
    from oke_bounce import load, private_library
    library = karaoke_files.root()
    cache, private = private_library(library)
    os.environ.update(KARAOKE_LIBRARY=str(private), KARAOKE_SONG_BUILDER_DB=str(cache / "versions.sqlite3"),
                      KARAOKE_STATE=str(Path(work) / "session.json"), KARAOKE_IMPORTS=str(Path(work) / "songs"))
    import oke
    saved = oke.save_text(source.read_text(encoding="utf-8"), source.stem, desk_render=True, directory=source.resolve().parent)
    from desk import Desk
    from desk_audio import DeskAudio
    from desk_catalog import DeskCatalog
    from library_songs import SongFolders
    with patch.object(DeskAudio, "resources"), patch.object(SongFolders, "editions", return_value={}), \
            patch.object(DeskCatalog, "scan_library", return_value=({}, {})), \
            patch.object(Desk, "open_audio", return_value=True), closing(Desk()) as desk:
        wait = load(desk, saved["id"])
        room = Room(desk, wait)
        desk.test.refresh()
        desk.test.set_inputs([i in desk.test.assigned for i in range(4)], start=False)
        wait(lambda: (desk.tick(), not any(desk.test.pending))[1], 300, "Preparing the test vocals")
        if stage:
            desk.stage_show.choose("classic") if desk.stage_show.theme == "plain" else desk.stage_show.start()
            assert room.run(20, lambda: desk.stage_show.live), desk.stage_show.status + getattr(desk.stage_show, "log", "")
        return act(room)


def main():
    source, out = Path(sys.argv[1]), Path(sys.argv[2])
    themes = sys.argv[3:] or ["classic"]
    out.mkdir(parents=True, exist_ok=True)

    def act(room):
        desk = room.desk
        desk.window.resize(1500, 1000)
        desk.window.move(0, 0)
        desk.window.show_all()
        desk.stage.move(1500, 0)
        desk.stage.resize(1100, 640)
        desk.show_stage()
        room.play()
        for n, theme in enumerate(themes):
            desk.stage_show.choose(theme)
            if n == 1 and hasattr(desk, "chains_view"):
                desk.screen_stack.set_visible_child(desk.chains_view)
                desk.stage_effects.switches["glitch"].set_active(True)
                desk.stage_show.crowd.pick("hey")
            room.run(6)
            print(theme, desk.stage_show.stats, desk.stage_show.status, "frame", desk.stage_show.preview_frame)
            shot(out / f"desk-{n}-{theme}.png")
    with tempfile.TemporaryDirectory() as work:
        open_room(source, work, act)


if __name__ == "__main__":
    main()
