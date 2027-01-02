"""Offline pop/rock chord corpora (ChoCo v1.0.0 + Hooktheory) indexer, parser, and audio verifier."""

import csv
import gzip
import io
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import zipfile

import numpy as np

from audio import DATA
from midi_reference import align, chroma, fitted

NOTE_TO_PC = {
    "C": 0, "B#": 0, "C#": 1, "DB": 1, "D": 2, "D#": 3, "EB": 3, "E": 4, "FB": 4,
    "F": 5, "E#": 5, "F#": 6, "GB": 6, "G": 7, "G#": 8, "AB": 8, "A": 9, "A#": 10,
    "BB": 10, "B": 11, "CB": 11,
}
PC_TO_NAME = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

HARTE_SHORTHAND = {
    "": (0, 4, 7),
    "maj": (0, 4, 7),
    "min": (0, 3, 7),
    "dim": (0, 3, 6),
    "aug": (0, 4, 8),
    "maj7": (0, 4, 7, 11),
    "min7": (0, 3, 7, 10),
    "7": (0, 4, 7, 10),
    "dim7": (0, 3, 6, 9),
    "hdim7": (0, 3, 6, 10),
    "minmaj7": (0, 3, 7, 11),
    "maj6": (0, 4, 7, 9),
    "min6": (0, 3, 7, 9),
    "9": (0, 2, 4, 7, 10),
    "maj9": (0, 2, 4, 7, 11),
    "min9": (0, 2, 3, 7, 10),
    "sus2": (0, 2, 7),
    "sus4": (0, 5, 7),
    "5": (0, 7),
    "1": (0,),
}

DEGREE_SEMITONES = {
    "1": 0, "b2": 1, "2": 2, "#2": 3, "b3": 3, "3": 4, "4": 5, "#4": 6,
    "b5": 6, "5": 7, "#5": 8, "b6": 8, "6": 9, "bb7": 9, "b7": 10, "7": 11,
    "b9": 1, "9": 2, "#9": 3, "11": 5, "#11": 6, "b13": 8, "13": 9,
}

DATASET_PRIORITY = {
    "billboard": 100,
    "isophonics": 100,
    "uspop2002": 92,
    "rock-corpus": 90,
    "robbie-williams": 88,
    "rwc-pop": 85,
    "hooktheory": 82,
    "jaah": 70,
    "weimar": 68,
    "wikifonia": 62,
    "real-book": 60,
    "ireal-pro": 58,
    "biab-internet-corpus": 45,
    "nottingham": 40,
}

MIN_TIMED_CORR = 0.52
MIN_SECTION_CORR = 0.62
MIN_SECTION_BAR_HIT = 0.45
MIN_SECTION_BAR_FRAC = 0.72


def default_db_path():
    env = os.environ.get("KARAOKE_CHORD_CORPORA_DB")
    if env:
        return Path(env)
    sheet_dir = Path(os.environ.get("KARAOKE_SHEET_MUSIC_DIR", DATA / "private/sheet-music"))
    return sheet_dir / "chord-corpora.sqlite3"


def norm_slug(text):
    """Normalize text while keeping contractions cohesive ('don't' -> 'dont')."""
    cleaned = re.sub(r"['’`]", "", (text or "").casefold())
    return " ".join(re.findall(r"[a-z0-9]+", cleaned))


def clean_title(title):
    """Strip edition suffixes ('(Radio Edit)', '(feat. X)', 'ft X', '- Remastered') for matching."""
    t = (title or "").strip()
    t = re.sub(r"\s*[\(\[][^)\]]*[\)\]]", " ", t)
    t = re.sub(r"\b(?:feat\.?|ft\.?|featuring)\b.*$", " ", t, flags=re.I)
    t = re.sub(r"\s+-\s+(?:remaster|radio|single|album|live|acoustic|edit|version).*$", " ", t, flags=re.I)
    return norm_slug(t)


def clean_artist(artist):
    """Normalize primary artist name (dropping trailing 'feat. ...')."""
    a = (artist or "").strip()
    a = re.sub(r"\b(?:feat\.?|ft\.?|featuring|with|vs\.?|x)\b.*$", " ", a, flags=re.I)
    a = re.sub(r"^the\s+", "", a, flags=re.I)
    return norm_slug(a)


