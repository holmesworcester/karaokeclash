"""Navigate the arrangement saved in a .oke version without loading a new song."""
from dataclasses import replace

from gi.repository import Gtk, Pango

from audience import MIC_NAMES
from clip_clock import ClipClock, grid_position


def _draw_loop_icon(ctx, w, h):
    ctx.set_line_width(1.35)
    ctx.set_line_cap(1)
    ctx.set_line_join(1)
    # Upper forward track + right arrow
    ctx.move_to(2.0, h * 0.56)
    ctx.line_to(2.0, h * 0.28)
    ctx.line_to(w - 3.6, h * 0.28)
    ctx.stroke()
    ctx.move_to(w - 5.2, h * 0.12)
    ctx.line_to(w - 1.5, h * 0.28)
    ctx.line_to(w - 5.2, h * 0.45)
    ctx.close_path()
    ctx.fill()
    # Lower return track + left arrow
    ctx.move_to(w - 2.0, h * 0.44)
    ctx.line_to(w - 2.0, h * 0.72)
    ctx.line_to(3.6, h * 0.72)
    ctx.stroke()
    ctx.move_to(5.2, h * 0.55)
    ctx.line_to(1.5, h * 0.72)
    ctx.line_to(5.2, h * 0.88)
    ctx.close_path()
    ctx.fill()


