"""Song assignment controls shared by the transport and the mic strips."""
import re

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk, Pango

from backing_loops import family_key
from playlist import Playlist, searchable

SONG = Gtk.TargetEntry.new("application/x-karaoke-song", Gtk.TargetFlags.SAME_APP, 0)

# Match a complete edition suffix so official subtitles and named mixes survive.
_EDITION = r"(?:original(?: studio)?(?: album)?|studio(?: album)?|album) (?:version|recording)"
_EDITION_SUFFIX = re.compile(rf"(?:\s*\({_EDITION}\)|\s*\[{_EDITION}\]|\s+[-–—]\s+{_EDITION})\s*$", re.I)


def context_key(event):
    return event.keyval == Gdk.KEY_Menu or (
        event.keyval == Gdk.KEY_F10 and event.state & Gdk.ModifierType.SHIFT_MASK)


def touch_context(widget, open_menu):
    gesture = Gtk.GestureLongPress.new(widget)
    # GTK starts a touch drag after its own hold delay. Open row actions first;
    # a moving finger still cancels the hold and drags normally.
    gesture.set_property("delay-factor", .7)
    gesture.set_touch_only(True)
    gesture.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)

    def held(gesture, x, y):
        if open_menu(x, y):
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)

    gesture.connect("pressed", held)
    return gesture


