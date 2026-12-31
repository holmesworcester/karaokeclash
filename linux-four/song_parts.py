"""Named parts of one recording: the singers, harmonies and robots you can hear in it.

A part uses the vocabulary in extraction.md: role, label, audio, midi, word-timed rows and
the lead it follows. Reviewed parts live in `parts/<recording>/parts.json` beside the
recordings folder, so a new extraction never replaces them. They win over an automatic
part of the same name.

A `lead-harmony` part does two jobs. A singer can take it on their own mic, and its
`intervalsMs` stay the autoharmony targets of the lead it follows.
"""
from itertools import groupby, pairwise
import json
import math
from pathlib import Path
import re
import subprocess

import numpy as np

from backing_harmonies import partition_rows, shared_words
from extraction import check_rows
from import_queue import save
from performance_midi import write_parts
from song_builder_audio import bar_phase, lead_words
from song_voice_presets import SOUNDS

ROLES = ("lead-vocal", "lead-harmony", "backing-vocal", "backing-vocal-loop")
MICS = "ABCD"


def reviewed_path(recordings, name):
    return Path(recordings).with_name("parts") / name / "parts.json"


def primary(ext):
    """The part that sings the recording's main karaoke sheet."""
    return ext.get("lyricPart", "lead")


def key(ext, name):
    """`lead` and `harmony` name the usual parts of a song with one singer."""
    parts = ext.get("parts", {})
    if name in parts:
        return name
    return {"lead": primary(ext), "harmony": "recorded-lead-harmony"}.get(name, name)


def overlay(data, path, sha256):
    """Put reviewed parts and their harmony targets over one recording's analysis."""
    if not path.is_file():
        return data
    reviewed = json.loads(path.read_bytes())
    if reviewed["sha256"] != sha256():
        raise ValueError(f"The reviewed parts in {path.parent.name} belong to another recording")
    ext = dict(data["extraction"], parts=dict(data["extraction"].get("parts", {})))
    data = dict(data, extraction=ext)
    for name, part in reviewed["parts"].items():
        if not re.fullmatch(r"[a-z][\w-]*", name) or part["role"] not in ROLES:
            raise ValueError(f"Invalid part {name!r}")
        files = {k: str(path.parent / part[k]) for k in ("audio", "midi", "backing") if k in part}
        ext["parts"][name] = {"label": name, **part, **files}
    for part in reviewed["parts"].values():
        if part["role"] != "lead-harmony" or "intervalsMs" not in part:
            continue
        lead, chart = key(ext, part["follows"]), part["intervalsMs"]
        charts = dict(data.get("backingHarmonyByLead", {}))
        if lead == primary(ext):
            # An isolated copy of the same singer uses the same targets.
            charts = {k: chart if k in (lead, "recorded-lead") else v for k, v in charts.items()}
            data["backingHarmonyMs"] = chart
        data["backingHarmonyByLead"] = {**charts, lead: chart}
    return data


def singable(ext):
    names = [k for k, p in ext.get("parts", {}).items() if p.get("role") in ROLES
             and (p.get("rows") or p.get("phraseSpansMs"))]
    return sorted({"lead", *names})