class SectionControls(Gtk.Box):
    def __init__(self, desk):
        super().__init__(spacing=2)
        self.get_style_context().add_class("section-controls")
        self.desk = desk
        self.version = self.window_span = None
        self.sections = self.repeats = self.stops = ()
        self._stop_details = ()
        self.syncing = False
        sep = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
        sep.set_margin_start(3)
        sep.set_margin_end(3)
        self.pack_start(sep, False, False, 0)
        self.unit = Gtk.ComboBoxText()
        self.unit.set_name("transport.section_unit")
        self.unit.get_style_context().add_class("sec-unit")
        self.unit.get_cells()[0].set_property("width-chars", 3)
        self.unit.append("section", "Sec")
        self.unit.append("repeat", "1×")
        self.unit.set_active(0)
        self.unit.set_tooltip_text("Step by section or one repeat")
        self.unit.connect("changed", self.change_unit)
        self.pack_start(self.unit, False, False, 0)
        self.previous = self.arrow(-1, "previous", "◀")
        self.choice = Gtk.ComboBoxText()
        self.choice.set_name("transport.section")
        self.choice.get_accessible().set_name("Current section")
        self.choice.get_style_context().add_class("sec-counter")
        self.choice.get_cells()[0].set_property("width-chars", 5)
        self.choice.get_cells()[0].set_property("xalign", 0.5)
        self.choice.connect("changed", self.choose)
        self.pack_start(self.choice, False, False, 0)
        self.next = self.arrow(1, "next", "▶")
        self.loop = Gtk.ToggleButton()
        self.loop.set_name("transport.loop_section")
        self.loop.get_accessible().set_name("Loop passage")
        self.loop.set_tooltip_text("Loop passage (Ctrl+L)")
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
        self.pack_start(self.loop, False, False, 0)
        self.pack_start(desk.check.button, False, False, 0)
        self.show_all()
        self.hide()
        self.set_no_show_all(True)

    def arrow(self, direction, action, label):
        button = Gtk.Button(label=label)
        button.set_name(f"transport.{action}_section")
        button.get_accessible().set_name(action.capitalize() + " section")
        key = "Left" if direction < 0 else "Right"
        button.set_tooltip_text(f"{action.capitalize()} section (Ctrl+{key})")
        button.connect("clicked", lambda _: self.step(direction))
        self.pack_start(button, False, False, 0)
        return button

    def reset(self, song=None):
        song = song or {}
        self.version = song.get("builderVersion")
        self.sections = song.get("okeSections", ())
        self.repeats = song.get("okeRepeats", ())
        self.window_span = song.get("repeatForever")
        self.syncing = True
        self.unit.set_active(0)
        self.loop.set_active(bool(self.window_span))
        self.syncing = False
        self.fill()
        self.set_visible(bool(self.sections))
        self.set_sensitive(False)

    def fill(self):
        self.syncing = True
        self.stops = self.sections if self.unit.get_active() == 0 else self.repeats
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
        self.choice.set_tooltip_text(details[0] if details else "Current section")
        self.syncing = False

    def available(self):
        d = self.desk
        return (self.stops and d.ready and d.backing and d.backing.get("builderVersion") == self.version
                and not (d.pending or d.loading or d.actions or d.preparing_version is not None))

    def position(self):
        d = self.desk
        return d.backing["start"] + d.playhead_position()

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
        if not self.stops:
            return
        ready = bool(self.available())
        self.set_sensitive(ready)
        if not ready:
            return
        if not self.desk.check.running and self.desk.check.get_visible() != bool(self.window_span):
            self.desk.check.controls(bool(self.window_span))
        for widget in (self.previous, self.next, self.loop, self.unit, self.choice):
            widget.set_sensitive(not self.desk.check.running)
        if self.desk.check.running:
            return
        index = min(self.locate(self.position()), len(self.stops)-1)
        if self.choice.get_active() != index:
            self.syncing = True
            self.choice.set_active(index)
            self.syncing = False
        if 0 <= index < len(self._stop_details):
            self.choice.set_tooltip_text(self._stop_details[index])

    def step(self, direction):
        if not self.available() or self.desk.check.running:
            return
        pos = self.position()
        i = self.locate(pos)
        if direction < 0:
            i -= 1
        elif i < len(self.stops) and round(pos*48000) >= round(self.stops[i].entry*48000):
            i += 1
        self.jump(self.stops[i % len(self.stops)])

    def choose(self, combo):
        if not self.syncing and self.available() and combo.get_active() >= 0:
            self.jump(self.stops[combo.get_active()])

    def jump(self, span):
        if self.loop.get_active():
            self.apply(span, span.entry)
        else:
            self.desk.seek_to(span.entry)
        self.refresh()

    def change_unit(self, widget):
        if not self.syncing:
            self.fill()
            if self.available() and self.loop.get_active():
                self.toggle(self.loop)
            self.refresh()

    def set_repeats(self, repeats, handoff):
        if handoff is not None:
            # A shorter replacement can enter during the old pass's final rest.
            edge = self.desk.backing["downbeats"][handoff]
            before = [s if s.end <= edge else replace(s, end=edge, last_bar=handoff)
                      for s in self.repeats if s.start < edge]
            repeats = before + [s for s in repeats if s.start >= edge]
        self.repeats = repeats
        if self.unit.get_active_id() == "repeat":
            self.fill()
            if self.loop.get_active() and not self.desk.check.running:
                self.toggle(self.loop)
            self.refresh()

    def toggle(self, button):
        if self.syncing or not self.available():
            return
        pos = self.position()
        span = None
        if button.get_active():
            span = self.stops[self.locate(pos) % len(self.stops)]
            if not span.entry <= pos < span.end:
                pos = span.entry
        self.apply(span, pos)
        self.refresh()

    def limit(self, region, duration):
        if region.get("builderVersion") != self.version or not self.stops:
            return region
        span = self.window_span
        first, last = (span.entry, span.end) if span else (0., duration)
        if span and span.pickup:
            # Move the wrap by the same fraction of a bar, even on a changing grid.
            phase = grid_position(region, first) - grid_position(region, span.start)
            last = grid_position(region, grid_position(region, last) + phase, inverse=True)
        region = dict(region, start=round(first*48000)/48000, end=round(min(last, duration)*48000)/48000,
                      loop=bool(span))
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

    def apply(self, span, position):
        """Relaunch the cached bed and every mic on the same measured cut."""
        d = self.desk
        self.window_span = span
        playing = d.audio.call("playing")
        panes = {}
        for slot, (key, choice, clock) in d.slot_clocks.items():
            if clock.region.get("builderVersion") == self.version:
                region = self.limit(clock.region, d.source_seconds)
                clock = self.clock(region, grid_position(region, region["start"]))
            panes[slot] = key, choice, clock
        master = panes[d.playing_slot][2]
        d.playlist.ended = False
        d.stage_clocks(master, panes, max(0., position-master.region["start"]))
        d.audio.call("transport", 0, playing)
