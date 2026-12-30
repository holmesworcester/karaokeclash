"""Playback queue and transport stepping for the Compose playlist."""
from uuid import uuid4

from gi.repository import GLib, Gtk


class PerformancePlaylist:
    """Playback controller backing Prev / Next and the Compose playlist view."""

    def __init__(self, desk):
        self.desk = desk
        self.state = desk.session.setdefault("playlist", {"entries": [], "current": None})
        self.ended = False
        self.queued_advance = None  # (target_id, trigger_bar) for quantized barline advance
        self.compiling = {}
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

    @property
    def auto_advance(self):
        return bool(self.state.get("autoAdvance", False))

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

    def prepare_node(self, item):
        """An uncached node must play its arrangement, including on automatic advance."""
        import oke
        d = self.desk
        ident, text, piece = item["id"], item["pieceText"], item["piece"]
        if ident in self.compiling:
            return
        directory = d.compose_view.catalog.directory(piece)
        job = self.compiling[ident] = d.pool.submit(oke.save_text, text, item["label"],
                                                  desk_render=True, directory=directory)

        def ready():
            self.compiling.pop(ident, None)
            if d.closed or item is not self.item_by_id(ident) or text != item.get("pieceText"):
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
            elif item is self.next_item:
                d.prestage_version(draft["id"])
            self._notify()
            return False

        job.add_done_callback(lambda _: GLib.idle_add(ready))

    def prestage_next(self):
        """Warm the next queued built version in the background so transitions never stall."""
        nxt = self.next_item
        if nxt and nxt.get("version") and hasattr(self.desk, "prestage_version"):
            self.desk.prestage_version(nxt["version"])
        elif nxt and nxt.get("graphMeta") and nxt.get("pieceText"):
            self.prepare_node(nxt)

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
        self.queued_advance = (nxt["id"], float(next_bar))
        d.info = f"Next at bar {next_bar} · {nxt['label']}"
        return True

    def check_queued_advance(self):
        """Fire a quantized barline advance as soon as the conductor reaches its target downbeat."""
        if not self.queued_advance:
            return False
        target_id, trigger_bar = self.queued_advance
        d = self.desk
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
        self.state["current"] = ident
        self.desk.load_playlist_item(item, play)
        self.prestage_next()
        self.desk.save()
        self._notify()

    def step(self, direction, play=None):
        i = self.index(self.state["current"])
        # Read the audio clock directly so a second press works before the UI ticks.
        if direction < 0 and self.desk.ready and (i in (None, 0) or self.desk.playhead_position() >= 3):
            self.desk.seek_to(0)
            return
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
        if (self.state["current"] and not self.ended and d.ready and d.backing and not d.backing["loop"]
                and not d.loading and not d.pending and not d.audio.call("playing")
                and round(d.elapsed() * 48000) >= round(d.duration * 48000)):
            self.ended = True
            if self.auto_advance and self.next_item is not None:
                self.activate(self.next_item["id"], True)
