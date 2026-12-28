"""Pure-Python Studio Merge drum kits, 15 parametric knobs, and curated Drum Moods.

Kept free of GTK/numpy imports so `.oke` parsing and CLI tools work cleanly
without a display server.
"""
from __future__ import annotations

DRUM_KITS = (
    (0, "707", "TR-707"),
    (1, "909", "TR-909"),
    (2, "808", "TR-808"),
)

DRUM_GROUPS = (
    ("kick",  "KICK"),
    ("snare", "SNARE"),
    ("hat",   "HATS"),
    ("bus",   "BUS"),
)


def _fmt_pct(v: float) -> str:
    return f"{v:.0f}%"


def _fmt_off_pct(v: float) -> str:
    return "Off" if v < 1 else f"{v:.0f}%"


def _fmt_dry_pct(v: float) -> str:
    return "Dry" if v < 1 else f"{v:.0f}%"


def _fmt_st(v: float) -> str:
    iv = round(v)
    return "0 st" if iv == 0 else f"{iv:+d} st"


# Parameter indices match native StudioDrums::set(control, value):
#   0: enabled, 1: kit, 2..16: 15 parametric voice & bus knobs.
# Tuple fields: (param_id, key, group, label, lo, hi, neutral, unit, engine_scale, formatter)
DRUM_KNOBS = (
    # Kick (4: standard TR-909)
    (2,  "drums.kick",         "kick",  "Level",      0, 150,  85, "%",  0.01, _fmt_pct),
    (7,  "drums.kick.tune",    "kick",  "Tune",      -7,   7,   0, "st", 1.0,  _fmt_st),
    (8,  "drums.kick.decay",   "kick",  "Decay",      0, 100,  50, "%",  0.01, _fmt_pct),
    (9,  "drums.kick.attack",  "kick",  "Attack",     0, 100,  50, "%",  0.01, _fmt_pct),
    # Snare (4: standard TR-808/909)
    (3,  "drums.snare",        "snare", "Level",      0, 150,  68, "%",  0.01, _fmt_pct),
    (10, "drums.snare.tune",   "snare", "Tune",      -7,   7,   0, "st", 1.0,  _fmt_st),
    (11, "drums.snare.snappy", "snare", "Snappy",     0, 100,  65, "%",  0.01, _fmt_pct),
    (12, "drums.snare.decay",  "snare", "Decay",      0, 100,  45, "%",  0.01, _fmt_pct),
    # Hats (4: standard TR-808/909 CH/OH with real choke)
    (13, "drums.hat",          "hat",   "Level",      0, 150,   0, "%",  0.01, _fmt_off_pct),
    (14, "drums.hat.tone",     "hat",   "Tone",       0, 100,  50, "%",  0.01, _fmt_pct),
    (15, "drums.hat.decay",    "hat",   "Decay",      0, 100,  40, "%",  0.01, _fmt_pct),
    (16, "drums.hat.metal",    "hat",   "Metal",      0, 100,  55, "%",  0.01, _fmt_pct),
    # Bus / Studio Merge (3)
    (4,  "drums.orig",         "bus",   "Orig >150",  0, 100,  90, "%",  0.01, _fmt_dry_pct),
    (5,  "drums.gate",         "bus",   "Gate",       0, 100,  25, "%",  0.01, _fmt_off_pct),
    (6,  "drums.glue",         "bus",   "Glue",       0, 100,  30, "%",  0.01, _fmt_off_pct),
)

DRUM_KNOB_BY_KEY = {row[1]: row for row in DRUM_KNOBS}

DRUM_DEFAULTS = {
    "enabled": False,
    "kit": 0,
    **{key: float(neutral) for _, key, _, _, _, _, neutral, *_ in DRUM_KNOBS},
}

_NEUTRAL_VOICE = {key: float(neutral) for _, key, _, _, _, _, neutral, *_ in DRUM_KNOBS}


def _mood(slug: str, label: str, desc: str, kit: int, **overrides: float) -> tuple:
    vals = {**_NEUTRAL_VOICE, **{k: float(v) for k, v in overrides.items()}}
    return (slug, label, desc, int(kit), vals)


