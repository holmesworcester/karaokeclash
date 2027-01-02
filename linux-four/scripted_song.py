"""The current, single-recipe Add Song pass for one exact recording."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.error import URLError
from urllib.parse import urlencode, unquote, urlsplit
from urllib.request import Request, urlopen

import numpy as np
from audio import DATA
from backing_harmonies import backing_notes, partition_rows, partition_stem, shared_words, singer_notes, split_notes
from vocal_leads import independently_heard, lyric_intervals, matching_words, select_words, solo_words, stem_levels
from backing_stems import separate_guide
from dettato_voices import hear_voices, voice_edition
from import_queue import CURRENT_PLAN as PLAN, read, save
from lyric_sections import recording_regions, section_sheet
from performance_midi import write_parts
from published_lyrics import check_job, process_recording
from recording import local_path
from split_dettato import split_dettato
from sheet_music import ingest_sheet_music
from song_key import KEY_FIELDS, KeyDetector, apply_detection, cached_measurement, estimated_key, migrate_midi_key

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


def lyrics(job, recording, source, seconds, *, allow_recognition=False):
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
    try:
        with urlopen(Request(url, headers={"User-Agent": "KaraokePlayground4/1"}), timeout=20) as response:
            candidates = json.load(response)
    except (URLError, TimeoutError):
        if allow_recognition:
            return title, artist, "", "Independent vocal recognition"
        raise
    matches = [c for c in candidates if c.get("syncedLyrics") and isinstance(c.get("duration"), (int, float))
               and abs(c["duration"]-seconds) <= 3
               and (not artist or key(c["artistName"]) == key(artist))
               and key(title) in {key(c["trackName"]), key(c["artistName"]+" "+c["trackName"]),
                                  key(c["trackName"]+" "+c["artistName"])}]
    # Several album listings can share exactly the same synced sheet.
    variants = {(key(c["artistName"]), key(c["trackName"]), c["syncedLyrics"].strip()) for c in matches}
    if len(variants) != 1:
        if allow_recognition:
            return title, artist, "", "Independent vocal recognition"
        raise ValueError("No unique edition-matched synced lyrics. Supply a matching .lrc beside the recording.")
    chosen = matches[0]
    lrc.write_text(chosen["syncedLyrics"])
    return chosen["trackName"], chosen["artistName"], "", f"LRCLIB {chosen['id']}"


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


def prepare_vocal_inputs(job, original, stage):
    vocal_inputs = []
    if original:
        for ident, role in (
            ("lead", "lead-vocal"),
            ("backing-vocals", "backing-vocal"),
            ("harmony", "lead-harmony"),
            ("vocal-loop", "backing-vocal-loop"),
        ):
            stem = original.with_name(original.stem + "." + ident + ".wav")
            if stem.is_file():
                shutil.copyfile(stem, job / (ident + ".wav"))
                vocal_inputs.append((ident, role, ident + ".wav"))
        prefix = original.stem + "."
        for stem in sorted(original.parent.glob("*.voice-*.wav")):
            if stem.name.startswith(prefix + "voice-"):
                ident = stem.stem[len(prefix) :]
                shutil.copyfile(stem, job / (ident + ".wav"))
                vocal_inputs.append((ident, "backing-vocal", ident + ".wav"))
    missing = []
    if not any(role == "lead-vocal" for _, role, _ in vocal_inputs):
        missing.append(("lead", "lead-vocal", "lead.wav"))
    if not any(role != "lead-vocal" for _, role, _ in vocal_inputs):
        missing.append(("backing-vocals", "backing-vocal", "backing-vocals.wav"))
    if missing:
        stage("Separating lead and backing voices on the vocal guide clock")
        if any(not (job / filename).is_file() for _, _, filename in missing):
            with tempfile.TemporaryDirectory(dir=job) as tmp:
                generated = Path(tmp)
                separate_guide(job / "guide.wav", generated)
                for _, _, filename in missing:
                    (generated / filename).replace(job / filename)
        vocal_inputs.extend(missing)
        vocal_inputs.sort(key=lambda part: part[1] != "lead-vocal")
    return vocal_inputs


def vocal_scores(job, original, parts, seconds, bpm, language, stage, vocal_inputs=None):
    if vocal_inputs is None:
        vocal_inputs = prepare_vocal_inputs(job, original, stage)
    primary = vocal_inputs[0][0]
    lead_rows = read(job / "rows.json")
    stage("Transcribing vocal stems and matching simultaneous words")
    voices = {}
    lead_observation = None
    transferred = set()
    lead_power = None

    def observed_rows(observe, filename):
        return [
            [[word], [[a, b]]]
            for a, b, word in observe(job / filename)["words"]
            if 0 <= a < b <= seconds * 1000
        ]

    def store_part(ident, role, filename, events, rows, source, **fields):
        part = dict(label=ident, audio=filename, role=role, source=source, **fields)
        if rows:
            part["rows"] = rows
        if events:
            mid = job / (ident + ".mid")
            write_parts(mid, ident, [(ident, 52, 64, events)], seconds, bpm)
            part["midi"] = mid.name
            voices[ident] = events
        parts[ident] = part

    for ident, role, filename in vocal_inputs:
        # Resumed jobs can contain the old chart with gaps on consonants.
        # Keep the unchanged polyphonic loop transcription in its original cache.
        suffix = "singer-notes-v2" if role == "lead-vocal" else "backing-notes-v2"
        if role == "backing-vocal-loop":
            suffix = "backing-notes"
        ident_file = job / f"{ident}-{suffix}.json"
        if not ident_file.exists():
            transcribe = hear_voices if role == "backing-vocal-loop" else backing_notes
            if role == "lead-vocal":
                transcribe = singer_notes
            save(ident_file, transcribe(job / filename, 0, seconds))
        events = [
            [max(0, a), min(b, round(seconds * 1000)), k, v]
            for a, b, k, v in read(ident_file)
            if max(0, a) < min(b, round(seconds * 1000))
        ]
        sheet = original.with_name(original.stem + "." + ident + ".lrc") if original else None
        rows = []
        if ident != primary and sheet and sheet.is_file():
            with tempfile.TemporaryDirectory(dir=job) as tmp:
                model_command(
                    [
                        HERE / "song_models.py",
                        "align",
                        job / filename,
                        Path(tmp),
                        "--kit",
                        KIT,
                        "--lrc",
                        sheet,
                        "--language",
                        language,
                    ]
                )
                rows = read(Path(tmp) / "rows.json")
        if role in ("lead-vocal", "mixed-vocals"):
            store_part(
                ident,
                role,
                filename,
                events,
                rows,
                "Isolated singer pitch" if role == "lead-vocal" else "Vocal stem / Basic Pitch",
            )
            continue
        aligned = bool(sheet and sheet.is_file())
        if lead_power is None:
            lead_power = stem_levels(job / vocal_inputs[0][2])
        solos = solo_words(lead_rows, lead_power, stem_levels(job / filename), events)
        # An explicit lead-only transcript identifies this singer even in a quiet take.
        if original and original.with_name(original.stem + ".lead.lrc").is_file():
            solos.clear()
        shared_sheet = select_words(lead_rows, solos, False)
        if aligned:
            spans = shared_words(shared_sheet, rows)
            transferred.update(matching_words(lead_rows, rows) & solos)
        else:
            from transcript_audit import recognizer

            observe, _, _ = recognizer(job / "transcript-observations")
            rows = observed_rows(observe, filename)
            spans = shared_words(shared_sheet, rows, aligned=False)
            if spans:
                if lead_observation is None:
                    lead_observation = observed_rows(observe, vocal_inputs[0][2])
                # A master lyric sheet can include the response or both duet
                # parts. Both isolated singers must support the same words.
                confirmed = shared_words(lead_observation, rows, aligned=False)
                spans, _ = split_notes(spans, confirmed)
        harmony, other = split_notes(events, spans)
        doubled, independent = partition_rows(rows, spans)
        rest = filename
        if spans:
            owned, rest = ident + "-double", ident + "-remaining.wav"
            partition_stem(job / filename, spans, job / (owned + ".wav"), job / rest)
            store_part(
                owned,
                "lead-harmony",
                owned + ".wav",
                harmony,
                doubled,
                "Matching words and overlapping phrasing on the isolated backing stem",
                follows=primary,
                phraseSpansMs=spans,
            )
        if not aligned:
            if lead_observation is None:
                lead_observation = observed_rows(observe, vocal_inputs[0][2])
            independent = independently_heard(
                lead_rows, rows, lead_observation, observed_rows(observe, "guide.wav"), spans, other
            )
            # Prefer the aligned edition's spelling and phrase boundaries for confirmed words.
            written = matching_words(lead_rows, independent) - matching_words(lead_rows, lead_observation)
            written.update(solos)
            transferred.update(written)
            matched_rows = select_words(lead_rows, written)
            extra_rows = select_words(independent, matching_words(independent, matched_rows), False)
            independent = sorted(matched_rows + extra_rows, key=lambda row: row[1][0][0])
        for previous, singer in list(parts.items()):
            if (
                previous == primary
                or singer.get("role") not in ("lead-vocal", "backing-vocal", "backing-vocal-loop")
                or not singer.get("rows")
            ):
                continue
            common = shared_words(singer["rows"], independent, aligned=aligned)
            if common:
                harmony, other = split_notes(other, common)
                doubled, independent = partition_rows(independent, common)
                owned = ident + "-double-" + previous
                tail = owned + "-remaining.wav"
                partition_stem(job / rest, common, job / (owned + ".wav"), job / tail)
                rest = tail
                singer["role"] = "lead-vocal"
                store_part(
                    owned,
                    "lead-harmony",
                    owned + ".wav",
                    harmony,
                    doubled,
                    "Matching words and phrasing on another lead",
                    follows=previous,
                    phraseSpansMs=common,
                )
        if independent:
            notes, _ = split_notes(other, lyric_intervals(independent))
            rest_role = "backing-vocal-loop" if role == "backing-vocal-loop" else "backing-vocal"
            store_part(
                ident,
                rest_role,
                rest,
                notes,
                independent,
                "Independent stem words and performed vocal notes",
            )
        else:
            store_part(ident, "mixed-vocals", rest, other, [], "Unresolved residual backing stem")
    if transferred:
        remaining = select_words(lead_rows, transferred, False)
        claimed = lyric_intervals(select_words(lead_rows, transferred))
        _, exclusive = split_notes(claimed, lyric_intervals(remaining))
        if primary in voices:
            _, voices[primary] = split_notes(voices[primary], exclusive)
            write_parts(
                job / parts[primary]["midi"], primary, [(primary, 52, 64, voices[primary])], seconds, bpm
            )
        parts[primary]["rows"] = remaining
        if not remaining:
            # The separator can put the entire performance on a second stem.
            # Publish the singer with the most words as the score's lead.
            candidates = [
                ident for ident, notes in voices.items()
                if notes and parts[ident].get("rows") and parts[ident]["role"] != "lead-harmony"
            ]
            if candidates:
                primary = max(candidates, key=lambda ident: sum(len(words) for words, _ in parts[ident]["rows"]))
                parts[primary]["role"] = "lead-vocal"
    return primary, voices


def analyze_song(job, recording, request, seconds, stage):
    grid = read(job / "detected-bars.json")
    if len(grid["downbeats"]) < 5 or not any(n == 4 for n in grid["beatsPerBar"]):
        raise ValueError("Beat This found insufficient complete four-beat bars")
    if request.get("plan", PLAN) != PLAN:
        raise ValueError("This worker cannot resume the saved extraction plan")
    info_file = job / "lyric-edition.json"
    if not info_file.exists():
        save(info_file, lyrics(job, recording, request["source"], seconds, allow_recognition=True))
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
    vocal_inputs = prepare_vocal_inputs(job, original, stage)
    primary_sheet = original.with_name(original.stem+".lead.lrc") if original else None
    primary_sheet = primary_sheet if primary_sheet and primary_sheet.is_file() else None
    timing_vocal = job / vocal_inputs[0][2] if primary_sheet else job / "guide.wav"
    from transcript_audit import digest, recognizer
    labels = []
    edition = primary_sheet is not None or lyric_source != "Independent vocal recognition"
    stage("Recognizing the vocal guide independently of the lyrics")
    observe, _, _ = recognizer(job / "transcript-observations")
    observation = observe(timing_vocal)
    language = language or observation["language"]
    if edition:
        clean_sheet, labels = section_sheet((primary_sheet or job/"reference.lrc").read_text(encoding="utf-8-sig"))
        (job/"sung-words.lrc").write_text(clean_sheet)
    fallback = job/"alignment-fallback.json"
    forced = edition and not fallback.is_file()
    if not (job / "rows.json").exists():
        if forced:
            stage("Force-aligning the lyrics and measuring sung releases")
            try:
                with tempfile.TemporaryDirectory(dir=job) as tmp:
                    dest = Path(tmp)
                    model_command([HERE/"song_models.py", "align", timing_vocal, dest, "--kit", KIT,
                                   "--lrc", job/"sung-words.lrc", "--language", language])
                    for name in ("ctc.json", "releases.json", "rows.json"):
                        (dest/name).replace(job/name)
            except (ValueError, subprocess.CalledProcessError) as error:
                save(fallback,dict(reason=str(error)))
                forced = False
        if not forced:
            limit = round(seconds*1000)
            save(job/"rows.json", [[[w], [[a,min(b,limit)]]] for a,b,w in observation["words"]
                                   if 0 <= a < min(b,limit)])
    raw = read(job/"rows.json")
    method = "Forced alignment" if forced else "Whisper word-timing estimates"
    form = dict(title=title, artist=artist, lyricTiming=dict(method=method, language=language), rows=raw)
    report = check_job(job, artist, title, observation["words"], edition=edition)
    process_recording(job,form,report,raw,observation["words"],timing_vocal,seconds,
                      digest(recording) if not forced else None)
    rows = form["rows"]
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
    ext["lyricPart"], voices = vocal_scores(job, original, parts, seconds, bpm, language, stage, vocal_inputs)
    voice_edition(native, job/"all-parts.mid", 0, seconds, voices, whole=True)
    ext["plan"] = PLAN
    ext["arrangementMidi"] = "all-parts.mid"
    stage("Identifying verse, chorus and bridge sections on the recording clock")
    labels = labels if forced else []
    ext["regions"] = (form.get("lyricRegions") if not labels else None) or recording_regions(
        rows, seconds, bpm, labels, native)
    clock = form["publishedLyrics"].get("publishedAlignment")
    timing_review = f"{lyric_source}. {language} {method}."
    if clock:
        timing_review = (f"{clock['source']} aligned to the isolated vocal. Independent recognition supplies "
                         "cues outside the published sheet.")
    review = f"{PLAN}. {timing_review} Section loops follow the accepted bar grid."
    meta = dict(title=title, artist=artist, bpm=bpm, meter=4, rows=rows,
                loopScheme="song-sections-v1", extraction=ext, review=review, publishedLyrics=form["publishedLyrics"])
    stage("Measuring musical key and key changes in the recording")
    observation = cached_measurement(recording, job/"detected-key.json", KeyDetector(), grid["downbeats"])
    if (job/"analysis.json").is_file():
        previous = read(job/"analysis.json")
        migrate_midi_key(previous, job, previous.get("extraction", {}).get("rawMidi"))
        meta.update({k: previous[k] for k in KEY_FIELDS if k in previous})
    apply_detection(meta, observation)
    sheet_report = ingest_sheet_music(
        job,
        job / "backing.wav",
        title,
        artist,
        seconds,
        grid["downbeats"],
        native,
        key_label=meta.get("key"),
        original=original,
        bass_audio=job / "bass.wav",
        stage=stage,
    )
    meta["sheetMusic"] = sheet_report
    if sheet_report.get("verified"):
        meta["review"] = f"{meta['review']} Verified sheet music ({sheet_report['status']}, corr={sheet_report.get('chromaCorrelation')})."
    elif sheet_report.get("cleanedScores"):
        cleaned_names = ", ".join(sorted(sheet_report["cleanedScores"]))
        meta["review"] = f"{meta['review']} Cleaned dissonant Dettato tracks ({cleaned_names}) against backing audio."
    if any(n != 4 for n in grid["beatsPerBar"]):
        meta["gridReview"] = "Scripted selection uses only complete runs with four measured beats per bar; other intervals are retained as uncertain."
    save(job/"analysis.json", meta)
