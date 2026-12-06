"""Publish a private MIDI review library from the same catalog and score variants as the desk."""

from collections import defaultdict
import argparse
import ctypes
import hashlib
import json
import math
import re
import shutil
import tempfile
import unicodedata
from pathlib import Path

import numpy as np

from backing_loops import backing_loops, calibrated_catalog
from clip_clock import grid_position
from carrier import read_score
from desk_audio import DeskAudio
from import_patterns import midi_tracks
from midi_reference import read_parts
from midi_catalog import CURRENT_PLAN, PIPELINE_PARTS, archive_catalog, current_song
from midi_versions import VERSIONS
from performance_midi import write_parts
from lyric_sections import fill_section_form, karaoke_data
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
        write_json(meta, {"tracks": midi_tracks(target)})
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


def roll_grid(song, start, end):
    """Include the surrounding downbeats so partial bars and four-bar loops use the desk clock."""
    first = math.floor(grid_position(song, start) + 1e-8)
    last = math.ceil(grid_position(song, end) - 1e-8)
    return dict(
        firstBar=first + 1,
        bars=[
            round(grid_position(song, bar, inverse=True) - start, 6)
            for bar in range(first, max(first + 1, last) + 1)
        ],
    )


def apply_recording_grid(cut, backing, clocks):
    """An edited cue can begin before its musical downbeat. Match its actual audio and window."""
    measured = clocks.get(cut["id"])
    if not measured:
        return
    st = backing.stat()
    if measured["audio"] != [st.st_size, st.st_mtime_ns] or measured["window"] != [cut["start"], cut["seconds"]]:
        return
    bars = measured["bars"]
    if (len(bars) < 2 or bars[0] > .001 or bars[-1] < cut["seconds"] - .001
            or not all(math.isfinite(t) for t in bars)
            or any(a >= b for a, b in zip(bars, bars[1:]))):
        raise ValueError("Measured bars must cover the cut in recording order")
    cut.update(bars=bars, firstBar=measured["firstBar"])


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


def write_part_region(path, title, parts, start, end, bpm, downbeats):
    """Keep the instrument names and articulations when auditioning a window of a full MIDI."""
    duration = round((end - start) * 1000)
    clipped = []
    for part in parts:
        notes = []
        for a, b, key, velocity in part["notes"]:
            lo = max(0, round((a - start) * 1000))
            hi = min(duration, round((b - start) * 1000))
            if hi > lo:
                notes.append([lo, hi, key, velocity])
        clipped.append((part["name"], part["program"], part["pan"], notes))
    clock = [t - start for t in downbeats if start <= t <= end]
    write_parts(path, title, clipped, end - start, bpm, clock)


def add_cut_history(directory, cut, assets):
    index = directory / "cut-history.json"
    if not index.is_file():
        return
    available = {entry["asset"] for entry in cut["versions"]}
    for old in json.loads(index.read_text()).get(cut["id"], []):
        key = old["asset"]
        if key in available:
            if old.get("passageSeconds"):
                option = next(v for v in cut["versions"] if v["asset"] == key)
                option.update(label=old["label"], range=[0, old["passageSeconds"]],
                              description=old["description"])
            continue
        if (
            not re.fullmatch(r"[a-f0-9]{24}", key)
            or asset(directory / "archive" / (key + ".mid"), assets) != key
        ):
            raise ValueError("Earlier MIDI does not match the archived arrangement")
        version = dict(old, id="prior-" + key, label="Earlier · " + old["label"])
        if old.get("passageSeconds"):
            version["range"] = [0, old["passageSeconds"]]
        cut["versions"].append(version)
        available.add(key)


def model_directory(directory, cut_id):
    if cut_id == "full":
        return directory
    # A cut ID can contain spaces, slashes and non-ASCII names.
    return directory / "dettato-cuts" / hashlib.sha256(cut_id.encode()).hexdigest()[:20]


