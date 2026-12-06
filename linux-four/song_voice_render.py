"""Render an input mic and a song-builder part schedule through the offline native desk."""

import ctypes as C
import json
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from audio import FP, PARAMS
from desk_audio import DeskAudio
from song_builder_desk import install_scores

RATE = 48000


def render_voice(mic, notes, parts, *, seek=0, bpm=120):
    """parts contains (start seconds, end seconds, resolved voice ID) for one mic."""
    audio = DeskAudio()
    try:
        end = max(p[1] for p in parts) + 0.1
        song = {"track": "audition-bed", "start": 0, "end": end, "loop": False, "bpm": bpm}
        lane = {
            "builderNotes": [[*n, n[2], 0, 1] if len(n) == 3 else n for n in notes],
            "builderEffects": [[a, b, b, 0, 0, 0] for a, b, _ in parts],
            "builderMic": 1,
            "builderPresets": [key for _, _, key in parts],
            "bpm": bpm,
            "downbeats": list(np.arange(0, end + 240 / bpm, 240 / bpm)),
        }
        install_scores(audio, {"audition": lane})
        audio.prepare_track(np.zeros(2 * round(end * RATE), "i2"), None, song)
        audio.call("launch_at", -1, 0)
        values = (C.c_float * len(PARAMS))(*(p[3] for p in PARAMS))
        audio.call("config", 0, 1, b"audition", 0, 0, values)
        audio.call("live", 0, 1)
        audio.call("backing_enabled", False)
        audio.call("tempo", bpm)
        audio.call("transport", 1, round(seek * RATE))
        audio.call("transport", 0, 1)
        pcm = np.ascontiguousarray(mic, dtype="f4")
        inputs = (FP * 4)()
        left, right = np.zeros((2, len(pcm)), "f4")
        for i in range(0, len(pcm), 256):
            inputs[0] = pcm[i:].ctypes.data_as(FP)
            audio.call(
                "render",
                inputs,
                left[i:].ctypes.data_as(FP),
                right[i:].ctypes.data_as(FP),
                min(256, len(pcm) - i),
            )
        return np.stack((left, right), axis=1)
    finally:
        audio.close()


def sample_mic(payload, output):
    duration = payload["seconds"]
    raw = subprocess.check_output(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-ss",
            str(payload["offset"]),
            "-i",
            payload["source"],
            "-t",
            str(duration),
            "-ac",
            "1",
            "-ar",
            str(RATE),
            "-f",
            "f32le",
            "-",
        ]
    )
    mic = np.frombuffer(raw, "<f4")
    if len(mic) < RATE // 10 or np.max(abs(mic)) < 1.0e-4:
        raise ValueError("No audible sample mic at this position")
    stereo = render_voice(mic, payload["notes"], [(0, duration, payload["preset"])], bpm=payload["bpm"])
    with wave.open(str(output), "wb") as writer:
        writer.setparams((2, 2, RATE, 0, "NONE", ""))
        writer.writeframes(np.rint(32767 * stereo.clip(-1, 1)).astype("<i2").tobytes())


if __name__ == "__main__":
    sample_mic(json.load(sys.stdin), Path(sys.argv[1]))
