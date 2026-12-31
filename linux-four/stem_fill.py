"""Fill a gap in the backing by playing other bars of the same song's drums and bass over it."""
import hashlib
from pathlib import Path
import subprocess

import numpy as np

RATE = 48000
STEMS = ("backing", "drums", "bass", "inst:drums", "inst:bass")
EDGE = int(.008 * RATE)


def decode(path):
    command = ["ffmpeg", "-v", "error", "-i", str(path), "-ac", "2", "-ar", str(RATE), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(command, check=True, capture_output=True).stdout, "f4").reshape(-1, 2).copy()


def filled(audio, bars, first, end, source_first, source_end, original=None):
    """Bars `first` to `end` become the source bars, over and over. Both count from zero, `end` excluded.
    The source is read from `original`, so that one fill can move bars another has covered."""
    out = audio.copy()
    original = audio if original is None else original
    at = lambda bar: min(len(audio), round(bars[bar] * RATE))
    for n, bar in enumerate(range(first, end)):
        source = source_first + n % (source_end - source_first)
        a, b = at(bar), at(bar + 1)
        piece = original[at(source):at(source + 1)]
        # Bars differ by a few samples. A short one is finished from its own end.
        piece = np.pad(piece, ((0, max(0, b - a - len(piece))), (0, 0)), "symmetric")[:b - a].copy()
        edge = min(EDGE, len(piece) // 2)
        ramp = np.linspace(0, 1, edge, dtype="f4")[:, None]
        piece[:edge] = piece[:edge] * ramp + out[a:a + edge] * (1 - ramp)
        out[a:b] = piece
    return out


def fill_file(path, bars, fills, folder):
    """A copy of one stem with its gaps filled. The same request is made once."""
    stat = Path(path).stat()
    key = hashlib.sha256(repr((str(path), stat.st_size, stat.st_mtime_ns, fills, bars)).encode()).hexdigest()[:32]
    out = Path(folder) / f"{key}.flac"
    if not out.is_file():
        out.parent.mkdir(parents=True, exist_ok=True)
        audio = original = decode(path)
        for fill in fills:
            audio = filled(audio, bars, *fill, original=original)
        temp = out.with_suffix(".part.flac")
        pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(RATE), "-ac", "2", "-i", "-",
                        str(temp)], input=pcm, check=True)
        temp.replace(out)
    return str(out)


def fill_stems(song, fills, folder):
    """Point the song's instrumental, drum and bass stems at filled copies. The song's own files stay as they are."""
    stems = song["_stems"]
    if "backing" not in stems and "drums" in stems:  # The instrumental lies beside the drums.
        beside = [Path(stems["drums"]).with_name("backing" + suffix) for suffix in (".wav", ".wv")]
        stems.update({"backing": str(path) for path in beside if path.is_file()})
    for role in STEMS:
        if stems.get(role):
            stems[role] = fill_file(stems[role], song["bars"], fills, folder)
