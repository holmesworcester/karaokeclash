"""Navigate the arrangement saved in a .oke version without loading a new song."""
from dataclasses import replace

from gi.repository import Gtk, Pango

from audience import MIC_NAMES
from clip_clock import ClipClock, grid_position


LOOP_TIP = "Loop — Repeat the part of the song playing now until you switch this off (Ctrl+L)"


def _draw_loop_icon(ctx, w, h):
    # Ableton-style crisp square loop switch (flat rectangular loop with square corners).
    ctx.set_line_width(1.4)
    ctx.set_line_cap(0)
    ctx.set_line_join(0)
    x0, x1 = 2.0, w - 2.0
    y0, y1 = 2.5, h - 2.5
    # Left vertical + top horizontal -> right-pointing square loop arrow
    ctx.move_to(x0, y1 - 3.2)
    ctx.line_to(x0, y0)
    ctx.line_to(x1 - 3.2, y0)
    ctx.stroke()
    ctx.move_to(x1 - 4.4, y0 - 2.0)
    ctx.line_to(x1 - 1.2, y0)
    ctx.line_to(x1 - 4.4, y0 + 2.0)
    ctx.close_path()
    ctx.fill()
    # Right vertical + bottom horizontal -> left-pointing square loop arrow
    ctx.move_to(x1, y0 + 3.2)
    ctx.line_to(x1, y1)
    ctx.line_to(x0 + 3.2, y1)
    ctx.stroke()
    ctx.move_to(x0 + 4.4, y1 - 2.0)
    ctx.line_to(x0 + 1.2, y1)
    ctx.line_to(x0 + 4.4, y1 + 2.0)
    ctx.close_path()
    ctx.fill()


class PassageClocks:
    """Compute a rehearsal window without mutating the running transport."""
    def __init__(self, version=None, sections=(), span=None, holds=()):
        self.version = version
        self.sections = sections
        self.window_span = span
        self.holds = tuple(holds)

    def span_bounds(self, span, region, duration):
        first, last = (span.entry, span.end) if span else (0., duration)
        if span and span.pickup:
            # Move the wrap by the same fraction of a bar, even on a changing grid.
            phase = grid_position(region, first) - grid_position(region, span.start)
            last = grid_position(region, grid_position(region, last) + phase, inverse=True)
        return round(first*48000)/48000, round(min(last, duration)*48000)/48000

    def limit(self, region, duration):
        if region.get("builderVersion") != self.version or not (self.sections or self.holds or self.window_span):
            return region
        span = self.window_span
        start, end = self.span_bounds(span, region, duration)
        region = dict(region, start=start, end=end, loop=bool(span))
        if region.get("builderDuetHold"):
            region.pop("vocal_window", None)
            if span:
                # Don't sing the next section's pickup over the last beat of
                # an isolated arp. The recorded beat still runs its full length.
                upcoming = next((s for s in self.sections if s.start == span.end and
                                 s.pickup and region["builderMic"] in s.mics), None)
                if upcoming:
                    region["vocal_window"] = region["start"], min(region["end"], upcoming.entry)
        return region

    def clock(self, region, origin):
        clock = ClipClock(region, origin)
        span = self.window_span
        if (span and span.pickup and region.get("builderVersion") == self.version and
                region.get("builderMic") in span.replies and region.get("loop")):
            # Start with the caller. From the first downbeat, wrap the response
            # on its own downbeat so its tail overlaps the next call.
            reply = dict(region, start=span.start, end=span.end)
            clock.after_pickup = ClipClock(reply, clock.bar(span.start - region["start"]))
        return clock


