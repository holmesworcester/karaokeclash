"""Project a reviewed multi-part performance onto the desk's cut grids, retaining earlier scores."""

from pathlib import Path
import argparse
import json

from reviewed_arrangement import build


def layers(parts):
    result = {key: dict(notes=[], pan={}) for key in ("bass", "piano", "guitar", "other", "choir", "lead")}
    for index, p in enumerate(parts):
        name = p["name"]
        label = name.lower()
        if "bass" in label:
            role = "bass"
        elif "lead vocal" in label:
            role = "lead"
        elif "backing vocal" in label or "choir" in label:
            role = "choir"
        elif "piano" in label:
            role = "piano"
        elif "guitar" in label:
            role = "guitar"
        else:
            role = "other"
        if result[role]["notes"]:
            role = f"instrument-{index}"
        pos = (p["pan"] - 63.5) / 63.5
        result[role] = dict(
            name=name,
            program=p["program"],
            notes=p["notes"],
            pan={str(n[2]): pos for n in p["notes"]},
        )
        if name == "Upper violin hook":
            result[role]["volume"] = 110
    return result


def stage(folder, destination, metadata, parts, prior_files=None):
    if "full_grid" in metadata:
        sections = {cut["id"]: cut["sections"] for cut in metadata["cuts"]}
        metadata = dict(sections=sections, downbeats=metadata["full_grid"])
    return build(folder, destination, metadata, layers(parts), previous_files=prior_files)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("folder", "destination", "metadata", "parts"):
        cli.add_argument(name, type=Path)
    cli.add_argument("--previous-files", type=Path, help="Cut ID to previous exported MIDI path")
    args = cli.parse_args()
    stage(
        args.folder,
        args.destination,
        json.loads(args.metadata.read_text()),
        json.loads(args.parts.read_text()),
        json.loads(args.previous_files.read_text()) if args.previous_files else None,
    )
