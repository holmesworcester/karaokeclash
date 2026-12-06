"""Render short listening comparisons and publish the measurements from a library audit."""
import argparse
from html import escape
import json
from pathlib import Path
import subprocess

import numpy as np


def preview(audio, start, duration, clocks, dest):
    rate = 22050
    pcm = subprocess.check_output(["ffmpeg", "-v", "error", "-ss", str(start), "-i", str(audio),
                                   "-t", str(duration), "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"])
    for name, clock in clocks.items():
        mix = .54 * np.frombuffer(pcm, dtype="<f4")
        t = np.arange(rate // 15) / rate
        click = .47 * np.cos(2 * np.pi * 1250 * t) * np.exp(-55*t)
        for event in clock:
            index = round((event - start) * rate)
            if 0 <= index < len(mix):
                n = min(len(click), len(mix) - index)
                mix[index:index + n] += click[:n]
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(rate), "-ac", "1",
                        "-i", "-", "-c:a", "libmp3lame", "-q:a", "4", str(dest / (name + ".mp3"))],
                       input=mix.astype("<f4").tobytes(), check=True)


def render(library, results, web):
    rows = []
    web.mkdir(parents=True, exist_ok=True)
    for path in sorted(results.glob("*.json")):
        data = json.loads(path.read_text())
        folder = library / path.stem
        song = json.loads((folder / "song.json").read_text())
        cut = next(c for c in song["cuts"] if c["id"] == data["cut"])
        dest = web / path.stem
        dest.mkdir(exist_ok=True)
        (dest / "grid.json").write_bytes(path.read_bytes())
        bars = data["downbeats"]
        runs = data["matchingRuns"]
        run = max(runs, key=lambda r: r["endIndex"] - r["firstIndex"], default=None)
        length = run["endIndex"] - run["firstIndex"] if run else 0
        first = run["firstIndex"] if run else min(4, max(0, len(bars) - 5))
        start = max(0, bars[first] - .25) if bars else 0
        clocks = {"model": bars}
        if cut.get("downbeats"):
            clocks["catalog"] = cut["downbeats"]
        duration = min(14, bars[min(first + 4, len(bars)-1)] + .35 - start) if len(bars)>1 else 8
        preview(folder / cut["audio"] / "backing.wav", start, duration, clocks, dest)
        players = "".join(f'<label>{name}<audio controls preload="none" src="{path.stem}/{name}.mp3"></audio></label>'
                          for name in clocks)
        f1 = data["score"]["f1"]
        score = f"{f1:.0%}" if f1 is not None else "No reference"
        tempo = f'{240*length/(run["end"]-run["start"]):.1f}' if run else "—"
        rows.append(f'<tr><td><a href="{path.stem}/grid.json">{escape(song["title"])}</a><br>'
                    f'{escape(song["artist"])}<td>{score}<td>{length}<td>{tempo}<td>{start:.2f}s'
                    f'<details><summary>Listen</summary>{players}</details>')
    page = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width">
<title>Downbeat review · MIDI Zone</title><style>
body{font:16px/1.5 system-ui;margin:2rem auto;padding:0 1rem;max-width:62rem;color:#191c20}
table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:.65rem;border-bottom:1px solid #ccc}
td{vertical-align:top}audio,label{display:block;max-width:12rem}summary{cursor:pointer}p{max-width:72ch}
</style><h1>Downbeat review</h1><p>Each click marks beat one. Compare the model and catalog on the same backing.
Agreement is downbeat F1 across the recording with a 70 ms tolerance. The longest run counts consecutive
bars where both boundaries agree and Beat This detects four beats. BPM is the average over that run.
Clips begin just before the run when one exists. Select a song title for its recording-time grid and all runs.</p>
<table><thead><tr><th>Recording<th>Agreement<th>Longest run (bars)<th>BPM<th>Excerpt</thead><tbody>"""
    (web / "index.html").write_text(page + "".join(rows) + "</tbody></table></html>")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("library", "results", "web"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    render(args.library, args.results, args.web)
