"""Measure pitch and dry-to-wet delay at two synchronous inputs on a private JACK graph."""
from contextlib import contextmanager
import ctypes as C
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import numpy as np
from scipy.ndimage import uniform_filter1d
from scipy.signal import correlate, find_peaks

RATE = 48000
PTR, UINT, INT, STR = C.c_void_p, C.c_uint, C.c_int, C.c_char_p
CALLBACK = C.CFUNCTYPE(INT, UINT, PTR)
AUDIO = b"32 bit float mono audio"


def jack_api():
    lib = C.CDLL(os.environ.get("KARAOKE_TEST_JACK", "libjack.so.0"))
    for name, res, args in [
        ("client_open", PTR, [STR, UINT, PTR]), ("client_close", INT, [PTR]),
        ("set_process_callback", INT, [PTR, CALLBACK, PTR]), ("activate", INT, [PTR]),
        ("port_register", PTR, [PTR, STR, STR, C.c_ulong, C.c_ulong]),
        ("port_get_buffer", PTR, [PTR, UINT]), ("get_sample_rate", UINT, [PTR]),
        ("get_buffer_size", UINT, [PTR]),
    ]:
        f = getattr(lib, "jack_" + name)
        f.argtypes, f.restype = args, res
    return lib


def connect(source, target):
    for _ in range(100):
        result = subprocess.run(["pw-link", source, target], capture_output=True, text=True)
        if result.returncode == 0:
            return
        time.sleep(.04)
    listing = subprocess.check_output(["pw-link", "-iol"], text=True)
    raise RuntimeError(f"{source} -> {target}: {result.stderr}\n{listing}")


@contextmanager
def desk_return(upstream, semitones=None):
    engine = os.environ.get("KARAOKE_PITCH_TEST_DESK_ENGINE")
    if not engine:
        yield upstream
        return
    desk = C.CDLL(engine)
    for name, res, args in (
        ("new", PTR, []), ("free", None, [PTR]), ("open", STR, [PTR]),
        ("live", None, [PTR, INT, INT]),
        ("track", C.c_int64, [PTR, C.POINTER(C.c_int16), INT, C.POINTER(C.c_int16), INT, INT, INT, INT, C.c_double]),
        ("transport", None, [PTR, INT, C.c_int64]),
        ("pitch_shift", None, [PTR, INT, INT, INT, INT]),
        ("config", None, [PTR, INT, INT, STR, INT, INT, C.POINTER(C.c_float)]),
    ):
        f = getattr(desk, "desk_" + name)
        f.argtypes, f.restype = args, res
    def desk_ports():
        graph = json.loads(subprocess.check_output(["pw-dump"], text=True))
        ports = {}
        for obj in graph:
            if obj["type"] != "PipeWire:Interface:Port":
                continue
            props = obj["info"]["props"]
            # Numeric port IDs distinguish identical JACK names across two desks.
            ports.setdefault(props["node.id"], {})[props["port.name"]] = str(obj["id"])
        return {node: names for node, names in ports.items() if "mic_1" in names and "left" in names}

    previous = set(desk_ports())
    instance = desk.desk_new()
    try:
        error = desk.desk_open(instance)
        if error:
            raise RuntimeError(error.decode())
        if semitones is not None:
            desk.desk_pitch_shift(instance, 0, semitones, 100, 1)
            knobs = (C.c_float * 14)(*([0] * 8), -20, 6, 8, 100, 15, -48)
            desk.desk_config(instance, 0, -5, b"", 0, 4, knobs)
        silent = (C.c_int16 * (2 * RATE))()
        desk.desk_track(instance, silent, RATE, None, 0, 0, RATE, 1, 120.0)
        desk.desk_transport(instance, 0, 1)
        desk.desk_live(instance, 0, 1)
        for _ in range(100):
            ports = desk_ports()
            added = ports.keys() - previous
            if added:
                break
            time.sleep(.02)
        if len(added) != 1:
            raise RuntimeError(f"Expected one new desk, found {added}; registered ports: {ports}")
        new_ports = ports[added.pop()]
        connect(upstream, new_ports["mic_1"])
        yield new_ports["left"]
    finally:
        desk.desk_free(instance)


@contextmanager
def shifted_return(binary, semitones):
    if os.environ.get("KARAOKE_PITCH_TEST_DESK_ENGINE"):
        with desk_return("VocalFixture:voice", semitones) as port:
            yield port
        return
    with subprocess.Popen([binary, str(semitones)], stdout=subprocess.PIPE, text=True) as effect:
        try:
            connect("VocalFixture:voice", "KaraokePitch:mic")
            yield "KaraokePitch:shifted"
            assert effect.poll() is None
        finally:
            effect.terminate()
            effect.wait(timeout=5)


