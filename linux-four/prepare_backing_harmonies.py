"""Prepare an existing cut from two independently timed singer guides on the same clock."""

import argparse
from pathlib import Path
import hashlib
import json
import wave

from backing_harmonies import recording_lines, shared_words
from import_queue import read, save
from song_key import audio_stamp


def lyric_stamp(rows):
    return hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()


def recorded_guide_chart(folder, track, guide, backing, rows=None):
    """Load a measured chart only for the catalog edition and audio that produced it."""
    path = folder / "recorded-vocal-harmony.json"
    if not path.is_file() or not guide or not backing:
        return []
    guide, backing = Path(guide), Path(backing)
    if not guide.is_file() or not backing.is_file():
        return []
    chart = read(path)
    if (
        chart.get("id") != track
        or chart.get("guideStamp") != audio_stamp(guide)
        or chart.get("bedStamp") != audio_stamp(backing)
    ):
        return []
    if rows is not None and chart.get("lyricStamp") != lyric_stamp(rows):
        return []
    return chart.get("backingHarmonyMs", [])


def prepare_catalog_guide(song, backing, output, language):
    """Measure a built-in guide on the exact accompaniment clock selected by the desk."""
    import tempfile
    from dettato_voices import hear_voices
    from import_job import duration
    from playlist_harmonies import analyze
    from transcript_audit import digest

    guide = song.get("guide")
    rows = song.get("rows", {}).get("lead", [])
    if not guide or not backing or not rows:
        raise ValueError(
            "This entry needs a lead guide, accompaniment and timed lead words"
        )
    guide, backing = Path(guide), Path(backing)
    stamps = audio_stamp(guide), audio_stamp(backing)
    seconds = duration(guide)
    if abs(seconds - duration(backing)) > 0.15:
        raise ValueError(
            "The catalog guide and accompaniment have different playback clocks"
        )
    with tempfile.TemporaryDirectory(prefix="catalog-harmony-") as tmp:
        folder = Path(tmp)
        (folder / "guide.wav").symlink_to(guide.resolve())
        identity = digest(guide)
        save(folder / "source.json", dict(sha256=identity, seconds=seconds))
        save(folder / "stems-verified.json", dict(guide=identity))
        save(folder / "vocals-notes.json", hear_voices(guide, 0, seconds))
        parts = {
            key: dict(role="lead-vocal", rows=lane)
            for key, lane in song["rows"].items()
        }
        meta = dict(
            rows=rows,
            lyricTiming=dict(language=language),
            extraction=dict(lyricPart="lead", parts=parts),
        )
        evidence, line = analyze(folder, meta, folder)
    if stamps != (audio_stamp(guide), audio_stamp(backing)):
        raise ValueError("The catalog audio changed during harmony extraction")
    receipt = dict(
        id=song["id"],
        guideStamp=stamps[0],
        bedStamp=stamps[1],
        lyricStamp=lyric_stamp(rows),
        backingHarmonyMs=line,
        phraseSpansMs=evidence.get("phraseSpansMs", []),
    )
    output.mkdir(parents=True, exist_ok=True)
    save(output / "recorded-vocal-harmony.json", receipt)
    return receipt


def current_chart(line, song, counterpart, backing):
    if not counterpart or line.get("leadId") != song["id"]:
        return False
    stamps = [
        (backing, "audioStamp"),
        (song.get("guide"), "leadGuideStamp"),
        (counterpart.get("guide"), "backingGuideStamp"),
        (counterpart.get("bed"), "backingBedStamp"),
    ]
    return all(
        path and path.is_file() and audio_stamp(path) == line.get(name)
        for path, name in stamps
    ) and all(
        lyric_stamp(record["rows"]["lead"]) == line.get(name)
        for record, name in ((song, "leadWords"), (counterpart, "backingWords"))
    )


def prepare(lead, double, cut_id, *, write=False):
    def load(path):
        song = read(path)
        cut = next(c for c in song["cuts"] if c["id"] == cut_id)
        return cut, path.parent / cut["audio"]

    lc, left = load(lead)
    bc, right = load(double)

    def frames(path):
        with wave.open(str(path), "rb") as wav:
            return wav.getframerate(), wav.getnframes()

    backing = left / "backing.wav"

    # Require the exact same backing PCM, including trims and tempo changes.
    def digest(path):
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").digest()

    if (
        left != right
        and not backing.samefile(right / "backing.wav")
        and digest(backing) != digest(right / "backing.wav")
    ):
        raise ValueError("The singers must share the same backing and cut clock")
    rate, count = frames(backing)
    for folder in (left, right):
        if frames(folder / "guide.wav") != (rate, count):
            raise ValueError("Guide and backing sample clocks differ")
    spans = shared_words(lc["rows"]["lead"], bc["rows"]["lead"])
    seconds = count / rate
    parts = {
        "lead": dict(role="lead-vocal", audio="guide.wav"),
        "double": dict(
            role="lead-harmony",
            follows="lead",
            singleSinger=True,
            audio=str((right / "guide.wav").resolve()),
            phraseSpansMs=spans,
        ),
    }
    line = recording_lines({"parts": parts}, left, seconds).get("lead", [])
    result = dict(
        backingHarmonyMs=line,
        phraseSpansMs=spans,
        audioStamp=audio_stamp(backing),
        leadGuideStamp=audio_stamp(left / "guide.wav"),
        leadWords=lyric_stamp(lc["rows"]["lead"]),
        backingGuideStamp=audio_stamp(right / "guide.wav"),
        backingBedStamp=audio_stamp(right / "backing.wav"),
        backingWords=lyric_stamp(bc["rows"]["lead"]),
        leadId=f"{lead.parent.name}/{cut_id}",
        backingId=f"{double.parent.name}/{cut_id}",
        follows=lead.parent.name,
        backingSinger=double.parent.name,
        source="Two aligned singer guides and matching words",
    )
    if write:
        save(left / "backing-harmonies.json", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lead", type=Path, nargs="?")
    p.add_argument("double", type=Path, nargs="?")
    p.add_argument(
        "--catalog-guide",
        metavar="TRACK",
        help="Analyze a built-in guide on its playback clock",
    )
    p.add_argument("--language", default="auto", help="Language of the built-in guide")
    p.add_argument("--cut", default="full")
    args = p.parse_args()
    if args.catalog_guide and not (args.lead or args.double):
        from audio import DATA
        from playback import catalog, playback_files

        song = catalog().get(args.catalog_guide)
        if not song or song.get("cuts"):
            p.error("Choose a built-in desk track ID")
        result = prepare_catalog_guide(
            song,
            playback_files(song)[0],
            DATA / "private/linux-four/playback" / song["id"],
            args.language,
        )
    elif args.lead and args.double and not args.catalog_guide:
        result = prepare(args.lead, args.double, args.cut, write=True)
    else:
        p.error("Supply two timed editions or --catalog-guide TRACK")
    print(
        f"Prepared {len(result['backingHarmonyMs'])} note intervals from {len(result['phraseSpansMs'])} shared phrases"
    )
