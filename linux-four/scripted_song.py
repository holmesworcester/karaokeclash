"""The current, single-recipe Add Song pass for one exact recording."""
from bisect import bisect_left, bisect_right
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.parse import urlencode, unquote, urlsplit
from urllib.request import Request, urlopen

import numpy as np
from audio import DATA
from dettato_voices import hear_voices, voice_edition
from import_queue import CURRENT_PLAN as PLAN, read, save
from performance_midi import write_parts
from recording import local_path
from split_dettato import split_dettato

KIT = Path(os.environ.get("KARAOKE_SKILL_TOOLS", "/mnt/storage/holmes-wt/karaoke-is-all-you-need"))
HERE = Path(__file__).resolve().parent


def key(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


def master_for(source):
    folder = DATA / "private/playlist-masters"
    manifest = folder / "manifest.json"
    if not manifest.is_file():
        return None
    entries = [(name, folder / item["file"]) for name, item in read(manifest).items()
               if item.get("status") == "ready" and item.get("file")
               and (source == item.get("source") or key(source) in
                    (key(name), key(name.partition(" - ")[2]), key(" ".join(reversed(name.split(" - ", 1))))))]
    if len(entries) == 1 and entries[0][1].is_file():
        return entries[0]
    return None


def lyrics(job, recording, source, seconds):
    probe = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format_tags=title,artist",
                                     "-of", "json", recording])
    tags = {k.lower(): v for k, v in json.loads(probe).get("format", {}).get("tags", {}).items()}
    original = local_path(source)
    master = master_for(source)
    name = master[0] if master else (original.stem if original else source)
    artist, sep, title = name.partition(" - ")
    artist, title = tags.get("artist", artist if sep else ""), tags.get("title", title if sep else name)
    if not master and source.startswith(("https://", "http://")) and not tags.get("title"):
        title = unquote(Path(urlsplit(source).path).stem)
        ytdlp = os.environ.get("KARAOKE_YTDLP") or shutil.which("yt-dlp")
        if ytdlp:
            info = subprocess.run([ytdlp, "--no-playlist", "--skip-download", "-J", "--", source],
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            if info.returncode == 0:
                metadata = json.loads(info.stdout)
                title = metadata.get("track") or metadata.get("title") or title
                artist = metadata.get("artist") or artist
    lrc = job / "reference.lrc"
    if not lrc.exists() and original and original.with_suffix(".lrc").is_file():
        shutil.copyfile(original.with_suffix(".lrc"), lrc)
    if lrc.is_file():
        text = lrc.read_text(encoding="utf-8-sig")
        tags = dict(re.findall(r"(?im)^\[(ar|ti|la):([^\]\n]+)\]", text))
        return tags.get("ti", title), tags.get("ar", artist) or "Unknown artist", tags.get("la", ""), "edition LRC"
    params = dict(track_name=title, artist_name=artist) if artist else dict(q=title)
    url = "https://lrclib.net/api/search?" + urlencode(params)
    with urlopen(Request(url, headers={"User-Agent": "KaraokePlayground4/1"}), timeout=20) as response:
        candidates = json.load(response)
    matches = [c for c in candidates if c.get("syncedLyrics") and abs(c["duration"]-seconds) <= 3
               and (not artist or key(c["artistName"]) == key(artist))
               and key(title) in {key(c["trackName"]), key(c["artistName"]+" "+c["trackName"]),
                                  key(c["trackName"]+" "+c["artistName"])}]
    # Several album listings can share exactly the same synced sheet.
    variants = {(key(c["artistName"]), key(c["trackName"]), c["syncedLyrics"].strip()) for c in matches}
    if len(variants) != 1:
        raise ValueError("No unique edition-matched synced lyrics. Supply a matching .lrc beside the recording.")
    chosen = matches[0]
    lrc.write_text(chosen["syncedLyrics"])
    return chosen["trackName"], chosen["artistName"], "", f"LRCLIB {chosen['id']}"


def phrases(rows, measured, requested):
    grid = measured["downbeats"]
    counts = measured["beatsPerBar"]
    keys = [key(" ".join(words)) for words, _ in rows]
    # Search repeated consecutive lyric lines with enough space for both occurrences.
    def window(i, j, teaser=False):
        start, end = rows[i][1][0][0], rows[j][1][-1][1]
        left = bisect_right(grid, start / 1000) - 1
        right = bisect_left(grid, end / 1000, lo=max(0, left+1))
        if teaser:
            while right < len(grid) and grid[right]-end/1000 < (grid[right]-grid[right-1])/4:
                right += 1
        if left < 0 or right >= len(grid) or any(n != 4 for n in counts[left:right]):
            return None
        return dict(start_bar=left, bars=right-left, voice_ms=[start, end])
    teaser = None
    best = None
    rank = None
    for i in range(len(rows)):
        if teaser is None:
            teaser = window(i, i, True)
        for j in range(i, min(len(rows), i + requested + 1)):
            candidate = window(i, j)
            if candidate is None or candidate["bars"] > requested:
                break
            length = j-i+1
            repeated = any(keys[k:k+length] == keys[i:j+1] for k in range(len(keys)-length+1)
                           if abs(k-i) >= length)
            score = (repeated, length, -i)
            if rank is None or score > rank:
                best, rank = candidate, score
    if not teaser or not best:
        raise ValueError("No complete sung phrase fits a measured four-beat run on this edition")
    return dict(teaser, label="Opening phrase"), dict(best, label="Repeated refrain" if rank[0] else "Sung passage")


def model_command(args):
    assets = DATA / "private"
    dettato = Path(os.environ.get("KARAOKE_DETTATO_HOME", assets / "dettato-2.0.1"))
    tools = Path(os.environ.get("KARAOKE_SONG_MODELS", assets / "song-analysis"))
    py = os.environ.get("KARAOKE_ANALYSIS_PYTHON", assets / "voice-transform/env/bin/python")
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(dettato/"packages"), str(tools/"packages"),
                                                       os.environ.get("PYTHONPATH", "")]),
               TORCH_HOME=str(tools/"torch"), DETTATO_WEIGHTS=str(dettato/"weights"),
               CUDA_VISIBLE_DEVICES="", HIP_VISIBLE_DEVICES="", OMP_NUM_THREADS="3", MKL_NUM_THREADS="3")
    subprocess.run([py, *args], env=env, check=True)


