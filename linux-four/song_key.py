"""Measure major/minor key on the clock of the supplied audio."""
import fcntl
import hashlib
import json
from pathlib import Path
import re
import subprocess

from import_queue import read, save

import numpy as np
from scipy.sparse import csr_matrix
from scipy.special import softmax

MODELS = Path(__file__).resolve().parents[1] / "build/key-model"
METHOD = "madmom-key-2018/8s-v2"
ROOTS_BY_PITCH = "C Db D Eb E F Gb G Ab A Bb B".split()
NAMES = ROOTS_BY_PITCH[9:] + ROOTS_BY_PITCH[:9]  # Detector classes start at A.
LABELS = [f"{root} {mode}" for mode in ("major", "minor") for root in NAMES]
RATE = 44100
WINDOW = 8
UNKNOWN = "Unknown"
KEY_FIELDS = ("key", "keySource", "keyDetection", "previousMidiKey")


def estimated_key(native):
    """Legacy MIDI profile, retained to recognize pre-detector playlist records."""
    from midi_reference import read_parts
    chroma = np.zeros(12)
    for part in read_parts(native):
        if part["channel"] != 9:
            for a, b, pitch, velocity in part["notes"]:
                chroma[pitch % 12] += max(0, b-a) * velocity
    key_name = "Unknown"
    if np.std(chroma) > 0:
        profiles = {"major": [6.35,2.23,3.48,2.33,4.38,4.09,2.52,5.19,2.39,3.66,2.29,2.88],
                    "minor": [6.33,2.68,3.52,5.38,2.6,3.53,2.54,4.75,3.98,2.69,3.34,3.17]}
        names = "C Db D Eb E F Gb G Ab A Bb B".split()
        _, key_name = max((np.corrcoef(chroma, np.roll(profile, i))[0,1], f"{names[i]} {mode}")
                          for mode, profile in profiles.items() for i in range(12))
    return key_name


def migrate_midi_key(record, folder, raw_midi, *, batch=False):
    """Clear an old automatic value only when provenance and score still match."""
    marker = "Key estimated from the duration-weighted MIDI pitch classes."
    if (record.get("keySource") or not record.get("key") or not raw_midi
            or (not batch and marker not in record.get("review", ""))):
        return
    midi = (folder / raw_midi).resolve()
    if midi.is_relative_to(folder.resolve()) and midi.is_file() and record["key"] == estimated_key(midi):
        record["previousMidiKey"] = record.pop("key")


