"""Debounced previews of the active Compose document on the desk's running clock."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import dataclass, replace
import os
from pathlib import Path
from threading import Event

from gi.repository import GLib, Gtk, Pango

from audio import decode
from backing_instruments import load_backing_with_stems
from backing_loops import backing_loops
from clip_clock import grid_position
import oke
import oke_sounds
import plugin_controls
from oke_playback import MicCues
from playback import playback_files
import song_builder_desk as builder
from test_singing import rehearsal_vocal


EDIT_QUIET_MS = 350


@dataclass
class Preview:
    events: list
    songs: dict | None = None
    pcm: dict | None = None
    bed: object = None
    stems: list | None = None
    path: Path | None = None
    chant: str | None = None


def score(parsed):
    """Only stand-alone mic automation can bypass the recording renderer."""
    lead, charts, loops, levels = parsed
    return lead, charts, [replace(loop, mic_settings=[]) for loop in loops], {
        k: v for k, v in levels.items() if k not in ("micSettings", "crowd")}


def recalculate_cues(parsed, version):
    """Use the playing take's clocks, including corrected words and pickups."""
    _, _, loops, levels = parsed
    lanes = [i for loop in loops for i in (loop.mic, loop.partner) if i]
    if len(set(lanes)) != len(lanes):
        # Several declarations share a lane. Resolve their individual runs
        # with the normal planner instead of guessing which parts go together.
        return None
    store = builder.VersionStore(builder.database_path(), read_only=True)
    draft = store.read(version)
    if "okeLevels" not in draft:
        return None
    sources = store.sources(version, audio=False)
    lead = sources[draft["song"]]
    blocks = []
    for loop in loops:
        mics = (loop.mic, loop.partner) if loop.partner else (loop.mic,)
        parts = [p for p in draft["parts"] if p["mic"] in mics]
        if not parts:
            return None
        if block := oke.cue_block(loop, parts):
            blocks.append(block)
    sheet = builder.compile_draft(lead, sources, draft, words_only=True)
    draft["okeLevels"] = levels
    return Preview(oke_sounds.timeline(lead, draft, sheet, blocks))


def build(text, title, directory, previous, version, recording, path, stripped, chant, testing, cancel,
          two_player=False, repeat_fill=False):
    """Worker only. Finish all fallible recording work before touching the desk."""
    parsed = oke.parse(text, directory=directory)
    try:
        prior = oke.parse(previous, directory=directory)
    except ValueError:
        prior = None
    if parsed == prior:
        return None
    cues_only = not two_player and version and prior and score(parsed) == score(prior)
    if cues_only and (edit := recalculate_cues(parsed, version)):
        return edit
    data = Path(os.environ.get("KARAOKE_DATA", "/mnt/storage/holmes-karaoke"))
    zone = Path(os.environ.get("KARAOKE_MIDI_ZONE", data / "tracks/midi-zone"))
    draft, sources = oke.arrange(text, title, zone, directory=directory)
    if cancel.is_set():
        return None
    if draft["song"] != recording:
        raise ValueError("Different backing · pause and press Play to switch songs")
    if cues_only:
        # Word cues may be relative to a corrected, continuous guide.
        if "continuous" in draft["okeLevels"]:
            store = builder.VersionStore(builder.database_path(), read_only=True)
            oke_sounds.follow_guide(draft, store.sources(version, audio=False)[recording])
        return Preview(draft.get("micCues", []))

    take = oke.render_text(draft, sources, data, desk_render=True)
    if cancel.is_set():
        return None
    songs = builder.prepare_version(builder.database_path(), take["id"], two_player=two_player, repeat_fill=repeat_fill)
    first = next(iter(songs.values()))
    target = playback_files(first)[stripped]
    bed, loaded_stems = load_backing_with_stems(first, target, stripped=stripped) if target != path or two_player else (None, None)
    pcm = {}
    for key, song in songs.items():
        if cancel.is_set():
            return None
        if chant in song.get("chants", {}):
            chosen = song["chants"][chant]
            song.update(chosen)
            first["okeRepeats"] = chosen["okeRepeats"]
        if testing[song["builderMic"]-1] and (song.get("continuousGuide") or song.get("recordedPhrases")):
            pcm[key] = rehearsal_vocal(song, cancel)
    return Preview(first.get("micCues", []), songs, pcm, bed, loaded_stems, target, chant)


