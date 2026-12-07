"""Recording-clock ownership and pitch intervals for live backing vocals."""

from bisect import bisect_left
from collections import defaultdict

from transcript_audit import tokens


def shared_words(lead_rows, backing_rows, *, aligned=True):
    """Group consecutive backing words that overlap the same ordered lead words.

    Require two adjacent matches so a lone shared 'I' cannot steal a duet line.
    Requiring overlapping releases also rejects a later echo of the same words.
    """

    def words(rows):
        return [
            (word, a, b)
            for labels, spans in rows
            for text, (a, b) in zip(labels, spans)
            for word in tokens(text)
        ]

    phrase_spans = []
    confirmed_rows = set()
    by_phrase = defaultdict(list)
    for labels, spans in lead_rows:
        if spans:
            by_phrase[tuple(tokens(" ".join(labels)))].append((spans[0][0], spans[-1][1]))
    if aligned:
        for idx, (labels, spans) in enumerate(backing_rows):
            if not spans:
                continue
            a, b = spans[0][0], spans[-1][1]
            for lo, hi in by_phrase[tuple(tokens(" ".join(labels)))]:
                if (
                    abs(a - lo) <= 200
                    and abs(b - hi) <= 250
                    and min(b, hi) - max(a, lo) >= 0.65 * min(b - a, hi - lo)
                ):
                    confirmed_rows.add(idx)
                    phrase_spans.append([a, b])
                    break

    lead = words(lead_rows)
    by_word = defaultdict(list)
    for i, (word, a, b) in enumerate(lead):
        by_word[word].append((a, b, i))
    runs, run, unresolved = [], [], []
    for idx, row in enumerate(backing_rows):
        unmatched = []
        row_words = words([row])
        for word, a, b in row_words:
            candidates = [
                (abs(c - a), i)
                for c, d, i in by_word[word]
                if abs(c - a) <= 200 and min(b, d) - max(a, c) >= 0.35 * min(b - a, d - c)
            ]
            match = min(candidates)[1] if candidates else None
            if run and (match != run[-1][2] + 1 or a - run[-1][1] > 300):
                if len(run) >= 2:
                    runs.append([run[0][0], run[-1][1]])
                run = []
            if match is not None:
                run.append((a, b, match))
            else:
                unmatched.append([a, b])
        if idx not in confirmed_rows and unmatched:
            # Another singer can overlap this same stem. Pitch notes alone
            # cannot tell which voice sang which text during the overlap.
            if len(unmatched) == len(row_words):
                unresolved.append([unmatched[0][0], unmatched[-1][1]])
            else:
                unresolved.extend(unmatched)
    if len(run) >= 2:
        runs.append([run[0][0], run[-1][1]])
    result = []
    for a, b in sorted(runs + phrase_spans):
        if result and a <= result[-1][1]:
            result[-1][1] = max(result[-1][1], b)
        else:
            result.append([a, b])
    conflicts = []
    for a, b in sorted(unresolved):
        if conflicts and a <= conflicts[-1][1]:
            conflicts[-1][1] = max(conflicts[-1][1], b)
        else:
            conflicts.append([a, b])
    return split_notes(result, conflicts)[1]


def merge_spans(spans, gap=0):
    result = []
    for a, b in sorted(spans):
        a, b = int(a), int(b)
        if a >= b:
            continue
        if result and a <= result[-1][1] + gap:
            result[-1][1] = max(b, result[-1][1])
        else:
            result.append([a, b])
    return result


def split_notes(notes, spans):
    """Return disjoint note fragments inside and outside the owned phrases."""
    inside, outside = [], []
    ends = [b for a, b in spans]
    for a, b, *note in notes:
        cursor = a
        i = bisect_left(ends, a)
        while i < len(spans) and spans[i][0] < b:
            left, right = max(cursor, spans[i][0]), min(b, spans[i][1])
            if left < right:
                if cursor < left:
                    outside.append([cursor, left, *note])
                inside.append([left, right, *note])
                cursor = right
            i += 1
        if cursor < b:
            outside.append([cursor, b, *note])
    return inside, outside


