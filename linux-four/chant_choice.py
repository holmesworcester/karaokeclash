"""Per-microphone chant selector: swap chants & bar multiples live on the desk clock."""
from dataclasses import dataclass, field
from threading import Event

from gi.repository import GLib

from audience import MIC_NAMES, READING_LINES
import chant_library
from test_singing import rehearsal_vocal

_UNSET = object()


def splice(current, selected, position):
    """Return a sheet, outgoing release and incoming pickup in seconds."""
    if position is None:
        return selected, 0.0, 0.0
    # Finish the recorded pass containing the last row already cued, without
    # reaching across a musical break into a future section.
    rows = current["rows"]["lead"]
    break_gap = max(2.5, 4 * 60 / current.get("bpm", 120))
    upcoming = [times for _, times in rows if times[-1][1] >= position * 1000]
    visible = []
    anchor = position
    for times in upcoming[:READING_LINES]:
        if times[0][0] / 1000 - anchor > break_gap:
            break
        visible.append(times)
        anchor = max(anchor, times[-1][1] / 1000)
    horizon = max([position] + [times[-1][1] / 1000 for times in visible])
    cur_phrases = current.get("recordedPhrases") or current.get("splicePhrases") or []
    sel_phrases = selected.get("recordedPhrases") or selected.get("splicePhrases") or []
    earlier = [p for p in cur_phrases if round(p[5] * 1000) < round(horizon * 1000)]
    end = max([position] + [p[6] for p in earlier])
    later = [p for p in sel_phrases if p[5] >= end]
    if not later:
        raise ValueError("No complete chant remains. Pause to change the whole take.")
    start = later[0][5]
    before = [r for r in rows if r[1][0][0] < round(end * 1000)]
    after = [r for r in selected["rows"]["lead"] if r[1][0][0] >= round(start * 1000)]
    has_audio = bool(current.get("recordedPhrases") or selected.get("recordedPhrases"))
    combined = earlier + later
    return dict(
        rows={"lead": before + after},
        recordedPhrases=combined if has_audio else [],
        splicePhrases=combined,
    ), end, start


@dataclass
class LaneChant:
    lane: int
    mode: str = "off"  # "off" | "arrangement" | "library"
    chant_id: str | None = None
    bars: int | float | str | None = None  # None = Auto, 0.25/0.5/1..32, or "full"
    speed: float | None = None  # None = Auto (0.25..4.0)
    part: str | None = None  # Singer part ID for multi-singer chants (e.g. "call" / "response")
    last_mode: str | None = None
    last_chant_id: str | None = None
    arrangement_chants: dict = field(default_factory=dict)
    arrangement_default: str | None = None
    song_key: str | None = None
    base_song: dict | None = None
    override_song: dict | None = None
    active_take: dict | None = None
    spliced: bool = False
    _full_pcm: object = None
    _full_take: dict | None = None
    cancel: Event = field(default_factory=Event)


