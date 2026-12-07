"""Render an input mic and a song-builder part schedule through the offline native desk."""

import ctypes as C
import json
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from audio import FP, PARAMS
from clip_clock import ClipClock
from desk_audio import DeskAudio
from song_builder_desk import install_scores
from song_voice_presets import DEFAULT, VOICE_IDS

RATE = 48000


def render_voice(mic, notes, parts, *, seek=0, bpm=120, tempo_changes=(), carrier=None, live_preset=None):
    """parts contains (start seconds, end seconds, resolved voice ID) for one mic."""
    # Automation is on the input sample clock, just like an operator moving
    # the tempo control during a performance. Split blocks at event boundaries.
    events = {}
    for seconds, tempo in tempo_changes:
        if not np.isfinite([seconds, tempo]).all() or seconds < 0 or tempo <= 0:
            raise ValueError("Tempo events need a nonnegative time and positive BPM")
        events[round(seconds * RATE)] = tempo
    audio = DeskAudio()
    try:
        end = max(p[1] for p in parts) + 0.1
        song = {"track": "audition-bed", "start": 0, "end": end, "loop": False, "bpm": bpm}
        lane = {
            "builderNotes": [[*n, n[2], 0, 1] if len(n) == 3 else n for n in notes],
            "builderEffects": [[a, b, b, 0, 0, 0] for a, b, _ in parts],
            "builderMic": 1,
            "builderPresets": [DEFAULT if live_preset is not None else key for _, _, key in parts],
            "bpm": bpm,
            "downbeats": list(np.arange(0, end + 240 / bpm, 240 / bpm)),
        }
        if carrier is not None:
            lane["builderCarrier"] = carrier
        install_scores(audio, {"audition": lane})
        audio.prepare_track(np.zeros(2 * round(end * RATE), "i2"), None, song)
        song["downbeats"] = lane["downbeats"]
        audio.call("stage_clock", *audio.clock_args(ClipClock(song)))
        audio.call("launch_at", -1, 0)
        values = (C.c_float * len(PARAMS))(*(p[3] for p in PARAMS))
        audio.call("config", 0, VOICE_IDS[live_preset] if live_preset is not None else 1, b"audition", 0, 0, values)
        audio.call("carrier_clock", 0, 0, bpm)
        audio.call("live", 0, 1)
        audio.call("backing_enabled", False)
        audio.call("tempo", bpm)
        audio.call("transport", 1, round(seek * RATE))
        audio.call("transport", 0, 1)
        pcm = np.ascontiguousarray(mic, dtype="f4")
        inputs = (FP * 4)()
        left, right = np.zeros((2, len(pcm)), "f4")
        boundaries = sorted({0, len(pcm), *(at for at in events if at < len(pcm))})
        for begin, end in zip(boundaries, boundaries[1:]):
            if begin in events:
                audio.call("tempo", events[begin])
            for i in range(begin, end, 256):
                inputs[0] = pcm[i:].ctypes.data_as(FP)
                audio.call(
                    "render",
                    inputs,
                    left[i:].ctypes.data_as(FP),
                    right[i:].ctypes.data_as(FP),
                    min(256, end - i),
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
