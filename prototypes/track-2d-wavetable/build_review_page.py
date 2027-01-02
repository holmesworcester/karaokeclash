"""Build the interactive Tailscale A/B review webpage for Option A (Per-Track 2D Song Wavetable):
  - Served at https://desktop.example.ts.net:8444/karaoke/tracks/track-2d-wavetable/
  - Same-playhead switching: Original vs Synth-Match v3 vs Option A (2D Wavetable)
    (+Drums, +Vocals, Synths Only, Residual, Per-Track Solos) + 5 Remixes + Live WebAudio Playground!
  - Visual 2D Wavetable Harmonic Spectrum charts (Low vs High register & Attack vs Sustain morph!).
"""
from __future__ import annotations

import json
from pathlib import Path

OUT_ROOT = Path("/mnt/storage/holmes-karaoke/tracks/track-2d-wavetable")

HTML_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Option A: Per-Track 2D Song Wavetable + Transient Bank (DWTS / PolyDDSP)</title>
<style>
  :root {
    --bg: #0d1017; --panel: #151a24; --panel2: #1c2331; --border: #293347;
    --text: #e6ecf7; --muted: #93a1ba; --accent: #38bdf8; --green: #4ade80;
    --amber: #fbbf24; --pink: #f472b6; --cyan: #22d3ee; --purple: #c084fc;
    --red: #f87171; --teal: #2dd4bf;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; padding: 24px; background: var(--bg); color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    line-height: 1.45;
  }
  .wrap { max-width: 1260px; margin: 0 auto; }
  h1 { margin: 0 0 6px; font-size: 25px; font-weight: 700; }
  .lead { color: var(--muted); margin: 0 0 22px; font-size: 13.5px; }
  .summary-bar {
    display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 10px; margin-bottom: 22px;
  }
  .stat-card {
    background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 12px 14px;
  }
  .stat-card .lbl { font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: .05em; }
  .stat-card .val { font-size: 18px; font-weight: 700; margin-top: 3px; color: var(--green); }
  .stat-card .subv { font-size: 11.5px; color: var(--muted); margin-top: 2px; }
  .card {
    background: var(--panel); border: 1px solid var(--border);
    border-radius: 12px; padding: 20px; margin-bottom: 26px;
  }
  .card-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; flex-wrap: wrap; }
  .card h2 { margin: 0 0 4px; font-size: 19px; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .eng-badge {
    font-size: 10.5px; padding: 2px 8px; border-radius: 6px; text-transform: uppercase; letter-spacing: .05em;
    background: #123344; color: #7dd3fc; border: 1px solid #1e5b78;
  }
  .sub { color: var(--muted); font-size: 13px; margin: 0; }
  .metrics { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 10px; }
  .pill {
    background: var(--panel2); border: 1px solid var(--border);
    border-radius: 8px; padding: 5px 10px; font-size: 12px;
  }
  .pill b { color: var(--green); }
  .pill .vtag { color: var(--amber); font-weight: 600; }
  .pill.diag b { color: var(--cyan); }
  .pill.dropped { border-color: #7f1d1d; background: #2a1417; color: #fca5a5; }
  .transport {
    display: flex; flex-direction: column; gap: 10px;
    margin: 16px 0 12px; padding: 13px; background: var(--panel2);
    border-radius: 10px; border: 1px solid var(--border);
  }
  button {
    background: #252e42; color: var(--text); border: 1px solid var(--border);
    border-radius: 8px; padding: 6px 11px; font-size: 12.5px; cursor: pointer;
    transition: background .12s, border-color .12s;
  }
  button:hover { background: #2f3b54; }
  button.play-btn { background: #0284c7; border-color: #38bdf8; font-weight: 600; min-width: 78px; }
  button.play-btn:hover { background: #0369a1; }
  button.active { background: #0284c7; border-color: var(--accent); color: #fff; font-weight: 600; }
  button.orig-btn { border-color: #3f4f6b; background: #1e2636; }
  button.orig-btn.active { background: #475569; border-color: #94a3b8; color: #fff; }
  button.v3-btn { border-color: #78551b; background: #292216; color: #fde68a; }
  button.v3-btn:hover { background: #3b2f1c; }
  button.v3-btn.active { background: #b45309; border-color: var(--amber); color: #fff; }
  button.remix-btn { border-color: #4c2d73; background: #261d36; }
  button.remix-btn:hover { background: #35274c; }
  button.remix-btn.active { background: #7c3aed; border-color: var(--purple); color: #fff; }
  button.live-btn { background: #0f766e; border-color: #14b8a6; font-weight: 600; }
  button.live-btn:hover { background: #115e59; }
  button.live-btn.playing { background: #dc2626; border-color: #f87171; }
  .btn-group { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
  .btn-label { font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: .05em; min-width: 116px; }
  .seek-row { display: flex; align-items: center; gap: 10px; width: 100%; }
  input[type=range] { flex: 1; accent-color: var(--accent); cursor: pointer; }
  .timecode { font-variant-numeric: tabular-nums; font-size: 12px; color: var(--muted); min-width: 92px; text-align: right; }

  .playground {
    margin: 14px 0; padding: 14px; border-radius: 10px;
    background: linear-gradient(135deg, #111d2d 0%, #19162b 100%);
    border: 1px solid #2b456b;
  }
  .pg-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 10px; }
  .pg-head h3 { margin: 0; font-size: 14.5px; color: #7dd3fc; }
  .pg-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(195px, 1fr)); gap: 10px 14px; margin-top: 10px; }
  .knob { display: flex; flex-direction: column; gap: 3px; font-size: 12px; }
  .knob-top { display: flex; justify-content: space-between; color: var(--muted); }
  .knob-top b { color: var(--text); font-family: ui-monospace, monospace; font-size: 11.5px; }
  .pg-toggles { display: flex; gap: 12px; flex-wrap: wrap; align-items: center; font-size: 12px; margin-top: 8px; color: var(--muted); }
  .pg-toggles label { display: inline-flex; align-items: center; gap: 5px; cursor: pointer; color: var(--text); }

  .charts-grid { display: grid; grid-template-columns: 1fr; gap: 12px; margin-top: 14px; }
  .chart-box { background: #10141d; border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px; }
  .chart-title { display: flex; justify-content: space-between; align-items: center; font-size: 12px; color: var(--muted); margin-bottom: 6px; flex-wrap: wrap; gap: 8px; }
  .legend { display: flex; gap: 12px; flex-wrap: wrap; font-size: 11px; }
  .legend span { display: inline-flex; align-items: center; gap: 5px; }
  .dot { width: 9px; height: 9px; border-radius: 50%; display: inline-block; }
  canvas { width: 100%; height: 145px; display: block; cursor: pointer; }
  .patches { display: grid; grid-template-columns: repeat(auto-fit, minmax(360px, 1fr)); gap: 12px; margin-top: 14px; }
  .patch-card { background: var(--panel2); border: 1px solid var(--border); border-radius: 10px; padding: 12px; font-size: 12px; }
  .patch-card h3 { margin: 0 0 8px; font-size: 14px; display: flex; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
  .arch-badge { font-size: 11px; background: #142c44; color: #7dd3fc; border: 1px solid #21507a; border-radius: 6px; padding: 1px 6px; font-weight: 500; }
  .kv { display: grid; grid-template-columns: auto 1fr; gap: 3px 10px; }
  .kv .k { color: var(--muted); }
  .kv .v { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11.5px; }
  .wt-canvas { width: 100%; height: 74px; margin: 6px 0 8px; background: #10141d; border-radius: 6px; border: 1px solid #242d40; cursor: default; }
</style>
</head>
<body>
<div class="wrap">
  <h1>Option A: Per-Track 2D Song Wavetable + Stereo Transient Bank (DWTS / PolyDDSP)</h1>
  <p class="lead">
    <b>Keeping per-instrument MIDI tracks</b> (solo/mute/transpose/re-voice each instrument) while replacing fixed classic oscillators with a
    <b>learned M=8 × H=48 strictly anti-aliased 2D stereo Fourier wavetable dictionary</b>
    (<b>Axis 1:</b> Attack → Early → Body → Sustain morph · <b>Axis 2:</b> Low/Mid/High pitch register morph)
    + <b>5-voice stereo unison</b> + <b>16-band strictly-causal stereo attack-transient noise bank</b> routed through a
    <b>causal bilinear OLA 4-pole ladder LP, tempo ping-pong delay, 3.2 s hall reverb, and kick-locked sidechain</b>.<br>
    <b>Same-playhead A/B/C:</b> Flip live between <b>Original</b> (slate), <b>Synth-Match v3</b> (amber), and <b>Option A 2D Wavetable</b> (cyan), plus Per-Track Solos and <b>all 6 Option-B Potions</b> (DX7 FM, Acid TB-303, 7-Voice Trance Supersaw, Juno-84, Razor Pluck, Cathedral Pad) in Full Mix, Synths-Only, and +Drums!
  </p>
  <div id="summary-bar" class="summary-bar"></div>
  <div id="root"></div>
</div>
<script>
const DATA = __DATA_JSON__;

const COLORS = {
  lp: "#22d3ee", hp: "#f472b6", res: "#fbbf24",
  delay: "#fb923c", rev: "#4ade80", gain: "#93c5fd", orig: "#94a3b8", reb: "#38bdf8",
};

const ORIG_LABELS = [
  ["orig_backing", "Orig Backing (+Drums)"],
  ["orig_full", "Orig Full (+Vocal)"],
  ["orig_melodic", "Orig Melodic (No Drums)"],
];

const OPTA_LABELS = [
  ["rebuilt_with_drums", "Opt-A + Orig Drums"],
  ["rebuilt_full", "Opt-A Full (+Drums+Vocal)"],
  ["rebuilt_melodic", "Opt-A Synths Only"],
  ["residual_melodic", "Opt-A Residual (Orig − Opt-A)"],
];

const V3_LABELS = [
  ["v3_rebuilt_with_drums", "v3 + Orig Drums"],
  ["v3_rebuilt_full", "v3 Full (+Drums+Vocal)"],
  ["v3_rebuilt_melodic", "v3 Synths Only"],
];

function resolveUrl(songId, path) {
  if (!path) return "";
  return path.startsWith("../") || path.startsWith("/") ? path : `${songId}/${path}`;
}

function fmtTime(s) {
  const m = Math.floor(s / 60);
  const r = s - m * 60;
  return `${m}:${r < 10 ? "0" : ""}${r.toFixed(1)}`;
}

const activeControllers = [];

function buildSummaryBar() {
  const bar = document.getElementById("summary-bar");
  if (!DATA.length) return;
  const withV3 = DATA.filter(s => s.metrics?.baselines?.v3);
  const avgOptA = DATA.reduce((a, s) => a + s.metrics.final_optA_loss, 0) / DATA.length;
  const avgV1 = DATA.reduce((a, s) => a + s.metrics.final_v1_comparable_loss, 0) / DATA.length;
  const avgV3OptA = withV3.length ? withV3.reduce((a, s) => a + s.metrics.baselines.v3.optA_perceptual_loss, 0) / withV3.length : null;
  const avgV3V1 = withV3.length ? withV3.reduce((a, s) => a + s.metrics.baselines.v3.v1_comparable_loss, 0) / withV3.length : null;
  const avgSmErrA = DATA.reduce((a, s) => a + Math.abs((s.residual_diagnostics?.stereo_side_mid_rebuilt ?? 0) - (s.residual_diagnostics?.stereo_side_mid_orig ?? 0)), 0) / DATA.length;
  const avgSmErrV3 = withV3.length ? withV3.reduce((a, s) => a + Math.abs((s.metrics.baselines.v3.stereo_side_mid_rebuilt ?? 0) - (s.residual_diagnostics?.stereo_side_mid_orig ?? 0)), 0) / withV3.length : null;

  bar.innerHTML = `
    <div class="stat-card"><div class="lbl">Clips Rendered</div><div class="val">${DATA.length} / 5</div><div class="subv">Updated live after every clip</div></div>
    <div class="stat-card"><div class="lbl">Avg Perceptual Mel+Side Loss</div><div class="val">${avgOptA.toFixed(4)}</div><div class="subv">${avgV3OptA !== null ? `vs Synth-Match v3: ${avgV3OptA.toFixed(4)} (${((avgOptA - avgV3OptA) / avgV3OptA * 100).toFixed(1)}%)` : "v3 baseline N/A"}</div></div>
    <div class="stat-card"><div class="lbl">Avg v1-Comparable STFT Loss</div><div class="val">${avgV1.toFixed(4)}</div><div class="subv">${avgV3V1 !== null ? `vs Synth-Match v3: ${avgV3V1.toFixed(4)} (${((avgV1 - avgV3V1) / avgV3V1 * 100).toFixed(1)}%)` : "v3 baseline N/A"}</div></div>
    <div class="stat-card"><div class="lbl">Avg Stereo Side/Mid Error</div><div class="val">${avgSmErrA.toFixed(3)}</div><div class="subv">${avgSmErrV3 !== null ? `vs Synth-Match v3: ${avgSmErrV3.toFixed(3)} (closer to 0 = truer width)` : "Lower is truer width"}</div></div>
  `;
}

function makeDistortionCurve(amount) {
  const k = amount * 65, n = 2048, curve = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const x = (i * 2) / n - 1;
    curve[i] = k < 0.01 ? x : Math.tanh(x * (1 + k * 0.25)) / Math.tanh(1 + k * 0.25);
  }
  return curve;
}

function makeReverbIR(ctx, dur = 1.6, decay = 2.6) {
  const len = Math.floor(ctx.sampleRate * dur);
  const buf = ctx.createBuffer(2, len, ctx.sampleRate);
  for (let ch = 0; ch < 2; ch++) {
    const d = buf.getChannelData(ch);
    for (let i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / len, decay);
  }
  return buf;
}

function interpBeat(times, vals, t) {
  if (!times || times.length === 0) return 1000;
  if (t <= times[0]) return vals[0];
  const last = times.length - 1;
  if (t >= times[last]) return vals[last];
  for (let i = 0; i < last; i++) {
    if (t >= times[i] && t <= times[i + 1]) {
      const f = (t - times[i]) / Math.max(1e-6, times[i + 1] - times[i]);
      return vals[i] * (1 - f) + vals[i + 1] * f;
    }
  }
  return vals[last];
}

function createLivePlayground(song, onTimeUpdate, stopOtherAudio) {
  const box = document.createElement("div");
  box.className = "playground";
  const durS = song.dur;
  const leadBp = song.synths[0]?.base_patch || {};
  const leadSc = leadBp.sidechain?.depth ?? 0.12;
  const leadDelay = leadBp.delay?.wet ?? 0.14;
  const leadDet = leadBp.unison_detune_cents ?? 16.0;

  const state = {
    lpOffsetOct: 0.0, resonance: 2.0, fmDepth: 0.0, fmRatio: 3.5,
    detuneCents: Math.min(42, leadDet), envScale: 1.0, drive: 0.12, delayWet: Math.min(0.6, leadDelay),
    reverbWet: 0.22, sidechainDepth: Math.min(0.85, leadSc),
    followCurves: true, drumsOn: true, vocalOn: Boolean(song.audio_files.vocal_only), playing: false,
  };

  box.innerHTML = `
    <div class="pg-head">
      <h3>Live WebAudio 2D Wavetable Playground — Tweak Learned Harmonic Tables &amp; Rack in Real Time</h3>
      <div class="btn-group">
        <button class="live-btn" data-role="toggle">▶ Play Live 2D Wavetable</button>
        <button data-preset="matched">Reset: Match</button>
        <button data-preset="dx7">DX7 FM</button>
        <button data-preset="acid">Acid 303</button>
        <button data-preset="trance">Trance Supersaw</button>
        <button data-preset="juno">Juno-84</button>
        <button data-preset="pluck">Razor Pluck</button>
        <button data-preset="pad">Cathedral Pad</button>
      </div>
    </div>
    <div class="pg-toggles">
      <label><input type="checkbox" data-chk="followCurves" checked /> Follow Learned Build Curves</label>
      <label><input type="checkbox" data-chk="drumsOn" checked /> Orig Drums</label>
      ${song.audio_files.vocal_only ? `<label><input type="checkbox" data-chk="vocalOn" checked /> Orig Vocal</label>` : ""}
      <span style="margin-left:auto" data-role="status">Ready · uses each track's learned PeriodicWave harmonics!</span>
    </div>
    <div class="pg-grid">
      <div class="knob"><div class="knob-top"><span>LP Cutoff Offset</span><b data-val="lpOffsetOct">0.0 oct</b></div><input type="range" data-k="lpOffsetOct" min="-3.0" max="3.0" step="0.05" value="0.0" /></div>
      <div class="knob"><div class="knob-top"><span>Filter Resonance (Q)</span><b data-val="resonance">2.0</b></div><input type="range" data-k="resonance" min="0.5" max="16.0" step="0.2" value="2.0" /></div>
      <div class="knob"><div class="knob-top"><span>Post-WT DX7 FM Depth</span><b data-val="fmDepth">0%</b></div><input type="range" data-k="fmDepth" min="0" max="1" step="0.02" value="0" /></div>
      <div class="knob"><div class="knob-top"><span>FM Ratio</span><b data-val="fmRatio">3.5:1</b></div><input type="range" data-k="fmRatio" min="1" max="14" step="0.5" value="3.5" /></div>
      <div class="knob"><div class="knob-top"><span>Unison Detune</span><b data-val="detuneCents">16¢</b></div><input type="range" data-k="detuneCents" min="0" max="42" step="1" value="16" /></div>
      <div class="knob"><div class="knob-top"><span>Decay / Gate Scale</span><b data-val="envScale">1.0×</b></div><input type="range" data-k="envScale" min="0.25" max="2.5" step="0.05" value="1.0" /></div>
      <div class="knob"><div class="knob-top"><span>Saturation Drive</span><b data-val="drive">12%</b></div><input type="range" data-k="drive" min="0" max="1" step="0.02" value="0.12" /></div>
      <div class="knob"><div class="knob-top"><span>Tempo Delay Mix</span><b data-val="delayWet">14%</b></div><input type="range" data-k="delayWet" min="0" max="0.65" step="0.02" value="0.14" /></div>
      <div class="knob"><div class="knob-top"><span>Reverb Wash</span><b data-val="reverbWet">22%</b></div><input type="range" data-k="reverbWet" min="0" max="0.85" step="0.02" value="0.22" /></div>
      <div class="knob"><div class="knob-top"><span>Sidechain Pump</span><b data-val="sidechainDepth">12%</b></div><input type="range" data-k="sidechainDepth" min="0" max="0.90" step="0.02" value="0.12" /></div>
    </div>
  `;

  const toggleBtn = box.querySelector('[data-role="toggle"]');
  const statusEl = box.querySelector('[data-role="status"]');
  let ctx = null, notesData = null, drumsBuf = null, vocalBuf = null;
  let drumsSrc = null, vocalSrc = null, drumsGain = null, vocalGain = null;
  let masterFilterLP = null, masterFilterHP = null, masterShaper = null;
  let delayWetGain = null, dryGain = null, revGain = null, sidechainGain = null;
  let schedTimer = null, rafId = null, startWall = 0, nextIdxByTrack = {};
  const synthByName = Object.fromEntries(song.synths.map(s => [s.name, s]));
  const periodicWaves = {};

  function getPeriodicWave(trName, regKey) {
    const k = `${trName}:${regKey}`;
    if (periodicWaves[k]) return periodicWaves[k];
    const syn = synthByName[trName];
    const prof = syn?.wavetable_summary?.profiles_h16?.[regKey] || [1, 0.5, 0.33, 0.25, 0.2, 0.16, 0.14, 0.12];
    const real = new Float32Array(prof.length + 1);
    const imag = new Float32Array(prof.length + 1);
    for (let i = 0; i < prof.length; i++) imag[i + 1] = prof[i];
    periodicWaves[k] = ctx.createPeriodicWave(real, imag, { disableNormalization: false });
    return periodicWaves[k];
  }

  function syncUI() {
    for (const inp of box.querySelectorAll('input[data-k]')) {
      const k = inp.dataset.k;
      inp.value = state[k];
      const vEl = box.querySelector(`[data-val="${k}"]`);
      if (k === "lpOffsetOct") vEl.textContent = `${state[k] >= 0 ? "+" : ""}${Number(state[k]).toFixed(2)} oct`;
      else if (k === "resonance") vEl.textContent = Number(state[k]).toFixed(1);
      else if (["fmDepth", "drive", "reverbWet", "delayWet", "sidechainDepth"].includes(k)) vEl.textContent = `${Math.round(state[k] * 100)}%`;
      else if (k === "fmRatio") vEl.textContent = `${Number(state[k]).toFixed(1).replace(".0","")}:1`;
      else if (k === "detuneCents") vEl.textContent = `${Math.round(state[k])}¢`;
      else if (k === "envScale") vEl.textContent = `${Number(state[k]).toFixed(2)}×`;
    }
    for (const chk of box.querySelectorAll('input[data-chk]')) chk.checked = !!state[chk.dataset.chk];
    applyLiveFX();
  }

  function applyLiveFX() {
    if (!ctx || !state.playing) return;
    const now = ctx.currentTime;
    const songT = Math.max(0, Math.min(durS, now - startWall));
    const leadSyn = song.synths[0];
    let lpHz = leadSyn ? leadSyn.base_patch.base_lp_hz : 4500;
    let hpHz = 35;
    if (leadSyn && state.followCurves) {
      lpHz = interpBeat(leadSyn.curves.beat_times, leadSyn.curves.lp_cutoff_hz, songT);
      hpHz = interpBeat(leadSyn.curves.beat_times, leadSyn.curves.hp_cutoff_hz, songT);
    }
    lpHz = Math.max(60, Math.min(11500, lpHz * Math.pow(2, state.lpOffsetOct)));
    if (masterFilterLP) { masterFilterLP.frequency.setTargetAtTime(lpHz, now, 0.03); masterFilterLP.Q.setTargetAtTime(state.resonance, now, 0.03); }
    if (masterFilterHP) masterFilterHP.frequency.setTargetAtTime(Math.max(22, Math.min(4000, hpHz)), now, 0.03);
    if (masterShaper) masterShaper.curve = makeDistortionCurve(state.drive);
    if (delayWetGain) delayWetGain.gain.setTargetAtTime(state.delayWet, now, 0.04);
    if (revGain) revGain.gain.setTargetAtTime(state.reverbWet, now, 0.04);
    if (dryGain) dryGain.gain.setTargetAtTime(1.0 - 0.3 * state.reverbWet, now, 0.04);
    if (sidechainGain) {
      const beatS = 60.0 / (song.bpm || 120.0);
      const phase = (songT % beatS) / beatS;
      sidechainGain.gain.setTargetAtTime(Math.max(0.05, 1.0 - state.sidechainDepth * Math.exp(-phase / 0.28)), now, 0.012);
    }
    if (drumsGain) drumsGain.gain.setTargetAtTime(state.drumsOn ? 0.92 : 0.0, now, 0.03);
    if (vocalGain) vocalGain.gain.setTargetAtTime(state.vocalOn ? 0.92 : 0.0, now, 0.03);
  }

  function triggerNote(trName, note, when) {
    const [st, dur, pitch, vel] = note;
    const syn = synthByName[trName];
    const bp = syn ? syn.base_patch : null;
    const f0 = 440 * Math.pow(2, (pitch - 69) / 12);
    const anchors = syn?.wavetable_summary?.register_anchors_midi || [40, 54, 67];
    const regKey = pitch <= (anchors[0] + anchors[1]) * 0.5 ? "low_sustain" : (pitch >= (anchors[1] + anchors[2]) * 0.5 ? "high_sustain" : "mid_sustain");
    const pw = getPeriodicWave(trName, regKey);

    const atk = Math.max(0.004, (bp ? bp.amp_adsr_s.attack : 0.01) * Math.min(1.5, state.envScale));
    const rel = Math.max(0.03, (bp ? bp.amp_adsr_s.release : 0.14) * state.envScale);
    const playDur = Math.max(0.04, dur * state.envScale);
    const trackGain = syn && state.followCurves ? interpBeat(syn.curves.beat_times, syn.curves.gain, st) : (syn ? syn.curves.gain[0] : 0.25);

    const env = ctx.createGain();
    const peak = Math.min(0.45, Math.max(0.03, vel * trackGain * 1.15));
    env.gain.setValueAtTime(0.0001, when);
    env.gain.linearRampToValueAtTime(peak, when + atk);
    env.gain.exponentialRampToValueAtTime(Math.max(0.001, peak * (bp ? Math.max(0.15, bp.amp_adsr_s.sustain) : 0.45)), when + atk + Math.min(0.25, playDur));
    env.gain.setValueAtTime(Math.max(0.001, env.gain.value), when + playDur);
    env.gain.exponentialRampToValueAtTime(0.0001, when + playDur + rel);
    env.connect(masterFilterLP);

    for (const det of [-state.detuneCents, 0, state.detuneCents]) {
      const o = ctx.createOscillator();
      o.setPeriodicWave(pw);
      o.frequency.setValueAtTime(f0, when);
      o.detune.setValueAtTime(det, when);
      if (state.fmDepth > 0.02) {
        const mod = ctx.createOscillator(), mg = ctx.createGain();
        mod.type = "sine";
        mod.frequency.setValueAtTime(f0 * state.fmRatio, when);
        const md = f0 * 4.2 * state.fmDepth;
        mg.gain.setValueAtTime(md, when);
        mg.gain.exponentialRampToValueAtTime(Math.max(8, md * 0.15), when + Math.min(0.25, playDur + 0.05));
        mod.connect(mg); mg.connect(o.frequency);
        mod.start(when); mod.stop(when + playDur + rel + 0.03);
      }
      const og = ctx.createGain(); og.gain.value = 0.36;
      o.connect(og); og.connect(env);
      o.start(when); o.stop(when + playDur + rel + 0.03);
    }
  }

  function scheduleChunk() {
    if (!state.playing || !ctx || !notesData) return;
    const songT = ctx.currentTime - startWall;
    if (songT >= durS) { stop(); return; }
    for (const [trName, list] of Object.entries(notesData)) {
      let idx = nextIdxByTrack[trName] || 0;
      while (idx < list.length && list[idx][0] <= songT + 0.18) {
        if (list[idx][0] >= songT - 0.02) triggerNote(trName, list[idx], startWall + list[idx][0]);
        idx++;
      }
      nextIdxByTrack[trName] = idx;
    }
    applyLiveFX();
  }

  function stop() {
    state.playing = false;
    toggleBtn.textContent = "▶ Play Live 2D Wavetable";
    toggleBtn.classList.remove("playing");
    if (schedTimer) { clearInterval(schedTimer); schedTimer = null; }
    if (rafId) { cancelAnimationFrame(rafId); rafId = null; }
    try { if (drumsSrc) drumsSrc.stop(); } catch {}
    try { if (vocalSrc) vocalSrc.stop(); } catch {}
    drumsSrc = null; vocalSrc = null;
    statusEl.textContent = "Stopped";
  }

  async function start() {
    stopOtherAudio();
    if (!ctx) ctx = new (window.AudioContext || window.webkitAudioContext)();
    if (ctx.state === "suspended") await ctx.resume();
    statusEl.textContent = "Loading notes & stems…";
    if (!notesData) notesData = await (await fetch(`${song.song_id}/${song.notes_file}`)).json();
    if (!drumsBuf && song.audio_files.drums_only) drumsBuf = await ctx.decodeAudioData(await (await fetch(`${song.song_id}/${song.audio_files.drums_only}`)).arrayBuffer());
    if (!vocalBuf && song.audio_files.vocal_only) vocalBuf = await ctx.decodeAudioData(await (await fetch(`${song.song_id}/${song.audio_files.vocal_only}`)).arrayBuffer());

    masterFilterLP = ctx.createBiquadFilter(); masterFilterLP.type = "lowpass";
    masterFilterHP = ctx.createBiquadFilter(); masterFilterHP.type = "highpass";
    masterShaper = ctx.createWaveShaper(); masterShaper.oversample = "2x";
    const beatS = 60.0 / (song.bpm || 120.0);
    const delayNode = ctx.createDelay(2.0); delayNode.delayTime.value = beatS * 0.75;
    const delayFb = ctx.createGain(); delayFb.gain.value = 0.35;
    const delayDamp = ctx.createBiquadFilter(); delayDamp.type = "lowpass"; delayDamp.frequency.value = 3600;
    delayWetGain = ctx.createGain(); dryGain = ctx.createGain(); revGain = ctx.createGain(); sidechainGain = ctx.createGain();
    const conv = ctx.createConvolver(); conv.buffer = makeReverbIR(ctx, 1.5, 2.5);
    const outComp = ctx.createDynamicsCompressor(); outComp.threshold.value = -8; outComp.ratio.value = 4;

    masterFilterLP.connect(masterFilterHP); masterFilterHP.connect(masterShaper);
    masterShaper.connect(delayNode); delayNode.connect(delayDamp); delayDamp.connect(delayFb); delayFb.connect(delayNode); delayDamp.connect(delayWetGain);
    masterShaper.connect(dryGain); masterShaper.connect(conv); conv.connect(revGain);
    dryGain.connect(sidechainGain); delayWetGain.connect(sidechainGain); revGain.connect(sidechainGain);
    sidechainGain.connect(outComp); outComp.connect(ctx.destination);

    startWall = ctx.currentTime + 0.08;
    if (drumsBuf) {
      drumsSrc = ctx.createBufferSource(); drumsSrc.buffer = drumsBuf;
      drumsGain = ctx.createGain(); drumsGain.gain.value = state.drumsOn ? 0.92 : 0.0;
      drumsSrc.connect(drumsGain); drumsGain.connect(outComp); drumsSrc.start(startWall);
    }
    if (vocalBuf) {
      vocalSrc = ctx.createBufferSource(); vocalSrc.buffer = vocalBuf;
      vocalGain = ctx.createGain(); vocalGain.gain.value = state.vocalOn ? 0.92 : 0.0;
      vocalSrc.connect(vocalGain); vocalGain.connect(outComp); vocalSrc.start(startWall);
    }

    nextIdxByTrack = {}; state.playing = true;
    toggleBtn.textContent = "■ Stop Live Synth"; toggleBtn.classList.add("playing");
    statusEl.textContent = "Live playing — drag any slider!";
    applyLiveFX();
    schedTimer = setInterval(scheduleChunk, 35);
    function tick() {
      if (!state.playing) return;
      const tNow = Math.max(0, Math.min(durS, ctx.currentTime - startWall));
      applyLiveFX(); onTimeUpdate(tNow);
      rafId = requestAnimationFrame(tick);
    }
    rafId = requestAnimationFrame(tick);
  }

  toggleBtn.onclick = () => { if (state.playing) stop(); else start(); };
  for (const inp of box.querySelectorAll('input[data-k]')) inp.oninput = () => { state[inp.dataset.k] = parseFloat(inp.value); syncUI(); };
  for (const chk of box.querySelectorAll('input[data-chk]')) chk.onchange = () => { state[chk.dataset.chk] = chk.checked; syncUI(); };

  const PRESETS = {
    matched: { lpOffsetOct: 0.0, resonance: 2.0, fmDepth: 0.0, fmRatio: 3.5, detuneCents: Math.min(42, leadDet), envScale: 1.0, drive: 0.12, delayWet: Math.min(0.6, leadDelay), reverbWet: 0.22, sidechainDepth: Math.min(0.85, leadSc), followCurves: true },
    dx7:     { lpOffsetOct: 1.1, resonance: 1.1, fmDepth: 0.88, fmRatio: 3.5, detuneCents: 6, envScale: 0.85, drive: 0.08, delayWet: 0.16, reverbWet: 0.34, sidechainDepth: 0.06, followCurves: true },
    acid:    { lpOffsetOct: -1.9, resonance: 14.0, fmDepth: 0.0, fmRatio: 2.0, detuneCents: 3, envScale: 0.55, drive: 0.78, delayWet: 0.26, reverbWet: 0.16, sidechainDepth: 0.25, followCurves: true },
    trance:  { lpOffsetOct: 0.9, resonance: 2.6, fmDepth: 0.0, fmRatio: 2.0, detuneCents: 32, envScale: 1.05, drive: 0.24, delayWet: 0.26, reverbWet: 0.44, sidechainDepth: 0.78, followCurves: true },
    juno:    { lpOffsetOct: -0.9, resonance: 4.0, fmDepth: 0.0, fmRatio: 2.0, detuneCents: 18, envScale: 1.35, drive: 0.28, delayWet: 0.28, reverbWet: 0.36, sidechainDepth: 0.10, followCurves: true },
    pluck:   { lpOffsetOct: -0.7, resonance: 3.8, fmDepth: 0.45, fmRatio: 2.0, detuneCents: 10, envScale: 0.35, drive: 0.14, delayWet: 0.38, reverbWet: 0.22, sidechainDepth: 0.50, followCurves: true },
    pad:     { lpOffsetOct: -0.5, resonance: 1.8, fmDepth: 0.0, fmRatio: 2.0, detuneCents: 22, envScale: 2.35, drive: 0.08, delayWet: 0.20, reverbWet: 0.72, sidechainDepth: 0.0, followCurves: true },
  };
  for (const pb of box.querySelectorAll('button[data-preset]')) pb.onclick = () => { Object.assign(state, PRESETS[pb.dataset.preset]); syncUI(); };

  syncUI();
  return { el: box, stop };
}

function drawWavetableProfile(canvas, profiles) {
  const ctx = canvas.getContext("2d");
  const W = canvas.width, H = canvas.height;
  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = "#10141d";
  ctx.fillRect(0, 0, W, H);

  const series = [
    { key: "low_sustain", color: "#818cf8", label: "Low-Sus" },
    { key: "mid_attack", color: "#fbbf24", label: "Mid-Atk" },
    { key: "mid_sustain", color: "#38bdf8", label: "Mid-Sus" },
    { key: "high_attack", color: "#f472b6", label: "Hi-Atk" },
  ];
  const nH = 16;
  const padL = 8, padR = 8, padT = 16, padB = 12;
  const gw = (W - padL - padR) / nH;

  let maxV = 0.05;
  for (const s of series) for (const v of (profiles[s.key] || [])) maxV = Math.max(maxV, v);

  for (let h = 0; h < nH; h++) {
    const x0 = padL + h * gw;
    for (let si = 0; si < series.length; si++) {
      const vals = profiles[series[si].key] || [];
      const v = (vals[h] || 0) / maxV;
      const bh = v * (H - padT - padB);
      ctx.fillStyle = series[si].color;
      ctx.fillRect(x0 + si * (gw / 4.4) + 1, H - padB - bh, Math.max(2, gw / 4.8), bh);
    }
    ctx.fillStyle = "#64748b";
    ctx.font = "9px ui-monospace, monospace";
    if (h % 2 === 0) ctx.fillText(`H${h+1}`, x0 + 2, H - 2);
  }
  let lx = 8;
  ctx.font = "10px sans-serif";
  for (const s of series) {
    ctx.fillStyle = s.color;
    ctx.fillRect(lx, 4, 8, 8);
    ctx.fillStyle = "#cbd5e1";
    ctx.fillText(s.label, lx + 11, 12);
    lx += 68;
  }
}

function createSongCard(song) {
  const card = document.createElement("section");
  card.className = "card";
  const durS = song.dur;

  const sources = {};
  for (const [key, label] of ORIG_LABELS) {
    if (song.audio_files[key]) sources[key] = { label, url: resolveUrl(song.song_id, song.audio_files[key]), group: "orig" };
  }
  for (const [key, label] of OPTA_LABELS) {
    if (song.audio_files[key]) sources[key] = { label, url: resolveUrl(song.song_id, song.audio_files[key]), group: "optA" };
  }
  for (const [key, label] of V3_LABELS) {
    if (song.audio_files[key]) sources[key] = { label, url: resolveUrl(song.song_id, song.audio_files[key]), group: "v3" };
  }
  for (const [pkey, info] of Object.entries(song.remixes || {})) {
    const synF = info.synths_file || info.file;
    if (synF) sources[`potion_syn:${pkey}`] = { label: `${info.label}`, url: resolveUrl(song.song_id, synF), group: "potion_syn" };
    if (info.drums_file) sources[`potion_dr:${pkey}`] = { label: `${info.label} (+Drums)`, url: resolveUrl(song.song_id, info.drums_file), group: "potion_dr" };
    if (info.full_file) sources[`potion_full:${pkey}`] = { label: `${info.label} (Full)`, url: resolveUrl(song.song_id, info.full_file), group: "potion_full" };
  }
  for (const syn of song.synths || []) {
    if (syn.audio_file) sources[`solo:${syn.name}`] = { label: `Solo: ${syn.name}`, url: resolveUrl(song.song_id, syn.audio_file), group: "solo" };
  }

  let currentKey = sources.rebuilt_with_drums ? "rebuilt_with_drums" : Object.keys(sources)[0];
  const audio = new Audio(sources[currentKey].url);
  audio.preload = "auto";
  let isPlaying = false, livePlayhead = 0, pgCtrl = null;

  const ctrl = {
    stop() { audio.pause(); isPlaying = false; playBtn.textContent = "Play"; if (pgCtrl) pgCtrl.stop(); }
  };
  activeControllers.push(ctrl);

  const m = song.metrics;
  const v3b = m.baselines?.v3 || null;
  const diag = song.residual_diagnostics || {};
  const env5 = diag.env_5ms_l1 || {};

  const v3LossCmp = v3b ? ` <span class="vtag">(v3: ${v3b.optA_perceptual_loss})</span>` : "";
  const v3V1Cmp = v3b ? ` <span class="vtag">(v3: ${v3b.v1_comparable_loss})</span>` : "";
  const smV3 = v3b ? ` · v3 <b>${v3b.stereo_side_mid_rebuilt}</b>` : "";

  const droppedPills = (song.dropped_tracks || []).map(
    st => `<div class="pill dropped">Dropped Vocal Bleed: <b>${st.track_name}</b> (${st.dropped_vocal_bleed}/${st.deflammed_count})</div>`
  ).join("");

  card.innerHTML = `
    <div class="card-head">
      <div>
        <h2>${song.title} <span class="eng-badge">Option A · 2D Wavetable</span></h2>
        <p class="sub">${song.subtitle} · ${durS.toFixed(1)}s @ ${song.bpm} BPM (drum-est ${song.measured_drum_bpm} BPM) · ${song.kick_hits_detected} kicks · fitted in ${song.wall_time_s}s</p>
      </div>
      <div class="metrics">
        <div class="pill">Perceptual Loss: <b>${m.final_optA_loss}</b>${v3LossCmp}</div>
        <div class="pill">v1-Eq Loss: <b>${m.final_v1_comparable_loss}</b>${v3V1Cmp}</div>
        <div class="pill diag">Stereo Side/Mid: Orig <b>${diag.stereo_side_mid_orig}</b> · Opt-A <b>${diag.stereo_side_mid_rebuilt}</b>${smV3}</div>
        <div class="pill">Brightness r: <b>${m.spectral_centroid_corr}</b></div>
        <div class="pill diag">On-Comb SC: <b>${diag.on_comb_sc}</b> · 5ms Env: <b>${env5.low}/${env5.mid}/${env5.high}</b></div>
        ${droppedPills}
      </div>
    </div>
  `;

  const transport = document.createElement("div");
  transport.className = "transport";
  const playBtn = document.createElement("button");
  playBtn.className = "play-btn"; playBtn.textContent = "Play";
  playBtn.onclick = () => {
    if (isPlaying) { audio.pause(); isPlaying = false; playBtn.textContent = "Play"; }
    else { for (const c of activeControllers) if (c !== ctrl) c.stop(); if (pgCtrl) pgCtrl.stop(); audio.play(); isPlaying = true; playBtn.textContent = "Pause"; }
  };

  const origGroup = document.createElement("div"); origGroup.className = "btn-group"; origGroup.innerHTML = `<span class="btn-label">Original</span>`;
  const optAGroup = document.createElement("div"); optAGroup.className = "btn-group"; optAGroup.innerHTML = `<span class="btn-label">Option A (2D WT)</span>`;
  const v3Group = document.createElement("div"); v3Group.className = "btn-group"; v3Group.innerHTML = `<span class="btn-label">Synth-Match v3</span>`;
  const soloGroup = document.createElement("div"); soloGroup.className = "btn-group"; soloGroup.innerHTML = `<span class="btn-label">Per-Track Solos</span>`;
  const potionFullGroup = document.createElement("div"); potionFullGroup.className = "btn-group"; potionFullGroup.innerHTML = `<span class="btn-label">Potions (Full Mix)</span>`;
  const potionSynGroup = document.createElement("div"); potionSynGroup.className = "btn-group"; potionSynGroup.innerHTML = `<span class="btn-label">Potions (Synths)</span>`;
  const potionDrGroup = document.createElement("div"); potionDrGroup.className = "btn-group"; potionDrGroup.innerHTML = `<span class="btn-label">Potions (+Drums)</span>`;

  const allButtons = {};
  function switchTrack(key) {
    if (key === currentKey) return;
    if (pgCtrl) pgCtrl.stop();
    const t = audio.currentTime, wasPlaying = isPlaying;
    currentKey = key;
    for (const [k, b] of Object.entries(allButtons)) b.classList.toggle("active", k === key);
    audio.src = sources[key].url;
    audio.addEventListener("loadedmetadata", () => {
      audio.currentTime = Math.min(t, Math.max(0, (audio.duration || durS) - 0.05));
      if (wasPlaying) audio.play();
    }, { once: true });
    audio.load();
  }

  for (const [key, info] of Object.entries(sources)) {
    const b = document.createElement("button");
    b.textContent = info.label;
    if (info.group === "orig") b.classList.add("orig-btn");
    if (info.group === "v3") b.classList.add("v3-btn");
    if (info.group.startsWith("potion")) b.classList.add("remix-btn");
    if (key === currentKey) b.classList.add("active");
    b.onclick = () => switchTrack(key);
    allButtons[key] = b;
    if (info.group === "orig") origGroup.appendChild(b);
    else if (info.group === "optA") optAGroup.appendChild(b);
    else if (info.group === "v3") v3Group.appendChild(b);
    else if (info.group === "solo") soloGroup.appendChild(b);
    else if (info.group === "potion_full") potionFullGroup.appendChild(b);
    else if (info.group === "potion_syn") potionSynGroup.appendChild(b);
    else if (info.group === "potion_dr") potionDrGroup.appendChild(b);
  }

  const seekRow = document.createElement("div"); seekRow.className = "seek-row";
  const slider = document.createElement("input");
  slider.type = "range"; slider.min = 0; slider.max = durS; slider.step = 0.05; slider.value = 0;
  const tc = document.createElement("span"); tc.className = "timecode"; tc.textContent = `0:00.0 / ${fmtTime(durS)}`;
  slider.oninput = () => { audio.currentTime = parseFloat(slider.value); livePlayhead = parseFloat(slider.value); drawAll(); };

  seekRow.append(playBtn, slider, tc);
  transport.append(seekRow, origGroup, optAGroup);
  if (v3Group.children.length > 1) transport.appendChild(v3Group);
  if (soloGroup.children.length > 1) transport.appendChild(soloGroup);
  if (potionFullGroup.children.length > 1) transport.appendChild(potionFullGroup);
  if (potionSynGroup.children.length > 1) transport.appendChild(potionSynGroup);
  if (potionDrGroup.children.length > 1) transport.appendChild(potionDrGroup);
  card.appendChild(transport);

  if (song.notes_file) {
    pgCtrl = createLivePlayground(
      song,
      (t) => { livePlayhead = t; slider.value = t; tc.textContent = `${fmtTime(t)} / ${fmtTime(durS)}`; drawAll(t); },
      () => { for (const c of activeControllers) c.stop(); }
    );
    card.appendChild(pgCtrl.el);
  }

  const chartsGrid = document.createElement("div"); chartsGrid.className = "charts-grid";
  const drawFns = [];
  function addChart(titleHtml, legendHtml, drawSeriesFn) {
    const box = document.createElement("div"); box.className = "chart-box";
    box.innerHTML = `<div class="chart-title"><span>${titleHtml}</span><div class="legend">${legendHtml}</div></div>`;
    const canvas = document.createElement("canvas"); canvas.width = 1100; canvas.height = 145;
    canvas.onclick = (e) => {
      const rect = canvas.getBoundingClientRect();
      const frac = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
      audio.currentTime = frac * durS; livePlayhead = frac * durS; drawAll();
    };
    box.appendChild(canvas); chartsGrid.appendChild(box);
    drawFns.push((tOverride) => drawChartCanvas(canvas, song, tOverride ?? (audio.currentTime || livePlayhead || 0), drawSeriesFn));
  }

  const csOrig = song.centroid_series.orig_hz || [];
  const csTimes = csOrig.map((_, i) => (i / Math.max(1, csOrig.length - 1)) * durS);
  addChart(
    `<b>Spectral Brightness Tracking (Hz)</b> — Shaded green = vocal-less spans`,
    `<span><i class="dot" style="background:${COLORS.orig}"></i>Orig Melodic</span><span><i class="dot" style="background:${COLORS.reb}"></i>Option A 2D Wavetable</span>`,
    (ctx, xOf, yOf) => {
      const o = csOrig, r = song.centroid_series.rebuilt_hz || [];
      const ymax = Math.max(...o, ...r, 800) * 1.1;
      plotLine(ctx, csTimes, o, xOf, v => yOf(v / ymax), COLORS.orig, 2.0, [5, 4]);
      plotLine(ctx, csTimes, r, xOf, v => yOf(v / ymax), COLORS.reb, 2.4);
      return [`${Math.round(ymax)} Hz`, `${Math.round(ymax/2)} Hz`, "0 Hz"];
    }
  );

  for (const syn of song.synths) {
    const c = syn.curves;
    addChart(
      `<b>${syn.name}</b> (2D Wavetable M=${syn.n_tables} × H=${syn.n_harmonics}) — Learned Beat-Synced Automation Curves`,
      `<span><i class="dot" style="background:${COLORS.lp}"></i>LP Cutoff</span>` +
      `<span><i class="dot" style="background:${COLORS.hp}"></i>HP Cutoff</span>` +
      `<span><i class="dot" style="background:${COLORS.res}"></i>Res</span>` +
      `<span><i class="dot" style="background:${COLORS.delay}"></i>Delay</span>` +
      `<span><i class="dot" style="background:${COLORS.rev}"></i>Reverb</span>` +
      `<span><i class="dot" style="background:${COLORS.gain}"></i>Gain</span>`,
      (ctx, xOf, yOf) => {
        const ts = c.beat_times;
        const logNorm = (v, lo, hi) => (Math.log2(Math.max(lo, v)) - Math.log2(lo)) / (Math.log2(hi) - Math.log2(lo));
        plotLine(ctx, ts, c.lp_cutoff_hz, xOf, v => yOf(logNorm(v, 35, 11000)), COLORS.lp, 2.5);
        plotLine(ctx, ts, c.hp_cutoff_hz, xOf, v => yOf(logNorm(v, 20, 4000)), COLORS.hp, 1.9);
        plotLine(ctx, ts, c.resonance, xOf, v => yOf(v), COLORS.res, 1.6, [3, 3]);
        if (c.delay_wet) plotLine(ctx, ts, c.delay_wet, xOf, v => yOf(v / 0.65), COLORS.delay, 1.7);
        plotLine(ctx, ts, c.reverb_wet, xOf, v => yOf(v / 0.75), COLORS.rev, 1.8);
        const gmax = Math.max(...c.gain, 0.05) * 1.15;
        plotLine(ctx, ts, c.gain, xOf, v => yOf(v / gmax), COLORS.gain, 1.5, [6, 3]);
        return ["High / 10kHz", "Mid / 750Hz", "Low / 35Hz"];
      }
    );
  }
  card.appendChild(chartsGrid);

  const patches = document.createElement("div"); patches.className = "patches";
  for (const syn of song.synths) {
    const bp = syn.base_patch, st = syn.snap_stats || {}, ws = syn.wavetable_summary || {};
    const lpMin = Math.min(...syn.curves.lp_cutoff_hz).toFixed(0), lpMax = Math.max(...syn.curves.lp_cutoff_hz).toFixed(0);
    const dl = bp.delay || {}, sc = bp.sidechain || {}, tr = bp.transient || {};
    const pc = document.createElement("div"); pc.className = "patch-card";
    pc.innerHTML = `
      <h3>
        <span>${syn.name} <span class="arch-badge">2D WT (M=${syn.n_tables}, H=${syn.n_harmonics})</span></span>
        <span style="color:var(--muted);font-weight:400">${st.kept_count || 0} notes · τ=${ws.morph_tau_ms ?? "?"}ms</span>
      </h3>
      <canvas class="wt-canvas" width="380" height="74"></canvas>
      <div class="kv">
        <div class="k">2D Register</div><div class="v">Zones ${(ws.register_anchors_hz||[]).join(" / ")} Hz · Gain ${(ws.register_gain_db||[]).map(x=>`${x>=0?'+':''}${x}dB`).join("/")}</div>
        <div class="k">Harm Centroid</div><div class="v">Low→High: ${(ws.h_centroid_low_vs_high||[]).join(" → ")} · Atk→Sus: ${(ws.h_centroid_atk_vs_sus||[]).join(" → ")}</div>
        <div class="k">Stereo Unison</div><div class="v">Detune ${bp.unison_detune_cents}¢ · Mix ${(bp.unison_mix*100).toFixed(0)}% · Spread ${(bp.stereo_spread*100).toFixed(0)}% · WT-Side ${(bp.wt_side_scale*100).toFixed(0)}%</div>
        <div class="k">16-Band Trans</div><div class="v">Click ${(tr.click_mix*100).toFixed(0)}% (${tr.click_decay_ms}ms) · Body ${(tr.body_mix*100).toFixed(0)}% (${tr.body_decay_ms}ms) · PitchDrop ${tr.pitch_env_semi}st</div>
        <div class="k">Causal OLA LP</div><div class="v">${lpMin}–${lpMax} Hz · Env ${bp.filter_env_oct}oct · Res ${(bp.base_resonance*100).toFixed(0)}% · Air ${bp.air_shelf_db >= 0 ? "+" : ""}${bp.air_shelf_db}dB</div>
        <div class="k">Delay / Rev</div><div class="v">Delay ${((dl.wet||0)*100).toFixed(0)}% (fb ${((dl.feedback||0)*100).toFixed(0)}%) · Rev ${(bp.base_reverb_wet*100).toFixed(0)}% (${bp.reverb_decay_s}s) · Chorus ${(bp.chorus_wet*100).toFixed(0)}%</div>
        <div class="k">Sidechain</div><div class="v">Depth ${((sc.depth||0)*100).toFixed(0)}% · Rel ${sc.release_ms||0}ms · LP duck ${sc.lp_duck_oct||0}oct</div>
      </div>
    `;
    patches.appendChild(pc);
    const wtCanvas = pc.querySelector(".wt-canvas");
    if (wtCanvas && ws.profiles_h16) drawWavetableProfile(wtCanvas, ws.profiles_h16);
  }
  card.appendChild(patches);

  function drawAll(tOverride) {
    const t = tOverride ?? (audio.currentTime || 0);
    slider.value = t;
    tc.textContent = `${fmtTime(t)} / ${fmtTime(durS)}`;
    for (const fn of drawFns) fn(t);
  }

  audio.addEventListener("timeupdate", () => drawAll());
  audio.addEventListener("ended", () => { isPlaying = false; playBtn.textContent = "Play"; });
  setTimeout(() => drawAll(0), 50);
  return card;
}

function plotLine(ctx, xs, ys, xOf, yOf, color, width = 2, dash = []) {
  ctx.save(); ctx.strokeStyle = color; ctx.lineWidth = width; ctx.setLineDash(dash);
  ctx.beginPath();
  for (let i = 0; i < xs.length; i++) {
    const x = xOf(xs[i]), y = yOf(ys[i]);
    if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
  }
  ctx.stroke(); ctx.restore();
}

function drawChartCanvas(canvas, song, curTime, drawSeriesFn) {
  const ctx = canvas.getContext("2d");
  const W = canvas.width, H = canvas.height, padL = 78, padR = 14, padT = 10, padB = 22;
  const durS = song.dur;
  ctx.clearRect(0, 0, W, H); ctx.fillStyle = "#10141d"; ctx.fillRect(0, 0, W, H);
  const xOf = (t) => padL + (t / durS) * (W - padL - padR);
  const yOf = (u) => padT + (1 - Math.max(0, Math.min(1, u))) * (H - padT - padB);

  ctx.fillStyle = "rgba(74, 222, 128, 0.10)";
  for (const [a, b] of song.vocalless_spans || []) ctx.fillRect(xOf(a), padT, xOf(b) - xOf(a), H - padT - padB);

  ctx.strokeStyle = "#222938"; ctx.lineWidth = 1;
  for (const u of [0, 0.5, 1]) { const y = yOf(u); ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(W - padR, y); ctx.stroke(); }
  const stepS = durS > 30 ? 4 : 2;
  ctx.fillStyle = "#7c89a3"; ctx.font = "11px ui-monospace, monospace";
  for (let s = 0; s <= durS; s += stepS) {
    const x = xOf(s); ctx.beginPath(); ctx.moveTo(x, padT); ctx.lineTo(x, H - padB); ctx.stroke();
    ctx.fillText(`${(song.t0 + s).toFixed(0)}s`, x + 3, H - 6);
  }
  const yLabels = drawSeriesFn(ctx, xOf, yOf) || ["1.0", "0.5", "0.0"];
  ctx.fillStyle = "#8c9ab5";
  ctx.fillText(yLabels[0], 6, padT + 10); ctx.fillText(yLabels[1], 6, yOf(0.5) + 4); ctx.fillText(yLabels[2], 6, H - padB - 2);
  const px = xOf(curTime);
  ctx.strokeStyle = "#ffffff"; ctx.lineWidth = 1.5;
  ctx.beginPath(); ctx.moveTo(px, padT); ctx.lineTo(px, H - padB); ctx.stroke();
}

buildSummaryBar();
const root = document.getElementById("root");
for (const song of DATA) root.appendChild(createSongCard(song));
</script>
</body>
</html>
"""


def main() -> None:
    summary_path = OUT_ROOT / "summary.json"
    if not summary_path.is_file():
        print(f"No {summary_path} yet.")
        return
    data = json.loads(summary_path.read_text())
    # Strip bulky raw_state from HTML payload to keep page load instant!
    slim = []
    for song in data:
        s_copy = dict(song)
        s_copy["synths"] = [
            {k: v for k, v in syn.items() if k != "raw_state"}
            for syn in song.get("synths", [])
        ]
        slim.append(s_copy)
    html = HTML_TEMPLATE.replace("__DATA_JSON__", json.dumps(slim))
    out_html = OUT_ROOT / "index.html"
    out_html.write_text(html)
    print(f"Wrote {out_html} ({len(html)/1024:.1f} KB, {len(slim)} clips)", flush=True)


if __name__ == "__main__":
    main()