def intervals(lead_notes, backing_notes):
    """Intersect both performances at every note edge, including polyphonic entries."""
    changes = defaultdict(list)
    for voice, notes in enumerate((lead_notes, backing_notes)):
        for i, (a, b, key, velocity) in enumerate(notes):
            if a < b:
                changes[a].append((voice, i, (velocity, key)))
                changes[b].append((voice, i, None))
    active = [{}, {}]
    result = []
    edges = sorted(changes)
    for a, b in zip(edges, edges[1:]):
        for voice, i, note in changes[a]:
            if note is None:
                active[voice].pop(i, None)
            else:
                active[voice][i] = note
        if not all(active):
            continue
        lead = max(active[0].values())[1]
        pitches = dict.fromkeys(key for _, key in sorted(active[1].values(), reverse=True))
        chord = sorted(key - lead for key in list(pitches)[:4])
        if result and result[-1][1] == a and result[-1][2] == chord:
            result[-1][1] = b
        else:
            result.append([a, b, chord])
    return result


def backing_notes(path, start, seconds):
    """Use one pitch trajectory for a soloist unless the stem supports simultaneous notes."""
    from dettato_voices import hear_voices

    candidates = sorted(hear_voices(path, start, seconds))
    active = []
    for note in candidates:
        a, b, key, velocity = note
        active = [n for n in active if n[1] > a]
        for earlier in active:
            overlap = min(b, earlier[1]) - a
            interval = abs(key - earlier[2])
            # Basic Pitch spreads a solo vibrato over neighbouring bins. A
            # sustained, comparably strong minor second can be two singers.
            if interval == 0 or overlap < (450 if interval == 1 else 100):
                continue
            high, low = sorted((earlier, note), key=lambda n: n[2], reverse=True)
            if interval == 2 and any(
                n[2] == low[2] + 1 and n[1] >= a + overlap and n[3] > max(low[3], high[3])
                for n in active
            ):
                continue
            if (
                any(
                    abs(interval - harmonic) <= (1 if harmonic >= 24 else 0)
                    for harmonic in (12, 19, 24, 28, 31, 34, 36)
                )
                and high[3] < 0.85 * low[3]
            ):
                continue
            return candidates
        active.append(note)
    return singer_notes(path, start, seconds)


def part_notes(part, folder, seconds):
    from midi_reference import read_parts

    if part.get("audio") and (
        part.get("singleSinger") or (not part.get("midi") and part["role"] == "lead-vocal")
    ):
        return singer_notes(folder / part["audio"], 0, seconds)
    if part.get("midi"):
        return [
            [round(start * 1000), round(end * 1000), key, velocity]
            for track in read_parts(folder / part["midi"])
            if track["channel"] != 9
            for start, end, key, velocity in track["notes"]
        ]
    return backing_notes(folder / part["audio"], 0, seconds) if part.get("audio") else []


def vocal_activity(path, seconds):
    """Measure low-level vocal sound and consonant noise in recording-clock 10 ms hops."""
    import subprocess
    import numpy as np
    from scipy import signal

    rate, hop = 24000, 240
    raw = subprocess.check_output([
        "ffmpeg", "-nostdin", "-v", "error", "-i", path, "-t", str(seconds),
        "-ar", str(rate), "-ac", "1", "-f", "f32le", "-",
    ])
    pcm = np.frombuffer(raw, "<f4")
    if not len(pcm):
        return np.zeros(0, bool), np.zeros(0, bool)
    pcm = np.pad(pcm, (0, -len(pcm) % hop))
    def energy(samples):
        return np.sqrt(np.mean(samples.reshape(-1, hop) ** 2, axis=1))
    total = energy(pcm)
    high = energy(signal.sosfilt(signal.butter(3, 2600, fs=rate, btype="highpass", output="sos"), pcm))
    floor = max(.0006, .035 * np.percentile(total, 95))
    voiced_or_noise = total > floor
    consonant = voiced_or_noise & (high > .29 * total)
    return voiced_or_noise, consonant


def shared_articulation(lead, frication, backing):
    import numpy as np
    from scipy import ndimage

    shared = (lead & backing) | frication
    # A stop closure in the backing stem can precede a strong /s/ on the lead.
    # Link that noise to the vowel only while the lead stays audible throughout.
    bridged = ndimage.binary_closing(shared, structure=np.ones(9, bool)) & lead
    holes = np.flatnonzero(np.diff(np.r_[False, bridged & ~shared, False]))
    for a, b in holes.reshape(-1, 2):
        if np.any(frication[max(0, a-1):a]) or np.any(frication[b:b+1]):
            shared[a:b] = True
    return shared


