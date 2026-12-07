#!/usr/bin/env python3
"""Prepare and verify complete, editable arrangements in an explicitly selected builder database."""

import argparse
from bisect import bisect_right
from contextlib import contextmanager
import fcntl
import json
from pathlib import Path
import sys
import tempfile
import wave

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from song_builder import Builder, validate
from song_builder_audio import _project, compile_draft, render_preview
from song_builder_arrange import carrier_groups, choose_for_lanes, matched_arrangement
from song_builder_match import coverage, donor_draft
from song_builder_rhythm import MIN_ATTACK_SECONDS, donor_profile, draft_speed_violations
from song_builder_store import VersionStore

TECH = "technologic-cd4715"
LOW = "get-low-970afa"
SONGS = {
    "blue": ("blue-da-ba-dee-d3c63f", None),
    "blue-monday": ("blue-monday-6fc295", TECH),
    "around-the-world": ("around-the-world-9fed42", TECH),
    "i-feel-love": ("i-feel-love-228959", TECH),
    "hang-with-me": ("hang-with-me-de7cbc", TECH),
    "2fly": ("2fly-b1321c", TECH),
    "bella-ciao": ("playlist-el-profesor-bella-ciao-hugel-remix--06ca4bdad0b6c9", LOW),
    "panda": ("playlist-desiigner-panda--84394095e26c06", LOW),
    "california-gurls": ("playlist-katy-perry-feat-snoop-dogg-california-gurls--340c714e211e48", LOW),
    "cloudbusting": ("playlist-kate-bush-cloudbusting--1edc9ad6cb176e", LOW),
}
STYLES = {"matched": "Matched phrases", "ordered": "In source order"}
COLLECTION = "Three-mic arrangements 2"
PREVIOUS_COLLECTION = "Three-mic arrangements 1"


@contextmanager
def seed_lock(path):
    """Serialize generator runs; normal browser and desk readers keep their normal SQLite locks."""
    with path.open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def saved_examples(store, song_id, collection=COLLECTION):
    found = {}
    for row in reversed(store.list_versions(song_id)):
        draft = store.read(row["id"])
        tag = draft.get("example", {})
        if tag.get("collection") == collection and draft["name"] == tag.get("name"):
            found.setdefault(tag["style"], draft)
    return found


def complete_lead_words(app, sources):
    hydrated = {}
    for key, frozen in sources.items():
        if "leadWords" in frozen:
            hydrated[key] = frozen
            continue
        current = app.source(key, frozen["arrangement"])
        if (
            str(current["revision"]) != str(frozen["revision"])
            or current["bars"] != frozen["bars"]
            or current["seconds"] != frozen["seconds"]
        ):
            raise ValueError(f"The full lead lyrics for the saved revision of {key} are unavailable")
        hydrated[key] = dict(frozen, leadWords=current["leadWords"])
    return hydrated


def arrange(app, lead, donor_id, styles, sibling=None):
    groups = carrier_groups(lead)
    sources = {lead["id"]: lead}
    chants = set()
    if sibling:
        saved, snapshots = sibling
        fixed = [next(p["sourceSong"] for p in saved["parts"] if p["mic"] == i) for i in (1, 2, 3)]
        profiles = [donor_profile(snapshots[k]) for k in dict.fromkeys(fixed)]
        sources.update(snapshots)
    else:
        fixed = [donor_id] * 3 if donor_id else None
        entries = [app.source(donor_id)] if donor_id else [s for s in app.catalog() if s["id"] != lead["id"]]
        profiles = []
        chants = {entry["id"] for entry in entries if entry.get("chant")}
        for entry in entries:
            try:
                profile = app.profile_cached(entry["id"], entry["revision"])
            except (ValueError, FileNotFoundError, KeyError):
                continue
            if len({p["section"] for p in profile["phrases"]}) >= 2:
                profiles.append(profile)
    choices = choose_for_lanes(lead, groups, profiles, fixed, chants)
    for profile, _ in choices:
        if profile["id"] not in sources:
            sources[profile["id"]] = app.source(profile["id"])
    for style in styles:
        if style == "matched":
            draft = matched_arrangement(lead, groups, choices, sources)
        else:
            parts = []
            for mic, (tracks, (profile, whole)) in enumerate(zip(groups, choices), 1):
                chronological = donor_draft(lead, sources[profile["id"]], whole, "ordered")
                parts.extend(
                    dict(p, mic=mic, instruments=[t["id"] for t in tracks])
                    for p in chronological["parts"]
                    if p["mic"] == 1
                )
            parts.sort(key=lambda p: (p["startBar"], p["mic"]))
            name = (sources[donor_id]["title"] if donor_id else "Three vocal donors") + " · " + STYLES[style]
            draft = dict(
                name=name,
                song=lead["id"],
                arrangement=lead["arrangement"],
                parts=parts,
                sourceRevisions={k: s["revision"] for k, s in sources.items()},
                summary=coverage(lead, parts, sources),
                sequence="ordered",
            )
        draft["name"] += " · Singer pace"
        draft.update(
            final=False,
            example=dict(
                collection=COLLECTION,
                style=style,
                name=draft["name"],
                minimumAttackSeconds=MIN_ATTACK_SECONDS,
            ),
        )
        validate(draft, lead, sources)
        yield draft, sources


