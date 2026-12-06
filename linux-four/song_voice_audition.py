"""Audition the selected song part in a private instance of the native desk."""

import json
import os
import subprocess
import sys
from pathlib import Path

import song_builder_audio as audio
from song_voice_presets import effective_sound


def render_mic_preview(song, sources, draft, mic, bar, dest):
    """Render a recorded guide as the mic. The offline child never opens a JACK client."""
    part = next((p for p in draft["parts"] if p["mic"] == mic and p["startBar"] <= bar < p["endBar"]), None)
    if not part:
        raise ValueError("Select a placed mic part")
    source = sources[part["sourceSong"]]
    section = next(s for s in source["sections"] if s["id"] == part["section"])
    guide = source.get("_stems", {}).get("guide")
    if not guide:
        raise ValueError("This recording has no vocal guide to use as a sample mic")
    start, stop = song["bars"][bar], song["bars"][part["endBar"]]
    score = audio.compile_draft(song, sources, dict(draft, parts=[dict(part, delay=None)]))
    events = [e for e in score["events"] if e["start"] < stop and e["end"] > start]
    if not events:
        raise ValueError("No carrier notes in the selected passage")
    start = max(start, min(e["start"] for e in events))
    seconds = min(6, stop - start, section["end"] - section["start"])
    notes = [
        [
            max(0, e["start"] - start),
            min(seconds, e["end"] - start),
            e["pitch"],
            e["previousPitch"],
            e["glideMs"] / 1000,
            e["velocity"] / 127,
        ]
        for e in events
        if e["start"] < start + seconds
    ]
    env = dict(os.environ)
    runtime = env.get("KARAOKE_RUNTIME")
    config = Path(env.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "karaokeclash/runtime"
    if not runtime and config.is_file():
        runtime = config.read_text().strip()
    if not runtime:
        raise ValueError("The desk runtime is required for a live-preset audition")
    env.update(
        KARAOKE_RUNTIME=runtime,
        PYTHONPATH=os.pathsep.join(
            [str(Path(__file__).parent), str(Path(runtime) / "linux-four"), env.get("PYTHONPATH", "")]
        ),
    )
    payload = {
        "seconds": seconds,
        "bpm": 240 / (song["bars"][bar + 1] - song["bars"][bar]),
        "notes": notes,
        "source": str(guide),
        "offset": section["start"] + source.get("cutStart", 0),
        "preset": effective_sound(draft, part),
    }
    result = subprocess.run(
        [sys.executable, Path(__file__).with_name("song_voice_render.py"), dest],
        input=json.dumps(payload),
        capture_output=True,
        check=False,
        text=True,
        timeout=120,
        env=env,
    )
    if result.returncode:
        reason = result.stderr.strip().splitlines()
        raise ValueError(reason[-1] if reason else "Could not render this mic preset")