def parse_harte_chord(label):
    """Parse ChoCo Harte notation (e.g. 'G#:min(*b3,*5)', 'E:min/b3', 'C:maj7') -> (root, bass, pcs, sym)."""
    text = (label or "").strip()
    if not text or text in ("N", "X", "N.C.", "NC", "None"):
        return None
    main, _, slash = text.partition("/")
    root_part, has_colon, qual_part = main.partition(":")
    m = re.match(r"^([A-Ga-g])([#b]?)", root_part.strip())
    if not m:
        return None
    root = NOTE_TO_PC.get((m.group(1) + m.group(2)).upper())
    if root is None:
        return None

    qual = qual_part.strip() if has_colon else ""
    base_qual, _, mod_part = qual.partition("(")
    intervals = set(HARTE_SHORTHAND.get(base_qual.strip(), (0, 4, 7)))
    if mod_part:
        mod_str = mod_part.rstrip(")")
        for tok in mod_str.split(","):
            tok = tok.strip()
            if not tok:
                continue
            omit = tok.startswith("*")
            deg = tok[1:] if omit else tok
            semi = DEGREE_SEMITONES.get(deg)
            if semi is not None:
                if omit:
                    intervals.discard(semi)
                else:
                    intervals.add(semi)
    if not intervals:
        intervals = {0}

    bass = root
    if slash.strip():
        st = slash.strip()
        if st in DEGREE_SEMITONES:
            bass = (root + DEGREE_SEMITONES[st]) % 12
        else:
            sm = re.match(r"^([A-Ga-g])([#b]?)", st)
            if sm:
                bass = NOTE_TO_PC.get((sm.group(1) + sm.group(2)).upper(), root)

    pcs = sorted({(root + iv) % 12 for iv in intervals} | {bass})
    short = base_qual.strip()
    sym = PC_TO_NAME[root] + ("" if short in ("", "maj") else ("m" if short == "min" else short))
    if bass != root:
        sym += "/" + PC_TO_NAME[bass]
    return root, bass, pcs, sym


def parse_hooktheory_chord(item):
    """Decode a Hooktheory harmony event -> (onset_beat, dur_beat, root_pc, bass_pc, pcs, symbol)."""
    onset = float(item.get("onset", 0.0))
    offset = float(item.get("offset", onset))
    dur = offset - onset
    if dur <= 0:
        return None
    root = int(item.get("root_pitch_class", 0)) % 12
    steps = [int(x) for x in (item.get("root_position_intervals") or [4, 3])]
    acc = [0]
    for st in steps:
        acc.append((acc[-1] + st) % 12)
    inv = int(item.get("inversion", 0))
    bass_iv = acc[inv] if 0 <= inv < len(acc) else 0
    bass = (root + bass_iv) % 12
    pcs = sorted({(root + iv) % 12 for iv in acc})
    # Compact readable chord symbol
    iv_set = set(acc)
    if {0, 3, 7, 10}.issubset(iv_set):
        qual = "m7"
    elif {0, 4, 7, 11}.issubset(iv_set):
        qual = "maj7"
    elif {0, 4, 7, 10}.issubset(iv_set):
        qual = "7"
    elif {0, 3, 7}.issubset(iv_set):
        qual = "m"
    elif {0, 3, 6}.issubset(iv_set):
        qual = "dim"
    elif {0, 5, 7}.issubset(iv_set):
        qual = "sus4"
    elif {0, 2, 7}.issubset(iv_set):
        qual = "sus2"
    else:
        qual = ""
    sym = PC_TO_NAME[root] + qual + (f"/{PC_TO_NAME[bass]}" if bass != root else "")
    return [round(onset, 4), round(dur, 4), root, bass, pcs, sym]


def _hooktheory_key_label(keys_list):
    if not keys_list:
        return ""
    k = keys_list[0]
    tonic = PC_TO_NAME[int(k.get("tonic_pitch_class", 0)) % 12]
    ints = tuple(k.get("scale_degree_intervals") or ())
    if ints == (2, 1, 2, 2, 1, 2):
        return f"{tonic} minor"
    if ints == (2, 2, 1, 2, 2, 2):
        return f"{tonic} major"
    return f"{tonic} major"


def _choco_score_beat(measure_beat, beats_per_bar=4.0):
    """Convert ChoCo score 'measure.beat' float (e.g. 6.1 -> measure 6, beat 1) to 0-based beats."""
    val = float(measure_beat)
    measure = int(val)
    beat_frac = round((val - measure) * 10.0, 4)
    beat_offset = max(0.0, beat_frac - 1.0) if beat_frac >= 1.0 else beat_frac
    return max(0.0, (measure - 1) * beats_per_bar + beat_offset)