class LiveEdits:
    def __init__(self, view):
        self.view = view
        self.desk = view.desk
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="oke-preview")
        self.timer = 0
        self.job = self.cancel = self.staged = None
        self.status = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END, max_width_chars=1)
        self.status.set_name("compose.live_status")
        self.status.set_margin_start(8)
        self.status.set_no_show_all(True)

    def message(self, text="", *, error=False):
        self.status.set_text(("⚠ " if error else "") + text)
        self.status.set_tooltip_text(text or None)
        self.status.set_visible(bool(text))

    def stop(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        if self.cancel:
            self.cancel.set()
        if self.job:
            self.job.cancel()
            self.job = None
        if self.staged:
            # A native launch may have landed between the last tick and this key.
            if self.staged[0] is not None and not self.desk.closed and self.desk.audio.ptr is not None:
                self.desk.audio.call("cancel")
                self.sync()
            self.staged = None
        self.message()

    def transport_changed(self):
        if self.staged:
            self.changed()

    def close(self):
        self.stop()
        self.pool.shutdown(wait=False, cancel_futures=True)

    def active(self):
        d = self.desk
        return (not d.closed and d.ready and d.selected_mix and d.playlist.current and not d.playlist.ended
                and d.preparing_version is None and self.view._loaded_text is not None
                and d.playlist.current.get("id") == self.view._playing_item)

    def changed(self):
        self.stop()
        if self.active() and self.view.editor_text() != self.view._loaded_text:
            self.timer = GLib.timeout_add(EDIT_QUIET_MS, self.start)

    def start(self):
        self.timer = 0
        if not self.active():
            return False
        d, v = self.desk, self.view
        text = v.editor_text()
        item = d.playlist.current
        title = v.piece_name.get_text().strip() or item["label"]
        self.message("Checking edit…")
        cancel = self.cancel = Event()
        chant = d.chant_choice.selected if d.chant_choice.key else None
        recording = d.recordings.get(item["song"], item["song"])
        if v._version:
            recording = d.versions.details.get(v._version, {}).get("lead", recording)
        active_path = d.active_path
        testing = tuple(d.test.active)
        if d.test.assigned and all(testing[lane] for lane in d.test.assigned):
            testing = (True,) * 4
        job = self.job = self.pool.submit(
            build, text, title, v.catalog.directory(v._piece), v._loaded_text, v._version, recording,
            active_path, d.selected_mix[2].startswith("stripped"), chant, testing, cancel, d.two_player, d.repeat_fill)

        def ready():
            if d.closed or self.job is not job:
                return False
            self.job = None
            if not self.active() or d.playlist.current is not item or v.editor_text() != text:
                self.message()
                return False
            try:
                edit = job.result()
                if edit is None:
                    # Comments, whitespace and metadata change the document only.
                    v._loaded_text = text
                    self.message()
                    return False
                if edit.songs and (active_path != d.active_path or d.pending or d.loading or d.actions or
                                   chant != (d.chant_choice.selected if d.chant_choice.key else None)):
                    self.changed()
                    return False
                events = plugin_controls.performance_cues(d, edit.songs or d.builder_songs, edit.events)
                if not plugin_controls.ready(d, events):
                    self.job = job
                    GLib.timeout_add(30, ready)
                    return False
                cues = MicCues(d, events)
                if edit.songs:
                    builder.install_scores(d.audio, edit.songs)
                self.stage(edit, cues, item, text)
            except Exception as exc:
                self.message(str(exc) or type(exc).__name__, error=True)
            return False
        job.add_done_callback(lambda _: GLib.idle_add(ready))
        return False

    def stage(self, edit, cues, item, text):
        d = self.desk
        playing = d.audio.call("playing")
        token = None
        if edit.songs:
            plan = Replacement(d, edit)
            plan.prepare(d, edit)
        else:
            plan = None
        edge = (d.master_clock.next_edge(d.scheduling_time(), .25)
                if playing and d.master_clock is not None else d.elapsed())
        if playing and not d.backing["loop"] and edge >= d.duration:
            self.message("End of song · press Play to hear the edit")
            return
        if plan:
            token = plan.launch(d, edge, playing)
        self.staged = (token, edge, item, text, edit, cues, plan)
        self.message("Applying on the next beat…")
        self.sync()

    def sync(self):
        if not self.staged:
            return
        d, v = self.desk, self.view
        token, edge, item, text, edit, cues, plan = self.staged
        if token is not None:
            if d.audio.call("active") != token:
                return
        elif d.audio.call("playing") and d.elapsed() < edge:
            return
        self.staged = None
        if d.playlist.current is not item or d.closed:
            return
        try:
            if plan:
                plan.commit(d, edit, cues)
                v._version = item["version"] = plan.version
                item.pop("liveCues", None)
                item["pieceText"] = None
                v.cache_take(v._piece, text, plan.version)
            else:
                prev = d.session.get("builder_previous_mix")
                lanes = prev["lanes"] if isinstance(prev, dict) and "lanes" in prev else [{} for _ in range(4)]
                cues.replace(d.version_rack, lanes, d.sections.position())
                # Keep unsaved previews out of the file and its immutable cached take.
                item.update(liveCues=edit.events, pieceText=text)
        except Exception as exc:
            self.message(str(exc) or type(exc).__name__, error=True)
            return
        v._loaded_text = text
        item["piece"] = v._piece
        self.message()
        d.save()


class Replacement:
    """Stage a complete set of panes and the backing before publishing a launch."""
    def __init__(self, d, edit):
        from section_controls import PassageClocks
        take = self.take = next(iter(edit.songs.values()))
        self.version = take["builderVersion"]
        self.loops = backing_loops(edit.songs)
        self.slot = d.playing_slot
        self.mode = d.selected_mix[2]
        self.seconds = len(edit.bed) / 96000 if edit.bed is not None else d.source_seconds
        self.panes = {}
        old = next(iter(d.builder_songs.values()), {})
        span = take.get("repeatForever")
        stops = take.get("okeSections", ())
        holds = take.get("okeHolds", ())
        old_holds = old.get("okeHolds", ())
        self.released_holds = set(d.sections.released_holds) if holds == old_holds else set()
        self.active_hold = None
        if span == old.get("repeatForever"):
            # Keep the operator's loop choice if its musical boundaries survive.
            span = d.sections.window_span
            if span and span != take.get("repeatForever"):
                matched_hold = next((i for i, h in enumerate(holds) if (h.start, h.end) == (span.start, span.end)), None)
                if matched_hold is not None:
                    span = holds[matched_hold]
                    self.active_hold = matched_hold
                else:
                    span = next((s for s in stops if (s.start, s.end) == (span.start, span.end)), None)
        self.window = PassageClocks(self.version, stops, span, holds)
        for key, song in edit.songs.items():
            region = self.loops[key]["full"].region(song, self.seconds)
            region["loop"] = False
            region = self.window.limit(region, self.seconds)
            if region["end"] <= region["start"]:
                raise ValueError("The new loop has no playable audio")
            clock = self.window.clock(region, grid_position(region, region["start"]))
            self.panes[song["builderMic"]] = key, "full", clock
        if self.slot not in self.panes:
            self.slot = next(iter(self.panes))
        self.key, _, self.clock = self.panes[self.slot]

    def prepare(self, d, edit):
        if not d.audio.prepare_track(edit.bed, None, self.clock.region):
            raise ValueError("The new backing is unavailable")
        if edit.bed is not None:
            if edit.stems:
                d.audio.stage_backing_stems([(pcm, meta["isDrums"]) for meta, pcm in edit.stems])
                for s_idx, (meta, _pcm) in enumerate(edit.stems):
                    if meta.get("obp"):
                        d.audio.stage_stem_partials(s_idx, meta["obp"])
                    if meta.get("midi") and not meta.get("isDrums"):
                        from backing_instruments import load_stem_midi_notes
                        notes = load_stem_midi_notes(Path(meta["midi"]), meta.get("id", ""), meta.get("label", ""))
                        if notes:
                            d.audio.stage_stem_midi(s_idx, notes)
                d.instruments.set_stems([meta for meta, _ in edit.stems], song_key=self.key)
            else:
                d.instruments.set_stems([], song_key=self.key)
        d.audio.call("stage_lane", self.slot - 1)
        d.audio.call("stage_backing_enabled", d.backing_slot is not None)
        d.audio.call("stage_backing_mix", self.mode != "carrier", self.mode in ("carrier", "stripped_midi"))
        d.audio.call("stage_clock", *d.audio.clock_args(self.clock))

    def launch(self, d, edge, playing):
        elapsed = edge % d.duration if d.backing["loop"] and d.duration > 0 else edge
        region = self.clock.region
        pos = d.backing["start"] + elapsed - region["start"]
        if not 0 <= pos < region["end"] - region["start"]:
            pos = 0.
        token = d.audio.call("launch_at", round(edge * 48000) if playing else -1, round(pos * 48000))
        if not token:
            raise ValueError("Playback moved during the edit. Try again.")
        return token

    def commit(self, d, edit, cues):
        # Preserve the live mix under the new immutable take. Written robot
        # blend changes take precedence over a recalled wet/source dial.
        rack = d.version_rack
        rack.capture()
        for name in ("version_sounds", "version_robots", "version_midi"):
            bank = d.session.get(name, {})
            if rack.scope in bank:
                bank[self.version] = deepcopy(bank[rack.scope])
        for song in edit.songs.values():
            mic = song["builderMic"]
            old = d.songs.get(d.strips[mic-1]["lyrics"], {})
            if old.get("builderBlends") != song.get("builderBlends"):
                values = d.session.get("version_sounds", {}).get(self.version, {})
                for key in ("vocoder.0", "tal_source_level"):
                    values.pop(f"mic.{mic}.{key}", None)
        # Most edits change only the score, backing level or lyric range.
        # Preserve the actual running effects, even if a fader moved after build.
        def roles(songs):
            fields = ("builderLead", "builderMicVoice", "builderGlobalVoice", "builderRobotDefault",
                      "leadVocalMode", "leadVocalEngine", "performanceControls")
            return {s["builderMic"]: (tuple(s.get(k) for k in fields),
                    next((v for v in s.get("builderBlends", ()) if v is not None), None))
                    for s in songs.values()}
        same_roles = (d.backing is not None and d.backing.get("builderVersion") == rack.scope
                      and roles(d.builder_songs) == roles(edit.songs))
        if same_roles:
            prev = d.session.get("builder_previous_mix")
            lanes = prev["lanes"] if isinstance(prev, dict) and "lanes" in prev else [{} for _ in range(4)]
            rack.scope = self.version
            maps = d.midi_map.maps
            maps.use_version(d.session.setdefault("version_midi", {}).setdefault(self.version, {}), rack.active)
            for song in edit.songs.values():
                lane = song["builderMic"] - 1
                old = d.songs.get(d.strips[lane]["lyrics"], {})
                for name in ("robotVoice", "robotFallback"):
                    if name in old:
                        song[name] = old[name]
                if song.get("builderDuetHold") and not old.get("builderDuetHold"):
                    lanes[lane].setdefault("midi_hold", d.strips[lane]["midi_hold"])
                    if (lane, "midi_hold") not in cues.tracks:
                        d.strips[lane]["midi_hold"] = True
        else:
            tempo, slot = d.tempo.get_value(), d.active_source_slot
            lanes, robot_mixes = d.begin_builder_mix(self.version, edit.songs)
            d.tempo.set_value(tempo)
            d.active_source_slot = slot
        # Built mic keys are independent full-song families. Avoid scanning
        # the whole library on the beat or touching the text buffer.
        for key in d.builder_songs:
            d.loops.pop(key, None)
            d.song_families.pop(key, None)
            d.section_menus.pop(key, None)
        d.loops.update(self.loops)
        d.song_families.update({key: key for key in edit.songs})
        d.master_clock, d.backing = self.clock, self.clock.region
        d.playing_slot = self.slot
        d.slot_clocks = self.panes
        d.active_path, d.source_seconds = edit.path, self.seconds
        d.active_assignment = self.key
        d.shown_source = self.slot, self.key
        d.selected_mix = self.key, "full", self.mode
        d.duration = d.backing["end"] - d.backing["start"]
        d.updating = True
        d.seek.set_range(0, d.duration)
        d.updating = False
        builder.assign_singers(d, edit.songs, live=True, keep_mix=same_roles)
        d.sections.released_holds = set(self.released_holds)
        d.sections.active_hold = self.active_hold
        d.sections.window_span = self.window.window_span
        d.sections.syncing = True
        d.sections.loop.set_active(bool(d.sections.window_span))
        d.sections.syncing = False
        d.sections._sync_hold_ui()
        d.chant_choice.reset(edit.songs, selected=edit.chant)
        d.test.dry_sources.update(edit.pcm)
        d.configure()
        if not same_roles:
            backing = tuple(s["builderMic"] for s in edit.songs.values() if not s["builderLead"])
            rack.select(self.version, self.take["performanceControls"], backing_mics=backing, robot_mixes=robot_mixes)
        cues.replace(rack, lanes, d.sections.position())
        d.update_pane_audio()
        all_testing = d.test.assigned and all(d.test.active[lane] for lane in d.test.assigned)
        enabled = [False] * 4
        for song in edit.songs.values():
            lane = song["builderMic"]-1
            if song.get("continuousGuide") or song.get("recordedPhrases"):
                enabled[lane] = bool(all_testing or d.test.active[lane])
        if enabled != d.test.active:
            d.test.set_inputs(enabled, start=False)
        else:
            d.test.refresh()
