"""CPU model stages for the current song recipe. Invoked in the provisioned analysis interpreter."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import unicodedata

import numpy as np


def pcm(path, rate, channels):
    raw = subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", "-i", path, "-map", "0:a:0",
                                   "-ac", str(channels), "-ar", str(rate), "-f", "f32le", "-"])
    return np.frombuffer(raw, dtype="<f4").reshape(-1, channels).copy()


def separate(recording, dest):
    import torch
    from demucs.apply import apply_model
    from demucs.pretrained import get_model
    from scipy.io.wavfile import write

    model = get_model("htdemucs_6s").cpu().eval()
    rate = model.samplerate
    x = torch.from_numpy(pcm(recording, rate, 2).T)
    mean, deviation = x.mean(0).mean(), x.mean(0).std().clamp_min(1e-8)
    with torch.inference_mode():
        stems = apply_model(model, ((x-mean)/deviation)[None], shifts=0, overlap=.25,
                            device="cpu", progress=False)[0] * deviation + mean
    for label, stem in zip(model.sources, stems):
        name = "guide" if label == "vocals" else label
        write(dest / (name + ".wav"), rate, stem.T.contiguous().numpy())
    vocals = stems[model.sources.index("vocals")]
    write(dest / "backing.wav", rate, (x-vocals).T.contiguous().numpy())


CJK_CHAR_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
CJK_SPLIT_RE = re.compile(r"([\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+)")


def _is_cantonese(language):
    lang = (language or "").strip().lower().replace("_", "-")
    return lang in ("yue", "zh-hk", "zh-yue", "cantonese") or lang.startswith("yue-")


def _ascii_letters(text):
    roman = unicodedata.normalize("NFKD", text.replace("’", "'"))
    return "".join(c for c in roman if c.isalpha() or c == "'")


def _romanize_cjk_run(run, language):
    """Return a list of (hanzi_char, ascii_pronunciation) pairs for a contiguous CJK run."""
    pairs = []
    if _is_cantonese(language):
        import pycantonese
        import pypinyin

        for seg, jp in pycantonese.characters_to_jyutping(run):
            syls = re.findall(r"[a-zA-Z]+", jp or "")
            if len(syls) == len(seg):
                for ch, syl in zip(seg, syls):
                    pairs.append((ch, syl.lower()))
            else:
                for ch in seg:
                    sub = pycantonese.characters_to_jyutping(ch)
                    sub_syls = re.findall(r"[a-zA-Z]+", (sub[0][1] if sub else "") or "")
                    if sub_syls:
                        pairs.append((ch, sub_syls[0].lower()))
                    else:
                        py = pypinyin.lazy_pinyin(ch)
                        letters = _ascii_letters((py[0] if py else "").replace("v", "u").replace("ü", "u"))
                        if not letters or not letters.isascii():
                            raise ValueError(f"Supply a romanized pronunciation for {ch!r}")
                        pairs.append((ch, letters.lower()))
        return pairs

    import pypinyin

    pinyins = pypinyin.lazy_pinyin(run)
    if len(pinyins) == len(run):
        for ch, py in zip(run, pinyins):
            letters = _ascii_letters(py.replace("v", "u").replace("ü", "u"))
            if not letters or not letters.isascii():
                raise ValueError(f"Supply a romanized pronunciation for {ch!r}")
            pairs.append((ch, letters.lower()))
        return pairs
    for ch in run:
        py = pypinyin.lazy_pinyin(ch)
        letters = _ascii_letters((py[0] if py else "").replace("v", "u").replace("ü", "u"))
        if not letters or not letters.isascii():
            raise ValueError(f"Supply a romanized pronunciation for {ch!r}")
        pairs.append((ch, letters.lower()))
    return pairs


def sung_rows(rows, language):
    """Keep timed musical rests, but do not send standalone punctuation to the phoneme model."""
    return [(t, [word for word in words if any(c.isalnum() for c in word)
                 or (word == "&" and language.startswith("en"))]) for t, words in rows]


def expand_rows(rows, language):
    """Split CJK words into per-character display tokens paired with ASCII romanizations for CTC alignment."""
    display_rows = []
    spoken_rows = []
    for t, words in rows:
        disp, spk = [], []
        for word in words:
            if not CJK_CHAR_RE.search(word):
                disp.append(word)
                spk.append(pronunciation(word, language))
                continue
            for piece in CJK_SPLIT_RE.split(word):
                if not piece:
                    continue
                if CJK_CHAR_RE.fullmatch(piece[0]):
                    for ch, syl in _romanize_cjk_run(piece, language):
                        disp.append(ch)
                        spk.append(syl)
                elif any(c.isalnum() for c in piece):
                    disp.append(piece)
                    spk.append(pronunciation(piece, language))
        display_rows.append((t, disp))
        spoken_rows.append((t, spk))
    return display_rows, spoken_rows


def letter_scores(vocal, kit, language):
    models = kit / "build/models"
    if language.startswith("en"):
        from align import infer
        return infer(vocal, models / "align.onnx"), json.loads((models / "vocab.json").read_text())
    import torch
    from torchaudio.pipelines import MMS_FA

    net = MMS_FA.get_model(with_star=False).eval()
    vocab = {k.upper(): v for v, k in enumerate(MMS_FA.get_labels(star=None))}
    vocab["<pad>"] = 0
    x = torch.from_numpy(pcm(vocal, 16000, 1).ravel())
    chunks = []
    with torch.inference_mode():
        for start in range(0, len(x), 160000):
            lo = max(0, start - 32000)
            frame = (start - lo) // 320
            emission = net(x[lo:start+192000][None])[0][0].log_softmax(-1)
            chunks.append(emission[frame:frame+500].numpy())
    emissions = np.concatenate(chunks)
    vocab["|"] = emissions.shape[1]
    return np.column_stack([emissions, emissions[:, 0] - 1]), vocab


def pronunciation(word, language):
    if word == "&" and language.startswith("en"):
        return "and"
    if any(c.isdigit() for c in word):
        from num2words import num2words
        try:
            word = re.sub(r"\d+", lambda m: num2words(int(m[0]), lang=language), word)
        except NotImplementedError:
            word = re.sub(r"\d+", lambda m: num2words(int(m[0]), lang="en"), word)
    letters = _ascii_letters(word)
    if not letters or not letters.isascii():
        raise ValueError(f"Supply a romanized pronunciation for {word!r}")
    return letters


def align_words(vocal, sheets, dest, kit, language):
    """Time the words of the sheet that fits this voice best. `fit.json` says how well each one fits."""
    sys.path.insert(0, str(kit / "scripts"))
    from align import align, automatic_segments, intervals, read_lrc
    from refine_releases import propose, vocal_spectrum
    from voice_fit import backwards, gain, left_out, score, voice_fit

    emissions, vocab = letter_scores(vocal, kit, language)
    duration = len(emissions) / 50

    def place(lines):
        return align(emissions, lines, vocab, automatic_segments(lines, duration))

    fits, best = [], None
    for index, sheet in enumerate(sheets):
        try:
            raw_rows = sung_rows(read_lrc(sheet.read_text()), language)
            rows, spoken = expand_rows(raw_rows, language)
            raw = place(spoken)
            spans = intervals(raw, duration)
        except ValueError as error:
            if len(sheets) == 1:
                raise
            fits.append(dict(error=str(error)))
            continue
        fits.append(voice_fit(emissions, raw, vocab))
        if best is None or score(fits[-1]) > score(fits[best[0]]):
            best = index, rows, spoken, raw, spans
    if best is None:
        raise ValueError(f"No sheet can be placed on this recording: {fits}")
    index, rows, spoken, raw, spans = best
    try:
        fits[index].update(gain(raw, place(backwards(spoken))))
    except ValueError as error:
        fits[index].update(gainError=str(error))
    releases = propose(vocal_spectrum(vocal), spans)
    for item in releases:
        if item["consensus"]:
            spans[item["row"]][item["word"]][1] = item["endMs"]
    fits[index].update(leftOut=left_out(emissions, spans, vocab))
    for name, value in (("ctc", raw), ("releases", releases), ("fit", dict(chosen=index, sheets=fits)),
                        ("rows", [[ws, span] for (_, ws), span in zip(rows, spans) if ws])):
        (dest / (name + ".json")).write_text(json.dumps(value, ensure_ascii=False))


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("stage", choices=["separate", "align"])
    cli.add_argument("audio", type=Path)
    cli.add_argument("dest", type=Path)
    cli.add_argument("--kit", type=Path)
    cli.add_argument("--lrc", type=Path, nargs="+", help="Several sheets: the best fit is timed")
    cli.add_argument("--language", default="en")
    args = cli.parse_args()
    if args.stage == "separate":
        separate(args.audio, args.dest)
    else:
        align_words(args.audio, args.lrc, args.dest, args.kit, args.language)
