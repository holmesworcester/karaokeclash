"""Build the interactive Tailscale A/B + Full 28-Knob Live GPU Studio Console for Option B.

Reads all rendered `result.json` files under `/mnt/storage/holmes-karaoke/tracks/whole-song-wavetable/`
and writes `/mnt/storage/holmes-karaoke/tracks/whole-song-wavetable/index.html`.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from synth_engine import SynthKnobs, get_showcase_presets

OUT_ROOT = Path("/mnt/storage/holmes-karaoke/tracks/whole-song-wavetable")

CLIP_ORDER = [
    "we-found-love-intro",
    "we-found-love-build-drop",
    "sweet-dreams-intro",
    "let-us-dance-dx7",
    "no-scrubs-pluck",
]

PRESET_META = [
    ("orig", "Original", "Unprocessed backing minus drums (reference)", "#94a3b8"),
    ("neutral", "Neutral Resynth", "Exact MQ tonal + residual identity (transparent)", "#38bdf8"),
    ("tonal_only", "Pure Tonal Wavetable", "ONLY tracked sinusoidal partials (0% residual!)", "#22c55e"),
    ("residual_only", "Residual Only", "Exact x - tonal_neutral (transients, reverb air)", "#a855f7"),
    ("dx7_fm", "DX7 FM", "3.5:1 attack-enveloped phase mod directly on partials", "#f59e0b"),
    ("acid_303", "Acid 303", "Odd-harmonic squelch + causal 4-pole resonant ladder", "#ef4444"),
    ("trance_supersaw", "Trance Supersaw", "7-voice stereo unison + shimmer + kick sidechain", "#ec4899"),
    ("juno_84", "Juno-84", "Hollow square morph + sub-octave + 3-voice chorus", "#6366f1"),
    ("razor_pluck", "Razor Pluck", "Onset-locked staccato gate + crisp FM bite + delay", "#14b8a6"),
    ("ambient_pad", "Ambient Pad", "Partial-trajectory smear + 5-voice unison + 3.2s hall", "#8b5cf6"),
]


def build_page() -> Path:
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    clips: list[dict] = []
    for cid in CLIP_ORDER:
        rp = OUT_ROOT / cid / "result.json"
        if rp.exists():
            clips.append(json.loads(rp.read_text()))
    for rp in sorted(OUT_ROOT.glob("*/result.json")):
        cid = rp.parent.name
        if cid not in CLIP_ORDER:
            clips.append(json.loads(rp.read_text()))

    default_knobs = SynthKnobs().to_dict()
    recipes = {"neutral": default_knobs}
    for p in get_showcase_presets():
        recipes[p.name] = p.to_dict()

    data_json = json.dumps(
        {
            "clips": clips,
            "variants": PRESET_META,
            "default_knobs": default_knobs,
            "recipes": recipes,
        },
        indent=2,
    )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Option B — Whole-Song Wavetable 28-Knob Live Studio</title>
<style>
  :root {{
    --bg: #090d14;
    --panel: #121926;
    --panel-hi: #1a2334;
    --rack: #0d131f;
    --border: #243149;
    --text: #e6edf7;
    --muted: #8fa1bf;
    --accent: #38bdf8;
    --green: #22c55e;
    --amber: #f59e0b;
    --pink: #ec4899;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg); color: var(--text); line-height: 1.42;
  }}
  .wrap {{ max-width: 1280px; margin: 0 auto; padding: 22px 18px 72px; }}
  header {{
    display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-end;
    gap: 12px; border-bottom: 1px solid var(--border); padding-bottom: 14px; margin-bottom: 18px;
  }}
  h1 {{ margin: 0; font-size: 1.5rem; letter-spacing: -0.02em; }}
  .subtitle {{ color: var(--muted); font-size: 0.9rem; margin-top: 4px; max-width: 820px; }}
  .badge {{
    display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: 0.76rem;
    font-weight: 600; background: #17253d; color: var(--accent); border: 1px solid #28416b;
  }}
  .badge.ok {{ background: #112b1f; color: #4ade80; border-color: #1f5c3a; }}
  .badge.warn {{ background: #33220d; color: #fbbf24; border-color: #6b4512; }}
  .tabs {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 16px; }}
  .tab {{
    background: var(--panel); border: 1px solid var(--border); color: var(--text);
    padding: 8px 13px; border-radius: 10px; cursor: pointer; text-align: left;
    transition: all 0.14s ease; min-width: 180px;
  }}
  .tab:hover {{ border-color: #46608a; background: var(--panel-hi); }}
  .tab.active {{ border-color: var(--accent); background: #14253d; box-shadow: 0 0 0 1px var(--accent); }}
  .tab .t-title {{ font-weight: 600; font-size: 0.9rem; display: block; }}
  .tab .t-meta {{ font-size: 0.75rem; color: var(--muted); }}
  .card {{
    background: var(--panel); border: 1px solid var(--border); border-radius: 14px;
    padding: 18px; margin-bottom: 18px;
  }}
  .card h2 {{ margin: 0 0 10px; font-size: 1.08rem; display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }}
  .metrics-bar {{ display: flex; flex-wrap: wrap; gap: 9px; margin-bottom: 14px; }}
  .stat {{
    background: #0d131f; border: 1px solid var(--border); border-radius: 10px;
    padding: 7px 11px; min-width: 112px;
  }}
  .stat .k {{ font-size: 0.7rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }}
  .stat .v {{ font-size: 1rem; font-weight: 700; margin-top: 2px; }}
  .transport {{
    display: flex; flex-wrap: wrap; align-items: center; gap: 10px;
    background: #0c111b; border: 1px solid var(--border); border-radius: 12px; padding: 11px 13px;
    margin-bottom: 12px;
  }}
  button.primary {{
    background: var(--accent); color: #05101c; border: none; border-radius: 8px;
    padding: 8px 16px; font-weight: 700; cursor: pointer; font-size: 0.88rem; min-width: 96px;
  }}
  button.primary:hover {{ filter: brightness(1.09); }}
  button.render-btn {{
    background: linear-gradient(135deg, #22c55e, #06b6d4); color: #041317; border: none; border-radius: 8px;
    padding: 8px 15px; font-weight: 800; cursor: pointer; font-size: 0.86rem;
  }}
  button.render-btn:disabled {{ opacity: 0.55; cursor: wait; }}
  button.ghost {{
    background: var(--panel-hi); color: var(--text); border: 1px solid var(--border);
    border-radius: 8px; padding: 7px 12px; cursor: pointer; font-size: 0.82rem; font-weight: 600;
  }}
  button.ghost:hover {{ border-color: #4f6b99; }}
  button.ghost.active {{ border-color: var(--accent); color: var(--accent); background: #14253d; }}
  .seek-wrap {{ flex: 1; min-width: 180px; display: flex; align-items: center; gap: 9px; }}
  input[type=range] {{ accent-color: var(--accent); cursor: pointer; }}
  .seek-wrap input[type=range] {{ flex: 1; }}
  .time-lbl {{ font-variant-numeric: tabular-nums; font-size: 0.82rem; color: var(--muted); min-width: 84px; text-align: right; }}

  /* A/B Variant Grid */
  .grid-variants {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(215px, 1fr)); gap: 9px; }}
  .vbtn {{
    background: #0f1624; border: 1px solid var(--border); border-radius: 10px;
    padding: 10px 12px; cursor: pointer; text-align: left; color: var(--text);
    transition: all 0.12s ease;
  }}
  .vbtn:hover {{ border-color: #4b6591; background: #162033; }}
  .vbtn.active {{ border-color: var(--vcolor, var(--accent)); background: #16263d; box-shadow: 0 0 0 1px var(--vcolor, var(--accent)); }}
  .vbtn .v-head {{ display: flex; justify-content: space-between; align-items: center; gap: 6px; }}
  .vbtn .v-name {{ font-weight: 700; font-size: 0.89rem; }}
  .vbtn .v-key {{ font-size: 0.69rem; color: var(--muted); background: #1c273b; padding: 1px 6px; border-radius: 5px; }}
  .vbtn .v-desc {{ font-size: 0.74rem; color: var(--muted); margin-top: 4px; }}
  .vbtn .v-stats {{ font-size: 0.71rem; color: #7dd3fc; margin-top: 5px; font-variant-numeric: tabular-nums; }}
  .dot {{ width: 8px; height: 8px; border-radius: 50%; display: inline-block; margin-right: 6px; }}

  /* Full 28-Knob Studio Console */
  .preset-bar {{ display: flex; flex-wrap: wrap; gap: 7px; margin-bottom: 10px; align-items: center; }}
  .preset-btn {{
    background: #101829; color: var(--text); border: 1px solid var(--border);
    border-radius: 9px; padding: 7px 12px; cursor: pointer; font-size: 0.82rem; font-weight: 700;
    transition: all 0.12s ease;
  }}
  .preset-btn:hover {{ border-color: #5a7bb0; background: #18253d; }}
  .preset-btn.active {{ border-color: var(--pcolor, var(--accent)); background: #182a45; box-shadow: 0 0 0 1px var(--pcolor, var(--accent)); }}

  .recipe-strip {{
    background: #0b111c; border: 1px solid #263857; border-radius: 10px; padding: 10px 12px;
    margin-bottom: 14px;
  }}
  .recipe-head {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 6px; }}
  .recipe-title {{ font-size: 0.78rem; font-weight: 700; color: var(--accent); text-transform: uppercase; letter-spacing: 0.04em; }}
  .recipe-desc {{ font-size: 0.8rem; color: var(--muted); }}
  .recipe-pills {{ display: flex; flex-wrap: wrap; gap: 6px; }}
  .rpill {{
    background: #15253d; border: 1px solid #2c5282; color: #bae6fd; border-radius: 999px;
    padding: 3px 10px; font-size: 0.75rem; font-weight: 600; cursor: pointer;
    font-variant-numeric: tabular-nums;
  }}
  .rpill:hover {{ background: #1d3557; border-color: var(--accent); }}
  .rpill.neutral-pill {{ background: #11261c; border-color: #1f5c3a; color: #86efac; cursor: default; }}

  .racks-grid {{
    display: grid; grid-template-columns: repeat(auto-fill, minmax(360px, 1fr)); gap: 12px;
  }}
  .rack {{
    background: var(--rack); border: 1px solid var(--border); border-radius: 12px; padding: 13px 14px;
  }}
  .rack h3 {{
    margin: 0 0 10px; font-size: 0.82rem; color: var(--accent); text-transform: uppercase;
    letter-spacing: 0.05em; display: flex; justify-content: space-between; align-items: center;
    border-bottom: 1px solid #1c273c; padding-bottom: 6px;
  }}
  .rack h3 span.r-tag {{ font-size: 0.7rem; color: var(--muted); font-weight: 500; text-transform: none; }}
  .knob-row {{
    padding: 5px 7px; border-radius: 7px; margin-bottom: 5px;
    border: 1px solid transparent; transition: all 0.14s ease;
  }}
  .knob-row.modified {{
    background: rgba(56, 189, 248, 0.09); border-color: rgba(56, 189, 248, 0.42);
  }}
  .knob-row.flash {{
    box-shadow: 0 0 0 2px #fbbf24; background: rgba(251, 191, 36, 0.14);
  }}
  .knob-top {{
    display: flex; justify-content: space-between; align-items: center; font-size: 0.79rem; margin-bottom: 3px;
  }}
  .knob-label {{ color: #c7d5ec; font-weight: 600; display: flex; align-items: center; gap: 5px; }}
  .knob-row.modified .knob-label {{ color: #ffffff; }}
  .knob-dot {{ width: 6px; height: 6px; border-radius: 50%; background: var(--amber); display: none; }}
  .knob-row.modified .knob-dot {{ display: inline-block; }}
  .knob-val {{ color: var(--muted); font-variant-numeric: tabular-nums; font-size: 0.77rem; font-weight: 700; }}
  .knob-row.modified .knob-val {{ color: #7dd3fc; }}
  .knob-row input[type=range] {{ width: 100%; height: 6px; }}
  .seg-group {{ display: flex; gap: 5px; margin-top: 3px; }}
  .seg-btn {{
    flex: 1; background: #141d2e; color: var(--muted); border: 1px solid var(--border);
    border-radius: 6px; padding: 4px 0; font-size: 0.76rem; font-weight: 700; cursor: pointer;
  }}
  .seg-btn.active {{ background: #183254; color: #7dd3fc; border-color: var(--accent); }}
  .chk-row {{ display: flex; align-items: center; justify-content: space-between; font-size: 0.8rem; padding: 6px 7px; border-radius: 7px; border: 1px solid transparent; }}
  .chk-row.modified {{ background: rgba(56, 189, 248, 0.09); border-color: rgba(56, 189, 248, 0.42); }}

  .mix-strip {{
    display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr)); gap: 10px;
    background: #0c121e; border: 1px solid #243552; border-radius: 10px; padding: 10px 12px; margin-top: 12px;
  }}
  .toggle-inline {{ display: inline-flex; align-items: center; gap: 6px; font-size: 0.8rem; color: #c7d5ec; cursor: pointer; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.83rem; }}
  th, td {{ padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; }}
  th {{ color: var(--muted); font-weight: 600; font-size: 0.74rem; text-transform: uppercase; }}
  td.num {{ font-variant-numeric: tabular-nums; }}
  .hint {{ font-size: 0.77rem; color: var(--muted); margin-top: 7px; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>Option B — Whole-Song Wavetable 28-Knob Live Studio</h1>
      <div class="subtitle">
        Zero MIDI transcription. Multi-pass McAulay-Quatieri stereo sinusoidal partial wavetable + exact residual (<code>s + r == x</code>).
        Audition the pre-rendered worlds below, or open the <b>Full Live GPU Synth Console</b> to inspect &amp; tweak every single knob that builds them!
      </div>
    </div>
    <div style="display:flex;gap:8px;flex-wrap:wrap;">
      <span class="badge ok" id="clipCountBadge">Loading...</span>
      <span class="badge" id="apiHealthBadge">Checking Live GPU API...</span>
    </div>
  </header>

  <div class="tabs" id="clipTabs"></div>

  <!-- SECTION 1: FULL 28-KNOB LIVE GPU STUDIO CONSOLE -->
  <div class="card" style="border-color:#2a4269;">
    <h2>
      Live 28-Knob Partial Synth Studio (On-Demand Radeon 8060S GPU Render)
      <span class="badge" id="studioStatus">Ready — select a recipe or move any knob</span>
    </h2>
    <div class="subtitle" style="margin-bottom:11px;">
      Click any <b>Demo Recipe</b> button to snap all 28 knobs to the exact settings that produced that demo (every active knob lights up in cyan with a recipe breakdown!).
      Move any slider to re-render the exact partial-level synth on GPU and hot-swap it at the <b>exact same playhead</b> while Drums &amp; Vocals stay locked in sync.
    </div>

    <div class="transport">
      <button class="primary" id="stPlayBtn">&#9654; Play Studio</button>
      <button class="ghost" id="stStopBtn">&#9632; Stop</button>
      <button class="render-btn" id="stRenderBtn">&#9889; Render Exact Synth</button>
      <button class="ghost active" id="stFastLoopBtn" title="Render an 8-second loop around the playhead (~0.5s on GPU!) for instant knob tweaking">8s Fast Loop: ON</button>
      <label class="toggle-inline">
        <input type="checkbox" id="stAutoRender" checked /> Auto-Render (450ms)
      </label>
      <div class="seek-wrap">
        <input type="range" id="stSeek" min="0" max="100" step="0.05" value="0" />
        <span class="time-lbl" id="stTime">0:00 / 0:00</span>
      </div>
    </div>

    <div class="preset-bar" id="recipeButtons"></div>

    <div class="recipe-strip">
      <div class="recipe-head">
        <span class="recipe-title" id="recipeTitle">Active Recipe from Neutral</span>
        <span class="recipe-desc" id="recipeDesc">Default neutral identity (0 knobs changed)</span>
      </div>
      <div class="recipe-pills" id="recipePills"></div>
    </div>

    <div class="racks-grid" id="racksContainer"></div>

    <div class="mix-strip">
      <div class="knob-row" style="margin:0;">
        <div class="knob-top"><span class="knob-label">Synth Melodic Bus (Instant)</span><span class="knob-val" id="mv_synth">100%</span></div>
        <input type="range" id="m_synth" min="0" max="1.4" step="0.02" value="1.0" />
      </div>
      <div class="knob-row" style="margin:0;">
        <div class="knob-top"><span class="knob-label">Original Drums (Instant)</span><span class="knob-val" id="mv_drums">100%</span></div>
        <input type="range" id="m_drums" min="0" max="1.4" step="0.02" value="1.0" />
      </div>
      <div class="knob-row" style="margin:0;">
        <div class="knob-top"><span class="knob-label">Original Vocals (Instant)</span><span class="knob-val" id="mv_vox">100%</span></div>
        <input type="range" id="m_vox" min="0" max="1.5" step="0.02" value="1.0" />
      </div>
      <div class="knob-row" style="margin:0;">
        <div class="knob-top"><span class="knob-label">Master Output (Instant)</span><span class="knob-val" id="mv_master">90%</span></div>
        <input type="range" id="m_master" min="0" max="1.2" step="0.02" value="0.9" />
      </div>
    </div>
    <div class="hint">
      Tip: Double-click any knob row to reset just that knob to its Neutral default. Toggle <b>8s Fast Loop</b> off to render the entire clip (28–36s) on GPU!
    </div>
  </div>

  <!-- SECTION 2: INSTANT PRE-RENDERED A/B DECK -->
  <div class="card">
    <h2 id="clipHeading">Pre-Rendered A/B Reference Deck</h2>
    <div class="metrics-bar" id="clipMetrics"></div>

    <div class="transport">
      <button class="primary" id="abPlayBtn">&#9654; Play A/B</button>
      <button class="ghost active" id="modeFullBtn" title="Full Mix (+ Original Drums & Vocals) [M]">Full Mix (+ Drums/Vocals)</button>
      <button class="ghost" id="modeMelBtn" title="Synths / Melodic Only [M]">Synths Only</button>
      <button class="ghost active" id="abLoopBtn">Loop: ON</button>
      <div class="seek-wrap">
        <input type="range" id="abSeek" min="0" max="100" step="0.05" value="0" />
        <span class="time-lbl" id="abTime">0:00 / 0:00</span>
      </div>
      <label style="font-size:0.8rem;color:var(--muted);display:flex;align-items:center;gap:6px;">
        Vol <input type="range" id="abVol" min="0" max="1.2" step="0.02" value="0.9" style="width:70px;" />
      </label>
    </div>

    <div class="grid-variants" id="variantGrid"></div>
    <div class="hint">
      Shortcuts: <b>Space</b> Play/Pause A/B &middot; <b>1–9, 0</b> instant same-playhead A/B switch &middot; <b>M</b> toggle Full Mix vs Synths Only.
    </div>
  </div>

  <!-- SECTION 3: METRICS TABLE -->
  <div class="card">
    <h2>Benchmark Metrics Summary</h2>
    <div style="overflow-x:auto;">
      <table>
        <thead>
          <tr>
            <th>Clip</th>
            <th>Window</th>
            <th>Tonal Capture</th>
            <th>Residual</th>
            <th>Neutral SNR</th>
            <th>Measured BPM</th>
            <th>Onsets/s</th>
            <th>Analysis</th>
            <th>6 Presets</th>
          </tr>
        </thead>
        <tbody id="summaryRows"></tbody>
      </table>
    </div>
  </div>
</div>

<script>
const DATA = {data_json};
const API_BASE = "api";

const fmtTime = s => {{
  if (!isFinite(s) || s < 0) s = 0;
  const m = Math.floor(s / 60);
  const sec = Math.floor(s % 60);
  return `${{m}}:${{sec < 10 ? "0" : ""}}${{sec}}`;
}};

// ==================== 28-KNOB SCHEMA ====================
const RACKS = [
  {{
    id: "fm", title: "1. DX7 FM Core", tag: "Phase modulation per partial",
    knobs: [
      {{ key: "fm_index", label: "FM Base Depth", type: "range", min: 0, max: 3.5, step: 0.05, fmt: v => v.toFixed(2) }},
      {{ key: "fm_env_index", label: "FM Attack Bite (Onset Env)", type: "range", min: 0, max: 4.0, step: 0.05, fmt: v => v.toFixed(2) }},
      {{ key: "fm_ratio", label: "FM Mod/Carrier Ratio", type: "range", min: 0.5, max: 7.0, step: 0.25, fmt: v => `${{v.toFixed(2)}}:1`, activeIf: s => (s.fm_index > 0 || s.fm_env_index > 0) }},
    ]
  }},
  {{
    id: "unison", title: "2. Supersaw Unison & Pitch", tag: "Stereo detuned oscillator voices",
    knobs: [
      {{ key: "unison_voices", label: "Unison Voices", type: "seg", options: [1, 3, 5, 7], fmt: v => `${{v}}v` }},
      {{ key: "unison_detune_cents", label: "Detune Spread", type: "range", min: 0, max: 40, step: 0.5, fmt: v => `${{v.toFixed(1)}} ¢` }},
      {{ key: "unison_spread", label: "Stereo Pan Spread", type: "range", min: 0, max: 1.0, step: 0.02, fmt: v => `${{Math.round(v*100)}}%` }},
      {{ key: "unison_min_hz", label: "Mono Bass Cutoff", type: "range", min: 50, max: 400, step: 5, fmt: v => `${{Math.round(v)}} Hz`, activeIf: s => s.unison_voices > 1 }},
      {{ key: "pitch_shift_semi", label: "Pitch Transpose", type: "range", min: -12, max: 12, step: 1, fmt: v => `${{v > 0 ? "+" : ""}}${{v}} st` }},
    ]
  }},
  {{
    id: "harm", title: "3. Harmonics & Tone Morph", tag: "Phase-locked overtone shaping",
    knobs: [
      {{ key: "harm_odd_mix", label: "Odd Harmonics (3rd + 5th Square)", type: "range", min: 0, max: 1.0, step: 0.02, fmt: v => `${{Math.round(v*100)}}%` }},
      {{ key: "harm_even_mix", label: "Even Warmth (2nd Harmonic)", type: "range", min: 0, max: 1.0, step: 0.02, fmt: v => `${{Math.round(v*100)}}%` }},
      {{ key: "sub_octave_mix", label: "Sub-Octave (0.5x < 230 Hz)", type: "range", min: 0, max: 0.9, step: 0.02, fmt: v => `${{Math.round(v*100)}}%` }},
      {{ key: "shimmer_octave_mix", label: "Shimmer Octave (2x Upper)", type: "range", min: 0, max: 0.85, step: 0.02, fmt: v => `${{Math.round(v*100)}}%` }},
      {{ key: "spectral_tilt_db", label: "Spectral Brightness Tilt", type: "range", min: -12, max: 12, step: 0.5, fmt: v => `${{v > 0 ? "+" : ""}}${{v.toFixed(1)}} dB` }},
    ]
  }},
  {{
    id: "env", title: "4. Partial Envelopes & Residual", tag: "Pluck gate vs pad smear",
    knobs: [
      {{ key: "env_pluck", label: "Staccato Pluck Gate", type: "range", min: 0, max: 1.0, step: 0.02, fmt: v => `${{Math.round(v*100)}}%` }},
      {{ key: "env_pluck_tau_ms", label: "Pluck Decay Time", type: "range", min: 30, max: 300, step: 5, fmt: v => `${{Math.round(v)}} ms`, activeIf: s => s.env_pluck > 0.001 }},
      {{ key: "env_smear", label: "Pad Trajectory Smear", type: "range", min: 0, max: 1.0, step: 0.02, fmt: v => `${{Math.round(v*100)}}%` }},
      {{ key: "env_smear_atk_ms", label: "Pad Attack Time", type: "range", min: 20, max: 300, step: 5, fmt: v => `${{Math.round(v)}} ms`, activeIf: s => s.env_smear > 0.001 }},
      {{ key: "env_smear_rel_ms", label: "Pad Release Time", type: "range", min: 80, max: 900, step: 10, fmt: v => `${{Math.round(v)}} ms`, activeIf: s => s.env_smear > 0.001 }},
      {{ key: "residual_mix", label: "Residual Blend (Transients/Air)", type: "range", min: 0, max: 1.3, step: 0.02, fmt: v => `${{Math.round(v*100)}}%` }},
      {{ key: "residual_attack_only", label: "Residual Attack Transients Only", type: "bool", fmt: v => v ? "ON" : "OFF" }},
    ]
  }},
  {{
    id: "filter", title: "5. Causal 4-Pole Ladder & Drive", tag: "Zero pre-ringing resonant filter",
    knobs: [
      {{ key: "lp_hz", label: "Ladder LP Cutoff", type: "log", min: 150, max: 22000, fmt: v => v >= 20000 ? "OFF (22k)" : `${{Math.round(v)}} Hz` }},
      {{ key: "lp_res", label: "Ladder Resonance (k)", type: "range", min: 0, max: 3.25, step: 0.05, fmt: v => v.toFixed(2) }},
      {{ key: "lp_env_oct", label: "Filter Onset Envelope", type: "range", min: -2.0, max: 3.5, step: 0.05, fmt: v => `${{v > 0 ? "+" : ""}}${{v.toFixed(2)}} oct` }},
      {{ key: "lp_lfo_oct", label: "Filter Beat-LFO Depth", type: "range", min: 0, max: 2.5, step: 0.05, fmt: v => `${{v.toFixed(2)}} oct` }},
      {{ key: "lp_lfo_beats", label: "Filter LFO Period", type: "seg", options: [0.5, 1, 2, 4, 8], fmt: v => `${{v}}b`, activeIf: s => s.lp_lfo_oct > 0.001 }},
      {{ key: "hp_hz", label: "2-Pole Highpass Cutoff", type: "range", min: 0, max: 1000, step: 5, fmt: v => v <= 1 ? "OFF" : `${{Math.round(v)}} Hz` }},
      {{ key: "drive", label: "Analog Soft-Clip Drive", type: "range", min: 0, max: 4.0, step: 0.05, fmt: v => v.toFixed(2) }},
    ]
  }},
  {{
    id: "fx", title: "6. Sidechain, Delay & Hall Reverb", tag: "BPM-locked stereo space bus",
    knobs: [
      {{ key: "sidechain_depth", label: "Kick Sidechain Duck", type: "range", min: 0, max: 0.9, step: 0.02, fmt: v => `${{Math.round(v*100)}}%` }},
      {{ key: "sidechain_rel_ms", label: "Sidechain Release", type: "range", min: 40, max: 280, step: 5, fmt: v => `${{Math.round(v)}} ms`, activeIf: s => s.sidechain_depth > 0.001 }},
      {{ key: "delay_mix", label: "Ping-Pong Delay Mix", type: "range", min: 0, max: 0.65, step: 0.02, fmt: v => `${{Math.round(v*100)}}%` }},
      {{ key: "delay_beats", label: "Delay Rhythm", type: "seg", options: [0.25, 0.5, 0.75, 1.0], labels: ["16th", "8th", "Dot 8th", "1/4"], fmt: v => `${{v}}b`, activeIf: s => s.delay_mix > 0.001 }},
      {{ key: "delay_feedback", label: "Delay Feedback", type: "range", min: 0.05, max: 0.72, step: 0.02, fmt: v => `${{Math.round(v*100)}}%`, activeIf: s => s.delay_mix > 0.001 }},
      {{ key: "reverb_mix", label: "Stereo Hall Reverb Mix", type: "range", min: 0, max: 0.70, step: 0.02, fmt: v => `${{Math.round(v*100)}}%` }},
      {{ key: "reverb_decay_s", label: "Hall Decay Time", type: "range", min: 0.5, max: 3.5, step: 0.1, fmt: v => `${{v.toFixed(1)}} s`, activeIf: s => s.reverb_mix > 0.001 }},
      {{ key: "reverb_bright", label: "Hall Brightness", type: "range", min: 0, max: 1.0, step: 0.02, fmt: v => `${{Math.round(v*100)}}%`, activeIf: s => s.reverb_mix > 0.001 }},
      {{ key: "stereo_width", label: "Master Stereo Width", type: "range", min: 0.0, max: 1.8, step: 0.05, fmt: v => `${{Math.round(v*100)}}%` }},
    ]
  }}
];

const KNOB_META = {{}};
RACKS.forEach(r => r.knobs.forEach(k => KNOB_META[k.key] = k));

const DEMO_RECIPES = [
  ["neutral", "Neutral (Reset)", "#38bdf8"],
  ["dx7_fm", "DX7 FM", "#f59e0b"],
  ["acid_303", "Acid 303", "#ef4444"],
  ["trance_supersaw", "Trance Supersaw", "#ec4899"],
  ["juno_84", "Juno-84", "#6366f1"],
  ["razor_pluck", "Razor Pluck", "#14b8a6"],
  ["ambient_pad", "Ambient Pad", "#8b5cf6"],
];

let activeClipIdx = 0;
let activeVariant = "orig";
let mixMode = "full";
let abLoop = true;

// Current 28-knob state
let knobState = {{ ...DATA.default_knobs }};
let activeRecipeName = "neutral";
let fastLoopMode = true;
let autoRenderTimer = null;
let renderAbort = null;
let renderSeq = 0;

function logToVal(norm, min, max) {{
  return min * Math.pow(max / min, norm);
}}
function valToLog(val, min, max) {{
  return Math.max(0, Math.min(1, Math.log(Math.max(min, val) / min) / Math.log(max / min)));
}}

function isKnobModified(key, state = knobState) {{
  const def = DATA.default_knobs[key];
  const cur = state[key];
  const meta = KNOB_META[key];
  if (meta && meta.activeIf && !meta.activeIf(state)) return false;
  if (typeof def === "boolean") return cur !== def;
  return Math.abs(Number(cur) - Number(def)) > 1e-4;
}}

function buildStudioRacks() {{
  const container = document.getElementById("racksContainer");
  container.innerHTML = "";
  RACKS.forEach(rack => {{
    const el = document.createElement("div");
    el.className = "rack";
    el.innerHTML = `<h3>${{rack.title}} <span class="r-tag">${{rack.tag}}</span></h3>`;
    rack.knobs.forEach(k => {{
      if (k.type === "bool") {{
        const row = document.createElement("div");
        row.className = "chk-row";
        row.id = `row_${{k.key}}`;
        row.innerHTML = `
          <label class="toggle-inline" style="flex:1;">
            <input type="checkbox" id="in_${{k.key}}" />
            <span class="knob-dot"></span>
            <span class="knob-label">${{k.label}}</span>
          </label>
          <span class="knob-val" id="val_${{k.key}}">OFF</span>
        `;
        row.querySelector("input").addEventListener("change", e => {{
          knobState[k.key] = e.target.checked;
          onKnobEdited();
        }});
        row.ondblclick = () => resetSingleKnob(k.key);
        el.appendChild(row);
        return;
      }}
      const row = document.createElement("div");
      row.className = "knob-row";
      row.id = `row_${{k.key}}`;
      if (k.type === "seg") {{
        const btnsHtml = k.options.map((opt, idx) => {{
          const lbl = k.labels ? k.labels[idx] : k.fmt(opt);
          return `<button type="button" class="seg-btn" data-val="${{opt}}">${{lbl}}</button>`;
        }}).join("");
        row.innerHTML = `
          <div class="knob-top">
            <span class="knob-label"><span class="knob-dot"></span>${{k.label}}</span>
            <span class="knob-val" id="val_${{k.key}}"></span>
          </div>
          <div class="seg-group" id="seg_${{k.key}}">${{btnsHtml}}</div>
        `;
        row.querySelectorAll(".seg-btn").forEach(b => {{
          b.onclick = () => {{
            knobState[k.key] = parseFloat(b.dataset.val);
            onKnobEdited();
          }};
        }});
      }} else {{
        const isLog = k.type === "log";
        row.innerHTML = `
          <div class="knob-top">
            <span class="knob-label"><span class="knob-dot"></span>${{k.label}}</span>
            <span class="knob-val" id="val_${{k.key}}"></span>
          </div>
          <input type="range" id="in_${{k.key}}" min="${{isLog ? 0 : k.min}}" max="${{isLog ? 1 : k.max}}" step="${{isLog ? 0.002 : k.step}}" />
        `;
        const inp = row.querySelector("input");
        inp.addEventListener("input", () => {{
          const raw = parseFloat(inp.value);
          knobState[k.key] = isLog ? Math.round(logToVal(raw, k.min, k.max)) : raw;
          syncKnobUIFromState();
          scheduleAutoRender();
        }});
      }}
      row.ondblclick = () => resetSingleKnob(k.key);
      el.appendChild(row);
    }});
    container.appendChild(el);
  }});
}}

function buildRecipeButtons() {{
  const bar = document.getElementById("recipeButtons");
  bar.innerHTML = "";
  DEMO_RECIPES.forEach(([key, label, color]) => {{
    const b = document.createElement("button");
    b.className = "preset-btn";
    b.dataset.recipe = key;
    b.style.setProperty("--pcolor", color);
    b.innerHTML = `<span class="dot" style="background:${{color}}"></span>${{label}}`;
    b.onclick = () => loadRecipe(key, true);
    bar.appendChild(b);
  }});
  const rnd = document.createElement("button");
  rnd.className = "ghost";
  rnd.textContent = "🎲 Randomize Synth";
  rnd.onclick = () => randomizeKnobs();
  bar.appendChild(rnd);
}}

function resetSingleKnob(key) {{
  knobState[key] = DATA.default_knobs[key];
  onKnobEdited();
}}

function onKnobEdited() {{
  activeRecipeName = "custom";
  syncKnobUIFromState();
  scheduleAutoRender();
}}

function loadRecipe(name, triggerRender = true) {{
  const rec = DATA.recipes[name] || DATA.default_knobs;
  knobState = {{ ...DATA.default_knobs, ...rec }};
  activeRecipeName = name;
  syncKnobUIFromState();
  if (triggerRender) {{
    if (autoRenderTimer) clearTimeout(autoRenderTimer);
    renderStudioNow(true);
  }}
}}

function randomizeKnobs() {{
  const pick = arr => arr[Math.floor(Math.random() * arr.length)];
  const r = (a, b, step = 0.05) => Math.round((a + Math.random() * (b - a)) / step) * step;
  knobState = {{
    ...DATA.default_knobs,
    name: "random_custom",
    description: "Custom randomized partial synth recipe",
    fm_index: Math.random() < 0.55 ? r(0.2, 2.2, 0.05) : 0,
    fm_env_index: Math.random() < 0.65 ? r(0.5, 2.8, 0.05) : 0,
    fm_ratio: pick([1.0, 2.0, 3.0, 3.5, 5.0]),
    unison_voices: pick([1, 3, 5, 7]),
    unison_detune_cents: r(8, 30, 1),
    unison_spread: r(0.5, 0.96, 0.02),
    harm_odd_mix: Math.random() < 0.5 ? r(0.2, 0.9, 0.02) : 0,
    harm_even_mix: Math.random() < 0.5 ? r(0.15, 0.6, 0.02) : 0,
    sub_octave_mix: Math.random() < 0.45 ? r(0.25, 0.7, 0.02) : 0,
    shimmer_octave_mix: Math.random() < 0.45 ? r(0.2, 0.65, 0.02) : 0,
    spectral_tilt_db: r(-5, 5, 0.5),
    env_pluck: Math.random() < 0.4 ? r(0.3, 0.85, 0.02) : 0,
    env_smear: Math.random() < 0.35 ? r(0.4, 0.9, 0.02) : 0,
    residual_mix: r(0.05, 0.45, 0.02),
    residual_attack_only: Math.random() < 0.6,
    lp_hz: pick([650, 1400, 3200, 7500, 16000, 22000]),
    lp_res: r(0.0, 2.8, 0.05),
    lp_env_oct: r(0.0, 2.6, 0.1),
    lp_lfo_oct: Math.random() < 0.5 ? r(0.4, 1.6, 0.1) : 0,
    lp_lfo_beats: pick([1, 2, 4, 8]),
    drive: Math.random() < 0.5 ? r(0.4, 2.2, 0.05) : 0,
    sidechain_depth: Math.random() < 0.5 ? r(0.3, 0.75, 0.02) : 0,
    delay_mix: Math.random() < 0.6 ? r(0.15, 0.4, 0.02) : 0,
    delay_beats: pick([0.5, 0.75]),
    reverb_mix: r(0.1, 0.5, 0.02),
    reverb_decay_s: r(1.2, 3.0, 0.1),
    stereo_width: r(1.0, 1.45, 0.05),
  }};
  if (knobState.unison_voices === 1) {{ knobState.unison_detune_cents = 0; knobState.unison_spread = 0; }}
  if (knobState.env_smear > 0) knobState.env_pluck = 0;
  activeRecipeName = "custom";
  syncKnobUIFromState();
  renderStudioNow(true);
}}

function syncKnobUIFromState() {{
  // Highlight active recipe button
  document.querySelectorAll(".preset-btn").forEach(b => {{
    b.classList.toggle("active", b.dataset.recipe === activeRecipeName);
  }});

  const changed = [];
  RACKS.forEach(rack => {{
    rack.knobs.forEach(k => {{
      const val = knobState[k.key];
      const mod = isKnobModified(k.key, knobState);
      const row = document.getElementById(`row_${{k.key}}`);
      if (row) row.classList.toggle("modified", mod);
      const valEl = document.getElementById(`val_${{k.key}}`);
      if (valEl) valEl.textContent = k.fmt(val);

      if (k.type === "bool") {{
        const inp = document.getElementById(`in_${{k.key}}`);
        if (inp) inp.checked = !!val;
      }} else if (k.type === "seg") {{
        const seg = document.getElementById(`seg_${{k.key}}`);
        if (seg) {{
          seg.querySelectorAll(".seg-btn").forEach(b => {{
            b.classList.toggle("active", Math.abs(parseFloat(b.dataset.val) - Number(val)) < 1e-4);
          }});
        }}
      }} else {{
        const inp = document.getElementById(`in_${{k.key}}`);
        if (inp) inp.value = k.type === "log" ? valToLog(val, k.min, k.max) : val;
      }}

      if (mod) changed.push([k.key, k.label, k.fmt(val)]);
    }});
  }});

  // Update Active Recipe Pill Strip (teaches user exact recipe!)
  const titleEl = document.getElementById("recipeTitle");
  const descEl = document.getElementById("recipeDesc");
  const pillsEl = document.getElementById("recipePills");
  const recMeta = DATA.recipes[activeRecipeName];
  titleEl.textContent = activeRecipeName === "custom"
    ? `Custom Patch (${{changed.length}} active knobs)`
    : `${{activeRecipeName.toUpperCase()}} Recipe (${{changed.length}} active knobs from Neutral)`;
  descEl.textContent = recMeta ? recMeta.description : "User-tweaked partial synth patch — double-click any knob to reset it";
  pillsEl.innerHTML = "";
  if (changed.length === 0) {{
    pillsEl.innerHTML = `<span class="rpill neutral-pill">Exact Neutral Identity (all 28 knobs at default -> tonal + residual == original)</span>`;
  }} else {{
    changed.forEach(([key, lbl, fmtVal]) => {{
      const p = document.createElement("button");
      p.type = "button";
      p.className = "rpill";
      p.textContent = `${{lbl}}: ${{fmtVal}}`;
      p.title = "Click to locate & flash this knob";
      p.onclick = () => {{
        const row = document.getElementById(`row_${{key}}`);
        if (row) {{
          row.scrollIntoView({{ behavior: "smooth", block: "center" }});
          row.classList.add("flash");
          setTimeout(() => row.classList.remove("flash"), 900);
        }}
      }};
      pillsEl.appendChild(p);
    }});
  }}
}}

function scheduleAutoRender() {{
  if (!document.getElementById("stAutoRender").checked) return;
  if (autoRenderTimer) clearTimeout(autoRenderTimer);
  document.getElementById("studioStatus").textContent = "Pending knob change...";
  autoRenderTimer = setTimeout(() => renderStudioNow(false), 450);
}}

// ==================== LIVE WEBAUDIO STUDIO ENGINE ====================
let audioCtx = null;
const stemCache = new Map(); // clip_id -> {{ drums, vocal, neutralMel }}
const st = {{
  playing: false,
  loopStart: 0,
  loopDur: 28,
  offsetInLoop: 0,
  startCtxTime: 0,
  melBuffer: null,
  melStartS: 0,
  melDurS: 28,
  sources: [],
  gains: null,
}};

function ensureAudioCtx() {{
  if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  return audioCtx;
}}

async function loadStudioStems(clip) {{
  if (stemCache.has(clip.clip_id)) return stemCache.get(clip.clip_id);
  document.getElementById("studioStatus").textContent = "Loading PCM drums & vocals...";
  const ctx = ensureAudioCtx();
  const [drums, vocal, tonal, residual] = await Promise.all(
    ["drums_only", "vocal_only", "tonal_only", "residual_only"].map(async name => {{
      const resp = await fetch(`${{clip.clip_id}}/${{name}}.wav`);
      const ab = await resp.arrayBuffer();
      return await ctx.decodeAudioData(ab);
    }})
  );
  // Sum tonal + residual into exact neutral melodic buffer for instant playback before first GPU render
  const neutralMel = ctx.createBuffer(2, tonal.length, tonal.sampleRate);
  for (let ch = 0; ch < 2; ch++) {{
    const a = tonal.getChannelData(ch);
    const b = residual.getChannelData(ch);
    const out = neutralMel.getChannelData(ch);
    for (let i = 0; i < out.length; i++) out[i] = a[i] + b[i];
  }}
  const pack = {{ drums, vocal, neutralMel }};
  stemCache.set(clip.clip_id, pack);
  return pack;
}}

function currentStudioPlayhead() {{
  if (!st.playing || !audioCtx) return st.loopStart + st.offsetInLoop;
  const elapsed = (audioCtx.currentTime - st.startCtxTime);
  const inLoop = ((elapsed % st.loopDur) + st.loopDur) % st.loopDur;
  return st.loopStart + inLoop;
}}

function updateStudioMixGains() {{
  const gS = parseFloat(document.getElementById("m_synth").value);
  const gD = parseFloat(document.getElementById("m_drums").value);
  const gV = parseFloat(document.getElementById("m_vox").value);
  const gM = parseFloat(document.getElementById("m_master").value);
  document.getElementById("mv_synth").textContent = `${{Math.round(gS*100)}}%`;
  document.getElementById("mv_drums").textContent = `${{Math.round(gD*100)}}%`;
  document.getElementById("mv_vox").textContent = `${{Math.round(gV*100)}}%`;
  document.getElementById("mv_master").textContent = `${{Math.round(gM*100)}}%`;
  if (st.gains && audioCtx) {{
    const now = audioCtx.currentTime;
    st.gains.synth.gain.setTargetAtTime(gS, now, 0.015);
    st.gains.drums.gain.setTargetAtTime(gD, now, 0.015);
    st.gains.vox.gain.setTargetAtTime(gV, now, 0.015);
    st.gains.master.gain.setTargetAtTime(gM, now, 0.015);
  }}
}}

function stopStudioSources() {{
  st.sources.forEach(s => {{ try {{ s.stop(); }} catch (e) {{}} }});
  st.sources = [];
}}

function stopStudio() {{
  if (st.playing && audioCtx) {{
    const pos = currentStudioPlayhead();
    st.offsetInLoop = Math.max(0, pos - st.loopStart);
  }}
  stopStudioSources();
  st.playing = false;
  document.getElementById("stPlayBtn").innerHTML = "&#9654; Play Studio";
}}

async function startStudio(seekAbsPos = null) {{
  stopAB();
  const clip = DATA.clips[activeClipIdx];
  if (!clip) return;
  const pack = await loadStudioStems(clip);
  const ctx = ensureAudioCtx();
  if (ctx.state === "suspended") await ctx.resume();

  if (!st.melBuffer) {{
    st.melBuffer = pack.neutralMel;
    st.melStartS = 0;
    st.melDurS = pack.neutralMel.duration;
  }}

  const loopStart = st.melStartS;
  const loopDur = Math.max(0.5, st.melDurS);
  let absPos = seekAbsPos !== null ? seekAbsPos : (st.playing ? currentStudioPlayhead() : loopStart + st.offsetInLoop);
  let inLoop = absPos - loopStart;
  if (inLoop < 0 || inLoop >= loopDur) inLoop = ((inLoop % loopDur) + loopDur) % loopDur;

  stopStudioSources();
  const gSynth = ctx.createGain();
  const gDrums = ctx.createGain();
  const gVox = ctx.createGain();
  const gMaster = ctx.createGain();
  gSynth.connect(gMaster);
  gDrums.connect(gMaster);
  gVox.connect(gMaster);
  gMaster.connect(ctx.destination);
  st.gains = {{ synth: gSynth, drums: gDrums, vox: gVox, master: gMaster }};
  updateStudioMixGains();

  const startAt = ctx.currentTime + 0.03;

  // Melodic rendered synth loops over [0 .. loopDur] (which aligns to song [loopStart .. loopStart + loopDur])
  const srcMel = ctx.createBufferSource();
  srcMel.buffer = st.melBuffer;
  srcMel.loop = true;
  srcMel.loopStart = 0;
  srcMel.loopEnd = loopDur;
  srcMel.connect(gSynth);
  srcMel.start(startAt, inLoop);

  // Drums & Vocals loop over exact song slice [loopStart .. loopStart + loopDur]
  const makeStemSrc = (buf, dest) => {{
    const s = ctx.createBufferSource();
    s.buffer = buf;
    s.loop = true;
    s.loopStart = loopStart;
    s.loopEnd = Math.min(buf.duration, loopStart + loopDur);
    s.connect(dest);
    s.start(startAt, Math.min(buf.duration - 0.01, loopStart + inLoop));
    return s;
  }};

  st.sources = [srcMel, makeStemSrc(pack.drums, gDrums), makeStemSrc(pack.vocal, gVox)];
  st.loopStart = loopStart;
  st.loopDur = loopDur;
  st.offsetInLoop = inLoop;
  st.startCtxTime = startAt - inLoop;
  st.playing = true;
  document.getElementById("stPlayBtn").innerHTML = "&#10074;&#10074; Pause Studio";
}}

async function renderStudioNow(autoPlayIfStopped = false) {{
  const clip = DATA.clips[activeClipIdx];
  if (!clip) return;
  const seq = ++renderSeq;
  if (renderAbort) renderAbort.abort();
  renderAbort = new AbortController();

  const btn = document.getElementById("stRenderBtn");
  const statusEl = document.getElementById("studioStatus");
  btn.disabled = true;

  // Choose preview window if 8s Fast Loop is ON
  let prevStart = null;
  let prevDur = null;
  const curPos = st.playing ? currentStudioPlayhead() : parseFloat(document.getElementById("stSeek").value) || 0;
  if (fastLoopMode) {{
    prevDur = Math.min(8.0, clip.dur);
    // Keep same loop window if playhead is already inside current 8s window, otherwise center around playhead
    if (st.melDurS <= 8.5 && curPos >= st.melStartS && curPos < st.melStartS + st.melDurS - 0.25) {{
      prevStart = st.melStartS;
    }} else {{
      prevStart = Math.max(0, Math.min(clip.dur - prevDur, Math.floor(curPos)));
    }}
  }}

  statusEl.textContent = fastLoopMode
    ? `GPU rendering 8s loop (${{prevStart.toFixed(1)}}s–${{(prevStart + prevDur).toFixed(1)}}s)...`
    : `GPU rendering full ${{clip.dur}}s clip...`;

  try {{
    const resp = await fetch(`${{API_BASE}}/render`, {{
      method: "POST",
      headers: {{ "Content-Type": "application/json" }},
      body: JSON.stringify({{
        clip_id: clip.clip_id,
        knobs: knobState,
        preview_start_s: prevStart,
        preview_dur_s: prevDur,
      }}),
      signal: renderAbort.signal,
    }});
    if (!resp.ok) throw new Error(`HTTP ${{resp.status}}`);
    const renderMs = parseFloat(resp.headers.get("X-Render-Ms") || "0");
    const startS = parseFloat(resp.headers.get("X-Clip-Start-S") || "0");
    const durS = parseFloat(resp.headers.get("X-Clip-Dur-S") || String(clip.dur));
    const usedDev = (resp.headers.get("X-Device") || "gpu").toUpperCase();
    const ab = await resp.arrayBuffer();
    if (seq !== renderSeq) return; // superseded by newer knob tweak

    const ctx = ensureAudioCtx();
    const decoded = await ctx.decodeAudioData(ab);
    if (seq !== renderSeq) return;

    const wasPlaying = st.playing;
    const playheadBeforeSwap = currentStudioPlayhead();
    st.melBuffer = decoded;
    st.melStartS = startS;
    st.melDurS = decoded.duration;

    const tag = fastLoopMode ? `8s loop [${{startS.toFixed(1)}}–${{(startS + durS).toFixed(1)}}s]` : `Full ${{durS.toFixed(1)}}s`;
    statusEl.textContent = `Rendered in ${{(renderMs / 1000).toFixed(2)}}s (${{usedDev}}, ${{tag}})`;

    if (wasPlaying || autoPlayIfStopped) {{
      await startStudio(playheadBeforeSwap);
    }}
  }} catch (err) {{
    if (err.name === "AbortError") return;
    statusEl.textContent = `Render error: ${{err.message}}`;
  }} finally {{
    if (seq === renderSeq) btn.disabled = false;
  }}
}}

document.getElementById("stPlayBtn").onclick = () => {{
  if (st.playing) stopStudio();
  else startStudio();
}};
document.getElementById("stStopBtn").onclick = () => {{
  stopStudio();
  st.offsetInLoop = 0;
  document.getElementById("stSeek").value = st.loopStart;
}};
document.getElementById("stRenderBtn").onclick = () => renderStudioNow(true);
document.getElementById("stFastLoopBtn").onclick = () => {{
  fastLoopMode = !fastLoopMode;
  const b = document.getElementById("stFastLoopBtn");
  b.textContent = fastLoopMode ? "8s Fast Loop: ON" : "8s Fast Loop: OFF (Full Clip)";
  b.classList.toggle("active", fastLoopMode);
  renderStudioNow(false);
}};
document.getElementById("stSeek").oninput = e => {{
  const pos = parseFloat(e.target.value);
  if (fastLoopMode && (pos < st.melStartS || pos >= st.melStartS + st.melDurS)) {{
    st.melStartS = Math.max(0, Math.min(DATA.clips[activeClipIdx].dur - 8, pos));
    if (st.playing) renderStudioNow(true);
  }} else {{
    st.offsetInLoop = Math.max(0, pos - st.loopStart);
    if (st.playing) startStudio(pos);
  }}
}};
["m_synth", "m_drums", "m_vox", "m_master"].forEach(id => {{
  document.getElementById(id).addEventListener("input", updateStudioMixGains);
}});

// ==================== PRE-RENDERED A/B DECK ====================
const audioCache = new Map();
let currentAudio = null;
let isPlayingAB = false;

function getVariantUrl(clip, variant, mode) {{
  const base = `${{clip.clip_id}}/`;
  if (variant === "residual_only") return base + "residual_only.mp3";
  if (variant === "tonal_only") return mode === "full" ? base + "tonal_only_full.mp3" : base + "tonal_only.mp3";
  return base + `${{variant}}_${{mode}}.mp3`;
}}

function getOrCreateAudio(url) {{
  if (!audioCache.has(url)) {{
    const a = new Audio(url);
    a.preload = "auto";
    a.loop = abLoop;
    a.volume = parseFloat(document.getElementById("abVol").value);
    audioCache.set(url, a);
  }}
  const a = audioCache.get(url);
  a.loop = abLoop;
  a.volume = parseFloat(document.getElementById("abVol").value);
  return a;
}}

function stopAB() {{
  if (currentAudio) currentAudio.pause();
  isPlayingAB = false;
  document.getElementById("abPlayBtn").innerHTML = "&#9654; Play A/B";
}}

function switchAB(newVariant, newMode, forcePlay = null) {{
  if (st.playing) stopStudio();
  const clip = DATA.clips[activeClipIdx];
  if (!clip) return;
  const prevTime = currentAudio ? currentAudio.currentTime : 0;
  const wasPlaying = forcePlay !== null ? forcePlay : isPlayingAB;
  if (currentAudio) currentAudio.pause();

  activeVariant = newVariant;
  mixMode = newMode;
  const next = getOrCreateAudio(getVariantUrl(clip, activeVariant, mixMode));
  currentAudio = next;

  // Also mirror knobs into the Studio Console when clicking a recipe variant (without auto-triggering GPU render)
  if (DATA.recipes[newVariant]) {{
    loadRecipe(newVariant, false);
  }}

  const seekAndPlay = () => {{
    try {{
      next.currentTime = Math.min(prevTime, (isFinite(next.duration) ? next.duration : clip.dur) - 0.1);
    }} catch (e) {{}}
    if (wasPlaying) {{
      next.play().then(() => {{
        isPlayingAB = true;
        document.getElementById("abPlayBtn").innerHTML = "&#10074;&#10074; Pause A/B";
      }}).catch(() => {{}});
    }}
  }};
  if (next.readyState >= 1) seekAndPlay();
  else {{ next.addEventListener("loadedmetadata", seekAndPlay, {{ once: true }}); next.load(); }}
  renderVariantButtons();
  updateModeButtons();
}}

function updateModeButtons() {{
  document.getElementById("modeFullBtn").classList.toggle("active", mixMode === "full");
  document.getElementById("modeMelBtn").classList.toggle("active", mixMode === "melodic");
}}

function renderVariantButtons() {{
  const clip = DATA.clips[activeClipIdx];
  if (!clip) return;
  const grid = document.getElementById("variantGrid");
  grid.innerHTML = "";
  DATA.variants.forEach(([vid, label, desc, color], idx) => {{
    const keyNum = (idx + 1) % 10;
    const btn = document.createElement("button");
    btn.className = "vbtn" + (vid === activeVariant ? " active" : "");
    btn.style.setProperty("--vcolor", color);
    let statsText = "";
    if (vid === "orig" && clip.orig_melodic_stats) statsText = `Centroid ${{clip.orig_melodic_stats.centroid_hz}} Hz · S/M ${{clip.orig_melodic_stats.stereo_width_sm}}`;
    else if (vid === "tonal_only" && clip.tonal_only_stats) statsText = `${{clip.tonal_capture_pct}}% energy · Centroid ${{clip.tonal_only_stats.centroid_hz}} Hz`;
    else if (vid === "residual_only" && clip.residual_only_stats) statsText = `${{clip.residual_energy_pct}}% energy · Centroid ${{clip.residual_only_stats.centroid_hz}} Hz`;
    else if (vid === "neutral") statsText = `Exact Identity · SNR ${{clip.neutral_snr_db}} dB`;
    else if (clip.presets && clip.presets[vid]) {{
      const pm = clip.presets[vid];
      statsText = `Centroid ${{pm.centroid_hz}} Hz · S/M ${{pm.stereo_width_sm}}`;
    }}
    btn.innerHTML = `
      <div class="v-head">
        <span class="v-name"><span class="dot" style="background:${{color}}"></span>${{label}}</span>
        <span class="v-key">${{keyNum}}</span>
      </div>
      <div class="v-desc">${{desc}}</div>
      <div class="v-stats">${{statsText}}</div>
    `;
    btn.onclick = () => switchAB(vid, mixMode, true);
    grid.appendChild(btn);
  }});
}}

function selectClip(idx) {{
  stopAB();
  stopStudio();
  currentAudio = null;
  st.melBuffer = null;
  st.melStartS = 0;
  st.offsetInLoop = 0;
  activeClipIdx = idx;
  const clip = DATA.clips[idx];
  if (!clip) return;
  st.loopStart = 0;
  st.loopDur = clip.dur;
  st.melDurS = clip.dur;

  document.querySelectorAll(".tab").forEach((el, i) => el.classList.toggle("active", i === idx));
  document.getElementById("clipHeading").textContent = `Pre-Rendered A/B Deck — ${{clip.artist}} — ${{clip.title}}`;
  document.getElementById("abSeek").max = clip.dur;
  document.getElementById("abSeek").value = 0;
  document.getElementById("abTime").textContent = `0:00 / ${{fmtTime(clip.dur)}}`;
  document.getElementById("stSeek").max = clip.dur;
  document.getElementById("stSeek").value = 0;
  document.getElementById("stTime").textContent = `0:00 / ${{fmtTime(clip.dur)}}`;
  document.getElementById("studioStatus").textContent = `Ready on ${{clip.title}} (${{clip.bpm}} BPM) — click a recipe or Play Studio`;

  document.getElementById("clipMetrics").innerHTML = `
    <div class="stat"><div class="k">Tonal Capture</div><div class="v" style="color:#4ade80">${{clip.tonal_capture_pct}}%</div></div>
    <div class="stat"><div class="k">Residual</div><div class="v">${{clip.residual_energy_pct}}%</div></div>
    <div class="stat"><div class="k">Neutral SNR</div><div class="v" style="color:#38bdf8">${{clip.neutral_snr_db}} dB</div></div>
    <div class="stat"><div class="k">Measured BPM</div><div class="v">${{clip.bpm}}</div></div>
    <div class="stat"><div class="k">Onsets/s</div><div class="v">${{clip.onsets_per_sec}}/s</div></div>
    <div class="stat"><div class="k">GPU Analysis</div><div class="v">${{clip.analysis_time_s}}s</div></div>
  `;

  currentAudio = getOrCreateAudio(getVariantUrl(clip, activeVariant, mixMode));
  renderVariantButtons();
  updateModeButtons();
}}

document.getElementById("abPlayBtn").onclick = () => {{ if (isPlayingAB) stopAB(); else switchAB(activeVariant, mixMode, true); }};
document.getElementById("modeFullBtn").onclick = () => switchAB(activeVariant, "full");
document.getElementById("modeMelBtn").onclick = () => switchAB(activeVariant, "melodic");
document.getElementById("abLoopBtn").onclick = () => {{
  abLoop = !abLoop;
  document.getElementById("abLoopBtn").textContent = abLoop ? "Loop: ON" : "Loop: OFF";
  document.getElementById("abLoopBtn").classList.toggle("active", abLoop);
  audioCache.forEach(a => a.loop = abLoop);
}};
document.getElementById("abVol").oninput = e => {{
  const v = parseFloat(e.target.value);
  audioCache.forEach(a => a.volume = v);
}};
document.getElementById("abSeek").oninput = e => {{ if (currentAudio) currentAudio.currentTime = parseFloat(e.target.value); }};

window.addEventListener("keydown", e => {{
  if (e.target.tagName === "INPUT") return;
  if (e.code === "Space") {{ e.preventDefault(); document.getElementById("abPlayBtn").click(); }}
  else if (e.key === "m" || e.key === "M") switchAB(activeVariant, mixMode === "full" ? "melodic" : "full");
  else if (e.key >= "0" && e.key <= "9") {{
    const idx = e.key === "0" ? 9 : parseInt(e.key, 10) - 1;
    if (DATA.variants[idx]) switchAB(DATA.variants[idx][0], mixMode, true);
  }}
}});

setInterval(() => {{
  const clip = DATA.clips[activeClipIdx];
  if (!clip) return;
  if (currentAudio && isPlayingAB) {{
    document.getElementById("abSeek").value = currentAudio.currentTime;
    document.getElementById("abTime").textContent = `${{fmtTime(currentAudio.currentTime)}} / ${{fmtTime(clip.dur)}}`;
  }}
  if (st.playing && audioCtx) {{
    const pos = currentStudioPlayhead();
    document.getElementById("stSeek").value = pos;
    document.getElementById("stTime").textContent = `${{fmtTime(pos)}} / ${{fmtTime(clip.dur)}}`;
  }}
}}, 80);

async function checkApiHealth() {{
  const badge = document.getElementById("apiHealthBadge");
  try {{
    const r = await fetch(`${{API_BASE}}/health`);
    const j = await r.json();
    if (j.ok) {{
      badge.className = "badge ok";
      badge.textContent = `Live GPU API: ${{j.gpu_name}} (${{j.clips_available.length}} clips cached)`;
      return;
    }}
  }} catch (e) {{}}
  badge.className = "badge warn";
  badge.textContent = "Live GPU API: offline";
}}

function init() {{
  document.getElementById("clipCountBadge").textContent = `${{DATA.clips.length}} / 5 Clips Ready`;
  const tabs = document.getElementById("clipTabs");
  const tbody = document.getElementById("summaryRows");
  DATA.clips.forEach((c, i) => {{
    const btn = document.createElement("button");
    btn.className = "tab";
    btn.innerHTML = `<span class="t-title">${{c.title}}</span><span class="t-meta">${{c.artist}} &middot; Tonal ${{c.tonal_capture_pct}}% &middot; ${{c.bpm}} BPM</span>`;
    btn.onclick = () => selectClip(i);
    tabs.appendChild(btn);

    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td><b>${{c.title}}</b><br><span style="color:var(--muted);font-size:0.77rem">${{c.artist}}</span></td>
      <td class="num">${{c.t0}}s – ${{c.t0 + c.dur}}s (${{c.dur}}s)</td>
      <td class="num" style="color:#4ade80;font-weight:700">${{c.tonal_capture_pct}}%</td>
      <td class="num">${{c.residual_energy_pct}}%</td>
      <td class="num" style="color:#38bdf8">${{c.neutral_snr_db}} dB</td>
      <td class="num">${{c.bpm}}</td>
      <td class="num">${{c.onsets_per_sec}}/s</td>
      <td class="num">${{c.analysis_time_s}}s</td>
      <td class="num">${{c.render_time_s}}s</td>
    `;
    tbody.appendChild(tr);
  }});
  buildStudioRacks();
  buildRecipeButtons();
  syncKnobUIFromState();
  updateStudioMixGains();
  if (DATA.clips.length > 0) selectClip(0);
  checkApiHealth();
}}

init();
</script>
</body>
</html>
"""
    out_path = OUT_ROOT / "index.html"
    out_path.write_text(html)
    print(f"[HTML] Wrote {out_path} ({len(clips)} clips, Full 28-Knob Live Studio)")
    return out_path


if __name__ == "__main__":
    build_page()
