"""The runner that shares the tests out to several processes. It must run every test and hide nothing."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

RUNNER = Path(__file__).with_name("side_by_side.py")
MODULE = '''
import ctypes, os, signal, time, unittest
from pathlib import Path
from side_by_side import alone, by_theme

NOTES = Path(os.environ["NOTES"])

def note(name):
    begun = time.time()
    time.sleep(.3)
    (NOTES / f"{name}-{os.getpid()}-{time.time_ns()}").write_text(f"{begun} {time.time()}")

class Good(unittest.TestCase):
    def test_a(self): note("a")
    def test_b(self): note("b")
    def test_c(self): note("c")
    def test_d(self): note("d")
    @alone
    def test_time(self): note("time")
    @unittest.skip("not here")
    def test_skipped(self): pass

class Files(unittest.TestCase):
    """What one process writes, another one does not see."""
    def test_state(self):
        state = Path(os.environ["KARAOKE_STATE"])
        self.assertFalse(state.exists())
        state.write_text("mine")
        self.assertTrue(Path(os.environ["KARAOKE_IMPORTS"], "song").exists())
        Path(os.environ["KARAOKE_IMPORTS"], "new").write_text("mine")

    def test_screen(self):
        x = ctypes.CDLL("libX11.so.6")
        x.XOpenDisplay.restype = ctypes.c_void_p
        self.assertTrue(x.XOpenDisplay(None))

class Themes(unittest.TestCase):
    @by_theme
    def test_all(self): (NOTES / f"themes-{os.environ['KARAOKE_STAGE_THEMES'].replace('/', 'of')}").write_text("")

class Bad(unittest.TestCase):
    def test_wrong(self): self.assertEqual(1, 2, "one is not two")
    def test_each(self):
        for n in range(2):
            with self.subTest(n): self.fail(f"part {n}")
    def test_raises(self): raise KeyError("lost")
    def test_dies(self): os.kill(os.getpid(), signal.SIGSEGV)
    def test_quits(self): os._exit(0)
    def test_good_neighbour(self): pass
'''


class SideBySide(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.work / "cases_here.py").write_text(MODULE)
        (self.work / "songs").mkdir()
        (self.work / "songs/song").write_text("")
        self.notes = self.work / "notes"
        self.notes.mkdir()
        (self.work / "tests").mkdir()
        # A copy, so that its record of times is not the project's.
        self.runner = self.work / "tests/side_by_side.py"
        self.runner.write_text(RUNNER.read_text())

    def run_tests(self, *names, **env):
        env = dict(os.environ, NOTES=str(self.notes), KARAOKE_STATE=str(self.work / "session.json"), KARAOKE_IMPORTS=str(self.work / "songs"),
                   PYTHONPATH=f"{self.work}:{self.work / 'tests'}", **env)
        done = subprocess.run([sys.executable, str(self.runner), "--at-once", "4", *names], env=env, capture_output=True, text=True, timeout=60)
        return done.returncode, done.stdout + done.stderr

    def test_every_test_runs_once_and_the_one_that_measures_time_runs_alone(self):
        (self.work / "build").mkdir()
        (self.work / "build/test-times.json").write_text(json.dumps({f"cases_here.Good.test_{x}": 9 for x in "abcd"}))
        code, said = self.run_tests("cases_here.Good", "cases_here.Good.test_a", "cases_here.Files")
        self.assertEqual(code, 0, said)
        self.assertRegex(said, r"Ran 8 tests in .*\n\nOK \(skipped=1\)")
        ran = {path.name.split("-")[0]: (*map(float, path.read_text().split()), path.name.split("-")[1]) for path in self.notes.iterdir()}
        self.assertEqual((sorted(ran), len(list(self.notes.iterdir()))), (["a", "b", "c", "d", "time"], 5))
        self.assertEqual(len({ran[x][2] for x in "abcd"}), 4, "Four long tests, four processes")
        self.assertLess(max(ran[x][0] for x in "abcd"), min(ran[x][1] for x in "abcd"), "They did not run side by side")
        self.assertGreaterEqual(ran["time"][0], max(ran[x][1] for x in "abcd"))
        # Nothing got out of the processes' own copies.
        self.assertFalse((self.work / "session.json").exists())
        self.assertEqual([p.name for p in (self.work / "songs").iterdir()], ["song"])
        self.assertLess(json.loads((self.work / "build/test-times.json").read_text())["cases_here.Good.test_a"], 5)

    def test_a_failure_a_crash_and_a_wrong_name_are_all_reported_and_the_rest_still_runs(self):
        (self.work / "build").mkdir()
        (self.work / "build/test-times.json").write_text(json.dumps({"cases_here.Bad.test_dies": 9, "cases_here.Bad.test_quits": 9}))
        code, said = self.run_tests("cases_here.Bad", "cases_here.Good.test_a", "no_such_module", "cases_here.Good.test_nothing")
        self.assertEqual(code, 1)
        for line in ("AssertionError: 1 != 2 : one is not two", "part 0", "part 1", "KeyError: 'lost'", "The process died: signal SIGSEGV",
                     "The process died: exit code 0", "No module named 'no_such_module'", "has no attribute 'test_nothing'"):
            self.assertIn(line, said)
        self.assertRegex(said, r"s  cases_here.Bad.test_good_neighbour")
        self.assertRegex(said, r"s  cases_here.Good.test_a")
        self.assertRegex(said, r"Ran 9 tests in .*\n\nFAILED \(failed=8\)")

    def test_the_processes_share_the_themes_and_leave_none_out(self):
        for given, count in (("1/1", 54), ("2/9", 6)):
            with self.subTest(given):
                for path in self.notes.iterdir():
                    path.unlink()
                code, said = self.run_tests("cases_here.Themes", KARAOKE_STAGE_THEMES=given)
                self.assertEqual(code, 0, said)
                self.assertRegex(said, r"Ran 1 tests in .*\n\nOK")
                parts = [tuple(map(int, re.findall(r"\d+", path.name))) for path in self.notes.iterdir()]
                part, of = map(int, given.split("/"))
                wanted = list(range(54))[part-1::of]
                self.assertEqual((sorted(n for part, parts in parts for n in range(54)[part-1::parts]), len(wanted)), (wanted, count))


if __name__ == "__main__":
    unittest.main()
