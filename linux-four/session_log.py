"""One JSON-lines file per desk session: what played, how the audio ran and what surrounded each problem."""
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import threading
import time

from audience import MIC_NAMES
from character_monitor import LiveHomer

FOLDER = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "karaoke-playground-four/sessions"
KEEP = 40
STATS_SECONDS = 60
CONTEXT_SECONDS = 10  # Problems repeat. Look at the rest of the machine this often.
SLOW_FPS = 35  # The screen aims for 60, or 40 with the simplest picture.
LONG_FRAME_MS = 100
PERIOD, XRUNS, OFFLINE, SLOWEST_US, GAP_US = range(5)


def jerky(report):
    return report["fps"] < SLOW_FPS or report["worst"] > LONG_FRAME_MS


def processes():
    """CPU ticks used so far by each process, with its name."""
    result = {}
    for path in Path("/proc").glob("[0-9]*/stat"):
        try:
            head, _, tail = path.read_text().rpartition(")")
        except OSError:
            continue
        fields = tail.split()
        if len(fields) <= 12:
            continue
        try:
            result[path.parent.name] = head.partition("(")[2], int(fields[11]) + int(fields[12])
        except ValueError:
            continue
    return result


def busiest(seconds=.5, count=6):
    before, start = processes(), time.monotonic()
    time.sleep(seconds)
    after, elapsed = processes(), time.monotonic() - start
    totals = {}
    for pid, (name, ticks) in after.items():
        used = ticks - before.get(pid, (name, ticks))[1]
        entry = totals.setdefault(name, [0, 0])
        entry[0] += used
        entry[1] += used > 0
    if elapsed <= 0:
        return []
    scale = 100 / os.sysconf("SC_CLK_TCK") / elapsed
    ranked = sorted(totals.items(), key=lambda item: -item[1][0])[:count]
    return [dict(name=name, processes=n, cpu_percent=round(ticks * scale)) for name, (ticks, n) in ranked if ticks]


def machine():
    pressure = {}
    for kind in ("cpu", "memory", "io"):
        try:
            pressure[kind] = float(Path("/proc/pressure", kind).read_text().split("avg10=")[1].split()[0])
        except (OSError, IndexError, ValueError):
            pass
    return dict(load=round(os.getloadavg()[0], 1), cores=os.cpu_count(), pressure=pressure)


def memory_work():
    """Pages the kernel has scanned to reclaim or compact memory. Either can hold a core and stall audio."""
    rows = {}
    try:
        for line in Path("/proc/vmstat").read_text().splitlines():
            parts = line.split()
            if len(parts) >= 2:
                rows[parts[0]] = parts[1]
    except OSError:
        pass
    out = {}
    for name, keys in (
        ("reclaim", ("pgscan_kswapd", "pgscan_direct")),
        ("compaction", ("compact_migrate_scanned", "compact_free_scanned")),
    ):
        total = 0
        for key in keys:
            try:
                total += int(rows.get(key, 0))
            except ValueError:
                pass
        out[name] = total
    return out


def realtime():
    """Whether this process's audio thread outranks ordinary work. None when it has not started."""
    found = None
    for task in Path("/proc/self/task").iterdir():
        try:
            if (task / "comm").read_text().startswith("data-loop"):
                found = bool(found) or os.sched_getscheduler(int(task.name)) & ~os.SCHED_RESET_ON_FORK in (
                    os.SCHED_FIFO, os.SCHED_RR)
        except OSError:
            pass
    return found


