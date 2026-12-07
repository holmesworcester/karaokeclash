"""Compare the desk's sung alto with the independent Choral Singing Dataset F0 tracks."""

from pathlib import Path
import hashlib
import json
import struct
import subprocess
import tempfile
import zlib

from scipy.io import wavfile
from test_backing_harmonies import RATE, mic_render, np, pitch
from backing_harmonies import recording_lines
from import_queue import save

# ZIP local-header offsets and compressed lengths for the versioned Zenodo archive.
# Only request the four members we actually use. Confirm the decompressed bytes.
FILES = {
    "soprano_1.wav": (
        423964075,
        37002494,
        "0c1092519c03455c01de9ceb8d67a9a489c3e1382ec54466b981ad5abe7881f2",
    ),
    "soprano_1.f0": (
        460966688,
        352998,
        "ea52eabbb0bf774e2620bbdcbae1b0139f439bc04a4fc76c39a403763a930f02",
    ),
    "alto_1.wav": (
        498821815,
        28484234,
        "c9ddbcefc56a2f860bad01f67756f56c8538a2ae33a6fb99b1bddafd9bf68eec",
    ),
    "alto_1.f0": (527306165, 355759, "57c0e5ae2920dd3505bc8c65c6c7c6edbacc7d61012f00d0bc7eccf51d088d24"),
}


def provision(root, archive, files, prefix=""):
    root.mkdir(parents=True, exist_ok=True)
    for suffix, (offset, length, sha) in files.items():
        name = prefix + suffix
        path = root / name
        if path.is_file():
            with path.open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() == sha:
                    continue
        url = f"{archive}?part={name}"
        raw = subprocess.check_output(
            [
                "curl",
                "-fsSL",
                "--retry",
                "3",
                "--max-time",
                "180",
                "--max-filesize",
                str(length + 513),
                "--range",
                f"{offset}-{offset + length + 512}",
                url,
            ]
        )
        if raw[:4] != b"PK\x03\x04":
            raise ValueError(f"Unexpected archive member for {name}")
        filename, extra = struct.unpack_from("<HH", raw, 26)
        start = 30 + filename + extra
        data = zlib.decompress(raw[start : start + length], -15)
        if hashlib.sha256(data).hexdigest() != sha:
            raise ValueError(f"Incorrect reference recording or annotation for {name}")
        with tempfile.NamedTemporaryFile(dir=root, delete=False) as f:
            f.write(data)
        Path(f.name).replace(path)


def main():
    root = Path("build/choir-reference")
    out = Path("build/evidence/live-harmonies")
    out.mkdir(parents=True, exist_ok=True)
    provision(root, "https://zenodo.org/records/2649950/files/ChoralSingingDataset.zip", FILES, "CSD_LI_")
    # Locus iste, opening homophonic phrase. Both artists sing the same text.
    # The source F0 tracks never enter the importer or the audio engine.
    start, duration = 5.0, 9.0
    refs, samples = {}, {}
    for voice in ("soprano", "alto"):
        path = root / ("CSD_LI_" + voice + "_1.wav")
        pcm = subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-ss",
                str(start),
                "-i",
                path,
                "-t",
                str(duration),
                "-ar",
                str(RATE),
                "-ac",
                "1",
                "-f",
                "f32le",
                "-",
            ]
        )
        samples[voice] = np.frombuffer(pcm, "<f4")
        wavfile.write(out / (voice + ".wav"), RATE, samples[voice])
        refs[voice] = np.loadtxt(path.with_suffix(".f0"))
    parts = {
        "soprano": dict(role="lead-vocal", audio="soprano.wav"),
        "alto": dict(role="lead-harmony", follows="soprano", audio="alto.wav"),
    }
    chart = recording_lines(dict(parts=parts), out, duration)["soprano"]
    mic = samples["soprano"]
    dry = mic_render(mic, chart, tune=False, harmonize=False)
    tuned = mic_render(mic, chart, harmonize=False)
    together = mic_render(mic, chart)
    wet = together - tuned
    for label, y in (
        ("before", dry),
        ("after", together),
        ("generated-alto", wet),
        ("natural-lead", tuned),
        ("hard-lead", mic_render(mic, chart, ms=0, harmonize=False)),
    ):
        wavfile.write(out / ("choir-" + label + ".wav"), RATE, y)
    evidence = []
    for center in np.arange(0.12, duration - 0.12, 0.05):
        expected = {}
        for voice, ref in refs.items():
            x = ref[np.abs(ref[:, 0] - start - center) < 0.045, 1]
            if len(x) and x.min() > 60:
                notes = 69 + 12 * np.log2(x / 440)
                if np.ptp(notes) <= 0.65:
                    expected[voice] = round(float(np.median(notes)))
        if len(expected) != 2:
            continue
        target = expected["alto"]
        interval = next((chord[0] for a, b, chord in chart if a <= center * 1000 < b), None)
        window = wet[round((center - 0.035) * RATE) : round((center + 0.035) * RATE)]
        measured = float(pitch(window)) if window.std() > 0.001 else None
        evidence.append(
            dict(
                ms=round(center * 1000),
                target=target,
                measured=measured,
                extracted=interval,
                expectedInterval=target - expected["soprano"],
            )
        )
    matched = sum(
        x["measured"] is not None and abs(x["measured"] - x["target"]) < 0.55 for x in evidence
    )
    extracted = sum(x["extracted"] == x["expectedInterval"] for x in evidence)
    report = dict(points=len(evidence), matchedPitch=matched, matchedInterval=extracted, frames=evidence)
    save(out / "choir-pitch.json", report)
    print(
        f"Choir recording, {extracted}/{len(evidence)} intervals and {matched}/{len(evidence)} rendered pitches"
    )
    if len(evidence) < 95 or matched / len(evidence) < 0.90 or extracted / len(evidence) < 0.93:
        raise AssertionError(json.dumps(report))


if __name__ == "__main__":
    main()
