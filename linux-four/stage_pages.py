"""What each mic is about to sing, laid out on the room's own bars for the game stage.

Loops, queued launches and pickups all become one flat list of lines, so the stage and the judge
only ever deal with one clock.
"""
import ctypes as C
import itertools
import math
from typing import NamedTuple

from backing_loops import family_key
import reading
from vocal_leads import colour, lead_lanes

AHEAD, BEHIND = 24., 4.  # Bars.


class Line(NamedTuple):
    role: int      # Which singer of this window.
    words: tuple   # (text, from, to, id, notes) in room bars. Notes are (from, to, pitch).
    shadow: str = ""  # Optional secondary-language shadow line grouped beneath this line.


def segments(desk, index):
    """The clocks this pane follows, each as (clock, first bar, last bar). See Desk.pane_transport."""
    slot = index + 1
    current = desk.slot_clocks.get(slot)
    clock, then, edge = desk.master_clock, None, math.inf
    pending = desk.pending
    own = not (slot == desk.playing_slot and not (current and current[2].after_pickup)
               and (not pending or pending["slot"] == slot))
    if desk.ready and own and current and current[0] == desk.source_key(slot):
        clock = current[2]
        move = desk.actions.get(slot)
        if move and move[0] == current[0]:
            then, edge = move[2], move[3]
    elif pending and clock:
        then, edge = pending["clock"], clock.bar(pending["boundary"])
    if clock is None:
        return []
    result = []
    start = -math.inf
    for part, stop in ((clock, edge), (then, math.inf)):
        if part is None:
            continue
        if part.after_pickup and part.after_pickup.origin < stop:
            result.append((part, start, part.after_pickup.origin))
            start, part = part.after_pickup.origin, part.after_pickup
        result.append((part, start, stop))
        start = stop
    return result


def word_id(bar, role):
    """The same word on the same bar keeps its id for as long as the desk can see it."""
    return round(bar * 9600) * 8 + role


def lines(pane, clock, first, last, now, study=None):
    """The lines one clock gives this pane between two bars, near `now`."""
    region = clock.region
    song = pane.song_for(region, None)
    length = region["end"] - region["start"]
    if not song or length <= 0:
        return
    phrases = pane.timeline(song, region, None, 0)[1]
    bars = clock.bar(length * (1 - 1e-9)) - clock.origin
    blocks = [(0, 1)]
    if region.get("loop") and bars > 0:
        # A short loop fills its lines from several passes. They are always the same passes, so the
        # lines stay as they are while the loop goes round.
        many = passes(bars)
        lo, hi = max(first, now - BEHIND), min(last, now + AHEAD)
        blocks = [(n * many, (n + 1) * many) for n in range(max(0, math.floor((lo - clock.origin) / bars / many)),
                                                            max(0, math.floor((hi - clock.origin) / bars / many)) + 1)]
    learned = study.words(song) if study else {}

    def bar(lap, seconds):
        # A word that runs to the very end belongs to this pass, not to the next one's first beat.
        return clock.bar(lap * length + min(max(0., seconds), length * (1 - 1e-9)))

    shadow_rows = song.get("shadowRows") if isinstance(song.get("shadowRows"), dict) else {}
    lane_keys = [kind for kind, *_ in pane.lanes(song, False)] if shadow_rows else []

    def shadow_for(role_idx, start_ms, end_ms):
        if not shadow_rows or not (0 <= role_idx < len(lane_keys)):
            return ""
        for s_words, s_spans in shadow_rows.get(lane_keys[role_idx]) or ():
            if s_words and s_spans and s_spans[0][0] == start_ms and s_spans[-1][1] == end_ms:
                return " ".join(s_words)
        return ""

    for lane, block in itertools.product(phrases, blocks):
        words = []
        for lap, phrase in itertools.product(range(*block), lane):
            for n, (text, span, (a, b)) in enumerate(zip(phrase.words, phrase.spans, phrase.times), 1):
                words.append((text, bar(lap, a), bar(lap, b), n == len(phrase.words), lap, phrase.lane, span, a, b))
        for line in reading.set_lines(words):
            sung = []
            for text, start, stop, _, lap, role, span, a, b in line:
                if not first - 1e-6 <= start < last - 1e-6:
                    continue
                ident, notes = word_id(start, role), ()
                known = learned.get((role, *span))
                if known:
                    # The record's singer rarely starts exactly where the sheet says.
                    rate = (b - a) / max(1e-3, (span[1] - span[0]) / 1000)
                    place = lambda t: bar(lap, a + (t - span[0] / 1000) * rate)  # noqa: E731
                    start = max(place(known[0]), first)
                    stop = max(stop, start + .02)
                    notes = tuple((place(x), place(y), pitch) for x, y, pitch in known[2])
                sung.append((text, start, max(stop, start + .02), ident, notes))
            if sung:
                shadow = shadow_for(role, line[0][6][0], line[-1][6][1])
                yield Line(role, tuple(sung), shadow)


