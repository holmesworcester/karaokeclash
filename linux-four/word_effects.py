"""Settings that hold only while certain words are sung, such as one echoed word in a dry line."""
from bisect import bisect_right
import ctypes as C
import math
import re

from lyric_censor import match_token


NTH = r'"[^"]+"(?: #[1-9]\d*)?'
CUE = re.compile(rf'on (?:{NTH}(?: \.\.\. {NTH})?(?:, {NTH}(?: \.\.\. {NTH})?)*'
                 rf'|every "[^"]+"(?: \.\.\. "[^"]+")?(?:, "[^"]+"(?: \.\.\. "[^"]+")?)*)')


def with_switches(values, pitch):
    """A word's own echo or pitch is heard without a second line to switch it on."""
    if values.keys() & {"values.4", "values.5", "values.6", "delay_low_cut", "delay_tone", "delay_pan", "delay_hold"}:
        values.setdefault("delay.enabled", True)
    if values.keys() & {"semitones", "pitch_wet", "preserve_formants"}:
        values.setdefault("voice", pitch)
    return values


def items(cue):
    """Each quoted word or range in a cue, as written."""
    return re.findall(rf'{NTH}(?: \.\.\. {NTH})?', cue)


def sung(quoted, singers, start, stop):
    """Each time anybody sings a phrase: when it starts, and whose words those are by position.
    `singers` holds one sheet a person, under any key."""
    phrase, nth = re.fullmatch(r'"([^"]+)"(?: #(\d+))?', quoted).groups()
    wanted = [match_token(word) for word in phrase.split()]
    times = {}
    if wanted and all(wanted):
        for who, words in singers.items():
            inside = [i for i, w in enumerate(words) if start <= w["start"] < stop]
            tokens = [match_token(words[i]["text"]) for i in inside]
            for k in range(len(tokens)-len(wanted)+1):
                if tokens[k:k+len(wanted)] == wanted:
                    first, last = inside[k], inside[k+len(wanted)-1]
                    times.setdefault(words[first]["start"], {})[who] = first, last
    # Singers in unison share one count.
    return sorted(times.items()), int(nth) if nth else None


def passages(item, singers, every, start, stop):
    """The words each person sings in every place one item names."""
    first, *last = item.split(" ... ")
    found, nth = sung(first, singers, start, stop)
    if not every:
        found = found[(nth or 1)-1:][:1]
    if not last:
        return [own for _, own in found]
    ends, nth = sung(last[0], singers, start, stop)
    result = []
    for at, own in found:
        after = max(singers[who][b]["start"] for who, (_, b) in own.items())
        end = next((own for t, own in (ends[nth-1:nth] if nth else ends) if t > after), None)
        if end:
            until = max(singers[who][b]["start"] for who, (_, b) in end.items())
            inside = {who: [i for i, w in enumerate(words) if at <= w["start"] <= until]
                      for who, words in singers.items()}
            result.append({who: (own[0], own[-1]) for who, own in inside.items() if own})
    return result


def window(who, first, last, singers, bars):
    """A singer is never exactly on the record, so a window opens in the gap before its words and
    closes in the gap after them. Nobody else on the same mic is inside it if there is a gap."""
    words = singers[who]
    lo, hi = words[first]["start"], max(w["end"] for w in words[first:last+1])
    bar = min(max(bisect_right(bars, lo)-1, 0), len(bars)-2)
    beat = (bars[bar+1]-bars[bar]) / 4
    opens, closes = max(0., lo-beat/2), hi+beat
    if first:
        opens = max(opens, (words[first-1]["end"]+lo) / 2)
    if last+1 < len(words):
        closes = min(closes, (hi+words[last+1]["start"]) / 2)
    for word in (w for key, others in singers.items() if key != who and key[0] == who[0] for w in others):
        if word["start"] < lo:
            opens = max(opens, min(lo, (word["end"]+lo) / 2))
        if word["end"] > hi:
            closes = min(closes, max(hi, (hi+word["start"]) / 2))
    return opens, closes


def windows(cue, singers, bars, start, stop):
    """When each item of a cue is sung between two times, by which mic, and when its last word starts.
    `singers` has the words of each person under (mic, place in its window)."""
    result = {}
    for item in items(cue):
        for own in passages(item, singers, cue.startswith("on every "), start, stop):
            spans = {}
            for who, (first, last) in own.items():
                own_window = *window(who, first, last, singers, bars), singers[who][last]["start"]
                a, b, word = spans.get(who[0], own_window)
                spans[who[0]] = min(a, own_window[0]), max(b, own_window[1]), max(word, own_window[2])
            result.setdefault(item, []).extend((mic, *span) for mic, span in spans.items() if span[1] > span[0])
    return result


def held(values, mic, word, singers, stop):
    """A held echo is written up to a word. Find when this mic next starts to sing it after `word`."""
    if "delay_hold" not in values:
        return values
    own = {who: words for who, words in singers.items() if who[0] == mic}
    found, _ = sung(values["delay_hold"], own, math.nextafter(word, math.inf), stop)
    if not found:
        raise ValueError(f"No match for until {values['delay_hold']} after the held word")
    return dict(values, delay_hold=found[0][0])


def between(value, event, a, b):
    """A setting from one time to another. A move that another word interrupts carries on where it would be."""
    if not isinstance(value, list):
        return value
    return [value[0] + (t-event["time"]) / (event["until"]-event["time"]) * (value[1]-value[0]) for t in (a, b)]


def flatten(events):
    """Turn overlapping windows into one list of steps. A setting written later wins."""
    events = sorted(events, key=lambda e: e["line"])
    edges = sorted({t for e in events for t in (e["time"], e["until"])})
    steps = []
    for a, b in zip(edges, edges[1:]):
        values = {}
        for event in events:
            if event["time"] <= a and b <= event["until"]:
                values.update({key: between(value, event, a, b) for key, value in event["values"].items()})
        moves = any(isinstance(value, list) for value in values.values())
        if steps and steps[-1][1] == a and steps[-1][2] == values and not moves:
            steps[-1][1] = b
        elif values:
            steps.append([a, b, values])
    return steps


def native(values):
    """The desk's vocal mode is three switches in the engine. Every other setting has the same name there."""
    result = {}
    for key, value in values.items():
        if key == "vocal_mode":
            result.update(tuned=value != "off", autoharmony=value == "autoharmony")
        elif key == "vocal_engine":
            result["rubberband"] = value == "rubberband"
        else:
            result[key] = value
    return result


def publish(desk, cues):
    """Give the audio thread the words of the take that is playing. A knob or a cue stays in charge
    of everything around them, because the engine only lays these values over its own."""
    words = cues.words if cues else {}
    signature = (cues, desk.audio.call("active")) if words else None
    if signature == getattr(desk, "published_words", None):
        return
    for lane in range(4):
        steps = words.get(lane, [])
        rows = [native(values) for *_, values in steps]
        keys = [key.encode() for row in rows for key in row]
        # A move has a start and an end. Anything else stays where it is.
        values = [value if isinstance(value, list) else (value, value) for row in rows for value in row.values()]
        if not desk.audio.call(
                "words", lane, (C.c_double * (2*len(steps)))(*(t for a, b, _ in steps for t in (a, b))),
                (C.c_int * len(steps))(*map(len, rows)), len(steps), (C.c_char_p * len(keys))(*keys),
                *((C.c_float * len(keys))(*ends) for ends in (zip(*values) if values else ((), ())))):
            raise ValueError("The engine can't hold one of the settings written for a word")
    desk.published_words = signature
