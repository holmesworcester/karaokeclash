"""The listening tools notice known faults and ignore harmless changes, find a hidden double, and run from the command line."""
import json, pathlib, subprocess, sys, tempfile, unittest
import numpy as np
from scipy.io import wavfile
SKILLS = pathlib.Path(__file__).resolve().parents[1]/".agents/skills"; EAR = SKILLS/"listen-and-judge/scripts"; sys.path[:0] = [str(EAR)]
from ear import SR, compare, hear, line_up, rms      # noqa: E402
from prove import robot                              # noqa: E402
def save(path, y): wavfile.write(path, SR, (y/np.abs(y).max()*.8).astype("f4"))
def run(script, *a): return subprocess.run([sys.executable, str(script), *map(str, a)], capture_output=True, text=True)
class Listening(unittest.TestCase):
    def test_known_faults(self):
        r = run(EAR/"prove.py"); self.assertEqual(r.returncode, 0, r.stdout+r.stderr); self.assertIn("PASS", r.stdout)
    def test_same_clip_moved_and_quieter_is_the_same(self):
        x = robot(2.4); y, moved = line_up(x, np.roll(x, 2400, 0)*.3); self.assertEqual(moved, -50); o = compare(hear(y), hear(x))
        for k in ("tone", "treble", "crackle", "sides", "pitch"): self.assertLess(abs(o[k]), 1., (k, o))
    def test_command_line_says_where(self):
        with tempfile.TemporaryDirectory() as d:
            x = robot(2.4); y = x.copy(); y[int(1.02*SR):int(1.12*SR)] = 0; save(d+"/a.wav", x); save(d+"/b.wav", y); r = run(EAR/"ear.py", d+"/a.wav", d+"/b.wav", "--json"); self.assertEqual(r.returncode, 0, r.stderr); o = json.loads(r.stdout); self.assertEqual(o["worst"][0], "holes"); self.assertTrue(any(a < 1.1 and b > 1.04 for a, b in o["where"]["holes"]), o["where"])
    def test_hurts_tells_bright_from_overdriven(self):
        import hurts; x = robot(2.4); x = x/np.abs(x).max(); bent = np.clip(x*8, -1, 1); m = x.mean(1); top = np.diff(m, prepend=0); bright = np.stack([m/rms(m)+2*top/rms(top)]*2, 1)
        plain, over, shrill = ((hurts.sharpness(y/rms(y)*.08), hurts.bite(y), hurts.flat(y)) for y in (x, bent, bright))
        self.assertLess(over[2], plain[2]-3); self.assertGreater(shrill[0], plain[0]+.1); self.assertGreater(shrill[1], plain[1]+3)
    def test_finds_a_hidden_double_and_only_then(self):
        n = np.arange(int(4*SR)); x = robot(4.).mean(1); x = x+.15*rms(x)*np.random.default_rng(1).standard_normal(len(x))
        def copy(c, d): return np.interp(n-(d-(2**(c/1200)-1)*n/SR)*SR, n, x, 0, 0)
        with tempfile.TemporaryDirectory() as d:
            save(d+"/two.wav", np.stack([x+.5*copy(9, .035), x+.5*copy(-7, .010)], 1)); save(d+"/one.wav", np.stack([x, x], 1)); f = SKILLS/"mimic-a-sound/scripts/find_double.py"; two, one = run(f, d+"/two.wav"), run(f, d+"/one.wav")
        self.assertRegex(two.stdout, r"left : a copy \+9 cents"); self.assertRegex(two.stdout, r"right: a copy -7 cents"); self.assertIn("one voice each side", one.stdout, one.stdout+one.stderr)
if __name__ == "__main__": unittest.main()