class SectionControls(Gtk.Box, PassageClocks):
    def __init__(self, desk):
        super().__init__(spacing=2)
        self.get_style_context().add_class("section-controls")
        self.desk = desk
        self.version = self.window_span = None
        self.sections = self.repeats = self.stops = self.holds = ()
        self.released_holds = set()
        self.active_hold = None
        self.holds_enabled = True
        self._stop_details = ()
        self.syncing = False
        sep = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
        sep.set_margin_start(3)
        sep.set_margin_end(3)
        self.pack_start(sep, False, False, 0)
        self.previous = self.arrow(-1, "previous", "◀")
        self.choice = Gtk.ComboBoxText()
        self.choice.set_name("transport.section")
        self.choice.get_accessible().set_name("Current loop")
        self.choice.get_style_context().add_class("sec-counter")
        self.choice.get_cells()[0].set_property("width-chars", 5)
        self.choice.get_cells()[0].set_property("xalign", 0.5)
        self.choice.connect("changed", self.choose)
        self.pack_start(self.choice, False, False, 0)
        self.next = self.arrow(1, "next", "▶")
        # The top bar holds the loop button, so it is in reach from both views.
        self.loop = Gtk.ToggleButton(sensitive=False)
        self.loop.set_name("transport.loop_section")
        self.loop.get_accessible().set_name("Loop passage")
        self.loop.set_tooltip_text(LOOP_TIP)
        self.loop.get_style_context().add_class("loop-toggle")
        area = Gtk.DrawingArea(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        area.set_size_request(14, 13)
        def _on_draw(widget, ctx):
            color = self.loop.get_style_context().get_color(self.loop.get_state_flags())
            ctx.set_source_rgba(color.red, color.green, color.blue, color.alpha)
            _draw_loop_icon(ctx, widget.get_allocated_width(), widget.get_allocated_height())
            return False
        area.connect("draw", _on_draw)
        self.loop.add(area)
        self.loop.connect("toggled", self.toggle)
        self.loop_on_button = Gtk.Button(label="Hold")
        self.loop_on_button.set_name("transport.loop_on")
        self.loop_on_button.get_accessible().set_name("Loop on")
        self.loop_on_button.set_tooltip_text("Hold and loop the current section or holding pattern (Ctrl+H)")
        self.loop_on_button.get_style_context().add_class("hold-btn")
        self.loop_on_button.connect("clicked", lambda _: self.loop_on())
        self.pack_start(self.loop_on_button, False, False, 0)
        self.loop_off_button = Gtk.Button(label="Release")
        self.loop_off_button.set_name("transport.loop_off")
        self.loop_off_button.get_accessible().set_name("Loop off")
        self.loop_off_button.set_tooltip_text("Release the active hold and turn looping off (Ctrl+Shift+L, Ctrl+Enter)")
        self.loop_off_button.get_style_context().add_class("release-btn")
        self.loop_off_button.connect("clicked", lambda _: self.loop_off())
        self.pack_start(self.loop_off_button, False, False, 0)
        self.show_all()
        self.hide()
        self.set_no_show_all(True)

    def arrow(self, direction, action, label):
        button = Gtk.Button(label=label)
        button.set_name(f"transport.{action}_section")
        button.get_accessible().set_name(action.capitalize() + " section")
        key = "Left" if direction < 0 else "Right"
        button.set_tooltip_text(f"Jump to the {action} section (Ctrl+{key})")
        button.connect("clicked", lambda _: self.step(direction))
        self.pack_start(button, False, False, 0)
        return button

    def reset(self, song=None):
        song = song or {}
        self.version = song.get("builderVersion")
        self.sections = song.get("okeSections", ())
        self.repeats = song.get("okeRepeats", ())
        self.holds = tuple(song.get("okeHolds", ()))
        self.released_holds = set()
        self.active_hold = None
        self.holds_enabled = True
        self.window_span = song.get("repeatForever")
        if self.window_span is None and self.holds:
            opening = self.holds[0]
            if opening.first_bar == 1 or round(opening.entry * 48000) <= 0 < round(opening.end * 48000):
                self.window_span = opening
                self.active_hold = 0
        self.syncing = True
        self.loop.set_active(bool(self.window_span))
        self.syncing = False
        self.fill()
        self._sync_hold_ui()
        self.set_visible(bool(self.sections or self.holds or self.window_span))
        self.set_sensitive(False)
        self.loop.set_sensitive(False)

    def fill(self):
        self.syncing = True
        self.stops = self.sections
        self.choice.remove_all()
        details = []
        total = len(self.stops)
        for n, item in enumerate(self.stops, 1):
            self.choice.append_text(f"{n}/{total}")
            mics = " + ".join(MIC_NAMES[i-1] for i in item.mics)
            details.append(" · ".join(x for x in (f"{n}/{total}", mics, item.label) if x))
        self._stop_details = tuple(details)
        if total:
            self.choice.set_active(0)
        self.choice.set_tooltip_text(details[0] if details else "Current loop")
        self.syncing = False

    def available(self):
        d = self.desk
        return (bool(self.stops or self.holds or self.window_span) and d.ready and d.backing
                and d.backing.get("builderVersion") == self.version
                and not (d.pending or d.loading or d.actions or d.preparing_version is not None))

    def position(self):
        d = self.desk
        return d.backing["start"] + d.playhead_position()

    def _hold_at(self, pos):
        if not self.holds or not self.desk.backing:
            return None
        pos_f = round(pos * 48000)
        duration = self.desk.source_seconds or self.desk.duration
        for i, hold in enumerate(self.holds):
            start, end = self.span_bounds(hold, self.desk.backing, duration)
            if round(start * 48000) <= pos_f < round(end * 48000):
                return i
        return None

    def _match_hold(self, span):
        if span is None:
            return None
        return next((i for i, h in enumerate(self.holds) if h == span), None)

    def _check_holds(self):
        if not self.holds_enabled or not self.holds or self.window_span is not None:
            return
        pos = self.position()
        idx = self._hold_at(pos)
        if idx is None or idx in self.released_holds:
            return
        hold = self.holds[idx]
        self.active_hold = idx
        self.syncing = True
        self.loop.set_active(True)
        self.syncing = False
        self.apply(hold, pos)

    def hold_state(self):
        """Describe the active holding pattern (or manual section loop) for stage & audience UIs."""
        if self.active_hold is not None and 0 <= self.active_hold < len(self.holds):
            hold = self.holds[self.active_hold]
            return dict(active=True, kind="hold", label=hold.label,
                        start_bar=hold.first_bar, end_bar=hold.last_bar)
        if self.window_span is not None and self.loop.get_active():
            span = self.window_span
            return dict(active=True, kind="loop", label=span.label,
                        start_bar=span.first_bar, end_bar=span.last_bar)
        return dict(active=False, kind=None, label="", start_bar=None, end_bar=None)

    def _sync_hold_ui(self):
        holding = self.active_hold is not None and 0 <= self.active_hold < len(self.holds)
        looping = bool(self.window_span)
        on_ctx = self.loop_on_button.get_style_context()
        off_ctx = self.loop_off_button.get_style_context()
        if looping:
            on_ctx.add_class("loop-active")
        else:
            on_ctx.remove_class("loop-active")
        if holding:
            hold = self.holds[self.active_hold]
            off_ctx.add_class("hold-active")
            self.loop_off_button.set_tooltip_text(
                f"Holding: {hold.label} — Release (Ctrl+Shift+L, Ctrl+Enter)")
            self.loop.set_tooltip_text(f"Loop — Repeating {hold.label}. Click to carry on with the song (Ctrl+L)")
        else:
            off_ctx.remove_class("hold-active")
            self.loop_off_button.set_tooltip_text("Release the active hold and turn looping off (Ctrl+Shift+L, Ctrl+Enter)")
            self.loop.set_tooltip_text(LOOP_TIP)

    def rearm_holds(self, position, previous=None):
        """Re-arm holds when seeking back before a hold's start or back from past its end."""
        if not self.holds or not self.holds_enabled:
            return
        pos_f = round(position * 48000)
        prev_f = round(previous * 48000) if previous is not None else None
        for i, hold in enumerate(self.holds):
            entry_f = round(hold.entry * 48000)
            end_f = round(hold.end * 48000)
            if pos_f <= entry_f or (pos_f == 0 and hold.first_bar == 1):
                self.released_holds.discard(i)
            elif prev_f is not None and prev_f >= end_f and pos_f < end_f:
                self.released_holds.discard(i)

    def disable_holds(self):
        """Disable automatic holding patterns (used by finite offline bounces)."""
        self.holds_enabled = False
        self.released_holds.update(range(len(self.holds)))
        if self.active_hold is not None:
            self.active_hold = None
            if self.available():
                self.loop_off()
            else:
                self.window_span = None
                self.syncing = True
                self.loop.set_active(False)
                self.syncing = False
                self._sync_hold_ui()

    def locate(self, pos):
        # Index by sample. A measured bar is not necessarily an integer millisecond.
        for i, s in enumerate(self.stops):
            end = s.end
            if i+1 < len(self.stops) and self.window_span != s:
                end = min(end, self.stops[i+1].entry)
            if round(pos*48000) < round(end*48000):
                return i
        return len(self.stops)

    def refresh(self):
        if not (self.stops or self.holds or self.window_span):
            return
        ready = bool(self.available())
        self.set_sensitive(ready)
        self.loop.set_sensitive(ready)
        if not ready:
            return
        has_stops = bool(self.stops)
        for widget in (self.previous, self.next, self.choice):
            widget.set_sensitive(has_stops)
        for widget in (self.loop_on_button, self.loop_off_button):
            widget.set_sensitive(True)
        self._check_holds()
        if has_stops:
            index = min(self.locate(self.position()), len(self.stops)-1)
            if self.choice.get_active() != index:
                self.syncing = True
                self.choice.set_active(index)
                self.syncing = False
            if 0 <= index < len(self._stop_details):
                self.choice.set_tooltip_text(self._stop_details[index])
        self._sync_hold_ui()

    def step(self, direction):
        if not self.available() or not self.stops:
            return
        pos = self.position()
        i = self.locate(pos)
        if direction < 0:
            i -= 1
        elif i < len(self.stops) and round(pos*48000) >= round(self.stops[i].entry*48000):
            i += 1
        self.jump(self.stops[i % len(self.stops)])

    def choose(self, combo):
        if not self.syncing and self.available() and self.stops and combo.get_active() >= 0:
            self.jump(self.stops[combo.get_active()])

    def jump(self, span):
        previous = self.position() if self.desk.ready and self.desk.backing else None
        self.rearm_holds(span.entry, previous=previous)
        if self.loop.get_active():
            self.active_hold = self._match_hold(span)
            self.apply(span, span.entry)
        else:
            self.desk.seek_to(span.entry)
        self.refresh()

    def set_repeats(self, repeats, handoff):
        if handoff is not None and self.desk.backing:
            downbeats = self.desk.backing.get("downbeats") or ()
            if 0 <= handoff < len(downbeats):
                # A shorter replacement can enter during the old pass's final rest.
                edge = downbeats[handoff]
                before = [s if s.end <= edge else replace(s, end=edge, last_bar=handoff)
                          for s in self.repeats if s.start < edge]
                repeats = before + [s for s in repeats if s.start >= edge]
        self.repeats = repeats

    def loop_on(self):
        """Idempotently engage loop on the current hold or section (never turns looping off)."""
        if not self.available():
            return
        if self.window_span is not None:
            if not self.loop.get_active():
                self.syncing = True
                self.loop.set_active(True)
                self.syncing = False
            self._sync_hold_ui()
            return
        pos = self.position()
        hold_idx = self._hold_at(pos)
        if hold_idx is not None:
            self.released_holds.discard(hold_idx)
            self.active_hold = hold_idx
            span = self.holds[hold_idx]
        elif self.stops:
            self.active_hold = None
            span = self.stops[self.locate(pos) % len(self.stops)]
            if not span.entry <= pos < span.end:
                pos = span.entry
        elif self.holds:
            pos_f = round(pos * 48000)
            hold_idx = next((i for i, h in enumerate(self.holds) if round(h.end * 48000) > pos_f),
                            len(self.holds) - 1)
            self.released_holds.discard(hold_idx)
            self.active_hold = hold_idx
            span = self.holds[hold_idx]
            pos = span.entry
        else:
            return
        self.syncing = True
        self.loop.set_active(True)
        self.syncing = False
        self.apply(span, pos)
        self.refresh()

    def loop_off(self):
        """Idempotently release the active hold or loop and continue smoothly past the loop end."""
        if not self.available():
            return
        pos = self.position()
        if self.active_hold is not None:
            self.released_holds.add(self.active_hold)
            self.active_hold = None
        hold_idx = self._hold_at(pos)
        if hold_idx is not None:
            self.released_holds.add(hold_idx)
        was_looping = self.window_span is not None or self.loop.get_active()
        self.syncing = True
        self.loop.set_active(False)
        self.syncing = False
        if self.window_span is not None:
            self.apply(None, pos)
        if was_looping:
            self.refresh()
        else:
            self._sync_hold_ui()

    release = loop_off

    def toggle(self, button):
        if self.syncing or not self.available():
            return
        if button.get_active():
            self.loop_on()
        else:
            self.loop_off()

    def apply(self, span, position):
        """Relaunch the cached bed and every mic on the same measured cut."""
        d = self.desk
        if span is not None and hasattr(d, "chant_choice"):
            d.chant_choice.apply_full()
        self.window_span = span
        playing = d.audio.call("playing")
        panes = {}
        for slot, (key, choice, clock) in d.slot_clocks.items():
            if clock.region.get("builderVersion") == self.version:
                region = self.limit(clock.region, d.source_seconds)
                clock = self.clock(region, grid_position(region, region["start"]))
            panes[slot] = key, choice, clock
        if d.playing_slot not in panes:
            if not panes:
                return
            d.playing_slot = next(iter(panes))
        master = panes[d.playing_slot][2]
        d.playlist.ended = False
        d.stage_clocks(master, panes, max(0., position-master.region["start"]))
        d.audio.call("transport", 0, playing)
