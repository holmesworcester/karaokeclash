"""Discover, parse, audio-verify, and audit sheet music & chord charts during song ingest."""

from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET
import zipfile

import mido
import numpy as np

from audio import DATA
import chord_corpora
from import_queue import read, save
from midi_reference import align, chroma, evidence, fitted, read_parts
from performance_midi import write_parts

NOTE_TO_PC = {
    "C": 0, "B#": 0, "C#": 1, "DB": 1, "D": 2, "D#": 3, "EB": 3, "E": 4, "FB": 4,
    "F": 5, "E#": 5, "F#": 6, "GB": 6, "G": 7, "G#": 8, "AB": 8, "A": 9, "A#": 10,
    "BB": 10, "B": 11, "CB": 11,
}
PC_TO_NAME = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

CHORD_INTERVALS = {
    "": (0, 4, 7),
    "maj": (0, 4, 7),
    "major": (0, 4, 7),
    "m": (0, 3, 7),
    "min": (0, 3, 7),
    "minor": (0, 3, 7),
    "dim": (0, 3, 6),
    "diminished": (0, 3, 6),
    "aug": (0, 4, 8),
    "augmented": (0, 4, 8),
    "5": (0, 7),
    "power": (0, 7),
    "sus2": (0, 2, 7),
    "suspended-second": (0, 2, 7),
    "sus4": (0, 5, 7),
    "sus": (0, 5, 7),
    "suspended-fourth": (0, 5, 7),
    "6": (0, 4, 7, 9),
    "major-sixth": (0, 4, 7, 9),
    "m6": (0, 3, 7, 9),
    "minor-sixth": (0, 3, 7, 9),
    "7": (0, 4, 7, 10),
    "dominant": (0, 4, 7, 10),
    "maj7": (0, 4, 7, 11),
    "major-seventh": (0, 4, 7, 11),
    "m7": (0, 3, 7, 10),
    "minor-seventh": (0, 3, 7, 10),
    "dim7": (0, 3, 6, 9),
    "diminished-seventh": (0, 3, 6, 9),
    "m7b5": (0, 3, 6, 10),
    "half-diminished": (0, 3, 6, 10),
    "add9": (0, 2, 4, 7),
    "9": (0, 2, 4, 7, 10),
    "dominant-ninth": (0, 2, 4, 7, 10),
    "maj9": (0, 2, 4, 7, 11),
    "major-ninth": (0, 2, 4, 7, 11),
    "m9": (0, 2, 3, 7, 10),
    "minor-ninth": (0, 2, 3, 7, 10),
    "7sus4": (0, 5, 7, 10),
}

SHEET_SUFFIXES = (".mxl", ".musicxml", ".xml", ".mid", ".midi", ".chords.json", ".chords.txt", ".cho", ".chordpro")
MAJOR_STEPS = (0, 2, 4, 5, 7, 9, 11)
MINOR_STEPS = (0, 2, 3, 5, 7, 8, 10)
HARMONIC_MINOR_STEPS = (0, 2, 3, 5, 7, 8, 10, 11)
MIN_SHEET_CHROMA_CORR = 0.42
MIN_CHORD_CORR = 0.62
MIN_CHORD_BAR_HIT = 0.45
MIN_CHORD_BAR_FRAC = 0.75


def norm_key(text):
    return " ".join(re.findall(r"[a-z0-9]+", (text or "").casefold()))


def key_scale_pcs(key_label):
    """Return allowed pitch classes (including harmonic-minor leading tone for minor keys)."""
    if not key_label or not isinstance(key_label, str):
        return None
    m = re.match(r"^\s*([A-Ga-g][#b]?)\s*(maj|major|min|minor|m)?\b", key_label.strip())
    if not m:
        return None
    root = NOTE_TO_PC.get(m.group(1).upper())
    if root is None:
        return None
    qual = (m.group(2) or "major").lower()
    steps = HARMONIC_MINOR_STEPS if qual in ("m", "min", "minor") else MAJOR_STEPS
    return {(root + s) % 12 for s in steps}