def iter_hooktheory_entries(gz_path):
    """Yield normalized DB rows from Hooktheory.json.gz."""
    with gzip.open(gz_path, "rt", encoding="utf-8") as fh:
        data = json.load(fh)
    for eid, entry in data.items():
        hm = entry.get("hooktheory") or {}
        ann = entry.get("annotations") or {}
        harmony = ann.get("harmony") or []
        if not harmony:
            continue
        artist = (hm.get("artist") or "").replace("-", " ").strip()
        title = (hm.get("song") or "").replace("-", " ").strip()
        if not title:
            continue
        chords = []
        for h in harmony:
            dec = parse_hooktheory_chord(h)
            if dec:
                chords.append(dec)
        if not chords:
            continue
        meters = ann.get("meters") or []
        bpb = int(meters[0].get("beats_per_bar", 4)) if meters else 4
        yield dict(
            id=f"hooktheory:{eid}",
            corpus="hooktheory",
            dataset="hooktheory",
            priority=DATASET_PRIORITY["hooktheory"],
            timing_kind="beats",
            artist=artist,
            title=title,
            artist_norm=clean_artist(artist),
            title_norm=norm_slug(title),
            title_core=clean_title(title),
            key_label=_hooktheory_key_label(ann.get("keys")),
            duration=float(ann.get("num_beats") or 0.0),
            chords=chords,
            meta=dict(
                tags=entry.get("tags") or [],
                beatsPerBar=bpb,
                url=(hm.get("urls") or {}).get("song"),
                annotators=hm.get("annotators") or [],
            ),
        )


