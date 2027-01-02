"""Generate a tiny playable library with two arrangements and a reference recording for Chromium."""

import hashlib
import json
from pathlib import Path
import struct
import sys
import wave
import math
import mido

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from lyric_sections import karaoke_data

# The reviewed bridge is separate from the same words used in the two pre-choruses.
review = json.loads((Path(__file__).resolve().parents[1] / "midi-zone/section-reviews.json").read_text())
source = {"extraction": {"regions": review["cry-for-you-0ab893"]}}
def reviewed_sections(start, seconds):
    return karaoke_data(source, dict(start=start, seconds=seconds, bars=list(range(0, seconds+2, 2))))["lyricSections"]

sections = reviewed_sections(0, 211)
assert [s["label"] for s in sections] == ["Verse 1", "Pre-chorus 1", "Chorus 1", "Verse 2",
    "Pre-chorus 2", "Chorus 2", "Bridge 1", "Chorus 3", "Outro 1"]
bridge = reviewed_sections(158, 12)
assert len(bridge) == 1 and bridge[0]["label"] == "Bridge 1"
assert (bridge[0]["lyricStart"], bridge[0]["lyricEnd"], bridge[0]["estimated"]) == (0, 12000, False)
assert [s["label"] for s in reviewed_sections(58, 8)] == ["Pre-chorus 1", "Chorus 1"]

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
        lead = midi.add_track("Lead vocal melody")
        for pulse in range(32):
            pitch = 65 + pulse // 4 % 2
            lead.append(mido.Message("note_on", channel=2, note=pitch, velocity=90))
            lead.append(mido.Message("note_off", channel=2, note=pitch, time=240))
        tracks.append(dict(name=lead.name, channel=2, notes=[
            [j*250, (j+1)*250, 65 + j // 4 % 2, 90] for j in range(32)]))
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
    if song.get("compared"):
        source = dict(rows={"lead": [
            [["First", "line"], [[1300, 1580], [1600, 1990]]],
            [["Come", "back"], [[2320, 2750], [2760, 3360]]],
            [["Hold"], [[3520, 3800]]],
            [["This"], [[4200, 4520]]],
            [["Note"], [[4900, 5580]]],
        ]}, extraction={"regions": [
            dict(kind="chorus", startMs=0, endMs=800),
            dict(kind="verse", startMs=1300, endMs=2010),
            dict(kind="chorus", startMs=2320, endMs=5580),
        ]})
        cut.update(karaoke_data(source, dict(cut, start=1)))
        assert [(s["label"], s["first"], s["end"]) for s in cut["lyricSections"]] == [
            ("Verse 1", 1, 2), ("Chorus 2", 2, 6)]
        assert cut["lyricLines"][1][0] == ["Come", 1320, 1750]
        inferred = karaoke_data(dict(rows={"lead": [
            [[word], [[i*900, i*900+800]]] for i, word in enumerate(
                ("Opening", "Sing", "Along", "Middle", "Sing", "Along"))]}), dict(cut, start=0))
        assert [s["label"] for s in inferred["lyricSections"]] == ["Verse 1", "Chorus 1", "Verse 2", "Chorus 2"]
        assert all(s["estimated"] for s in inferred["lyricSections"])
    (dest / "songs" / (song["id"] + ".json")).write_text(
        json.dumps(dict(song, cuts=[cut, dict(cut, id="main", label="Main", musicStart=0)]))
    )
