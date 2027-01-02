"""Check timed vocal words against published text, independently of karaoke timing."""
from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from functools import partial
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
import fcntl
import hashlib
import json
import re
import time

from catalog_words import find_words, instrumental_credit
from import_queue import read, save
from published_clock import DAY, UNANSWERED, apply_clock, base_title, fill_passages, fitting_sheets, recover_clock
from labeled_lyrics import correct_words, get, labeled_sheet, local_sheet, locate, passages
from transcript_audit import tokens


def search(artist, title, *, anyone=False):
    """Ask LRCLIB. `anyone` looks for both names in titles, artists and albums, so a film finds its soundtrack."""
    query = dict(q=f"{title} {artist}") if anyone else dict(artist_name=artist, track_name=title)
    return json.loads(get("https://lrclib.net/api/search?" + urlencode(query)))


def guide_stem(job):
    """The singer's stem, in whichever format this song is stored."""
    files = [job/("guide"+ending) for ending in (".wv",".flac",".wav",".opus")]
    return next((path for path in files if path.is_file()), files[0])


def holds_sheet(job, artist, title, rows, *, anyone=False):
    """Whether a catalog answer has a timed sheet for this recording."""
    source = read(job/"source.json") if (job/"source.json").is_file() else {}
    if not source.get("seconds"):
        return bool(rows)
    return bool(fitting_sheets(rows, None if anyone else artist, title, source["seconds"], []))


def recording_search(job, artist, title, *, anyone=False):
    """Reuse the same catalog response for printed words and the recording-clock check.

    An answer with a sheet for this recording is good for a month. Any other answer may only mean that the
    catalog did not have the song that day, so it is asked again the next."""
    def current(path, rows):
        known = holds_sheet(job, artist, title, rows, anyone=anyone)
        return time.time()-path.stat().st_mtime < (30*DAY if known else DAY)
    name = hashlib.sha256(json.dumps([artist,title]+["anyone"]*anyone).encode()).hexdigest()[:16]
    path = job/f"lrclib-search-{name}.json"
    if path.is_file() and current(path, rows:=read(path)):
        return rows
    legacy = job/"published-clock-candidates.json"
    if (legacy.is_file() and not anyone and (old:=read(legacy)).get("query")==[artist,title]
            and current(legacy, old["candidates"])):
        return old["candidates"]
    rows = search(artist,title,anyone=anyone)
    if not isinstance(rows,list):
        raise ValueError("Unexpected LRCLIB search response")
    save(path,rows)
    return rows


def primary(artist):
    return re.split(r"\s+(?:feat\.?|ft\.?)\s+", artist, flags=re.I)[0].strip()


def key(value):
    return "".join(tokens(value))


def published_words(candidate):
    text = candidate.get("plainLyrics") or candidate.get("syncedLyrics") or ""
    return tokens(re.sub(r"\[[^\]\n]*\]", " ", text))


def check(artist, title, words, *, lookup=None):
    lookup = lookup or search
    heard = [(a, b, token) for a, b, word in words for token in tokens(word)]
    if not heard:
        return dict(status="no vocal words")
    spoken = [w for _, _, w in heard]
    queries = list(dict.fromkeys([(artist, title), (primary(artist), base_title(title))]))
    found = {}
    try:
        for performer, track in queries:
            for row in lookup(performer, track):
                if (key(primary(row.get("artistName") or "")) != key(primary(artist))
                        or key(base_title(row.get("trackName") or "")) != key(base_title(title))):
                    continue
                reference = tuple(published_words(row))
                if reference and row.get("id"):
                    found.setdefault(reference, row["id"])
            if found:
                break
    except (OSError, URLError, ValueError) as error:
        return dict(status="lookup unavailable", error=str(error))
    if not found:
        return dict(status="no published match")
    ranked = []
    for reference, ident in found.items():
        matcher = SequenceMatcher(None, spoken, reference, autojunk=False)
        ranked.append((matcher.ratio(), ident, matcher))
    ranked.sort(key=lambda item: item[:2], reverse=True)
    score, ident, matcher = ranked[0]
    common = dict(provider="LRCLIB", referenceId=ident, agreement=round(score, 4),
                  distinctTexts=len(ranked))
    if score < .45 or (len(ranked) > 1 and score - ranked[1][0] < .025):
        return dict(status="reference needs review", **common)
    return differences(heard, matcher, common)


