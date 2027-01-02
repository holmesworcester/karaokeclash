"""Locate published song-form labels on the timed vocal of this recording."""
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import sqlite3
import unicodedata
import zlib
from contextlib import closing
import re
from threading import Lock
import time
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from transcript_audit import tokens


class LyricContainers(HTMLParser):
    """Read visible lyric containers, preserving line breaks across inline tags."""
    def __init__(self):
        super().__init__()
        self.depth = 0
        self.parts = []
        self.excluded_div = 0
        self.instrumental = False

    def handle_starttag(self, tag, attrs):
        if tag == "meta":
            attrs = dict(attrs)
            if attrs.get("property") == "og:description" and attrs.get("content", "").strip().lower() == "[instrumental]":
                self.instrumental = True
            return
        if self.excluded_div:
            self.excluded_div += tag == "div"
            return
        if self.depth and tag == "div" and dict(attrs).get("data-exclude-from-selection") == "true":
            self.excluded_div = 1
            return
        if tag == "div" and (self.depth or dict(attrs).get("data-lyrics-container") == "true"):
            self.depth += 1
        if self.depth and tag in ("br", "div", "p"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if self.excluded_div:
            self.excluded_div -= tag == "div"
            return
        if self.depth and tag == "div":
            self.depth -= 1
            self.parts.append("\n")

    def handle_data(self, data):
        if self.depth and not self.excluded_div:
            self.parts.append(data)


_provider_lock = Lock()
_next_request = defaultdict(float)
_retry_after = defaultdict(float)


def get(url):
    if os.environ.get("KARAOKE_LYRICS_OFFLINE") == "1":
        raise OSError("Online lyric lookup disabled")
    host = urlsplit(url).hostname
    with _provider_lock:
        now = time.monotonic()
        if _retry_after[host] > now:
            raise OSError(f"{host} rate limit, retry later")
        slot = max(now, _next_request[host])
        _next_request[host] = slot + 1.0
    time.sleep(max(0, slot-time.monotonic()))
    with _provider_lock:
        if _retry_after[host] > time.monotonic():
            raise OSError(f"{host} rate limit, retry later")
    try:
        with urlopen(Request(url, headers={"User-Agent": "KaraokePlayground4/1"}), timeout=12) as response:
            return response.read().decode()
    except HTTPError as error:
        if error.code == 429:
            delay = error.headers.get("Retry-After", "")
            with _provider_lock:
                _retry_after[host] = time.monotonic() + (int(delay) if delay.isdigit() else 60)
        raise


def artist_key(name):
    # Yaz is the North American release name of Yazoo.
    name = re.split(r"\s+(?:feat\.?|ft\.?)\s+", name, flags=re.I)[0]
    value = title_key(name)
    return {"yaz": "yazoo", "alicedj": "alicedeejay"}.get(value,value)


def title_key(value):
    letters = unicodedata.normalize("NFKD", value)
    return "".join(tokens("".join(c for c in letters if not unicodedata.combining(c))))


def index_path():
    data = Path(os.environ.get("KARAOKE_DATA", "/mnt/storage/holmes-karaoke"))
    return Path(os.environ.get("KARAOKE_LYRIC_INDEX", data/"private/published-lyrics/index.sqlite3"))


def local_sheet(artist, title, heard=()):
    index = index_path()
    if not index.is_file():
        return None
    short = re.sub(r"\s*[\[(][^()\[\]]+[\])]\s*$", "", title).strip() or title
    lead = re.split(r"\s+(?:&|and|×|presents)\s+|,\s+", artist, maxsplit=1, flags=re.I)[0]
    with closing(sqlite3.connect(index.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        source = db.execute("select source from provenance").fetchone()[0]
        def sheet(row):
            credit, name, blob = row
            return dict(source=f"{credit} - {name} ({source})", text=zlib.decompress(blob).decode())
        for performer in dict.fromkeys((artist_key(artist),artist_key(lead))):
            tracks = [title_key(title),title_key(short)]
            for track in dict.fromkeys(tracks + [t.replace("'", "") for t in tracks]):
                rows = db.execute("select credit,name,lyrics from sheets where artist=? and title=? limit 2",
                                  (performer,track)).fetchall()
                if len(rows) == 1:
                    return sheet(rows[0])
            # Some catalogs include a subtitle or omit punctuation. Require the
            # recording itself to distinguish editions returned by a broader title search.
            prefix = title_key(short).replace("'", "")
            if not heard or len(prefix) < 5:
                continue
            rows = db.execute("select credit,name,lyrics from sheets where artist=? and title like ? limit 20",
                              (performer,prefix+"%")).fetchall()
            ranked = {}
            for row in rows:
                item = sheet(row)
                words = tuple(tokens(re.sub(r"\[[^\]]*\]", " ", item["text"])))
                if words not in ranked:
                    score = SequenceMatcher(None, heard, words, autojunk=False).ratio()
                    ranked[words] = (score,item)
            ordered = sorted(ranked.values(),key=lambda v:v[0],reverse=True)
            if ordered and ordered[0][0] >= .58 and (len(ordered)==1 or ordered[0][0]-ordered[1][0] >= .04):
                return ordered[0][1]
    return None


def labeled_sheet(artist, title):
    short = re.sub(r"\s*[\[(][^()\[\]]+[\])]\s*$", "", title).strip() or title
    performer = re.split(r"\s+(?:feat\.?|ft\.?)\s+", artist, flags=re.I)[0]
    query = urlencode({"q": performer + " " + short})
    sections = json.loads(get("https://genius.com/api/search/song?" + query))["response"]["sections"]
    titles = ["".join(tokens(t)) for t in (title, short)]
    choices = []
    for section in sections:
        for hit in section.get("hits", []):
            song = hit.get("result", {})
            name = "".join(tokens(song.get("title", "")))
            url = song.get("url", "")
            if (name in titles and artist_key(song.get("primary_artist", {}).get("name", "")) == artist_key(artist)
                    and urlsplit(url).netloc == "genius.com" and urlsplit(url).scheme == "https"):
                choices.append((titles.index(name), url))
    if not choices:
        return None
    rank, url = min(choices)
    if len({u for r, u in choices if r == rank}) > 1:
        return None
    page = LyricContainers()
    page.feed(get(url))
    page.close()
    return dict(source=url, text="".join(page.parts), parserVersion=3, instrumental=page.instrumental)


HEADER = re.compile(r"^\s*\[(verse|chorus|pre[- ]?chorus|post[- ]?chorus|hook|refrain|bridge|intro|outro)"
                    r"(?:\s+\d+)?(?:\s*[:,][^\]]*)?\]", re.I)


def passages(text):
    blocks = []
    active = None
    for line in text.splitlines():
        line = re.sub(r"^(?:\s*\[\d+:\d+(?:\.\d+)?\])+", "", line).strip()
        heading = HEADER.match(line)
        if heading:
            kind = heading[1].lower().replace(" ", "-")
            kind = {"hook": "chorus", "prechorus": "pre-chorus", "postchorus": "post-chorus"}.get(kind, kind)
            active = []
            blocks.append((kind, active))
            line = line[heading.end():]
        elif line.startswith("["):
            active = None
        if active is not None:
            active.extend(tokens(line))
    return [(k, tuple(ws)) for k, ws in blocks if ws]


def locate(text, timed, source):
    """Vote for local starts, then require word order, coverage and both ends."""
    spoken = [w for _, _, w in timed]
    positions = defaultdict(list)
    for i, word in enumerate(spoken):
        positions[word].append(i)
    hits = {}
    motifs = set()
    patterns = dict.fromkeys(passages(text))
    for kind, phrase in list(patterns):
        for size in range(4, len(phrase)//2+1):
            if len(phrase) % size == 0 and phrase == phrase[:size]*(len(phrase)//size):
                motifs.add((kind,phrase[:size]))
                patterns[kind, phrase[:size]] = None
                break
        else:
            # Also register repeated-half motifs for choruses/refrains when Genius
            # writes a 2x chorus with minor lyric tweaks in the second half, while
            # radio edits or Whisper only capture one half.
            if kind in ("chorus", "refrain") and len(phrase) >= 24:
                mid = len(phrase) // 2
                if SequenceMatcher(None, phrase[:mid], phrase[mid:], autojunk=False).ratio() >= 0.72:
                    motifs.add((kind, phrase[:mid]))
                    patterns[kind, phrase[:mid]] = None
    _FILLER = {"oh", "ooh", "ah", "aah", "la", "na", "uh", "yeah", "yea", "hey", "ay", "ayy", "woah", "whoa", "da", "do", "ha"}
    for kind, phrase in patterns:
        n = len(phrase)
        if n < 4:
            continue
        uniq = set(phrase)
        low_unique_chorus = (
            kind in ("chorus", "refrain")
            and len(uniq) < 3
            and any(len(w) >= 4 and w not in _FILLER for w in uniq)
        )
        if len(uniq) < 3 and not low_unique_chorus:
            continue
        offsets = Counter(h - p for p, w in enumerate(phrase) for h in positions[w])
        margin = max(2, min(10, n//5))
        tried = set()
        for start, votes in offsets.most_common():
            if votes < max(2, n//12):
                break
            if start in tried:
                continue
            tried.update(range(start-1, start+2))
            lo, hi = max(0, start-margin), min(len(spoken), start+n+margin)
            matcher = SequenceMatcher(None, phrase, spoken[lo:hi], autojunk=False)
            blocks = matcher.get_matching_blocks()[:-1]
            if not blocks:
                continue
            first, last = blocks[0], blocks[-1]
            a, b = lo+first.b, lo+last.b+last.size
            matched = sum(m.size for m in blocks)
            if low_unique_chorus:
                if (first.a > 1 or n-last.a-last.size > 1
                        or matched < max(4, .75*n) or matched < .75*(b-a)):
                    continue
            else:
                strict_ok = (
                    first.a <= min(3, n//6)
                    and n-last.a-last.size <= min(3, n//6)
                    and matched >= max(4, .62*n)
                    and matched >= .64*(b-a)
                )
                # Allow high-precision chorus/refrain matches when a radio edit or ASR
                # drops part of a long Genius chorus block (e.g., 44/44 sung words match).
                partial_chorus_ok = (
                    kind in ("chorus", "refrain")
                    and n >= 16
                    and matched >= max(8, .44*n)
                    and matched >= .75*(b-a)
                    and first.a <= min(6, n//3)
                    and n-last.a-last.size <= min(6, n//3)
                )
                if not (strict_ok or partial_chorus_ok):
                    continue
            max_gap = 20000 if (kind in ("chorus", "refrain") and matched >= .70*(b-a)) else 12000
            if (any(timed[i][1]-timed[i][0] > 12000 for i in range(a,b))
                    or any(timed[i][0]-timed[i-1][1] > max_gap for i in range(a+1,b))):
                continue
            score = 2*matched/(n+b-a)
            key = (a,b,kind)
            value = (score, (kind,phrase) not in motifs)
            hits[key] = max(value, hits.get(key,(0,False)))
    chosen = []
    # A chorus written as four repeated hook lines is one musical section.
    # Prefer its complete span. Use motif matches where recognition dropped lines.
    def priority(item):
        (a,b,_), (score,whole) = item
        return (-round(score*10), not whole, a-b, a)
    edge_margin = max(8, int(0.10 * len(spoken)))
    def _preferred_over(kind, other_kind, a, b):
        """Resolve chorus vs intro/outro tie so repeated chorus-outros don't cancel out."""
        if kind in ("chorus", "refrain") and other_kind == "outro":
            return b < len(spoken) - edge_margin
        if kind == "outro" and other_kind in ("chorus", "refrain"):
            return b >= len(spoken) - edge_margin
        if kind in ("chorus", "refrain") and other_kind == "intro":
            return a > edge_margin
        if kind == "intro" and other_kind in ("chorus", "refrain"):
            return a <= edge_margin
        return False
    for (a,b,kind), (score,whole) in sorted(hits.items(), key=priority):
        if any(a < y and b > x for x,y,_ in chosen):
            continue
        if any(k != kind and min(b,y)-max(a,x) > .7*min(b-a,y-x) and other[0] >= score-.03
               and not _preferred_over(kind, k, a, b)
               for (x,y,k),other in hits.items()):
            continue
        chosen.append((a,b,kind))
    result = []
    last_motif = False
    for a,b,k in sorted(chosen):
        score,whole = hits[a,b,k]
        start,end = timed[a][0],timed[b-1][1]
        if result and start < result[-1]["endMs"]:
            continue
        if not whole and last_motif and k == result[-1]["kind"] and start-result[-1]["endMs"] < 2200:
            result[-1]["endMs"] = end
        elif end > start:
            result.append(dict(kind=k,startMs=start,endMs=end,source=source,
                               wordAgreement=round(score,4),estimated=True))
        last_motif = not whole and bool(result)
    return result


def correct_words(rows, reference):
    """Replace short equal-length disagreements between word anchors, keeping each sung interval."""
    positions = defaultdict(list)
    for i, word in enumerate(reference):
        positions[word].append(i)
    # Leave punctuation-only and compound display tokens intact.
    original = [w for line, _ in rows for w in line]
    words = [part[0] if len(part := tokens(w)) == 1 else None for w in original]
    spans = [span for _, times in rows for span in times]
    edits = {}
    for _ in range(3):
        proposals = []
        for a in range(1, len(words)-1):
            if words[a] is None:
                continue
            for size in range(1, min(4, len(words)-1-a)+1):
                b = a + size
                options = {}
                for prior in positions.get(words[a-1], ()):
                    i = prior+1
                    j = i+size
                    if j >= len(reference) or reference[j] != words[b]:
                        continue
                    left = right = 1
                    while left < min(8,a,i) and reference[i-left-1] == words[a-left-1]:
                        left += 1
                    while right < min(8,len(words)-b,len(reference)-j) and reference[j+right] == words[b+right]:
                        right += 1
                    new = tuple(reference[i:j])
                    options[new] = max(options.get(new,0), left+right)
                if not options:
                    continue
                ranked = sorted(options, key=options.get, reverse=True)
                new = ranked[0]
                strength = options[new]
                if (strength < max(5, size+3) or tuple(words[a:b]) == new
                        or words[a] == new[0] or words[b-1] == new[-1]
                        or None in words[a:b] or any(i in edits for i in range(a,b))
                        or (len(ranked)>1 and strength-options[ranked[1]] < 2)):
                    continue
                proposals.append((-strength, size, a, new))
        before = len(edits)
        for _, size, a, new in sorted(proposals):
            if any(i in edits for i in range(a,a+size)):
                continue
            for i, word in enumerate(new,a):
                if word != words[i]:
                    edits[i] = word
                    words[i] = word
        if len(edits) == before:
            break
    # An ASR dropout can erase one anchor. Reuse a substitution only after this
    # recording independently establishes it twice and the surviving phrase agrees.
    learned = defaultdict(Counter)
    for i, new in edits.items():
        learned[tuple(tokens(original[i]))][new] += 1
    for i, old in enumerate(words):
        options = learned.get((old,), {})
        if i in edits or old in positions or len(options) != 1:
            continue
        new, count = next(iter(options.items()))
        if count < 2:
            continue
        for pos in positions[new]:
            left = i >= 4 and pos >= 4 and words[i-4:i] == list(reference[pos-4:pos])
            right = len(words)-i > 4 and words[i+1:i+5] == list(reference[pos+1:pos+5])
            if left or right:
                edits[i] = new
                break
    offset = 0
    corrected = []
    for line, times in rows:
        corrected.append([[edits.get(offset+i, w) for i,w in enumerate(line)], times])
        offset += len(line)
    changes = [dict(startMs=spans[i][0], endMs=spans[i][1], heard=original[i], published=w)
               for i,w in sorted(edits.items())]
    return corrected, changes
