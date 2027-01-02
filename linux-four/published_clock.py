"""Pick the published sheet that is sung on this recording, and put its words on the recording's clock."""
from difflib import SequenceMatcher
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
from threading import BoundedSemaphore
import time

from extraction import check_rows
from import_queue import read, save
from labeled_lyrics import artist_key, title_key
from lyric_sections import section_sheet

from transcript_audit import compare, tokens
from voice_fit import sung_here

# Audio inference uses several CPU threads. Other workers can fetch and check sheets concurrently.
_MODEL_SLOTS = BoundedSemaphore(3)
WORDS = 5          # recognized words in a passage that the sheet's silence may not take away
SHEETS = 8         # versions the timing model compares, about a second each
DAY = 86400
# The catalog or the model could not answer. This says nothing about the song, so the importer tries again.
UNANSWERED = "lookup or model unavailable"
# Cyrillic letters that look like Latin ones.
LOOKALIKES = str.maketrans("асеорхуіјѕАВСЕНКМОРТХІЈЅ","aceopxyijsABCEHKMOPTXIJS")
ENGLISH = frozenset("""the you i and to a me my it in of that on is be your for don't i'm we with this all when so can
                    know but what just like""".split())


def quarters(rows, observations):
    """How many independently recognized words agree with each quarter of the timed sheet."""
    expected = sorted((a,b,t,"lead") for line,spans in rows for w,(a,b) in zip(line,spans) for t in tokens(w))
    if not expected:
        raise ValueError("The reference contains no timed words")
    start, end = expected[0][0], max(b for a,b,t,lane in expected)
    windows = []
    for i in range(4):
        a,b = start+(end-start)*i/4, start+(end-start)*(i+1)/4
        heard = [w for w in observations if a <= w[0] < b]
        windows.append(dict(heard=len(heard), matched=compare(expected, heard)["matched"]))
    return dict(startMs=start, endMs=end, windows=windows)


def corroborated(windows):
    return (all(w["heard"] >= 6 and w["matched"]/w["heard"] >= .55 for w in windows)
            and sum(w["matched"] for w in windows) >= .65*sum(w["heard"] for w in windows))


def apply_clock(original, aligned, start, end):
    """Keep outside vocal cues and their recording times when the sheet covers only part of the track."""
    def outside(before):
        result = []
        for words,spans in original:
            kept = [(w, [a,min(b,start)] if before else [max(a,end),b])
                    for w,(a,b) in zip(words,spans) if (a < start if before else b > end)]
            if kept:
                result.append([[w for w,_ in kept],[span for _,span in kept]])
        return result
    return outside(True) + aligned + outside(False)


def readable(rows):
    """Tells words the sheet's own alphabet could spell from noise recognition wrote in another script."""
    letters = {c for words,_ in rows for w in words for c in w.casefold() if c.isalpha()}
    def check(word):
        own = {c for c in word.casefold() if c.isalpha()}
        return not own or bool(own & letters)
    return check


def fill_passages(aligned, original, passages):
    """Put the recording's own words into the passages a sheet skips. A word belongs where its middle is."""
    can_read = readable(aligned)
    filled = list(aligned)
    for lo,hi in passages:
        for words,spans in original:
            kept = [(w,[max(a,lo),min(b,hi)]) for w,(a,b) in zip(words,spans) if lo <= (a+b)/2 < hi and can_read(w)]
            if kept:
                filled.append([[w for w,_ in kept],[span for _,span in kept]])
    return sorted(filled,key=lambda row: row[1][0][0])


