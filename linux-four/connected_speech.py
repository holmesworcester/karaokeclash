"""Retime a whole line before Kokoro's waveform generator, preserving joins and speech inflection."""

from functools import lru_cache
import json
from pathlib import Path
import tempfile

import numpy as np

# The model pinned by install-speech-model supplies two 12.5 ms frames per duration tick.
CONTOUR = "/If_output_0"
CONTENT = "/decoder/decode.3/Div_output_0"
STYLE = "/Slice_2_output_0"
FRAME = 300  # samples at 24 kHz


def prepare(directory):
    """Export the two CPU graphs once. Production playback never imports ONNX."""
    import onnx
    from onnx import helper, TensorProto
    model = onnx.load(directory / "model.onnx")
    graph = model.graph
    split = next(i for i, node in enumerate(graph.node) if node.name.startswith("/decoder/generator/"))
    signals = [helper.make_tensor_value_info(name, TensorProto.FLOAT, shape)
               for name, shape in [(CONTOUR, [1, None]), (CONTENT, [1, None, None]), (STYLE, [1, None])]]
    # Some constant weights in the generator are shared with earlier layers.
    needed = {key for node in graph.node[split:] for key in node.input} - {s.name for s in signals}
    shared = []
    for node in reversed(graph.node[:split]):
        if needed.intersection(node.output):
            shared.append(node)
            needed.update(node.input)

    def save(name, nodes, inputs, outputs):
        used = {key for node in nodes for key in node.input}
        part = helper.make_graph(nodes, name, inputs, outputs,
                                 initializer=[w for w in graph.initializer if w.name in used])
        bundle = helper.make_model(part, opset_imports=model.opset_import, ir_version=model.ir_version)
        bundle.metadata_props.extend(model.metadata_props)
        onnx.save(bundle, Path(stage) / name)

    with tempfile.TemporaryDirectory(dir=directory) as stage:
        save("reader.onnx", graph.node, graph.input, [*graph.output, *signals])
        save("synth.onnx", [*reversed(shared), *graph.node[split:]], signals, [graph.output[0]])
        for name in ("reader.onnx", "synth.onnx"):
            (Path(stage) / name).replace(directory / name)


def timeline(groups, spans, lengths, waveform, contour):
    """Map the written clock onto speech frames. Give holds to strong voiced sounds."""
    from scipy.ndimage import gaussian_filter1d as smooth
    power = smooth(waveform.reshape(-1, FRAME).std(axis=1), .8)
    voiced = smooth(np.clip((contour.ravel()-55)/55, 0, 1)*power, 1)
    active = np.flatnonzero(power > .003)
    if not len(active) or active[-1] - active[0] < 2*len(groups):
        raise ValueError("Speech too short for the cue boundaries")
    lo, hi = max(0, active[0]-1), min(len(power)-1, active[-1]+1)
    # Token timestamps lead into and out of the phoneme. Look for a nearby
    # quiet frame for each join instead of slicing in the middle of a sound.
    edges = 2*np.r_[0, lengths.cumsum()] - 7
    boundaries = [lo]
    j = 1
    for i, group in enumerate(groups[:-1]):
        j += len(group) + 1
        at = (edges[j]+edges[j-1])/2
        left, right = boundaries[-1]+2, hi-2*(len(groups)-i-1)
        center = np.clip(round(at), left, right)
        choices = np.arange(max(left, center-5), min(right, center+4)+1)
        cost = power[choices]/.07 + .045*(choices-at)**2
        boundaries.append(choices[cost.argmin()])
    boundaries.append(hi)

    target, source = [], []
    for i, (a, b) in enumerate(spans):
        s, e = boundaries[i:i+2]
        start, end = (a-spans[0][0])/12.5, (b-spans[0][0])/12.5
        if not target or start > target[-1]:
            target.append(start)
            source.append(s)
        strength = voiced[s:e]
        indices = np.flatnonzero(strength > max(.009, .45*strength.max()))
        runs = np.split(indices, np.flatnonzero(np.diff(indices) > 1)+1)
        runs = [r for r in runs if len(r) >= 2]
        if end-start > e-s+1 and e-s > 3 and runs:
            def score(run):
                return strength[run].sum() * (1 - .6*abs((run.mean()+.5)/(e-s)-.5))
            left, right = s + np.quantile(max(runs, key=score), [.24, .72])
            target.extend([start + left-s, end + right-e])
            source.extend([left, right])
        target.append(end)
        source.append(e)
    return np.interp(np.arange(round(target[-1])), target, source)


