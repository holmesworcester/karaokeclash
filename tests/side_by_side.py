"""Run tests in several processes at once, each with its own screen and its own files.

    /usr/bin/python3 tests/side_by_side.py test_tempo test_audio_routing.AudioRouting

It takes the names that `python3 -m unittest` takes and runs the same tests. Each process gets the next
few whenever it is done, the ones that took longest last time first. A test marked @alone measures
real time, so it runs by itself at the end. A test marked @by_theme goes through every theme of the
singers' screen, so several processes share the themes.
"""
import argparse
from collections import deque
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = Path(__file__).resolve()
TIMES = HERE.parents[1] / "build/test-times.json"
CORES = len(os.sched_getaffinity(0))
SLICE = 3.  # Seconds of short tests that a process takes at a time.
THEME_PARTS = 6
# Whatever a test may write to. Each process has a copy.
PRIVATE = "KARAOKE_STATE", "KARAOKE_SONG_BUILDER_DB", "KARAOKE_MIDI_ZONE", "KARAOKE_DATA", "KARAOKE_IMPORTS"


def alone(test):
    """This test, or every test of this class, measures real time. Nothing else runs next to it."""
    test.alone = True
    return test


def by_theme(test):
    """This test does the same for every theme that KARAOKE_STAGE_THEMES names."""
    test.by_theme = True
    return test


# In the processes that run the tests.

