"""Retain independently usable parts and song regions on the recording clock."""

from collections import Counter
from pathlib import Path
import filecmp
import math
import shutil


VOCAL_ROLES = {"lead-vocal", "lead-harmony", "backing-vocal", "backing-vocal-loop", "mixed-vocals"}
ROLES = VOCAL_ROLES | {"instrument", "percussion", "accompaniment"}


def check_rows(rows, seconds):
    if not isinstance(rows, list):
        raise ValueError("Expected an array of lyric rows")
    for words, spans in rows:
        if not words or len(words) != len(spans):
            raise ValueError("Word and span counts differ")
        for word, (start, end) in zip(words, spans):
            if (not isinstance(word, str) or not word.strip()
                    or not 0 <= start < end <= seconds * 1000 + 20):
                raise ValueError("Invalid lyric interval")
        if any(a[0] > b[0] for a, b in zip(spans, spans[1:])):
            raise ValueError("Words out of order")


def check_midi(path):
    # Imports run in the desk interpreter. Check that every declared track is present
    # before archiving model output from a potentially interrupted analysis worker.
    length = path.stat().st_size
    with path.open("rb") as stream:
        header = stream.read(14)
        if len(header) != 14 or header[:8] != b"MThd\0\0\0\x06":
            raise ValueError(f"Invalid MIDI header in {path.name}")
        count = int.from_bytes(header[10:12], "big")
        if not count:
            raise ValueError(f"No MIDI tracks in {path.name}")
        for _ in range(count):
            chunk = stream.read(8)
            size = int.from_bytes(chunk[4:], "big")
            if len(chunk) != 8 or chunk[:4] != b"MTrk" or not 0 < size <= length - stream.tell():
                raise ValueError(f"Incomplete MIDI track in {path.name}")
            stream.seek(size, 1)


def preserve_extraction(extraction, job, out, seconds, duration):
    """Copy declared assets into the staged Full edition. Paths in the result are song-relative."""
    def asset(name, midi=False):
        if not isinstance(name, str) or not name or Path(name).name != name:
            raise ValueError(f"Expected a job-local extraction asset, got {name!r}")
        path = job / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Missing job-local extraction asset {name}")
        if midi:
            if path.suffix.lower() not in (".mid", ".midi"):
                raise ValueError(f"Expected a MIDI file for {name}")
            check_midi(path)
        else:
            if path.suffix.lower() not in (".wav", ".flac"):
                raise ValueError(f"Expected lossless audio for {name}")
            if abs(duration(path) - seconds) > .15:
                raise ValueError(f"{name} must match the source clock")
            if name in ("backing.wav", "drums.wav", "guide.wav") and (out / name).is_file():
                if filecmp.cmp(path, out / name, shallow=False):
                    return name
        dest = out / "extraction" / name
        if not dest.exists():
            dest.parent.mkdir(exist_ok=True)
            shutil.copyfile(path, dest)
        return str(dest.relative_to(out))

    parts = {}
    for ident, entry in extraction.get("parts", {}).items():
        role = entry.get("role")
        if not ident.strip() or role not in ROLES:
            raise ValueError(f"Unknown extraction part or role for {ident!r}")
        part = dict(entry)
        if "audio" in part:
            part["audio"] = asset(part["audio"])
        if "midi" in part:
            part["midi"] = asset(part["midi"], midi=True)
        if "rows" in part:
            if role not in VOCAL_ROLES:
                raise ValueError(f"Expected a vocal part for lyrics on {ident}")
            check_rows(part["rows"], seconds)
        parts[ident] = part

    primary = extraction.get("lyricPart")
    if primary is not None and parts.get(primary, {}).get("role") not in VOCAL_ROLES:
        raise ValueError("lyricPart must identify the voice singing the main lyric rows")
    for name, part in parts.items():
        if part["role"] == "lead-harmony":
            if parts.get(part.get("follows"), {}).get("role") != "lead-vocal":
                raise ValueError(f"Expected a lead vocal for the harmony {name} to follow")

    result = dict(extraction, parts=parts)
    for name in ("rawMidi", "arrangementMidi"):
        if name in result:
            result[name] = asset(result[name], midi=True)
    if "beats" in result:
        beats = result["beats"]
        if (any(type(t) not in (int, float) or not math.isfinite(t) or not 0 <= t <= seconds + .02 for t in beats)
                or any(b <= a for a, b in zip(beats, beats[1:]))):
            raise ValueError("Expected ordered beat timestamps in recording seconds")
    if "regions" in extraction:
        regions, counts, last_end = [], Counter(), 0
        for region in extraction["regions"]:
            kind = region["kind"]
            a, b = region["startMs"], region["endMs"]
            if (not isinstance(kind, str) or not kind.strip() or type(a) is not int or type(b) is not int
                    or not last_end <= a < b <= round(seconds * 1000) + 20):
                raise ValueError("Expected ordered, nonoverlapping regions on the recording clock")
            counts[kind] += 1
            label = f"Verse {counts[kind]}" if kind == "verse" else kind.capitalize()
            regions.append(dict(region, label=region.get("label", label)))
            last_end = b
        result["regions"] = regions
    return result


def independent_lyrics(extraction):
    """Return additional karaoke lanes. The selected singer already has a display lane."""
    return {"part:" + ident: part["rows"] for ident, part in extraction["parts"].items()
            if part.get("rows") and ident != extraction.get("lyricPart")
            and (part["role"] != "lead-harmony" or part.get("separateLyrics") is True)}
