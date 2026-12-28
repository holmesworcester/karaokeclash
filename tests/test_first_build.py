"""The first build in a fresh copy of the project, with nothing downloaded yet."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]


class FirstBuild(unittest.TestCase):
    def test_rubber_band_hands_the_engine_build_only_its_object(self):
        # build-engine.sh links whatever this prints. Some versions of sha256sum report a missing file even when told not to.
        with tempfile.TemporaryDirectory() as folder:
            fresh = Path(folder).resolve()
            for name in ("scripts/build-rubberband", "native/rubberband-monitor.patch"):
                (fresh / name).parent.mkdir()
                shutil.copy(REPO / name, fresh / name)
            tools = fresh / "tools"
            tools.mkdir()
            # The download comes from this copy's build, and the compiler, which is slow, only leaves its file.
            last = '#!/bin/bash\nfor out; do :; done\n'
            (tools / "curl").write_text(last + f'cp "{REPO}/build/live-pitch/rubberband-4.0.0.tar.bz2" "$out"\n')
            (tools / "g++").write_text(last + 'touch "$out"\n')
            for tool in tools.iterdir():
                tool.chmod(0o755)
            done = subprocess.run([fresh / "scripts/build-rubberband"], text=True, capture_output=True,
                                  env={**os.environ, "PATH": f"{tools}:{os.environ['PATH']}"})
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(done.stdout, f"{fresh}/build/live-pitch/rubberband.o\n")
            self.assertTrue((fresh / "build/live-pitch/rubberband/rubberband-c.h").is_file())


if __name__ == "__main__":
    unittest.main()