def resolve(data, clock, stems, folder, name):
    """One singer's words, guide recording and tuning targets on the recording clock."""
    ext = data["extraction"]
    ident = key(ext, name)
    part = ext["parts"].get(ident, {})
    lead = primary(ext)
    audio = part.get("audio")
    if part.get("rows"):
        lines = [[[w, a, b] for w, (a, b) in zip(ws, spans)] for ws, spans in part["rows"]]
        words = lead_words(lines, clock["seconds"])
    elif ident == lead:
        words = clock["leadWords"]
        audio = ext["parts"].get("recorded-lead", {}).get("audio")
    elif part.get("role") == "lead-harmony" and part.get("phraseSpansMs"):
        # It sings the lead's own words, so show only the phrases it joins.
        sung = resolve(data, clock, stems, folder, part.get("follows", "lead"))["words"]
        words = [w for w in sung if any(1000*w["start"] < b and a < 1000*w["end"]
                                        for a, b in part["phraseSpansMs"])]
    else:
        raise ValueError(f"No sung part named {name!r}. Choose {', '.join(singable(ext))}")
    charts = data.get("backingHarmonyByLead", {})
    chart = data.get("backingHarmonyMs", []) if ident == lead else charts.get(ident, [])
    audio_path = str(folder / audio) if audio else stems.get("guide") if ident in (lead, "lead") else None
    guide = part.get("guide")
    guide_path = str(folder / guide) if guide else (
        str(Path(audio_path).with_suffix(".guide"))
        if audio_path and Path(audio_path).with_suffix(".guide").is_file() else None
    )
    return dict(id=ident, primary=ident == lead, label=part.get("label", name),
                autoharmony=part.get("autoharmony", True),
                words=words, backingHarmonyMs=chart,
                backing=part.get("backing"), leadPitch=part.get("leadPitch"),
                audio=audio_path, guide=guide_path)


def passages(bars, seconds, words):
    """Bars in which a part sings, split wherever it rests for a complete bar."""
    runs = []
    for word in words:
        a = max(0, math.floor(bar_phase(bars, word["start"]) + 1e-6))
        b = min(len(bars)-1, math.ceil(bar_phase(bars, word["end"]) - 1e-6))
        if runs and a <= runs[-1][1]:
            runs[-1][1] = max(b, runs[-1][1])
            runs[-1][2].append(word)
        elif a < b:
            runs.append([a, b, [word]])
    for a, b, sung in runs:
        yield dict(startBar=a, endBar=b, start=max(0., bars[a]), end=min(seconds, bars[b]),
                   words=[[w["text"], w["start"], w["end"]] for w in sung],
                   lineStarts=[i for i, w in enumerate(sung) if not i or w["line"] != sung[i-1]["line"]])


def together(finished, song, names):
    """One window for these singers, with a line for each. Shared words stay with the first."""
    parts = [finished.part(song["id"], name) for name in names]
    if len({p["id"] for p in parts}) != len(parts):
        raise ValueError(f"{' + '.join(names)} names the same part twice")
    singers, sung, chart = [], [], []
    for part in parts:
        lines = [list(line) for _, line in groupby(part["words"], lambda w: w["line"])]
        rows = [[[w["text"] for w in line], [[round(1000*w["start"]), round(1000*w["end"])] for w in line]]
                for line in lines]
        words = part["words"]
        if singers:
            _, rows = partition_rows(rows, shared_words(sung, rows))
            words = lead_words([[[w, *span] for w, span in zip(*row)] for row in rows], song["seconds"])
        if words:
            singers.append(dict(id=part["id"], label=part["label"], words=words))
        sung = sorted([r for r in sung + rows if r[1]], key=lambda row: row[1][0][0])
        # One mic has one chart, so an earlier singer's targets win where two overlap.
        chart += [[lo, hi, chord] for a, b, chord in part["backingHarmonyMs"]
                  for lo, hi in gaps(a, b, list(chart))]
    if not singers:
        raise ValueError(f"{' + '.join(names)} has no timed lyrics")
    return dict(parts[0], label=" + ".join(p["label"] for p in parts), words=singers[0]["words"], singers=singers,
                backingHarmonyMs=sorted(chart, key=lambda row: row[0]), audio=[p["audio"] for p in parts if p["audio"]],
                guide=[p["guide"] for p in parts if p.get("guide")],
                backing=[p["backing"] for p in parts if p["backing"]])


def gaps(start, end, taken):
    """What is left of a span outside the ones already taken."""
    for a, b, _ in sorted(taken, key=lambda row: row[0]):
        if start < a < end:
            yield start, a
        if a < end and b > start:
            start = max(start, b)
    if start < end:
        yield start, end


def team(singer):
    """The mics of one `sings` line, in the order they are written."""
    return [singer["mic"], *singer.get("partners", ())]


