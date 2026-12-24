"""The application menu and shell resolve to one desk, using the installed runtime."""
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

import gi
gi.require_version("GioUnix", "2.0")
from gi.repository import Gio, GioUnix

ROOT = Path(__file__).resolve().parents[1]


class InstalledDesk(unittest.TestCase):
    def test_remote_desktop_uses_host_audio_unless_overridden(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (tmp / "linux-four").mkdir()
        (tmp / "linux-four/audio.py").touch()
        jack = tmp / "pw-jack"
        jack.write_text('#!/bin/sh\nprintf "%s|%s|%s" "$PIPEWIRE_REMOTE" "$PULSE_SINK" "$PULSE_RUNTIME_PATH"\n')
        jack.chmod(0o755)
        env = dict(os.environ, HOME=str(tmp), KARAOKE_RUNTIME=str(tmp),
                   PATH=str(tmp) + os.pathsep + os.environ["PATH"],
                   PIPEWIRE_REMOTE="crd_audio#session/pipewire", PULSE_SINK="chrome_remote_desktop_session",
                   PULSE_RUNTIME_PATH="/run/user/1000/crd_audio#session")
        env.pop("KARAOKE_PIPEWIRE_REMOTE", None)

        def launch(**changes):
            return subprocess.check_output([ROOT / "scripts/karaoke-playground-4"],
                                           env={**env, **changes}, text=True)

        self.assertEqual(launch(), "pipewire-0||")
        self.assertEqual(launch(PIPEWIRE_REMOTE="studio").split("|")[0], "studio")
        self.assertEqual(launch(KARAOKE_PIPEWIRE_REMOTE="rehearsal").split("|")[0], "rehearsal")

    def test_menu_and_shell_launch_the_shared_checkout(self):
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            runtime = tmp / "packaged runtime"
            (runtime / "linux-four").mkdir(parents=True)
            (runtime / "linux-four/audio.py").touch()
            probe = tmp / "commands"
            probe.mkdir()
            capture = tmp / "arguments"
            jack = probe / "pw-jack"
            jack.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$LAUNCH_CAPTURE"\n')
            jack.chmod(0o755)
            env = {
                **os.environ,
                "XDG_BIN_HOME": str(tmp / "installed commands"),
                "XDG_DATA_HOME": str(tmp / "data"),
                "XDG_CONFIG_HOME": str(tmp / "config"),
                "PATH": str(probe) + os.pathsep + os.environ["PATH"],
                "LAUNCH_CAPTURE": str(capture),
            }
            env.pop("KARAOKE_RUNTIME", None)
            cli = Path(env["XDG_BIN_HOME"]) / "karaoke-playground-4"
            cli.parent.mkdir()
            # Reinstall over an earlier menu command and a broken legacy symlink.
            cli.symlink_to(tmp / "old-desk")
            subprocess.run([ROOT / "scripts/install-linux-four", runtime], env=env, check=True)
            self.assertEqual(cli.resolve(), ROOT / "scripts/karaoke-playground-4")
            expected = ["/usr/bin/python3", str(ROOT / "preview.py"), str(runtime)]
            subprocess.run([cli, "--help"], env=env, check=True)
            self.assertEqual(capture.read_text().splitlines(), expected + ["--help"])

            capture.unlink()
            entry = Path(env["XDG_DATA_HOME"]) / "applications/karaoke-playground-4.desktop"
            info = GioUnix.DesktopAppInfo.new_from_filename(str(entry))
            context = Gio.AppLaunchContext()
            for key, value in env.items():
                context.setenv(key, value)
            context.unsetenv("KARAOKE_RUNTIME")
            self.assertTrue(info.launch([], context))
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                if capture.exists() and capture.read_text().endswith("\n"):
                    break
                time.sleep(0.01)
            self.assertEqual(capture.read_text().splitlines(), expected)
