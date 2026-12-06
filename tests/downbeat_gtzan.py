"""Evaluate the first three available GTZAN clips per genre against published beat labels."""
import json
from pathlib import Path
import subprocess

from audit_downbeats import compare
from downbeats import BeatTracker

AUDIO = "https://huggingface.co/datasets/storylinez/gtzan-music-genre-dataset/resolve/ddc37600cb4de661f1b6ba707dfcca45f56af6ee"
LABELS = "https://raw.githubusercontent.com/TempoBeatDownbeat/gtzan_tempo_beat/fd9cafdebb6426fee41c3718791be61306323dd7/beats"
CLIPS = dict(blues=[0, 2, 3], classical=[0, 1, 3], country=[1, 2, 3], disco=[1, 2, 3],
             hiphop=[0, 1, 3], jazz=[0, 1, 2], metal=[1, 2, 3], pop=[0, 1, 2],
             reggae=[0, 1, 2], rock=[1, 3, 4])


def fetch(url, path):
    if not path.is_file():
        tmp = path.with_suffix(".part")
        subprocess.run(["curl", "-fsSL", "--retry", "3", url, "-o", tmp], check=True)
        tmp.replace(path)


def main():
    folder = Path("build/gtzan")
    folder.mkdir(parents=True, exist_ok=True)
    model = BeatTracker()
    results = {}
    for genre, numbers in CLIPS.items():
        for number in numbers:
            slug = f"{genre}.{number:05}"
            audio = folder / (slug + ".wav")
            labels = folder / (slug + ".beats")
            fetch(f"{AUDIO}/{genre}/{audio.name}", audio)
            fetch(f"{LABELS}/gtzan_{genre}_{number:05}.beats", labels)
            reference = [float(t) for t, beat in (line.split() for line in labels.read_text().splitlines())
                         if beat == "1"]
            results[slug] = compare(reference, model.measure(audio)["downbeats"])
            print(slug, results[slug], flush=True)
    report = Path("build/evidence/gtzan-downbeats.json")
    report.parent.mkdir(exist_ok=True)
    report.write_text(json.dumps(results, indent=2))
    scores = [s["f1"] for s in results.values() if s["f1"] is not None]
    print(f"Mean track F1 {sum(scores)/len(scores):.3f} on {len(scores)} labeled clips")
    if len(scores) < 20 or sum(scores)/len(scores) < .60:
        raise SystemExit("GTZAN downbeat regression")


if __name__ == "__main__":
    main()
