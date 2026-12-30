"""The crowd's own track: words for the whole room, over everything else on the screen.

A call is a short pattern on the beats. It comes from an .oke file, from the quick calls below or
from the chant library that the mics use too. The screen shows it a few words at a time, very large.
"""
import math
import re

import chant_library

# One slot a beat. A dot rests.
CALLS = (
    ("hey", "Hey! Hey! Hey! Hey!", "Hey! Hey! Hey! Hey!", 4),
    ("ho-hey", "Ho! Hey!", "Ho! . Hey! .", 4),
    ("clap", "Clap clap", ". Clap! . Clap!", 4),
    ("jump", "Jump! Jump!", "Jump! . Jump! .", 4),
    ("hands-up", "Put your hands up!", "Put your hands up! . . . .", 8),
    ("one-more", "One more time!", "One more time! .", 4),
    ("noise", "Make some noise!", "Make some noise! . . . . .", 8),
    ("louder", "Louder!", "Louder! . . .", 4),
    ("sing-it", "Everybody sing!", "Everybody . sing! .", 4),
    ("ole", "Olé, olé olé olé", "Olé, . olé olé olé . . .", 8),
)
QUOTE = r'"([^"]+)"'
LINE = re.compile(rf'crowd (?:{QUOTE}|chants {QUOTE}(?: #([1-9]\d*))?)(?: every ([1-9]\d*) (bars?|beats?))?')
RANGES = re.compile(r"during = bars ([1-9]\d*\.\.[1-9]\d*(?:, ?[1-9]\d*\.\.[1-9]\d*)*)")


def slots(text, beats):
    """Spread words evenly over a number of beats. Cap each shout to ~1 beat so it flashes fast and clears."""
    tokens = text.split()
    size = beats / len(tokens)
    hold = min(.85 * size, .92)
    return [[token, i * size, i * size + hold] for i, token in enumerate(tokens) if token != "."]


def from_library(entry, part=None):
    """A recorded chant's words on its own bars, in beats."""
    parts = chant_library.entry_parts(entry)
    if part and not 0 < part <= max(1, len(parts)):
        raise ValueError(f"{entry['label']} has {max(1, len(parts))} parts")
    entry = chant_library.select_entry_part(entry, parts[(part or 1) - 1]["id"] if parts else None)
    lines = entry.get("fillLines") or [entry["start"]]
    beat = 60 / entry["sourceBpm"]
    beats = 4 * (entry.get("naturalBars") or entry.get("defaultBars") or 4)
    words = [[text, (a - lines[0]) / beat, (b - lines[0]) / beat] for text, a, b in entry["words"]]
    # A pickup before the first downbeat comes around at the end of the pass.
    words = [[text, a % beats, a % beats + max(.1, b - a)] for text, a, b in words if a < beats]
    return sorted(words, key=lambda word: word[1]), beats


def pattern(key):
    """The words and length of a call by its name in the list."""
    for name, _, text, beats in CALLS:
        if name == key:
            return slots(text, beats), beats
    entry = chant_library.entry_by_id(key)
    return from_library(entry) if entry else ([], 4)


def parse(line, number):
    """Read `crowd "Hey! . Hey! ." every 1 bar` or `crowd chants "Get Low" every 4 bars`."""
    match = LINE.fullmatch(line)
    if not match:
        raise ValueError(f'Line {number}: Expected crowd "Hey! . Hey! ." every 1 bar or crowd chants "Title" every 4 bars')
    text, title, part, count, unit = match.groups()
    beats = int(count) * (4 if unit.startswith("bar") else 1) if count else None
    if title:
        wanted = title.casefold()
        entry = next((e for e in chant_library.catalog_entries() if wanted in (e["label"].casefold(), e["id"])), None)
        call = next((c for c in CALLS if wanted in (c[0], c[1].casefold())), None)
        if not entry and not call:
            raise ValueError(f"Line {number}: No chant named {title}")
        try:
            words, own = from_library(entry, int(part or 0)) if entry else (slots(*call[2:]), call[3])
        except ValueError as error:
            raise ValueError(f"Line {number}: {error}") from error
        beats = beats or own
        words = [word for word in words if word[1] < beats]
    else:
        beats = beats or 4 * math.ceil(len(text.split()) / 4)
        words = slots(text, beats)
    if not words:
        raise ValueError(f"Line {number}: Give the crowd at least one word")
    return dict(words=words, beats=beats, line=number)