def differences(heard, matcher, provenance):
    spoken = matcher.a
    changes = []
    for op, a, b, c, d in matcher.get_opcodes():
        if op == "equal":
            continue
        # A published-only passage has no observed interval. Anchor it to its neighbour.
        start = heard[a][0] if a < len(heard) else heard[-1][1]
        changes.append(dict(startMs=start, endMs=heard[b-1][1] if b > a else start,
                            heard=spoken[a:b], published=list(matcher.b[c:d])))
    return dict(status="compared", matchedWords=sum(m.size for m in matcher.get_matching_blocks()),
                heardWords=len(spoken), publishedWords=len(matcher.b), differences=changes, **provenance)


def check_job(job, artist, title, words, *, edition=False, source=None):
    reference = None
    lrc = job / "reference.lrc"
    marker = job / "lyric-edition.json"
    if edition and lrc.is_file() and (source or marker.is_file()):
        source = source or read(marker)[3]
        text = lrc.read_text(encoding="utf-8-sig")
        reference = (source, text)
    inputs = [1, artist, title, words]
    if reference:
        inputs.append(reference)
    signature = hashlib.sha256(json.dumps(inputs).encode()).hexdigest()
    path = job / "published-lyrics-check.json"
    if path.exists():
        report = read(path)
        if report.get("signature") == signature and report["status"] != "lookup unavailable":
            return report
    if reference and words:
        source, text = reference
        heard = [(a, b, token) for a, b, w in words for token in tokens(w)]
        matcher = SequenceMatcher(None, [w for _, _, w in heard],
                                  published_words({"syncedLyrics": text}), autojunk=False)
        if heard and matcher.b:
            report = differences(heard, matcher, dict(source=source, editionMatched=True,
                                 agreement=round(matcher.ratio(), 4)))
        else:
            report = check(artist, title, words, lookup=lambda a,t: recording_search(job,a,t))
    else:
        report = check(artist, title, words, lookup=lambda a,t: recording_search(job,a,t))
    report.update(artist=artist, title=title, signature=signature)
    save(path, report)
    return report


