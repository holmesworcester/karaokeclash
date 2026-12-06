"""Reconstruct short passages with an independent Piper mic, a score and the real desk."""

import argparse
import hashlib
import json
import os
import tempfile
import shutil
import subprocess
import unicodedata
from html import escape
from pathlib import Path

import numpy as np
from scipy import ndimage, signal
from scipy.io import wavfile
from song_voice_alignment import speech_stages
from song_voice_render import RATE, render_voice
from song_voice_review import decode, describe


def sing_pitch(mic, contour):
    """Give the timed neural take its sung F0 using pitch-synchronous overlap-add."""
    seconds = len(mic) / RATE
    points = np.asarray(contour, dtype=float)
    if (points.ndim != 2 or points.shape[1] != 2 or len(points) < 2
            or not np.isfinite(points).all() or np.any(np.diff(points[:, 0]) <= 0)
            or points[0, 0] < 0 or points[-1, 0] > seconds or np.any(points[:, 1] <= 0)):
        raise ValueError("Invalid sung pitch contour")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        wavfile.write(root / "mic.wav", RATE, mic.astype("f4"))
        tier = ['File type = "ooTextFile"', 'Object class = "PitchTier"', "", "0", str(seconds), str(len(points))]
        tier.extend(f"{t} {hz}" for t, hz in points)
        (root / "notes.PitchTier").write_text("\n".join(tier) + "\n")
        subprocess.run([os.environ.get("KARAOKE_PRAAT", "praat"), "--run",
                        str(Path(__file__).with_name("song_voice_sing.praat")), str(root / "mic.wav"),
                        str(root / "notes.PitchTier"), str(root / "sung.wav")], check=True)
        sung = decode(root / "sung.wav")
    if len(sung) != len(mic):
        raise ValueError("Singing changed the microphone clock")
    return sung


