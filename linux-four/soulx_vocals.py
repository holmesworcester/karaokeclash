"""Offline SoulX-Singer auditions from an English part with timed words and its own MIDI."""

import argparse
from collections import defaultdict, deque
from contextlib import contextmanager
import fcntl
from functools import lru_cache
import json
import os
from pathlib import Path
import tempfile

import numpy as np


def read_notes(path):
    """Read the tempo map on the recording clock. Pair overlapping unisons by channel."""
    import mido
    held = defaultdict(deque)
    notes = []
    now = 0.
    for event in mido.MidiFile(path):
        now += 1000 * event.time
        if event.type not in ("note_on", "note_off"):
            continue
        queue = held[event.channel, event.note]
        if event.type == "note_on" and event.velocity:
            queue.append(now)
        elif queue:
            start = queue.popleft()
            if now > start:
                notes.append((start, now, event.note))
    if not notes:
        raise ValueError("The part needs a MIDI track with notes")
    return sorted(notes)


@lru_cache(maxsize=1)
def dictionary():
    import cmudict
    return cmudict.dict()


def pronounce(word, overrides):
    key = word.casefold().strip(".,!?")
    if key in overrides:
        return "en_" + overrides[key]
    if key not in dictionary():
        raise ValueError(f"Missing pronunciation for {word!r}. Supply --phones WORD=ARPABET")
    return "en_" + "-".join(dictionary()[key][0])


def metadata(cues, notes, start, end, phones):
    """One dry singer. Force MIDI still receives every note of each chord separately."""
    events = []

    def add(token, a, b, pitch, kind):
        if b > a:
            events.append((token, (b-a)/1000, pitch, kind))

    previous = start
    for word, a, b in cues:
        if a < previous or b <= a or b > end:
            raise ValueError(f"Bad cue at {a} ms")
        add("<SP>", previous, a, 0, 1)
        # Chord tones and passing notes can overlap the same syllable. Use the
        # longest overlap for the mic so consonants are never retriggered.
        def overlap(note):
            return min(b, note[1]) - max(a, note[0])
        note = max(notes, key=overlap, default=None)
        if note is None or overlap(note) <= 0:
            raise ValueError(f"No matching MIDI note for {word!r} at {a} ms")
        add(phones(word), a, b, note[2], 2)
        previous = b
    add("<SP>", previous, end, 0, 1)
    return {key: " ".join(map(str, values)) for key, values in
            zip(("phoneme", "duration", "note_pitch", "note_type"), zip(*events))}


def phrases(rows, interval=None):
    """Keep complete cues and group adjacent lines into short inference requests."""
    batch = []
    for words, spans in rows:
        line = [(w, a, b) for w, (a, b) in zip(words, spans, strict=True)
                if (not interval or interval[0] <= a < b <= interval[1]) and any(c.isalnum() for c in w)]
        if not line:
            continue
        if batch and (line[-1][2] - batch[0][1] > 14000 or line[0][1] - batch[-1][2] > 1300):
            yield batch
            batch = []
        batch.extend(line)
    if batch:
        yield batch


def reference(processor, path, cues, phones, device):
    """Describe the approved dry take using its own pitch and word times."""
    import parselmouth
    import soundfile as sf
    import torch
    from scipy.signal import resample_poly
    start = max(0, cues[0][1]-220)
    end = cues[-1][2]+220
    x, rate = sf.read(path, start=round(start*48), stop=round(end*48))
    if rate != 48000 or x.ndim != 1 or len(x) < (cues[-1][2]-start)*48:
        raise ValueError("Need a mono 48 kHz speech take on this song's clock")
    samples = resample_poly(x, 1, 2).astype("f4")
    pitch = parselmouth.Sound(samples, 24000).to_pitch(time_step=.01, pitch_floor=75, pitch_ceiling=650)
    times = pitch.xs()*1000 + start
    hz = pitch.selected_array["frequency"]
    if not np.any(hz > 0):
        raise ValueError("No voiced sound in reference interval")
    notes = []
    for _, a, b in cues:
        freq = hz[(times >= a) & (times < b) & (hz > 0)]
        median = np.median(freq if len(freq) else hz[hz > 0])
        notes.append((a, b, round(69+12*np.log2(median/440))))
    item = processor.process(metadata(cues, notes, start, end, phones))
    length = item["mel2note"].shape[1]*480
    samples = np.pad(samples[:length], (0, max(0, length-len(samples))))
    item["waveform"] = torch.from_numpy(samples).to(device)[None]
    return item


