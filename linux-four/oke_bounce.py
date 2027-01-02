"""Render an .oke file to WAVs through the operator desk, with its test vocals on.

The take is compiled, loaded and played exactly as the desk does it. Only the clock is
different: this file pulls audio from the native engine instead of a sound card, and
runs the desk's control tick after every 35 ms of music.
"""
import argparse
from contextlib import closing, suppress
import ctypes
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import time
from unittest.mock import patch

import numpy as np

RATE = 48000
BLOCK = 240
TICK = 7 * BLOCK  # The desk's 35 ms control tick.
MICS = "BCDA"  # The desk's lanes in order. A is Blue on the fourth input.
OVERDRIVEN = .002  # The share of a voice's samples that may be bent before a bounce says so.
SETTLE = 2  # Bars played and thrown away before a range, so tails and compressors are already running.


class Wave:
    """Stereo 32-bit float. A return can pass full scale before the output limiter."""
    def __init__(self, path):
        self.path, self.frames = path, 0
        self.file = path.open("wb")
        self.header()

    def header(self):
        size = 8 * self.frames
        self.file.seek(0)
        self.file.write(struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + size, b"WAVE", b"fmt ", 16, 3, 2,
                                    RATE, 8 * RATE, 8, 32, b"data", size))

    def write(self, left, right):
        self.file.write(np.column_stack((left, right)).astype("<f4").tobytes())
        self.frames += len(left)

    def close(self):
        self.header()
        self.file.close()


def private_library(source):
    """Compile beside the library: read its songs, and keep every take and cache out of it."""
    source = source.resolve()
    name = hashlib.sha256(str(source).encode()).hexdigest()[:16]
    cache = Path(os.environ.get("KARAOKE_BOUNCE_CACHE", tempfile.gettempdir())) / f"bounce-oke-{name}"
    library = cache / "Karaoke"
    for folder in ("Arrangements", "History"):
        (library / folder).mkdir(parents=True, exist_ok=True)
    for folder in ("Songs", "Scores", "Sounds", "Chants"):
        if (source / folder).is_dir():
            with suppress(FileExistsError):
                (library / folder).symlink_to(source / folder)
    return cache, library


def load(desk, version, *, hold_passes=1):
    desk.offline = True
    from gi.repository import GLib
    context = GLib.MainContext.default()

    def wait(done, seconds, what):
        stop = time.monotonic() + seconds
        while not done():
            if time.monotonic() > stop:
                raise SystemExit(f"{what} took too long. {desk.info} {' '.join(filter(None, desk.test.messages))}")
            while context.pending():
                context.iteration(False)
            time.sleep(.005)
    desk.load_built_version(version)
    wait(lambda: desk.preparing_version is None and (desk.ready or "unavailable" in desk.info), 300, "Opening the take")
    if not desk.ready:
        raise SystemExit(desk.info)
    if hold_passes <= 1:
        # `hold bars` pauses progression until released; default bounces play straight through once.
        desk.sections.disable_holds()
    if desk.sections.loop.get_active() and desk.sections.active_hold is None:
        # `repeat` limits the transport to its range. A bounce chooses its own.
        desk.sections.loop.set_active(False)
        desk.tick()
    return wait


def readable(values):
    """The desk counts filter frequencies in semitones above 20 Hz. Write them in Hz."""
    from performance_controls import MIC_EFFECTS
    rest = {key: rest for key, _, unit, _, _, rest, _ in MIC_EFFECTS if unit == "Hz"}

    def hz(key, value):
        if value is None:
            return "room"
        if isinstance(value, list):
            return [hz(key, v) for v in value]
        return "off" if value == rest[key] else f"{20 * 2 ** (value / 12):.0f} Hz"
    return {key: hz(key, value) if key in rest else value for key, value in values.items()}


