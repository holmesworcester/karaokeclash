"""Playlist of separate .oke arrangements with scoped inline editing and selective merge."""
import math
import re

from gi.repository import Gdk, GLib, Gtk, Pango, PangoCairo

from clip_clock import recording_bpm
import desk_cues
import karaoke_files as files
from lyric_censor import censor_text
from oke_library import ComposeCatalog
from oke_live import LiveEdits
from oke_merge import merge_oke_texts
from routing import SONG

OKE_TARGET = Gtk.TargetEntry.new("application/x-karaoke-oke", Gtk.TargetFlags.SAME_APP, 9)
TEXT_TARGET = Gtk.TargetEntry.new("text/plain", 0, 10)
PL_ITEM_TARGET = Gtk.TargetEntry.new("application/x-karaoke-pl-item", Gtk.TargetFlags.SAME_APP, 11)
DRAG_TARGETS = [OKE_TARGET, TEXT_TARGET]
EDITOR_DROP_TARGETS = [OKE_TARGET, SONG, TEXT_TARGET]
PL_ROW_DRAG_TARGETS = [PL_ITEM_TARGET, OKE_TARGET, TEXT_TARGET]
PL_ROW_DROP_TARGETS = [PL_ITEM_TARGET, SONG, OKE_TARGET, TEXT_TARGET]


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
                if idx % 2 == 1:
                    esc = GLib.markup_escape_text(censor_text(part))
                    buf.append(f'<span foreground="#a8c9c9">{esc}</span>')
                else:
                    buf.append(GLib.markup_escape_text(part))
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


def _icon_button(name, title, draw_fn, *, toggle=False, tooltip=None):
    btn = Gtk.ToggleButton() if toggle else Gtk.Button()
    btn.set_name(name)
    btn.get_accessible().set_name(title)
    btn.set_tooltip_text(tooltip or title)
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


def _draw_chevron(ctx, w, h, expanded):
    ctx.set_line_width(1.4)
    ctx.set_line_cap(1)
    ctx.set_line_join(1)
    if expanded:
        ctx.move_to(w * 0.22, h * 0.36)
        ctx.line_to(w * 0.5, h * 0.66)
        ctx.line_to(w * 0.78, h * 0.36)
    else:
        ctx.move_to(w * 0.36, h * 0.22)
        ctx.line_to(w * 0.66, h * 0.5)
        ctx.line_to(w * 0.36, h * 0.78)
    ctx.stroke()


def _draw_playing_bars(ctx, w, h):
    ctx.set_source_rgb(0xF4 / 255, 0xB4 / 255, 0x6D / 255)
    bar_w = 2.0
    gap = 1.5
    total = bar_w * 3 + gap * 2
    x0 = (w - total) / 2
    heights = (h * 0.38, h * 0.78, h * 0.56)
    y_base = h * 0.86
    for i, bh in enumerate(heights):
        ctx.rectangle(x0 + i * (bar_w + gap), y_base - bh, bar_w, bh)
    ctx.fill()


def _draw_check(ctx, w, h):
    ctx.set_line_width(1.7)
    ctx.set_line_cap(1)
    ctx.set_line_join(1)
    ctx.move_to(w * 0.18, h * 0.52)
    ctx.line_to(w * 0.42, h * 0.76)
    ctx.line_to(w * 0.84, h * 0.24)
    ctx.stroke()


def _draw_cue_in_icon(ctx, w, h):
    """Arrow entering a vertical bar (->|): Cue-In section icon (no text)."""
    ctx.set_source_rgb(0x6E / 255, 0xE7 / 255, 0xB7 / 255)
    ctx.set_line_width(1.5)
    ctx.set_line_cap(1)
    ctx.set_line_join(1)
    mid = h * 0.5
    # Horizontal arrow pointing right into vertical gate bar
    ctx.move_to(1.5, mid)
    ctx.line_to(w - 4.5, mid)
    ctx.move_to(w - 7.5, mid - 3.0)
    ctx.line_to(w - 4.5, mid)
    ctx.line_to(w - 7.5, mid + 3.0)
    # Right vertical bar
    ctx.move_to(w - 2.0, 2.0)
    ctx.line_to(w - 2.0, h - 2.0)
    ctx.stroke()


def _draw_cue_out_icon(ctx, w, h):
    """Arrow exiting from a vertical bar (|->): Cue-Out section icon (no text)."""
    ctx.set_source_rgb(0xF4 / 255, 0xB4 / 255, 0x6D / 255)
    ctx.set_line_width(1.5)
    ctx.set_line_cap(1)
    ctx.set_line_join(1)
    mid = h * 0.5
    # Left vertical bar
    ctx.move_to(2.0, 2.0)
    ctx.line_to(2.0, h - 2.0)
    # Horizontal arrow exiting to the right
    ctx.move_to(4.5, mid)
    ctx.line_to(w - 1.5, mid)
    ctx.move_to(w - 4.5, mid - 3.0)
    ctx.line_to(w - 1.5, mid)
    ctx.line_to(w - 4.5, mid + 3.0)
    ctx.stroke()


