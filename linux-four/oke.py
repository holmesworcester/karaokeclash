"""Import one .oke performance as an ordinary Song Builder take.

The desk owns transport, note playback, voice effects and karaoke projection.
This first subset uses full local recordings and bar-aligned carrier changes.
"""
from collections import defaultdict
from dataclasses import dataclass, field, replace
from itertools import groupby, islice, pairwise
import json
import math
import os
from pathlib import Path
from statistics import median
import re
import tempfile
from typing import NamedTuple

import oke_instruments
import oke_sounds
from lyric_censor import match_token
from oke_sounds import normalized
import song_builder_audio as audio
from recording_timing import phase_at, timing_stamp, unsafe
from oke_recordings import apply_lyric_edition, playlist_edition, prepare, prepare_turns
import crowd
import oke_fit
from song_builder_playlist import FinishedRecordings, PREFIX
from song_builder import validate
from song_builder_store import VersionStore, database_path
import song_parts
import meow_words
import stem_fill
from song_parts import cast, mix_guides


@dataclass
class Loop:
    mic: int
    phrase: str
    recording: str
    period: int | None
    carriers: list[str] = field(default_factory=list)
    rests: str = ""
    partner: int = 0
    align: str | tuple = "downbeat"
    spacing: int = 0
    vocal: int | None = None
    choices: list = field(default_factory=list)
    mic_settings: list = field(default_factory=list, kw_only=True)
    during: tuple = ()
    fit_period: bool = False
    fit_off: bool = False
    cross_meter: bool = False
    warp: str | None = None
    fit: float | None = None
    articulation: float | None = None
    shift: str | float | None = None
    max_stretch: float | None = None
    period_beats: int | None = None
    elide: float | None = None
    elide_by_bar: list = field(default_factory=list)
    match: int = 1
    joined: list = field(default_factory=list)  # More quotes to sing in the same pass, as (phrase, match).
    place: str | None = None
    place_beats: tuple[float, ...] = ()
    each_attack: bool = False
    fade_bars: int = 0
    strike: tuple = ()
    decay: tuple = ()
    chant: tuple = ()
    accent_beats: tuple[int, ...] = ()


QUOTE = r'"[^"]+"(?: #[1-9]\d*)?(?: \.\.\. "[^"]+")?'


def quotes(text):
    """`"yuuu" #3 + "crank dat" ... "boy"` as pairs of a phrase and which match to take."""
    for m in re.finditer(r'"([^"]+)"(?: #([1-9]\d*))?(?: \.\.\. "([^"]+)")?', text):
        yield m[1] + (" ... " + m[3] if m[3] else ""), int(m[2] or 1)


PARTS = r'([\w-]+\.[\w-]+(?: \+ [\w-]+\.[\w-]+)*)'


def named_parts(text):
    """`Title.pink + Title.nate` puts two singers of one recording in one window."""
    recordings, names = zip(*(item.split(".") for item in text.split(" + ")))
    if len(set(recordings)) > 1:
        raise ValueError(f"Parts share one recording. Choose parts of {recordings[0]}, "
                         "or loop a phrase from another song")
    if len(names) > 1 and "full" in names:
        raise ValueError("full is the whole lyric sheet. Name each singer instead")
    return recordings[0], list(names)


def elision(line):
    """How far notes ring into the rests after them: the bar it starts from, or None, and a fraction."""
    if m := re.fullmatch(r'elide(?: at bar ([1-9]\d*))? = (100(?:\.0+)?|\d{1,2}(?:\.\d+)?)%', line):
        return int(m[1])-1 if m[1] else None, float(m[2])/100
    return None


def open_rests(settings, mics, elide, by_bar):
    """The vocoder's own glide joins notes across short gaps. Leave it off where rests are written to stay
    open, unless the author sets it."""
    if all(amount is None or amount >= .9999 for amount in (elide, *(a for _, a in by_bar))):
        return settings
    if any("vocoder.7" in values for group in settings for values in group["targets"].values()):
        return settings
    return [dict(cue="start", line=0, targets={str(m): {"vocoder.7": 0.} for m in mics}), *settings]


class Chant(NamedTuple):
    phrase: str
    recording: str
    period: int
    match: int = 1  # Which occurrence of the opening words to sing.
    fills: bool = False  # Follow the backing's bars with no rest between passes.


def chant_list(lines, directory=None):
    """Read a local list of complete loop choices. Keep line numbers for parse errors."""
    lists, bindings = {}, {}
    current = None
    for i, raw in enumerate(lines):
        line = raw.strip()
        if not line or line.startswith("//"):
            continue
        if raw == line:
            current = None
        if m := re.fullmatch(r'import (\w+) from "([\w .-]+\.chant)"', raw):
            try:
                path = oke_sounds.import_file(directory, m[2])
                if not directory or m[1] in lists:
                    raise ValueError("Duplicate chant list")
                content = path.read_text(encoding="utf-8").splitlines()
                if any(line.startswith(("import ", "? ")) for line in content):
                    raise ValueError("Expected a standalone chant list")
                lists[m[1]] = chant_list(content + ["? Imported = " + m[1]])["Imported"]
            except (OSError, ValueError) as exc:
                raise ValueError(f"Line {i+1}: Cannot import {m[1]}: {exc}") from exc
        elif m := re.fullmatch(r'list (\w+)', raw):
            current = m[1]
            if current in lists:
                raise ValueError(f"Line {i+1}: Duplicate chant list")
            lists[current] = []
        elif m := re.fullmatch(r'\? (\w+) = (\w+)', raw):
            if m[1] in bindings:
                raise ValueError(f"Line {i+1}: Duplicate choice")
            bindings[m[1]] = m[2]
        elif current is not None:
            m = re.fullmatch(r'  "([^"]+)"(?: #([1-9]\d*))?(?: \.\.\. "([^"]+)")? in ([\w-]+) '
                             r'(every|fills) ([1-9]\d*) bars?', raw)
            if not m:
                raise ValueError(f"Line {i+1}: Expected a quoted chant, recording and period")
            lists[current].append(Chant(m[1] + (" ... " + m[3] if m[3] else ""), m[4], int(m[6]),
                                        match=int(m[2] or 1), fills=m[5] == "fills"))
        else:
            continue
        lines[i] = ""
    if any(len(lists.get(k, ())) < 2 for k in bindings.values()) or set(lists) != set(bindings.values()):
        raise ValueError("Bind a list of at least two chants with ? Chant = ListName")
    return {k: lists[v] for k, v in bindings.items()}


STAR_STATUSES = frozenset({"star", "approved"})
_CHART_DECL = re.compile(r'(\w+) = chart "([a-z0-9-]+)"')


_CUE_LINE_RE = re.compile(
    r'^cue\s+(in|out)\s+'
    r'(?:(auto)\s+)?'
    r'(?:'
    r'bar\s+([1-9]\d*)'
    r'|(?:([1-9]\d*)\s+bars?\s+before\s+)?(?:(after|before)\s+)?"([^"]+)"(?:\s+#([1-9]\d*))?'
    r')'
    r'(?:\s+"([^"]+)")?$'
)


def parse_cue_directive(raw):
    """Parse a single `cue in ...` / `cue out ...` line (with optional `auto` and `// description`).
    Returns a dict or None if `raw` is not a cue directive.
    Supported forms:
      cue in bar 2 "Intro"                         // Synth riff opens
      cue in auto 4 bars before "How does it feel" "Intro" // Auto-assigned runway
      cue in "How does it feel" "V1"               // Lead vocal drop
      cue out before "Man, I been" "C1"            // Barline right before Verse 1 resumes
      cue out auto before "Man, I been" "C1"       // Auto-assigned cue out
      cue out after "to the wall" "Early"          // End of bar after closing lyric
      cue out after "been on ya'" #2 "Chorus 2"    // Crisp break after Chorus 2
      cue out bar 153 "Max"                        // Tight full-song end
    """
    code, _, comment = raw.partition("//")
    line = code.strip()
    if not line.startswith("cue "):
        return None
    m = _CUE_LINE_RE.fullmatch(line)
    if not m:
        raise ValueError(
            'Expected cue in/out [auto] bar N ["label"] or cue in/out [auto] [N bars before | before | after] "lyrics" [#N] ["label"]'
        )
    kind, auto_s, bar_s, before_s, rel_pos, phrase, occ_s, label = m.groups()
    entry = {"kind": kind}
    if auto_s is not None:
        entry["auto"] = True
    if bar_s is not None:
        entry["bar"] = int(bar_s)
    else:
        entry["phrase"] = phrase.strip()
        entry["match"] = int(occ_s or 1)
        if before_s is not None:
            if kind != "in":
                raise ValueError('"N bars before" is only valid on cue in')
            if rel_pos is not None:
                raise ValueError('Cannot combine "N bars before" with before/after')
            entry["beforeBars"] = int(before_s)
        elif rel_pos is not None:
            entry["anchor"] = rel_pos
    if label is not None and label.strip():
        entry["label"] = label.strip()
    if comment.strip():
        entry["description"] = comment.strip()
    return entry


