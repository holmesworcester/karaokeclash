"""Branching continuous-mix performance graph parser, auditor, resolver, and renderer.

Zero external dependencies (pure Python 3 stdlib; integrates with sibling `oke.py`
when available to validate referenced and inline `.oke` arrangements).
"""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field
import html as html_lib
import json
import math
import os
from pathlib import Path
import re
import statistics
import sys
import textwrap
import uuid


DEFAULT_LIBRARY = Path(os.environ.get("KARAOKE_LIBRARY", "/mnt/storage/holmes-karaoke/Karaoke"))

# Optional integration with sibling oke.py for strict .oke arrangement validation.
_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
try:
    import oke as _oke_mod
except Exception:  # pragma: no cover - fallback when optional audio deps unavailable
    _oke_mod = None


# ---------------------------------------------------------------------------
# Musical Theory Helpers (Camelot Wheel, Key Normalization, Tempo Relations)
# ---------------------------------------------------------------------------

# Maps normalized (tonic, mode) -> (camelot_number 1..12, 'A' minor | 'B' major, parallel_tonic)
_CAMELOT_MAP: dict[tuple[str, str], tuple[int, str]] = {
    # Minor keys (A wheel)
    ("ab", "minor"): (1, "A"), ("g#", "minor"): (1, "A"),
    ("eb", "minor"): (2, "A"), ("d#", "minor"): (2, "A"),
    ("bb", "minor"): (3, "A"), ("a#", "minor"): (3, "A"),
    ("f", "minor"): (4, "A"),
    ("c", "minor"): (5, "A"),
    ("g", "minor"): (6, "A"),
    ("d", "minor"): (7, "A"),
    ("a", "minor"): (8, "A"),
    ("e", "minor"): (9, "A"),
    ("b", "minor"): (10, "A"),
    ("f#", "minor"): (11, "A"), ("gb", "minor"): (11, "A"),
    ("c#", "minor"): (12, "A"), ("db", "minor"): (12, "A"),
    # Major keys (B wheel)
    ("b", "major"): (1, "B"), ("cb", "major"): (1, "B"),
    ("f#", "major"): (2, "B"), ("gb", "major"): (2, "B"),
    ("db", "major"): (3, "B"), ("c#", "major"): (3, "B"),
    ("ab", "major"): (4, "B"), ("g#", "major"): (4, "B"),
    ("eb", "major"): (5, "B"), ("d#", "major"): (5, "B"),
    ("bb", "major"): (6, "B"), ("a#", "major"): (6, "B"),
    ("f", "major"): (7, "B"),
    ("c", "major"): (8, "B"),
    ("g", "major"): (9, "B"),
    ("d", "major"): (10, "B"),
    ("a", "major"): (11, "B"),
    ("e", "major"): (12, "B"),
}

_PITCH_CLASS: dict[str, int] = {
    "c": 0, "b#": 0,
    "c#": 1, "db": 1,
    "d": 2,
    "d#": 3, "eb": 3,
    "e": 4, "fb": 4,
    "f": 5, "e#": 5,
    "f#": 6, "gb": 6,
    "g": 7,
    "g#": 8, "ab": 8,
    "a": 9,
    "a#": 10, "bb": 10,
    "b": 11, "cb": 11,
}

# Modal pitch-collection shifts relative to Ionian (major) tonic in semitones:
# e.g. E Mixolydian = A major (E is 7 semitones above A -> shift -7 = +5).
_MODE_TO_MAJOR_SHIFT: dict[str, int] = {
    "ionian": 0,
    "dorian": -2,
    "phrygian": -4,
    "lydian": -5,
    "mixolydian": -7,
    "aeolian": 3,   # maps to relative major (or minor directly)
    "locrian": 1,
}

_PC_TO_MAJOR_KEY: dict[int, str] = {
    0: "c", 1: "db", 2: "d", 3: "eb", 4: "e", 5: "f",
    6: "gb", 7: "g", 8: "ab", 9: "a", 10: "bb", 11: "b",
}


def parse_musical_key(key_str: str | None) -> tuple[int, str, int] | None:
    """Return (camelot_num, 'A'|'B', tonic_pitch_class) or None if unparseable."""
    if not key_str:
        return None
    s = key_str.strip().replace("♯", "#").replace("♭", "b")
    if not s or s.lower() in ("unknown", "none", "n/a", "?"):
        return None
    # Allow Camelot notation directly e.g. "8A", "11B"
    if m := re.fullmatch(r"(1[0-2]|[1-9])([ABab])", s):
        num = int(m[1])
        letter = m[2].upper()
        # Recover tonic pitch class for parallel key detection
        for (tonic, mode), (cn, cl) in _CAMELOT_MAP.items():
            if cn == num and cl == letter:
                return (num, letter, _PITCH_CLASS[tonic])
        return (num, letter, -1)

    m = re.fullmatch(
        r"([A-Ga-g][#b]?)\s*(major|maj|minor|min|m|ionian|dorian|phrygian|lydian|mixolydian|aeolian|locrian)?",
        s,
        re.IGNORECASE,
    )
    if not m:
        return None
    tonic = m[1].lower()
    if tonic not in _PITCH_CLASS:
        return None
    tonic_pc = _PITCH_CLASS[tonic]
    raw_mode = (m[2] or "major").lower()
    if raw_mode in ("maj", "major", "ionian"):
        mode = "major"
        cn, cl = _CAMELOT_MAP[(tonic, mode)]
        return (cn, cl, tonic_pc)
    if raw_mode in ("min", "minor", "m", "aeolian"):
        mode = "minor"
        cn, cl = _CAMELOT_MAP[(tonic, mode)]
        return (cn, cl, tonic_pc)
    if raw_mode in _MODE_TO_MAJOR_SHIFT:
        shift = _MODE_TO_MAJOR_SHIFT[raw_mode]
        parent_pc = (tonic_pc + shift) % 12
        parent_tonic = _PC_TO_MAJOR_KEY[parent_pc]
        cn, cl = _CAMELOT_MAP[(parent_tonic, "major")]
        return (cn, cl, tonic_pc)
    return None


def camelot_code(key_str: str | None) -> str:
    parsed = parse_musical_key(key_str)
    return f"{parsed[0]}{parsed[1]}" if parsed else "?"


def harmonic_distance(key_a: str | None, key_b: str | None) -> tuple[int | None, str]:
    """Return (camelot_steps, relation_label) between two musical keys.

    camelot_steps counts circle-of-fifths steps (0..6):
      - 0: exact match or relative major/minor (same 7 diatonic pitches)
      - 1: adjacent fifth (1 accidental difference)
      - parallel major/minor (same tonic, opposite mode) is tagged 'parallel_lift'
        (distance 1 effective for harmonic coherence even though wheel steps = 3).
    """
    pa = parse_musical_key(key_a)
    pb = parse_musical_key(key_b)
    if not pa or not pb:
        return None, "unknown"
    na, la, pca = pa
    nb, lb, pcb = pb
    wheel_diff = min((na - nb) % 12, (nb - na) % 12)
    if na == nb and la == lb:
        return 0, "same_key"
    if na == nb and la != lb:
        return 0, "relative_key"
    if pca >= 0 and pca == pcb and la != lb:
        return 1, "parallel_lift"
    if wheel_diff == 1 and la == lb:
        return 1, "adjacent_fifth"
    if wheel_diff == 1 and la != lb:
        return 1, "diagonal_fifth"
    if wheel_diff == 2 and la == lb:
        return 2, "energy_shift"
    if wheel_diff == 2 and la != lb:
        return 2, "modal_shift"
    return wheel_diff, "distant_shift"


def tempo_comparison(bpm_a: float | None, bpm_b: float | None) -> tuple[float | None, float | None, str]:
    """Compare two BPMs accounting for genuine direct, double-time, and half-time meter.

    Only classifies an edge as half-time or double-time when the 2:1 / 1:2 ratio
    is within 20% (<= 1.20); otherwise reports the direct tempo ratio so wide
    tempo shifts (e.g. 88 -> 130 BPM) are never disguised as fake double-time.
    Returns (effective_ratio >= 1.0, percent_delta, relation_name).
    """
    if not bpm_a or not bpm_b or bpm_a <= 0 or bpm_b <= 0:
        return None, None, "unknown"
    direct_ratio = max(bpm_a, bpm_b) / min(bpm_a, bpm_b)
    double_ratio = max(bpm_a * 2.0, bpm_b) / min(bpm_a * 2.0, bpm_b)
    half_ratio = max(bpm_a, bpm_b * 2.0) / min(bpm_a, bpm_b * 2.0)

    best_ratio, best_rel = direct_ratio, "direct"
    if double_ratio <= 1.20 and double_ratio < best_ratio:
        best_ratio, best_rel = double_ratio, "double_time"
    if half_ratio <= 1.20 and half_ratio < best_ratio:
        best_ratio, best_rel = half_ratio, "half_time"
    pct = (best_ratio - 1.0) * 100.0
    return best_ratio, pct, best_rel


def normalize_chant_name(raw: str) -> str:
    """Map recording IDs or chant titles to canonical human-readable chant slugs."""
    s = raw.strip().lower()
    mapping = [
        ("technologic", "technologic"),
        ("get-low", "get-low"),
        ("getlow", "get-low"),
        ("milkshake", "milkshake"),
        ("stronger-daft-punk", "hbfs"),
        ("harder", "hbfs"),
        ("hbfs", "hbfs"),
        ("get-busy", "get-busy"),
        ("getbusy", "get-busy"),
        ("crank-that", "crank-that"),
        ("crankthat", "crank-that"),
        ("crank that", "crank-that"),
        ("soulja", "crank-that"),
        ("song-fo-rrmqr", "crank-that"),
        ("gucci-gucci", "gucci-gucci"),
        ("beez", "beez"),
        ("two-weeks", "two-weeks"),
        ("window", "get-low"),
    ]
    for needle, slug in mapping:
        if needle in s:
            return slug
    cleaned = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return cleaned or raw.strip()


def stage_layout_for_cast(cast: str) -> str:
    n = len(set(c for c in cast.upper() if c in "ABCD"))
    if n <= 1:
        return "full"
    if n == 2:
        return "versus"
    return "quad"


def parse_bars_spec(spec: str | None) -> int:
    """Parse 'bars 1..16' -> 16, '8 bars' -> 8, '16 beats' -> 4, 'none' -> 0."""
    if not spec:
        return 0
    s = spec.strip().lower()
    if s in ("none", "off", "0"):
        return 0
    if m := re.search(r"bars?\s+(\d+)\s*\.\.\s*(\d+)", s):
        a, b = int(m[1]), int(m[2])
        return max(0, b - a + 1)
    if m := re.search(r"(\d+)\s*bars?", s):
        return int(m[1])
    if m := re.search(r"(\d+)\s*beats?", s):
        return max(1, round(int(m[1]) / 4))
    if m := re.fullmatch(r"\d+", s):
        return int(m[0])
    return 0


def parse_duration_seconds(spec: str | None) -> float | None:
    if not spec:
        return None
    s = spec.strip().lower()
    if m := re.fullmatch(r"(\d+):(\d{1,2})", s):
        return int(m[1]) * 60.0 + int(m[2])
    if m := re.fullmatch(r"(\d+(?:\.\d+)?)\s*s(?:ec(?:onds?)?)?", s):
        return float(m[1])
    if m := re.fullmatch(r"(\d+(?:\.\d+)?)\s*m(?:in(?:utes?)?)?", s):
        return float(m[1]) * 60.0
    return None


def _compact_slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (text or "").lower())


# ---------------------------------------------------------------------------
# AST Data Structures
# ---------------------------------------------------------------------------

VALID_FEELS = frozenset({"loose", "ramp", "cut", "sharp", "splice"})
VALID_DIFFICULTIES = frozenset({"canonical", "accessible", "challenging"})
VALID_ROLES = frozenset({"opener", "groove", "bridge", "peak", "splice", "closer"})
VALID_KEY_SHIFTS = frozenset({"smooth", "relative", "lift", "dramatic"})
VALID_TEMPO_RELS = frozenset({"direct", "half_time", "double_time", "ramp", "reset"})
VALID_LYRIC_PACES = frozenset({"slow", "steady", "dense", "fast"})


@dataclass
class ExpectContract:
    max_bpm_ratio: float | None = None
    max_camelot: int | None = None
    allow_dramatic_key: bool = True
    require_warmed_any: list[str] = field(default_factory=list)
    require_warmed_all: list[str] = field(default_factory=list)
    cast_min: int | None = None
    cast_max: int | None = None


@dataclass
class EdgeSpec:
    source: str
    target: str
    label: str = ""
    default: bool = False
    feel: str = "ramp"
    over_bars: int = 0
    over_raw: str = ""
    hold_bars: int = 0
    hold_raw: str = ""
    carry: list[str] = field(default_factory=list)
    when: str = ""
    key_shift: str = ""
    tempo_relation: str = ""
    return_to: str = ""
    at: str = ""
    notes: str = ""
    line: int = 0


@dataclass
class NodeSpec:
    id: str
    label: str = ""
    use: str = ""
    song: str = ""
    inline_oke: str = ""
    bpm: float | None = None
    key: str = ""
    duration: float | None = None
    cast: str = ""
    chants: list[str] = field(default_factory=list)
    teaches: list[str] = field(default_factory=list)
    hold_raw: str = ""
    hold_bars: int = 0
    difficulty: str = ""
    lyric_pace: str = ""
    role: str = ""
    stage: list[str] = field(default_factory=list)
    notes: str = ""
    expect: ExpectContract | None = None
    line: int = 0
    source_file: str = ""


@dataclass
class VariationSpec:
    id: str
    label: str = ""
    description: str = ""
    picks: dict[str, str] = field(default_factory=dict)
    line: int = 0


@dataclass
class MixGraph:
    title: str = "Untitled Mix"
    start: str = ""
    description: str = ""
    status: str | None = None
    tags: list[str] = field(default_factory=list)
    imports: dict[str, str] = field(default_factory=dict)
    includes: list[str] = field(default_factory=list)
    nodes: dict[str, NodeSpec] = field(default_factory=dict)
    edges: list[EdgeSpec] = field(default_factory=list)
    variations: dict[str, VariationSpec] = field(default_factory=dict)
    source_path: Path | None = None

    def outgoing(self, node_id: str) -> list[EdgeSpec]:
        return [e for e in self.edges if e.source == node_id]

    def incoming(self, node_id: str) -> list[EdgeSpec]:
        return [e for e in self.edges if e.target == node_id]


# ---------------------------------------------------------------------------
# Parser (Single-File + Multi-File .oke Mix Graphs)
# ---------------------------------------------------------------------------

def _strip_quotes(val: str) -> str:
    s = val.strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        return s[1:-1]
    return s


def _split_csv(val: str) -> list[str]:
    out = []
    for part in val.split(","):
        item = _strip_quotes(part).strip()
        if item:
            out.append(item)
    return out