def parse_chord_symbol(symbol):
    """Parse a chord symbol like 'F#m7', 'Bb/D', 'Dsus2', 'Fmaj7' -> (root_pc, bass_pc, pcs_tuple)."""
    text = (symbol or "").strip()
    if not text or text.upper() in ("N", "N.C.", "NC", "REST", "-"):
        return None
    base, _, slash = text.partition("/")
    m = re.match(r"^([A-Ga-g])([#b♯♭]?)(.*)$", base.strip())
    if not m:
        return None
    acc = m.group(2).replace("♯", "#").replace("♭", "b")
    root = NOTE_TO_PC.get((m.group(1) + acc).upper())
    if root is None:
        return None
    qual = m.group(3).strip().replace("Δ", "maj7").replace("°", "dim").replace("+", "aug")
    intervals = CHORD_INTERVALS.get(qual) or CHORD_INTERVALS.get(qual.lower())
    if intervals is None:
        if qual.lower().startswith("maj7"):
            intervals = CHORD_INTERVALS["maj7"]
        elif qual.lower().startswith("m7"):
            intervals = CHORD_INTERVALS["m7"]
        elif qual.lower().startswith("m") and not qual.lower().startswith("maj"):
            intervals = CHORD_INTERVALS["m"]
        elif "7" in qual:
            intervals = CHORD_INTERVALS["7"]
        else:
            intervals = CHORD_INTERVALS[""]
    bass = root
    if slash.strip():
        sm = re.match(r"^([A-Ga-g])([#b♯♭]?)", slash.strip())
        if sm:
            sacc = sm.group(2).replace("♯", "#").replace("♭", "b")
            bass = NOTE_TO_PC.get((sm.group(1) + sacc).upper(), root)
    pcs = tuple(sorted({(root + iv) % 12 for iv in intervals} | {bass}))
    return root, bass, pcs


def voice_chord(root_pc, bass_pc, pcs, *, bass_oct=2, mid_oct=4):
    """Build a balanced, clash-free keyboard voicing (bass octave + mid-register triad/7th)."""
    bass_midi = (bass_oct + 1) * 12 + bass_pc
    if bass_midi < 34:
        bass_midi += 12
    upper = []
    base = (mid_oct + 1) * 12
    for pc in pcs:
        note = base + pc
        if note < 52:
            note += 12
        elif note > 68:
            note -= 12
        upper.append(note)
    notes = sorted({bass_midi, bass_midi + 12, *upper})
    # Drop any accidental adjacent-semitone rub in close upper cluster while keeping bass
    cleaned = [notes[0]]
    for n in notes[1:]:
        if any(abs(n - prev) == 1 for prev in cleaned):
            continue
        cleaned.append(n)
    return cleaned


def _strip_ns(tag):
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _read_musicxml_root(path):
    path = Path(path)
    if path.suffix.lower() == ".mxl":
        with zipfile.ZipFile(path) as zf:
            target = None
            if "META-INF/container.xml" in zf.namelist():
                croot = ET.fromstring(zf.read("META-INF/container.xml"))
                for elem in croot.iter():
                    if _strip_ns(elem.tag) == "rootfile" and elem.attrib.get("full-path"):
                        target = elem.attrib["full-path"]
                        break
            if not target:
                xmls = [n for n in zf.namelist() if n.lower().endswith((".musicxml", ".xml")) and not n.startswith("META-INF/")]
                if not xmls:
                    raise ValueError(f"No MusicXML document inside {path.name}")
                target = xmls[0]
            return ET.fromstring(zf.read(target))
    return ET.parse(path).getroot()