def parse_cues(text):
    """Extract `(cue_ins, cue_outs)` directly from `.oke` text without compiling audio."""
    cue_ins, cue_outs = [], []
    if not text:
        return cue_ins, cue_outs
    for raw in str(text).splitlines():
        code = raw.partition("//")[0].strip()
        if not code.startswith("cue "):
            continue
        try:
            entry = parse_cue_directive(raw)
        except ValueError:
            continue
        if entry is None:
            continue
        if entry["kind"] == "in":
            cue_ins.append(entry)
        else:
            cue_outs.append(entry)
    return cue_ins, cue_outs


def is_metadata_line(raw):
    """Return 'status', 'tags', or None for a top-level arrangement metadata directive."""
    if not raw or raw != raw.lstrip():
        return None
    line = raw.strip()
    if not line or line.startswith("//") or _CHART_DECL.fullmatch(line):
        return None
    if line == "star" or line == "status" or line.startswith(("status ", "status=")):
        return "status"
    if line in ("tag", "tags") or line.startswith(("tag ", "tag=", "tags ", "tags=")):
        return "tags"
    return None


def extract_metadata(lines, *, consume=False):
    """Parse top-level `star`, `status = ...`, and `tag`/`tags = ...` directives."""
    status = None
    tags = []
    seen = set()
    for number, raw in enumerate(lines, 1):
        kind = is_metadata_line(raw)
        if not kind:
            continue
        line = raw.strip()
        if kind == "status":
            if line == "star":
                value = "star"
            else:
                rhs = re.sub(r"^status(?:\s*=\s*|\s+)?", "", line).strip()
                if len(rhs) >= 2 and rhs[0] == '"' and rhs[-1] == '"':
                    rhs = rhs[1:-1].strip()
                if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", rhs):
                    raise ValueError(f"Line {number}: Expected a status name, e.g. status = star")
                value = rhs.casefold()
            if status is not None:
                raise ValueError(f"Line {number}: Duplicate status")
            status = value
        else:
            rhs = re.sub(r"^tags?(?:\s*=\s*|\s+)?", "", line).strip()
            if not rhs:
                raise ValueError(f"Line {number}: Expected one or more tags, e.g. tags = party, duet")
            for part in rhs.split(","):
                item = part.strip()
                if len(item) >= 2 and item[0] == '"' and item[-1] == '"':
                    item = item[1:-1].strip()
                item = re.sub(r"\s+", " ", item)
                if not re.fullmatch(r"[\w][\w .+-]*", item):
                    raise ValueError(f"Line {number}: Expected one or more tags, e.g. tags = party, duet")
                key = item.casefold()
                if key not in seen:
                    seen.add(key)
                    tags.append(item)
        if consume:
            lines[number - 1] = ""
    return dict(status=status, starred=status in STAR_STATUSES, tags=tags)


def metadata(text):
    """Read arrangement status, star flag, and tags from .oke text without compiling audio."""
    if not text:
        return dict(status=None, starred=False, tags=[])
    lines = [line.rstrip() for line in text.splitlines()]
    return extract_metadata(lines, consume=False)


def strip_metadata(text):
    """Remove top-level status/tag lines without disturbing existing hashes when none are present."""
    if not text:
        return text
    raw_lines = text.splitlines(keepends=True)
    meta_idx = [i for i, raw in enumerate(raw_lines) if is_metadata_line(raw.rstrip("\r\n"))]
    if not meta_idx:
        return text
    first_non_blank = next((i for i, raw in enumerate(raw_lines) if raw.strip()), None)
    last_non_blank = next((i for i in range(len(raw_lines) - 1, -1, -1) if raw_lines[i].strip()), None)
    had_leading = first_non_blank in meta_idx
    had_trailing = last_non_blank in meta_idx
    kept = [raw for i, raw in enumerate(raw_lines) if i not in meta_idx]
    if had_leading:
        while kept and not kept[0].strip():
            kept.pop(0)
    if had_trailing:
        while kept and not kept[-1].strip():
            kept.pop()
    return "".join(kept)


