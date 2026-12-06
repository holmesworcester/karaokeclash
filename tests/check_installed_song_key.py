"""Measure the Tony Moran key change from the native desk's offline stereo return."""
import json
from unittest.mock import patch
from pathlib import Path
import tempfile
import wave

import numpy as np
from audio import DATA, FP, decode
from clip_clock import ClipClock
from desk import Desk
from key_editor import KeyEditor
from gi.repository import Gtk
from desk_audio import DeskAudio
from library import scale_mask
from song_key import load_key_changes
from moran_chords import BPM, DOWNBEAT, FORM
from song_key import KeyDetector


def main():
    path = DATA / "private/linux-four/playback/My Heart Will Go On/backing.wav"
    pcm = decode(path, 2)
    seconds = len(pcm)/(48000*2)
    region = dict(start=0., end=seconds, bpm=BPM, track="Tony Moran", beat_zero=DOWNBEAT)
    expected = DOWNBEAT + FORM.index("Fm7") * 240/BPM
    audio = DeskAudio()
    with tempfile.TemporaryDirectory() as tmp:
        rendered = Path(tmp)/"desk-return.wav"
        try:
            audio.prepare_track(pcm, None, region)
            audio.call("stage_clock", *audio.clock_args(ClipClock(region)))
            audio.call("launch_at", -1, 0)
            audio.call("tempo", BPM)
            audio.call("transport", 0, 1)
            with wave.open(str(rendered), "wb") as out:
                out.setparams((2, 2, 48000, 0, "NONE", ""))
                for first in range(0, len(pcm)//2, 4096):
                    n = min(4096, len(pcm)//2-first)
                    left, right = np.zeros((2, n), dtype=np.float32)
                    audio.call("render", None, left.ctypes.data_as(FP), right.ctypes.data_as(FP), n)
                    out.writeframes(np.int16(np.clip(np.stack((left,right),axis=1)*32768, -32768, 32767)).tobytes())
        finally:
            audio.close()
        detected = KeyDetector().measure(rendered)
    report = Path("build/evidence/native-song-key.json")
    report.parent.mkdir(exist_ok=True, parents=True)
    assert detected["key"] == "E major"
    assert [s["key"] for s in detected["sections"]] == ["E major", "Ab major"]
    assert abs(detected["sections"][1]["startMs"]/1000-expected) < 4

    # Exercise the actual Autotune lane lookup, including a followed lane and a
    # cut whose clock starts after the modulation. No live audio device is opened.
    desk = Desk.__new__(Desk)
    region.update(id="full", title="Tony Moran", key=detected["key"], keySource="detected",
                  keyDetection=detected, loop=True)
    desk.ready = True
    desk.strips = [dict(anchor="autotune", lyrics="full"), dict(anchor="mic:0", lyrics="")]
    desk.songs = {"full": region}
    for start, elapsed, expected_key in [(0., 170., "E major"), (0., 200., "Ab major"),
                                         (193., seconds-193.+2., "Ab major")]:
        desk.pane_transport = lambda lane: (dict(region, start=start), elapsed, None)
        assert desk.pitch_mask(0) == desk.pitch_mask(1) == scale_mask(expected_key)
    region.update(key="D major", keySource="provided")
    assert desk.pitch_mask(0) == scale_mask("Ab major")
    # Exercise the transport editor on a loop of the real backing. Keep private media read-only.
    with tempfile.TemporaryDirectory() as tmp:
        backing = Path(tmp) / "backing.wav"
        backing.symlink_to(path)
        region.update(carrierBacking=backing, keyChanges=[], label="Tony Moran")
        desk.window = Gtk.Window()
        desk.backing = dict(region, start=190., end=195.)
        desk.elapsed = lambda: 7.0  # second loop, recording time 192 seconds
        def choose(dialog):
            assert dialog.start.get_value() == 192.
            dialog.end.set_value(round(expected * 1000) / 1000)
            assert dialog.choice.set_active_id("E major")
            return Gtk.ResponseType.OK
        try:
            with patch.object(KeyEditor, "run", choose):
                desk.edit_keys()
        finally:
            desk.window.destroy()
        assert load_key_changes(backing) == region["keyChanges"] == [
            dict(startMs=192000, endMs=round(expected*1000), key="E major")]
        for elapsed, key in [(192.3, "E major"), (192.624, "Ab major"), (180, "E major"),
                             (seconds+192.3, "E major")]:
            desk.pane_transport = lambda lane: (region, elapsed, None)
            assert desk.pitch_mask(0) == desk.pitch_mask(1) == scale_mask(key)

        # Use the same detuned input for both sides and measure the native pitch-stage output.
        sample_rate = 48000
        phase = np.arange(2 * sample_rate) * 2*np.pi*363.64 / sample_rate
        vocal = np.int16(7000 * (np.sin(phase) + .28*np.sin(2*phase)))
        pitch_hz = {}
        audio = DeskAudio()
        try:
            for elapsed, expected_hz in [(192.3, 369.99), (192.624, 349.23)]:
                desk.pane_transport = lambda lane: (region, elapsed, None)
                tuned = audio.tune_recording(vocal, desk.pitch_mask(0))[-sample_rate:]
                spectrum = np.abs(np.fft.rfft(tuned * np.hanning(sample_rate)))
                measured = 250 + int(np.argmax(spectrum[250:501]))
                assert abs(measured - expected_hz) < 5, (elapsed, measured, expected_hz)
                pitch_hz[str(elapsed)] = measured
        finally:
            audio.close()
    report.write_text(json.dumps(dict(expectedChangeMs=round(expected*1000), detection=detected,
                                      tunedPitchHz=pitch_hz), indent=2))
    print(report.read_text())


if __name__ == "__main__":
    main()