class SpeechMic:
    def __init__(self, model):
        import onnxruntime as ort

        config = json.loads(Path(str(model) + ".json").read_text())
        self.ids = config["phoneme_id_map"]
        self.rate = config["audio"]["sample_rate"]
        self.voice = config["espeak"]["voice"]
        self.multispeaker = config["num_speakers"] > 1
        options = ort.SessionOptions()
        options.inter_op_num_threads = options.intra_op_num_threads = 1
        self.session = ort.InferenceSession(str(model), options, providers=["CPUExecutionProvider"])

    def utterance(self, event, speaker):
        phones = (
            event.get("ipa")
            or subprocess.check_output(
                ["espeak-ng", "-q", "--ipa", "-v", self.voice, event["text"]], text=True
            ).strip()
        )
        ids = [*self.ids["^"], *self.ids["_"]]
        for phone in unicodedata.normalize("NFD", phones):
            if phone not in self.ids:
                raise ValueError(f"Unknown Piper phoneme {phone!r}")
            ids.extend(self.ids[phone] + self.ids["_"])
        ids.extend(self.ids["$"])
        inputs = {
            "input": np.array([ids], np.int64),
            "input_lengths": np.array([len(ids)], np.int64),
            # Zero stochastic duration and latent noise for reproducible performances.
            "scales": np.array([0, event.get("lengthScale", 1), 0], np.float32),
        }
        if self.multispeaker:
            inputs["sid"] = np.array([speaker], np.int64)
        pcm = self.session.run(None, inputs)[0].ravel()
        energy = ndimage.uniform_filter1d(pcm.astype(float) ** 2, self.rate // 100)
        active = np.flatnonzero(energy > max(energy.max() * 0.0006, 2e-8))
        if not len(active):
            raise ValueError("Empty spoken event")
        pad = self.rate // 100
        return pcm[max(0, active[0] - pad) : active[-1] + pad + 1]

    def perform(self, score):
        if "speechAlignment" in score:
            mic = speech_stages(self, score, RATE)[-1]
            if "sungPitchHz" in score:
                mic = sing_pitch(mic, score["sungPitchHz"])
            return mic
        mic = np.zeros(round(score["seconds"] * RATE), "f4")
        for event in score["speech"]:
            raw = self.utterance(event, score["speaker"])
            filters = []
            if "heldMidi" in event:
                # Stretch the voiced middle of the AI vowel into a sung note.
                width = min(len(raw), round(0.16 * self.rate))
                energy = np.convolve(raw.astype(float) ** 2, np.ones(width), mode="valid")
                i = int(np.argmax(energy))
                raw = raw[i : i + width].copy()
                corr = signal.correlate(raw, raw, mode="full")[width - 1 :]
                lo, hi = self.rate // 450, min(width, self.rate // 65)
                peaks = signal.find_peaks(corr[lo:hi], height=0.65 * np.max(corr[lo:hi]))[0]
                if not len(peaks):
                    raise ValueError("Cannot hold an unvoiced phoneme")
                hz = self.rate / (lo + peaks[0])
                pitch = (440 * 2 ** ((event["heldMidi"] - 69) / 12)) / hz
                tempo = width / (event["duration"] * self.rate)
                filters.append(f"rubberband=tempo={tempo}:pitch={pitch}:formant=preserved")
            elif "duration" in event:
                # Time-stretch the neural take at its original speaking pitch.
                speed = len(raw) / (self.rate * event["duration"])
                while speed < 0.5:
                    filters.append("atempo=.5")
                    speed *= 2
                while speed > 2:
                    filters.append("atempo=2")
                    speed /= 2
                filters.append(f"atempo={speed:.9f}")
            cmd = ["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(self.rate), "-ac", "1", "-i", "pipe:"]
            if filters:
                cmd += ["-af", ",".join(filters)]
            result = subprocess.check_output(
                cmd + ["-ar", str(RATE), "-f", "f32le", "-"], input=raw.astype("<f4").tobytes()
            )
            voice = np.frombuffer(result, "<f4").copy()
            start = round(event["start"] * RATE)
            length = min(len(voice), len(mic) - start, round(event.get("duration", score["seconds"]) * RATE))
            if start < 0 or length <= 0:
                raise ValueError("Spoken event is outside the mic take")
            ramp = min(RATE // 200, length // 2)
            if ramp:
                voice[:ramp] *= np.linspace(0, 1, ramp)
                voice[length - ramp : length] *= np.linspace(1, 0, ramp)
            if "level" in event:
                times, gains = np.array(event["level"]).T
                voice[:length] *= np.interp(np.arange(length) / RATE, times, gains)
            mic[start : start + length] += voice[:length]
        return mic


def compare_waveforms(reference, wet, fit_seconds, max_delay=0.15):
    """Fit one latency and positive RMS gain on the prefix. Freeze both for scoring."""
    n = min(len(reference), len(wet))
    split, margin = round(fit_seconds * RATE), round(max_delay * RATE)
    if not 2 * margin < split < n - 2 * margin:
        raise ValueError("Need a calibration prefix and a separate scoring interval")
    reference, wet = reference[:n].astype(float), wet[:n].astype(float)
    train = reference[margin : split - margin]
    # Normalize the correlation at each candidate delay (silences and clip edges differ).
    corr = signal.correlate(wet[:split], train, mode="valid", method="fft")
    cumulative = np.concatenate(([0.0], np.cumsum(wet[:split] ** 2)))
    energy = cumulative[len(train) :] - cumulative[: -len(train)]
    lag = int(np.argmax(corr / np.sqrt(np.maximum(energy, 1e-18))) - margin)
    aligned = np.zeros(n)
    a, b = max(0, -lag), min(n, n - lag)
    aligned[a:b] = wet[a + lag : b + lag]

    def norm(x):
        return np.linalg.norm(x)

    gain = norm(train) / max(norm(aligned[margin : split - margin]), 1e-12)
    aligned *= gain
    # Use identical reference samples across candidate engines, independent of their fitted latency.
    # A gap of max_delay also keeps the calibration and evaluation input samples disjoint.
    lo, hi = split + margin, n - margin
    r, y = reference[lo:hi], aligned[lo:hi]
    if min(norm(train), norm(r), norm(y)) < 1e-6:
        raise ValueError("Empty waveform fit or comparison")
    stft_error = []
    for size in (384, 1536, 3072):

        def magnitude(pcm, size):
            return abs(signal.stft(pcm, RATE, nperseg=size, noverlap=3 * size // 4, boundary=None)[2])

        rr, yy = magnitude(r, size), magnitude(y, size)
        stft_error.append(norm(rr - yy) / norm(rr))
    metrics = {
        "delaySamples": lag,
        "gain": float(gain),
        "scoreStartSeconds": lo / RATE,
        "scoreEndSeconds": hi / RATE,
        "correlation": float(np.corrcoef(r, y)[0, 1]),
        "residualSnrDb": float(20 * np.log10(norm(r) / max(norm(r - y), 1e-12))),
        "relativeStftError": float(np.mean(stft_error)),
    }
    return metrics, aligned


def pcm16(path, pcm, gain=1):
    wavfile.write(path, RATE, np.rint(np.clip(pcm * gain, -1, 1) * 32767).astype("<i2"))


def waveform_picture(path, ref, aligned, score_start):
    # Show the first voiced 20 ms after the scoring boundary at a shared scale.
    width = RATE // 50
    start = round(score_start * RATE)
    energy = ndimage.uniform_filter1d(ref.astype(float) ** 2, width)
    candidates = np.flatnonzero(energy[start : len(ref) - width] > 0.25 * energy.max())
    if len(candidates):
        start += int(candidates[0])
    left, right = ref[start : start + width], aligned[start : start + width]
    gain = 0.93 / max(np.max(abs(left)), np.max(abs(right)), 1e-8)
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (width, 180), "white")
    draw = ImageDraw.Draw(image)
    for pcm, zero, color in ((left, 45, "#146659"), (right, 135, "#7f3b70")):
        draw.line([(0, zero), (width - 1, zero)], fill="#d0d3d0")
        draw.line([(x, zero - 44 * gain * sample) for x, sample in enumerate(pcm)], fill=color, width=3)
    image.save(path)
    return start / RATE


def chant_controls(dest, key, row, root, stages, reference):
    dry, timed, equalized = stages
    controls = {}

    def player(suffix, label, pcm):
        pcm16(dest / f"{key}-{suffix}.wav", pcm, 0.82 / max(np.max(abs(pcm)), 1e-8))
        return f'<label>{escape(label)}<audio controls preload="none" src="{key}-{suffix}.wav"></audio></label>'

    detail = player("unprocessed", "AI speaker at natural speed", dry)
    detail += player("timed", "Same take after syllable timing", timed)

    def run(mic, carrier=None):
        return render_voice(
            mic,
            row["notes"],
            [(0, row["seconds"], key)],
            bpm=row["bpm"],
            tempo_changes=row.get("tempoChanges", []),
            carrier=carrier,
        ).mean(axis=1)

    renders = [
        ("timingOnly", "Corrected timing and MIDI harmony", run(timed)),
        ("eqOnly", "Same timing and harmony with vocal EQ", run(equalized)),
    ]
    if row.get("previousAttempt"):
        renders.insert(
            0, ("previousAttempt", "Previous phrase-timed attempt", decode(root / row["previousAttempt"]))
        )
    for name, label, wave in renders:
        metrics, aligned = compare_waveforms(reference, wave, row["fitSeconds"])
        controls[name] = metrics
        detail += player(name, f"{label} · correlation {metrics['correlation']:.2f}", aligned)

    detail = "<details><summary>Hear the timing, EQ and carrier separately</summary>" + detail + "</details>"
    if "validationCarrier" not in row:
        return controls, detail
    info = row["validation"]
    _, test = compare_waveforms(reference, run(equalized, row["validationCarrier"]), row["fitSeconds"])
    a, b = [round(s * RATE) for s in info["word"]]
    r, y = reference[a:b], test[a:b]
    correlation = float(np.corrcoef(r, y)[0, 1])
    controls["reservedWord"] = {"seconds": info["word"], "label": info["label"], "correlation": correlation}
    validation = (
        f"<p>The full reconstruction uses the whole excerpt to fit the carrier. A second fit "
        f"withheld the {escape(info['label'])} from carrier calibration. Its timing was supplied "
        f"and its EQ came from the first occurrence. Correlation on that word was "
        f"<b>{correlation:.2f}</b>.</p>"
    )
    validation += player(
        "reserved", "Reserved word · record, then desk", np.concatenate((r, np.zeros(RATE // 3), y))
    )
    return controls, validation + detail


def review(manifest, model, dest):
    manifest, dest = Path(manifest), Path(dest)
    data = json.loads(manifest.read_text())
    speaker = SpeechMic(model)
    dest.mkdir(parents=True, exist_ok=True)
    results, sections = {}, []
    for key, row in data.items():
        stages = speech_stages(speaker, row, RATE) if "speechAlignment" in row else None
        mic = stages[-1] if stages is not None else speaker.perform(row)
        seconds = row["seconds"]
        wet = render_voice(
            mic,
            row["notes"],
            [(0, seconds, key)],
            bpm=row["bpm"],
            tempo_changes=row.get("tempoChanges", []),
            carrier=row.get("carrier"),
        ).mean(axis=1)
        # The record is opened only after the independent performance has been rendered.
        reference = decode(manifest.parent / row["reference"])[: len(mic)]
        score, aligned = compare_waveforms(reference, wet, row["fitSeconds"])
        measurements = {
            "waveform": score,
            "reference": describe(reference),
            "desk": describe(wet),
            "drySha256": hashlib.sha256(mic.astype("<f4").tobytes()).hexdigest(),
        }
        results[key] = measurements
        if score["correlation"] < row.get("minCorrelation", -1):
            raise ValueError(f"{key}: waveform correlation fell to {score['correlation']:.3f}")
        if score["relativeStftError"] > row.get("maxStftError", np.inf):
            raise ValueError(f"{key}: spectrogram error rose to {score['relativeStftError']:.3f}")
        extra = ""
        if stages is not None:
            measurements["controls"], extra = chant_controls(dest, key, row, manifest.parent, stages, reference)
            if (
                "minReservedCorrelation" in row
                and measurements["controls"]["reservedWord"]["correlation"] < row["minReservedCorrelation"]
            ):
                raise ValueError(f"{key}: reserved-word waveform regression")
        if "constantBpm" in row:
            fixed = render_voice(mic, row["notes"], [(0, seconds, key)], bpm=row["constantBpm"]).mean(axis=1)
            fixed_score, _ = compare_waveforms(reference, fixed, row["fitSeconds"])
            measurements["constantTempo"] = fixed_score
            extra += f"<p>At a constant {row['constantBpm']:.2f} BPM, correlation is {fixed_score['correlation']:.2f}.</p>"
        if "baseline" in row:
            prior = decode(manifest.parent / row["baseline"])
            before, _ = compare_waveforms(reference, prior, row["fitSeconds"])
            measurements["before"] = before
            extra += (
                f"<p>The previous desk scored {before['correlation']:.2f} on the same AI take and score.</p>"
            )
        if "context" in row:
            info = row["context"]
            src = manifest.parent / info["file"]
            name = key + "-context" + src.suffix
            shutil.copyfile(src, dest / name)
            extra += (
                f'<label>{escape(info["label"])}<audio controls preload="none" '
                f'src="{escape(name, quote=True)}"></audio></label>'
            )
        level = 0.82 / max(np.max(abs(reference)), np.max(abs(aligned)), 1e-8)
        pcm16(dest / f"{key}-reference.wav", reference, level)
        pcm16(dest / f"{key}-desk.wav", aligned, level)
        pcm16(dest / f"{key}-dry.wav", mic, 0.82 / max(np.max(abs(mic)), 1e-8))
        cutoff = min(len(reference), round(row.get("auditionEnd", seconds) * RATE))
        slices = [wave[:cutoff].copy() for wave in (reference, aligned)]
        if cutoff < len(reference):
            ramp = min(RATE // 60, cutoff)
            for clip in slices:
                clip[-ramp:] *= np.linspace(1, 0, ramp)
        pair = np.concatenate((slices[0], np.zeros(RATE // 3), slices[1]))
        pcm16(dest / f"{key}-pair.wav", pair, level)
        when = waveform_picture(dest / f"{key}-wave.png", reference, aligned, score["scoreStartSeconds"])
        extra += (
            f'<figure><img src="{key}-wave.png" alt="Record waveform above desk waveform">'
            f"<figcaption>20 ms at {when:.3f} s, on the same scale. Record above, desk below.</figcaption></figure>"
        )
        players = "".join(
            f'<label>{title}<audio controls preload="none" src="{key}-{suffix}.wav"></audio></label>'
            for suffix, title in [
                ("pair", "Record, then desk"),
                ("dry", "Timed and EQ’d AI voice into the desk" if stages else "AI voice before the effect"),
                ("reference", "Record alone"),
                ("desk", "Desk alone"),
            ]
        )
        sections.append(
            f'<section id="{key}"><h2>{escape(row["title"])}</h2>{players}<p>{escape(row["passage"])}</p>'
            f"<p>Sample correlation <b>{score['correlation']:.2f}</b> · residual SNR "
            f"{score['residualSnrDb']:.1f} dB · relative STFT error {score['relativeStftError']:.2f}. "
            f"Scored {score['scoreStartSeconds']:.2f}–{score['scoreEndSeconds']:.2f} s.</p>{extra}</section>"
        )
    (dest / "measurements.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    (dest / "index.html").write_text(
        """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Voice reconstruction</title>
<style>body{background:#faf9f5;color:#202827;font:17px/1.45 system-ui;margin:1.2rem auto;padding:0 1rem;max-width:40rem}
section{border-top:1px solid #999;padding:0 0 1rem}label{display:block;margin:.7rem 0}audio{display:block;width:100%}
figure{margin:1em 0}img{width:100%;height:auto}figcaption{font-size:.9em}h2{margin-bottom:0}a{color:#00565c}</style><h1>Voice reconstruction</h1>
<p>Each pair plays the record first, then the desk. One positive gain and one fixed delay are set on the
opening and kept for the remaining samples. A correlation of 1 means the waveform shapes line up perfectly.
Higher residual SNR and lower spectrogram error are better. Audio is lossless mono.</p>"""
        + "".join(sections)
        + '<p>The dry voices use <a href="https://huggingface.co/rhasspy/piper-voices/blob/b9110752e0ab85cfcf6fc4606b9a08df4c5c1c25/en/en_US/libritts_r/medium/MODEL_CARD">Piper LibriTTS-R medium</a>. '
        '<a href="measurements.json">Measurements</a></p>'
        '<script>document.addEventListener("play",e=>{for(const a of document.querySelectorAll("audio"))'
        "if(a!==e.target)a.pause()},true)</script></html>"
    )
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    for name, result in review(args.manifest, args.model, args.output).items():
        score = result["waveform"]
        print(f"{name}: r={score['correlation']:.3f}, residual SNR {score['residualSnrDb']:.2f} dB")