def parse(text, *, directory=None):
    charts, loops, levels, lead = {}, [], {}, None
    current = None
    screen = {}  # Written once for the whole song, above the parts.
    lines = [line.rstrip() for line in text.splitlines()]
    extract_metadata(lines, consume=True)
    inst_groups = oke_instruments.extract_instrument_blocks(lines)
    sounds = oke_sounds.definitions(lines, directory)
    choices = chant_list(lines, directory)
    for number, raw in enumerate(lines, 1):
        line = raw.strip()
        if not line or line.startswith("//"):
            continue
        error = f"Line {number}: "
        if raw == raw.lstrip():
            current = None
            if m := re.fullmatch(r'(\w+) = chart "([a-z0-9-]+)"', line):
                if m[1] in charts:
                    raise ValueError(error + "Duplicate chart")
                charts[m[1]] = m[2]
            elif m := re.fullmatch(r'duo (drop|lead) ([BCD](?: \+ [BCD])*)', line):
                duo = levels.setdefault("duo", {})
                mics = ["ABCD".index(c) for c in m[2].split(" + ")]
                if any(i in duo.get("drop", []) + duo.get("lead", []) for i in mics):
                    raise ValueError(error + "Choose one duo role per mic")
                duo.setdefault(m[1], []).extend(mics)
            elif m := re.fullmatch(r'duo prefer ([BCD]) bars (\d+)\.\.(\d+)', line):
                start, end = int(m[2]) - 1, int(m[3])
                priorities = levels.setdefault("duo", {}).setdefault("prefer", [])
                if not 0 <= start < end or any(a < end and start < b for a, b, _ in priorities):
                    raise ValueError(error + "Expected non-overlapping duo bar ranges")
                priorities.append([start, end, "ABCD".index(m[1])])
            elif m := re.fullmatch(r'([BCD]) loops \$(\w+)', line):
                options = choices.pop(m[2], None)
                if not options or any(p.choices for p in loops):
                    raise ValueError(error + "Use one declared chant choice on one singer")
                current = Loop("ABCD".index(m[1]), *options[0][:3], choices=options)
                loops.append(current)
            elif m := re.fullmatch(r'([BCD]) \+ ([BCD]) sing "([^"]+)" \.\.\. in ([\w-]+)', line):
                if m[1] == m[2]:
                    raise ValueError(error + "A duet needs two different performers")
                current = Loop("ABCD".index(m[1]), m[3], m[4], None, partner="ABCD".index(m[2]))
                loops.append(current)
            elif m := re.fullmatch(rf'([BCD](?: \+ [BCD])?) loops? ({QUOTE}(?: \+ {QUOTE})*) in ([\w-]+(?:\.[a-z][\w-]*)?)(?: every ([1-9]\d*) (bars?|beats?))?', line):
                mics = ["ABCD".index(c) for c in m[1].split(" + ")]
                if len(set(mics)) != len(mics):
                    raise ValueError(error + "A duet needs two different performers")
                # None is reserved for "sing ...", which reads forward without looping.
                count = int(m[4] or 0)
                if not count:
                    period_bars, period_beats = 0, None
                elif m[5].startswith("beat"):
                    period_beats = count
                    period_bars = math.lcm(count, 4) // 4
                else:
                    period_bars = count
                    period_beats = count * 4
                (words, match), *joined = quotes(m[2])
                current = Loop(mics[0], words, m[3], period_bars, match=match, joined=joined,
                               partner=mics[-1] if len(mics) > 1 else 0, period_beats=period_beats)
                loops.append(current)
            elif m := re.fullmatch(rf'A leads {PARTS}', line):
                if lead:
                    raise ValueError(error + "Only one backing is supported")
                lead, names = named_parts(m[1])
                if names != ["full"]:
                    levels["leadParts"] = names
                current = levels
            elif m := re.fullmatch(r"(theme|theme_extra|theme_fx|panes|callouts|pointer|fx|hits) = (.+)", line):
                if m[1] in screen:
                    raise ValueError(error + f"Choose one {m[1]} for the song")
                screen[m[1]] = oke_sounds.read_value(m[1], m[2], number)
                continue
            elif line.startswith("crowd "):
                current = crowd.parse(line, number)
                levels.setdefault("crowd", []).append(current)
                continue
            elif m := re.fullmatch(rf'([BCD]) sings {PARTS}|([BCD](?: \+ [BCD])+) sing {PARTS}', line):
                recording, names = named_parts(m[2] or m[4])
                mic, *partners = ("ABCD".index(c) for c in (m[1] or m[3]).split(" + "))
                current = dict(mic=mic, recording=recording, parts=names)
                if partners:
                    current["partners"] = partners
                singers = levels.setdefault("singers", [])
                taken = [i for s in [*singers, current] for i in song_parts.team(s)]
                if again := next((i for i in taken if taken.count(i) > 1), None):
                    raise ValueError(error + f"{'ABCD'[again]} already sings a part")
                singers.append(current)
            else:
                raise ValueError(error + f"Unsupported instruction {line!r}")
            if isinstance(current, Loop):
                mics = [current.mic] + ([current.partner] if current.partner else [])
                current.mic_settings = oke_sounds.part_settings(lines, number, sounds, mics)
            elif isinstance(current, dict):
                sings = current is not levels
                carriers, splits = ([], []) if sings else (None, None)
                settings = oke_sounds.part_settings(lines, number, sounds,
                                                    song_parts.team(current) if sings else [0],
                                                    named=sings, carriers=carriers, splits=splits)
                if settings:
                    current["micSettings"] = settings
                if carriers:
                    current["carriers"] = carriers
                if splits:
                    if "partners" not in current or len(current["parts"]) > 1:
                        raise ValueError(f"Line {splits[0][2]}: Split one part between singers, such as B + C sing")
                    current["splits"] = [[bar, mode] for bar, mode, _ in sorted(splits)]
        elif raw.startswith("  ") and current is levels:
            if m := re.fullmatch(r'repeat(?: bars ([1-9]\d*)\.\.([1-9]\d*))? forever', line):
                if "repeat" in levels:
                    raise ValueError(error + "Choose one repeat range for the backing")
                levels["repeat"] = [int(m[1])-1, int(m[2])] if m[1] else "full"
                continue
            if line == "hold" or line.startswith("hold "):
                m = re.fullmatch(r'hold (?:bars ([1-9]\d*)\.\.([1-9]\d*)|bar ([1-9]\d*))(?: "([^"]+)")?', line)
                if not m or (m[4] is not None and not m[4].strip()):
                    raise ValueError(error + 'Expected hold bars A..B (with optional "label"), e.g. hold bars 1..4')
                first_bar = int(m[1] or m[3])
                last_bar = int(m[2] or m[3])
                if first_bar > last_bar:
                    raise ValueError(error + "Hold start bar must not exceed end bar")
                entry = dict(startBar=first_bar - 1, endBar=last_bar)
                if m[4] is not None:
                    entry["label"] = m[4].strip()
                levels.setdefault("holds", []).append(entry)
                continue
            if line == "cue" or line.startswith("cue "):
                try:
                    entry = parse_cue_directive(raw)
                except ValueError as exc:
                    raise ValueError(error + str(exc)) from exc
                if entry is None:
                    raise ValueError(error + 'Expected cue in/out bar N or cue in/out "lyrics"')
                levels.setdefault("cueIns" if entry["kind"] == "in" else "cueOuts", []).append(entry)
                continue
            if line == "section" or line.startswith("section "):
                m = re.fullmatch(r'section (?:bars ([1-9]\d*)\.\.([1-9]\d*)|bar ([1-9]\d*))(?: "([^"]+)")?', line)
                if not m or (m[4] is not None and not m[4].strip()):
                    raise ValueError(error + 'Expected section bars A..B (with optional "label"), e.g. section bars 18..25 "Chorus"')
                first_bar = int(m[1] or m[3])
                last_bar = int(m[2] or m[3])
                if first_bar > last_bar:
                    raise ValueError(error + "Section start bar must not exceed end bar")
                entry = dict(startBar=first_bar - 1, endBar=last_bar)
                if m[4] is not None:
                    entry["label"] = m[4].strip()
                levels.setdefault("sections", []).append(entry)
                continue
            if line in ("meter = 4/4", "meter = recorded"):
                if "meter" in levels:
                    raise ValueError(error + "Choose one meter")
                levels["meter"] = 4 if line.endswith("4/4") else "recorded"
                continue
            if line in ("midi = backing-only", "midi = full"):
                if "midi" in levels:
                    raise ValueError(error + "Choose one midi source")
                levels["midi"] = "backing-only" if line.endswith("backing-only") else None
                continue
            if line == "tempo = original":
                levels["tempoOriginal"] = True
                continue
            if line == "lyrics = off":
                levels["instrumental"] = True
                continue
            if m := re.fullmatch(r'backing = full ([+-]?\d+(?:\.\d+)?) dB', line):
                levels["full"] = float(m[1])
                continue
            if m := re.fullmatch(r'backing bars (\d+)\.\.(\d+)', line):
                levels["backing"] = [int(m[1]), int(m[2]) + 1]
                continue
            if m := re.fullmatch(r'start at bar ([1-9]\d*)', line):
                levels["startBar"] = int(m[1])
                continue
            if m := re.fullmatch(r'end at bar ([1-9]\d*)', line):
                levels["endBar"] = int(m[1])
                continue
            if m := re.fullmatch(r'continuous guide ((?:\d+(?:\.\d+)?|\.\d+))s at bar (\d+) to ((?:\d+(?:\.\d+)?|\.\d+))s at bar (\d+)', line):
                levels.setdefault("continuous", []).append([float(m[1]), int(m[2]), float(m[3]), int(m[4])])
                continue
            if m := re.fullmatch(r'interpolate cue "([^"]+)" #([1-9]\d*)', line):
                if "continuous" not in levels:
                    raise ValueError(error + "Specify the continuous guide first")
                levels["interpolate"] = [m[1], int(m[2])]
                continue
            if m := re.fullmatch(r'meow bars ([1-9]\d*)\.\.([1-9]\d*)', line):
                first, end = map(int, m.groups())
                if first > end:
                    raise ValueError(error + "Use meow bars A..B")
                levels.setdefault("meows", []).append([first - 1, end])
                continue
            if m := re.fullmatch(r'fill bars ([1-9]\d*)\.\.([1-9]\d*) from bars ([1-9]\d*)\.\.([1-9]\d*)', line):
                first, end, source, source_end = (int(n) for n in m.groups())
                if first > end or source > source_end:
                    raise ValueError(error + "Expected bar ranges such as fill bars 83..102 from bars 75..82")
                levels.setdefault("fills", []).append([first - 1, end, source - 1, source_end])
                continue
            m = re.fullmatch(r'(drums|bass|guide) (?:= )?([+-]?\d+(?:\.\d+)?) dB', line)
            if not m or m[1] in levels:
                raise ValueError(error + "Expected one level per stem, e.g. drums -6 dB")
            levels[m[1]] = float(m[2])
        elif raw.startswith("  ") and isinstance(current, dict) and "beats" in current:
            current["during"] = [*current.get("during", ()), *crowd.ranges(line, number)]
        elif raw.startswith("  ") and isinstance(current, dict):
            if m := re.fullmatch(r"split = (unison|lines)", line):
                if "partners" not in current or "split" in current:
                    raise ValueError(error + "Split one part between singers once, such as B + C sing")
                if m[1] == "lines" and len(current["parts"]) > 1:
                    raise ValueError(error + "Split the lines of one part. Give each singer their own part instead")
                current["split"] = m[1]
                continue
            if elided := elision(line):
                if elided[0] is None:
                    current["elide"] = elided[1]
                else:
                    current["elideByBar"] = sorted([*current.get("elideByBar", ()), elided])
                continue
            m = re.fullmatch(r'sound = "([\w-]+)"', line)
            if not m or "sound" in current:
                raise ValueError(error + 'Expected one sound for this part, e.g. sound = "doin-it-right"')
            current["sound"] = m[1]
        elif raw.startswith("  ") and current is not None:
            if m := re.fullmatch(r'carrier (?:= )?((?:"[^"]+"|\w+)(?: \+ (?:"[^"]+"|\w+))*)', line):
                if current.carriers:
                    raise ValueError(error + "Duplicate carrier")
                current.carriers = [x.strip('"') for x in re.findall(r'"[^"]+"|\w+', m[1])]
            elif m := re.fullmatch(r'during = bars ([1-9]\d*)\.\.([1-9]\d*)', line):
                current.during = (int(m[1])-1, int(m[2]))
            elif m := re.fullmatch(r'when (?:"([^"]+)"|(\w+)) rests', line):
                if current.rests:
                    raise ValueError(error + "Duplicate condition")
                current.rests = m[1] or m[2]
            elif line in ("align downbeat", "align first word"):
                current.align = "downbeat" if line == "align downbeat" else ()
                current.spacing = 0
                current.accent_beats = ()
            elif line == "allow cross meter":
                current.cross_meter = True
            elif line in ("fit off", "fit = off"):
                current.fit_off = True
            elif m := re.fullmatch(r'fit = (100(?:\.0+)?|\d{1,2}(?:\.\d+)?)%', line):
                current.fit = float(m[1]) / 100.0
            elif m := re.fullmatch(r'articulation = (100(?:\.0+)?|\d{1,2}(?:\.\d+)?)%', line):
                current.articulation = float(m[1]) / 100.0
            elif elided := elision(line):
                if elided[0] is None:
                    current.elide = elided[1]
                else:
                    current.elide_by_bar.append(elided)
            elif m := re.fullmatch(r'fade_in = ([1-9]\d*) bars?', line):
                if current.fade_bars:
                    raise ValueError(error + "Duplicate fade_in")
                current.fade_bars = int(m[1])
            elif m := re.fullmatch(r'strike = (\+?\d+(?:\.\d+)?)\s*dB over (\d+)\s*ms', line):
                if current.strike or not 0 < float(m[1]) <= 12 or not 10 <= int(m[2]) <= 5000:
                    raise ValueError(error + "Use one strike of up to +12 dB over 10 to 5000 ms")
                current.strike = (float(m[1]), int(m[2]))
            elif m := re.fullmatch(r'decay = (-\d+(?:\.\d+)?)\s*dB over (\d+)\s*ms', line):
                if current.decay or not -60 <= float(m[1]) < 0 or not 10 <= int(m[2]) <= 30000:
                    raise ValueError(error + "Use one decay down to -60 dB over 10 to 30000 ms")
                current.decay = (float(m[1]), int(m[2]))
            elif m := re.fullmatch(r'chant = "([^"]+)" every (\d+(?:\.\d+)?) bars? at (\d+(?:\.\d+)?)x', line):
                import chant_library
                if current.chant or float(m[2]) not in chant_library.BAR_MULTIPLES or float(m[3]) not in chant_library.SPEED_LABELS:
                    raise ValueError(error + "Choose one chant with desk bar and speed multiples")
                current.chant = (m[1], float(m[2]), float(m[3]))
            elif line in ("warp = tempo", "warp = natural"):
                current.warp = line.split("= ", 1)[1]
            elif m := re.fullmatch(r'shift = (.+)', line):
                current.shift = oke_fit.parse_shift(m[1])
            elif line == "place = each attack":
                current.each_attack = True
            elif m := re.fullmatch(r'place = beats (\d+(?:\.\d+)?(?:, *\d+(?:\.\d+)?)*)', line):
                beats = tuple(float(b) - 1.0 for b in m[1].split(","))
                if any(b < 0 for b in beats) or any(a >= b for a, b in pairwise(beats)):
                    raise ValueError(error + "place = beats expects increasing 1-based beat numbers")
                current.place_beats = beats
            elif m := re.fullmatch(r'place = "([^"]+)"', line):
                current.place = m[1]
            elif m := re.fullmatch(r'max_stretch = (\d+(?:\.\d+)?)', line):
                val = float(m[1])
                if not 1.05 <= val <= 2.5:
                    raise ValueError(error + "max_stretch must be between 1.05 and 2.5")
                current.max_stretch = val
            elif line == "overflow = fit_period":
                current.fit_period = True
            elif m := re.fullmatch(r'align ("[^"]+"(?: \+ "[^"]+")*) '
                                   r'(?:every ([1-9]\d*) beats?|on beats ([1-9]\d*(?:, *[1-9]\d*)*))', line):
                current.align = tuple(match_token(w) for w in re.findall(r'"([^"]+)"', m[1]))
                current.spacing = int(m[2] or 0)
                current.accent_beats = tuple(int(b)-1 for b in m[3].split(",")) if m[3] else ()
                if any(a >= b for a, b in pairwise(current.accent_beats)):
                    raise ValueError(error + "Accent beats must be in increasing order")
            elif m := re.fullmatch(r'robot (100|\d{1,2})% vocal', line):
                current.vocal = int(m[1])
            elif m := re.fullmatch(r'wet = (100|\d{1,2})%', line):
                current.vocal = 100 - int(m[1])
            else:
                raise ValueError(error + f"Unsupported loop setting {line!r}")
        else:
            raise ValueError(error + "Expected a loop setting indented by two spaces")
    if choices:
        raise ValueError("Unused chant choice")
    if not lead or any(not p.carriers for p in loops):
        raise ValueError("Expected A leads <title>.full and a carrier for each loop")
    if duo := levels.get("duo"):
        cast = {mic for p in loops for mic in (p.mic, p.partner)}
        for singer in levels.get("singers", ()):
            cast.update(song_parts.team(singer))
        priority = {mic for _, _, mic in duo.get("prefer", ())}
        extra = set(duo.get("drop", ())) | set(duo.get("lead", ()))
        if not (priority | extra) <= cast or priority & extra:
            raise ValueError("Choose declared backing mics for duo preferences and distinct lead or dropped mics")
    if inst_groups:
        levels["instrumentGroups"] = [g.to_dict() for g in inst_groups]
        ms = levels.setdefault("micSettings", [])
        if not ms or ms[0]["cue"] != "start":
            ms.insert(0, dict(cue="start", line=0, targets={}))
        ms[0]["targets"]["0"] = {"backing.instrument_groups": levels["instrumentGroups"], **ms[0]["targets"].get("0", {})}
    everyone(screen, loops, levels)
    for p in loops:
        if p.each_attack and (p.partner or p.choices or p.joined or p.period != 0 or p.place or p.place_beats or p.chant):
            raise ValueError("place = each attack needs one word on one singer without a loop period")
        if p.joined and not (p.place or p.place_beats):
            raise ValueError("Say where joined quotes go, such as place = \"yuuu crank dat soul-ja boy\"")
        if p.place and (p.partner or p.choices or not p.period_beats or p.place_beats):
            raise ValueError("place needs one singer and a loop with every, such as every 2 beats")
        if p.place_beats and (p.partner or p.choices or not p.period_beats):
            raise ValueError("place = beats needs one singer and a loop with every, such as every 2 bars")
        if p.place_beats and len(p.place_beats) != 1 + len(p.joined):
            raise ValueError(f"place = beats lists {len(p.place_beats)} beats for {1 + len(p.joined)} quotes")
        if p.place_beats and any(b >= p.period_beats for b in p.place_beats):
            raise ValueError("place = beats numbers must fall within the loop period")
        if (p.place or p.each_attack) and (p.fit_off or p.align != "downbeat" or p.fit_period
                        or any(v is not None for v in (p.fit, p.shift, p.warp, p.articulation, p.max_stretch))):
            raise ValueError("place puts each word on an attack. Leave out fit, shift, warp, articulation and align")
    if "bass" in levels and ("full" in levels or "backing" in levels):
        raise ValueError("Choose the isolated bass or the original accompaniment, which already includes bass")
    if "holds" in levels:
        if "repeat" in levels:
            raise ValueError("Cannot combine repeat forever with hold bars")
        levels["holds"].sort(key=lambda h: (h["startBar"], h["endBar"]))
        for prior, current_hold in pairwise(levels["holds"]):
            if prior["endBar"] > current_hold["startBar"]:
                raise ValueError("Holding patterns must not overlap")
    if "sections" in levels:
        levels["sections"].sort(key=lambda s: (s["startBar"], s["endBar"]))
        for prior, cur_sec in pairwise(levels["sections"]):
            if prior["endBar"] > cur_sec["startBar"]:
                raise ValueError("Sections must not overlap")
    if any(p.fit_off and (p.fit_period or p.period is None or p.fit is not None) for p in loops):
        raise ValueError("fit off requires a loop without fit_period or fit percentage")
    return lead, charts, loops, levels