def line_prior(text, seconds):
    """Approximate word positions solely for comparing candidate editions before acoustic alignment."""
    lines = []
    for line in section_sheet(text)[0].splitlines():
        match = re.fullmatch(r"\[(\d+):(\d+(?:\.\d+)?)\]\s*(.*)", line.strip())
        if match:
            start = round((60*int(match[1])+float(match[2]))*1000)
            if not 0 <= start <= seconds*1000+20 or (lines and start < lines[-1][0]):
                return []
            lines.append((start,tokens(match[3])))
    rows = []
    for i,(start,words) in enumerate(lines):
        if not words:
            continue
        stop = min(lines[i+1][0] if i+1<len(lines) else round(seconds*1000),start+6000)
        if stop <= start:
            continue
        times = [round(start+(stop-start)*j/len(words)) for j in range(len(words)+1)]
        rows.append([words,list(zip(times,times[1:]))])
    return rows


def base_title(title):
    """The song's own name, without the notes catalogs add after it: "(Radio Edit)", '- From "Les Misérables"'."""
    short = title.strip()
    while True:
        start = len(short)
        if short.endswith((")","]")):
            depth = 0
            while start:
                start -= 1
                depth += (short[start] in ")]")-(short[start] in "([")
                if not depth:
                    break
        elif dash := re.search(r"\s[-–—]\s(?!.*\s[-–—]\s)",short):
            start = dash.start()
        rest = short[:start].strip()
        if not rest or rest == short:
            return short or title
        short = rest


def title_keys(title):
    return {title_key(title),title_key(base_title(title))}-{""}


def latin_words(text):
    """Some sheets have a Cyrillic letter inside an English word ("mor\u0435"), which the timing model cannot read."""
    def fix(match):
        word = match[0].translate(LOOKALIKES)
        return word if word.isascii() and re.search("[A-Za-z]",match[0]) else match[0]
    return re.sub(r"[^\W\d_]+",fix,text)


def fitting_sheets(candidates, artist, title, seconds, observed):
    """The different sheets for this artist, title and length. The voice chooses among them later.
    With no artist, anyone's sheet will do: a song list may credit the film where the sheet credits the singer.

    Popular songs have dozens of versions. Those closest to the recognized words go first, which only decides
    what the timing model gets to compare: recognition mishears singing and cannot rule a sheet out."""
    heard = [w for _,_,w in observed]
    acceptable = title_keys(title)
    versions = {}
    for sheet in candidates:
        if (not isinstance(sheet,dict) or not sheet.get("id") or not sheet.get("syncedLyrics")
                or not isinstance(sheet.get("duration"),(float,int)) or abs(sheet["duration"]-seconds)>3
                or (artist is not None and artist_key(sheet.get("artistName") or "")!=artist_key(artist))
                or not title_keys(sheet.get("trackName") or "") & acceptable):
            continue
        # Some sheets were uploaded with every apostrophe doubled.
        sheet = dict(sheet,syncedLyrics=latin_words(sheet["syncedLyrics"].replace("''","'")))
        rows = line_prior(sheet["syncedLyrics"],seconds)
        if rows:
            # Listings share sheets. The same words two seconds apart are still the same version.
            version = tuple(w for ws,_ in rows for w in ws), round(rows[0][1][0][0]/2000)
            versions.setdefault(version,[]).append(sheet)
    def order(version):
        (words,_), copies = version
        return -SequenceMatcher(None,heard,words,autojunk=False).ratio(), -len(copies), copies[0]["id"]
    # "hey x8" is not written out to be sung. Use such a sheet only when there is no other.
    written = {v:c for v,c in versions.items() if not any(re.fullmatch(r"x\d+|\d+x",w) for w in v[0])}
    ranked = sorted((written or versions).items(),key=order)
    return [sheets[0] for _,sheets in ranked[:SHEETS]]


def sung_language(detected, sheets):
    """An English sheet settles it when a musical intro made the detector answer Welsh."""
    words = tokens(re.sub(r"\[[^\]]*\]", " ", sheets[0]["syncedLyrics"]))
    return "en" if words and sum(w in ENGLISH for w in words) >= .2*len(words) else detected


