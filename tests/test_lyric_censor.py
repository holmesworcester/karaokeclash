"""Verify display-time n-word censoring across audience panes, Compose, .oke matching, and Song Builder."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import cairo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from audience import BackingPane, Gtk, PangoCairo, Pane
from lyric_censor import censor_text, censor_words, match_token
import oke
from oke_compose import _markup_oke_block
from oke_library import original_lines
from oke_sounds import _at_words
import song_builder


def _tok(*parts):
    return "".join(parts)


class LyricCensorTests(unittest.TestCase):
    def test_variants_punctuation_hyphens_and_false_positives(self):
        w_a = _tok("n", "ig", "ga")
        w_cap = _tok("N", "ig", "ga")
        w_as = _tok("n", "ig", "gas")
        w_az = _tok("n", "ig", "gaz")
        w_er = _tok("n", "ig", "ger")
        w_ers = _tok("n", "ig", "gers")
        w_in = _tok("n", "ig", "gin")
        w_uh = _tok("n", "ig", "guh")

        self.assertEqual(censor_text(w_a), "n____")
        self.assertEqual(censor_text(w_cap), "N____")
        self.assertEqual(censor_text(w_as), "n_____")
        self.assertEqual(censor_text(w_az), "n_____")
        self.assertEqual(censor_text(w_er), "n_____")
        self.assertEqual(censor_text(w_ers), "n______")
        self.assertEqual(censor_text(w_in), "n_____")
        self.assertEqual(censor_text(w_uh), "n_____")

        # Punctuation, possessives, and hyphenated compounds stay intact.
        self.assertEqual(censor_text(f"{w_cap},"), "N____,")
        self.assertEqual(censor_text(f"{w_a})"), "n____)")
        self.assertEqual(censor_text(f"{w_a}'s"), "n____'s")
        self.assertEqual(censor_text(f"baller-{w_a}"), "baller-n____")
        self.assertEqual(censor_text(f"{w_a}-rish"), "n____-rish")
        self.assertEqual(censor_text(f"{w_in}'"), "n_____'")

        # Idempotent on already-censored text.
        self.assertEqual(censor_text("N____ please"), "N____ please")
        self.assertEqual(censor_words([w_cap, "please"]), ("N____", "please"))

        # Unrelated English words must never be altered.
        for safe in (
            "snigger",
            "sniggering",
            "niggle",
            "niggling",
            "niggardly",
            "Niger",
            "Nigeria",
            "trigger",
            "bigger",
            "night",
        ):
            self.assertEqual(censor_text(safe), safe)

    def test_audience_pane_and_backing_pane_censor_without_mutating_song(self):
        raw_word = _tok("n", "ig", "ga")
        raw_plural = _tok("N", "ig", "gas")
        song = dict(
            id="censor-test",
            track="censor-test",
            label="Test Song",
            start=0,
            end=6,
            loop=False,
            bpm=120,
            rows={
                "lead": [
                    (["my", raw_word, "yeah"], [(1000, 1400), (1400, 2000), (2000, 2500)]),
                    ([f"{raw_plural},", "move"], [(3000, 3600), (3600, 4100)]),
                ]
            },
        )
        desk = SimpleNamespace(
            songs={"censor-test": song},
            backing=song,
            strips=[{"lyrics": "censor-test"}] * 4,
            elapsed=lambda: 1.5,
        )
        for pane_cls in (lambda: Pane(desk, 0), lambda: BackingPane(desk)):
            window = Gtk.OffscreenWindow()
            pane = pane_cls()
            pane.set_size_request(480, 240)
            window.add(pane)
            window.show_all()
            drawn = []
            orig = PangoCairo.layout_path

            def capture(ctx, layout):
                drawn.append(layout.get_text())
                orig(ctx, layout)

            surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 480, 240)
            with patch("audience.PangoCairo.layout_path", capture):
                pane.draw(cairo.Context(surface))

            accessible = pane.get_accessible().get_name()
            window.destroy()

            self.assertIn("my n____ yeah", drawn)
            self.assertIn("N_____, move", drawn)
            for text in (*drawn, accessible):
                self.assertNotIn(raw_word, text.lower())
                self.assertNotIn(raw_plural.lower(), text.lower())
            self.assertIn("my n____ yeah", accessible)

        # Underlying song data remains untouched.
        self.assertEqual(song["rows"]["lead"][0][0][1], raw_word)
        self.assertEqual(song["rows"]["lead"][1][0][0], f"{raw_plural},")

    def test_audience_pane_censors_cue_fallback(self):
        raw_word = _tok("n", "ig", "ga")
        song = dict(
            id="cue-test",
            track="cue-test",
            label="Cue Song",
            start=0,
            end=4,
            loop=False,
            bpm=120,
            rows={},
            cue=["hey", raw_word],
        )
        desk = SimpleNamespace(
            songs={"cue-test": song},
            backing=song,
            strips=[{"lyrics": "cue-test"}] * 4,
            elapsed=lambda: 0.5,
        )
        pane = Pane(desk, 0)
        visible, _ = pane.lines_at(song, song, 0.5, None)
        self.assertEqual(visible[0][2], ["hey", "n____"])
        self.assertEqual(song["cue"][1], raw_word)

    def test_compose_inspector_and_oke_matching(self):
        raw_word = _tok("n", "ig", "ga")
        raw_plural = _tok("n", "ig", "gas")
        song = dict(
            id="song1",
            title="Song One",
            start=0,
            end=8,
            rows={"lead": [(["my", raw_word, "rock", "n", "roll"], [(1000, 1300), (1300, 1700), (1800, 2100), (2100, 2300), (2300, 2600)])]},
        )
        desk = SimpleNamespace(songs={"song1": song}, loops={})
        lines = list(original_lines(desk, "song1"))
        self.assertEqual(lines, [("0:01", True, "my n____ rock n roll")])
        # Source row stays unmutated.
        self.assertEqual(song["rows"]["lead"][0][0][1], raw_word)

        # Preview markup censors quoted phrases in .oke blocks.
        markup = _markup_oke_block(f'B loops "my {raw_word}" in SongOne every 4 bars')
        self.assertIn("my n____", markup)
        self.assertNotIn(raw_word, markup.lower())

        # Both raw and censored phrases resolve identically in oke.phrase and _at_words,
        # while plain "n" ("rock n roll") stays distinct.
        self.assertEqual(match_token(raw_word), "n____")
        self.assertEqual(match_token("n____"), "n____")
        self.assertEqual(match_token("n"), "n")
        self.assertNotEqual(match_token("n"), match_token(raw_word))

        lead_words = [
            dict(text="rock", start=0.2, end=0.5, line=0),
            dict(text="n", start=0.5, end=0.7, line=0),
            dict(text="roll", start=0.7, end=1.0, line=0),
            dict(text="my", start=2.0, end=2.3, line=1),
            dict(text=raw_word, start=2.3, end=2.8, line=1),
            dict(text=raw_plural, start=3.0, end=3.5, line=1),
        ]
        source = dict(title="Song One", bars=[0.0, 2.0, 4.0, 6.0], leadWords=lead_words)
        from_censored = oke.phrase(source, oke.Loop(mic=1, phrase="my n____", recording="song1", period=2))
        from_raw = oke.phrase(source, oke.Loop(mic=1, phrase=f"my {raw_word}", recording="song1", period=2))
        self.assertEqual(from_censored["start"], 2.0)
        self.assertEqual(from_censored["end"], 2.8)
        self.assertEqual(from_censored["start"], from_raw["start"])
        self.assertEqual(from_censored["end"], from_raw["end"])

        # _at_words resolves both forms and never confuses "n____" with "n".
        self.assertEqual(_at_words('at "n____"', {0: lead_words}), 2.3)
        self.assertEqual(_at_words(f'at "{raw_word}"', {0: lead_words}), 2.3)
        self.assertEqual(_at_words('at "n"', {0: lead_words}), 0.5)
        self.assertEqual(_at_words('after "n_____"', {0: lead_words}), 3.5)

    def test_song_builder_public_payload_censoring_is_non_mutating(self):
        raw_word = _tok("N", "ig", "ga")
        raw_plural = _tok("n", "ig", "gas")
        source = {
            "id": "demo",
            "title": "Demo",
            "leadWords": [{"text": raw_word, "start": 1.0, "end": 1.5}],
            "otherLeads": [{"label": "Feature", "words": [{"text": raw_plural, "start": 2.0, "end": 2.5}]}],
            "sections": [
                {
                    "id": "s1",
                    "label": f"Hook {raw_word}",
                    "text": f"my {raw_plural}",
                    "words": [[raw_word, 1.0, 1.5], ["yeah", 1.5, 2.0]],
                }
            ],
            "matchSections": [
                {"id": "s1", "label": f"Hook {raw_word}", "text": f"my {raw_plural}", "words": [[raw_plural, 2.0, 2.5]]}
            ],
        }
        public = song_builder._censor_public_song(source)
        self.assertEqual(public["leadWords"][0]["text"], "N____")
        self.assertEqual(public["otherLeads"][0]["words"][0]["text"], "n_____")
        self.assertEqual(public["sections"][0]["label"], "Hook N____")
        self.assertEqual(public["sections"][0]["text"], "my n_____")
        self.assertEqual(public["sections"][0]["words"][0][0], "N____")
        self.assertEqual(public["matchSections"][0]["words"][0][0], "n_____")

        # Original dict untouched.
        self.assertEqual(source["leadWords"][0]["text"], raw_word)
        self.assertEqual(source["sections"][0]["words"][0][0], raw_word)


if __name__ == "__main__":
    unittest.main()