def everyone(screen, loops, levels):
    """Give settings from the top of the file to each mic. A part's own line wins."""
    def start(settings, mics, values):
        if not settings or settings[0]["cue"] != "start":
            settings.insert(0, dict(cue="start", line=0, targets={}))
        for mic in mics:
            targets = settings[0]["targets"]
            targets[str(mic)] = {**values, **targets.get(str(mic), {})}

    if not screen:
        return
    own = {**screen.get("fx", {}), **screen.get("hits", {})}
    shared = {k: v for setting in screen.values() for k, v in setting.items()}
    start(levels.setdefault("micSettings", []), [0], shared)
    if own:
        for singer in levels.get("singers", ()):
            start(singer.setdefault("micSettings", []), song_parts.team(singer), own)
        for loop in loops:
            loop.mic_settings = list(loop.mic_settings)
            start(loop.mic_settings, [loop.mic] + ([loop.partner] if loop.partner else []), own)


def fill_bars(source, take):
    """Cut a take on its bar lines so that it loops without a rest.

    The main bar is the downbeat nearest the phrase start (or the downbeat a
    leading pickup walks into). When the opening word itself lands on that
    downbeat, shift a slightly early lyric sheet onto the bar line. When one or
    more pickup words lead into the downbeat from the tail of the preceding
    bar, keep their natural timing and end the final bar before the next
    pass's pickup.
    """
    origin = take["originPhase"]
    first = round(origin)
    offset = origin - first
    if offset > .125 or offset <= -.5:
        raise ValueError(f"{take['label']!r} doesn't start on a downbeat or pickup. Use every instead of fills")
    end_phase = audio.song_phase(source, take["end"])
    bars = max(1, math.ceil(end_phase - .05) - first)
    lines = [audio.song_time(source, first + i) for i in range(bars + 1)]
    has_pickup = take["start"] < lines[0] and (
        (bool(take.get("words")) and take["words"][0][2] <= lines[0])
        or offset <= -.125
    )
    if has_pickup:
        return dict(take, start=take["start"], end=min(take["end"], lines[-1]),
                    fillLines=lines, chantOffset=0.)
    shift = lines[0] - take["start"]
    return dict(take, start=lines[0], end=lines[-1], fillLines=lines, chantOffset=0.,
                words=[[text, a + shift, min(b + shift, lines[-1])] for text, a, b in take["words"]])