def parse_graph(text: str, *, source_path: Path | None = None, _seen_includes: set[Path] | None = None) -> MixGraph:
    """Parse a `.oke` performance graph (single-file inline or multi-file)."""
    graph = MixGraph(source_path=source_path)
    seen_includes = set(_seen_includes or ())
    if source_path is not None:
        seen_includes.add(source_path.resolve())

    raw_lines = [ln.rstrip("\r\n") for ln in text.splitlines()]
    n = len(raw_lines)
    i = 0

    def err(line_no: int, msg: str) -> ValueError:
        prefix = f"{source_path.name}:" if source_path else ""
        return ValueError(f"{prefix}Line {line_no}: {msg}")

    def parse_edge_block(source_id: str, header_line: str, base_indent: int, start_idx: int) -> tuple[EdgeSpec, int]:
        m = re.fullmatch(r'(\*\s*)?->\s*([A-Za-z_][\w-]*)(?:\s+"([^"]*)")?', header_line.strip())
        if not m:
            raise err(start_idx + 1, f"Invalid edge syntax: {header_line.strip()!r}")
        edge = EdgeSpec(
            source=source_id,
            target=m[2],
            label=m[3] or m[2],
            default=bool(m[1]),
            line=start_idx + 1,
        )
        idx = start_idx + 1
        while idx < n:
            raw = raw_lines[idx]
            stripped = raw.strip()
            if not stripped or stripped.startswith("//"):
                idx += 1
                continue
            indent = len(raw) - len(raw.lstrip(" "))
            if indent <= base_indent:
                break
            if "=" not in stripped:
                raise err(idx + 1, f"Expected key = value in edge block, got {stripped!r}")
            k, v = [p.strip() for p in stripped.split("=", 1)]
            if k == "feel":
                val = _strip_quotes(v).lower()
                if val not in VALID_FEELS:
                    raise err(idx + 1, f"Unsupported feel {val!r}; expected one of {sorted(VALID_FEELS)}")
                edge.feel = val
            elif k == "over":
                edge.over_raw = _strip_quotes(v)
                edge.over_bars = parse_bars_spec(edge.over_raw)
            elif k == "hold":
                edge.hold_raw = _strip_quotes(v)
                edge.hold_bars = parse_bars_spec(edge.hold_raw)
            elif k == "carry":
                edge.carry = [normalize_chant_name(c) for c in _split_csv(v)]
            elif k == "when":
                edge.when = _strip_quotes(v)
            elif k == "key_shift":
                val = _strip_quotes(v).lower()
                if val not in VALID_KEY_SHIFTS:
                    raise err(idx + 1, f"Unsupported key_shift {val!r}")
                edge.key_shift = val
            elif k == "tempo_relation":
                val = _strip_quotes(v).lower()
                if val not in VALID_TEMPO_RELS:
                    raise err(idx + 1, f"Unsupported tempo_relation {val!r}")
                edge.tempo_relation = val
            elif k == "return":
                edge.return_to = _strip_quotes(v)
            elif k == "at":
                edge.at = _strip_quotes(v)
            elif k == "notes":
                edge.notes = _strip_quotes(v)
            elif k == "label":
                edge.label = _strip_quotes(v)
            else:
                raise err(idx + 1, f"Unsupported edge property {k!r}")
            idx += 1
        return edge, idx

    def parse_expect_block(base_indent: int, start_idx: int) -> tuple[ExpectContract, int]:
        contract = ExpectContract()
        idx = start_idx + 1
        while idx < n:
            raw = raw_lines[idx]
            stripped = raw.strip()
            if not stripped or stripped.startswith("//"):
                idx += 1
                continue
            indent = len(raw) - len(raw.lstrip(" "))
            if indent <= base_indent:
                break
            if "=" not in stripped:
                raise err(idx + 1, f"Expected key = value in expect block, got {stripped!r}")
            k, v = [p.strip() for p in stripped.split("=", 1)]
            if k == "max_bpm_ratio":
                contract.max_bpm_ratio = float(v)
            elif k == "max_camelot":
                contract.max_camelot = int(v)
            elif k == "allow_dramatic_key":
                contract.allow_dramatic_key = v.lower() in ("true", "yes", "on", "1")
            elif k == "require_warmed":
                if "|" in v:
                    contract.require_warmed_any = [
                        normalize_chant_name(_strip_quotes(p)) for p in v.split("|") if p.strip()
                    ]
                else:
                    contract.require_warmed_all = [
                        normalize_chant_name(c) for c in _split_csv(v)
                    ]
            elif k == "cast_min":
                contract.cast_min = int(v)
            elif k == "cast_max":
                contract.cast_max = int(v)
            else:
                raise err(idx + 1, f"Unsupported expect property {k!r}")
            idx += 1
        return contract, idx

    while i < n:
        raw = raw_lines[i]
        stripped = raw.strip()
        if not stripped or stripped.startswith("//"):
            i += 1
            continue
        if raw != raw.lstrip(" "):
            raise err(i + 1, f"Unexpected indentation at top level: {stripped!r}")

        # Standard .oke top-level metadata
        if stripped == "star":
            graph.status = "star"
            i += 1
            continue
        if m := re.fullmatch(r"status\s*(?:=\s*|\s+)(.+)", stripped):
            graph.status = _strip_quotes(m[1]).lower()
            i += 1
            continue
        if m := re.fullmatch(r"tags?\s*(?:=\s*|\s+)(.+)", stripped):
            for tag in _split_csv(m[1]):
                if tag.casefold() not in {t.casefold() for t in graph.tags}:
                    graph.tags.append(tag)
            i += 1
            continue

        # Multi-file import & include
        if m := re.fullmatch(r'import\s+([A-Za-z_][\w-]*)\s+from\s+"([^"]+)"', stripped):
            if m[1] in graph.imports:
                raise err(i + 1, f"Duplicate import alias {m[1]!r}")
            graph.imports[m[1]] = m[2]
            i += 1
            continue

        if m := re.fullmatch(r'include\s+"([^"]+)"', stripped):
            inc_rel = m[1]
            graph.includes.append(inc_rel)
            if source_path is None:
                raise err(i + 1, f"Cannot resolve include {inc_rel!r} without source_path")
            inc_path = (source_path.parent / inc_rel).resolve()
            if not inc_path.is_file():
                raise err(i + 1, f"Included graph file not found: {inc_rel}")
            if inc_path not in seen_includes:
                sub = parse_graph(
                    inc_path.read_text(encoding="utf-8"),
                    source_path=inc_path,
                    _seen_includes=seen_includes,
                )
                for k, v in sub.imports.items():
                    graph.imports.setdefault(k, v)
                for nid, nd in sub.nodes.items():
                    if nid in graph.nodes:
                        raise err(i + 1, f"Duplicate node {nid!r} from include {inc_rel!r}")
                    graph.nodes[nid] = nd
                graph.edges.extend(sub.edges)
                for vid, var in sub.variations.items():
                    if vid in graph.variations:
                        raise err(i + 1, f"Duplicate variation {vid!r} from include {inc_rel!r}")
                    graph.variations[vid] = var
                if not graph.start and sub.start:
                    graph.start = sub.start
            i += 1
            continue

        # Header: mix "Title" (or graph "Title")
        if m := re.fullmatch(r'(?:mix|graph)\s+"([^"]+)"', stripped):
            graph.title = m[1]
            i += 1
            while i < n:
                r2 = raw_lines[i]
                s2 = r2.strip()
                if not s2 or s2.startswith("//"):
                    i += 1
                    continue
                if not r2.startswith("  "):
                    break
                if "=" not in s2:
                    raise err(i + 1, f"Expected key = value under mix header, got {s2!r}")
                k, v = [p.strip() for p in s2.split("=", 1)]
                if k == "start":
                    graph.start = _strip_quotes(v)
                elif k == "description":
                    graph.description = _strip_quotes(v)
                else:
                    raise err(i + 1, f"Unsupported mix header setting {k!r}")
                i += 1
            continue

        if m := re.fullmatch(r"start\s*=\s*([A-Za-z_][\w-]*)", stripped):
            graph.start = m[1]
            i += 1
            continue

        # Node block
        if m := re.fullmatch(r'node\s+([A-Za-z_][\w-]*)(?:\s+"([^"]*)")?', stripped):
            nid = m[1]
            if nid in graph.nodes:
                raise err(i + 1, f"Duplicate node {nid!r}")
            node = NodeSpec(
                id=nid,
                label=m[2] or nid,
                line=i + 1,
                source_file=str(source_path) if source_path else "",
            )
            graph.nodes[nid] = node
            i += 1
            while i < n:
                r2 = raw_lines[i]
                s2 = r2.strip()
                if not s2 or s2.startswith("//"):
                    i += 1
                    continue
                indent = len(r2) - len(r2.lstrip(" "))
                if indent == 0:
                    break
                if s2.startswith(("->", "* ->", "*->")):
                    edge, i = parse_edge_block(nid, s2, indent, i)
                    graph.edges.append(edge)
                    continue
                if s2 == "expect":
                    node.expect, i = parse_expect_block(indent, i)
                    continue
                if s2 == "oke":
                    oke_indent = indent
                    i += 1
                    oke_lines = []
                    while i < n:
                        r3 = raw_lines[i]
                        if not r3.strip():
                            oke_lines.append("")
                            i += 1
                            continue
                        ind3 = len(r3) - len(r3.lstrip(" "))
                        if ind3 <= oke_indent:
                            break
                        oke_lines.append(r3)
                        i += 1
                    node.inline_oke = textwrap.dedent("\n".join(oke_lines)).strip() + "\n"
                    continue
                if m2 := re.fullmatch(r'use\s+(?:"([^"]+)"|([A-Za-z_][\w-]*))', s2):
                    if m2[1]:
                        node.use = m2[1]
                    else:
                        alias = m2[2]
                        if alias not in graph.imports:
                            raise err(i + 1, f"Unknown import alias {alias!r}")
                        node.use = graph.imports[alias]
                    i += 1
                    continue
                if "=" not in s2:
                    raise err(i + 1, f"Unsupported node instruction {s2!r}")
                k, v = [p.strip() for p in s2.split("=", 1)]
                if k == "use":
                    raw_u = _strip_quotes(v)
                    node.use = graph.imports.get(raw_u, raw_u)
                elif k == "song":
                    node.song = _strip_quotes(v)
                elif k == "label":
                    node.label = _strip_quotes(v)
                elif k == "bpm":
                    node.bpm = float(v)
                elif k == "key":
                    node.key = _strip_quotes(v)
                elif k == "duration":
                    dur = parse_duration_seconds(_strip_quotes(v))
                    if dur is None:
                        raise err(i + 1, f"Invalid duration {v!r}; use e.g. 240s or 4:00")
                    node.duration = dur
                elif k == "cast":
                    cval = re.sub(r"[^ABCD]", "", _strip_quotes(v).upper())
                    if not cval:
                        raise err(i + 1, f"Invalid cast {v!r}; expected subset of ABCD")
                    node.cast = "".join(sorted(set(cval), key="ABCD".index))
                elif k == "chants":
                    node.chants = [normalize_chant_name(c) for c in _split_csv(v)]
                elif k == "teaches":
                    node.teaches = [normalize_chant_name(c) for c in _split_csv(v)]
                elif k == "hold":
                    node.hold_raw = _strip_quotes(v)
                    node.hold_bars = parse_bars_spec(node.hold_raw)
                elif k == "difficulty":
                    val = _strip_quotes(v).lower()
                    if val not in VALID_DIFFICULTIES:
                        raise err(i + 1, f"Unsupported difficulty {val!r}")
                    node.difficulty = val
                elif k == "lyric_pace":
                    val = _strip_quotes(v).lower()
                    if val not in VALID_LYRIC_PACES:
                        raise err(i + 1, f"Unsupported lyric_pace {val!r}")
                    node.lyric_pace = val
                elif k == "role":
                    val = _strip_quotes(v).lower()
                    if val not in VALID_ROLES:
                        raise err(i + 1, f"Unsupported role {val!r}")
                    node.role = val
                elif k == "stage":
                    node.stage = _split_csv(v)
                elif k == "notes":
                    node.notes = _strip_quotes(v)
                else:
                    raise err(i + 1, f"Unsupported node property {k!r}")
                i += 1
            continue

        # Standalone fork block: fork <node_id>
        if m := re.fullmatch(r"fork\s+([A-Za-z_][\w-]*)", stripped):
            src_id = m[1]
            i += 1
            while i < n:
                r2 = raw_lines[i]
                s2 = r2.strip()
                if not s2 or s2.startswith("//"):
                    i += 1
                    continue
                indent = len(r2) - len(r2.lstrip(" "))
                if indent == 0:
                    break
                if s2.startswith(("->", "* ->", "*->")):
                    edge, i = parse_edge_block(src_id, s2, indent, i)
                    graph.edges.append(edge)
                    continue
                raise err(i + 1, f"Expected edge ('->' or '* ->') inside fork block, got {s2!r}")
            continue

        # Standalone merge / expect block: merge <node_id>
        if m := re.fullmatch(r"merge\s+([A-Za-z_][\w-]*)", stripped):
            nid = m[1]
            contract, i = parse_expect_block(0, i)
            if nid not in graph.nodes:
                raise err(i, f"merge block references unknown node {nid!r}")
            graph.nodes[nid].expect = contract
            continue

        # Named variation block
        if m := re.fullmatch(r'variation\s+([A-Za-z_][\w-]*)(?:\s+"([^"]*)")?', stripped):
            vid = m[1]
            if vid in graph.variations:
                raise err(i + 1, f"Duplicate variation {vid!r}")
            var = VariationSpec(id=vid, label=m[2] or vid, line=i + 1)
            graph.variations[vid] = var
            i += 1
            while i < n:
                r2 = raw_lines[i]
                s2 = r2.strip()
                if not s2 or s2.startswith("//"):
                    i += 1
                    continue
                if not r2.startswith("  "):
                    break
                if m2 := re.fullmatch(r"pick\s+([A-Za-z_][\w-]*(?:@return)?)\s*=\s*([A-Za-z_][\w-]*)", s2):
                    var.picks[m2[1]] = m2[2]
                elif "=" in s2:
                    k, v = [p.strip() for p in s2.split("=", 1)]
                    if k == "description":
                        var.description = _strip_quotes(v)
                    elif k == "label":
                        var.label = _strip_quotes(v)
                    else:
                        raise err(i + 1, f"Unsupported variation property {k!r}")
                else:
                    raise err(i + 1, f"Unsupported variation instruction {s2!r}")
                i += 1
            continue

        raise err(i + 1, f"Unsupported top-level instruction: {stripped!r}")

    if not graph.start and graph.nodes:
        graph.start = next(iter(graph.nodes))
    return graph


def load_graph(path: str | Path) -> MixGraph:
    p = Path(path).resolve()
    return parse_graph(p.read_text(encoding="utf-8"), source_path=p)


# ---------------------------------------------------------------------------
# Karaoke Library & .oke Arrangement Inspector
# ---------------------------------------------------------------------------

@dataclass
class SongMetadata:
    id: str
    title: str
    artist: str
    folder: Path
    bpm: float | None = None
    key: str = ""
    duration: float | None = None
    wpm: float | None = None
    word_level: bool = True
    has_cyrillic: bool = False
    has_parts: bool = False


