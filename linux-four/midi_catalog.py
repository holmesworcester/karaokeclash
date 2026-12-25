"""Select published MIDI arrangements and preserve superseded song manifests and assets."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

from import_queue import CURRENT_PLAN

MODELS = ("dettato", "dettato-raw", "dettato-pilot")
PIPELINE_PARTS = ("all", "focus", "extra", "melody", "backing")


def exempt(song):
    artist = song.get("artist", "").casefold().strip()
    title = song.get("title", "").partition(" · ")[0].casefold().strip()
    return artist == "daft punk" or (artist == "kanye west" and title == "stronger")


def current_song(song):
    cuts = song.get("cuts")
    full = next((c for c in cuts if c["id"] == "full"), {}) if isinstance(cuts, list) else {}
    return any(e.get("plan") == CURRENT_PLAN and e.get("arrangementMidi")
               for e in (song.get("extraction") or {}, full.get("extraction") or {}))


def retired_practice(cut):
    key = cut["id"].rsplit("/", 1)[-1]
    return ((key == "full" and cut["id"] != "full" and cut.get("label") == "Full song")
            or key in ("main", "teaser") or bool(re.fullmatch(r"hook-\d+|section-\d+", key))
            or bool(re.match(r"^(?:Main|Teaser)(?:$|\s*[·—])", cut.get("label", ""), re.I)))


def allowed(version):
    return version["id"] in MODELS or (version.get("sourcePlan") == CURRENT_PLAN
                                        and version["id"] in PIPELINE_PARTS)


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        try:
            stream.write(data)
            stream.flush()
            os.fchmod(stream.fileno(), 0o644)
            os.fsync(stream.fileno())
            stream.close()
            os.replace(stream.name, path)
        finally:
            Path(stream.name).unlink(missing_ok=True)


def encoded(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()


def desk_cues(cut, timing=None):
    """Use the same launch rules for an exported cut and a later beat review."""
    bars = cut["bars"]
    sections = cut.get("lyricSections", [])
    if timing is not None:
        from song_builder_audio import sections_from_cut
        bars = timing["bars"]
        sections = [dict(label=s["label"], first=s["startBar"], end=s["endBar"])
                    for s in sections_from_cut(cut, timing)]
    onset = cut.get("musicStart", 0)
    opening = next((t for i, t in enumerate(bars)
                    if i + cut.get("firstBar", 1) >= 1 and onset <= t < cut["seconds"]), onset)
    return dict(opening=opening, sections=[
        dict(label=s["label"], start=max(0, bars[s["first"]]), end=min(cut["seconds"], bars[s["end"]]))
        for s in sections])


def archive_catalog(site, archive):
    if archive.resolve().is_relative_to(site.resolve()):
        raise ValueError("Choose a private archive outside the published site")
    listing = json.loads((site / "library.json").read_bytes())
    output, desk, seen, edits = [], {}, set(), {}
    for entry in listing:
        path = site / "songs" / (entry["id"] + ".json")
        data = path.read_bytes()
        song = json.loads(data)
        cuts, scores = [], {}
        changed = False
        for cut in song["cuts"]:
            old = cut["versions"]
            keep = old if exempt(song) else [v for v in old if allowed(v)]
            if not exempt(song):
                keep.sort(key=lambda v: 0 if v["id"] == "all" else 1 if v["id"] == "dettato" else 2)
            if keep != old or not keep or (retired_practice(cut) and not cut.get("retiredPractice")):
                changed = True
                for v in old:
                    asset = v["asset"]
                    if asset in seen:
                        continue
                    if not re.fullmatch("[0-9a-f]{24}", asset):
                        raise ValueError(f"Invalid MIDI asset {asset}")
                    for suffix in (".mid", ".json"):
                        name = asset + suffix
                        payload = (site / "assets" / name).read_bytes()
                        if suffix == ".mid" and hashlib.sha256(payload).hexdigest()[:24] != asset:
                            raise ValueError(f"MIDI checksum mismatch for {asset}")
                        target = archive / "assets" / name
                        if not target.exists():
                            atomic(target, payload)
                        elif target.read_bytes() != payload and suffix == ".mid":
                            raise ValueError(f"Damaged archive asset {asset}")
                    seen.add(asset)
            if not keep:
                continue
            active = dict(cut, versions=keep)
            if retired_practice(cut):
                active["retiredPractice"] = True
                changed |= not cut.get("retiredPractice")
            cuts.append(active)
            compact = dict(start=cut.get("start", 0), seconds=cut["seconds"],
                           versions=[{k:v[k] for k in ("id","asset","label")} for v in keep if allowed(v)])
            if cut["id"] == "full":
                compact.update(desk_cues(cut))
            if "backingStamp" in cut:
                compact["backingStamp"] = cut["backingStamp"]
            scores[cut["id"]] = compact
        active_ids = [c["id"] for c in cuts if not c.get("retiredPractice")]
        if changed or not active_ids:
            backup = archive / "songs" / entry["id"] / (hashlib.sha256(data).hexdigest() + ".json")
            if not backup.exists():
                atomic(backup, data)
            edits[path] = (data, encoded(dict(song, cuts=cuts)) if active_ids else None)
        if active_ids:
            output.append(dict(entry, activeCuts=active_ids))
            desk[entry["key"]] = scores
    # Every replacement and asset is recoverable before changing discovery or player manifests.
    for path, (original, _) in edits.items():
        if path.read_bytes() != original:
            raise RuntimeError(f"{path.name} changed during archiving; rerun against the current catalog")
    for path, (_, data) in edits.items():
        if data is not None:
            atomic(path, data)
    atomic(site / "desk-library.json", encoded(desk))
    atomic(site / "library.json", encoded(output))
    for path, (_, data) in edits.items():
        if data is None:
            path.unlink(missing_ok=True)
            (site / "patterns" / (path.stem + ".html")).unlink(missing_ok=True)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    print(f"{len(archive_catalog(args.site, args.archive))} songs published")