def phrase(source, loop, match=1, *, slot=None):
    # Match on the whole word sheet, preserving echoes and overlapping releases.
    words = sorted(source["leadWords"], key=lambda w: w["start"])
    tokens = [match_token(w["text"]) for w in words]
    edges = [[match_token(w) for w in edge.split()] for edge in loop.phrase.split("...")]
    if loop.phrase.strip() != "..." and (len(edges) > 2 or not all(edges) or not all(all(edge) for edge in edges)):
        raise ValueError(f"Expected a phrase or a pair of endpoints in {loop.phrase!r}")
    at = 0
    if loop.phrase.strip() == "...":  # Everything one named part sings.
        start, at, edges = 0, len(words), []
    for index, edge in enumerate(edges):
        found = (i for i in range(at, len(tokens)) if tokens[i:i+len(edge)] == edge)
        pos = next(islice(found, match - 1 if index == 0 else 0, None), None)
        if pos is None:
            which = f"match {match}" if match > 1 else "match"
            raise ValueError(f"No {which} for {loop.phrase!r} in {source['title']}")
        if index == 0:
            start = pos
        at = pos + len(edge)
    selected = words[start:at]
    lo = selected[0]["start"]
    hi = max(w["end"] for w in selected)
    def position(t):
        return phase_at(source["timing"], t) if source.get("timing") else audio.bar_phase(source["bars"], t)
    origin = position(lo)
    span = position(hi) - origin
    if span <= 0:
        raise ValueError(f"No vocal duration for {loop.phrase!r}")
    # Count written bars from the downbeat nearest the first word. A pickup
    # belongs to that downbeat, even when it starts in the preceding bar.
    period = max(1, math.ceil(position(hi)) - round(origin)) if loop.period == 0 else loop.period
    suffix = f"-{slot}" if slot is not None else ""
    return dict(id=f"oke-{loop.mic}-{start}-{at}{suffix}", label=loop.phrase,
                start=lo, end=hi, originPhase=origin, cycleBars=period,
                fitRate=max(1., span / period) if period and not loop.fit_off else 1.,
                startBar=math.floor(origin), endBar=math.ceil(position(hi)),
                words=[[w["text"], w["start"], w["end"]] for w in selected],
                lineStarts=[i for i, w in enumerate(selected)
                            if not i or w.get("line") != selected[i-1].get("line")],
                text=" ".join(w["text"] for w in selected))


def continuous_duet(source, section, loop, lead, first, end, tracks=None):
    """Read forward once on the source grid for as many bars as the carrier lasts."""
    if loop.align != "downbeat":
        raise ValueError("Use align downbeat for a continuous duet")
    origin = round(section["originPhase"])
    count = end - first
    if origin < 0 or origin + count >= len(source["bars"]):
        raise ValueError("The duet runs past the end of the source recording")
    downbeat, stop = source["bars"][origin], source["bars"][origin + count]
    target_dur = lead["bars"][end] - lead["bars"][first]
    if target_dur <= 0 or stop <= downbeat:
        raise ValueError("The duet bars have zero duration")
    speed = (stop - downbeat) / target_dur
    lo = section["start"]
    pickup = (lo - downbeat) / speed
    # A reply can begin before the last word of the call. Keep the sheet's
    # line identity even when the two singers' word onsets interleave.
    lines = {}
    for word in sorted(source["leadWords"], key=lambda w: w["start"]):
        if lo <= word["start"]:
            lines.setdefault(word.get("line"), []).append(word)
    turns = []
    for line in lines.values():
        a, b = line[0]["start"], max(w["end"] for w in line)
        # Don't begin a pickup whose line belongs to the next bar.
        if (a + b) / 2 >= stop:
            break
        turns.append([w for w in line if w["start"] < stop])
    if len(turns) < 2:
        raise ValueError("A continuous duet needs two sung lines before the carrier stops")
    hi = min(stop, max(w["end"] for line in turns for w in line))
    warp_map = None
    fit_metrics = None
    if tracks and (loop.fit is not None or loop.shift is not None):
        src_kf, dst_kf, pickup, dst_dur, fit_metrics = oke_fit.fit_duet_warpmap(
            source, turns, lo, hi, downbeat, stop, lead, tracks, first, end, loop
        )
        warp_map = [src_kf, dst_kf]
        def offset(t):
            return oke_fit.eval_warpmap(min(hi, t) - lo, src_kf, dst_kf)
    else:
        dst_dur = (hi - lo) / speed
        def offset(t):
            return (min(hi, t) - lo) / speed

    intervals = [[offset(line[0]["start"]), offset(line[-1]["start"]),
                  offset(max(w["end"] for w in line))] for line in turns]
    for channel, mic in enumerate((loop.mic, loop.partner)):
        words, starts = [], []
        for line in turns[channel::2]:
            starts.append(len(words))
            words.extend([w["text"], w["start"], min(w["end"], hi)] for w in line)
        clip = dict(start=0., end=dst_dur, offset=pickup, pickup=pickup, accent=0,
                    sourceStart=lo, sourceEnd=hi, speed=speed, turns=intervals, channel=channel,
                    wordOffsets=[[offset(a), offset(b)] for _, a, b in words])
        if warp_map is not None:
            clip["warpMap"] = warp_map
        if fit_metrics is not None:
            clip["fitMetrics"] = fit_metrics
        yield mic, dict(section, id=f"{section['id']}-through-{first}-{end}-{mic}",
                        end=hi, endBar=origin + count, cycleBars=count, words=words, clips=[clip],
                        lineStarts=starts, text=" ".join(w[0] for w in words))


def timed_lines(source, section, loop, lead, spans):
    """Place the whole excerpt once. Splitting the windows never changes its clock."""
    words = section["words"]
    lines = [words[a:b] for a, b in pairwise([*section["lineStarts"], len(words)])]
    mics = [loop.mic, loop.partner] if loop.partner else [loop.mic]
    if len(lines) < len(mics):
        raise ValueError("The duet needs two lyric lines. Extend the range or use one mic.")
    lo, hi = section["start"], section["end"]
    origin = section["originPhase"]
    anchor = round(origin) if loop.align else origin
    bar = median(lead["bars"][i+1] - lead["bars"][i] for a, b in spans for i in range(a, b))
    if bar <= 0:
        raise ValueError("The backing bars have zero duration")
    if loop.fit_off or loop.warp == "natural":
        pickup = lo - audio.song_time(source, anchor)
        duration = hi - lo
    else:
        # Map the original tempo once for both singers. Preserve the space
        # between the last release and the next pickup, even for a short line.
        unit = bar / section["fitRate"]
        pickup = (origin - anchor) * unit
        duration = (audio.song_phase(source, hi) - origin) * unit
    if duration <= 0:
        raise ValueError("The timed lyric range has zero duration")
    speed = (hi-lo) / duration
    def offset(t):
        return (t-lo) / speed
    turns = [[offset(row[0][1]), offset(row[-1][1]), offset(max(w[2] for w in row))]
             for row in lines]
    for channel, mic in enumerate(mics):
        sheet, starts = [], []
        for row in lines[channel::len(mics)]:
            starts.append(len(sheet))
            sheet.extend(row)
        clip = dict(start=0., end=duration, offset=pickup, pickup=pickup, accent=0,
                    sourceStart=lo, sourceEnd=hi, speed=speed,
                    wordOffsets=[[offset(a), offset(b)] for _, a, b in sheet])
        clip["warpMap"] = [[0., hi-lo], [0., duration]]
        if loop.partner:
            clip.update(turns=turns, channel=channel)
        yield mic, dict(section, id=section["id"] + f"-timed-{loop.partner}-{mic}", words=sheet,
                        lineStarts=starts, clips=[clip], text=" ".join(w[0] for w in sheet))


