"""The queue's "Ready for me" view: what the page itself decides, run in Node."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

PAGE = Path(__file__).resolve().parent.parent / "linux-four/approval_queue.html"


def version(key, *, latest=True, comment="", status="", audio=None):
    return {"key": key, "latest": latest, "comment": comment, "status": status,
            "audio": f"/clips/{key}.mp3" if audio is None else audio}


def section(name, *options, status="pending", note="", said="", published="2027-01-01T12:00:00Z"):
    return {"id": name, "status": status, "note": note, "updatedAt": said, "latestPublishedAt": published, "options": list(options)}


@unittest.skipUnless(shutil.which("node"), "needs Node")
class ReadyForMe(unittest.TestCase):
    def turns(self, *pages):
        text = PAGE.read_text(encoding="utf-8")
        rules = text[text.index("// Whose turn is it?"):text.index("// end of turn rules")]
        script = rules + f"""
const groups = {json.dumps([{"items": page} for page in pages])};
markTurns(groups);
console.log(JSON.stringify(Object.fromEntries(groups.flatMap((g, n) => g.items.map(it => [n + it.id, it.turn])))));"""
        return json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)

    def test_only_unanswered_versions_with_nothing_good_enough_are_ready(self):
        self.assertEqual(self.turns([
            section("new", version("a")),
            section("new-after-my-note", version("b"), version("b-old", latest=False, comment="skips"), note="fix it", said="2027-01-01T11:00:00Z"),
            section("good", version("c"), status="good_enough"),
            section("good-older-version", version("d"), version("d-old", latest=False, status="good_enough")),
            section("approved", version("e"), status="approved"),
            section("commented", version("f", comment="too shrill", status="approved"), version("f2")),
            section("noted", version("g"), note="cut this branch", said="2027-01-01T13:00:00Z"),
            section("silent", version("h", audio="")),
        ]), {"0new": "holmes", "0new-after-my-note": "holmes", "0good": "good_enough", "0good-older-version": "good_enough",
             "0approved": "approved", "0commented": "agent", "0noted": "agent", "0silent": "agent"})

    def test_an_answer_counts_on_every_page_that_plays_the_sound(self):
        self.assertEqual(self.turns(
            [section("s1", version("x"), status="good_enough"), section("s2", version("y", comment="chant skips")), section("s3", version("z")),
             section("s4", version("full", audio="/one/full.mp3"), status="approved")],
            [section("s1", version("x", audio="/other/x.mp3?v=2")), section("s2", version("y")), section("s3", version("z")),
             section("s4", version("full2", audio="/two/full.mp3"))],
        ), {"0s1": "good_enough", "0s2": "agent", "0s3": "holmes", "0s4": "approved",
            "1s1": "good_enough", "1s2": "agent", "1s3": "repeat", "1s4": "holmes"})

    def test_synth_vocals_switch_changes_only_versions_recorded_both_ways(self):
        text = PAGE.read_text(encoding="utf-8")
        rules = text[text.index("let synthVocals ="):text.index("let activeAudio = null;")]
        script = "const localStorage = {getItem: () => SAVED};" + rules + """
const both = {audio: 'a', synth: 's', record: 'r'}, one = {audio: 'a', synth: '', record: ''};
console.log([both, one].map(soundOf).join(' '), voicesText());"""
        said = {saved: subprocess.run(["node", "-e", script.replace("SAVED", saved)], capture_output=True, text=True, check=True).stdout.strip()
                for saved in ("null", "'off'")}
        self.assertEqual(said, {"null": "s a Synth vocals", "'off'": "r a Record's vocals"})


if __name__ == "__main__":
    unittest.main()