def parse_musicxml(path):
    """Parse MusicXML (.xml/.musicxml/.mxl) into midi_reference-compatible parts and chord symbols."""
    root = _read_musicxml_root(path)
    part_names = {}
    part_programs = {}
    for elem in root.iter():
        if _strip_ns(elem.tag) == "score-part":
            pid = elem.attrib.get("id", "")
            for child in elem:
                ct = _strip_ns(child.tag)
                if ct == "part-name" and child.text:
                    part_names[pid] = child.text.strip()
                elif ct == "midi-instrument":
                    for sub in child:
                        if _strip_ns(sub.tag) == "midi-program" and sub.text and sub.text.strip().isdigit():
                            part_programs[pid] = max(0, int(sub.text.strip()) - 1)

    parts = []
    chords = []
    global_tempo = 120.0
    for idx, part_elem in enumerate(c for c in root if _strip_ns(c.tag) == "part"):
        pid = part_elem.attrib.get("id", f"P{idx + 1}")
        name = part_names.get(pid, pid)
        program = part_programs.get(pid, 0)
        divisions = 1
        tempo = global_tempo
        cursor = 0.0
        last_onset = 0.0
        notes = []
        tied = {}
        is_drum = False
        for m_idx, measure in enumerate(c for c in part_elem if _strip_ns(c.tag) == "measure"):
            measure_start = cursor
            for child in measure:
                tag = _strip_ns(child.tag)
                if tag == "attributes":
                    for sub in child:
                        if _strip_ns(sub.tag) == "divisions" and sub.text:
                            divisions = max(1, int(float(sub.text.strip())))
                elif tag == "direction":
                    for sub in child.iter():
                        if _strip_ns(sub.tag) == "sound" and "tempo" in sub.attrib:
                            try:
                                tempo = max(30.0, min(300.0, float(sub.attrib["tempo"])))
                                if idx == 0 and m_idx == 0:
                                    global_tempo = tempo
                            except ValueError:
                                pass
                elif tag == "sound" and "tempo" in child.attrib:
                    try:
                        tempo = max(30.0, min(300.0, float(child.attrib["tempo"])))
                    except ValueError:
                        pass
                elif tag == "backup":
                    dur_el = next((s for s in child if _strip_ns(s.tag) == "duration"), None)
                    if dur_el is not None and dur_el.text:
                        cursor = max(measure_start, cursor - float(dur_el.text) / divisions * (60.0 / tempo))
                elif tag == "forward":
                    dur_el = next((s for s in child if _strip_ns(s.tag) == "duration"), None)
                    if dur_el is not None and dur_el.text:
                        cursor += float(dur_el.text) / divisions * (60.0 / tempo)
                elif tag == "harmony":
                    root_step, root_alter, kind_txt, bass_step, bass_alter = None, 0, "", None, 0
                    for sub in child:
                        st = _strip_ns(sub.tag)
                        if st == "root":
                            for rsub in sub:
                                rt = _strip_ns(rsub.tag)
                                if rt == "root-step" and rsub.text:
                                    root_step = rsub.text.strip().upper()
                                elif rt == "root-alter" and rsub.text:
                                    root_alter = int(float(rsub.text.strip()))
                        elif st == "kind" and sub.text:
                            kind_txt = sub.text.strip().lower()
                        elif st == "bass":
                            for bsub in sub:
                                bt = _strip_ns(bsub.tag)
                                if bt == "bass-step" and bsub.text:
                                    bass_step = bsub.text.strip().upper()
                                elif bt == "bass-alter" and bsub.text:
                                    bass_alter = int(float(bsub.text.strip()))
                    if root_step and root_step in NOTE_TO_PC:
                        rpc = (NOTE_TO_PC[root_step] + root_alter) % 12
                        acc_name = PC_TO_NAME[rpc]
                        intervals = CHORD_INTERVALS.get(kind_txt, CHORD_INTERVALS[""])
                        bpc = (NOTE_TO_PC[bass_step] + bass_alter) % 12 if bass_step in NOTE_TO_PC else rpc
                        sym = acc_name + ("" if kind_txt in ("", "major") else ("m" if kind_txt == "minor" else kind_txt))
                        if bpc != rpc:
                            sym += "/" + PC_TO_NAME[bpc]
                        chords.append(dict(
                            measure=m_idx + 1,
                            time=round(cursor, 4),
                            symbol=sym,
                            root=rpc,
                            bass=bpc,
                            pcs=sorted({(rpc + iv) % 12 for iv in intervals} | {bpc}),
                        ))
                elif tag == "note":
                    is_rest = any(_strip_ns(s.tag) == "rest" for s in child)
                    is_chord = any(_strip_ns(s.tag) == "chord" for s in child)
                    is_grace = any(_strip_ns(s.tag) == "grace" for s in child)
                    if any(_strip_ns(s.tag) == "unpitched" for s in child):
                        is_drum = True
                    dur_el = next((s for s in child if _strip_ns(s.tag) == "duration"), None)
                    dur_sec = 0.0 if (is_grace or dur_el is None or not dur_el.text) else (
                        float(dur_el.text) / divisions * (60.0 / tempo)
                    )
                    onset = last_onset if is_chord else cursor
                    if not is_chord:
                        last_onset = onset
                        cursor += dur_sec
                    if is_rest or is_drum or dur_sec <= 0:
                        continue
                    pitch_el = next((s for s in child if _strip_ns(s.tag) == "pitch"), None)
                    if pitch_el is None:
                        continue
                    step, alter, octave = None, 0, 4
                    for psub in pitch_el:
                        pt = _strip_ns(psub.tag)
                        if pt == "step" and psub.text:
                            step = psub.text.strip().upper()
                        elif pt == "alter" and psub.text:
                            alter = int(float(psub.text.strip()))
                        elif pt == "octave" and psub.text:
                            octave = int(float(psub.text.strip()))
                    if step not in NOTE_TO_PC:
                        continue
                    midi_note = (octave + 1) * 12 + NOTE_TO_PC[step] + alter
                    if not 0 <= midi_note < 128:
                        continue
                    tie_types = {s.attrib.get("type") for s in child if _strip_ns(s.tag) == "tie"}
                    if "stop" in tie_types and midi_note in tied:
                        prev_idx = tied.pop(midi_note)
                        notes[prev_idx][1] = max(notes[prev_idx][1], onset + dur_sec)
                        if "start" in tie_types:
                            tied[midi_note] = prev_idx
                    else:
                        notes.append([onset, onset + dur_sec, midi_note, 90])
                        if "start" in tie_types:
                            tied[midi_note] = len(notes) - 1
        if notes and not is_drum:
            parts.append(dict(
                name=name,
                channel=idx if idx < 9 else idx + 1,
                program=program,
                pan=64,
                notes=sorted(notes),
            ))
    return dict(parts=parts, chords=chords)