class LibraryIndex:
    """Reads Songs/*/song.json and Arrangements/**/*.oke from a karaoke library."""

    def __init__(self, root: Path | None):
        self.root = root if (root and root.is_dir()) else None
        self._songs_by_id: dict[str, tuple[Path, dict]] = {}
        self._alias_to_id: dict[str, str] = {}
        self._arrangements: dict[str, Path] = {}
        self._song_meta_cache: dict[str, SongMetadata] = {}
        if self.root:
            self._scan()

    @property
    def available(self) -> bool:
        return self.root is not None

    def _scan(self) -> None:
        songs_dir = self.root / "Songs"
        if songs_dir.is_dir():
            for song_json in sorted(songs_dir.rglob("song.json")):
                try:
                    data = json.loads(song_json.read_text(encoding="utf-8"))
                except Exception:
                    continue
                sid = data.get("id")
                if not isinstance(sid, str):
                    continue
                if "editions" not in data and not sid.startswith("playlist-"):
                    sid = "playlist-" + sid
                folder = song_json.parent
                self._songs_by_id[sid] = (folder, data)
                # Register resolution aliases matching oke.py conventions
                aliases = [
                    sid.lower(),
                    (data.get("id") or "").lower(),
                    (data.get("title") or "").lower(),
                    _compact_slug(data.get("title") or ""),
                    folder.name.lower(),
                    _compact_slug(folder.name),
                ]
                if isinstance(data.get("key"), str):
                    aliases.append(data["key"].lower())
                    aliases.append(_compact_slug(data["key"]))
                for a in aliases:
                    if a and a not in self._alias_to_id:
                        self._alias_to_id[a] = sid

        arr_dir = self.root / "Arrangements"
        if arr_dir.is_dir():
            for oke_file in sorted(arr_dir.rglob("*.oke")):
                rel = str(oke_file.relative_to(arr_dir))
                self._arrangements[rel.lower()] = oke_file
                self._arrangements[oke_file.name.lower()] = oke_file

    def find_arrangement(self, ref: str, *, base_dir: Path | None = None) -> Path | None:
        if not ref:
            return None
        if base_dir:
            cand = (base_dir / ref)
            if cand.is_file():
                return cand.resolve()
        p = Path(ref)
        if p.is_absolute() and p.is_file():
            return p
        if self.root:
            direct = self.root / "Arrangements" / ref
            if direct.is_file():
                return direct.resolve()
            if found := self._arrangements.get(ref.lower()):
                return found.resolve()
        return None

    def find_song_id(self, ref: str) -> str | None:
        if not ref:
            return None
        if ref in self._songs_by_id:
            return ref
        low = ref.lower()
        if low in self._alias_to_id:
            return self._alias_to_id[low]
        slug = _compact_slug(ref)
        if slug in self._alias_to_id:
            return self._alias_to_id[slug]
        return None

    def song_metadata(self, ref: str) -> SongMetadata | None:
        sid = self.find_song_id(ref)
        if not sid:
            return None
        if sid in self._song_meta_cache:
            return self._song_meta_cache[sid]
        folder, data = self._songs_by_id[sid]
        meta = SongMetadata(
            id=sid,
            title=data.get("title") or folder.name,
            artist=data.get("artist") or "",
            folder=folder,
            duration=float(data["seconds"]) if data.get("seconds") else None,
            has_parts=(folder / "parts" / "parts.json").is_file(),
        )
        # Inspect analysis.json (playlist songs) or score.json (edition songs)
        if "analysis" in data and (folder / data["analysis"]).is_file():
            try:
                ad = json.loads((folder / data["analysis"]).read_text(encoding="utf-8"))
                if ad.get("bpm"):
                    meta.bpm = round(float(ad["bpm"]), 2)
                if ad.get("key"):
                    meta.key = str(ad["key"])
                if not meta.duration and ad.get("seconds"):
                    meta.duration = float(ad["seconds"])
                rows = ad.get("rows") or []
                words_total = 0
                sample_text = []
                for r in rows:
                    if isinstance(r, list) and r and isinstance(r[0], list):
                        words_total += len(r[0])
                        if len(sample_text) < 40:
                            sample_text.extend(str(w) for w in r[0])
                joined = " ".join(sample_text)
                meta.has_cyrillic = bool(re.search(r"[\u0400-\u04FF]", joined))
                meta.word_level = True
                if meta.duration and meta.duration > 0 and words_total > 0:
                    meta.wpm = round(words_total / (meta.duration / 60.0), 1)
            except Exception:
                pass
        elif "score" in data and (folder / data["score"]).is_file():
            try:
                sd = json.loads((folder / data["score"]).read_text(encoding="utf-8"))
                bars = sd.get("bars") or []
                if len(bars) >= 2:
                    diffs = [bars[k + 1] - bars[k] for k in range(len(bars) - 1) if bars[k + 1] > bars[k]]
                    if diffs:
                        meta.bpm = round(240.0 / statistics.median(diffs), 2)
                dks = sd.get("detectedKeys") or []
                for dk in dks:
                    kname = dk.get("key") if isinstance(dk, dict) else None
                    if kname and str(kname).lower() != "unknown":
                        meta.key = str(kname)
                        break
                if sd.get("seconds"):
                    meta.duration = float(sd["seconds"])
                lw = sd.get("leadWords") or []
                if lw and isinstance(lw[0], dict):
                    sample = lw[:40]
                    avg_spaces = sum(str(w.get("text", "")).count(" ") for w in sample) / max(1, len(sample))
                    meta.word_level = avg_spaces <= 1.0
                    joined = " ".join(str(w.get("text", "")) for w in sample)
                    meta.has_cyrillic = bool(re.search(r"[\u0400-\u04FF]", joined))
                    words_total = sum(len(str(w.get("text", "")).split()) for w in lw)
                    if meta.duration and meta.duration > 0 and words_total > 0:
                        meta.wpm = round(words_total / (meta.duration / 60.0), 1)
            except Exception:
                pass
        self._song_meta_cache[sid] = meta
        return meta


def inspect_oke_text(text: str, *, directory: Path | None = None) -> dict:
    """Validate `.oke` arrangement text using real `oke.parse()` (or stdlib fallback)."""
    result = {
        "valid": False,
        "error": "",
        "lead": "",
        "cast": "A",
        "chants": [],
        "hold_bars": 0,
    }
    if _oke_mod is not None:
        try:
            lead, _charts, loops, levels = _oke_mod.parse(text, directory=directory)
            mics = {0}
            chants = []
            for lp in loops:
                mics.add(lp.mic)
                if lp.partner:
                    mics.add(lp.partner)
                if lp.choices:
                    for ch in lp.choices:
                        c = normalize_chant_name(ch.recording)
                        if c not in chants:
                            chants.append(c)
                elif lp.recording:
                    c = normalize_chant_name(lp.recording)
                    if c not in chants:
                        chants.append(c)
            for s in levels.get("singers", []):
                mics.add(s["mic"])
                for pt in s.get("partners", []):
                    mics.add(pt)
                for p in s.get("parts", []):
                    if p.startswith("green-") or p in ("chant", "robot"):
                        c = normalize_chant_name(p.replace("green-", ""))
                        if c not in chants and c != "robot":
                            chants.append(c)
            rep = levels.get("repeat")
            holds = levels.get("holds") or []
            hold_bars = (rep[1] - rep[0]) if isinstance(rep, list) and len(rep) == 2 else 0
            if holds:
                hold_bars = max(hold_bars, sum(max(0, h["endBar"] - h["startBar"]) for h in holds))
            result.update(
                valid=True,
                lead=lead,
                cast="".join("ABCD"[m] for m in sorted(mics)),
                chants=chants,
                hold_bars=hold_bars,
            )
            return result
        except Exception as exc:
            result["error"] = str(exc)
            return result

    # Pure-stdlib fallback parser if numpy/oke is unavailable
    mics = set()
    lead = ""
    chants = []
    for raw in text.splitlines():
        s = raw.strip()
        if not s or s.startswith("//"):
            continue
        if m := re.match(r"^A\s+leads\s+([\w-]+)\.", s):
            lead = m[1]
            mics.add("A")
        elif m := re.match(r"^([BCD](?:\s*\+\s*[BCD])*)\s+(?:loops?|sings?)\b", s):
            for ch in re.findall(r"[BCD]", m[1]):
                mics.add(ch)
            if rm := re.search(r"\bin\s+([\w-]+)", s):
                c = normalize_chant_name(rm[1])
                if c not in chants:
                    chants.append(c)
    if not lead:
        result["error"] = "Missing `A leads <recording>.<part>`"
        return result
    result.update(
        valid=True,
        lead=lead,
        cast="".join(sorted(mics, key="ABCD".index)),
        chants=chants,
    )
    return result


# ---------------------------------------------------------------------------
# Enriched Graph, Coherence Audit & Path Resolution
# ---------------------------------------------------------------------------

@dataclass
class ResolvedNodeInfo:
    id: str
    label: str
    recording_id: str = ""
    song_title: str = ""
    artist: str = ""
    arrangement_path: str = ""
    arrangement_text: str = ""
    bpm: float | None = None
    key: str = ""
    camelot: str = "?"
    duration: float | None = None
    cast: str = "A"
    stage_layout: str = "full"
    chants: list[str] = field(default_factory=list)
    teaches: list[str] = field(default_factory=list)
    hold_bars: int = 0
    hold_raw: str = ""
    difficulty: str = "accessible"
    lyric_pace: str = "steady"
    wpm: float | None = None
    role: str = "groove"
    word_level: bool = True
    has_cyrillic: bool = False
    stage: list[str] = field(default_factory=list)
    notes: str = ""
    oke_valid: bool | None = None
    oke_error: str = ""
    library_matched: bool = False


@dataclass
class Diagnostic:
    severity: str  # "error" | "warn" | "info"
    code: str
    message: str
    node_id: str | None = None
    edge: tuple[str, str] | None = None
    line: int = 0

    def to_dict(self) -> dict:
        return {
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
            "node_id": self.node_id,
            "edge": list(self.edge) if self.edge else None,
            "line": self.line,
        }


@dataclass
class EdgeAudit:
    source: str
    target: str
    label: str
    default: bool
    feel: str
    bpm_from: float | None
    bpm_to: float | None
    bpm_ratio: float | None
    bpm_delta_pct: float | None
    tempo_relation: str
    key_from: str
    key_to: str
    camelot_from: str
    camelot_to: str
    camelot_dist: int | None
    harmonic_relation: str
    carry: list[str]
    hold_bars: int
    over_bars: int
    return_to: str
    when: str
    notes: str
    status: str  # "ok" | "warn" | "error"
    diagnostics: list[Diagnostic] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "source": self.source,
            "target": self.target,
            "label": self.label,
            "default": self.default,
            "feel": self.feel,
            "bpm_from": self.bpm_from,
            "bpm_to": self.bpm_to,
            "bpm_ratio": round(self.bpm_ratio, 4) if self.bpm_ratio is not None else None,
            "bpm_delta_pct": round(self.bpm_delta_pct, 1) if self.bpm_delta_pct is not None else None,
            "tempo_relation": self.tempo_relation,
            "key_from": self.key_from,
            "key_to": self.key_to,
            "camelot_from": self.camelot_from,
            "camelot_to": self.camelot_to,
            "camelot_dist": self.camelot_dist,
            "harmonic_relation": self.harmonic_relation,
            "carry": self.carry,
            "hold_bars": self.hold_bars,
            "over_bars": self.over_bars,
            "return_to": self.return_to,
            "when": self.when,
            "notes": self.notes,
            "status": self.status,
            "diagnostics": [d.to_dict() for d in self.diagnostics],
        }


@dataclass
class RemergeAudit:
    node_id: str
    node_label: str
    incoming: list[EdgeAudit]
    warmed_guaranteed: list[str]
    status: str  # "ok" | "warn" | "error"
    diagnostics: list[Diagnostic] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "node_id": self.node_id,
            "node_label": self.node_label,
            "incoming": [e.to_dict() for e in self.incoming],
            "warmed_guaranteed": self.warmed_guaranteed,
            "status": self.status,
            "diagnostics": [d.to_dict() for d in self.diagnostics],
        }


@dataclass
class AuditReport:
    graph: MixGraph
    nodes: dict[str, ResolvedNodeInfo]
    edge_audits: list[EdgeAudit]
    remerges: list[RemergeAudit]
    diagnostics: list[Diagnostic]

    @property
    def errors(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.severity == "error"]

    @property
    def warnings(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.severity == "warn"]

    @property
    def infos(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.severity == "info"]

    @property
    def ok(self) -> bool:
        return not self.errors


@dataclass
class PathStep:
    node_id: str
    edge_from_prev: EdgeAudit | None
    is_splice_return: bool
    warmed_before: list[str]
    warmed_after: list[str]
    singer_notes: list[str]


@dataclass
class ResolvedPath:
    name: str
    label: str
    description: str
    steps: list[PathStep]
    total_duration: float
    bpm_min: float | None
    bpm_max: float | None
    picks: dict[str, str]
    diagnostics: list[Diagnostic]
    score: float


def enrich_nodes(graph: MixGraph, library: LibraryIndex | None) -> tuple[dict[str, ResolvedNodeInfo], list[Diagnostic]]:
    """Resolve `.oke` arrangements and library song metadata for every node."""
    diags: list[Diagnostic] = []
    resolved: dict[str, ResolvedNodeInfo] = {}
    base_dir = graph.source_path.parent if graph.source_path else None

    for nid, nd in graph.nodes.items():
        info = ResolvedNodeInfo(
            id=nid,
            label=nd.label or nid,
            hold_bars=nd.hold_bars,
            hold_raw=nd.hold_raw,
            difficulty=nd.difficulty or "accessible",
            role=nd.role or "groove",
            stage=list(nd.stage),
            notes=nd.notes,
        )
        lead_ref = nd.song
        inferred_cast = ""
        inferred_chants: list[str] = []

        # 1. External .oke arrangement file
        if nd.use:
            arr_path = library.find_arrangement(nd.use, base_dir=base_dir) if library else None
            if arr_path is None and base_dir:
                cand = base_dir / nd.use
                if cand.is_file():
                    arr_path = cand.resolve()
            if arr_path is None:
                diags.append(Diagnostic(
                    "error", "missing_arrangement",
                    f"Node '{nid}' references missing .oke arrangement {nd.use!r}",
                    node_id=nid, line=nd.line,
                ))
            else:
                info.arrangement_path = str(arr_path)
                text = arr_path.read_text(encoding="utf-8")
                info.arrangement_text = text
                parsed = inspect_oke_text(text, directory=arr_path.parent)
                info.oke_valid = parsed["valid"]
                info.oke_error = parsed["error"]
                if not parsed["valid"]:
                    diags.append(Diagnostic(
                        "error", "invalid_oke_arrangement",
                        f"Node '{nid}' arrangement {arr_path.name!r} failed oke.parse(): {parsed['error']}",
                        node_id=nid, line=nd.line,
                    ))
                else:
                    if not lead_ref:
                        lead_ref = parsed["lead"]
                    inferred_cast = parsed["cast"]
                    inferred_chants = list(parsed["chants"])
                    if not info.hold_bars and parsed["hold_bars"]:
                        info.hold_bars = parsed["hold_bars"]
                        info.hold_raw = f"{parsed['hold_bars']} bars (from .oke repeat)"

        # 2. Inline .oke arrangement block (single-file mode)
        elif nd.inline_oke:
            info.arrangement_text = nd.inline_oke
            parsed = inspect_oke_text(nd.inline_oke, directory=base_dir)
            info.oke_valid = parsed["valid"]
            info.oke_error = parsed["error"]
            if not parsed["valid"]:
                diags.append(Diagnostic(
                    "error", "invalid_inline_oke",
                    f"Node '{nid}' inline `oke` block failed oke.parse(): {parsed['error']}",
                    node_id=nid, line=nd.line,
                ))
            else:
                if not lead_ref:
                    lead_ref = parsed["lead"]
                inferred_cast = parsed["cast"]
                inferred_chants = list(parsed["chants"])
                if not info.hold_bars and parsed["hold_bars"]:
                    info.hold_bars = parsed["hold_bars"]

        # 3. Resolve recording metadata from karaoke library
        song_meta = library.song_metadata(lead_ref) if (library and library.available and lead_ref) else None
        if library and library.available and (nd.song or (nd.use and info.oke_valid)) and song_meta is None:
            diags.append(Diagnostic(
                "error", "missing_library_song",
                f"Node '{nid}' could not resolve recording {lead_ref!r} in library {library.root}",
                node_id=nid, line=nd.line,
            ))

        if song_meta is not None:
            info.library_matched = True
            info.recording_id = song_meta.id
            info.song_title = song_meta.title
            info.artist = song_meta.artist
            info.bpm = nd.bpm if nd.bpm is not None else song_meta.bpm
            info.key = nd.key or song_meta.key
            info.duration = nd.duration if nd.duration is not None else song_meta.duration
            info.wpm = song_meta.wpm
            info.word_level = song_meta.word_level
            info.has_cyrillic = song_meta.has_cyrillic
        else:
            info.recording_id = lead_ref or nid
            info.song_title = nd.label or nid
            info.bpm = nd.bpm
            info.key = nd.key
            info.duration = nd.duration

        info.camelot = camelot_code(info.key)
        info.cast = nd.cast or inferred_cast or "A"
        info.stage_layout = stage_layout_for_cast(info.cast)

        # Merge inferred + explicit chants
        merged_chants = list(dict.fromkeys([*inferred_chants, *nd.chants]))
        info.chants = merged_chants
        info.teaches = list(dict.fromkeys([*nd.teaches, *merged_chants])) if nd.teaches else list(merged_chants)

        # Estimate lyric pace if not explicitly declared
        if nd.lyric_pace:
            info.lyric_pace = nd.lyric_pace
        elif info.wpm is not None:
            if info.wpm >= 155:
                info.lyric_pace = "fast"
            elif info.wpm >= 115:
                info.lyric_pace = "dense"
            elif info.wpm <= 45:
                info.lyric_pace = "slow"
            else:
                info.lyric_pace = "steady"

        # Stage graphics auto-diagnostics
        if not info.word_level:
            if "whole-line-lyrics" not in info.stage:
                info.stage.append("whole-line-lyrics")
            diags.append(Diagnostic(
                "info", "stage_whole_line_lyrics",
                f"Node '{nid}' ({info.song_title}) uses whole-line lyric timing rather than per-word highlight.",
                node_id=nid, line=nd.line,
            ))
        if info.has_cyrillic:
            if "cyrillic-font-check" not in info.stage:
                info.stage.append("cyrillic-font-check")
            diags.append(Diagnostic(
                "warn", "stage_cyrillic_font",
                f"Node '{nid}' ({info.song_title}) contains Cyrillic lyrics; verify stage GPU font glyph coverage before arming.",
                node_id=nid, line=nd.line,
            ))

        resolved[nid] = info

    return resolved, diags