def turns(part, turn, count, modes, bars):
    """One singer's lines, and the times their recorded voice is open. `modes` says from which bar they
    alternate and from which everybody sings. Each change starts over with the first singer."""
    lines = {}
    for word in part["words"]:
        lines.setdefault(word["line"], []).append(word)
    order = sorted(lines.values(), key=lambda line: line[0]["start"])
    edges = [0.]
    for a, b in pairwise(order):
        edges.append(max(edges[-1], (max(w["end"] for w in a) + b[0]["start"]) / 2))
    edges.append(math.inf)
    mine, spans, place, section = [], [], 0, None
    for line, start, end in zip(order, edges, edges[1:]):
        middle = bar_phase(bars, (line[0]["start"] + max(w["end"] for w in line)) / 2)
        now = max(i for i, (bar, _) in enumerate(modes) if not i or bar <= middle + 1e-6)
        if now != section:
            section, place = now, 0
        if modes[now][1] == "unison" or place % count == turn:
            mine += line
            if spans and spans[-1][1] == start:
                start = spans.pop()[0]
            spans.append((start, end))
        place += 1
    if not mine:
        raise ValueError(f"{part['label']} has fewer lines than singers")
    words = sorted(mine, key=lambda w: w["start"])
    return dict(part, words=words, singers=[dict(part["singers"][0], words=words)]), spans


def carried(singer, mic, own, track):
    """Which backing tracks this mic plays from each bar. An empty list is the part's own notes."""
    rows = {0: []} if own else {}
    # A setting for one mic wins over the one they share.
    for bar, only, names in sorted(singer.get("carriers", ()), key=lambda row: row[1] is not None):
        if only in (None, mic):
            rows[bar] = [track(name)["id"] for name in names]
    if 0 not in rows:
        raise ValueError(f"{singer['parts'][0]} needs written notes or a carrier before a vocoder can play it")
    return [[bar, ids] for bar, ids in sorted(rows.items())]


