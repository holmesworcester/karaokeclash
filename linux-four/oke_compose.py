"""Compose and play in one editor, alongside a searchable library and read-only preview."""
import math
import karaoke_files as files
import re

from gi.repository import Gdk, GLib, Gtk, Pango, PangoCairo

from oke_library import ComposeCatalog, original_lines
from oke_live import LiveEdits
from routing import SONG

OKE_TARGET = Gtk.TargetEntry.new("application/x-karaoke-oke", Gtk.TargetFlags.SAME_APP, 9)
TEXT_TARGET = Gtk.TargetEntry.new("text/plain", 0, 10)
DRAG_TARGETS = [OKE_TARGET, TEXT_TARGET]
EDITOR_DROP_TARGETS = [OKE_TARGET, SONG, TEXT_TARGET]


def _markup_oke_block(text):
    """Render raw .oke text with subtle syntax tinting (comments, metadata, inline ? options, quoted words)."""
    import oke
    out = []
    for line in text.split("\n"):
        stripped = line.lstrip()
        meta_kind = oke.is_metadata_line(line)
        if stripped.startswith("//"):
            out.append(f'<span foreground="#7c8584">{GLib.markup_escape_text(line)}</span>')
        elif meta_kind == "status":
            out.append(f'<span foreground="#f4b46d">{GLib.markup_escape_text(line)}</span>')
        elif meta_kind == "tags":
            out.append(f'<span foreground="#87c8b8">{GLib.markup_escape_text(line)}</span>')
        elif stripped.startswith("?"):
            out.append(f'<span foreground="#f4b46d">{GLib.markup_escape_text(line)}</span>')
        else:
            parts = re.split(r'("[^"]*")', line)
            buf = []
            for idx, part in enumerate(parts):
                esc = GLib.markup_escape_text(part)
                if idx % 2 == 1:
                    buf.append(f'<span foreground="#a8c9c9">{esc}</span>')
                else:
                    buf.append(esc)
            out.append("".join(buf))
    return "\n".join(out)


def song_to_oke_blocks(desk, key):
    text = desk.compose_view.catalog.text(key)
    return [block for block in re.split(r"\n{2,}", text.rstrip()) if block.strip()]


def _record(ctx, w, h):
    ctx.set_line_width(1.4)
    ctx.arc(w / 2, h / 2, h / 2 - .8, 0, math.tau)
    ctx.stroke()
    ctx.arc(w / 2, h / 2, 1.65, 0, math.tau)
    ctx.fill()


def _tracks(ctx, w, h):
    for x, y, length in [(1, 1, 8), (10, 1, 4), (4, 5.5, 9), (1, 10, 5), (7, 10, 4)]:
        ctx.rectangle(x, y, length, 2.5)
    ctx.fill()


def _copy(ctx, w, h):
    ctx.set_line_width(1.2)
    ctx.rectangle(4.5, 4.5, w - 6, h - 6)
    ctx.move_to(2, h - 4)
    ctx.line_to(2, 1.5)
    ctx.line_to(w - 4, 1.5)
    ctx.line_to(w - 4, 3)
    ctx.stroke()


def _cue_lines(text):
    """Return 0-based line indices of playable cue lines (non-empty, non-comment, non-option, non-metadata)."""
    import oke
    cues = []
    for idx, raw in enumerate(text.split("\n")):
        s = raw.strip()
        if not s or s.startswith("//") or s.startswith("?") or oke.is_metadata_line(raw):
            continue
        cues.append(idx)
    return cues


def _passage_span(lines, line_idx):
    """Return (start_line, end_line) inclusive of the blank-line-delimited passage containing line_idx."""
    lo = line_idx
    while lo > 0 and lines[lo - 1].strip():
        lo -= 1
    hi = line_idx
    while hi + 1 < len(lines) and lines[hi + 1].strip():
        hi += 1
    return lo, hi


