"""Batch the provisioned Add Song models, stopping at recording-clock extraction."""
import collections
import concurrent.futures
import fcntl
import hashlib
import json
from functools import lru_cache
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tempfile
import time
import traceback
import urllib.error

import numpy as np

from audio import DATA
from dettato_voices import hear_voices
from downbeats import BeatTracker
from extraction import check_midi, check_rows
from import_job import duration
from import_queue import read, save
from lyric_sections import section_sheet
from published_lyrics import guide_stem, playlist_check
from performance_midi import write_parts
from playlist_harmonies import current as harmony_current, recover as recover_harmonies
from labeled_lyrics import artist_key, get, title_key
import lead_pitch
from published_clock import UNANSWERED, align_candidate
from scripted_song import HERE, KIT, PLAN, lyrics, model_command, split_dettato, voice_edition
from sheet_music import ingest_sheet_music
from song_key import METHOD, KeyDetector, apply_detection, cached_measurement, migrate_midi_key
from stem_wavetable import prep_song_kfm
import transcript_audit
from transcript_audit import digest, recognizer

ROOT = DATA / "private/playlist-extraction"
DOWNLOADS = ROOT.parent / "playlist-masters"
DESK_SOURCES = ROOT.parent / "linux-four/sources"
STEMS = ("guide", "backing", "drums", "bass", "guitar", "piano", "other")


def batch_items():
    supplemental = ROOT / "supplemental.json"
    items = read(supplemental) if supplemental.is_file() else {}
    return {**items, **read(DOWNLOADS / "manifest.json")}


def log(message):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), message, flush=True)


def output(row, item):
    key = hashlib.sha256((row + "\n" + item["file"] + "\n" + str(item.get("source_id"))).encode()).hexdigest()[:14]
    name = re.sub(r"[^a-z0-9]+", "-", row.lower()).strip("-")[:80]
    return ROOT / "recordings" / f"{name}--{key}"


def stage(job, label):
    log(f"{job.name}: {label}")


def make_grid(job, master, seconds):
    path = job / "detected-bars.json"
    if not path.exists():
        stage(job, "Beat This")
        save(path, BeatTracker().measure(master))
    grid = read(path)
    for field in ("beats", "downbeats"):
        times = grid[field]
        if any(not 0 <= t <= seconds + .04 for t in times) or any(b <= a for a, b in zip(times, times[1:])):
            raise ValueError(f"Invalid {field} on the source clock")
    return grid


def prepare_stems(job, master):
    if all((job / (stem + ".wav")).is_file() or (job / (stem + ".wv")).is_file() for stem in STEMS):
        return
    stage(job, "HT-Demucs six-source separation")
    with tempfile.TemporaryDirectory(dir=job) as tmp:
        folder = Path(tmp)
        model_command([HERE / "song_models.py", "separate", master, folder])
        for stem in STEMS:
            name = stem + ".wav"
            (folder / name).replace(job / name)


def existing_sheets():
    sheets = {}
    for path in DESK_SOURCES.glob("*/master.info.json"):
        lrc = path.with_name("reference.lrc")
        if lrc.is_file() and path.with_name("master.webm").is_file():
            try:
                sheets.setdefault(read(path)["id"], []).append(lrc)
            except (OSError, KeyError, json.JSONDecodeError):
                pass
    return sheets


def timed_sheet(job, row, item, master, seconds):
    marker = job / "lyric-edition.json"
    if marker.exists():
        return read(marker)
    ref = job / "reference.lrc"
    matched = existing_sheets().get(item.get("source_id"), [])
    if len(matched) == 1:
        shelf_master = matched[0].with_name("master.webm")
        if master.samefile(shelf_master) or digest(master) == digest(shelf_master):
            shutil.copyfile(matched[0], ref)
    try:
        result = lyrics(job, master, row, seconds)
    except ValueError as error:
        if not str(error).startswith("No unique edition-matched"):
            raise
        return None
    save(marker, result)
    return result


