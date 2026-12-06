"""Run the song-form stage against installed editions, retaining their audio and approved MIDI."""
import argparse
import json
from pathlib import Path

from backing_loops import backing_loops, calibrated_catalog
from lyric_sections import fill_section_form
from midi_catalog import archive_catalog, atomic, encoded
from playback import catalog


def backfill(site, archive):
    songs = calibrated_catalog(catalog())
    families = backing_loops(songs)
    report = []
    for entry in json.loads((site/"library.json").read_bytes()):
        if entry["key"] not in families:
            continue
        path = site/"songs"/(entry["id"]+".json")
        source = path.read_bytes()
        edition = json.loads(source)
        changed = False
        for cut in edition["cuts"]:
            choice = families[entry["key"]].get(cut["id"])
            if choice is None:
                continue
            song = songs[choice.source]
            midi = next((v for v in cut["versions"] if v["id"] == "dettato"),None)
            fields = fill_section_form(song,cut,site/"assets"/(midi["asset"]+".mid") if midi else None)
            # Published word timings and reviewed sections remain authoritative.
            for field in ("lyricPatterns","lyricSections"):
                if cut.get(field) != fields[field]:
                    cut[field] = fields[field]
                    changed = True
            if cut["id"] == "full":
                report.append((entry["id"],len(cut["lyricLines"]),len(cut["lyricSections"])))
        if changed:
            if path.read_bytes() != source:
                raise RuntimeError(f"{path.name} changed during section backfill")
            atomic(path,encoded(edition))
    archive_catalog(site,archive)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site",type=Path)
    parser.add_argument("archive",type=Path)
    args = parser.parse_args()
    report = backfill(args.site,args.archive)
    print(f"Processed {len(report)} recordings, {sum(words>0 for _,words,_ in report)} with lyrics")
    print(f"{sum(n for _,_,n in report)} Full-recording lyric sections")
    print("Without sections:", [key for key,_,n in report if not n])
