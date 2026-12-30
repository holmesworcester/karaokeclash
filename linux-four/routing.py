"""Song assignment controls shared by the transport and the mic strips."""
from pathlib import Path
import re
from urllib.parse import unquote, urlparse

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk, Pango

from backing_loops import family_key
from clip_clock import recording_bpm
from playlist import Playlist, searchable

SONG = Gtk.TargetEntry.new("application/x-karaoke-song", Gtk.TargetFlags.SAME_APP, 0)

# Match a complete edition suffix so official subtitles and named mixes survive.
_EDITION = r"(?:original(?: studio)?(?: album)?|studio(?: album)?|album) (?:version|recording)"
_EDITION_SUFFIX = re.compile(rf"(?:\s*\({_EDITION}\)|\s*\[{_EDITION}\]|\s+[-–—]\s+{_EDITION})\s*$", re.I)
_AUDIO_EXTS = {".flac", ".wav", ".mp3", ".m4a", ".ogg", ".opus", ".aac", ".mp4", ".webm", ".mkv"}


def _request_display(source):
    """Extract a clean (title, artist) pair from a song query, URL, or local audio path."""
    text = (source or "").strip()
    if not text:
        return "Importing song", ""
    if "://" in text:
        parsed = urlparse(text)
        tail = unquote(Path(parsed.path).name)
        text = tail or parsed.netloc or text
    elif (text.startswith(("/", "~/", "./", "../"))
          or re.match(r"^[A-Za-z]:[\\/]", text)
          or Path(text).suffix.lower() in _AUDIO_EXTS):
        name = Path(text.replace("\\", "/")).name
        if name:
            text = name
    p = Path(text)
    if p.suffix.lower() in _AUDIO_EXTS and p.stem:
        text = p.stem
    # Split common "Artist - Title" format cleanly without showing raw filenames.
    for sep in (" - ", " – ", " — "):
        if sep in text:
            artist, title = text.split(sep, 1)
            artist, title = artist.strip(), title.strip()
            if artist and title:
                return _EDITION_SUFFIX.sub("", title) or title, artist
    return _EDITION_SUFFIX.sub("", text) or text, ""


class _InlineProgress(Gtk.DrawingArea):
    """Compact inline progress bar for the BPM column of an importing song row."""

    def __init__(self, fraction):
        super().__init__(valign=Gtk.Align.CENTER)
        self.fraction = max(0.05, min(1.0, float(fraction)))
        self.set_size_request(54, 12)
        self.connect("draw", self._draw)

    def _draw(self, widget, ctx):
        w, h = widget.get_allocated_width(), widget.get_allocated_height()
        bar_h = 4
        y = round((h - bar_h) / 2)
        pad = 6
        bw = max(8, w - 2 * pad)
        ctx.set_source_rgb(0x1D / 255, 0x20 / 255, 0x21 / 255)
        ctx.rectangle(pad, y, bw, bar_h)
        ctx.fill()
        ctx.set_source_rgb(0x8A / 255, 0x92 / 255, 0x90 / 255)
        ctx.rectangle(pad, y, max(3, round(bw * self.fraction)), bar_h)
        ctx.fill()
        return False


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


def sortable_column(view, column, index, sort_by, *args):
    """Reserve GTK's native arrow slot even when this column is inactive."""
    def clicked(column):
        # The actual rows are owned by the library list box or playback queue.
        # Run our sort instead of letting GTK reorder just the header's model.
        column.stop_emission_by_name("clicked")
        sort_by(column, *args)

    view.append_column(column)
    column.connect("clicked", clicked)
    column.set_sort_column_id(index)


