"""Route extracted rehearsal vocals through the live microphone effects."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

from gi.repository import Gtk

from test_singing import rehearsal_vocal


class TestMode:
    def __init__(self, desk):
        self.desk = desk
        self.pool = ThreadPoolExecutor(max_workers=4)
        self.jobs = {}
        self.dry_sources = {}
        self.keys = [None] * 4
        self.pending = [False] * 4
        self.messages = [""] * 4
        self.active = [False] * 4
        self.start_when_ready = False
        self.all_sticky = bool(desk.session.get("test_vocals_sticky", False))
        self._sticky_applied = None
        self.all_button = Gtk.ToggleButton(label="Test vocals")
        self.all_button.set_name("transport.test_vocals")
        self.all_button.set_tooltip_text("Play the assigned test singers together across songs. Use the mic faders and mutes to mix them.")
        self.all_button.set_sensitive(self.all_sticky)
        self.all_button.set_active(self.all_sticky)
        self.all_button.connect("toggled", self.toggle_all)
        self.updating = False
        self.assigned = []
        self.buttons = []
        for lane in range(4):
            button = Gtk.ToggleButton(label="Test vocal")
            button.set_name(f"mic.{lane+1}.test_vocal")
            button.set_tooltip_text("Play this pane’s assigned vocal through its mic effects")
            button.set_sensitive(False)
            button.connect("toggled", self.toggle, lane)
            self.buttons.append(button)
            desk.audio.call("test_level", lane, 1.0)
            if hasattr(desk, "midi_map"):
                desk.midi_map.register(button)
        if hasattr(desk, "midi_map"):
            desk.midi_map.register(self.all_button)

    def discard_recording(self, song_id):
        """A version may be reloaded with its original chant under the same mic ID."""
        self.dry_sources.pop(song_id, None)
        if song_id in self.jobs:
            job, cancel = self.jobs.pop(song_id)
            cancel.set()
            job.cancel()

    def _song_for_key(self, key):
        if not key:
            return None
        d = self.desk
        if hasattr(d, "chant_choice"):
            virtual = d.chant_choice.virtual_song(key)
            if virtual is not None:
                return virtual
        return d.songs.get(key)

    def song_key(self, lane):
        d = self.desk
        if lane not in d.active_mics:
            return None
        if hasattr(d, "chant_choice"):
            override = d.chant_choice.test_song(lane)
            if override is not None:
                return override[0]
        backing, _, _ = d.pane_transport(lane)
        song = d.stage.panes[lane].song_for(backing, None, d.strips[lane]["anchor"])
        if song and song.get("id") in d.songs:
            return song["id"]
        return None

    def set_sticky(self, enabled):
        enabled = bool(enabled)
        if not enabled:
            self._sticky_applied = None
        if self.all_sticky == enabled:
            return
        self.all_sticky = enabled
        self.desk.session["test_vocals_sticky"] = enabled
        self.desk.save()

    def apply_sticky(self):
        """Re-apply the sticky all-test-vocals toggle after a song or layout change."""
        if not self.all_sticky:
            return
        self._sticky_applied = None
        self.refresh()

    def toggle_all(self, button):
        if self.updating:
            return
        enabled = button.get_active()
        if enabled and self.assigned and not self.desk.open_audio():
            button.set_active(False)
            return
        self.set_sticky(enabled)
        self._sticky_applied = (
            (id(self.desk.backing), self.desk.active_mics)
            if enabled and self.desk.backing is not None else None
        )
        self.set_inputs(
            [enabled and i in self.assigned for i in range(4)],
            start=None if enabled and self.assigned else False,
        )

    def set_inputs(self, inputs, *, start=None):
        """Switch the input mask atomically."""
        self.updating = True
        try:
            for toggle, enabled in zip(self.buttons, inputs, strict=True):
                toggle.set_active(enabled)
        finally:
            self.updating = False
        if start is not None:
            self.start_when_ready = start
        self.apply()

    def toggle(self, button, lane):
        d = self.desk
        enabled = button.get_active()
        if enabled == self.active[lane]:
            return
        if enabled and not self.updating and (not self.song_key(lane) or not d.open_audio()):
            button.set_active(False)
            return
        self.active[lane] = enabled
        if enabled:
            d.overdub.test_started(lane)
            self.start_when_ready = not d.audio.call("playing")
        elif not any(self.active):
            self.start_when_ready = False
        if not self.updating:
            self.apply()

    def apply(self):
        # Bind every input before allowing a cached singer to start transport.
        d = self.desk
        d.audio.call("test_lanes", sum(1 << i for i, active in enumerate(self.active) if active))
        d.configure()
        self.refresh()

    def refresh(self):
        d = self.desk
        wanted = []
        worker_requests = []
        self.assigned = []
        for lane, strip in enumerate(d.strips):
            name = self.song_key(lane)
            song = self._song_for_key(name) or {}
            if song.get("continuousGuide") or song.get("recordedPhrases") or (
                    song.get("guide") and any(song.get("rows", {}).values())):
                self.assigned.append(lane)
            self.buttons[lane].set_sensitive(bool(name) or self.active[lane])
            if not self.active[lane]:
                name = None
            voice = strip["voice"]
            wanted.append(name if name else None)
            # Both inputs use this strip's live converter. Invalidate outstanding
            # packets when the operator switches between a test source and a mic.
            enabled = bool(name) and d.ready if self.active[lane] else d.mic_connected(lane) or d.overdub.playing(lane)
            worker_requests.append((voice, d.session.get("gpu_hops", 4), self.active[lane])
                                   if enabled and voice >= 3 else None)
        if self.all_sticky:
            token = (id(d.backing), d.active_mics) if d.backing is not None else None
            if token is not None and token != self._sticky_applied:
                self._sticky_applied = token
                wanted_mask = [i in self.assigned for i in range(4)]
                if wanted_mask != self.active:
                    self.set_inputs(wanted_mask, start=False)
                    return
        self.updating = True
        try:
            self.all_button.set_sensitive(bool(self.assigned) or any(self.active) or self.all_sticky)
            self.all_button.set_active(self.all_sticky or any(self.active))
            self.all_button.set_inconsistent(
                (self.all_sticky or any(self.active))
                and bool(self.assigned)
                and not all(self.active[i] for i in self.assigned)
            )
        finally:
            self.updating = False
        d.sync_character_workers(worker_requests)
        if any(self.active) and d.ready:
            songs = {key for key in wanted if key}
            for key in list(self.dry_sources):
                if key not in songs:
                    del self.dry_sources[key]
        for key in self.jobs.keys() - set(wanted):
            job, cancel = self.jobs.pop(key)
            cancel.set()
            job.cancel()
        for lane, key in enumerate(wanted):
            binding = (key, id(d.backing)) if key else None
            previous = self.keys[lane]
            if binding != previous:
                # A prepared replacement can be published atomically. Never
                # insert silence between the old singer and the new recording.
                if previous and previous[0] != key and key not in self.dry_sources:
                    d.audio.test_source(lane)
                self.keys[lane] = binding
                self.pending[lane] = bool(key)
                self.messages[lane] = "Preparing test vocal" if key else ""
            if not self.pending[lane]:
                continue
            song = self._song_for_key(key)
            if song is None:
                self.pending[lane] = False
                continue
            if key not in self.jobs and key not in self.dry_sources:
                cancel = Event()
                self.jobs[key] = self.pool.submit(rehearsal_vocal, song, cancel), cancel
            if d.ready and (key in self.dry_sources or self.jobs[key][0].done()):
                self.pending[lane] = False
                try:
                    if key in self.dry_sources:
                        pcm = self.dry_sources[key]
                    else:
                        pcm = self.jobs[key][0].result()
                        self.dry_sources[key] = pcm
                    d.audio.test_source(lane, pcm, song, d.backing)
                    self.messages[lane] = "Test vocal" if len(pcm) else "Instrumental"
                except Exception as error:
                    self.messages[lane] = f"Test vocal unavailable · {error}"
        warming = any(active and status.startswith("Warming GPU")
                      for active, status in zip(self.active, d.worker_status))
        if self.start_when_ready and d.ready and not any(self.pending) and not warming:
            self.start_when_ready = False
            if not d.audio.call("playing"):
                d.play_pause()

    def close(self):
        for job, cancel in self.jobs.values():
            cancel.set()
            job.cancel()
        self.pool.shutdown(wait=True, cancel_futures=True)
