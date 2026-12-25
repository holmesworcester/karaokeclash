#!/usr/bin/env python3
"""Export a read-only, sample-synchronized Blue phrase-picker audition for both layouts."""
import argparse
from bisect import bisect_right
from contextlib import closing
from itertools import groupby
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys
import wave
import zlib

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "linux-four"))

import song_builder_audio as audio
from song_builder_rhythm import (
    MIN_ATTACK_SECONDS, _project_attacks, donor_profile, draft_speed_violations,
    rank_phrases, vocal_attack_pattern,
)
from song_builder_store import database_path


VERSION = "8d5058a25e9d4370a6386e4e4816d531"
FIRST, END = 68, 72  # Blue chorus, original printed bars 67–70.
EXTRA_DONORS = ("technologic-cd4715", "get-low-970afa")


def read_saved(database):
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        row = db.execute("SELECT draft FROM versions WHERE id=?", (VERSION,)).fetchone()
        if row is None:
            raise ValueError(f"The Blue reference version {VERSION} is missing from {database}")
        draft = json.loads(row[0])
        rows = db.execute("SELECT song,data FROM sources JOIN snapshots USING(hash) WHERE version=?", (VERSION,))
        sources = {key: json.loads(zlib.decompress(data)) for key, data in rows}
    return draft, sources


def enrich_lead(saved, zone):
    manifest = zone / "songs" / (saved["id"] + ".json")
    current = audio.load_song(zone, saved["id"], saved["arrangement"])
    if (str(manifest.stat().st_mtime_ns) != saved["revision"] or current["bars"] != saved["bars"]
            or current["cutStart"] != saved["cutStart"] or current["seconds"] != saved["seconds"]):
        raise ValueError("The local recording no longer matches the reference edition")
    # Bind archived media to local files only after checking content identity.
    for filename, digest in [(current["_soundfont"], saved["_fontDigest"]), *[
        (current["_stems"][key], digest) for key, digest in saved["_media"].items()
    ]]:
        with Path(filename).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError(f"Archived and available media disagree: {filename}")
    return dict(audio.enrich_original_parts(saved, current), _soundfont=current["_soundfont"], _stems=current["_stems"])


def r(value):
    return round(float(value), 6)


def select(rows, key):
    return next(row for row in rows if row["id"] == key)


def notes_in(notes, start, end, origin):
    return [[r(max(start, a)-origin), r(min(end, b)-origin), k, v]
            for a, b, k, v in notes if a < end and b > start and v > 0]


def words_in(words, start, end):
    return [dict(text=w["text"], start=r(max(start, w["start"])-start), end=r(min(end, w["end"])-start),
                 **({"line": w["line"]} if "line" in w else {}))
            for w in words if w["start"] < end and w["end"] > start]


def bar_rows(lead, first, end, origin):
    bars = lead["bars"]
    return [dict(index=i, number=i+lead["firstBar"], start=r(bars[i]-origin), end=r(bars[i+1]-origin))
            for i in range(first, end)]


def review(lead):
    grid = lead["bars"]
    def printed(time):
        return min(len(grid)-2, max(0, bisect_right(grid, time)-1)) + lead["firstBar"]
    lanes = []
    for group, kind in [("voices", "voice"), ("parts", "instrument"), ("percussion", "percussion")]:
        for lane in lead[group]:
            notes = [n for n in lane["notes"] if n[3] > 0 and n[1] > n[0]]
            if notes:
                lanes.append(dict(id=lane["id"], label=lane["label"], kind=kind, noteCount=len(notes),
                                  firstBar=printed(min(n[0] for n in notes)),
                                  lastBar=printed(max(n[1] for n in notes)-1e-8)))
    for ident, label in [("guide", "Recorded vocal"), ("drums", "Drums")]:
        if ident in lead["_stems"]:
            lanes.append(dict(id=ident, label=label, kind="stem", noteCount=None, firstBar=printed(0),
                              lastBar=printed(lead["seconds"]-1e-8)))
    sections = [dict(id=s["id"], label=s["label"], firstBar=s["startBar"]+lead["firstBar"],
                     lastBar=s["endBar"]-1+lead["firstBar"], text=s["text"]) for s in lead["sections"]]
    label = select(lead["arrangements"], lead["arrangement"])["label"]
    return dict(parts=lanes, sections=sections, arrangementLabel=re.sub(r"\s*·\s*with vocals$", "", label, flags=re.I))