def parse_chord_sheet(path):
    """Parse .chords.json, .chords.txt, .cho, or .chordpro into ordered chord entries."""
    path = Path(path)
    if path.name.endswith(".chords.json"):
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
        entries = raw.get("chords", raw) if isinstance(raw, dict) else raw
        parsed = []
        for idx, item in enumerate(entries):
            sym = item if isinstance(item, str) else item.get("chord") or item.get("symbol") or ""
            ch = parse_chord_symbol(sym)
            if not ch:
                continue
            bar = item.get("bar", idx + 1) if isinstance(item, dict) else idx + 1
            parsed.append(dict(bar=int(bar), symbol=sym.strip(), root=ch[0], bass=ch[1], pcs=list(ch[2])))
        return parsed

    text = path.read_text(encoding="utf-8-sig")
    # Support ChordPro inline brackets: [Cm] Holding on your [Ab] rope
    bracketed = re.findall(r"\[([A-G][#b♯♭]?[a-zA-Z0-9/+°Δ]*)\]", text)
    tokens = bracketed
    if not tokens:
        # Support bar-separated lines: | F | C | Dm | Dm |
        for line in text.splitlines():
            clean = line.strip()
            if not clean or clean.startswith(("#", "//", "{", "[")):
                continue
            for tok in re.split(r"[\s|]+", clean):
                if parse_chord_symbol(tok):
                    tokens.append(tok)
    parsed = []
    for idx, sym in enumerate(tokens):
        ch = parse_chord_symbol(sym)
        if ch:
            parsed.append(dict(bar=idx + 1, symbol=sym, root=ch[0], bass=ch[1], pcs=list(ch[2])))
    return parsed


def sheet_music_shelf():
    env_dir = os.environ.get("KARAOKE_SHEET_MUSIC_DIR")
    if env_dir:
        return Path(env_dir)
    return DATA / "private/sheet-music"


def _matching_sidecar(original):
    if not original:
        return None
    original = Path(original)
    for suffix in SHEET_SUFFIXES:
        candidate = original.with_name(original.stem + suffix)
        if candidate.is_file():
            return candidate
    return None


def _matching_shelf_file(title, artist):
    shelf = sheet_music_shelf()
    if not shelf.is_dir():
        return None
    t_key, a_key = norm_key(title), norm_key(artist)
    if not t_key:
        return None
    wanted = {t_key}
    if a_key:
        wanted.update({f"{a_key} {t_key}", f"{t_key} {a_key}"})
    matches = []
    for path in sorted(shelf.iterdir()):
        if not path.is_file():
            continue
        lname = path.name.lower()
        matched_suffix = next((s for s in SHEET_SUFFIXES if lname.endswith(s)), None)
        if not matched_suffix:
            continue
        stem = norm_key(path.name[: -len(matched_suffix)])
        if stem in wanted:
            matches.append((SHEET_SUFFIXES.index(matched_suffix), path))
    if not matches:
        return None
    matches.sort()
    return matches[0][1]


def _is_offline():
    return bool(
        os.environ.get("KARAOKE_SHEET_MUSIC_OFFLINE", "").strip()
        or os.environ.get("KARAOKE_LYRICS_OFFLINE", "").strip()
    )


def lookup_songsterr_metadata(title, artist, *, timeout=10):
    """Query Songsterr's public REST API for verified canonical instrumentation & chord availability."""
    if not title or _is_offline():
        return None
    query = f"{artist} {title}".strip() if artist else title.strip()
    url = "https://www.songsterr.com/api/songs?" + urlencode({"pattern": query})
    req = Request(url, headers={"User-Agent": "KaraokePlayground4/1"})
    try:
        with urlopen(req, timeout=timeout) as resp:
            results = json.loads(resp.read().decode("utf-8", "replace"))
    except (URLError, TimeoutError, OSError, json.JSONDecodeError):
        return None
    if not isinstance(results, list):
        return None
    t_key, a_key = norm_key(title), norm_key(artist)
    chosen = None
    for item in results:
        if not isinstance(item, dict):
            continue
        it_title = norm_key(item.get("title", ""))
        it_artist = norm_key(item.get("artist", ""))
        title_ok = it_title == t_key or (t_key and t_key in it_title and len(it_title) <= len(t_key) + 12)
        artist_ok = (not a_key) or (it_artist == a_key) or (a_key in it_artist) or (it_artist in a_key)
        if title_ok and artist_ok:
            chosen = item
            break
    if not chosen or not chosen.get("songId"):
        return None
    song_id = int(chosen["songId"])
    meta = None
    try:
        mreq = Request(f"https://www.songsterr.com/api/meta/{song_id}", headers={"User-Agent": "KaraokePlayground4/1"})
        with urlopen(mreq, timeout=timeout) as resp:
            meta = json.loads(resp.read().decode("utf-8", "replace"))
    except (URLError, TimeoutError, OSError, json.JSONDecodeError):
        meta = chosen
    tracks = []
    for tr in (meta.get("tracks") or chosen.get("tracks") or []):
        if isinstance(tr, dict):
            tracks.append(dict(
                name=tr.get("name", ""),
                instrument=tr.get("instrument", ""),
                instrumentId=tr.get("instrumentId"),
                isVocalTrack=bool(tr.get("isVocalTrack")),
            ))
    return dict(
        provider="songsterr",
        songId=song_id,
        title=meta.get("title") or chosen.get("title") or title,
        artist=meta.get("artist") or chosen.get("artist") or artist,
        hasChords=bool(meta.get("hasChords", chosen.get("hasChords"))),
        aiGenerated=bool(meta.get("aiGenerated", False)),
        url=f"https://www.songsterr.com/a/wsa/song-s{song_id}",
        tracks=tracks,
    )


