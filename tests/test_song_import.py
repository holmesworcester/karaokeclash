"""Exercise Add song, the detached worker, Codex handoff and recovery through the GTK list."""

import json
import shutil
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "linux-four"))
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
import numpy as np
import import_queue
import library
from audio import FP
from backing_loops import backing_loops
from desk import Desk
from desk_audio import DeskAudio
from import_job import BAR, publish, resolve_recording, run
from playback import catalog
from routing import SongLibrary
from song_import import SongImport
from test_playback import write_tones


# The remote model is the only stand-in. Its executable receives the desk's
# actual argv, skill and prompt, and returns files consumed by the real publisher.
CODEX = """#!/usr/bin/python3
import json, os, shutil, sys, time
from pathlib import Path
job = Path(sys.argv[sys.argv.index("-C") + 1])
prompt = sys.stdin.read()
with (job / "calls").open("a") as out:
    print(json.dumps([sys.argv[1:], prompt]), file=out)
fixture = Path(os.environ["IMPORT_FIXTURE"])
if "Song requested:" in prompt:
    shutil.copyfile(fixture / "backing.wav", job / "recording.wav")
else:
    (job / "enter.tmp").write_text(str(os.getpgrp()))
    (job / "enter.tmp").replace(job / "entered")
    if (fixture / "fail").exists():
        sys.exit(23)
    while not (fixture / "release").exists():
        time.sleep(.03)
    for filename in ("guide.wav", "drums.wav", "backing.wav", "analysis.json"):
        shutil.copyfile(fixture / filename, job / filename)
"""


class TestDesk:
    def __init__(self):
        self.library = SongLibrary()
        self.jobs = SongImport(self)
        self.reload_songs()

    def reload_songs(self):
        self.songs = library.catalog()
        self.library.show_catalog(self.songs, backing_loops(self.songs))

    def close(self):
        self.jobs.close()
        self.jobs.destroy()
        self.library.destroy()


