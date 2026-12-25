"""Find untimed word sheets for recordings with incomplete catalog credits."""
import hashlib
import json
import re
import time
from difflib import SequenceMatcher
from urllib.error import HTTPError
from urllib.parse import quote

from import_queue import read, save
from labeled_lyrics import artist_key, get, local_sheet, title_key
from transcript_audit import tokens


# Additional work credits for covers, samples and alternate release titles.
# These are search hints. Each result retains the actual published credit.
WORKS = {
    ("Original Broadway Cast of MJ", "Man in the Mirror"): ("Michael Jackson", "Man in the Mirror"),
    ("Myles Frost & Whitney Bashor", "Human Nature"): ("Michael Jackson", "Human Nature"),
    ("Jason & Company", "Hurt"): ("Johnny Cash", "Hurt"),
    ("Traditional", "Bella ciao"): ("Modena City Ramblers", "Bella ciao"),
    ("Chase Maverix", "Bette Davis Eyes"): ("Kim Carnes", "Bette Davis Eyes"),
    ("Danell Arma", "Disparate Youth"): ("Santigold", "Disparate Youth"),
    ("John W, Allison Nunes & B2Better", "Satisfaction"): ("Benny Benassi", "Satisfaction"),
    ("Foxx Milliyone", "Friday Night"): ("Foxx", "Friday Night"),
}


def work_queries(artist, title):
    base = re.sub(r"\s*\([^()]*\)\s*$", "", title).strip()
    yield artist, title
    if (artist, base) in WORKS:
        yield WORKS[artist, base]
    if artist.startswith("Treal Lee & Prince Rick") and title.startswith("Walk Around the Club"):
        yield "Treal Lee & Prince Rick", "Throwed Off (F*** Everybody) (feat. Solace)"
    parts = base.split(" × ")
    credits = artist.split(" & ")
    if len(parts) == len(credits) and len(parts) > 1:
        yield from zip(credits, parts)


def instrumental_credit(job, artist, title, seconds):
    """Report the catalog's classification for the matching edit without changing the score."""
    if not seconds:
        return None
    nearest = None
    for path in job.glob("lrclib-search-*.json"):
        for row in read(path):
            if not row.get("instrumental") or title_key(row["trackName"]) != title_key(title):
                continue
            credit = artist_key(row["artistName"])
            if credit != artist_key(artist) and (artist_key(artist), credit) != ("rune", "runerk"):
                continue
            delta = abs((row.get("duration") or 0) - seconds)
            if delta <= 2 and (nearest is None or delta < nearest[0]):
                nearest = delta, row["id"]
    return f"LRCLIB {nearest[1]}" if nearest else None


def find_words(job, artist, title, raw, search, report):
    cache = job / "catalog-word-sheet.json"
    heard = [t for line, _ in raw for w in line for t in tokens(w)]
    signature = hashlib.sha256(json.dumps([3, artist, title, heard, report.get("referenceId")]).encode()).hexdigest()
    if cache.is_file():
        old = read(cache)
        age = time.time() - cache.stat().st_mtime
        reusable = old.get("sheet") and not old.get("errors")
        if old.get("signature") == signature and (reusable or age < (300 if old.get("errors") else 86400)):
            return old.get("sheet")

    best = None
    errors = []
    sequence = re.sub(r"\s*\([^()]*\)\s*$", "", title).split(" / ")
    if len(sequence) > 1:
        # A live medley can contain instrumental movements. Keep separate credits
        # for the movements for which the catalog supplies actual words.
        movements = []
        for movement in sequence:
            try:
                rows = search(job, artist, movement)
            except (OSError, ValueError) as error:
                errors.append(str(error))
                continue
            options = [r for r in rows if artist_key(r["artistName"]) == artist_key(artist)
                       and title_key(r["trackName"]) == title_key(movement) and r.get("plainLyrics")
                       and not r.get("instrumental")]
            if options:
                row = max(options, key=lambda r: SequenceMatcher(None, heard, tokens(r["plainLyrics"]), autojunk=False).ratio())
                movements.append(row)
        if movements:
            text = "\n".join(r["plainLyrics"] for r in movements)
            score = SequenceMatcher(None, heard, tokens(text), autojunk=False).ratio()
            best = dict(text=text, source=" + ".join(f"LRCLIB {r['id']} ({r['trackName']})" for r in movements),
                        agreement=score, credit=[artist,title], verified=False)

    for performer, track in dict.fromkeys(work_queries(artist, title)):
        candidates = []
        alternate = (performer, track) != (artist, title)
        if alternate:
            indexed = local_sheet(performer, track, heard)
            if indexed:
                candidates.append(indexed)
        try:
            rows = search(job, performer, track)
        except (OSError, ValueError) as error:
            errors.append(str(error))
            rows = []
        for row in rows:
            text = row.get("plainLyrics") or row.get("syncedLyrics")
            if not text or row.get("instrumental"):
                continue
            previous = bool(report.get("referenceId")) and row.get("id") == report["referenceId"]
            if not previous and (artist_key(row["artistName"]) != artist_key(performer)
                                 or title_key(row["trackName"]) != title_key(track)):
                continue
            candidates.append(dict(source=f"LRCLIB {row['id']} ({row['artistName']} - {row['trackName']})", text=text))
        if not candidates:
            url = "https://api.lyrics.ovh/v1/" + "/".join(quote(v,safe="") for v in (performer,track))
            try:
                text = json.loads(get(url)).get("lyrics", "").strip()
                if text:
                    candidates.append(dict(source=url,text=text))
            except HTTPError as error:
                if error.code != 404:
                    errors.append(str(error))
            except (OSError, ValueError) as error:
                errors.append(str(error))
        for item in candidates:
            words = tokens(re.sub(r"\[[^\]\n]*\]", " ", item["text"]))
            if len(words) < 4:
                continue
            matcher = SequenceMatcher(None, heard, words, autojunk=False)
            score = matcher.ratio()
            if best is None or score > best["agreement"]:
                best = dict(**item, agreement=score, credit=[performer,track],
                            verified=score >= .45 and matcher.find_longest_match().size >= 4)
    save(cache, dict(query=[artist,title],signature=signature,sheet=best,errors=errors))
    return best