def add_model_trials(directory, entry, cut, assets):
    cut_id = cut.get("id", "full")
    local_dir = model_directory(directory, cut_id)
    models = [("dettato", "Dettato · local model"), ("dettato-raw", "Dettato · model alone"),
              ("dettato-pilot", "Dettato · earlier backing-only run")]
    if cut_id == "full":
        models.append(("yourmt3", "YourMT3+ · local model"))
    preview = local_dir / "dettato-input.mp3"
    reference = {}
    if preview.is_file():
        name = hashlib.sha256(preview.read_bytes()).hexdigest()[:24] + ".mp3"
        if not (assets / name).exists():
            shutil.copyfile(preview, assets / name)
        reference = dict(recording="assets/" + name, recordingLabel="Hear backing and vocals")
    slot = 1
    for model_id, label in models:
        local = local_dir / (model_id + ".mid")
        metadata = local_dir / (model_id + ".json")
        trial = json.loads(metadata.read_text()) if metadata.is_file() else {}
        if local.is_file():
            description = "Local transcription."
            if trial.get("input"):
                description += f' The input was the {trial["input"]}.'
            if trial.get("finding"):
                description += " " + trial["finding"]
            else:
                description += " Solo a part and compare its pitches and attacks with the recording."
            if model_id == "dettato" and trial.get("voices"):
                label = "Dettato · with vocals"
            cut["versions"].insert(slot, dict(
                id=model_id, label=label, asset=asset(local, assets), description=description,
                **(reference if model_id in ("dettato", "dettato-raw") else {}),
            ))
            slot += 1
            entry["compared"] = True
        elif trial.get("notes") == 0:
            cut.setdefault("findings", []).append(f"{label.split(' · ')[0]} returned no pitched notes for this passage.")


def add_catalog_review(directory, entry, cut, assets):
    add_model_trials(directory, entry, cut, assets)
    file = directory / "review.json"
    if not file.is_file():
        return
    review = json.loads(file.read_text())
    entry["review"] = review["status"]
    cut["findings"] = review["findings"] + cut.get("findings", [])
    if review.get("sources"):
        cut["sources"] = review["sources"]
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
    if (review.get("preferredRecording") or not cut.get("recording")) and (directory / "recording.mp3").is_file():
        name = entry["id"] + "-review.mp3"
        shutil.copy2(directory / "recording.mp3", assets / name)
        cut["recording"] = "assets/" + name
        cut["recordingLabel"] = review["recordingLabel"]
    if 0 < review.get("musicStart", 0) < cut["seconds"]:
        cut["musicStart"] = review["musicStart"]
    if not cut.get("chorus") and review.get("chorus"):
        cut["chorus"] = review["chorus"]


def add_standalone_charts(destination, experiments, listing):
    """Include private MIDI-only sessions alongside the desk's recording-backed catalog."""
    for manifest in sorted((experiments / "standalone").glob("*/song.json")):
        song = json.loads(manifest.read_text())
        sid = manifest.parent.name
        if any(entry["id"] == sid for entry in listing):
            raise ValueError(f"Duplicate MIDI Zone song ID: {sid}")
        entry = dict(id=sid, key="chart/" + sid, title=song["title"], artist=song["artist"])
        cut = song["cut"]
        for version in cut["versions"]:
            version["asset"] = asset(manifest.parent / version.pop("midi"), destination / "assets")
        write_json(destination / "songs" / (sid + ".json"), dict(entry, cuts=[cut]))
        listing.append(entry)


