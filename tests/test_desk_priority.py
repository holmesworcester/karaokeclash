"""Song imports wait while a desk is open. This runs the desk's real entry point without a screen or sound."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

import gpu_turn
import preview


class DeskPriority(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(gpu_turn, "DEFAULT_LOCK_DIR", self.root / "turn"))
        self.addCleanup(os.chdir, os.getcwd())
        self.enterContext(patch.object(sys, "path", list(sys.path)))
        self.enterContext(patch.dict(os.environ))

    def importer_waits(self):
        """What an import in another process sees."""
        return subprocess.run([sys.executable, "-c", "import gpu_turn; print(gpu_turn.desk_is_open())"], check=True, text=True,
                              stdout=subprocess.PIPE, env=dict(os.environ, KARAOKE_GPU_TURN_DIR=str(self.root / "turn"),
                                                               PYTHONPATH=str(Path(gpu_turn.__file__).parent))).stdout.strip() == "True"

    def open_desk(self, main):
        made = []

        def desk():
            made.append(self.importer_waits())  # Loading a library already needs the machine.
            return MagicMock()
        modules = dict(desk=SimpleNamespace(Desk=desk, GLib=MagicMock(), Gtk=SimpleNamespace(main=main)),
                       homer_ready=MagicMock(), session_log=MagicMock())
        with patch.dict(sys.modules, modules), patch.object(sys, "argv", ["preview.py", str(self.root)]):
            preview.main()
        return made

    def test_imports_wait_from_before_the_desk_loads_until_it_closes(self):
        self.assertFalse(self.importer_waits())
        during = []
        self.assertEqual(self.open_desk(lambda: during.append(self.importer_waits())), [True])
        self.assertEqual(during, [True])
        self.assertFalse(self.importer_waits())

    def test_a_desk_that_fails_lets_imports_go_on(self):
        def crash():
            raise RuntimeError("lost the display")
        with self.assertRaisesRegex(RuntimeError, "display"):
            self.open_desk(crash)
        self.assertFalse(self.importer_waits())

    def test_two_desks_can_be_open(self):
        first, second = gpu_turn.hold_for_desk(), gpu_turn.hold_for_desk()
        first.close()
        self.assertTrue(self.importer_waits())
        second.close()
        self.assertFalse(self.importer_waits())


if __name__ == "__main__":
    unittest.main()