def _icon_button(name, title, draw_fn, *, toggle=False):
    btn = Gtk.ToggleButton() if toggle else Gtk.Button()
    btn.set_name(name)
    btn.get_accessible().set_name(title)
    btn.set_tooltip_text(title)
    if not toggle:
        btn.get_style_context().add_class("col-btn")
    area = Gtk.DrawingArea(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
    area.set_size_request(15 if toggle else 13, 13)
    def on_draw(widget, ctx):
        color = btn.get_style_context().get_color(btn.get_state_flags())
        ctx.set_source_rgba(color.red, color.green, color.blue, color.alpha)
        draw_fn(ctx, widget.get_allocated_width(), widget.get_allocated_height())
        return False
    area.connect("draw", on_draw)
    btn.add(area)
    return btn


def _draw_new_icon(ctx, w, h):
    ctx.set_line_width(1.25)
    ctx.move_to(2.2, 1.4)
    ctx.line_to(w - 4.6, 1.4)
    ctx.line_to(w - 1.8, 4.2)
    ctx.line_to(w - 1.8, h - 1.4)
    ctx.line_to(2.2, h - 1.4)
    ctx.close_path()
    ctx.stroke()
    cx, cy = w * 0.5, h * 0.62
    ctx.move_to(cx, cy - 2.3)
    ctx.line_to(cx, cy + 2.3)
    ctx.move_to(cx - 2.3, cy)
    ctx.line_to(cx + 2.3, cy)
    ctx.stroke()


def _draw_save_icon(ctx, w, h):
    ctx.set_line_width(1.25)
    ctx.move_to(1.8, 1.4)
    ctx.line_to(w - 3.6, 1.4)
    ctx.line_to(w - 1.6, 3.4)
    ctx.line_to(w - 1.6, h - 1.4)
    ctx.line_to(1.8, h - 1.4)
    ctx.close_path()
    ctx.stroke()
    ctx.rectangle(3.8, 1.4, w - 7.8, 3.6)
    ctx.stroke()
    ctx.rectangle(3.8, h - 5.4, w - 7.4, 4.0)
    ctx.stroke()


class OkeComposeView(Gtk.Box):
    """Browse recordings and arrangements alongside the performance editor."""

    def __init__(self, desk, transport_bar=None):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=1)
        self.desk = desk
        self.get_style_context().add_class("compose-grid")
        self.catalog = ComposeCatalog(desk)
        self.arrangements = False
        self._modes = {}
        self._switching = False
        self._related = None
        self._piece = None
        self._version = None
        self._file_text = None
        self._loaded_text = None
        self._pending = None
        self._playing_item = None
        self.live = LiveEdits(self)
        self.selected_key = None
        self._active_line = None
        self._active_span = None
        self._play_frac = 0.0
        self._dragging_gutter = False

        # -------- Column 1: Restored sortable Song | Artist | BPM listbox + Add song icon --------
        col1 = desk.library
        col1.get_style_context().add_class("compose-col")
        col1.get_style_context().add_class("compose-library")
        col1.scroll.set_policy(Gtk.PolicyType.EXTERNAL, Gtk.PolicyType.AUTOMATIC)
        col1.scroll.set_min_content_width(200)
        col1.search.set_placeholder_text("")
        col1.rows.set_filter_func(self._matches)
        col1.search.connect("changed", self._filtered)
        col1.enqueue = self.open_entry
        col1.search.connect("key-press-event", self._intercept_tab)
        # Wrap the top search entry with a compact '+' button to add/import a song.
        if col1.search.get_parent() is col1:
            col1.remove(col1.search)
            srow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
            srow.get_style_context().add_class("lib-search-row")
            buttons = Gtk.Box(spacing=2, valign=Gtk.Align.CENTER)
            buttons.get_style_context().add_class("view-switch")
            self.originals_btn = _icon_button("library.originals", "Originals", _record, toggle=True)
            self.arrangements_btn = _icon_button("library.arrangements", "Arrangements", _tracks, toggle=True)
            self.originals_btn.set_active(True)
            for mode, btn in enumerate((self.originals_btn, self.arrangements_btn)):
                buttons.pack_start(btn, False, False, 0)
                btn.connect("toggled", lambda _, target=bool(mode): self.switch(target))
            srow.pack_start(buttons, False, False, 3)
            srow.pack_start(col1.search, True, True, 0)
            add_song = Gtk.MenuButton()
            add_song.set_name("library.import")
            add_song.get_accessible().set_name("Add song")
            add_song.set_tooltip_text("Add song")
            add_song.get_style_context().add_class("lib-add-btn")
            add_song.add(Gtk.Label(label="+"))
            pop = Gtk.Popover.new(add_song)
            pop.get_style_context().add_class("chain-pop")
            if desk.jobs.get_parent() is not None:
                desk.jobs.get_parent().remove(desk.jobs)
            desk.jobs.set_margin_top(8)
            desk.jobs.set_margin_bottom(8)
            desk.jobs.set_margin_start(8)
            desk.jobs.set_margin_end(8)
            pop.add(desk.jobs)
            desk.jobs.show_all()
            add_song.set_popover(pop)
            self.add_song_btn = add_song
            srow.pack_end(add_song, False, False, 0)
            col1.pack_start(srow, False, False, 0)
            col1.reorder_child(srow, 0)
        self.search = col1.search
        self.song_list = col1.rows
        prev_browse = col1.browse_song
        def browse(key):
            if prev_browse:
                prev_browse(key)
            self.show_song(key)
        col1.browse_song = browse

        # -------- Column 2: Read-only raw .oke song view --------
        col2 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        col2.get_style_context().add_class("compose-col")
        bar2_ev = Gtk.EventBox()
        bar2_ev.set_tooltip_text("Drag into editor to add whole song")
        bar2 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        bar2.get_style_context().add_class("col-bar")
        self.inspect_title = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        self.inspect_title.get_style_context().add_class("col-title")
        bar2.pack_start(self.inspect_title, True, True, 6)
        self.related = Gtk.Button()
        self.related.set_name("compose.related")
        self.related.set_no_show_all(True)
        self.related.get_style_context().add_class("col-btn")
        self.related.connect("clicked", lambda *_: self.switch(True, related=self.selected_key))
        bar2.pack_end(self.related, False, False, 0)
        bar2_ev.add(bar2)
        bar2_ev.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, DRAG_TARGETS, Gdk.DragAction.COPY)
        bar2_ev.connect("drag-data-get", self._drag_current_song)
        col2.pack_start(bar2_ev, False, False, 0)

        self.oke_view_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.oke_view_box.set_name("compose.song_oke")
        self.oke_view_box.get_style_context().add_class("oke-readonly")
        scroll2 = self.preview_scroll = Gtk.ScrolledWindow()
        scroll2.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll2.add(self.oke_view_box)
        col2.pack_start(scroll2, True, True, 0)

        # -------- Column 3: Live .oke editor (what is currently playing / queued) --------
        col3 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        col3.get_style_context().add_class("compose-col")
        bar3 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        bar3.get_style_context().add_class("col-bar")
        self.piece_name = Gtk.Entry()
        self.piece_name.set_name("compose.piece_name")
        self.piece_name.get_accessible().set_name("Composition name")
        self.piece_name.set_has_frame(False)
        self.piece_name.set_width_chars(6)
        self.piece_name.set_text(desk.session.get("oke_current_name") or "Untitled mix")
        self.piece_name.connect("key-press-event", self._intercept_tab)
        self.new_btn = _icon_button("compose.new", "New", _draw_new_icon)
        self.new_btn.connect("clicked", self._new_piece)
        self.save_btn = _icon_button("compose.save", "Save", _draw_save_icon)
        self.save_btn.set_tooltip_text("Save (Ctrl+S) · Save as (Ctrl+Shift+S)")
        self.save_btn.get_style_context().add_class("primary")
        self.save_btn.connect("clicked", self._save_piece)
        self._corner_spacer = Gtk.Box()
        bar3.pack_start(self.piece_name, True, True, 4)
        bar3.pack_end(self._corner_spacer, False, False, 0)
        bar3.pack_end(self.save_btn, False, False, 1)
        bar3.pack_end(self.new_btn, False, False, 1)
        col3.pack_start(bar3, False, False, 0)

        self.transport_bar = transport_bar
        if transport_bar is not None:
            col3.pack_start(transport_bar, False, False, 0)

        # Editor stage: playhead gutter on left + raw .oke TextView on right
        stage = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        stage.get_style_context().add_class("oke-stage")

        self.gutter = Gtk.DrawingArea()
        self.gutter.set_name("compose.playhead_gutter")
        self.gutter.set_size_request(36, -1)
        self.gutter.get_style_context().add_class("oke-gutter")
        self.gutter.set_tooltip_text("Playhead · Click or drag to scrub")
        self.gutter.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
        )
        self.gutter.connect("draw", self._draw_gutter)
        self.gutter.connect("button-press-event", self._gutter_press)
        self.gutter.connect("motion-notify-event", self._gutter_motion)
        self.gutter.connect("button-release-event", self._gutter_release)

        self.editor = Gtk.TextView()
        self.editor.set_name("compose.editor")
        self.editor.get_accessible().set_name("Composition editor")
        self.editor.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.editor.set_left_margin(10)
        self.editor.set_right_margin(12)
        self.editor.set_top_margin(10)
        self.editor.set_bottom_margin(10)
        self.editor.get_style_context().add_class("oke-editor")
        self.editor.connect("key-press-event", self._intercept_tab)

        buf = self.editor.get_buffer()
        self._tag_passage = buf.create_tag("active-passage", paragraph_background="#262c2e")
        self._tag_line = buf.create_tag("active-line", paragraph_background="#2e3639")
        initial = desk.session.get("oke_current_text")
        if not isinstance(initial, str):
            initial = "// Drag a song or passage here\n"
            self._loaded_text = initial
        buf.set_text(initial)
        buf.connect("changed", self._editor_changed)
        self.piece_name.connect("changed", self._editor_changed)

        # Accept dragged whole songs from SongLibrary (SONG) and passages/selections from Column 2.
        self.editor.drag_dest_set(Gtk.DestDefaults.MOTION, EDITOR_DROP_TARGETS, Gdk.DragAction.COPY)
        self.editor.connect("drag-motion", self._on_editor_drag_motion)
        self.editor.connect("drag-leave", self._on_editor_drag_leave)
        self.editor.connect("drag-drop", self._request_drop)
        self.editor.connect("drag-data-received", self._on_editor_drop)

        self.editor_scroll = Gtk.ScrolledWindow()
        self.editor_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.editor_scroll.add(self.editor)
        self.editor_scroll.get_vadjustment().connect("value-changed", lambda *_: self.gutter.queue_draw())

        stage.pack_start(self.gutter, False, False, 0)
        stage.pack_start(self.editor_scroll, True, True, 0)
        col3.pack_start(stage, True, True, 0)
        col3.pack_start(self.live.status, False, False, 3)

        panes_right = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        panes_right.pack1(col2, True, False)
        panes_right.pack2(col3, True, True)
        panes_all = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        panes_all.pack1(col1, True, False)
        panes_all.pack2(panes_right, True, False)
        self._panes = (panes_all, panes_right)
        self._last_widths = [0, 0]
        panes_all.connect("size-allocate", self._fit_left)
        panes_right.connect("size-allocate", self._fit_right)
        self.pack_start(panes_all, True, True, 0)

    def _matches(self, row):
        lib = self.desk.library
        key = getattr(row, "key", None)
        if key in self.desk.versions.extra or (key in self.catalog.works) != self.arrangements:
            return False
        if self.arrangements and self._related:
            return key in self.catalog.using[self._related]
        return all(w in row.terms for w in lib.words)

    def _filtered(self, *_):
        if self._switching:
            return
        if self._related:
            self._related = None
            self.desk.library.filter()
        self.refresh()

    def switch(self, arrangements, *, related=None, select=None):
        if self._switching:
            return
        lib = self.desk.library
        scroll = lib.scroll.get_vadjustment()
        self._switching = True
        try:
            self._modes[self.arrangements] = (self.selected_key, scroll.get_value())
            self.arrangements = arrangements
            self.originals_btn.set_active(not arrangements)
            self.arrangements_btn.set_active(arrangements)
            lib.set_arrangements_mode(arrangements)
            query = self.search.get_text()
            key, offset = self._modes.get(arrangements, (None, 0))
            self._related = None
            if related:
                query, key, offset, self._related = self.desk.songs[related]["title"], None, 0, related
            if select:
                query, key, offset, self._related = "", select, 0, None
            self.selected_key = lib.current = key
            if self.search.get_text() != query:
                self.search.set_text(query)
            lib.filter()
            self.refresh()
            def restore():
                if not self.desk.closed and self.arrangements == arrangements:
                    lib.align_titles()
                    if select:
                        lib.reveal()
                    else:
                        scroll.set_value(offset)
                return False
            GLib.idle_add(restore)
        finally:
            self._switching = False

    def _intercept_tab(self, _widget, event):
        if event.keyval in (Gdk.KEY_s, Gdk.KEY_S) and event.state & Gdk.ModifierType.CONTROL_MASK:
            if event.state & Gdk.ModifierType.SHIFT_MASK:
                self._save_as()
            else:
                self._save_piece()
            return True
        if (event.keyval in (Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab)
                and not (event.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK))
                and hasattr(self.desk, "set_screen")):
            self.desk.set_screen(
                "compose" if getattr(self.desk, "current_screen", "audio") == "audio" else "audio"
            )
            return True
        return False

    def reserve_corner_width(self, width):
        if width > 0:
            self._corner_spacer.set_size_request(width + 4, 1)

    def _fit_left(self, widget, rect):
        if rect.width != self._last_widths[0] and rect.width > 120:
            self._last_widths[0] = rect.width
            widget.set_position(max(220, round(rect.width * 0.27)))

    def _fit_right(self, widget, rect):
        if rect.width != self._last_widths[1] and rect.width > 120:
            self._last_widths[1] = rect.width
            widget.set_position(max(185, round(rect.width * 0.30)))

    def editor_text(self):
        buf = self.editor.get_buffer()
        return buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)

    def insert_snippet(self, snippet):
        text = snippet.strip()
        if not text:
            return
        buf = self.editor.get_buffer()
        cur = self.editor_text().rstrip()
        if cur in ("// Drag a song or passage here", "// New piece"):
            cur = ""
        updated = (cur + "\n\n" if cur else "") + text + "\n"
        buf.set_text(updated)
        end = buf.get_end_iter()
        buf.place_cursor(end)
        self.editor.scroll_to_iter(end, 0.0, False, 0.0, 1.0)
        self.sync_playhead()

    def _set_now_playing_text(self, title, text, piece=None, version=None):
        self.live.stop()
        self._playing_item = (self.desk.playlist.current or {}).get("id")
        if self.desk.versions.library and version:
            work = self.catalog.works.get(piece)
            if not work:
                piece = next((k for k,v in self.catalog.works.items() if v["version"] == version), None)
                work = self.catalog.works.get(piece)
            if work:
                title = work["title"]
        if piece != self._piece or piece is None:
            self._file_text = self.catalog.works.get(piece, {}).get("text")
        self._piece = piece
        self._version = version
        self._loaded_text = text
        self._pending = None
        self._syncing_editor = True
        try:
            self.piece_name.set_text(title)
            self.piece_name.set_tooltip_text(title)
            self.editor.get_buffer().set_text(text)
            self._active_line = self._active_span = None
            self.editor_scroll.get_vadjustment().set_value(0)
        finally:
            self._syncing_editor = False
        self.sync_playhead()

    def show_now_playing(self, key):
        item = self.desk.playlist.current or {}
        self._set_now_playing_text(item.get("pieceTitle") or self.desk.songs[key]["title"],
                                   item.get("pieceText") or self.catalog.text(key), item.get("piece"))

    def show_now_playing_version(self, take):
        version = take.get("builderVersion")
        item = self.desk.playlist.current or {}
        if item.get("version") != version:
            item = {}
        piece = item.get("piece", f"arr:{version}")
        work = self.catalog.works.get(piece)
        if not work and self.desk.versions.library and version:
            piece = next((k for k, v in self.catalog.works.items() if v.get("version") == version), piece)
            work = self.catalog.works.get(piece)
        title = item.get("pieceTitle") or take.get("builderVersionName") or take.get("title") or "Untitled mix"
        # An unsaved preview must never be replaced by the older text on disk.
        text = (work.get("text") if work and work.get("version") == version
                and "liveCues" not in item else None) or take.get("okeText")
        if text:
            self._set_now_playing_text(title, text, piece, version)

    def _editor_changed(self, widget=None):
        if getattr(self, "_syncing_editor", False):
            return
        if self._pending:
            self._pending.cancel()
            self._pending = None
            self.desk.info = ""
        self.desk.session["oke_current_name"] = self.piece_name.get_text()
        self.desk.session["oke_current_text"] = self.editor_text()
        if widget is not self.piece_name:
            if self.desk.info.startswith("Check the arrangement · "):
                self.desk.info = ""
            self.live.changed()
        self.desk.save()
        self.gutter.queue_draw()

    def _new_piece(self, *_):
        # A delayed take must never replace a new document after it opens.
        if self.desk.preparing_version is not None:
            self.desk.builder_request += 1
            self.desk.preparing_version = None
            self.desk.info = ""
        if self._pending:
            self._pending.cancel()
            self.desk.info = ""
        if self.desk.audio.call("playing"):
            self.desk.play_pause()
        self._set_now_playing_text("Untitled mix", "// New piece\n")
        self._loaded_text = None
        self._editor_changed()
        self.editor.grab_focus()

    def _save_as(self, *_):
        dialog = Gtk.Dialog(title="Save arrangement as", transient_for=self.desk.window, modal=True)
        dialog.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Save", Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.OK)
        name = Gtk.Entry(text=self.piece_name.get_text() + " copy", activates_default=True, margin=12)
        dialog.get_content_area().add(name)
        name.select_region(0, -1)
        dialog.show_all()
        try:
            if dialog.run() == Gtk.ResponseType.OK and name.get_text().strip():
                self._save_piece(copy_name=name.get_text().strip())
        finally:
            dialog.destroy()

    def _save_piece(self, *_, copy_name=None):
        import oke
        title = copy_name or self.piece_name.get_text().strip() or "Untitled mix"
        text = self.editor_text()
        same_audio = (self._loaded_text is not None
                      and oke.strip_metadata(text) == oke.strip_metadata(self._loaded_text))
        preview = "liveCues" in (self.desk.playlist.current or {})
        version = self._version if same_audio and not preview else None
        try:
            key = self.catalog.write(None if copy_name else self._piece, title, text, version, self._file_text)
            self._file_text = text
        except (OSError, ValueError) as exc:
            self.desk.info = f"Could not save arrangement · {exc}"
            return
        self._piece = key
        self.piece_name.set_text(title)
        self.piece_name.set_tooltip_text(title)
        self.desk.save()
        self.desk.refresh_song_browser()
        self.switch(True, select=key)
        self.save_btn.set_tooltip_text("Saved")
        self.save_btn.get_style_context().add_class("saved")

        def reset_label():
            if not self.desk.closed:
                self.save_btn.set_tooltip_text("Save (Ctrl+S) · Save as (Ctrl+Shift+S)")
                self.save_btn.get_style_context().remove_class("saved")
            return False
        GLib.timeout_add(1100, reset_label)

    def open_entry(self, key):
        """A single click browses. Double-click or Enter performs this exact row."""
        if not key:
            return False
        d = self.desk
        self.live.stop()
        self._pending = None
        if key in d.broken_songs:
            d.info = d.broken_songs[key]["artist"]
            return False
        work = self.catalog.works.get(key)
        if not work:
            return d.playlist.perform(key)
        self._file_text = work.get("text")
        if work.get("error"):
            d.info = work["error"]
            self._set_now_playing_text(work["title"], work["text"], key)
            self._loaded_text = None
            return False
        if work.get("version"):
            return d.playlist.perform(work["song"], work["version"], key, work["title"])
        if d.audio.call("playing"):
            d.play_pause()
        self._set_now_playing_text(work["title"], work["text"], key)
        self._loaded_text = None
        self.play_edits()
        return True

    def play_edits(self):
        """Resolve the editor on Play. A paused unedited performance just resumes."""
        import oke
        d = self.desk
        text = self.editor_text()
        if text == self._loaded_text:
            return False
        if self.live.active() and (self.live.timer or self.live.job or self.live.staged):
            # Resume the last good take while the preview finishes.
            try:
                directory = self.catalog.directory(self._piece)
                lead = oke.parse(text, directory=directory)[0]
            except ValueError as exc:
                d.info = f"Check the arrangement · {exc}"
                return True
            try:
                if lead == oke.parse(self._loaded_text, directory=directory)[0]:
                    return False
            except ValueError:
                pass  # The original dependencies may have changed on disk.
        self.live.stop()
        if self._loaded_text is not None and oke.strip_metadata(text) == oke.strip_metadata(self._loaded_text):
            try:
                oke.metadata(text)
            except ValueError as exc:
                d.info = f"Check the arrangement · {exc}"
                return True
            return False
        if self._pending:
            self._pending.cancel()
            self._pending = None
            d.info = ""
            return True
        title = self.piece_name.get_text().strip() or "Untitled mix"
        piece = self._piece
        try:
            import oke
            directory = self.catalog.directory(piece)
            lead, charts, loops, settings = oke.parse(text, directory=directory)
            if not (charts or loops or settings):
                song = self.catalog.resolve(lead)
                if song is None:
                    raise ValueError(f"Choose a unique original for {lead}")
                return d.playlist.perform(song, "", piece, title, text)
        except ValueError as exc:
            d.info = f"Check the arrangement · {exc}"
            return True

        # Compiling can include decoding several vocal stems. Keep GTK responsive,
        # and never launch an obsolete request after another selection or edit.
        d.info = "Preparing arrangement…"
        request = d.builder_request
        job = self._pending = d.pool.submit(oke.save_text, text, title, desk_render=True, directory=directory)

        def ready():
            if d.closed or self._pending is not job:
                return False
            self._pending = None
            if request != d.builder_request:
                return False
            try:
                draft = job.result()
            except Exception as exc:
                d.info = f"Check the arrangement · {exc}"
                return False
            work = self.catalog.works.get(piece)
            self.cache_take(piece, text, draft["id"])
            song = self.catalog.by_id.get(draft["song"], draft["song"])
            target, label = piece, title
            if d.versions.library and work and work["song"] and work["song"] != song:
                # A pasted performance on a different lead is a new piece. A
                # subsequent Save cannot silently replace the previous one.
                target = None
                if title == work["title"]:
                    label = d.songs.get(song, {}).get("title", "Untitled mix")
            d.playlist.perform(song, draft["id"], target, label)
            return False
        job.add_done_callback(lambda _: GLib.idle_add(ready))
        return True

    def cache_take(self, piece, text, version):
        d = self.desk
        work = self.catalog.works.get(piece)
        if d.versions.library and work and work["text"] == text:
            try:
                files.remember(d.versions.library, work["path"], version, text)
                work["version"] = version
            except OSError as error:
                d.info = f"Could not cache playback: {error}"
        saved = d.session.get("oke_pieces", {}).get(piece)
        if saved and saved["text"] == text:
            saved["version"] = version

    def _active_oke_section_line(self, lines):
        """Map the current playing .oke section stop onto its top-level loop/lead line."""
        sections = getattr(self.desk, "sections", None)
        if not sections or not sections.stops or not getattr(self.desk, "ready", False):
            return None
        idx = min(sections.locate(sections.position()), len(sections.stops) - 1)
        stop = sections.stops[idx]
        target_mics = set(stop.mics)
        lead_line = None
        candidates = []
        for line_idx, raw in enumerate(lines):
            if not raw or raw[0].isspace():
                continue
            s = raw.strip()
            if s.startswith("A leads "):
                lead_line = line_idx
                continue
            m = re.match(r"^([BCD](?:\s*\+\s*[BCD])*)\s+(?:loops?|sing)\b", s)
            if m:
                mics = {"ABCD".index(c) for c in re.findall(r"[BCD]", m.group(1))}
                candidates.append((line_idx, mics))
        if target_mics and candidates:
            exact = [li for li, mset in candidates if mset == target_mics]
            if exact:
                return exact[0]
            overlap = [li for li, mset in candidates if mset & target_mics]
            if overlap:
                return overlap[0]
        return lead_line

    def sync_playhead(self):
        """Highlight the currently playing passage & line in the .oke editor and update gutter."""
        text = self.editor_text()
        lines = text.split("\n")
        cues = _cue_lines(text)
        dur = getattr(self.desk, "duration", 0) or 0
        pos = self.desk.playhead_position() if getattr(self.desk, "ready", False) and dur > 0 else 0.0
        frac = max(0.0, min(1.0, pos / dur)) if dur > 0 else 0.0
        self._play_frac = frac

        active_line = self._active_oke_section_line(lines)
        active_span = None
        if active_line is not None:
            active_span = _passage_span(lines, active_line)
        elif cues:
            idx = min(len(cues) - 1, int(frac * len(cues)))
            active_line = cues[idx]
            active_span = _passage_span(lines, active_line)

        if active_line != self._active_line or active_span != self._active_span:
            self._active_line = active_line
            self._active_span = active_span
            buf = self.editor.get_buffer()
            start, end = buf.get_bounds()
            buf.remove_tag(self._tag_passage, start, end)
            buf.remove_tag(self._tag_line, start, end)
            if active_span is not None:
                lo, hi = active_span
                s_it = buf.get_iter_at_line(lo)
                e_it = buf.get_iter_at_line(hi)
                if not e_it.ends_line():
                    e_it.forward_to_line_end()
                buf.apply_tag(self._tag_passage, s_it, e_it)
            if active_line is not None:
                ls = buf.get_iter_at_line(active_line)
                le = ls.copy()
                if not le.ends_line():
                    le.forward_to_line_end()
                buf.apply_tag(self._tag_line, ls, le)

        self.gutter.queue_draw()

    def _scrub_from_gutter(self, y):
        dur = getattr(self.desk, "duration", 0) or 0
        if not getattr(self.desk, "ready", False) or dur <= 0:
            return
        buf = self.editor.get_buffer()
        cues = _cue_lines(self.editor_text())
        if not cues:
            return
        vscroll = self.editor_scroll.get_vadjustment().get_value()
        buf_y = y + vscroll
        first_y, _ = self.editor.get_line_yrange(buf.get_iter_at_line(cues[0]))
        last_y, last_h = self.editor.get_line_yrange(buf.get_iter_at_line(cues[-1]))
        span = max(1, (last_y + last_h) - first_y)
        frac = max(0.0, min(1.0, (buf_y - first_y) / span))
        self.desk.seek.set_value(frac * dur)
        self.sync_playhead()

    def _gutter_press(self, _w, event):
        if event.button != 1:
            return False
        self._dragging_gutter = True
        self._scrub_from_gutter(event.y)
        return True

    def _gutter_motion(self, _w, event):
        if self._dragging_gutter:
            self._scrub_from_gutter(event.y)
            return True
        return False

    def _gutter_release(self, _w, _event):
        self._dragging_gutter = False
        return False

    def _draw_gutter(self, widget, ctx):
        w, h = widget.get_allocated_width(), widget.get_allocated_height()
        ctx.set_source_rgb(0x1B / 255, 0x1E / 255, 0x1F / 255)
        ctx.rectangle(0, 0, w, h)
        ctx.fill()
        ctx.set_source_rgb(0x2E / 255, 0x32 / 255, 0x33 / 255)
        ctx.rectangle(w - 1, 0, 1, h)
        ctx.fill()

        buf = self.editor.get_buffer()
        line_count = buf.get_line_count()
        font = Pango.FontDescription.from_string("DejaVu Sans Mono 7.5")
        layout = widget.create_pango_layout("")
        layout.set_font_description(font)

        def line_vy(line_idx):
            ly, lh = self.editor.get_line_yrange(buf.get_iter_at_line(line_idx))
            _, wy = self.editor.buffer_to_window_coords(Gtk.TextWindowType.WIDGET, 0, ly)
            return wy, lh

        # Draw vertical playhead rail spanning playable cue lines
        cues = _cue_lines(self.editor_text())
        if cues:
            y0, _ = line_vy(cues[0])
            y1, h1 = line_vy(cues[-1])
            rail_top = y0 + 4
            rail_bot = y1 + h1 - 4
            if rail_bot > rail_top:
                ctx.set_source_rgb(0x2E / 255, 0x33 / 255, 0x35 / 255)
                ctx.rectangle(7, rail_top, 2, rail_bot - rail_top)
                ctx.fill()
                # Highlight active passage rail & amber progress
                if self._active_span is not None:
                    lo, hi = self._active_span
                    py0, _ = line_vy(lo)
                    py1, ph1 = line_vy(hi)
                    p_top = py0 + 2
                    p_bot = py1 + ph1 - 2
                    ctx.set_source_rgba(0xF4 / 255, 0xB4 / 255, 0x6D / 255, 0.85)
                    ctx.rectangle(7, p_top, 2, max(2, p_bot - p_top))
                    ctx.fill()

        # Draw line numbers aligned pixel-for-pixel with editor lines
        for line_idx in range(line_count):
            vy, lh = line_vy(line_idx)
            if vy + lh < 0 or vy > h:
                continue
            active = (line_idx == self._active_line)
            layout.set_text(str(line_idx + 1), -1)
            tw, th = layout.get_pixel_size()
            if active:
                ctx.set_source_rgb(0xF4 / 255, 0xB4 / 255, 0x6D / 255)
            else:
                ctx.set_source_rgb(0x5D / 255, 0x64 / 255, 0x63 / 255)
            ctx.move_to(w - tw - 6, vy + (lh - th) / 2)
            PangoCairo.show_layout(ctx, layout)

            # Amber playhead triangle on the active line
            if active:
                cy = vy + lh / 2
                ctx.set_source_rgb(0xF4 / 255, 0xB4 / 255, 0x6D / 255)
                ctx.move_to(3, cy - 4)
                ctx.line_to(10, cy)
                ctx.line_to(3, cy + 4)
                ctx.close_path()
                ctx.fill()
        return False

    def show_song(self, key):
        if key and key != self.selected_key:
            self.selected_key = key
            self.preview_scroll.get_vadjustment().set_value(0)
            self.render_song_inspector()

    def refresh(self):
        lib = self.desk.library
        row = lib.items.get(self.selected_key)
        if not row or not row.get_child_visible():
            row = next((r for r in self.song_list.get_children()
                        if hasattr(r, "key") and r.get_child_visible()), None)
        self.selected_key = row.key if row else None
        self.render_song_inspector()

    def _drag_current_song(self, _w, _ctx, sel, _info, _time):
        if self.selected_key:
            payload = self.catalog.text(self.selected_key)
            sel.set(sel.get_target(), 8, payload.encode("utf-8"))

    def render_song_inspector(self):
        for child in self.oke_view_box.get_children():
            child.destroy()
        self.related.hide()
        key = self.selected_key
        if not key:
            self.inspect_title.set_text("")
            return

        if key in self.desk.broken_songs:
            self.inspect_title.set_text(self.desk.broken_songs[key]["artist"])
        elif key in self.catalog.works:
            work = self.catalog.works[key]
            self.inspect_title.set_text(work["title"])
            try:
                for block in song_to_oke_blocks(self.desk, key):
                    self._preview_block(_markup_oke_block(block), block)
            except (OSError, KeyError, ValueError) as exc:
                self.desk.info = f"Could not read arrangement · {exc}"
        elif key in self.desk.songs:
            song = self.desk.songs[key]
            self.inspect_title.set_text(" · ".join(filter(None, (song["title"], song.get("artist")))))
            count = len(self.catalog.using[key])
            if count:
                self.related.set_label(f"{count} ↗")
                self.related.set_tooltip_text(f"Show arrangements using this recording ({count})")
                self.related.show()
            label = self.catalog.label(key)
            lines = list(original_lines(self.desk, key))
            if not lines:
                self._preview_block("Instrumental", self.catalog.text(key))
            for stamp, lyric, text in lines:
                color = "#d6dad8" if lyric else "#f4b46d"
                markup = (f'<span foreground="#929b99">{stamp}</span>  '
                          f'<span foreground="{color}">{GLib.markup_escape_text(text)}</span>')
                self._preview_block(markup, self._quote(text, label) if lyric else
                                    f"// {stamp} · {text} in {label}")
        path = self.catalog.works.get(key, {}).get("path")
        self.inspect_title.set_tooltip_text(str(path) if path else self.inspect_title.get_text())
        self.oke_view_box.show_all()

    @staticmethod
    def _quote(text, label):
        words = text.replace('"', '').strip()
        return f'"{words}" in {label}'

    def _preview_block(self, markup, payload):
        ev = Gtk.EventBox()
        ev.get_style_context().add_class("oke-block")
        ev.set_tooltip_text("Drag into editor · Double-click to insert")
        ev.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK
                      | Gdk.EventMask.BUTTON_PRESS_MASK)
        lbl = Gtk.Label(xalign=0)
        lbl.set_markup(markup)
        lbl.set_line_wrap(True)
        lbl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        lbl.set_max_width_chars(1)
        lbl.set_can_focus(False)
        lbl.get_style_context().add_class("oke-block-text")
        ev.add(lbl)
        ev.connect("enter-notify-event", lambda w, _e: w.get_style_context().add_class("hovered") or False)
        ev.connect("leave-notify-event", lambda w, _e: w.get_style_context().remove_class("hovered") or False)
        ev.connect("button-press-event", lambda _w, e: (self.insert_snippet(payload) or True)
                   if e.button == 1 and e.type == Gdk.EventType.DOUBLE_BUTTON_PRESS else False)
        ev.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, DRAG_TARGETS, Gdk.DragAction.COPY)

        def drag(_w, _ctx, sel, _info, _time):
            sel.set(sel.get_target(), 8, payload.encode("utf-8"))

        ev.connect("drag-data-get", drag)
        self.oke_view_box.pack_start(ev, False, False, 0)

    def _on_editor_drag_motion(self, widget, ctx, _x, _y, time_):
        widget.get_style_context().add_class("drop-target")
        Gdk.drag_status(ctx, Gdk.DragAction.COPY, time_)
        return True

    def _on_editor_drag_leave(self, widget, _ctx, _time):
        widget.get_style_context().remove_class("drop-target")

    def _request_drop(self, widget, ctx, _x, _y, time_):
        target = widget.drag_dest_find_target(ctx, None)
        if target is None:
            return False
        widget.drag_get_data(ctx, target, time_)
        return True

    def _on_editor_drop(self, widget, ctx, _x, _y, sel, info, time_):
        widget.get_style_context().remove_class("drop-target")
        widget.stop_emission_by_name("drag-data-received")
        data = sel.get_data()
        if data:
            raw = data.decode("utf-8", errors="replace")
            if info == SONG.info or sel.get_target().name() == "application/x-karaoke-song":
                raw = self.catalog.text(raw)
            self.insert_snippet(raw)
            Gtk.drag_finish(ctx, True, False, time_)
        else:
            Gtk.drag_finish(ctx, False, False, time_)