def shouts(words):
    """Cut a call into pieces that fill a screen, each (word, from, to), in bars. A mark, a rest or
    a breath ends one. Without any it is as long as three or four short words. Large letters need no commas."""
    def cost(i, j):
        size = sum(len(word[0]) for word in words[i:j]) + j - i - 1
        bad = 1 + (max(0, size - 12) / 5) ** 2
        ends = min(words[j][1], words[j-1][2] + .1) if j < len(words) else words[j-1][2] + .1
        bad += 6 * max(0., 1 - (ends - words[i][1]) / .3)  # Too brief to read.
        if j < len(words) and words[j-1][0][-1] not in ",.;:!?":
            bad += 2 * max(0., 1 - 8 * max(0., words[j][1] - words[j-1][2]))
        return bad + 100 * any(b[1] - a[2] > .2 or a[0][-1] in ".!?" for a, b in zip(words[i:j], words[i+1:j]))

    best = [(0., 0)]
    for j in range(1, len(words) + 1):
        best.append(min((best[i][0] + cost(i, j), i) for i in range(max(0, j - 6), j)))
    result, j = [], len(words)
    while j:
        i = best[j][1]
        result.append([[word.strip('"“”()').rstrip(",;:") or word, a, b] for word, a, b in words[i:j]])
        j = i
    return result[::-1]


def ranges(line, number):
    match = RANGES.fullmatch(line)
    if not match:
        raise ValueError(f"Line {number}: Expected during = bars 17..24, 49..56")
    spans = [tuple(map(int, item.split(".."))) for item in match[1].replace(" ", "").split(",")]
    if any(a > b for a, b in spans):
        raise ValueError(f"Line {number}: A range ends after it starts")
    return [[a - 1, b] for a, b in spans]


def events(calls, bars):
    """Every pass of every call, in seconds on the recording's own bars."""
    def at(beat):
        index = min(max(0, int(beat // 4)), len(bars) - 2)
        return bars[index] + (beat / 4 - index) * (bars[index + 1] - bars[index])

    result = []
    for call in calls:
        for first, last in call.get("during") or [[0, len(bars) - 1]]:
            if first >= len(bars) - 1:
                raise ValueError(f"Line {call['line']}: The recording ends at bar {len(bars) - 1}")
            beat, stop = 4 * first, 4 * min(last, len(bars) - 1)
            while beat < stop:
                words = [[text, round(at(beat + a), 4), round(at(min(beat + b, stop)), 4)]
                         for text, a, b in call["words"] if beat + a < stop]
                if words:
                    result.append(dict(time=words[0][1], until=words[-1][2], crowd=words))
                beat += call["beats"]
    return sorted(result, key=lambda event: event["time"])


class Crowd:
    """What the room shouts. It follows the song until someone picks a call from the list."""

    SONG, OFF = "song", "off"

    def __init__(self, desk):
        self.desk = desk
        saved = desk.session.get("crowd")
        saved = saved if isinstance(saved, dict) else {}
        self.choice = saved.get("choice") if isinstance(saved.get("choice"), str) else self.SONG
        self.bars = saved.get("bars") if saved.get("bars") in (1, 2, 4, 8) else None
        self.last = saved.get("last") if isinstance(saved.get("last"), str) else CALLS[0][0]
        self.since = None    # The room bar where the picked call began.
        self.once = False
        self.listeners = []

    def options(self):
        """(key, name, artist or "", words) for the list."""
        rows = [(key, label, "", text.replace(" .", "").replace(". ", "")) for key, label, text, _ in CALLS]
        return rows + [(e["id"], e["label"], e.get("artist", ""), e.get("preview", ""))
                       for e in self.desk.chant_choice.library_entries()]

    @property
    def on(self):
        return self.choice != self.OFF

    def pick(self, choice, once=False):
        if choice not in (self.SONG, self.OFF):
            self.last = choice
        self.choice, self.since, self.once = choice, None, once
        self.save()

    def shout(self):
        """The last call, one time, on the next bar."""
        self.pick(self.choice if self.choice not in (self.SONG, self.OFF) else self.last, once=True)

    def set_bars(self, bars):
        self.bars, self.since = bars, None
        self.save()

    def save(self):
        # A single shout is over before anyone opens the desk again.
        choice = self.SONG if self.once else self.choice
        self.desk.session["crowd"] = dict(choice=choice, bars=self.bars, last=self.last)
        self.desk.save()
        for listener in self.listeners:
            listener()

    def message(self, now, written):
        """The coming shouts for the stage."""
        return dict(t="crowd", calls=[shout for words in self.lines(now, written) for shout in shouts(words)])

    def lines(self, now, written, ahead=4.):
        """The coming passes in room bars, as lists of (word, from, to). `written` belongs to the song."""
        if self.choice == self.OFF:
            return []
        if self.choice == self.SONG:
            return [words for words in written if words[-1][2] > now - 1 and words[0][1] < now + ahead]
        words, beats = pattern(self.choice)
        if not words:
            return []
        period = self.bars or max(1, math.ceil(beats / 4))
        if self.since is None or now < self.since - 2:
            self.since = math.floor(now) + 1  # On the next bar line.
        result = []
        for n in range(max(0, math.floor((now - self.since) / period)), 1 if self.once else 10**9):
            start = self.since + n * period
            if start > now + ahead:
                break
            result.append([(text, start + a / 4, start + b / 4) for text, a, b in words if a < 4 * period])
        if self.once and now > self.since + period:
            self.pick(self.SONG)
        return result
