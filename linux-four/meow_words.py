"""Any word, of any length, as a meow: the longer it is held, the longer the meow is written."""

HELD = .5   # Seconds a plain "meow" lasts.
EACH = .25  # And one more letter for every this much longer.


def meow(seconds):
    extra = max(0, round((seconds - HELD) / EACH))
    share = [(extra + 2 - n) // 3 for n in range(3)]  # The e, the o and the w in turn.
    return "m" + "e" * (1 + share[0]) + "o" * (1 + share[1]) + "w" * (1 + share[2])


def meowed(words, ranges):
    """The words that start within one of the time ranges, turned to meows."""
    return [dict(w, text=meow(w["end"] - w["start"])) if any(a <= w["start"] < b for a, b in ranges) else w
            for w in words]