def aligned_sections(source, section, loop, lead, spans=None):
    """Place unwarped audio on explicit accents, splitting the mono take only at turns."""
    spans = spans or [loop.during or (0, len(lead["bars"])-1)]
    if (loop.partner or loop.period == 0) and (loop.align == "downbeat" or not loop.align):
        yield from timed_lines(source, section, loop, lead, spans)
        return
    if not loop.align and not loop.fit_off:
        yield loop.mic, dict(section, firstWordFit=True)
        return
    words = section["words"]
    starts = section["lineStarts"]
    grid = source["bars"]
    origin = round(section["originPhase"])
    if loop.period == 0:
        loop = replace(loop, period=section["cycleBars"])
    passes = [i for lo,hi in spans for i in range(lo,hi,loop.period)]
    timing = lead.get("timing")
    def beat_count(i):
        if timing and i+loop.period < len(lead["bars"]):
            return timing["starts"][i+loop.period] - timing["starts"][i]
        return loop.period*4

    mics = [loop.mic, loop.partner] if loop.partner else [loop.mic]
    if loop.align == "downbeat" or not loop.align:
        groups = [(0, len(words), audio.bar_time(grid, origin) if loop.align else words[0][1])]
        accents = (0,)
    else:
        accents = loop.accent_beats or tuple(i * loop.spacing for i in range(len(starts)))
        if len(accents) != len(starts):
            raise ValueError(f"Choose one accent beat for each of the {len(starts)} lines")
        for index in passes:
            if index + loop.period >= len(lead["bars"]):
                continue
            count = beat_count(index)
            if loop.accent_beats:
                if accents[-1] >= count:
                    raise ValueError(f"Accent beat {accents[-1]+1} falls outside the {count}-beat loop at bar {index+1}")
            elif len(starts)*loop.spacing != count:
                raise ValueError(f"Bar {index+1} has a {count}-beat loop, but "
                                 f"{len(starts)} lines × {loop.spacing} beats need {len(starts)*loop.spacing}. "
                                 "Remove align and every to follow the recording.")
        groups = []
        for i, (first, end) in enumerate(pairwise([*starts, len(words)])):
            matches = [a for w, a, _ in words[first:end] if match_token(w) in loop.align]
            if len(matches) != 1:
                raise ValueError(f"Expected one accent in line {i+1} of {loop.phrase!r}")
            groups.append((first, end, matches[0]))
    if len(groups) < len(mics):
        raise ValueError("Each performer needs a line")
    # A line may continue underneath the other singer. Separate the
    # shared part of the recording at import, without moving either onset.
    overlaps = {}
    if loop.partner:
        for j, ((_, end, _), (next_word, next_end, _)) in enumerate(pairwise(groups)):
            _, vowel, release = words[end-1]
            answer = words[next_word][1]
            if vowel < answer < release:
                overlaps[j] = (vowel, answer, min(release, words[next_end-1][2]))
    # Archive offsets in recording seconds. Every pass uses its own measured
    # beat for the entrance and one shared origin for cues, notes and audio.
    pickups = [words[first][1] - zero for first, _, zero in groups]
    def entrance(index, j):
        return audio.turn_beat(lead, index, accents[j]) + pickups[j]

    for lane, mic in enumerate(mics):
        clips, sheet, lines = [], [], []
        turns = list(range(lane, len(groups), len(mics)))
        for j, following in pairwise([*turns, turns[0]]):
            first, end, zero = groups[j]
            a = words[first][1]
            # Give the caller until their own next pickup to finish a hold.
            advance = loop.period if following <= j else 0
            gaps = [entrance(i+advance, following) - entrance(i, j) for i in passes
                    if i+loop.period < len(lead["bars"])]
            b = max(w[2] for w in words[first:end])
            if gaps:
                b = min(b, a+min(gaps))
            if end < len(words) and j not in overlaps:
                b = min(b, words[end][1])
            if b <= words[end-1][1]:
                raise ValueError("The selected words cannot fit at natural speed")
            initial = entrance(passes[0], j)
            if not math.isfinite(initial):
                raise ValueError("The backing ends before the selected accent")
            clip = dict(start=a, end=b, offset=initial-lead["bars"][passes[0]],
                        accentBeats=accents[j], pickup=pickups[j],
                        wordOffsets=[[lo-a, min(hi,b)-a] for _,lo,hi in words[first:end]])
            if j in overlaps:
                clip["hold"] = overlaps[j]
                clip["release"] = words[end-1][2]
            if j-1 in overlaps:
                clip["reply"] = overlaps[j-1]
            clips.append(clip)
            for k in range(first, end):
                text, lo, hi = words[k]
                if k in starts:
                    lines.append(len(sheet))
                sheet.append([text, lo, min(b, hi)])
        yield mic, dict(section, id=section["id"] + f"-lane-{mic}", originPhase=origin,
                        start=sheet[0][1], end=max(w[2] for w in sheet), fitRate=1,
                        words=sheet, lineStarts=lines, clips=clips,
                        text=" ".join(w[0] for w in sheet))


def chart_track(path, name, seconds):
    chart = json.loads(path.read_bytes())
    # Catalog durations are stored to the nearest millisecond.
    if round(chart["duration"] * 1000) != round(seconds * 1000):
        raise ValueError(f"{name} chart and backing have different durations")
    events = [*chart["events"], [chart["duration"], []]]
    notes = [[a, b, note, 100] for (a, pitches), (b, _) in pairwise(events)
             if a < b for note in pitches]
    return dict(id="oke-chart-" + name, label=name, notes=notes)


def runs(grid, tracks, excluded):
    """Use note midpoints so an early downbeat doesn't occupy the preceding bar."""
    def active(parts):
        bars = set()
        for track in parts:
            for a, b, _, velocity in track["notes"]:
                if b > a and velocity > 0:
                    bars.add(math.floor(audio.bar_phase(grid, (a + b) / 2)))
                    # Sustained chords can also fill multiple complete bars.
                    bars.update(range(math.ceil(audio.bar_phase(grid, a)),
                                      math.floor(audio.bar_phase(grid, b))))
        return bars
    allowed = sorted((active(tracks) - active(excluded)) & set(range(len(grid)-1)))
    for _, group in groupby(enumerate(allowed), key=lambda item: item[1]-item[0]):
        bars = [bar for _, bar in group]
        yield bars[0], bars[-1]+1


def check_timing(lead, donor, section, loop, spans, warnings):
    """Explicit loops may use uncertain material. A different meter needs consent."""
    def meters(song, ranges):
        timing = song.get("timing")
        if not timing:
            return {"4/4"}
        values = set()
        for first, end in ranges:
            first, end = max(0, first), min(len(timing["status"]), end)
            values.update(m or "4/4" for m in timing["meter"][first:end])
            if unsafe(song, first, end):
                warnings[song["id"]].update(i+1 for i in range(first,end) if unsafe(song,i,i+1))
        return values

    source = meters(donor, [(section["startBar"], section["endBar"])])
    target = meters(lead, spans)
    if source and target and (source != target or len(target) > 1) and not loop.cross_meter:
        raise ValueError(f"{donor['title']} ({', '.join(sorted(source))}) into {lead['title']} "
                         f"({', '.join(sorted(target))}) needs a meter review. "
                         "Audition the passage and add 'allow cross meter' to this loop to proceed.")


def cue_block(loop, placements):
    """Bind one loop's automation to the actual entrances of its singers."""
    mics = [loop.mic] + ([loop.partner] if loop.partner else [])
    mic_settings = open_rests(loop.mic_settings, mics, loop.elide, loop.elide_by_bar)
    if mic_settings:
        entrances = {}
        for p in placements:
            span = p["startBar"], p["endBar"]
            entrances[span] = min(entrances.get(span, 0.), p.get("pickup", 0.))
        return mic_settings, mics, [(a, b, offset) for (a, b), offset in entrances.items()]