def passes(bars):
    """How many times round a loop of this many bars to set lines from."""
    return next((n for n in (1, 2, 4) if n * bars >= 3.9), 8)


class Page:
    """One pane's lines, rebuilt only when something it depends on changes."""

    def __init__(self, desk, index):
        self.desk, self.index = desk, index
        self.signature = None
        self.lines, self.shown = [], []  # What it sings, and where and when each line shows.
        self.rows = reading.Rows()

    def refresh(self, now, study=None):
        """Return whether the page has changed."""
        desk = self.desk
        pane = desk.stage.panes[self.index]
        parts = segments(desk, self.index)
        signature = []
        for clock, first, last in parts:
            song = pane.song_for(clock.region, None)
            length = clock.region["end"] - clock.region["start"]
            bars = clock.bar(length * (1 - 1e-9)) - clock.origin if length > 0 else 0
            lap = math.floor((now - clock.origin) / bars) if clock.region.get("loop") and bars > 0 else 0
            signature.append((id(song), id(clock.region), clock.origin, first, last, lap,
                              bool(study and study.words(song)) if song else False))
        if signature == self.signature:
            return False
        self.signature = signature
        self.lines = sorted((line for part in parts for line in lines(pane, *part, now, study)),
                            key=lambda line: line.words[0][1])
        times = [(line.words[0][1], max(w[2] for w in line.words)) for line in self.lines]
        tempo = desk.tempo.get_value() if hasattr(desk, "tempo") else 120
        self.shown = self.rows.show([line.words[0][3] for line in self.lines], times, 240 / max(1., tempo))
        return True

    def singers(self):
        """(name, unsung color, sung color) for each singer who shares this window."""
        pane = self.desk.stage.panes[self.index]
        for clock, *_ in segments(self.desk, self.index):
            song = pane.song_for(clock.region, None)
            if song:
                names = song.get("singers") or {role: pair[0] for role, pair in lead_lanes(song.get("vocalLeads", {})).items()}
                roles = list(song.get("singers") or lead_lanes(song.get("vocalLeads", {})))
                rows = [kind for kind, *_ in pane.lanes(song, False)]
                return [(str(names.get(kind) or ""), *colour(roles.index(kind))[1:]) if kind in roles else ("", None, None)
                        for kind in rows]
        return []

    def judge(self, tuned=True):
        """Give the native judge the same words that the stage draws."""
        words, notes = [], []
        for line in self.lines:
            for i, (_, start, stop, ident, held) in enumerate(line.words):
                held = held if tuned else ()
                words.extend((ident, start, stop, i == len(line.words) - 1, len(held)))
                for note in held:
                    notes.extend(note)
        self.desk.audio.call("stage_page", self.index, (C.c_double * len(words))(*words), len(words) // 5,
                             (C.c_double * len(notes))(*notes), len(notes) // 3)

    def message(self):
        return dict(t="page", lane=self.index, singers=self.singers(), rows=self.rows.count,
                    lines=[[line.role, [[text, round(a, 5), round(b, 5), ident, [[round(x, 5), round(y, 5), p] for x, y, p in notes]]
                                        for text, a, b, ident, notes in line.words],
                            shown.row, round(shown.at, 5), round(shown.until, 5), line.shadow] for line, shown in zip(self.lines, self.shown)])


class Windows:
    """Who has a window. Auto gives one to everybody with something to sing soon, and takes it away
    in a long rest. A number is that many windows, for whoever sings now or next. Nobody ever has to
    sing without words: a mic that is due gets a window on top of that number."""

    COMING, STAYING, LINGER = 8., 16., 2.  # Bars.
    DUE = 4.       # A mic this close to its words has a window, whatever the number says.
    # Words don't move while they are sung, so a change waits for a moment between lines. It waits
    # until somebody without a window is this close to their words, or this long if nobody is.
    LATEST, PATIENCE = 2.5, 8.

    def __init__(self):
        self.shown = []
        self.cause = self.since = None
        self.now = 0.

    @staticmethod
    def due(lines, now):
        """(bars until this mic sings, bars since it last did). Zero or less while it sings."""
        ahead = min((line.words[0][1] - now for line in lines if max(w[2] for w in line.words) > now), default=math.inf)
        since = min((now - max(w[2] for w in line.words) for line in lines if max(w[2] for w in line.words) <= now),
                    default=math.inf)
        return max(0., ahead), since

    def wanted(self, mode, singers, spare, due):
        if mode == "auto":
            shown = [i for i in singers if due[i][0] <= (self.STAYING if i in self.shown else self.COMING)
                     or i in self.shown and due[i][1] < self.LINGER]
            # Nobody soon: keep the picture as it is instead of an empty screen.
            return sorted(shown or [i for i in self.shown if i in singers] or singers)
        # Two bars of loyalty, so that singers who trade lines don't trade places.
        order = sorted(singers, key=lambda i: (due[i][0] - (2 if i in self.shown else 0), i))
        order += [i for i in spare if i not in singers]
        count = int(mode)
        return sorted(order[:count] + [i for i in order[count:] if i in due and due[i][0] <= self.DUE])

    def choose(self, mode, singers, spare, lines, now):
        due = {i: self.due(lines.get(i, ()), now) for i in singers}
        wanted = self.wanted(mode, singers, spare, due)
        cause, moved = (mode, tuple(singers), tuple(spare)), now - self.now
        # The song only ran on: whoever is in the middle of a line may finish it first.
        ran_on = self.shown and cause == self.cause and 0 <= moved < 1
        self.cause, self.now = cause, now
        if wanted == self.shown or not ran_on:
            self.shown, self.since = wanted, None
            return self.shown
        self.since = now if self.since is None else self.since
        singing = any(line.words[0][1] <= now < max(w[2] for w in line.words)
                      for i in self.shown for line in lines.get(i, ()))
        needed = any(due[i][0] <= self.LATEST for i in wanted if i in due and i not in self.shown)
        if not singing or needed or now - self.since >= self.PATIENCE:
            self.shown, self.since = wanted, None
        return self.shown


def on_room(desk, now):
    """Functions from seconds on the playing recording to room bars, one for each pass that is near."""
    clock, backing = desk.master_clock, desk.backing
    if clock is None or not backing:
        return []
    if clock.after_pickup and now >= clock.after_pickup.origin:
        clock = clock.after_pickup
    start, length = backing["start"], backing["end"] - backing["start"]
    laps = [0]
    if backing.get("loop") and length > 0:
        bars = clock.bar(length * (1 - 1e-9)) - clock.origin
        lap = max(0, math.floor((now - clock.origin) / bars)) if bars > 0 else 0
        laps = [lap, lap + 1]
    return [lambda t, lap=lap: clock.bar(max(0., lap * length + t - start)) for lap in laps]


def family(song):
    return family_key(song) if song else None