def measure_wave(file, duration):
    with wave.open(str(file), "rb") as reader:
        frames = reader.getnframes()
        if (reader.getnchannels(), reader.getframerate(), reader.getsampwidth(), frames) != (
                2, audio.SAMPLE_RATE, 2, round(duration*audio.SAMPLE_RATE)):
            raise ValueError(f"Wrong channel, sample clock, or duration in {file}")
        samples = np.frombuffer(reader.readframes(frames), "<i2").astype(float)/32768
    rms = float(np.sqrt(np.mean(samples**2)))
    if rms < .0002:
        raise ValueError(f"Inaudible excerpt: {file}")
    return dict(frames=frames, rms=r(rms), peak=r(np.max(np.abs(samples))))


def overlap_seconds(spans, start, end):
    """Length of the union in this interval; count simultaneous notes once."""
    tail = start
    total = 0.
    for a, b in sorted(spans):
        left, right = max(tail, a), min(end, b)
        if right > left:
            total += right-left
            tail = right
    return total


def fits(lead, tracks, attacks, rendered):
    """Audit each original bar on continuous time, independent of the matcher's 24-tick grid."""
    bars = lead["bars"]
    notes = [n for t in tracks for n in t["notes"] if n[3] > 0]
    carriers = [(n[0], n[1]) for n in notes]
    audible = [(e["start"], e["end"]) for e in rendered if e["velocity"] > 0 and not e["echo"]]
    per_bar = []
    all_hits = all_aligned = 0
    total_on = total_sung = 0.
    best_start = best_end = run_start = FIRST
    for index in range(FIRST, END):
        a, b = bars[index:index+2]
        tolerance = (b-a)/48  # One twelfth of a beat.
        hits = []
        for onset in sorted(n[0] for n in notes if a <= n[0] < b):
            if not hits or onset-hits[-1] > tolerance:
                hits.append(onset)
        aligned = sum(any(abs(t-onset) <= tolerance for t in attacks) for onset in hits)
        on = overlap_seconds(carriers, a, b)
        sung = overlap_seconds(audible, a, b)
        gate = min(1., sung/on) if on else 0.
        coverage = aligned/len(hits) if hits else 0.
        # A useful bar must actually sound. A good held carrier can still match
        # with few distinct attacks, so retain gate and onset measures separately.
        matched = sung >= .08 and (coverage >= .33 or gate >= .5)
        if not matched:
            run_start = index+1
        elif index+1-run_start > best_end-best_start:
            best_start, best_end = run_start, index+1
        per_bar.append(dict(index=index, number=index+lead["firstBar"], coverage=r(coverage),
                            gateCoverage=r(gate), audible=sung > .001, matched=matched,
                            attacks=len(hits), aligned=aligned))
        all_hits += len(hits)
        all_aligned += aligned
        total_on += on
        total_sung += sung
    # At each selected bar, report only the uninterrupted fit that contains it.
    # The longest fit elsewhere in the passage can be useful for ranking a
    # whole clip, but cannot justify extending a choice across a local rest.
    for matched, groups in groupby(per_bar, key=lambda row: row["matched"]):
        run = list(groups)
        begin, stop = run[0]["index"], run[-1]["index"] + 1
        for row in run:
            row.update(fitStartBar=begin if matched else None, fitEndBar=stop if matched else None,
                       contiguousBars=stop-begin if matched else 0,
                       remainingBars=stop-row["index"] if matched else 0)
    coverage = all_aligned/max(1, all_hits)
    gate = min(1., total_sung/total_on) if total_on else 0.
    extent = best_end-best_start
    value = .45*coverage + .35*gate + .20*extent/(END-FIRST)
    return dict(fit=r(value), coverage=r(coverage), gateCoverage=r(gate), contiguousBars=extent,
                fitStartBar=best_start, fitEndBar=best_end, matchedBars=[b["index"] for b in per_bar if b["matched"]],
                barFit=per_bar, reason=f"{all_aligned}/{all_hits} backing entrances align; "
                f"the voice covers {gate:.0%} of the sounding backing.")