def key_id(key):
    """Comparable pitch class and mode for simple hand-entered or detected keys."""
    text = (key or "").strip().replace("♭", "b").replace("♯", "#")
    text = text.replace("-flat", "b").replace("-sharp", "#")
    match = re.fullmatch(r"([A-G])([#b]?)(?:\s*(major|minor|m))?", text)
    if match:
        root, accidental, mode = match.groups()
        pitch = ({"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}[root] + {"": 0, "#": 1, "b": -1}[accidental]) % 12
        return pitch, "minor" if mode in ("minor", "m") else "major"


def vocal_scale_mask(key):
    """Accept the same authored key spellings in live tuning as in key detection."""
    from library import scale_mask
    parsed = key_id(key)
    if parsed:
        pitch, mode = parsed
        key = f"{ROOTS_BY_PITCH[pitch]} {mode}"
    return scale_mask(key)


def apply_detection(record, detection):
    """Retain an authored value, including one entered after our previous run."""
    old = record.get("key")
    previous = record.get("keyDetection", {})
    automatic = record.get("keySource") == "detected" and old == previous.get("key")
    provided = bool(old and old.strip() and old.casefold() != "unknown" and not automatic)
    result = {k: v for k, v in detection.items() if k != "disagreesWith"}
    if provided and (key_id(old) is None or key_id(old) != key_id(result["key"])):
        result["disagreesWith"] = old
    record.update(key=old if provided else result["key"],
                  keySource="provided" if provided else "detected", keyDetection=result)


def published_keys(record):
    """Reconcile a new hand edit before a cut replaces the recording-clock estimate."""
    root = {k: record[k] for k in KEY_FIELDS if k in record}
    if root.get("keyDetection"):
        apply_detection(root, root["keyDetection"])
    result = {}
    for cut in record["cuts"]:
        observation = cut.get("keyDetection", root.get("keyDetection"))
        if not observation:
            continue
        fields = {k: cut[k] for k in KEY_FIELDS if k in cut}
        apply_detection(fields, observation)
        root_provided = root.get("keySource") == "provided" or (root.get("key") and not root.get("keySource"))
        if root_provided and fields["keySource"] != "provided":
            fields = {"key": root["key"]}
            apply_detection(fields, observation)
        result[cut["id"]] = fields
    return result


def _key_at(song, seconds):
    observation = song.get("keyDetection", {})
    detected = observation.get("key")
    if seconds is not None:
        for change in song.get("keyChanges", ()):
            if change["startMs"]/1000 <= seconds < change["endMs"]/1000:
                return change["key"], change.get("source", "edited")
        for section in observation.get("sections", ()):
            if section["startMs"]/1000 <= seconds < section["endMs"]/1000:
                detected = section["key"]
                break
    if detected and detected != UNKNOWN:
        return detected, "detected"
    if song.get("key") and song.get("keySource") != "detected":
        return song["key"], "provided"
    return detected or song.get("key"), "detected"


def playback_key(song, seconds=None):
    return _key_at(song, seconds)[0]


def vocal_key_source(song):
    if song.get("key") and song.get("keySource") == "provided":
        authored = dict(song, keyDetection={})
        # An authored modulation names the allowed keys. Measurements can time
        # those changes, while unrelated detector guesses leave the last key in place.
        label = song["key"]
        pieces = re.split(r"\s*(?:→|->|,)\s*", label)
        names = [re.sub(r"\s*\([^()]*\)\s*$", "", part).strip() for part in pieces]
        classes = [key_id(name) for name in names]
        if len(names) < 2 or None in classes:
            return authored
        authored["key"] = names[0]
        ordered = "→" in label or "->" in label
        position = 0
        changes = list(song.get("keyChanges", ()))
        for section in song.get("keyDetection", {}).get("sections", ()):
            detected = key_id(section["key"])
            if ordered:
                if position + 1 < len(classes) and detected == classes[position + 1]:
                    position += 1
            elif detected in classes:
                position = classes.index(detected)
            if position:
                changes.append(dict(startMs=section["startMs"], endMs=section["endMs"],
                                    key=names[position], source="provided"))
        authored["keyChanges"] = changes
        return authored
    if song.get("key") and song.get("keySource") == "detected" and not song.get("keyDetection"):
        return dict(song, keyDetection={"key": song["key"]})
    return song


def key_timeline(song, duration_ms):
    """Resolved intervals on the backing file clock for the desk and harmony consumers."""
    edges = {0, duration_ms}
    for sections in (song.get("keyDetection", {}).get("sections", ()), song.get("keyChanges", ())):
        for section in sections:
            edges.update(t for t in (section["startMs"], section["endMs"]) if 0 < t < duration_ms)
    edges = sorted(edges)
    result = []
    for start, end in zip(edges, edges[1:]):
        key, source = _key_at(song, start / 1000)
        if result and (result[-1]["key"], result[-1]["source"]) == (key, source):
            result[-1]["endMs"] = end
        else:
            result.append(dict(startMs=start, endMs=end, key=key, source=source))
    return result


def load_key_changes(audio):
    path = audio.with_suffix(".key-changes.json")
    if path.is_file() and audio.is_file():
        data = read(path)
        if data["audioStamp"] == audio_stamp(audio):
            return data["keyChanges"]
    return []


def save_key_change(audio, stamp, duration_ms, start, end, key):
    """Replace just [start, end), or restore automatic detection there with key=None."""
    if not (type(start) is int and type(end) is int and 0 <= start < end <= duration_ms):
        raise ValueError("Choose a start and end inside this recording.")
    if key is not None and key != UNKNOWN and not re.fullmatch(r"[A-G][b#♭♯]? (major|minor|Dorian|Mixolydian)", key):
        raise ValueError("Choose a supported key.")
    with audio.with_suffix(".key-changes.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if stamp != audio_stamp(audio):
            raise ValueError("The backing changed. Reopen the key editor.")
        changes = []
        for old in load_key_changes(audio):
            if old["endMs"] <= start or old["startMs"] >= end:
                changes.append(old)
                continue
            if old["startMs"] < start:
                changes.append(dict(old, endMs=start))
            if old["endMs"] > end:
                changes.append(dict(old, startMs=end))
        if key is not None:
            changes.append(dict(startMs=start, endMs=end, key=key))
        changes.sort(key=lambda change: change["startMs"])
        save(audio.with_suffix(".key-changes.json"), dict(audioStamp=stamp, keyChanges=changes))
    return changes


def audio_stamp(path):
    st = path.stat()
    return [st.st_size, st.st_mtime_ns]


def cached_measurement(audio, cache, detector, bars=()):
    signature = audio_stamp(audio)
    grid_hash = hashlib.sha256(np.asarray(bars, dtype="<f8").tobytes()).hexdigest() if len(bars) else None
    if cache.is_file():
        old = read(cache)
        if (old.get("audioStamp") == signature and old.get("method") == METHOD
                and old.get("gridHash") == grid_hash):
            return old
    observation = detector.measure(audio, bars)
    if signature != audio_stamp(audio):
        raise ValueError(f"Audio changed during key extraction: {audio}")
    observation["audioStamp"] = signature
    if grid_hash:
        observation["gridHash"] = grid_hash
    save(cache, observation)
    return observation


def smoothed_states(scores):
    """Viterbi path with a fixed cost for changing tonic or mode."""
    cost = 5.0
    best = scores[0].copy()
    history = []
    for row in scores[1:]:
        top = int(best.argmax())
        stay = best >= best[top] - cost
        history.append(np.where(stay, np.arange(len(best)), top))
        best = row + np.maximum(best, best[top] - cost)
    path = [int(best.argmax())]
    for predecessors in reversed(history):
        path.append(int(predecessors[path[-1]]))
    return path[::-1]


def summarize(probs, lengths, bars):
    # Averaging log probabilities weights the evidence by audible duration.
    active = np.array([p is not None for p in probs])
    logs = np.array([np.log(np.maximum(p, 1e-15)) if p is not None else np.zeros(24)
                     for p in probs])
    scores = logs * (np.asarray(lengths)[:, None] / (RATE * WINDOW))
    ends = np.rint(np.cumsum(lengths) * (1000 / RATE)).astype(int)
    starts = np.r_[0, ends[:-1]]
    def label(first, stop, state=None):
        audible = active[first:stop]
        if not np.any(audible):
            return dict(key=UNKNOWN, confidence=0.)
        pooled = softmax(np.average(logs[first:stop][audible], axis=0,
                                    weights=np.asarray(lengths[first:stop])[audible]))
        index = int(pooled.argmax()) if state is None else state
        confidence = round(float(pooled[index]), 4)
        return dict(key=LABELS[index] if confidence >= .10 else UNKNOWN, confidence=confidence)

    whole = label(0, len(probs))
    states = [state if audible else None for state, audible in zip(smoothed_states(scores), active)]
    changes = [0] + [i for i in range(1, len(states)) if states[i] != states[i-1]] + [len(states)]
    sections = []
    grid = np.asarray(bars, dtype=float) * 1000
    grid = grid[np.isfinite(grid) & (grid > 0) & (grid < ends[-1])]
    for first, stop in zip(changes, changes[1:]):
        start = int(starts[first])
        if first and grid.size:
            nearest = round(float(grid[np.abs(grid - start).argmin()]))
            if abs(nearest-start) <= 2000:
                start = nearest
        if sections:
            sections[-1]["endMs"] = start
        sections.append(dict(startMs=start, endMs=int(ends[stop-1]), **label(first, stop, states[first])))
    return dict(method=METHOD, **whole, sections=sections)


class KeyDetector:
    def __init__(self, folder=MODELS):
        import onnxruntime as ort
        options = ort.SessionOptions()
        options.intra_op_num_threads = options.inter_op_num_threads = 1
        self.net = ort.InferenceSession(str(folder / "key.onnx"), options, providers=["CPUExecutionProvider"])
        config = json.loads((folder / "cnn-frontend.json").read_text())["key"]
        self.window = np.asarray(config["window"], dtype=np.float32)
        self.hop = RATE // config["fps"]
        rows, bins, weights = [], [], []
        for band, pairs in enumerate(config["filters"]):
            for k, weight in pairs:
                rows.append(band)
                bins.append(k)
                weights.append(weight)
        self.bank = csr_matrix((np.float32(weights), (rows, bins)), shape=(len(config["filters"]), len(self.window)//2))

    def features(self, audio):
        n = len(self.window)
        padded = np.pad(audio, (n//2, n//2-1))
        frames = np.lib.stride_tricks.sliding_window_view(padded, n)[::self.hop]
        magnitude = np.abs(np.fft.rfft(frames * self.window, axis=1)[:, :-1]).astype(np.float32)
        features = np.log10(1 + (self.bank @ magnitude.T).T)
        return np.ascontiguousarray(features)

    def predict(self, features):
        return self.net.run(None, {"features": features})[0][0]

    def measure(self, path, bars=()):
        command = ["ffmpeg", "-nostdin", "-v", "error", "-threads", "1", "-i", str(path),
                   "-map", "0:a:0", "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"]
        lengths, probs = [], []
        with subprocess.Popen(command, stdout=subprocess.PIPE) as proc:
            try:
                while raw := proc.stdout.read(WINDOW * RATE * 4):
                    audio = np.frombuffer(raw, dtype="<f4")
                    lengths.append(len(audio))
                    block = self.features(audio)
                    probs.append(self.predict(block) if np.max(np.abs(audio)) >= 1e-5 else None)
            finally:
                proc.stdout.close()
            if proc.wait():
                raise subprocess.CalledProcessError(proc.returncode, command)
        if not lengths:
            raise ValueError(f"No decoded audio in {path}")
        return summarize(probs, lengths, bars)