def iter_choco_entries(zip_path):
    """Yield normalized DB rows from ChoCo v1.0.0 zip archive."""
    with zipfile.ZipFile(zip_path) as zf:
        meta_member = next((n for n in zf.namelist() if n.endswith("/meta.csv") or n == "meta.csv"), None)
        if not meta_member:
            raise ValueError(f"No meta.csv inside {zip_path}")
        prefix = meta_member.rsplit("meta.csv", 1)[0]
        with zf.open(meta_member) as fh:
            meta_rows = list(csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8", errors="replace")))
        names_set = set(zf.namelist())
        for row in meta_rows:
            cid = (row.get("id") or "").strip()
            jams_path = f"{prefix}jams/{cid}.jams"
            if not cid or jams_path not in names_set:
                continue
            dataset = cid.split("_", 1)[0]
            title = (row.get("title") or "").strip()
            artist = (row.get("performers") or row.get("artist") or row.get("composers") or "").strip()
            if not title:
                continue
            try:
                jams = json.loads(zf.read(jams_path))
            except (json.JSONDecodeError, KeyError, UnicodeDecodeError):
                continue
            anns = jams.get("annotations") or []
            chord_ann = next(
                (a for a in anns if a.get("namespace") in ("chord", "chord_harte", "chord_jparser_harte")),
                None,
            )
            if not chord_ann or not chord_ann.get("data"):
                continue
            key_ann = next((a for a in anns if a.get("namespace") == "key_mode" and a.get("data")), None)
            key_label = ""
            if key_ann:
                raw_k = str(key_ann["data"][0].get("value") or "")
                key_label = raw_k.replace(":", " ").strip()
            ts_ann = next((a for a in anns if a.get("namespace") == "timesig" and a.get("data")), None)
            bpb = 4
            if ts_ann and isinstance(ts_ann["data"][0].get("value"), dict):
                bpb = int(ts_ann["data"][0]["value"].get("numerator") or 4)
            is_audio = (row.get("type") or "").strip().lower() == "audio"
            timing_kind = "seconds" if is_audio else "beats"

            chords = []
            for obs in chord_ann["data"]:
                parsed = parse_harte_chord(obs.get("value"))
                if not parsed:
                    continue
                t_raw = float(obs.get("time") or 0.0)
                d_raw = float(obs.get("duration") or 0.0)
                if d_raw <= 0:
                    continue
                t_val = t_raw if is_audio else _choco_score_beat(t_raw, float(bpb))
                root, bass, pcs, sym = parsed
                chords.append([round(t_val, 4), round(d_raw, 4), root, bass, pcs, sym])
            if not chords:
                continue
            dur_val = 0.0
            try:
                dur_val = float(row.get("duration") or 0.0)
            except ValueError:
                dur_val = float(jams.get("file_metadata", {}).get("duration") or 0.0)

            yield dict(
                id=f"choco:{cid}",
                corpus="choco",
                dataset=dataset,
                priority=DATASET_PRIORITY.get(dataset, 50),
                timing_kind=timing_kind,
                artist=artist,
                title=title,
                artist_norm=clean_artist(artist),
                title_norm=norm_slug(title),
                title_core=clean_title(title),
                key_label=key_label,
                duration=dur_val,
                chords=chords,
                meta=dict(
                    beatsPerBar=bpb,
                    release=(row.get("release") or "").strip(),
                    genre=(row.get("genre") or "").strip(),
                ),
            )


def build_index(db_path=None, *, choco_zip=None, hooktheory_gz=None):
    """Build or rebuild the offline SQLite chord index atomically from downloaded corpora."""
    db_path = Path(db_path or default_db_path())
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=db_path.parent, suffix=".sqlite3.tmp", delete=False) as tf:
        tmp_db = Path(tf.name)
    try:
        conn = sqlite3.connect(tmp_db)
        conn.execute("PRAGMA journal_mode=OFF")
        conn.execute("PRAGMA synchronous=OFF")
        conn.execute(
            """
            CREATE TABLE entries (
                id TEXT PRIMARY KEY,
                corpus TEXT NOT NULL,
                dataset TEXT NOT NULL,
                priority INTEGER NOT NULL,
                timing_kind TEXT NOT NULL,
                artist TEXT NOT NULL,
                title TEXT NOT NULL,
                artist_norm TEXT NOT NULL,
                title_norm TEXT NOT NULL,
                title_core TEXT NOT NULL,
                key_label TEXT,
                duration REAL,
                chords_json TEXT NOT NULL,
                meta_json TEXT NOT NULL
            )
            """
        )
        counts = {}

        def insert_batch(rows):
            conn.executemany(
                """
                INSERT OR REPLACE INTO entries
                (id, corpus, dataset, priority, timing_kind, artist, title, artist_norm,
                 title_norm, title_core, key_label, duration, chords_json, meta_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )

        batch = []
        sources = []
        if choco_zip and Path(choco_zip).is_file():
            sources.append(("choco", iter_choco_entries(choco_zip)))
        if hooktheory_gz and Path(hooktheory_gz).is_file():
            sources.append(("hooktheory", iter_hooktheory_entries(hooktheory_gz)))

        for corpus_name, gen in sources:
            n = 0
            for item in gen:
                batch.append((
                    item["id"],
                    item["corpus"],
                    item["dataset"],
                    item["priority"],
                    item["timing_kind"],
                    item["artist"],
                    item["title"],
                    item["artist_norm"],
                    item["title_norm"],
                    item["title_core"],
                    item["key_label"],
                    item["duration"],
                    json.dumps(item["chords"], separators=(",", ":")),
                    json.dumps(item["meta"], separators=(",", ":")),
                ))
                n += 1
                if len(batch) >= 2000:
                    insert_batch(batch)
                    batch.clear()
            if batch:
                insert_batch(batch)
                batch.clear()
            counts[corpus_name] = n

        conn.execute("CREATE INDEX idx_entries_title_core ON entries(title_core, priority DESC)")
        conn.execute("CREATE INDEX idx_entries_artist_title ON entries(artist_norm, title_core, priority DESC)")
        conn.commit()
        conn.close()
        tmp_db.replace(db_path)
        return dict(db=str(db_path), counts=counts, total=sum(counts.values()))
    except Exception:
        tmp_db.unlink(missing_ok=True)
        raise


def query_entries(title, artist="", *, db_path=None, limit=12):
    """Find matching offline corpus entries ordered by artist match & dataset authority."""
    db_path = Path(db_path or default_db_path())
    if not db_path.is_file():
        return []
    t_core = clean_title(title)
    t_norm = norm_slug(title)
    a_norm = clean_artist(artist)
    if not t_core and not t_norm:
        return []
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT * FROM entries
            WHERE title_core = ? OR title_norm = ?
            ORDER BY priority DESC
            LIMIT 80
            """,
            (t_core or t_norm, t_norm or t_core),
        ).fetchall()
    finally:
        conn.close()

    candidates = []
    for r in rows:
        ra = r["artist_norm"] or ""
        if a_norm and ra:
            exact = ra == a_norm
            partial = (a_norm in ra) or (ra in a_norm)
            if not exact and not partial:
                continue
            rank = (2 if exact else 1, r["priority"], len(json.loads(r["chords_json"])))
        elif a_norm and not ra:
            # Score corpora like wikifonia/biab sometimes omit performer; accept at lower rank
            rank = (0, r["priority"] - 25, len(json.loads(r["chords_json"])))
        else:
            rank = (1, r["priority"], len(json.loads(r["chords_json"])))
        candidates.append((rank, dict(r)))

    candidates.sort(key=lambda x: x[0], reverse=True)
    out = []
    for _, row in candidates[:limit]:
        row["chords"] = json.loads(row.pop("chords_json"))
        row["meta"] = json.loads(row.pop("meta_json"))
        out.append(row)
    return out


