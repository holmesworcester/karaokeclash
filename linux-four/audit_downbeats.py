"""Compare detected bar starts against existing edition grids without changing playback."""
import argparse
import json
from pathlib import Path

from bar_agreement import matching_runs
from downbeats import BeatTracker


def compare(reference, predicted, tolerance=.07):
    i = j = 0
    errors = []
    while i < len(reference) and j < len(predicted):
        delta = predicted[j] - reference[i]
        if delta < -tolerance:
            j += 1
        elif delta > tolerance:
            i += 1
        else:
            errors.append(abs(delta))
            i += 1
            j += 1
    return dict(reference=len(reference), predicted=len(predicted), matched=len(errors),
                f1=2 * len(errors) / (len(reference) + len(predicted)) if reference else None)


def audit(library, output):
    detector = BeatTracker()
    output.mkdir(exist_ok=True, parents=True)
    manifests = sorted(library.glob("*/song.json"))
    if not manifests:
        raise ValueError(f"No installed song manifests in {library}")
    for manifest in manifests:
        song = json.loads(manifest.read_text())
        # Some legacy editions consist entirely of practice passages.
        cut = next((c for c in song["cuts"] if c["id"] == "full"), None)
        if cut is None:
            cut = max(song["cuts"], key=lambda c: c["end"] - c["start"])
        audio = manifest.parent / cut["audio"] / "backing.wav"
        grid = detector.measure(audio)
        score = compare(cut.get("downbeats", []), grid["downbeats"])
        name = manifest.parent.name
        (output / (name + ".json")).write_text(json.dumps(dict(title=song["title"], artist=song["artist"], cut=cut["id"], **grid, score=score,
            matchingRuns=matching_runs(cut.get("downbeats", []), grid))))
        print(name, score, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    audit(args.library, args.output)
