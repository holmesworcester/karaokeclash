"""Measure short artist references and level-match auditions rendered by the live mic callback."""

import argparse
import json
import shutil
import subprocess
from html import escape
from pathlib import Path

import numpy as np
from scipy import signal
from song_voice_presets import SOUNDS, SOURCES
from song_voice_render import RATE, render_voice


def decode(path, channels=1):
    raw = subprocess.check_output(
        ["ffmpeg", "-v", "error", "-i", str(path), "-ac", str(channels), "-ar", str(RATE), "-f", "f32le", "-"]
    )
    pcm = np.frombuffer(raw, "<f4")
    return pcm if channels == 1 else pcm.reshape(-1, channels)


def recorded_voice(path):
    rate = int(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
        "stream=sample_rate", "-of", "csv=p=0", str(path),
    ]))
    if rate < 44100:
        raise ValueError(f"{path.name}: recorded voice is only {rate} Hz")
    return decode(path)


def describe(pcm):
    # Compare the broad vowel envelope on a pitch-independent log-frequency grid.
    hz, _t, z = signal.stft(pcm, RATE, nperseg=2048, noverlap=1808, boundary=None, padded=False)
    power = abs(z) ** 2
    amplitude = np.sqrt(power.sum(axis=0))
    active = amplitude > 0.06 * np.max(amplitude)
    if np.sum(active) < 8:
        raise ValueError("Reference or microphone return is too quiet to measure")
    power = power[:, active]
    centroid = (hz[:, None] * power).sum(axis=0) / (power.sum(axis=0) + 1e-14)
    speech_power = power[(hz >= 800) & (hz < 3200)].sum()
    low_power = power[(hz >= 100) & (hz < 500)].sum()
    presence_db = 10 * np.log10((speech_power + 1e-14) / (low_power + 1e-14))
    ess = power[(hz >= 4000) & (hz < 9000)].sum(axis=0) / (power.sum(axis=0) + 1e-14)
    edges = 150 * 2 ** (np.arange(32) / 6)
    # Sum, rather than average, the energy in each sixth-octave band.
    bins = np.clip(np.searchsorted(edges, hz, side="right") - 1, 0, len(edges) - 2)
    inside = (hz >= edges[0]) & (hz < edges[-1])
    spectrum = np.bincount(bins[inside], weights=power[inside].mean(axis=1), minlength=len(edges) - 1)
    spectrum_db = 10 * np.log10(np.maximum(spectrum / spectrum.max(), 1e-9))
    smooth = np.convolve(np.pad(spectrum_db, 1, mode="edge"), [0.25, 0.5, 0.25], mode="valid")
    peaks = signal.find_peaks(smooth, prominence=2)[0]
    widths = signal.peak_widths(smooth, peaks)[0] / 6 if len(peaks) else []
    # 5-ms RMS windows, local syllable peaks and 20–80% crossings above each valley.
    chunk = RATE // 200
    env = np.sqrt(np.mean(pcm[: len(pcm) // chunk * chunk].reshape(-1, chunk) ** 2, axis=1))
    peaks, info = signal.find_peaks(env, prominence=0.12 * env.max(), distance=12, wlen=101)
    rise, fall = [], []
    for peak, left, right in zip(peaks, info["left_bases"], info["right_bases"]):
        for segment, times in [(env[left : peak + 1], rise), (env[peak : right + 1][::-1], fall)]:
            low, high = segment[0] + (segment[-1] - segment[0]) * np.array([0.2, 0.8])
            if high > low:
                # Use the last crossing before the local peak for a nonmonotonic edge.
                times.append(5 * (np.where(segment < high)[0][-1] - np.where(segment < low)[0][-1]))
    return {
        "speechPresenceDb": round(float(presence_db), 1),
        "centroidHz": round(float(np.median(centroid))),
        "sibilanceDb": round(float(10 * np.log10(np.percentile(ess, 90) + 1e-12)), 1),
        "envelopeWidthOctaves": round(float(np.median(widths)), 2) if len(widths) else None,
        "riseMs": float(np.median(rise)) if rise else None,
        "fallMs": float(np.median(fall)) if fall else None,
        "edgeCount": len(rise),
        "spectrumDb": np.round(spectrum_db, 1).tolist(),
    }



def describe_pulse(pcm, bpm):
    # Locate peaks in the actual return. The tempo only sets a minimum spacing
    # so that ripples on the body of one vowel cannot count as two beats.
    hop = RATE // 1000
    frames = pcm[:len(pcm) // hop * hop].reshape(-1, hop)
    env = np.sqrt(np.convolve(np.mean(frames ** 2, axis=1), np.ones(9) / 9, mode="same"))
    peaks, _ = signal.find_peaks(env, height=.2 * env.max(), prominence=.15 * env.max(),
                                 distance=max(1, round(.65 * 60000 / bpm)))
    peaks = peaks[(peaks > 100) & (peaks < len(env) - 100)]
    if len(peaks) < 3:
        raise ValueError("Too few distinct ha pulses to measure")
    widths = signal.peak_widths(env, peaks, rel_height=.5)[0]
    core = np.stack([pcm[(k-30)*hop:(k+30)*hop] for k in peaks])
    hz, energy = signal.periodogram(core, RATE, window="hann", nfft=16384)
    voiced = (hz >= 110) & (hz <= 400)
    return {
        "periodMs": round(float(np.polyfit(np.arange(len(peaks)), peaks, 1)[0]), 1),
        "widthMs": round(float(np.median(widths)), 1),
        "pitchHz": round(float(hz[voiced][np.argmax(energy[:, voiced].mean(axis=0))]), 1),
    }

def write_pcm24(path, pcm):
    """Write packed PCM directly from the floating-point render."""
    import wave
    channels = 1 if pcm.ndim == 1 else pcm.shape[1]
    if not np.isfinite(pcm).all() or np.max(abs(pcm)) > 1:
        raise ValueError("PCM export would clip")
    samples = np.minimum(np.rint(pcm.astype(float) * 8388608), 8388607).astype("<i4").reshape(-1)
    with wave.open(str(path), "wb") as out:
        out.setparams((channels, 3, RATE, 0, "NONE", ""))
        out.writeframes(samples.view("u1").reshape(-1, 4)[:, :3].tobytes())


def encode(path, pcm):
    if pcm.ndim == 1:
        pcm = pcm[:, None]
    raw = pcm.astype("<f4").tobytes()
    ff = [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-f",
        "f32le",
        "-ar",
        str(RATE),
        "-ac",
        str(pcm.shape[1]),
        "-i",
        "pipe:",
    ]
    # Use BS.1770 programme loudness. A common target avoids rewarding the louder take.
    report = subprocess.run(
        ff + ["-af", "loudnorm=print_format=json", "-f", "null", "-"],
        input=raw,
        capture_output=True,
        check=True,
    ).stderr.decode()
    loudness = float(json.JSONDecoder().raw_decode(report[report.rfind("{") :])[0]["input_i"])
    gain = min(10 ** ((-27 - loudness) / 20), 0.95 / np.max(abs(pcm)))
    write_pcm24(path, pcm * gain)
    check = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(path),
         "-af", "loudnorm=print_format=json", "-f", "null", "-"],
        check=True,
        capture_output=True,
    ).stderr.decode()
    return float(json.JSONDecoder().raw_decode(check[check.rfind("{") :])[0]["input_i"])


def listening_checks(clips, row):
    """Compare level relationships at the same words on the shared 48 kHz clock."""
    readings = []
    for check in row.get("balanceChecks", []):
        def level(pcm, window, band):
            if band:
                sos = signal.butter(3, band, fs=RATE, btype="bandpass", output="sos")
            else:
                # BS.1770 K-weighting at 48 kHz for short word-to-word comparisons.
                sos = [[1.53512486, -2.69169619, 1.19839281, 1, -1.69065929, .73248077],
                       [1, -2, 1, 1, -1.99004745, .99007225]]
            lo, hi = np.rint(np.array(window) * RATE).astype(int)
            if not 0 <= lo < hi <= len(pcm):
                raise ValueError("Listening window is outside the exported WAV")
            segment = signal.sosfilt(sos, pcm)[lo:hi]
            return 10 * np.log10(max(1e-15, np.mean(segment ** 2)))
        window = check["window"]
        values = [level(pcm, window, check.get("bandHz"))
                  - level(pcm, check.get("relativeWindow", window), check.get("relativeBandHz"))
                  for pcm in clips]
        readings.append((check, values, "dB"))
    if check := row.get("modulationCheck"):
        lo, hi = np.rint(np.asarray(check["window"]) * RATE).astype(int)
        values = []
        for pcm in clips:
            band = signal.sosfilt(signal.butter(3, [1000, 4000], fs=RATE, btype="bandpass", output="sos"),
                                  pcm[lo:hi])
            hop = RATE // 200
            envelope = np.sqrt(np.mean(band[:len(band)//hop*hop].reshape(-1, hop)**2, axis=1))
            hz, power = signal.welch(envelope, 200, nperseg=64)
            fast = power[(hz >= 18) & (hz <= 75)].sum() * (hz[1]-hz[0])
            values.append(100 * np.sqrt(fast) / max(1e-12, envelope.mean()))
        readings.append((check, values, "%"))
    if check := row.get("fixedPitchCheck"):
        values = []
        for pcm in clips:
            hz, power = signal.welch(pcm, RATE, nperseg=8192, nfft=32768)
            mid = (hz >= 400) & (hz <= 2200)
            partial = hz / check["frequencyHz"]
            locked = abs(partial - np.rint(partial)) < .14
            values.append(100 * power[mid & locked].sum() / max(1e-15, power[mid].sum()))
        readings.append((check, values, "%"))
    result = []
    for check, (a, b), unit in readings:
        if abs(b - a) > check["tolerance"]:
            raise ValueError(f"{check['label']}: reference {a:.1f}, desk {b:.1f} {unit}")
        result.append(dict(label=check["label"], reference=round(float(a), 1), desk=round(float(b), 1), unit=unit))
    return result


def player(file, label):
    name = escape(file, quote=True)
    title = escape(label, quote=True)
    download = (f'<a href="{name}" download aria-label="Download {title} WAV">Download WAV</a>'
                if file.endswith(".wav") else "")
    return (f'<div class="take"><strong>{title}</strong>'
            f'<audio id="{escape(Path(file).stem)}" aria-label="{title}" controls preload="none" src="{name}"></audio>'
            f'{download}</div>')


def finish_phrase(pcm, cutoff):
    clip = pcm[:cutoff].copy()
    ramp = np.linspace(1, 0, min(cutoff, RATE // 60), dtype="f4")
    clip[-len(ramp):] *= ramp[:, None] if clip.ndim == 2 else ramp
    return clip


def review(manifest, out, *, require_matched=False, assets=None):
    assets = Path(assets) if assets is not None else manifest.parent
    recipes = Path(__file__).parent / "fixtures/song-voice"
    data = json.loads(manifest.read_text())
    if require_matched:
        missing = [key for key in SOUNDS if key != "desk-clear" and not data.get(key, {}).get("matchedPhrase")]
        if missing:
            raise ValueError("Missing matched performances: " + ", ".join(missing))
    out.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(Path(__file__).with_name("song_voice_compare.js"), out / "compare.js")
    results = {}
    sections = []
    for key, sound in SOUNDS.items():
        if key == "desk-clear":
            continue
        row = data[key]
        stock = None
        live_error = None
        phrase = row.get("matchedPhrase")
        if phrase:
            from song_voice_phrase import measure_phrase, render_phrase
            from song_voice_regenerate import SpeechMic

            phrase = json.loads((recipes / phrase).read_text())
            if row.get("extraPitchChecks"):
                phrase["pitchChecks"] = [*phrase["pitchChecks"], *row["extraPitchChecks"]]
            if require_matched and not (phrase["pitchChecks"] and phrase["attackChecks"]):
                raise ValueError(f"{key}: missing pitch or timing checks")
            voice = None if row.get("recordedMic") else SpeechMic(assets / row["speechModel"])
            stems = []
            audition_end = None
            if performance := row.get("performanceScore"):
                score_file = (recipes / performance["recipe"] if "recipe" in performance
                              else assets / performance["manifest"])
                scores = json.loads(score_file.read_text())
                score = scores[performance["key"]]
                notes = score["notes"]
                dry = recorded_voice(assets / row["recordedMic"]) if row.get("recordedMic") else voice.perform(score)
                seconds = score["seconds"]
                audition_end = score.get("auditionEnd")
                if "micLevel" in score and not row.get("recordedMic"):
                    times, levels = np.asarray(score["micLevel"]).T
                    dry = dry * np.interp(np.arange(len(dry)) / RATE, times, levels)
                transpose = row.get("carrierTranspose", 0)
                keys = [[a, b, n + transpose] for a, b, n in notes] if transpose else notes
                delay = row.get("alignSamples", 0)
                extra = max(0, delay)
                # Drain delayed effects (including the loop) before trimming the playback file.
                input_mic = np.pad(dry, (0, extra)) if extra else dry
                carrier = score.get("carrier") if performance.get("fittedCarrier") else None
                def perform(partials, live_preset=None):
                    rendered = render_voice(input_mic, keys, [(0, seconds + extra / RATE, key)], bpm=score["bpm"],
                                            tempo_changes=score.get("tempoChanges", []), carrier=partials, live_preset=live_preset)
                    return np.pad(rendered[extra:], ((max(0, -delay), 0), (0, 0)))[:len(dry)] if delay else rendered

                wet = perform(carrier)
                if carrier or key == "fragments-of-time":
                    stock = perform(None, live_preset=key)
                    live_error = float(np.max(np.abs(stock - wet)))
                    if live_error > .0001:
                        raise ValueError(f"{key}: live mic differs from the audition by {live_error:.6f} peak")
            else:
                notes = phrase["notes"]
                seconds = phrase["seconds"]
                takes = None
                if row.get("recordedMic"):
                    takes = (recorded_voice(assets / row["recordedMic"]), recorded_voice(assets / row["recordedPulse"]))
                dry, wet, lead, pulse = render_phrase(voice, phrase, key, takes=takes)
                stems = [("lead", "Vocoded lead alone", lead), ("pulse", "Middle-C ha loop alone", pulse)]
        else:
            notes = row["notes"]
            dry = decode(assets / row["mic"])
        ref = decode(assets / row["reference"])
        if phrase and not len(wet) == len(ref) == len(dry) == round(seconds * RATE):
            raise ValueError("Matched audio must cover the same excerpt")
        if phrase and audition_end is not None:
            cutoff = round(audition_end * RATE)
            if not 0 < cutoff <= len(dry):
                raise ValueError("Audition end must fall inside the matched performance")
            # Finish on the last complete word. All clips use the same clock and fade.
            dry, wet, ref = (finish_phrase(pcm, cutoff) for pcm in (dry, wet, ref))
            if stock is not None:
                stock = finish_phrase(stock, cutoff)
        duration = min(len(dry), len(ref)) / RATE
        dry, ref = dry[: round(duration * RATE)], ref[: round(duration * RATE)]
        if duration < 2:
            raise ValueError(f"{key}: too little reference audio")
        if not phrase:
            wet = render_voice(dry, notes, [(0, duration, key)], bpm=row.get("bpm", 120))
        mid = wet.mean(axis=1)
        if not np.isfinite(wet).all() or np.std(mid) < 0.001:
            raise ValueError(f"{key}: the mic return is missing")
        a, b = describe(ref), describe(mid)
        pulse_rows = []
        if "pulseTolerance" in row:
            for values, pcm in [(a, ref), (b, mid)]:
                values.update(describe_pulse(pcm, row["bpm"]))
            pulse_rows = [("periodMs", "ms", "Pulse spacing"), ("widthMs", "ms", "Pulse width at half level"),
                          ("pitchHz", "Hz", "Pulse pitch")]
            for field, allowed in row["pulseTolerance"].items():
                if abs(a[field] - b[field]) > allowed:
                    raise ValueError(f"{key}: {field} differs from the opening pulse by more than {allowed}")
        if "maxSibilanceErrorDb" in row:
            sibilance_error = abs(a["sibilanceDb"] - b["sibilanceDb"])
            if sibilance_error > row["maxSibilanceErrorDb"]:
                raise ValueError(f"{key}: sibilance differs from the reference by {sibilance_error:.1f} dB")
        if "maxPresenceErrorDb" in row:
            presence_error = abs(a["speechPresenceDb"] - b["speechPresenceDb"])
            if presence_error > row["maxPresenceErrorDb"]:
                raise ValueError(f"{key}: speech-band balance differs from the reference by {presence_error:.1f} dB")
        error = np.mean(abs(np.maximum(a["spectrumDb"], -45) - np.maximum(b["spectrumDb"], -45)))
        stereo_ref = decode(assets / row["reference"], channels=2)[:len(ref)]
        if phrase and audition_end is not None:
            stereo_ref = finish_phrase(stereo_ref, len(ref))
        levels = {
            label: encode(out / f"{key}-{label}.wav", clip)
            for label, clip in [("reference", stereo_ref), ("desk", wet), ("mic", dry)]
        }
        context_html = ""
        original_label = "Original"
        if context := row.get("context"):
            clip = decode(assets / context["audio"], channels=2)
            cue = float(context["cueSeconds"])
            if not 0 <= cue < len(clip) / RATE:
                raise ValueError(f"{key}: solo cue outside the context recording")
            cue_label = escape(context.get("cueLabel", "Play from the solo"))
            original_label = "Original · " + context.get("focusLabel", "Solo focus · estimated from the mix")
            levels["context"] = encode(out / f"{key}-context.wav", clip)
            context_html = (
                f"<p>{escape(context['caption'])}</p>"
                + player(key + "-context.wav", "Original in the song · stereo")
                + f'<button type="button" aria-controls="{key}-context" data-cue="{cue}">{cue_label}</button>'
            )
            if context.get("sourceUrl"):
                context_html += f' <a href="{escape(context["sourceUrl"])}">Full song at this passage</a>'
        stock_html = ""
        if stock is not None:
            levels["stock"] = encode(out / f"{key}-stock.wav", stock)
            stock_html = player(key + "-stock.wav", "Live mic preset on the same voice and notes")
        previous_html = ""
        if "previousRender" in row:
            previous = decode(assets / row["previousRender"], channels=2)
            if len(previous) != len(dry):
                raise ValueError(f"{key}: previous render must cover the same phrase")
            levels["previous"] = encode(out / f"{key}-previous.wav", previous)
            previous_html = player(key + "-previous.wav", row.get("previousLabel", "Previous preset · same mic and notes"))
        results[key] = {
            "reference": a,
            "desk": b,
            "spectrumErrorDb": round(float(error), 2),
            "outputLUFS": levels,
            "referencePassage": row["passage"],
            "mic": row.get("recordedMic") or row.get("mic", "Independent synthesized performance"),
            "notes": notes,
            **{k: row[k] for k in ("recordedMic", "recordedPulse", "micSource", "micCredit", "micSourceUrl", "context", "previousRender") if k in row},
        }
        if live_error is not None:
            results[key]["liveMicPeakDifference"] = live_error
        matched_html = ""
        if phrase:
            # Preserve both stereo fields on one clock, before any lossy encoding.
            clips = [decode(out / f"{key}-{label}.wav", channels=2) for label in ("reference", "desk")]
            if len(clips[0]) != len(clips[1]):
                raise ValueError("Listening files have different lengths")
            mono = [clip.mean(axis=1) for clip in clips]
            measured = measure_phrase(*mono, phrase)
            measured["balance"] = listening_checks(mono, row)
            results[key]["matchedPhrase"] = measured
            matched_html = f"<p>{escape(phrase['listeningCue'])}</p>"
            summary = "Hear each desk part and check the pitches" if stems else "Measured pitches and levels"
            matched_html += f"<details><summary>{summary}</summary>"
            for name, label, stem in stems:
                encode(out / f"{key}-{name}.wav", stem)
                matched_html += player(f"{key}-{name}.wav", label)
            matched_html += "<table><tr><th>Measured feature</th><th>Original</th><th>Desk</th></tr>"
            for item in measured["pitches"]:
                matched_html += (f"<tr><th>{escape(item['label'])}</th><td>{item['referenceHz']:.1f} Hz</td>"
                                 f"<td>{item['deskHz']:.1f} Hz</td></tr>")
            for check in measured["balance"]:
                matched_html += (f"<tr><th>{escape(check['label'])}</th><td>{check['reference']:.1f} {check['unit']}</td>"
                                 f"<td>{check['desk']:.1f} {check['unit']}</td></tr>")
            matched_html += "</table>"
            if row.get("performanceScore", {}).get("fittedCarrier"):
                from song_voice_regenerate import compare_waveforms
                metrics, _ = compare_waveforms(*(clip.mean(axis=1) for clip in clips), fit_seconds=1.2)
                results[key]["waveform"] = metrics
                matched_html += (
                    f"<p>Waveform correlation {metrics['correlation']:.2f} from "
                    f"{metrics['scoreStartSeconds']:.2f} to {metrics['scoreEndSeconds']:.2f} seconds. "
                    "Gain and delay are set on the opening 1.2 seconds. "
                    "The synth harmonics were fitted to this excerpt.</p>"
                )
            if measured["attacks"]:
                worst = max(abs(v["differenceMs"]) for v in measured["attacks"])
                matched_html += f"<p>The checked entrances differ by up to {worst} ms.</p>"
            matched_html += "</details>"
        if max(levels.values()) - min(levels.values()) > 1:
            raise ValueError(f"{key}: review levels differ by more than 1 LU ({levels})")
        table = ""
        for name, unit, title in pulse_rows + [
            ("speechPresenceDb", "dB", "Speech-band balance"),
            ("centroidHz", "Hz", "Spectral centroid"),
            ("envelopeWidthOctaves", "oct", "Spectral peak width"),
            ("sibilanceDb", "dB", "Sibilant energy"),
            ("riseMs", "ms", "Attack"),
            ("fallMs", "ms", "Release"),
        ]:

            def fmt(v, unit=unit):
                return "—" if v is None else f"{v:g} {unit}"

            table += f"<tr><th>{title}</th><td>{fmt(a[name])}</td><td>{fmt(b[name])}</td></tr>"
        credit = f' <a href="{SOURCES[key]}">Recording notes</a>' if key in SOURCES else ""
        mic_source = f"<p>{escape(row['micSource'])}</p>" if row.get("micSource") else ""
        mic_credit = escape(row.get("micCredit", ""))
        for attribution in row.get("credits", []):
            mic_credit += f' <a href="{escape(attribution["url"])}">{escape(attribution["label"])}</a>.'
        if row.get("micSourceUrl"):
            mic_credit += f' <a href="{escape(row["micSourceUrl"])}">Source recording</a>'
        sections.append(
            f'<section id="{key}"><h2>{escape(sound.label)}</h2><p>{escape(sound.source)} · {escape(sound.engine)}.{credit}</p>'
            + '<div class="comparison"><div class="takes">'
            + player(key + "-reference.wav", original_label)
            + player(key + "-desk.wav", "Desk · fitted carrier" if stock is not None else "Desk")
            + '</div><button type="button" data-switch hidden>Switch at current time</button></div>'
            + context_html
            + mic_source
            + player(key + "-mic.wav", "Dry voice")
            + stock_html
            + previous_html
            + matched_html
            + f"<details><summary>Sources and measurements</summary><p>{escape(row['passage'])}</p>"
            + (f"<p>{mic_credit}</p>" if mic_credit else "")
            + f"<table><tr><th></th><th>Reference</th><th>Desk</th></tr>{table}</table><p>Mean spectrum difference {error:.1f} dB.</p></details></section>"
        )
        (out / "measurements.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    choices = "".join(f'<option value="{key}">{escape(SOUNDS[key].label)}</option>' for key in results)
    (out / "index.html").write_text(
        """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Song voice presets · listening room</title><style>body{max-width:44rem;margin:2rem auto;padding:0 1rem;background:#f6f2e9;color:#24251f;font:17px/1.5 system-ui}
h1,h2{line-height:1.2}section{border-top:1px solid #918e84;padding:1rem 0}.takes{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,17rem),1fr));gap:.5rem 1rem}.take{min-width:0;margin:.6rem 0}audio{display:block;width:100%;margin:.15rem 0 .6rem}
button{font:inherit;padding:.3rem .6rem;cursor:pointer}summary{cursor:pointer}table{width:100%;text-align:left;font-variant-numeric:tabular-nums}td,th{padding:.25rem}a{color:#005744}</style>
<h1>Song voice presets</h1><p>Original and Desk each have their own 24-bit, 48 kHz WAV. Play or download either take.</p>
<details><summary>How to read the measurements</summary><p>Speech-band balance compares energy from 800 Hz–3.2 kHz with 100–500 Hz on active frames. Sibilance is the upper tenth of active frames by 4–9 kHz energy share.
Spectral peak width is the median half-prominence width of broad peaks on a sixth-octave grid. It measures audible spectral definition.
For the held “seek,” fast level variation measures 18–75 Hz fluctuations in the 1–4 kHz vowel band as a percentage of its mean level.
The number of hardware filters cannot be recovered from a recording. Attack and release are median 20–80% syllable edges, in 5 ms frames.
A dash means there was no measurable peak or edge. The spectrum difference averages peak-normalized band levels above a −45 dB floor.</p>
<a href="measurements.json">Full measurements</a></details>"""
        + '<label>Choose an example <select id="voice-example"><option value="">Select…</option>'
        + choices + '</select></label>' + "".join(sections)
        + '<script src="compare.js"></script></html>'
    )
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--require-matched", action="store_true")
    p.add_argument("--assets", type=Path)
    args = p.parse_args()
    review(args.manifest, args.output, require_matched=args.require_matched, assets=args.assets)