def measured_pace(lead, sources, parts, words):
    """Check the compiled lyric clock and each chosen sung MIDI line independently."""
    violations = draft_speed_violations(lead, sources, parts)
    if violations:
        first = min(violations, key=lambda e: e["gap"])
        raise ValueError(
            f"{len(violations)} pacing violations; mic {first['mic']} has "
            f"{first['kind']} entrances {1000 * first['gap']:.1f} ms apart"
        )
    rows = []
    for mic in (1, 2, 3):
        starts = [w["start"] for w in words if w["mic"] == mic and w["text"].strip()]
        gates = []
        for part in (p for p in parts if p["mic"] == mic):
            donor = sources[part["sourceSong"]]
            section = next(s for s in donor["sections"] if s["id"] == part["section"])
            voice = next(v for v in donor["voices"] if v["id"] == part["voice"])
            spans = sorted(
                (max(a, section["start"]), min(b, section["end"]))
                for a, b, _, vel in voice["notes"]
                if b > a and vel > 0 and a < section["end"] and b > section["start"]
            )
            attacks = []
            for a, b in spans:
                if attacks and (a == attacks[-1][0] or a < attacks[-1][1] - 1e-7):
                    attacks[-1][1] = max(attacks[-1][1], b)
                else:
                    attacks.append([a, b])
            gates.extend(
                a for a, _, _ in _project(donor, lead, part, section, ((a, b, None) for a, b in attacks))
            )
        row = {"mic": mic}
        for name, stream in (("word", starts), ("vocal", gates)):
            times = sorted(set(round(t, 8) for t in stream))
            gaps = [b - a for a, b in zip(times, times[1:])]
            if gaps and min(gaps) < MIN_ATTACK_SECONDS - 1e-7:
                raise ValueError(
                    f"Mic {mic}: a compiled {name} entrance is only {1000 * min(gaps):.2f} ms apart"
                )
            row[name + "Entrances"] = len(times)
            row[name + "MinimumMs"] = round(1000 * min(gaps), 3) if gaps else None
        rows.append(row)
    return rows


