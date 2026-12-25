"""Copy hand-made singers, harmonies and robots from the older desk songs onto playlist recordings.

    PYTHONPATH=linux-four:$KARAOKE_RUNTIME/linux-four python3 linux-four/copy_song_parts.py firework

Each recipe names the older source and its measured offset from the playlist recording's
clock. Every pair here is the same master, so one constant offset places its audio. The
command measures that offset again and stops if the audio has moved. Words and notes written
on a metronome grid also need the album's real tempo.
"""
import argparse
import json
from pathlib import Path
import subprocess

import numpy as np

from audio import DATA
from song_builder_playlist import FinishedRecordings
from song_parts import write_reviewed

HERE = Path(__file__).resolve().parent
OLD = DATA / "private/linux-four"
DOIN = "Doin' It Right"
# The older words, notes and rehearsal vocal follow an exact 89 BPM grid from 2.6966 s. The
# drum hits in the album run at 89.0405 BPM from 0.3536 s, 0.1 s ahead of that grid by the end.
DOIN_TEMPO = 89 / 89.0405
DOIN_CLOCK = (DOIN_TEMPO, 353.6 - 2696.6*DOIN_TEMPO)


def old_cut(song):
    data = json.loads((OLD / "songs" / song / "song.json").read_bytes())
    return next(c for c in data["cuts"] if c["id"] == "full")


def desk_rows(song):
    from playback import catalog
    return [[words, [list(s) for s in spans]] for words, spans in catalog()[song]["rows"]["lead"]]


def harmony(song, **changes):
    cut = old_cut(song)
    return dict(role="lead-harmony", label="Harmony", follows="lead", intervalsMs=cut["backingHarmonyMs"],
                phraseSpansMs=cut["harmonyExtraction"]["phraseSpansMs"],
                source=f"Reviewed desk edition {song}: {cut['harmonyExtraction']['source']}", **changes)


def isolated_backing(folder):
    stems = json.loads((folder / "analysis.json").read_bytes())["harmonyExtraction"].get("stems", {})
    return dict(audio=folder / stems["backing"]) if "backing" in stems else {}


def firework(folder):
    return dict(harmony=harmony("studio-firework", **isolated_backing(folder)))


def thousand_miles(folder):
    return dict(harmony=harmony("studio-thousand-miles-glee", **isolated_backing(folder)))


def reason(folder):
    source = OLD / "sources/studio-just-give-me-a-reason"
    parts = {}
    for name, label in (("pink", "P!nk"), ("nate", "Nate Ruess")):
        song = f"studio-just-give-me-a-reason-{name}"
        parts[name] = dict(role="lead-vocal", label=label, rows=old_cut(song)["rows"]["lead"],
                           audio=source / f"{name}-guide.wav", source=f"Reviewed desk edition {song}")
        if old_cut(song).get("backingHarmonyMs"):
            parts[name + "-harmony"] = dict(harmony(song), follows=name, label=f"Harmony for {label}")
    return parts


def doin_it_right(folder):
    score = json.loads((HERE / "recording-parts/doin-it-right.json").read_bytes())
    reviewed = "Reviewed 89 BPM desk edition"
    return dict(
        lead=dict(role="lead-vocal", label="Panda Bear", rows=desk_rows(DOIN), source=reviewed),
        robot=dict(role="backing-vocal-loop", label="Robot", rows=desk_rows(DOIN + " - Vocoder"),
                   notesMs=score["notes"], audio=OLD / "playback" / (DOIN + " - Vocoder") / "guide.wav",
                   backing=(OLD / "playback" / DOIN / "backing.wav", -2360),
                   source=f"{reviewed}. {score['arrangement']}"))


# name: (parts, playlist title, artist, older backing, offset in ms, clock of the words if it differs)
RECIPES = {
    "firework": (firework, "Firework", "Katy Perry", OLD / "songs/studio-firework/backing.wav", 0),
    "thousand-miles": (thousand_miles, "Thousand Miles", "Glee Cast",
                       OLD / "songs/studio-thousand-miles-glee/backing.wav", 30),
    "just-give-me-a-reason": (reason, "Just Give Me a Reason", "P!nk",
                              OLD / "sources/studio-just-give-me-a-reason/instrumental.wav", 0),
    "doin-it-right": (doin_it_right, DOIN, "Daft Punk", OLD / "playback" / DOIN / "backing.wav", -2360, DOIN_CLOCK),
}


def samples(path):
    raw = subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path),
                                   "-ac", "1", "-ar", "8000", "-f", "f32le", "-"])
    return np.frombuffer(raw, "<f4")


def measured_offset(old, new, rate=8000, search=4):
    """The offset in ms that most excerpts agree on, and the number that agree within 20 ms."""
    a, b = samples(old), samples(new)
    found = []
    for at in np.linspace(search+4, min(len(a), len(b))/rate-search-10, 12):
        clip = a[round(at*rate):round((at+5)*rate)]
        first = round((at-search)*rate)
        area = b[first:round((at+5+search)*rate)]
        size = 1 << (len(area)+len(clip)).bit_length()
        match = np.fft.irfft(np.fft.rfft(area, size) * np.conj(np.fft.rfft(clip, size)), size)
        energy = np.cumsum(np.r_[0., area.astype(float)**2])
        valid = len(area)-len(clip)+1
        match = match[:valid] / np.sqrt(np.maximum(1e-9, energy[len(clip):]-energy[:valid]))
        found.append((first+int(np.argmax(match)))*1000/rate - at*1000)
    middle = float(np.median(found))
    return middle, sum(abs(x-middle) < 20 for x in found), len(found)


def copy(name, recordings):
    make, title, artist, old, offset, *clock = RECIPES[name]
    rows = [r for r in recordings.catalog() if r["title"] == title and r["artist"].startswith(artist)]
    if len(rows) != 1:
        raise ValueError(f"Expected one playlist recording of {title} by {artist}, found {len(rows)}")
    folder = recordings.folder(rows[0]["id"])
    measured, agree, total = measured_offset(old, folder / "backing.wv")
    if abs(measured-offset) > 20 or agree < total*2/3:
        raise ValueError(f"{title} moved: measured {measured:.0f} ms, expected {offset} ({agree}/{total} agree)")
    path = write_reviewed(recordings.root, folder.name, make(folder), *(clock or [(1, offset)]))
    print(f"{title}: {offset:+d} ms, {agree}/{total} excerpts agree\n  {path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("songs", nargs="+", choices=RECIPES)
    parser.add_argument("--recordings", type=Path, default=DATA / "private/playlist-extraction/recordings")
    args = parser.parse_args()
    library = FinishedRecordings(args.recordings, DATA / "tracks/midi-zone")
    for song in args.songs:
        copy(song, library)
