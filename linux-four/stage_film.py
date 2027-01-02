"""Film the game stage: the real desk sings an .oke with its test vocals, and the stage draws it.

The desk, the engine and the stage run exactly as they do in a room, but frame by frame, so the
picture and the sound match to the sample however long each frame takes.
"""
import argparse
import ctypes as C
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile

from oke_bounce import RATE, bounce

FPS = 60
STEP = RATE // FPS
FRAME = 2840  # sizeof(stage::FeedFrame)


class Tap:
    """Writes one block of shared memory for each picture, and what the desk said before it."""

    def __init__(self, stem, theme=None):
        self.feed = stem.with_suffix(".feed").open("wb")
        self.script = stem.with_suffix(".jsonl").open("w", encoding="utf-8")
        self.theme, self.frames, self.marks = theme, 0, []
        self.block = C.create_string_buffer(FRAME)

    def open(self, desk, wait):
        from gi.repository import GLib
        show = self.show = desk.stage_show
        self.desk = desk
        if self.theme:
            show.session["stage_theme"] = self.theme
        desk.audio.call("stage_open", None)
        show.connect(self.say)
        desk.tick()
        wait(lambda: (desk.tick(), not show.studies.jobs)[1], 300, "Studying the vocals")
        del GLib

    def say(self, raw):
        message = json.loads(raw)
        self.script.write(json.dumps(dict(message, frame=self.frames), ensure_ascii=False) + "\n")

    def heard(self, written, lo, hi):
        call = self.desk.audio.call
        call("stage_pump")
        if written is None:
            return
        while self.frames * STEP < written + hi - lo:
            call("stage_frame", self.block)
            bar, rate = struct.unpack_from("<dd", self.block, 16)
            struct.pack_into("<d", self.block, 16, bar + rate * (lo + self.frames * STEP - written) / RATE)
            self.feed.write(self.block.raw)
            self.frames += 1

    def close(self):
        self.feed.close()
        self.script.close()


def draw(stem, output, size=(1920, 1080), theme=None, seconds=None, witness=None, callouts=None, pointer=None, theme_fx=None):
    """Draw a recorded performance with one theme. `witness` is a file for what could be read in each frame."""
    from stage_show import PROJECT, godot, presents_from_gpu
    env = dict(os.environ)
    if not presents_from_gpu():
        env["MESA_VK_WSI_DEBUG"] = "sw"
    with tempfile.TemporaryDirectory(prefix="film-project-") as work:
        # The movie writer ignores --resolution. It films at the size of the project.
        for part in PROJECT.iterdir():
            (Path(work) / part.name).symlink_to(part)
        (Path(work) / "override.cfg").write_text(
            f"[display]\nwindow/size/viewport_width={size[0]}\nwindow/size/viewport_height={size[1]}\n")
        command = [str(godot()), "--path", work, "--audio-driver", "Dummy", "--write-movie", str(output), "--fixed-fps", str(FPS)]
        if seconds:
            command += ["--quit-after", str(round(seconds * FPS))]
        command += ["--", f"--film={stem}"] + ([f"--theme={theme}"] if theme else []) + ([f"--witness={witness}"] if witness else [])
        command += [f"--callouts={callouts}"] if callouts else []
        command += [f"--pointer={pointer}"] if pointer else []
        if theme_fx is not None:
            joined = ",".join(theme_fx) if isinstance(theme_fx, (list, tuple, set)) else str(theme_fx)
            command += [f"--theme-fx={joined}"]
        done = subprocess.run(command, env=env, capture_output=True, text=True)
    noise = [line for line in (done.stdout + done.stderr).splitlines() if "ERROR" in line or "error" in line.lower()]
    if done.returncode or noise:
        raise SystemExit("The stage could not draw this film:\n" + "\n".join((done.stdout + done.stderr).splitlines()[-40:]))


def main():
    parser = argparse.ArgumentParser(prog="film-stage", description=__doc__.split("\n")[0])
    parser.add_argument("source", type=Path, metavar="FILE.oke")
    parser.add_argument("output", type=Path, metavar="OUT_DIR")
    parser.add_argument("--bars", required=True, metavar="A..B")
    parser.add_argument("--theme", action="append", default=[], help="draw this theme; repeat it for more")
    parser.add_argument("--callouts", choices=("auto", "on", "off"), help="praise and cue words, instead of what the song says")
    parser.add_argument("--pointer", choices=("auto", "on", "off"), help="the hand that follows the words, instead of what the song says")
    parser.add_argument("--theme-fx", help="comma-separated optional theme effects to enable (e.g. blast,well)")
    parser.add_argument("--size", default="1920x1080")
    parser.add_argument("--record-only", action="store_true", help="keep the performance and draw nothing")
    args = parser.parse_args()
    bars = tuple(int(n) for n in args.bars.split(".."))
    args.output.mkdir(parents=True, exist_ok=True)
    stem = (args.output / "stage").resolve()
    tap = Tap(stem)
    try:
        report = bounce(args.source, args.output, bars, tap=tap)
    finally:
        tap.close()
    print(f"{report['seconds']:.1f} s, {tap.frames} frames")
    if args.record_only:
        return
    size = tuple(int(n) for n in args.size.split("x"))
    for theme in args.theme or ["classic"]:
        film = args.output / f"{theme}.mp4"
        with tempfile.TemporaryDirectory(prefix="film-stage-") as work:
            raw = Path(work) / "film.avi"
            draw(stem, raw, size, theme, callouts=args.callouts, pointer=args.pointer,
                 theme_fx=args.theme_fx.split(",") if args.theme_fx is not None else None)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-i", str(args.output / "full.wav"), "-map", "0:v", "-map", "1:a",
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                            "-shortest", "-movflags", "+faststart", str(film)], check=True)
        print(film)


if __name__ == "__main__":
    main()
