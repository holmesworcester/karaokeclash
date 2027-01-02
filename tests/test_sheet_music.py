"""Realistic tests for sheet-music discovery, MusicXML/ChordPro parsing, audio verification, and MIDI cleanup."""

import gzip
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave
import zipfile

import mido
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
import chord_corpora as cc
import sheet_music as sm


def write_chord_wav(path, chord_bars, bar_sec=2.0, sr=22050):
    """Synthesize a clean multi-harmonic stereo/mono WAV playing the specified MIDI note lists per bar."""
    total_samples = int(round(len(chord_bars) * bar_sec * sr))
    sig = np.zeros(total_samples, dtype=np.float64)
    for b_idx, notes in enumerate(chord_bars):
        i0 = int(round(b_idx * bar_sec * sr))
        i1 = int(round((b_idx + 1) * bar_sec * sr))
        t = np.arange(i1 - i0) / sr
        env = np.minimum(1.0, t / 0.02) * np.minimum(1.0, (bar_sec - t) / 0.05)
        bar_sig = np.zeros_like(t)
        for m in notes:
            f0 = 440.0 * (2.0 ** ((m - 69) / 12.0))
            bar_sig += 0.55 * np.sin(2 * np.pi * f0 * t) + 0.25 * np.sin(4 * np.pi * f0 * t)
        if notes:
            bar_sig /= max(1.0, len(notes))
        sig[i0:i1] += bar_sig * env
    pcm = np.clip(sig * 0.8, -1.0, 1.0)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes((pcm * 32767).astype("<i2").tobytes())


def sample_musicxml(tempo=120, transpose_semitones=0):
    """Generate a 4-bar MusicXML score (F - C - Dm - Dm) with <chord/> and <harmony> tags."""
    # Pitches: F3,A3,C4 | C3,E3,G3 | D3,F3,A3 | D3,F3,A3
    pc_names = [
        ("C", 0), ("C", 1), ("D", 0), ("D", 1), ("E", 0), ("F", 0),
        ("F", 1), ("G", 0), ("G", 1), ("A", 0), ("A", 1), ("B", 0),
    ]
    bars = [
        (("F", 0, "major"), [53, 57, 60]),
        (("C", 0, "major"), [48, 52, 55]),
        (("D", 0, "minor"), [50, 53, 57]),
        (("D", 0, "minor"), [50, 53, 57]),
    ]
    measures = []
    for idx, ((h_step, h_alt, h_kind), midis) in enumerate(bars, 1):
        attrs = (
            f"<attributes><divisions>1</divisions><time><beats>4</beats><beat-type>4</beat-type></time></attributes>"
            f"<direction><sound tempo=\"{tempo}\"/></direction>"
            if idx == 1 else ""
        )
        harm = (
            f"<harmony><root><root-step>{h_step}</root-step><root-alter>{h_alt}</root-alter></root>"
            f"<kind>{h_kind}</kind></harmony>"
        )
        note_xml = []
        for ni, m in enumerate(midis):
            m2 = m + transpose_semitones
            step, alt = pc_names[m2 % 12]
            octv = m2 // 12 - 1
            chord_tag = "<chord/>" if ni > 0 else ""
            alt_tag = f"<alter>{alt}</alter>" if alt else ""
            note_xml.append(
                f"<note>{chord_tag}<pitch><step>{step}</step>{alt_tag}<octave>{octv}</octave></pitch>"
                f"<duration>4</duration></note>"
            )
        measures.append(f"<measure number=\"{idx}\">{attrs}{harm}{''.join(note_xml)}</measure>")
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<score-partwise version=\"3.1\">"
        "<part-list><score-part id=\"P1\"><part-name>Piano</part-name>"
        "<midi-instrument id=\"P1-I1\"><midi-program>1</midi-program></midi-instrument>"
        "</score-part></part-list>"
        f"<part id=\"P1\">{''.join(measures)}</part></score-partwise>"
    )