def bounce(source, output, bars=None, only="", inputs=None, live=None, tap=None, studio=False, hold_passes=1, two_player=False, force_midi=False):
    inputs, live = inputs or {}, live or {}
    if two_player and (inputs.keys() | live.keys()) - {"A", "B"}:
        raise ValueError("Two-player inputs must be Red (B) or Blue (A)")
    from audio import FP, decode
    import karaoke_files
    library = karaoke_files.root()
    if not library:
        raise SystemExit("Set KARAOKE_LIBRARY to a folder library")
    cache, private = private_library(library)
    text = source.read_text(encoding="utf-8")
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="bounce-oke-") as work, patch.dict(
        os.environ, KARAOKE_LIBRARY=str(private), KARAOKE_SONG_BUILDER_DB=str(cache / "versions.sqlite3"),
        KARAOKE_STATE=str(Path(work) / "session.json"), KARAOKE_IMPORTS=str(Path(work) / "songs"),
    ):
        import oke
        try:
            saved = oke.save_text(text, source.stem, desk_render=True, directory=source.resolve().parent)
        except ValueError as error:
            raise SystemExit(f"{source}: {error}") from error
        from desk import Desk
        from desk_audio import DeskAudio
        from desk_catalog import DeskCatalog
        from library_songs import SongFolders
        # The take carries its own media, so the desk can open without reading the whole library.
        # A caller can have an open desk. Its imported STATE may include live mutes or two-player mode.
        with patch("desk.STATE", Path(work) / "session.json"), patch.object(DeskAudio, "resources"), patch.object(SongFolders, "editions", return_value={}), \
                patch.object(DeskCatalog, "scan_library", return_value=({}, {})), \
                patch.object(Desk, "open_audio", return_value=True), closing(Desk()) as desk:
            desk.force_midi = force_midi
            desk.duo_button.set_active(two_player)
            desk.mic_mix.studio.set_active(studio)
            return play(desk, saved, source, output, bars, only, {k: decode(v, 1) for k, v in inputs.items()},
                        {MICS.index(k): decode(v, 1) for k, v in live.items()}, FP, tap, hold_passes=hold_passes)


def voice_meter(desk, lane):
    """How much of a robot voice was bent by its own limiter since the last look, and its peak in dB."""
    share, peak = (ctypes.c_float * 1)(), (ctypes.c_float * 1)()
    desk.audio.call("voice_meter", lane, share, peak)
    return share[0], 20 * float(np.log10(max(peak[0], 1e-6)))


