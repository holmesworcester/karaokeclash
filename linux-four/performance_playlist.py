"""Playback queue and transport stepping for the Compose playlist."""
from uuid import uuid4

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

import desk_cues


class PerformancePlaylist:
    """Playback controller backing Prev / Next and the Compose playlist view."""

    def __init__(self, desk):
        self.desk = desk
        self.state = desk.session.setdefault("playlist", {"entries": [], "current": None})
        self.ended = False
        self.queued_advance = None  # (target_id, trigger_bar) for quantized barline advance
        self.armed_cue_out = None   # dict describing armed Cue-Out exit to next_item
        self.compiling = {}
        self._compiling_bg = set()
        self.controls = {}
        self.on_change = None

    def _notify(self):
        if self.on_change:
            self.on_change()

    def add_button(self, box, ident, label, action, icon=None):
        control = (Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.BUTTON)
                   if icon else Gtk.Button(label=label))
        control.set_name("playlist." + ident)
        control.set_tooltip_text(label)
        control.get_accessible().set_name(label)
        control.connect("clicked", lambda *_: action())
        self.controls[ident] = control
        box.pack_start(control, False, False, 0)
        return control

    @property
    def entries(self):
        return self.state["entries"]

    def index(self, ident):
        return next((i for i, row in enumerate(self.entries) if row["id"] == ident), None)

    def item_by_id(self, ident):
        i = self.index(ident)
        return self.entries[i] if i is not None else None

    @property
    def current(self):
        i = self.index(self.state["current"])
        return self.entries[i] if i is not None else None

    @property
    def next_item(self):
        i = self.index(self.state["current"])
        if i is None or i + 1 >= len(self.entries):
            return None
        return self.entries[i + 1]

    def upcoming_items(self, count=2):
        i = self.index(self.state["current"])
        if i is None:
            return []
        return self.entries[i + 1:i + 1 + count]

    @property
    def auto_advance(self):
        return bool(self.state.get("autoAdvance", True))

    @auto_advance.setter
    def auto_advance(self, enabled):
        self.state["autoAdvance"] = bool(enabled)
        self.desk.save()
        if enabled:
            self.prestage_next()
        self._notify()

    def insert_mix(self, entries, position, *, play):
        """Keep the existing queue. A graph may be queued more than once."""
        pos = len(self.entries) if position is None else position
        self.entries[pos:pos] = [dict(item, id=uuid4().hex) for item in entries]
        if play:
            self.state["autoAdvance"] = True
            self.activate(self.entries[pos]["id"], True)
        else:
            self.desk.save()
            self.prestage_next()
            self._notify()

    def prepare_node(self, item, *, background=False):
        """An uncached node must play its arrangement, including on automatic advance."""
        import oke
        d = self.desk
        ident, text, piece = item["id"], item["pieceText"], item["piece"]
        existing = self.compiling.get(ident)
        if existing is not None:
            # If the operator just skipped to a node that is still queued on the
            # background pre-stage pool, cancel the queued job and promote it to
            # the foreground playback pool immediately.
            if not background and ident in self._compiling_bg and existing.cancel():
                self.compiling.pop(ident, None)
                self._compiling_bg.discard(ident)
            else:
                return
        directory = d.compose_view.catalog.directory(piece)
        executor = (getattr(d, "prestage_pool", None) or d.pool) if background else d.pool
        job = self.compiling[ident] = executor.submit(oke.save_text, text, item["label"],
                                                      desk_render=True, directory=directory)
        if background:
            self._compiling_bg.add(ident)

        def ready():
            if self.compiling.get(ident) is not job:
                return False
            self.compiling.pop(ident, None)
            self._compiling_bg.discard(ident)
            if job.cancelled() or d.closed or item is not self.item_by_id(ident) or text != item.get("pieceText"):
                return False
            current = item is self.current and d.preparing_version == d.builder_request
            try:
                draft = job.result()
            except Exception as error:
                if current:
                    d.preparing_version = None
                d.info = f"Check {item['label']} · {error}"
                return False
            item.update(version=draft["id"], song=d.compose_view.catalog.by_id.get(draft["song"], draft["song"]))
            d.compose_view.cache_take(piece, text, draft["id"])
            d.save()
            if current:
                d.load_built_version(draft["id"], playlist=True, play=d.version_autoplay)
            elif item in self.upcoming_items(4) and hasattr(d, "prestage_version"):
                d.prestage_version(draft["id"])
            self._notify()
            self.warm_ahead()
            return False

        job.add_done_callback(lambda _: GLib.idle_add(ready))

    @staticmethod
    def needs_arrange(item):
        """True when a queued playlist entry is an uncached .oke arrangement."""
        return bool(
            item
            and not item.get("version")
            and (item.get("pieceText") or "").strip()
            and (item.get("graphMeta") or item.get("piece") is not None or item.get("merged"))
        )

    def _prestage_entry(self, item):
        if not item:
            return
        if item.get("version") and hasattr(self.desk, "prestage_version"):
            self.desk.prestage_version(item["version"])
        elif self.needs_arrange(item):
            self.prepare_node(item, background=True)
        elif item.get("song") and hasattr(self.desk, "prestage_song_audio"):
            self.desk.prestage_song_audio(item["song"])

    def prestage_next(self):
        """Warm the next queued item in the background so transitions never stall."""
        self._prestage_entry(self.next_item)

    def warm_ahead(self):
        """After the active song is ready, pre-stage the next 4 cached songs and compile upcoming arrangements."""
        d = self.desk
        if (getattr(d, "closed", False)
                or getattr(d, "preparing_version", None) is not None
                or getattr(d, "loading", None) is not None):
            return
        for item in self.upcoming_items(4):
            if item.get("version") and hasattr(d, "prestage_version"):
                d.prestage_version(item["version"])
            elif not self.needs_arrange(item) and item.get("song") and hasattr(d, "prestage_song_audio"):
                d.prestage_song_audio(item["song"])
        # Quietly compile the next uncached arrangement one at a time on prestage_pool
        # so rapid skipping deeper into a playlist hits cached versions without flooding CPU.
        if self._compiling_bg:
            return
        i = self.index(self.state["current"])
        if i is None:
            return
        for item in self.entries[i + 1:]:
            if self.needs_arrange(item):
                self.prepare_node(item, background=True)
                break

    def advance_quantized(self):
        """Arm a downbeat-aligned advance to the next playlist entry (or jump immediately if paused)."""
        nxt = self.next_item
        if not nxt:
            return False
        d = self.desk
        self.prestage_next()
        playing = bool(d.ready and d.audio.call("playing"))
        if not playing or not getattr(d, "master_clock", None):
            self.queued_advance = None
            self.activate(nxt["id"], playing)
            return True
        next_bar = int(d.conductor_bar()) + 1
        if hasattr(d, "arm_seamless_transition") and d.arm_seamless_transition(nxt, boundary_bar=float(next_bar)):
            self.queued_advance = None
            d.info = f"Next at bar {next_bar} · {nxt['label']}"
            return True
        self.queued_advance = (nxt["id"], float(next_bar))
        d.info = f"Next at bar {next_bar} · {nxt['label']}"
        return True

    def cancel_cue_out(self):
        """Clear any armed Cue-Out transition."""
        was = self.armed_cue_out is not None
        self.armed_cue_out = None
        if hasattr(self.desk, "_cancel_handoff"):
            self.desk._cancel_handoff()
        if was and hasattr(self.desk, "compose_view"):
            self.desk.compose_view._update_cue_states()
        return was

    def arm_cue_out(self, cue, target_item=None):
        """Arm an exit at `cue` (bar / time_sec) into `target_item` (default: next_item)."""
        d = self.desk
        cur = self.current
        nxt = target_item or self.next_item
        if not cur or not nxt or not cue:
            return False
        self.prestage_next()
        if hasattr(d, "_cancel_handoff"):
            d._cancel_handoff()
        bar = int(cue.get("bar") or 1)
        exit_sec = desk_cues.cue_target_seconds(d, getattr(d, "backing", None), cue)
        # Convert exit_sec to the live master_clock bar when available (for sample-exact launch_at)
        boundary_bar = None
        mc = getattr(d, "master_clock", None)
        if mc is not None and exit_sec > 0.0:
            boundary_bar = float(mc.bar(exit_sec))
        short_lbl = desk_cues.short_cue_label(cue, "out")
        self.armed_cue_out = dict(
            item_id=cur["id"],
            target_id=nxt["id"],
            bar=bar,
            time_sec=exit_sec,
            boundary_bar=boundary_bar,
            label=short_lbl,
            handoff_armed=False,
        )
        # Try sample-exact native barline handoff right away if next song is already pre-staged
        if (boundary_bar is not None and hasattr(d, "arm_seamless_transition")
                and d.arm_seamless_transition(nxt, boundary_bar=boundary_bar)):
            self.armed_cue_out["handoff_armed"] = True
        d.info = f"Skip armed · out at {short_lbl} → {nxt['label']}"
        if hasattr(d, "compose_view"):
            d.compose_view._update_cue_states()
        return True

    def check_queued_advance(self):
        """Fire a quantized barline or armed Cue-Out advance when the playhead reaches its target."""
        d = self.desk
        if self.armed_cue_out:
            arm = self.armed_cue_out
            cur = self.current
            if not cur or cur.get("id") != arm["item_id"] or self.index(arm["target_id"]) is None:
                self.armed_cue_out = None
            elif d.ready and d.audio.call("playing"):
                pos = float(d.playhead_position())
                cur_bar = desk_cues.current_song_bar(d)
                # Upgrade to native sample-exact handoff once next track finishes pre-staging
                if (not arm.get("handoff_armed") and arm.get("boundary_bar") is not None
                        and getattr(d, "_pending_handoff", None) is None
                        and hasattr(d, "arm_seamless_transition")):
                    nxt = self.item_by_id(arm["target_id"])
                    if nxt and d.arm_seamless_transition(nxt, boundary_bar=arm["boundary_bar"]):
                        arm["handoff_armed"] = True
                # If native handoff isn't armed (e.g. uncached/synthetic), trigger cleanly right on the cue point!
                if not arm.get("handoff_armed"):
                    hit_sec = arm["time_sec"] > 0.0 and pos + 0.03 >= arm["time_sec"]
                    hit_bar = cur_bar > 0.0 and cur_bar >= float(arm["bar"]) + 0.96
                    if hit_sec or hit_bar:
                        target_id = arm["target_id"]
                        self.armed_cue_out = None
                        self.activate(target_id, True)
                        return True
        if not self.queued_advance:
            return False
        target_id, trigger_bar = self.queued_advance
        if not d.ready or not getattr(d, "master_clock", None) or not d.audio.call("playing"):
            return False
        if d.conductor_bar() + 1e-4 >= trigger_bar:
            self.queued_advance = None
            if self.index(target_id) is not None:
                self.activate(target_id, True)
                return True
        return False

    def enqueue(self, key, position=None, *, version=None, piece=None, title=None,
                text=None, source_title=None, bpm=None):
        song = self.desk.songs.get(key) or self.desk.versions.extra.get(key)
        if not song and not piece and text is None:
            return False
        label = title or (song["title"] if song else "Untitled mix")
        resolved_version = self.desk.versions.default(key) if version is None and song else (version or "")
        item = dict(
            id=uuid4().hex,
            song=key,
            label=label,
            targets={},
            version=resolved_version,
            piece=piece,
            pieceTitle=title,
            pieceText=text,
            sourceTitle=source_title or (song["title"] if song else label),
            bpm=bpm if bpm is not None else (song.get("bpm") if song else None),
        )
        self.entries.insert(len(self.entries) if position is None else max(0, min(len(self.entries), position)), item)
        self.desk.save()
        if self.current is not None:
            self.prestage_next()
            self.warm_ahead()
        self._notify()
        return item

    def insert_item(self, item, position=None):
        item = dict(item)
        item.setdefault("id", uuid4().hex)
        item.setdefault("targets", {})
        item.setdefault("version", "")
        pos = len(self.entries) if position is None else max(0, min(len(self.entries), position))
        self.entries.insert(pos, item)
        self.desk.save()
        self._notify()
        return item

    def remove(self, ids):
        drop = set(ids)
        if not drop:
            return False
        cur_id = self.state.get("current")
        cur_idx = self.index(cur_id)
        remaining = [row for row in self.entries if row["id"] not in drop]
        if len(remaining) == len(self.entries):
            return False
        self.state["entries"] = remaining
        if cur_id in drop:
            if not remaining:
                self.state["current"] = None
                self.desk.load_playlist_item(None, False)
            else:
                next_idx = min(cur_idx if cur_idx is not None else 0, len(remaining) - 1)
                self.state["current"] = remaining[next_idx]["id"]
                self.desk.load_playlist_item(remaining[next_idx], False)
        self.desk.save()
        self._notify()
        return True

    def move(self, ident, target_index):
        src = self.index(ident)
        if src is None:
            return False
        target = max(0, min(len(self.entries) - 1, target_index))
        if src == target:
            return False
        row = self.entries.pop(src)
        self.entries.insert(target, row)
        self.desk.save()
        self._notify()
        return True

    def perform(self, song, version="", piece=None, title=None, text=None, *,
                replace_id=None, source_title=None, bpm=None):
        """Start an explicit choice without consulting the old per-song default."""
        record = self.desk.songs.get(song) or self.desk.versions.extra.get(song)
        if not record and not version:
            self.desk.info = "Recording unavailable"
            return False
        existing_idx = self.index(replace_id) if replace_id else None
        if existing_idx is None and self.current and (self.current.get("piece") or self.current["song"]) == (piece or song):
            existing_idx = self.index(self.state["current"])
        keep_id = self.entries[existing_idx]["id"] if existing_idx is not None else uuid4().hex
        src = source_title or (record["title"] if record else (title or "Untitled mix"))
        item = dict(
            id=keep_id,
            song=song,
            label=title or (record["title"] if record else "Untitled mix"),
            targets=self.entries[existing_idx].get("targets", {}) if existing_idx is not None else {},
            version=version,
            piece=piece,
            pieceTitle=title,
            pieceText=text,
            sourceTitle=src,
            bpm=bpm if bpm is not None else (record.get("bpm") if record else None),
        )
        if existing_idx is not None:
            self.entries[existing_idx] = item
        else:
            self.entries.append(item)
        self.activate(item["id"], True)
        return True

    def clear(self):
        if self.current:
            self.desk.load_playlist_item(None, False)
        self.state.update(entries=[], current=None)
        self.desk.save()
        self._notify()

    def activate(self, ident, play):
        i = self.index(ident)
        if i is None:
            return
        item = self.entries[i]
        self.ended = False
        self.queued_advance = None
        self.armed_cue_out = None
        self.state["current"] = ident
        self.desk.load_playlist_item(item, play)
        self.prestage_next()
        self.desk.save()
        self._notify()

    def step(self, direction, play=None):
        i = self.index(self.state["current"])
        # Read the audio clock directly so a second press works before the UI ticks.
        if direction < 0 and self.desk.ready and (i in (None, 0) or self.desk.playhead_position() >= 3):
            self.cancel_cue_out()
            self.desk.seek_to(0)
            return
        # Skip forward while playing: arm exit on the next upcoming Cue-Out point!
        # Pressing Skip a second time while already armed skips immediately.
        if direction > 0 and i is not None and i + 1 < len(self.entries):
            d = self.desk
            cur = self.entries[i]
            nxt = self.entries[i + 1]
            playing = bool(d.ready and d.audio.call("playing"))
            if playing and (self.armed_cue_out is None or self.armed_cue_out.get("item_id") != cur["id"]):
                cues = desk_cues.resolve_item_cues(d, cur)
                cur_bar = desk_cues.current_song_bar(d)
                cur_sec = float(d.playhead_position())
                next_out = desk_cues.next_upcoming_cue_out(
                    cues["cue_outs"], cur_bar, cur_sec, selected_bar=cur.get("cueOutBar")
                )
                if next_out is not None and self.arm_cue_out(next_out, nxt):
                    return
        self.cancel_cue_out()
        i = (0 if direction > 0 else len(self.entries) - 1) if i is None else i + direction
        if 0 <= i < len(self.entries):
            if play is None:
                desk = self.desk
                play = (desk.version_autoplay if desk.preparing_version == desk.builder_request
                        else desk.resume_playing or bool(desk.audio.call("playing")))
            self.activate(self.entries[i]["id"], play)

    def remember_assignment(self, lane, field, value):
        item = self.current
        modes = self.desk.session.setdefault("playlist_hear_modes", {})
        follow = field == "anchor" and isinstance(value, str) and value.startswith("mic:")
        if field == "anchor":
            if follow or value == "autotune":
                modes[str(lane)] = value
            elif not item or value == "natural":
                modes.pop(str(lane), None)
        if item:
            targets = item["targets"]
            lane_targets = targets.setdefault(str(lane), {})
            if follow:
                lane_targets.pop(field, None)
            else:
                lane_targets[field] = value

    def check_end(self):
        d = self.desk
        if getattr(d, "_pending_handoff", None) is not None:
            return
        if (self.state["current"] and not self.ended and d.ready and d.backing and not d.backing["loop"]
                and not d.loading and not d.pending and not d.audio.call("playing")
                and round(d.elapsed() * 48000) >= round(d.duration * 48000)):
            self.ended = True
            if self.auto_advance and self.next_item is not None:
                self.activate(self.next_item["id"], True)