def cast(finished, song, lead_parts, singers, track):
    """Give each mic its own parts. A natural voice gets a lead sheet, a robot gets a carrier."""
    mics = [0]
    guides, score_guides, labels, placed = {}, {}, {}, []
    song["otherLeads"], song["_mix"], song["_turns"] = [], {}, {}

    def take(mic, names, stem):
        part = together(finished, song, names)
        for backing in part["backing"]:
            # The live singer replaces this voice in the accompaniment.
            if "backing" in song["_stems"]:
                raise ValueError("Only one part can be taken out of the backing")
            song["_stems"]["backing"] = backing
        labels[str(mic)] = part["label"]
        if len(part["audio"]) < len(names) and (mic == 0 or len(names) > 1):
            raise ValueError(f"{' + '.join(names)} needs a recorded vocal guide")
        if part["audio"]:
            song["_stems"][stem] = part["audio"][0]
            if mic:
                guides[str(mic)] = stem
        if part.get("guide"):
            gstem = f"{stem}-guide"
            song["_stems"][gstem] = part["guide"][0]
            if mic:
                score_guides[str(mic)] = gstem
        if len(part["audio"]) > 1:
            song["_mix"][stem] = part["audio"]
        return part

    if lead_parts:
        part = take(0, lead_parts, "guide")
        if not part["primary"]:
            song.pop("leadPitch", None)  # It was measured on the lead singer.
        if part.get("leadPitch"):
            song["leadPitch"] = part["leadPitch"]  # Or on this part's own vocal.
        song["autoharmony"] = part["autoharmony"]
        song.update(leadWords=part["words"], leadSingers=part["singers"], backingHarmonyMs=part["backingHarmonyMs"])
    for singer in singers:
        names, stem = singer["parts"], "part-" + "-".join(singer["parts"])
        if singer.get("sound") and singer["sound"] not in SOUNDS:
            raise ValueError(f"Unknown sound {singer['sound']!r}. Choose {', '.join(SOUNDS)}")
        if singer.get("sound") and len(names) > 1:
            raise ValueError("A vocoder plays the notes of one part. Give each part its own mic")
        whole = take(singer["mic"], names, stem)
        if singer.get("notesOptional") and not any(v["id"] == whole["id"] and v["notes"] for v in song["voices"]):
            del singer["sound"]  # The plug-in hears only the singer.
        guide = song["_stems"].get(stem)
        modes = [[0, singer.get("split", "unison")], *singer.get("splits", ())]
        if modes[-1][0] >= len(song["bars"])-1:
            raise ValueError(f"The recording ends before the split changes at bar {modes[-1][0]+1}")
        for turn, mic in enumerate(team(singer)):
            part, own = whole, ""
            labels[str(mic)] = whole["label"]
            if "partners" in singer:
                own = MICS[mic].lower() + "-"
                if guide:
                    guides[str(mic)] = stem
                if f"{stem}-guide" in song["_stems"]:
                    score_guides[str(mic)] = f"{stem}-guide"
            if any(mode == "lines" for _, mode in modes):
                part, spans = turns(whole, turn, len(team(singer)), modes, song["bars"])
                if guide:
                    guides[str(mic)] = f"{stem}-{MICS[mic].lower()}"
                    song["_stems"][guides[str(mic)]] = guide
                    song["_turns"][guides[str(mic)]] = spans
            if not singer.get("sound"):
                mics.append(mic)
                song["otherLeads"].append({k: part[k] for k in ("label", "words", "singers", "backingHarmonyMs")})
                continue
            voice = next((v for v in song["voices"] if v["id"] == part["id"]), None)
            carriers = carried(singer, mic, voice and voice["notes"], track)
            if late := next((bar for bar, _ in carriers if bar >= len(song["bars"])-1), None):
                raise ValueError(f"The recording ends before the carrier changes at bar {late+1}")
            if not voice:
                song["voices"].append(dict(id=part["id"], label=part["label"], notes=[]))
            for section in passages(song["bars"], song["seconds"], part["words"]):
                section.update(id=f"part-{part['id']}-{own}{section['startBar']+1}", label=part["label"])
                song["sections"].append(section)
                # The part's own notes are the carrier. Its words follow the recording.
                placed.append(dict(mic=mic, sourceSong=song["id"], section=section["id"], voice=part["id"],
                                   startBar=section["startBar"], endBar=section["endBar"], repeat=False, rate=1,
                                   mode="singer", instruments=[], voicePreset=singer["sound"], robotVocal=0.,
                                   partLabel=part["label"]))
                placed[-1].update({key: singer[key] for key in ("elide", "elideByBar") if key in singer})
                if singer.get("carriers"):
                    placed[-1].update(carriers=carriers,
                                      instruments=sorted({name for _, ids in carriers for name in ids}))
        if guide and stem not in guides.values():
            del song["_stems"][stem]  # Every singer has a share of it instead.
    return placed, dict(leadMics=mics, partGuides=guides, partScoreGuides=score_guides, micLabels=labels)


def mix_guides(song, output):
    """Test vocals for one window plays everybody who sings in it."""
    for stem, paths in song.pop("_mix", {}).items():
        target = output / (stem + ".flac")
        inputs = [arg for path in paths for arg in ("-i", path)]
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", *inputs, "-filter_complex",
                        f"amix=inputs={len(paths)}:normalize=0", "-c:a", "flac", str(target)], check=True)
        song["_stems"][stem] = str(target)
    for stem, spans in song.pop("_turns", {}).items():
        from audio import decode
        pcm = decode(song["_stems"][stem], 1).astype("f4")
        # Fade over 10 ms in the gap between two singers' lines.
        t = np.arange(len(pcm)) / 48000
        level = np.zeros_like(pcm)
        for a, b in spans:
            lo, hi = (round(min(x, len(pcm)/48000)*48000) for x in (max(0., a-.005), b+.005))
            level[lo:hi] = np.maximum(level[lo:hi], np.clip(np.minimum(t[lo:hi]-a, b-t[lo:hi])/.01+.5, 0, 1))
        target = output / (stem + ".flac")
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "s16le", "-ar", "48000", "-ac", "1", "-i", "-",
                        "-c:a", "flac", str(target)], input=(pcm*level).round().astype("<i2").tobytes(), check=True)
        song["_stems"][stem] = str(target)