def write_dissonant_midi(path, bar_sec=2.0):
    """Write a Dettato-like MIDI with clean chords plus minor-2nd crunches and high octave-scream outliers."""
    mid = mido.MidiFile(ticks_per_beat=480)
    tr = mido.MidiTrack()
    tr.append(mido.MetaMessage("track_name", name="piano", time=0))
    tr.append(mido.MetaMessage("set_tempo", tempo=500000, time=0))  # 120 BPM = 2s per bar
    events = []
    # 4 bars: F, C, Dm, Dm — inject 8 dissonant semitone crunches + high C#7/E6 outliers
    clean_bars = [[53, 57, 60], [48, 52, 55], [50, 53, 57], [50, 53, 57]]
    for b, notes in enumerate(clean_bars):
        for sub in (0, 1):
            t0 = int((b * 4 + sub * 2) * 480)
            t1 = t0 + 900
            bad = notes + [notes[0] + 1, 97]  # minor-2nd crunch + C#7 outlier!
            for m in bad:
                events.append((t0, "note_on", m, 90))
                events.append((t1, "note_off", m, 0))
    events.sort(key=lambda x: (x[0], 0 if x[1] == "note_off" else 1))
    last = 0
    for tick, typ, m, vel in events:
        tr.append(mido.Message(typ, note=m, velocity=vel, time=tick - last))
        last = tick
    mid.tracks.append(tr)
    mid.save(path)