class ChantChoice:
    """Headless per-microphone chant controller (displayed inside AudioChainsView)."""

    def __init__(self, desk):
        self.desk = desk
        self.lanes = [LaneChant(i) for i in range(4)]

    # --- Backward-compatible properties for the active .oke arrangement chant lane ---

    def _arrangement_lane(self):
        for st in self.lanes:
            if st.arrangement_chants and st.song_key:
                return st
        return None

    @property
    def key(self):
        st = self._arrangement_lane()
        return st.song_key if st else None

    @property
    def lane(self):
        st = self._arrangement_lane()
        return st.lane if st else None

    @property
    def selected(self):
        st = self._arrangement_lane()
        if st and st.mode == "arrangement":
            return st.chant_id
        return None

    @property
    def spliced(self):
        return any(st.spliced for st in self.lanes)

    # --- Catalog & UI inspection helpers ---

    def library_entries(self):
        disk = getattr(getattr(getattr(self.desk, "audio", None), "zone", None), "finished", None)
        disk = getattr(disk, "disk", None)
        available = None
        if disk is not None:
            if not disk.ready:
                disk.refresh()
            if disk.items:
                available = set(disk.items)
        return chant_library.catalog_entries(available)

    def arrangement_options(self, lane):
        return list(self.lanes[lane].arrangement_chants.keys())

    def is_enabled(self, lane):
        return self.lanes[lane].mode != "off"

    def available_parts(self, lane):
        """Return [(part_id, label), ...] for an active multi-singer chant on `lane`, else []."""
        st = self.lanes[lane]
        if st.mode != "library" or not st.chant_id:
            return []
        entry = chant_library.entry_by_id(st.chant_id)
        if not entry:
            return []
        return [(p["id"], p.get("label") or p["id"]) for p in chant_library.entry_parts(entry)]

    def effective_part(self, lane):
        parts = self.available_parts(lane)
        if not parts:
            return None
        st = self.lanes[lane]
        ids = {pid for pid, _ in parts}
        if st.part in ids:
            return st.part
        return parts[0][0]

    def active_label(self, lane):
        st = self.lanes[lane]
        if st.mode == "off" or not st.chant_id:
            return "Off"
        if st.mode == "arrangement":
            return st.chant_id
        entry = chant_library.entry_by_id(st.chant_id)
        base = entry["label"] if entry else st.chant_id
        parts = dict(self.available_parts(lane))
        eff = self.effective_part(lane)
        if eff and eff in parts:
            return f"{base} · {parts[eff]}"
        return base

    def active_tooltip(self, lane):
        st = self.lanes[lane]
        if st.mode == "off" or not st.chant_id:
            return "Choose a chant from the library to sing on this mic"
        if st.mode == "arrangement":
            bars = f"{chant_library.format_bars(st.bars)} bars" if st.bars else "Arrangement default"
            spd = f" · {chant_library.format_speed(st.speed)}" if st.speed is not None else ""
            return f"{st.chant_id} · {bars}{spd}"
        entry = chant_library.entry_by_id(st.chant_id)
        if not entry:
            return st.chant_id
        take = st.active_take or {}
        period = take.get("period") or st.bars or entry.get("defaultBars", 4)
        spd = chant_library.format_speed(st.speed if st.speed is not None else take.get("speedMult"))
        period_lbl = chant_library.format_bars(period)
        bar_note = "Full" if st.bars == "full" else (
            f"{period_lbl} bar" if period == 1 else f"{period_lbl} bars"
        )
        parts = dict(self.available_parts(lane))
        eff = self.effective_part(lane)
        part_note = f"{parts[eff]} · " if eff and eff in parts else ""
        bar_note = f"{part_note}{bar_note} · {spd}"
        return f"{entry['label']} — {entry['artist']} · {bar_note}\n{entry.get('preview', '')}"

    def effective_bars(self, lane):
        """Return the concrete bar multiple currently active (or auto-picked) on a lane."""
        st = self.lanes[lane]
        if st.bars is not None:
            return st.bars
        take = st.active_take
        if st.mode != "off" and take:
            if take.get("isFull"):
                return "full"
            if take.get("period") is not None:
                return take["period"]
            cb = take.get("checkBars")
            if cb and len(cb) >= 2 and cb[1] > cb[0]:
                return cb[1] - cb[0]
        return chant_library.DEFAULT_BARS

    def effective_speed(self, lane):
        """Return the concrete speed multiple currently active (or auto-picked) on a lane."""
        st = self.lanes[lane]
        if st.speed is not None:
            return st.speed
        take = st.active_take
        if st.mode != "off" and take and take.get("speedMult") is not None:
            return float(take["speedMult"])
        return 1.0

    def bars_label(self, lane):
        val = self.effective_bars(lane)
        return "Full" if val == "full" else f"{chant_library.format_bars(val)}b"

    def speed_label(self, lane):
        return chant_library.format_speed(self.effective_speed(lane))

    def pane_song(self, lane):
        """Return a per-lane virtual song override when a plain shared song has a chant."""
        return self.lanes[lane].override_song

    def test_song(self, lane):
        """Return (virtual_key, song_dict) for TestMode when a plain song has a chant."""
        st = self.lanes[lane]
        if st.override_song is not None:
            return st.override_song["id"], st.override_song
        return None

    def virtual_song(self, key):
        for st in self.lanes:
            if st.override_song is not None and st.override_song.get("id") == key:
                return st.override_song
        return None

    # --- Internal helpers ---

    def _notify_ui(self, lane=None):
        chains = getattr(self.desk, "chains_view", None)
        if not chains:
            return
        targets = range(4) if lane is None else (lane,)
        for i in targets:
            if 0 <= i < len(chains.mic_chains):
                chains.mic_chains[i].sync_chant_state()

    def _lane_song(self, lane):
        """Return (key, song_dict, is_per_mic_built) for this lane's current backing song."""
        d = self.desk
        st = self.lanes[lane]
        key = d.strips[lane].get("lyrics")
        if not key or key not in d.songs:
            return None, None, False
        song = d.songs[key]
        is_built = song.get("builderMic") == lane + 1 and key in d.builder_songs
        if st.song_key != key or st.base_song is None:
            st.song_key = key
            st.base_song = song
        return key, song, is_built

    def _build_take(self, lane, mode, chant_id, bars, speed, base_song, part=None):
        st = self.lanes[lane]
        if mode == "arrangement":
            if chant_id not in st.arrangement_chants:
                raise ValueError(f"Unknown arrangement chant: {chant_id}")
            raw = st.arrangement_chants[chant_id]
            if (bars is None and speed is None) or "entry" not in raw:
                return raw
            entry = raw["entry"]
            guide = chant_library.resolve_guide(entry, self.desk)
            return chant_library.project_chant(
                entry, base_song, requested_bars=bars, speed_mult=speed,
                spans=base_song.get("chantSpans"), guide_path=guide, desk=self.desk,
            )
        if mode == "library":
            entry = chant_library.entry_by_id(chant_id)
            if entry is None:
                raise ValueError(f"Unknown chant: {chant_id}")
            guide = chant_library.resolve_guide(entry, self.desk)
            return chant_library.project_chant(
                entry, base_song, requested_bars=bars, speed_mult=speed, part_id=part,
                spans=base_song.get("chantSpans"), guide_path=guide, desk=self.desk,
            )
        raise ValueError(f"Unsupported chant mode: {mode}")

    # --- Lifecycle hooks called by Desk / LiveEdits / SectionControls ---

    def reset(self, songs=None, *, selected=None):
        """Synchronize per-mic chant state when a built .oke version loads or unloads."""
        d = self.desk
        arrangement_lanes = set()
        for st in self.lanes:
            st.cancel.set()
            st.spliced = False
            st._full_pcm = None
            st._full_take = None
            st.arrangement_chants = {}
            st.arrangement_default = None
            st.override_song = None
            st.song_key = None
            st.base_song = None
            st.active_take = None
            if st.mode == "arrangement":
                st.mode = "off"
                st.chant_id = None
                st.bars = None
                st.speed = None
                st.part = None

        for key, song in (songs or {}).items():
            lane = song.get("builderMic", 0) - 1
            if not (0 <= lane < 4):
                continue
            st = self.lanes[lane]
            st.song_key = key
            st.base_song = song
            if song.get("chants"):
                d.test.discard_recording(key)
                st.arrangement_chants = dict(song["chants"])
                st.arrangement_default = next(iter(song["chants"]))
                chosen = selected if selected in song["chants"] else st.arrangement_default
                st.mode = "arrangement"
                st.chant_id = chosen
                st.bars = None
                st.speed = None
                st.last_mode = "arrangement"
                st.last_chant_id = chosen
                st.active_take = song["chants"][chosen]
                arrangement_lanes.add(lane)

        if songs:
            for st in self.lanes:
                if st.lane not in arrangement_lanes and st.mode == "library" and st.chant_id:
                    self._reapply_library_chant(st.lane)
        self._notify_ui()

    def on_song_loaded(self):
        """Re-apply any active per-mic library chants onto a newly loaded plain song."""
        for st in self.lanes:
            st.cancel.set()
            st.spliced = False
            st._full_pcm = None
            st._full_take = None
            st.override_song = None
            st.song_key = None
            st.base_song = None
            st.active_take = None
            if st.mode == "library" and st.chant_id:
                self._reapply_library_chant(st.lane)
        self._notify_ui()

    def _reapply_library_chant(self, lane):
        st = self.lanes[lane]
        key, song, is_built = self._lane_song(lane)
        if not key or not song:
            return
        try:
            take = self._build_take(lane, "library", st.chant_id, st.bars, st.speed, st.base_song, st.part)
        except Exception:
            return
        st.active_take = take
        updated = dict(st.base_song, **take)
        if is_built:
            self.desk.songs[key] = self.desk.builder_songs[key] = updated
            self.desk.test.discard_recording(key)
        else:
            vkey = f"chant-mic-{lane + 1}"
            updated["id"] = vkey
            st.override_song = updated
            self.desk.test.discard_recording(vkey)

    def apply_full(self, lane=None):
        """Promote any live-spliced chant(s) to the full take on seek or loop activation."""
        targets = range(4) if lane is None else (lane,)
        d = self.desk
        test = d.test
        for i in targets:
            st = self.lanes[i]
            if not st.spliced:
                continue
            take = st._full_take
            pcm = st._full_pcm
            st.spliced = False
            st._full_pcm = None
            st._full_take = None
            if take is None or st.base_song is None:
                continue
            key, _, is_built = self._lane_song(i)
            if not key:
                continue
            updated = dict(st.base_song, **take)
            if "checkBars" in take:
                updated["checkBars"] = take["checkBars"]
            if is_built:
                target_key = key
                d.songs[key] = d.builder_songs[key] = updated
            else:
                target_key = f"chant-mic-{i + 1}"
                updated["id"] = target_key
                st.override_song = updated
            active = test.active[i] and test.song_key(i) == target_key
            if active and pcm is not None:
                test.discard_recording(target_key)
                test.dry_sources[target_key] = pcm
                d.audio.test_source(i, pcm, updated, d.backing)
            else:
                test.discard_recording(target_key)
                if active:
                    test.keys[i] = None
                    test.refresh()
            if "okeRepeats" in take:
                d.sections.set_repeats(take["okeRepeats"], None)
            d.info = self.active_label(i)

    # --- User controls from AudioChainsView ---

    def set_enabled(self, lane, on):
        st = self.lanes[lane]
        if on:
            if st.mode != "off":
                return
            if st.last_mode == "arrangement" and st.last_chant_id in st.arrangement_chants:
                self.select(lane, "arrangement", st.last_chant_id, bars=st.bars, speed=st.speed)
            elif st.last_mode == "library" and st.last_chant_id:
                self.select(lane, "library", st.last_chant_id, bars=st.bars, speed=st.speed)
            elif st.arrangement_default:
                self.select(lane, "arrangement", st.arrangement_default, bars=None, speed=None)
            else:
                entries = self.library_entries()
                if entries:
                    self.select(lane, "library", entries[0]["id"], bars=st.bars, speed=st.speed)
        else:
            self.select(lane, "off")

    def set_bars(self, lane, bars):
        st = self.lanes[lane]
        if bars == st.bars:
            return
        if st.mode == "off":
            st.bars = bars
            self._notify_ui(lane)
            return
        self.select(lane, st.mode, st.chant_id, bars=bars)

    def set_speed(self, lane, speed):
        st = self.lanes[lane]
        if speed == st.speed:
            return
        if st.mode == "off":
            st.speed = speed
            self._notify_ui(lane)
            return
        self.select(lane, st.mode, st.chant_id, speed=speed)

    def set_part(self, lane, part_id):
        st = self.lanes[lane]
        if st.mode != "library" or not st.chant_id:
            return
        if part_id == self.effective_part(lane):
            return
        self.select(lane, st.mode, st.chant_id, part=part_id)

    def select(self, lane, mode, chant_id=None, *, bars=_UNSET, speed=_UNSET, part=_UNSET):
        """Select a chant (or 'off') and optional bar/speed/part on a microphone lane."""
        st = self.lanes[lane]
        d = self.desk
        st.cancel.set()
        if mode == "off":
            self._disable_lane(lane)
            return
        changing_chant = (
            st.mode != "off"
            and (mode != st.mode or chant_id != st.chant_id)
        )
        entry = chant_library.entry_by_id(chant_id) if (mode == "library" and chant_id) else None
        parts = chant_library.entry_parts(entry) if entry else ()
        peers = [
            other for other in self.lanes
            if other.lane != lane and other.mode == "library" and other.chant_id == chant_id
        ] if (mode == "library" and chant_id and len(parts) > 1) else []

        if len(parts) > 1:
            part_ids = [p["id"] for p in parts]
            if part is not _UNSET and part in part_ids:
                new_part = part
            elif changing_chant or st.mode == "off" or st.part not in part_ids:
                taken = {self.effective_part(p.lane) for p in peers}
                new_part = next((pid for pid in part_ids if pid not in taken), part_ids[0])
            else:
                new_part = st.part
        else:
            new_part = None

        if peers and (changing_chant or st.mode == "off"):
            # Joining another mic's multi-singer chant inherits its Bars & Speed to stay locked in phase.
            peer = peers[0]
            new_bars = peer.bars if bars is _UNSET else bars
            new_speed = peer.speed if speed is _UNSET else speed
        else:
            new_bars = (None if changing_chant else st.bars) if bars is _UNSET else bars
            new_speed = (None if changing_chant else st.speed) if speed is _UNSET else speed

        if (
            mode == st.mode
            and chant_id == st.chant_id
            and new_bars == st.bars
            and new_speed == st.speed
            and new_part == st.part
        ):
            return

        key, current_song, is_built = self._lane_song(lane)
        if not key or not current_song:
            # No song loaded yet — store selection so it activates as soon as a song loads.
            st.mode = mode
            st.chant_id = chant_id
            st.bars = new_bars
            st.speed = new_speed
            st.part = new_part
            st.last_mode = mode
            st.last_chant_id = chant_id
            self._notify_ui(lane)
            return

        try:
            take = self._build_take(lane, mode, chant_id, new_bars, new_speed, st.base_song, new_part)
        except Exception as error:
            d.info = f"Chant unchanged · {error}"
            self._notify_ui(lane)
            return

        was_off = st.mode == "off"
        prev_song = current_song if is_built else (st.override_song or current_song)
        target_key = key if is_built else f"chant-mic-{lane + 1}"
        label = chant_id if mode == "arrangement" else (
            (chant_library.entry_by_id(chant_id) or {}).get("label", chant_id)
        )
        cancel = st.cancel = Event()
        test = d.test
        job = None

        def finish():
            nonlocal job
            if d.closed or cancel.is_set():
                return False
            if is_built and d.songs.get(key) is not current_song:
                return False
            active = test.active[lane] and (test.song_key(lane) in (key, target_key))
            full_candidate = dict(st.base_song, **take)
            if not is_built:
                full_candidate["id"] = target_key
            try:
                if active and take.get("recordedPhrases"):
                    if job is None:
                        job = test.pool.submit(rehearsal_vocal, full_candidate, cancel)
                    if not job.done() or test.pending[lane]:
                        return True
                # A queued switch later in the song is unreachable in a short
                # rehearsal loop. Replace the take there as we do when paused.
                can_splice = (
                    not was_off
                    and d.ready
                    and d.audio.call("playing")
                    and not d.sections.window_span
                    and bool(prev_song.get("recordedPhrases") or prev_song.get("splicePhrases"))
                    and bool(take.get("recordedPhrases") or take.get("splicePhrases"))
                )
                if can_splice:
                    pos = d.pane_transport(lane)[1]
                    change, end, start = splice(prev_song, take, pos)
                else:
                    change, end, start = take, 0.0, 0.0

                updated = dict(st.base_song, **change)
                if can_splice and "chantWindows" in take and start in take["chantWindows"]:
                    updated["checkBars"] = take["chantWindows"][start]
                elif "checkBars" in take:
                    updated["checkBars"] = take["checkBars"]
                if not is_built:
                    updated["id"] = target_key

                full_pcm = None
                pcm = None
                if active:
                    if job is not None:
                        pcm = job.result()
                        if can_splice:
                            full_pcm = pcm.copy()
                            old = test.dry_sources.get(target_key)
                            if old is not None and len(old) >= round(end * 48000):
                                pcm[:round(end * 48000)] = old[:round(end * 48000)]
                            pcm[round(end * 48000):round(start * 48000)] = 0
                        d.audio.test_source(lane, pcm, updated, d.backing)
                    else:
                        d.audio.test_source(lane)

                test.discard_recording(target_key)
                if active and pcm is not None:
                    test.dry_sources[target_key] = pcm

                if is_built:
                    d.songs[key] = d.builder_songs[key] = updated
                else:
                    st.override_song = updated

                st.mode = mode
                st.chant_id = chant_id
                st.bars = new_bars
                st.speed = new_speed
                st.part = new_part
                st.last_mode = mode
                st.last_chant_id = chant_id
                st.active_take = take
                st.spliced = bool(can_splice)
                st._full_pcm = full_pcm if can_splice else None
                st._full_take = take if can_splice else None

                if "okeRepeats" in take:
                    handoff = updated["checkBars"][0] if (can_splice and updated.get("checkBars")) else None
                    d.sections.set_repeats(take["okeRepeats"], handoff)
                if active and not is_built:
                    test.keys[lane] = (target_key, id(d.backing))
                    test.pending[lane] = False
                bar_str = (
                    " · Full" if new_bars == "full"
                    else (f" · {chant_library.format_bars(new_bars)} bars" if new_bars else "")
                )
                spd_str = f" · {chant_library.format_speed(new_speed)}" if new_speed is not None else ""
                d.info = (
                    f"{MIC_NAMES[lane]}: {label}{bar_str}{spd_str} enters at {start:.1f}s"
                    if can_splice else f"{MIC_NAMES[lane]}: {label}{bar_str}{spd_str}"
                )
                self._notify_ui(lane)
            except Exception as error:
                d.info = f"Chant unchanged · {error}"
                self._notify_ui(lane)
            return False

        if finish():
            d.info = f"Preparing {label}"
            GLib.timeout_add(40, finish)

    def _disable_lane(self, lane):
        st = self.lanes[lane]
        d = self.desk
        st.cancel.set()
        st.spliced = False
        st._full_pcm = None
        st._full_take = None
        st.mode = "off"
        st.chant_id = None
        st.bars = None
        st.speed = None
        st.part = None
        st.active_take = None
        vkey = f"chant-mic-{lane + 1}"
        if st.override_song is not None:
            st.override_song = None
            d.test.discard_recording(vkey)
            if d.test.active[lane]:
                d.test.keys[lane] = None
                d.test.refresh()
        elif st.song_key and st.base_song is not None and st.song_key in d.builder_songs:
            key = st.song_key
            if st.arrangement_chants:
                # Bypassing an .oke chant mic clears its chant sheet & test vocal until re-enabled.
                cleared = dict(st.base_song, rows={"lead": []}, recordedPhrases=[], splicePhrases=[])
                d.songs[key] = d.builder_songs[key] = cleared
            else:
                d.songs[key] = d.builder_songs[key] = st.base_song
            d.test.discard_recording(key)
            if d.test.active[lane]:
                d.test.keys[lane] = None
                d.test.refresh()
        d.info = f"{MIC_NAMES[lane]} chant off"
        self._notify_ui(lane)
