"""Continuous local recordings for a performance, independent of karaoke line breaks."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import groupby
import json
from statistics import median
from pathlib import Path
import subprocess
from uuid import uuid4

import numpy as np

RATE = 48000


def four_beat_bars(grid, seconds):
    """Regroup detected pulses only for an explicitly four-beat arrangement.

    Keep performed timing. Count missed beats across gaps, vote for the phase
    with the most observed downbeats, and extrapolate with complete measures.
    An isolated beat at the end must not set the speed of the entire outro.
    """
    beats = np.asarray(grid["beats"], dtype=float)
    if len(beats) < 5 or not np.isfinite(beats).all() or min(np.diff(beats)) <= 0:
        raise ValueError("Need increasing recorded beats to set meter")
    step = median(np.diff(beats))
    # Follow the local pulses closest to the next expected beat. When the
    # detector switches to double time, skip the intervening subdivisions.
    keep = [0]
    while keep[-1] + 1 < len(beats):
        expected = beats[keep[-1]] + step
        j = np.searchsorted(beats, expected)
        choices = [i for i in (j-1, j) if keep[-1] < i < len(beats)]
        keep.append(min(choices, key=lambda i: abs(beats[i]-expected)))
    beats = beats[keep]
    indices = np.r_[0, np.cumsum(np.maximum(1, np.rint(np.diff(beats)/step).astype(int)))]
    votes = Counter(int(indices[np.argmin(abs(beats-t))]) % 4 for t in grid["downbeats"])
    if not votes:
        raise ValueError("Need recorded downbeats to set meter")
    phase = votes.most_common(1)[0][0]
    bars = np.interp(np.arange(phase, indices[-1]+1, 4), indices, beats).tolist()
    while bars[0] > 0:
        bars.insert(0, bars[0]-4*step)
    while bars[-1] < seconds:
        bars.append(bars[-1]+4*step)
    return bars


def apply_lyric_edition(song, editions):
    """Apply a reviewed lyric clock from editions/<id>.json when present."""
    if not editions:
        return False
    correction = Path(editions) / (song["id"] + ".json")
    if not correction.is_file():
        return False
    from song_builder_audio import lead_words
    from extraction import check_rows
    data = json.loads(correction.read_bytes())
    if data["song"] != song["id"] or data["revision"] not in (song["revision"], song.get("mediaRevision")):
        raise ValueError("The reviewed lyric clock belongs to another recording revision")
    check_rows(data["rows"], song["seconds"])
    sheet = [[[w, a, b] for w, (a, b) in zip(words, times, strict=True)]
             for words, times in data["rows"]]
    song["leadWords"] = lead_words(sheet, song["seconds"])
    song["okeLyricSource"] = data["reference"]
    return True


def playlist_edition(song, folder, settings, editions):
    """Apply reviewed, recording-specific timing only to this version's snapshot."""
    if "bass" in settings:
        from karaoke_files import local
        for filename in ("bass.wv", "bass.flac", "bass.wav", "bass.opus"):
            path = local(folder, filename)
            if path.is_file():
                song["_stems"]["bass"] = str(path)
                break
    if settings.get("meter") == 4:
        manifest = folder / "song.json"
        info = json.loads(manifest.read_bytes()) if manifest.exists() else {}
        analysis = (json.loads((folder / info.get("analysis", "analysis.json")).read_bytes())
                    if not info or "analysis" in info else info)
        song["bars"] = four_beat_bars(analysis["extraction"]["detectedGrid"], song["seconds"])
        # This explicit override gets its own clock. Never use the original
        # pulse indices with a different set of bar numbers.
        old = song.pop("timing", None)
        song.pop("eighths", None)
        if old and old.get("pulses"):
            from recording_timing import analyze
            song["timing"] = analyze(song["seconds"], song["bars"], song["id"],
                                     analysis["extraction"]["detectedGrid"], [], legacy=True)
        song["observedBeatsByBar"] = {}
        song["firstBar"] = 0 if song["bars"][0] < 0 else 1
        # The original section bar numbers referred to the detector grid.
        from song_builder_audio import bar_phase
        import math
        for sec in song["sections"]:
            sec["startBar"] = max(0, math.floor(bar_phase(song["bars"], sec["start"])))
            sec["endBar"] = min(len(song["bars"])-1, math.ceil(bar_phase(song["bars"], sec["end"])))
    if settings.get("instrumental"):
        song["leadWords"] = []
    else:
        apply_lyric_edition(song, editions)