def apply_published_form(job, meta, report, raw, observations, *, recording_sha=None):
    """Project references onto the edition clock. Keep the original ASR evidence in rows.json."""
    path = job / "labeled-sheet.json"
    artist, title = meta["artist"], meta["title"]
    edition = job / "reference.lrc"
    edition_text = edition.read_text(encoding="utf-8-sig") if report.get("editionMatched") else ""
    source = report.get("source", "")
    text = edition_text
    cached = read(path) if path.exists() else {}
    lookup_status = "edition sheet" if edition_text else "no timed words"
    sheet = None
    if not passages(text) and any(words for words, _ in raw):
        try:
            same_song = (cached.get("artist"), cached.get("title")) == (artist, title)
            sheet = cached.get("sheet") if same_song else None
            if (sheet and sheet["source"].startswith("https://genius.com/")
                    and (not sheet.get("parserVersion") or
                         (not sheet.get("text", "").strip() and sheet.get("parserVersion") != 3))):
                try:
                    refreshed = labeled_sheet(artist, title)
                except (OSError, ValueError, KeyError):
                    # Keep the existing lyric sheet if its provider is temporarily unavailable.
                    refreshed = None
                if refreshed:
                    sheet = refreshed
                    save(path, dict(artist=artist, title=title, sheet=sheet))
            if not sheet:
                sheet = local_sheet(artist, title, [t for line,_ in raw for w in line for t in tokens(w)])
                refresh = not same_song or time.time() - path.stat().st_mtime >= 86400
                if not sheet and refresh:
                    sheet = labeled_sheet(artist, title)
                if sheet or refresh:
                    save(path, dict(artist=artist, title=title, sheet=sheet))
            if sheet and sheet.get("text", "").strip():
                text, source = sheet["text"], sheet["source"]
            lookup_status = "found" if sheet else "no labeled match"
        except (OSError, ValueError, KeyError) as error:
            lookup_status = f"lookup unavailable: {error}"
    sections = passages(text)
    reference = [w for _, phrase in sections for w in phrase]
    if not reference and text and not edition_text:
        reference = published_words({"plainLyrics": text})
    if not reference and edition_text:
        reference = published_words({"syncedLyrics": edition_text})
        source = report["source"]
    if (not reference and report.get("referenceId") and
            (report["status"] == "compared" or report.get("distinctTexts") == 1)):
        try:
            ident = int(report["referenceId"])
            candidate_path = job / "published-lyric-text.json"
            candidate = read(candidate_path) if candidate_path.exists() else {}
            if candidate.get("id") != ident:
                candidate = json.loads(get(f"https://lrclib.net/api/get/{ident}"))
                save(candidate_path, candidate)
            text = candidate.get("plainLyrics") or candidate.get("syncedLyrics") or ""
            source = f"LRCLIB {ident}"
            reference = published_words(candidate)
        except (OSError, ValueError, KeyError) as error:
            lookup_status = f"lookup unavailable: {error}"
    catalog = None
    if not reference and any(line for line, _ in raw):
        catalog = find_words(job, artist, title, raw, recording_search, report)
        if catalog and not (sheet and sheet.get("instrumental")):
            if catalog["verified"]:
                text, source = catalog["text"], catalog["source"]
                reference = published_words({"plainLyrics": text})
                lookup_status = "published words matched to transcript"
            else:
                lookup_status = "published words found; recording match needs review"
    timed = [(a,b,t) for line, spans in raw for w,(a,b) in zip(line,spans) for t in tokens(w)]
    independent = [t for _,_,word in observations for t in tokens(word)]
    transcript = SequenceMatcher(None, independent, reference, autojunk=False)
    matched = sum(block.size for block in transcript.get_matching_blocks()) if reference else 0
    ratio = transcript.ratio() if reference and independent else 0
    regions = locate(text, timed, source) if text else []
    corrected, edits = raw, []
    if (meta["lyricTiming"]["method"] == "Whisper word-timing estimates" and reference
            and (ratio >= .45 or len(regions) >= 2)):
        corrected, edits = correct_words(raw, reference)
    clock_path = job/"published-clock.json"
    clock_info = {}
    if clock_path.is_file():
        clock = read(clock_path)
        if clock["recordingSha256"] != (recording_sha or read(job/"source.json")["sha256"]):
            raise ValueError("Published clock belongs to a different recording")
        rows = fill_passages(clock["rows"], corrected, clock.get("kept",()))
        corrected = apply_clock(corrected, rows, clock["startMs"], clock["endMs"])
        timed = [(a,b,t) for line,spans in rows for w,(a,b) in zip(line,spans) for t in tokens(w)]
        regions = locate(text, timed, source) if text else []
        if not reference:
            reference = [t for line,_ in clock["rows"] for w in line for t in tokens(w)]
            source = clock["source"]
            transcript = SequenceMatcher(None,independent,reference,autojunk=False)
            matched = sum(block.size for block in transcript.get_matching_blocks())
            ratio = transcript.ratio()
        clock_info = {key: clock[key] for key in ("source","startMs","endMs","windows")}
        if clock.get("kept"):
            clock_info["kept"] = clock["kept"]
        clock_info["alignedWords"] = sum(len(line) for line,_ in clock["rows"])
    prev = meta.get("publishedLyrics", {})
    summary = dict(reference=source if reference else "", agreement=round(ratio,4), matchedWords=matched,
                   recognitionWords=len(independent), referenceWords=len(reference), wordEdits=len(edits),
                   sectionLookup=lookup_status, sections=len(regions))
    if not reference and (job / "source.json").is_file():
        instrumental = instrumental_credit(job, artist, title, read(job / "source.json").get("seconds"))
        if not instrumental and sheet and sheet.get("instrumental"):
            instrumental = sheet["source"]
        if instrumental:
            summary["instrumentalCatalog"] = instrumental
            catalog = None
    if catalog:
        summary["catalogWords"] = {k: catalog[k] for k in ("source","agreement","verified","credit")}
    if clock_info:
        summary["publishedAlignment"] = clock_info
    # Authored regions take priority. Refresh only the regions produced by this script.
    existing = meta.get("lyricRegions") or meta.get("extraction", {}).get("regions")
    # If published headers produced no chorus/refrain, supplement with fuzzy chorus detection
    # (operating uniformly on both line-grouped LRC and 1-word-per-row Whisper transcripts).
    has_pub_chorus = any(str(r.get("kind") or "").lower() in ("chorus", "refrain") for r in regions)
    if not has_pub_chorus and corrected:
        from chorus_detect import inferred_chorus_regions
        probe = dict(meta, rows=corrected)
        fallback_regs = inferred_chorus_regions(probe)
        if fallback_regs:
            merged = list(regions)
            for cand in fallback_regs:
                if not any(
                    cand["startMs"] < r["endMs"] and cand["endMs"] > r["startMs"]
                    for r in merged
                ):
                    merged.append(cand)
            regions = sorted(merged, key=lambda r: (r["startMs"], r["endMs"]))
    if regions and (not existing or existing == prev.get("regions")):
        meta["lyricRegions"] = regions
        summary["regions"] = regions
    elif existing and existing == prev.get("regions"):
        if lookup_status.startswith("lookup unavailable"):
            return
        meta.pop("lyricRegions", None)
    if lookup_status.startswith("lookup unavailable") and prev.get("reference") and not reference:
        return
    meta.update(rows=corrected, publishedLyrics=summary)
    # Auto-assign singer-safe lyric-anchored `.oke` cue points during ingestion
    # when the recording has both a bar grid and timed lyrics.
    if meta.get("downbeats") and meta.get("rows"):
        from desk_cues import suggest_chorus_cues_oke
        auto_cues = suggest_chorus_cues_oke(meta)
        if auto_cues:
            meta["autoCuesOke"] = auto_cues
            summary["autoCuesOke"] = auto_cues
        elif "autoCuesOke" in meta and meta["autoCuesOke"] == prev.get("autoCuesOke"):
            meta.pop("autoCuesOke", None)
    detail = dict(summary, edits=edits)
    detail_path = job / "published-form.json"
    if not detail_path.exists() or read(detail_path) != detail:
        save(detail_path, detail)


