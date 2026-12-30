"""The desk singing through real Windows VST3s in Wine. Needs scripts/install-plugin-bridge FOLDER, then --test-plugins."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import signal
import subprocess
import time
import unittest
from unittest.mock import patch

import numpy as np

import test_voice_plugins as plugins
import test_song_parts as fixture
from plugin_controls import bridge, installed, is_windows
from test_word_effects import DRY, RATE, amplitude, level

REPO = Path(__file__).parents[1]
TAL, GRAILLON, SUPERMASSIVE = "TAL-Vocoder-2", "Auburn Sounds Graillon 3", "ValhallaSupermassive"
# The desk would pick a Linux build of the same plug-in first, so look past any installed here.
with (patch.dict(os.environ, VST3_PATH="", KARAOKE_BRIDGE=str(bridge() or "")),
      patch.object(Path, "home", return_value=Path("/nowhere"))):
    WINDOWS = {name: path for name, path in installed().items() if is_windows(path)}
WHY = "Run scripts/install-plugin-bridge FOLDER, then scripts/install-plugin-bridge --test-plugins"


def needs(*names):
    return unittest.skipUnless(all(name in WINDOWS for name in names), WHY)


def sound(name):
    return f'sound Robot\n  voice = plugin\n  plugin = "{name}"\n'


def tone(note, start, end):
    """A singer with overtones, silent outside these seconds."""
    t = np.arange(fixture.SECONDS*RATE) / RATE
    return (.3*(2*(t*note % 1)-1) * ((t > start) & (t < end))).astype("f4")


class SameSound(plugins.PluginDesk):
    def both(self, name, linux, singer, lines):
        """One singer through the Windows build and the Linux one."""
        heard = []
        for path in (WINDOWS[name], linux / f"{name}.vst3"):
            with patch("plugin_controls.installed", return_value={name: path}):
                self.open(sound(name) + "B sings DuetFixture.robot\n" + plugins.CHAIN_OFF + "  sound = Robot\n" + lines + DRY)
                self.assertEqual(self.panel(0).phase, "live", self.panel(0).message)
                heard.append(self.play(singer, 7, 4, lane=0)[0])
                self.desk.close()
                del self.desk
        windows, linux = heard
        self.assertGreater(level(linux, 1.3, 2.8), .001)
        self.assertLess(level(windows-linux, 1, 3), 1e-4*level(linux, 1, 3))  # 80 dB down.
        return windows

    def tal(self, lines):
        return self.both(TAL, REPO / "build/tal-vst3", tone(110, 7.2, 10), lines)

    @needs(TAL)
    def test_its_synth_plays_the_scored_notes_through_the_singer(self):
        out = self.tal("")
        for start, on, off in ((1.3, 50, 53), (2.3, 53, 50)):  # D3 then F3.
            self.assertGreater(amplitude(out, on, start, start+.5), 4*amplitude(out, off, start, start+.5))

    @needs(TAL)
    def test_the_songs_carrier_reaches_its_sidechain(self):
        # This mode makes sound only while both inputs have some. The singer starts before the part does.
        out = self.tal("  plugin.inputmode = on\n")
        self.assertLess(level(out, .4, .9), .01*level(out, 1.3, 1.8))


    @needs(GRAILLON)
    def test_a_tuner_pulls_the_singer_to_the_note(self):
        # Halfway between A2 and A#2, with only A allowed. Its names and its words both come from the plug-in.
        only = "".join(f"  plugin.allow_{note} = no\n" for note in (
            "c", "c_sharp", "d", "d_sharp", "e", "f", "f_sharp", "g", "g_sharp", "a_sharp", "b")).replace("= no", '= "no"')
        out = self.both(GRAILLON, bridge() / "linux", tone(plugins.hz(45.45), 7.2, 10), only + '  plugin.inertia = 0%\n')
        self.assertGreater(amplitude(out, 45, 2, 2.8), 5*amplitude(out, 45.45, 2, 2.8))


@patch("plugin_controls.installed", return_value=WINDOWS)
class Antares(plugins.PluginDesk):
    @needs("AutoTune Advanced")
    def test_force_midi_tunes_one_input_to_a_chord_then_a_single_note(self, _):
        """Check audio. Advanced can load and report ready without processing any sound."""
        self.room()
        self.desk.force_midi_button.set_active(True)
        self.open("B sings DuetFixture.robot\n  voice = vocoder\n" + plugins.CHAIN_OFF + DRY)
        self.assertEqual(self.panel(0).phase, "live", self.panel(0).message)
        singer = tone(plugins.hz(58), 7, 11)
        out = self.play(singer, 7, 4, lane=0)[0]
        for start, notes in ((1.3, (50, 57)), (2.3, (53,))):
            dry = amplitude(out, 58, start, start + .5)
            for note in notes:
                self.assertGreater(amplitude(out, note, start, start + .5), max(.01, 4 * dry))
        for released in (50, 57):
            self.assertLess(amplitude(out, released, 2.3, 2.8), .005)


@patch("plugin_controls.installed", return_value=WINDOWS)
class Settings(plugins.PluginDesk):
    @needs(SUPERMASSIVE)
    def test_a_plugin_that_only_describes_its_present_setting_takes_its_own_words(self, _):
        """Valhalla Supermassive says the same whatever value it is asked about, and calls none of its lists a list."""
        tails = []
        for mix in ("0.0 %", "100.0 %"):
            self.open(sound(SUPERMASSIVE) + plugins.LEAD + f'  plugin.mode = "great annihilator"\n  plugin.mix = "{mix}"\n')
            panel = self.panel()
            self.assertEqual(panel.phase, "live", panel.message)
            dial = {name: panel.dials[index] for name, index in panel.by_slug.items()}
            self.assertEqual([dial[n].formatter(dial[n].get_value()) for n in ("mode", "mix", "delaynote")],
                             ["Great Annihilator", mix, "1/16"])
            self.assertEqual([dial["mode"].formatter(v) for v in (.1, .4)], ["Hydra", "Triangulum"])
            out = self.play(tone(220, 2, 2.5), 1.9, 2.5)[0]
            tails.append(level(out, 1.2, 2.4))  # The singer stopped at .6.
            self.desk.close()
            del self.desk
        self.assertLess(tails[0], 1e-4)
        self.assertGreater(tails[1], 1e-3)


@unittest.skipUnless(WINDOWS, WHY)
class Screen(unittest.TestCase):
    def test_a_program_can_make_windows_with_no_screen(self):
        """Melda's plug-ins make hidden ones as they load. Notepad gives up at once when it can't."""
        notepad = subprocess.Popen(
            ["bash", "-c", "source scripts/plugin-bridge-env; unset DISPLAY WAYLAND_DISPLAY; exec wine notepad"], cwd=REPO)
        try:
            time.sleep(4)
            self.assertIsNone(notepad.poll())
        finally:
            notepad.kill()
            notepad.wait()


class Wine(plugins.Live):
    def dies(self, name, delta, lines=""):
        self.enterContext(patch("plugin_controls.installed", return_value=WINDOWS))
        self.text = sound(name) + plugins.LEAD + lines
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
        self.assertAlmostEqual(level(back, 5.5, 6) / self.steady, 1, delta=delta)
        self.assertLess(longest, 20)
        run = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp") / "karaoke-plugins"
        self.assertTrue(any(run.iterdir()))
        self.assertFalse((run / str(helper)).exists())

    @needs(TAL)
    def test_the_desk_plays_on_when_wine_dies_and_tal_returns(self):
        self.dies(TAL, .05, "  plugin.source = 50%\n")  # It has no notes to play here, so hear half a dry singer.

    @needs(GRAILLON)
    def test_the_desk_plays_on_when_wine_dies_and_graillon_returns(self):
        self.dies(GRAILLON, .05)

    @needs(SUPERMASSIVE)
    def test_the_desk_plays_on_when_wine_dies_and_supermassive_returns(self):
        self.dies(SUPERMASSIVE, .5)  # Echoes build up, so its level depends on when you listen.


def bench(plugin, seconds, count, *settings):
    evidence = REPO / "build/evidence/plugin-bridge"
    done = subprocess.run([evidence / "bench", REPO / "scripts/plugin-host", plugin, str(seconds), str(count), *settings],
                          text=True, capture_output=True)
    return json.loads(done.stdout) if done.returncode == 0 else {"failed": (done.stderr.strip() or "?").splitlines()[-1]}


class Deadlines(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence = REPO / "build/evidence/plugin-bridge"
        cls.evidence.mkdir(parents=True, exist_ok=True)
        subprocess.run(["g++", "-std=c++17", "-O2", f"-I{REPO / 'native'}", REPO / "tests/plugin_voice_bench.cpp",
                        REPO / "native/PluginVoice.cpp", "-lpthread", "-o", cls.evidence / "bench"], check=True)

    @plugins.alone
    @needs("AutoTune Advanced")
    def test_a_nine_note_choir_keeps_up_at_the_sound_card_rate(self):
        result = bench(f"midi-choir:9:{WINDOWS['AutoTune Advanced']}", 10, 1)
        (self.evidence / "choir.json").write_text(json.dumps(result))
        self.assertEqual(result.get("plugins"), 1, result)
        self.assertGreater(result["peak"], .01)
        self.assertGreater(result["wet"], .01)
        self.assertLess(result["worst"], 5333)
        self.assertLess(result["missed"], result["blocks"]/1000)

    @needs(TAL)
    def test_four_windows_plugins_never_hold_the_callback(self):
        """A minute at 256 frames. The whole callback has 5,333 microseconds."""
        result = bench(WINDOWS[TAL], 60, 4, "inputmode=1")
        (self.evidence / "deadlines.json").write_text(json.dumps(result))
        print(result)
        self.assertEqual(result.get("plugins"), 4, result)
        self.assertGreater(result["wet"], .01)
        self.assertLess(result["p999"], 500)
        self.assertLess(result["worst"], 5333)
        # A missed block is a moment of dry voice. One in a thousand would go unnoticed.
        self.assertLess(result["missed"], 4*result["blocks"]/1000)

    @unittest.skipUnless(WINDOWS, WHY)
    def test_every_windows_plugin_here_starts_and_keeps_up(self):
        # Each takes two of the user's 15 realtime processes, and a live desk needs its own.
        with ThreadPoolExecutor(3) as pool:
            results = dict(zip(WINDOWS, pool.map(lambda path: bench(path, 3, 1), WINDOWS.values())))
        (self.evidence / "every.json").write_text(json.dumps(results, indent=1))
        for name, result in results.items():
            with self.subTest(name):
                print(name, result)
                self.assertEqual(result.get("plugins"), 1, result)
                self.assertLess(result["worst"], 5333)
                self.assertLess(result["missed"], 6)  # Of 562. Some set themselves up in their first blocks.


if __name__ == "__main__":
    unittest.main()