def vocal_scores(job, original, parts, seconds, bpm, language, stage):
    vocal_inputs = []
    if original:
        for ident, role in (("lead", "lead-vocal"), ("backing-vocals", "backing-vocal"),
                            ("harmony", "lead-harmony"), ("vocal-loop", "backing-vocal-loop")):
            stem = original.with_name(original.stem + "." + ident + ".wav")
            if stem.is_file():
                shutil.copyfile(stem, job / (ident+".wav"))
                vocal_inputs.append((ident, role, ident+".wav"))
    if not any(role == "lead-vocal" for _, role, _ in vocal_inputs):
        vocal_inputs.insert(0, ("vocals", "mixed-vocals", "guide.wav"))
    primary = vocal_inputs[0][0]
    stage("Extracting Basic Pitch notes from the available vocal parts")
    voices = {}
    for ident, role, filename in vocal_inputs:
        ident_file = job / (ident+"-notes.json")
        if not ident_file.exists():
            save(ident_file, hear_voices(job/filename, 0, seconds))
        events = [[max(0,a), min(b,round(seconds*1000)), k, v] for a,b,k,v in read(ident_file)
                  if max(0,a) < min(b,round(seconds*1000))]
        part = parts[ident] = dict(label=ident, audio=filename, role=role, source="Vocal stem / Basic Pitch")
        if events:
            mid = job / (ident + ".mid")
            write_parts(mid, ident, [(ident, 52, 64, events)], seconds, bpm)
            part["midi"] = mid.name
            voices[ident] = events
        if role == "lead-harmony":
            if any(r == "lead-vocal" for _, r, _ in vocal_inputs):
                part["follows"] = primary
            else:
                part["role"] = "backing-vocal"
        if original and ident != primary:
            sheet = original.with_name(original.stem + "." + ident + ".lrc")
            if sheet.is_file():
                with tempfile.TemporaryDirectory(dir=job) as tmp:
                    model_command([HERE/"song_models.py", "align", job/filename, Path(tmp),
                                   "--kit", KIT, "--lrc", sheet, "--language", language])
                    part["rows"] = read(Path(tmp)/"rows.json")
    return primary, voices


def estimated_key(native):
    from midi_reference import read_parts
    chroma = np.zeros(12)
    for part in read_parts(native):
        if part["channel"] != 9:
            for a, b, pitch, velocity in part["notes"]:
                chroma[pitch % 12] += max(0, b-a) * velocity
    key_name = "Unknown"
    if np.std(chroma) > 0:
        profiles = {"major": [6.35,2.23,3.48,2.33,4.38,4.09,2.52,5.19,2.39,3.66,2.29,2.88],
                    "minor": [6.33,2.68,3.52,5.38,2.6,3.53,2.54,4.75,3.98,2.69,3.34,3.17]}
        names = "C Db D Eb E F Gb G Ab A Bb B".split()
        _, key_name = max((np.corrcoef(chroma, np.roll(profile, i))[0,1], f"{names[i]} {mode}")
                          for mode, profile in profiles.items() for i in range(12))
    return key_name


