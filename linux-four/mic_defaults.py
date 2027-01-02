"""System-configured calibrated defaults for per-mic dynamics and output ceiling."""
import json
import math
import os
from pathlib import Path

from performance_controls import COMP, DYNAMICS, GAIN

REPO_DEFAULTS = Path(__file__).with_name("mic-defaults.json")

_COMP_BOUNDS = {key: (lo, hi, default) for key, _, lo, hi, default in COMP}
_DYN_BOUNDS = {key: (lo, hi, default) for key, _, lo, hi, default, _ in DYNAMICS}


def _num(value, lo, hi, fallback):
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return max(lo, min(hi, float(value)))
    return float(fallback)


def _read_json(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def defaults_paths(state_path=None):
    """Return ordered (base, override) config paths for calibrated mic defaults."""
    override = os.environ.get("KARAOKE_MIC_DEFAULTS")
    if override:
        user_path = Path(override)
    elif state_path is not None:
        user_path = Path(state_path).parent / "mic-defaults.json"
    else:
        user_path = Path.home() / ".config/karaoke-playground-four/mic-defaults.json"
    return REPO_DEFAULTS, user_path


def load_mic_defaults(state_path=None):
    """Load calibrated defaults from repo mic-defaults.json overlaid with user JSON."""
    base_path, user_path = defaults_paths(state_path)
    merged = {}
    comp = {}
    for path in (base_path, user_path):
        raw = _read_json(path)
        for key, value in raw.items():
            if key == "compressor" and isinstance(value, dict):
                comp.update(value)
            else:
                merged[key] = value
    gains = merged.get("gain_db")
    gains = gains if isinstance(gains, list) and len(gains) == 4 else [0] * 4
    # One gate for every mic, or a list of four: a line input hears the room far quieter than a preamp does.
    gates = merged.get("gate_db")
    gates = gates if isinstance(gates, list) and len(gates) == 4 else [gates] * 4
    result = {
        "gain_db": [_num(value, *GAIN, 0) for value in gains],
        "ceiling_db": _num(merged.get("ceiling_db"), -24, -1, -1),
        "master_volume": _num(merged.get("master_volume"), 0, 100, 100),
        "gate_db": [_num(value, *_DYN_BOUNDS["gate_db"]) for value in gates],
        "limiter_db": _num(merged.get("limiter_db"), *_DYN_BOUNDS["limiter_db"]),
        "compressor": {
            "enabled": comp.get("enabled", True) is not False,
            **{
                key: _num(comp.get(key), lo, hi, default)
                for key, (lo, hi, default) in _COMP_BOUNDS.items()
            },
        },
    }
    return result