class OkeComposeView(Gtk.Box):
    """Browse recordings and arrangements alongside a playlist of separate .oke arrangements."""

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

        # Playlist-of-arrangements UI state
        self._expanded_id = None
        self._focused_id = None
        self._scratch = False
        self._checked = set()
        self._last_checked_idx = -1
        self._next_offset = 0
        self._flash_id = None
        self._row_widgets = {}
        self._rebuilding_playlist = False
        self._cue_in_buttons = []   # list of (cue_dict, Gtk.ToggleButton)
        self._cue_out_buttons = []  # list of (cue_dict, Gtk.ToggleButton)
        self._syncing_cues = False
        self._cue_sig = None

        # -------- Column 1: Searchable Originals / Arrangements library --------
        col1 = desk.library
        col1.get_style_context().add_class("compose-col")
        col1.get_style_context().add_class("compose-library")
        col1.scroll.set_policy(Gtk.PolicyType.EXTERNAL, Gtk.PolicyType.AUTOMATIC)
        col1.scroll.set_min_content_width(220)
        col1.search.set_icon_from_icon_name(Gtk.EntryIconPosition.PRIMARY, None)
        col1.search.set_placeholder_text("🔍")
        col1.rows.set_filter_func(self._matches)
        col1.search.connect("changed", self._filtered)
        col1.enqueue = self.add_next_entry
        col1.search.connect("key-press-event", self._intercept_tab)
        if col1.search.get_parent() is col1:
            col1.remove(col1.search)
            srow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
            srow.get_style_context().add_class("lib-search-row")
            buttons = Gtk.Box(spacing=2, valign=Gtk.Align.CENTER)
            buttons.get_style_context().add_class("view-switch")
            self.originals_btn = _icon_button(
                "library.originals", "Originals", _record, toggle=True,
                tooltip="Originals — List the songs as they were recorded",
            )
            self.arrangements_btn = _icon_button(
                "library.arrangements", "Arrangements", _tracks, toggle=True,
                tooltip="Arrangements — List your own saved versions and mixes",
            )
            self.originals_btn.set_active(True)
            for mode, btn in enumerate((self.originals_btn, self.arrangements_btn)):
                buttons.pack_start(btn, False, False, 0)
                btn.connect("toggled", lambda _, target=bool(mode): self.switch(target))
            srow.pack_start(buttons, False, False, 3)
            srow.pack_start(col1.search, True, True, 0)
            add_song = Gtk.MenuButton()
            add_song.set_name("library.import")
            add_song.get_accessible().set_name("Add song")
            add_song.set_tooltip_text("Add song — Bring in a new song by name, link, or audio file")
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

        # -------- Column 2 (Right): Playlist of separate arrangements + inline .oke drawer & cue bars --------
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
        self.new_btn = _icon_button(
            "compose.new", "New", _draw_new_icon,
            tooltip="New — Stop the music and start an empty mix",
        )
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

        # Contextual multi-select bar (hidden unless 1+ playlist rows are checked)
        self.sel_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.sel_bar.set_name("compose.selection_bar")
        self.sel_bar.get_style_context().add_class("pl-sel-bar")
        self.sel_bar.set_no_show_all(True)
        self.sel_count_label = Gtk.Label(xalign=0)
        self.sel_count_label.get_style_context().add_class("pl-sel-count")
        self.merge_btn = Gtk.Button(label="Merge .oke")
        self.merge_btn.set_name("compose.merge")
        self.merge_btn.set_tooltip_text("Combine the selected playlist rows into a single new .oke arrangement")
        self.merge_btn.get_style_context().add_class("pl-sel-btn")
        self.merge_btn.get_style_context().add_class("merge")
        self.merge_btn.connect("clicked", lambda *_: self.merge_selected())
        self.remove_sel_btn = Gtk.Button(label="Remove")
        self.remove_sel_btn.set_name("compose.remove_selected")
        self.remove_sel_btn.set_tooltip_text("Remove all selected rows from the playlist")
        self.remove_sel_btn.get_style_context().add_class("pl-sel-btn")
        self.remove_sel_btn.connect("clicked", lambda *_: self.remove_selected())
        self.clear_sel_btn = Gtk.Button(label="×")
        self.clear_sel_btn.set_name("compose.clear_selection")
        self.clear_sel_btn.set_tooltip_text("Deselect all checked playlist rows (Esc)")
        self.clear_sel_btn.get_style_context().add_class("pl-sel-btn")
        self.clear_sel_btn.get_style_context().add_class("ghost")
        self.clear_sel_btn.connect("clicked", lambda *_: self.clear_selection())
        self.sel_bar.pack_start(self.sel_count_label, True, True, 0)
        self.sel_bar.pack_start(self.merge_btn, False, False, 0)
        self.sel_bar.pack_start(self.remove_sel_btn, False, False, 0)
        self.sel_bar.pack_start(self.clear_sel_btn, False, False, 0)
        self.sel_bar.hide()
        col3.pack_start(self.sel_bar, False, False, 0)

        # Reusable .oke editor stage (mounted inline inside expanded row, or full-height when empty/scratch)
        self.editor_stage = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.editor_stage.get_style_context().add_class("pl-drawer")

        # Top flush Cue-In row (above the .oke text, icon-denoted, no text label, wraps to 1-2 rows)
        self.cue_in_bar, self.cue_in_flow = self._make_cue_row(
            "compose.cue_in_row", "cue-row-in", _draw_cue_in_icon,
            "Cue-In points — Choose where this song enters (seeks immediately while playing)",
        )
        self.editor_stage.pack_start(self.cue_in_bar, False, False, 0)

        stage_row = self._stage_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        stage_row.get_style_context().add_class("oke-stage")

        self.gutter = Gtk.DrawingArea()
        self.gutter.set_name("compose.playhead_gutter")
        self.gutter.set_size_request(38, -1)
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

        self.editor.drag_dest_set(Gtk.DestDefaults.MOTION, EDITOR_DROP_TARGETS, Gdk.DragAction.COPY)
        self.editor.connect("drag-motion", self._on_editor_drag_motion)
        self.editor.connect("drag-leave", self._on_editor_drag_leave)
        self.editor.connect("drag-drop", self._request_drop)
        self.editor.connect("drag-data-received", self._on_editor_drop)

        self.editor_scroll = Gtk.ScrolledWindow()
        self.editor_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.editor_scroll.add(self.editor)
        self.editor_scroll.get_vadjustment().connect("value-changed", lambda *_: self.gutter.queue_draw())

        stage_row.pack_start(self.gutter, False, False, 0)
        stage_row.pack_start(self.editor_scroll, True, True, 0)
        self.editor_stage.pack_start(stage_row, True, True, 0)
        self.editor_stage.pack_start(self.live.status, False, False, 3)

        # Bottom flush Cue-Out row (below the .oke text expansion area, icon-denoted, no text label)
        self.cue_out_bar, self.cue_out_flow = self._make_cue_row(
            "compose.cue_out_row", "cue-row-out", _draw_cue_out_icon,
            "Cue-Out points — Click to arm exit at that bar (Skip exits on the next cue out)",
        )
        self.editor_stage.pack_start(self.cue_out_bar, False, False, 0)

        # Right pane body: either full-height scratch editor (when playlist empty or New) or scrollable playlist
        self.right_body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.playlist_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.playlist_box.set_name("compose.playlist")
        self.playlist_box.get_style_context().add_class("pl-list")
        self.playlist_scroll = Gtk.ScrolledWindow()
        self.playlist_scroll.get_style_context().add_class("pl-scroll")
        self.playlist_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.playlist_scroll.set_overlay_scrolling(True)
        self.playlist_scroll.add(self.playlist_box)
        self.playlist_scroll.set_no_show_all(True)

        # Allow dropping a library song onto empty playlist space to append
        self.playlist_scroll.drag_dest_set(Gtk.DestDefaults.MOTION, [SONG], Gdk.DragAction.COPY)
        self.playlist_scroll.connect("drag-motion", self._on_list_drag_motion)
        self.playlist_scroll.connect("drag-drop", self._request_drop)
        self.playlist_scroll.connect("drag-data-received", self._on_list_drop)

        self.right_body.pack_start(self.playlist_scroll, True, True, 0)
        col3.pack_start(self.right_body, True, True, 0)

        panes_all = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        panes_all.pack1(col1, True, False)
        panes_all.pack2(col3, True, True)
        self._panes = (panes_all,)
        self._last_widths = [0]
        panes_all.connect("size-allocate", self._fit_left)
        self.pack_start(panes_all, True, True, 0)

        desk.playlist.on_change = self._on_playlist_change
        self.render_playlist()

    # ---------------- Flush Cue-In / Cue-Out button rows ----------------

    def _make_cue_row(self, name, extra_class, draw_icon_fn, tooltip):
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        row.set_name(name)
        row.set_no_show_all(True)
        sc = row.get_style_context()
        sc.add_class("cue-row")
        sc.add_class(extra_class)

        icon = Gtk.DrawingArea(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        icon.set_size_request(14, 14)
        icon.set_tooltip_text(tooltip)
        icon.connect("draw", lambda w, c: (draw_icon_fn(c, w.get_allocated_width(), w.get_allocated_height()), False)[1])
        icon.show()
        row.pack_start(icon, False, False, 2)

        flow = Gtk.FlowBox()
        flow.set_name(f"{name}.flow")
        flow.get_style_context().add_class("cue-flow")
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_homogeneous(False)
        flow.set_row_spacing(3)
        flow.set_column_spacing(4)
        flow.set_min_children_per_line(1)
        flow.set_max_children_per_line(16)
        flow.set_activate_on_single_click(False)
        flow.show()
        row.pack_start(flow, True, True, 0)
        return row, flow

    def _cue_target_item(self):
        pl = self.desk.playlist
        if self._expanded_id:
            item = pl.item_by_id(self._expanded_id)
            if item:
                return item
        if self._focused_id:
            item = pl.item_by_id(self._focused_id)
            if item:
                return item
        return pl.current

    def _refresh_cue_bars(self, *, force=False):
        item = self._cue_target_item()
        if not item or self._scratch:
            self._cue_sig = None
            self._cue_in_buttons.clear()
            self._cue_out_buttons.clear()
            self.cue_in_bar.hide()
            self.cue_out_bar.hide()
            return
        sig = (
            item.get("id"),
            item.get("song"),
            item.get("piece"),
            self._entry_text(item),
        )
        if not force and sig == self._cue_sig:
            self._update_cue_states()
            return
        self._cue_sig = sig

        cues = desk_cues.resolve_item_cues(self.desk, item)
        cue_ins = cues["cue_ins"]
        cue_outs = cues["cue_outs"]

        for flow, store in ((self.cue_in_flow, self._cue_in_buttons), (self.cue_out_flow, self._cue_out_buttons)):
            store.clear()
            for child in list(flow.get_children()):
                child.destroy()

        for k, cue in enumerate(cue_ins):
            label = desk_cues.short_cue_label(cue, "in")
            btn = Gtk.ToggleButton(label=label)
            btn.set_name(f"compose.cue_in.{k}")
            btn.set_tooltip_text(desk_cues.cue_tooltip(cue, "in"))
            sc = btn.get_style_context()
            sc.add_class("cue-btn")
            sc.add_class("cue-in")
            if cue.get("auto"):
                sc.add_class("cue-auto")
            btn.connect("toggled", self._on_cue_in_toggled, item["id"], cue)
            btn.show()
            self.cue_in_flow.add(btn)
            self._cue_in_buttons.append((cue, btn))

        for k, cue in enumerate(cue_outs):
            label = desk_cues.short_cue_label(cue, "out")
            btn = Gtk.ToggleButton(label=label)
            btn.set_name(f"compose.cue_out.{k}")
            btn.set_tooltip_text(desk_cues.cue_tooltip(cue, "out"))
            sc = btn.get_style_context()
            sc.add_class("cue-btn")
            sc.add_class("cue-out")
            if cue.get("auto"):
                sc.add_class("cue-auto")
            btn.connect("toggled", self._on_cue_out_toggled, item["id"], cue)
            btn.show()
            self.cue_out_flow.add(btn)
            self._cue_out_buttons.append((cue, btn))

        if cue_ins:
            self.cue_in_bar.show()
        else:
            self.cue_in_bar.hide()
        if cue_outs:
            self.cue_out_bar.show()
        else:
            self.cue_out_bar.hide()
        self._update_cue_states()

    def _on_cue_in_toggled(self, btn, item_id, cue):
        if self._syncing_cues:
            return
        item = self.desk.playlist.item_by_id(item_id)
        if not item:
            return
        if not btn.get_active():
            # Keep the clicked IN selected if clicked again while active, and seek to it if playing
            self._syncing_cues = True
            try:
                btn.set_active(True)
            finally:
                self._syncing_cues = False
        bar = int(cue.get("bar") or 1)
        item["cueInBar"] = bar
        item["cueInSec"] = cue.get("time_sec")
        self.desk.save()
        # If this item is currently active on the desk, seek straight to this Cue-In bar
        cur = self.desk.playlist.current
        if cur and cur.get("id") == item_id and getattr(self.desk, "ready", False):
            pos = desk_cues.cue_target_seconds(self.desk, self.desk.backing, cue)
            self.desk.seek_to(pos)
            self.sync_playhead()
        else:
            self._update_cue_states()

    def _on_cue_out_toggled(self, btn, item_id, cue):
        if self._syncing_cues:
            return
        pl = self.desk.playlist
        item = pl.item_by_id(item_id)
        if not item:
            return
        bar = int(cue.get("bar") or 1)
        cur = pl.current
        is_current = bool(cur and cur.get("id") == item_id)
        if not btn.get_active():
            item.pop("cueOutBar", None)
            if is_current and pl.armed_cue_out and pl.armed_cue_out.get("item_id") == item_id:
                pl.cancel_cue_out()
            self.desk.save()
            self._update_cue_states()
            return
        item["cueOutBar"] = bar
        self.desk.save()
        if is_current and getattr(self.desk, "ready", False) and self.desk.audio.call("playing") and pl.next_item:
            pl.arm_cue_out(cue)
        self._update_cue_states()

    def _update_cue_states(self):
        item = self._cue_target_item()
        if not item or (not self._cue_in_buttons and not self._cue_out_buttons):
            return
        pl = self.desk.playlist
        cur = pl.current
        is_current = bool(cur and cur.get("id") == item.get("id") and getattr(self.desk, "ready", False))
        cur_bar = desk_cues.current_song_bar(self.desk) if is_current else 0.0
        cur_sec = float(self.desk.playhead_position()) if is_current else 0.0

        selected_in = item.get("cueInBar")
        if selected_in is None and self._cue_in_buttons:
            selected_in = self._cue_in_buttons[0][0].get("bar")

        armed = pl.armed_cue_out if (is_current and pl.armed_cue_out and pl.armed_cue_out.get("item_id") == item.get("id")) else None
        selected_out = armed.get("bar") if armed else item.get("cueOutBar")
        next_out = desk_cues.next_upcoming_cue_out(
            [c for c, _ in self._cue_out_buttons], cur_bar, cur_sec, selected_bar=selected_out
        ) if is_current else None
        next_out_bar = int(next_out["bar"]) if (next_out and next_out.get("bar") is not None) else None

        self._syncing_cues = True
        try:
            for cue, btn in self._cue_in_buttons:
                bar = int(cue["bar"]) if cue.get("bar") is not None else None
                past = is_current and desk_cues.cue_is_past(cue, cur_bar, cur_sec, kind="in")
                sc = btn.get_style_context()
                if past:
                    sc.add_class("cue-past")
                else:
                    sc.remove_class("cue-past")
                want_active = (selected_in is not None and bar is not None and bar == int(selected_in))
                if btn.get_active() != want_active:
                    btn.set_active(want_active)

            for cue, btn in self._cue_out_buttons:
                bar = int(cue["bar"]) if cue.get("bar") is not None else None
                past = is_current and desk_cues.cue_is_past(cue, cur_bar, cur_sec, kind="out")
                sc = btn.get_style_context()
                if past:
                    sc.add_class("cue-past")
                else:
                    sc.remove_class("cue-past")
                if not past and next_out_bar is not None and bar is not None and bar == next_out_bar:
                    sc.add_class("cue-next")
                else:
                    sc.remove_class("cue-next")
                want_active = (selected_out is not None and bar is not None and bar == int(selected_out) and not past)
                if btn.get_active() != want_active:
                    btn.set_active(want_active)
        finally:
            self._syncing_cues = False

    # ---------------- Playlist helpers & rendering ----------------

    def _detach_editor_stage(self):
        parent = self.editor_stage.get_parent()
        if parent is not None:
            parent.remove(self.editor_stage)

    def _entry_text(self, item):
        if item.get("pieceText") is not None:
            return item["pieceText"]
        piece = item.get("piece")
        if piece and piece in self.catalog.works:
            try:
                return self.catalog.text(piece)
            except (OSError, KeyError, ValueError):
                return ""
        version = item.get("version")
        if version:
            details = self.desk.versions.details.get(version, {})
            if details.get("text"):
                return details["text"]
            work = next((w for w in self.catalog.works.values() if w.get("version") == version), None)
            if work and work.get("text"):
                return work["text"]
        song = item.get("song")
        if song and song in self.desk.songs:
            try:
                return self.catalog.text(song)
            except (OSError, KeyError, ValueError):
                return ""
        return ""

    def _entry_display(self, item):
        song = item.get("song")
        song_rec = self.desk.songs.get(song) or self.desk.versions.extra.get(song, {}) if song else {}
        source = item.get("sourceTitle") or song_rec.get("title") or item.get("label") or "Untitled mix"
        piece_title = item.get("pieceTitle") or ""
        if not piece_title and item.get("piece") in self.catalog.works:
            piece_title = self.catalog.works[item["piece"]].get("title", "")
        subtitle = piece_title if piece_title and piece_title != source else ""
        bpm = item.get("bpm")
        if bpm is None and song_rec:
            bpm = recording_bpm(song_rec)
        return source, subtitle, bpm

    def _entry_dirty(self, item):
        if item.get("pieceText") is None:
            return False
        piece = item.get("piece")
        if piece and piece in self.catalog.works:
            return item["pieceText"] != (self.catalog.works[piece].get("text") or "")
        saved = item.get("_savedText")
        if saved is not None:
            return item["pieceText"] != saved
        return piece is None and bool(item.get("merged"))

    def _entry_needs_compile(self, item):
        """Return True only when the row has no compiled version matching its text.

        External edits to the backing .oke file on disk make _entry_dirty True
        (the row differs from disk), but do NOT invalidate the row's own already
        compiled version snapshot — double-clicking it should play instantly
        instead of showing "Preparing arrangement…" on every click.
        """
        import oke
        text = self._entry_text(item)
        if not text.strip():
            return False
        version = item.get("version")
        if version:
            details_map = getattr(self.desk.versions, "details", None) or {}
            details = details_map.get(version)
            if details is not None:
                built_text = details.get("text")
                if built_text is not None:
                    try:
                        return oke.strip_metadata(built_text) != oke.strip_metadata(text)
                    except ValueError:
                        return built_text != text
                return self._entry_dirty(item)
            if not details_map:
                return self._entry_dirty(item)
            return True
        piece = item.get("piece")
        work = self.catalog.works.get(piece) if piece else None
        if work and work.get("version"):
            work_text = work.get("text") or ""
            try:
                same = oke.strip_metadata(work_text) == oke.strip_metadata(text)
            except ValueError:
                same = work_text == text
            if same:
                item["version"] = work["version"]
                return False
        return bool(
            item.get("piece") is not None
            or item.get("merged")
            or item.get("graphMeta")
            or self._entry_dirty(item)
        )

    def _build_playlist_item_for_key(self, key):
        d = self.desk
        work = self.catalog.works.get(key)
        if work:
            song = work.get("song")
            song_rec = d.songs.get(song) or d.versions.extra.get(song, {}) if song else {}
            source_title = song_rec.get("title") or work["title"]
            try:
                text = self.catalog.text(key)
            except (OSError, KeyError, ValueError):
                text = work.get("text") or ""
            return dict(
                song=song,
                version=work.get("version") or "",
                piece=key,
                title=work["title"],
                text=text,
                source_title=source_title,
                bpm=recording_bpm(song_rec) if song_rec else None,
            )
        song_rec = d.songs.get(key) or d.versions.extra.get(key)
        if not song_rec:
            return None
        try:
            text = self.catalog.text(key)
        except (OSError, KeyError, ValueError):
            text = ""
        return dict(
            song=key,
            version="",
            piece=None,
            title=song_rec["title"],
            text=text,
            source_title=song_rec["title"],
            bpm=recording_bpm(song_rec),
        )

    def _on_playlist_change(self):
        if self._rebuilding_playlist:
            return
        entries = self.desk.playlist.entries
        valid_ids = {row["id"] for row in entries}
        self._checked &= valid_ids
        if self._expanded_id not in valid_ids:
            self._expanded_id = None
        if self._focused_id not in valid_ids:
            self._focused_id = None
        if entries:
            self._scratch = False
        self.render_playlist()

    def _update_selection_bar(self):
        n = len(self._checked)
        if n == 0:
            self.sel_bar.hide()
            return
        self.sel_count_label.set_text(f"{n} selected")
        self.merge_btn.set_sensitive(n >= 2)
        self.sel_bar.show()
        for child in self.sel_bar.get_children():
            child.show()

    def clear_selection(self):
        self._checked.clear()
        self._last_checked_idx = -1
        self.render_playlist()

    def remove_selected(self):
        if not self._checked:
            return
        drop = set(self._checked)
        self._checked.clear()
        self._last_checked_idx = -1
        self.desk.playlist.remove(drop)

    def toggle_checked(self, item_id, *, range_select=False):
        entries = self.desk.playlist.entries
        idx = self.desk.playlist.index(item_id)
        if idx is None:
            return
        if range_select and 0 <= self._last_checked_idx < len(entries):
            lo, hi = sorted((self._last_checked_idx, idx))
            for i in range(lo, hi + 1):
                self._checked.add(entries[i]["id"])
        else:
            if item_id in self._checked:
                self._checked.remove(item_id)
            else:
                self._checked.add(item_id)
        self._last_checked_idx = idx
        self.render_playlist()

    def toggle_expand(self, item_id):
        if self._expanded_id == item_id:
            self._expanded_id = None
            self.render_playlist()
            return
        self._focus_entry(item_id, expand=True)

    def _focus_entry(self, item_id, *, expand=None):
        item = self.desk.playlist.item_by_id(item_id)
        if not item:
            return
        self.live.stop()
        self._scratch = False
        self._focused_id = item_id
        if expand is not None:
            self._expanded_id = item_id if expand else None
        cur = self.desk.playlist.current
        self._playing_item = item_id if cur and cur.get("id") == item_id else None
        piece = item.get("piece")
        version = item.get("version") or None
        text = self._entry_text(item)
        title = item.get("pieceTitle") or item.get("label") or "Untitled mix"
        self._piece = piece
        self._version = version
        self._file_text = self.catalog.works.get(piece, {}).get("text") if piece else None
        self._loaded_text = text if cur and cur.get("id") == item_id else None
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
        self.render_playlist()
        self.sync_playhead()

    def merge_selected(self):
        """Merge 2+ checked playlist arrangements into a new inline item while keeping originals separate."""
        entries = self.desk.playlist.entries
        selected = [(i, row) for i, row in enumerate(entries) if row["id"] in self._checked]
        if len(selected) < 2:
            return None
        pairs = []
        name_parts = []
        seen_sources = set()
        for _, row in selected:
            src, sub, _ = self._entry_display(row)
            label = f"{src} · {sub}" if sub else src
            pairs.append((label, self._entry_text(row)))
            part = sub if src in seen_sources and sub else src
            seen_sources.add(src)
            if part not in name_parts:
                name_parts.append(part)
        merged_text = merge_oke_texts(pairs)
        merged_title = " + ".join(name_parts[:3]) + (f" +{len(name_parts) - 3}" if len(name_parts) > 3 else "")
        first_row = selected[0][1]
        insert_pos = selected[-1][0] + 1
        self._checked.clear()
        self._last_checked_idx = -1
        self._rebuilding_playlist = True
        try:
            merged = self.desk.playlist.insert_item(
                dict(
                    song=first_row.get("song"),
                    label=merged_title,
                    version="",
                    piece=None,
                    pieceTitle=merged_title,
                    pieceText=merged_text,
                    sourceTitle=merged_title,
                    bpm=first_row.get("bpm"),
                    merged=True,
                ),
                position=insert_pos,
            )
        finally:
            self._rebuilding_playlist = False
        self._flash_id = merged["id"]
        self._focus_entry(merged["id"], expand=True)
        GLib.timeout_add(750, self._clear_flash, merged["id"])
        return merged

    def _clear_flash(self, item_id):
        if not self.desk.closed and self._flash_id == item_id:
            self._flash_id = None
            card = self._row_widgets.get(item_id, {}).get("card")
            if card:
                card.get_style_context().remove_class("flash-new")
        return False

    def render_playlist(self):
        entries = self.desk.playlist.entries
        cur_id = (self.desk.playlist.current or {}).get("id")
        sig = (
            bool(self._scratch),
            cur_id,
            self._expanded_id,
            self._flash_id,
            frozenset(self._checked),
            tuple((e["id"], self._entry_display(e), self._entry_dirty(e)) for e in entries),
        )
        if sig == getattr(self, "_last_playlist_sig", None) and (not entries or self._row_widgets):
            return
        self._last_playlist_sig = sig
        self._detach_editor_stage()
        for child in list(self.playlist_box.get_children()):
            child.destroy()
        self._row_widgets.clear()
        self._update_selection_bar()

        if not entries or self._scratch:
            self.playlist_scroll.hide()
            self._stage_row.set_size_request(-1, -1)
            self.right_body.pack_start(self.editor_stage, True, True, 0)
            self.editor_stage.show_all()
            self._refresh_cue_bars()
            if not self.live.status.get_text():
                self.live.status.hide()
            return

        self.playlist_scroll.show()
        cur_id = (self.desk.playlist.current or {}).get("id")
        any_checked = bool(self._checked)

        for idx, item in enumerate(entries):
            item_id = item["id"]
            is_playing = item_id == cur_id
            is_checked = item_id in self._checked
            is_expanded = item_id == self._expanded_id
            is_dirty = self._entry_dirty(item)
            source, subtitle, bpm = self._entry_display(item)

            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            card.set_name(f"compose.playlist.item.{idx}")
            ctx = card.get_style_context()
            ctx.add_class("pl-card")
            if is_playing:
                ctx.add_class("is-playing")
            if is_checked:
                ctx.add_class("is-checked")
            if item_id == self._flash_id:
                ctx.add_class("flash-new")

            row_ev = Gtk.EventBox()
            row_ev.get_style_context().add_class("pl-row")
            row_ev.add_events(
                Gdk.EventMask.ENTER_NOTIFY_MASK
                | Gdk.EventMask.LEAVE_NOTIFY_MASK
                | Gdk.EventMask.BUTTON_PRESS_MASK
            )
            row_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)

            # Left slot: index / playing bars / hover-or-active checkbox
            left_slot = Gtk.Overlay()
            left_slot.set_size_request(24, 22)
            if is_playing:
                indicator = Gtk.DrawingArea(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
                indicator.set_size_request(14, 14)
                indicator.connect("draw", lambda w, c: (_draw_playing_bars(c, w.get_allocated_width(), w.get_allocated_height()), False)[1])
            else:
                indicator = Gtk.Label(label=str(idx + 1), xalign=0.5)
                indicator.get_style_context().add_class("pl-idx")
            left_slot.add(indicator)

            chk = Gtk.ToggleButton(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
            chk.set_name(f"compose.playlist.check.{idx}")
            chk.get_accessible().set_name(f"Select {source}")
            chk.set_tooltip_text(f"Select {source} for batch merge or removal (Shift-click for range)")
            chk.get_style_context().add_class("pl-chk")
            chk.set_active(is_checked)
            chk.set_no_show_all(True)
            chk_area = Gtk.DrawingArea(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
            chk_area.set_size_request(10, 10)

            def draw_chk(w, c, b=chk):
                if b.get_active():
                    col = b.get_style_context().get_color(b.get_state_flags())
                    c.set_source_rgba(col.red, col.green, col.blue, col.alpha)
                    _draw_check(c, w.get_allocated_width(), w.get_allocated_height())
                return False

            chk_area.connect("draw", draw_chk)
            chk_area.show()
            chk.add(chk_area)

            def on_chk_clicked(b, iid=item_id):
                if b.get_active() == (iid in self._checked):
                    return
                self.toggle_checked(iid)

            chk.connect("toggled", on_chk_clicked)
            if any_checked or is_checked:
                chk.show()
                indicator.set_opacity(0.0)
            left_slot.add_overlay(chk)
            row_box.pack_start(left_slot, False, False, 0)

            # Main: Source title + muted arrangement subtitle + optional tiny dirty dot
            main_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            title_lbl = Gtk.Label(label=source, xalign=0, ellipsize=Pango.EllipsizeMode.END)
            title_lbl.get_style_context().add_class("pl-title")
            main_box.pack_start(title_lbl, False, False, 0)
            sub_lbl = Gtk.Label(label=subtitle, xalign=0, ellipsize=Pango.EllipsizeMode.END)
            sub_lbl.get_style_context().add_class("pl-sub")
            sub_lbl.set_no_show_all(True)
            if subtitle:
                sub_lbl.show()
            main_box.pack_start(sub_lbl, True, True, 0)

            dirty_dot = Gtk.Box(valign=Gtk.Align.CENTER)
            dirty_dot.set_size_request(5, 5)
            dirty_dot.get_style_context().add_class("pl-dirty")
            dirty_dot.set_no_show_all(True)
            if is_dirty:
                dirty_dot.show()
            main_box.pack_start(dirty_dot, False, False, 0)
            row_box.pack_start(main_box, True, True, 0)

            # Right: BPM + thin disclosure chevron + hover remove ×
            if bpm:
                bpm_lbl = Gtk.Label(label=str(bpm), xalign=1)
                bpm_lbl.set_width_chars(3)
                bpm_lbl.get_style_context().add_class("pl-bpm")
                row_box.pack_start(bpm_lbl, False, False, 2)

            chev = Gtk.Button(valign=Gtk.Align.CENTER)
            chev.set_name(f"compose.playlist.expand.{idx}")
            chev.get_accessible().set_name(f"{'Collapse' if is_expanded else 'Edit'} {source}")
            chev.set_tooltip_text("Hide the inline .oke editor" if is_expanded else "Open the inline .oke editor for this row")
            chev.get_style_context().add_class("pl-chev")
            if is_expanded:
                chev.get_style_context().add_class("expanded")
            chev_area = Gtk.DrawingArea(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
            chev_area.set_size_request(11, 11)

            def draw_chev(w, c, b=chev, exp=is_expanded):
                col = b.get_style_context().get_color(b.get_state_flags())
                c.set_source_rgba(col.red, col.green, col.blue, col.alpha)
                _draw_chevron(c, w.get_allocated_width(), w.get_allocated_height(), exp)
                return False

            chev_area.connect("draw", draw_chev)
            chev.add(chev_area)
            chev.connect("clicked", lambda _b, iid=item_id: self.toggle_expand(iid))
            row_box.pack_start(chev, False, False, 0)

            rm = Gtk.Button(label="×", valign=Gtk.Align.CENTER)
            rm.set_name(f"compose.playlist.remove.{idx}")
            rm.get_accessible().set_name(f"Remove {source}")
            rm.set_tooltip_text(f"Remove {source} from the playlist")
            rm.get_style_context().add_class("pl-rm")
            rm.connect("clicked", lambda _b, iid=item_id: self.desk.playlist.remove({iid}))
            row_box.pack_start(rm, False, False, 0)

            row_ev.add(row_box)

            def on_enter(w, _e, box_chk=chk, ind=indicator, checked=is_checked):
                w.get_style_context().add_class("hovered")
                box_chk.show()
                ind.set_opacity(0.0)
                return False

            def on_leave(w, e, box_chk=chk, ind=indicator, iid=item_id):
                if e.detail == Gdk.NotifyType.INFERIOR:
                    return False
                w.get_style_context().remove_class("hovered")
                if not self._checked and iid not in self._checked:
                    box_chk.hide()
                    ind.set_opacity(1.0)
                return False

            def on_press(_w, e, iid=item_id):
                if e.button != 1:
                    return False
                if e.type == Gdk.EventType.DOUBLE_BUTTON_PRESS:
                    self.activate_entry(iid)
                    return True
                if e.state & Gdk.ModifierType.CONTROL_MASK:
                    self.toggle_checked(iid)
                    return True
                if e.state & Gdk.ModifierType.SHIFT_MASK:
                    self.toggle_checked(iid, range_select=True)
                    return True
                return False

            row_ev.connect("enter-notify-event", on_enter)
            row_ev.connect("leave-notify-event", on_leave)
            row_ev.connect("button-press-event", on_press)

            # Drag source for reordering + drop target for reorder / library song / Column 2 snippet
            row_ev.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, PL_ROW_DRAG_TARGETS, Gdk.DragAction.MOVE | Gdk.DragAction.COPY)
            row_ev.connect("drag-data-get", self._on_pl_row_drag_get, item_id)
            card.drag_dest_set(Gtk.DestDefaults.MOTION, PL_ROW_DROP_TARGETS, Gdk.DragAction.MOVE | Gdk.DragAction.COPY)
            card.connect("drag-motion", self._on_pl_row_drag_motion, row_ev)
            card.connect("drag-leave", self._on_pl_row_drag_leave)
            card.connect("drag-drop", self._request_drop)
            card.connect("drag-data-received", self._on_pl_row_drop, item_id)

            card.pack_start(row_ev, False, False, 0)
            if is_expanded:
                self._stage_row.set_size_request(-1, 240)
                card.pack_start(self.editor_stage, False, False, 0)

            self.playlist_box.pack_start(card, False, False, 0)
            self._row_widgets[item_id] = dict(card=card, title=title_lbl, sub=sub_lbl, dirty=dirty_dot)

        self.playlist_box.show_all()
        self._refresh_cue_bars()
        if not self.live.status.get_text():
            self.live.status.hide()

    def _on_pl_row_drag_get(self, _w, _ctx, sel, info, _time, item_id):
        if info == PL_ITEM_TARGET.info or sel.get_target().name() == "application/x-karaoke-pl-item":
            sel.set(sel.get_target(), 8, item_id.encode("utf-8"))
        else:
            item = self.desk.playlist.item_by_id(item_id)
            if item:
                sel.set(sel.get_target(), 8, self._entry_text(item).encode("utf-8"))

    def _on_pl_row_drag_motion(self, card, ctx, _x, y, time_, row_ev):
        targets = [t.name() for t in ctx.list_targets()]
        ctx_sc = card.get_style_context()
        for cls in ("drop-before", "drop-after", "drop-into"):
            ctx_sc.remove_class(cls)
        if "application/x-karaoke-pl-item" in targets or "application/x-karaoke-song" in targets:
            h = max(1, row_ev.get_allocated_height())
            ctx_sc.add_class("drop-before" if y < h * 0.5 else "drop-after")
            action = Gdk.DragAction.MOVE if "application/x-karaoke-pl-item" in targets else Gdk.DragAction.COPY
        else:
            ctx_sc.add_class("drop-into")
            action = Gdk.DragAction.COPY
        Gdk.drag_status(ctx, action, time_)
        return True

    def _on_pl_row_drag_leave(self, card, _ctx, _time):
        sc = card.get_style_context()
        for cls in ("drop-before", "drop-after", "drop-into"):
            sc.remove_class(cls)

    def _on_pl_row_drop(self, card, ctx, _x, _y, sel, info, time_, target_id):
        sc = card.get_style_context()
        before = sc.has_class("drop-before")
        into = sc.has_class("drop-into")
        for cls in ("drop-before", "drop-after", "drop-into"):
            sc.remove_class(cls)
        card.stop_emission_by_name("drag-data-received")
        data = sel.get_data()
        if not data:
            Gtk.drag_finish(ctx, False, False, time_)
            return
        raw = data.decode("utf-8", errors="replace")
        tname = sel.get_target().name()
        target_idx = self.desk.playlist.index(target_id)
        if target_idx is None:
            Gtk.drag_finish(ctx, False, False, time_)
            return
        if info == PL_ITEM_TARGET.info or tname == "application/x-karaoke-pl-item":
            src_idx = self.desk.playlist.index(raw)
            if src_idx is not None and raw != target_id:
                dest = target_idx if before else target_idx + 1
                if src_idx < dest:
                    dest -= 1
                self.desk.playlist.move(raw, dest)
            Gtk.drag_finish(ctx, True, False, time_)
            return
        if info == SONG.info or tname == "application/x-karaoke-song":
            if self.catalog.works.get(raw, {}).get("graph"):
                ok = self.queue_mix(raw, target_idx if before else target_idx + 1)
                Gtk.drag_finish(ctx, ok, False, time_)
                return
            spec = self._build_playlist_item_for_key(raw)
            if spec:
                pos = target_idx if before else target_idx + 1
                item = self.desk.playlist.enqueue(raw if spec["song"] is None else spec["song"], position=pos,
                                                  version=spec["version"], piece=spec["piece"], title=spec["title"],
                                                  text=spec["text"], source_title=spec["source_title"], bpm=spec["bpm"])
                if item:
                    self._flash_id = item["id"]
                    self.render_playlist()
                    GLib.timeout_add(750, self._clear_flash, item["id"])
            Gtk.drag_finish(ctx, True, False, time_)
            return
        if into:
            self._focus_entry(target_id, expand=True)
            self.insert_snippet(raw)
            Gtk.drag_finish(ctx, True, False, time_)
            return
        Gtk.drag_finish(ctx, False, False, time_)

    def _on_list_drag_motion(self, _w, ctx, _x, _y, time_):
        Gdk.drag_status(ctx, Gdk.DragAction.COPY, time_)
        return True

    def _on_list_drop(self, widget, ctx, _x, _y, sel, info, time_):
        widget.stop_emission_by_name("drag-data-received")
        data = sel.get_data()
        if not data:
            Gtk.drag_finish(ctx, False, False, time_)
            return
        key = data.decode("utf-8", errors="replace")
        if self.catalog.works.get(key, {}).get("graph"):
            Gtk.drag_finish(ctx, self.queue_mix(key), False, time_)
            return
        spec = self._build_playlist_item_for_key(key)
        if spec:
            self.desk.playlist.enqueue(spec["song"] or key, version=spec["version"], piece=spec["piece"],
                                       title=spec["title"], text=spec["text"],
                                       source_title=spec["source_title"], bpm=spec["bpm"])
            Gtk.drag_finish(ctx, True, False, time_)
            return
        Gtk.drag_finish(ctx, False, False, time_)

    # ---------------- Library filtering & mode switch ----------------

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
        if hasattr(self.desk, "handle_text_scale_key") and self.desk.handle_text_scale_key(event):
            return True
        if event.keyval == Gdk.KEY_Escape and self._checked:
            self.clear_selection()
            return True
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
            widget.set_position(max(260, round(rect.width * 0.34)))

    def editor_text(self):
        buf = self.editor.get_buffer()
        return buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)

    def insert_snippet(self, snippet):
        text = snippet.strip()
        if not text:
            return
        # When viewing a collapsed playlist, expand the playing/focused row so snippets stay scoped to one arrangement.
        entries = self.desk.playlist.entries
        if entries and not self._scratch and self._expanded_id is None:
            target = (self.desk.playlist.current or entries[0])["id"]
            self._focus_entry(target, expand=True)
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

    def _load_editor_text(self, title, text, piece=None, version=None, *, focused_id=None):
        self._scratch = False
        self._focused_id = focused_id
        if focused_id is None:
            self._expanded_id = None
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
        self.render_playlist()
        self.sync_playhead()

    def _set_now_playing_text(self, title, text, piece=None, version=None):
        self.live.stop()
        cur = self.desk.playlist.current or {}
        cur_id = cur.get("id")
        if cur_id != self._playing_item:
            self._next_offset = 0
        self._playing_item = cur_id
        if self.desk.versions.library and version:
            work = self.catalog.works.get(piece)
            if not work:
                piece = next((k for k, v in self.catalog.works.items() if v["version"] == version), None)
                work = self.catalog.works.get(piece)
            if work:
                title = work["title"]
        if cur:
            cur["piece"] = piece
            cur["pieceTitle"] = title
            if cur.get("pieceText") is None or "liveCues" not in cur:
                cur["pieceText"] = text
            cur.setdefault("_savedText", text)
            if not cur.get("sourceTitle"):
                rec = self.desk.songs.get(cur.get("song")) or self.desk.versions.extra.get(cur.get("song"), {})
                cur["sourceTitle"] = rec.get("title") or title
        # Keep a different manually expanded arrangement untouched if the user is editing it.
        if self._expanded_id and cur_id and self._expanded_id != cur_id:
            self.render_playlist()
            return
        self._load_editor_text(title, text, piece, version, focused_id=cur_id)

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
        title = self.piece_name.get_text()
        text = self.editor_text()
        self.desk.session["oke_current_name"] = title
        self.desk.session["oke_current_text"] = text
        if self._focused_id:
            item = self.desk.playlist.item_by_id(self._focused_id)
            if item is not None:
                item["pieceTitle"] = title
                item["label"] = title or item.get("label") or "Untitled mix"
                item["pieceText"] = text
                widgets = self._row_widgets.get(self._focused_id)
                if widgets:
                    src, sub, _ = self._entry_display(item)
                    widgets["title"].set_text(src)
                    widgets["sub"].set_text(sub)
                    widgets["sub"].set_visible(bool(sub))
                    widgets["dirty"].set_visible(self._entry_dirty(item))
        if widget is not self.piece_name:
            if self.desk.info.startswith("Check the arrangement · "):
                self.desk.info = ""
            self.live.changed()
        self.desk.save()
        self._refresh_cue_bars()
        self.gutter.queue_draw()
        self._update_cue_states()

    def _new_piece(self, *_):
        if self.desk.preparing_version is not None:
            self.desk.builder_request += 1
            self.desk.preparing_version = None
            self.desk.info = ""
        if self._pending:
            self._pending.cancel()
            self.desk.info = ""
        if self.desk.audio.call("playing"):
            self.desk.play_pause()
        self.live.stop()
        self._scratch = True
        self._expanded_id = None
        self._focused_id = None
        self._playing_item = None
        self._piece = None
        self._version = None
        self._file_text = None
        self._loaded_text = None
        self._pending = None
        self._syncing_editor = True
        try:
            self.piece_name.set_text("Untitled mix")
            self.piece_name.set_tooltip_text("Untitled mix")
            self.editor.get_buffer().set_text("// New piece\n")
            self._active_line = self._active_span = None
            self.editor_scroll.get_vadjustment().set_value(0)
        finally:
            self._syncing_editor = False
        self._editor_changed()
        self.render_playlist()
        self.editor.grab_focus()

    def _save_as(self, *_):
        dialog = Gtk.Dialog(title="Save arrangement as", transient_for=self.desk.window, modal=True)
        dialog.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Save", Gtk.ResponseType.OK)
        for resp, tip in ((Gtk.ResponseType.CANCEL, "Close without saving a copy"),
                          (Gtk.ResponseType.OK, "Save a new arrangement copy under this name")):
            btn = dialog.get_widget_for_response(resp)
            if btn is not None:
                btn.set_tooltip_text(tip)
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

    def _performance_identity(self, piece, title, song, item):
        """Keep a name and file only while the performance stays on its recording.

        Text pasted over another song starts a new piece. A name the operator
        typed survives, but one carried over from the old song does not.
        """
        d = self.desk
        def recording(key):
            return self.catalog.by_id.get(key, key)
        work = self.catalog.works.get(piece)
        if work:
            source, inherited = d.versions.library and work.get("song"), work["title"]
        else:
            source = (item or {}).get("song")
            inherited = (d.songs.get(source) or d.versions.extra.get(source) or {}).get("title")
        if not song or not source or recording(source) == recording(song):
            return piece, title
        if title == inherited:
            title = (d.songs.get(song) or d.versions.extra.get(song) or {}).get("title", "Untitled mix")
        return None, title

    def _edited_item(self):
        return self.desk.playlist.item_by_id(self._focused_id or self._playing_item)

    def _save_piece(self, *_, copy_name=None):
        import oke
        title = copy_name or self.piece_name.get_text().strip() or "Untitled mix"
        text = self.editor_text()
        piece = self._piece
        if not copy_name:
            try:
                lead = oke.parse(text, directory=self.catalog.directory(piece))[0]
            except ValueError:
                pass  # An unfinished arrangement can still be saved where it was.
            else:
                piece, title = self._performance_identity(
                    piece, title, self.catalog.resolve(lead), self._edited_item())
        same_audio = (self._loaded_text is not None
                      and oke.strip_metadata(text) == oke.strip_metadata(self._loaded_text))
        cur = self.desk.playlist.current or {}
        preview = "liveCues" in cur and self._focused_id == cur.get("id")
        version = self._version if same_audio and not preview else None
        try:
            key = self.catalog.write(None if copy_name else piece, title, text, version, self._file_text)
            self._file_text = text
        except (OSError, ValueError) as exc:
            self.desk.info = f"Could not save arrangement · {exc}"
            return
        self._piece = key
        self._version = version
        if self._focused_id:
            item = self.desk.playlist.item_by_id(self._focused_id)
            if item is not None:
                item["piece"] = key
                item["pieceTitle"] = title
                item["pieceText"] = text
                item["_savedText"] = text
                item["version"] = version or ""
                if not version:
                    item.pop("liveCues", None)
        self.piece_name.set_text(title)
        self.piece_name.set_tooltip_text(title)
        self.desk.save()
        self.desk.refresh_song_browser()
        self.switch(True, select=key)
        self.render_playlist()
        self.save_btn.set_tooltip_text("Saved")
        self.save_btn.get_style_context().add_class("saved")

        def reset_label():
            if not self.desk.closed:
                self.save_btn.set_tooltip_text("Save (Ctrl+S) · Save as (Ctrl+Shift+S)")
                self.save_btn.get_style_context().remove_class("saved")
            return False

        GLib.timeout_add(1100, reset_label)

    # ---------------- Library activation & playlist playback ----------------

    def queue_mix(self, key, position=None, *, play=False):
        try:
            entries = self.catalog.mix_entries(key)
        except (ValueError, KeyError, OSError) as error:
            self.desk.info = f"Check the mix · {error}"
            return False
        self.desk.playlist.insert_mix(entries, position, play=play)
        return True

    def add_next_entry(self, key):
        """Double-click or Enter in the library: play immediately if empty, otherwise add NEXT."""
        if not key:
            return False
        d = self.desk
        if key in d.broken_songs:
            d.info = d.broken_songs[key]["artist"]
            return False
        if not d.playlist.entries:
            return self.open_entry(key)
        spec = self._build_playlist_item_for_key(key)
        if not spec:
            return False
        cur = d.playlist.current
        if cur is not None:
            cur_idx = d.playlist.index(cur["id"])
            pos = min(len(d.playlist.entries), cur_idx + 1 + self._next_offset)
            self._next_offset += 1
        else:
            pos = len(d.playlist.entries)
        self._scratch = False
        if self.catalog.works.get(key, {}).get("graph"):
            before = len(d.playlist.entries)
            added = self.queue_mix(key, pos)
            if cur is not None:
                self._next_offset += len(d.playlist.entries) - before - 1
            return added
        item = d.playlist.enqueue(
            spec["song"] or key,
            position=pos,
            version=spec["version"],
            piece=spec["piece"],
            title=spec["title"],
            text=spec["text"],
            source_title=spec["source_title"],
            bpm=spec["bpm"],
        )
        if item:
            self._flash_id = item["id"]
            self.render_playlist()
            GLib.timeout_add(750, self._clear_flash, item["id"])
            return True
        return False

    def activate_entry(self, item_id):
        """Double-clicking a row in Column 3 plays that exact separate arrangement."""
        d = self.desk
        item = d.playlist.item_by_id(item_id)
        if not item:
            return False
        self._next_offset = 0
        self._scratch = False
        if not self._entry_needs_compile(item):
            d.playlist.activate(item_id, True)
            return True
        # An uncached arrangement row (not an in-editor edit over an already built
        # version) activates through the playlist so it promotes any in-flight
        # background compile instead of starting a duplicate play_edits() job.
        if d.playlist.needs_arrange(item):
            d.playlist.activate(item_id, True)
            return True
        if d.audio.call("playing"):
            d.play_pause()
        self._focus_entry(item_id)
        self._loaded_text = None
        return self.play_edits(replace_id=item_id)

    def open_entry(self, key):
        """Perform a specific recording or arrangement immediately."""
        if not key:
            return False
        d = self.desk
        self.live.stop()
        self._pending = None
        self._scratch = False
        self._next_offset = 0
        if key in d.broken_songs:
            d.info = d.broken_songs[key]["artist"]
            return False
        work = self.catalog.works.get(key)
        if not work:
            return d.playlist.perform(key)
        if work.get("graph"):
            return self.queue_mix(key, play=True)
        self._file_text = work.get("text")
        if work.get("error"):
            d.info = work["error"]
            self._load_editor_text(work["title"], work["text"], key, focused_id=None)
            self._loaded_text = None
            return False
        if work.get("version"):
            return d.playlist.perform(work["song"], work["version"], key, work["title"])
        if d.audio.call("playing"):
            d.play_pause()
        self._load_editor_text(work["title"], work["text"], key, focused_id=None)
        self._loaded_text = None
        self.play_edits()
        return True

    def play_edits(self, *, replace_id=None):
        """Resolve the editor on Play. A paused unedited performance just resumes."""
        import oke
        d = self.desk
        cur_id = (d.playlist.current or {}).get("id")
        if replace_id is None and self._focused_id and cur_id and self._focused_id != cur_id:
            # User expanded a queued song without asking to play it; let Play resume the current song.
            return False
        text = self.editor_text()
        if text == self._loaded_text:
            return False
        if self.live.active() and (self.live.timer or self.live.job or self.live.staged):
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
                pass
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
        target_row_id = replace_id or self._focused_id
        edited = dict(d.playlist.item_by_id(replace_id) or self._edited_item() or {})
        try:
            directory = self.catalog.directory(piece)
            lead, charts, loops, settings = oke.parse(text, directory=directory)
            if not (charts or loops or settings):
                song = self.catalog.resolve(lead)
                if song is None:
                    raise ValueError(f"Choose a unique original for {lead}")
                piece, title = self._performance_identity(piece, title, song, edited)
                return d.playlist.perform(song, "", piece, title, text, replace_id=target_row_id)
        except ValueError as exc:
            d.info = f"Check the arrangement · {exc}"
            return True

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
            self.cache_take(piece, text, draft["id"])
            song = self.catalog.by_id.get(draft["song"], draft["song"])
            target, label = self._performance_identity(piece, title, song, edited)
            d.playlist.perform(song, draft["id"], target, label, text, replace_id=target_row_id)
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

    # ---------------- Playhead gutter & active line sync ----------------

    def _active_oke_section_line(self, lines):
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
        cur_id = (self.desk.playlist.current or {}).get("id")
        is_focused_playing = (not self._focused_id) or (cur_id == self._focused_id)
        text = self.editor_text()
        lines = text.split("\n")
        cues = _cue_lines(text)
        dur = getattr(self.desk, "duration", 0) or 0
        pos = self.desk.playhead_position() if getattr(self.desk, "ready", False) and dur > 0 else 0.0
        frac = max(0.0, min(1.0, pos / dur)) if dur > 0 else 0.0
        self._play_frac = frac

        active_line = None
        active_span = None
        if is_focused_playing:
            active_line = self._active_oke_section_line(lines)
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
        self._update_cue_states()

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
        scale = getattr(self.desk, "text_scale", 1.0)
        font = Pango.FontDescription.from_string(f"DejaVu Sans Mono {9.0 * scale:.2f}")
        layout = widget.create_pango_layout("")
        layout.set_font_description(font)

        def line_vy(line_idx):
            ly, lh = self.editor.get_line_yrange(buf.get_iter_at_line(line_idx))
            _, wy = self.editor.buffer_to_window_coords(Gtk.TextWindowType.WIDGET, 0, ly)
            return wy, lh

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
                if self._active_span is not None:
                    lo, hi = self._active_span
                    py0, _ = line_vy(lo)
                    py1, ph1 = line_vy(hi)
                    p_top = py0 + 2
                    p_bot = py1 + ph1 - 2
                    ctx.set_source_rgba(0xF4 / 255, 0xB4 / 255, 0x6D / 255, 0.85)
                    ctx.rectangle(7, p_top, 2, max(2, p_bot - p_top))
                    ctx.fill()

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

            if active:
                cy = vy + lh / 2
                ctx.set_source_rgb(0xF4 / 255, 0xB4 / 255, 0x6D / 255)
                ctx.move_to(3, cy - 4)
                ctx.line_to(10, cy)
                ctx.line_to(3, cy + 4)
                ctx.close_path()
                ctx.fill()
        return False

    # ---------------- Library selection tracking ----------------

    def show_song(self, key):
        if key and key != self.selected_key:
            self.selected_key = key

    def refresh(self):
        lib = self.desk.library
        row = lib.items.get(self.selected_key)
        if not row or not row.get_child_visible():
            row = next((r for r in self.song_list.get_children()
                        if hasattr(r, "key") and r.get_child_visible()), None)
        self.selected_key = row.key if row else None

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
