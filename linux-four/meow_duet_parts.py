#!/usr/bin/env python3
"""Named parts for the crossover in "We Found Love (Meow Build)".

On Somebody That I Used To Know: `kimbra`, `gotye` and `backing` (the aahs, the oohs and the
long "Somebody"). On the meow build: `blue`, Blue's sheet, which is Rihanna outside the
crossover and the backing voice inside it, with a test vocal cut to match.

    meow_duet_parts.py LIBRARY
"""
import json
from itertools import groupby
from pathlib import Path
import subprocess
import sys
import tempfile
import wave

import numpy as np

import lead_pitch
from oke_recordings import apply_lyric_edition
import song_builder_audio as audio

GOTYE = "playlist-gotye-feat-kimbra-somebody-that-i-used-to-know--529d21be0a8631"
MEOW = "playlist-wfl-meow-build"
CROSSOVER = (58, 100)       # The meow build's bars, counted from zero: bars 59..100.
KIMBRA = "Now and then"
GOTYE_FIRST = "But you didn't"
HELD = 183.4                # Kimbra holds her last "know" into Gotye's "But". Her word ends early.
RATE = 48000
# Kimbra's oohs and aahs under Gotye's chorus, on the record's clock. The lyric sheet has only a
# few of them. Timed by ear (a Gemini listening pass) and checked against the dips in her voice, which
# is the full vocal less the lead.
AHHS = (("oooh", 183.2, 185.4), ("aaah", 185.6, 189.0), ("oooh", 189.3, 192.8), ("aaah", 193.1, 196.4),
        ("aaah", 196.8, 200.3), ("oooh", 200.6, 203.9), ("aaah", 204.4, 207.9))


def plain(word):
    return word.strip("(),.!?")


def find(words, phrase, after=0.):
    tokens = phrase.split()
    return next(i for i in range(len(words)) if words[i]["start"] >= after
                and [plain(w["text"]) for w in words[i:i + len(tokens)]] == tokens)


def split(words):
    """Gotye's record from Kimbra's verse on: (Kimbra, Gotye, backing voice)."""
    first = find(words, KIMBRA, 150)
    turn = find(words, GOTYE_FIRST, words[first]["start"])
    end = next(i for i in range(turn, len(words)) if words[i]["start"] >= 231)
    kimbra = [dict(w) for w in words[first:turn]]
    kimbra[-1]["end"] = max(kimbra[-1]["end"], HELD)
    gotye, backing = [], []
    for i in range(turn, end):
        word = dict(words[i])
        opens = i == 0 or word["line"] != words[i - 1]["line"]
        if word["text"].startswith(("(aah", "(ooh")):
            continue  # AHHS has all of them.
        elif opens and word["text"] == "Somebody":
            # Held until Gotye answers on the same line.
            word["end"] = max(word["end"], words[i + 1]["start"] - .05)
            backing.append(word)
        else:
            gotye.append(word)
    backing += [dict(text=text, start=start, end=end, line=20000 + n) for n, (text, start, end) in enumerate(AHHS)]
    return kimbra, gotye, sorted(backing, key=lambda w: w["start"])


def rows(words):
    lines = [list(line) for _, line in groupby(words, lambda w: w["line"])]
    return [[[w["text"] for w in line], [[round(1000 * w["start"]), round(1000 * w["end"])] for w in line]]
            for line in lines]


def placed(library, zone, words):
    """(record time, backing time) for every word the Gotye loop sings, as the desk itself places them."""
    import os
    import oke
    os.environ["KARAOKE_LIBRARY"] = str(library)
    text = f"""A leads {MEOW}.full
  midi = backing-only

C loops "..." in {GOTYE}.gotye every 32 bars
  carrier = "electric bass"
  during = bars 76..100
  align downbeat
  warp = tempo
  fit = 0%
  shift = 0 beats
"""
    draft, sources = oke.arrange(text, "placing", zone)
    sung = audio.compile_draft(sources[draft["song"]], sources, draft)["words"]
    pairs, at = [], 0
    for word in sorted(sung, key=lambda w: w["start"]):
        at = next(i for i in range(at, len(words)) if words[i]["text"] == word["text"])
        pairs.append((words[at]["start"], word["start"]))
        at += 1
    return pairs


