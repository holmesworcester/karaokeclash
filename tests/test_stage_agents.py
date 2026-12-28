"""The four coding agents of the realtmux theme, read as text: their steps show where no window covers them, and long enough to read."""
import json
import subprocess
import unittest

import stage_show

SESSIONS = json.loads((stage_show.PROJECT / "themes/realtmux/sessions.json").read_text())
ABOVE = 4    # Rows of a quarter pane that stay free above a large window.


@unittest.skipUnless(stage_show.godot(), "scripts/install-godot has not run")
class Agents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        done = subprocess.run([str(stage_show.godot()), "--headless", "--path", str(stage_show.PROJECT), "-s", "tests/agents.gd"],
                              capture_output=True, text=True, timeout=60)
        cls.played = [json.loads(line[8:]) for line in done.stdout.splitlines() if line.startswith("SCREENS ")]
        cls.said = done.stdout[-500:] + done.stderr[-2000:]

    def test_each_agent_works_on_a_theme_of_its_own(self):
        self.assertEqual([it["window"] for it in self.played], ["clarke", "tmux", "mosaic", "winamp"], self.said)

    def test_a_screen_always_fills_its_pane(self):
        for it in self.played:
            for screen in it["screens"]:
                self.assertEqual(len(screen["rows"]), 24, (it["window"], screen["beat"]))

    def test_every_step_shows_above_the_window_while_somebody_sings(self):
        for it, session in zip(self.played, SESSIONS):
            tops = [" ".join(" ".join(screen["rows"][:ABOVE]).split()) for screen in it["screens"] if screen["covered"]]
            for step in session["steps"]:
                start = {"edit": "Update(%s)", "ask": "Ask · %s", "allow": "Bash command"}.get(step[0], "%s")
                start = " ".join((start % step[1] if "%s" in start else start).split()[:6])
                with self.subTest(window=it["window"], step=start):
                    self.assertGreaterEqual(sum(start in top for top in tops), 5)

    def test_a_verb_of_the_spinner_stays_long_enough_to_read(self):
        for it in self.played:
            verbs = ["".join(s["spinner"][k] for k in (0, 2, 4))[2:] for s in it["screens"] if s["spinner"] and not s["asking"]]
            changes = [k for k in range(1, len(verbs)) if verbs[k] != verbs[k - 1]]
            self.assertGreater(len(changes), 5, it["window"])
            self.assertGreaterEqual(min(b - a for a, b in zip([0] + changes, changes)), 24, it["window"])   # Half seconds.

    def test_questions_wait_in_the_quiet(self):
        for it in self.played:
            quiet = [screen["asking"] for screen in it["screens"] if not screen["covered"]]
            self.assertGreater(sum(quiet) / len(quiet), 0.4, it["window"])


if __name__ == "__main__":
    unittest.main()
