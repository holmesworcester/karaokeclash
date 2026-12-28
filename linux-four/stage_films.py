"""The films behind some of the themes on the singers' screen.

A theme with a film.json plays real video. The video itself is other people's work and large, so it
is never kept with the source: film.json says where each piece comes from and which parts to show,
and `scripts/get-stage-films` fetches the pieces and cuts them into one clean film for each theme.
A theme without its film is left off the menu.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np

THEMES = Path(__file__).resolve().parents[1] / "stage/themes"
SIZE = (1920, 1080)
CHUNK = 40      # Seconds in one piece of work. Pieces are encoded side by side.
QUALITY = "19"
BAR = 4         # Black between the four windows of a split screen, as on the television.


def folder():
    """Where the films are. stage/core/film.gd looks in the same places."""
    named = os.environ.get("KARAOKE_FILM_FOLDER")
    if named:
        return Path(named)
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "karaokeclash/films"
    if config.is_file():
        return Path(config.read_text(encoding="utf-8").splitlines()[0].strip())
    return Path.home() / ".local/share/karaokeclash/films"


def ready(theme, films=None):
    """Whether a theme can be shown: it has no film, or its film is here."""
    if not (THEMES / theme / "film.json").is_file():
        return True
    films = films or folder()
    return (films / f"{theme}.mp4").is_file() and (films / f"{theme}.json").is_file()


def plan(about):
    """Count a film.json out in frames. Each scene starts under the end of the one before it."""
    rate = Fraction(about["rate"])
    join = round(about["join"] * rate)
    scenes, at = [], 0
    for source, start, end, *name in about["scenes"]:
        frames = round((end - start) * rate)
        if frames <= 2 * join:
            raise ValueError(f"{source} {start}: a scene must be longer than its two joins")
        scenes.append({"source": source, "start": Fraction(str(start)), "frames": frames, "at": at, "name": name[0] if name else ""})
        at += frames - join
    return rate, join, scenes, at + join


def pieces(about):
    """Split a film into runs of plain picture and the joins between them: [(source, start, frames), ...]."""
    rate, join, scenes, _ = plan(about)
    work = []
    for n, scene in enumerate(scenes):
        lead = join if n else 0
        tail = join if n + 1 < len(scenes) else 0
        if lead:
            last = scenes[n - 1]
            work.append([(last["source"], last["start"] + (last["frames"] - join) / rate, join), (scene["source"], scene["start"], join)])
        at, left = lead, scene["frames"] - lead - tail
        while left > 0:
            take = min(left, round(CHUNK * rate))
            work.append([(scene["source"], scene["start"] + at / rate, take)])
            at, left = at + take, left - take
    return work


def picture(source, pad, rate, name):
    """The filters that make one source fill the screen: [0:v] in, [name] out."""
    shape = source.get("shape", "null")
    if "windows" in source:
        # Each player's window is cut out by itself, to the shape of the screen, so nothing is stretched.
        w, h = source["window"]
        wide, high = (SIZE[0] - BAR) // 2, (SIZE[1] - BAR) // 2
        parts = [f"[{pad}]{shape},split=4" + "".join(f"[{name}i{k}]" for k in range(4))]
        for k, (x, y) in enumerate(source["windows"]):
            parts.append(f"[{name}i{k}]crop={w}:{h}:{x}:{y},scale={wide}:{high}:flags=lanczos,setsar=1[{name}o{k}]")
        spots = "|".join(f"{(k % 2) * (wide + BAR)}_{(k // 2) * (high + BAR)}" for k in range(4))
        parts.append("".join(f"[{name}o{k}]" for k in range(4)) + f"xstack=inputs=4:layout={spots}:fill=black,pad={SIZE[0]}:{SIZE[1]}")
        return ";".join(parts) + f",fps={rate},format=yuv420p,setpts=PTS-STARTPTS[{name}]"
    return f"[{pad}]{shape},scale={SIZE[0]}:{SIZE[1]}:flags=lanczos,setsar=1,fps={rate},format=yuv420p,setpts=PTS-STARTPTS[{name}]"


def encode(about, files, work, target, threads=4):
    """Make one piece."""
    rate, join, *_ = plan(about)
    command = ["nice", "-n", "15", "ffmpeg", "-v", "error", "-y"]
    graph = []
    for n, (source, start, frames) in enumerate(work):
        command += ["-threads", "2", "-ss", f"{float(start):.6f}", "-t", f"{float(frames / rate) + 1:.6f}", "-i", str(files[source])]
        graph.append(picture(about["sources"][source], f"{n}:v", rate, f"p{n}"))
    if len(work) == 2:
        seconds = float(join / rate)
        graph.append(f"[p0]trim=end_frame={join},settb=1/90000[a];[p1]trim=end_frame={join},settb=1/90000[b];"
                     f"[a][b]xfade=transition=fade:duration={seconds:.6f}:offset=0,fps={rate}[p]")
    else:
        graph.append("[p0]null[p]")
    key = round(2 * rate)
    command += ["-filter_complex", ";".join(graph), "-map", "[p]", "-an", "-frames:v", str(work[0][2]), "-c:v", "libx264", "-preset", "fast",
                "-crf", QUALITY, "-pix_fmt", "yuv420p", "-g", str(key), "-threads", str(threads), "-colorspace", "bt709", "-color_primaries", "bt709",
                "-color_trc", "bt709", "-color_range", "tv", "-video_track_timescale", "90000", str(target)]
    done = subprocess.run(command, capture_output=True, text=True)
    made = count(target) if not done.returncode else 0
    if made != work[0][2]:
        raise SystemExit(f"{target.name}: {made} of {work[0][2]} frames\n{done.stderr[-2000:]}")


def count(film):
    """How many pictures a file holds."""
    said = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries", "stream=nb_read_packets",
                           "-of", "csv=p=0", str(film)], capture_output=True, text=True, check=True).stdout
    return int(said.strip().strip(",") or 0)


def card(about):
    """What the stage needs to know about a film, in the film's own frames."""
    rate, _, scenes, frames = plan(about)
    return {"rate": [rate.numerator, rate.denominator], "size": list(SIZE), "frames": frames, "then": about.get("then", ""),
            "scenes": [{"at": scene["at"], "frames": scene["frames"], "name": scene["name"],
                        "opens": scene["name"] in about["opens"] if "opens" in about else True} for scene in scenes]}


