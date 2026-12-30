"""Fit a spoken rehearsal take to the singer's cues, without applying any tuning."""

import argparse
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import wave

import numpy as np

from audio import DATA

RATE = 24000  # The offline speech model's native clock.
VOWELS = frozenset("aeiouɑɐɒæəɛɜɪɔʊʌᵊIWOAY")
ROOT = DATA / "private/linux-four/timed-speech"


@lru_cache(maxsize=256)
def _guide_digest(guide, identity):
    # Include the file identity in the cache key so editing or replacing a
    # recording invalidates it without rereading every guide on each rehearsal.
    with guide.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def take_path(guide, rows):
    """A copied or archived guide is the same take only if its words and timing match too."""
    guide = Path(guide)
    if guide.parent.name == "Media" and re.fullmatch("[0-9a-f]{64}", guide.name):
        key = guide.name
    else:
        info = guide.stat()
        key = _guide_digest(guide, (info.st_dev, info.st_ino, info.st_size, info.st_ctime_ns))
    timing = json.dumps(rows, separators=(",", ":"), ensure_ascii=False).encode()
    return ROOT / key / (hashlib.sha256(timing).hexdigest() + ".wav")


def rehearsal_take(song):
    if not ROOT.is_dir() or os.environ.get("KARAOKE_TEST_VOCALS") == "original":
        return None
    guide = song.get("continuousGuide") or song.get("guide")
    lanes = song.get("rows", {})
    rows = lanes.get("lead")
    if any(track for name, track in lanes.items() if name != "lead"):
        return None
    if not song.get("continuousGuide") and (song.get("recordedPhrases") or song.get("phrase")):
        return None
    if not guide or not rows or not Path(guide).is_file():
        return None
    path = take_path(guide, rows)
    if path.is_file() and os.environ.get("KARAOKE_TEST_VOCALS") == "soulx":
        sung = path.with_suffix(".soulx.wav")
        if sung.is_file():
            return sung
    return path if path.is_file() else None


def speak(voice, styles, words):
    """Read a line in context, keeping each phone's source interval at 24 kHz."""
    from neural_voice import word_phones
    tokens = [("_", -1)]
    for owner, phones in enumerate(word_phones(words)):
        if owner:
            tokens.append((" ", -1))
        tokens.extend((c, owner) for c in phones if c in voice.vocab)
    tokens.append(("_", -1))
    if len(tokens) > 512:
        raise ValueError("Split long speech lines at a phrase boundary")
    ids = np.array([[voice.vocab.get(c, 0) if c != "_" else 0 for c, _ in tokens]], np.int64)
    pcm, lengths = voice.session.run(["waveform", "duration"], {
        "input_ids": ids, "style": styles[len(tokens) - 3], "speed": np.array([.72], "f4")})
    # As in NeuralVoice.words, Kokoro counts 25 ms frames with a three-frame offset.
    edges = np.clip((np.r_[0, np.cumsum(lengths)] - 3) * 600, 0, len(pcm)).astype(int)
    groups = [[] for _ in words]
    start = None
    for i, (phone, owner) in enumerate(tokens):
        if owner < 0 or phone in " .,;:?!…":
            start = None
        elif phone in "ˈˌ":
            start = edges[i]
        else:
            groups[owner].append((phone, edges[i] if start is None else start, edges[i+1]))
            start = None
    return np.ascontiguousarray(pcm, dtype="f4"), groups


def vowel_body(pcm, a, b):
    """Exclude a fading tail or an aspirated release from the part we sustain."""
    n = RATE // 100
    steps = (b - a) // n
    if steps < 6:
        return a, b
    power = np.mean(pcm[a:a+steps*n].reshape(steps, n)**2, axis=1)
    active = np.flatnonzero(power >= power.max() * .16)
    left = a + active[0] * n
    right = a + (active[-1]+1) * n
    return (left, right) if right-left >= 3*n else (a, b)


