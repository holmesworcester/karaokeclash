"""A recording-clock test library with isolated PCM drums and a sung guide."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import wave

import numpy as np

root = Path(sys.argv[1])
zone = root / "tracks/midi-zone"
zone.mkdir(parents=True)
subprocess.run([sys.executable, Path(__file__).with_name("midi_zone_fixture.py"), zone], check=True)
shutil.copyfile("/usr/share/sounds/sf2/TimGM6mb.sf2", zone / "soundfont.sf2")
edition = root / "private/linux-four/songs/studio-firework"
audio = edition / "recording"
audio.mkdir(parents=True)
(edition / "song.json").write_text(json.dumps({"cuts": [{"id": "full", "audio": "recording", "keyDetection": {"key":"E major", "sections":[
    {"startMs":0,"endMs":4000,"key":"E major","confidence":.96},
    {"startMs":4000,"endMs":9000,"key":"Ab major","confidence":.94}]}}]}))
rate = 24000
t = np.arange(8 * rate) / rate
beat = np.maximum(0, 1 - (t % .25) / .04)
for name, velocity in [("drums", beat * np.sin(2 * np.pi * 65 * t)),
                       ("guide", .5 * (np.sin(4 * np.pi * t) > 0) * np.sin(2 * np.pi * 440 * t))]:
    with wave.open(str(audio / (name + ".wav")), "wb") as stream:
        stream.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        stream.writeframes((4000 * velocity).astype("<i2").tobytes())
# Pick the voice-inclusive score on first load, same default ID as the published library.
for manifest in (zone / "songs").glob("*.json"):
    book = json.loads(manifest.read_text())
    for cut in book["cuts"]:
        voice = next(v for v in cut["versions"] if v["id"] == "2")
        # From 2.5 to 6.5 seconds, Keys repeats the same quarter-second pulses
        # through two consecutive two-bar passages on the recording grid.
        voice["patterns"] = [{"track": 0, "length": 2, "hits": [3, 5]}]
        voice["groupPatterns"] = [{"tracks": [0, 1], "length": 2, "hits": [3, 5]}]
        cut["versions"].append(dict(voice, id="dettato"))
    manifest.write_text(json.dumps(book))

# A second playable, word-timed recording for cross-library draft/reload checks.
donor = {"id": "rhythm-donor", "key": "rhythm-donor/full", "title": "Pulse calls", "artist": "Fixture vocalist", "lists": ["songs", "chants"]}
book = json.loads((zone / "songs/firework-test.json").read_text())
book.update(donor)
for cut in book["cuts"]:
    for line in cut["lyricLines"]:
        for word in line:
            word[0] = "Pulse" if word[0] != "line" else "calls"
(zone / "songs/rhythm-donor.json").write_text(json.dumps(book))
index = zone / "library.json"
index.write_text(json.dumps([*json.loads(index.read_text()), donor]))
