"""Stand-ins for the films behind some themes, so that a test needs nobody's footage: a restless, colorful
picture in four windows, cut as film.json says but a few seconds long."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import stage_films

SIZE, SECONDS, RATE = (480, 270), 16, 30


def themes():
    return sorted(path.parent.name for path in stage_films.THEMES.glob("*/film.json"))


def make(folder):
    """A film for every theme that has one. All of them are the same file."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    one = folder / "one.mp4"
    wide, high = SIZE[0] // 2, SIZE[1] // 2
    source = f"testsrc2=s={wide + wide % 2}x{high + high % 2}:r={RATE}:d={SECONDS}"
    graph = f"{source},split=4[a][b][c][d];[b]hue=h=90*t[b];[c]negate[c];[d]hue=h=180:s=1.4[d];[a][b][c][d]xstack=grid=2x2,scale={SIZE[0]}:{SIZE[1]},format=yuv420p[p]"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-filter_complex", graph, "-map", "[p]", "-c:v", "libx264", "-preset", "veryfast", "-g", str(2 * RATE),
                    "-colorspace", "bt709", "-color_range", "tv", str(one)], check=True)
    frames = SECONDS * RATE
    for name in themes():
        about = json.loads((stage_films.THEMES / name / "film.json").read_text(encoding="utf-8"))
        then = about.get("then", "")
        half = frames // 2
        card = {"rate": [RATE, 1], "size": list(SIZE), "frames": frames, "then": then,
                "scenes": [{"at": 0, "frames": half, "name": "first", "opens": True}, {"at": half, "frames": frames - half, "name": then or "second", "opens": not then}]}
        (folder / f"{name}.json").write_text(json.dumps(card), encoding="utf-8")
        shutil.copyfile(one, folder / f"{name}.mp4")
    return folder


def stand_in(folder):
    """Use them, unless KARAOKE_FILM_FOLDER already names the real ones."""
    if not os.environ.get("KARAOKE_FILM_FOLDER"):
        os.environ["KARAOKE_FILM_FOLDER"] = str(make(folder))
        return True
    return False