def build(theme, sources, films, workers=2):
    """Cut one theme's film."""
    about = json.loads((THEMES / theme / "film.json").read_text(encoding="utf-8"))
    files = {name: fetch(source["url"], sources, source.get("lines", 1080)) for name, source in about["sources"].items()}
    films.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f".{theme}-", dir=films) as temporary:
        temporary = Path(temporary)
        work = pieces(about)
        parts = [temporary / f"{n:04}.mp4" for n in range(len(work))]
        with ThreadPoolExecutor(workers) as pool:
            list(pool.map(lambda pair: encode(about, files, *pair), zip(work, parts)))
        (temporary / "list.txt").write_text("".join(f"file '{part}'\n" for part in parts), encoding="utf-8")
        whole = temporary / "whole.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(temporary / "list.txt"), "-c", "copy", str(whole)], check=True)
        expected = card(about)
        if count(whole) != expected["frames"]:
            raise SystemExit(f"{theme}: {count(whole)} frames instead of {expected['frames']}")
        (temporary / "card.json").write_text(json.dumps(expected, indent=1) + "\n", encoding="utf-8")
        # The film goes in place before its card, and nothing is on the menu without both.
        whole.replace(films / f"{theme}.mp4")
        (temporary / "card.json").replace(films / f"{theme}.json")
    return films / f"{theme}.mp4"


