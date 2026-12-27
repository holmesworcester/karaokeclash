"""The desk singing through a real Windows VST3 in Wine. Needs scripts/install-plugin-bridge FOLDER, then --test-plugin."""
import json
import os
from pathlib import Path
import signal
import subprocess
import unittest
from unittest.mock import patch

import numpy as np

import test_voice_plugins as plugins
import test_song_parts as fixture
from plugin_controls import bridge, installed, is_windows
from test_word_effects import DRY, RATE, amplitude, level

REPO = Path(__file__).parents[1]
NAME = "TAL-Vocoder-2"
SOUND = f"""sound Robot
  voice = plugin
  plugin = "{NAME}"
"""
with patch.dict(os.environ, VST3_PATH=""):
    WINDOWS = installed().get(NAME)
READY = WINDOWS and is_windows(WINDOWS)
WHY = "Run scripts/install-plugin-bridge FOLDER, then scripts/install-plugin-bridge --test-plugin"


@unittest.skipUnless(READY, WHY)
class SameSound(plugins.PluginDesk):
    def both(self, lines):
        """One singer through the Windows build and the Linux one."""
        t = np.arange(fixture.SECONDS*RATE) / RATE
        singer = (.3*(2*(t*110 % 1)-1) * ((t > 7.2) & (t < 10))).astype("f4")
        heard = []
        for windows, path in ((True, ""), (False, str(REPO / "build/tal-vst3"))):
            with patch.dict(os.environ, VST3_PATH=path):
                self.assertEqual(is_windows(installed()[NAME]), windows)
                self.open(SOUND + "B sings DuetFixture.robot\n" + plugins.CHAIN_OFF + "  sound = Robot\n" + lines + DRY)
                self.assertEqual(self.panel(0).phase, "live", self.panel(0).message)
                heard.append(self.play(singer, 7, 4, lane=0)[0])
                self.desk.close()
                del self.desk
        windows, linux = heard
        self.assertGreater(level(linux, 1.3, 2.8), .001)
        self.assertGreater(20*np.log10(level(linux, 1, 3) / level(windows-linux, 1, 3)), 80)
        return windows

    def test_its_synth_plays_the_scored_notes_through_the_singer(self):
        out = self.both("")
        for start, on, off in ((1.3, 50, 53), (2.3, 53, 50)):  # D3 then F3.
            self.assertGreater(amplitude(out, on, start, start+.5), 4*amplitude(out, off, start, start+.5))

    def test_the_songs_carrier_reaches_its_sidechain(self):
        # This mode makes sound only while both inputs have some. The singer starts before the part does.
        out = self.both("  plugin.inputmode = on\n")
        self.assertLess(level(out, .4, .9), .01*level(out, 1.3, 1.8))


@unittest.skipUnless(READY, WHY)
class Wine(plugins.Live):
    text = SOUND + plugins.LEAD + "  plugin.source = 50%\n"  # Half a dry singer while the plug-in runs.

    def test_the_desk_plays_on_when_wine_dies_and_the_plugin_returns(self):
        self.start()
        helper = next(int(p.parent.name) for p in Path("/proc").glob("[0-9]*/stat")
                      if (f := p.read_text().rsplit(")", 1)) and "(plugin-host" in f[0] and int(f[1].split()[1]) == os.getpid())
        marker = f"KARAOKE_PLUGIN_PROCESS={helper}-".encode()
        halves = []
        for entry in Path("/proc").glob("[0-9]*/environ"):
            try:
                if marker in entry.read_bytes() and int(entry.parent.name) != helper:
                    halves.append(int(entry.parent.name))
            except OSError:
                continue
        self.assertTrue(halves)
        for pid in halves:
            os.kill(pid, signal.SIGKILL)
        out, longest = self.live(.5)
        self.assertLess(longest, 20)
        self.assertAlmostEqual(level(out, .3, .5), .3*.5**.5, delta=.01)
        self.assertEqual(self.panel().phase, "waiting")
        back, longest = self.live(6)
        self.assertEqual(self.panel().phase, "live", self.panel().message)
        self.assertAlmostEqual(level(back, 5.5, 6) / self.steady, 1, delta=.05)
        self.assertLess(longest, 20)
        run = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp") / "karaoke-plugins"
        self.assertTrue(any(run.iterdir()))
        self.assertFalse((run / str(helper)).exists())


@unittest.skipUnless(READY, WHY)
class Deadlines(unittest.TestCase):
    def test_four_windows_plugins_never_hold_the_callback(self):
        """A minute at 256 frames. The whole callback has 5,333 microseconds."""
        evidence = REPO / "build/evidence/plugin-bridge"
        evidence.mkdir(parents=True, exist_ok=True)
        bench = evidence / "bench"
        subprocess.run(["g++", "-std=c++17", "-O2", f"-I{REPO / 'native'}", REPO / "tests/plugin_voice_bench.cpp",
                        REPO / "native/PluginVoice.cpp", "-lpthread", "-o", bench], check=True)
        done = subprocess.run([bench, REPO / "scripts/plugin-host", WINDOWS, "60", "4", "inputmode=1"], text=True,
                              stdout=subprocess.PIPE)
        self.assertEqual(done.returncode, 0)
        (evidence / "deadlines.json").write_text(done.stdout)
        print(done.stdout)
        result = json.loads(done.stdout)
        self.assertEqual(result["plugins"], 4)
        self.assertGreater(result["wet"], .01)
        self.assertLess(result["p999"], 500)
        self.assertLess(result["worst"], 5333)
        # A missed block is a moment of dry voice. One in a thousand would go unnoticed.
        self.assertLess(result["missed"], 4*result["blocks"]/1000)


if __name__ == "__main__":
    unittest.main()
