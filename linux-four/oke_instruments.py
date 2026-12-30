"""`.oke` per-song instrument track declarations, grouping, and Option-B XY Pad assignments.

Supports declarative instrument lines alongside singer tracks in `.oke`:

    instrument bass
      world = acid_303
      intensity = 80%

    instrument keys = piano + other
      xy = 0.33, 1.00
      intensity = 70%

    // Or combine all non-drum instruments on one shared XY pad:
    instrument melodic = all
      world = trance_supersaw
      intensity = 65%

And timed inline cues under `at bar N` / `at "words"`:

    backing.xy = 0.67, 1.00
    backing.world = dx7_fm
    backing.intensity = 85%
    backing.bass.world = acid_303
    backing.keys.xy = 0.33, 1.00
    backing.keys.intensity = 70%
    backing.keys.mute = on
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import re

from stem_wavetable import resolve_direct_preset, resolve_world

ALL_STEM_TOKENS = {"all", "melodic", "instruments", "backing"}


@dataclass(frozen=True)
class InstrumentGroupSpec:
    id: str
    label: str
    stems: tuple[str, ...]  # empty or ("all",) means all non-drum stems
    x: float = 0.0
    y: float = 0.0
    intensity: float = 0.0
    muted: bool = False
    gain: float = 1.0

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "label": self.label,
            "stems": list(self.stems),
            "x": round(float(self.x), 4),
            "y": round(float(self.y), 4),
            "intensity": round(float(self.intensity), 4),
            "muted": bool(self.muted),
            "gain": round(float(self.gain), 4),
        }


def _norm_id(name: str) -> str:
    return "_".join(str(name).strip().casefold().replace("-", "_").split())


def parse_xy(value: str) -> tuple[float, float]:
    """Parse `(0.33, 1.00)` or `0.33, 1.00` or `33%, 100%` into `(x, y)` in `[0, 1]`."""
    raw = value.strip()
    if raw.startswith("(") and raw.endswith(")"):
        raw = raw[1:-1].strip()
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) != 2:
        raise ValueError("expected XY pair like 0.33, 1.00 or (67%, 100%)")
    out = []
    for p in parts:
        pct = p.endswith("%")
        num = float(p[:-1].strip() if pct else p)
        if pct:
            num /= 100.0
        if not math.isfinite(num) or not (0.0 <= num <= 1.0):
            raise ValueError("XY coordinates must be between 0.0 and 1.0 (or 0% and 100%)")
        out.append(num)
    return out[0], out[1]


def parse_intensity(value: str) -> float:
    raw = value.strip().casefold()
    if raw == "off":
        return 0.0
    if raw == "on":
        return 1.0
    pct = raw.endswith("%")
    num = float(raw[:-1].strip() if pct else raw)
    if pct:
        num /= 100.0
    if not math.isfinite(num) or not (0.0 <= num <= 1.0):
        raise ValueError("intensity must be 0% to 100% (or 0.0 to 1.0)")
    return num


def parse_gain(value: str) -> float:
    raw = value.strip()
    if raw.endswith("%"):
        num = float(raw[:-1].strip()) / 100.0
    elif raw.casefold().endswith("db"):
        db = float(raw[:-2].strip())
        num = 10.0 ** (db / 20.0)
    else:
        num = float(raw)
    if not math.isfinite(num) or not (0.0 <= num <= 2.0):
        raise ValueError("gain must be 0% to 200% (or -inf..+6 dB)")
    return num


def parse_stem_expr(expr: str) -> tuple[str, ...]:
    """Parse `piano + other` or `all` into normalized stem ids."""
    tokens = [t.strip() for t in expr.split("+")]
    stems = []
    for tok in tokens:
        if len(tok) >= 2 and tok[0] == '"' and tok[-1] == '"':
            tok = tok[1:-1].strip()
        norm = _norm_id(tok)
        if not norm:
            raise ValueError(f"Invalid stem expression {expr!r}")
        if norm in ALL_STEM_TOKENS:
            return ("all",)
        if norm not in stems:
            stems.append(norm)
    return tuple(stems)


def extract_instrument_blocks(lines: list[str]) -> list[InstrumentGroupSpec]:
    """Extract top-level `instrument <name> [= stem1 + stem2]` blocks from `.oke` lines in-place.

    Clears consumed lines (matching `chant_list` in `oke.py`) so the rest of the `.oke`
    parser stays 100% backward compatible.
    """
    specs: list[InstrumentGroupSpec] = []
    seen_ids: set[str] = set()
    i = 0
    n = len(lines)
    while i < n:
        raw = lines[i]
        m = re.fullmatch(
            r'instrument\s+(?:"([^"]+)"|([\w-]+))(?:\s*=\s*(.+?))?\s*(?://.*)?',
            raw,
        )
        if not m:
            i += 1
            continue

        label = (m.group(1) or m.group(2) or "").strip()
        gid = _norm_id(label)
        if not gid or gid in seen_ids:
            raise ValueError(f"Line {i+1}: Duplicate or empty instrument line {label!r}")
        seen_ids.add(gid)

        stem_expr = m.group(3)
        stems = parse_stem_expr(stem_expr) if stem_expr else (("all",) if gid in ALL_STEM_TOKENS else (gid,))
        x, y, intensity, muted, gain = 0.0, 0.0, 0.0, False, 1.0
        has_explicit_intensity = False

        lines[i] = ""
        i += 1
        while i < n:
            sub = lines[i]
            stripped = sub.strip()
            if not stripped or stripped.startswith("//"):
                i += 1
                continue
            if not sub.startswith("  "):
                break
            kv = re.fullmatch(r"\s*([\w.]+)\s*=\s*(.+?)\s*(?://.*)?", sub)
            if not kv:
                raise ValueError(f"Line {i+1}: Expected `key = value` inside instrument {label!r}")
            k, v = kv.group(1).strip().casefold(), kv.group(2).strip()
            if k == "world":
                w = resolve_world(v)
                x, y = float(w["x"]), float(w["y"])
                if not has_explicit_intensity and w["id"] != "neutral":
                    intensity = 1.0
            elif k == "xy":
                x, y = parse_xy(v)
                if not has_explicit_intensity and (x > 1e-4 or y > 1e-4):
                    intensity = 1.0
            elif k == "intensity":
                intensity = parse_intensity(v)
                has_explicit_intensity = True
            elif k == "mute":
                if v.casefold() not in ("on", "off"):
                    raise ValueError(f"Line {i+1}: mute must be on or off")
                muted = v.casefold() == "on"
            elif k in ("volume", "gain"):
                gain = parse_gain(v)
            elif k == "stems":
                stems = parse_stem_expr(v)
            elif k == "pad":
                pass  # Named pad palette (default StudioWorlds)
            else:
                raise ValueError(f"Line {i+1}: Unknown instrument property {k!r}")
            lines[i] = ""
            i += 1

        specs.append(InstrumentGroupSpec(
            id=gid, label=label, stems=stems, x=x, y=y, intensity=intensity, muted=muted, gain=gain
        ))
    return specs


def parse_backing_xy_assignment(key: str, value: str) -> dict | None:
    """Parse timed `.oke` assignments like `backing.world = dx7_fm` or `backing.bass.xy = 0.67, 0`."""
    if not key.startswith("backing."):
        return None
    parts = key.split(".")
    if len(parts) == 2:
        grp, prop = "all", parts[1]
    elif len(parts) == 3:
        grp, prop = _norm_id(parts[1]), parts[2]
    else:
        return None

    if prop == "preset":
        p = resolve_direct_preset(value)
        return {f"backing.preset.{grp}": p["id"]}
    if prop == "world":
        w = resolve_world(value)
        res = {f"backing.xy.{grp}": (float(w["x"]), float(w["y"]))}
        if w["id"] == "neutral":
            res[f"backing.intensity.{grp}"] = 0.0
        return res
    if prop == "xy":
        return {f"backing.xy.{grp}": parse_xy(value)}
    if prop == "intensity":
        return {f"backing.intensity.{grp}": parse_intensity(value)}
    if prop == "gain":
        return {f"backing.gain.{grp}": parse_gain(value)}
    if prop == "mute" and len(parts) == 3:
        v = value.strip().casefold()
        if v not in ("on", "off"):
            raise ValueError("expected on or off")
        return {f"backing.group_mute.{grp}": (v == "on")}
    return None
