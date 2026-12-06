"""Exercise two tonal sections in rendered audio, silence, and a retried hand edit."""
import fcntl
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

import numpy as np

from backfill_song_keys import desk_import, job_name, playlist
from import_queue import read, save
from song_key import (KeyDetector, audio_stamp, key_id, key_timeline, load_key_changes,
                      playback_key, published_keys, save_key_change)


def cadence(root):
    rate = 22050
    samples = []
    t = np.arange(rate)/rate
    for degree, third in [(0,4), (5,4), (7,4), (0,4)] * 8:
        chord = np.zeros_like(t)
        for semitone in (-12, 0, third, 7, 12):
            hz = 440 * 2**((root+degree+semitone-69)/12)
            for harmonic, level in ((1, 1), (2, .35), (3, .15)):
                chord += level*np.sin(2*np.pi*harmonic*hz*t)
        samples.append(chord * np.exp(-2*t) * np.minimum(t*100, 1))
    return np.int16(np.concatenate(samples)*2800)


def wav(path, pcm):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as out:
        out.setparams((1, 2, 22050, 0, "NONE", ""))
        out.writeframes(pcm.tobytes())


class Keys(unittest.TestCase):
    def test_rendered_cadences_and_operator_override(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            a, b = cadence(60), cadence(64)
            wav(root/"backing.wav", np.r_[a, b])
            wav(root/"hook"/"backing.wav", b)
            cuts = [dict(id="full", audio=".", start=0, end=64, downbeats=list(range(0, 64, 2))),
                    dict(id="hook", audio="hook", start=0, end=32)]
            manifest = root / "song.json"
            manifest.write_text(json.dumps(dict(cuts=cuts, key="")))
            detector = KeyDetector()
            desk_import(manifest, detector)
            data = json.loads(manifest.read_bytes())
            sections = data["keyDetection"]["sections"]
            self.assertEqual([(s["startMs"], s["endMs"], s["key"]) for s in sections],
                             [(0, 32000, "C major"), (32000, 64000, "E major")])
            self.assertGreater(min(s["confidence"] for s in sections), .15)
            self.assertEqual(playback_key(data, 31.999), "C major")
            self.assertEqual(playback_key(data, 32), "E major")
            self.assertEqual(data["keySource"], "detected")
            self.assertEqual(data["cuts"][1]["keyDetection"]["sections"][0]["startMs"], 0)
            self.assertEqual(data["cuts"][1]["keyDetection"]["key"], "E major")
            self.assertEqual(published_keys(data)["hook"]["key"], "E major")
            data["key"] = "G♭ major"
            data["cuts"][1].update(key="E major", keySource="detected")
            for cut_id, cut in published_keys(data).items():
                self.assertEqual(playback_key(cut, 0), "E major" if cut_id == "hook" else "C major")
                self.assertEqual(cut["key"], "G♭ major")
                self.assertEqual(cut["keyDetection"]["disagreesWith"], "G♭ major")
            manifest.write_text(json.dumps(data))
            with patch.object(detector, "measure", side_effect=AssertionError("unexpected decode")):
                desk_import(manifest, detector)
                saved = manifest.read_bytes()
                self.assertEqual(playback_key(json.loads(saved), 50), "E major")
                self.assertEqual(json.loads(saved)["keyDetection"]["disagreesWith"], "G♭ major")
                desk_import(manifest, detector)
                self.assertEqual(manifest.read_bytes(), saved)

    def test_edit_only_the_chosen_range_and_restore_detection(self):
        with tempfile.TemporaryDirectory() as temp:
            backing = Path(temp) / "backing.wav"
            wav(backing, np.r_[cadence(60), cadence(64)])
            stamp = audio_stamp(backing)
            detection = KeyDetector().measure(backing)
            song = dict(key="B minor", keySource="provided", keyDetection=detection)
            def edit(start, end, key):
                save_key_change(backing, stamp, 64000, start, end, key)
                song["keyChanges"] = load_key_changes(backing)
            edit(28000, 42000, "G Dorian")
            edit(32000, 36000, "Bb major")
            edit(33500, 36500, None)
            expected = [(0, 28000, "C major"), (28000, 32000, "G Dorian"),
                        (32000, 33500, "Bb major"), (33500, 36500, "E major"),
                        (36500, 42000, "G Dorian"), (42000, 64000, "E major")]
            self.assertEqual([(s["startMs"], s["endMs"], s["key"]) for s in key_timeline(song, 64000)], expected)
            for start, end, key in expected:
                self.assertEqual(playback_key(song, start/1000), key)
                self.assertEqual(playback_key(song, (end-1)/1000), key)
            self.assertEqual(detection["sections"], song["keyDetection"]["sections"])
            with self.assertRaises(ValueError):
                edit(42000, 42000, "C major")
            stale = list(stamp)
            stale[0] += 1
            with self.assertRaisesRegex(ValueError, "backing changed"):
                save_key_change(backing, stale, 64000, 0, 80, "A minor")
            self.assertEqual(playback_key(dict(key="A Dorian"), 0), "A Dorian")
            for key, source, effective in [("Unknown", "detected", "Unknown"), ("D major", "provided", "D major")]:
                song = dict(key=key, keySource=source, keyDetection=dict(key="C major", sections=[
                    dict(startMs=0, endMs=1000, key="Unknown")]))
                self.assertEqual(playback_key(song, .5), effective)

    def test_playlist_skips_active_job_and_keeps_later_hand_edit(self):
        import mido
        with tempfile.TemporaryDirectory() as temp:
            private = Path(temp)
            batch = private / "playlist-extraction"
            masters = private / "playlist-masters"
            item = dict(status="ready", file="original.wav", source_id="edition")
            wav(masters/item["file"], cadence(60))
            save(masters/"manifest.json", {"Band - Song": item})
            job = batch/"recordings"/job_name("Band - Song", item)
            detector = KeyDetector()
            self.assertEqual(playlist(private, detector), (0, 1))
            self.assertFalse(job.exists())
            job.mkdir(parents=True)
            midi = mido.MidiFile()
            track = midi.add_track()
            track.append(mido.Message("note_on", note=60))
            track.append(mido.Message("note_off", note=60, time=480))
            midi.save(job/"raw.mid")
            from song_key import estimated_key
            legacy = estimated_key(job/"raw.mid")
            save(job/"complete.json", {})
            digest = hashlib.sha256((masters/item["file"]).read_bytes()).hexdigest()
            save(job/"source.json", dict(manifest=item, sha256=digest))
            analysis = job/"analysis.json"
            save(analysis, dict(key=legacy, extraction={"rawMidi":"raw.mid"}, lyrics="unchanged"))
            with (job/".lease").open("w") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                self.assertEqual(playlist(private, detector), (0, 1))
                self.assertNotIn("keyDetection", read(analysis))
            with patch.object(detector, "measure", side_effect=AssertionError("decoded twice")):
                self.assertEqual(playlist(private, detector), (1, 1))
                data = read(analysis)
                self.assertEqual((data["key"], data["keySource"], data["previousMidiKey"]),
                                 ("C major", "detected", legacy))
                data["key"] = "D Dorian"
                save(analysis, data)
                playlist(private, detector)
                saved = read(analysis)
                self.assertEqual(saved["lyrics"], "unchanged")
                self.assertEqual(saved["keyDetection"]["disagreesWith"], "D Dorian")
                self.assertEqual(saved["keySource"], "provided")
                save(job/"source.json", dict(manifest=item, sha256="changed"))
                with self.assertRaisesRegex(ValueError, "Master differs"):
                    playlist(private, detector)
                self.assertEqual(read(analysis), saved)

    def test_silence_and_enharmonics(self):
        self.assertEqual(key_id("A-flat major"), key_id("G# major"))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"silence.wav"
            wav(path, np.zeros(22050, np.int16))
            detection = KeyDetector().measure(path)
            self.assertEqual((detection["key"], detection["confidence"]), ("Unknown", 0))
            self.assertEqual(detection["sections"], [dict(startMs=0, endMs=1000, key="Unknown", confidence=0.)])
            wav(path, np.r_[np.zeros(8*22050, np.int16), cadence(60)])
            sections = KeyDetector().measure(path)["sections"]
            self.assertEqual(sections[0], dict(startMs=0, endMs=8000, key="Unknown", confidence=0.))
            self.assertEqual(sections[1]["key"], "C major")


if __name__ == "__main__":
    unittest.main()
