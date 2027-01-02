"""Record a song in layers, one mic at a time or several together.

Every armed mic records. The other mics play back what they recorded earlier, through their live effects.
Each play to pause is stored as a recording of its own. None ever covers or changes another: a mic plays its
newest, with any others that were sung elsewhere in the song, and its menu chooses among all of them.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
import subprocess
import wave

from gi.repository import Gdk, Gtk
import numpy as np

from audience import MIC_NAMES
from audio import SP
from mic_fader import MIC_BUTTON
from routing import context_key, touch_context
from takes import BEAT, RATE, choose, read_parts, recordings, take_name

EDGE = 240  # 5 ms, so a recording that starts or stops mid-word doesn't click.


def samples(path):
    with wave.open(str(path)) as file:
        raw = np.frombuffer(file.readframes(file.getnframes()), "u1").reshape(-1, 3)
    whole = np.zeros((len(raw), 4), "u1")
    whole[:, 1:] = raw
    return (whole.view("<i4").ravel() / 2**31).astype("f4")


def at_tempo(audio, speed):
    """The same singing at another speed, in the same key."""
    if speed == 1 or not len(audio):
        return audio
    raw = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-f", "f32le", "-ar", str(RATE), "-ac", "1", "-i", "pipe:0",
         "-af", f"atempo={speed}", "-f", "f32le", "pipe:1"], input=audio.tobytes(), stdout=subprocess.PIPE, check=True).stdout
    out = np.zeros(round(len(audio) / speed), "f4")
    got = np.frombuffer(raw, "<f4")[:len(out)]
    out[:len(got)] = got
    return out


def describe(recording):
    """When a recording was made, where in the song it starts and how long it is."""
    started = datetime.fromisoformat(recording[0]["started"])
    day = "" if started.date() == datetime.now().date() else f"{started:%b} {started.day}, "
    start, length = (f"{round(s) // 60}:{round(s) % 60:02d}" for s in (recording[0]["position"], sum(t["seconds"] for t in recording)))
    return f"{day}{started:%H:%M:%S} · from {start}, {length} long"


def part(folder, name, takes):
    """What one mic plays back, each take in its place: 16-bit sound, its step a frame and its level. None without any."""
    pieces, last = [], None
    for take in takes:
        try:
            info = json.loads((folder / take / "take.json").read_text())
            path, audio = info["path"], samples(folder / take / (name + ".wav"))
        except (OSError, EOFError, KeyError, ValueError, wave.Error):
            continue  # Moved or thrown away by hand. The others still play.
        ends = [frame for frame, _, _ in path[1:]] + [len(audio)]
        new = [(beat, tempo, audio[frame:end]) for (frame, beat, tempo), end in zip(path, ends) if end > frame]
        if new and pieces and last and info.get("continues") == last and new[0][1] == pieces[-1][1]:
            # The singer never stopped, so there is no edge to blend.
            beat, tempo, sung = pieces.pop()
            new[0] = beat, tempo, np.concatenate((sung, new[0][2]))
        pieces += new
        last = take
    if not pieces:
        return None
    tempo = pieces[-1][1]
    step = tempo / 120
    pieces = [(round(beat * BEAT / step), at_tempo(audio, tempo / own)) for beat, own, audio in pieces]
    whole = np.zeros(max(at + len(audio) for at, audio in pieces), "f4")
    for at, audio in pieces:
        edge = min(EDGE, len(audio) // 2)
        blend = np.ones(len(audio), "f4")
        if edge:
            blend[:edge] = np.linspace(0, 1, edge)
            blend[-edge:] = blend[:edge][::-1]
        under = whole[at:at + len(audio)]
        under += blend * (audio - under)
    level = max(1e-6, float(np.abs(whole).max()))
    return np.rint(whole * (32767 / level)).astype("<i2"), step, level * 32768 / 32767


def mic_button(ident, title, tip, draw, css):
    button = Gtk.ToggleButton(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
    button.set_name(ident)
    button.get_accessible().set_name(title)
    button.set_tooltip_text(tip)
    icon = Gtk.DrawingArea()
    icon.set_size_request(14, 13)

    def paint(area, cr):
        cr.translate(area.get_allocated_width() / 2, area.get_allocated_height() / 2)
        Gdk.cairo_set_source_rgba(cr, button.get_style_context().get_color(button.get_state_flags()))
        draw(cr)
        cr.fill()

    icon.connect("draw", paint)
    button.add(icon)
    style = Gtk.CssProvider()
    style.load_from_data((MIC_BUTTON + css).encode())
    button.get_style_context().add_provider(style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)
    return button


def draw_dot(cr):
    cr.arc(0, 0, 4, 0, 6.2832)


def draw_play(cr):
    cr.move_to(-3, -4.3)
    cr.line_to(4.4, 0)
    cr.line_to(-3, 4.3)
    cr.close_path()


class Overdub:
    def __init__(self, desk):
        self.desk, self.updating = desk, False
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="overdub")
        self.folder, self.parts, self.seen = None, {}, 0
        self.wanted = {}  # Whether each mic should play its recording, by song, until the desk closes.
        self.jobs, self.loaded = [None] * 4, [()] * 4  # The takes each mic is getting and has.
        self.sent = None
        self.arms, self.plays = [], []
        for lane, name in enumerate(MIC_NAMES):
            arm = mic_button(f"mic.{lane + 1}.arm", f"{name} mic · Record arm",
                             f"Record the {name} mic. Arm as many mics as are singing.", draw_dot,
                             "button:checked {background: #e0282f; color: white; border-color: #6d1013;}"
                             "button:checked:hover {background: #f0454b;}")
            play = mic_button(f"mic.{lane + 1}.recording", f"{name} mic · Play its recording", "", draw_play,
                              "button:checked {background: #7bd88f; color: #10240f; border-color: #2f6b3d;}"
                              "button:checked:hover {background: #98e5a8;}")
            arm.connect("toggled", self.arm, lane)
            play.connect("toggled", self.play, lane)
            for button in (arm, play):
                self.add_menu(button, lane)
            self.arms.append(arm)
            self.plays.append(play)

    @property
    def armed(self):
        return [i for i, button in enumerate(self.arms) if button.get_active()]

    @property
    def want(self):
        return self.wanted.setdefault(self.folder, [False] * 4)

    def playing(self, lane):
        """Whether this mic plays its recording and not the singer."""
        return bool(lane in self.desk.active_mics and self.want[lane]
                    and self.parts.get(MIC_NAMES[lane]) and lane not in self.armed)

    def left_out(self, lane):
        """While others record, a mic with nothing to play stays silent, so it doesn't pick them up."""
        return bool(self.armed and lane not in self.armed and not self.playing(lane)
                    and not self.desk.test.active[lane])

    def recording(self):
        """The mics a new take saves, and those it saves as their part of the song."""
        armed = self.armed
        return armed or [i for i in self.desk.active_mics if not self.playing(i)], armed

    def arm(self, button, lane):
        if self.updating:
            return
        self.updating = True
        try:
            if button.get_active():
                self.desk.test.buttons[lane].set_active(False)
                # The mics already recorded play along.
                for i, name in enumerate(MIC_NAMES):
                    if i != lane and self.parts.get(name) and not self.desk.test.active[i]:
                        self.want[i] = True
        finally:
            self.updating = False
        self.desk.takes.restart()
        self.refresh()

    def play(self, button, lane):
        if self.updating:
            return
        self.want[lane] = False
        if button.get_active():
            self.play_lane(lane)
        self.refresh()

    def play_lane(self, lane):
        """The recording takes the place of the live mic and of a test vocal."""
        self.want[lane] = True
        self.updating = True
        try:
            self.arms[lane].set_active(False)
        finally:
            self.updating = False
        self.desk.test.buttons[lane].set_active(False)

    def test_started(self, lane):
        """A test vocal takes the place of the recording and of the live mic."""
        self.want[lane] = False
        if self.arms[lane].get_active():
            self.arms[lane].set_active(False)

    def refresh(self):
        d = self.desk
        folder = d.takes.folder / take_name(d.playing_scene())
        if folder != self.folder:
            self.folder, self.parts = folder, read_parts(folder)
        for take in d.takes.saved[self.seen:]:
            self.seen += 1
            if take.parent == folder:
                before, self.parts = self.parts, read_parts(folder)
                for lane, name in enumerate(MIC_NAMES):
                    if self.parts.get(name) != before.get(name):
                        self.want[lane] = True
            if quiet := d.takes.quiet:
                d.info = "Nothing reached the " + (
                    f"{quiet[0]} mic, so that part hasn't changed" if len(quiet) == 1 else
                    f"{', '.join(quiet[:-1])} and {quiet[-1]} mics, so those parts haven't changed")
        for lane, name in enumerate(MIC_NAMES):
            self.load(lane, name)
        playing = [self.playing(i) for i in range(4)]
        left_out = [self.left_out(i) for i in range(4)]
        ready = [self.loaded[i][:1] == (folder,) for i in range(4)]
        # A mic waiting for its recording to load is silent, not live.
        state = (sum(1 << i for i in range(4) if playing[i] and ready[i]),
                 sum(1 << i for i in range(4) if left_out[i] or playing[i]), d.track())
        if state != self.sent:
            self.sent = state
            d.audio.call("overdub_lanes", *state)
        self.show(playing, left_out)

    def load(self, lane, name):
        """Put this mic's part together off the desk's thread and hand it to the engine."""
        takes = tuple(self.parts.get(name, ()))
        want = (self.folder, *takes) if takes and self.want[lane] else ()
        if not want and self.loaded[lane][:1] not in ((), (self.folder,)):
            self.desk.audio.call("overdub", lane, None, 0, 1, 0)
            self.loaded[lane] = ()
        if not want or want == self.loaded[lane]:
            return
        if self.jobs[lane] is None or self.jobs[lane][0] != want:
            self.jobs[lane] = want, self.pool.submit(part, self.folder, name, takes)
        elif self.jobs[lane][1].done():
            job, self.jobs[lane] = self.jobs[lane][1], None
            self.loaded[lane] = want
            try:
                pcm, step, level = job.result() or (np.zeros(1, "<i2"), 1, 0)
            except (OSError, ValueError, subprocess.CalledProcessError) as error:
                pcm, step, level = np.zeros(1, "<i2"), 1, 0
                self.desk.info = f"{name} mic's recording can't play: {error}"
            self.desk.audio.call("overdub", lane, pcm.ctypes.data_as(SP), len(pcm), step, level)

    def show(self, playing, left_out):
        self.updating = True
        try:
            for lane, (name, button) in enumerate(zip(MIC_NAMES, self.plays)):
                takes = self.parts.get(name, ())
                button.set_sensitive(bool(takes))
                button.set_active(playing[lane])
                tip = (f"Play what the {name} mic recorded in this song. Right-click to choose which recording" if takes
                       else f"The {name} mic has no recording to play in this song")
                if button.get_tooltip_text() != tip:
                    button.set_tooltip_text(tip)
        finally:
            self.updating = False
        if left_out != getattr(self, "shown", None) and hasattr(self.desk, "mic_mix"):
            self.shown = left_out
            self.desk.mic_mix.apply_mix()

    def pick(self, lane, take, on):
        """Play this recording, or leave it out. Nothing stored changes."""
        choose(self.folder, MIC_NAMES[lane], take, on)
        self.parts = read_parts(self.folder)
        if on:
            self.play_lane(lane)
        self.refresh()

    def add_menu(self, button, lane):
        """Every recording this mic has in this song, newest first. The lit ones play."""
        def opened(x, y):
            name = MIC_NAMES[lane]
            stored = recordings(self.folder, name)[::-1] if self.folder else []
            if not stored:
                return False
            menu = button.menu = Gtk.Popover.new(button)
            menu.get_style_context().add_class("chain-pop")
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, margin=3)
            items = []

            def show():
                playing = self.parts.get(name, ())
                for item, handler, take in items:
                    with item.handler_block(handler):
                        item.set_active(take in playing)

            def picked(item, take):
                self.pick(lane, take, item.get_active())
                show()

            for recording in stored:
                take = recording[0]["take"]
                item = Gtk.ToggleButton(label=describe(recording))
                item.set_name(f"mic.{lane + 1}.recording.{take}")
                item.set_tooltip_text("Play this recording. Any other that covers the same passage stops playing, and stays stored")
                item.get_style_context().add_class("chain-menu-item")
                item.get_child().set_xalign(0)
                items.append((item, item.connect("toggled", picked, take), take))
                box.pack_start(item, False, False, 0)
            show()
            scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True, max_content_height=320)
            scroll.add(box)
            menu.add(scroll)
            scroll.show_all()
            menu.popup()
            return True

        button.connect("button-press-event", lambda _, event: event.button == Gdk.BUTTON_SECONDARY and opened(0, 0))
        button.connect("key-press-event", lambda _, event: context_key(event) and opened(0, 0))
        button.hold = touch_context(button, opened)

    def close(self):
        self.pool.shutdown(wait=True, cancel_futures=True)