def analyze_song(job, recording, request, seconds, stage):
    grid = read(job / "detected-bars.json")
    if len(grid["downbeats"]) < 5 or not any(n == 4 for n in grid["beatsPerBar"]):
        raise ValueError("Beat This found insufficient complete four-beat bars")
    if request.get("plan", PLAN) != PLAN:
        raise ValueError("This worker cannot resume the saved extraction plan")
    info_file = job / "lyric-edition.json"
    if not info_file.exists():
        save(info_file, lyrics(job, recording, request["source"], seconds))
    title, artist, language, lyric_source = read(info_file)
    stems = ("guide", "backing", "drums", "bass", "guitar", "piano", "other")
    original = local_path(request["source"])
    # Only explicit companions of the exact input file qualify as existing stems.
    companions = {s: original.with_name(original.stem + "." + s + ".wav") for s in stems} if original else {}
    supplied = {s: f for s, f in companions.items() if f.is_file()}
    stem_marker = job / "stems-ready.json"
    if not stem_marker.exists():
        stage("Preparing aligned audio stems")
        with tempfile.TemporaryDirectory(dir=job) as tmp:
            dest = Path(tmp)
            if set(supplied) != set(stems):
                model_command([HERE / "song_models.py", "separate", recording, dest])
            for label in stems:
                if label in supplied:
                    shutil.copyfile(supplied[label], dest / (label+".wav"))
                (dest / (label+".wav")).replace(job / (label+".wav"))
        save(stem_marker, list(supplied))
    lead_stem = original.with_name(original.stem+".lead.wav") if original else None
    timing_vocal = lead_stem if lead_stem and lead_stem.is_file() else job / "guide.wav"
    from transcript_audit import recognizer
    stage("Recognizing the vocal guide independently of the lyrics")
    observe, _, _ = recognizer(job / "transcript-observations")
    language = language or observe(job / "guide.wav")["language"]
    if not (job / "rows.json").exists():
        stage("Force-aligning the lyrics and measuring sung releases")
        with tempfile.TemporaryDirectory(dir=job) as tmp:
            dest = Path(tmp)
            model_command([HERE/"song_models.py", "align", timing_vocal, dest, "--kit", KIT,
                           "--lrc", job/"reference.lrc", "--language", language])
            for name in ("ctc.json", "releases.json", "rows.json"):
                (dest/name).replace(job/name)
    rows = read(job/"rows.json")
    teaser, hook = phrases(rows, grid, request["bars"])
    bpm = float(240 / np.median(np.diff(grid["downbeats"])))
    native = job/"dettato-raw.mid"
    if not native.is_file():
        stage("Extracting Dettato MIDI from the complete recording")
        with tempfile.TemporaryDirectory(dir=job) as tmp:
            dest = Path(tmp)
            model_command(["-m", "dettato.cli", "--device", "cpu", recording, "-o", dest])
            (dest/(recording.stem+".mid")).replace(native)
    ext = split_dettato(native, job)
    parts = ext["parts"]
    for name in stems:
        if name == "guide":
            continue
        ident = "percussion" if name == "drums" else name
        role = {"drums":"percussion", "backing":"accompaniment"}.get(name, "instrument")
        part = parts.setdefault(ident, dict(label=name.title(), role=role))
        part["audio"] = name + ".wav"
        part["audioSource"] = "Provided stem" if name in supplied else "HT-Demucs six-source separation"
    ext["lyricPart"], voices = vocal_scores(job, original, parts, seconds, bpm, language, stage)
    voice_edition(native, job/"all-parts.mid", 0, seconds, voices, whole=True)
    ext["plan"] = PLAN
    ext["arrangementMidi"] = "all-parts.mid"
    # These labels are estimates from repeated text, including their recording-clock positions.
    from lyric_sections import inferred_regions
    regions = inferred_regions(rows, 240000 / bpm, "")
    for region in regions:
        region["source"] = "repeated lyric lines"
    if regions and rows[0][1][0][0] >= 240000 / bpm:
        regions.insert(0, dict(kind="intro", startMs=0, endMs=rows[0][1][0][0], source="first sung line"))
    end_ms = rows[-1][1][-1][1]
    if seconds * 1000 - end_ms >= 240000 / bpm:
        regions.append(dict(kind="outro", startMs=end_ms, endMs=round(seconds*1000), source="last sung line"))
    ext["regions"] = regions
    review = f"{PLAN}. {lyric_source}; {language} forced alignment. Phrase selection: {hook['label']}."
    key_name = estimated_key(native)
    if key_name != "Unknown":
        review += " Key estimated from the duration-weighted MIDI pitch classes."
    meta = dict(title=title, artist=artist, key=key_name, bpm=bpm, meter=4, rows=rows,
                teaser=teaser, hooks=[hook], extraction=ext, review=review)
    if any(n != 4 for n in grid["beatsPerBar"]):
        meta["gridReview"] = "Scripted selection uses only complete runs with four measured beats per bar; other intervals are retained as uncertain."
    save(job/"analysis.json", meta)
