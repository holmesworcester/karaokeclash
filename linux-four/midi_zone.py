"""Publish a private MIDI review library from the same catalog and score variants as the desk."""

from collections import defaultdict
import argparse
import ctypes
import hashlib
import json
import re
import shutil
import tempfile
import unicodedata
from pathlib import Path

import numpy as np

from backing_loops import backing_loops, calibrated_catalog
from carrier import read_score
from desk_audio import DeskAudio
from midi_reference import read_parts
from midi_versions import VERSIONS
from performance_midi import write_parts
from playback import catalog


def slugify(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub("[^a-z0-9]+", "-", text).strip("-") or "song"


def write_json(path, value):
    data = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    tmp = path.with_suffix(".tmp")
    tmp.write_text(data)
    tmp.replace(path)


def asset(file, assets):
    data = file.read_bytes()
    name = hashlib.sha256(data).hexdigest()[:24]
    target = assets / (name + ".mid")
    if not target.exists():
        target.write_bytes(data)
    meta = assets / (name + ".json")
    if not meta.exists():
        parts = read_parts(target)
        write_json(
            meta,
            {
                "tracks": [
                    dict(
                        name=p["name"] or f"Channel {p['channel'] + 1}",
                        channel=p["channel"],
                        program=p["program"],
                        notes=sorted(
                            [round(a * 1000), round(b * 1000), k, v] for a, b, k, v in p["notes"]
                        ),
                    )
                    for p in parts
                ]
            },
        )
    return name


def export_notes(desk, key, mode):
    anchor = key.encode()
    slot = list(VERSIONS).index(mode)
    size = desk.call("export_notes", anchor, slot, None, 0)
    array = np.empty((size, 6), np.int32)
    n = desk.call("export_notes", anchor, slot, array.ctypes.data_as(ctypes.POINTER(ctypes.c_int)), size)
    if n != size:
        raise RuntimeError("Score changed during offline export")
    return array.tolist()


def write_region(path, title, notes, first, end, bpm, bars):
    a = round(first * 1000)
    b = a + round((end - first) * 1000)
    groups = defaultdict(list)
    # Seven pan positions per part leave room for the independent vocal line on one MIDI port.
    for lo, hi, k, lead, pan, velocity in notes:
        lo, hi = max(a, lo), min(b, hi)
        if hi > lo:
            position = round(pan * 6 / 127)
            groups[lead, position].append([lo - a, hi - a, k, velocity])
    clock = [t - first for t in bars if first <= t <= end]
    title = title.encode("latin-1", "replace").decode("latin-1")
    parts = []
    for (lead, position), ns in sorted(groups.items()):
        name = "Written lead" if lead else "Carrier"
        if position != 3:
            name += f" ({abs(position - 3) / 3:.0%} {'L' if position < 3 else 'R'})"
        parts.append((name, 53 if lead else 0, round(position * 127 / 6), ns))
    write_parts(path, title, parts, end - first, bpm, clock)


def add_catalog_review(directory, entry, cut, assets):
    file = directory / "review.json"
    if not file.is_file():
        return
    review = json.loads(file.read_text())
    entry["review"] = review["status"]
    cut["findings"] = review["findings"] + cut.get("findings", [])
    if (directory / "candidate.mid").is_file():
        key = asset(directory / "candidate.mid", assets)
        if key != cut["versions"][0]["asset"]:
            cut["versions"].append(
                dict(
                    id="catalog-review",
                    label="Recording-timed trial",
                    asset=key,
                    description=review["description"],
                )
            )
        else:
            cut["versions"][0]["description"] = review["description"]
        entry["compared"] = True
    if (directory / "sparse.mid").is_file():
        cut["versions"].append(
            dict(
                id="catalog-sparse",
                label="Fewer unconfirmed notes",
                asset=asset(directory / "sparse.mid", assets),
                description="Removes short notes with no sustained fundamental in either stereo channel or the mono analysis. Bass and corroborated repeats are preserved.",
            )
        )
        entry["compared"] = True
    if not cut.get("recording") and (directory / "recording.mp3").is_file():
        name = entry["id"] + "-review.mp3"
        shutil.copy2(directory / "recording.mp3", assets / name)
        cut["recording"] = "assets/" + name
        cut["recordingLabel"] = review["recordingLabel"]
    if not cut.get("chorus") and review.get("chorus"):
        cut["chorus"] = review["chorus"]


def publish(destination, experiments=None):
    from audio import BUILD, MEDIA

    assets = destination / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    records = destination / "songs"
    records.mkdir(exist_ok=True)
    songs = calibrated_catalog(catalog())
    families = backing_loops(songs)
    desk = DeskAudio()
    listing = []
    try:
        desk.load_catalog_scores(BUILD / "sounds", MEDIA / "sounds")
        desk.import_scores(songs)
        with tempfile.TemporaryDirectory() as tmp:
            mid = Path(tmp) / "part.mid"
            for family, choices in families.items():
                info = songs[family]
                sid = slugify(family) + "-" + hashlib.sha256(family.encode()).hexdigest()[:6]
                entry = dict(id=sid, title=info["title"], artist=info.get("artist", ""), key=family)
                slug = family.removeprefix("studio-").removesuffix("/full")
                trial = experiments / slug if experiments else None
                cuts = []
                cached = {}
                for mode, choice in choices.items():
                    song = songs[choice.source]
                    path = song["carrierBacking"]
                    back = read_score(path)
                    if back is None:
                        raise ValueError(f"Unavailable desk score: {family} / {mode}")
                    region = choice.region(song, back["duration"])
                    a, b = region["start"], region["end"]
                    cut = dict(
                        id=mode,
                        label={"main": "Main", "teaser": "Teaser", "full": "Full song"}.get(
                            mode, choice.label
                        ),
                        seconds=round(b - a, 3),
                        start=round(a, 3),
                        bpm=round(region["bpm"], 2),
                        bars=[round(t - a, 3) for t in song.get("downbeats", []) if a <= t <= b],
                        versions=[],
                    )
                    key = song["id"]
                    anchor = song["backingScoreId"]
                    complete = abs(a) < 0.002 and abs(b - back["duration"]) < 0.004
                    for version, label in desk.version_labels[key].items():
                        file = {
                            "all": "all-parts.mid",
                            "previous": "previous-all-parts.mid",
                            "melody": "lead-vocal.mid",
                            "extra": "backing-vocals.mid" if label == "Backing vocals" else "",
                        }.get(version)
                        source = path.with_name(file) if file else None
                        if not (complete and source and source.is_file()):
                            lookup = (anchor, version)
                            if lookup not in cached:
                                cached[lookup] = export_notes(desk, anchor, version)
                            write_region(
                                mid,
                                entry["title"],
                                cached[lookup],
                                a,
                                b,
                                song["bpm"],
                                song.get("downbeats", []),
                            )
                            source = mid
                        cut["versions"].append(
                            dict(id=version, label=label, asset=asset(source, assets))
                        )
                    if complete:
                        for archived in sorted(
                            (path.parent / "midi-part-history").glob("*/*.mid")
                        ):
                            role = archived.parent.name
                            cut["versions"].append(
                                dict(
                                    id=f"archive-{role}-{archived.stem}",
                                    label="Earlier lead melody"
                                    if role == "lead"
                                    else "Earlier backing vocals",
                                    asset=asset(archived, assets),
                                )
                            )
                        for archived in sorted((path.parent / "midi-history").glob("*.mid")):
                            cut["versions"].append(
                                dict(
                                    id="archive-" + archived.stem,
                                    label="Archived all parts",
                                    asset=asset(archived, assets),
                                )
                            )
                    if trial and mode == "full" and (trial / "trials.json").is_file():
                        spec = json.loads((trial / "trials.json").read_text())
                        for v in spec["versions"]:
                            trial_asset = asset(trial / v["file"], assets)
                            cut["versions"].append(dict(v, asset=trial_asset))
                            if v["id"] == "rhythm":
                                for option in cut["versions"]:
                                    if option["id"] == "all" and option["asset"] == trial_asset:
                                        option["description"] = "Rhythm-reviewed. " + v["description"]
                        cut["findings"] = spec.get("findings", [])
                        if (trial / "rhythm-check.json").is_file():
                            timing = json.loads((trial / "rhythm-check.json").read_text())
                            cut["findings"].append(
                                f"Praat found {timing['total']} quick changes of sung pitch. "
                                f"The previous lead matched {timing['previous']} within 55 ms. "
                                f"The rhythm-reviewed lead matched {timing['revised']}."
                            )
                        cut["measures"] = spec.get("measures", [])
                        if (trial / "lead-check.json").is_file():
                            cut["leadCheck"] = json.loads((trial / "lead-check.json").read_text())
                        if (trial / "recording.mp3").exists():
                            ref = sid + "-recording.mp3"
                            shutil.copy2(trial / "recording.mp3", assets / ref)
                            cut["recording"] = "assets/" + ref
                        cut["chorus"] = spec.get("chorus", 0)
                        entry["compared"] = True
                    if mode == "full" and experiments:
                        add_catalog_review(experiments / "by-edition" / sid, entry, cut, assets)
                    cuts.append(cut)
                write_json(records / (sid + ".json"), dict(entry, cuts=cuts))
                listing.append(entry)
    finally:
        desk.close()
    write_json(
        destination / "library.json",
        sorted(listing, key=lambda row: (row["title"].casefold(), row["artist"].casefold())),
    )
    return listing


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--experiments", type=Path)
    args = parser.parse_args()
    print("Songs:", len(publish(args.destination, args.experiments)))
