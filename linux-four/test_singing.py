"""Prepare a dry virtual microphone from extracted vocal stems, off the audio thread."""

from concurrent.futures import CancelledError
from functools import lru_cache
import subprocess

import numpy as np

from audio import DATA, decode
from performance_controls import SUNG_DB


def phrase_recording(song):
    return DATA / "chants-lbd/sources" / song["id"].replace(" ", "_") / "clean-vocal.wav"


def recorded_vocal(song, cancelled):
    """Fit each extracted take once, retaining the singer's timing inside the phrase."""
    rate = 48000

    @lru_cache(maxsize=8)
    def take(guide, start, duration, frames):
        original = round(duration * rate)
        if original <= 0:
            raise ValueError("Empty recorded phrase")
        speed = original / frames
        filters = []
        while speed < 0.5:
            filters.append("atempo=0.5")
            speed *= 2
        while speed > 2:
            filters.append("atempo=2")
            speed /= 2
        if speed != 1:
            filters.append(f"atempo={speed}")
        command = [
            "ffmpeg", "-nostdin", "-v", "error", *(["-ss", str(start)] if start else []),
            "-t", str(duration), "-i", str(guide), "-ac", "1", "-ar", str(rate),
        ]
        if filters:
            command.extend(["-af", ",".join(filters)])
        raw = subprocess.check_output(command + ["-f", "s16le", "-"])
        if not raw:
            raise ValueError("Empty extracted vocal")
        return np.frombuffer(raw, "<i2")

    pcm = np.zeros(round(song["end"] * rate), "<i2")
    for guide, start, duration, a, b, lo, hi in song["recordedPhrases"]:
        if cancelled and cancelled.is_set():
            raise CancelledError
        frames = round((b - a) * rate)
        # A song can end early, in the middle of a loop or before its later passes.
        first, last = round(lo * rate), min(round(hi * rate), len(pcm))
        if frames > 0 and last > first:
            offset = first - round(a * rate)
            clip = take(guide, start, duration, frames)[offset:offset + last - first]
            if song.get("naturalTakes"):
                clip = clip.copy()
                edge = min(len(clip) // 2, round(rate * 0.005))
                if edge:
                    ramp = np.linspace(0.0, 1.0, edge)
                    clip[:edge] = clip[:edge] * ramp
                    clip[-edge:] = clip[-edge:] * ramp[::-1]
            pcm[first:first + len(clip)] = clip
    return pcm


def at_singing_level(pcm):
    """Records mix their singers at any level. A rehearsal arrives as the desk would level a singer."""
    blocks = pcm[:len(pcm) // 4800 * 4800].reshape(-1, 4800).astype("f4") / 32768
    power = np.square(blocks).mean(axis=1)
    if not len(power) or not power.max():
        return pcm
    sung = power[power >= .01 * power.max()].mean()
    gain = min(10 ** (SUNG_DB / 20) / np.sqrt(sung), 32000 / max(1, abs(pcm.astype("i4")).max()))
    return (pcm * np.float32(gain)).astype("<i2")


def prepare_vocal(song, cancelled=None, *, source="extracted"):
    """Decode and slice the extracted vocal recording for a song or arrangement."""
    if source == "computer":
        raise ValueError("Computer test vocals have been removed; use extracted vocals")
    if song.get("continuousGuide"):
        return decode(song["continuousGuide"], 1)
    if song.get("recordedPhrases"):
        return recorded_vocal(song, cancelled)
    rows = [
        row
        for lane in song.get("rows", {}).values()
        for row in lane
        if row[0] and row[1]
    ]
    if song.get("cuts") or song.get("performance"):
        rows = [
            row
            for row in rows
            if song["start"] * 1000 <= row[1][0][0] < song["end"] * 1000
        ]
    phrase = song.get("phrase")
    if phrase:
        original = phrase_recording(song)
        if original.is_file():
            tempo = song["bpm"] / phrase["bpm"]
            raw = subprocess.check_output([
                "ffmpeg", "-nostdin", "-v", "error", "-ss", str(phrase["start"]),
                "-i", str(original), "-af", f"atempo={tempo}",
                "-t", str(16 * 60 / song["bpm"]), "-ac", "1", "-ar", "48000",
                "-f", "s16le", "-",
            ])
            return np.frombuffer(raw, "<i2")
    if not rows and any(w.strip().casefold() == "instrumental" for w in song.get("cue") or []):
        return np.empty(0, "i2")
    if song.get("guide") and song["guide"].is_file():
        guide = decode(song["guide"], 1)
        if not rows:
            return guide
        pcm = np.zeros_like(guide)
        intervals = [(spans[0][0], spans[-1][1]) for _, spans in rows]
        if window := song.get("teaserWindowMs"):
            intervals.append(window)
        for lo, hi in intervals:
            start = max(0, round(lo * 48))
            end = max(start, round(hi * 48))
            pcm[start:end] = guide[start:end]
        return pcm
    raise ValueError("No extracted vocal for this song")


def rehearsal_vocal(song, cancelled=None):
    """What a test vocal plays on the desk."""
    from timed_speech import rehearsal_take
    take = rehearsal_take(song)
    if take:
        return at_singing_level(decode(take, 1))
    return at_singing_level(prepare_vocal(song, cancelled))