def capture(jack, binary, voice, semitones):
    source = jack.jack_client_open(b"VocalFixture", 1, None)
    record = jack.jack_client_open(b"StereoProbe", 1, None)
    if not source or not record:
        raise RuntimeError("Could not open the private JACK server")
    src = jack.jack_port_register(source, b"voice", AUDIO, 2, 0)
    inputs = [jack.jack_port_register(record, name, AUDIO, 1, 0) for name in (b"dry", b"wet")]
    assert src and all(inputs) and jack.jack_get_sample_rate(record) == RATE
    quantum = jack.jack_get_buffer_size(record)
    assert quantum == int(os.environ["PIPEWIRE_QUANTUM"].split("/")[0]), quantum
    recorded = np.zeros((2, len(voice) + RATE), dtype="f4")
    playing = False
    source_pos = record_pos = 0

    @CALLBACK
    def play(n, _):
        nonlocal source_pos
        buf = jack.jack_port_get_buffer(src, n)
        C.memset(buf, 0, 4*n)
        if playing:
            count = min(n, len(voice) - source_pos)
            C.memmove(buf, voice.ctypes.data + source_pos*4, count*4)
            source_pos += count
        return 0

    @CALLBACK
    def listen(n, _):
        nonlocal record_pos
        if playing:
            count = min(n, recorded.shape[1] - record_pos)
            for signal, port in zip(recorded, inputs):
                C.memmove(signal.ctypes.data + record_pos*4, jack.jack_port_get_buffer(port, n), count*4)
            record_pos += count
        return 0

    try:
        for client, callback in ((source, play), (record, listen)):
            assert jack.jack_set_process_callback(client, callback, None) == 0
            assert jack.jack_activate(client) == 0
        with desk_return("VocalFixture:voice") as dry_port, shifted_return(binary, semitones) as wet_port:
            connect(dry_port, "StereoProbe:dry")
            connect(wet_port, "StereoProbe:wet")
            time.sleep(.2)
            playing = True
            deadline = time.monotonic() + 3 + recorded.shape[1]/RATE
            while record_pos < recorded.shape[1] and time.monotonic() < deadline:
                time.sleep(.02)
            assert record_pos == recorded.shape[1]
    finally:
        jack.jack_client_close(source)
        jack.jack_client_close(record)
    return recorded, quantum


def fundamental(samples):
    x = samples.astype(float) - samples.mean()
    ac = correlate(x, x, mode="full", method="fft")[len(x)-1:]
    peaks = find_peaks(ac[32:690])[0] + 32
    peaks = peaks[ac[peaks] > .65*ac[0]]
    return RATE / peaks[0] if len(peaks) else None


def measure(dry, wet):
    def envelope(x):
        return np.sqrt(np.maximum(uniform_filter1d(x.astype(float)**2, 144), 0))[::12]
    a, b = envelope(dry), envelope(wet)
    assert min(a.max(), b.max()) > .015, "Silent test input or return"
    scores = [np.corrcoef(a[:len(a)-i], b[i:])[0, 1] for i in range(401)]
    lag = int(np.argmax(scores))
    offsets = []
    for i in range(0, len(dry) - 2400 - 12*lag, 1200):
        x, y = dry[i:i+2400], wet[i+12*lag:i+12*lag+2400]
        if min(x.std(), y.std()) < .004:
            continue
        src, dst = fundamental(x), fundamental(y)
        if src and dst:
            offsets.append(12*np.log2(dst/src))
    assert len(offsets) >= 4, f"Only {len(offsets)} pitched windows"
    return dict(delayMs=lag/4, envelopeCorrelation=round(float(scores[lag]), 3),
                shiftSemitones=round(float(np.median(offsets)), 3), voicedWindows=len(offsets))


def main():
    binary, fixture, report = sys.argv[1:]
    pcm = subprocess.check_output(["ffmpeg", "-v", "error", "-i", fixture,
                                   "-t", "8", "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"])
    voice = np.frombuffer(pcm, dtype="<f4")
    # Give both connections time to settle in silence before the first word.
    voice = np.pad(voice, (RATE//4, RATE//4))
    jack = jack_api()
    results = []
    through_desk = bool(os.environ.get("KARAOKE_PITCH_TEST_DESK_ENGINE"))
    for step in (3, -3):
        (dry, wet), quantum = capture(jack, binary, voice, step)
        result = dict(requested=step, quantum=quantum, throughDesk=through_desk, **measure(dry, wet))
        print(json.dumps(result), flush=True)
        results.append(result)
        Path(report).write_text(json.dumps(results, indent=2) + "\n")
        assert 0 < result["delayMs"] <= 20, result
        assert abs(result["shiftSemitones"] - step) <= .35, result
        assert result["envelopeCorrelation"] > .83, result


if __name__ == "__main__":
    main()