def recognition_rows(observation, seconds):
    limit = round(seconds * 1000)
    rows = []
    for start, end, word in observation["words"]:
        start, end = max(0, start), min(limit, end)
        if not word.strip() or start >= end:
            continue
        if rows and rows[-1][1][-1] == [start, end]:
            rows[-1][0].append(word)
            rows[-1][1].append([start, end])
        else:
            rows.append([[word], [[start, end]]])
    return rows


def time_words(job, guide, row, item, master, seconds):
    rows_path = job / "rows.json"
    evidence = job / "lyric-timing.json"
    if rows_path.is_file() and evidence.is_file():
        return read(rows_path), read(evidence)
    stage(job, "Independent vocal recognition")
    observe, model, model_sha = recognizer(job / "transcript-observations")
    observation = observe(guide)
    alignment_error = None
    try:
        sheet = timed_sheet(job, row, item, master, seconds)
    except (urllib.error.URLError, TimeoutError) as error:
        alignment_error = f"Lyric-sheet lookup unavailable: {error}"
        sheet = None
    language = (sheet[2] if sheet else "") or observation["language"]
    rows = recognition_rows(observation, seconds)
    evidence_data = dict(method="Whisper word-timing estimates", language=language,
                         model=model, modelSha256=model_sha)
    if not rows:
        evidence_data["method"] = "No words recognized"
    if sheet:
        stage(job, "Forced alignment and release estimation")
        clean, _ = section_sheet((job / "reference.lrc").read_text(encoding="utf-8-sig"))
        (job / "sung-words.lrc").write_text(clean)
        try:
            with tempfile.TemporaryDirectory(dir=job) as tmp:
                folder = Path(tmp)
                model_command([HERE / "song_models.py", "align", guide, folder, "--kit", KIT,
                               "--lrc", job / "sung-words.lrc", "--language", language])
                aligned = read(folder / "rows.json")
                check_rows(aligned, seconds)
                if not aligned:
                    raise ValueError("Forced alignment returned no lyric words")
                for name in ("ctc.json", "releases.json"):
                    (folder / name).replace(job / name)
                rows = aligned
            evidence_data.update(method="Forced alignment with release estimates", source=sheet[3])
        except (ValueError, subprocess.CalledProcessError) as error:
            alignment_error = f"Forced alignment unavailable: {error}"
    if not sheet and not alignment_error:
        alignment_error = "No unique edition-matched synced lyric sheet"
    if alignment_error:
        evidence_data["review"] = alignment_error
    check_rows(rows, seconds)
    save(rows_path, rows)
    save(evidence, evidence_data)
    return rows, evidence_data


def extract_notes(job, master, guide, seconds, bpm):
    native = job / "dettato-raw.mid"
    if not native.exists():
        stage(job, "Dettato whole-recording MIDI")
        with tempfile.TemporaryDirectory(dir=job) as tmp:
            folder = Path(tmp)
            model_command(["-m", "dettato.cli", "--device", "cpu", master, "-o", folder])
            (folder / (master.stem + ".json")).replace(job / "dettato-summary.json")
            (folder / (master.stem + ".mid")).replace(native)
    ext = split_dettato(native, job)
    parts = ext["parts"]
    for stem in STEMS:
        if stem == "guide":
            continue
        ident = "percussion" if stem == "drums" else stem
        role = {"drums": "percussion", "backing": "accompaniment"}.get(stem, "instrument")
        part = parts.setdefault(ident, dict(label=stem.title(), role=role))
        part.update(audio=stem + ".wv", audioSource="HT-Demucs six-source separation")
    # Keep the polyphonic guide available as the original MIDI arrangement lane.
    # Both WavPack archives and fresh WAVs can go directly through Basic Pitch.
    cache = job / "vocals-notes.json"
    if not cache.exists():
        save(cache, hear_voices(guide, 0, seconds))
    events = [[max(a, 0), min(b, round(seconds*1000)), pitch, velocity]
              for a, b, pitch, velocity in read(cache) if max(a, 0) < min(b, round(seconds*1000))]
    ext["lyricPart"] = "vocals"
    parts["vocals"] = dict(label="vocals", role="mixed-vocals", audio="guide.wv",
                           source="Vocal stem / Basic Pitch")
    voices = {}
    if events:
        write_parts(job/"vocals.mid", "vocals", [("vocals", 52, 64, events)], seconds, bpm)
        parts["vocals"]["midi"] = "vocals.mid"
        voices["vocals"] = events
    arrangement = job / "all-parts.mid"
    voice_edition(native, arrangement, 0, seconds, voices, whole=True)
    ext.update(plan=PLAN, arrangementMidi=arrangement.name)
    for name in {ext["rawMidi"], ext["arrangementMidi"], *(p["midi"] for p in parts.values() if "midi" in p)}:
        check_midi(job / name)
    return ext