class SessionLog:
    def __init__(self, desk, folder=FOLDER):
        self.desk = desk
        folder.mkdir(parents=True, exist_ok=True)
        for old in sorted(folder.glob("session-*.jsonl"))[:1 - KEEP]:
            old.unlink(missing_ok=True)
        self.path = folder / f"session-{datetime.now():%Y%m%d-%H%M%S}-{os.getpid()}.jsonl"
        self.file = self.path.open("a", buffering=1)
        self.lock = threading.Lock()
        self.started = self.stats_at = time.monotonic()
        self.context_at = -CONTEXT_SECONDS
        self.context = None
        self.problems = {}
        self.xruns = 0
        self.late = [0] * 4
        self.takes = 0
        self.state = {}
        self.known = set()
        self.peaks = [0.] * 4
        self.screen = []
        self.screen_slow = False
        self.slowest = self.longest = 0
        self.memory = memory_work()
        try:
            version = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=Path(__file__).parent,
                                     capture_output=True, text=True, timeout=2).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            version = ""
        self.write("start", version=version or None, **machine())

    def write(self, event, **fields):
        row = dict(time=datetime.now().astimezone().isoformat(timespec="milliseconds"), event=event, **fields)
        with self.lock:
            if not self.file.closed:
                self.file.write(json.dumps(row, ensure_ascii=False) + "\n")

    def scene(self):
        """What the operator had set up."""
        d = self.desk
        from desk import VOICE_OPTIONS
        item = d.playlist.current or {}
        return dict(
            song=item.get("label"), playing=bool(d.audio.call("playing")), bpm=round(d.tempo.get_value(), 1),
            voices=[VOICE_OPTIONS.get(s["voice"], str(s["voice"])) for s in d.strips],
            muted=[MIC_NAMES[i] for i, s in enumerate(d.strips) if s["mic_muted"]],
            armed=[MIC_NAMES[i] for i in d.overdub.armed],
            recordings=[name for i, name in enumerate(MIC_NAMES) if d.overdub.playing(i)],
            soloed=[*(["Backing"] if d.session.get("backing_solo") else ()),
                    *(MIC_NAMES[i] for i, s in enumerate(d.strips) if s.get("mic_solo"))],
            gpu=["GPU behind · filtered mic" if isinstance(w, LiveHomer) and w.falling_back else status
                 for status, w in zip(d.worker_status, d.workers)], routes=list(d.routes), notice=d.info)

    def problem(self, kind, **fields):
        self.problems[kind] = self.problems.get(kind, 0) + 1
        self.write("problem", kind=kind, position=round(self.desk.elapsed(), 1), **fields,
                   scene=self.state, **machine())
        now = time.monotonic()
        if now - self.context_at >= CONTEXT_SECONDS:
            self.context_at = now
            # Reading every process takes a moment. Keep it off the desk's thread.
            self.context = threading.Thread(
                target=lambda: self.write("busiest", during=kind, processes=busiest()), daemon=True)
            self.context.start()

    def once(self, kind, active, **fields):
        """Report a lasting condition when it begins and note when it ends."""
        if active and kind not in self.known:
            self.known.add(kind)
            self.problem(kind, **fields)
        elif not active and kind in self.known:
            self.known.remove(kind)
            self.write("resolved", kind=kind)

    def poll(self):
        """Once a second on the desk's thread."""
        d = self.desk
        if d.closed:
            return False
        scene = self.scene()
        changed = {key: value for key, value in scene.items() if self.state.get(key) != value}
        self.state = scene
        if changed:
            self.write("change", position=round(d.elapsed(), 1), **changed)
        for folder in d.takes.saved[self.takes:]:
            self.write("take", folder=str(folder))
            self.takes += 1
        peaks = [d.audio.call("peak", i) for i in range(4)]
        self.peaks = [max(pair) for pair in zip(self.peaks, peaks)]
        for name, peak in zip(MIC_NAMES, peaks):
            self.once(name + " mic clipping", peak >= .99)
        late = [d.audio.call("misses", i) for i in range(4)]
        for i, (now, before) in enumerate(zip(late, self.late)):
            if now > before:
                self.problem("character voice late", mic=MIC_NAMES[i], packets=now - before)
        self.late = late
        for name, worker in zip(MIC_NAMES, d.workers):
            homer = isinstance(worker, LiveHomer)
            self.once(name + " Homer fallback", homer and worker.falling_back,
                      **(worker.counts() if homer else {}))
        if d.audio.opened:
            self.poll_audio()
        self.poll_screen()
        if time.monotonic() - self.stats_at >= STATS_SECONDS:
            self.stats()
        return True

    def poll_audio(self):
        call = self.desk.audio.call
        period = call("status", PERIOD) / 48  # ms
        xruns = call("status", XRUNS)
        slowest, gap = call("status", SLOWEST_US) / 1000, call("status", GAP_US) / 1000
        self.slowest, self.longest = max(self.slowest, slowest), max(self.longest, gap)
        memory, before = memory_work(), self.memory
        self.memory = memory
        dropped, self.xruns = xruns - self.xruns, xruns
        # Three periods are buffered. A callback later than two has eaten into the last one.
        if dropped > 0 or period and gap > 2.5 * period:
            cause = "desk too slow" if slowest > period else "audio held up"
            self.problem("dropout", xruns=dropped, cause=cause, realtime=realtime(), period_ms=round(period, 2),
                         slowest_ms=round(slowest, 2), longest_gap_ms=round(gap, 2),
                         memory_pages_scanned={key: memory[key] - before[key] for key in memory})
        self.once("audio server disconnected", bool(call("status", OFFLINE)))
        self.once("no real-time priority", realtime() is False)

    def poll_screen(self):
        """The singers' screen counts its frames every second. Write down when it turns jerky."""
        reports = self.desk.stage_show.reports
        while reports:
            report = reports.popleft()
            self.screen.append(report)
            slow = jerky(report)
            if slow and not self.screen_slow:
                self.problem("screen slow", fps=report["fps"], longest_frame_ms=report["worst"], gpu_ms=report["gpu"],
                             picture_level=report["level"], theme=report["theme"])
            self.screen_slow = slow

    def screen_stats(self):
        if not self.screen:
            return {}
        fps = [r["fps"] for r in self.screen]
        return dict(seconds=len(fps), average_fps=round(sum(fps) / len(fps), 1), lowest_fps=min(fps),
                    slow_seconds=sum(map(jerky, self.screen)),
                    longest_frame_ms=max(r["worst"] for r in self.screen), theme=self.screen[-1]["theme"])

    def stats(self, event="stats"):
        self.stats_at = time.monotonic()
        self.write(event, minutes=round((self.stats_at - self.started) / 60, 1), xruns=self.xruns,
                   problems=dict(self.problems), slowest_ms=round(self.slowest, 2),
                   longest_gap_ms=round(self.longest, 2), realtime=realtime(), mic_peaks=[round(p, 4) for p in self.peaks],
                   late_packets=self.late, screen=self.screen_stats(),
                   homer={name: w.counts()
                          for name, w in zip(MIC_NAMES, self.desk.workers) if isinstance(w, LiveHomer)},
                   **machine())
        self.peaks, self.slowest, self.longest, self.screen = [0.] * 4, 0, 0, []

    def close(self):
        if self.context:
            self.context.join(timeout=2.0)
        self.stats("end")
        with self.lock:
            self.file.close()
