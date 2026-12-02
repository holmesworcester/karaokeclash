"""List the exact Full song recordings, MIDI assets and source clocks in a private MIDI Zone."""

import argparse
import json
from pathlib import Path

from backing_loops import backing_loops, calibrated_catalog
from playback import catalog


def inventory(site, sources):
    songs = calibrated_catalog(catalog())
    families = backing_loops(songs)
    result = []
    for entry in json.loads((site / "library.json").read_text()):
        key, sid = entry["key"], entry["id"]
        full = songs[families[key]["full"].source]
        cuts = json.loads((site / "songs" / (sid + ".json")).read_text())["cuts"]
        cut = next(c for c in cuts if c["id"] == "full")
        versions = {v["id"]: str(site / "assets" / (v["asset"] + ".mid")) for v in cut["versions"]}
        backing = full["carrierBacking"]
        source = sources / key.split("/")[0]
        guide = next(
            (
                p
                for p in [
                    source / "lead-voice.wav",
                    full.get("guide"),
                    backing.parent / "guide.wav",
                ]
                if p and Path(p).is_file()
            ),
            None,
        )
        phrases = [
            [min(a for a, b in marks), max(b for a, b in marks)]
            for rows in full.get("rows", {}).values()
            for _, marks in rows
            if marks
        ]
        result.append(
            dict(
                entry,
                back=str(backing),
                guide=str(guide) if guide else None,
                start=cut["start"],
                duration=cut["seconds"],
                midi=versions["all"],
                melody=versions.get("melody"),
                phrases=phrases,
                bpm=cut["bpm"],
                src=str(source),
                root=str(backing.parent),
                cuts=len(cuts),
                bars=full.get("downbeats") or [],
            )
        )
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("site", "sources", "output"):
        cli.add_argument(name, type=Path)
    args = cli.parse_args()
    args.output.write_text(json.dumps(inventory(args.site, args.sources)))
