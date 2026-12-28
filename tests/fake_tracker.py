"""Stands in for the analysis environment's pitch trackers, which CI lacks.

Called as they are: SCRIPT --track GUIDE OUTPUT ... Every guide gets a held note that tells its length, in cents:
6000 plus the length in 10 ms steps. $TRACKED lists the guides it was given.
"""
import json
import os
from pathlib import Path
import subprocess
import sys


def install(folder):
    """The environment that makes lead_pitch call this file."""
    python = Path(folder) / "analysis-python"
    python.write_text(f"#!/bin/sh\nexec {sys.executable} {Path(__file__).resolve()} \"$@\"\n")
    python.chmod(0o755)
    log = Path(folder) / "tracked"
    log.touch()
    return dict(KARAOKE_ANALYSIS_PYTHON=str(python), TRACKED=str(log))


if __name__ == "__main__":
    _, script, flag, *jobs = sys.argv
    assert Path(script).name == "lead_pitch.py" and flag == "--track"
    for guide, output in zip(jobs[::2], jobs[1::2]):
        with open(os.environ["TRACKED"], "a") as log:
            print(guide, file=log)
        pcm = subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", "-i", guide, "-ac", "1", "-ar", "8000",
                                       "-f", "s16le", "-"])
        steps = round(len(pcm) / 2 / 80)
        Path(output).write_text(json.dumps([6000 + steps if any(pcm) else None] * steps))
