"""Prepare an existing cut from two independently timed singer guides on the same clock."""

import argparse
from pathlib import Path
import hashlib
import json
import wave

from backing_harmonies import intervals, shared_words, singer_notes, split_notes
from import_queue import read, save
from song_key import audio_stamp


def lyric_stamp(rows):
    return hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()


def current_chart(line, song, counterpart, backing):
    if not counterpart or line.get("leadId") != song["id"]:
        return False
    stamps = [
        (backing, "audioStamp"),
        (song.get("guide"), "leadGuideStamp"),
        (counterpart.get("guide"), "backingGuideStamp"),
        (counterpart.get("bed"), "backingBedStamp"),
    ]
    return all(
        path and path.is_file() and audio_stamp(path) == line.get(name) for path, name in stamps
    ) and all(
        lyric_stamp(record["rows"]["lead"]) == line.get(name)
        for record, name in ((song, "leadWords"), (counterpart, "backingWords"))
    )


def prepare(lead, double, cut_id, *, write=False):
    def load(path):
        song = read(path)
        cut = next(c for c in song["cuts"] if c["id"] == cut_id)
        return cut, path.parent / cut["audio"]

    lc, left = load(lead)
    bc, right = load(double)

    def frames(path):
        with wave.open(str(path), "rb") as wav:
            return wav.getframerate(), wav.getnframes()

    backing = left / "backing.wav"

    # Require the exact same backing PCM, including trims and tempo changes.
    def digest(path):
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").digest()

    if (
        left != right
        and not backing.samefile(right / "backing.wav")
        and digest(backing) != digest(right / "backing.wav")
    ):
        raise ValueError("The singers must share the same backing and cut clock")
    rate, count = frames(backing)
    for folder in (left, right):
        if frames(folder / "guide.wav") != (rate, count):
            raise ValueError("Guide and backing sample clocks differ")
    spans = shared_words(lc["rows"]["lead"], bc["rows"]["lead"])
    seconds = count / rate
    lead_notes = singer_notes(left / "guide.wav", 0, seconds)
    back_notes = singer_notes(right / "guide.wav", 0, seconds)
    line = intervals(lead_notes, split_notes(back_notes, spans)[0])
    result = dict(
        backingHarmonyMs=line,
        phraseSpansMs=spans,
        audioStamp=audio_stamp(backing),
        leadGuideStamp=audio_stamp(left / "guide.wav"),
        leadWords=lyric_stamp(lc["rows"]["lead"]),
        backingGuideStamp=audio_stamp(right / "guide.wav"),
        backingBedStamp=audio_stamp(right / "backing.wav"),
        backingWords=lyric_stamp(bc["rows"]["lead"]),
        leadId=f"{lead.parent.name}/{cut_id}",
        backingId=f"{double.parent.name}/{cut_id}",
        follows=lead.parent.name,
        backingSinger=double.parent.name,
        source="Two aligned singer guides and matching words",
    )
    if write:
        save(left / "backing-harmonies.json", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lead", type=Path)
    p.add_argument("double", type=Path)
    p.add_argument("--cut", default="full")
    args = p.parse_args()
    result = prepare(args.lead, args.double, args.cut, write=True)
    print(
        f"Prepared {len(result['backingHarmonyMs'])} note intervals from {len(result['phraseSpansMs'])} shared phrases"
    )
