"""Render two real MIDI Zone arrangements and compare the saved stereo PCM on reload."""
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile
import time
import subprocess
import sys
import wave

import numpy as np

from song_builder import Builder
from song_builder_audio import render_preview
from song_builder_match import suggest
from song_builder_store import VersionStore


def verify(root, zone, song_id):
    app = Builder(zone, root / "versions.sqlite3")
    song = app.source(song_id)
    if not all(song["stemStatus"].values()):
        raise AssertionError("Need the real drums and vocal guide for " + song["title"])
    started = time.monotonic()
    drafts = suggest(song, {})
    assert len(drafts) >= 3
    for draft in drafts:
        app.resolve(draft)
        assert {p["mic"] for p in draft["parts"]} == {1, 2, 3}
        assert {p["sourceSong"] for p in draft["parts"]} == {song_id}
    elapsed = time.monotonic() - started
    draft = drafts[0]
    saved = app.store.save(draft, {song_id: song})
    store = VersionStore(root / "versions.sqlite3")
    restored = store.read(saved["id"])
    scores = store.sources(saved["id"])
    chorus = next(s for s in song["sections"] if "chorus" in s["label"].lower())
    first = chorus["startBar"]
    end = min(first + 4, len(song["bars"]) - 1)
    before, after = root / "before.wav", root / "after.wav"
    render_preview(song, {song_id: song}, draft, first, end, None, before)
    render_preview(scores[song_id], scores, restored, first, end, None, after)
    assert before.read_bytes() == after.read_bytes(), "Reopened mix changed"
    with wave.open(str(after)) as pcm:
        stereo = np.frombuffer(pcm.readframes(pcm.getnframes()), "<i2").astype(float) / 32768
        seconds = pcm.getnframes() / pcm.getframerate()
        assert abs(seconds - (min(song["seconds"], song["bars"][end])-max(0, song["bars"][first]))) < .001
        rms = float(np.sqrt(np.mean(stereo ** 2)))
        assert .002 < rms < .9
    full_seconds = None
    if song_id == "stand-by-me-orchestral-full-b246bd":
        render_preview(song, {song_id: song}, draft, 0, len(song["bars"]) - 1, None, before)
        # Reopen the SQLite file in a new process with a fresh synthesizer and entire song transport.
        player = """from song_builder_audio import render_preview
from song_builder_store import VersionStore
import sys
store=VersionStore(sys.argv[1])
draft=store.read(sys.argv[2])
sources=store.sources(draft['id'])
song=sources[draft['song']]
render_preview(song,sources,draft,0,len(song['bars'])-1,None,sys.argv[3])
"""
        subprocess.run([sys.executable, "-c", player, str(store.path), saved["id"], str(after)], check=True)
        assert before.read_bytes() == after.read_bytes(), "Complete mix changed across service restart"
        with wave.open(str(after)) as pcm:
            full_seconds = pcm.getnframes()/pcm.getframerate()
        assert abs(full_seconds - song["seconds"]) < .001
    return dict(song=song_id, choices=len(drafts), matchSeconds=round(elapsed, 3), firstBar=first,
                fullSeconds=full_seconds,
                reviewedSeconds=round(seconds, 3), stereoRms=round(rms, 4), digest=sha256(after.read_bytes()).hexdigest())


if __name__ == "__main__":
    zone = Path(os.environ.get("KARAOKE_MIDI_ZONE", "/mnt/storage/holmes-karaoke/tracks/midi-zone"))
    with tempfile.TemporaryDirectory(prefix="song-builder-real-") as work:
        report = [verify(Path(work), zone, key) for key in
                  ("stand-by-me-orchestral-full-b246bd", "studio-closing-time-full-177665")]
    encoded = json.dumps(report, indent=2)
    print(encoded)
    Path("build/evidence/song-builder/metrics.json").write_text(encoded + "\n")