def arrange(text, name, zone, chart_dir=Path(__file__).parent, *, editions=None, directory=None):
    backing, charts, loops, levels = parse(text, directory=directory)
    entries = defaultdict(list)
    identifiers = set()
    finished = FinishedRecordings.for_zone(zone)
    for row in (finished.library() if finished.disk else audio.catalog(zone)):
        entries[normalized(row["title"])].append(row["id"])
        identifiers.add(row["id"])
    sources = {}

    def recording(label, arrangement=None):
        if label.startswith(PREFIX):
            if label not in sources:
                song = finished.load(label, arrangement)
                if "guide" not in song["_stems"]:
                    raise ValueError(f"{label} needs a recorded vocal guide")
                donor_editions = (finished.folder(label) / "editions" if finished.disk
                                  else (editions or database_path().parent / "editions"))
                apply_lyric_edition(song, donor_editions)
                sources[label] = song
            return sources[label]
        ids = {label} if label in identifiers else set(entries[normalized(label)])
        if len(ids) != 1:
            raise ValueError(f"Use a unique local recording title or catalog ID for {label}")
        song_id, = ids
        if song_id not in sources:
            if finished.disk:
                if song_id.startswith(PREFIX):
                    return recording(song_id, arrangement)
                song = finished.disk.score(song_id)
            else:
                song = audio.load_song(zone, song_id)
                song["revision"] = str(max((zone / "songs" / (song_id + ".json")).stat().st_mtime_ns,
                                           timing_stamp(zone, song_id)))
            if "guide" not in song["_stems"]:
                raise ValueError(f"{song_id} needs a recorded vocal guide")
            sources[song_id] = song
        return sources[song_id]

    if any(s["recording"] != backing for s in levels.get("singers", ())):
        raise ValueError(f"Parts share one recording. Choose parts of {backing}, or loop a phrase from another song")
    if levels.get("leadParts") or levels.get("singers"):
        backing = finished.find(backing)
    lead = recording(backing, levels.get("midi"))
    if finished.disk:
        backing = lead["id"]
        editions = finished.folder(backing) / "editions"
    lead["tempoOriginal"] = levels.get("tempoOriginal", False)
    if lead.get("playlist"):
        playlist_edition(lead, finished.folder(backing), levels,
                         editions or database_path().parent / "editions")
    elif levels.get("meter") == 4 or levels.get("instrumental"):
        raise ValueError("Meter and instrumental overrides require a playlist recording")
    if any(end >= len(lead["bars"]) for _, end, _ in levels.get("duo", {}).get("prefer", ())):
        raise ValueError("The requested duo bars are outside the recording")
    if "drums" not in lead["_stems"]:
        raise ValueError("The backing needs a percussion stem")
    repeat = levels.get("repeat")
    if repeat and repeat != "full":
        first, end = repeat
        if (not 0 <= first < end < len(lead["bars"]) or lead["bars"][first] < 0
                or lead["bars"][end] > lead["seconds"]):
            raise ValueError("Choose complete recorded bars for repeat")
    for hold in levels.get("holds", ()):
        first, end = hold["startBar"], hold["endBar"]
        if (not 0 <= first < end < len(lead["bars"]) or lead["bars"][first] < 0
                or lead["bars"][end] > lead["seconds"]):
            raise ValueError("Choose complete recorded bars for hold")
    for role, chart in charts.items():
        if not normalized(chart).startswith(normalized(lead["title"])):
            raise ValueError(f"Use a chart for {lead['title']}")
        path = chart_dir / (chart + ".json")
        if finished.disk:
            for directory in (finished.folder(backing) / "parts", finished.disk.library / "Scores"):
                if (directory / path.name).is_file():
                    path = directory / path.name
                    break
        lead["parts"].append(chart_track(path, role, lead["seconds"]))

    carriers = audio.carrier_tracks(lead)

    def track(label):
        matches = [t for t in carriers if (t.get("label") or "").casefold() == label.casefold()]
        if len(matches) != 1:
            raise ValueError(f"Expected a unique carrier named {label!r}")
        return matches[0]

    parts, roles = [], {}
    if levels.get("leadParts") or levels.get("singers"):
        # A named singer using a carrier voice needs their own notes, just as
        # with a quoted Song Builder preset. Natural singers keep their lead sheet.
        for singer in levels.get("singers", []):
            oke_sounds.carry_notes(singer)
            if singer.keys() & {"elide", "elideByBar"}:
                if "sound" not in singer:
                    raise ValueError(f"elide shapes the notes of a vocoder. Give {singer['parts'][0]} a sound or a carrier")
                singer["micSettings"] = open_rests(singer.get("micSettings", []), song_parts.team(singer),
                                                   singer.get("elide"), singer.get("elideByBar", ()))
        parts, roles = cast(finished, lead, levels.get("leadParts"), levels.get("singers", ()), track)
    options = []
    chants = {}
    warnings = defaultdict(set)
    blocks = []
    for loop_index, loop in enumerate(loops):
        title, _, part = loop.recording.partition(".")
        source = recording(title)
        # `Title.part` quotes one singer of a recording. The loop still plays that recording.
        sung = dict(source, leadWords=finished.part(source["id"], part)["words"]) if part else source
        section = phrase(sung, loop, loop.match, slot=loop_index)
        tracks = [track(k) for k in loop.carriers]
        excluded = [track(loop.rests)] if loop.rests else []
        spans = list(runs(lead["bars"], tracks, excluded))
        if loop.during:
            lo, hi = loop.during
            if not 0 <= lo < hi < len(lead["bars"]):
                raise ValueError("The requested bars are outside the recording")
            spans = [(max(a,lo),min(b,hi)) for a,b in spans if b>lo and a<hi]
        if not spans or not source["voices"]:
            raise ValueError(f"No playable bars or vocal lane for {loop.recording}")
        if loop.each_attack:
            placements = [(loop.mic, oke_fit.each_attack(section, lead, tracks, a, b), [(a, b)]) for a, b in spans]
        elif loop.choices:
            if loop.align != "downbeat":
                raise ValueError("Use align downbeat on a chant choice")
            for idx, chant in enumerate(loop.choices):
                label = chant.recording
                donor = recording(label)
                if not donor["voices"]:
                    raise ValueError(f"No vocal lane for {label}")
                take = phrase(donor, replace(loop, phrase=chant.phrase, period=chant.period), chant.match)
                check_timing(lead, donor, take, loop, spans, warnings)
                anchor = audio.bar_time(donor["bars"], round(take["originPhase"]))
                take.update(id=take["id"] + f"-choice-{idx}", fitRate=1,
                            chantOffset=take["start"] - anchor, fitPeriod=loop.fit_period)
                if chant.fills:
                    take = fill_bars(donor, take)
                donor["sections"].append(take)
                options.append(dict(mic=loop.mic, label=donor["title"], section=take["id"],
                                    sourceSong=donor["id"], voice=donor["voices"][0]["id"]))
            if len({o["label"] for o in options}) != len(options):
                raise ValueError("Choose distinct chant titles")
            lanes = [(loop.mic, audio.find_section(source, options[0]["section"]))]
        elif loop.place:
            quoted = [section, *(phrase(source, replace(loop, phrase=words), match) for words, match in loop.joined)]
            lanes = [(loop.mic, oke_fit.place_on_attacks(source, quoted, loop, lead, tracks, spans))]
        elif loop.place_beats:
            quoted = [section, *(phrase(source, replace(loop, phrase=words), match) for words, match in loop.joined)]
            lanes = [(loop.mic, oke_fit.place_on_beats(source, quoted, loop, lead, spans))]
        elif loop.period is not None:
            if not loop.partner and (loop.fit is not None or loop.warp == "tempo" or loop.shift is not None
                                     or (loop.period_beats is not None and loop.period_beats % 4 != 0)):
                lanes = [(loop.mic, oke_fit.fit_loop_section(source, section, replace(loop, period=section["cycleBars"]), lead, tracks, spans))]
            else:
                lanes = aligned_sections(source, section, loop, lead, spans)
        if loop.period is None:
            placements = []
            last_error = None
            max_span = max(1, len(source["bars"]) - round(section["originPhase"]) - 1)
            expanded = []
            for a, b in spans:
                cur = a
                while cur < b:
                    nxt = min(b, cur + max_span)
                    expanded.append((cur, nxt))
                    cur = nxt
            for a, b in expanded:
                try:
                    for mic, lane in continuous_duet(source, section, loop, lead, a, b, tracks=tracks):
                        placements.append((mic, lane, [(a, b)]))
                except ValueError as err:
                    last_error = err
                    if len(expanded) == 1:
                        raise
            if not placements and last_error is not None:
                raise last_error
        elif not loop.each_attack:
            placements = ((mic, lane, spans) for mic, lane in lanes)
        placed = len(parts)
        for mic, lane, active in placements:
            if not loop.choices:
                check_timing(lead, source, lane, loop, active, warnings)
                source["sections"].append(lane)
            for first, end in active:
                has_staccato = (
                    (loop.elide is not None and loop.elide < 0.9999)
                    or any(v < 0.9999 for _, v in loop.elide_by_bar)
                )
                part = dict(mic=mic, sourceSong=source["id"], section=lane["id"],
                            startBar=first, endBar=end, repeat=loop.period is not None and not loop.each_attack, rate=1,
                            mode="gated" if has_staccato else "hold",
                            instruments=[t["id"] for t in tracks], voice=source["voices"][0]["id"])
                if loop.partner:
                    part["duet"] = [loop.mic, loop.partner]
                if loop.elide is not None:
                    part["elide"] = loop.elide
                if loop.elide_by_bar:
                    part["elideByBar"] = sorted(loop.elide_by_bar)
                if loop.fade_bars and first == spans[0][0]:
                    if first + loop.fade_bars > end:
                        raise ValueError("The fade_in must fit in the opening run of the part")
                    part["fadeBars"] = loop.fade_bars
                if loop.strike:
                    part["strikeDb"], part["strikeMs"] = loop.strike
                if loop.decay:
                    part["decayDb"], part["decayMs"] = loop.decay
                if lane.get("clips"):
                    opening = lane["clips"][0]
                    at = audio._turn_start(lead, first, opening)
                    part["pickup"] = min(0., at-lead["bars"][first])
                if loop.choices:
                    part["chantChoice"] = True
                if loop.vocal is not None:
                    part["robotVocal"] = loop.vocal / 100
                parts.append(part)
        if block := cue_block(loop, parts[placed:]):
            blocks.append(block)
        if loop.chant:
            import chant_library
            label, period, speed = loop.chant
            matches = [e for e in chant_library.catalog_entries() if label in (e["id"], e["label"])]
            if len(matches) != 1:
                raise ValueError(f"Choose a unique library chant title or ID for {label!r}")
            entry = chant_library.extend_entry(matches[0], period * speed)
            recording(entry["recording"])
            for mic in {p["mic"] for p in parts[placed:]}:
                if str(mic) in chants:
                    raise ValueError("Choose one opening library chant per mic")
                chants[str(mic)] = dict(entry=entry, bars=period, speed=speed)
    # There is one initial blend per mic. An implicit choice on an earlier
    # loop must not hide the first explicit setting on a later loop.
    authored = {part["mic"] for part in parts if "robotVocal" in part}
    for part in parts:
        if part["mic"] not in authored:
            part["robotVocal"] = 0.
    parts.sort(key=lambda p: (p["mic"], p["startBar"]))
    for prior, current in pairwise(parts):
        if prior["mic"] == current["mic"] and prior["endBar"] == current["startBar"]:
            prior["stopOffset"] = current.get("pickup", 0.)
    if ranges := levels.get("meows"):
        grid = lead["bars"]
        if any(end >= len(grid) for _, end in ranges):
            raise ValueError("The meow bars run past the recording")
        lead["leadWords"] = meow_words.meowed(lead["leadWords"], [(grid[a], grid[b]) for a, b in ranges])
    draft = dict(song=lead["id"], name=name, arrangement=lead["arrangement"], leadLayout="shared",
                 parts=parts, oke=text, okeLevels=levels, testLead=not levels.get("instrumental"),
                 # Singers on named parts use the harmony targets recorded with those parts.
                 vocalMode="autoharmony" if roles and lead.get("autoharmony", True) else "off",
                 sourceRevisions={k: s["revision"] for k, s in sources.items()}, **roles)
    if "0" not in draft.get("partScoreGuides", {}) and lead["_stems"].get("guide"):
        lead_guide = Path(lead["_stems"]["guide"]).with_suffix(".guide")
        if lead_guide.is_file():
            lead["_stems"]["lead-guide"] = str(lead_guide)
            draft.setdefault("partScoreGuides", {})["0"] = "lead-guide"
    if warnings:
        draft["timingWarnings"] = {key: sorted(bars) for key,bars in warnings.items()}
    if chants:
        draft["libraryChants"] = chants
    if options:
        if any(p["mic"] == options[0]["mic"] and not p.get("chantChoice") for p in parts):
            raise ValueError("Reserve one mic for the chant choice")
        draft["chantOptions"] = options
    validate(draft, lead, sources)
    score = audio.compile_draft(lead, sources, draft)
    if cues := oke_sounds.timeline(lead, draft, score, blocks):
        draft["micCues"] = cues
        if not lead.get("leadPitch") and any(c.get("values", {}).get("tone.tune.follow") for c in cues):
            raise ValueError(f"tune.follow needs the measured pitch of {lead['title']}. Run linux-four/lead_pitch.py on it")
    for part in parts:
        if not any(e["mic"] == part["mic"] and lead["bars"][part["startBar"]] <= e["start"]
                   < lead["bars"][part["endBar"]] for e in score["events"]):
            raise ValueError(f"No playable notes for mic {part['mic']} at bar {part['startBar']}")
    if finished.disk:
        # A part can bring its own backing with that voice taken out. The song's separate instruments still hold the
        # voice, so they can't stand in for it.
        prepared = bool(lead.get("playlist")) and "backing" in lead["_stems"]
        folder, item = finished.folder(lead["id"]), None
        if lead.get("playlist"):
            folder, item = finished.disk.get(lead["id"])
            lead["_stems"].setdefault("backing", str(folder / item["backing"]))
        from backing_instruments import discover_folder_stems
        inst_specs = [] if prepared else discover_folder_stems(folder, item)
        if inst_specs:
            lead["instrumentMeta"] = [
                dict(id=st["id"], label=st["label"], isDrums=st["isDrums"], role="inst:" + st["id"])
                for st in inst_specs
            ]
            for st in inst_specs:
                lead["_stems"]["inst:" + st["id"]] = st["path"]
    return draft, sources


