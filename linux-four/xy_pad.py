"""Cairo-drawn GTK3 2D XY Transform Pad & Pop-Out Full-Screen Synth Lab Window.

Supports five selectable per-stem synth modes (live A/B testable on every song):
  - `direct` : Full 16-parameter real-time synth rack (Cutoff, Resonance, Sweep, Drive,
               FM Depth, FM Ratio, Supersaw, 303 Odd, Sub, Pluck, Pad Blur, Breathing,
               Delay, Reverb, Attack, Width) + inflection-point presets!
  - `tone`   : Zero-quaver phase-coherent Dark↔Bright (X) / Smooth↔Bite+FM (Y), center neutral
  - `timbre` : 16-band Bark spectral-envelope A→B target transfer (built-in synths + real songs)
  - `midi`   : Pure 24-voice polyphonic Juno Saw↔Clean DX7 FM driven by song MIDI
  - `worlds` : Creative 8-world partial morph grid (smooth per-sample ramps)

`SynthLabWindow` pops out a full-screen multi-stem workbench featuring:
  - All 16 live synth parameter sliders + big XY pad per stem
  - Inflection-point presets (e.g. Acid Sweet vs Acid Scream, DX7 Warm EP vs Bell Edge vs Metallic)
  - Per-stem `🔗 Link` toggles for simultaneous slider/pad/preset changes across stems
  - `Scene A ↔ Scene B` snapshot morph crossfader interpolating ALL 16 parameters simultaneously
"""
from __future__ import annotations

import math

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk

from stem_wavetable import (
    CURATED_PRESETS,
    DIRECT_PARAM_DEFAULTS,
    DIRECT_PARAM_SPECS,
    DIRECT_PRESETS,
    DIRECT_PRESET_BY_ID,
    NUM_DIRECT_PARAMS,
    SEAMS_CORRIDORS,
    SEAMS_CORRIDOR_BY_IDX,
    SYNTH_MODES,
    SYNTH_MODE_BY_ID,
    TIMBRE_TARGETS,
    TIMBRE_TARGET_BY_IDX,
    XY_WORLDS,
    all_direct_presets,
    nearest_world,
    normalize_direct_params,
    save_user_preset,
    seam_curve_at,
)

# Whole-band simultaneous inflection + extreme style presets (driving all 24 real DSP params!)
BAND_DIRECT_PRESETS: tuple[dict, ...] = (
    dict(id="all_original",  label="All Original",     roles={"_default": "original"}),
    dict(id="vocoder_saw",   label="Vocoder Supersaw", roles={"_default": "vocoder_supersaw"}),
    dict(id="hyperpop_rave", label="Hyperpop Rave",    roles={"bass": "daft_talk",   "guitar": "hyperpop_fold", "piano": "rave_5th_gate", "other": "rave_5th_gate", "_default": "rave_5th_gate"}),
    dict(id="trance_rave",   label="Trance + 303",     roles={"bass": "acid_scream", "guitar": "trance_saw",    "piano": "razor_pluck",   "other": "trance_saw",    "_default": "trance_saw"}),
    dict(id="club_drop",     label="Club Drop",        roles={"bass": "acid_sweet",  "guitar": "razor_pluck",   "piano": "dx7_edge",      "other": "trance_saw",    "_default": "trance_saw"}),
    dict(id="analog_80s",    label="80s Juno Band",    roles={"bass": "acid_sweet",  "guitar": "juno_84",       "piano": "juno_84",       "other": "juno_84",       "_default": "juno_84"}),
    dict(id="vhs_dub",       label="VHS Dub Space",    roles={"bass": "dub_delay",   "guitar": "vhs_melted",    "piano": "vhs_melted",    "other": "dub_delay",     "_default": "vhs_melted"}),
    dict(id="cath_pump",     label="Cathedral Pump",   roles={"bass": "dub_delay",   "guitar": "cath_breath",   "piano": "cath_breath",   "other": "cath_breath",   "_default": "cath_breath"}),
)


def _hex_rgb(code: str) -> tuple[float, float, float]:
    h = code.lstrip("#")
    return int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0


def mode_status_label(group_label: str, state: dict) -> str:
    """Short human-readable header for a stem XY card."""
    mode = str(state.get("mode", "tone"))
    x = float(state.get("x", 0.5))
    y = float(state.get("y", 0.5))
    inten = float(state.get("intensity", 0.0))
    if inten <= 0.01:
        return f"{group_label} · Original"
    if mode == "direct":
        pl = state.get("preset_label")
        return f"{group_label} · {pl}" if pl else f"{group_label} · Custom Rack"
    if mode == "seams":
        c = SEAMS_CORRIDOR_BY_IDX.get(int(state.get("timbre", 0)), SEAMS_CORRIDORS[0])
        return f"{group_label} · Seams: {c['label']}"
    if mode == "tone":
        x_tag = "Dark" if x < 0.35 else ("Bright" if x > 0.65 else "Balanced")
        y_tag = "Pad" if y < 0.35 else ("Bite" if y > 0.65 else "Clean")
        return f"{group_label} · {x_tag} {y_tag}"
    if mode == "timbre":
        t = TIMBRE_TARGET_BY_IDX.get(int(state.get("timbre", 0)), TIMBRE_TARGETS[0])
        return f"{group_label} → {t['label']}"
    if mode == "midi":
        char = "Juno Saw" if y < 0.35 else ("DX7 FM" if y > 0.65 else "Saw+FM")
        return f"{group_label} · MIDI {char}"
    nw = nearest_world(x, y)
    return f"{group_label} · {nw['label']}"