def _align_timed_entry(entry, ev_bg, ev_bass, seconds):
    """Align a ChoCo audio-timed chord entry to backing.wav via midi_reference.align."""
    from sheet_music import notes_to_score_json, score_chroma_correlation, voice_chord

    raw_notes = []
    for onset, dur, root, bass, pcs, _ in entry["chords"]:
        end = onset + dur
        if dur < 0.05:
            continue
        for m in voice_chord(root, bass, pcs):
            raw_notes.append([onset, end, m, 90])
    if len(raw_notes) < 6 or len(ev_bg) == 0:
        return None
    part = dict(name="chords", channel=0, program=0, pan=64, notes=sorted(raw_notes))
    mapping = align([part], ev_bg, ev_bass)
    aligned = fitted([part], mapping, seconds)
    if not aligned:
        return None
    notes = [(a / 1000.0, b / 1000.0, k) for a, b, k, _ in aligned[0]["notes"]]
    corr = score_chroma_correlation(notes, ev_bg)
    if corr < MIN_TIMED_CORR:
        return dict(accepted=False, chromaCorrelation=round(corr, 3), transpose=int(mapping["transpose"]))
    return dict(
        accepted=True,
        mode="full-timed",
        chromaCorrelation=round(corr, 3),
        transpose=int(mapping["transpose"]),
        score=notes_to_score_json(notes, seconds),
    )