def process_recording(job, meta, report, raw, observed, guide, seconds, recording_sha):
    existing_clock = (job/"published-clock.json").is_file()
    apply_published_form(job,meta,report,raw,observed,recording_sha=recording_sha)
    if observed and recording_sha and meta["lyricTiming"]["method"] == "Whisper word-timing estimates":
        status = recover_clock(job,meta["artist"],meta["title"],seconds,meta["lyricTiming"]["language"],
                               observed,guide,recording_sha,search=partial(recording_search,job))
        if status == "aligned" and not existing_clock:
            apply_published_form(job,meta,report,raw,observed,recording_sha=recording_sha)


def playlist_check(job):
    meta = read(job / "analysis.json")
    raw_path = job / "rows.json"
    raw = read(raw_path) if raw_path.exists() else meta["rows"]
    if meta["lyricTiming"]["method"] in ("Whisper word-timing estimates", "Instrumental edition"):
        words = [[a, b, w] for row, spans in raw for w, (a, b) in zip(row, spans)]
    else:
        observations = sorted((job / "transcript-observations").glob("*.json"))
        if not observations:
            raise ValueError(f"Missing independent vocal observation in {job}")
        words = read(observations[0])["words"]
        if any(read(path)["words"] != words for path in observations[1:]):
            raise ValueError(f"Ambiguous independent vocal observations in {job}")
    timing = meta["lyricTiming"]
    edition = (timing["method"].startswith("Forced alignment") or
               timing.get("review", "").startswith("Forced alignment unavailable:"))
    report = check_job(job, meta["artist"], meta["title"], words, edition=edition,
                       source=timing.get("source") if timing["method"].startswith("Forced alignment") else None)
    before = json.dumps(meta)
    source_file = job/"source.json"
    source = read(source_file) if source_file.is_file() else {}
    process_recording(job,meta,report,raw,words,guide_stem(job),source.get("seconds"),source.get("sha256"))
    if json.dumps(meta) != before:
        save(job / "analysis.json", meta)
    clock = meta.get("publishedLyrics", {}).get("publishedAlignment")
    complete = job/"complete.json"
    if clock and complete.is_file():
        summary = read(complete)
        summary.update(wordCount=sum(len(ws) for ws,_ in meta["rows"]), publishedAlignment=clock)
        if summary != read(complete):
            save(complete, summary)
    return report["status"]


def backfill(job):
    with (job / ".lease").open("a") as lease:
        fcntl.flock(lease, fcntl.LOCK_EX)
        return playlist_check(job)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("recordings", type=Path)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--retry-passes", type=int, default=1,
                        help="Retry transient acoustic-lookup failures after their cooldown")
    args = parser.parse_args()
    if args.workers < 1 or args.retry_passes < 0:
        parser.error("workers must be positive and retry passes nonnegative")
    jobs = sorted(p.parent for p in args.recordings.glob("*/complete.json"))
    pending = jobs
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for attempt in range(args.retry_passes+1):
            print("Checking",len(pending),"recordings",flush=True)
            print(dict(Counter(pool.map(backfill,pending))),flush=True)
            pending = []
            ready_at = 0
            for job in jobs:
                path = job/"published-clock-review.json"
                if path.is_file() and (review:=read(path))["status"]==UNANSWERED:
                    pending.append(job)
                    ready_at = max(ready_at,review["retryAfter"])
            if not pending or attempt == args.retry_passes:
                break
            time.sleep(max(0,ready_at-time.time()))
    if pending:
        print(f"{len(pending)} temporary failures retained for a later backfill",flush=True)