def pcm_hash(path):
    command = ["ffmpeg", "-nostdin", "-v", "error", "-i", path, "-map", "0:a:0",
               "-c:a", "pcm_f32le", "-f", "hash", "-hash", "sha256", "-"]
    return subprocess.check_output(command, text=True).strip().partition("=")[2]


def archive_stems(job, seconds):
    stage(job, "Lossless float stem archiving and verification")
    hashes = {}
    for stem in STEMS:
        wav, archive = job / f"{stem}.wav", job / f"{stem}.wv"
        if wav.is_file():
            tmp = job / f"{stem}.next.wv"
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", wav,
                            "-c:a", "wavpack", "-sample_fmt", "fltp", tmp], check=True)
            checks = pcm_hash(wav), pcm_hash(tmp)
            if checks[0] != checks[1]:
                raise ValueError(f"{stem} archive changed PCM")
            tmp.replace(archive)
            wav.unlink()
            hashes[stem] = checks[0]
        else:
            hashes[stem] = pcm_hash(archive)
        if abs(duration(archive) - seconds) > .15:
            raise ValueError(f"{stem} archive has incorrect duration")
    save(job / "stems-verified.json", hashes)


class LyricsPending(Exception):
    """Nobody has said yet which words this song has: the catalog or the timing model could not answer."""


def lyrics_pending(job):
    review = job / "published-clock-review.json"
    return (not (job / "published-clock.json").is_file() and review.is_file()
            and read(review)["status"] == UNANSWERED)


def settle_lyrics(job):
    """A song is finished once, and the desk copies it then. Don't finish it on a failed lookup."""
    if lyrics_pending(job):
        raise LyricsPending("Waiting for published lyrics: " + read(job / "published-clock-review.json")["reason"])


def attempt(row, item):
    job = output(row, item)
    job.mkdir(parents=True, exist_ok=True)
    with (job / ".lease").open("w") as lease:
        fcntl.flock(lease, fcntl.LOCK_EX)
        if not (job / "complete.json").is_file():
            prepare(job, row, item)
            return
        playlist_check(job)
    recover_harmonies(job)
    settle_lyrics(job)