def moved(spans, clock, limit):
    """Move [start, end, ...] rows onto the recording clock and drop what falls outside it."""
    scale, offset = clock
    rows = [[max(0, round(a*scale+offset)), min(limit, round(b*scale+offset)), *rest] for a, b, *rest in spans]
    return [row for row in rows if row[0] < row[1]]


def place_audio(source, target, clock, seconds, *, channels=1, tail=None):
    """Put a stem at sample zero of the recording. `tail` continues a copy that ends early."""
    import math
    scale, offset = clock
    if not math.isfinite(scale) or not math.isfinite(offset) or abs(scale-1) > .005:
        raise ValueError("Copies of one master differ by less than half a percent in tempo")
    # Resampling keeps every attack in place. A real correction is under one cent of pitch.
    filters = ["aresample=48000", f"asetrate={round(48000/scale)}", "aresample=48000",
               f"adelay={round(offset)}:all=1" if offset > 0 else f"atrim=start={-offset/1000}",
               "asetpts=PTS-STARTPTS"]
    command = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(source)]
    graph = f"[0:a]{','.join(filters)}"
    if tail:
        ends = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                              "-of", "csv=p=0", str(source)], text=True))
        length = ends*scale + offset/1000
        command += ["-i", str(tail)]
        graph += (f"[copy];[1:a]aresample=48000,atrim=start={max(0.0, length-1)},asetpts=PTS-STARTPTS[tail];"
                  "[copy][tail]acrossfade=d=1")
    draft = target.with_suffix(".next.wv")
    try:
        subprocess.run([*command, "-filter_complex", f"{graph},apad,atrim=end={seconds}",
                        "-ac", str(channels), "-c:a", "wavpack", str(draft)], check=True)
        draft.replace(target)
    finally:
        draft.unlink(missing_ok=True)


def write_reviewed(recordings, name, parts, clock=(1, 0)):
    """Save parts measured on another copy of the same master.

    `clock` is (scale, offset in ms) from the older copy to this recording.
    """
    recording = Path(recordings) / name
    source = json.loads((recording / "source.json").read_bytes())
    bpm = json.loads((recording / "analysis.json").read_bytes())["bpm"]
    seconds, limit = source["seconds"], round(source["seconds"]*1000)
    target = reviewed_path(recordings, name)
    target.parent.mkdir(parents=True, exist_ok=True)
    result = {}
    for ident, part in parts.items():
        part = dict(part)
        for field in ("intervalsMs", "phraseSpansMs"):
            if field in part:
                part[field] = moved(part[field], clock, limit)
        if "rows" in part:
            rows = []
            for words, spans in part["rows"]:
                kept = [(w, s) for w, span in zip(words, spans, strict=True) for s in moved([span], clock, limit)]
                if kept:
                    rows.append([[w for w, _ in kept], [s for _, s in kept]])
            check_rows(rows, seconds)
            part["rows"] = rows
        if notes := part.pop("notesMs", None):
            part["midi"] = ident + ".mid"
            write_parts(target.with_name(part["midi"]), part.get("label", ident),
                        [(part.get("label", ident), 52, 64, moved(notes, clock, limit))], seconds, bpm)
        if "audio" in part:
            stem = target.with_name(ident + ".wv")
            place_audio(part["audio"], stem, clock, seconds)
            part["audio"] = stem.name
        if "backing" in part:
            # Cut from the master itself, so it has its own constant offset.
            older, offset = part["backing"]
            stem = target.with_name(ident + "-backing.wv")
            place_audio(older, stem, (1, offset), seconds, channels=2, tail=recording / "backing.wv")
            part["backing"] = stem.name
        result[ident] = part
    save(target, dict(sha256=source["sha256"], parts=result))
    return target