def moved(word, pairs):
    """Where a word of Gotye's record falls in the meow build, going by the words around it."""
    record, ours = zip(*pairs)
    nearest = min(range(len(record)), key=lambda i: abs(record[i] - word["start"]))
    start = word["start"] + ours[nearest] - record[nearest]
    return dict(word, start=start, end=start + word["end"] - word["start"])


def samples(path, filters="anull"):
    command = ["ffmpeg", "-v", "error", "-i", str(path), "-af", filters, "-ac", "2", "-ar", str(RATE), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(command, check=True, capture_output=True).stdout, "f4").reshape(-1, 2).copy()


def fade(block, seconds=.03):
    edge = min(int(seconds * RATE), len(block) // 2)
    ramp = np.linspace(0, 1, edge, dtype="f4")[:, None]
    block[:edge] *= ramp
    block[len(block) - edge:] *= ramp[::-1]
    return block


def voice(path, full, lead):
    """The backing voices alone: every voice on the record, less the lead."""
    everyone, main = samples(full), samples(lead)
    length = min(len(everyone), len(main))
    everyone, main = everyone[:length], main[:length]
    gain = float((everyone * main).sum() / max(1e-9, (main * main).sum()))
    raw = np.clip(everyone - gain * main, -1, 1)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", "-", str(path)],
                   input=raw.astype("f4").tobytes(), check=True)


# Her oohs and aahs are a short falling line sung in octaves, over D minor. A pitch tracker made for
# one voice loses it, so the notes are read from the spectrum: the lower octave's, and only the key's.
LINE = (60, 62, 64, 65, 67, 69, 70, 72)  # C4 to C5.
CHANGE = .6   # What moving to another note must be worth, so that a waver is not a new note.


def melody(mono, rate=RATE, hop=.02, window=8192):
    """The MIDI note of the line at every `hop` seconds of a clip."""
    size, step, bins = window, int(hop * rate), 1 << 15
    frames = [mono[i:i + size] for i in range(0, max(1, len(mono) - size // 2), step)]
    worth = []
    for frame in frames:
        spectrum = np.abs(np.fft.rfft(np.pad(frame, (0, size - len(frame))) * np.hanning(size), bins))
        def at(note):
            f = 440 * 2 ** ((note - 69) / 12)
            return sum(weight * spectrum[int(f * h * 2 ** (-1 / 30) * bins / rate):int(f * h * 2 ** (1 / 30) * bins / rate) + 1].max()
                       for h, weight in ((1, 1.), (2, .6), (3, .4)))
        scores = np.array([at(note) + .8 * at(note + 12) for note in LINE])
        worth.append(scores / max(scores.max(), 1e-9))
    best, back = worth[0], []
    stay = CHANGE * (1 - np.eye(len(LINE)))
    for now in worth[1:]:
        came = best[:, None] - stay
        back.append(came.argmax(0))
        best = came.max(0) + now
    path = [int(best.argmax())]
    for came in reversed(back):
        path.append(int(came[path[-1]]))
    return [LINE[k] for k in reversed(path)]


def tuned(pitch, record, pairs, names):
    """The measured pitch, with her own line written over the oohs and aahs, a semitone up."""
    cents, step = list(pitch["cents"]), pitch["stepMs"] / 1000
    heard = samples(record).mean(1)
    for old, new in pairs:
        if old["text"] not in names:
            continue
        notes = melody(heard[int(old["start"] * RATE):int(old["end"] * RATE) + 4096])
        stretch = (new["end"] - new["start"]) / (old["end"] - old["start"])
        first, end = round(new["start"] / step), round(new["end"] / step)
        for n in range(first, min(end, len(cents))):
            at = (n - first) * step / stretch
            cents[n] = 100 * (notes[min(len(notes) - 1, int(at / .02))] + 1)
    return dict(pitch, cents=cents)


def guide(path, rihanna, record, pairs, start, stop):
    """Rihanna's recorded vocal with the crossover swapped for the backing voice, a semitone up."""
    out = samples(rihanna)
    a, b = int(start * RATE), int(stop * RATE)
    out[a:b] = 0
    for old, new in pairs:
        length = new["end"] - new["start"]
        ratio = (old["end"] - old["start"]) / length
        cut = (f"atrim={old['start']:.3f}:{old['end'] + .1:.3f},asetpts=PTS-STARTPTS,"
               f"rubberband=tempo={ratio:.5f}:pitch={2 ** (1 / 12):.6f}")
        block = fade(samples(record, cut)[:int((length + .08) * RATE)])
        at = int(new["start"] * RATE)
        out[at:at + len(block)] += block
    with tempfile.TemporaryDirectory() as folder:
        raw = Path(folder) / "guide.wav"
        with wave.open(str(raw), "wb") as sound:
            sound.setnchannels(2)
            sound.setsampwidth(2)
            sound.setframerate(RATE)
            sound.writeframes((np.clip(out, -1, 1) * 32767).astype("<i2").tobytes())
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), str(path)], check=True)


