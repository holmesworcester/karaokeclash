"""Swap a recorded chant and its karaoke sheet on the running desk clock."""
from threading import Event

from gi.repository import GLib, Gtk

from audience import MIC_NAMES, READING_LINES
from test_singing import prepare_vocal


def splice(current, selected, position):
    """Return a sheet, outgoing release and incoming pickup in seconds."""
    if position is None:
        return selected, 0., 0.
    # Finish the recorded pass containing the last row already cued.
    rows = current["rows"]["lead"]
    visible = [times for _, times in rows if times[-1][1] >= position*1000][:READING_LINES]
    horizon = max([position] + [times[-1][1]/1000 for times in visible])
    earlier = [p for p in current["recordedPhrases"] if round(p[5]*1000) < round(horizon*1000)]
    end = max([position] + [p[6] for p in earlier])
    later = [p for p in selected["recordedPhrases"] if p[5] >= end]
    if not later:
        raise ValueError("No complete chant remains. Pause to change the whole take.")
    start = later[0][5]
    before = [r for r in rows if r[1][0][0] < round(end*1000)]
    after = [r for r in selected["rows"]["lead"] if r[1][0][0] >= round(start*1000)]
    return dict(rows={"lead": before + after}, recordedPhrases=earlier + later), end, start


class ChantChoice(Gtk.Box):
    def __init__(self, desk):
        super().__init__(spacing=5)
        self.desk = desk
        self.label = Gtk.Label()
        self.combo = Gtk.ComboBoxText()
        self.combo.set_name("performance.chant")
        self.combo.set_tooltip_text("Pause to replace the entire chant. During playback, finish the cued passes first.")
        self.add(self.label)
        self.add(self.combo)
        self.combo.connect("changed", self.change)
        self.show_all()
        self.set_no_show_all(True)
        self.cancel = Event()
        self.reset()

    def reset(self, songs=None):
        self.cancel.set()
        self.key = None
        self.combo.remove_all()
        self.hide()
        for key, song in (songs or {}).items():
            if not song.get("chants"):
                continue
            self.desk.test.discard_recording(key)
            self.lane = song["builderMic"] - 1
            self.label.set_text(MIC_NAMES[self.lane] + " chant")
            for name in song["chants"]:
                self.combo.append(name, name)
            self.combo.set_active(0)
            self.selected = self.combo.get_active_id()
            self.key = key
            self.show()

    def change(self, combo):
        if self.key is None:
            return
        self.cancel.set()
        name = combo.get_active_id()
        if name == self.selected:
            return
        d, lane = self.desk, self.lane
        song = d.songs[self.key]
        take = song["chants"][name]
        cancel = self.cancel = Event()
        test = d.test
        job = None

        def finish():
            nonlocal job
            if d.closed or cancel.is_set() or d.songs.get(self.key) is not song:
                return False
            key = self.key, d.strips[lane]["test_source"]
            active = test.active[lane] and test.song_key(lane) == self.key
            try:
                if active:
                    if key[1] == "computer":
                        raise ValueError("Select Auto or Extracted to swap recorded chants")
                    if job is None:
                        job = test.pool.submit(prepare_vocal, dict(song, **take), cancel)
                    if not job.done() or test.pending[lane]:
                        return True
                # A queued switch later in the song is unreachable in a short
                # rehearsal loop. Replace the take there as we do when paused.
                playing = d.ready and d.audio.call("playing") and not (d.check.running or d.sections.window_span)
                change, end, start = splice(song, take, d.pane_transport(lane)[1] if playing else None)
                updated = dict(song, **change)
                updated["checkBars"] = take["chantWindows"][start] if playing else take["checkBars"]
                if active:
                    pcm = job.result()
                    if playing:
                        old = test.dry_sources[key]
                        pcm[:round(end*48000)] = old[:round(end*48000)]
                        pcm[round(end*48000):round(start*48000)] = 0
                    d.audio.test_source(lane, pcm, updated, d.backing)
                test.discard_recording(self.key)
                if active:
                    test.dry_sources[key] = pcm
                # A fresh sheet invalidates the audience cache without touching
                # the score ID, mixer, transport or the other test singers.
                d.songs[self.key] = d.builder_songs[self.key] = updated
                self.selected = name
                handoff = updated["checkBars"][0] if playing else None
                d.sections.set_repeats(take["okeRepeats"], handoff)
                if d.check.running:
                    d.check.restart()
                d.info = f"{name} enters at {start:.1f}s" if playing else name
            except Exception as error:
                d.info = f"Chant unchanged · {error}"
                self.combo.set_active_id(self.selected)
            return False

        if finish():
            d.info = "Preparing " + name
            GLib.timeout_add(40, finish)