def _is_splice_return_edge(graph: MixGraph, edge: EdgeSpec) -> bool:
    """True when edge is explicitly returning from a splice node back to its caller."""
    if edge.feel != "splice":
        return False
    # Check if target already has a splice edge pointing to edge.source
    return any(
        other.source == edge.target and other.target == edge.source and other.feel == "splice"
        for other in graph.edges
    )


def audit_edge(
    graph: MixGraph,
    edge: EdgeSpec,
    nodes: dict[str, ResolvedNodeInfo],
) -> EdgeAudit:
    u = nodes[edge.source]
    v = nodes[edge.target]
    diags: list[Diagnostic] = []

    ratio, pct, detected_rel = tempo_comparison(u.bpm, v.bpm)
    effective_rel = edge.tempo_relation or detected_rel
    cdist, hrel = harmonic_distance(u.key, v.key)

    # 1. Tempo continuity audit
    if pct is not None:
        if edge.feel == "splice":
            if pct > 6.0:
                diags.append(Diagnostic(
                    "error", "splice_tempo_mismatch",
                    f"Splice {edge.source} -> {edge.target} differs by {pct:.1f}% ({u.bpm:.1f} -> {v.bpm:.1f} BPM); "
                    "mid-song splices require <= 6% tempo lock.",
                    edge=(edge.source, edge.target), line=edge.line,
                ))
        elif edge.feel in ("cut", "sharp"):
            if pct > 12.0 and edge.tempo_relation != "reset" and edge.hold_bars < 4:
                diags.append(Diagnostic(
                    "error", "sharp_tempo_shock",
                    f"Sharp cut {edge.source} -> {edge.target} jumps {pct:.1f}% ({u.bpm:.1f} -> {v.bpm:.1f} BPM, {detected_rel}); "
                    "use feel = ramp/loose, add hold >= 4 bars, or mark tempo_relation = reset.",
                    edge=(edge.source, edge.target), line=edge.line,
                ))
            elif pct > 6.0 and edge.tempo_relation != "reset":
                diags.append(Diagnostic(
                    "warn", "cut_tempo_lurch",
                    f"Tight cut {edge.source} -> {edge.target} shifts tempo by {pct:.1f}% ({u.bpm:.1f} -> {v.bpm:.1f} BPM); "
                    "consider a 4-bar ramp or hold for vocal comfort.",
                    edge=(edge.source, edge.target), line=edge.line,
                ))
        elif edge.feel == "ramp":
            if pct > 32.0 and edge.hold_bars < 4 and edge.tempo_relation != "reset":
                diags.append(Diagnostic(
                    "warn", "steep_tempo_ramp",
                    f"Ramp {edge.source} -> {edge.target} spans {pct:.1f}% ({u.bpm:.1f} -> {v.bpm:.1f} BPM); "
                    "add hold >= 4 bars or use feel = loose so singers can re-anchor.",
                    edge=(edge.source, edge.target), line=edge.line,
                ))
            elif pct > 20.0 and edge.over_bars < 4:
                diags.append(Diagnostic(
                    "warn", "short_wide_ramp",
                    f"Ramp {edge.source} -> {edge.target} spans {pct:.1f}% without `over >= 4 bars`; "
                    "specify e.g. `over = 8 bars` for a smooth vocal ease.",
                    edge=(edge.source, edge.target), line=edge.line,
                ))
        elif edge.feel == "loose":
            if pct > 45.0 and edge.tempo_relation != "reset":
                diags.append(Diagnostic(
                    "warn", "wide_loose_jump",
                    f"Loose transition {edge.source} -> {edge.target} spans {pct:.1f}%; "
                    "mark tempo_relation = reset if an intentional breakdown reset.",
                    edge=(edge.source, edge.target), line=edge.line,
                ))

    # 2. Harmonic compatibility audit
    if cdist is not None and cdist >= 3 and hrel != "parallel_lift":
        if edge.key_shift != "dramatic" and edge.feel != "loose":
            diags.append(Diagnostic(
                "warn", "abrupt_key_shift",
                f"Transition {edge.source} -> {edge.target} shifts {u.key} ({u.camelot}) -> {v.key} ({v.camelot}) "
                f"(Camelot distance {cdist}) on feel={edge.feel}; mark `key_shift = dramatic` if intentional or use a loose bridge.",
                edge=(edge.source, edge.target), line=edge.line,
            ))

    # 3. Early-set looseness check
    if u.id == graph.start or u.role == "opener":
        if edge.feel in ("cut", "sharp") and v.difficulty == "challenging" and edge.hold_bars < 4 and v.hold_bars < 4:
            diags.append(Diagnostic(
                "warn", "early_sharp_challenging",
                f"Early transition {edge.source} -> {edge.target} uses feel={edge.feel} into challenging '{v.label}' "
                "without a holding pattern; keep opening transitions loose or add a hold.",
                edge=(edge.source, edge.target), line=edge.line,
            ))

    # 4. Stage cast whiplash check (1-mic full -> 3-4 mic quad on hard cut without hold)
    u_mics = len(set(u.cast))
    v_mics = len(set(v.cast))
    if edge.feel in ("cut", "sharp") and u_mics == 1 and v_mics >= 3 and edge.hold_bars < 4 and v.hold_bars < 4:
        diags.append(Diagnostic(
            "warn", "cast_whiplash",
            f"Hard cut {edge.source} -> {edge.target} jumps from {u_mics} mic ({u.stage_layout}) to {v_mics} mics ({v.stage_layout}) "
            "without a hold/ramp; give incoming singers a hold or ramp to pick up mics.",
            edge=(edge.source, edge.target), line=edge.line,
        ))

    status = "error" if any(d.severity == "error" for d in diags) else (
        "warn" if any(d.severity == "warn" for d in diags) else "ok"
    )
    return EdgeAudit(
        source=edge.source,
        target=edge.target,
        label=edge.label,
        default=edge.default,
        feel=edge.feel,
        bpm_from=u.bpm,
        bpm_to=v.bpm,
        bpm_ratio=ratio,
        bpm_delta_pct=pct,
        tempo_relation=effective_rel,
        key_from=u.key,
        key_to=v.key,
        camelot_from=u.camelot,
        camelot_to=v.camelot,
        camelot_dist=cdist,
        harmonic_relation=hrel,
        carry=list(edge.carry),
        hold_bars=edge.hold_bars,
        over_bars=edge.over_bars,
        return_to=edge.return_to,
        when=edge.when,
        notes=edge.notes,
        status=status,
        diagnostics=diags,
    )


