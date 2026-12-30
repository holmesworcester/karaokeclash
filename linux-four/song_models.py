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


def sung_rows(rows, language):
    """Keep timed musical rests, but do not send standalone punctuation to the phoneme model."""
    return [(t, [word for word in words if any(c.isalnum() for c in word)
                 or (word == "&" and language.startswith("en"))]) for t, words in rows]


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
        word = re.sub(r"\d+", lambda m: num2words(int(m[0]), lang=language), word)
    roman = unicodedata.normalize("NFKD", word.replace("’", "'"))
    letters = "".join(c for c in roman if c.isalpha() or c == "'")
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
            rows = sung_rows(read_lrc(sheet.read_text()), language)
            spoken = [(t, [pronunciation(w, language) for w in ws]) for t, ws in rows]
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
