"""Run the game stage: a Godot process that draws the singers' screen from the desk's own clock.

The desk stays in charge. It sends the words, the native engine sends the clock, the voices and the
hits through shared memory, and Godot only draws. If Godot is missing, slow to start or dies during
a song, the audience window shows its plain lyric panes, which never stopped working.
"""
import ctypes as C
from collections import deque
import json
import mmap
import os
from pathlib import Path
import queue
import random
import struct
import subprocess
import tempfile
import threading
import time

import cairo
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from audience import MIC_NAMES
from crowd import Crowd
from stage_effects import AUTO_PANES, CALLOUTS, PANES, POINTER, theme_info
from stage_pages import Page, Windows, family, on_room
from stage_study import Studies
from singer_photos import DEFAULT_PORT, PhotoServer

REPO = Path(__file__).resolve().parents[1]
PROJECT = REPO / "stage"
PLAIN = "plain"      # The desk's own lyric panes, with no game engine.
FIRST = "classic"
AUTO = "auto"
PREVIEW = struct.Struct("<4sIIII16f")  # Magic, frame, width, height, spare, a rectangle for each mic.
PREVIEW_PAGE = 640 * 640 * 4  # Two pages follow, whatever the shape of the window. See stage/core/preview.gd.
# A vocoder plays the notes itself, so its singer is only marked on rhythm.
ROBOTS = {1, -1, -3, -2, -4, -6}
ROBOT_SONGS = ("daft punk", "stronger", "doin' it right", "doin’ it right", "technologic", "robot rock")


def godot():
    """The pinned engine from scripts/install-godot, or another one by name."""
    path = os.environ.get("KARAOKE_GODOT")
    path = Path(path) if path else REPO / "build/godot/godot"
    return path if path.is_file() and os.access(path, os.X_OK) else None


def presents_from_gpu(display=None):
    """Whether this X server shares buffers with the GPU. A remote desktop's usually doesn't."""
    try:
        x11 = C.CDLL("libX11.so.6")
        x11.XOpenDisplay.restype = C.c_void_p
        handle = x11.XOpenDisplay(display.encode() if display else None)
        if not handle:
            return False
        a, b, c = C.c_int(), C.c_int(), C.c_int()
        found = x11.XQueryExtension(C.c_void_p(handle), b"DRI3", C.byref(a), C.byref(b), C.byref(c))
        x11.XCloseDisplay(C.c_void_p(handle))
        return bool(found)
    except OSError:
        return True


# The desk's four mic colors, as bright and as far apart as a stage needs them.
COLORS = ["ff3a44", "ffb80f", "22c94f", "2f86ff"]