def audit_graph(graph: MixGraph, library: LibraryIndex | None = None) -> AuditReport:
    """Run full structural, library, musical, remerge, and human-singer coherence audit."""
    diags: list[Diagnostic] = []

    # 1. Start node check
    if not graph.nodes:
        diags.append(Diagnostic("error", "empty_graph", "Graph defines no nodes."))
        return AuditReport(graph, {}, [], [], diags)
    if not graph.start or graph.start not in graph.nodes:
        diags.append(Diagnostic("error", "missing_start", f"Start node {graph.start!r} does not exist."))

    # 2. Enrich nodes from .oke files & library
    nodes, node_diags = enrich_nodes(graph, library)
    diags.extend(node_diags)

    # Opening singer-friendliness check
    if graph.start in nodes:
        st = nodes[graph.start]
        if st.difficulty == "challenging":
            diags.append(Diagnostic(
                "warn", "challenging_opener",
                f"Start node '{st.id}' has difficulty=challenging; consider opening with a canonical/accessible song so singers settle in.",
                node_id=st.id,
            ))

    # 3. Edge endpoint & splice target checks
    valid_edges: list[EdgeSpec] = []
    for e in graph.edges:
        ok_edge = True
        if e.source not in graph.nodes:
            diags.append(Diagnostic("error", "unknown_edge_source", f"Edge source {e.source!r} not declared.", line=e.line))
            ok_edge = False
        if e.target not in graph.nodes:
            diags.append(Diagnostic("error", "unknown_edge_target", f"Edge target {e.target!r} not declared.", edge=(e.source, e.target), line=e.line))
            ok_edge = False
        if e.feel == "splice":
            if e.return_to and e.return_to not in graph.nodes:
                diags.append(Diagnostic("error", "unknown_splice_return", f"Splice return target {e.return_to!r} not declared.", edge=(e.source, e.target), line=e.line))
                ok_edge = False
            elif not e.return_to and not _is_splice_return_edge(graph, e):
                # Default splice return is back to source
                e.return_to = e.source
        if ok_edge:
            valid_edges.append(e)

    # 4. Fork default validation (every node with 2+ outgoing non-return edges needs exactly one `*`)
    out_by_node: dict[str, list[EdgeSpec]] = defaultdict(list)
    for e in valid_edges:
        out_by_node[e.source].append(e)

    for nid, outs in out_by_node.items():
        if len(outs) >= 2:
            defaults = [e for e in outs if e.default]
            if len(defaults) == 0:
                diags.append(Diagnostic(
                    "error", "missing_fork_default",
                    f"Fork node '{nid}' has {len(outs)} outgoing branches but none marked default with `* ->`.",
                    node_id=nid, line=graph.nodes[nid].line,
                ))
            elif len(defaults) > 1:
                diags.append(Diagnostic(
                    "error", "multiple_fork_defaults",
                    f"Fork node '{nid}' marks {len(defaults)} branches with `* ->`; mark exactly one default.",
                    node_id=nid, line=graph.nodes[nid].line,
                ))
            non_splice_outs = [e for e in outs if e.feel != "splice"]
            if non_splice_outs and not any(e.default for e in non_splice_outs):
                # If the only default is a splice, warn so return exit is unambiguous
                if len(non_splice_outs) > 1:
                    diags.append(Diagnostic(
                        "warn", "splice_is_default",
                        f"Fork node '{nid}' marks a splice edge as default; when returning from the splice, "
                        "an unambiguous non-splice default exit is recommended.",
                        node_id=nid, line=graph.nodes[nid].line,
                    ))

    # 5. Reachability & unbounded cycle detection (ignoring bounded splice return edges)
    if graph.start in graph.nodes:
        adj: dict[str, list[str]] = defaultdict(list)
        dag_adj: dict[str, list[str]] = defaultdict(list)
        for e in valid_edges:
            adj[e.source].append(e.target)
            if not _is_splice_return_edge(graph, e):
                dag_adj[e.source].append(e.target)
            if e.feel == "splice" and e.return_to and e.return_to != e.source:
                adj[e.target].append(e.return_to)

        reachable = set()
        q = deque([graph.start])
        while q:
            cur = q.popleft()
            if cur in reachable:
                continue
            reachable.add(cur)
            for nxt in adj.get(cur, ()):
                if nxt not in reachable:
                    q.append(nxt)

        for nid in graph.nodes:
            if nid not in reachable:
                diags.append(Diagnostic(
                    "error", "unreachable_node",
                    f"Node '{nid}' is unreachable from start node '{graph.start}'.",
                    node_id=nid, line=graph.nodes[nid].line,
                ))

        # Cycle check on non-splice-return DAG edges
        color: dict[str, int] = {nid: 0 for nid in graph.nodes}
        stack: list[str] = []

        def dfs_cycle(u: str) -> None:
            color[u] = 1
            stack.append(u)
            for v in dag_adj.get(u, ()):
                if color[v] == 1:
                    cyc = stack[stack.index(v):] + [v]
                    diags.append(Diagnostic(
                        "error", "unbounded_cycle",
                        f"Unbounded cycle detected: {' -> '.join(cyc)}. "
                        "Use `feel = splice` with `return = <node>` for bounded mid-song detours.",
                        node_id=v,
                    ))
                elif color[v] == 0:
                    dfs_cycle(v)
            stack.pop()
            color[u] = 2

        for nid in graph.nodes:
            if color[nid] == 0:
                dfs_cycle(nid)

    # 6. Per-edge musical coherence audit
    edge_audits: list[EdgeAudit] = []
    edge_audit_map: dict[tuple[str, str], EdgeAudit] = {}
    for e in valid_edges:
        ea = audit_edge(graph, e, nodes)
        edge_audits.append(ea)
        edge_audit_map[(e.source, e.target)] = ea
        diags.extend(ea.diagnostics)

    # 7. Path-level singer experience & guaranteed warm-up computation (dataflow over DAG)
    # Compute guaranteed warmed chants arriving at each node (intersection across all incoming paths)
    # and check cold-start challenging drops along paths.
    guaranteed_before: dict[str, set[str]] = {}
    possible_before: dict[str, set[str]] = defaultdict(set)
    if graph.start in graph.nodes and not any(d.code == "unbounded_cycle" for d in diags):
        # Topological order over dag_adj
        indeg: dict[str, int] = {nid: 0 for nid in graph.nodes}
        for e in valid_edges:
            if not _is_splice_return_edge(graph, e):
                indeg[e.target] += 1
        topo: list[str] = []
        q = deque([nid for nid, deg in indeg.items() if deg == 0])
        while q:
            u = q.popleft()
            topo.append(u)
            for e in out_by_node.get(u, ()):
                if _is_splice_return_edge(graph, e):
                    continue
                indeg[e.target] -= 1
                if indeg[e.target] == 0:
                    q.append(e.target)

        # Propagate guaranteed warmed chants (intersection of all incoming paths)
        incoming_non_return: dict[str, list[EdgeSpec]] = defaultdict(list)
        for e in valid_edges:
            if not _is_splice_return_edge(graph, e):
                incoming_non_return[e.target].append(e)

        guaranteed_after: dict[str, set[str]] = {}
        for nid in topo:
            incs = [e for e in incoming_non_return.get(nid, ()) if e.source in guaranteed_after]
            if nid == graph.start or not incs:
                g_in: set[str] = set()
            else:
                # Chants guaranteed on every incoming edge (source's after + edge.carry)
                per_inc = [guaranteed_after[e.source] | set(e.carry) for e in incs]
                g_in = set.intersection(*per_inc) if per_inc else set()
                for s in per_inc:
                    possible_before[nid] |= s
            guaranteed_before[nid] = g_in
            guaranteed_after[nid] = g_in | set(nodes[nid].teaches) | set(nodes[nid].chants)

        # Check every node for cold drop into challenging/fast material on ANY incoming edge
        for nid, nd_info in nodes.items():
            if nid == graph.start:
                continue
            needs_warmup = nd_info.difficulty == "challenging" or nd_info.lyric_pace == "fast"
            if not needs_warmup:
                continue
            for e in incoming_non_return.get(nid, ()):
                if e.source not in guaranteed_after:
                    continue
                warmed_here = guaranteed_after[e.source] | set(e.carry)
                shared_warm = bool(warmed_here & set(nd_info.chants)) if nd_info.chants else False
                has_runway = (nd_info.hold_bars >= 4) or (e.hold_bars >= 4) or (e.feel == "loose")
                if not shared_warm and not has_runway:
                    diags.append(Diagnostic(
                        "warn", "cold_challenging_drop",
                        f"Edge {e.source} -> {nid} drops a cold singer into {nd_info.difficulty}/{nd_info.lyric_pace} "
                        f"'{nd_info.label}' with no warmed chant overlap and no hold >= 4 bars.",
                        node_id=nid, edge=(e.source, nid), line=e.line,
                    ))

    # 8. Remerge (join node) audit & explicit `expect` contract verification
    remerges: list[RemergeAudit] = []
    in_edges_by_node: dict[str, list[EdgeSpec]] = defaultdict(list)
    for e in valid_edges:
        if not _is_splice_return_edge(graph, e):
            in_edges_by_node[e.target].append(e)

    for nid, inc_specs in in_edges_by_node.items():
        node_spec = graph.nodes[nid]
        if len(inc_specs) < 2 and node_spec.expect is None:
            continue
        inc_audits = [edge_audit_map[(e.source, e.target)] for e in inc_specs]
        r_diags: list[Diagnostic] = []
        contract = node_spec.expect
        warmed_g = sorted(guaranteed_before.get(nid, set()))

        if contract is not None:
            for e_spec, ea in zip(inc_specs, inc_audits):
                if contract.max_bpm_ratio is not None and ea.bpm_ratio is not None:
                    if ea.bpm_ratio > contract.max_bpm_ratio + 1e-6:
                        r_diags.append(Diagnostic(
                            "error", "remerge_bpm_contract",
                            f"Remerge '{nid}' expects max_bpm_ratio <= {contract.max_bpm_ratio:.2f}, "
                            f"but {ea.source} -> {nid} has ratio {ea.bpm_ratio:.2f} ({ea.bpm_delta_pct:.1f}%, {ea.tempo_relation}).",
                            node_id=nid, edge=(ea.source, nid), line=e_spec.line,
                        ))
                if contract.max_camelot is not None and ea.camelot_dist is not None:
                    dramatic_ok = contract.allow_dramatic_key and e_spec.key_shift == "dramatic"
                    if ea.camelot_dist > contract.max_camelot and not dramatic_ok:
                        r_diags.append(Diagnostic(
                            "error", "remerge_key_contract",
                            f"Remerge '{nid}' expects max_camelot <= {contract.max_camelot}, "
                            f"but {ea.source} -> {nid} has Camelot distance {ea.camelot_dist} ({ea.camelot_from} -> {ea.camelot_to}).",
                            node_id=nid, edge=(ea.source, nid), line=e_spec.line,
                        ))
                src_mics = len(set(nodes[ea.source].cast))
                if contract.cast_min is not None and src_mics < contract.cast_min:
                    r_diags.append(Diagnostic(
                        "error", "remerge_cast_min",
                        f"Remerge '{nid}' expects incoming cast_min >= {contract.cast_min}, "
                        f"but '{ea.source}' has cast {nodes[ea.source].cast} ({src_mics} mic).",
                        node_id=nid, edge=(ea.source, nid), line=e_spec.line,
                    ))
                if contract.cast_max is not None and src_mics > contract.cast_max:
                    r_diags.append(Diagnostic(
                        "error", "remerge_cast_max",
                        f"Remerge '{nid}' expects incoming cast_max <= {contract.cast_max}, "
                        f"but '{ea.source}' has cast {nodes[ea.source].cast} ({src_mics} mics).",
                        node_id=nid, edge=(ea.source, nid), line=e_spec.line,
                    ))

            g_set = set(warmed_g)
            if contract.require_warmed_any and not (g_set & set(contract.require_warmed_any)):
                r_diags.append(Diagnostic(
                    "error", "remerge_warmup_contract",
                    f"Remerge '{nid}' requires at least one of {contract.require_warmed_any} warmed on all incoming paths; "
                    f"guaranteed warmed set is {warmed_g}.",
                    node_id=nid, line=node_spec.line,
                ))
            for req in contract.require_warmed_all:
                if req not in g_set:
                    r_diags.append(Diagnostic(
                        "error", "remerge_warmup_contract",
                        f"Remerge '{nid}' requires chant {req!r} warmed on all incoming paths; "
                        f"guaranteed warmed set is {warmed_g}.",
                        node_id=nid, line=node_spec.line,
                    ))

        diags.extend(r_diags)
        r_status = "error" if (r_diags or any(ea.status == "error" for ea in inc_audits)) else (
            "warn" if any(ea.status == "warn" for ea in inc_audits) else "ok"
        )
        remerges.append(RemergeAudit(
            node_id=nid,
            node_label=nodes[nid].label,
            incoming=inc_audits,
            warmed_guaranteed=warmed_g,
            status=r_status,
            diagnostics=r_diags,
        ))

    # 9. Validate named variations
    for vid, var in graph.variations.items():
        for fk, target in var.picks.items():
            base_fk = fk[:-7] if fk.endswith("@return") else fk
            if base_fk not in graph.nodes:
                diags.append(Diagnostic(
                    "error", "variation_unknown_fork",
                    f"Variation '{vid}' picks from unknown fork node {base_fk!r}.",
                    line=var.line,
                ))
                continue
            outs = [e.target for e in out_by_node.get(base_fk, ())]
            if target not in outs:
                diags.append(Diagnostic(
                    "error", "variation_invalid_target",
                    f"Variation '{vid}' picks {base_fk} = {target}, but valid targets are {outs}.",
                    node_id=base_fk, line=var.line,
                ))

    return AuditReport(graph=graph, nodes=nodes, edge_audits=edge_audits, remerges=remerges, diagnostics=diags)


# ---------------------------------------------------------------------------
# Path Resolution & Enumeration
# ---------------------------------------------------------------------------

def _edge_audit_lookup(report: AuditReport) -> dict[tuple[str, str], EdgeAudit]:
    return {(ea.source, ea.target): ea for ea in report.edge_audits}


def _evaluate_path_steps(
    report: AuditReport,
    seq: list[tuple[str, EdgeAudit | None, bool]],
    *,
    name: str,
    label: str,
    description: str,
    picks: dict[str, str],
) -> ResolvedPath:
    steps: list[PathStep] = []
    warmed: set[str] = set()
    p_diags: list[Diagnostic] = []
    total_dur = 0.0
    bpms: list[float] = []
    consec_hard = 0

    for idx, (nid, ea, is_ret) in enumerate(seq):
        nd = report.nodes[nid]
        before = sorted(warmed)
        notes: list[str] = []

        if ea is not None:
            for c in ea.carry:
                warmed.add(c)
            p_diags.extend(ea.diagnostics)
            if ea.tempo_relation in ("half_time", "double_time") and ea.bpm_delta_pct is not None and ea.bpm_delta_pct <= 10.0:
                notes.append(f"{ea.tempo_relation.replace('_', '-')} lock ({ea.bpm_delta_pct:.1f}%)")
            elif ea.bpm_delta_pct is not None and ea.bpm_delta_pct <= 4.0:
                notes.append(f"tight tempo lock ({ea.bpm_delta_pct:.1f}%)")
            if ea.harmonic_relation in ("same_key", "relative_key", "parallel_lift", "adjacent_fifth"):
                notes.append(f"harmonic {ea.harmonic_relation.replace('_', ' ')} ({ea.camelot_from}->{ea.camelot_to})")
            if ea.carry:
                notes.append(f"carries {', '.join(ea.carry)}")
            if ea.notes:
                notes.append(ea.notes)

        if is_ret:
            notes.append("returns from mid-song splice to finish final chorus")
        else:
            if nd.duration:
                total_dur += nd.duration
            if nd.bpm:
                bpms.append(nd.bpm)

            # Singer warmth & fatigue checks along this concrete path
            if idx > 0 and (nd.difficulty == "challenging" or nd.lyric_pace == "fast"):
                overlap = sorted(warmed & set(nd.chants))
                if overlap:
                    notes.append(f"chants already warmed: {', '.join(overlap)}")
                elif nd.hold_bars >= 4 or (ea and ea.hold_bars >= 4):
                    notes.append(f"hold runway ({max(nd.hold_bars, ea.hold_bars if ea else 0)} bars) lets singer lock in")
            if nd.hold_bars > 0:
                notes.append(f"hold {nd.hold_raw or f'{nd.hold_bars} bars'}")
            if nd.notes:
                notes.append(nd.notes)
            if nd.has_cyrillic:
                notes.append("Cyrillic stage font check")
                p_diags.append(Diagnostic(
                    "warn", "path_cyrillic_font",
                    f"Path includes Cyrillic node '{nid}' ({nd.song_title}); confirm stage font glyphs.",
                    node_id=nid,
                ))

            # Consecutive high-difficulty fatigue check
            if nd.difficulty == "challenging" or (nd.wpm is not None and nd.wpm >= 165):
                consec_hard += 1
                if consec_hard >= 3 and nd.hold_bars < 4:
                    p_diags.append(Diagnostic(
                        "warn", "vocal_fatigue_streak",
                        f"3+ consecutive high-intensity vocal tracks ending at '{nid}' ({nd.label}); consider a canonical breather or hold.",
                        node_id=nid,
                    ))
            else:
                consec_hard = 0

            warmed |= set(nd.teaches) | set(nd.chants)

        steps.append(PathStep(
            node_id=nid,
            edge_from_prev=ea,
            is_splice_return=is_ret,
            warmed_before=before,
            warmed_after=sorted(warmed),
            singer_notes=notes,
        ))

    # Deduplicate diagnostics
    seen_d = set()
    uniq_diags = []
    for d in p_diags:
        key = (d.severity, d.code, d.message)
        if key not in seen_d:
            seen_d.add(key)
            uniq_diags.append(d)

    # Transparent coherence score out of 100 (explicit penalty table: -20/error, -5/warn)
    errs = sum(1 for d in uniq_diags if d.severity == "error")
    warns = sum(1 for d in uniq_diags if d.severity == "warn")
    score = max(0.0, 100.0 - errs * 20.0 - warns * 5.0)

    return ResolvedPath(
        name=name,
        label=label,
        description=description,
        steps=steps,
        total_duration=total_dur,
        bpm_min=min(bpms) if bpms else None,
        bpm_max=max(bpms) if bpms else None,
        picks=dict(picks),
        diagnostics=uniq_diags,
        score=score,
    )


def resolve_path(
    report: AuditReport,
    *,
    variation: str | None = None,
    picks: dict[str, str] | None = None,
) -> ResolvedPath:
    """Resolve a named variation and/or explicit fork picks into a linear setlist."""
    graph = report.graph
    eff_picks: dict[str, str] = {}
    name = "default"
    label = f"{graph.title} — Default (*)"
    description = graph.description

    if variation:
        if variation not in graph.variations:
            raise ValueError(f"Unknown variation {variation!r}. Available: {sorted(graph.variations)}")
        var = graph.variations[variation]
        eff_picks.update(var.picks)
        name = var.id
        label = var.label
        description = var.description or graph.description
    if picks:
        eff_picks.update(picks)
        if not variation:
            name = "custom"
            label = f"{graph.title} — Custom Picks"

    ea_map = _edge_audit_lookup(report)
    seq: list[tuple[str, EdgeAudit | None, bool]] = [(graph.start, None, False)]
    cur = graph.start
    used_splices: set[tuple[str, str]] = set()
    visited_linear: set[str] = {cur}
    steps_guard = 0

    while steps_guard < len(graph.nodes) * 3 + 4:
        steps_guard += 1
        outs = [e for e in graph.outgoing(cur) if not _is_splice_return_edge(graph, e)]
        if not outs:
            break

        # Check if we just returned from a splice on `cur`
        is_post_splice = any(src == cur for src, _ in used_splices)
        pick_key = f"{cur}@return" if (is_post_splice and f"{cur}@return" in eff_picks) else cur
        chosen_target = eff_picks.get(pick_key)

        avail = [e for e in outs if (e.source, e.target) not in used_splices]
        if is_post_splice:
            avail = [e for e in avail if e.feel != "splice"]
        if not avail:
            break

        chosen: EdgeSpec | None = None
        if chosen_target:
            chosen = next((e for e in avail if e.target == chosen_target), None)
            if chosen is None and not is_post_splice:
                raise ValueError(f"Invalid pick {pick_key}={chosen_target}; valid targets: {[e.target for e in avail]}")
        if chosen is None:
            chosen = next((e for e in avail if e.default), avail[0])

        ea = ea_map[(chosen.source, chosen.target)]
        if chosen.feel == "splice":
            used_splices.add((chosen.source, chosen.target))
            seq.append((chosen.target, ea, False))
            ret_node = chosen.return_to or chosen.source
            # Synthetic return audit (inverse of splice edge)
            ret_ea = EdgeAudit(
                source=chosen.target,
                target=ret_node,
                label=f"Return to {report.nodes[ret_node].label}",
                default=True,
                feel="splice",
                bpm_from=report.nodes[chosen.target].bpm,
                bpm_to=report.nodes[ret_node].bpm,
                bpm_ratio=ea.bpm_ratio,
                bpm_delta_pct=ea.bpm_delta_pct,
                tempo_relation=ea.tempo_relation,
                key_from=report.nodes[chosen.target].key,
                key_to=report.nodes[ret_node].key,
                camelot_from=report.nodes[chosen.target].camelot,
                camelot_to=report.nodes[ret_node].camelot,
                camelot_dist=ea.camelot_dist,
                harmonic_relation=ea.harmonic_relation,
                carry=list(chosen.carry),
                hold_bars=0,
                over_bars=0,
                return_to="",
                when="",
                notes="Drop back into parent track after bridge splice",
                status=ea.status,
                diagnostics=[],
            )
            seq.append((ret_node, ret_ea, True))
            cur = ret_node
        else:
            if chosen.target in visited_linear:
                break
            visited_linear.add(chosen.target)
            seq.append((chosen.target, ea, False))
            cur = chosen.target

    return _evaluate_path_steps(report, seq, name=name, label=label, description=description, picks=eff_picks)


