"""A temporary rehearsal on the loaded recording, with one repeating clock per mic."""
from dataclasses import dataclass
import math

from gi.repository import Gtk

from audience import MIC_COLORS, MIC_NAMES
from clip_clock import ClipClock, grid_position


def check_clock(region):
    """Choose one written pass, or whole bars enclosing a sung line on a plain score."""
    lo, hi = region["start"], region["end"]
    start, stop = grid_position(region, lo), grid_position(region, hi)
    first, end = math.ceil(start), math.floor(stop)
    pickup = 0.
    if region.get("checkBars"):
        first, end, pickup = region["checkBars"]
        first, end = max(first, math.ceil(start)), min(end, math.floor(stop))
    else:
        lines = sorted((spans[0][0]/1000, spans[-1][1]/1000)
                       for rows in region.get("rows", {}).values() for _, spans in rows if spans)
        for a, b in lines:
            if first <= grid_position(region, a) and grid_position(region, b) <= end:
                first = math.floor(grid_position(region, a))
                end = math.ceil(grid_position(region, b))
                break
        else:
            # A four-beat instrumental bar is enough to keep a pulse under a live mic.
            end = min(end, first + 1)
    if end <= first:
        return ClipClock(dict(region, loop=True))
    # Shift both edges by the pickup in musical time. Keeping an integer number
    # of bars prevents two different length chants drifting apart with each pass.
    a = max(lo, grid_position(region, first, inverse=True) + pickup)
    phase = grid_position(region, a) - first
    b = grid_position(region, end + phase, inverse=True)
    return ClipClock(dict(region, start=a, end=b, loop=True), phase)


@dataclass
class ReturnPoint:
    clock: ClipClock
    panes: dict
    position: float
    playing: bool
    ended: bool
    inputs: list


def _draw_all_loops_icon(ctx, w, h):
    # Stacked parallel loop bars representing all assigned parts looping together.
    ctx.set_line_width(1.35)
    ctx.set_line_cap(1)
    for y in (h * 0.25, h * 0.52, h * 0.79):
        ctx.move_to(2.0, y)
        ctx.line_to(w - 4.2, y)
        ctx.stroke()
        ctx.move_to(w - 4.8, y - 1.8)
        ctx.line_to(w - 1.6, y)
        ctx.line_to(w - 4.8, y + 1.8)
        ctx.close_path()
        ctx.fill()


