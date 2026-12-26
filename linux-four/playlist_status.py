"""Serve read-only batch status alongside the playlist download status."""
import collections
from datetime import datetime
from html import escape
import os
from pathlib import Path
import tempfile
import time

from playlist_extraction import ROOT, batch_items, output, read

DESTINATION = ROOT.parents[1] / "tracks/chord-progressions/extraction-status.html"


def section(title, entries, opened=False):
    if not entries:
        return ""
    items = "".join(f"<li>{escape(row)}</li>" for row in sorted(entries, key=str.casefold))
    opened_attr = " open" if opened else ""
    return f"<details{opened_attr}><summary>{title} ({len(entries)})</summary><ul>{items}</ul></details>"


def model_stage(job):
    for name, stage in (
        ("stems-verified.json", "validating outputs"),
        ("all-parts.mid", "archiving stems"),
        ("dettato-raw.mid", "extracting vocal MIDI"),
        ("rows.json", "extracting whole-recording MIDI"),
        ("guide.wav", "extracting lyric timing"),
        ("detected-bars.json", "separating stems"),
    ):
        if (job / name).is_file():
            return stage
    return "measuring beats"


def page(items, active):
    grouped = collections.defaultdict(list)
    supplemental = []
    verified_supplemental = 0
    for row, item in items.items():
        if item.get("supplemental"):
            job = output(row, item)
            if (job / "complete.json").is_file():
                status = "verified"
                verified_supplemental += 1
            elif (job / "error.json").is_file():
                status = "extraction needs review"
            elif (job / "source.json").is_file():
                status = model_stage(job)
            else:
                status = "queued"
            supplemental.append(f"{row} ({status})")
            continue
        status = item.get("status", "unknown")
        if status != "ready":
            grouped["awaiting"].append(f"{row} ({status})")
            continue
        job = output(row, item)
        if (job / "complete.json").is_file():
            try:
                summary = read(job / "complete.json")
                method = ("Published sheet recovered on the vocal" if summary.get("publishedAlignment")
                          else str(summary.get("lyrics", "Unknown")))
                grouped["complete"].append(f"{row} ({method})")
                grouped[method].append(row)
            except (OSError, ValueError, KeyError, TypeError):
                grouped["review"].append(row)
        elif row in active:
            grouped["active"].append(f"{row} ({model_stage(job)})")
        elif (job / "error.json").is_file():
            try:
                err_data = read(job / "error.json")
                attempts = len(err_data) if isinstance(err_data, (list, dict)) else 3
            except (OSError, ValueError, TypeError):
                attempts = 3
            grouped["review" if attempts >= 3 else "retry"].append(row)
        else:
            grouped["queued"].append(row)
    stamp = datetime.now().astimezone().strftime("%b %d, %Y at %I:%M:%S %p %Z")
    force = len(grouped["Forced alignment with release estimates"])
    estimates = len(grouped["Whisper word-timing estimates"])
    empty = len(grouped["No words recognized"])
    instrumental = len(grouped["Instrumental edition"])
    badge = ""
    if len(grouped["complete"]) + verified_supplemental == len(items):
        report = ROOT / "verification.log"
        result = report.read_text(encoding="utf-8") if report.is_file() else ""
        if f"{len(items)} recordings independently verified" in result:
            badge = "<p>Independent batch verification completed.</p>"
        elif "verification failures:" in result:
            badge = "<p>Independent batch verification found outputs that need review.</p>"
        else:
            badge = "<p>Independent batch verification is pending or running.</p>"
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
        '<meta http-equiv="refresh" content="30"><title>Karaoke extraction status</title>'
        '<style>body{font:18px system-ui;max-width:58rem;margin:2rem auto;padding:0 1rem}'
        'li{margin:.25rem 0}details{margin:1rem 0}summary{cursor:pointer}</style>'
        '<h1>Karaoke extraction status</h1>'
        f"<p>{len(grouped['complete'])} of {len(items) - len(supplemental)} playlist recordings verified. Updated {stamp}.</p>"
        '<p>Full-recording stems, beats, MIDI and lyric timing. '
        'Lyric estimates are identified when edition-matched forced alignment is unavailable.</p>'
        '<p><a href="lyric-review.html">Published lyric checks, corrections and sections by recording</a></p>'
        f"<p>Lyric timing methods · Initial forced alignment ({force}) · "
        f"Recovered published alignment ({len(grouped['Published sheet recovered on the vocal'])}) · "
        f"Recognition estimates ({estimates}) · "
        f"Instrumental editions ({instrumental}) · No words recognized ({empty})</p>"
        + badge
        + section("Processing", grouped["active"], True)
        + section("Ready for extraction", grouped["queued"])
        + section("Waiting for a confirmed download", grouped["awaiting"])
        + section("Retry pending", grouped["retry"], True)
        + section("Extraction needs review", grouped["review"], True)
        + section("Supplemental recordings", supplemental, True)
        + section("Verified outputs", grouped["complete"])
        + "</html>\n"
    )


def update():
    items = batch_items()
    status_file = ROOT / "status.json"
    try:
        status = read(status_file) if status_file.exists() else {}
    except (OSError, ValueError, TypeError):
        status = {}
    if not isinstance(status, dict):
        status = {}
    updated = status.get("updated", 0)
    active = (status.get("active", [])
              if isinstance(updated, (int, float)) and time.time() - updated < 720 else [])
    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    html = page(items, active)
    with tempfile.NamedTemporaryFile(dir=DESTINATION.parent, suffix=".tmp", delete=False, mode="w", encoding="utf-8") as handle:
        temp = Path(handle.name)
        try:
            handle.write(html)
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            temp.replace(DESTINATION)
        finally:
            temp.unlink(missing_ok=True)


if __name__ == "__main__":
    import sys
    while True:
        try:
            update()
        except Exception as error:
            print(error, flush=True)
        if "--once" in sys.argv:
            break
        time.sleep(20)
