"""Corroborate an edition's forced alignment with independent words on the same clock."""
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
from labeled_lyrics import artist_key, local_sheet, passages, title_key
from lyric_sections import section_sheet

from transcript_audit import compare, tokens

# Audio inference uses several CPU threads. Other workers can fetch and check sheets concurrently.
_MODEL_SLOTS = BoundedSemaphore(3)


def corroboration(rows, observations, *, minimum=.55):
    expected = sorted((a,b,t,"lead") for line,spans in rows for w,(a,b) in zip(line,spans) for t in tokens(w))
    if not expected:
        raise ValueError("The reference contains no timed words")
    start, end = expected[0][0], max(b for a,b,t,lane in expected)
    windows = []
    for i in range(4):
        a,b = start+(end-start)*i/4, start+(end-start)*(i+1)/4
        heard = [w for w in observations if a <= w[0] < b]
        matched = compare(expected, heard)["matched"]
        windows.append(dict(heard=len(heard), matched=matched))
    if any(w["heard"] < 6 or w["matched"]/w["heard"] < minimum for w in windows):
        raise ValueError(f"Independent vocal words do not corroborate all four quarters: {windows}")
    return dict(startMs=start, endMs=end, windows=windows)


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


def select_clock(candidates, artist, title, seconds, observed, reference=()):
    ranked = []
    base = re.sub(r"\s*[\[(][^()\[\]]+[\])]\s*$", "", title).strip() or title
    acceptable_titles = {title_key(title),title_key(base)}
    seen = set()
    for sheet in candidates:
        if (not isinstance(sheet,dict) or not sheet.get("id") or not sheet.get("syncedLyrics")
                or not isinstance(sheet.get("duration"),(float,int)) or abs(sheet["duration"]-seconds)>3
                or artist_key(sheet.get("artistName",""))!=artist_key(artist)
                or title_key(sheet.get("trackName","")) not in acceptable_titles):
            continue
        if sheet["syncedLyrics"] in seen:
            continue
        seen.add(sheet["syncedLyrics"])
        rows = line_prior(sheet["syncedLyrics"],seconds)
        try:
            proof = corroboration(rows, observed, minimum=.30)
        except ValueError:
            continue
        score = sum(q["matched"] for q in proof["windows"])/sum(q["heard"] for q in proof["windows"])
        if score >= .45:
            ranked.append((score,abs(seconds-sheet["duration"]),sheet))
    ranked.sort(key=lambda x:(-x[0],x[1],x[2]["id"]))
    if not ranked:
        return None
    # Several album listings can share a sheet. Count distinct texts, never listings.
    texts = {}
    for score, _, sheet in ranked:
        if ranked[0][0]-score >= .035:
            break
        words = tuple(w for ws,_ in line_prior(sheet["syncedLyrics"],seconds) for w in ws)
        texts.setdefault(words,sheet)
    if len(texts)==1:
        return next(iter(texts.values()))
    if reference:
        supports = sorted(((SequenceMatcher(None,words,reference,autojunk=False).ratio(),words)
                           for words in texts), reverse=True)
        best,words = supports[0]
        if best >= .65 and (best-supports[1][0])*len(reference) >= 8:
            return texts[words]
    return None


def alignment_language(detected, candidate, english_sheet):
    """An English catalog entry can resolve a detector confused by a musical intro."""
    if not english_sheet or detected.startswith("en"):
        return detected
    reference = tokens(re.sub(r"\[[^\]]*\]", " ", english_sheet["text"]))
    chosen = [w for words,_ in line_prior(candidate["syncedLyrics"],candidate["duration"]) for w in words]
    if len(reference) >= 24 and SequenceMatcher(None,reference,chosen,autojunk=False).ratio() >= .65:
        return "en"
    return detected


def align_candidate(job, candidate, guide, seconds, language, observed, recording_sha):
    from scripted_song import HERE, KIT, model_command

    with tempfile.TemporaryDirectory(dir=job) as work:
        dest = Path(work)
        lrc = dest/"reference.lrc"
        lrc.write_text(section_sheet(candidate["syncedLyrics"])[0])
        model_command([HERE/"song_models.py","align",guide,dest,"--kit",KIT,"--lrc",lrc,"--language",language])
        rows = read(dest/"rows.json")
        check_rows(rows,seconds)
        proof = corroboration(rows,observed)
        windows = proof["windows"]
        if sum(q["matched"] for q in windows) < .65*sum(q["heard"] for q in windows):
            raise ValueError("Insufficient independent word agreement on the recording clock")
        save(job/"published-clock.json",dict(**proof,rows=rows,source=f"LRCLIB {candidate['id']}",
             recordingSha256=recording_sha,language=language,ctc=read(dest/"ctc.json"),releases=read(dest/"releases.json")))


def recover_clock(job, artist, title, seconds, language, observed, guide, recording_sha, *, search):
    """Run the same resumable edition check on fresh imports and historical recognition jobs."""

    result = job/"published-clock-review.json"
    labeled = job/"labeled-sheet.json"
    label_source = read(labeled).get("sheet") if labeled.is_file() else None
    inputs = [2,artist,title,recording_sha,language,observed,label_source]
    english_sheet = None
    if not language.startswith("en"):
        english_sheet = local_sheet(artist,title,[w for _,_,w in observed])
        if english_sheet:
            inputs.append(english_sheet["source"])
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
        reference = ()
        if label_source:
            reference = [w for _,ws in passages(label_source["text"]) for w in ws]
        artist_base = re.split(r"\s+(?:feat\.?|ft\.?)\s+",artist,flags=re.I)[0]
        title_base = re.sub(r"\s*[\[(][^()\[\]]+[\])]\s*$", "", title).strip() or title
        candidate = None
        for performer,track in dict.fromkeys(((artist,title),(artist_base,title_base))):
            candidates = search(performer,track)
            candidate = select_clock(candidates,artist,title,seconds,observed,reference)
            if candidate:
                break
        if candidate:
            review["referenceId"] = candidate["id"]
            model_language = alignment_language(language,candidate,english_sheet)
            review.update(recognizedLanguage=language, alignmentLanguage=model_language)
            with _MODEL_SLOTS:
                align_candidate(job,candidate,guide,seconds,model_language,observed,recording_sha)
            status = "aligned"
    except (OSError, TimeoutError) as error:
        status = "lookup or model unavailable"
        review.update(reason=str(error),retryAfter=time.time()+300)
    except (ValueError,subprocess.CalledProcessError) as error:
        status = "alignment needs review"
        review.update(reason=str(error))
    if status == "no corroborated synced edition":
        review["retryAfter"] = time.time()+30*86400
    save(result,dict(review,status=status))
    return status