def play(desk, saved, source, output, bars, only, inputs, live, FP, tap=None, *, hold_passes=1):
    wait = load(desk, saved["id"], hold_passes=hold_passes)
    call = desk.audio.call
    take = next(iter(desk.builder_songs.values()))
    grid = take["downbeats"]
    end = take["end"]
    first, last = bars or (1, len(grid) - 1)
    if not 1 <= first <= last < len(grid):
        raise SystemExit(f"Choose bars between 1 and {len(grid) - 1}")
    start, stop = max(0., grid[first-1] if bars else 0.), min(end, grid[last] if bars else end)

    desk.test.refresh()
    wanted = set(only or "ABCD")
    lanes = [i for i in desk.test.assigned if MICS[i] in wanted and i not in live]
    for name, pcm in inputs.items():
        lane = MICS.index(name)
        key = desk.test.song_key(lane)
        desk.test.dry_sources[key] = pcm
        lanes = sorted({*lanes, lane})
    desk.test.set_inputs([i in lanes for i in range(4)], start=False)
    wait(lambda: (desk.tick(), not any(desk.test.pending) and not getattr(desk, "_drum_triggers_pending", False))[1],
         600, "Preparing the test vocals and drum triggers")
    failed = [m for m in desk.test.messages if "unavailable" in m]
    if failed:
        raise SystemExit("; ".join(failed))
    warnings = [f"{MICS[i]} uses a character voice, which needs the live GPU worker. Its return is dry here."
                for i in lanes if desk.strips[i]["voice"] >= 3]

    for lane in live:
        call("live", lane, 1)
    live = {lane: np.pad(pcm.astype("f4") / (32768 if pcm.dtype.kind == "i" else 1), (0, BLOCK)) for lane, pcm in live.items()}
    lanes = sorted({*lanes, *live})
    if tap:
        tap.open(desk, wait)
    clips = desk.backing["start"]
    settle = max(0., grid[max(0, first-1-SETTLE)]) if bars else 0.
    if hold_passes > 1 and desk.sections.active_hold is not None:
        # Start from the requested settle/start position; holds within the range will latch as reached.
        if settle < desk.backing["start"] or settle >= desk.backing["end"]:
            desk.sections.loop_off()
            desk.sections.rearm_holds(settle)
    call("transport", 1, round(max(0., settle - desk.backing["start"]) * RATE))
    desk.tick()
    call("transport", 0, 1)

    def now():
        return desk.backing["start"] + desk.playhead_position()

    names = ["full", "backing", *(f"mic-{MICS[i]}" for i in lanes)]
    channels = {"backing": 8, **{f"mic-{MICS[i]}": 2 * i for i in lanes}}
    files = {name: Wave(output / f"{name}.wav") for name in names}
    cues = sorted((e for e in take.get("micCues", []) if "until" not in e), key=lambda e: e["time"])
    applied, marks, clock = [], [], []
    hold_wraps = {}
    microphones, quiet = (FP * 4)(), np.zeros(BLOCK, "f4")
    mix, stems = np.zeros((2, BLOCK), "f4"), np.zeros((10, BLOCK), "f4")
    frames = written = 0
    position = settle
    cursor = sum(e["time"] <= position for e in cues)
    opening = [e for e in cues[:cursor]]
    upcoming = [t for t in grid if start - 1e-6 <= t <= stop + 1e-6]
    try:
        while position < stop - .5 / RATE and call("playing"):
            if frames % TICK == 0:
                desk.tick()
                while cursor < len(cues) and cues[cursor]["time"] <= position + .5 / RATE:
                    event = cues[cursor]
                    applied.append(dict(mic="ABCD"[event["mic"]], written=round(event["time"], 4),
                                        recording=round(position, 4), wav=round(written / RATE, 4),
                                        values=readable(event["values"])))
                    cursor += 1
            stems[:] = 0
            for lane, pcm in live.items():
                at = max(0, round(position * RATE))
                heard = pcm[at:at+BLOCK] if at + BLOCK <= len(pcm) else quiet
                microphones[lane] = heard.ctypes.data_as(FP)
            call("render_stems", microphones, *(x.ctypes.data_as(FP) for x in (*mix, stems)), BLOCK)
            frames += BLOCK
            after = now()
            wrapped = after < position
            loop_dur = desk.duration
            if wrapped:
                if hold_passes > 1 and desk.backing.get("loop") and desk.sections.active_hold is not None:
                    idx = desk.sections.active_hold
                    hold_wraps[idx] = hold_wraps.get(idx, 0) + 1
                    if hold_wraps[idx] >= hold_passes - 1:
                        desk.sections.loop_off()
                else:
                    break  # The end of the recording.
            # Place the first and last sample to the frame on the recording clock.
            speed = ((after + loop_dur - position) if wrapped else (after - position)) / BLOCK
            clock.append((position, written))
            if wrapped:
                lo, hi = (0, BLOCK) if start - 1e-6 <= position < stop else (BLOCK, BLOCK)
            else:
                lo = min(BLOCK, max(0, round((start - position) / speed))) if speed else 0
                hi = max(lo, min(BLOCK, round((stop - position) / speed))) if speed else BLOCK
            while upcoming and speed and not wrapped and upcoming[0] < after and lo < hi:
                at = written + max(0, round((upcoming[0] - position) / speed) - lo)
                marks.append([grid.index(upcoming.pop(0)) + 1, at / RATE])
            if not written:
                for lane in lanes:
                    voice_meter(desk, lane)  # Forget the bars played to settle.
            if lo < hi:
                files["full"].write(mix[0, lo:hi], mix[1, lo:hi])
                for name, c in channels.items():
                    files[name].write(stems[c, lo:hi], stems[c+1, lo:hi])
                if tap:
                    tap.heard(written, lo, hi)
                written += hi - lo
            elif tap:
                tap.heard(None, 0, 0)
            position = after
        heat = {lane: voice_meter(desk, lane) for lane in lanes}
    finally:
        call("transport", 0, 0)
        for file in files.values():
            file.close()

    def place(t):
        return round(float(np.interp(t, *zip(*clock))) / RATE, 4) if clock else 0.

    for lane, (share, peak) in heat.items():
        if share > OVERDRIVEN:
            warnings.append(f"{MICS[lane]} is overdriven: {share:.1%} of its robot voice is bent, {peak + 1.94:.1f} dB over. "
                            "Turn down its tal.output, its tal.eq bands or its oscillators. The fader comes too late.")

    # The engine itself opens and closes a word, on the exact sample.
    words = [dict(mic="ABCD"[e["mic"]], recording=[round(e["time"], 4), round(e["until"], 4)],
                  wav=[place(e["time"]), place(e["until"])], values=readable(e["values"]))
             for e in take.get("micCues", []) if "until" in e and "mic" in e and e["until"] > start and e["time"] < stop]
    report = dict(source=str(source.resolve()), song=saved["song"], bars=[first, last],
                  recording=[round(start, 4), round(stop, 4)], seconds=round(written / RATE, 4),
                  bpm=round(take["bpm"], 3), files={name: str(file.path) for name, file in files.items()},
                  sung={MICS[i]: "A recording, as a live mic" if i in live else desk.test.messages[i] for i in lanes},
                  # The room keeps one tempo, so a bar's place in the WAV can differ from the recording.
                  barTimes=[dict(bar=bar, recording=round(grid[bar-1], 4), wav=round(at, 4)) for bar, at in marks],
                  opening=[dict(mic="ABCD"[e["mic"]], written=round(e["time"], 4), values=readable(e["values"])) for e in opening],
                  cues=applied, words=words, warnings=warnings,
                  voices={MICS[i]: dict(bent=round(share, 5), peakDB=round(peak, 1)) for i, (share, peak) in heat.items()})
    (output / "bounce.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
    return report


def main():
    parser = argparse.ArgumentParser(prog="bounce-oke", description=__doc__.split("\n")[0])
    parser.add_argument("source", type=Path, metavar="FILE.oke")
    parser.add_argument("output", type=Path, metavar="OUT_DIR")
    parser.add_argument("--bars", metavar="A..B", help="one-based and inclusive, counted on the recording")
    parser.add_argument("--mic", action="append", default=[], choices=list("ABCD"),
                        help="sing only this mic; repeat it for more")
    parser.add_argument("--input", action="append", default=[], metavar="B=dry.wav",
                        help="sing this file instead of the extracted vocal, from the start of the recording")
    parser.add_argument("--hold-passes", type=int, default=1, metavar="N",
                        help="how many passes to play of each `hold bars` pattern before releasing (default: 1)")
    parser.add_argument("--force-midi", action="store_true", help="Use Antares Auto-Tune on vocoder parts")
    parser.add_argument("--two-player", action="store_true", help="Red instruments and Blue vocals")
    parser.add_argument("--studio-mics", action="store_true",
                        help="keep the song's own balance, like the desk's Emulate studio mics button")
    parser.add_argument("--live", action="append", default=[], metavar="B=mic.wav",
                        help="play this file into the mic itself, through its gate and automatic level")
    args = parser.parse_args()
    if args.hold_passes < 1:
        parser.error("--hold-passes must be at least 1")
    bars = None
    if args.bars:
        try:
            bars = tuple(int(n) for n in args.bars.split(".."))
            bars = bars if len(bars) == 2 else bars * 2
        except ValueError:
            parser.error("--bars takes a range such as 17..24")
    inputs, live = (dict(item.split("=", 1) for item in given) for given in (args.input, args.live))
    if (inputs.keys() | live.keys()) - set("ABCD") or inputs.keys() & live.keys():
        parser.error("--input and --live take a mic letter and a file, such as B=dry.wav, and one of them for each mic")
    began = time.monotonic()
    report = bounce(args.source, args.output, bars, "".join(args.mic), inputs, live, studio=args.studio_mics,
                    hold_passes=args.hold_passes, two_player=args.two_player, force_midi=args.force_midi)
    for warning in report["warnings"]:
        print("Warning: " + warning, file=sys.stderr)
    print(f"{report['seconds']:.1f} s in {time.monotonic() - began:.0f} s: " + ", ".join(report["files"].values()))


if __name__ == "__main__":
    main()