def export_catalog(destination, experiments, archive):
    from audio import BUILD, DATA, MEDIA

    assets = destination / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    records = destination / "songs"
    records.mkdir(exist_ok=True)
    if experiments is None and (DATA / "private/midi-zone/experiments").is_dir():
        experiments = DATA / "private/midi-zone/experiments"
    songs = calibrated_catalog(catalog())
    review_file = Path(__file__).resolve().parents[1] / "midi-zone/section-reviews.json"
    reviews = json.loads(review_file.read_text()) if review_file.is_file() else {}
    families = backing_loops(songs)
    desk = DeskAudio(archive_export=True)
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
                grid_file = experiments / "by-edition" / sid / "recording-bars.json" if experiments else None
                measured_clocks = json.loads(grid_file.read_text()) if grid_file and grid_file.is_file() else {}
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
                        **roll_grid(song, a, b),
                        versions=[],
                    )
                    if mode == "full" and song.get("loopRole") == "main":
                        cut["label"] = "Full practice passage"
                    st = path.stat()
                    cut["backingStamp"] = [st.st_size, st.st_mtime_ns]
                    apply_recording_grid(cut, path, measured_clocks)
                    lyric_source = song
                    if sid in reviews and path == songs[choices["full"].source]["carrierBacking"]:
                        lyric_source = dict(song, extraction={**(song.get("extraction") or {}), "regions": reviews[sid]})
                    cut.update(karaoke_data(lyric_source, cut))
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
                        if not complete and source and source.is_file() and back.get("completeReview"):
                            if source not in cached:
                                cached[source] = read_parts(source)
                            write_part_region(
                                mid,
                                entry["title"],
                                cached[source],
                                a,
                                b,
                                song["bpm"],
                                song.get("downbeats", []),
                            )
                            source = mid
                        elif not (complete and source and source.is_file()):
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
                            dict(id=version, label=label, asset=asset(source, assets),
                                 **({"sourcePlan": CURRENT_PLAN} if current_song(song) and version in PIPELINE_PARTS else {}))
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
                    elif experiments:
                        add_model_trials(experiments / "by-edition" / sid, entry, cut, assets)
                    if experiments:
                        add_cut_history(experiments / "by-edition" / sid, cut, assets)
                    if complete and current_song(song) and not any(v["id"]=="dettato-raw" for v in cut["versions"]):
                        raw = (song.get("extraction") or {}).get("rawMidi")
                        if raw and (path.parent / raw).is_file():
                            cut["versions"].append(dict(id="dettato-raw",label="Dettato · model alone",
                                                        asset=asset(path.parent/raw, assets)))
                    if mode == "full":
                        model = next((v for v in cut["versions"] if v["id"] == "dettato"), None)
                        cut.update(fill_section_form(lyric_source, cut, assets / (model["asset"]+".mid") if model else None))
                    cuts.append(cut)
                by_mode = {c["id"]: c for c in cuts}
                if "main" in by_mode:
                    full, main = by_mode["full"], by_mode["main"]
                    same_backing = (songs[choices["full"].source]["carrierBacking"]
                                    == songs[choices["main"].source]["carrierBacking"])
                    if (same_backing and full["seconds"] < 60 and full["start"] == main["start"]
                            and full["seconds"] == main["seconds"]):
                        full["label"] = "Full practice passage"
                write_json(records / (sid + ".json"), dict(entry, cuts=cuts))
                listing.append(entry)
    finally:
        desk.close()
    if experiments:
        add_standalone_charts(destination, experiments, listing)
    write_json(
        destination / "library.json",
        sorted(listing, key=lambda row: (row["title"].casefold(), row["artist"].casefold())),
    )
    return archive_catalog(destination, archive or DATA / "private/midi-zone/arrangement-archive")


def publish(destination, experiments=None, archive=None):
    """Build outside the served tree so readers only discover eligible arrangements."""
    destination.mkdir(parents=True, exist_ok=True)
    previous = destination / "library.json"
    old = json.loads(previous.read_bytes()) if previous.is_file() else []
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".midi-export-") as tmp:
        staging = Path(tmp)
        listing = export_catalog(staging, experiments, archive)
        active_assets = set()
        for entry in listing:
            song = json.loads((staging / "songs" / (entry["id"] + ".json")).read_bytes())
            for cut in song["cuts"]:
                for version in cut["versions"]:
                    active_assets.add(version["asset"])
        for folder in ("assets","songs"):
            target = destination / folder
            target.mkdir(exist_ok=True)
            for source in (staging / folder).iterdir():
                if folder == "assets" and source.suffix in (".mid",".json") and source.stem not in active_assets:
                    continue
                source.replace(target / source.name)
        (staging / "desk-library.json").replace(destination / "desk-library.json")
        (staging / "library.json").replace(previous)
        retired = {s["id"] for s in old} - {s["id"] for s in listing}
        for ident in retired:
            (destination / "songs" / (ident + ".json")).unlink(missing_ok=True)
            (destination / "patterns" / (ident + ".html")).unlink(missing_ok=True)
        return listing


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--experiments", type=Path)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    print("Songs:", len(publish(args.destination, args.experiments, args.archive)))