class SongLibrary(Playlist):
    def __init__(self, enqueue=None):
        super().__init__("Song library", "Search songs, artists or lyrics", lambda key: None)
        self.enqueue = enqueue
        self.open_actions = None
        self.search.set_name("library.search")
        self.rows.set_name("library.song")
        self.rows.set_activate_on_single_click(False)
        self.rows.connect("key-press-event", self.result_key)
        self.rows.connect("popup-menu", lambda *_: self.selected_menu())
        self.search.connect("activate", self.search_activate)

        self.browse_song = None
        self.request_rows = {}

    def selected_key(self):
        return getattr(self.rows.get_selected_row(), "key", None)

    def selected_menu(self):
        row = self.items.get(self.selected_key())
        if row and row.get_child_visible() and self.open_actions:
            return self.open_actions(row, row.get_allocated_width() // 2, row.get_allocated_height() // 2)
        return False

    def result_key(self, _, event):
        if context_key(event):
            return self.selected_menu()
        if self.enqueue and event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            return self.enqueue(self.selected_key())
        return False

    def search_activate(self, *_):
        key = self.selected_key() or next((k for k, row in self.items.items() if row.get_child_visible()), None)
        if self.enqueue and key:
            self.rows.select_row(self.items[key])
            self.enqueue(key)

    def show_requests(self, records, action):
        # Only user-visible changes rebuild a row, preserving an expanded prompt
        # while the worker moves between preparation stages.
        records = {job: {k: value[k] for k in ("source", "notes", "state")}
                   for job, value in records.items()}
        for job, row in list(self.request_rows.items()):
            if job not in records or row.record != records[job]:
                self.rows.remove(row)
                del self.request_rows[job]
        for job, record in records.items():
            if job in self.request_rows:
                continue
            state = record["state"]
            status = {"queued": "In progress", "running": "In progress", "failed": "Failed",
                      "cancelled": "Cancelled", "cancelling": "Stopping", "invalid": "Unavailable"}[state]
            row = Gtk.ListBoxRow(selectable=False, activatable=False)
            row.record = record
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            heading = Gtk.Box(spacing=5)
            title = Gtk.Label(label=record["source"], xalign=0, ellipsize=Pango.EllipsizeMode.END, width_chars=1)
            heading.pack_start(title, True, True, 0)
            badge = Gtk.Label(label=status)
            badge.get_style_context().add_class("dim-label")
            heading.pack_end(badge, False, False, 0)
            box.add(heading)
            details = Gtk.Box(spacing=3)
            notes = record["notes"]
            if notes:
                prompt = Gtk.Expander()
                preview = Gtk.Label(label=notes, xalign=0, ellipsize=Pango.EllipsizeMode.END,
                                    width_chars=1, max_width_chars=18)
                prompt.set_name("library.request." + job.name.replace("-", "_") + ".notes")
                prompt.set_label_widget(preview)
                prompt.set_label_fill(True)
                full = Gtk.Label(label=notes, xalign=0, wrap=True, selectable=True, max_width_chars=23)
                full.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
                prompt.add(full)
                prompt.connect("notify::expanded", lambda w, _, p=preview, n=notes:
                               p.set_text("Prompt" if w.get_expanded() else n))
                details.pack_start(prompt, True, True, 0)
            if state not in ("invalid", "cancelling"):
                again = state in ("failed", "cancelled")
                caption = "Retry" if again else "Cancel"
                control = Gtk.Button.new_from_icon_name("view-refresh-symbolic" if again else "window-close-symbolic",
                                                        Gtk.IconSize.MENU)
                control.set_name("library.request." + job.name.replace("-", "_") + "." + caption.lower())
                control.set_relief(Gtk.ReliefStyle.NONE)
                control.set_valign(Gtk.Align.START)
                control.get_accessible().set_name(caption)
                control.set_tooltip_text(caption + " import")
                control.connect("clicked", lambda _, j=job, st=state: action(j, st))
                details.pack_end(control, False, False, 0)
            box.add(details)
            description = "\n".join(filter(None, (record["source"], status, notes)))
            row.get_accessible().set_name(description)
            row.terms = searchable(description)
            row.add(box)
            self.rows.insert(row, 0)
            self.request_rows[job] = row
            row.show_all()

    def show_catalog(self, songs, loops, midi_available=None, extra=None, versions=None):
        entries = []
        for key in loops:
            song = songs[key]
            title = _EDITION_SUFFIX.sub("", song["title"]) or song["title"]
            entries.append((key, title, song.get("artist", ""), ""))
        entries.extend((key, song["title"], song["artist"], "") for key, song in (extra or {}).items())
        self.refill(sorted(entries, key=lambda row: (row[1].casefold(), row[2].casefold())))
        families = {}
        for key, song in songs.items():
            families.setdefault(family_key(song), []).append(song)
        for key, options in loops.items():
            row = self.items[key]
            # Index the already-loaded lyric sheets, including alternate cuts,
            # once per catalog refresh. Typing never reads a media file.
            editions = families[family_key(songs[key])]
            words = " ".join(word for song in editions for lines in song.get("rows", {}).values()
                             for phrase, _ in lines for word in phrase)
            row.terms += " " + searchable(songs[key]["title"] + " " + words)
            guide = any(song.get("guide") and song["guide"].is_file() for song in editions)
            midi = (midi_available(key) if midi_available is not None else bool(songs[key].get("score")))
            has_sections = any(option.startswith("section/") for option in options)
            self.features(row, guide, midi, has_sections)
            request = songs[key].get("importRequest")
            if request:
                prompt = request["notes"]
                row.terms += " " + searchable(request["source"] + " " + prompt)
                row.set_tooltip_text("\n".join(filter(None, (row.get_accessible().get_name(), request["source"], prompt))))
            estimate = songs[key].get("keyDetection", {})
            if "disagreesWith" in estimate:
                hint = f'Saved key: {estimate["disagreesWith"]} · Detected: {estimate["key"]} ({estimate["confidence"]:.0%})'
                row.set_tooltip_text("\n".join(filter(None, (row.get_tooltip_text(), hint))))
        for key, song in (extra or {}).items():
            row = self.items[key]
            row.terms += " " + searchable(song.get("words", ""))
            self.features(row, *song["available"])
        if versions:
            for key, row in self.items.items():
                row.terms += " " + searchable(" ".join(name for _, name, _ in versions(key)))
        self.rows.invalidate_filter()

    @staticmethod
    def features(row, vocals, midi, sections):
        box = row.get_child().get_child()
        box.set_orientation(Gtk.Orientation.HORIZONTAL)
        box.set_spacing(5)
        names = []
        for present, icon, label in ((vocals, "audio-input-microphone-symbolic", "Vocals"),
                                     (midi, "audio-x-generic-symbolic", "MIDI"),
                                     (sections, "view-list-symbolic", "Sections")):
            if present:
                image = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU)
                image.set_tooltip_text(label)
                box.pack_end(image, False, False, 0)
                image.show()
                names.append(label)
        description = " · ".join(names) or "Backing only"
        row.get_accessible().set_description(description)
        row.set_tooltip_text(row.get_accessible().get_name() + "\n" + description)

    def refill(self, entries):
        super().refill(entries)
        for key, row in self.items.items():
            # Imported song IDs can end in /full. Search the displayed song and artist.
            row.terms = searchable(row.get_accessible().get_name())
            for label in row.get_child().get_children():
                label.set_max_width_chars(28)
            source = Gtk.EventBox()
            content = row.get_child()
            row.remove(content)
            source.add(content)
            row.add(source)
            source.show_all()
            def context(x, y, r=row, widget=source):
                self.rows.select_row(r)
                return bool(self.open_actions and self.open_actions(widget, x, y))

            def press(_, event, r=row, show=context):
                if event.button == Gdk.BUTTON_SECONDARY:
                    return show(event.x, event.y)
                self.rows.select_row(r)
                return False

            source.connect("button-press-event", press)
            source.hold = touch_context(source, context)
            if self.enqueue:
                # Browsing a result is silent, including when it is already selected.
                gesture = Gtk.GestureMultiPress.new(source)
                gesture.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
                def released(g, n, x, y, k=key):
                    if n == 1 and self.browse_song:
                        self.browse_song(k)
                    elif n == 2:
                        self.enqueue(k)
                gesture.connect("released", released)
                source.tap = gesture
            source.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, [SONG], Gdk.DragAction.COPY)
            source.connect("drag-begin", self.show_drag_preview)
            source.connect("drag-data-get", self.drag_song, key)
        if self.words:
            self.filter()

    @staticmethod
    def show_drag_preview(source, context):
        # Render the song title and artist as they appear in the library.
        row = source.get_parent()
        width, height = row.get_allocated_width(), row.get_allocated_height()
        scale = row.get_scale_factor()
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width * scale, height * scale)
        surface.set_device_scale(scale, scale)
        cr = cairo.Context(surface)
        cr.set_source_rgb(0.98, 0.98, 0.96)
        cr.paint()
        row.draw(cr)
        cr.set_source_rgba(0.24, 0.33, 0.30, 0.75)
        cr.rectangle(0.5, 0.5, width - 1, height - 1)
        cr.set_line_width(1)
        cr.stroke()
        surface.set_device_offset(10 * scale, 8 * scale)
        Gtk.drag_set_icon_surface(context, surface)

    @staticmethod
    def drag_song(row, context, data, info, time, key):
        data.set(data.get_target(), 8, key.encode())


