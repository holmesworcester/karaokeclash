"""Compare the scored words with an independent local recognition pass on the vocal audio."""
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unicodedata

from import_queue import read, save

TOOLS = Path(__file__).resolve().parents[1] / "build/transcript-audit"
# Recognition timestamps locate a word roughly; they never replace the sung intervals.
MARGIN_MS = 1500


CJK_TOKEN_RE = re.compile(
    r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]"
    r"|[^\W_\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+(?:'[^\W_\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+)*"
)


def tokens(text):
    text = unicodedata.normalize("NFKC", text).casefold().replace("’", "'")
    return CJK_TOKEN_RE.findall(text)


def compare(expected, heard):
    """Match in order, once per token. Prefer the closest onset among equally long matches."""
    count = len(expected)
    prior = [0] * (count + 1)
    moves = []
    # One additional match outweighs all possible time penalties for this performance.
    bonus = (1 + min(count, len(heard))) * (MARGIN_MS + 1)
    for start, end, word in heard:
        current = [0]
        row = bytearray(count + 1)
        for j, (a, b, token, lane) in enumerate(expected, 1):
            value = prior[j]
            if current[-1] > value:
                value, row[j] = current[-1], 1
            if word == token and a <= end + MARGIN_MS and start <= b + MARGIN_MS:
                candidate = prior[j-1] + bonus - min(abs(start - a), MARGIN_MS)
                if candidate > value:
                    value, row[j] = candidate, 2
            current.append(value)
        moves.append(row)
        prior = current

    i, j = len(heard), count
    recognized, scored = set(), set()
    while i and j:
        direction = moves[i-1][j]
        if direction == 2:
            recognized.add(i-1)
            scored.add(j-1)
            i -= 1
            j -= 1
        elif direction == 1:
            j -= 1
        else:
            i -= 1
    return dict(matched=len(scored), heardOnly=[v for i, v in enumerate(heard) if i not in recognized],
                scoreOnly=[v for i, v in enumerate(expected) if i not in scored])


def transcribe(audio, cli, model, language):
    with tempfile.TemporaryDirectory() as tmp:
        pcm = Path(tmp) / "vocal.wav"
        prefix = Path(tmp) / "words"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", audio, "-map", "0:a:0",
                        "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", pcm], check=True)
        subprocess.run([cli, "-ng", "-t", "3", "-m", model, "-l", language, "-nf",
                        "-ml", "1", "-sow", "-oj", "-of", prefix, "-f", pcm],
                       check=True, stdout=subprocess.DEVNULL)
        # Whisper sometimes ends a JSON token between two UTF-8 bytes. Keep
        # the surrounding timed words; a broken character cannot corroborate a lyric.
        raw = json.loads(prefix.with_suffix(".json").read_text(encoding="utf-8", errors="replace"))
    return dict(language=raw["result"]["language"], words=recognition_words(raw["transcription"]))


def recognition_words(rows):
    # whisper.cpp's one-word segments can split "(no audio)" across timestamps.
    # Mask complete annotations in the joined text, then project back to the exact rows.
    joined = "\n".join(row["text"] for row in rows)
    cleaned = re.sub(r"\[[^][()]*\]|\([^()\[\]]*\)", lambda m: " " * len(m[0]), joined)
    words = []
    start = 0
    for row in rows:
        stop = start + len(row["text"])
        lo, hi = row["offsets"]["from"], row["offsets"]["to"]
        if lo < 0 and hi < 0:
            raise ValueError("Invalid recognition timestamp")
        lo = max(0, lo)
        hi = max(lo, hi)
        words.extend([lo, hi, word] for word in tokens(cleaned[start:stop]))
        start = stop + 1
    return words


def digest(path):
    with Path(path).open("rb") as stream:
        h = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
        return h.hexdigest()


def recognizer(cache, language=None):
    cli = os.environ.get("KARAOKE_WHISPER_CLI", str(TOOLS / "whisper-cli"))
    model = Path(os.environ.get("KARAOKE_WHISPER_MODEL", TOOLS / "ggml-small-q5_1.bin"))
    language = language or os.environ.get("KARAOKE_TRANSCRIPT_LANGUAGE", "auto")
    if not model.is_file():
        raise FileNotFoundError("Install local transcript recognition with scripts/install-transcript-model")
    model_hash = digest(model)
    decoder = shutil.which(cli)
    if not decoder:
        raise FileNotFoundError("Install whisper-cli with scripts/install-transcript-model")
    decoder_hash = digest(decoder)
    cache.mkdir(parents=True, exist_ok=True)

    def observe(audio):
        # Score edits reuse the independent observations. Audio, model, or decoder changes rerun ASR.
        key = hashlib.sha256("|".join(("words-v2", digest(audio), model_hash, decoder_hash, language)).encode()).hexdigest()
        saved = cache / (key + ".json")
        if not saved.exists():
            save(saved, transcribe(audio, cli, model, language))
        return read(saved)
    return observe, model.name, model_hash


def audit(full, directory, cache, *, original_sources=False):
    """Use isolated singers when supplied. Keep shared-guide observations on a shared lane."""
    extraction = full.get("extraction", {})
    parts = extraction.get("parts", {})
    primary = extraction.get("lyricPart")
    # The combined guide can contain words missing from every scored lane.
    # Also check each available solo against just that singer's sheet.
    sources = defaultdict(dict)
    sources["guide.wav"]["lead"] = full["rows"]["lead"]
    def local_name(source):
        return Path(source).name if original_sources else source

    lead_audio = parts.get(primary, {}).get("audio")
    if lead_audio:
        sources[local_name(lead_audio)]["lead"] = full["rows"]["lead"]
    for ident, part in parts.items():
        if ident == primary or not part.get("rows"):
            continue
        lane = "part:" + ident
        if part["role"] != "lead-harmony" or part.get("separateLyrics"):
            sources["guide.wav"][lane] = part["rows"]
        if part.get("audio") and part["audio"] != "guide.wav":
            sources[local_name(part["audio"])][lane] = part["rows"]

    observe, model_name, model_hash = recognizer(cache)
    results = []
    for source, lanes in sources.items():
        observation = observe(directory / source)
        expected = sorted(([a, b, token, lane] for lane, rows in lanes.items()
                           for words, spans in rows for word, (a, b) in zip(words, spans)
                           for token in tokens(word)), key=lambda item: item[0])
        results.append(dict(audio=source, lanes=list(lanes), **observation,
                            **compare(expected, observation["words"])))
    return dict(model=model_name, modelSha256=model_hash, marginMs=MARGIN_MS, sources=results)