def prepare(job, row, item):
    started = time.monotonic()
    master = DOWNLOADS / item["file"]
    seconds = duration(master)
    if not (job / "source.json").exists():
        save(job / "source.json", dict(track=row, manifest=item, sha256=digest(master), seconds=seconds))
    else:
        if read(job / "source.json")["sha256"] != digest(master):
            raise ValueError("Recording bytes changed since analysis started")
    grid = make_grid(job, master, seconds)
    prepare_stems(job, master)
    guide = job / "guide.wav"
    if not guide.is_file():
        guide = guide.with_suffix(".wv")
    errors = {}
    try:
        rows, timing = time_words(job, guide, row, item, master, seconds)
    except Exception as error:
        errors["lyrics"] = str(error)
        traceback.print_exc()
    beats = grid["beats"]
    bars = grid["downbeats"]
    bpm = float(60 / np.median(np.diff(beats))) if len(beats) > 1 else 120.0
    try:
        ext = extract_notes(job, master, guide, seconds, bpm)
    except Exception as error:
        errors["midi"] = str(error)
        traceback.print_exc()
    if not (job / "stems-verified.json").is_file():
        archive_stems(job, seconds)
    prep_song_kfm(job, stage=lambda msg: stage(job, msg))
    if errors:
        raise ValueError(str(errors))
    artist, _, title = row.partition(" - ")
    ext.update(beats=beats, beatSource=grid["beatSource"], detectedGrid=grid)
    data = read(job / "analysis.json") if (job / "analysis.json").exists() else {}
    data.update(title=title, artist=artist, bpm=bpm, downbeats=bars, rows=rows,
                lyricTiming=timing, extraction=ext)
    key_cache = ROOT.parent / "playlist-keys" / (job.name + ".json")
    key_cache.parent.mkdir(exist_ok=True)
    master_hash = read(job/"source.json")["sha256"]
    detection = read(key_cache) if key_cache.is_file() else {}
    if detection.get("audioSha256") != master_hash or detection.get("method") != METHOD:
        detection = cached_measurement(master, key_cache, KeyDetector())
        detection["audioSha256"] = master_hash
        save(key_cache, detection)
    migrate_midi_key(data, job, ext["rawMidi"], batch=True)
    apply_detection(data, detection)
    backing_stem = job / "backing.wv" if (job / "backing.wv").is_file() else job / "backing.wav"
    bass_stem = job / "bass.wv" if (job / "bass.wv").is_file() else job / "bass.wav"
    data["sheetMusic"] = ingest_sheet_music(
        job,
        backing_stem,
        title,
        artist,
        seconds,
        bars,
        job / ext["rawMidi"],
        key_label=data.get("key"),
        original=master,
        bass_audio=bass_stem,
        stage=lambda msg: stage(job, msg),
    )
    save(job / "analysis.json", data)
    playlist_check(job)
    settle_lyrics(job)
    recover_harmonies(job, locked=True)
    aligned = read(job / "analysis.json")
    aligned.pop("leadPitch", None)
    if timing["method"] != "Instrumental edition":
        stage(job, "Measuring the singer's pitch")
        aligned.update(lead_pitch.measured(dict(leadPitch=job / "guide.wv")))
    save(job / "analysis.json", aligned)
    summary = dict(
        lyrics=timing["method"],
        wordCount=sum(len(words) for words, _ in aligned["rows"]),
        beats=len(beats),
        downbeats=len(bars),
        parts=len(aligned["extraction"]["parts"]),
        elapsedSeconds=round(time.monotonic() - started),
    )
    if clock := aligned.get("publishedLyrics", {}).get("publishedAlignment"):
        summary["publishedAlignment"] = clock
    if len(bars) >= 2:
        from recording_timing import analyze, attacks, publish, read_timing
        target = ROOT.parent / "recording-timing" / ("playlist-" + job.name + ".json")
        old = read_timing(target, seconds, bars, master_hash, for_review=True)
        peaks = attacks(master)
        timing = analyze(seconds, bars, master_hash, grid, peaks, review=old and old.get("review"))
        timing.update(seconds=seconds, source=master.name, detected=beats, offset=0,
                      evidence=peaks.round(4).tolist())
        if old and old.get("history"):
            timing["history"] = old["history"]
        publish(target, timing)
    save(job / "complete.json", summary)
    log(f"{row}: verified in {job.name}")


def align_published_edition(row, ident):
    item = batch_items()[row]
    job = output(row, item)
    candidate = json.loads(get(f"https://lrclib.net/api/get/{ident}"))
    with (job / ".lease").open("a") as lease:
        fcntl.flock(lease, fcntl.LOCK_EX)
        meta = read(job / "analysis.json")
        source = read(job / "source.json")
        if (candidate["id"] != ident or artist_key(candidate["artistName"]) != artist_key(meta["artist"])
                or title_key(candidate["trackName"]) != title_key(meta["title"])
                or abs(candidate["duration"]-source["seconds"]) > 3 or not candidate.get("syncedLyrics")):
            raise ValueError("Published sheet does not match this artist, title and recording duration")
        if meta["lyricTiming"]["method"] != "Whisper word-timing estimates":
            raise ValueError("The published clock upgrade requires independent recognition rows")
        heard = [(a,b,t) for ws,spans in read(job/"rows.json") for w,(a,b) in zip(ws,spans)
                 for t in transcript_audit.tokens(w)]
        align_candidate(job,[candidate],guide_stem(job),source["seconds"],meta["lyricTiming"]["language"],
                        heard,source["sha256"])
        playlist_check(job)
        recover_harmonies(job, locked=True)