def evaluate(lead, source, part, tracks, *, saved, proposal=None):
    sec = audio.section_voice(audio.find_section(source, part["section"]), part["voice"])
    voice = select(source["voices"], part["voice"])
    sources = {source["id"]: source}
    if draft_speed_violations(lead, sources, [part]):
        raise ValueError("Unplayable phrase reached the audition")
    pattern = vocal_attack_pattern(source, sec, voice)
    streams = _project_attacks(lead, pattern, part["startBar"], part["endBar"],
                               part["rate"], part["offsetBeats"], part["repeat"])
    min_gap = min((float(np.min(np.diff(t))) for t in streams if len(t) >= 2), default=None)
    if min_gap is not None and min_gap + 1e-8 < MIN_ATTACK_SECONDS:
        raise ValueError("Printed singer rate falls below the 125 ms floor")
    start, stop = lead["bars"][FIRST], lead["bars"][END]
    score = audio.compile_draft(lead, sources, {"parts": [part]})
    words = words_in(audio.singer_cues(lead, score)["words"], start, stop)
    sounding = [e for e in score["events"] if e["start"] < stop and e["end"] > start and e["gain"] > 0]
    rendered = notes_in([(e["start"], e["end"], e["pitch"], e["velocity"]) for e in sounding], start, stop, start)
    if not rendered or not words:
        return None
    metrics = fits(lead, tracks, streams[2], sounding)
    source_words = [dict(text=text, start=r(a), end=r(b)) for text, a, b in sec["words"]]
    source_number = source.get("firstBar", 1)
    return dict(**metrics, saved=saved, sourceSong=source["id"], title=source["title"], artist=source["artist"],
                section=sec["id"], sectionLabel=sec["label"], voice=voice["id"], voiceLabel=voice["label"],
                excerpt=" ".join(w["text"] for w in words), words=words, notes=rendered, startBar=FIRST, endBar=END,
                placementStartBar=part["startBar"], placementEndBar=part["endBar"], rate=part["rate"],
                offsetBeats=part["offsetBeats"], repeat=part["repeat"], minAttackMs=None if min_gap is None else r(1000*min_gap),
                sourceFirstBar=source_number+sec["startBar"], sourceLastBar=source_number+sec["endBar"]-1,
                sourceStartSeconds=sec["start"], sourceEndSeconds=sec["end"], sourceWords=source_words,
                sourceRevision=source.get("revision"), rankerScore=None if proposal is None else r(proposal["score"]))


def proposed_parts(lead, sources, profiles, saved, tracks):
    anchors = [t["id"] for t in tracks]
    proposals = []
    for source_id, profile in profiles.items():
        candidates = rank_phrases(lead, profile, limit=12, instrument_ids=anchors, first_bar=FIRST, end_bar=END)
        for candidate in candidates:
            if (source_id, candidate["section"]) == (saved["sourceSong"], saved["section"]):
                continue
            part = dict(saved, startBar=FIRST, endBar=END, sourceSong=source_id, section=candidate["section"],
                        voice=candidate["voice"], rate=candidate["rate"], offsetBeats=candidate["phaseBeats"], repeat=True)
            choice = evaluate(lead, sources[source_id], part, tracks, saved=False, proposal=candidate)
            if choice:
                proposals.append((choice, part))
    # Keep multiple recordings on every mic. Pick each donor's strongest actual
    # rendered option, then order by local fit, including continuous bar coverage.
    proposals.sort(key=lambda row: (-row[0]["fit"], -row[0]["rankerScore"], row[0]["sourceSong"], row[0]["section"]))
    unique = {}
    for choice, part in proposals:
        unique.setdefault(choice["sourceSong"], (choice, part))
    return list(unique.values())