class StageShow:
    RESTARTS = 3

    def __init__(self, desk):
        self.desk = desk
        self.session = desk.session
        self.themes = theme_info()
        names = {theme["name"] for theme in self.themes} | {PLAIN, AUTO}
        if self.session.get("stage_theme") not in names:
            self.session["stage_theme"] = FIRST if FIRST in names else PLAIN
        if self.session.get("stage_panes") not in PANES:
            self.session["stage_panes"] = AUTO_PANES
        if self.session.get("stage_callouts") not in CALLOUTS:
            self.session["stage_callouts"] = "auto"
        if self.session.get("stage_pointer") not in POINTER:
            self.session["stage_pointer"] = "auto"
        for key in ("stage_off", "stage_on"):
            names = self.session.get(key)
            self.session[key] = sorted({name for name in names if isinstance(name, str)}) if isinstance(names, list) else []
        raw_fx = self.session.get("stage_theme_fx")
        self.session["stage_theme_fx"] = (
            {k: sorted({e for e in v if isinstance(e, str)}) for k, v in raw_fx.items() if isinstance(k, str) and isinstance(v, list)}
            if isinstance(raw_fx, dict) else {}
        )
        self.written = {}     # What the song's .oke asks of the whole screen.
        self.playing = None   # The recording it asked for.
        self.deck, self.dealt = [], {}  # Surprise us: the themes still to come, and what each song has got.
        self.windows = Windows()
        self.crowd = Crowd(desk)
        self.pages = [Page(desk, i) for i in range(4)]
        self.studies = Studies(desk.audio.lib)
        self.process = None
        self.outbox = queue.SimpleQueue()
        self.sink = None  # Where messages go: the running stage, or a film.
        self.folder = None
        self.wanted = self.live = False
        self.status, self.stats = "", {}
        self.reports = deque(maxlen=120)  # Frame counts the session log has not read yet.
        self.failures = deque(maxlen=self.RESTARTS)
        self.sent = {}
        self.preview = self.pixels = None
        self.preview_frame, self.rects = 0, [None] * 4
        self.missed = 0
        self.listeners = []
        self.seen = None
        self.unseen = []      # Themes that Random has still to show.
        self.photos_server = self._start_photos_server()

    def _start_photos_server(self):
        """Start the singer-photos PWA endpoint alongside the desk unless disabled or already running."""
        if os.environ.get("KARAOKE_PHOTOS_AUTOSTART", "1") == "0":
            return None
        host = os.environ.get("KARAOKE_PHOTOS_HOST", "127.0.0.1")
        try:
            port = int(os.environ.get("KARAOKE_PHOTOS_PORT", str(DEFAULT_PORT)))
            server = PhotoServer(host=host, port=port)
            server.start()
            return server
        except OSError:
            return None

    # Choosing what the room sees.

    @property
    def theme(self):
        return self.session["stage_theme"]

    @property
    def follows(self):
        """Whether a theme written in a song may replace the one picked here."""
        return self.session.get("stage_follow") is not False

    @property
    def panes(self):
        if getattr(self.desk, "two_player", False):
            return "2"
        return self.follows and self.written.get("panes") or self.session["stage_panes"]

    @property
    def callouts(self):
        """Whether the theme writes praise and cue words: auto, on or off."""
        return self.follows and self.written.get("callouts") or self.session["stage_callouts"]

    @property
    def pointer(self):
        """Whether a hand follows the words: auto, on or off."""
        return self.follows and self.written.get("pointer") or self.session["stage_pointer"]

    @property
    def switch(self):
        """The switch that only the theme on the screen has, from its theme.json, or None."""
        now = self.scene()
        return next((theme.get("switch") for theme in self.themes if theme["name"] == now), None)

    @property
    def extra(self):
        """Each theme remembers its own exceptions to its switch default."""
        if self.follows and "theme_extra" in self.written:
            return self.written["theme_extra"] == "on"
        if (self.switch or {}).get("opt_in"):
            return self.scene() in self.session["stage_on"]
        return self.scene() not in self.session["stage_off"]

    @property
    def theme_effects(self):
        """Optional effects declared in the active theme's theme.json, as a list of {key, title, about}."""
        now = self.scene()
        raw = next((theme.get("effects") for theme in self.themes if theme["name"] == now), None)
        if not isinstance(raw, list):
            return []
        return [item for item in raw if isinstance(item, dict) and isinstance(item.get("key"), str) and item["key"]]

    @property
    def active_theme_effects(self):
        """Enabled optional effect keys for the theme on the screen, in theme.json order."""
        effects = self.theme_effects
        if not effects:
            return []
        order = [item["key"] for item in effects]
        valid = set(order)
        if self.follows and "theme_fx" in self.written:
            chosen = self.written["theme_fx"]
            if isinstance(chosen, str):
                chosen = [] if chosen == "off" else [part.strip() for part in chosen.split("+") if part.strip()]
            picked = set(chosen) & valid if isinstance(chosen, (list, tuple, set)) else set()
            return [key for key in order if key in picked]
        now = self.scene()
        saved = self.session["stage_theme_fx"].get(now)
        if saved is None:
            return [item["key"] for item in effects if item.get("default")]
        picked = set(saved) & valid
        return [key for key in order if key in picked]

    def set_theme_effect(self, key, on):
        self.written.pop("theme_fx", None)
        effects = self.theme_effects
        valid = {item["key"] for item in effects}
        if key not in valid:
            return
        now = self.scene()
        current = set(self.active_theme_effects)
        if on:
            current.add(key)
        else:
            current.discard(key)
        defaults = {item["key"] for item in effects if item.get("default")}
        if current == defaults:
            self.session["stage_theme_fx"].pop(now, None)
        else:
            self.session["stage_theme_fx"][now] = sorted(current)
        self.desk.save()
        self.changed()

    def clear_theme_effects(self):
        self.written.pop("theme_fx", None)
        effects = self.theme_effects
        if not effects:
            return
        now = self.scene()
        defaults = {item["key"] for item in effects if item.get("default")}
        if not defaults:
            self.session["stage_theme_fx"].pop(now, None)
        else:
            self.session["stage_theme_fx"][now] = []
        self.desk.save()
        self.changed()

    def set_extra(self, on):
        self.written.pop("theme_extra", None)
        now = self.scene()
        opt_in = (self.switch or {}).get("opt_in", False)
        key = "stage_on" if opt_in else "stage_off"
        others = set(self.session[key]) - {now}
        self.session[key] = sorted(others | {now} if on == opt_in else others)
        self.desk.save()
        self.changed()

    def write_choice(self, key, value):
        """From an .oke. It lasts until the next one, the next song or a hand on the control."""
        if value is None:
            self.written.pop(key, None)
        else:
            self.written[key] = value
        self.changed()

    def set_choice(self, key, value):
        """From the menu: `panes`, `callouts` or `pointer`."""
        self.written.pop(key, None)
        self.session["stage_" + key] = value
        self.desk.save()
        self.changed()

    def set_follow(self, on):
        self.session["stage_follow"] = bool(on)
        self.desk.save()
        self.changed()

    def scene(self):
        """The theme to draw now. Auto deals one to each song, see `deal`."""
        name = self.follows and self.written.get("theme") or self.theme
        if name == PLAIN or any(theme["name"] == name for theme in self.themes):
            return name
        if name != AUTO:
            return FIRST  # A song asks for a theme whose film is not on this computer.
        song = self.song()
        rotation = [theme["name"] for theme in self.themes if theme.get("auto", True)]
        if song and any(theme["name"] == "robots" for theme in self.themes):
            text = f"{song.get('title', '')} {song.get('artist', '')} {song.get('label', '')}".casefold()
            if any(name in text for name in ROBOT_SONGS):
                return "robots"
        if not song or not rotation:
            return FIRST
        return self.deal(family(song), rotation)

    def deal(self, song, rotation):
        """Dealt from a shuffled deck: no theme comes twice before all have had a turn. A song keeps its theme while the desk is open."""
        if song not in self.dealt:
            if not self.deck:
                self.deck = random.sample(rotation, len(rotation))
            self.dealt[song] = self.deck.pop()
        return self.dealt[song]

    def choose(self, name):
        written = self.written.pop("theme", None)
        self.written.pop("theme_extra", None)
        self.written.pop("theme_fx", None)
        if name == self.theme and not written:
            return
        self.session["stage_theme"] = name
        self.desk.save()
        if name == PLAIN:
            self.stop()
        else:
            self.failures.clear()
            self.start()
        self.changed()

    def step(self, by=1):
        """The theme after the one on the screen, whoever chose that one."""
        names = [theme["name"] for theme in self.themes]
        now = self.scene()
        self.choose(names[(names.index(now) + by if now in names else 0) % len(names)])

    def surprise(self):
        """Any other theme. Each has its turn before one comes again."""
        now = self.scene()
        if not set(self.unseen) - {now}:
            self.unseen = [theme["name"] for theme in self.themes]
        self.unseen = [name for name in self.unseen if name != now]
        if self.unseen:
            self.choose(self.unseen.pop(random.randrange(len(self.unseen))))

    def changed(self):
        for listener in self.listeners:
            listener()

    def song(self):
        desk = self.desk
        if desk.backing and desk.backing.get("id") in desk.songs:
            return desk.songs[desk.backing["id"]]
        item = desk.playlist.current
        return desk.songs.get(item["song"]) if item else None

    # The Godot process.

    def start(self):
        self.wanted = True
        if self.process or self.theme == PLAIN or self.desk.closed:
            return
        binary = godot()
        if not binary:
            self.status = "Run scripts/install-godot to use the game stage"
            return
        self.folder = tempfile.TemporaryDirectory(prefix="karaoke-stage-", dir="/dev/shm" if os.path.isdir("/dev/shm") else None)
        feed, preview = (Path(self.folder.name) / name for name in ("feed", "preview"))
        if not self.desk.audio.call("stage_open", os.fsencode(feed)):
            self.status = "The stage's shared memory is unavailable"
            return
        socket = self.desk.stage.game
        self.desk.stage.realize()
        socket.realize()
        target_display = getattr(self.desk.stage, "display_name", None)
        env = dict(os.environ)
        if target_display:
            env["DISPLAY"] = target_display
        if not presents_from_gpu(target_display):
            # Render on the GPU anyway and copy finished frames to this display.
            env["MESA_VK_WSI_DEBUG"] = "sw"
        else:
            env.pop("MESA_VK_WSI_DEBUG", None)
        size = self.desk.stage.get_size()
        command = ["nice", "-n", "4", str(binary), "--path", str(PROJECT), "--audio-driver", "Dummy",
                   "--resolution", f"{max(320, size[0])}x{max(180, size[1])}",
                   *os.environ.get("KARAOKE_STAGE_ARGS", "").split(),
                   "--", f"--feed={feed}", f"--preview={preview}"]
        self.status = "Starting the stage"
        self.outbox = queue.SimpleQueue()
        self.connect(self.outbox.put)
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, env=env, start_new_session=True)
        self.started = time.monotonic()
        # Neither pipe may ever hold up the desk.
        threading.Thread(target=self.write, args=(self.process, self.outbox), daemon=True).start()
        threading.Thread(target=self.read, args=(self.process,), daemon=True).start()

    def connect(self, sink):
        """Send everything from the beginning to a new listener."""
        self.sink, self.sent, self.live = sink, {}, False
        for page in self.pages:
            page.signature = None

    @staticmethod
    def write(process, outbox):
        try:
            while (message := outbox.get()) is not None:
                process.stdin.write(b"%08x" % len(message) + message)
                if outbox.empty():
                    process.stdin.flush()
        except (OSError, ValueError):
            pass

    def read(self, process):
        log = deque(maxlen=60)
        for raw in process.stdout:
            line = raw.decode(errors="replace").strip()
            if line.startswith('{"stage"'):
                try:
                    message = json.loads(line)
                except ValueError:
                    continue
                GLib.idle_add(self.heard, process, message)
            elif line:
                log.append(line)
        code = process.wait()
        GLib.idle_add(self.ended, process, code, "\n".join(log))

    def heard(self, process, message):
        if process is not self.process or self.desk.closed:
            return False
        kind = message.pop("stage")
        if kind == "window":
            self.desk.stage.embed(int(message["id"]))
        elif kind == "ready":
            self.live = True
            self.status = ""
            self.desk.stage.show_game(True)
            self.changed()
        elif kind == "stats":
            self.stats = message
            self.reports.append(message)
        elif kind == "error":
            self.status = str(message.get("text", ""))
        elif kind == "fullscreen":
            self.desk.stage.toggle()
        return False

    def ended(self, process, code, log):
        if process is not self.process:
            return False
        self.log = log
        self.release()
        if self.wanted and not self.desk.closed:
            self.failures.append(time.monotonic())
            if len(self.failures) == self.RESTARTS and self.failures[-1] - self.failures[0] < 60:
                self.status = f"The game stage stopped (code {code}). Showing plain lyrics."
            else:
                self.status = "Restarting the stage"
                GLib.timeout_add(300, lambda: self.start() or False)
        self.changed()
        return False

    def release(self):
        self.live = False
        self.process = self.sink = None
        self.preview = self.pixels = None
        self.preview_frame, self.rects = 0, [None] * 4
        self.outbox.put(None)
        if not self.desk.closed:
            self.desk.stage.show_game(False)
        self.desk.audio.call("stage_close")
        if self.folder:
            self.folder.cleanup()
            self.folder = None

    def stop(self):
        self.wanted = False
        process = self.process
        if not process:
            return
        self.release()
        try:
            process.stdin.close()  # Godot leaves when the desk does.
        except OSError:
            pass
        try:
            process.wait(timeout=.5)
        except subprocess.TimeoutExpired:
            process.terminate()
            try:
                process.wait(timeout=1.5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

    def close(self):
        if self.photos_server is not None:
            self.photos_server.stop()
            self.photos_server = None
        self.studies.close()
        self.stop()

    # What the desk tells it.

    def send(self, message):
        self.sink(json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode())

    def send_changed(self, key, message):
        if self.sink and self.sent.get(key) != message:
            self.sent[key] = message
            self.send(message)

    def cast(self):
        """The mics with anything to sing in this song."""
        desk = self.desk
        result = []
        for i, pane in enumerate(desk.stage.panes):
            backing, _, _ = desk.pane_transport(i)
            song = pane.song_for(backing, None)
            if song and any(rows for _, rows, *_ in pane.lanes(song, False)):
                result.append(i)
        return result

    def tick(self):
        """Called with the desk's own tick. Everything here is a comparison unless something changed."""
        desk = self.desk
        now = desk.conductor_bar() if desk.master_clock else 0.
        self.forget_old_song()
        if not self.sink:
            if desk.stage.get_visible():
                for page in self.pages:
                    page.refresh(now)
                self.show_windows(now)
            return
        self.studies.collect()
        ranks = []
        for i, page in enumerate(self.pages):
            pane = desk.stage.panes[i]
            song = pane.song_for(desk.pane_transport(i)[0], None)
            ranks.append(self.rank(i, song))
            if song:
                self.studies.want(pane, song)
            tuned = desk.strips[i]["voice"] not in ROBOTS
            if page.refresh(now, self.studies) or self.sent.get(("tuned", i)) != tuned:
                self.sent["tuned", i] = tuned
                page.judge(tuned)
                self.send(page.message())
            self.send_changed(("fx", i), dict(t="fx", lane=i, base=self.look(i), spans=self.spans(i, now)))
        self.send_changed("lead", dict(t="lead", ranks=ranks))
        self.send_changed("crowd", self.crowd.message(now, self.written_crowd(now)))
        self.show_windows(now)
        song = self.song() or {}
        playing = bool(desk.ready and desk.audio.call("playing"))
        # "Song — version · part" is a name for the operator. The room only needs the song.
        title = str(song.get("title") or song.get("label") or "")
        if song.get("builderVersion"):
            title = title.rsplit(" · ", 1)[0]
        title = title.split(" — ")[0]
        self.send_changed("song", dict(
            t="song", id=str(song.get("id", "")), title=title, artist=str(song.get("artist") or ""), names=list(MIC_NAMES),
            colors=COLORS))
        self.send_changed("theme", dict(t="theme", name=self.scene(), callouts=self.callouts, pointer=self.pointer,
                                        extra=self.extra, theme_fx=self.active_theme_effects))
        if self.scene() != self.seen:   # Also when a song has brought its own theme.
            self.seen = self.scene()
            self.changed()
        # Without a sound card there is no audio clock, only the desk's own position.
        self.send_changed("desk", dict(t="desk", bar=None if playing else round(now, 4), playing=playing, ready=desk.ready))
        busy = [i for i, worker in enumerate(desk.workers) if worker]
        missed = sum(desk.audio.call("misses", i) + getattr(desk.workers[i], "held", 0) for i in busy)
        late, self.missed = missed > self.missed + 1, missed
        self.send_changed("gpu", dict(t="gpu", busy=bool(busy)))
        if late and busy:
            self.send(dict(t="late"))
        self.read_preview()

    def rank(self, lane, song):
        """0 for the lead singer, 1 for whoever else sings in their own voice and 2 for a robot. Only
        an .oke says who leads."""
        if song and "builderLead" in song:
            return (0 if song["builderMic"] == 4 else 1) if song["builderLead"] else 2
        return 2 if self.desk.strips[lane]["voice"] in ROBOTS else 1

    def look(self, lane):
        strip = self.desk.strips[lane]
        base = {key.removeprefix("fx."): value for key, value in strip.items() if key.startswith("fx.")}
        return dict(base, look=strip["look"])

    def cues(self):
        rack = self.desk.version_rack
        backing = self.desk.backing
        return rack.cues if rack.cues and backing and backing.get("builderVersion") == rack.scope else None

    def spans(self, lane, now):
        """Effects written for single words, on the stage's own clock so that they open exactly in time."""
        cues = self.cues()
        steps = cues.looks.get(lane) if cues else None
        return [[round(place(a), 5), round(place(b), 5), {key.removeprefix("fx."): value for key, value in values.items()}]
                for place in on_room(self.desk, now) for a, b, values in steps] if steps else []

    def written_crowd(self, now):
        cues = self.cues()
        if not cues or not cues.crowd:
            return []
        return [[(text, round(place(a), 5), round(place(b), 5)) for text, a, b in words]
                for place in on_room(self.desk, now) for words in cues.crowd]

    def forget_old_song(self):
        """What one song asked of the screen ends with it."""
        backing = self.desk.backing
        playing = (backing.get("id"), backing.get("builderVersion")) if backing else None
        if playing != self.playing:
            self.playing = playing
            if self.sink:
                # A new song starts a new count for everybody.
                for page in self.pages:
                    self.desk.audio.call("stage_restart", page.index)
                    page.signature = None
            cues = self.cues()
            asked = {key for lane, key in cues.tracks} if cues else set()
            if gone := [key for key in self.written if key not in asked]:
                for key in gone:
                    del self.written[key]
                self.changed()

    def show_windows(self, now):
        """Which mics have a window. The plain panes follow the same choice."""
        singing = [i for i in self.cast() if self.desk.strips[i]["fx.window"] > 0]
        spare = [i for i in range(4) if self.desk.strips[i]["fx.window"] > 0]
        lines = {i: self.pages[i].lines for i in singing}
        shown = (list(self.desk.active_mics) if getattr(self.desk, "two_player", False)
                 else self.windows.choose(self.panes, singing, spare, lines, now))
        self.send_changed("panes", dict(t="panes", show=shown))
        self.desk.stage.show_panes(shown)

    # The desk's small pictures are the stage's own frames.

    def read_preview(self):
        if not self.live or not self.folder:
            return
        try:
            if self.preview is None:
                with (Path(self.folder.name) / "preview").open("rb") as file:
                    self.preview = mmap.mmap(file.fileno(), 0, prot=mmap.PROT_READ)
            magic, frame, width, height, _, *rects = PREVIEW.unpack_from(self.preview)
        except (OSError, ValueError, struct.error):
            self.preview = None
            return
        if magic != b"KPRE" or frame == self.preview_frame or not width or not height:
            return
        size = width * height * 4
        start = PREVIEW.size + (frame % 2) * PREVIEW_PAGE
        if size > PREVIEW_PAGE or len(self.preview) < start + size:
            return
        pixels = bytearray(self.preview[start:start+size])
        if PREVIEW.unpack_from(self.preview)[1] != frame:
            return  # Written again while it was being read.
        self.preview_frame = frame
        self.rects = [rects[4*i:4*i+4] if rects[4*i+2] > 0 else None for i in range(4)]
        self.pixels = cairo.ImageSurface.create_for_data(pixels, cairo.FORMAT_RGB24, width, height, width * 4)

    def draw(self, ctx, width, height, lane=None):
        """Paint the whole stage, or one mic's part of it. Return whether there was a picture."""
        if not self.live or not self.pixels or not width or not height:
            return False
        whole = self.pixels.get_width(), self.pixels.get_height()
        x, y, w, h = (0., 0., 1., 1.) if lane is None else self.rects[lane] or (0, 0, 0, 0)
        w, h = w * whole[0], h * whole[1]
        if w < 2 or h < 2:
            return False
        scale = min(width / w, height / h)
        ctx.save()
        ctx.set_source_rgb(0, 0, 0)
        ctx.paint()
        ctx.translate((width - w * scale) / 2, (height - h * scale) / 2)
        ctx.rectangle(0, 0, w * scale, h * scale)
        ctx.clip()
        ctx.scale(scale, scale)
        ctx.set_source_surface(self.pixels, -x * whole[0], -y * whole[1])
        ctx.get_source().set_filter(cairo.FILTER_GOOD)
        ctx.paint()
        ctx.restore()
        return True