def enumerate_paths(report: AuditReport, *, limit: int = 200) -> list[ResolvedPath]:
    """Enumerate all valid acyclic paths (including optional single-visit splices)."""
    graph = report.graph
    if not graph.start or graph.start not in graph.nodes:
        return []
    ea_map = _edge_audit_lookup(report)
    results: list[ResolvedPath] = []

    def dfs(
        cur: str,
        seq: list[tuple[str, EdgeAudit | None, bool]],
        visited_linear: set[str],
        used_splices: set[tuple[str, str]],
        picks: dict[str, str],
    ) -> None:
        if len(results) >= limit:
            return
        outs = [e for e in graph.outgoing(cur) if not _is_splice_return_edge(graph, e)]
        is_post_splice = any(src == cur for src, _ in used_splices)
        avail = [e for e in outs if (e.source, e.target) not in used_splices]
        if is_post_splice:
            avail = [e for e in avail if e.feel != "splice"]
        if not avail:
            idx = len(results) + 1
            results.append(_evaluate_path_steps(
                report, seq,
                name=f"path-{idx}",
                label=f"Path {idx}",
                description="",
                picks=picks,
            ))
            return

        # Order default edge first so path-1 is always the default path
        ordered = sorted(avail, key=lambda e: (not e.default, e.line))
        for e in ordered:
            ea = ea_map[(e.source, e.target)]
            new_picks = dict(picks)
            if len(outs) >= 2:
                pk = f"{cur}@return" if is_post_splice else cur
                new_picks[pk] = e.target
            if e.feel == "splice":
                ret_node = e.return_to or e.source
                ret_ea = EdgeAudit(
                    source=e.target, target=ret_node, label=f"Return to {report.nodes[ret_node].label}",
                    default=True, feel="splice",
                    bpm_from=report.nodes[e.target].bpm, bpm_to=report.nodes[ret_node].bpm,
                    bpm_ratio=ea.bpm_ratio, bpm_delta_pct=ea.bpm_delta_pct, tempo_relation=ea.tempo_relation,
                    key_from=report.nodes[e.target].key, key_to=report.nodes[ret_node].key,
                    camelot_from=report.nodes[e.target].camelot, camelot_to=report.nodes[ret_node].camelot,
                    camelot_dist=ea.camelot_dist, harmonic_relation=ea.harmonic_relation,
                    carry=list(e.carry), hold_bars=0, over_bars=0, return_to="", when="",
                    notes="Return from bridge splice", status=ea.status, diagnostics=[],
                )
                dfs(
                    ret_node,
                    [*seq, (e.target, ea, False), (ret_node, ret_ea, True)],
                    visited_linear,
                    used_splices | {(e.source, e.target)},
                    new_picks,
                )
            else:
                if e.target in visited_linear:
                    continue
                dfs(
                    e.target,
                    [*seq, (e.target, ea, False)],
                    visited_linear | {e.target},
                    used_splices,
                    new_picks,
                )

    dfs(graph.start, [(graph.start, None, False)], {graph.start}, set(), {})
    return results


# ---------------------------------------------------------------------------
# Exports & Renderers (PerformancePlaylist JSON, Markdown, Mermaid, DOT, HTML)
# ---------------------------------------------------------------------------

def export_playlist(report: AuditReport, resolved: ResolvedPath) -> dict:
    """Export a resolved variation in `PerformancePlaylist` session format."""
    entries = []
    for idx, step in enumerate(resolved.steps):
        if step.is_splice_return:
            # Spliced return stays within the parent playback item; record cue metadata on previous item
            if entries:
                entries[-1].setdefault("graphMeta", {})["spliceReturnTo"] = step.node_id
            continue
        nd = report.nodes[step.node_id]
        # Deterministic UUID5 per (variation, idx, node_id) for clean reproducible diffs
        item_id = uuid.uuid5(uuid.NAMESPACE_URL, f"oke-graph:{resolved.name}:{idx}:{step.node_id}").hex
        piece_name = Path(nd.arrangement_path).name if nd.arrangement_path else (f"{nd.id}.oke" if nd.arrangement_text else None)
        entry = {
            "id": item_id,
            "song": nd.recording_id,
            "label": nd.label,
            "targets": {},
            "version": "",
            "piece": piece_name,
            "pieceTitle": nd.label if piece_name else None,
            "pieceText": nd.arrangement_text or None,
            "sourceTitle": nd.song_title or nd.label,
            "bpm": nd.bpm,
            "graphMeta": {
                "nodeId": nd.id,
                "role": nd.role,
                "key": nd.key,
                "camelot": nd.camelot,
                "cast": nd.cast,
                "stageLayout": nd.stage_layout,
                "difficulty": nd.difficulty,
                "holdBars": nd.hold_bars,
                "chants": nd.chants,
                "warmedBefore": step.warmed_before,
                "transitionFromPrev": step.edge_from_prev.to_dict() if step.edge_from_prev else None,
                "singerNotes": step.singer_notes,
            },
        }
        entries.append(entry)

    return {
        "entries": entries,
        "current": entries[0]["id"] if entries else None,
        "autoAdvance": True,
        "graph": {
            "title": report.graph.title,
            "variation": resolved.name,
            "label": resolved.label,
            "description": resolved.description,
            "picks": resolved.picks,
            "score": resolved.score,
            "totalDurationSeconds": round(resolved.total_duration, 1),
        },
    }


def _fmt_dur(seconds: float | None) -> str:
    if not seconds:
        return "—"
    s = int(round(seconds))
    return f"{s // 60}:{s % 60:02d}"


def render_markdown(report: AuditReport, resolved: ResolvedPath) -> str:
    """Render a human-readable Markdown setlist sheet with transition cues & singer notes."""
    lines = [
        f"# {resolved.label}",
        "",
    ]
    if resolved.description:
        lines.extend([resolved.description, ""])
    lines.extend([
        f"- **Graph:** {report.graph.title}",
        f"- **Variation:** `{resolved.name}`",
        f"- **Coherence Score:** {resolved.score:.0f}/100 ({len(resolved.diagnostics)} notes/warnings)",
        f"- **Estimated Duration:** {_fmt_dur(resolved.total_duration)}",
        f"- **Tempo Range:** {resolved.bpm_min:.1f}–{resolved.bpm_max:.1f} BPM" if resolved.bpm_min else "- **Tempo Range:** —",
        "",
        "| # | Node | BPM | Key | Cast | Transition | Warmed Chants | Singer & Operator Notes |",
        "|---:|---|---:|---|---|---|---|---|",
    ])
    for i, step in enumerate(resolved.steps, 1):
        nd = report.nodes[step.node_id]
        bpm_s = f"{nd.bpm:.1f}" if nd.bpm else "—"
        key_s = f"{nd.key} ({nd.camelot})" if nd.key else "—"
        cast_s = f"`{nd.cast}` ({nd.stage_layout})"
        if step.edge_from_prev is None:
            tr_s = "**Start**"
        elif step.is_splice_return:
            tr_s = "↩ splice return"
        else:
            ea = step.edge_from_prev
            dpct = f"{ea.bpm_delta_pct:.1f}%" if ea.bpm_delta_pct is not None else "?"
            tr_s = f"`{ea.feel}` ({dpct}, {ea.harmonic_relation.replace('_', ' ')})"
        warm_s = ", ".join(step.warmed_after) if step.warmed_after else "—"
        note_s = "; ".join(step.singer_notes) if step.singer_notes else "—"
        title_s = f"{nd.label} *(return)*" if step.is_splice_return else f"**{nd.label}**"
        lines.append(f"| {i} | {title_s} | {bpm_s} | {key_s} | {cast_s} | {tr_s} | {warm_s} | {note_s} |")

    if resolved.diagnostics:
        lines.extend(["", "## Path Diagnostics", ""])
        for d in resolved.diagnostics:
            lines.append(f"- **[{d.severity.upper()}]** `{d.code}`: {d.message}")
    lines.append("")
    return "\n".join(lines)


def _mermaid_escape(text: str) -> str:
    return text.replace('"', "'").replace("\n", " ")


def render_mermaid(report: AuditReport, *, direction: str = "TD") -> str:
    """Render the mix graph as a Mermaid flowchart (safe quoted labels)."""
    graph = report.graph
    remerge_ids = {r.node_id for r in report.remerges if len(r.incoming) >= 2}
    lines = [
        f"```mermaid",
        f"flowchart {direction}",
    ]
    for nid, nd in report.nodes.items():
        bpm_s = f"{nd.bpm:.0f} BPM" if nd.bpm else "? BPM"
        key_s = f"{nd.camelot}" if nd.camelot != "?" else nd.key
        tag = " ★" if nid == graph.start else (" ⊕" if nid in remerge_ids else "")
        lbl = _mermaid_escape(f"{nd.label}{tag} | {bpm_s} · {key_s} · {nd.cast}")
        lines.append(f'  {nid}["{lbl}"]')

    lines.append("")
    for ea in report.edge_audits:
        dpct = f"{ea.bpm_delta_pct:.0f}%" if ea.bpm_delta_pct is not None else ""
        elbl = _mermaid_escape(f"{'* ' if ea.default else ''}{ea.feel} {dpct}".strip())
        if ea.feel == "splice":
            lines.append(f'  {ea.source} -. "{elbl} (splice)" .-> {ea.target}')
            if ea.return_to:
                lines.append(f'  {ea.target} -. "return" .-> {ea.return_to}')
        elif ea.default:
            lines.append(f'  {ea.source} ==>|"{elbl}"| {ea.target}')
        else:
            lines.append(f'  {ea.source} -->|"{elbl}"| {ea.target}')

    # Subtle role-based classes
    lines.extend([
        "",
        "  classDef opener fill:#1e3a5f,stroke:#38bdf8,color:#f8fafc;",
        "  classDef remerge fill:#3b2612,stroke:#f59e0b,color:#fef3c7;",
        "  classDef closer fill:#14382b,stroke:#10b981,color:#ecfdf5;",
        "  classDef splice fill:#3b1838,stroke:#e879f9,color:#fdf4ff;",
    ])
    for nid, nd in report.nodes.items():
        if nid == graph.start or nd.role == "opener":
            lines.append(f"  class {nid} opener;")
        elif nd.role == "splice":
            lines.append(f"  class {nid} splice;")
        elif not graph.outgoing(nid) or nd.role == "closer":
            lines.append(f"  class {nid} closer;")
        elif nid in remerge_ids:
            lines.append(f"  class {nid} remerge;")
    lines.append("```")
    return "\n".join(lines) + "\n"


def render_dot(report: AuditReport) -> str:
    """Render the mix graph as Graphviz DOT."""
    graph = report.graph
    remerge_ids = {r.node_id for r in report.remerges if len(r.incoming) >= 2}
    lines = [
        f'digraph "{_mermaid_escape(graph.title)}" {{',
        '  rankdir=TB;',
        '  bgcolor="#141518";',
        '  node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=10, color="#334155", fillcolor="#1e2026", fontcolor="#f1f5f9"];',
        '  edge [fontname="Helvetica", fontsize=9, fontcolor="#cbd5e1", color="#64748b"];',
    ]
    for nid, nd in report.nodes.items():
        bpm_s = f"{nd.bpm:.1f} BPM" if nd.bpm else "? BPM"
        fill = "#1e3a5f" if nid == graph.start else (
            "#3b2612" if nid in remerge_ids else (
                "#3b1838" if nd.role == "splice" else (
                    "#14382b" if not graph.outgoing(nid) else "#1e2026"
                )
            )
        )
        stroke = "#38bdf8" if nid == graph.start else ("#f59e0b" if nid in remerge_ids else "#475569")
        lbl = _mermaid_escape(f"{nd.label}\\n{bpm_s} · {nd.key} ({nd.camelot}) · {nd.cast}")
        lines.append(f'  {nid} [label="{lbl}", fillcolor="{fill}", color="{stroke}"];')
    for ea in report.edge_audits:
        dpct = f" {ea.bpm_delta_pct:.1f}%" if ea.bpm_delta_pct is not None else ""
        lbl = _mermaid_escape(f"{'* ' if ea.default else ''}{ea.feel}{dpct}")
        if ea.feel == "splice":
            lines.append(f'  {ea.source} -> {ea.target} [label="{lbl}", style=dashed, color="#e879f9"];')
            if ea.return_to:
                lines.append(f'  {ea.target} -> {ea.return_to} [label="return", style=dotted, color="#e879f9"];')
        elif ea.default:
            lines.append(f'  {ea.source} -> {ea.target} [label="{lbl}", penwidth=2.4, color="#f59e0b"];')
        else:
            lines.append(f'  {ea.source} -> {ea.target} [label="{lbl}", style=dashed, color="#94a3b8"];')
    lines.append("}")
    return "\n".join(lines) + "\n"


def _compute_dag_layers(report: AuditReport) -> dict[str, tuple[int, int]]:
    """Assign (layer, slot_index) coordinates for clean top-down SVG layout."""
    graph = report.graph
    layer: dict[str, int] = {nid: 0 for nid in graph.nodes}
    # Longest-path layering from start over non-return edges
    if graph.start in graph.nodes:
        for _ in range(len(graph.nodes)):
            changed = False
            for e in graph.edges:
                if _is_splice_return_edge(graph, e):
                    continue
                if e.source in layer and e.target in layer:
                    target_l = layer[e.source] + 1
                    if target_l > layer[e.target]:
                        layer[e.target] = target_l
                        changed = True
            if not changed:
                break
    by_layer: dict[int, list[str]] = defaultdict(list)
    for nid in graph.nodes:
        by_layer[layer[nid]].append(nid)
    coords: dict[str, tuple[int, int]] = {}
    for l_idx, nids in sorted(by_layer.items()):
        for slot, nid in enumerate(nids):
            coords[nid] = (l_idx, slot)
    return coords


def render_html(report: AuditReport) -> str:
    """Render a zero-dependency dark Ableton-aesthetic interactive HTML graph explorer."""
    graph = report.graph
    coords = _compute_dag_layers(report)
    remerge_ids = {r.node_id for r in report.remerges if len(r.incoming) >= 2}

    variations_payload = {}
    # Always include default (*)
    default_res = resolve_path(report)
    variations_payload["__default__"] = {
        "id": "__default__",
        "label": "Default (*) Path",
        "description": "Zero-intervention auto-followed path using `*` defaults at every fork.",
        "picks": default_res.picks,
        "score": default_res.score,
        "duration": default_res.total_duration,
        "steps": [
            {
                "nodeId": s.node_id,
                "isSpliceReturn": s.is_splice_return,
                "warmedBefore": s.warmed_before,
                "warmedAfter": s.warmed_after,
                "singerNotes": s.singer_notes,
                "edge": s.edge_from_prev.to_dict() if s.edge_from_prev else None,
            }
            for s in default_res.steps
        ],
    }
    for vid, var in graph.variations.items():
        res = resolve_path(report, variation=vid)
        variations_payload[vid] = {
            "id": vid,
            "label": var.label,
            "description": var.description,
            "picks": var.picks,
            "score": res.score,
            "duration": res.total_duration,
            "steps": [
                {
                    "nodeId": s.node_id,
                    "isSpliceReturn": s.is_splice_return,
                    "warmedBefore": s.warmed_before,
                    "warmedAfter": s.warmed_after,
                    "singerNotes": s.singer_notes,
                    "edge": s.edge_from_prev.to_dict() if s.edge_from_prev else None,
                }
                for s in res.steps
            ],
        }

    payload = {
        "title": graph.title,
        "description": graph.description,
        "start": graph.start,
        "tags": graph.tags,
        "nodes": {
            nid: {
                "id": nid,
                "label": nd.label,
                "songTitle": nd.song_title,
                "artist": nd.artist,
                "recordingId": nd.recording_id,
                "arrangement": Path(nd.arrangement_path).name if nd.arrangement_path else ("inline .oke" if nd.arrangement_text else "raw recording"),
                "pieceText": nd.arrangement_text or None,
                "bpm": nd.bpm,
                "key": nd.key,
                "camelot": nd.camelot,
                "duration": nd.duration,
                "cast": nd.cast,
                "stageLayout": nd.stage_layout,
                "chants": nd.chants,
                "teaches": nd.teaches,
                "holdBars": nd.hold_bars,
                "holdRaw": nd.hold_raw,
                "difficulty": nd.difficulty,
                "lyricPace": nd.lyric_pace,
                "wpm": nd.wpm,
                "role": nd.role,
                "wordLevel": nd.word_level,
                "hasCyrillic": nd.has_cyrillic,
                "stage": nd.stage,
                "notes": nd.notes,
                "isRemerge": nid in remerge_ids,
                "layer": coords[nid][0],
                "slot": coords[nid][1],
            }
            for nid, nd in report.nodes.items()
        },
        "edges": [ea.to_dict() for ea in report.edge_audits],
        "remerges": [r.to_dict() for r in report.remerges],
        "diagnostics": [d.to_dict() for d in report.diagnostics],
        "variations": variations_payload,
    }
    data_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    esc_title = html_lib.escape(graph.title)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc_title} — .oke Performance Graph Explorer</title>
