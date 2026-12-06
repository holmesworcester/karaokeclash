"""Perform a prepared library chorus through the native callback with its recorded vocal as Mic 1."""
import argparse
import json
from contextlib import closing
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch
from urllib.request import Request, urlopen
import wave

from gi.repository import GLib
import numpy as np

from audio import FP
from desk import Desk
from desk_audio import DeskAudio
from song_builder_store import VersionStore


def perform(zone, output):
    source_id = "studio-closing-time-full-177665"
    with tempfile.TemporaryDirectory(prefix="builder-performance-") as folder:
        db = Path(folder) / "performance.sqlite3"
        entrypoint = Path(__file__).resolve().parents[1] / "linux-four/song_builder.py"
        service = subprocess.Popen([sys.executable, entrypoint, "--zone", zone, "--db", db, "--port", "0"],
                                   stdout=subprocess.PIPE, text=True)
        try:
            base = f"http://127.0.0.1:{int(service.stdout.readline())}/api"
            with urlopen(base + "/songs/" + source_id, timeout=15) as response:
                song = json.load(response)
            section = next(s for s in song["sections"] if s["label"] == "Chorus 1")
            start = section["startBar"]
            stop = min(start + 4, section["endBar"])
            part = dict(mic=1, sourceSong=source_id, section=section["id"], voice=song["voices"][0]["id"],
                        startBar=start, endBar=section["endBar"], instruments=[p["id"] for p in song["parts"]],
                        mode="gated", rate=1, sustainMs=0, glideMs=0)
            draft = dict(song=source_id, arrangement=song["arrangement"], name="Chorus mic check",
                         performanceControls=[dict(id="dj.filter", value=-15, mapping=dict(
                             source=["*",1,"cc",21],mode="absolute",min=0,max=1))],
                         parts=[part], sourceRevisions={source_id: song["revision"]})
            request = Request(base + "/versions", json.dumps(draft).encode(), {"Content-Type": "application/json"})
            with urlopen(request, timeout=30) as response:
                assert response.status == 201
                saved = json.load(response)
        finally:
            service.terminate()
            service.wait(timeout=10)
            service.stdout.close()
        # The web service is offline. The native operator opens the exact saved recording directly from SQLite.
        song = VersionStore(db).sources(saved["id"])[source_id]
        with patch("desk.catalog", return_value={}), patch.object(DeskAudio, "resources"), \
                patch.dict(os.environ, KARAOKE_SONG_BUILDER_DB=str(db)):
            desk = Desk()
        with closing(desk), patch.dict(os.environ, KARAOKE_SONG_BUILDER_DB=str(db)):
            desk.playlist.enqueue(source_id)
            item = desk.playlist.entries[0]
            desk.versions.show_song(source_id, item)
            take = next(row for row in desk.versions.store if row[0] == saved["id"])
            desk.versions.rows.get_selection().select_iter(take.iter)
            desk.playlist.activate(item["id"], False)
            stop_at = time.monotonic() + 35
            context = GLib.MainContext.default()
            while not desk.ready and time.monotonic() < stop_at:
                while context.pending():
                    context.iteration(False)
                time.sleep(.01)
            assert desk.ready, desk.info
            assert desk.version_rack.get_mapped() and desk.dj.controls["dj.filter"].get_value() == -15
            assert desk.midi_map.maps.entries["dj.filter"]["source"] == ["*",1,"cc",21]
            desk.show_stage()
            assert all(pane.song_for(desk.backing, None)["builderMic"] == i
                       for i,pane in enumerate(desk.stage.panes, 1))
            a, b = song["bars"][start], song["bars"][stop]
            chunk = subprocess.check_output(["ffmpeg", "-v", "error", "-nostdin", "-ss",
                str(a + song.get("cutStart", 0)), "-i", song["_stems"]["guide"], "-t", str(b-a),
                "-ac", "1", "-ar", "48000", "-f", "f32le", "pipe:1"])
            mic = np.frombuffer(chunk, "<f4")
            desk.audio.call("backing_enabled", False)
            desk.audio.call("live", 0, True)
            desk.audio.call("transport", 1, round(48000*a))
            desk.audio.call("transport", 0, 1)
            left, right = np.zeros_like(mic), np.zeros_like(mic)
            for i in range(0, len(mic), 256):
                inputs = (FP*4)()
                inputs[0] = mic[i:].ctypes.data_as(FP)
                desk.audio.call("render", inputs, left[i:].ctypes.data_as(FP), right[i:].ctypes.data_as(FP),
                               min(256, len(mic)-i))
            dry_rms = float(np.mean(mic**2)**.5)
            wet_rms = float(np.mean(left**2)**.5)
            assert dry_rms > .001 and wet_rms > .0005, (dry_rms, wet_rms)
            assert np.isfinite(left).all() and np.isfinite(right).all()
            assert abs(np.corrcoef(mic, left)[0, 1]) < .8, "Expected a vocoded performance"
            print(f"Closing Time: {len(mic)/48000:.3f} s through real mic callback; input RMS {dry_rms:.5f}, output RMS {wet_rms:.5f}")
            if output:
                pcm = np.column_stack((left, right)).clip(-1, 1)
                with wave.open(str(output), "wb") as stream:
                    stream.setparams((2, 2, 48000, 0, "NONE", "not compressed"))
                    stream.writeframes(np.rint(32767*pcm).astype("<i2").tobytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wav", type=Path)
    args = parser.parse_args()
    perform(Path(os.environ.get("KARAOKE_BUILDER_REAL_ZONE", "/mnt/storage/holmes-karaoke/tracks/midi-zone")), args.wav)