@lru_cache(maxsize=1024)
def verified_chart(job, stamps):
    return harmony_current(job, read(job/"analysis.json"))


def verified(row, item):
    job = output(row, item)
    try:
        stamps = tuple((job/name).stat().st_mtime_ns for name in (
            "complete.json", "published-form.json", "analysis.json", "source.json",
            "stems-verified.json", "vocals-notes.json"))
    except FileNotFoundError:
        return False
    if not verified_chart(job, stamps):
        return False
    summary = read(job / "complete.json")
    if summary["lyrics"] == "Whisper word-timing estimates" and summary["wordCount"]:
        return ((job/"published-clock-review.json").is_file() or (job/"published-clock.json").is_file()
                ) and not lyrics_pending(job)
    return True


def failed_attempt(row, item, error):
    path = output(row, item) / "error.json"
    history = read(path) if path.exists() else []
    if isinstance(error, LyricsPending):
        # Waiting is not a fault of the song, so it may go on for as long as the catalog is down.
        history = [old for old in history if not old.get("waiting")]
        history.append(dict(time=time.time(), error=str(error), waiting=True))
    else:
        history.append(dict(time=time.time(), error=str(error)))
    save(path, history)
    log(f"{row}: {error}")


def available(items, running):
    for row, item in items.items():
        if row in running or item["status"] != "ready" or verified(row, item):
            continue
        path = output(row, item) / "error.json"
        history = read(path) if path.is_file() else []
        faults = sum(not old.get("waiting") for old in history)
        if history and (faults >= 3 or time.time() - history[-1]["time"] < 300):
            continue
        yield row, item


def draining_tracks(items):
    marker = ROOT / "handover.json"
    if not marker.is_file():
        return []
    handover = read(marker)
    command = Path(f"/proc/{handover['pid']}/cmdline")
    try:
        if str(ROOT / "run.py").encode() in command.read_bytes():
            return [row for row in handover["tracks"] if row in items and not verified(row, items[row])]
    except FileNotFoundError:
        pass
    return []


def run(workers):
    draining = False

    def request_drain(signum, frame):
        nonlocal draining
        draining = True

    signal.signal(signal.SIGUSR1, request_drain)
    with (ROOT / "batch.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        running = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            while True:
                items = batch_items()
                for row, (item, future) in list(running.items()):
                    if future.done():
                        try:
                            future.result()
                        except Exception as error:
                            traceback.print_exc()
                            failed_attempt(row, item, error)
                        del running[row]
                previous = draining_tracks(items)
                counts = collections.Counter(item["status"] for item in items.values() if not item.get("supplemental"))
                complete = sum(verified(row, item) for row, item in items.items() if item["status"] == "ready")
                save(ROOT / "status.json", dict(downloads=dict(counts), complete=complete,
                    active=[*previous, *running], updated=time.time()))
                if complete == len(items) and not running and time.time() - (DOWNLOADS / "manifest.json").stat().st_mtime >= 120:
                    log(f"All {complete} recordings completed")
                    return
                if draining and not running:
                    log("Paused after active recordings finished")
                    return
                if not draining and shutil.disk_usage(ROOT).free >= 16 * 1024**3:
                    for row, item in available(items, {*previous, *running}):
                        if len(previous) + len(running) >= workers:
                            break
                        running[row] = item, pool.submit(attempt, row, item)
                time.sleep(5 if running else 35)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=7)
    parser.add_argument("--one")
    parser.add_argument("--lrclib-id", type=int, help="Corroborate a synced edition against the selected recording")
    args = parser.parse_args()
    if args.lrclib_id is not None:
        if not args.one:
            parser.error("--lrclib-id requires --one")
        align_published_edition(args.one, args.lrclib_id)
    elif args.one:
        attempt(args.one, batch_items()[args.one])
    else:
        run(args.workers)
    review_page = DATA/"tracks/chord-progressions/lyric-review.html"
    if review_page.parent.is_dir():
        subprocess.run([HERE.parent/"scripts/playlist-lyric-report", ROOT/"recordings", review_page], check=True)