def score_chroma_correlation(notes, ev_arr):
    """Mean cosine similarity between note pitch-classes and backing audio chroma."""
    if not notes or len(ev_arr) == 0:
        return 0.0
    bg = chroma(ev_arr)
    T = len(bg)
    roll = np.zeros((T, 12), np.float32)
    for a, b, m in notes:
        i0 = max(0, int(round(a / 0.05)))
        i1 = min(T, max(i0 + 1, int(round(b / 0.05))))
        if i0 < T:
            roll[i0:i1, int(m) % 12] = 1.0
    mask = roll.sum(axis=1) > 0
    if not mask.any():
        return 0.0
    rn = roll[mask] / (np.linalg.norm(roll[mask], axis=1, keepdims=True) + 1e-7)
    bn = bg[mask] / (np.linalg.norm(bg[mask], axis=1, keepdims=True) + 1e-7)
    return float((rn * bn).sum(axis=1).mean())


def notes_to_score_json(notes, duration):
    """Convert (start_s, end_s, midi) triples to Karaoke/Scores {"duration", "events"} JSON."""
    pts = []
    for a, b, m in notes:
        a = max(0.0, float(a))
        b = min(float(duration), float(b))
        if b - a < 0.015:
            continue
        pts.append((round(a, 6), 1, int(m)))
        pts.append((round(b, 6), -1, int(m)))
    pts.sort(key=lambda x: (x[0], x[1], x[2]))
    active = Counter()
    events = []
    i = 0
    while i < len(pts):
        t = pts[i][0]
        while i < len(pts) and pts[i][0] == t:
            _, delta, m = pts[i]
            active[m] += delta
            if active[m] <= 0:
                active.pop(m, None)
            i += 1
        state = sorted(active.keys())
        if not events or events[-1][1] != state:
            events.append([round(t, 6), state])
    return dict(duration=round(float(duration), 6), events=events)