def articulate_notes(notes, active, seconds):
    """Carry the outside edges of note groups through adjacent audible articulation."""
    import numpy as np
    from scipy import ndimage

    if not notes or not len(active):
        return notes
    # Allow a 20 ms closure in a stop consonant. A larger silence ends the word.
    active = active | ndimage.binary_closing(active, structure=np.ones(3, bool))
    result = sorted((list(n) for n in notes), key=lambda n: n[0])
    groups = []
    for note in result:
        start, end = note[:2]
        if groups and start <= groups[-1][1]:
            groups[-1][1] = max(end, groups[-1][1])
            groups[-1][2].append(note)
        else:
            groups.append([start, end, [note]])
    for i, (start, end, group) in enumerate(groups):
        # Opposite sides of a short gap share the available time. Each side
        # can reach a consonant up to 300 ms from its nearest pitched vowel.
        lower = max(0, start - 300, (groups[i-1][1] + start)//2 if i else 0)
        upper = min(round(seconds*1000), end + 300)
        if i+1 < len(groups):
            upper = min(upper, (end + groups[i+1][0])//2)
        left, right = start, end
        while left > lower and (left-1)//10 < len(active) and active[(left-1)//10]:
            left = max(lower, ((left-1)//10)*10)
        while right < upper and right//10 < len(active) and active[right//10]:
            right = min(upper, (right//10+1)*10)
        for note in group:
            if note[0] == start:
                note[0] = left
            if note[1] == end:
                note[1] = right
    return result


def recording_lines(extraction, folder, seconds):
    parts = extraction.get("parts", {})
    groups = defaultdict(list)
    leads, activity = {}, {}
    for part in parts.values():
        lead = part.get("follows")
        if part.get("role") != "lead-harmony" or part.get("separateLyrics") is True or lead not in parts:
            continue
        if lead not in leads:
            leads[lead] = part_notes(parts[lead], folder, seconds)
            if parts[lead].get("audio") and (folder / parts[lead]["audio"]).is_file():
                activity[lead] = vocal_activity(folder / parts[lead]["audio"], seconds)
                leads[lead] = articulate_notes(leads[lead], activity[lead][0], seconds)
        notes = part_notes(part, folder, seconds)
        if notes and lead in activity and part.get("audio") and (folder / part["audio"]).is_file():
            sounding, consonant = activity[lead]
            backing, _ = vocal_activity(folder / part["audio"], seconds)
            length = min(len(sounding), len(backing))
            # Separation often assigns shared /s/ and /t/ to the lead alone.
            # Other releases need acoustic evidence on both isolated tracks.
            shared = shared_articulation(sounding[:length], consonant[:length], backing[:length])
            notes = articulate_notes(notes, shared, seconds)
        if "phraseSpansMs" in part:
            notes, _ = split_notes(notes, part["phraseSpansMs"])
        groups[lead].extend(notes)
    return {lead: intervals(leads[lead], backing) for lead, backing in groups.items() if backing}


def project_lines(lines, cycles):
    result = []
    for lo, hi, project in cycles:
        for start, end, notes in lines:
            if start < hi and end > lo:
                a, b = project(max(start, lo)), project(min(end, hi))
                if a < b:
                    result.append([a, b, notes])
    return result


def partition_rows(rows, spans):
    groups = [[], []]
    ends = [b for a, b in spans]
    for labels, times in rows:
        previous = None
        for word, (a, b) in zip(labels, times):
            i = bisect_left(ends, (a + b) / 2)
            owner = 0 if i < len(spans) and spans[i][0] <= (a + b) / 2 else 1
            if owner != previous:
                groups[owner].append([[], []])
            groups[owner][-1][0].append(word)
            groups[owner][-1][1].append([a, b])
            previous = owner
    return groups


def partition_stem(path, spans, owned, rest):
    import numpy as np
    from scipy.io import wavfile

    rate, pcm = wavfile.read(path)
    silence = 128 if pcm.dtype == np.uint8 else 0
    harmony = np.full_like(pcm, silence)
    residual = pcm.copy()
    for a, b in spans:
        region = slice(round(a * rate / 1000), round(b * rate / 1000))
        harmony[region] = pcm[region]
        residual[region] = silence
    wavfile.write(owned, rate, harmony)
    wavfile.write(rest, rate, residual)


def singer_notes(path, start, seconds):
    """Track one isolated singer using normalized autocorrelation on 10 ms hops."""
    import subprocess
    import numpy as np
    from scipy import fft, ndimage, signal

    rate, hop, window = 12000, 120, 480
    raw = subprocess.check_output(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-ss",
            str(start),
            "-i",
            path,
            "-t",
            str(seconds),
            "-ar",
            str(rate),
            "-ac",
            "1",
            "-f",
            "f32le",
            "-",
        ]
    )
    x = np.frombuffer(raw, "<f4")
    if not len(x):
        return []
    # Unpitched consonants still belong to the singer. Measure the broadband
    # level in each hop independently of the longer pitch-analysis window.
    padded = np.pad(x, (0, -len(x) % hop))
    amplitude = np.sqrt(np.mean(padded.reshape(-1, hop) ** 2, axis=1))
    x = signal.sosfilt(signal.butter(3, [65, 2100], fs=rate, btype="band", output="sos"), x)
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(x, (window // 2, window // 2)), window)[
        ::hop
    ]
    rms = np.sqrt(np.mean(frames**2, axis=1))
    floor = max(0.001, 0.025 * np.quantile(rms, 0.98))
    low, high = 11, 184
    pitches = np.full(len(frames), np.nan)
    for first in range(0, len(frames), 256):
        chunk = frames[first : first + 256]
        power = np.c_[np.zeros(len(chunk)), np.cumsum(chunk**2, axis=1)]
        lags = np.arange(high + 2)
        cov = fft.irfft(abs(fft.rfft(chunk, 1024)) ** 2, 1024)[:, : high + 2]
        energy = power[:, window - lags] * (power[:, -1:] - power[:, lags])
        corr = cov / np.sqrt(np.maximum(1.0e-14, energy))
        for j, row in enumerate(corr):
            if rms[first + j] < floor:
                continue
            peaks = np.flatnonzero((row[1:-1] > row[:-2]) & (row[1:-1] >= row[2:])) + 1
            peaks = peaks[peaks >= low]
            if not len(peaks):
                continue
            peaks = peaks[row[peaks] >= max(0.78, 0.965 * np.max(row[peaks]))]
            if len(peaks):
                k = peaks[0]
                delta = 0.5 * (row[k + 1] - row[k - 1]) / (2 * row[k] - row[k - 1] - row[k + 1])
                pitches[first + j] = 69 + 12 * np.log2(rate / ((k + delta) * 440))
    # Prefer a single sung note through vibrato. Fit the whole voiced phrase
    # before choosing a semitone. A clear, sustained change earns its own note.
    keys = np.full(len(pitches), -1)
    edges = np.flatnonzero(np.diff(np.r_[False, np.isfinite(pitches), False]))
    for first, end in edges.reshape(-1, 2):
        phrase = pitches[first:end]
        lowest = max(0, int(np.floor(phrase.min())))
        highest = min(127, int(np.ceil(phrase.max())))
        candidates = np.arange(lowest, highest + 1)
        cost = (phrase[0] - candidates) ** 2
        parents = np.empty((len(phrase), len(candidates)), dtype=np.uint8)
        positions = np.arange(len(candidates))
        for i in range(1, len(phrase)):
            best = cost.argmin()
            switch = cost[best] + 0.9
            parents[i] = np.where(cost <= switch, positions, best)
            cost = np.minimum(cost, switch) + (phrase[i] - candidates) ** 2
        best = cost.argmin()
        for i in range(len(phrase) - 1, -1, -1):
            keys[first + i] = candidates[best]
            if i:
                best = parents[i, best]
    keys = ndimage.median_filter(keys, size=3, mode="nearest")
    edges = np.r_[0, np.flatnonzero(np.diff(keys)) + 1, len(keys)]
    notes = []
    for a, b in zip(edges, edges[1:]):
        if keys[a] >= 0 and b - a >= 4:
            notes.append(
                [
                    int(a) * 10,
                    min(round(len(x) * 1000 / rate), int(b) * 10),
                    int(keys[a]),
                    int(np.clip(82 + 10 * np.log10(np.median(rms[a:b]) / floor), 1, 120)),
                ]
            )
    # Bridge a short tracking loss only while there is audible source in every
    # hop. Keep the previous note through the consonant. Phrase ownership is
    # applied after this step, so a separate lyric can never inherit its pitch.
    for left, right in zip(notes, notes[1:]):
        gap = right[0] - left[1]
        if 0 < gap <= 120:
            energy = amplitude[left[1] // 10 : right[0] // 10]
            if len(energy) and np.min(energy) > floor:
                left[1] = right[0]
    return notes