@contextmanager
def inference_slot(device):
    if device != "cuda":
        yield
        return
    with (Path(tempfile.gettempdir()) / "rocm-gpu.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def synthesizer(home, device, speech, prompt, phones, steps):
    import torch
    from cli.inference import DataProcessor, SoulXSinger, load_config
    src = home / "src/soulxsinger"
    model = SoulXSinger(load_config(str(src / "config/soulxsinger.yaml")))
    weights = torch.load(home / "model.pt", weights_only=True, map_location="cpu")
    model.load_state_dict(weights["state_dict"])
    del weights
    if device == "cuda":  # PyTorch exposes ROCm through the same API.
        model.half()
        model.mel.float()
    model.to(device).eval()
    proc = DataProcessor(hop_size=480, sample_rate=24000, device=device,
                         phoneset_path=str(src / "utils/phoneme/phone_set.json"))
    ref = reference(proc, speech, prompt, phones, device)

    def generate(segment):
        target = proc.process(segment)
        with inference_slot(device), torch.inference_mode():
            torch.manual_seed(913)
            y = model.infer({"prompt": ref, "target": target}, auto_shift=False,
                            n_steps=steps, cfg=3, control="score", use_fp16=device == "cuda")
            return y.cpu().numpy().reshape(-1)

    return generate


def render(seconds, batches, notes, phones, generate):
    from scipy.signal import butter, resample_poly, sosfiltfilt
    output = np.zeros(round(48000*seconds), "f4")
    for cues in batches:
        start, end = cues[0][1]-260, cues[-1][2]+350
        segment = metadata(cues, notes, start, end, phones)
        x = generate(segment)
        if not np.isfinite(x).all() or x.std() < 1e-5:
            raise ValueError(f"Unusable vocal at {start} ms")
        y = resample_poly(x.astype("f8"), 2, 1)
        y = sosfiltfilt(butter(3, 68, btype="highpass", fs=48000, output="sos"), y)
        # Retain pickup consonants and releases. Split longer rests inside the
        # phrase, with short fades ending before either neighbouring line.
        regions = []
        for _, a, b in cues:
            if regions and a - regions[-1][1] < 250:
                regions[-1][1] = b
            else:
                regions.append([a, b])
        for a, b in regions:
            first = max(0, round((a-120)*48))
            last = min(len(output), round((b+80)*48))
            source = first - round(start*48)
            clip = y[source:source+last-first].copy()
            if len(clip) != last-first or clip.std() < 1e-5:
                raise ValueError(f"Incomplete phrase at {a} ms")
            ramp = np.linspace(0, 1, min(960, len(clip)//2))
            clip[:len(ramp)] *= ramp
            clip[-len(ramp):] *= ramp[::-1]
            output[first:last] += clip
    from test_singing import at_singing_level
    peak = np.max(abs(output))
    if not peak:
        raise ValueError("No complete vocal cues in this interval")
    x = np.rint(output*(30000/peak)).astype("<i2")
    return at_singing_level(x)

def audition(speech, pcm, first, last):
    """Preserve the rest of the take and crossfade inside the selected interval."""
    from scipy.io import wavfile
    rate, old = wavfile.read(speech)
    if rate != 48000 or len(old) != len(pcm) or old.ndim != 1 or old.dtype != np.int16:
        raise ValueError("Speech reference must match the recording clock")
    start, stop = round(first*48), round(last*48)
    if not 0 <= start < stop <= len(old):
        raise ValueError("Audition is outside the song")
    weight = np.ones(stop-start, "f4")
    ramp = np.linspace(0, 1, min(len(weight)//3, 480))
    weight[:len(ramp)] = ramp
    weight[-len(ramp):] = ramp[::-1]
    old[start:stop] = np.rint(pcm[start:stop]*weight + old[start:stop]*(1-weight)).astype("<i2")
    return old


def interval(value):
    try:
        a, b = map(int, value.split(".."))
        if 0 <= a < b:
            return a, b
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("Expected start..end in milliseconds")


def main():
    import hashlib
    from audio import DATA
    from timed_speech import take_path, install
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("song", type=Path)
    parser.add_argument("--part", default="lead")
    parser.add_argument("--reference", type=interval, required=True, help="Existing timed speech in ms, START..END")
    parser.add_argument("--span", type=interval, help="Audition only whole cues within START..END ms")
    parser.add_argument("--output", type=Path, help="Write a dry mic WAV for bounce-oke --input")
    parser.add_argument("--phones", action="append", default=[], metavar="WORD=ARPABET")
    parser.add_argument("--steps", type=int, default=24)
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cuda")
    args = parser.parse_args()
    if not 1 <= args.steps <= 64:
        parser.error("Use 1 to 64 inference steps")
    root = args.song
    song = json.loads((root / "song.json").read_text())
    if args.part == "lead":
        rows = json.loads((root / song["analysis"]).read_text())["rows"]
        midi, guide = root / song["midi"], root / song["guide"]
    else:
        part = json.loads((root / "parts/parts.json").read_text())["parts"][args.part]
        rows = part["rows"]
        midi, guide = root / "parts" / part["midi"], root / "parts" / part["audio"]
    speech = take_path(guide, rows)
    if not speech.is_file():
        parser.error("Render the timed speech reference with scripts/fit-test-vocals first")
    destination = args.output or speech.with_suffix(".soulx.wav")
    if destination.resolve() in {p.resolve() for p in (speech, guide, midi)}:
        parser.error("Output would replace source material")
    prompt = [cue for line in phrases(rows, args.reference) for cue in line]
    if not prompt or prompt[-1][2]-prompt[0][1] > 12000:
        parser.error("Choose up to 12 seconds containing complete reference words")
    substitutions = {}
    for rule in args.phones:
        word, eq, value = rule.partition("=")
        if not word or not eq or not value or " " in value:
            parser.error("Use --phones WORD=ARPABET with hyphens between sounds")
        substitutions[word.casefold()] = value

    def phones(word):
        return pronounce(word, substitutions)

    batches = list(phrases(rows, args.span))
    if not batches:
        parser.error("No complete speech cues in the requested range")
    notes = read_notes(midi)
    for cues in batches:
        metadata(cues, notes, cues[0][1], cues[-1][2], phones)
    home = Path(os.environ.get("KARAOKE_SOULX", DATA / "private/linux-four/soulx"))
    generate = None
    # Reuse completed phrases on a retry or an exact repeated chorus. Key
    # the cache on the actual reference, model, inference options and score.
    with speech.open("rb") as f:
        key = hashlib.file_digest(f, "sha256").hexdigest()
    weights = (home / "model.pt").stat()
    identity = (key, weights.st_size, weights.st_mtime_ns, args.device, args.steps,
                [(phones(word), a, b) for word, a, b in prompt], "v1")
    cache = home / "phrases"
    cache.mkdir(exist_ok=True)

    def cached(segment):
        nonlocal generate
        digest = hashlib.sha256(json.dumps([identity, segment]).encode()).hexdigest()
        path = cache / (digest + ".npy")
        if path.is_file():
            return np.load(path, allow_pickle=False)
        if generate is None:
            generate = synthesizer(home, args.device, speech, prompt, phones, args.steps)
        y = generate(segment)
        if not np.isfinite(y).all() or y.std() < 1e-5:
            raise ValueError("No usable voice returned")
        with tempfile.TemporaryDirectory(dir=cache) as stage:
            temp = Path(stage) / "phrase.npy"
            np.save(temp, y, allow_pickle=False)
            temp.replace(path)
        print(f"Rendered {len(y)/24000:.1f} seconds", flush=True)
        return y

    pcm = render(song["seconds"], batches, notes, phones, cached)
    if args.span and not args.output:
        pcm = audition(speech, pcm, *args.span)
    install(destination, pcm)
    print(f"{args.part} · {sum(map(len, batches))} cues · {destination}")


if __name__ == "__main__":
    main()