def anchors(pcm, phones, frames):
    """Leave each consonant once at speech speed. Give the extra time to vowel centres."""
    first, last = phones[0][1], phones[-1][2]
    centres = []
    for c, a, b in phones:
        if c in VOWELS and b > a:
            if centres and a == centres[-1][1]:
                centres[-1][1] = b
            else:
                centres.append([a, b])
    if frames <= last - first or not centres:
        return [0, frames], [first, last]
    extra = frames - (last - first)
    weights = np.array([b - a for a, b in centres], float)
    shares = extra * weights / weights.sum()
    source, target = [first], [0]
    added = 0
    for (a, b), share in zip(centres, shares):
        # Keep the transition into and out of each vowel. In particular, the
        # second half of a diphthong should arrive just before the release.
        a, b = vowel_body(pcm, a, b)
        left, right = a + (b-a)*.18, a + (b-a)*.75
        source.extend((left, right))
        target.extend((left - first + added, right - first + added + share))
        added += share
    return [*target, frames], [*source, last]


def fit_word(pcm, phones, frames):
    """Waveform-similarity overlap-add. Align neighbouring grains to the same glottal cycle."""
    if not phones or frames < 2 or phones[0][1] >= phones[-1][2]:
        return np.zeros(frames, "f4")
    start, end = phones[0][1], phones[-1][2]
    if phones[-1][0] in VOWELS:
        _, tail = vowel_body(pcm, phones[-1][1], end)
        end = min(end, tail + RATE//25)
        phones = [*phones[:-1], (*phones[-1][:2], end)]
    target, source = anchors(pcm, phones, frames)
    hop = min(240, (end-start)//3, frames//2)
    if hop < 2:
        return np.zeros(frames, "f4")
    fade = (.5 - .5*np.cos(np.linspace(0, np.pi, hop))).astype("f4")
    result = np.zeros(frames + 2*hop, "f4")
    positions = np.interp(np.arange(hop, frames+hop, hop), target, source) - hop
    for i, pos in enumerate(positions):
        at = i * hop
        base = max(start, min(end-2*hop, round(pos)))
        if i:
            old = result[at:at+hop]
            lo, hi = max(start, base-165), min(end-2*hop, base+165)
            area = pcm[lo:hi+hop]
            power = np.r_[0., np.cumsum(area*area)]
            # Squared distance also penalizes abrupt gain changes.
            cost = power[hop:] - power[:-hop] - 2*np.correlate(area, old, "valid")
            cost += .08 * np.dot(old, old) * (np.arange(lo-base, hi-base+1)/165)**2
            base = lo + int(cost.argmin())
            old += fade * (pcm[base:base+hop] - old)
        else:
            result[:hop] = pcm[start:start+hop]
        result[at+hop:at+2*hop] = pcm[base+hop:base+2*hop]
    out = result[:frames]
    edge = min(frames//2, 144)
    ramp = np.linspace(0, 1, edge)
    out[:edge] *= ramp
    out[-edge:] *= ramp[::-1]
    return out


def render(rows, seconds, read, pronunciations=None):
    """One dry mic. A cue may be one syllable of a longer word. Rests stay silent."""
    pronunciations = pronunciations or {}
    output = np.zeros(round(seconds*RATE), "f4")
    previous = 0
    for words, spans in rows:
        if not words:
            continue
        line = tuple(pronunciations.get(word.casefold(), word) for word in words)
        pcm, groups = read(line)
        for word, said, (lo, hi), phones in zip(words, line, spans, groups, strict=True):
            a, b = max(0, round(lo*RATE/1000)), min(len(output), round(hi*RATE/1000))
            if a < previous or b <= a:
                raise ValueError(f"Invalid or overlapping cue at {lo} ms on {word!r}")
            previous = b
            if not any(c.isalnum() for c in word):
                continue
            x = fit_word(pcm, phones, b-a)
            # Connected speech sometimes swallows a whole short word. Use
            # its isolated pronunciation only when its own cue is inaudible.
            if np.sqrt(np.mean(x*x)) < .008 and len(line) > 1:
                isolated, single = read((said,))
                x = fit_word(isolated, single[0], b-a)
            # Keep the relative accents of speech while lifting whispered syllables.
            rms = float(np.sqrt(np.mean(x*x)))
            if rms < 1e-5:
                raise ValueError(f"Silent speech for {word!r} at {lo} ms")
            gain = np.clip((.075/rms)**.75, .3, 5.)
            output[a:b] = x * gain
    return finish(output, rows)


def finish(output, rows):
    """Remove the model's changing DC bias before setting levels or tuning the voice."""
    from scipy.signal import butter, resample_poly, sosfiltfilt
    filtered = sosfiltfilt(butter(3, 79, btype="highpass", fs=RATE, output="sos"), output)
    signal = resample_poly(filtered.astype("f4"), 2, 1)
    end = 0
    for words, spans in rows:
        for word, (a, b) in zip(words, spans):
            if any(c.isalnum() for c in word):
                signal[end:max(0, round(a*48))] = 0
                end = max(0, round(b*48))
    signal[end:] = 0
    return np.rint(np.clip(signal, -.98, .98)*32767).astype("<i2")


def install(path, pcm):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as stage:
        temp = Path(stage)/"take.wav"
        with wave.open(str(temp), "wb") as f:
            f.setparams((1, 2, 48000, 0, "NONE", ""))
            f.writeframes(pcm.tobytes())
        temp.replace(path)


def main():
    from neural_voice import installed_voice
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("song", type=Path, help="Song directory containing song.json and analysis.json")
    parser.add_argument("--part", default="lead", help="lead or a key from parts/parts.json")
    parser.add_argument("--voice", type=Path, help="Kokoro voice .bin (default am_echo)")
    parser.add_argument("--register", type=float, default=1., help="Scale the speaking pitch for a connected take")
    parser.add_argument("--stretch", action="store_true", help="Use the older word-by-word stretch")
    parser.add_argument("--pronounce", action="append", default=[], metavar="WRITTEN=SPOKEN")
    parser.add_argument("--remove", action="store_true", help="Restore this part's original test vocal")
    args = parser.parse_args()
    root = args.song
    if not (root/"song.json").is_file():
        parser.error("Choose a song folder containing song.json")
    song = json.loads((root/"song.json").read_text())
    if not song.get("seconds"):
        parser.error("This song has no recording duration. Choose an analyzed song with a guide.")
    if args.part == "lead":
        if not song.get("analysis") or not song.get("guide"):
            parser.error("This song needs an analysis and a vocal guide")
        rows = json.loads((root/song["analysis"]).read_text())["rows"]
        guide = root/song["guide"]
    else:
        index = root/"parts/parts.json"
        parts = json.loads(index.read_text())["parts"] if index.is_file() else {}
        if args.part not in parts:
            parser.error(f"Unknown part {args.part!r}. Choose from {', '.join(['lead', *parts])}")
        part = parts[args.part]
        rows, guide = part["rows"], root/"parts"/part["audio"]
    if not rows:
        parser.error("This part has no timed words")
    path = take_path(guide, rows)
    if args.remove:
        path.unlink(missing_ok=True)
        path.with_suffix(".soulx.wav").unlink(missing_ok=True)
        return
    directory = Path(os.environ.get("KARAOKE_TTS_MODEL_DIR", DATA / "private/linux-four/kokoro-v1"))
    connected = not args.stretch and all((directory / name).exists() for name in ("reader.onnx", "synth.onnx"))
    if not .5 <= args.register <= 2.:
        parser.error("Choose a speaking register between 0.5 and 2")
    if not connected and args.register != 1:
        parser.error("Pitch adjustment needs the connected speech model")
    speaker = args.voice or directory / "am_echo.bin"
    if not speaker.is_file():
        parser.error(f"Missing speech voice {speaker}")
    styles = np.fromfile(speaker, "<f4").reshape(510, 1, 256)
    substitutions = {}
    for rule in args.pronounce:
        key, equals, spoken = rule.partition("=")
        if not equals or not key or not spoken:
            parser.error("Use --pronounce WRITTEN=SPOKEN")
        substitutions[key.casefold()] = spoken

    if connected:
        import connected_speech
        read = connected_speech.reader(directory, styles, args.register)
        pcm = finish(connected_speech.render(rows, song["seconds"], read, substitutions), rows)
    else:
        voice = installed_voice()
        if voice is None:
            parser.error("Install the local speech model, espeak-ng and onnxruntime first")

        @lru_cache(maxsize=128)
        def read(words):
            return speak(voice, styles, words)

        pcm = render(rows, song["seconds"], read, substitutions)
    install(path, pcm)
    # A new reference voice invalidates a previously derived audition.
    path.with_suffix(".soulx.wav").unlink(missing_ok=True)
    print(f"{args.part} · {sum(len(row[0]) for row in rows)} cues · {len(pcm)/48000:.3f} s · {path}")


if __name__ == "__main__":
    main()
