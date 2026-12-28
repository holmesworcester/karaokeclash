"""Lines that a singer can read before they have to sing them.

A chart's phrases follow the singing, so one can be a single word. A line on the singers' screen is
for reading: it holds enough words to see what is coming, and it is up well before its first one.
Everything here is in bars, and depends only on the words, so a line never changes once it shows.
"""
import itertools
import math
from typing import NamedTuple

SHORT, LONG = 16, 34     # Characters. A line between these reads at a glance.
SPAN = 4.5               # Bars that one line may cover before it costs anything.
REST = 2.                # A silence this long, in bars, always ends a line.
AHEAD = 8.               # Bars before it is sung that a line may show.
HOLD = .12               # Bars that a finished line stays.
TURN = 1.                # A silence this long starts a new page, at the top.
SOON = 1.5               # Bars of reading that are worth more than keeping the rows in order.
NOTICE = 2.              # Seconds that every line should be up before its first word.
ROWS = 4                 # The most lines in one window.
MOST = 18                # Words in one line, however short they are.


class Shown(NamedTuple):
    row: int       # Which place in the window, from the top. A line keeps it.
    at: float      # The bar where the line appears,
    until: float   # and the bar where it makes room for another.


def cost(words, i, j):
    """How badly words i to j read as one line."""
    size = sum(len(w[0]) for w in words[i:j]) + j - i - 1
    start, stop = words[i][1], max(w[2] for w in words[i:j])
    bad = 3 * max(0, (SHORT - size) / SHORT) ** 2 + 2 * max(0, (size - LONG) / 8) ** 2
    bad += 1.5 * max(0, 1 - (stop - start)) + max(0, stop - start - SPAN)
    if j < len(words):
        gap = min(1., max(0., words[j][1] - words[j-1][2]))
        # Between phrases a break is natural. Inside one it needs a breath.
        bad += .7 - .7 * gap if words[j-1][3] else 2.5 - 2 * gap
    return bad


def set_lines(words):
    """Break one singer's words, each (text, start, stop, ends a phrase, ...), into lines."""
    best = [(0., 0)] + [(math.inf, 0)] * len(words)
    for j in range(1, len(words) + 1):
        for i in range(j - 1, max(-1, j - 1 - MOST), -1):
            if i < j - 1 and words[i+1][1] - words[i][2] >= REST:
                break
            total = best[i][0] + cost(words, i, j)
            if total < best[j][0]:
                best[j] = total, i
    result, j = [], len(words)
    while j:
        i = best[j][1]
        result.append(tuple(words[i:j]))
        j = i
    return result[::-1]


def place(lines, rows, kept=()):
    """Give each line, as (start, stop), a row and the bars where it shows. `kept` has the row of
    each line that somebody may be reading already, or None."""
    free, last, result, end = [-math.inf] * rows, rows - 1, [], -math.inf
    for (start, stop), row in itertools.zip_longest(lines, kept):
        if row is None:
            if start - end >= TURN:
                last = rows - 1
            # The next row down, unless that one is needed for too long.
            row = min(range(rows), key=lambda r: (max(free[r], start - SOON), (r - last - 1) % rows))
        at = max(start - AHEAD, free[row])
        result.append(Shown(row, min(at, start), stop + HOLD))
        free[row], last, end = stop + HOLD, row, max(end, stop)
    return result


def rows_for(lines, seconds):
    """The fewest rows that put every line up in time. `seconds` is the length of a bar."""
    def notice(rows):
        return [min(NOTICE, (line[0] - s.at) * seconds) for line, s in zip(lines, place(lines, rows))]
    # A sheet with a few words on top of each other can't be saved by smaller type.
    best = notice(ROWS)
    for rows in range(2, ROWS):
        if all(now >= most - .2 for now, most in zip(notice(rows), best)):
            return rows
    return ROWS


class Rows:
    """Remembers where each line is, so that nothing moves under somebody's eyes."""

    def __init__(self, most=ROWS):
        self.most, self.count, self.held = most, 2, {}

    def show(self, idents, times, seconds):
        count = min(self.most, rows_for(times, seconds))
        if count != self.count:
            self.count, self.held = count, {}
        shown = place(times, count, [self.held.get(ident) for ident in idents])
        self.held = {ident: line.row for ident, line in zip(idents, shown)}
        return shown
