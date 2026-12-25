"""Capture the provisioned desk's Get Low / Doin' It Right pair over a real JACK link."""
import ctypes as C
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
from audio import BUILD, MEDIA, PARAMS, decode
from backing_loops import backing_loops, calibrated_catalog
from clip_clock import ClipClock
from desk import CHORD_TUNE, strip
from desk_audio import DeskAudio
from playback import catalog
from test_singing import prepare_vocal


def capture(audio, seconds):
    """Record the left output and the source playhead at the end of each device period."""
    # Use the same JACK library as the desk, including its PipeWire implementation.
    jack = audio.lib
    ptr, uint = C.c_void_p, C.c_uint
    callback_type = C.CFUNCTYPE(C.c_int, uint, ptr)
    for name, result, args in (
        ("client_open", ptr, [C.c_char_p, uint, ptr]),
        ("port_register", ptr, [ptr, C.c_char_p, C.c_char_p, C.c_ulong, C.c_ulong]),
        ("set_process_callback", C.c_int, [ptr, callback_type, ptr]),
        ("activate", C.c_int, [ptr]),
        ("connect", C.c_int, [ptr, C.c_char_p, C.c_char_p]),
        ("port_get_buffer", ptr, [ptr, uint]),
        ("client_close", C.c_int, [ptr]),
    ):
        f = getattr(jack, "jack_" + name)
        f.restype, f.argtypes = result, args
    client = jack.jack_client_open(b"Chord test capture", 1, None)
    if not client:
        raise RuntimeError("Could not open the private JACK recorder")
    try:
        period = audio.call("status", 0)
        blocks = round(seconds * 48000 / period)
        samples = np.empty((blocks, period), "f4")
        times = np.empty(blocks)
        start = audio.call("clock")
        port = jack.jack_port_register(client, b"in", b"32 bit float mono audio", 1, 0)
        count = 0

        @callback_type
        def record(n, _):
            nonlocal count
            playhead = audio.call("clock")
            if playhead > start and count < blocks and n == period:
                data = jack.jack_port_get_buffer(port, n)
                C.memmove(samples.ctypes.data + count*n*4, data, n*4)
                times[count] = playhead / 48000
                count += 1
            return 0

        if not port or jack.jack_set_process_callback(client, record, None) or jack.jack_activate(client):
            raise RuntimeError("Could not activate the JACK recorder")
        if jack.jack_connect(client, b"Karaoke Playground 4:left", b"Chord test capture:in"):
            raise RuntimeError("Could not connect the desk return")
        time.sleep(.1)
        audio.call("transport", 0, 1)
        deadline = time.monotonic() + seconds + 3
        while count < blocks and time.monotonic() < deadline:
            time.sleep(.02)
        if count != blocks:
            raise RuntimeError(f"Recorded {count} of {blocks} audio periods")
        return samples.ravel(), times
    finally:
        jack.jack_client_close(client)


