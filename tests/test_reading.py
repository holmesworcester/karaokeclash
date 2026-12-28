"""The rules that turn a chart into lines a singer can read ahead: enough words in each, up in time,
and never moving once they show."""
import random
import unittest

import reading


def words(text, start=0., each=.25, long=.2):
    """A phrase, one word every `each` bars."""
    rows = [[w, start + i * each, start + i * each + long, False] for i, w in enumerate(text.split())]
    rows[-1][3] = True
    return [tuple(row) for row in rows]


def times(lines):
    return [(line[0][1], max(w[2] for w in line)) for line in lines]


class Reading(unittest.TestCase):
    def test_words_that_a_chart_gives_one_by_one_are_read_together(self):
        chart = [w for k in range(4) for i, text in enumerate("ta need noo rye now".split())
                 for w in words(text, k * 4 + i * .5)]
        lines = reading.set_lines(chart)
        self.assertGreaterEqual(min(map(len, lines)), 3, lines)
        self.assertEqual([w for line in lines for w in line], chart)

    def test_a_long_phrase_breaks_where_the_singer_breathes(self):
        chart = words("one two three four five six", 0) + words("seven eight nine ten eleven twelve", 2.5)
        chart = [(t, a, b, False) for t, a, b, _ in chart]
        self.assertEqual([line[0][0] for line in reading.set_lines(chart)], ["one", "seven"])

    def test_a_long_rest_always_ends_a_line_and_the_next_page_starts_at_the_top(self):
        lines = reading.set_lines(words("only two", 0) + words("then more", 5) + words("and again", 6))
        self.assertEqual([line[0][0] for line in lines][:2], ["only", "then"])
        self.assertEqual([line.row for line in reading.place(times(lines), 3)][:2], [0, 0])

    def test_every_line_is_up_two_seconds_before_it_at_any_speed(self):
        rng = random.Random(5)
        for seconds in (1.2, 1.6, 2., 2.7):
            chart, at = [], 2.
            while at < 60:
                count = rng.randint(1, 8)
                chart += words(" ".join("la" * rng.randint(1, 3) for _ in range(count)), at, .125, .1)
                at += count * .125 + rng.choice((0., .125, .5, 3.))
            lines = times(reading.set_lines(chart))
            rows = reading.rows_for(lines, seconds)
            shown = reading.place(lines, rows)
            early = [(line[0] - s.at) * seconds for line, s in zip(lines, shown)]
            self.assertGreaterEqual(min(early), 1.75, (seconds, rows))
            # Two lines never share a row at the same time.
            for a, s in zip(lines, shown):
                for b, t in zip(lines, shown):
                    if a < b and s.row == t.row:
                        self.assertGreaterEqual(t.at, s.until - 1e-9)

    def test_a_line_keeps_its_row_while_older_ones_leave_and_new_ones_come(self):
        lines = [(n * 1.1, n * 1.1 + 1) for n in range(40)]
        rows, held = reading.Rows(), {}
        for first in range(30):
            window = range(first, first + 10)
            for ident, shown in zip(window, rows.show(list(window), [lines[n] for n in window], 2.)):
                self.assertEqual(held.setdefault(ident, shown.row), shown.row)


if __name__ == "__main__":
    unittest.main()