def audit_track_notes(notes, *, allowed_pcs=None):
    """Measure polyphonic minor-2nd crunches, wide high outliers, and out-of-scale ratio."""
    if not notes:
        return dict(noteCount=0, polyCount=0, minorSecondCount=0, minorSecondRatio=0.0,
                    outlierCount=0, outOfScaleRatio=0.0, needsReview=False)
    ordered = sorted(notes)
    groups, cur = [], [ordered[0]]
    for nt in ordered[1:]:
        if nt[0] - cur[0][0] <= 0.04:
            cur.append(nt)
        else:
            groups.append(cur)
            cur = [nt]
    groups.append(cur)
    poly = [g for g in groups if len({x[2] for x in g}) >= 2]
    med = sorted(x[2] for x in ordered)[len(ordered) // 2]
    m2, outl = 0, 0
    for g in poly:
        ps = sorted({x[2] for x in g})
        if any((ps[j] - ps[i]) in (1, 13) for i in range(len(ps)) for j in range(i + 1, len(ps))):
            m2 += 1
        if ps[-1] - ps[0] >= 28 and ps[-1] - med >= 18:
            outl += 1
    out_ratio = 0.0
    if allowed_pcs:
        out_ratio = sum(1 for _, _, m in ordered if (m % 12) not in allowed_pcs) / len(ordered)
    m2_ratio = m2 / max(1, len(poly))
    needs_review = (m2 >= 6 and m2_ratio >= 0.05) or outl >= 8 or (allowed_pcs is not None and out_ratio >= 0.12)
    return dict(
        noteCount=len(ordered),
        polyCount=len(poly),
        minorSecondCount=m2,
        minorSecondRatio=round(m2_ratio, 4),
        outlierCount=outl,
        outOfScaleRatio=round(out_ratio, 4),
        needsReview=needs_review,
    )


def clean_midi_track_with_audio(notes, ev_arr, *, allowed_pcs=None, max_pitch=84, min_pitch=28):
    """Strip unsupported chromatic crunches and high octave-scream outliers using audio evidence."""
    T = len(ev_arr)

    def strength(a, b, m):
        if T == 0:
            return 1.35 if (allowed_pcs is None or (m % 12) in allowed_pcs) else 0.45
        i0 = max(0, int(round(a / 0.05)))
        i1 = min(T, max(i0 + 1, int(round(b / 0.05))))
        if i0 >= T:
            return 0.0
        base = float(ev_arr[i0:i1, m].mean()) if 0 <= m < 128 else 0.0
        pc_e = float(ev_arr[i0:i1, (m % 12) :: 12].max(axis=1).mean())
        bonus = 1.35 if (allowed_pcs is None or (m % 12) in allowed_pcs) else 0.45
        return (base + 0.35 * pc_e) * bonus

    kept = []
    for a, b, m in sorted(notes):
        if m < min_pitch or m > max_pitch:
            continue
        if allowed_pcs is not None and (m % 12) not in allowed_pcs and strength(a, b, m) < 1.5:
            continue
        kept.append([float(a), float(b), int(m)])

    resolved = []
    for cur in kept:
        a, b, m = cur
        s_cur = strength(a, b, m)
        drop_cur = False
        for prev in reversed(resolved):
            if prev[1] <= a + 0.001:
                continue
            if abs(m - prev[2]) in (1, 13):
                overlap = prev[1] - a
                if a - prev[0] >= 0.06 and overlap <= 0.12:
                    prev[1] = max(prev[0] + 0.02, a - 0.005)
                elif s_cur > strength(prev[0], prev[1], prev[2]):
                    prev[1] = prev[0]
                else:
                    drop_cur = True
                    break
        if not drop_cur:
            resolved.append(cur)

    resolved = [tuple(x) for x in resolved if x[1] - x[0] >= 0.02]
    resolved.sort()
    final = []
    i = 0
    while i < len(resolved):
        j = i + 1
        while j < len(resolved) and resolved[j][0] - resolved[i][0] <= 0.04:
            j += 1
        cluster = sorted(resolved[i:j], key=lambda x: strength(*x), reverse=True)
        chosen = []
        for nt in cluster:
            if any(abs(nt[2] - c[2]) in (1, 13) for c in chosen):
                continue
            chosen.append(nt)
        final.extend(sorted(chosen))
        i = j
    return sorted(final)


def align_chord_sheet(chord_entries, ev_arr, downbeats, duration):
    """Test all 12 transpositions of bar chords against backing chroma and build verified voicings."""
    if not chord_entries or len(downbeats) < 2 or len(ev_arr) == 0:
        return None
    bg = chroma(ev_arr)
    T = len(bg)
    best = (-1.0, 0, [], 0.0)
    n_bars = len(downbeats) - 1
    for trans in range(-5, 7):
        scores = []
        notes = []
        for idx, entry in enumerate(chord_entries):
            bar_idx = entry.get("bar", idx + 1) - 1
            if not 0 <= bar_idx < n_bars:
                continue
            t0, t1 = float(downbeats[bar_idx]), float(downbeats[bar_idx + 1])
            i0, i1 = max(0, int(round(t0 / 0.05))), min(T, int(round(t1 / 0.05)))
            if i1 <= i0:
                continue
            pcs = [(p + trans) % 12 for p in entry["pcs"]]
            tmpl = np.zeros(12, np.float32)
            for p in pcs:
                tmpl[p] = 1.0
            tmpl /= np.linalg.norm(tmpl) + 1e-7
            bar_c = bg[i0:i1].mean(axis=0)
            bar_n = np.linalg.norm(bar_c)
            if bar_n > 1e-5:
                scores.append(float(tmpl @ (bar_c / bar_n)))
            voicing = voice_chord((entry["root"] + trans) % 12, (entry["bass"] + trans) % 12, pcs)
            for m in voicing:
                notes.append((t0, max(t0 + 0.05, t1 - 0.02), m))
        mean_sc = float(np.mean(scores)) if scores else 0.0
        hit_frac = sum(1 for s in scores if s >= MIN_CHORD_BAR_HIT) / max(1, len(scores))
        if mean_sc > best[0]:
            best = (mean_sc, trans, notes, hit_frac)
    corr, trans, notes, hit_frac = best
    if corr < MIN_CHORD_CORR or hit_frac < MIN_CHORD_BAR_FRAC or not notes:
        return dict(accepted=False, chromaCorrelation=round(corr, 3), barAgreement=round(hit_frac, 3), transpose=int(trans))
    return dict(
        accepted=True,
        chromaCorrelation=round(corr, 3),
        barAgreement=round(hit_frac, 3),
        transpose=int(trans),
        score=notes_to_score_json(notes, duration),
    )


def _safe_evidence(path):
    """Compute backing pitch evidence, returning empty frames cleanly if audio cannot be decoded."""
    if not path:
        return np.zeros((0, 128), np.float32)
    p = Path(path)
    if not p.is_file() or p.stat().st_size == 0:
        return np.zeros((0, 128), np.float32)
    try:
        return evidence(p)
    except (subprocess.CalledProcessError, OSError, ValueError):
        return np.zeros((0, 128), np.float32)


def ingest_sheet_music(
    job,
    backing_audio,
    title,
    artist,
    seconds,
    downbeats,
    midi_path,
    *,
    key_label=None,
    original=None,
    bass_audio=None,
    stage=None,
):
    """Look up sheet music (sidecar -> local shelf -> public metadata), verify vs audio, and audit Dettato MIDI."""
    job = Path(job)
    report_path = job / "sheet-music.json"
    if report_path.is_file():
        return read(report_path)

    if stage:
        stage("Checking sheet music and auditing harmonic accuracy against backing audio")

    ev_bg = _safe_evidence(backing_audio)
    ev_bass = _safe_evidence(bass_audio) if bass_audio else ev_bg
    if len(ev_bass) == 0:
        ev_bass = ev_bg
    allowed_pcs = key_scale_pcs(key_label)

    report = dict(
        source=None,
        status="not-found",
        verified=False,
        chromaCorrelation=None,
        alignedMidi=None,
        chordScore=None,
        corpusMatch=None,
        onlineReference=None,
        harmonyAudit={},
        cleanedScores={},
    )

    # 1. Local sidecar or local sheet-music shelf lookup
    local_sheet = _matching_sidecar(original) or _matching_shelf_file(title, artist)
    if local_sheet is not None:
        report["source"] = str(local_sheet)
        lname = local_sheet.name.lower()
        try:
            if lname.endswith((".mxl", ".musicxml", ".xml")):
                parsed = parse_musicxml(local_sheet)
                parts = parsed["parts"]
                if parts and len(ev_bg) > 0:
                    mapping = align(parts, ev_bg, ev_bass)
                    aligned_parts = fitted(parts, mapping, seconds)
                    all_notes = [(a / 1000.0, b / 1000.0, k) for p in aligned_parts for a, b, k, _ in p["notes"]]
                    corr = score_chroma_correlation(all_notes, ev_bg)
                    report["chromaCorrelation"] = round(corr, 3)
                    report["transpose"] = int(mapping["transpose"])
                    if corr >= MIN_SHEET_CHROMA_CORR and aligned_parts:
                        out_mid = job / "sheet-music-aligned.mid"
                        bpm = float(240.0 / np.median(np.diff(downbeats))) if len(downbeats) >= 2 else 120.0
                        write_parts(
                            out_mid,
                            title or "sheet-music",
                            [(p["name"], p["program"], p["pan"], p["notes"]) for p in aligned_parts],
                            seconds,
                            bpm,
                        )
                        report.update(status="aligned-musicxml", verified=True, alignedMidi=out_mid.name)
                    else:
                        report["status"] = "rejected-low-audio-match"
                elif parsed["chords"] and len(ev_bg) > 0:
                    chord_entries = [
                        dict(bar=c["measure"], symbol=c["symbol"], root=c["root"], bass=c["bass"], pcs=c["pcs"])
                        for c in parsed["chords"]
                    ]
                    res = align_chord_sheet(chord_entries, ev_bg, downbeats, seconds)
                    if res and res["accepted"]:
                        out_score = job / "sheet-music-chords.json"
                        save(out_score, res["score"])
                        report.update(
                            status="aligned-chords",
                            verified=True,
                            chromaCorrelation=res["chromaCorrelation"],
                            transpose=res["transpose"],
                            chordScore=out_score.name,
                        )
                    elif res:
                        report.update(status="rejected-low-audio-match", chromaCorrelation=res["chromaCorrelation"])
            elif lname.endswith((".mid", ".midi")):
                parts = [p for p in read_parts(local_sheet) if p["channel"] != 9 and p["program"] < 112 and p["notes"]]
                if parts and len(ev_bg) > 0:
                    mapping = align(parts, ev_bg, ev_bass)
                    aligned_parts = fitted(parts, mapping, seconds)
                    all_notes = [(a / 1000.0, b / 1000.0, k) for p in aligned_parts for a, b, k, _ in p["notes"]]
                    corr = score_chroma_correlation(all_notes, ev_bg)
                    report["chromaCorrelation"] = round(corr, 3)
                    report["transpose"] = int(mapping["transpose"])
                    if corr >= MIN_SHEET_CHROMA_CORR and aligned_parts:
                        out_mid = job / "sheet-music-aligned.mid"
                        bpm = float(240.0 / np.median(np.diff(downbeats))) if len(downbeats) >= 2 else 120.0
                        write_parts(
                            out_mid,
                            title or "sheet-music",
                            [(p["name"], p["program"], p["pan"], p["notes"]) for p in aligned_parts],
                            seconds,
                            bpm,
                        )
                        report.update(status="aligned-midi", verified=True, alignedMidi=out_mid.name)
                    else:
                        report["status"] = "rejected-low-audio-match"
            else:
                entries = parse_chord_sheet(local_sheet)
                res = align_chord_sheet(entries, ev_bg, downbeats, seconds)
                if res and res["accepted"]:
                    out_score = job / "sheet-music-chords.json"
                    save(out_score, res["score"])
                    report.update(
                        status="aligned-chords",
                        verified=True,
                        chromaCorrelation=res["chromaCorrelation"],
                        transpose=res["transpose"],
                        chordScore=out_score.name,
                    )
                elif res:
                    report.update(status="rejected-low-audio-match", chromaCorrelation=res["chromaCorrelation"])
        except Exception as error:
            report["status"] = f"parse-error: {error}"

    # 2. Offline pop/rock chord corpora lookup (ChoCo v1.0.0 + Hooktheory SQLite index on /mnt/storage)
    if not report["verified"] and title:
        try:
            corpus_res = chord_corpora.lookup_and_verify(
                title, artist, ev_bg, ev_bass, downbeats, seconds
            )
            if corpus_res:
                score_obj = corpus_res.pop("score", None)
                report["corpusMatch"] = corpus_res
                if corpus_res.get("accepted"):
                    report["source"] = f"{corpus_res['corpus']}:{corpus_res['dataset']} ({corpus_res['id']})"
                    report["verified"] = True
                    report["status"] = f"aligned-corpus-{corpus_res['mode']}"
                    report["chromaCorrelation"] = corpus_res["chromaCorrelation"]
                    report["transpose"] = corpus_res["transpose"]
                    if score_obj:
                        out_score = job / "sheet-music-chords.json"
                        save(out_score, score_obj)
                        report["chordScore"] = out_score.name
                    # Enrich allowed pitch classes with verified chord tones from the corpus
                    if corpus_res.get("verifiedChordVocab"):
                        vocab_pcs = {p for pcs in corpus_res["verifiedChordVocab"].values() for p in pcs}
                        allowed_pcs = (allowed_pcs or set()) | vocab_pcs
                elif report["status"] == "not-found":
                    report["status"] = "corpus-rejected-low-audio-match"
                    report["chromaCorrelation"] = corpus_res.get("chromaCorrelation")
        except Exception as error:
            report["corpusError"] = str(error)

    # 3. Public online sheet-music reference lookup (Songsterr REST metadata — graceful offline skip)
    online = lookup_songsterr_metadata(title, artist)
    if online:
        report["onlineReference"] = online
        if report["status"] == "not-found":
            report["status"] = "online-reference-found"

    # 4. Always audit Dettato MIDI for chromatic crunches & octave-scream outliers; build cleaned scores if flagged
    if midi_path and Path(midi_path).is_file():
        cleaned_dir = job / "cleaned-scores"
        for part in read_parts(midi_path):
            if part["channel"] == 9 or part["name"].strip().casefold() in ("drums", "vocals", "voice"):
                continue
            notes = [(a, b, k) for a, b, k, _ in part["notes"]]
            if not notes:
                continue
            stats = audit_track_notes(notes, allowed_pcs=allowed_pcs)
            if len(ev_bg) > 0:
                stats["chromaCorrelation"] = round(score_chroma_correlation(notes, ev_bg), 3)
            label = part["name"].strip() or f"program-{part['program']}"
            report["harmonyAudit"][label] = stats
            if stats["needsReview"] and len(ev_bg) > 0:
                cleaned = clean_midi_track_with_audio(notes, ev_bg, allowed_pcs=allowed_pcs)
                if cleaned:
                    cleaned_stats = audit_track_notes(cleaned, allowed_pcs=allowed_pcs)
                    cleaned_stats["chromaCorrelation"] = round(score_chroma_correlation(cleaned, ev_bg), 3)
                    slug = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-") or "track"
                    cleaned_dir.mkdir(exist_ok=True)
                    out_file = cleaned_dir / f"{slug}.json"
                    save(out_file, notes_to_score_json(cleaned, seconds))
                    report["cleanedScores"][label] = dict(
                        file=f"{cleaned_dir.name}/{out_file.name}",
                        before=stats,
                        after=cleaned_stats,
                    )

    save(report_path, report)
    return report