class MicCheck(Gtk.Box):
    def __init__(self, desk):
        super().__init__(spacing=5, margin_start=5, margin_end=5)
        self.get_style_context().add_class("mic-check-bar")
        self.desk = desk
        self.saved = None
        self.samples = set()
        self.button = Gtk.ToggleButton()
        self.button.set_name("transport.mic_check")
        self.button.get_accessible().set_name("All loops")
        self.button.set_tooltip_text("All loops · Loop assigned parts together")
        self.button.get_style_context().add_class("loop-toggle")
        area = Gtk.DrawingArea(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        area.set_size_request(15, 13)
        def _on_draw(widget, ctx):
            color = self.button.get_style_context().get_color(self.button.get_state_flags())
            ctx.set_source_rgba(color.red, color.green, color.blue, color.alpha)
            _draw_all_loops_icon(ctx, widget.get_allocated_width(), widget.get_allocated_height())
            return False
        area.connect("draw", _on_draw)
        self.button.add(area)
        self.button.connect("toggled", self.toggle)
        self.inputs, self.solos = [], []
        self.syncing = False
        for i, (name, color) in enumerate(zip(MIC_NAMES, MIC_COLORS)):
            group = Gtk.Box()
            group.get_style_context().add_class("linked")
            edit = Gtk.Button(label=name)
            edit.set_name(f"mic.{i+1}.check_setup")
            edit.set_tooltip_text(f"Open {name} mic settings")
            edit.connect("clicked", lambda _, lane=i: desk.mic_setups[lane].present())
            style = Gtk.CssProvider()
            style.load_from_data(f"button {{ border-bottom: 4px solid #{color:06x}; }}".encode())
            edit.get_style_context().add_provider(style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)
            group.add(edit)
            source = Gtk.Button(label="Live")
            source.set_name(f"mic.{i+1}.check_source")
            source.connect("clicked", self.switch, i)
            self.inputs.append(source)
            group.pack_start(source, True, True, 0)
            solo = Gtk.ToggleButton(label="Solo")
            solo.set_name(f"mic.{i+1}.check_solo")
            solo.get_accessible().set_name(f"Solo {name} with backing")
            solo.set_tooltip_text(f"Listen to {name} with just the beat. Click again to hear all mics.")
            solo.connect("toggled", self.isolate, i)
            self.solos.append(solo)
            group.add(solo)
            self.pack_start(group, True, True, 0)
        route = Gtk.Button(label="Audio I/O")
        route.set_name("transport.check_routes")
        route.connect("clicked", lambda _: desk.devices())
        self.add(route)
        self.show_all()
        self.hide()
        self.set_no_show_all(True)

    @property
    def running(self):
        return self.saved is not None

    def switch(self, button, i):
        d = self.desk
        if not self.get_visible():
            return
        if d.test.active[i] or i in d.test.assigned:
            d.test.buttons[i].clicked()
        else:
            d.audition(i)
            if d.audio.call("hearing", i):
                self.samples.add(i)
            else:
                self.samples.discard(i)
        self.refresh()

    def isolate(self, button, i):
        if self.syncing:
            return
        self.solo(i if button.get_active() and self.get_visible() else None)

    def solo(self, lane):
        self.syncing = True
        for i, button in enumerate(self.solos):
            button.set_active(i == lane)
        self.syncing = False
        self.desk.mic_mix.solo_mic(lane)

    def refresh(self):
        d = self.desk
        busy = bool(d.loading or d.pending or d.actions or d.preparing_version is not None)
        self.button.set_sensitive(self.running or not busy)
        if not self.get_visible():
            return
        for i, button in enumerate(self.inputs):
            if d.test.active[i]:
                label = "Loading…" if d.test.pending[i] else "Test vocal"
                hint = d.test.messages[i] + ". Click for live input."
                if not d.test.pending[i] and d.test.messages[i] != "Test vocal":
                    label = "No vocal"
            elif d.audio.call("hearing", i):
                label, hint = "Sample", "Stop the sample and return to live input"
            else:
                label = "Live" if d.mic_connected(i) else "No input"
                hint = (d.routes[i] or "Choose the input in Audio I/O.") + (
                    " Click for test vocals." if i in d.test.assigned else " Click for a sample.")
            if button.get_label() != label:
                button.set_label(label)
            if button.get_tooltip_text() != hint:
                button.set_tooltip_text(hint)

    def toggle(self, button):
        d = self.desk
        if not button.get_active():
            self.finish()
            return
        if not d.sections.available() or not d.open_audio():
            button.set_active(False)
            return
        self.show()
        d.test.refresh()
        self.start()
        self.refresh()

    def start(self):
        d = self.desk
        was_playing = bool(d.audio.call("playing"))
        d.audio.call("transport", 0, False)
        self.saved = ReturnPoint(d.master_clock, d.slot_clocks, d.elapsed(), was_playing,
                                 d.playlist.ended, d.test.active.copy())
        d.playlist.ended = False
        self.restart()
        inputs = d.test.active.copy()
        for i in d.test.assigned:
            if d.songs[d.test.song_key(i)].get("checkBars"):
                inputs[i] = True
        d.test.set_inputs(inputs, start=True)

    def restart(self):
        d = self.desk
        # Borrow the current decoded bed. The song, mic assignments, mixer and
        # version controls stay in place while the desk plays the short clocks.
        panes = {}
        for slot, (key, choice, clock) in self.saved.panes.items():
            region = clock.region
            if region.get("builderVersion") == d.sections.version:
                song = d.songs[key]
                region = dict(region, start=0., end=d.source_seconds, checkBars=song.get("checkBars"))
                region.pop("vocal_window", None)
            panes[slot] = key, choice, check_clock(region)
        master = panes[d.playing_slot][2]
        earliest = min(clock.origin for _, _, clock in panes.values())
        for slot, (key, choice, clock) in panes.items():
            if clock.region.get("builderDuetHold") and earliest < clock.origin:
                # Before the response's first downbeat, follow the real lead-in
                # instead of wrapping to the last syllable of an unplayed pass.
                r = clock.region
                first = grid_position(r, r["start"]) + earliest - clock.origin
                intro = dict(r, start=grid_position(r, first, inverse=True))
                panes[slot] = key, choice, ClipClock(intro, earliest, clock)
        position = 0.
        if earliest < master.origin:
            # Start the beat early enough to include the longest pickup, even
            # when the backing belongs to a different singer.
            r = master.region
            first = grid_position(r, r["start"]) - master.origin
            last = grid_position(r, r["end"]) - master.origin
            start = grid_position(r, first+earliest, inverse=True)
            if start >= 0:
                master = ClipClock(dict(r, start=start, end=grid_position(r, last+earliest, inverse=True)), earliest)
            else:
                # There is no recorded lead-in. Start on the matching beat of
                # the previous lap instead of skipping another mic's pickup.
                master = ClipClock(r, master.origin - (last-first))
                position = master.seconds(earliest)
        playing = d.audio.call("playing")
        d.stage_clocks(master, panes, position)
        d.audio.call("transport", 0, playing)

    def controls(self, visible):
        if visible:
            self.show()
            self.refresh()
        else:
            self.hide()
            self.solo(None)
            for i in self.samples:
                self.desk.audio.call("hear", i, -1)
            self.samples.clear()

    def finish(self, *, resume=True):
        if not self.get_visible():
            return
        d = self.desk
        self.controls(False)
        self.button.set_active(False)
        if self.saved:
            saved, self.saved = self.saved, None
            d.audio.call("transport", 0, False)
            d.stage_clocks(saved.clock, saved.panes, saved.position)
            d.playlist.ended = saved.ended
            if (resume and d.sections.window_span and d.sections.unit.get_active_id() == "repeat"
                    and d.sections.window_span not in d.sections.repeats):
                d.sections.toggle(d.sections.loop)
            d.test.set_inputs(saved.inputs, start=resume and saved.playing)
            if d.sections.window_span and resume:
                self.controls(True)
