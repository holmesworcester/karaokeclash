"""Prepare a portable library in a new directory without modifying the running desk."""
import argparse
from collections import defaultdict
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import zlib

from backing_loops import backing_loops, calibrated_catalog, family_key
import karaoke_files as files
from playback import catalog, playback_files
from recording_timing import timing_path
from song_builder_audio import load_song
from song_builder_playlist import FinishedRecordings
from song_builder_store import VersionStore, database_path
from song_parts import reviewed_path


def place(src, dst):
    if src.is_file() and not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix.lower() in (".json", ".mid", ".gz", ".oke", ".sound"):
            shutil.copy2(src, dst)
        else:
            files.link_media(src, dst)


def folder(library, item):
    title = " — ".join(filter(None, [item.get("artist"), item["title"]]))
    path = files.available(library / "Songs" / files.safe_name(title))
    path.mkdir(parents=True)
    return path


def export_extraction(library, finished, row):
    key = row["id"]
    src = finished.folder(key)
    dest = folder(library, row)
    analysis = files.read_json(src / "analysis.json")
    source = files.read_json(src / "source.json")
    for path in src.iterdir():
        if path.suffix.lower() in (".wv", ".mid", ".flac", ".wav", ".m4a", ".kfm", ".obp"):
            place(path, dest / path.name)
    place(src / "source.json", dest / "source.json")
    place(src / "analysis.json", dest / "analysis.json")
    place(timing_path(finished.zone, key), dest / "timing.json")
    place(database_path().parent / "editions" / (key + ".json"), dest / "editions" / (key + ".json"))
    parts = reviewed_path(finished.root, src.name)
    if parts.parent.is_dir():
        for path in parts.parent.iterdir():
            place(path, dest / "parts" / path.name)
    for part in analysis.get("extraction", {}).get("parts", {}).values():
        for field in ("audio", "midi", "backing"):
            if part.get(field):
                name = part[field]
                place(src / name, files.local(dest, name))
    files.write_json(dest / "song.json", dict(id=key, title=row["title"], artist=row["artist"],
                     chant=row["chant"], seconds=source["seconds"], analysis="analysis.json",
                     backing="backing.wv", drums="drums.wv", guide="guide.wv", midi="all-parts.mid",
                     revision=row["revision"], mediaRevision=str(finished.media_stamp(key)) + ("-word-form-v1" if finished._infer_word_form(analysis) else "")))


def export_originals(library, zone):
    finished = FinishedRecordings.for_zone(zone)
    ids = {}
    for row in finished.library():
        if row.get("playlist"):
            export_extraction(library, finished, row)
        else:
            ids[row["key"]] = row["id"]
    print("Packaged extracted recordings", flush=True)
    export_editions(library, zone, ids)
    place(Path(__file__).with_name("sweet-dreams-arp.json"), library / "Scores/sweet-dreams-arp.json")
    for name in ("soundfont.sf2", "desk-library.json"):
        place(zone / name, library / "Scores" / name)
    for item in (zone / "assets").glob("*.mid"):
        place(item, library / "Scores" / "assets" / item.name)
    print("Packaged full recordings and cuts", flush=True)
    from library import IMPORTS
    files.write_json(library / "History" / "Prepared.json", sorted(
        [p.parent.name + "/full" for p in IMPORTS.glob("*/song.json")] +
        ["playlist-" + p.parent.name for p in finished.root.glob("*/complete.json")]))


def export_editions(library, zone, ids, *, published=None):
    songs = calibrated_catalog(catalog())
    families = defaultdict(list)
    for song in songs.values():
        families[family_key(song)].append(song)
    for key in backing_loops(songs):
        if published is not None and key not in published:
            continue
        song = songs[key]
        dest = folder(library, song)
        rec = ids.get(key, key.replace("/", "-"))
        paths = {}
        parents = {playback_files(song)[0].parent:dest}
        def audio_file(src):
            if src not in paths:
                parent = parents.setdefault(src.parent, dest / "cuts" / str(len(parents)))
                target = parent / src.name
                place(src, target)
                paths[src] = str(target.relative_to(dest))
            return paths[src]
        entries = []
        for cut in families[family_key(song)]:
            entry = {k:v for k,v in cut.items() if k not in ("bed", "importRequest")}
            backing, drums = playback_files(cut)
            entry.update(bed=backing, drums=drums)
            for field, src in entry.items():
                if isinstance(src, Path):
                    entry[field] = audio_file(src)
            for sidecar in backing.parent.glob("backing*"):
                if sidecar.suffix in (".mid", ".json", ".gz"):
                    place(sidecar, (dest / entry["bed"]).with_name(sidecar.name))
            for kfm_name in ("melodic.kfm", "melodic.obp"):
                kfm_src = backing.parent / kfm_name
                if kfm_src.is_file():
                    place(kfm_src, (dest / entry["bed"]).with_name(kfm_name))
            ext_dir = backing.parent / "extraction"
            if ext_dir.is_dir():
                for ext_file in ext_dir.iterdir():
                    if ext_file.suffix.lower() in (".wav", ".flac", ".wv", ".kfm", ".obp"):
                        place(ext_file, (dest / entry["bed"]).parent / "extraction" / ext_file.name)
            entries.append(entry)
        if key in ids:
            score = load_song(zone, rec)
            score.pop("_soundfont", None)
            stems = score.pop("_stems")
            score["stems"] = {role:audio_file(Path(path)) for role,path in stems.items()}
            for role, path in stems.items():
                src_p = Path(path)
                for ext in (".kfm", ".obp"):
                    kfm_src = src_p.with_suffix(ext)
                    if kfm_src.is_file():
                        place(kfm_src, (dest / score["stems"][role]).with_suffix(ext))
            if "drums" in stems:
                backing = Path(stems["drums"]).with_name("backing.wav")
                if backing.is_file():
                    score["stems"]["backing"] = audio_file(backing)
            files.write_json(dest / "score.json", score)
        if key == "Sweet Dreams":
            for name in ("guide-timing.json", "clean-vocal.wav"):
                place(zone.parent.parent / "chants-lbd/sources/Sweet_Dreams" / name, dest / "continuous" / name)
        files.write_json(dest / "song.json", dict(id=rec, key=key, title=song["title"],
                         artist=song.get("artist",""), editions=entries,
                         score="score.json" if key in ids else None))