class SongTarget(Gtk.Button):
    def __init__(self, role, library, assign):
        super().__init__()
        self.role = role
        self.assign = assign
        self.caption = Gtk.Label(ellipsize=Pango.EllipsizeMode.END, max_width_chars=27)
        icons = {
            "Hear": "audio-input-microphone-symbolic",
            "See": "camera-video-symbolic",
            "Backing": "audio-x-generic-symbolic",
        }
        box = Gtk.Box(spacing=7, halign=Gtk.Align.CENTER)
        box.add(Gtk.Image.new_from_icon_name(icons[role], Gtk.IconSize.BUTTON))
        box.add(self.caption)
        self.add(box)
        style = Gtk.CssProvider()
        style.load_from_data(b"""
            button, button:hover, button:active {
                background-image: none;
                background-color: rgba(66, 95, 89, 0.07);
                border: 2px dashed #758a85;
                border-radius: 3px;
                box-shadow: none;
                text-shadow: none;
                min-width: 105px;
                min-height: 38px;
                padding: 4px 12px;
            }
            button:drop(active) {
                background-color: #c3e4d9;
                border-color: #245f4c;
            }
        """)
        self.get_style_context().add_provider(style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.show_assignment(None)
        self.connect("clicked", lambda *_: assign(library.current))
        self.drag_dest_set(Gtk.DestDefaults.ALL, [SONG], Gdk.DragAction.COPY)
        self.connect("drag-data-received", self.drop)

    def show_assignment(self, title):
        title = title or "Drag here"
        self.caption.set_text(title)
        self.get_accessible().set_name(f"{self.role} · {title}")
        self.set_tooltip_text(f"{self.role} · {title}\nDrop a song or select one in the library and click here.")

    def drop(self, widget, context, x, y, data, info, time):
        key = bytes(data.get_data() or b"").decode()
        Gtk.drag_finish(context, bool(self.assign(key)), False, time)
