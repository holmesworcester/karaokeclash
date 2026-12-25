"""Lightweight playback history and transport stepping for the Compose desk."""
from uuid import uuid4

from gi.repository import Gtk


class PerformancePlaylist:
    """Non-widget playback controller backing Prev / Next and Compose perform()."""

    def __init__(self, desk):
        self.desk = desk
        self.state = desk.session.setdefault("playlist", {"entries": [], "current": None})
        self.ended = False
        self.controls = {}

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

    @property
    def current(self):
        i = self.index(self.state["current"])
        return self.entries[i] if i is not None else None

    def enqueue(self, key, position=None):
        song = self.desk.songs.get(key) or self.desk.versions.extra.get(key)
        if not song:
            return False
        item = dict(id=uuid4().hex, song=key, label=song["title"], targets={},
                    version=self.desk.versions.default(key))
        self.entries.insert(len(self.entries) if position is None else position, item)
        self.desk.save()
        return True

    def perform(self, song, version="", piece=None, title=None, text=None):
        """Start an explicit choice without consulting the old per-song default."""
        record = self.desk.songs.get(song) or self.desk.versions.extra.get(song)
        if not record and not version:
            self.desk.info = "Recording unavailable"
            return False
        item = dict(id=uuid4().hex, song=song, label=title or record["title"],
                    targets={}, version=version, piece=piece, pieceTitle=title, pieceText=text)
        if self.current and (self.current.get("piece") or self.current["song"]) == (piece or song):
            self.entries[self.index(self.state["current"])] = item
        else:
            self.entries.append(item)
        self.activate(item["id"], True)
        return True

    def clear(self):
        if self.current:
            self.desk.load_playlist_item(None, False)
        self.state.update(entries=[], current=None)
        self.desk.save()

    def activate(self, ident, play):
        i = self.index(ident)
        if i is None:
            return
        item = self.entries[i]
        self.ended = False
        self.state["current"] = ident
        self.desk.load_playlist_item(item, play)
        self.desk.save()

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
        follow = field == "anchor" and value.startswith("mic:")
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