def save_performance(path, name=None):
    """Snapshot the sources under the backing's existing library entry."""
    import karaoke_files as files
    library = files.root()
    text = path.read_text(encoding="utf-8")
    inside = library and path.resolve().is_relative_to((library / "Arrangements").resolve())
    saved = save_text(text, name or path.stem, directory=path.parent, desk_render=bool(inside))
    if inside:
        files.remember(library, path.resolve(), saved["id"], text)
    return saved


def save_text(text, name, *, desk_render=False, directory=None):
    """Compile editor content using the same recordings and rules as the CLI."""
    data = Path(os.environ.get("KARAOKE_DATA", "/mnt/storage/holmes-karaoke"))
    zone = Path(os.environ.get("KARAOKE_MIDI_ZONE", data / "tracks/midi-zone"))
    draft, sources = arrange(text, name, zone, directory=directory)
    return render_text(draft, sources, data, desk_render=desk_render)


def render_text(draft, sources, data, *, desk_render):
    """Render an already validated arrangement, including its recorded voices."""
    if desk_render:
        draft["deskRender"] = True
    with tempfile.TemporaryDirectory() as folder:
        for key, bars in draft.get("timingWarnings", {}).items():
            import sys
            print(f"Check {sources[key]['title']} at bar {bars[0]} in Beat review "
                  f"({len(bars)} uncertain bars in this performance).", file=sys.stderr)
        mix_guides(sources[draft["song"]], Path(folder))
        from two_player import return_media
        lead = sources[draft["song"]]
        returns = return_media(draft, lead)
        if fills := draft["okeLevels"].get("fills"):
            if any(max(end, source_end) >= len(lead["bars"]) for _, end, _, source_end in fills):
                raise ValueError("The fill bars are outside the recording")
            stem_fill.fill_stems(lead, fills, database_path().parent / "performance-audio" / "fills")
        prepare(lead, draft["okeLevels"], data, Path(folder))
        lead["_stems"].update(returns)
        if "continuous" in draft["okeLevels"]:
            oke_sounds.follow_guide(draft, sources[draft["song"]])
        for source in sources.values():
            if draft.get("chantOptions") and source["id"] != draft["song"]:
                source["_stems"].pop("drums", None)
            prepare_turns(source, Path(folder))
        return VersionStore(database_path()).save(draft, sources)
