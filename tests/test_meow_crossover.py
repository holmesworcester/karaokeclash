"""We Found Love (Meow Build): Kimbra and Gotye are two singers, and the riff never stops under them."""
import unittest
from pathlib import Path

import meow_duet_parts
import meow_words
import numpy as np
import oke
import stem_fill
import two_player

ARRANGEMENT = Path(__file__).resolve().parents[1] / "examples" / "continuous-mix" / "10a-we-found-love-meow.oke"


class MeowCrossover(unittest.TestCase):
    def setUp(self):
        _, _, self.loops, self.levels = oke.parse(ARRANGEMENT.read_text())

    def test_each_singer_has_a_named_part_on_their_own_mic(self):
        guests = {loop.recording.rsplit(".", 1)[1]: loop.mic for loop in self.loops if not loop.each_attack}
        self.assertEqual(guests, dict(kimbra=3, gotye=2))  # Green and Gold.
        self.assertEqual(self.levels["leadParts"], ["blue"])  # Blue sings the backing voice.

    def test_two_mics_meow_at_every_moment_of_the_crossover(self):
        riff = [loop for loop in self.loops if loop.each_attack]
        for bar in range(58, 102):  # Bars 59..102, the crossover and the way back into the riser.
            meowing = {loop.mic for loop in riff if loop.during[0] <= bar < loop.during[1]}
            self.assertIn(1, meowing, f"Red left the riff at bar {bar + 1}")
            self.assertGreaterEqual(len(meowing), 2, f"One meow singer at bar {bar + 1}")

    def test_gotyes_record_splits_into_kimbra_gotye_and_the_backing_voice(self):
        def line(number, start, text):
            return [dict(text=w, start=start + i, end=start + i + .5, line=number) for i, w in enumerate(text.split())]
        words = (line(0, 153, "Now and then") + line(1, 180, "used to know") + line(2, 183, "But you didn't")
                 + line(3, 188, "nothing (aah-ooh)") + line(4, 212, "Somebody (I used to know)")
                 + line(5, 227, "I used to know") + line(6, 232, "That I used to know"))
        kimbra, gotye, backing = meow_duet_parts.split(words)
        ahhs = [name for name, _, _ in meow_duet_parts.AHHS]
        self.assertEqual([w["text"] for w in backing], ahhs + ["Somebody"])
        # She sings all the way through his chorus, with no rest as long as a bar.
        for one, two in zip(meow_duet_parts.AHHS, meow_duet_parts.AHHS[1:]):
            self.assertLess(two[1] - one[2], 1.)
        self.assertEqual(" ".join(w["text"] for w in kimbra), "Now and then used to know")
        self.assertEqual(" ".join(w["text"] for w in gotye),
                         "But you didn't nothing (I used to know) I used to know")
        self.assertEqual(kimbra[-1]["end"], meow_duet_parts.HELD)  # Held into Gotye's "But".
        self.assertAlmostEqual(next(w for w in backing if w["text"] == "Somebody")["end"], 212.95)  # "Somebodyyy" lasts until he answers.

    def test_a_loop_can_quote_everything_one_part_sings(self):
        source = dict(title="x", bars=[float(i) for i in range(20)], leadWords=[
            dict(text=w, start=2. + i, end=2.5 + i, line=0) for i, w in enumerate(["But", "you", "did"])])
        loop = next(loop for loop in self.loops if loop.mic == 2 and not loop.each_attack)
        self.assertEqual(oke.phrase(source, loop)["text"], "But you did")

    def test_the_heavy_beat_goes_round_again_and_the_drop_moves_to_somebody(self):
        self.assertEqual(self.levels["fills"], [[82, 90, 74, 82], [90, 100, 82, 92]])
        rate = stem_fill.RATE
        bars = [float(i) for i in range(6)]
        audio = np.zeros((6 * rate, 2), "f4")
        audio[rate:2 * rate] = .5  # The second bar is the heavy one, the third the drop.
        once = stem_fill.filled(audio, bars, 2, 3, 1, 2, original=audio)
        out = stem_fill.filled(once, bars, 3, 4, 2, 3, original=audio)
        self.assertGreater(out[2 * rate + 1000:3 * rate].min(), .49)  # Heavy again where the drop was.
        self.assertEqual(float(np.abs(out[3 * rate + 1000:4 * rate]).max()), 0.)  # The drop, a bar later.
        self.assertEqual(float(np.abs(audio[2 * rate:3 * rate]).max()), 0.)  # The source is not changed.

    def test_a_held_word_of_any_length_becomes_as_long_a_meow(self):
        self.assertEqual(meow_words.meow(.3), "meow")
        self.assertEqual(meow_words.meow(1.25), "meeooww")
        self.assertEqual(len(meow_words.meow(3.5)), 16)
        words = [dict(text="oooh", start=1., end=3.), dict(text="Somebody", start=9., end=10.)]
        self.assertEqual([w["text"] for w in meow_words.meowed(words, [(0., 5.)])], [meow_words.meow(2.), "Somebody"])
        self.assertEqual(self.levels["meows"], [[74, 88]])

    def test_her_line_is_read_from_stacked_octaves_and_written_over_the_tracker(self):
        rate = meow_duet_parts.RATE
        def sung(note, seconds):
            t = np.arange(int(seconds * rate)) / rate
            return sum(np.sin(2 * np.pi * 440 * 2 ** ((n - 69) / 12) * h * t) / h for n in (note, note + 12) for h in (1, 2))
        notes = meow_duet_parts.melody(np.concatenate([sung(67, 1.), sung(65, 1.)]))  # G then F, each in two octaves.
        self.assertEqual(set(notes[5:40]), {67})
        self.assertEqual(set(notes[60:90]), {65})

    def test_rough_echoes_on_the_beat(self):
        self.assertIn('on "rough"\n    delay.time = 1/4\n    delay.feedback = 80%', ARRANGEMENT.read_text())

    def test_no_mic_is_asked_to_sing_two_things_at_once(self):
        for mic in (1, 2, 3):
            spans = sorted(loop.during for loop in self.loops if loop.mic == mic)
            for (_, end), (start, _) in zip(spans, spans[1:]):
                self.assertLessEqual(end, start, f"Mic {mic} overlaps at bar {start + 1}")

    def test_two_players_give_blue_the_guest_verses_and_not_the_meows(self):
        lead = dict(bars=[float(i) for i in range(11)], seconds=10.)
        parts = [dict(mic=2, startBar=0, endBar=4, section="oke-2-0-1-0-attacks-0"),
                 dict(mic=2, startBar=4, endBar=8, section="oke-2-5-9-1")]
        draft = dict(parts=parts, okeLevels=dict(duo=dict(lead=[2])))
        sung = dict(rows=dict(lead=[[["we"], [[1000, 2000]]]]))
        windows = two_player.lead_windows({0: sung, 2: dict(rows={})}, draft, lead, [])
        self.assertEqual([group for a, b, group in windows if a < 4], [(0,)] * len([w for w in windows if w[0] < 4]))
        self.assertIn((4.0, 8.0, (2,)), windows)

    def test_a_guest_pickup_takes_over_from_the_other_guests_held_note(self):
        lead = dict(bars=[float(i) for i in range(11)], seconds=10.)
        parts = [dict(mic=3, startBar=0, endBar=5, section="oke-3-0-9-0"),
                 dict(mic=2, startBar=5, endBar=9, pickup=-.5, section="oke-2-0-9-1")]
        draft = dict(parts=parts, okeLevels=dict(duo=dict(lead=[2, 3])))
        windows = two_player.lead_windows({0: dict(rows={}), 2: {}, 3: {}}, draft, lead, [])
        self.assertIn((0.0, 4.5, (3,)), windows)
        self.assertIn((4.5, 9.0, (2,)), windows)

    def test_kimbra_keeps_the_bar_her_last_note_is_held_into(self):
        kimbra = next(loop for loop in self.loops if loop.mic == 3 and not loop.each_attack)
        self.assertEqual(kimbra.during, (58, 75))


if __name__ == "__main__":
    unittest.main()