class SongRequests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.imports = self.root / "songs"
        self.fake = self.root / "codex"
        self.fake.write_text(CODEX)
        self.fake.chmod(0o700)
        skill = self.root / "SKILL.md"
        skill.write_text("Karaoke skill fixture: verify each stem.")
        paths = [str(Path(__file__).resolve().parents[1] / "linux-four"),
                 str(Path(library.__file__).parent), os.environ.get("PYTHONPATH", "")]
        self.user_runtime = os.environ.get("XDG_RUNTIME_DIR", "")
        self.enterContext(patch.dict(os.environ, KARAOKE_IMPORTS=str(self.imports),
            KARAOKE_CODEX=str(self.fake), KARAOKE_SKILL=str(skill), IMPORT_FIXTURE=str(self.root),
            PYTHONPATH=os.pathsep.join(paths), XDG_RUNTIME_DIR=str(self.root)))
        self.enterContext(patch("song_import.IMPORTS", self.imports))
        self.enterContext(patch.object(library, "IMPORTS", self.imports))
        for name, hz in [("backing", [220, 110]), ("drums", [110]), ("guide", [660])]:
            write_tones(self.root / (name + ".wav"), 8, hz)
        self.meta = dict(title="Recovered edition", artist="Singer", key="C major", meter=4,
                    bpm=120, review="Fixture", gridReview="Known four-bar fixture clock", downbeats=[0, 2, 4, 6, 8], fullStartMs=350,
                    rows=[[["Found"], [[500, 900]]]],
                    teaser=dict(label="Teaser phrase", start_bar=0, bars=4, voice_ms=[400, 1000]),
                    hooks=[dict(label="Whole chorus", start_bar=0, bars=4, voice_ms=[0, 8000])])
        (self.root / "analysis.json").write_text(json.dumps(self.meta))
        self.desks = []
        self.procs = set()
        self.addCleanup(self.shutdown)

    def open(self):
        desk = TestDesk()
        self.desks.append(desk)
        return desk

    def shutdown(self):
        (self.root / "release").touch()
        for desk in self.desks:
            if desk.jobs.timer:
                desk.close()
            self.procs.update(desk.jobs.workers.values())
        for proc in self.procs:
            proc.wait(timeout=45)

        # A desk killed by systemd leaves no Popen handle in this interpreter.
        for job in import_queue.job_root(self.imports).glob("song-*"):
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline:
                with import_queue.lease(job) as lock:
                    if lock:
                        break
                time.sleep(.05)
            else:
                self.fail(f"Worker still holds {job.name} after test cleanup")

    def until(self, desk, predicate):
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            desk.jobs.poll()
            self.procs.update(desk.jobs.workers.values())
            if predicate():
                return
            time.sleep(.05)
        logs = [p.read_text()[-1200:] for p in import_queue.job_root(self.imports).glob("*/worker.log")]
        self.fail(f"Import timed out: {desk.jobs.progress.get_text()} {logs}")

    def submit(self, desk):
        desk.jobs.custom.set_active(True)
        desk.jobs.source.set_text("miss new booty")
        desk.jobs.notes.set_text("Teaser with a break. Full without intro.")
        desk.jobs.model.set_text("chosen-model")
        desk.jobs.action.clicked()
        job, = desk.library.request_rows
        row = desk.library.request_rows[job]
        self.assertFalse(row.get_selectable())
        self.assertIn("In progress", row.get_accessible().get_name())
        self.assertIn("Teaser with a break.", row.get_accessible().get_name())
        self.assertIn("Teaser with a break. Full without intro.", row.get_tooltip_text())
        self.assertEqual(row.title_label.get_text(), "miss new booty")
        return job

    def test_new_song_uses_one_recipe_and_projects_it_to_each_cut(self):
        import mido
        import import_job
        from midi_reference import read_parts
        from carrier import read_score
        from scripted_song import PLAN

        desk = self.open()
        desk.jobs.source.set_text(str(self.root / "backing.wav"))
        desk.jobs.model.set_text("stale custom setting")
        with patch.object(desk.jobs, "poll"):
            desk.jobs.action.clicked()
        job, = import_queue.requests(self.imports)
        request = import_queue.read(job / "request.json")
        self.assertEqual((request["mode"], request["model"], request["notes"]), ("scripted", "", ""))
        import_queue.save(job / "detected-bars.json", dict(beatSource="fixture", beatsPerBar=[4]*4,
                          downbeats=[0,2,4,6,8], beats=[n/2 for n in range(16)]))
        (self.root / "backing.lrc").write_text("[ar:Singer]\n[ti:Song]\n[la:en]\n[00:00.5]Found")
        calls = []

        def model(args):
            if args[0] == "-m":
                self.assertEqual(args[:4], ["-m", "dettato.cli", "--device", "cpu"])
                self.assertEqual(args[4], job / "recording.wav")
                midi = mido.MidiFile()
                midi.add_track("Clock").append(mido.MetaMessage("set_tempo", tempo=500000))
                for name,ch,key in [("Bass", 0, 43), ("Drums", 9, 36)]:
                    lane = midi.add_track(name)
                    lane.append(mido.Message("program_change", channel=ch, program=33))
                    for index in range(4):
                        lane.append(mido.Message("note_on", channel=ch, note=key, time=1920-240 if index else 160))
                        lane.append(mido.Message("note_off", channel=ch, note=key, time=240))
                midi.save(args[-1]/"recording.mid")
                calls.append("dettato")
            elif args[1] == "separate":
                for stem in ("guide", "backing", "drums", "bass", "piano", "guitar", "other"):
                    source = self.root / (stem + ".wav")
                    shutil.copyfile(source if source.exists() else self.root/"backing.wav", args[3]/(stem+".wav"))
                calls.append("demucs")
            elif args[1] == "align":
                for name, content in (("ctc", []),("releases", []),("rows", self.meta["rows"])):
                    import_queue.save(args[3]/(name+".json"), content)
                calls.append("ctc")
            else:
                self.fail(f"Unexpected model {args}")

        with (patch.object(import_job, "IMPORTS", self.imports),
              patch("scripted_song.model_command", side_effect=model),
              patch("scripted_song.singer_notes", return_value=[[500, 900, 62, 90]]) as lead,
              patch("scripted_song.backing_notes", return_value=[[500, 900, 62, 90]]) as vocals,
              patch("import_job.analyze", side_effect=AssertionError("Unexpected cloud request")),
              patch("carrier.note_candidates", side_effect=AssertionError("Ran a legacy transcription"))):
            target = import_job.prepare(job)
        self.assertEqual(request["plan"], PLAN)
        self.assertEqual(calls, ["demucs","ctc","dettato"])
        self.assertEqual(lead.call_args.args[0].name, "lead.wav")
        self.assertEqual(vocals.call_args.args[0].name, "backing-vocals.wav")
        published = import_queue.read(target/"song.json")
        self.assertEqual(published["keySource"], "detected")
        self.assertEqual(published["key"], published["keyDetection"]["key"])
        self.assertEqual(published["keyDetection"]["sections"],
                         import_queue.read(job/"analysis.json")["keyDetection"]["sections"])
        full, = published["cuts"]
        self.assertTrue(full["lyricRegions"])
        self.assertEqual(full["extraction"]["plan"], PLAN)
        self.assertEqual((target/"all-parts.mid").read_bytes(), (target/full["extraction"]["arrangementMidi"]).read_bytes())
        self.assertEqual([p["channel"] for p in read_parts(target/full["audio"]/"all-parts.mid") if p["channel"] == 9], [9])
        score = read_score(target/full["audio"]/"backing.wav")
        self.assertTrue(score["completeReview"])
        self.assertIn(62, [k for a,b,k in score["leadMelody"]])
        extraction = full["extraction"]
        singer = extraction["lyricPart"]
        self.assertEqual(extraction["parts"][singer]["role"], "lead-vocal")
        self.assertTrue(any(p["name"] == singer and p["notes"] for p in read_parts(target / "all-parts.mid")))

    def test_reopen_and_worker_crash_resume_and_publish_one_assignable_song(self):
        desk = self.open()
        job = self.submit(desk)
        self.until(desk, lambda: (job / "entered").exists())
        desk.close()
        replacement = self.open()
        replacement.jobs.poll()
        self.assertIn(job, replacement.library.request_rows)
        self.assertFalse(replacement.jobs.workers)  # Reattached to the original request.
        # A prior worker can leave a partial render before the atomic rename.
        staging = self.imports / (".publish-" + job.name) / "song"
        staging.mkdir(parents=True)
        (staging / "song.json").write_text("partial")
        self.assertNotIn(job.name + "/full", library.catalog())
        os.killpg(int((job / "entered").read_text()), signal.SIGKILL)
        self.until(replacement, lambda: len((job / "calls").read_text().splitlines()) >= 3)
        (self.root / "release").touch()
        key = job.name + "/full"
        self.until(replacement, lambda: key in replacement.songs)
        self.assertFalse(replacement.library.request_rows)
        self.assertEqual([p.name for p in self.imports.iterdir()], [job.name])
        self.assertEqual(import_queue.read(job / "detected-bars.json")["beatSource"],
                         "Beat This! small0 (50 fps)")
        published = import_queue.read(self.imports / job.name / "song.json")
        self.assertEqual(published["cuts"][0]["extraction"]["detectedGrid"],
                         import_queue.read(job / "detected-bars.json"))
        calls = [json.loads(line) for line in (job / "calls").read_text().splitlines()]
        self.assertEqual(len(calls), 3)
        self.assertEqual(sum("Song requested:" in prompt for _, prompt in calls), 1)
        for args, prompt in calls:
            self.assertEqual(args[0], "exec")
            self.assertEqual(args[args.index("-m") + 1], "chosen-model")
            self.assertIn("dettato-stem-vocals-v1", prompt)
            self.assertNotIn("For a Dettato trial", prompt)
            self.assertIn("Teaser with a break. Full without intro.", prompt)
        song = replacement.songs[key]
        self.assertEqual(song["fullStartMs"], 350)
        self.assertEqual(song["importRequest"]["source"], "miss new booty")
        replacement.library.search.set_text("without intro")
        self.assertFalse(replacement.library.items[key].get_child_visible())
        replacement.library.search.set_text("recovered edition")
        self.assertTrue(replacement.library.items[key].get_child_visible())
        self.assertIn(song["importRequest"]["notes"], replacement.library.items[key].get_tooltip_text())
        # Lose the final status write after the atomic catalog rename.
        import_queue.save(job / "status.json", {"state":"running", "attempt":2})
        self.assertEqual(import_queue.requests(self.imports)[job]["state"], "ready")
        self.assertEqual(len(list(self.imports.glob("*/song.json"))), 1)

    def test_phrase_publication_defaults_to_measured_bars_and_requires_review_for_a_meter_change(self):
        grid = dict(beatSource="fixture", downbeats=self.meta.pop("downbeats"),
                    beats=[i / 2 for i in range(17)], beatsPerBar=[4] * 4)
        self.meta.pop("gridReview")
        import_queue.save(self.root / "analysis.json", self.meta)
        import_queue.save(self.root / "detected-bars.json", grid)
        from song_key import KeyDetector
        measure = KeyDetector.measure
        def edit_during_measurement(detector, audio, bars=()):
            if audio.parent.name == "teaser":
                edited = import_queue.read(self.root / "analysis.json")
                edited["key"] = "D Dorian"
                import_queue.save(self.root / "analysis.json", edited)
            return measure(detector, audio, bars)
        with patch.object(KeyDetector, "measure", edit_during_measurement):
            release = publish(self.root, self.root / "backing.wav", self.imports, 4)
        published = import_queue.read(release / "song.json")
        analysis = import_queue.read(self.root / "analysis.json")
        self.assertEqual(published["key"], analysis["key"])
        self.assertEqual(analysis["keyDetection"]["disagreesWith"], "D Dorian")
        self.assertEqual(published["keySource"], "provided")
        full = published["cuts"][0]
        self.assertEqual(full["downbeats"], grid["downbeats"])
        self.assertEqual(full["extraction"]["fourBeatRuns"],
                         [dict(firstIndex=0, endIndex=4, start=0, end=8)])
        grid["beatsPerBar"][1] = 3
        import_queue.save(self.root / "detected-bars.json", grid)
        with self.assertRaisesRegex(ValueError, "gridReview"):
            publish(self.root, self.root / "backing.wav", self.imports, 4)

    def test_published_five_bar_chorus_is_selectable_and_playable_in_the_running_desk(self):
        # Open the operator window before either recording is installed.
        self.enterContext(patch("desk.catalog", side_effect=lambda: {
            key: song for key, song in catalog().items() if key.startswith("studio-")}))
        self.enterContext(patch("desk.STATE", self.root / "session.json"))
        self.enterContext(patch.object(DeskAudio, "resources"))
        desk = Desk()
        self.addCleanup(desk.window.destroy)
        self.addCleanup(desk.close)
        desk.open_audio = lambda: True
        job = import_queue.job_root(self.imports) / "studio-chorus"
        job.mkdir(parents=True)
        request = dict(source="Singer — Recovered edition", notes="", model="", bars=5,
                       created=time.time(), sections=False)
        import_queue.save(job / "request.json", request)
        desk.jobs.refresh()
        self.assertFalse(desk.library.request_rows[job].get_selectable())

        self.meta.update(bpm=150, downbeats=[1.6 * i for i in range(6)])
        self.meta["hooks"][0]["bars"] = 5
        self.meta.update(fullStartMs=0, extraction={"regions":[dict(kind="chorus", startMs=0, endMs=8000)]})
        for slug, artist in ((job.name, "Singer"), ("studio-cover", "Cover artist")):
            self.meta["artist"] = artist
            import_queue.save(self.root / "analysis.json", self.meta)
            release = publish(self.root, self.root / "backing.wav", self.root / "staging", 5)
            self.imports.mkdir(exist_ok=True)
            release.rename(self.imports / slug)
            desk.jobs.refresh()
            self.assertFalse(desk.library.request_rows)
            key = slug + "/full"
            desk.library.search.set_text("recovered edition")
            row = desk.library.items[key]
            self.assertTrue(row.get_selectable() and row.get_child_visible())
            self.assertEqual(row.artist_label.get_text(), artist)
            desk.library.rows.select_row(row)
            desk.library.search.emit("activate")
            self.assertEqual(desk.playlist.current["song"], key)
            desk.install()
            desk.play.clicked()  # Pause before switching to the chorus.
            self.assertIn("section/0-8000", dict(desk.section_menu(key)))
            desk.choose_loop(1, "section/0-8000")
            desk.install()
            self.assertEqual(desk.selected_mix[:2], (key, "section/0-8000"))
            self.assertAlmostEqual(desk.backing["end"] - desk.backing["start"], 8, places=4)
            desk.play.clicked()
            left, right = np.zeros((2, 48000), dtype=np.float32)
            desk.audio.call("render", None, left.ctypes.data_as(FP), right.ctypes.data_as(FP), len(left))
            self.assertGreater(np.max(np.abs(left)), .01)
            visible, _ = desk.stage.panes[0].lines_at(desk.backing, desk.backing, .7, None)
            self.assertEqual(list(visible[0][2]), ["Found"])
            desk.play.clicked()
            desk.playlist.clear()
        # A stale or damaged request must not shadow an already published song.
        (job / "request.json").write_text("{")
        desk.jobs.refresh()
        self.assertFalse(desk.library.request_rows)
        self.assertEqual(import_queue.requests(self.imports)[job]["state"], "ready")

    def test_separated_recording_survives_publication_and_overlapping_words_follow_the_cut(self):
        import mido

        from backing_harmonies import recording_lines
        from extraction import independent_lyrics

        write_tones(self.root / "keys.wav", 8, [330, 495])
        # Match the backing stem's audible entrances and releases to its MIDI.
        # A continuous tone supplies acoustic evidence for extending every note.
        from scipy.io import wavfile
        harmony_path = self.root / "harmony.wav"
        write_tones(harmony_path, 8, [550])
        rate, pcm = wavfile.read(harmony_path)
        phase = np.arange(len(pcm)) / rate % 2
        pcm[(phase < .143) | (phase >= .385)] = 0
        wavfile.write(harmony_path, rate, pcm)
        native = mido.MidiFile()
        for filename, channel, pitch in (("kit.mid", 9, 38), ("keys.mid", 0, 64), ("harmony.mid", 1, 72)):
            midi = mido.MidiFile()
            track = midi.add_track(filename[:-4])
            for bar in range(4):
                track.append(mido.Message("note_on", channel=channel, note=pitch,
                                          time=137 if bar == 0 else 1920 - 233))
                track.append(mido.Message("note_off", channel=channel, note=pitch, time=233))
            midi.save(self.root / filename)
            native.tracks.append(track)
        native.save(self.root / "native.mid")
        predicted = dict(beatSource="measured fixture", downbeats=[0, 1.94, 4.05, 5.98, 7.99],
                         beats=[i / 2 for i in range(16)], beatsPerBar=[4]*4)
        import_queue.save(self.root / "detected-bars.json", predicted)
        sample = [[["one", "more"], [[300, 650], [700, 1200]]], [["again"], [[6250, 6900]]]]
        parts = {
            "singer": {"role": "lead-vocal", "audio": "guide.wav"},
            "harmony": {"role": "lead-harmony", "audio": "harmony.wav", "midi": "harmony.mid",
                        "follows": "singer", "rows": [[["Found"], [[520, 930]]]]},
            "sample": {"role": "backing-vocal-loop", "rows": sample},
            "keys": {"role": "instrument", "audio": "keys.wav", "midi": "keys.mid"},
            "kit": {"role": "percussion", "audio": "drums.wav", "midi": "kit.mid"},
        }
        self.meta["extraction"] = dict(rawMidi="native.mid", parts=parts, lyricPart="singer", beats=[.17, .655, 1.15],
            regions=[dict(kind="verse", startMs=170, endMs=2800), dict(kind="chorus", startMs=2800, endMs=5200),
                     dict(kind="verse", startMs=5200, endMs=7400)])
        import_queue.save(self.root / "analysis.json", self.meta)
        release = publish(self.root, self.root / "backing.wav", self.imports, 8)
        songs = catalog()
        full = songs[release.name + "/full"]
        ext = full["extraction"]
        self.assertEqual([r["label"] for r in ext["regions"]], ["Verse 1", "Chorus", "Verse 2"])
        self.assertEqual(ext["regions"][0]["startMs"], 170)
        self.assertEqual(ext["beats"], [.17, .655, 1.15])
        self.assertEqual(ext["parts"]["sample"]["rows"], sample)
        for ident, part in parts.items():
            for fmt in ("audio", "midi"):
                if fmt in part:
                    self.assertEqual((release / ext["parts"][ident][fmt]).read_bytes(),
                                     (self.root / part[fmt]).read_bytes())
        self.assertEqual(import_queue.read(self.root / "analysis.json")["backingHarmonyMs"], full["backingHarmonyMs"])
        self.assertEqual(full["backingHarmonyMs"],full["backingHarmonyByLead"]["singer"])
        start, end, pitches = full["backingHarmonyMs"][0]
        self.assertEqual(pitches, [-4])
        self.assertAlmostEqual(start, 143, delta=15)
        self.assertAlmostEqual(end, 385, delta=15)
        self.assertEqual(songs[release.name + "/teaser"]["backingHarmonyMs"],[])
        harmony_loop = songs[release.name + "/hook-1"]["backingHarmonyMs"]
        self.assertEqual(len(harmony_loop),8)
        self.assertAlmostEqual(harmony_loop[4][0]-harmony_loop[0][0],4*BAR*1000,delta=1)
        percussion = mido.MidiFile(release / ext["parts"]["kit"]["midi"])
        self.assertEqual([(m.channel, m.note, m.time) for m in percussion.tracks[0] if m.type == "note_on"],
                         [(9, 38, 137)] + [(9, 38, 1920 - 233)] * 3)
        report = import_queue.read(release / ext["patternReport"])
        self.assertEqual(report["bars"], self.meta["downbeats"])
        self.assertNotEqual(report["bars"], ext["detectedGrid"]["downbeats"])
        self.assertEqual([a["id"] for a in report["arrangements"]], ["rawMidi", "parts"])
        for version in report["arrangements"]:
            ensemble, = version["groupPatterns"]
            self.assertEqual(ensemble["hits"], [0, 1, 2, 3])
            self.assertEqual(len(ensemble["tracks"]), 2)
            self.assertTrue(all("kit" not in version["patternParts"][i] for i in ensemble["tracks"]))
        transcript = import_queue.read(release / full["transcriptAudit"])
        guide = next(item for item in transcript["sources"] if item["audio"] == "guide.wav")
        self.assertEqual(guide["lanes"], ["lead", "part:sample"])
        self.assertIn("part:harmony", [lane for item in transcript["sources"] for lane in item["lanes"]])
        self.assertEqual(full["rows"]["lead"], self.meta["rows"])
        self.assertEqual(set(full["rows"]), {"lead", "part:sample"})
        self.assertEqual(ext["parts"]["harmony"]["rows"][0][1], [[520, 930]])
        ext["parts"]["harmony"]["separateLyrics"] = True
        self.assertIn("part:harmony", independent_lyrics(ext))
        self.assertEqual(recording_lines(ext, release, 8), {})
        teaser = songs[release.name + "/teaser"]
        self.assertNotIn("extraction", teaser)
        self.assertEqual(teaser["rows"]["part:sample"],
                         [[["one", "more"], [[381, 619], [667, 952]]]])
        main = songs[release.name + "/hook-1"]
        rows = main["rows"]["part:sample"]
        self.assertEqual([words for words, _ in rows], [["one", "more"], ["again"]] * 2)
        self.assertAlmostEqual(rows[2][1][0][0] - rows[0][1][0][0], 4 * BAR * 1000, delta=1)

    def test_invalid_extraction_never_reaches_the_library(self):
        write_tones(self.root / "short.wav", 1, [110])
        (self.root / "partial.mid").write_bytes(bytes.fromhex("4d546864000000060000000101e04d54726b0000002400"))
        (self.root / "outside.wav").symlink_to(self.root / "guide.wav")
        for extraction, error in [
            (dict(parts={"guitar": dict(role="instrument", audio="short.wav")}), "source clock"),
            (dict(parts={"guitar": dict(role="instrument", audio="outside.wav")}), "job-local"),
            (dict(parts={"harmony": dict(role="lead-harmony", follows="missing")}), "to follow"),
            (dict(regions=[dict(kind="chorus", startMs=600, endMs=1700),
                           dict(kind="verse", startMs=1200, endMs=5000)]), "overlapping"),
            (dict(beats=[.2, .7, .68]), "ordered beat"),
            (dict(rawMidi="partial.mid"), "Incomplete MIDI track"),
        ]:
            self.meta["extraction"] = extraction
            import_queue.save(self.root / "analysis.json", self.meta)
            with self.subTest(extraction=extraction), self.assertRaisesRegex(ValueError, error):
                publish(self.root, self.root / "backing.wav", self.imports, 4)
            self.assertEqual(list(self.imports.iterdir()), [])

    def test_isolated_destinations_and_damaged_neighbor_records(self):
        foreign = self.root / "jobs" / "unbound"
        foreign.mkdir(parents=True)
        import_queue.save(foreign / "request.json", dict(source="legacy song", notes="", model="", bars=4,
                                                         sections=False, created=0))
        for destination in (self.imports, self.root/"second"):
            import_queue.enqueue(destination, destination.name, "private prompt", "", 4, False)
        broken = import_queue.enqueue(self.imports, "Broken", "", "", 4, False)
        (broken / "request.json").write_text("{")
        bad_state = import_queue.enqueue(self.imports, "Recoverable", "notes", "", 4, False)
        (bad_state / "status.json").write_text("[]")
        seen = import_queue.requests(self.imports)
        self.assertEqual(len(seen), 3)
        self.assertEqual(seen[broken]["state"], "invalid")
        self.assertEqual(seen[bad_state]["state"], "failed")
        import_queue.save(bad_state/"status.json", dict(state="failed", attempt=1, created=[]))
        self.assertIsInstance(import_queue.requests(self.imports)[bad_state]["created"], float)
        self.assertTrue(import_queue.retry(bad_state))
        self.assertEqual(import_queue.status(bad_state)["state"], "queued")
        self.assertEqual([r["source"] for r in import_queue.requests(self.root/"second").values()], ["second"])

    def test_unavailable_systemd_service_leaves_a_retryable_request(self):
        socket = self.root / "systemd/private"
        socket.parent.mkdir()
        socket.touch()
        desk = self.open()
        with patch("import_queue.shutil.which", return_value="/usr/bin/systemd-run"), patch(
            "import_queue.subprocess.run", return_value=subprocess.CompletedProcess([], 1)
        ), patch("import_queue.subprocess.Popen") as local:
            job = self.submit(desk)
            desk.jobs.poll()
            local.assert_not_called()
        self.assertEqual(desk.library.request_rows[job].record["state"], "failed")
        self.assertTrue((job / "request.json").is_file())

    def test_cli_waits_for_a_desk_that_already_claimed_its_job(self):
        def claim(*args):
            job = import_queue.enqueue(*args)
            self.procs.add(import_queue.launch(job))
            deadline = time.monotonic() + 15
            while not (job / "entered").exists():
                self.assertLess(time.monotonic(), deadline)
                time.sleep(.05)
            (self.root / "release").touch()
            return job
        with patch("import_job.IMPORTS", self.imports), patch("import_job.enqueue", side_effect=claim):
            target = run("miss new booty", "", 4, "CLI request", mode="custom")
        self.assertTrue((target / "song.json").is_file())

    def test_resume_rejects_external_or_symlink_recording(self):
        job = import_queue.enqueue(self.imports, "song", "", "", 4, False)
        link = job/"recording.wav"
        link.symlink_to(self.root/"backing.wav")
        for name in (str(self.root/"backing.wav"), "../../backing.wav", link.name):
            with self.subTest(name=name):
                import_queue.save(job/"recording.json", name)
                with self.assertRaisesRegex(ValueError, "job-local"):
                    resolve_recording(job, "song", self.fail, self.fail)

    def test_cancel_after_supervisor_crash_releases_queue(self):
        desk = self.open()
        job = self.submit(desk)
        self.until(desk, lambda: (job / "entered").exists())
        desk.jobs.workers[job].kill()
        import_queue.cancel(job)
        self.until(desk, lambda: import_queue.requests(self.imports)[job]["state"] == "cancelled")
        self.assertTrue(import_queue.retry(job))
        (self.root / "release").touch()
        self.until(desk, lambda: job.name + "/full" in desk.songs)

    def test_killing_only_preparer_releases_stalled_codex(self):
        desk = self.open()
        job = self.submit(desk)
        self.until(desk, lambda: (job / "entered").exists())
        os.kill(int((job / "entered").read_text()), signal.SIGKILL)
        self.until(desk, lambda: len((job / "calls").read_text().splitlines()) == 3)
        (self.root / "release").touch()
        self.until(desk, lambda: job.name + "/full" in desk.songs)

    def test_recover_killed_codex_and_replace_incomplete_publication(self):
        desk = self.open()
        job = self.submit(desk)
        self.until(desk, lambda: (job / "entered").exists())
        pipeline = int((job / "entered").read_text())
        live_codex, = Path(f"/proc/{pipeline}/task/{pipeline}/children").read_text().split()
        os.kill(int(live_codex), signal.SIGKILL)
        self.until(desk, lambda: len((job / "calls").read_text().splitlines()) == 3)
        (self.root / "release").touch()
        self.until(desk, lambda: (self.imports / job.name / "song.json").is_file() and not desk.jobs.workers)
        (self.imports / job.name / "song.json").unlink()
        self.assertEqual(import_queue.requests(self.imports)[job]["state"], "failed")
        self.assertTrue(import_queue.retry(job))
        self.until(desk, lambda: (self.imports / job.name / "song.json").is_file())
        self.assertEqual(len((job / "calls").read_text().splitlines()), 3)

    @unittest.skipUnless(os.environ.get("KARAOKE_TEST_IMPORT_SCOPE"), "requires a systemd user manager")
    def test_desk_service_stop_leaves_codex_in_its_own_scope(self):
        os.environ["XDG_RUNTIME_DIR"] = self.user_runtime
        unit = "karaoke-test-" + self.root.name
        launch = """from test_song_import import TestDesk, Gtk
desk = TestDesk()
desk.jobs.custom.set_active(True)
desk.jobs.source.set_text("miss new booty")
desk.jobs.notes.set_text("Survive service stop")
desk.jobs.action.clicked()
from pathlib import Path
import os
Path(os.environ["IMPORT_FIXTURE"], "clicked").touch()
Gtk.main()
"""
        keys = ("DISPLAY", "XAUTHORITY", "PYTHONPATH", "KARAOKE_IMPORTS", "KARAOKE_CODEX",
                "KARAOKE_SKILL", "IMPORT_FIXTURE", "OPENBLAS_NUM_THREADS", "TMPDIR")
        env = ["--setenv=" + key for key in keys if key in os.environ]
        subprocess.run(["systemd-run", "--user", "--collect", "--unit=" + unit,
                        *env, sys.executable, "-c", launch], check=True)
        try:
            deadline = time.monotonic() + 30
            while not (self.root / "clicked").exists():
                if time.monotonic() > deadline:
                    log = subprocess.check_output(["journalctl", "--user", "-u", unit, "-n", "20"], text=True)
                    self.fail("Desk did not acknowledge Add song: " + log)
                time.sleep(.02)
        finally:
            subprocess.run(["systemctl", "--user", "stop", unit], check=True)
        while not (entries := list(import_queue.job_root(self.imports).glob("*/entered"))):
            self.assertLess(time.monotonic(), deadline, "Worker did not survive the immediate stop")
            time.sleep(.05)
        entered, = entries
        pid = int(entered.read_text())
        cgroup = Path(f"/proc/{pid}/cgroup").read_text()
        self.assertNotIn(unit, cgroup)
        self.assertIn("/karaoke-import-", cgroup)
        job = entered.parent
        self.assertTrue(Path(f"/proc/{pid}").is_dir())
        desk = self.open()
        desk.jobs.poll()
        self.assertFalse(desk.jobs.workers)
        self.assertIn("Survive service stop", desk.library.request_rows[job].get_accessible().get_name())
        (self.root / "release").touch()
        self.until(desk, lambda: job.name + "/full" in desk.songs)
        self.assertEqual(len((job / "calls").read_text().splitlines()), 2)
        self.assertEqual(import_queue.status(job)["attempt"], 1)

    def test_queued_requests_finish_after_desk_closes(self):
        desk = self.open()
        first = self.submit(desk)
        self.until(desk, lambda: (first / "entered").exists())
        desk.jobs.source.set_text("Another recording")
        desk.jobs.notes.set_text("Second request")
        desk.jobs.action.clicked()
        second, = set(desk.library.request_rows) - {first}
        self.assertEqual(desk.library.request_rows[second].record["state"], "queued")
        desk.close()
        (self.root / "release").touch()
        for proc in desk.jobs.workers.values():
            self.assertEqual(proc.wait(timeout=45), 0)
        replacement = self.open()
        replacement.jobs.poll()
        self.assertFalse(replacement.library.request_rows)
        for job in (first, second):
            self.assertIn(job.name + "/full", replacement.library.items)
            self.assertEqual(len((job / "calls").read_text().splitlines()), 2)

    def test_failure_cancel_and_retry_keep_prompt_and_settings(self):
        (self.root / "fail").touch()
        desk = self.open()
        job = self.submit(desk)
        self.until(desk, lambda: desk.library.request_rows[job].record["state"] == "failed"
                   and not desk.jobs.workers)
        self.assertIn("Codex exited with status 23", import_queue.read(job / "error.json"))
        self.assertNotIn("workflow.log", desk.library.request_rows[job].get_accessible().get_name())
        request = import_queue.read(job / "request.json")
        (self.root / "fail").unlink()

        def click(label):
            row = desk.library.request_rows[job]
            self.assertTrue(row.open_context_menu(10, 10))
            button, = [w for w in row._context_popover.get_child().get_children()
                       if isinstance(w, Gtk.Button) and w.get_label() == label]
            button.clicked()

        click("Restart")
        self.until(desk, lambda: len((job / "calls").read_text().splitlines()) == 3)
        click("Cancel")
        self.until(desk, lambda: not desk.jobs.workers)
        self.assertEqual(desk.library.request_rows[job].record["state"], "cancelled")
        self.assertFalse(self.imports.exists())
        click("Restart")
        (self.root / "release").touch()
        self.until(desk, lambda: job.name + "/full" in desk.songs)
        self.assertEqual(import_queue.read(job / "request.json"), request)
