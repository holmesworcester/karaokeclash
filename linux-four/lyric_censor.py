"""Display-time censoring for the n-word across karaoke lyric surfaces."""
import re

# Match n-word variants at non-letter boundaries (so hyphenated forms like
# "baller-..." or "...-rish" are caught while unrelated words like "snigger",
# "niggle", or "niggardly" are left alone).
_N_WORD = re.compile(
    r"(?<![A-Za-z])([Nn])[Ii]+[Gg]{2,}"
    r"(?:[Aa]+[Hh]*[SsZz]*|[Ee]+[Rr]+[SsZz]*|[Uu]+[Hh]+[SsZz]*|[Ii]+[Nn]+(?:[Gg])?|[SsZz]+)"
    r"(?![A-Za-z])"
)


def censor_text(text):
    """Replace n-word variants with first letter + underscores, keeping length and punctuation."""
    if not text:
        return text
    return _N_WORD.sub(lambda m: m.group(1) + "_" * (len(m.group(0)) - 1), text)


def censor_words(words):
    """Return a tuple of display-censored lyric tokens with the same length as `words`."""
    return tuple(censor_text(word) for word in words)


def match_token(value):
    """Normalize a lyric token so raw and display-censored n-word forms match identically."""
    if not value:
        return ""
    return "".join(re.findall(r"\w+", censor_text(value).casefold()))