class XYTransformPad(Gtk.DrawingArea):
    """Mode-aware draggable 2D XY morph pad with clear physical axes and glowing puck."""

    def __init__(
        self,
        *,
        width: int = 164,
        height: int = 92,
        x: float = 0.5,
        y: float = 0.5,
        intensity: float = 0.0,
        mode: str = "tone",
        timbre_label: str = "",
        corridor: int = 0,
        obp_profile: dict | None = None,
        on_change=None,
    ):
        super().__init__()
        self.set_size_request(width, height)
        self._x = max(0.0, min(1.0, float(x)))
        self._y = max(0.0, min(1.0, float(y)))
        self._intensity = max(0.0, min(1.0, float(intensity)))
        self._mode = mode if mode in SYNTH_MODE_BY_ID else "tone"
        self._timbre_label = str(timbre_label or "")
        self._corridor = max(0, min(4, int(corridor)))
        self._obp_profile = dict(obp_profile) if obp_profile else None
        self._seam_lock = False
        self._locked_lean = 0.0
        self._dragging = False
        self._on_change = on_change
        self._pad = 12.0

        self.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
        )
        self.connect("draw", self._on_draw)
        self.connect("button-press-event", self._on_press)
        self.connect("button-release-event", self._on_release)
        self.connect("motion-notify-event", self._on_motion)

    @property
    def xy(self) -> tuple[float, float]:
        return self._x, self._y

    @property
    def intensity(self) -> float:
        return self._intensity

    @property
    def mode(self) -> str:
        return self._mode

    def set_mode(self, mode: str, timbre_label: str = ""):
        self._mode = mode if mode in SYNTH_MODE_BY_ID else "tone"
        self._timbre_label = str(timbre_label or "")
        self.queue_draw()

    def set_seam_lock(self, locked: bool):
        self._seam_lock = bool(locked)
        if self._seam_lock:
            s = seam_curve_at(self._corridor, self._x, self._obp_profile)
            self._locked_lean = (self._y - s) / max(0.08, (1.0 - s) if self._y >= s else s)
        self.queue_draw()

    def set_state(
        self,
        x: float,
        y: float,
        intensity: float | None = None,
        *,
        mode: str | None = None,
        timbre_label: str | None = None,
        corridor: int | None = None,
        obp_profile: dict | None = None,
        emit: bool = False,
    ):
        self._x = max(0.0, min(1.0, float(x)))
        self._y = max(0.0, min(1.0, float(y)))
        if intensity is not None:
            self._intensity = max(0.0, min(1.0, float(intensity)))
        if mode is not None and mode in SYNTH_MODE_BY_ID:
            self._mode = mode
        if timbre_label is not None:
            self._timbre_label = str(timbre_label)
        if corridor is not None:
            self._corridor = max(0, min(4, int(corridor)))
        if obp_profile is not None:
            self._obp_profile = dict(obp_profile)
        self.queue_draw()
        if emit and self._on_change is not None:
            self._on_change(self._x, self._y, self._intensity)

    def _xy_from_event(self, ex: float, ey: float) -> tuple[float, float]:
        alloc = self.get_allocation()
        w = max(1.0, alloc.width - 2.0 * self._pad)
        h = max(1.0, alloc.height - 2.0 * self._pad)
        nx = max(0.0, min(1.0, (ex - self._pad) / w))
        ny = max(0.0, min(1.0, 1.0 - (ey - self._pad) / h))
        if self._mode == "seams" and self._seam_lock:
            s = seam_curve_at(self._corridor, nx, self._obp_profile)
            lean = max(-1.0, min(1.0, self._locked_lean))
            ny = max(0.0, min(1.0, s + lean * ((1.0 - s) if lean >= 0.0 else s)))
        return nx, ny

    def _wake_intensity(self, nx: float, ny: float) -> float:
        if self._mode == "worlds":
            if self._intensity <= 0.01 and (nx > 0.06 or ny > 0.06):
                return 0.85
            if nx <= 0.05 and ny <= 0.05:
                return 0.0
            return self._intensity
        if self._mode == "tone":
            dist = math.hypot(nx - 0.5, ny - 0.5)
            if self._intensity <= 0.01 and dist > 0.06:
                return 0.85
            if dist <= 0.045:
                return 0.0
            return self._intensity
        return self._intensity if self._intensity > 0.01 else (0.94 if self._mode in ("midi", "direct", "seams") else 0.85)

    def _on_press(self, _widget, event):
        if event.button != 1:
            return False
        if event.type == Gdk.EventType._2BUTTON_PRESS:
            if self._mode == "seams":
                sy = seam_curve_at(self._corridor, self._x, self._obp_profile)
                self._locked_lean = 0.0
                self.set_state(self._x, sy, max(0.92, self._intensity), emit=True)
                return True
            rx, ry = (0.0, 0.0) if self._mode == "worlds" else (0.5, 0.5)
            self.set_state(rx, ry, 0.0, emit=True)
            return True
        self._dragging = True
        nx, ny = self._xy_from_event(event.x, event.y)
        self.set_state(nx, ny, self._wake_intensity(nx, ny), emit=True)
        return True

    def _on_motion(self, _widget, event):
        if not self._dragging:
            return False
        nx, ny = self._xy_from_event(event.x, event.y)
        self.set_state(nx, ny, self._wake_intensity(nx, ny), emit=True)
        return True

    def _on_release(self, _widget, _event):
        self._dragging = False
        return True

    def _on_draw(self, _widget, cr):
        alloc = self.get_allocation()
        W, H = float(alloc.width), float(alloc.height)
        pad = self._pad
        iw, ih = max(1.0, W - 2.0 * pad), max(1.0, H - 2.0 * pad)
        large = W >= 210.0

        r = 6.0
        cr.new_sub_path()
        cr.arc(W - r, r, r, -math.pi / 2, 0)
        cr.arc(W - r, H - r, r, 0, math.pi / 2)
        cr.arc(r, H - r, r, math.pi / 2, math.pi)
        cr.arc(r, r, r, math.pi, 3 * math.pi / 2)
        cr.close_path()
        cr.set_source_rgb(0.08, 0.10, 0.14)
        cr.fill_preserve()
        cr.set_source_rgba(0.32, 0.39, 0.52, 0.55)
        cr.set_line_width(1.0)
        cr.stroke()

        puck_x = pad + self._x * iw
        puck_y = pad + (1.0 - self._y) * ih

        if self._mode == "seams":
            # Codex-inspired Seams Pad: dark rust extreme top / slate seam / cool teal organic bottom!
            import cairo
            grad = cairo.LinearGradient(0.0, pad, 0.0, H - pad)
            grad.add_color_stop_rgba(0.0, 0.28, 0.16, 0.14, 0.92)
            grad.add_color_stop_rgba(0.5, 0.06, 0.09, 0.10, 0.95)
            grad.add_color_stop_rgba(1.0, 0.07, 0.19, 0.24, 0.92)
            cr.set_source(grad)
            cr.rectangle(pad * 0.5, pad * 0.5, W - pad, H - pad)
            cr.fill()

            def _seam_y(u):
                return seam_curve_at(self._corridor, u, self._obp_profile)

            def _amount(mid, lean):
                return mid + lean * ((1.0 - mid) if lean > 0.0 else mid)

            # Vertical station guide lines (4 style stations along the corridor)
            cr.set_source_rgba(0.82, 0.98, 0.94, 0.12)
            cr.set_line_width(0.8)
            for s_idx in range(1, 4):
                sx = pad + (s_idx / 3.0) * iw
                cr.move_to(sx, pad)
                cr.line_to(sx, H - pad)
            cr.stroke()

            # Iso-lean curves above & below the seam
            for j in (-6, -3, 3, 6):
                lean = j / 10.0
                cr.set_source_rgba(1.0, 0.69, 0.56, 0.18) if j > 0 else cr.set_source_rgba(0.61, 0.88, 0.95, 0.18)
                cr.set_line_width(0.8)
                for k in range(33):
                    u = k / 32.0
                    py = pad + (1.0 - _amount(_seam_y(u), lean)) * ih
                    px = pad + u * iw
                    cr.move_to(px, py) if k == 0 else cr.line_to(px, py)
                cr.stroke()

            # Shaded perceptual contrast band around the seam
            band = 0.095
            cr.new_path()
            for k in range(33):
                u = k / 32.0
                py = pad + (1.0 - min(0.98, _seam_y(u) + band)) * ih
                px = pad + u * iw
                cr.move_to(px, py) if k == 0 else cr.line_to(px, py)
            for k in range(32, -1, -1):
                u = k / 32.0
                py = pad + (1.0 - max(0.02, _seam_y(u) - band)) * ih
                px = pad + u * iw
                cr.line_to(px, py)
            cr.close_path()
            cr.set_source_rgba(0.78, 0.98, 0.53, 0.14)
            cr.fill()

            # Glowing lime-green perceptual seam curve!
            for lw, al in ((4.5, 0.22), (1.9, 0.95)):
                cr.set_source_rgba(0.78, 0.98, 0.53, al)
                cr.set_line_width(lw)
                for k in range(49):
                    u = k / 48.0
                    py = pad + (1.0 - _seam_y(u)) * ih
                    px = pad + u * iw
                    cr.move_to(px, py) if k == 0 else cr.line_to(px, py)
                cr.stroke()

            # Vertical crosshair at puck
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.35)
            cr.set_line_width(0.9)
            cr.move_to(puck_x, pad)
            cr.line_to(puck_x, H - pad)
            cr.stroke()

            # Station labels & pole labels
            cor = SEAMS_CORRIDOR_BY_IDX.get(self._corridor, SEAMS_CORRIDORS[0])
            cr.select_font_face("Sans", 0, 0)
            cr.set_font_size(9.0 if large else 7.6)
            cr.set_source_rgba(0.86, 0.94, 0.96, 0.85)
            stations = cor["stations"]
            for s_idx, st_lbl in enumerate(stations):
                sx = pad + (s_idx / max(1, len(stations) - 1)) * iw
                txt = st_lbl if large else st_lbl[:6]
                ext = cr.text_extents(txt)
                tx = max(4.0, min(W - ext.width - 4.0, sx - ext.width * 0.5))
                cr.move_to(tx, H - 3.5)
                cr.show_text(txt)
            # Top & bottom pole hint
            top_pole = f"{cor['poles'][1]}" + (" · LOCKED" if self._seam_lock else "")
            ext_t = cr.text_extents(top_pole)
            cr.set_source_rgba(1.0, 0.78, 0.62, 0.88)
            cr.move_to(max(4.0, (W - ext_t.width) * 0.5), pad + 1.0)
            cr.show_text(top_pole)
            nr, ng, nb = (0.78, 0.98, 0.53)
        elif self._mode == "worlds":
            cr.set_source_rgba(0.35, 0.42, 0.55, 0.22)
            cr.set_line_width(0.8)
            for gx in (0.333, 0.667):
                px = pad + gx * iw
                cr.move_to(px, pad)
                cr.line_to(px, H - pad)
            cr.move_to(pad, pad + 0.5 * ih)
            cr.line_to(W - pad, pad + 0.5 * ih)
            cr.stroke()

            nw = nearest_world(self._x, self._y)
            nr, ng, nb = _hex_rgb(nw["color"])
            if self._intensity > 0.02:
                cr.set_source_rgba(nr, ng, nb, 0.22 * self._intensity)
                cr.arc(puck_x, puck_y, (24.0 if large else 18.0) + 10.0 * self._intensity, 0.0, 2.0 * math.pi)
                cr.fill()

            cr.select_font_face("Sans", 0, 0)
            cr.set_font_size(10.0 if large else 8.2)
            short_labels = {
                "neutral": "Neut", "juno_84": "Juno", "acid_303": "303", "razor_pluck": "Pluck",
                "ambient_pad": "Pad", "trance_supersaw": "Saw", "dx7_fm": "DX7", "bell_prism": "Prism",
            }
            for w in XY_WORLDS:
                wx = pad + w["x"] * iw
                wy = pad + (1.0 - w["y"]) * ih
                wr, wg, wb = _hex_rgb(w["color"])
                dist = math.hypot(self._x - w["x"], self._y - w["y"])
                active = max(0.0, 1.0 - dist * 2.2) * max(0.25, self._intensity)
                cr.set_source_rgba(wr, wg, wb, 0.45 + 0.55 * active)
                cr.arc(wx, wy, (3.2 if large else 2.5) + 1.4 * active, 0.0, 2.0 * math.pi)
                cr.fill()
                txt = w["label"] if large else short_labels.get(w["id"], w["label"][:5])
                ext = cr.text_extents(txt)
                tx = max(4.0, min(W - ext.width - 4.0, wx - ext.width * 0.5))
                ty = (wy + (13.0 if large else 10.5)) if w["y"] > 0.5 else (wy - (5.5 if large else 4.5))
                cr.set_source_rgba(0.78, 0.84, 0.94, 0.55 + 0.45 * active)
                cr.move_to(tx, ty)
                cr.show_text(txt)
        else:
            cx, cy = pad + 0.5 * iw, pad + 0.5 * ih
            cr.set_source_rgba(0.38, 0.46, 0.60, 0.28)
            cr.set_line_width(0.9)
            cr.move_to(cx, pad); cr.line_to(cx, H - pad)
            cr.move_to(pad, cy); cr.line_to(W - pad, cy)
            cr.stroke()

            if self._mode == "direct":
                nr, ng, nb = 0.98, 0.66, 0.22
                left_lbl, right_lbl, top_lbl, bot_lbl = "Cutoff Low", "Cutoff Open", "Res / Drive", "Clean"
            elif self._mode == "tone":
                nr, ng, nb = (0.38, 0.72, 0.98) if self._y <= 0.5 else (0.98, 0.68, 0.28)
                left_lbl, right_lbl, top_lbl, bot_lbl = "Dark", "Bright", "Bite / FM", "Smooth Pad"
            elif self._mode == "timbre":
                nr, ng, nb = 0.68, 0.52, 0.98
                left_lbl, right_lbl, top_lbl, bot_lbl = "Darker", "Brighter", "More Bite", "Smoother"
            else:  # midi
                nr, ng, nb = (0.25, 0.85, 0.68) if self._y >= 0.5 else (0.38, 0.65, 0.98)
                left_lbl, right_lbl, top_lbl, bot_lbl = "Cutoff Low", "Bright", "DX7 FM", "Juno Saw"

            if self._mode in ("tone", "timbre"):
                cr.set_source_rgba(0.65, 0.72, 0.84, 0.45)
                cr.arc(cx, cy, 3.0, 0.0, 2.0 * math.pi)
                cr.fill()

            if self._intensity > 0.02:
                cr.set_source_rgba(nr, ng, nb, 0.22 * self._intensity)
                cr.arc(puck_x, puck_y, (26.0 if large else 18.0) + 10.0 * self._intensity, 0.0, 2.0 * math.pi)
                cr.fill()
                if self._mode in ("tone", "timbre"):
                    cr.set_source_rgba(nr, ng, nb, 0.45 * self._intensity)
                    cr.set_line_width(1.4)
                    cr.move_to(cx, cy)
                    cr.line_to(puck_x, puck_y)
                    cr.stroke()

            cr.select_font_face("Sans", 0, 0)
            cr.set_font_size(10.0 if large else 8.2)
            cr.set_source_rgba(0.75, 0.82, 0.93, 0.78)

            def _draw_txt(txt, ax, ay):
                ext = cr.text_extents(txt)
                cr.move_to(max(4.0, min(W - ext.width - 4.0, ax)), max(10.0, min(H - 4.0, ay)))
                cr.show_text(txt)

            _draw_txt(top_lbl, cx - cr.text_extents(top_lbl).width * 0.5, pad + (4.0 if large else 2.0))
            _draw_txt(bot_lbl, cx - cr.text_extents(bot_lbl).width * 0.5, H - (6.0 if large else 4.0))
            _draw_txt(left_lbl, 6.0, cy - 3.0)
            _draw_txt(right_lbl, W - cr.text_extents(right_lbl).width - 6.0, cy - 3.0)

        cr.set_source_rgba(nr, ng, nb, 0.96)
        pr = 6.5 if large else 5.2
        cr.arc(puck_x, puck_y, pr, 0.0, 2.0 * math.pi)
        cr.fill()
        cr.set_source_rgb(0.97, 0.98, 1.0)
        cr.set_line_width(1.5 if large else 1.4)
        cr.arc(puck_x, puck_y, pr, 0.0, 2.0 * math.pi)
        cr.stroke()
        return False