def load(library, ident):
    for folder in (library / "Songs").iterdir():
        song = folder / "song.json"
        if song.is_file() and json.loads(song.read_bytes())["id"] == ident:
            read = lambda name: json.loads((folder / name).read_bytes())
            return folder, read("song.json"), read("analysis.json"), read("source.json")
    raise SystemExit(f"No song {ident} in {library}")


def write(folder, source, parts):
    out = folder / "parts" / "parts.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(dict(sha256=source.get("sha256"), parts=parts), indent=1) + "\n", encoding="utf-8")


def sheet(folder, song, analysis):
    score = dict(id=song["id"], revision=song["revision"], mediaRevision=song.get("mediaRevision"),
                 seconds=song["seconds"])
    if not apply_lyric_edition(score, folder / "editions"):
        lines = [[[w, a, b] for w, (a, b) in zip(words, spans)] for words, spans in
                 (row[:2] for row in analysis["rows"])]
        score["leadWords"] = audio.lead_words(lines, song["seconds"])
    return sorted(score["leadWords"], key=lambda w: w["start"])


def bars(library, ident, zone_song):
    from song_builder_playlist import FinishedRecordings
    import os
    os.environ["KARAOKE_LIBRARY"] = str(library)
    return FinishedRecordings.for_zone(zone_song).load(ident, None)["bars"]


def main(library):
    zone = library.parent / "midi-zone"
    gotye, song, analysis, source = load(library, GOTYE)
    kimbra, lead, backing = split(sheet(gotye, song, analysis))
    write(gotye, source, {name: dict(role=role, label=label, rows=rows(words)) for name, role, label, words in
                          (("kimbra", "lead-vocal", "Kimbra", kimbra), ("gotye", "lead-vocal", "Gotye", lead),
                           ("backing", "backing-vocal", "Backing", backing))})
    meow, meow_song, meow_analysis, meow_source = load(library, MEOW)
    ours = bars(library, MEOW, zone)
    anchors = placed(library, zone, lead)
    start, stop = ours[CROSSOVER[0]], ours[CROSSOVER[1]]
    pairs = [(word, moved(word, anchors)) for word in backing]
    assert all(start <= new["start"] < new["end"] <= stop for _, new in pairs)
    mine = [w for w in sheet(meow, meow_song, meow_analysis) if not start <= w["start"] < stop]
    # Keep each voice's lines apart.
    words = sorted(mine + [dict(new, line=10000 + new["line"]) for _, new in pairs], key=lambda w: w["start"])
    out = meow / "parts"
    out.mkdir(exist_ok=True)
    lead_only = next(gotye.glob("mdx*/lead.flac"))
    with tempfile.TemporaryDirectory() as folder:
        theirs = Path(folder) / "backing.flac"
        voice(theirs, gotye / song["guide"], lead_only)
        guide(out / "blue.flac", meow / meow_song["guide"], theirs, pairs, start, stop)
        # The notes of the test vocal, so that Blue can be tuned to exactly what she sings (tune.follow).
        measured = lead_pitch.measured(dict(blue=out / "blue.flac"))
        if "blue" not in measured:
            raise SystemExit("Blue's pitch was not measured; tune.follow needs the analysis environment")
        measured = tuned(measured["blue"], theirs, pairs, {name for name, _, _ in AHHS})
    blue = dict(role="lead-vocal", label="Rihanna + backing", audio="blue.flac", autoharmony=False, rows=rows(words))
    write(meow, meow_source, dict(blue=dict(blue, leadPitch=measured)))
    print(f"Kimbra {len(kimbra)} words, Gotye {len(lead)}, backing {len(backing)}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