def read(film, start, seconds, rate, size, soften=0):
    """Small pictures from a part of a film: an array of frames, rows, columns, 3. `soften` blurs by so many points first."""
    soft = f"gblur=sigma={soften}," if soften else ""
    raw = subprocess.run(["nice", "-n", "15", "ffmpeg", "-v", "error", "-threads", "2", "-ss", f"{start:.4f}", "-t", f"{seconds:.4f}", "-i", str(film),
                          "-vf", f"fps={rate},{soft}scale={size[0]}:{size[1]}:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, "u1").reshape(-1, size[1], size[0], 3)


def people(model, pictures):
    """How large the largest person in each picture is, from 0 to 1, by a YOLOX model."""
    run, side = model
    found = []
    for picture in pictures:
        high, wide = picture.shape[:2]
        sheet = np.full((side, side, 3), 114, "f4")
        sheet[:high, :wide] = picture[..., ::-1]
        said = run.run(None, {run.get_inputs()[0].name: sheet.transpose(2, 0, 1)[None]})[0][0]
        grids = np.concatenate([np.stack(np.meshgrid(np.arange(side // k), np.arange(side // k)), 2).reshape(-1, 2) for k in (8, 16, 32)])
        steps = np.concatenate([np.full((side // k) ** 2, k) for k in (8, 16, 32)])
        sure = said[:, 4] * said[:, 5]
        tall = np.exp(said[:, 3]) * steps / high
        off = np.abs((said[:, 0] + grids[:, 0]) * steps / wide - .5)
        found.append(float((sure * np.clip(tall * 1.6, 0, 1) * (1.15 - .5 * np.clip(off, 0, .5)) * (sure > .3)).max()))
    return np.array(found)


def watch(theme, films, model=None, workers=2):
    """Where a camera should look: how much there is to see in each player's window, twice a second, 0 to 9.

    Nothing to see is a black or red screen (a player who is out), or a bare wall.
    The answer is kept with the theme in watch.json, because it belongs to the cut and is not a picture.
    """
    about = json.loads((THEMES / theme / "film.json").read_text(encoding="utf-8"))
    film = films / f"{theme}.mp4"
    rate, *_, frames = plan(about)
    seconds = float(frames / rate)
    if model:
        import onnxruntime
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 2
        session = onnxruntime.InferenceSession(str(model), options, providers=["CPUExecutionProvider"])
        model = session, session.get_inputs()[0].shape[2]
    wide, high = 96, 54
    # The model knows photographs. In the large square points of an old console it finds four times as many people once they are blurred.
    face = (model[1], model[1] * 9 // 16) if model else (0, 0)

    def measure(start):
        shown = read(film, start, min(20, seconds - start) + .3, 10, (2 * wide, 2 * high)).astype("f4")
        steps = min(40, int((seconds - start) * 2))
        result = np.zeros((4, steps, 4))
        faces = read(film, start, min(20, seconds - start), 2, (2 * face[0], 2 * face[1]), 4) if model else []
        for q in range(4):
            y, x = q // 2 * high, q % 2 * wide
            part = shown[:, y:y+high, x:x+wide]
            grey = part.mean(axis=3)
            moved = np.abs(np.diff(grey, axis=0)).mean(axis=(1, 2))
            red = ((part[..., 0] > 95) & (part[..., 1:].max(axis=3) < .45 * part[..., 0])).mean(axis=(1, 2))
            for n in range(steps):
                here = slice(5 * n, 5 * n + 5)
                if not len(grey[here]):
                    continue
                flat = grey[here].std(axis=(1, 2)).min()
                out = red[here].max() > .30 or grey[here].mean() < 14 or grey[here].mean() > 215 or flat < 5
                result[q, n] = moved[here].mean() if len(moved[here]) else 0, grey[here].std(axis=(1, 2)).mean(), 0, out
            if model:
                seen = people(model, faces[:steps, q // 2 * face[1]:(q // 2 + 1) * face[1], q % 2 * face[0]:(q % 2 + 1) * face[0]])
                result[q, :len(seen), 2] = seen
        return result
    with ThreadPoolExecutor(workers) as pool:
        all_ = np.concatenate(list(pool.map(measure, np.arange(0, seconds - .5, 20))), axis=1)

    def even(values):
        low, top = np.percentile(values, (15, 92))
        return np.clip((values - low) / max(1e-6, top - low), 0, 1)
    moved, detail, person, out = even(all_[..., 0]), even(all_[..., 1]), all_[..., 2], all_[..., 3] > 0
    score = .15 * moved + .10 * detail + .75 * np.clip(person * 1.5, 0, 1) if model else .65 * moved + .35 * detail
    score = np.where(out, 0, 1 + 8 * score)
    lines = ["".join(str(int(round(v))) for v in row) for row in score]
    (THEMES / theme / "watch.json").write_text(json.dumps({"every": .5, "windows": lines}, indent=1) + "\n", encoding="utf-8")
    return score


def fetch(url, sources, lines=1080):
    """The picture of one video, without its sound, from the sources folder or from where it was published.

    `lines` is how sharp a copy to get. One of 2160 lines has more of a small window left after a crop."""
    name = url.rsplit("=", 1)[-1]
    kept = sources / f"{name}.mp4"
    if not kept.is_file():
        if not shutil.which("yt-dlp"):
            raise SystemExit("yt-dlp is not installed. It fetches the videos.")
        sources.mkdir(parents=True, exist_ok=True)
        subprocess.run(["yt-dlp", "--js-runtimes", "node", "--no-playlist", "-f", f"bv*[height<={lines}]", "-S", "res,fps,vcodec:h264",
                        "--remux-video", "mp4", "-o", str(sources / "%(id)s.%(ext)s"), "--", url], check=True)
    return kept


def main():
    parser = argparse.ArgumentParser(prog="get-stage-films", description="Fetch and cut the films behind the video themes.")
    parser.add_argument("theme", nargs="*", help="only these themes")
    parser.add_argument("--films", type=Path, default=folder(), help="where the films go (now %(default)s)")
    parser.add_argument("--again", action="store_true", help="cut films that are already there")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--watch", action="store_true", help="score the four windows of these themes for the camera, instead")
    parser.add_argument("--people", type=Path, metavar="YOLOX.onnx", help="with --watch: look for people. Only for a game where the players see each other, such as goldeneye")
    args = parser.parse_args()
    known = [path.parent.name for path in sorted(THEMES.glob("*/film.json"))]
    unknown = set(args.theme) - set(known)
    if unknown:
        parser.error(f"no film for {', '.join(sorted(unknown))}. There are {', '.join(known)}")
    for theme in args.theme or known:
        if args.watch:
            score = watch(theme, args.films, args.people)
            print(f"{theme}: something to see in {[f'{share:.0%}' for share in (score > 3).mean(axis=1)]} of the time")
            continue
        if args.again or not ready(theme, args.films):
            print(f"{theme}: cutting", flush=True)
            build(theme, args.films / "sources", args.films, args.workers)
        film = args.films / f"{theme}.mp4"
        print(f"{theme}: {film} ({film.stat().st_size / 1e6:.0f} MB)", flush=True)


if __name__ == "__main__":
    main()