def check_pair():
    songs = calibrated_catalog(catalog())
    vocal, harmony = songs["Get Low"], songs["Doin' It Right - Vocoder"]
    bed = decode(vocal["carrierBacking"], 2)
    region = backing_loops(songs)[vocal["id"]]["full"].region(vocal, len(bed)/96000)
    a = DeskAudio()
    try:
        a.load_catalog_scores(BUILD / "sounds", MEDIA / "sounds")
        a.import_scores({s["id"]: s for s in (harmony, vocal)})
        carrier = dict(harmony, end=harmony["score"]["duration"], loop=True)
        red, blue = ClipClock(carrier), ClipClock(region)
        assert a.prepare_track(bed, None, region) > 0
        a.call("stage_backing_enabled", 0)
        a.call("stage_clock", *a.clock_args(blue))
        assert a.call("launch_at", -1, 0)
        for lane, clock in enumerate((red, blue)):
            a.call("pane_clock", lane, float("inf"), *a.clock_args(clock, clock.region["track"]),
                   *a.clock_args(None))
        a.test_source(1, prepare_vocal(vocal, source="extracted"), vocal, region)
        a.call("test_lanes", 2)
        a.call("tempo", 120)
        a.call("config", 1, CHORD_TUNE, carrier["backingScoreId"].encode(), 0, 0,
               (C.c_float*len(PARAMS))(*(p[3] for p in PARAMS)))
        a.call("carrier_clock", 1, 0, carrier["bpm"])
        a.call("harmony_register", 1, strip(None)["harmony_register"])
        assert a.call("chorale_ready", 1)
        a.call("transport", 1, round(28.5*48000))
        assert not a.call("open")
        assert a.call("status", 0) == 256
        wet, playhead = capture(a, 12)
        # Test the lowest *audible* note. The score has five different bass
        # pitches here. An octave double or a missing voice fails this test.
        events = [(t, chord) for t, chord in carrier["score"]["events"] if chord]
        starts = np.array([t for t, _ in events])
        def chord_at(t):
            return events[starts.searchsorted(t, side="right")-1][1]

        window = np.hanning(8192)
        hz = np.fft.rfftfreq(32768, 1/48000)
        band = (hz >= 92) & (hz <= 168)
        body = (hz >= 300) & (hz <= 2400)
        bands = hz[body]
        observed, between = [], []
        for center in range(6400, len(wet)-4096, 2400):
            t = red.seconds(blue.bar(playhead[(center-2048)//256]))
            chord = chord_at(t)
            root = min(chord)
            before, after = chord_at(t-.145), chord_at(t+.1)
            if root != min(before) or root != min(after):
                continue
            samples = wet[center-4096:center+4096]
            spec = abs(np.fft.rfft(samples*window, 32768))
            peak = np.argmax(spec[band])
            key = 69 + 12*np.log2(hz[band][peak]/440)
            nearby = np.median(spec[(hz >= 75) & (hz <= 175)])
            contrast = spec[band][peak]/max(nearby, 1e-12)
            # During a sustained vowel measure grain noise between the partials
            # of all written voices, relative to total energy in the same band.
            residual = np.nan
            if before == chord == after and np.std(samples) > .012:
                harmonics = np.zeros(len(bands), bool)
                for note in chord:
                    fundamental = 440*2**((note-69)/12)
                    distance = abs(bands-np.round(bands/fundamental)*fundamental)
                    harmonics |= distance < np.maximum(10, .008*bands)
                power = spec[body]**2
                residual = power[~harmonics].sum()/max(1e-15, power.sum())
                between.append(residual)
            observed.append((t, root, key, contrast, residual))
        measured = np.asarray(observed).reshape(-1, 5)
        matches = (abs(measured[:, 2]-measured[:, 1]) < .7) & (measured[:, 3] > 2)
        clean = len(between) >= 85 and np.median(between) < .060
        if len(matches) <= 150 or np.count_nonzero(matches) <= .50*len(matches) or not clean:
            path = Path(__file__).resolve().parents[1] / "build/evidence/live-chord-tune.csv"
            path.parent.mkdir(parents=True, exist_ok=True)
            np.savetxt(path, measured, delimiter=",", header="score_seconds,written_bass,measured_pitch,peak_to_floor,interharmonic_fraction")
            raise AssertionError(f"Written bass in {matches.sum()}/{len(matches)} windows, "
                                 f"interharmonic median {np.median(between):.1%} over {len(between)} windows. See {path}")
    finally:
        a.close()


class LiveChordTune(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("KARAOKE_TEST_LIVE_DEADLINES"), "provisioned PipeWire desk and recordings")
    def test_real_vst_return_carries_the_written_bass_under_get_low(self):
        with tempfile.TemporaryDirectory() as room:
            env = dict(os.environ, PIPEWIRE_RUNTIME_DIR=room, PIPEWIRE_RATE="1/48000", PIPEWIRE_LATENCY="256/48000")
            server = subprocess.Popen(["pipewire"], env=env)
            try:
                deadline = time.monotonic() + 5
                while not (Path(room)/"pipewire-0").is_socket() and time.monotonic() < deadline:
                    time.sleep(.05)
                subprocess.run(["pw-cli", "create-node", "adapter",
                                "{ factory.name=support.null-audio-sink node.name=probe media.class=Audio/Sink "
                                "object.linger=true audio.position=[ FL FR ] }"], env=env, check=True)
                subprocess.run([sys.executable, __file__], env=env, check=True, timeout=75)
            finally:
                server.terminate()
                server.wait(timeout=5)


if __name__ == "__main__":
    check_pair()