<style>
  :root {{
    --bg: #121316; --panel: #1b1d22; --card: #23262e; --border: #2f3440;
    --text: #eceff4; --muted: #9aa3b2; --amber: #f59e0b; --cyan: #38bdf8;
    --green: #10b981; --rose: #f43f5e; --purple: #e879f9;
    --micA: #3b82f6; --micB: #ef4444; --micC: #eab308; --micD: #22c55e;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: ui-sans-serif, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: var(--bg); color: var(--text); }}
  header {{ display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; padding: 14px 20px; background: var(--panel); border-bottom: 1px solid var(--border); }}
  header h1 {{ margin: 0; font-size: 18px; letter-spacing: 0.2px; }}
  header .sub {{ font-size: 12px; color: var(--muted); margin-top: 2px; }}
  .pill {{ display: inline-flex; align-items: center; gap: 6px; padding: 3px 9px; border-radius: 999px; font-size: 11px; font-weight: 600; background: var(--card); border: 1px solid var(--border); }}
  .pill.ok {{ border-color: var(--green); color: var(--green); }}
  .pill.warn {{ border-color: var(--amber); color: var(--amber); }}
  .pill.err {{ border-color: var(--rose); color: var(--rose); }}
  .toolbar {{ display: flex; flex-wrap: wrap; gap: 8px; padding: 10px 20px; background: #16181d; border-bottom: 1px solid var(--border); align-items: center; }}
  .btn {{ background: var(--card); color: var(--text); border: 1px solid var(--border); border-radius: 6px; padding: 6px 11px; font-size: 12px; cursor: pointer; transition: 0.15s; }}
  .btn:hover {{ border-color: var(--cyan); }}
  .btn.active {{ background: #1e3346; border-color: var(--cyan); color: #e0f2fe; font-weight: 600; }}
  .btn.export {{ margin-left: auto; border-color: var(--amber); color: var(--amber); }}
  main {{ display: grid; grid-template-columns: minmax(420px, 1.35fr) minmax(380px, 1fr); gap: 0; height: calc(100vh - 112px); }}
  @media (max-width: 1024px) {{ main {{ grid-template-columns: 1fr; height: auto; }} }}
  .graph-pane {{ overflow: auto; padding: 16px; border-right: 1px solid var(--border); background: radial-gradient(circle at 20% 10%, #1a1d26, #121316 70%); }}
  .side-pane {{ overflow: auto; padding: 16px 20px; display: flex; flex-direction: column; gap: 14px; }}
  .panel {{ background: var(--panel); border: 1px solid var(--border); border-radius: 8px; padding: 12px 14px; }}
  .panel h2 {{ margin: 0 0 8px 0; font-size: 13px; text-transform: uppercase; letter-spacing: 0.7px; color: var(--muted); }}
  .step-card {{ background: var(--card); border: 1px solid var(--border); border-left: 3px solid var(--cyan); border-radius: 6px; padding: 9px 11px; margin-bottom: 8px; }}
  .step-card.splice {{ border-left-color: var(--purple); }}
  .step-top {{ display: flex; justify-content: space-between; align-items: baseline; gap: 8px; }}
  .step-title {{ font-weight: 600; font-size: 13px; }}
  .meta {{ font-size: 11px; color: var(--muted); display: flex; flex-wrap: wrap; gap: 8px; margin-top: 4px; }}
  .mic-dot {{ display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 2px; vertical-align: middle; }}
  .edge-tag {{ font-size: 11px; color: var(--amber); margin-bottom: 4px; }}
  .note {{ font-size: 11px; color: #cbd5e1; margin-top: 4px; }}
  .fork-row {{ display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-bottom: 6px; font-size: 12px; }}
  .fork-row select {{ background: var(--card); color: var(--text); border: 1px solid var(--border); border-radius: 5px; padding: 4px 8px; font-size: 12px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 11px; }}
  th, td {{ text-align: left; padding: 5px 6px; border-bottom: 1px solid var(--border); }}
  th {{ color: var(--muted); font-weight: 600; }}
  svg.dag {{ display: block; min-width: 680px; }}
  .node-box {{ cursor: pointer; transition: 0.15s; }}
  .node-box:hover rect {{ stroke: var(--cyan); stroke-width: 2.2; }}
  .spark {{ width: 100%; height: 76px; background: var(--card); border-radius: 6px; border: 1px solid var(--border); }}
</style>
</head>
<body>
<header>
  <div>
    <h1 id="mixTitle">{esc_title}</h1>
    <div class="sub" id="mixDesc"></div>
  </div>
  <div id="auditBadges"></div>
</header>
<div class="toolbar" id="varBar"></div>
<main>
  <section class="graph-pane">
    <svg id="dagSvg" class="dag"></svg>
  </section>
  <section class="side-pane">
    <div class="panel">
      <h2>Live Fork Arming (Interactive Overrides)</h2>
      <div id="forkControls"></div>
    </div>
    <div class="panel">
      <h2>Tempo Arc & Variation Summary</h2>
      <div id="varStats" class="meta" style="margin-bottom:8px;"></div>
      <svg id="bpmSpark" class="spark"></svg>
    </div>
    <div class="panel">
      <h2>Setlist Timeline & Singer Notes</h2>
      <div id="timeline"></div>
    </div>
    <div class="panel">
      <h2>Remerge Coherence Audit</h2>
      <div id="remergeTable"></div>
    </div>
  </section>
</main>
<script>
const GRAPH = {data_json};
const MIC_COLORS = {{ A: '#3b82f6', B: '#ef4444', C: '#eab308', D: '#22c55e' }};
let activeVarId = Object.keys(GRAPH.variations)[1] || '__default__';
let customPicks = {{ ...GRAPH.variations[activeVarId].picks }};

function fmtDur(s) {{
  if (!s) return '—';
  const r = Math.round(s);
  return Math.floor(r/60) + ':' + String(r%60).padStart(2, '0');
}}
function castDots(cast) {{
  return (cast || 'A').split('').map(m => `<span class="mic-dot" style="background:${{MIC_COLORS[m]||'#94a3b8'}}" title="Mic ${{m}}"></span>`).join('') + ' ' + (cast || 'A');
}}

function outgoing(nid) {{ return GRAPH.edges.filter(e => e.source === nid); }}

function resolveWithPicks(picks) {{
  const seq = [{{ nodeId: GRAPH.start, edge: null, isSpliceReturn: false }}];
  let cur = GRAPH.start;
  const usedSplices = new Set();
  const visited = new Set([cur]);
  for (let guard = 0; guard < Object.keys(GRAPH.nodes).length * 3 + 4; guard++) {{
    const outs = outgoing(cur);
    if (!outs.length) break;
    const postSplice = [...usedSplices].some(k => k.startsWith(cur + '->'));
    const avail = outs.filter(e => !usedSplices.has(e.source + '->' + e.target) && (!postSplice || e.feel !== 'splice'));
    if (!avail.length) break;
    const pkey = (postSplice && picks[cur + '@return']) ? (cur + '@return') : cur;
    const want = picks[pkey];
    let chosen = want ? avail.find(e => e.target === want) : null;
    if (!chosen) chosen = avail.find(e => e.default) || avail[0];
    if (chosen.feel === 'splice') {{
      usedSplices.add(chosen.source + '->' + chosen.target);
      seq.push({{ nodeId: chosen.target, edge: chosen, isSpliceReturn: false }});
      const ret = chosen.return_to || chosen.source;
      seq.push({{ nodeId: ret, edge: {{ ...chosen, source: chosen.target, target: ret, label: 'Return' }}, isSpliceReturn: true }});
      cur = ret;
    }} else {{
      if (visited.has(chosen.target)) break;
      visited.add(chosen.target);
      seq.push({{ nodeId: chosen.target, edge: chosen, isSpliceReturn: false }});
      cur = chosen.target;
    }}
  }}
  // Compute warmed chants along sequence
  const warmed = new Set();
  return seq.map(st => {{
    const nd = GRAPH.nodes[st.nodeId];
    const before = [...warmed];
    if (st.edge && st.edge.carry) st.edge.carry.forEach(c => warmed.add(c));
    if (!st.isSpliceReturn) {{
      (nd.teaches || []).forEach(c => warmed.add(c));
      (nd.chants || []).forEach(c => warmed.add(c));
    }}
    return {{ ...st, warmedBefore: before, warmedAfter: [...warmed] }};
  }});
}}

function renderHeader() {{
  document.getElementById('mixDesc').textContent = GRAPH.description || '';
  const errs = GRAPH.diagnostics.filter(d => d.severity === 'error').length;
  const warns = GRAPH.diagnostics.filter(d => d.severity === 'warn').length;
  document.getElementById('auditBadges').innerHTML =
    `<span class="pill ${{errs ? 'err' : 'ok'}}">${{errs ? errs + ' Errors' : 'Valid Graph'}}</span> ` +
    `<span class="pill ${{warns ? 'warn' : 'ok'}}">${{warns}} Warnings</span> ` +
    `<span class="pill">${{Object.keys(GRAPH.nodes).length}} Nodes · ${{GRAPH.edges.length}} Edges</span>`;
}}

function renderVarBar() {{
  const bar = document.getElementById('varBar');
  bar.innerHTML = '';
  Object.values(GRAPH.variations).forEach(v => {{
    const b = document.createElement('button');
    b.className = 'btn' + (activeVarId === v.id ? ' active' : '');
    b.textContent = v.label;
    b.onclick = () => {{ activeVarId = v.id; customPicks = {{ ...v.picks }}; updateAll(); }};
    bar.appendChild(b);
  }});
  const exp = document.createElement('button');
  exp.className = 'btn export';
  exp.textContent = 'Download Playlist JSON';
  exp.onclick = () => {{
    const steps = resolveWithPicks(customPicks);
    const entries = steps.filter(s => !s.isSpliceReturn).map((s, idx) => {{
      const nd = GRAPH.nodes[s.nodeId];
      return {{ id: `${{activeVarId}}-${{idx}}-${{nd.id}}`, song: nd.recordingId, label: nd.label, targets: {{}}, version: '', piece: nd.pieceText ? nd.arrangement : null, pieceTitle: nd.pieceText ? nd.label : null, pieceText: nd.pieceText, sourceTitle: nd.songTitle, bpm: nd.bpm }};
    }});
    const blob = new Blob([JSON.stringify({{ entries, current: entries[0]?.id || null }}, null, 2)], {{ type: 'application/json' }});
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = (activeVarId || 'mix') + '-playlist.json';
    a.click();
  }};
  bar.appendChild(exp);
}}

function renderForkControls() {{
  const box = document.getElementById('forkControls');
  box.innerHTML = '';
  const forks = Object.values(GRAPH.nodes).filter(nd => outgoing(nd.id).length >= 2);
  forks.forEach(nd => {{
    const outs = outgoing(nd.id);
    const row = document.createElement('div');
    row.className = 'fork-row';
    const lbl = document.createElement('span');
    lbl.style.minWidth = '155px';
    lbl.innerHTML = `<strong>${{nd.label}}</strong>:`;
    const sel = document.createElement('select');
    outs.forEach(e => {{
      const opt = document.createElement('option');
      opt.value = e.target;
      opt.textContent = (e.default ? '★ ' : '') + e.label + ` (${{e.feel}})`;
      sel.appendChild(opt);
    }});
    const def = outs.find(e => e.default) || outs[0];
    sel.value = customPicks[nd.id] || def.target;
    sel.onchange = () => {{ activeVarId = '__custom__'; customPicks[nd.id] = sel.value; updateAll(); }};
    row.appendChild(lbl);
    row.appendChild(sel);
    box.appendChild(row);
    // If splice is chosen on this node, also show return exit picker
    const chosenEdge = outs.find(e => e.target === sel.value);
    if (chosenEdge && chosenEdge.feel === 'splice') {{
      const nonSplice = outs.filter(e => e.feel !== 'splice');
      if (nonSplice.length > 1) {{
        const rrow = document.createElement('div');
        rrow.className = 'fork-row';
        rrow.style.paddingLeft = '18px';
        const rlbl = document.createElement('span');
        rlbl.style.minWidth = '137px';
        rlbl.innerHTML = `<em>↩ after splice:</em>`;
        const rsel = document.createElement('select');
        nonSplice.forEach(e => {{
          const opt = document.createElement('option');
          opt.value = e.target;
          opt.textContent = (e.default ? '★ ' : '') + e.label;
          rsel.appendChild(opt);
        }});
        const rdef = nonSplice.find(e => e.default) || nonSplice[0];
        rsel.value = customPicks[nd.id + '@return'] || rdef.target;
        rsel.onchange = () => {{ activeVarId = '__custom__'; customPicks[nd.id + '@return'] = rsel.value; updateAll(); }};
        rrow.appendChild(rlbl);
        rrow.appendChild(rsel);
        box.appendChild(rrow);
      }}
    }}
  }});
}}

function renderDag(steps) {{
  const svg = document.getElementById('dagSvg');
  const activeNodes = new Set(steps.map(s => s.nodeId));
  const activeEdges = new Set(steps.filter(s => s.edge).map(s => s.edge.source + '->' + s.edge.target));

  const layers = {{}};
  Object.values(GRAPH.nodes).forEach(nd => {{
    (layers[nd.layer] = layers[nd.layer] || []).push(nd);
  }});
  const nodeW = 196, nodeH = 54, gapX = 22, gapY = 44;
  const maxCols = Math.max(...Object.values(layers).map(a => a.length));
  const width = Math.max(680, maxCols * (nodeW + gapX) + 40);
  const numLayers = Object.keys(layers).length;
  const height = numLayers * (nodeH + gapY) + 40;
  svg.setAttribute('viewBox', `0 0 ${{width}} ${{height}}`);
  svg.setAttribute('width', width);
  svg.setAttribute('height', height);

  const pos = {{}};
  Object.entries(layers).forEach(([l, arr]) => {{
    const rowW = arr.length * nodeW + (arr.length - 1) * gapX;
    const x0 = (width - rowW) / 2;
    const y = 20 + Number(l) * (nodeH + gapY);
    arr.forEach((nd, i) => {{ pos[nd.id] = {{ x: x0 + i * (nodeW + gapX), y }}; }});
  }});

  let html = `<defs>
    <marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M 0 1 L 10 5 L 0 9 z" fill="#64748b"/></marker>
    <marker id="arrAct" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M 0 1 L 10 5 L 0 9 z" fill="#38bdf8"/></marker>
    <marker id="arrSpl" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M 0 1 L 10 5 L 0 9 z" fill="#e879f9"/></marker>
  </defs>`;

  GRAPH.edges.forEach(e => {{
    const a = pos[e.source], b = pos[e.target];
    if (!a || !b) return;
    const isAct = activeEdges.has(e.source + '->' + e.target);
    const x1 = a.x + nodeW / 2, y1 = a.y + nodeH;
    const x2 = b.x + nodeW / 2, y2 = b.y;
    const midY = (y1 + y2) / 2;
    const stroke = isAct ? (e.feel === 'splice' ? '#e879f9' : '#38bdf8') : (e.default ? '#f59e0b' : '#475569');
    const sw = isAct ? 2.8 : (e.default ? 1.8 : 1.2);
    const dash = e.feel === 'splice' ? '5,4' : (e.default || isAct ? '' : '3,3');
    const marker = isAct ? (e.feel === 'splice' ? 'url(#arrSpl)' : 'url(#arrAct)') : 'url(#arr)';
    html += `<path d="M ${{x1}} ${{y1}} C ${{x1}} ${{midY}}, ${{x2}} ${{midY}}, ${{x2}} ${{y2}}" fill="none" stroke="${{stroke}}" stroke-width="${{sw}}" stroke-dasharray="${{dash}}" marker-end="${{marker}}" opacity="${{isAct ? 1 : 0.6}}"/>`;
  }});

  Object.values(GRAPH.nodes).forEach(nd => {{
    const p = pos[nd.id];
    const isAct = activeNodes.has(nd.id);
    const fill = isAct ? '#1b2b3d' : '#1e2026';
    const stroke = isAct ? '#38bdf8' : (nd.isRemerge ? '#f59e0b' : '#334155');
    const bpmTxt = nd.bpm ? nd.bpm.toFixed(0) + ' BPM' : '?';
    const sub = `${{bpmTxt}} · ${{nd.camelot}} · ${{nd.cast}} · ${{nd.difficulty}}`;
    html += `<g class="node-box" data-id="${{nd.id}}" transform="translate(${{p.x}},${{p.y}})">
      <rect width="${{nodeW}}" height="${{nodeH}}" rx="7" fill="${{fill}}" stroke="${{stroke}}" stroke-width="${{isAct ? 2.2 : 1.2}}"/>
      <text x="10" y="21" fill="#f8fafc" font-size="11.5" font-weight="600">${{nd.label.slice(0, 26)}}</text>
      <text x="10" y="38" fill="#94a3b8" font-size="10">${{sub}}</text>
    </g>`;
  }});
  svg.innerHTML = html;
}}

function renderTimelineAndSpark(steps) {{
  const linear = steps.filter(s => !s.isSpliceReturn);
  const totalDur = linear.reduce((acc, s) => acc + (GRAPH.nodes[s.nodeId].duration || 0), 0);
  const bpms = linear.map(s => GRAPH.nodes[s.nodeId].bpm).filter(Boolean);
  document.getElementById('varStats').innerHTML =
    `<span><strong>${{linear.length}}</strong> songs</span>` +
    `<span>Duration: <strong>${{fmtDur(totalDur)}}</strong></span>` +
    `<span>BPM: <strong>${{Math.min(...bpms).toFixed(0)}}–${{Math.max(...bpms).toFixed(0)}}</strong></span>`;

  // Sparkline
  const sp = document.getElementById('bpmSpark');
  const w = 360, h = 72, pad = 12;
  const minB = Math.min(...bpms, 65), maxB = Math.max(...bpms, 155);
  const pts = linear.map((s, i) => {{
    const x = pad + (linear.length > 1 ? i * (w - 2 * pad) / (linear.length - 1) : 0);
    const b = GRAPH.nodes[s.nodeId].bpm || 100;
    const y = h - pad - ((b - minB) / Math.max(1, maxB - minB)) * (h - 2 * pad);
    return {{ x, y, b, lbl: GRAPH.nodes[s.nodeId].label }};
  }});
  const poly = pts.map(p => `${{p.x.toFixed(1)}},${{p.y.toFixed(1)}}`).join(' ');
  sp.setAttribute('viewBox', `0 0 ${{w}} ${{h}}`);
  sp.innerHTML = `<polyline points="${{poly}}" fill="none" stroke="#38bdf8" stroke-width="2.2"/>` +
    pts.map(p => `<circle cx="${{p.x}}" cy="${{p.y}}" r="3.5" fill="#f59e0b"><title>${{p.lbl}}: ${{p.b.toFixed(1)}} BPM</title></circle>`).join('');

  // Timeline cards
  const tl = document.getElementById('timeline');
  tl.innerHTML = steps.map((s, idx) => {{
    const nd = GRAPH.nodes[s.nodeId];
    const e = s.edge;
    const eLine = e ? `<div class="edge-tag">↓ ${{s.isSpliceReturn ? '↩ splice return' : e.feel}} · ${{e.bpm_delta_pct != null ? e.bpm_delta_pct.toFixed(1) + '% (' + e.tempo_relation + ')' : ''}} · ${{e.camelot_from}}→${{e.camelot_to}} (${{e.harmonic_relation.replace('_',' ')}})${{e.carry && e.carry.length ? ' · carry: ' + e.carry.join(', ') : ''}}</div>` : '';
    const notes = [];
    if (nd.holdRaw) notes.push('Hold: ' + nd.holdRaw);
    if (nd.notes) notes.push(nd.notes);
    if (e && e.notes) notes.push(e.notes);
    if (nd.hasCyrillic) notes.push('⚠ Cyrillic lyrics (check stage font)');
    return `<div class="step-card ${{s.isSpliceReturn || nd.role==='splice' ? 'splice' : ''}}">
      ${{eLine}}
      <div class="step-top">
        <span class="step-title">${{idx + 1}}. ${{nd.label}}${{s.isSpliceReturn ? ' (Return)' : ''}}</span>
        <span class="pill">${{nd.bpm ? nd.bpm.toFixed(1) + ' BPM' : '—'}} · ${{nd.camelot}}</span>
      </div>
      <div class="meta">
        <span>${{castDots(nd.cast)}} (${{nd.stageLayout}})</span>
        <span>${{nd.key || '?'}}</span>
        <span>${{fmtDur(nd.duration)}}</span>
        <span>${{nd.difficulty}}</span>
        <span>warmed: ${{s.warmedAfter.length ? s.warmedAfter.join(', ') : '—'}}</span>
      </div>
      ${{notes.length ? `<div class="note">${{notes.join(' · ')}}</div>` : ''}}
    </div>`;
  }}).join('');
}}

function renderRemerges() {{
  const box = document.getElementById('remergeTable');
  if (!GRAPH.remerges.length) {{ box.innerHTML = '<div class="meta">No multi-branch remerge points.</div>'; return; }}
  box.innerHTML = GRAPH.remerges.map(r => `
    <div style="margin-bottom:10px;">
      <div style="font-size:12px;font-weight:600;margin-bottom:4px;">⊕ ${{r.node_label}} <span class="pill ${{r.status==='error'?'err':(r.status==='warn'?'warn':'ok')}}">${{r.status.toUpperCase()}}</span></div>
      <div class="meta" style="margin-bottom:4px;">Guaranteed warmed on all paths: ${{r.warmed_guaranteed.length ? r.warmed_guaranteed.join(', ') : 'none'}}</div>
      <table>
        <thead><tr><th>Incoming</th><th>Feel</th><th>BPM Δ</th><th>Key</th><th>Status</th></tr></thead>
        <tbody>
          ${{r.incoming.map(e => `<tr>
            <td>${{e.source}}</td><td>${{e.feel}}</td>
            <td>${{e.bpm_delta_pct != null ? e.bpm_delta_pct.toFixed(1) + '% (' + e.tempo_relation + ')' : '—'}}</td>
            <td>${{e.camelot_from}}→${{e.camelot_to}}</td>
            <td><span class="pill ${{e.status==='error'?'err':(e.status==='warn'?'warn':'ok')}}">${{e.status}}</span></td>
          </tr>`).join('')}}
        </tbody>
      </table>
    </div>`).join('');
}}

function updateAll() {{
  const steps = resolveWithPicks(customPicks);
  renderVarBar();
  renderForkControls();
  renderDag(steps);
  renderTimelineAndSpark(steps);
}}

renderHeader();
renderRemerges();
updateAll();
</script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# CLI Entry Point
# ---------------------------------------------------------------------------

def _parse_pick_args(items: list[str]) -> dict[str, str]:
    picks: dict[str, str] = {}
    for item in items:
        if "=" not in item:
            raise ValueError(f"Expected FORK=TARGET in --pick, got {item!r}")
        k, v = item.split("=", 1)
        picks[k.strip()] = v.strip()
    return picks


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        prog="oke-graph",
        description="Validate, resolve, audit, and render branching .oke performance graphs.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    def add_common(p):
        p.add_argument("file", help="Path to .oke performance graph file")
        p.add_argument(
            "--library",
            default=str(DEFAULT_LIBRARY),
            help=f"Karaoke library directory (default: {DEFAULT_LIBRARY}; pass '' to disable)",
        )

    p_val = sub.add_parser("validate", help="Validate structure, library refs, and musical coherence")
    add_common(p_val)
    p_val.add_argument("--json", action="store_true", help="Output machine-readable JSON")
    p_val.add_argument("--strict", action="store_true", help="Treat warnings as errors")

    p_paths = sub.add_parser("paths", help="Enumerate all valid paths through the graph")
    add_common(p_paths)
    p_paths.add_argument("--limit", type=int, default=100, help="Maximum paths to enumerate")
    p_paths.add_argument("--json", action="store_true", help="Output JSON")

    p_res = sub.add_parser("resolve", help="Resolve a variation or explicit fork picks into a setlist")
    add_common(p_res)
    p_res.add_argument("--variation", default=None, help="Named variation ID")
    p_res.add_argument("--pick", action="append", default=[], help="Override fork choice: FORK=TARGET (repeatable)")
    p_res.add_argument("--export-playlist", default=None, help="Write PerformancePlaylist JSON to path")
    p_res.add_argument("--out-md", default=None, help="Write Markdown setlist sheet to path")
    p_res.add_argument("--json", action="store_true", help="Print resolved setlist JSON to stdout")

    p_ren = sub.add_parser("render", help="Render Mermaid, Graphviz DOT, and/or interactive HTML explorer")
    add_common(p_ren)
    p_ren.add_argument("--mermaid", default=None, help="Write Mermaid flowchart Markdown to path")
    p_ren.add_argument("--dot", default=None, help="Write Graphviz DOT to path")
    p_ren.add_argument("--html", default=None, help="Write interactive single-file HTML explorer to path")

    args = parser.parse_args(argv)
    lib_root = Path(args.library) if args.library else None
    library = LibraryIndex(lib_root) if (lib_root and lib_root.is_dir()) else None

    try:
        graph = load_graph(args.file)
    except Exception as exc:
        print(f"Parse error: {exc}", file=sys.stderr)
        return 2

    report = audit_graph(graph, library)

    if args.cmd == "validate":
        if args.json:
            out = {
                "title": graph.title,
                "ok": report.ok and (not args.strict or not report.warnings),
                "nodes": len(report.nodes),
                "edges": len(report.edge_audits),
                "remerges": [r.to_dict() for r in report.remerges],
                "variations": sorted(graph.variations),
                "diagnostics": [d.to_dict() for d in report.diagnostics],
            }
            print(json.dumps(out, indent=2, ensure_ascii=False))
        else:
            print(f"Mix Graph: {graph.title}")
            print(f"  Nodes: {len(report.nodes)} | Edges: {len(report.edge_audits)} | "
                  f"Remerges: {len(report.remerges)} | Variations: {len(graph.variations)}")
            if library and library.available:
                matched = sum(1 for n in report.nodes.values() if n.library_matched)
                print(f"  Library: {library.root} ({matched}/{len(report.nodes)} recordings verified)")
            for r in report.remerges:
                print(f"  Remerge ⊕ {r.node_id} [{r.status.upper()}]: {len(r.incoming)} incoming branches | "
                      f"guaranteed warmed: {', '.join(r.warmed_guaranteed) or 'none'}")
            for d in report.diagnostics:
                loc = f" [{d.node_id}]" if d.node_id else (f" [{d.edge[0]}->{d.edge[1]}]" if d.edge else "")
                print(f"  {d.severity.upper():5s} {d.code}{loc}: {d.message}")
            print(f"Result: {'OK' if report.ok else 'FAILED'} "
                  f"({len(report.errors)} errors, {len(report.warnings)} warnings, {len(report.infos)} info)")
        if not report.ok or (args.strict and report.warnings):
            return 1
        return 0

    if not report.ok:
        for d in report.errors:
            print(f"ERROR {d.code}: {d.message}", file=sys.stderr)
        return 1

    if args.cmd == "paths":
        paths = enumerate_paths(report, limit=args.limit)
        if args.json:
            print(json.dumps([
                {
                    "name": p.name,
                    "score": p.score,
                    "duration": round(p.total_duration, 1),
                    "bpm_min": p.bpm_min,
                    "bpm_max": p.bpm_max,
                    "picks": p.picks,
                    "nodes": [s.node_id + ("(ret)" if s.is_splice_return else "") for s in p.steps],
                    "warnings": [d.code for d in p.diagnostics if d.severity == "warn"],
                }
                for p in paths
            ], indent=2, ensure_ascii=False))
        else:
            print(f"Enumerated {len(paths)} valid paths through {graph.title!r}:")
            for p in paths:
                seq_s = " -> ".join(s.node_id + ("↩" if s.is_splice_return else "") for s in p.steps)
                w_cnt = sum(1 for d in p.diagnostics if d.severity == "warn")
                print(f"  {p.name:8s} | score={p.score:5.1f} | dur={_fmt_dur(p.total_duration):>5s} | "
                      f"warns={w_cnt} | {seq_s}")
        return 0

    if args.cmd == "resolve":
        picks = _parse_pick_args(args.pick) if args.pick else None
        resolved = resolve_path(report, variation=args.variation, picks=picks)
        playlist = export_playlist(report, resolved)
        if args.export_playlist:
            out_p = Path(args.export_playlist)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(json.dumps(playlist, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if args.out_md:
            out_m = Path(args.out_md)
            out_m.parent.mkdir(parents=True, exist_ok=True)
            out_m.write_text(render_markdown(report, resolved), encoding="utf-8")
        if args.json:
            print(json.dumps(playlist, indent=2, ensure_ascii=False))
        else:
            print(render_markdown(report, resolved))
        return 0

    if args.cmd == "render":
        if not any((args.mermaid, args.dot, args.html)):
            print("Specify at least one of --mermaid, --dot, or --html", file=sys.stderr)
            return 2
        if args.mermaid:
            p = Path(args.mermaid)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(render_mermaid(report), encoding="utf-8")
        if args.dot:
            p = Path(args.dot)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(render_dot(report), encoding="utf-8")
        if args.html:
            p = Path(args.html)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(render_html(report), encoding="utf-8")
        print(f"Rendered outputs for {graph.title!r}.")
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