def read(path, channels, *filters):
    raw = subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path),
                                   *filters, "-ac", str(channels), "-ar", str(RATE),
                                   "-f", "f32le", "-"])
    return np.frombuffer(raw, "<f4").reshape(-1, channels)


def write(path, samples):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "f32le",
                    "-ar", str(RATE), "-ac", str(samples.shape[1]), "-i", "-",
                    "-c:a", "flac", "-compression_level", "1", str(path)],
                   input=samples.astype("<f4", copy=False).tobytes(), check=True)
    return str(path)


def blend(destination, source, first, last, fade):
    """Crossfade correlated stems with complementary gains, without summing their kicks."""
    if not 0 <= first < last <= min(len(destination), len(source)):
        raise ValueError("The backing does not cover the requested bars")
    edge = min(fade, (last-first)//2)
    curve = np.linspace(0, 1, edge, dtype="f4")[:, None]
    for span, gain in [(slice(first, first+edge), curve), (slice(last-edge, last), curve[::-1])]:
        destination[span] += (source[span] - destination[span]) * gain
    destination[first+edge:last-edge] = source[first+edge:last-edge]


def interpolate_cue(rows, lines, prefix, occurrence):
    """Correct an explicitly identified cue without editing its recording."""
    def text(line):
        return " ".join(w["text"] for w in line).casefold()

    hits = [i for i, line in enumerate(lines) if text(line).startswith(prefix.casefold())]
    if not 1 < occurrence < len(hits):
        raise ValueError(f"Need matching lines on both sides of {prefix!r} #{occurrence}")
    a, i, b = hits[occurrence - 2:occurrence + 1]
    if not text(lines[a]) == text(lines[i]) == text(lines[b]):
        raise ValueError("The repeated cue must have the same words")
    rows[i] = (np.mean([rows[a], rows[b]], axis=0)).tolist()


def continuous(song, folder, spans, gain, output, correction=None):
    """Follow the recorded master between edition changes, never cutting at a lyric."""
    bars = song["bars"]
    timings = json.loads((folder / "guide-timing.json").read_bytes())
    guide = read(song["_stems"]["guide"], 1).copy()
    # Assign complete lines using the original sheet, before moving any cues.
    lines = [list(group) for _, group in groupby(song["leadWords"], lambda w: w["line"])]
    previous = 0
    for index, (start, first, end, last) in enumerate(spans):
        if not (previous <= first < last < len(bars) and 0 <= bars[first] < bars[last] and 0 <= start < end):
            raise ValueError("Expected increasing source anchors in non-overlapping backing passages")
        previous = last
        origin = bars[first]
        speed = (end - start) / (bars[last] - origin)
        if not .5 <= speed <= 2:
            raise ValueError("Check the tempo of the continuous guide")
        # Only the final pair extrapolates to the end of the recording.
        final = index == len(spans) - 1
        stop = song["seconds"] if final else bars[last]

        def position(ms):
            return origin + (ms / 1000 - start) / speed

        rows = [row for row in timings if row and origin <= position(row[0][0]) < stop]
        selected = [line for line in lines if origin <= line[0]["start"] < stop]
        if not rows or [len(r) for r in rows] != [len(line) for line in selected]:
            raise ValueError(f"Guide and sheet have different line or word counts at bar {first}")
        if final and correction:
            interpolate_cue(rows, selected, *correction)
        take = read(folder / "clean-vocal.wav", 1, "-af",
                    f"atrim=start={start},asetpts=PTS-STARTPTS,atempo={speed},volume={gain}dB",
                    "-t", str(stop - origin))
        i, j = round(origin * RATE), min(len(guide), round(stop * RATE))
        tail = min(len(take), j - i)
        if tail < round((position(rows[-1][-1][1]) - origin) * RATE):
            raise ValueError(f"Guide at bar {first} ends before the last word")
        # Fade across the available space at the edition joins. Never gate
        # a vowel or the breaths between lines inside the same take.
        head = round((position(rows[0][0][0]) - origin) * RATE)
        release = tail - round((position(rows[-1][-1][1]) - origin) * RATE)
        left = min(tail, max(0, head // 2))
        right = 0 if final else min(tail - left, max(0, release))
        weight = np.linspace(0, 1, left, dtype="f4")[:, None]
        guide[i:i+left] += (take[:left] - guide[i:i+left]) * weight
        guide[i+left:i+tail-right] = take[left:tail-right]
        if right:
            weight = np.linspace(1, 0, right, dtype="f4")[:, None]
            out = guide[i+tail-right:i+tail]
            out += (take[tail-right:tail] - out) * weight
        if final:
            guide[i+tail:] = 0
        for row, line in zip(rows, selected, strict=True):
            for (a, b), word in zip(row, line, strict=True):
                word.update(start=position(a), end=position(b))
    song["_stems"]["guide"] = write(output / "continuous.flac", guide)


def prepare(song, settings, data, output):
    stems = song["_stems"]
    original = Path(stems.pop("backing", Path(stems["drums"]).with_name("backing.wav")))
    # Run independent full / drums / guide level renders concurrently.
    jobs = []
    if "full" in settings:
        if "backing" in settings:
            raise ValueError("Choose full backing or selected bars")
        if not original.exists():
            original = original.with_suffix(".wv")
        if not original.is_file():
            raise ValueError("Missing synchronized instrumental")
        # The accompaniment at one level and its drums at another. The instrumental already has
        # the drums in it, so add what they lack, or take away what they have too much.
        full_db = max(-120., min(24., float(settings["full"])))
        drum_db = max(-120., min(24., float(settings.get("drums", 0))))
        gain = 10 ** (full_db / 20)
        drum = 10 ** (drum_db / 20)
        target = output / "full.flac"
        jobs.append(("performance", str(target), [
            "ffmpeg", "-nostdin", "-v", "error", "-i", str(original),
            "-i", stems["drums"], "-filter_complex",
            # amix drops the sign of a weight, so the drums are turned over before it.
            f"[1:a]volume={drum-gain}:precision=float[drums];"
            f"[0:a][drums]amix=inputs=2:weights='{gain} 1':normalize=0:duration=first",
            "-c:a", "flac", "-compression_level", "1", str(target),
        ]))
    for role in ("drums", "guide"):
        if role in settings:
            target = output / (role + ".flac")
            jobs.append((role, str(target), [
                "ffmpeg", "-v", "error", "-nostdin", "-i", stems[role],
                "-af", f"volume={settings[role]}dB", "-c:a", "flac", "-compression_level", "1", str(target),
            ]))
    if len(jobs) == 1:
        role, target_path, cmd = jobs[0]
        subprocess.run(cmd, check=True)
        stems[role] = target_path
    elif len(jobs) > 1:
        with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
            futs = [(role, target_path, pool.submit(subprocess.run, cmd, check=True))
                    for role, target_path, cmd in jobs]
            for role, target_path, fut in futs:
                fut.result()
                stems[role] = target_path
    if "bass" in settings:
        bass = stems.pop("bass", None)
        if not bass:
            raise ValueError("This recording has no isolated bass stem")
        # Full follows the drum clock, including gaps in the bass. Stripped keeps drums alone.
        target = output / "rhythm.flac"
        gain = 10 ** (max(-120., min(24., settings["bass"])) / 20)
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", stems["drums"], "-i", bass,
                        "-filter_complex", f"amix=inputs=2:weights='1 {gain}':normalize=0:duration=first",
                        "-c:a", "flac", "-compression_level", "1", str(target)], check=True)
        stems["performance"] = str(target)
    if "continuous" in settings:
        folder = data / "chants-lbd/sources" / song["title"].replace(" ", "_")
        continuous(song, Path(song.pop("_continuous", folder)), settings["continuous"], settings.get("guide", 0), output, settings.get("interpolate"))
    if "backing" in settings:
        bars = song["bars"]
        a, b = settings["backing"]
        if not original.exists():
            original = original.with_suffix(".wv")
        if not 0 <= a < b < len(bars) or not original.is_file():
            raise ValueError("Expected a full instrumental on the same clock as the drums")
        combined = read(stems["drums"], 2).copy()
        full = read(original, 2, "-af", f"volume={settings.get('drums', 0)}dB")
        blend(combined, full, max(0, round(bars[a]*RATE)), round(min(song["seconds"], bars[b])*RATE),
              round((bars[a+1]-bars[a])*RATE/16))
        stems["performance"] = write(output / "performance.flac", combined)
    # Keep per-instrument stems only for full or drums+bass mixes (never drums-only or bar-crossfade mixes).
    meta = song.get("instrumentMeta")
    if isinstance(meta, list) and meta:
        if "full" in settings:
            drum_gain = 10 ** (max(-120., min(24., float(settings.get("drums", 0)))) / 20)
            full_gain = 10 ** (max(-120., min(24., float(settings["full"]))) / 20)
            kept = []
            for item in meta:
                if item["role"] in stems:
                    g = drum_gain if item.get("isDrums") else full_gain
                    kept.append(dict(item, gain=g))
            song["instrumentMeta"] = kept
        elif "bass" in settings:
            drum_gain = 10 ** (max(-120., min(24., float(settings.get("drums", 0)))) / 20)
            bass_gain = 10 ** (max(-120., min(24., float(settings["bass"]))) / 20)
            kept = []
            for item in meta:
                if item["role"] in stems and (item.get("isDrums") or item["id"].casefold() == "bass"):
                    g = drum_gain if item.get("isDrums") else bass_gain
                    kept.append(dict(item, gain=g))
                else:
                    stems.pop(item["role"], None)
            song["instrumentMeta"] = kept if len(kept) >= 2 else []
        else:
            for item in meta:
                stems.pop(item["role"], None)
            song.pop("instrumentMeta", None)


def split_hold(samples, entry):
    """Split a shared mono phrase using the sustained vowel before the answer.

    Keep frequency bands that persist across the entrance with the caller.
    Give the exact remainder to the reply so their sum recovers the take.
    """
    from scipy.signal import istft, stft
    # A 2048-sample Hann window resolves neighbouring vocal harmonics at 48 kHz.
    width = min(2048, entry, len(samples)-entry)
    if width < 2:
        return samples.copy(), np.zeros_like(samples)
    hop = max(1, width // 4)
    _, times, spectrum = stft(samples, fs=1, nperseg=width, noverlap=width-hop)
    power = abs(spectrum) ** 2
    # Use the latter half of the solo word, avoiding its initial consonants.
    prior = (times >= entry // 2) & (times <= entry - width // 2)
    template = np.median(power[:, prior], axis=1, keepdims=True) if prior.any() else power[:, :1]
    innovation = np.maximum(0, power - template)
    mask = template / np.maximum(template + innovation, np.finfo(power.dtype).tiny)
    mask[:, times < entry] = 1
    _, hold = istft(spectrum * mask, fs=1, nperseg=width, noverlap=width-hop)
    hold = hold[:len(samples)]
    hold[:entry] = samples[:entry]
    return hold, samples - hold


def distribute_turns(samples, turns):
    """Hand one continuous guide between two mics without losing the overlap."""
    frames = np.clip(np.rint(np.asarray(turns) * RATE).astype(int), 0, len(samples))
    voices = np.zeros((2, len(samples)), dtype="f4")
    for i, (start, _, end) in enumerate(frames):
        here = i % 2
        if i + 1 == len(frames):
            voices[here, start:] = samples[start:]
            break
        entry = frames[i + 1, 0]
        voices[here, start:entry] = samples[start:entry]
        # Hand off in the gap. Keep breathing and unmarked syllables.
        if end < entry:
            fade = np.linspace(1., 0., entry-end, dtype="f4")
            voices[here, end:entry] *= fade
            voices[1-here, end:entry] = samples[end:entry] - voices[here, end:entry]
    for i, ((_, vowel, end), (entry, _, release)) in enumerate(zip(frames, frames[1:])):
        here = i % 2
        # A brief answer can finish before the caller releases the vowel.
        if i + 2 < len(frames):
            end = min(end, frames[i + 2, 0])
        if release < end:
            voices[here, release:end] = samples[release:end]
            voices[1-here, release:end] = 0
        stop = min(end, release)
        if entry >= stop:
            continue
        if vowel < entry:
            held, _ = split_hold(samples[vowel:stop], entry - vowel)
            prior = held[entry-vowel:]
        else:
            # Simultaneous doubles have no solo vowel to measure.
            prior = .5 * samples[entry:stop]
        voices[here, entry:stop] = prior
        voices[1-here, entry:stop] = samples[entry:stop] - prior
    return voices


def prepare_continuous_duet(source, clip, output):
    """Fit the whole excerpt once so adjacent words stay on one recording clock."""
    a = clip["sourceStart"] + source.get("cutStart", 0)
    b = clip["sourceEnd"] + source.get("cutStart", 0)
    if "warpMap" in clip:
        from oke_fit import warp_audio_keyframes
        raw = read(source["_stems"]["guide"], 1, "-ss", str(a), "-t", str(b - a))[:, 0]
        if not len(raw):
            raise ValueError("Empty duet guide")
        src_kf, dst_kf = clip["warpMap"]
        samples = warp_audio_keyframes(raw, src_kf, dst_kf, RATE)
    else:
        filters = f"atrim=start={a}:end={b},asetpts=PTS-STARTPTS"
        if clip["speed"] != 1.:
            filters += f",apad,rubberband=tempo={clip['speed']}:pitch=1,atrim=end={clip['end']}"
        samples = read(source["_stems"]["guide"], 1, "-af", filters)[:, 0]
        if not len(samples):
            raise ValueError("Empty duet guide")
    stems = []
    for lane in distribute_turns(samples, clip["turns"]):
        name = f"duet-{uuid4().hex}"
        source["_stems"][name] = write(output / (name + ".flac"), lane[:, None])
        stems.append(name)
    return stems


def prepare_turns(source, output):
    """Archive separate clips for overlapping calls and replies on a shared guide."""
    def extract(a, b):
        return read(source["_stems"]["guide"], 1, "-ss", str(a + source.get("cutStart", 0)),
                    "-t", str(b-a))[:, 0].copy()

    splits = {}
    duets = {}
    warped_cache = {}
    for section in source.get("sections", []):
        for i, clip in enumerate(section.get("clips", [])):
            if "turns" in clip:
                wmap = clip.get("warpMap")
                wkey = tuple(round(x, 4) for x in wmap[1]) if wmap else None
                key = (clip["sourceStart"], clip["sourceEnd"], clip["speed"], wkey)
                if key not in duets:
                    duets[key] = prepare_continuous_duet(source, clip, output)
                clip["stem"] = duets[key][clip["channel"]]
                continue
            if "warpMap" in clip:
                from oke_fit import warp_audio_keyframes
                src_kf, dst_kf = clip["warpMap"]
                wkey = (clip["sourceStart"], clip["sourceEnd"], tuple(round(x, 4) for x in dst_kf))
                if wkey not in warped_cache:
                    raw = extract(clip["sourceStart"], clip["sourceEnd"])
                    warped = warp_audio_keyframes(raw, src_kf, dst_kf, RATE)
                    key = f"fit-{section['id']}-{i}"
                    target = output / f"fit-{uuid4().hex}.flac"
                    source["_stems"][key] = write(target, warped[:, None])
                    warped_cache[wkey] = key
                clip["stem"] = warped_cache[wkey]
                continue
            if not ("hold" in clip or "reply" in clip):
                continue
            start = clip["start"]
            end = clip.get("release", clip["end"])
            raw = extract(start, end)
            held_word = clip.get("hold")
            for role, channel in (("hold", 0), ("reply", 1)):
                if role not in clip:
                    continue
                key = tuple(clip.pop(role))
                vowel, entry, stop = key
                if key not in splits:
                    splits[key] = split_hold(extract(vowel, stop), round((entry-vowel)*RATE))
                split = splits[key][channel]
                a = round((entry-start)*RATE)
                offset = max(0, round((entry-vowel)*RATE))
                part = split[offset:]
                if a < 0:
                    part = part[-a:]
                    a = 0
                count = min(len(raw)-a, len(part))
                if count > 0:
                    raw[a:a+count] = part[:count]
            # When the caller's next pickup comes earlier on the backing,
            # shorten the steady vowel in the middle and retain its recorded
            # release. Neither singer changes pitch or syllable speed.
            length = max(0, round((clip["end"]-start)*RATE))
            if held_word and len(raw) > length:
                onset = max(0, round((held_word[0]-start)*RATE))
                edge = min(length, len(raw) - length, (length - onset) // 2)
                if edge > 0:
                    phase = np.linspace(0, np.pi/2, edge, dtype="f4")
                    raw[length-edge:length] = raw[length-edge:length]*np.cos(phase) + raw[-edge:]*np.sin(phase)
            key = f"turn-{section['id']}-{i}"
            clip["stem"] = key
            target = output / f"turn-{uuid4().hex}.flac"
            source["_stems"][key] = write(target, raw[:length, None])