def flat(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flat(item)
        else:
            yield item


def found(names):
    """Every test once, in order. A name that can't be loaded stays, and fails when it is run."""
    tests = {}
    for name in names:
        for test in flat(unittest.defaultTestLoader.loadTestsFromName(name)):
            if isinstance(test, unittest.loader._FailedTest):
                tests[name] = dict(id=name, group=name)
                continue
            method, kind = getattr(test, test._testMethodName), type(test)
            tests[test.id()] = dict(id=test.id(), group=f"{kind.__module__}.{kind.__qualname__}",
                                    alone=getattr(method, "alone", False) or getattr(kind, "alone", False),
                                    by_theme=getattr(method, "by_theme", False),
                                    together="setUpClass" in {name for c in kind.__mro__[:-1] if c is not unittest.TestCase for name in vars(c)})
    return list(tests.values())


class Result(unittest.TextTestResult):
    def __init__(self, *args, **options):
        super().__init__(*args, **options)
        self.times = {}

    def startTest(self, test):
        self.begun = time.monotonic()
        super().startTest(test)

    def stopTest(self, test):
        self.times[test.id()] = time.monotonic() - self.begun
        super().stopTest(test)


def work(answers):
    """Run what the parent asks for, a line at a time. The tests' own output goes to a log."""
    for line in sys.stdin:
        ask = json.loads(line)
        if "find" in ask:
            said = found(ask["find"])
        else:
            os.environ.update(ask["env"])
            suite = unittest.defaultTestLoader.loadTestsFromNames(ask["run"])
            result = unittest.TextTestRunner(sys.stderr, verbosity=2, resultclass=Result).run(suite)
            bad = [(kind, str(test), trace) for kind, tests in (("ERROR", result.errors), ("FAIL", result.failures)) for test, trace in tests]
            bad += [("UNEXPECTED SUCCESS", str(test), "") for test in result.unexpectedSuccesses]
            said = dict(ran=result.testsRun, skipped=len(result.skipped), bad=bad, times=result.times)
        answers.write(json.dumps(said) + "\n")
        answers.flush()


# In the process that shares them out.

class Process:
    """A process that runs tests, with a screen and files of its own."""

    def __init__(self, folder, nice=0):
        folder.mkdir()
        self.log = folder / "output.log"
        env = dict(os.environ, TMPDIR=str(folder / "tmp"))
        (folder / "tmp").mkdir()
        copies = {}
        for name in sorted((name for name in PRIVATE if os.environ.get(name)), key=lambda name: len(os.environ[name])):
            shared = Path(os.environ[name])
            inside = next((copy / shared.relative_to(old) for old, copy in copies.items() if shared.is_relative_to(old)), None)
            private = inside or folder / f"{name.lower()}-{shared.name}"
            if shared.is_dir() and not inside:
                shutil.copytree(shared, private, symlinks=True)
            copies[shared] = private
            env[name] = str(private)
        # The screen goes when this thread does, however that happens.
        ready, told = os.pipe()
        self.screen = subprocess.Popen(["setpriv", "--pdeathsig", "TERM", "Xvfb", "-displayfd", str(told), "-screen", "0", "1280x1024x24", "-nolisten", "tcp"],
                                       pass_fds=[told], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.close(told)
        with os.fdopen(ready) as said:
            env["DISPLAY"] = ":" + said.readline().strip()
        if env["DISPLAY"] == ":":
            raise SystemExit("Xvfb did not start")
        env.pop("WAYLAND_DISPLAY", None)
        env.pop("XAUTHORITY", None)
        answers, theirs = os.pipe()
        with self.log.open("wb") as log:
            self.python = subprocess.Popen(["nice", "-n", str(nice), sys.executable, *(f"-W{w}" for w in sys.warnoptions), str(HERE), "--answers", str(theirs)],
                                           env=env, pass_fds=[theirs], stdin=subprocess.PIPE, stdout=log, stderr=log, text=True)
        os.close(theirs)
        self.answers = os.fdopen(answers)

    def ask(self, **what):
        """The answer, or None if the process died."""
        try:
            self.python.stdin.write(json.dumps(what) + "\n")
            self.python.stdin.flush()
        except BrokenPipeError:
            return None
        line = self.answers.readline()
        return json.loads(line) if line else None

    def close(self):
        try:
            self.python.stdin.close()
        except BrokenPipeError:
            pass
        try:
            self.python.wait(10)
        except subprocess.TimeoutExpired:
            self.python.kill()
        self.answers.close()
        self.screen.terminate()
        self.screen.wait()


def shares(tests, times):
    """What a process takes at a time: one long test, or a few short ones of the same class."""
    part, parts = map(int, os.environ.get("KARAOKE_STAGE_THEMES", "1/1").split("/"))
    out = []
    for test in tests:
        if test.get("by_theme"):
            for n in range(THEME_PARTS):
                env = {"KARAOKE_STAGE_THEMES": f"{part + parts*n}/{parts*THEME_PARTS}"}
                out.append(dict(run=[test["id"]], env=env, group=None, again=n > 0, cost=times.get(test["id"], 360.) / THEME_PARTS))
            continue
        cost = times.get(test["id"], 1.)
        last = out[-1] if out else None
        if last and last["group"] == test["group"] and (test.get("together") or last["cost"] + cost <= SLICE):
            last["run"].append(test["id"])
            last["cost"] += cost
        else:
            env = {"KARAOKE_STAGE_THEMES": os.environ.get("KARAOKE_STAGE_THEMES", "1/1")}
            out.append(dict(run=[test["id"]], env=env, group=test["group"], cost=cost))
    return deque(sorted(out, key=lambda share: -share["cost"]))


class Run:
    def __init__(self, folder):
        self.folder, self.lock, self.started = folder, threading.Lock(), 0
        self.ran = self.skipped = 0
        self.bad, self.times = [], {}

    def process(self, nice):
        with self.lock:
            self.started += 1
            folder = self.folder / str(self.started)
        return Process(folder, nice)

    def note(self, share, said, process):
        with self.lock:
            if said is None:
                code = process.python.wait()
                why = f"signal {signal.Signals(-code).name}" if code < 0 else f"exit code {code}"
                tail = process.log.read_text(errors="replace")[-3000:]
                said = dict(ran=len(share["run"]), skipped=0, times={}, bad=[("ERROR", ", ".join(share["run"]), f"The process died: {why}\n{tail}")])
            if not share.get("again"):  # One test, however many processes share its themes.
                self.ran += said["ran"]
                self.skipped += said["skipped"]
            self.bad += said["bad"]
            for name, seconds in said["times"].items():
                self.times[name] = self.times.get(name, 0.) + seconds
                part = share["env"]["KARAOKE_STAGE_THEMES"]
                print(f"{seconds:6.1f} s  {name}{f' [themes {part}]' if part != '1/1' else ''}", flush=True)
            for kind, test, _ in said["bad"]:
                print(f"{kind}: {test}", flush=True)

    def all(self, queue, at_once, nice=10):
        def follow():
            process = None
            try:
                while True:
                    with self.lock:
                        if not queue:
                            return
                        share = queue.popleft()
                    process = process or self.process(nice)
                    said = process.ask(run=share["run"], env=share["env"])
                    self.note(share, said, process)
                    if said is None:
                        process.close()
                        process = None
            except BaseException as problem:
                with self.lock:
                    self.bad.append(("ERROR", "tests/side_by_side.py", repr(problem)))
                raise
            finally:
                if process:
                    process.close()
        threads = [threading.Thread(target=follow) for _ in range(min(at_once, len(queue)))]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("tests", nargs="*")
    parser.add_argument("--at-once", type=int, default=int(os.environ.get("KARAOKE_TESTS_AT_ONCE", min(12, CORES))), help="how many processes")
    parser.add_argument("--answers", type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.answers:
        # Tests import this module by name for its marks.
        sys.path.insert(0, str(HERE.parent))
        with os.fdopen(args.answers, "w") as answers:
            work(answers)
        return 0
    begun = time.monotonic()
    try:
        times = json.loads(TIMES.read_text())
    except (OSError, ValueError):
        times = {}
    with tempfile.TemporaryDirectory(prefix="side-by-side-") as folder:
        run = Run(Path(folder))
        first = run.process(0)
        tests = first.ask(find=args.tests)
        first.close()
        if not tests:
            raise SystemExit("No tests found\n" + first.log.read_text(errors="replace")[-3000:])
        run.all(shares([t for t in tests if not t.get("alone")], times), args.at_once)
        run.all(shares([t for t in tests if t.get("alone")], times), 1, nice=0)
    took = time.monotonic() - begun
    for kind, test, trace in run.bad:
        print(f"\n{'=' * 70}\n{kind}: {test}\n{'-' * 70}\n{trace}")
    TIMES.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=TIMES.parent, delete=False) as new:
        json.dump({**times, **run.times}, new, indent=0, sort_keys=True)
    os.replace(new.name, TIMES)
    print(f"\nRan {run.ran} tests in {took:.1f}s, {args.at_once} at once. One after another: {sum(run.times.values()):.0f}s\n")
    notes = ", ".join(f"{name}={n}" for name, n in (("failed", len(run.bad)), ("skipped", run.skipped)) if n)
    print(("FAILED" if run.bad else "OK") + (f" ({notes})" if notes else ""))
    return int(bool(run.bad))


if __name__ == "__main__":
    sys.exit(main())
