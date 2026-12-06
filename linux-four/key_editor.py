"""Edit corrections on the loaded backing file's own clock."""
from gi.repository import Gtk

from song_key import UNKNOWN, audio_stamp, key_timeline, save_key_change


def time_label(ms):
    minutes, remainder = divmod(ms, 60000)
    return f"{minutes}:{remainder / 1000:06.3f}"


class KeyEditor(Gtk.Dialog):
    def __init__(self, parent, song, duration_ms, playhead_ms):
        super().__init__(title="Edit song keys", transient_for=parent, modal=True)
        self.song = song
        self.audio = song.get("keyChangeBacking", song["carrierBacking"])
        self.stamp = audio_stamp(self.audio)
        self.duration_ms = duration_ms
        self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        self.add_button("Save", Gtk.ResponseType.OK)
        grid = Gtk.Grid(column_spacing=10, row_spacing=8, margin=12)
        self.get_content_area().add(grid)
        grid.attach(Gtk.Label(label=song.get("label") or song["id"], xalign=0), 0, 0, 2, 1)
        self.passage = Gtk.ComboBoxText()
        self.start = self.time_input()
        self.end = self.time_input()
        self.choice = Gtk.ComboBoxText()
        self.choice.append("auto", "Use automatic key")
        self.choice.append(UNKNOWN, "Chromatic")
        choices = {UNKNOWN}
        for mode in ("major", "minor", "Dorian", "Mixolydian"):
            for root in "C Db D Eb E F Gb G Ab A Bb B".split():
                key = f"{root} {mode}"
                self.choice.append(key, key)
                choices.add(key)
        for key in sorted({c["key"] for c in song.get("keyChanges", [])} - choices):
            self.choice.append(key, key)
        for row, (label, widget) in enumerate((("Passage", self.passage), ("Start (seconds)", self.start),
                                                ("End (seconds)", self.end), ("Key", self.choice)), 1):
            grid.attach(Gtk.Label(label=label, xalign=0), 0, row, 1, 1)
            grid.attach(widget, 1, row, 1, 1)
        self.message = Gtk.Label(xalign=0)
        grid.attach(self.message, 0, 5, 2, 1)
        sections = key_timeline(song, duration_ms)
        playhead = min(max(playhead_ms, 0), duration_ms - 1)
        now = next(s for s in sections if s["startMs"] <= playhead < s["endMs"])
        self.spans = [dict(now, startMs=playhead), *sections]
        for i, section in enumerate(self.spans):
            prefix = "From playhead · " if i == 0 else ""
            key = section["key"] or "Chromatic"
            self.passage.append_text(f'{prefix}{time_label(section["startMs"])}–{time_label(section["endMs"])}'
                                     f' · {key} ({section["source"]})')
        self.passage.connect("changed", self.select)
        self.passage.set_active(0)
        self.show_all()

    def time_input(self):
        spin = Gtk.SpinButton.new_with_range(0, self.duration_ms / 1000, .001)
        spin.set_digits(3)
        spin.set_numeric(True)
        return spin

    def select(self, combo):
        section = self.spans[combo.get_active()]
        self.start.set_value(section["startMs"] / 1000)
        self.end.set_value(section["endMs"] / 1000)
        if section["source"] != "edited" or not self.choice.set_active_id(section["key"]):
            self.choice.set_active_id("auto")

    def apply(self):
        self.start.update()
        self.end.update()
        start, end = [round(widget.get_value() * 1000) for widget in (self.start, self.end)]
        key = self.choice.get_active_id()
        if not self.audio.samefile(self.song["carrierBacking"]):
            raise ValueError("The backing changed. Reopen the key editor.")
        return save_key_change(self.audio, self.stamp, self.duration_ms, start, end, None if key == "auto" else key)