def synthesize(generator, features, axis, register):
    """Resample continuous vocal features together. Never loop a piece of audio."""
    contour, content, style = features
    pad = 14
    lookup = np.pad(axis, pad, mode="edge")
    index = lookup.astype(int)
    frac = lookup - index

    def warp(x):
        other = np.minimum(index+1, x.shape[-1]-1)
        return ((1-frac)*x[..., index] + frac*x[..., other]).astype("f4")

    pitch = warp(contour) * np.float32(register)
    pitch[:, :pad] = pitch[:, -pad:] = 0
    pcm, = generator.run(["waveform"], {CONTOUR: pitch, CONTENT: warp(content), STYLE: style})
    return pcm[pad*FRAME:-pad*FRAME]


def reader(directory, styles, register):
    import onnxruntime as ort
    from neural_voice import word_phones
    options = ort.SessionOptions()
    options.intra_op_num_threads = 3
    options.inter_op_num_threads = 1
    net, synth = [ort.InferenceSession(str(directory / name), options, providers=["CPUExecutionProvider"])
                  for name in ("reader.onnx", "synth.onnx")]
    vocab = json.loads(net.get_modelmeta().custom_metadata_map["kokoro_config"])["vocab"]

    @lru_cache(maxsize=64)
    def analyse(words):
        groups = ["".join(c for c in phones if c in vocab) for phones in word_phones(words)]
        chars = " ".join(groups)
        if not all(groups) or len(chars) > 510:
            raise ValueError(f"Check pronunciation or split the long line {words!r}")
        inputs = {"input_ids": np.array([[0, *[vocab[c] for c in chars], 0]], np.int64),
                  "style": styles[len(chars)-1], "speed": np.array([.83], "f4")}
        return groups, *net.run(["waveform", "duration", CONTOUR, CONTENT, STYLE], inputs)

    def read(words, spans):
        groups, waveform, lengths, *features = analyse(tuple(words))
        axis = timeline(groups, spans, lengths, waveform, features[0])
        return synthesize(synth, features, axis, register)

    return read


def render(rows, seconds, read, pronunciations):
    from scipy.signal import butter, sosfilt
    highpass = butter(2, 79, fs=24000, btype="highpass", output="sos")
    output = np.zeros(round(seconds*24000), "f4")
    previous = 0
    for words, spans in rows:
        line, times = [], []
        for word, (a, b) in zip(words, spans, strict=True):
            if a < previous or b <= a:
                raise ValueError(f"Invalid or overlapping cue at {a} ms on {word!r}")
            previous = b
            if any(c.isalnum() for c in word):
                line.append(pronunciations.get(word.casefold(), word))
                times.append((round(a*24), round(b*24)))
        if not line:
            continue
        start, stop = times[0][0], times[-1][1]
        y = read(line, [(a/24, b/24) for a, b in times])
        y = np.pad(y[:stop-start], (0, max(0, stop-start-len(y))))
        rms = np.sqrt(np.mean(y*y))
        if not np.isfinite(rms) or rms < 1e-5:
            raise ValueError(f"No usable speech at {start/24000:.3f} seconds")
        y *= min(2.2, .064/rms)
        # Unstressed words can vanish in a fast line. Measure after removing
        # the model's bias so it cannot make an empty cue look audible.
        levelled = sosfilt(highpass, y)
        for i, (a, b) in enumerate(times):
            clip = y[a-start:b-start]
            if len(line) > 1 and levelled[a-start:b-start].std() < .009:
                single = read([line[i]], [(0, (b-a)/24)])
                single = np.pad(single[:len(clip)], (0, max(0, len(clip)-len(single))))
                level = sosfilt(highpass, single).std()
                if not np.isfinite(level) or level < .001:
                    raise ValueError(f"Inaudible cue at {a/24000:.3f} seconds")
                # Blend just inside the two boundaries to keep adjacent joins.
                edge = min(180, len(clip)//2)
                blend = np.ones_like(clip)
                if edge:
                    blend[:edge] = blend[:-edge-1:-1] = np.linspace(0, 1, edge)
                clip += blend * (single*(.040/level) - clip)
            if i == 0 or times[i-1][1] < a:
                attack = min(180, len(clip)//2)
                clip[:attack] *= np.linspace(0, 1, attack)
            if i == len(times)-1 or b < times[i+1][0]:
                release = min(1500, len(clip)//5)
                if release:
                    clip[-release:] *= np.linspace(1, 0, release)
            output[a:b] = clip[:len(output[a:b])]
    return output


if __name__ == "__main__":
    import sys
    prepare(Path(sys.argv[1]))