def receive_new(library, zone):
    """The existing Add Song and batch workers publish once. A deleted song stays deleted."""
    from library import IMPORTS
    marker = library / "History" / "Prepared.json"
    if not marker.exists():
        return
    known = set(files.read_json(marker))
    legacy = FinishedRecordings(zone.parent.parent / "private/playlist-extraction/recordings", zone)
    added = {p.parent.name + "/full" for p in IMPORTS.glob("*/song.json")} - known
    completed = {"playlist-"+p.parent.name for p in legacy.root.glob("*/complete.json")} - known
    if not (added or completed):
        return
    if added:
        ids = {row["key"]:row["id"] for row in legacy.library() if not row.get("playlist")}
        export_editions(library, zone, ids, published=added)
        known.update(added)
    if completed:
        for row in legacy.catalog():
            if row["id"] in completed:
                export_extraction(library, legacy, row)
                known.add(row["id"])
    files.write_json(marker, sorted(known))


def export_works(library, state):
    from song_builder_desk import _synthesize_oke
    store = VersionStore(database_path(), read_only=True)
    with closing(store.connect()) as db:
        db.execute("BEGIN")
        files.archive_reviews(library, db)
        for raw, in db.execute("SELECT draft FROM versions ORDER BY created"):
            d = json.loads(raw)
            files.archive_version(library, store, db, d)
            if d.get("deskRender"):
                continue
            sources = store.sources(d["id"], audio=False)
            lead = sources[d["song"]]
            text = d.get("oke") or _synthesize_oke(d, lead, sources)
            files.publish(library, text, d["name"], d["id"], lead["title"])
    session = files.read_json(state) if state.is_file() else {}
    pieces = session.get("oke_pieces", {})
    previous = state.parent / "pieces"
    saved = set()
    for key, piece in pieces.items():
        rel = key.split(":",1)[-1] + ".oke"
        src = files.local(previous, ("imported/" if key.startswith("arr:") else "") + rel)
        if src.exists() and src.read_text() == piece["text"]:
            saved.add(src)
        target = files.available(library / "Arrangements" / (files.safe_name(piece["title"]) + ".oke"))
        files.save_file(library, target, piece["text"])
        if piece.get("version"):
            files.remember(library, target, piece["version"], piece["text"])
    for src in files.files(previous, ".oke"):
        if src not in saved:
            target = files.available(library / "Arrangements" / src.relative_to(previous))
            place(src, target)
    files.write_json(library / "Mixes.json", {k:session[k] for k in files.MIX_KEYS if k in session})
    print("Archived versions, settings and media", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--state", type=Path, default=Path.home()/".config/karaoke-playground-four/session.json")
    args = parser.parse_args()
    dest = args.destination
    if files.root():
        parser.error("An active disk library already exists")
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    for name in ("Songs", "Arrangements", "Sounds", "Chants"):
        (dest / name).mkdir()
    data = Path(os.environ.get("KARAOKE_DATA", "/mnt/storage/holmes-karaoke"))
    zone = Path(os.environ.get("KARAOKE_MIDI_ZONE", data / "tracks/midi-zone"))
    export_originals(dest, zone)
    export_works(dest, args.state)
    examples = Path(__file__).resolve().parents[1] / "examples"
    for src in (examples / "sounds").glob("*.sound"):
        place(src, dest / "Sounds" / src.name)
    for src in (examples / "parts").glob("*.oke"):
        place(src, dest / "Arrangements" / "Named parts" / src.name)
    print("Ready", dest)


if __name__ == "__main__":
    main()