class SongLibrary(Playlist):
    def __init__(self, enqueue=None):
        super().__init__("Song library", "", lambda key: None)
        self.enqueue = enqueue
        self.search.set_name("library.search")
        self.rows.set_name("library.song")
        self.rows.set_activate_on_single_click(False)
        self.rows.connect("key-press-event", self.result_key)
        self.search.connect("activate", self.search_activate)

        # Keep the list box for draggable song rows and expandable import jobs.
        # A separate GTK header stays visible while the results scroll.
        self.set_spacing(0)
        self.header = Gtk.TreeView(model=Gtk.ListStore(str, str, int, int, str), headers_visible=True, enable_search=False)
        self.header.get_accessible().set_name("Sort song library")
        self.star_column = Gtk.TreeViewColumn("★")
        self.star_column.set_alignment(.5)
        self.star_column.set_min_width(26)
        self.star_column.connect("notify::width", self.align_titles)
        self.title_column = Gtk.TreeViewColumn("Song")
        self.title_column.set_expand(True)
        self.title_column.set_min_width(72)
        self.title_column.connect("notify::width", self.align_titles)
        self.artist_column = Gtk.TreeViewColumn("Artist")
        self.artist_column.set_expand(True)
        self.artist_column.set_min_width(66)
        self.artist_column.connect("notify::width", self.align_titles)
        self.tags_column = Gtk.TreeViewColumn("Tags")
        self.tags_column.set_expand(True)
        self.tags_column.set_min_width(54)
        self.tags_column.connect("notify::width", self.align_titles)
        self.bpm_column = Gtk.TreeViewColumn("BPM")
        self.bpm_column.set_alignment(.5)
        self.bpm_column.set_min_width(48)
        self.bpm_column.connect("notify::width", self.align_titles)
        for index, column in enumerate((self.title_column, self.artist_column, self.bpm_column)):
            sortable_column(self.header, column, index, self.sort_by)
        for index, column in ((3, self.star_column), (4, self.tags_column)):
            column.connect("clicked", lambda col: (col.stop_emission_by_name("clicked"), self.sort_by(col)))
            column.set_sort_column_id(index)
        self._set_header_tooltips(False)
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroll.set_overlay_scrolling(True)
        self.pack_start(self.header, False, False, 0)
        self.reorder_child(self.header, 1)
        self.sort_column = None
        self.browse_song = None
        self.request_rows = {}

    def set_arrangements_mode(self, enabled):
        current = self.header.get_columns()
        if enabled:
            if self.star_column not in current:
                self.header.insert_column(self.star_column, 0)
            if self.tags_column not in current:
                self.header.insert_column(self.tags_column, 3)
        else:
            if self.star_column in current:
                self.header.remove_column(self.star_column)
            if self.tags_column in current:
                self.header.remove_column(self.tags_column)
            if self.sort_column in (self.star_column, self.tags_column):
                self.clear_sort()
        self.title_column.set_title("Source" if enabled else "Song")
        self.artist_column.set_title("Arrangement" if enabled else "Artist")
        self._set_header_tooltips(enabled)
        self.align_titles()

    def _set_header_tooltips(self, arrangements):
        tips = (
            (self.star_column, "Sort by approved and starred arrangements"),
            (self.title_column, "Sort by source song title" if arrangements else "Sort by song title"),
            (self.artist_column, "Sort by arrangement name" if arrangements else "Sort by artist name"),
            (self.tags_column, "Sort by arrangement tags"),
            (self.bpm_column, "Sort by tempo (BPM)"),
        )
        for column, tip in tips:
            button = column.get_button()
            if button is not None:
                button.set_tooltip_text(tip)

    def align_titles(self, *_):
        # Match header column widths cleanly in both Originals and Arrangements views
        # without letting filtered-out rows inflate the ListBox past the pane edge.
        in_arrangements = self.star_column in self.header.get_columns()
        title_w = max(1, self.title_column.get_width() - 5)  # Gap between cells.
        artist_w = max(1, self.artist_column.get_width() - 5)
        star_w = max(12, self.star_column.get_width() - 8)
        bpm_w = max(36, self.bpm_column.get_width() - 8)
        for row in (*self.items.values(), *self.request_rows.values()):
            is_arr = hasattr(row, "star_label")
            if is_arr:
                if in_arrangements:
                    row.star_label.set_size_request(star_w, -1)
                    if hasattr(row, "title_label"):
                        row.title_label.set_size_request(title_w, -1)
                    if getattr(row, "artist_label", None):
                        row.artist_label.set_size_request(artist_w, -1)
                    if hasattr(row, "bpm_label"):
                        row.bpm_label.set_size_request(bpm_w, -1)
                else:
                    row.star_label.set_size_request(-1, -1)
                    if hasattr(row, "title_label"):
                        row.title_label.set_size_request(-1, -1)
                    if getattr(row, "artist_label", None):
                        row.artist_label.set_size_request(-1, -1)
                    if hasattr(row, "bpm_label"):
                        row.bpm_label.set_size_request(-1, -1)
            else:
                if not in_arrangements:
                    if hasattr(row, "title_label"):
                        row.title_label.set_size_request(title_w, -1)
                    if hasattr(row, "bpm_label"):
                        row.bpm_label.set_size_request(bpm_w, -1)
                else:
                    if hasattr(row, "title_label"):
                        row.title_label.set_size_request(-1, -1)
                    if hasattr(row, "bpm_label"):
                        row.bpm_label.set_size_request(-1, -1)

    def clear_sort(self):
        if self.sort_column:
            self.sort_column.set_sort_indicator(False)
            self.sort_column = None
        positions = {key: i for i, key in enumerate(self.items)}
        self.rows.set_sort_func(lambda a, b: positions.get(getattr(a, "key", None), -1)
                                - positions.get(getattr(b, "key", None), -1))

    def sort_by(self, column):
        if column == self.star_column:
            # First click puts starred (approved) arrangements at the top.
            descending = not (column.get_sort_indicator() and column.get_sort_order() == Gtk.SortType.DESCENDING)
        else:
            descending = column.get_sort_indicator() and column.get_sort_order() == Gtk.SortType.ASCENDING
        if self.sort_column:
            self.sort_column.set_sort_indicator(False)
        self.sort_column = column
        column.set_sort_order(Gtk.SortType.DESCENDING if descending else Gtk.SortType.ASCENDING)
        column.set_sort_indicator(True)
        self.sort_results()
        self.scroll.get_vadjustment().set_value(0)

    def sort_results(self):
        if not self.sort_column:
            return
        descending = self.sort_column.get_sort_order() == Gtk.SortType.DESCENDING
        # Preserve title order for ties, with missing values last in either direction.
        keys = list(self.items)
        if self.sort_column == self.title_column:
            if descending:
                keys.reverse()
        elif self.sort_column == self.star_column:
            ranks = {
                key: (2 if getattr(row, "starred", False) else 1 if getattr(row, "status", "") else 0)
                for key, row in self.items.items()
            }
            keys = sorted(keys, key=ranks.__getitem__, reverse=descending)
        else:
            field = ("bpm" if self.sort_column == self.bpm_column
                     else "tags_sort" if self.sort_column == self.tags_column
                     else "artist")
            values = {key: getattr(row, field, "") for key, row in self.items.items()}
            known = [key for key in keys if values[key]]
            missing = [key for key in keys if not values[key]]
            keys = sorted(known, key=values.__getitem__, reverse=descending) + missing
        positions = {key: i for i, key in enumerate(keys)}

        def position(row):
            return positions.get(getattr(row, "key", None), -1)

        self.rows.set_sort_func(lambda a, b: position(a) - position(b))

    def selected_key(self):
        return getattr(self.rows.get_selected_row(), "key", None)

    def result_key(self, _, event):
        if self.enqueue and event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            return self.enqueue(self.selected_key())
        return False

    def search_activate(self, *_):
        key = self.selected_key() or next((row.key for row in self.rows.get_children()
                                           if hasattr(row, "key") and row.get_child_visible()), None)
        if self.enqueue and key:
            self.rows.select_row(self.items[key])
            self.enqueue(key)

    def show_requests(self, records, action):
        # Render importing/failed jobs as compact single-line gray rows with inline progress
        # and a right-click menu (Restart / Cancel / Delete).
        normalized = {}
        for job, value in records.items():
            normalized[job] = {
                "source": value["source"],
                "notes": value.get("notes", ""),
                "state": value["state"],
                "progress": round(float(value["progress"]), 2) if value.get("progress") is not None else None,
                "stage": value.get("stage", ""),
                "message": value.get("message", ""),
            }
        for job, row in list(self.request_rows.items()):
            if job not in normalized or row.record != normalized[job]:
                self.rows.remove(row)
                del self.request_rows[job]
        width = max(1, self.title_column.get_width() - 5)
        for job, record in normalized.items():
            if job in self.request_rows:
                continue
            state = record["state"]
            status = {"queued": "In progress", "running": "In progress", "failed": "Failed",
                      "cancelled": "Cancelled", "cancelling": "Stopping", "invalid": "Unavailable"}.get(state, "Unavailable")
            clean_title, clean_artist = _request_display(record["source"])

            row = Gtk.ListBoxRow(selectable=False, activatable=False)
            row.record = record
            row.get_style_context().add_class("import-row")
            if state == "failed":
                row.get_style_context().add_class("import-failed")

            ev = Gtk.EventBox()
            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
            title_lbl = Gtk.Label(label=clean_title, xalign=0, ellipsize=Pango.EllipsizeMode.END,
                                  width_chars=1, max_width_chars=1)
            title_lbl.set_size_request(width, -1)
            title_lbl.get_style_context().add_class("import-title")
            row.title_label = title_lbl
            box.pack_start(title_lbl, False, False, 0)

            artist_lbl = Gtk.Label(label=clean_artist, xalign=0, ellipsize=Pango.EllipsizeMode.END,
                                   width_chars=1, max_width_chars=18)
            artist_lbl.set_hexpand(True)
            artist_lbl.get_style_context().add_class("import-artist")
            box.pack_start(artist_lbl, True, True, 0)

            if state in ("queued", "running"):
                prog = _InlineProgress(record["progress"] if record["progress"] is not None else 0.1)
                box.pack_end(prog, False, False, 0)
            else:
                badge = Gtk.Label(label=status, width_request=54)
                badge.get_style_context().add_class("import-status")
                box.pack_end(badge, False, False, 0)

            def open_context_menu(x, y, j=job, st=state, anchor=ev, owner=row):
                pop = Gtk.Popover.new(anchor)
                pop.get_style_context().add_class("chain-pop")
                rect = Gdk.Rectangle()
                rect.x, rect.y, rect.width, rect.height = int(x), int(y), 1, 1
                pop.set_pointing_to(rect)
                menu_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, margin=3)
                items = []
                if st in ("queued", "running"):
                    items.append(("Cancel", "cancel", "Stop this queued or running import"))
                    items.append(("Restart", "retry", "Restart this song import from the beginning"))
                elif st in ("failed", "cancelled", "invalid"):
                    items.append(("Restart", "retry", "Restart this song import from the beginning"))
                items.append(("Delete", "delete", "Remove this import request from the queue"))
                for label, cmd, tip in items:
                    b = Gtk.Button(label=label)
                    b.set_name(f"library.request.{j.name.replace('-', '_')}.{cmd}")
                    b.set_tooltip_text(tip)
                    b.get_style_context().add_class("chain-menu-item")
                    b.get_child().set_xalign(0)
                    def invoke(_, c=cmd):
                        pop.popdown()
                        try:
                            action(j, st, c)
                        except TypeError:
                            action(j, st)
                    b.connect("clicked", invoke)
                    menu_box.pack_start(b, False, False, 0)
                pop.add(menu_box)
                menu_box.show_all()
                pop.popup()
                owner._context_popover = pop
                return True

            def on_press(_, event, show=open_context_menu):
                if event.button == Gdk.BUTTON_SECONDARY:
                    return show(event.x, event.y)
                return False

            ev.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
            ev.connect("button-press-event", on_press)
            ev.hold = touch_context(ev, open_context_menu)
            row.open_context_menu = open_context_menu
            ev.add(box)

            tip_parts = [clean_title + (f" · {clean_artist}" if clean_artist else ""),
                         record["stage"] or status]
            if record["notes"]:
                tip_parts.append(record["notes"])
            if state == "failed" and record["message"]:
                tip_parts.append(record["message"])
            tip_parts.append("Right-click to restart or delete")
            row.set_tooltip_text("\n".join(filter(None, tip_parts)))

            description = "\n".join(filter(None, (clean_title, clean_artist, record["source"], status, record["notes"])))
            row.get_accessible().set_name(description)
            row.terms = searchable(clean_title)
            row.add(ev)
            self.rows.insert(row, 0)
            self.request_rows[job] = row
            row.show_all()

    def show_catalog(self, songs, loops, midi_available=None, extra=None):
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
            editions = families[family_key(songs[key])]
            guide = any(song.get("guide") and song["guide"].is_file() for song in editions)
            midi = (midi_available(key) if midi_available is not None else bool(songs[key].get("score")))
            has_sections = any(option.startswith("section/") for option in options)
            recording = songs[options["full"].source] if "full" in options else songs[key]
            self.features(row, guide, midi, has_sections, recording_bpm(recording))
            request = songs[key].get("importRequest")
            if request:
                prompt = request["notes"]
                row.set_tooltip_text("\n".join(filter(None, (row.get_accessible().get_name(), request["source"], prompt))))
            estimate = songs[key].get("keyDetection", {})
            if "disagreesWith" in estimate:
                hint = f'Saved key: {estimate["disagreesWith"]} · Detected: {estimate["key"]} ({estimate["confidence"]:.0%})'
                row.set_tooltip_text("\n".join(filter(None, (row.get_tooltip_text(), hint))))
        for key, song in (extra or {}).items():
            row = self.items[key]
            if song.get("arrangement"):
                self.arrangement_metadata(row, bool(song.get("starred")), song.get("status") or "", song.get("tags") or ())
            self.features(row, *song["available"], recording_bpm(song))
        self.align_titles()
        self.rows.invalidate_filter()
        self.sort_results()

    @staticmethod
    def arrangement_metadata(row, starred, status, tags):
        box = row.get_child().get_child()
        row.starred = starred
        row.status = status.casefold()
        row.tags = list(tags)
        row.tags_sort = ", ".join(t.casefold() for t in row.tags)
        if not getattr(row, "artist_label", None):
            blank = Gtk.Label(label="", xalign=0, ellipsize=Pango.EllipsizeMode.END,
                              width_chars=1, max_width_chars=18)
            blank.get_style_context().add_class("detail")
            box.pack_start(blank, False, False, 0)
            blank.show()
            row.artist_label = blank
        else:
            row.artist_label.set_hexpand(False)
            box.set_child_packing(row.artist_label, False, False, 0, Gtk.PackType.START)
        star = Gtk.Label(label="★" if starred else ("·" if row.status else ""), xalign=0.5)
        star.get_style_context().add_class("arr-star-on" if starred else "arr-star-off")
        star.set_width_chars(2)
        box.pack_start(star, False, False, 0)
        box.reorder_child(star, 0)
        star.show()
        row.star_label = star
        tags_lbl = Gtk.Label(label=", ".join(row.tags), xalign=0, ellipsize=Pango.EllipsizeMode.END,
                             width_chars=1, max_width_chars=1)
        tags_lbl.set_hexpand(True)
        tags_lbl.get_style_context().add_class("arr-tags")
        box.pack_start(tags_lbl, True, True, 0)
        tags_lbl.show()
        row.tags_label = tags_lbl

    @staticmethod
    def features(row, vocals, midi, sections, bpm):
        box = row.get_child().get_child()
        box.set_orientation(Gtk.Orientation.HORIZONTAL)
        box.set_spacing(5)
        row.bpm = bpm
        row.bpm_label = Gtk.Label(label=str(bpm) if bpm else "—", width_request=40)
        box.pack_end(row.bpm_label, False, False, 0)
        row.bpm_label.show()
        names = []
        if getattr(row, "starred", False):
            names.append("Approved" if getattr(row, "status", "") == "approved" else "Starred")
        elif getattr(row, "status", ""):
            names.append(f"Status: {row.status}")
        if getattr(row, "tags", ()):
            names.append("Tags: " + ", ".join(row.tags))
        for present, label in ((vocals, "Vocals"), (midi, "MIDI"), (sections, "Sections")):
            if present:
                names.append(label)
        description = " · ".join(names) or "Backing only"
        if bpm:
            description += f" · {bpm} BPM"
        row.get_accessible().set_description(description)
        row.set_tooltip_text(row.get_accessible().get_name() + "\n" + description)

    def refill(self, entries):
        super().refill(entries)
        for key, title, artist, _ in entries:
            row = self.items[key]
            row.artist = searchable(artist).strip()
            # Search only the displayed Song (Originals) or Source (Arrangements).
            row.terms = searchable(title)
            row.title_label, *details = row.get_child().get_children()
            row.artist_label = details[0] if details else None
            row.title_label.set_width_chars(1)
            row.title_label.set_max_width_chars(1)
            for label in details:
                label.set_width_chars(1)
                label.set_max_width_chars(18)
                label.set_hexpand(True)
            source = Gtk.EventBox()
            content = row.get_child()
            row.remove(content)
            source.add(content)
            row.add(source)
            source.show_all()
            def press(_, event, r=row):
                self.rows.select_row(r)
                return False

            source.connect("button-press-event", press)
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
        self.align_titles()
        if self.words:
            self.filter()

    @staticmethod
    def show_drag_preview(source, context):
        # Render the song title and artist as they appear in the library.
        row = source.get_parent()
        width, height = row.get_allocated_width(), row.get_allocated_height()
        if width <= 0 or height <= 0:
            return
        scale = max(1, row.get_scale_factor())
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
        key = bytes(data.get_data() or b"").decode(errors="replace")
        Gtk.drag_finish(context, bool(self.assign(key)), False, time)