class SynthLabWindow(Gtk.Window):
    """Pop-out full-screen Synth Lab with all 16 real-time DSP params, inflection presets, Link, and Scene A↔B morph."""

    def __init__(self, desk):
        super().__init__(title="Karaoke Playground 4 — Synth Lab (Full Params + Presets + Multi-Stem Morph)")
        self.desk = desk
        self.inst = desk.instruments
        self.set_default_size(1520, 920)
        self.set_name("synth_lab.window")

        self.linked_ids: set[str] = set()
        self.scene_a: dict[str, dict] | None = None
        self.scene_b: dict[str, dict] | None = None
        self._syncing = False
        self._cards: dict[str, dict] = {}
        self._rendered_sig = None
        self._motions: dict[str, dict] = {}
        self._motion_timer: int | None = None

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        root.set_border_width(10)
        self.add(root)

        # ── Top Studio Control Bar: Whole-Band Inflection Presets + Scene A↔B + Link All ──
        top_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        root.pack_start(top_bar, False, False, 0)

        band_frame = Gtk.Frame(label="Whole-Band Presets (All Stems Simultaneously)")
        band_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        band_box.set_border_width(6)
        for bp in BAND_DIRECT_PRESETS:
            btn = Gtk.Button(label=bp["label"])
            btn.set_name(f"synth_lab.band.{bp['id']}")
            btn.connect("clicked", lambda _b, spec=bp: self._apply_band_preset(spec))
            band_box.pack_start(btn, False, False, 0)
        band_frame.add(band_box)
        top_bar.pack_start(band_frame, False, False, 0)

        scene_frame = Gtk.Frame(label="Simultaneous Scene Morph (All 24 Params · A ↔ B)")
        scene_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        scene_box.set_border_width(6)
        cap_a = Gtk.Button(label="Save A")
        cap_a.set_name("synth_lab.scene.save_a")
        cap_a.connect("clicked", lambda _b: self._capture_scene("a"))
        scene_box.pack_start(cap_a, False, False, 0)

        self.scene_slider = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.0, 100.0, 1.0)
        self.scene_slider.set_size_request(160, -1)
        self.scene_slider.set_draw_value(False)
        self.scene_slider.set_value(0.0)
        self.scene_slider.set_name("synth_lab.scene.morph")
        self.scene_slider.set_tooltip_text("Sweep ALL 24 synth parameters across ALL stems simultaneously between Scene A and Scene B")
        self.scene_slider.connect("value-changed", self._on_scene_morph)
        scene_box.pack_start(self.scene_slider, True, True, 0)

        cap_b = Gtk.Button(label="Save B")
        cap_b.set_name("synth_lab.scene.save_b")
        cap_b.connect("clicked", lambda _b: self._capture_scene("b"))
        scene_box.pack_start(cap_b, False, False, 0)

        self.scene_lbl = Gtk.Label(label="Save A & B")
        scene_box.pack_start(self.scene_lbl, False, False, 4)
        scene_frame.add(scene_box)
        top_bar.pack_start(scene_frame, True, True, 0)

        link_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        link_all = Gtk.Button(label="🔗 Link All")
        link_all.set_name("synth_lab.link_all")
        link_all.set_tooltip_text("Link all stems so moving ANY knob, preset, or XY pad moves every stem together")
        link_all.connect("clicked", lambda _b: self._set_all_linked(True))
        unlink_all = Gtk.Button(label="Unlink")
        unlink_all.set_name("synth_lab.unlink_all")
        unlink_all.connect("clicked", lambda _b: self._set_all_linked(False))
        link_box.pack_start(link_all, False, False, 0)
        link_box.pack_start(unlink_all, False, False, 0)
        top_bar.pack_end(link_box, False, False, 0)

        # ── Main Scrollable Multi-Stem Grid (Each Stem: Presets + Big XY + All 16 Live Knobs!) ──
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        root.pack_start(scroll, True, True, 0)

        self.grid = Gtk.Grid()
        self.grid.set_row_spacing(10)
        self.grid.set_column_spacing(10)
        self.grid.set_column_homogeneous(True)
        scroll.add(self.grid)

        self._rebuild_cards()
        self.inst.add_listener(self._on_inst_changed)
        self.connect("destroy", self._on_destroy)
        self.connect("delete-event", self._on_delete)

    def _stop_motions(self, group_id: str | None = None):
        if group_id is None:
            self._motions.clear()
        else:
            self._motions.pop(group_id, None)
        if not self._motions and self._motion_timer is not None:
            GLib.source_remove(self._motion_timer)
            self._motion_timer = None
        self._syncing = True
        try:
            for gid, rec in self._cards.items():
                if group_id is None or gid == group_id:
                    m = self._motions.get(gid)
                    rec["cross_btn"].set_active(bool(m and m["kind"] == "cross"))
                    rec["ride_btn"].set_active(bool(m and m["kind"] == "ride"))
        finally:
            self._syncing = False

    def _toggle_motion(self, group_id: str, kind: str, active: bool):
        tgs = self._targets_for(group_id)
        if not active:
            for tg in tgs:
                self._stop_motions(tg)
            return
        for tg in tgs:
            st = self.inst.get_group_state(tg)
            if st.get("mode") != "seams":
                self.inst.set_group_mode(tg, "seams")
                st = self.inst.get_group_state(tg)
            cor = int(st.get("timbre", 0))
            rec = self._cards.get(tg)
            prof = rec["grp"].get("obp_profile") if rec else None
            sy = seam_curve_at(cor, st["x"], prof)
            lean = (st["y"] - sy) / max(0.08, (1.0 - sy) if st["y"] >= sy else sy)
            phase = math.asin(max(-1.0, min(1.0, 2.0 * st["x"] - 1.0 if kind == "ride" else lean)))
            self._motions[tg] = dict(kind=kind, phase=phase, base_lean=max(-0.85, min(0.85, lean)))
            if rec:
                self._syncing = True
                try:
                    rec["cross_btn"].set_active(kind == "cross")
                    rec["ride_btn"].set_active(kind == "ride")
                finally:
                    self._syncing = False
        if self._motion_timer is None:
            self._motion_timer = GLib.timeout_add(33, self._tick_motions)

    def _tick_motions(self) -> bool:
        if not self._motions:
            self._motion_timer = None
            return False
        updates: dict[str, dict] = {}
        for gid, mot in list(self._motions.items()):
            rec = self._cards.get(gid)
            if rec is None:
                self._motions.pop(gid, None)
                continue
            st = self.inst.get_group_state(gid)
            if st.get("mode") != "seams":
                self._motions.pop(gid, None)
                continue
            cor = int(st.get("timbre", 0))
            prof = rec["grp"].get("obp_profile")
            dt = 0.033
            period = 14.0 if mot["kind"] == "ride" else 9.0
            mot["phase"] += dt * 2.0 * math.pi / period
            v = math.sin(mot["phase"])
            if mot["kind"] == "ride":
                nx = 0.5 + 0.46 * v
                sy = seam_curve_at(cor, nx, prof)
                bl = mot["base_lean"]
                ny = max(0.04, min(0.96, sy + bl * ((1.0 - sy) if bl >= 0.0 else sy)))
            else:
                nx = float(st["x"])
                sy = seam_curve_at(cor, nx, prof)
                lean = 0.85 * v
                ny = max(0.04, min(0.96, sy + lean * ((1.0 - sy) if lean >= 0.0 else sy)))
            updates[gid] = dict(mode="seams", x=nx, y=ny, intensity=max(0.92, float(st.get("intensity", 0.92))))
        if updates:
            self.inst.apply_bulk_states(updates)
        if not self._motions:
            self._motion_timer = None
            return False
        return True

    def _on_delete(self, _w, _ev):
        self._stop_motions()
        self.hide()
        return True

    def _on_destroy(self, *_):
        self._stop_motions()
        self.inst.remove_listener(self._on_inst_changed)

    def _active_synth_groups(self) -> list[dict]:
        return [g for g in self.inst.active_groups() if g.get("has_obp") or g.get("has_midi")]

    def _snapshot_all(self) -> dict[str, dict]:
        out = {}
        for g in self._active_synth_groups():
            st = dict(self.inst.get_group_state(g["id"]))
            st["params"] = normalize_direct_params(st.get("params"))
            out[g["id"]] = st
        return out

    def _capture_scene(self, which: str):
        snap = self._snapshot_all()
        if which == "a":
            self.scene_a = snap
        else:
            self.scene_b = snap
        if self.scene_a and self.scene_b:
            self.scene_lbl.set_text("A & B ready!")
        elif self.scene_a:
            self.scene_lbl.set_text("A saved")
        else:
            self.scene_lbl.set_text("B saved")

    def _on_scene_morph(self, scale):
        if not (self.scene_a and self.scene_b):
            return
        t = scale.get_value() / 100.0
        self.scene_lbl.set_text(f"{int(round((1.0 - t) * 100))}% A / {int(round(t * 100))}% B")
        updates: dict[str, dict] = {}
        for gid in set(self.scene_a) | set(self.scene_b):
            sa = self.scene_a.get(gid) or self.inst.get_group_state(gid)
            sb = self.scene_b.get(gid) or sa
            pa = normalize_direct_params(sa.get("params"))
            pb = normalize_direct_params(sb.get("params"))
            pm = [pa[k] * (1.0 - t) + pb[k] * t for k in range(NUM_DIRECT_PARAMS)]
            updates[gid] = dict(
                mode=sb.get("mode", "direct") if t >= 0.5 else sa.get("mode", "direct"),
                timbre=sb.get("timbre", 0) if t >= 0.5 else sa.get("timbre", 0),
                x=float(sa.get("x", 0.5)) * (1.0 - t) + float(sb.get("x", 0.5)) * t,
                y=float(sa.get("y", 0.5)) * (1.0 - t) + float(sb.get("y", 0.5)) * t,
                intensity=float(sa.get("intensity", 0.0)) * (1.0 - t) + float(sb.get("intensity", 0.0)) * t,
                params=pm,
            )
        self.inst.apply_bulk_states(updates)

    def _apply_band_preset(self, spec: dict):
        self._stop_motions()
        roles = spec["roles"]
        updates: dict[str, dict] = {}
        for grp in self._active_synth_groups():
            gid = grp["id"]
            pid = roles.get(gid, roles.get("_default", "original"))
            p = DIRECT_PRESET_BY_ID.get(pid)
            if p is None:
                continue
            ps = normalize_direct_params(p["params"])
            updates[gid] = dict(
                mode="direct",
                params=ps,
                intensity=float(p["intensity"]),
                preset_label=p["label"],
                x=float(ps[0]),
                y=float(max(ps[1], ps[4], ps[6], ps[16], ps[17])),
            )
        if updates:
            self.inst.apply_bulk_states(updates)

    def _set_all_linked(self, linked: bool):
        groups = self._active_synth_groups()
        self.linked_ids = {g["id"] for g in groups} if linked else set()
        self._syncing = True
        try:
            for gid, rec in self._cards.items():
                rec["link_btn"].set_active(gid in self.linked_ids)
        finally:
            self._syncing = False

    def _targets_for(self, gid: str) -> list[str]:
        if gid in self.linked_ids and len(self.linked_ids) > 1:
            return [g["id"] for g in self._active_synth_groups() if g["id"] in self.linked_ids]
        return [gid]

    def _rebuild_cards(self):
        for child in self.grid.get_children():
            child.destroy()
        self._cards.clear()
        groups = self._active_synth_groups()
        self._rendered_sig = tuple((g["id"], g["label"], g["stem_indices"], g["has_obp"], g.get("has_midi")) for g in groups)
        if not groups:
            lbl = Gtk.Label(label="Load a song with .kfm or MIDI stems to play in Synth Lab.")
            self.grid.attach(lbl, 0, 0, 1, 1)
            self.grid.show_all()
            return

        cols = 2 if len(groups) >= 2 else 1
        for idx, grp in enumerate(groups):
            gid = grp["id"]
            st_xy = self.inst.get_group_state(gid)
            params = list(st_xy.get("params") or DIRECT_PARAM_DEFAULTS)

            frame = Gtk.Frame()
            frame.set_name(f"synth_lab.card.{gid}")
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            box.set_border_width(8)
            frame.add(box)

            # Row 1: Header + Mute + Link + Mode + Timbre Target
            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            hdr = Gtk.Label(xalign=0.0)
            hdr.set_markup(f"<b>{GLib.markup_escape_text(mode_status_label(grp['label'], st_xy))}</b>")
            top.pack_start(hdr, True, True, 0)

            mute_btn = Gtk.ToggleButton(label="On")
            mute_btn.set_name(f"synth_lab.mute.{gid}")
            all_muted = all(self.inst.is_muted(self.inst.stems[i]) for i in grp["stem_indices"])
            mute_btn.set_active(not all_muted)
            mute_btn.set_label("Muted" if all_muted else "On")
            def _on_mute(b, group_id=gid):
                if self._syncing:
                    return
                self.inst.set_group_muted(group_id, not b.get_active())
            mute_btn.connect("toggled", _on_mute)
            top.pack_start(mute_btn, False, False, 0)

            link_btn = Gtk.ToggleButton(label="🔗 Link")
            link_btn.set_name(f"synth_lab.link.{gid}")
            link_btn.set_active(gid in self.linked_ids)
            link_btn.set_tooltip_text("Link this stem so moving ANY parameter, preset, or XY pad updates all linked stems")
            def _on_link(b, group_id=gid):
                if self._syncing:
                    return
                if b.get_active():
                    self.linked_ids.add(group_id)
                else:
                    self.linked_ids.discard(group_id)
            link_btn.connect("toggled", _on_link)
            top.pack_start(link_btn, False, False, 0)

            mode_combo = Gtk.ComboBoxText()
            mode_combo.set_name(f"synth_lab.mode.{gid}")
            for m in SYNTH_MODES:
                if m["id"] == "midi" and not grp.get("has_midi"):
                    continue
                mode_combo.append(m["id"], m["label"])
            mode_combo.set_active_id(st_xy.get("mode", "tone"))
            def _on_mode(cb, group_id=gid):
                if self._syncing:
                    return
                mid = cb.get_active_id()
                if mid:
                    for tg in self._targets_for(group_id):
                        self.inst.set_group_mode(tg, mid)
            mode_combo.connect("changed", _on_mode)
            top.pack_start(mode_combo, False, False, 0)

            tgt_combo = Gtk.ComboBoxText()
            tgt_combo.set_name(f"synth_lab.timbre.{gid}")
            for t in TIMBRE_TARGETS:
                tgt_combo.append(str(t["idx"]), f"→ {t['label']}")
            tgt_combo.set_active_id(str(st_xy.get("timbre", 0)))
            def _on_tgt(cb, group_id=gid):
                if self._syncing:
                    return
                tid = cb.get_active_id()
                if tid is not None:
                    for tg in self._targets_for(group_id):
                        self.inst.set_group_timbre(tg, int(tid))
            tgt_combo.connect("changed", _on_tgt)
            top.pack_start(tgt_combo, False, False, 0)

            cor_combo = Gtk.ComboBoxText()
            cor_combo.set_name(f"synth_lab.corridor.{gid}")
            for c in SEAMS_CORRIDORS:
                cor_combo.append(str(c["idx"]), f"Seam: {c['label']}")
            cor_combo.set_active_id(str(max(0, min(4, int(st_xy.get("timbre", 0))))))
            def _on_cor(cb, group_id=gid):
                if self._syncing:
                    return
                cid = cb.get_active_id()
                if cid is not None:
                    for tg in self._targets_for(group_id):
                        self.inst.set_group_corridor(tg, int(cid))
            cor_combo.connect("changed", _on_cor)
            top.pack_start(cor_combo, False, False, 0)

            freeze_btn = Gtk.ToggleButton(label="❄ Freeze")
            freeze_btn.set_name(f"synth_lab.freeze.{gid}")
            freeze_btn.set_active(params[22] >= 0.5)
            freeze_btn.set_tooltip_text("Codex SeamEcho Tail-Only Freeze: catch & circulate the current phrase indefinitely at unity!")
            def _on_freeze(b, group_id=gid):
                if self._syncing:
                    return
                for tg in self._targets_for(group_id):
                    self.inst.set_group_freeze(tg, b.get_active())
            freeze_btn.connect("toggled", _on_freeze)
            top.pack_start(freeze_btn, False, False, 0)

            save_btn = Gtk.Button(label="Save…")
            save_btn.set_name(f"synth_lab.save_preset.{gid}")
            save_btn.set_tooltip_text("Save this stem's current 24 knobs as a reusable preset")
            def _on_save_preset(_b, group_id=gid):
                dlg = Gtk.Dialog(title="Save Synth Preset", transient_for=self, modal=True)
                dlg.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Save", Gtk.ResponseType.OK)
                entry = Gtk.Entry()
                entry.set_placeholder_text("Preset name (e.g. Warm Vocoder Saw)")
                entry.set_activates_default(True)
                dlg.set_default_response(Gtk.ResponseType.OK)
                box_c = dlg.get_content_area()
                box_c.set_border_width(10)
                box_c.pack_start(Gtk.Label(label="Save current 24 parameters as a reusable preset:"), False, False, 4)
                box_c.pack_start(entry, False, False, 4)
                dlg.show_all()
                resp = dlg.run()
                name = entry.get_text().strip()
                dlg.destroy()
                if resp == Gtk.ResponseType.OK and name:
                    st_cur = self.inst.get_group_state(group_id)
                    saved = save_user_preset(name, st_cur.get("params") or DIRECT_PARAM_DEFAULTS, st_cur.get("intensity", 0.90))
                    self.inst.apply_direct_preset(group_id, saved["id"])
                    self._rebuild_cards()
            save_btn.connect("clicked", _on_save_preset)
            top.pack_start(save_btn, False, False, 0)

            box.pack_start(top, False, False, 0)

            # Row 2: Inflection-Point + Extreme Musical Style Preset Buttons (built-in + user-saved!)
            p_flow = Gtk.FlowBox()
            p_flow.set_selection_mode(Gtk.SelectionMode.NONE)
            p_flow.set_max_children_per_line(6)
            p_flow.set_row_spacing(3)
            p_flow.set_column_spacing(3)
            for p in all_direct_presets():
                pb = Gtk.Button(label=p["label"])
                pb.set_tooltip_text(p["desc"])
                pb.set_name(f"synth_lab.preset.{gid}.{p['id']}")
                def _on_dp(_b, group_id=gid, pid=p["id"]):
                    for tg in self._targets_for(group_id):
                        self._stop_motions(tg)
                        self.inst.apply_direct_preset(tg, pid)
                pb.connect("clicked", _on_dp)
                p_flow.add(pb)
            if grp.get("has_midi"):
                for pid in ("midi_juno", "midi_dx7"):
                    cp = next(x for x in CURATED_PRESETS if x["id"] == pid)
                    pb = Gtk.Button(label=cp["label"])
                    pb.set_tooltip_text(cp["desc"])
                    pb.set_name(f"synth_lab.preset.{gid}.{cp['id']}")
                    def _on_cp(_b, group_id=gid, cpid=cp["id"]):
                        for tg in self._targets_for(group_id):
                            self._stop_motions(tg)
                            self.inst.apply_group_preset(tg, cpid)
                    pb.connect("clicked", _on_cp)
                    p_flow.add(pb)
            box.pack_start(p_flow, False, False, 0)

            # Row 3: Left = Live 2D XY/Seams Pad + Seams Controls, Right = All 24 Direct Synth Sliders (6x4 grid!)
            main_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            t_lbl = TIMBRE_TARGET_BY_IDX.get(int(st_xy.get("timbre", 0)), TIMBRE_TARGETS[0])["label"]

            def _on_xy(nx, ny, ni, group_id=gid):
                if self._syncing:
                    return
                tgs = self._targets_for(group_id)
                for tg in tgs:
                    self._stop_motions(tg)
                cur_m = self.inst.get_group_state(group_id).get("mode", "tone")
                if cur_m == "direct":
                    # In Direct Params mode, XY pad acts as a live Cutoff (X) x Resonance (Y) performance macro!
                    updates = {}
                    for tg in tgs:
                        ps = normalize_direct_params(self.inst.get_group_state(tg).get("params"))
                        ps[0] = nx
                        ps[1] = ny
                        updates[tg] = dict(mode="direct", x=nx, y=ny, intensity=ni, params=ps, preset_label=None)
                    self.inst.apply_bulk_states(updates)
                elif len(tgs) > 1:
                    self.inst.apply_bulk_states({tg: dict(x=nx, y=ny, intensity=ni) for tg in tgs})
                else:
                    self.inst.set_group_xy(group_id, nx, ny, ni)

            pad_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            pad = XYTransformPad(
                width=220, height=188,
                x=st_xy["x"], y=st_xy["y"], intensity=st_xy["intensity"],
                mode=st_xy.get("mode", "tone"), timbre_label=t_lbl,
                corridor=int(st_xy.get("timbre", 0)),
                obp_profile=grp.get("obp_profile"),
                on_change=_on_xy,
            )
            pad.set_name(f"synth_lab.xy.{gid}")
            pad_col.pack_start(pad, False, False, 0)

            # Codex Seams Pad gesture strip (Lock Seam / Cross / Ride — visible in Seams Pad mode!)
            seam_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
            seam_bar.set_name(f"synth_lab.seam_bar.{gid}")
            lock_btn = Gtk.ToggleButton(label="🔒 Lock")
            lock_btn.set_name(f"synth_lab.seam_lock.{gid}")
            lock_btn.set_tooltip_text("Lock vertical lean to ride horizontally along the glowing seam curve")
            lock_btn.connect("toggled", lambda b, p_w=pad: p_w.set_seam_lock(b.get_active()))
            cross_btn = Gtk.ToggleButton(label="↔ Cross")
            cross_btn.set_name(f"synth_lab.seam_cross.{gid}")
            cross_btn.set_tooltip_text("Auto-sweep smoothly back and forth across the seam")
            cross_btn.connect("toggled", lambda b, group_id=gid: None if self._syncing else self._toggle_motion(group_id, "cross", b.get_active()))
            ride_btn = Gtk.ToggleButton(label="〰 Ride")
            ride_btn.set_name(f"synth_lab.seam_ride.{gid}")
            ride_btn.set_tooltip_text("Auto-glide horizontally along the glowing seam corridor")
            ride_btn.connect("toggled", lambda b, group_id=gid: None if self._syncing else self._toggle_motion(group_id, "ride", b.get_active()))
            seam_bar.pack_start(lock_btn, True, True, 0)
            seam_bar.pack_start(cross_btn, True, True, 0)
            seam_bar.pack_start(ride_btn, True, True, 0)
            pad_col.pack_start(seam_bar, False, False, 0)
            main_row.pack_start(pad_col, False, False, 0)

            # 6x4 Direct Parameter Rack (all 24 anti-garbage + extreme musical DSP knobs!)
            pgrid = Gtk.Grid()
            pgrid.set_row_spacing(3)
            pgrid.set_column_spacing(6)
            pgrid.set_column_homogeneous(True)
            param_scales: list[Gtk.Scale] = []
            for spec in DIRECT_PARAM_SPECS:
                pidx = spec["idx"]
                cell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
                plbl = Gtk.Label(label=spec["label"], xalign=0.0)
                plbl.get_style_context().add_class("knob-cap")
                cell.pack_start(plbl, False, False, 0)

                sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.0, 100.0, 1.0)
                sc.set_draw_value(False)
                sc.set_size_request(64, -1)
                sc.set_value(params[pidx] * 100.0)
                sc.set_name(f"synth_lab.param.{gid}.{spec['id']}")
                sc.set_tooltip_text(spec["tip"])

                def _on_param(scale_w, group_id=gid, k=pidx):
                    if self._syncing:
                        return
                    val = scale_w.get_value() / 100.0
                    tgs = self._targets_for(group_id)
                    if len(tgs) > 1:
                        updates = {}
                        for tg in tgs:
                            st_t = self.inst.get_group_state(tg)
                            ps = normalize_direct_params(st_t.get("params"))
                            ps[k] = val
                            updates[tg] = dict(
                                mode="direct", params=ps,
                                intensity=max(0.92, float(st_t.get("intensity", 0.0))) if float(st_t.get("intensity", 0.0)) < 0.05 else float(st_t.get("intensity", 0.92)),
                                preset_label=None,
                            )
                        self.inst.apply_bulk_states(updates)
                    else:
                        self.inst.set_group_param(group_id, k, val)

                sc.connect("value-changed", _on_param)
                cell.pack_start(sc, False, False, 0)
                pgrid.attach(cell, pidx % 6, pidx // 6, 1, 1)
                param_scales.append(sc)
            main_row.pack_start(pgrid, True, True, 0)
            box.pack_start(main_row, True, True, 0)

            # Row 4: Wet/Morph Amount + Output Level
            sliders = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            sliders.pack_start(Gtk.Label(label="Mix:"), False, False, 0)
            int_sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.0, 100.0, 1.0)
            int_sc.set_value(st_xy["intensity"] * 100.0)
            int_sc.set_value_pos(Gtk.PositionType.RIGHT)
            int_sc.set_name(f"synth_lab.intensity.{gid}")
            def _on_int(sc, group_id=gid):
                if self._syncing:
                    return
                val = sc.get_value() / 100.0
                tgs = self._targets_for(group_id)
                if len(tgs) > 1:
                    self.inst.apply_bulk_states({tg: dict(intensity=val) for tg in tgs})
                else:
                    self.inst.set_group_intensity(group_id, val)
            int_sc.connect("value-changed", _on_int)
            sliders.pack_start(int_sc, True, True, 0)

            sliders.pack_start(Gtk.Label(label="Level:"), False, False, 0)
            gain_sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.0, 150.0, 1.0)
            gain_sc.set_size_request(110, -1)
            gain_sc.set_value(st_xy.get("gain", 1.0) * 100.0)
            gain_sc.set_draw_value(False)
            gain_sc.set_name(f"synth_lab.gain.{gid}")
            def _on_gain(sc, group_id=gid):
                if self._syncing:
                    return
                self.inst.set_group_gain(group_id, sc.get_value() / 100.0)
            gain_sc.connect("value-changed", _on_gain)
            sliders.pack_start(gain_sc, False, False, 0)
            box.pack_start(sliders, False, False, 0)

            self.grid.attach(frame, idx % cols, idx // cols, 1, 1)
            self._cards[gid] = dict(
                grp=grp, hdr=hdr, mute_btn=mute_btn, link_btn=link_btn,
                mode_combo=mode_combo, tgt_combo=tgt_combo, cor_combo=cor_combo,
                freeze_btn=freeze_btn, seam_bar=seam_bar, lock_btn=lock_btn,
                cross_btn=cross_btn, ride_btn=ride_btn, pad=pad,
                param_scales=param_scales, int_sc=int_sc, gain_sc=gain_sc,
            )

        self.grid.show_all()
        self._sync_visibility()

    def _sync_visibility(self):
        for gid, rec in self._cards.items():
            st = self.inst.get_group_state(gid)
            m = st.get("mode", "tone")
            rec["tgt_combo"].set_visible(m == "timbre")
            rec["cor_combo"].set_visible(m == "seams")
            rec["seam_bar"].set_visible(m == "seams")

    def _on_inst_changed(self):
        groups = self._active_synth_groups()
        sig = tuple((g["id"], g["label"], g["stem_indices"], g["has_obp"], g.get("has_midi")) for g in groups)
        self._syncing = True
        try:
            if sig != self._rendered_sig:
                self._rebuild_cards()
                return
            for gid, rec in self._cards.items():
                grp = rec["grp"]
                st = self.inst.get_group_state(gid)
                mode = st.get("mode", "tone")
                t_idx = int(st.get("timbre", 0))
                t_lbl = TIMBRE_TARGET_BY_IDX.get(t_idx, TIMBRE_TARGETS[0])["label"]
                params = normalize_direct_params(st.get("params"))
                rec["hdr"].set_markup(f"<b>{GLib.markup_escape_text(mode_status_label(grp['label'], st))}</b>")
                all_muted = all(self.inst.is_muted(self.inst.stems[i]) for i in grp["stem_indices"])
                rec["mute_btn"].set_active(not all_muted)
                rec["mute_btn"].set_label("Muted" if all_muted else "On")
                if rec["mode_combo"].get_active_id() != mode:
                    rec["mode_combo"].set_active_id(mode)
                if rec["tgt_combo"].get_active_id() != str(t_idx):
                    rec["tgt_combo"].set_active_id(str(t_idx))
                if rec["cor_combo"].get_active_id() != str(max(0, min(4, t_idx))):
                    rec["cor_combo"].set_active_id(str(max(0, min(4, t_idx))))
                rec["tgt_combo"].set_visible(mode == "timbre")
                rec["cor_combo"].set_visible(mode == "seams")
                rec["seam_bar"].set_visible(mode == "seams")
                rec["freeze_btn"].set_active(params[22] >= 0.5)
                rec["pad"].set_state(
                    st["x"], st["y"], st["intensity"],
                    mode=mode, timbre_label=t_lbl, corridor=t_idx, emit=False,
                )
                for k, sc in enumerate(rec["param_scales"]):
                    if abs(sc.get_value() - params[k] * 100.0) > 0.5:
                        sc.set_value(params[k] * 100.0)
                rec["int_sc"].set_value(st["intensity"] * 100.0)
                rec["gain_sc"].set_value(st.get("gain", 1.0) * 100.0)
        finally:
            self._syncing = False