def align_candidate(job, sheets, guide, seconds, language, observed, recording_sha):
    """Time the sheet that fits the voice best, and keep it only with proof that it is what is sung."""
    from scripted_song import HERE, KIT, model_command

    with tempfile.TemporaryDirectory(dir=job) as work:
        dest = Path(work)
        files = []
        for sheet in sheets:
            files.append(dest/f"sheet-{sheet['id']}.lrc")
            files[-1].write_text(section_sheet(sheet["syncedLyrics"])[0])
        model_command([HERE/"song_models.py","align",guide,dest,"--kit",KIT,"--language",language,"--lrc",*files])
        rows = read(dest/"rows.json")
        check_rows(rows,seconds)
        fits = read(dest/"fit.json")
        fit = fits["sheets"][fits["chosen"]]
        proof = quarters(rows,observed)
        heard = corroborated(proof["windows"])
        # The pass mark was measured on the English model only.
        if not heard and not (language.startswith("en") and sung_here(fit)):
            raise ValueError(f"Neither the voice nor the recognized words support this sheet: {fit}, {proof['windows']}")
        if not heard:
            # Recognition was wrong about the song, so none of its words stay before or after the sheet's.
            proof.update(startMs=0,endMs=round(seconds*1000))
        # A sheet may end early or skip a repeat. Better a misheard word there than none.
        can_read = readable(rows)
        kept = [[a,b] for a,b in fit.get("leftOut",()) if a < proof["endMs"] and b > proof["startMs"]
                and sum(a <= w[0] < b and can_read(w[2]) for w in observed) >= WORDS]
        chosen = sheets[fits["chosen"]]
        save(job/"published-clock.json",dict(**proof,rows=rows,kept=kept,source=f"LRCLIB {chosen['id']}",voiceFit=fit,
             recordingSha256=recording_sha,language=language,ctc=read(dest/"ctc.json"),releases=read(dest/"releases.json")))
        return chosen


def recover_clock(job, artist, title, seconds, language, observed, guide, recording_sha, *, search):
    """Run the same resumable edition check on fresh imports and historical recognition jobs."""

    result = job/"published-clock-review.json"
    inputs = [5,artist,title,recording_sha,language,observed]
    stamp = hashlib.sha256(json.dumps(inputs).encode()).hexdigest()
    accepted = job/"published-clock.json"
    if accepted.is_file() and read(accepted).get("recordingSha256")==recording_sha:
        return "aligned"
    old = read(result) if result.exists() else {}
    if old.get("stamp")==stamp and old["status"]!="aligned" and old.get("retryAfter",float("inf"))>time.time():
        return old["status"]
    status = "no corroborated synced edition"
    review = dict(stamp=stamp)
    try:
        artist_base = re.split(r"\s+(?:feat\.?|ft\.?)\s+",artist,flags=re.I)[0]
        sheets = []
        short = base_title(title)
        for performer,track,anyone in dict.fromkeys(((artist,title,False),(artist_base,short,False),(artist,short,True))):
            sheets = fitting_sheets(search(performer,track,anyone=anyone),None if anyone else artist,
                                    title,seconds,observed)
            if sheets:
                break
        if sheets:
            if not Path(guide).is_file():
                raise FileNotFoundError(f"The singer's stem is missing: {guide}")
            model_language = sung_language(language,sheets)
            review.update(sheets=[sheet["id"] for sheet in sheets], recognizedLanguage=language,
                          alignmentLanguage=model_language)
            with _MODEL_SLOTS:
                chosen = align_candidate(job,sheets,guide,seconds,model_language,observed,recording_sha)
            review["referenceId"] = chosen["id"]
            status = "aligned"
    except (OSError, TimeoutError) as error:
        status = UNANSWERED
        review.update(reason=str(error),retryAfter=time.time()+300)
    except (ValueError,subprocess.CalledProcessError) as error:
        status = "alignment needs review"
        review.update(reason=str(error))
    if status == "no corroborated synced edition":
        review["retryAfter"] = time.time()+DAY
    save(result,dict(review,status=status))
    return status