# Curated Studio Merge drum moods: each shapes Kick, Snare, Hats, and Bus together.
DRUM_MOODS = (
    _mood(
        "studio", "Studio",
        "Balanced Studio Merge — tight 707 kick/snare with 90% original air",
        0,
        **{
            "drums.kick": 85, "drums.kick.tune": 0, "drums.kick.decay": 50, "drums.kick.attack": 50,
            "drums.snare": 68, "drums.snare.tune": 0, "drums.snare.snappy": 65, "drums.snare.decay": 45,
            "drums.hat": 0, "drums.hat.tone": 50, "drums.hat.decay": 40, "drums.hat.metal": 55,
            "drums.orig": 90, "drums.gate": 25, "drums.glue": 30,
        },
    ),
    _mood(
        "dark-80s", "80s Dark",
        "Sweet Dreams / Blue Monday — dry 707 punch, low snare + gated 80s room",
        0,
        **{
            "drums.kick": 100, "drums.kick.tune": -1, "drums.kick.decay": 42, "drums.kick.attack": 65,
            "drums.snare": 85, "drums.snare.tune": -2, "drums.snare.snappy": 72, "drums.snare.decay": 62,
            "drums.hat": 0, "drums.hat.tone": 45, "drums.hat.decay": 35, "drums.hat.metal": 60,
            "drums.orig": 85, "drums.gate": 60, "drums.glue": 40,
        },
    ),
    _mood(
        "club-909", "Club 909",
        "Four-on-the-floor TR-909 knock + snappy attack + pumping glue",
        1,
        **{
            "drums.kick": 115, "drums.kick.tune": 1, "drums.kick.decay": 52, "drums.kick.attack": 80,
            "drums.snare": 90, "drums.snare.tune": 1, "drums.snare.snappy": 80, "drums.snare.decay": 45,
            "drums.hat": 0, "drums.hat.tone": 72, "drums.hat.decay": 42, "drums.hat.metal": 65,
            "drums.orig": 90, "drums.gate": 20, "drums.glue": 55,
        },
    ),
    _mood(
        "hiphop-808", "808 Boom",
        "Stronger / Doin' It Right — deep long TR-808 sub + crisp high snare",
        2,
        **{
            "drums.kick": 120, "drums.kick.tune": -2, "drums.kick.decay": 85, "drums.kick.attack": 30,
            "drums.snare": 80, "drums.snare.tune": 2, "drums.snare.snappy": 85, "drums.snare.decay": 30,
            "drums.hat": 0, "drums.hat.tone": 65, "drums.hat.decay": 28, "drums.hat.metal": 75,
            "drums.orig": 80, "drums.gate": 10, "drums.glue": 45,
        },
    ),
    _mood(
        "stark", "Stark Machine",
        "Minimal stark karaoke drum machine — drops original bed (0%), brings in crisp 707 hats",
        0,
        **{
            "drums.kick": 105, "drums.kick.tune": 0, "drums.kick.decay": 35, "drums.kick.attack": 62,
            "drums.snare": 90, "drums.snare.tune": 0, "drums.snare.snappy": 70, "drums.snare.decay": 28,
            "drums.hat": 70, "drums.hat.tone": 48, "drums.hat.decay": 32, "drums.hat.metal": 60,
            "drums.orig": 0, "drums.gate": 15, "drums.glue": 25,
        },
    ),
    _mood(
        "arena", "Arena Gate",
        "Big finale lift — TR-909 + deep gated snare wash + heavy bus glue",
        1,
        **{
            "drums.kick": 110, "drums.kick.tune": 0, "drums.kick.decay": 68, "drums.kick.attack": 70,
            "drums.snare": 105, "drums.snare.tune": -2, "drums.snare.snappy": 78, "drums.snare.decay": 75,
            "drums.hat": 25, "drums.hat.tone": 78, "drums.hat.decay": 58, "drums.hat.metal": 50,
            "drums.orig": 95, "drums.gate": 85, "drums.glue": 70,
        },
    ),
)

DRUM_MOOD_BY_SLUG = {m[0]: m for m in DRUM_MOODS}
DRUM_MOOD_ALIASES = {
    **{m[0]: m[0] for m in DRUM_MOODS},
    "default": "studio",
    "balanced": "studio",
    "80s": "dark-80s",
    "80s-dark": "dark-80s",
    "dark": "dark-80s",
    "909": "club-909",
    "club": "club-909",
    "909-club": "club-909",
    "808": "hiphop-808",
    "808-boom": "hiphop-808",
    "hiphop": "hiphop-808",
    "boom": "hiphop-808",
    "stark-machine": "stark",
    "machine": "stark",
    "dry-machine": "stark",
    "arena-gate": "arena",
    "gated": "arena",
    "big": "arena",
}


def drum_mood_values(name: str) -> dict[str, object]:
    """Return the canonical Studio Drums control map for a named mood (or alias)."""
    slug = DRUM_MOOD_ALIASES.get(name.strip().lower())
    if slug is None:
        valid = ", ".join(m[0] for m in DRUM_MOODS)
        raise ValueError(f"unknown drum mood {name!r}; expected one of: {valid}")
    _, _, _, kit, vals = DRUM_MOOD_BY_SLUG[slug]
    return {"drums.enabled": True, "drums.kit": kit, **vals}