def _align_beats_entry(entry, ev_bg, downbeats, seconds):
    """Align a beat-timed section/score entry (Hooktheory / ChoCo score) across 12 transpositions & bar offsets."""
    from sheet_music import notes_to_score_json, voice_chord

    chords = entry["chords"]
    if not chords or len(downbeats) < 3 or len(ev_bg) == 0:
        return None
    bpb = max(1, int((entry.get("meta") or {}).get("beatsPerBar") or 4))
    bg = chroma(ev_bg)
    T = len(bg)
    n_bars = len(downbeats) - 1

    # Compress chord events into 1 template per bar of the corpus entry
    max_beat = max(c[0] + c[1] for c in chords)
    entry_bars = max(1, int(np.ceil(max_beat / bpb)))
    bar_templates = []
    bar_specs = []
    for b in range(entry_bars):
        b0, b1 = b * bpb, (b + 1) * bpb
        overlapping = [c for c in chords if c[0] < b1 - 1e-4 and (c[0] + c[1]) > b0 + 1e-4]
        if not overlapping:
            bar_templates.append(None)
            bar_specs.append([])
            continue
        tmpl = np.zeros(12, np.float32)
        specs = []
        for onset, dur, root, bass, pcs, sym in overlapping:
            ov = min(b1, onset + dur) - max(b0, onset)
            for p in pcs:
                tmpl[p % 12] += ov
            specs.append((max(0.0, onset - b0) / bpb, min(bpb, onset + dur - b0) / bpb, root, bass, pcs, sym))
        tmpl /= np.linalg.norm(tmpl) + 1e-7
        bar_templates.append(tmpl)
        bar_specs.append(specs)

    valid_entry_bars = [i for i, t in enumerate(bar_templates) if t is not None]
    if len(valid_entry_bars) < 2:
        return None

    # Precompute normalized backing chroma per recording bar
    rec_bar_chroma = np.zeros((n_bars, 12), np.float32)
    rec_bar_valid = np.zeros(n_bars, bool)
    for b in range(n_bars):
        i0, i1 = max(0, int(round(downbeats[b] / 0.05))), min(T, int(round(downbeats[b + 1] / 0.05)))
        if i1 > i0:
            v = bg[i0:i1].mean(axis=0)
            nrm = np.linalg.norm(v)
            if nrm > 1e-5:
                rec_bar_chroma[b] = v / nrm
                rec_bar_valid[b] = True

    span = min(entry_bars, n_bars)
    if span < 2:
        return None

    # Slide the corpus section over the recording's bar grid for all 12 transpositions
    best = (-1.0, 0, 0, 0.0)
    max_start = max(0, n_bars - span)
    for trans in range(-5, 7):
        shifted = [np.roll(t, trans) if t is not None else None for t in bar_templates[:span]]
        for start_bar in range(0, max_start + 1):
            scores = []
            for k in range(span):
                tmpl = shifted[k]
                if tmpl is None or not rec_bar_valid[start_bar + k]:
                    continue
                scores.append(float(tmpl @ rec_bar_chroma[start_bar + k]))
            if len(scores) < 2:
                continue
            mean_sc = float(np.mean(scores))
            hit_frac = sum(1 for s in scores if s >= MIN_SECTION_BAR_HIT) / len(scores)
            if mean_sc > best[0] and (hit_frac >= MIN_SECTION_BAR_FRAC or best[3] < MIN_SECTION_BAR_FRAC):
                best = (mean_sc, trans, start_bar, hit_frac)

    corr, trans, start_bar, hit_frac = best
    if corr < MIN_SECTION_CORR or hit_frac < MIN_SECTION_BAR_FRAC:
        return dict(accepted=False, chromaCorrelation=round(corr, 3), barAgreement=round(hit_frac, 3), transpose=int(trans))

    # Build verified voiced notes for the matched span (and collect verified chord vocabulary!)
    notes = []
    vocab = {}
    for k in range(span):
        t0, t1 = float(downbeats[start_bar + k]), float(downbeats[start_bar + k + 1])
        dt = t1 - t0
        for f0, f1, root, bass, pcs, _ in bar_specs[k]:
            a = t0 + f0 * dt
            b = max(a + 0.04, t0 + f1 * dt - 0.02)
            r2 = (root + trans) % 12
            b2 = (bass + trans) % 12
            p2 = sorted({(p + trans) % 12 for p in pcs})
            sym2 = PC_TO_NAME[r2] + ("m" if (r2 + 3) % 12 in p2 and (r2 + 4) % 12 not in p2 else "")
            if b2 != r2:
                sym2 += "/" + PC_TO_NAME[b2]
            vocab[sym2] = p2
            for m in voice_chord(r2, b2, p2):
                notes.append((a, b, m))

    return dict(
        accepted=True,
        mode="section-beats" if span < n_bars * 0.6 else "full-beats",
        chromaCorrelation=round(corr, 3),
        barAgreement=round(hit_frac, 3),
        transpose=int(trans),
        matchedBars=[start_bar + 1, start_bar + span],
        verifiedChordVocab=vocab,
        score=notes_to_score_json(notes, seconds) if notes else None,
    )


def lookup_and_verify(title, artist, ev_bg, ev_bass, downbeats, seconds, *, db_path=None):
    """Query offline corpora and verify top candidates against backing audio chroma."""
    candidates = query_entries(title, artist, db_path=db_path)
    if not candidates:
        return None
    best_rejected = None
    for entry in candidates[:6]:
        if entry["timing_kind"] == "seconds":
            res = _align_timed_entry(entry, ev_bg, ev_bass, seconds)
        else:
            res = _align_beats_entry(entry, ev_bg, downbeats, seconds)
        if not res:
            continue
        payload = dict(
            id=entry["id"],
            corpus=entry["corpus"],
            dataset=entry["dataset"],
            artist=entry["artist"],
            title=entry["title"],
            key=entry["key_label"],
            timingKind=entry["timing_kind"],
            **res,
        )
        if res["accepted"]:
            return payload
        if best_rejected is None or res["chromaCorrelation"] > best_rejected["chromaCorrelation"]:
            best_rejected = payload
    return best_rejected


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--choco", type=Path, help="Path to choco-v1.0.0.zip")
    parser.add_argument("--hooktheory", type=Path, help="Path to Hooktheory.json.gz")
    parser.add_argument("--db", type=Path, default=default_db_path(), help="Output SQLite index path")
    args = parser.parse_args()
    summary = build_index(args.db, choco_zip=args.choco, hooktheory_gz=args.hooktheory)
    print(json.dumps(summary, indent=2))