def evidence(saved, sources, scratch):
    lead = sources[saved["song"]]
    bars, seconds = lead["bars"], lead["seconds"]
    total = len(bars) - 1
    assert bars[0] <= 0.01 and bars[-1] >= seconds - 0.01, "Lead clock must contain the full recording"
    validate(saved, lead, sources)
    score = compile_draft(lead, sources, saved)
    pace = measured_pace(lead, sources, saved["parts"], score["words"])
    donors, word_counts, note_counts, activity, checks = [], [], [], [], []
    for mic in (1, 2, 3):
        parts = sorted((p for p in saved["parts"] if p["mic"] == mic), key=lambda p: p["startBar"])
        assert parts[0]["startBar"] == 0 and parts[-1]["endBar"] == total
        assert all(a["endBar"] == b["startBar"] for a, b in zip(parts, parts[1:]))
        ids = {p["sourceSong"] for p in parts}
        assert len(ids) == 1 and len({p["section"] for p in parts}) >= 2
        donor = sources[next(iter(ids))]
        donors.append(dict(mic=mic, id=donor["id"], title=donor["title"], artist=donor["artist"]))
        words = [w for w in score["words"] if w["mic"] == mic]
        notes = [n for n in score["events"] if n["mic"] == mic]
        assert words and notes and all(0 <= w["start"] < w["end"] <= seconds + 1e-6 for w in words)
        active = {max(0, bisect_right(bars, n["start"]) - 1) for n in notes}
        activity.append(len(active))
        word_counts.append(len(words))
        note_counts.append(len(notes))
        # Hear a syllable with this singer's carrier active, sampling successive thirds.
        overlap = []
        w = 0
        for note in notes:
            while w < len(words) and words[w]["end"] <= note["start"]:
                w += 1
            if w < len(words):
                a, b = max(words[w]["start"], note["start"]), min(words[w]["end"], note["end"])
                if b - a > 0.06:
                    overlap.append(((a + b) / 2, words[w]["text"]))
        assert overlap, f"No active word with a voiced carrier on mic {mic}"
        when, word = min(overlap, key=lambda pair: abs(pair[0] - (mic - 0.5) * seconds / 3))
        bar = max(0, min(total - 1, bisect_right(bars, when) - 1))
        wav = scratch / "mic.wav"
        render_preview(lead, sources, saved, bar, bar + 1, mic, wav)
        with wave.open(str(wav)) as audio:
            rate = audio.getframerate()
            expected = round((min(seconds, bars[bar + 1]) - max(0, bars[bar])) * rate)
            assert abs(expected - audio.getnframes()) <= 1
            pcm = np.frombuffer(audio.readframes(audio.getnframes()), "<i2").astype(np.float32) / 32768
        rms = float(np.sqrt(np.mean(pcm * pcm)))
        assert rms > 0.0001, f"Silent mic {mic} at bar {bar}"
        checks.append(dict(mic=mic, bar=bar, seconds=when, word=word, rms=rms))
    return dict(
        id=saved["id"],
        name=saved["name"],
        style=saved["example"]["style"],
        donors=donors,
        parts=len(saved["parts"]),
        coverage=saved["summary"]["coverage"],
        wordsPerMic=word_counts,
        notesPerMic=note_counts,
        activeBars=activity,
        micChecks=checks,
        final=saved["final"],
        minimumAttackSeconds=MIN_ATTACK_SECONDS,
        speedViolations=0,
        measuredPace=pace,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zone", type=Path, required=True)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--song", choices=["all", *SONGS], action="append")
    parser.add_argument(
        "--from-db", type=Path, help="Copy already-verified examples through the version store"
    )
    parser.add_argument(
        "--basis-db",
        type=Path,
        help="Use the previous collection's frozen lead and three original donor recordings",
    )
    args = parser.parse_args()
    if args.basis_db and (not args.basis_db.is_file() or args.from_db):
        parser.error("--basis-db requires an existing database and cannot be combined with --from-db")
    if args.from_db and (not args.from_db.is_file() or args.from_db.resolve() == args.db.resolve()):
        parser.error("--from-db requires a different existing staging database")
    if args.manifest.resolve() in {path.resolve() for path in (args.db, args.from_db, args.basis_db) if path}:
        parser.error("The manifest and version databases must have different filenames")
    selection = SONGS if not args.song or "all" in args.song else dict.fromkeys(args.song)
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    app = Builder(args.zone, args.db)
    origin = VersionStore(args.from_db) if args.from_db else None
    basis = VersionStore(args.basis_db) if args.basis_db else app.store
    report = {"songs": []}
    with seed_lock(args.db), tempfile.TemporaryDirectory(dir=args.manifest.parent) as temp:
        scratch = Path(temp)
        for slug in selection:
            song_id, donor_id = SONGS[slug]
            existing = saved_examples(app.store, song_id)
            needed = [style for style in STYLES if style not in existing]
            if origin:
                staged = saved_examples(origin, song_id)
                if any(style not in staged for style in needed):
                    raise ValueError(f"Staging missing a requested version for {slug}")
                new = ((staged[style], origin.sources(staged[style]["id"])) for style in needed)
            elif needed:
                sibling = None
                previous = existing or saved_examples(basis, song_id, PREVIOUS_COLLECTION)
                if previous:
                    saved = next(iter(previous.values()))
                    snapshots = (app.store if existing else basis).sources(saved["id"])
                    lead = snapshots[song_id]
                    sibling = (saved, snapshots)
                else:
                    lead = app.source(song_id)
                new = arrange(app, lead, donor_id, needed, sibling)
            else:
                new = []
            for draft, sources in new:
                sources = complete_lead_words(app, sources)
                validate(draft, sources[song_id], sources)
                evidence(dict(draft, id=None), sources, scratch)
                saved = app.store.save(draft, sources)
                existing[saved["example"]["style"]] = saved
            versions = []
            for style in STYLES:
                saved = existing[style]
                sources = app.store.sources(saved["id"])
                versions.append(evidence(saved, sources, scratch))
            lead = sources[song_id]
            report["songs"].append(
                dict(
                    slug=slug,
                    id=song_id,
                    title=lead["title"],
                    arrangement=lead["arrangement"],
                    bars=len(lead["bars"]) - 1,
                    seconds=lead["seconds"],
                    versions=versions,
                )
            )
            partial = args.manifest.with_suffix(".pending")
            partial.write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
            partial.replace(args.manifest)
            print(
                slug,
                [(v["name"], v["id"], round(v["coverage"], 3), v["wordsPerMic"]) for v in versions],
                flush=True,
            )


if __name__ == "__main__":
    main()
