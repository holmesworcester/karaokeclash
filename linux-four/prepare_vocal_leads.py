"""Prepare independent lead charts for reviewed recordings already in the desk library."""

import argparse
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import wave

from backing_harmonies import singer_notes, split_notes
from import_queue import save
from midi_reference import read_parts
from vocal_leads import lyric_intervals, make_leads, select_words


def cache_dir(data):
    return Path(os.environ.get("KARAOKE_VOCAL_LEADS", Path(data) / "private/distinct-vocals"))


def source_files(songs, key):
    edition, cut_id = key.split("/")
    path = songs / edition / "song.json"
    record = json.loads(path.read_bytes())
    cut = next(c for c in record["cuts"] if c["id"] == cut_id)
    folder = path.parent / cut["audio"]
    return cut, folder


def stamp(path):
    stat = path.stat()
    return [stat.st_size, stat.st_mtime_ns]


@lru_cache(maxsize=128)
def read_chart(path, size, modified):
    return json.loads(path.read_bytes())


def cached_leads(cache, songs, key):
    path = cache / (key + ".json")
    if not path.is_file():
        return {}
    chart = read_chart(path, *stamp(path))
    try:
        if all(stamp(songs / name) == values for name, values in chart["sources"].items()):
            return chart["leads"]
    except FileNotFoundError:
        pass
    return {}


def prepare(songs, cache, keys, singers, *, call_response=False):
    sources, parts, cuts = {}, {}, []

    def register(path):
        sources[str(path.relative_to(songs))] = stamp(path)
        return path

    for key in keys:
        cut, folder = source_files(songs, key)
        register(songs / key.split("/")[0] / "song.json")
        bed = register(folder / "backing.wav")
        guide = register(folder / "guide.wav")
        with wave.open(str(guide)) as audio:
            seconds = audio.getnframes() / audio.getframerate()
        if abs(seconds - cut["end"]) > 0.01:
            raise ValueError("Guide length differs from the cut clock")
        cuts.append((cut, bed, guide, seconds))
    if len(cuts) > 1 and not cuts[0][1].samefile(cuts[1][1]):

        def digest(path):
            with path.open("rb") as f:
                return hashlib.file_digest(f, "sha256").digest()

        if digest(cuts[0][1]) != digest(cuts[1][1]):
            return False
    if call_response:
        cut, _, guide, seconds = cuts[0]
        rows = cut["rows"]["lead"]
        calls = {
            (i, j)
            for i, (words, _) in enumerate(rows)
            if [w.casefold() for w in words] == ["give", "it", "to", "me", "baby", "uh", "huh", "uh", "huh"]
            for j in range(5)
        }
        if not calls:
            return False
        notes = singer_notes(guide, 0, seconds)
        for ident, keep in zip(singers, (False, True)):
            words = select_words(rows, calls, keep)
            parts[ident] = dict(rows=words, notes=split_notes(notes, lyric_intervals(words))[0])
    else:
        for ident, (cut, _, guide, seconds) in zip(singers, cuts):
            rows = cut["rows"]["lead"]
            midi = guide.with_name("lead-vocal.mid")
            notes = (
                sorted(
                    [round(a * 1000), round(b * 1000), k, v]
                    for t in read_parts(register(midi))
                    for a, b, k, v in t["notes"]
                )
                if midi.exists()
                else singer_notes(guide, 0, seconds)
            )
            parts[ident] = dict(rows=rows, notes=split_notes(notes, lyric_intervals(rows))[0])
    leads = make_leads(singers[0], parts[singers[0]]["rows"], parts, known_duet=not call_response)
    if not leads:
        return False
    for key in keys:
        path = cache / (key + ".json")
        path.parent.mkdir(parents=True, exist_ok=True)
        save(path, dict(sources=sources, leads=leads))
    return True


def prepare_library(songs, cache):
    for left, right, ids in (
        ("studio-just-give-me-a-reason-pink", "studio-just-give-me-a-reason-nate", ("pink", "nate")),
        ("studio-stronger", "studio-stronger-daft-punk", ("kanye", "sample")),
    ):
        if not all((songs / key / "song.json").is_file() for key in (left, right)):
            continue
        left_cuts, right_cuts = (
            json.loads((songs / key / "song.json").read_bytes())["cuts"] for key in (left, right)
        )
        same_ids = {c["id"] for c in left_cuts} & {c["id"] for c in right_cuts}
        for cut in sorted(same_ids):
            keys = [f"{left}/{cut}", f"{right}/{cut}"]
            if not all(cached_leads(cache, songs, key) for key in keys):
                prepare(songs, cache, keys, ids)
    key = "studio-pretty-fly"
    if (songs / key / "song.json").exists():
        for c in json.loads((songs / key / "song.json").read_bytes())["cuts"]:
            ident = key + "/" + c["id"]
            if not cached_leads(cache, songs, ident):
                prepare(songs, cache, [ident], ("lead", "call"), call_response=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    data = Path(os.environ.get("KARAOKE_DATA", "/mnt/storage/holmes-karaoke"))
    parser.add_argument("--songs", type=Path, default=data / "private/linux-four/songs")
    parser.add_argument("--cache", type=Path, default=cache_dir(data))
    args = parser.parse_args()
    prepare_library(args.songs, args.cache)