class SheetMusicIngestTests(unittest.TestCase):
    def test_parse_chord_symbols_and_clash_free_voicings(self):
        root, bass, pcs = sm.parse_chord_symbol("Bb/D")
        self.assertEqual((root, bass), (10, 2))
        self.assertEqual(set(pcs), {10, 2, 5})
        voicing = sm.voice_chord(root, bass, pcs)
        # No adjacent semitone clashes
        self.assertFalse(any(abs(a - b) == 1 for i, a in enumerate(voicing) for b in voicing[i + 1 :]))
        self.assertEqual(voicing[0] % 12, 2)  # D bass note

        f_root, f_bass, f_pcs = sm.parse_chord_symbol("Fmaj7")
        self.assertEqual((f_root, f_bass, set(f_pcs)), (5, 5, {5, 9, 0, 4}))

    def test_parse_mxl_and_align_to_recording_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            # Synthesize real F - C - Dm - Dm backing audio (4 bars @ 120 BPM = 8s)
            wav = tmp_path / "backing.wav"
            write_chord_wav(wav, [[53, 57, 60], [48, 52, 55], [50, 53, 57], [50, 53, 57]], bar_sec=2.0)

            # Create a compressed .mxl sidecar transposed +2 semitones to test transpose recovery!
            rec = tmp_path / "New Order - Blue Monday.wav"
            rec.write_bytes(b"")
            mxl = tmp_path / "New Order - Blue Monday.mxl"
            with zipfile.ZipFile(mxl, "w") as zf:
                zf.writestr(
                    "META-INF/container.xml",
                    '<container><rootfiles><rootfile full-path="score.musicxml"/></rootfiles></container>',
                )
                zf.writestr("score.musicxml", sample_musicxml(tempo=120, transpose_semitones=2))

            job = tmp_path / "job"
            job.mkdir()
            with patch.dict(os.environ, {"KARAOKE_SHEET_MUSIC_OFFLINE": "1"}):
                report = sm.ingest_sheet_music(
                    job,
                    wav,
                    "Blue Monday",
                    "New Order",
                    8.0,
                    [0.0, 2.0, 4.0, 6.0, 8.0],
                    None,
                    key_label="D minor",
                    original=rec,
                )
            self.assertTrue(report["verified"])
            self.assertEqual(report["status"], "aligned-musicxml")
            self.assertEqual(report["transpose"], -2)
            self.assertGreaterEqual(report["chromaCorrelation"], 0.65)
            self.assertTrue((job / "sheet-music-aligned.mid").is_file())

    def test_chord_sheet_recovers_transposition_and_rejects_wrong_song(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            # Real recording is in Eb major: Cm - Ab - Eb - Bb
            wav = tmp_path / "backing.wav"
            write_chord_wav(wav, [[48, 51, 55], [44, 48, 51], [51, 55, 58], [46, 50, 53]], bar_sec=2.0)

            # Beginner chord sheet written in C major (3 semitones lower: Am - F - C - G)
            shelf = tmp_path / "shelf"
            shelf.mkdir()
            (shelf / "OneRepublic - Apologize.chords.txt").write_text("| Am | F | C | G |\n")

            job = tmp_path / "job-match"
            job.mkdir()
            with patch.dict(os.environ, {"KARAOKE_SHEET_MUSIC_OFFLINE": "1", "KARAOKE_SHEET_MUSIC_DIR": str(shelf)}):
                report = sm.ingest_sheet_music(
                    job, wav, "Apologize", "OneRepublic", 8.0, [0.0, 2.0, 4.0, 6.0, 8.0], None, key_label="Eb major"
                )
            self.assertTrue(report["verified"])
            self.assertEqual(report["status"], "aligned-chords")
            self.assertEqual(report["transpose"], 3)
            self.assertGreaterEqual(report["chromaCorrelation"], 0.8)
            score = json.loads((job / "sheet-music-chords.json").read_text())
            self.assertGreater(len(score["events"]), 4)

            # Wrong progression (F# - C# - G# - D#) should be rejected or fail transposition if incoherent
            (shelf / "Wrong Song.chords.txt").write_text("| C | F# | C | F# |\n")
            job_bad = tmp_path / "job-bad"
            job_bad.mkdir()
            with patch.dict(os.environ, {"KARAOKE_SHEET_MUSIC_OFFLINE": "1", "KARAOKE_SHEET_MUSIC_DIR": str(shelf)}):
                bad = sm.ingest_sheet_music(
                    job_bad, wav, "Wrong Song", "", 8.0, [0.0, 2.0, 4.0, 6.0, 8.0], None, key_label="Eb major"
                )
            self.assertFalse(bad["verified"])
            self.assertEqual(bad["status"], "rejected-low-audio-match")

    def test_harmony_audit_flags_and_cleans_dissonant_dettato_midi(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            wav = tmp_path / "backing.wav"
            write_chord_wav(wav, [[53, 57, 60], [48, 52, 55], [50, 53, 57], [50, 53, 57]], bar_sec=2.0)
            mid = tmp_path / "dettato-raw.mid"
            write_dissonant_midi(mid, bar_sec=2.0)

            job = tmp_path / "job"
            job.mkdir()
            with patch.dict(os.environ, {"KARAOKE_SHEET_MUSIC_OFFLINE": "1"}):
                report = sm.ingest_sheet_music(
                    job, wav, "Test Song", "Test Artist", 8.0, [0.0, 2.0, 4.0, 6.0, 8.0], mid, key_label="D minor"
                )
            audit = report["harmonyAudit"]["piano"]
            self.assertTrue(audit["needsReview"])
            self.assertEqual(audit["minorSecondCount"], 8)
            self.assertEqual(audit["outlierCount"], 8)

            cleaned_info = report["cleanedScores"]["piano"]
            self.assertEqual(cleaned_info["after"]["minorSecondCount"], 0)
            self.assertEqual(cleaned_info["after"]["outlierCount"], 0)
            self.assertGreater(cleaned_info["after"]["chromaCorrelation"], audit["chromaCorrelation"])
            self.assertTrue((job / cleaned_info["file"]).is_file())

    def test_songsterr_lookup_parses_public_metadata_and_respects_offline(self):
        sample_search = [
            {
                "songId": 48464,
                "artist": "New Order",
                "title": "Blue Monday",
                "hasChords": True,
                "tracks": [{"name": "Synth Pad", "instrument": "Choir Aahs", "instrumentId": 52}],
            }
        ]
        sample_meta = {
            "songId": 48464,
            "artist": "New Order",
            "title": "Blue Monday",
            "hasChords": True,
            "aiGenerated": False,
            "tracks": [
                {"name": "Synthesised Bass", "instrument": "Synth Bass 1", "instrumentId": 38, "isVocalTrack": False},
                {"name": '"Uranium" Sample', "instrument": "Choir Aahs", "instrumentId": 52, "isVocalTrack": False},
            ],
        }

        class FakeResp:
            def __init__(self, payload):
                self.payload = json.dumps(payload).encode()

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return self.payload

        def fake_urlopen(req, timeout=10):
            return FakeResp(sample_meta if "/api/meta/" in req.full_url else sample_search)

        with patch.dict(os.environ, {"KARAOKE_SHEET_MUSIC_OFFLINE": "", "KARAOKE_LYRICS_OFFLINE": ""}):
            with patch.object(sm, "urlopen", side_effect=fake_urlopen):
                ref = sm.lookup_songsterr_metadata("Blue Monday", "New Order")
        self.assertIsNotNone(ref)
        self.assertEqual(ref["songId"], 48464)
        self.assertTrue(ref["hasChords"])
        self.assertEqual(len(ref["tracks"]), 2)

        with patch.dict(os.environ, {"KARAOKE_SHEET_MUSIC_OFFLINE": "1"}):
            self.assertIsNone(sm.lookup_songsterr_metadata("Blue Monday", "New Order"))

    def test_choco_harte_and_hooktheory_parsers(self):
        root, bass, pcs, sym = cc.parse_harte_chord("E:min/b3")
        self.assertEqual((root, bass, pcs), (4, 7, [4, 7, 11]))
        self.assertEqual(sym, "Em/G")

        root2, bass2, pcs2, _ = cc.parse_harte_chord("G#:min(*b3,*5)")
        self.assertEqual((root2, bass2, pcs2), (8, 8, [8]))
        self.assertIsNone(cc.parse_harte_chord("N"))

        ht = cc.parse_hooktheory_chord(
            dict(onset=0, offset=4, root_pitch_class=2, root_position_intervals=[3, 4], inversion=1)
        )
        self.assertEqual(ht[:5], [0.0, 4.0, 2, 5, [2, 5, 9]])
        self.assertEqual(ht[5], "Dm/F")

    def test_offline_chord_corpora_index_and_audio_verified_ingest(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            # 1. Mini ChoCo zip with an audio-timed Billboard entry (Cm - Ab - Eb - Bb)
            choco_zip = tmp_path / "choco.zip"
            jams_doc = {
                "file_metadata": {"title": "Apologize", "duration": 8.0},
                "annotations": [
                    {
                        "namespace": "chord",
                        "data": [
                            {"time": 0.0, "duration": 2.0, "value": "C:min"},
                            {"time": 2.0, "duration": 2.0, "value": "Ab:maj"},
                            {"time": 4.0, "duration": 2.0, "value": "Eb:maj"},
                            {"time": 6.0, "duration": 2.0, "value": "Bb:maj/3"},
                        ],
                    },
                    {"namespace": "key_mode", "data": [{"time": 0.0, "duration": 8.0, "value": "Eb:major"}]},
                ],
            }
            with zipfile.ZipFile(choco_zip, "w") as zf:
                zf.writestr("v1.0.0/meta.csv", "id,title,artist,performers,composers,type,duration,release,genre\nbillboard_1,Apologize,,OneRepublic,,audio,8.0,,pop\n")
                zf.writestr("v1.0.0/jams/billboard_1.jams", json.dumps(jams_doc))

            # 2. Mini Hooktheory gz with a 4-bar chorus entry (F - C - Dm - Dm, transposed +2)
            ht_gz = tmp_path / "Hooktheory.json.gz"
            ht_doc = {
                "bm1": {
                    "tags": ["CHORUS"],
                    "hooktheory": {"id": "bm1", "artist": "new-order", "song": "blue-monday"},
                    "annotations": {
                        "num_beats": 16,
                        "meters": [{"beat": 0, "beats_per_bar": 4, "beat_unit": 4}],
                        "keys": [{"beat": 0, "tonic_pitch_class": 4, "scale_degree_intervals": [2, 1, 2, 2, 1, 2]}],
                        "harmony": [
                            {"onset": 0, "offset": 4, "root_pitch_class": 7, "root_position_intervals": [4, 3], "inversion": 0},
                            {"onset": 4, "offset": 8, "root_pitch_class": 2, "root_position_intervals": [4, 3], "inversion": 0},
                            {"onset": 8, "offset": 12, "root_pitch_class": 4, "root_position_intervals": [3, 4], "inversion": 0},
                            {"onset": 12, "offset": 16, "root_pitch_class": 4, "root_position_intervals": [3, 4], "inversion": 0},
                        ],
                    },
                }
            }
            with gzip.open(ht_gz, "wt", encoding="utf-8") as fh:
                json.dump(ht_doc, fh)

            db = tmp_path / "chord-corpora.sqlite3"
            summary = cc.build_index(db, choco_zip=choco_zip, hooktheory_gz=ht_gz)
            self.assertEqual(summary["total"], 2)

            # Verify ChoCo audio-timed match on Apologize
            wav_ap = tmp_path / "apologize.wav"
            write_chord_wav(wav_ap, [[48, 51, 55], [44, 48, 51], [51, 55, 58], [46, 50, 53]], bar_sec=2.0)
            job_ap = tmp_path / "job-ap"
            job_ap.mkdir()
            with patch.dict(os.environ, {"KARAOKE_SHEET_MUSIC_OFFLINE": "1", "KARAOKE_CHORD_CORPORA_DB": str(db)}):
                rep_ap = sm.ingest_sheet_music(
                    job_ap, wav_ap, "Apologize", "OneRepublic", 8.0, [0.0, 2.0, 4.0, 6.0, 8.0], None, key_label="Eb major"
                )
            self.assertTrue(rep_ap["verified"])
            self.assertEqual(rep_ap["status"], "aligned-corpus-full-timed")
            self.assertEqual(rep_ap["corpusMatch"]["dataset"], "billboard")
            self.assertTrue((job_ap / "sheet-music-chords.json").is_file())

            # Verify Hooktheory beat-timed match with -2 transposition recovery + bar offset on Blue Monday
            wav_bm = tmp_path / "bluemonday.wav"
            # Put 2 bars of silence/intro then F - C - Dm - Dm starting at bar 3
            write_chord_wav(
                wav_bm,
                [[], [], [53, 57, 60], [48, 52, 55], [50, 53, 57], [50, 53, 57]],
                bar_sec=2.0,
            )
            job_bm = tmp_path / "job-bm"
            job_bm.mkdir()
            with patch.dict(os.environ, {"KARAOKE_SHEET_MUSIC_OFFLINE": "1", "KARAOKE_CHORD_CORPORA_DB": str(db)}):
                rep_bm = sm.ingest_sheet_music(
                    job_bm,
                    wav_bm,
                    "Blue Monday (Radio Edit)",
                    "New Order",
                    12.0,
                    [0.0, 2.0, 4.0, 6.0, 8.0, 10.0, 12.0],
                    None,
                    key_label="D minor",
                )
            self.assertTrue(rep_bm["verified"])
            self.assertEqual(rep_bm["corpusMatch"]["corpus"], "hooktheory")
            self.assertEqual(rep_bm["transpose"], -2)
            self.assertEqual(rep_bm["corpusMatch"]["matchedBars"], [3, 6])


if __name__ == "__main__":
    unittest.main()