def export(db, zone, folder):
    draft, sources = read_saved(db)
    lead = enrich_lead(sources[draft["song"]], zone)
    sources[lead["id"]] = lead
    for key in EXTRA_DONORS:
        song = audio.load_song(zone, key, vocals_only=True)
        song["revision"] = str((zone/"songs"/(key+".json")).stat().st_mtime_ns)
        sources[key] = song
    profiles = {k: donor_profile(s) for k, s in sources.items() if k != lead["id"]}
    grid = lead["bars"]
    start, end = grid[FIRST], grid[END]
    duration = end-start
    lo, hi = FIRST-4, END+4
    audio_dir = folder/"audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    filenames = dict(lead="audio/lead.wav", leadMidi="audio/lead-midi.wav", drums="audio/drums.wav")
    # This is the actual saved guide and drum audio on the version's cut clock.
    for key, role in [("lead", "guide"), ("drums", "drums")]:
        audio.render_original_part(lead, "stem", role, FIRST, folder/filenames[key])
    lead_voice = lead["voices"][0]
    events = [dict(start=a, end=b, pitch=k, previousPitch=k, velocity=v, glideMs=0, gain=1., mic=2)
              for a,b,k,v in lead_voice["notes"] if a < end and b > start and v > 0]
    pcm = np.zeros((round(duration*audio.SAMPLE_RATE), 2), dtype=np.float32)
    audio._synth_events(lead, events, start, end, pcm)
    audio._write(folder/filenames["leadMidi"], pcm)
    sounds = {key: measure_wave(folder/path, duration) for key, path in filenames.items()}
    mics = []
    for mic in (1, 2, 3):
        saved = next(p for p in draft["parts"] if p["mic"] == mic and p["startBar"] <= FIRST and p["endBar"] >= END)
        anchors = [select(lead["parts"], ident) for ident in saved["instruments"]]
        primary = evaluate(lead, sources[saved["sourceSong"]], saved, anchors, saved=True)
        if not primary:
            raise ValueError(f"No saved sung material on mic {mic}")
        alternatives = proposed_parts(lead, sources, profiles, saved, anchors)
        choices = []
        for n, (choice, part) in enumerate([(primary, saved)] + alternatives):
            ident = f"m{mic}-saved" if n == 0 else f"m{mic}-{n}"
            filename = f"audio/{ident}.wav"
            audio.render_preview(lead, sources, {"parts": [part]}, FIRST, END, mic, folder/filename)
            choice.update(id=ident, audio=filename, pcm=measure_wave(folder/filename, duration))
            choices.append(choice)
        if len(choices) < 4:
            raise ValueError(f"Insufficient distinct rendered choices for mic {mic}")
        mics.append(dict(mic=mic, anchorIds=[t["id"] for t in anchors], anchorLabels=[t["label"] for t in anchors],
                         defaultId=choices[0]["id"], options=choices))
    track_rows = [dict(id=t["id"], label=t["label"], notes=notes_in(t["notes"], start, end, start),
                       contextNotes=notes_in(t["notes"], grid[lo], grid[hi], start)) for t in lead["parts"]]
    data = dict(versionId=VERSION, versionName=draft["name"], song={**{k:lead[k] for k in
                ["id","title","artist","firstBar","seconds","patterns","arrangement"]}, "barCount":len(grid)-1,
                "sections":[{k:s[k] for k in ("id","label","startBar","endBar","text")} for s in lead["sections"]]},
                window=dict(startBar=FIRST, endBar=END, startSeconds=start, endSeconds=end, duration=r(duration),
                            bars=bar_rows(lead, FIRST, END, start)),
                context=dict(startBar=lo,endBar=hi,bars=bar_rows(lead, lo, hi, start)),
                audio=filenames, audioStats=sounds, leadWords=words_in(lead["leadWords"], start, end),
                leadNotes=notes_in(lead_voice["notes"], start, end, start),
                leadContextNotes=notes_in(lead_voice["notes"],grid[lo],grid[hi],start), leadVoiceLabel=lead_voice["label"],
                tracks=track_rows, mics=mics, review=review(lead),
                fitDefinition="45% backing entrance alignment within 1/12 beat, 35% sung backing duration, "
                              "20% longest consecutive matching run in the four audition bars. "
                              "A bar matches with at least 80 ms audible and 33% aligned entrances or 50% sung duration.")
    # Publish metadata only after every stem and all of its measured PCM are ready.
    manifest = folder / "data.json"
    temporary = manifest.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
    temporary.replace(manifest)
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT/"build/evidence/song-builder/picker-mockups/site")
    parser.add_argument("--db", type=Path, default=database_path())
    parser.add_argument("--zone", type=Path, default=Path("/mnt/storage/holmes-karaoke/tracks/midi-zone"))
    args = parser.parse_args()
    manifest = export(args.db, args.zone, args.output)
    for lane in manifest["mics"]:
        print(f"Mic {lane['mic']}: " + ", ".join(f"{c['title']} · {c['sectionLabel']} ({c['fit']:.0%})" for c in lane["options"]))
