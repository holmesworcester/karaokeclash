"""Homer sings while the e-mail AI is off or idle. When he can't, the desk says so once, as it opens."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from desk import Desk, Gtk
from desk_audio import DeskAudio
import homer_ready
from side_by_side import alone

MODULES = Path(homer_ready.__file__).parent
# As the runtime has it: a refused connection is an error there.
BENCH = '''
import json, urllib.request
def slots_idle(url):
    with urllib.request.urlopen(url, timeout=2) as response:
        return not any(slot["is_processing"] for slot in json.load(response))
def wait_idle(url):
    if not slots_idle(url):
        raise RuntimeError("LLM slots are busy")
'''
VOICE = '''
import sys
from bench import slots_idle, wait_idle
PROFILES = {}
def run(args, source, sink):
    wait_idle(args.idle_slots)
    if not slots_idle(args.idle_slots):
        raise RuntimeError("LLM is active; stopping live conversion")
    print("READY 16000", args.voice, file=sys.stderr)
def main():
    from types import SimpleNamespace
    run(SimpleNamespace(voice=sys.argv[sys.argv.index("--voice") + 1], idle_slots=sys.argv[-1]), None, None)
'''


class HomerReady(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.lab = self.root / "lab"
        for name in ("run-lab", "gpu/bin/python", "framework-rvc/rvc/x", "framework-rvc/alternate/homer.pth", "kfd"):
            path = self.lab / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()

    def service(self, status=200, *busy):
        """The e-mail AI, in the state it should be in."""
        class Answer(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(status)
                self.end_headers()
                self.wfile.write(json.dumps([dict(id=n, is_processing=b) for n, b in enumerate(busy)]).encode())

            def log_message(self, *_):
                pass
        server = HTTPServer(("127.0.0.1", 0), Answer)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}/slots"

    def nobody(self):
        """An address where nothing listens."""
        server = HTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
        server.server_close()
        return f"http://127.0.0.1:{server.server_port}/slots"

    def problem(self, slots, **where):
        return homer_ready.problem(**{"lab": self.lab, "gpu": self.lab / "kfd", "slots": slots, "patience": .6, **where})

    def test_the_card_is_free_while_the_mail_ai_is_off_or_idle(self):
        self.assertTrue(homer_ready.gpu_free(self.nobody()))
        self.assertTrue(homer_ready.gpu_free(self.service(200, False, False)))
        self.assertFalse(homer_ready.gpu_free(self.service(200, False, True)))
        self.assertFalse(homer_ready.gpu_free(self.service(503)))  # It is loading its model.

    def test_every_voice_starts_while_the_mail_ai_is_off_and_none_while_it_works(self):
        tools = self.root / "tools"
        tools.mkdir()
        for name, text in dict(bench=BENCH, live_character=VOICE, framework_rvc="class Converter: pass", torch="").items():
            (tools / f"{name}.py").write_text(text)
        # Homer's own launcher needs only his profile from the runtime.
        (tools / "live_character.py").write_text(VOICE.replace("PROFILES = {}", "from collections import namedtuple\n"
                                                 "PROFILES = {'fast': namedtuple('P', 'history_ms guard_ms future_ms index_rate pitch')(*range(5))}"))

        def start(*command):
            return subprocess.run([sys.executable, *map(str, command)], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)
        off, busy = self.nobody(), self.service(200, True)
        for slots, starts in ((off, True), (busy, False)):
            with self.subTest(starts=starts):
                other = start(MODULES / "live_voice.py", tools, "--voice", "patrick", slots)
                homer = start("-c", "import sys; sys.path.insert(0, sys.argv[1]); import homer_ready; homer_ready.SLOTS = sys.argv[4]\n"
                              "import homer_live; from pathlib import Path; homer_live.main(Path(sys.argv[2]), Path(sys.argv[3]), 2)",
                              MODULES, tools, self.lab, slots)
                for done, name in ((other, "patrick"), (homer, "homer")):
                    self.assertEqual(f"READY 16000 {name}" in done.stderr, starts, done.stderr)
                    self.assertEqual(done.returncode == 0, starts)

    def test_the_reason_is_named_and_a_computer_without_voices_hears_nothing(self):
        free, busy = self.nobody(), self.service(200, True)
        self.assertIsNone(self.problem(free))
        self.assertIn("systemctl --user stop llm-triage", self.problem(busy))
        self.assertIn("graphics card", self.problem(free, gpu=self.lab / "none"))
        (self.lab / "framework-rvc/alternate/homer.pth").unlink()
        self.assertIn("homer.pth is missing", self.problem(free))
        self.assertIsNone(self.problem(busy, lab=self.root / "never"))

    def test_a_short_job_of_the_mail_ai_is_no_reason(self):
        answers = iter([False, True])
        with patch.object(homer_ready, "gpu_free", side_effect=lambda _: next(answers)):
            self.assertIsNone(self.problem("", patience=5))

    @alone
    def test_the_desk_opens_at_once_and_reminds_the_operator(self):
        self.enterContext(patch("desk.STATE", self.root / "session.json"))
        self.enterContext(patch("desk.catalog", return_value={}))
        self.enterContext(patch.object(DeskAudio, "resources"))
        desk = Desk()
        self.addCleanup(desk.close)
        desk.window.present()

        def dialogs(seconds):
            until = time.monotonic() + seconds
            while time.monotonic() < until:
                while Gtk.events_pending():
                    Gtk.main_iteration()
                found = [w for w in Gtk.Window.list_toplevels() if w.get_name() == "homer.reminder" and w.get_visible()]
                if found:
                    return found
                time.sleep(.01)
            return []
        where = dict(lab=self.lab, gpu=self.lab / "kfd", patience=.3)
        homer_ready.remind(desk, slots=self.nobody(), **where)
        self.assertEqual(dialogs(1), [])
        busy = self.service(200, True)
        begun = time.monotonic()
        homer_ready.remind(desk, slots=busy, **where)
        self.assertLess(time.monotonic() - begun, .1, "It holds up the desk")
        dialog, = dialogs(5)
        self.assertIs(dialog.get_transient_for(), desk.window)
        self.assertFalse(dialog.get_modal(), "The desk can't be used under it")
        self.assertIn("llm-triage", dialog.get_property("secondary-text"))
        dialog.response(Gtk.ResponseType.OK)
        self.assertEqual(dialogs(.3), [])


if __name__ == "__main__":
    unittest.main()
