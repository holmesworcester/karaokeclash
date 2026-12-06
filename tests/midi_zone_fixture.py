"""Generate a tiny playable library with two arrangements and a reference recording for Chromium."""

import hashlib
import json
from pathlib import Path
import struct
import sys
import wave
import math
import mido

dest = Path(sys.argv[1])
assets = dest / "assets"
assets.mkdir()
(dest / "songs").mkdir()
versions = []
for i, label in enumerate(("All parts", "Raw extraction", "Dettato · with vocals")):
    midi = mido.MidiFile()
    track = midi.add_track("Keys")
    for pulse in range(32):
        track.append(mido.Message("program_change", program=0))
        track.append(mido.Message("note_on", note=60 + i * 7, velocity=100))
        track.append(mido.Message("note_off", note=60 + i * 7, time=240))
    name = hashlib.sha256(label.encode()).hexdigest()[:12]
    tracks = [dict(name="Keys", channel=0, notes=[[j*250, (j+1)*250, 60 + i * 7, 100] for j in range(32)])]
    if i == 0:
        bass = midi.add_track("Bass")
        bass.append(mido.Message("program_change", channel=1, program=33))
        for pulse in range(32):
            bass.append(mido.Message("note_on", channel=1, note=36, velocity=90))
            bass.append(mido.Message("note_off", channel=1, note=36, time=240))
        tracks.append(dict(name="Bass", channel=1, program=33,
                           notes=[[j*250, (j+1)*250, 36, 90] for j in range(32)]))
    if i == 2:
        choir = midi.add_track("Backing vocals")
        choir.append(mido.Message("program_change", channel=1, program=52))
        choir.append(mido.Message("note_on", channel=1, note=48, velocity=96))
        choir.append(mido.Message("note_off", channel=1, note=48, time=7680))
        tracks.append(dict(name=choir.name, channel=1, notes=[[0, 8000, 48, 96]]))
    midi.save(assets / (name + ".mid"))
    (assets / (name + ".json")).write_text(
        json.dumps({"tracks": tracks})
    )
    versions.append(dict(label=label, id=str(i), asset=name))
with wave.open(str(assets / "recording.wav"), "wb") as stream:
    stream.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
    stream.writeframes(
        b"".join(
            struct.pack("<h", round(4000 * math.sin(2 * math.pi * 330 * i / 8000))) for i in range(64000)
        )
    )
with wave.open(str(assets / "vocal-source.wav"), "wb") as stream:
    stream.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
    stream.writeframes(b"".join(struct.pack("<h", round(4000*math.sin(2*math.pi*523*i/8000)))
                                for i in range(64000)))
versions[2].update(recording="assets/vocal-source.wav", recordingLabel="Hear backing and vocals")
songs = [
    dict(
        id="firework-test",
        key="studio-firework/full",
        title="Firework fixture",
        artist="Test",
        compared=True,
        review="updated",
    ),
    dict(id="other", key="other/full", review="retained", title="Second song", artist="Another artist"),
]
(dest / "library.json").write_text(json.dumps(songs))
for song in songs:
    cut = dict(
        id="full",
        label="Full song",
        seconds=8,
        bpm=240,
        firstBar=0, bars=[-.75, .25, 1.25, 2.5, 3.5, 4.5, 5.5, 6.5, 7.5, 8.5],
        versions=versions,
        sources=[dict(title="Published score", url="https://example.org/score")] if song.get("compared") else [],
        recording="assets/recording.wav",
        chorus=2,
        musicStart=1.5 if song["id"]=="other" else 0,
    )
    (dest / "songs" / (song["id"] + ".json")).write_text(
        json.dumps(dict(song, cuts=[cut, dict(cut, id="main", label="Main", musicStart=0)]))
    )
