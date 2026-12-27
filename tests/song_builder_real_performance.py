"""Perform a prepared library chorus through the native callback with its recorded vocal as Mic 1."""
import argparse
import json
from contextlib import ExitStack, closing
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch
from urllib.request import Request, urlopen
import wave

import cairo
from gi.repository import GLib
import numpy as np

from audio import FP
from desk import Desk
from desk_audio import DeskAudio
from song_builder_store import VersionStore


def perform(zone, output):
    source_id = "studio-closing-time-full-177665"
    with tempfile.TemporaryDirectory(prefix="builder-performance-") as folder, ExitStack() as cleanup:
        db = Path(folder) / "performance.sqlite3"
        cleanup.enter_context(patch.dict(os.environ, KARAOKE_SONG_BUILDER_DB=str(db)))
        # Start with an open desk and a search already active before the first builder save.
        cleanup.enter_context(patch("desk.catalog", return_value={}))
        cleanup.enter_context(patch.object(DeskAudio, "resources"))
        desk = cleanup.enter_context(closing(Desk()))
        desk.show_stage()
        desk.compose_view.arrangements_btn.clicked()
        desk.library.search.set_text("Closing Time")
        assert source_id not in desk.library.items
        local = Path(__file__).resolve().parents[1] / "linux-four/song_builder.py"
        entrypoint = Path(os.environ.get("KARAOKE_BUILDER_ENTRYPOINT", local))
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
            phrases = [s for s in song["sections"] if s["words"] and s["id"] != section["id"]]
            parts = [part, *(dict(part, mic=mic, section=phrase["id"])
                             for mic, phrase in zip((2,3), phrases[:2]))]
            assert len(parts) == 3
            controls = [dict(id="dj.filter", value=-15, mapping=dict(
                            source=["*",1,"cc",21],mode="absolute",min=0,max=1)),
                        dict(id="dj.eq.low", value=100), dict(id="dj.eq.high", value=100),
                        dict(id="mic.1.vocoder.1", value=50), dict(id="mic.4.reverb", value=18)]
            draft = dict(song=source_id, arrangement=song["arrangement"], name="Chorus arrangement",
                         performanceControls=controls, parts=parts, sourceRevisions={source_id: song["revision"]})
            request = Request(base + "/versions", json.dumps(draft).encode(), {"Content-Type": "application/json"})
            with urlopen(request, timeout=30) as response:
                assert response.status == 201
                seed = json.load(response)
            # Verify the operator can save through the same editor a member uses.
            browser = Path(__file__).with_name("song-builder-save-for-desk.cjs")
            saved = json.loads(subprocess.check_output(
                ["node", browser, base.removesuffix("/api") + "/", source_id, seed["id"]], text=True, timeout=100))
        finally:
            service.terminate()
            service.wait(timeout=10)
            service.stdout.close()

        # The web service is offline. GTK must discover the committed snapshot on its own.
        def wait_for(predicate, seconds):
            stop_at = time.monotonic() + seconds
            context = GLib.MainContext.default()
            while not predicate() and time.monotonic() < stop_at:
                while context.pending():
                    context.iteration(False)
                time.sleep(.01)
            assert predicate(), (desk.info, list(desk.library.items), desk.versions.by_song)

        key = "arr:" + saved["id"]
        wait_for(lambda: key in desk.library.items and desk.library.items[key].get_child_visible(), 7)
        assert desk.playlist.current is None
        assert saved["id"] in {vid for vid, _, _ in desk.versions.options(source_id)}
        # Both takes share the title. Enter must start the selected version.
        assert desk.library.items["arr:" + seed["id"]].get_child_visible()
        desk.library.rows.select_row(desk.library.items[key])
        assert not desk.audio.call("playing")
        # Keep JACK hardware isolated; GTK and the actual native render callback run normally.
        with patch.object(desk, "open_audio", return_value=True):
            desk.library.search.emit("activate")
            assert desk.playlist.current["song"] == source_id
            assert desk.playlist.current["version"] == saved["id"]
            wait_for(lambda: desk.ready and desk.audio.call("playing"), 40)
        song = VersionStore(db, read_only=True).sources(saved["id"])[source_id]
        if entrypoint == local or saved.get("performanceControls"):
            assert desk.version_rack.scope == saved["id"]
            assert desk.dj.controls["dj.filter"].get_value() == -15
            assert desk.midi_map.maps.entries["dj.filter"]["source"] == ["*",1,"cc",21]
        assert desk.stage.get_mapped()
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
        correlation = np.corrcoef(mic, left)[0, 1]
        assert abs(correlation) < .8, "Expected a vocoded performance"
        print(f"Closing Time: {len(mic)/48000:.3f} s through native mic callback, input RMS {dry_rms:.5f}, "
              f"output RMS {wet_rms:.5f}, dry/wet correlation {correlation:.4f}, "
              f"{len(saved.get('performanceControls', []))} saved knobs")
        if output:
            pcm = np.column_stack((left, right)).clip(-1, 1)
            with wave.open(str(output), "wb") as stream:
                stream.setparams((2, 2, 48000, 0, "NONE", "not compressed"))
                stream.writeframes(np.rint(32767*pcm).astype("<i2").tobytes())
            # Capture the GTK windows at a sung word on the same recording clock.
            rows = desk.stage.panes[0].song_for(desk.backing, None)["rows"]["lead"]
            spans = [span for _, timing in rows for span in timing if a*1000 <= span[0] < b*1000]
            start_ms, end_ms = spans[len(spans)//2]
            desk.audio.call("transport", 1, round(48 * (start_ms + end_ms)/2))
            desk.tick()
            context = GLib.MainContext.default()
            stop_at = time.monotonic() + .15
            while time.monotonic() < stop_at:
                while context.pending():
                    context.iteration(False)
                time.sleep(.005)
            assert desk.playlist.current["version"] == saved["id"]
            for label, window in (("operator", desk.window), ("audience", desk.stage)):
                surface = cairo.ImageSurface(cairo.FORMAT_RGB24, window.get_allocated_width(),
                                             window.get_allocated_height())
                window.draw(cairo.Context(surface))
                surface.write_to_png(str(output.with_name(f"{output.stem}-{label}.png")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wav", type=Path)
    args = parser.parse_args()
    perform(Path(os.environ.get("KARAOKE_BUILDER_REAL_ZONE", "/mnt/storage/holmes-karaoke/tracks/midi-zone")), args.wav)
