"""Build the interactive Tailscale review webpage for Synth-Match v3:
  1. Seamless same-playhead A/B/C/D switching: Original vs v1 vs v2 vs v3 (+Drums, +Vocals, Synths Only, Residual, Solos)
  2. Tier 1 (6-song Dev Matrix including Let Us Dance DX7, Confusion 303, Better Off Alone, No Scrubs) & Tier 2 (Held-Out)
  3. 4-Bucket Residual Diagnostic badges, Drum-measured BPM, Basin-Spread & Accepted Basin-Jump telemetry
  4. 5 PyTorch-rendered v3 Parameter-Tweak Remixes per clip + Live Interactive WebAudio Playground!
"""
from __future__ import annotations

import json
from pathlib import Path

OUT_ROOT = Path("/mnt/storage/holmes-karaoke/tracks/synth-match-v3")

HTML_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Synth-Match v3 — Trap-Fixed Hybrid Basin Search &amp; 6-Song Matrix</title>
<style>
  :root {
    --bg: #0f1117; --panel: #171b24; --panel2: #1e2431; --border: #2a3245;
    --text: #e6ebf5; --muted: #93a0b8; --accent: #6ea8fe; --green: #4ade80;
    --amber: #fbbf24; --pink: #f472b6; --cyan: #22d3ee; --purple: #c084fc;
    --red: #f87171; --teal: #2dd4bf;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; padding: 24px; background: var(--bg); color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    line-height: 1.45;
  }
  .wrap { max-width: 1240px; margin: 0 auto; }
  h1 { margin: 0 0 6px; font-size: 25px; font-weight: 700; }
  .lead { color: var(--muted); margin: 0 0 22px; font-size: 13.5px; }
  .card {
    background: var(--panel); border: 1px solid var(--border);
    border-radius: 12px; padding: 20px; margin-bottom: 26px;
  }
  .card.heldout { border-color: #1e4d4f; }
  .card-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; flex-wrap: wrap; }
  .card h2 { margin: 0 0 4px; font-size: 19px; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .tier-badge {
    font-size: 10.5px; padding: 2px 7px; border-radius: 6px; text-transform: uppercase; letter-spacing: .05em;
    background: #1b2d4a; color: #93c5fd; border: 1px solid #2b4a7a;
  }
  .tier-badge.heldout { background: #133538; color: var(--teal); border-color: #1f5c61; }
  .sub { color: var(--muted); font-size: 13px; margin: 0; }
  .metrics { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 8px; }
  .pill {
    background: var(--panel2); border: 1px solid var(--border);
    border-radius: 8px; padding: 5px 10px; font-size: 12px;
  }
  .pill b { color: var(--green); }
  .pill .vtag { color: var(--amber); font-weight: 600; }
  .pill.diag b { color: var(--cyan); }
  .pill.jump { border-color: #3f2b63; background: #211936; color: #e9d5ff; }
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
  button.play-btn { background: #2563eb; border-color: #3b82f6; font-weight: 600; min-width: 78px; }
  button.play-btn:hover { background: #1d4ed8; }
  button.active { background: #1d4ed8; border-color: var(--accent); color: #fff; font-weight: 600; }
  button.v1-btn { border-color: #78551b; background: #292216; color: #fde68a; }
  button.v1-btn:hover { background: #3b2f1c; }
  button.v1-btn.active { background: #b45309; border-color: var(--amber); color: #fff; }
  button.v2-btn { border-color: #165b59; background: #132c2d; color: #99f6e4; }
  button.v2-btn:hover { background: #193e40; }
  button.v2-btn.active { background: #0d9488; border-color: var(--teal); color: #fff; }
  button.remix-btn { border-color: #4c2d73; background: #261d36; }
  button.remix-btn:hover { background: #35274c; }
  button.remix-btn.active { background: #7c3aed; border-color: var(--purple); color: #fff; }
  button.live-btn { background: #0f766e; border-color: #14b8a6; font-weight: 600; }
  button.live-btn:hover { background: #115e59; }
  button.live-btn.playing { background: #dc2626; border-color: #f87171; }
  .btn-group { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
  .btn-label { font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: .05em; min-width: 102px; }
  .seek-row { display: flex; align-items: center; gap: 10px; width: 100%; }
  input[type=range] { flex: 1; accent-color: var(--accent); cursor: pointer; }
  .timecode { font-variant-numeric: tabular-nums; font-size: 12px; color: var(--muted); min-width: 92px; text-align: right; }

  .playground {
    margin: 14px 0; padding: 14px; border-radius: 10px;
    background: linear-gradient(135deg, #131c2b 0%, #19172b 100%);
    border: 1px solid #304166;
  }
  .pg-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 10px; }
  .pg-head h3 { margin: 0; font-size: 14.5px; color: #93c5fd; }
  .pg-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(195px, 1fr)); gap: 10px 14px; margin-top: 10px; }
  .knob { display: flex; flex-direction: column; gap: 3px; font-size: 12px; }
  .knob-top { display: flex; justify-content: space-between; color: var(--muted); }
  .knob-top b { color: var(--text); font-family: ui-monospace, monospace; font-size: 11.5px; }
  .pg-toggles { display: flex; gap: 12px; flex-wrap: wrap; align-items: center; font-size: 12px; margin-top: 8px; color: var(--muted); }
  .pg-toggles label { display: inline-flex; align-items: center; gap: 5px; cursor: pointer; color: var(--text); }

  .charts-grid { display: grid; grid-template-columns: 1fr; gap: 12px; margin-top: 14px; }
  .chart-box { background: #12161f; border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px; }
  .chart-title { display: flex; justify-content: space-between; align-items: center; font-size: 12px; color: var(--muted); margin-bottom: 6px; flex-wrap: wrap; gap: 8px; }
  .legend { display: flex; gap: 12px; flex-wrap: wrap; font-size: 11px; }
  .legend span { display: inline-flex; align-items: center; gap: 5px; }
  .dot { width: 9px; height: 9px; border-radius: 50%; display: inline-block; }
  canvas { width: 100%; height: 150px; display: block; cursor: pointer; }
  .patches { display: grid; grid-template-columns: repeat(auto-fit, minmax(330px, 1fr)); gap: 12px; margin-top: 14px; }
  .patch-card { background: var(--panel2); border: 1px solid var(--border); border-radius: 10px; padding: 12px; font-size: 12px; }
  .patch-card h3 { margin: 0 0 8px; font-size: 14px; display: flex; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
  .arch-badge { font-size: 11px; background: #1c2a42; color: #93c5fd; border: 1px solid #2e456e; border-radius: 6px; padding: 1px 6px; font-weight: 500; }
  .kv { display: grid; grid-template-columns: auto 1fr; gap: 3px 10px; }
  .kv .k { color: var(--muted); }
  .kv .v { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11.5px; }
  .bar-mini { display: flex; height: 7px; border-radius: 4px; overflow: hidden; margin: 6px 0 8px; background: #0f1117; }
</style>
</head>
<body>
<div class="wrap">
  <h1>Synth-Match v3 — Trap-Fixed Hybrid Basin Search &amp; Multi-Genre Matrix</h1>
  <p class="lead">
    <b>v3 Upgrades:</b> Per-note oscillator phase (no 100k-rad washboard) + deterministic per-note 7-voice supersaw phases ·
    Causal Zero-Padded OLA 4-pole ladder LP (<code>win=256/hop=128/n_fft=2048</code>: 11.7 Hz bass precision, zero pre-ringing) ·
    Dual-timescale DX7 FM (<code>1,2,3,4</code> body + <code>3.5,7,11,14</code> fast tine/kalimba) ·
    Normalized log-freq STFT + SNR-gated Side + 5 ms 3-band RMS envelope loss + 2D TF vocal mask ·
    GM-label-blind hybrid tournament (gain+LP calibration + 4-family Hyperband + mid-run Bessel/formant jump probes) ·
    Stage-locked dry-first fitting + zero-mean/zero-tilt Body EQ · Drum-measured BPM.<br>
    <b>Compare seamlessly on the same playhead:</b> Toggle <b>Original</b>, <b>v1</b> (amber), <b>v2</b> (teal), <b>v3</b> (blue), <b>Solos</b>, and <b>5 PyTorch Remixes</b> — or tweak sliders in real time!
  </p>
  <div id="root"></div>
</div>
<script>
const DATA = __DATA_JSON__;

const COLORS = {
  lp: "#22d3ee", hp: "#f472b6", res: "#fbbf24", fm: "#c084fc",
  delay: "#fb923c", rev: "#4ade80", gain: "#93c5fd", orig: "#94a3b8", reb: "#22d3ee",
};

const AUDIO_LABELS = [
  ["orig_backing", "Orig Backing"],
  ["rebuilt_with_drums", "v3 Synths + Orig Drums"],
  ["orig_full", "Orig Full (+Vocal)"],
  ["rebuilt_full", "v3 Full (+Drums+Vocal)"],
  ["orig_melodic", "Orig Melodic (No Drums)"],
  ["rebuilt_melodic", "v3 Synths Only"],
  ["residual_melodic", "v3 Residual (Orig − Synth)"],
];

const V1_LABELS = [
  ["v1_rebuilt_with_drums", "v1 + Drums"],
  ["v1_rebuilt_full", "v1 Full"],
  ["v1_rebuilt_melodic", "v1 Synths"],
];

const V2_LABELS = [
  ["v2_rebuilt_with_drums", "v2 + Drums"],
  ["v2_rebuilt_full", "v2 Full"],
  ["v2_rebuilt_melodic", "v2 Synths"],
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
  const leadSc = song.synths[0]?.base_patch?.sidechain?.depth ?? 0.12;
  const leadDelay = song.synths[0]?.base_patch?.delay?.wet ?? 0.14;
  const leadFm = song.synths[0]?.base_patch?.osc_mix?.fm ?? 0.15;

  const state = {
    lpOffsetOct: 0.0, resonance: 2.2, fmBlend: Math.min(0.9, leadFm), fmRatio: 2.0,
    detuneCents: 14.0, envScale: 1.0, drive: 0.12, delayWet: Math.min(0.6, leadDelay),
    reverbWet: 0.22, sidechainDepth: Math.min(0.85, leadSc),
    followCurves: true, drumsOn: true, vocalOn: Boolean(song.audio_files.vocal_only), playing: false,
  };

  box.innerHTML = `
    <div class="pg-head">
      <h3>Live WebAudio Parameter Playground — Tweak Rebuilt v3 Synths in Real Time</h3>
      <div class="btn-group">
        <button class="live-btn" data-role="toggle">▶ Play Live Synth</button>
        <button data-preset="matched">Reset: Learned Match</button>
        <button data-preset="pump">Festival Pump</button>
        <button data-preset="dx7">DX7 1986 FM</button>
        <button data-preset="acid">Acid 303 Squelch</button>
        <button data-preset="juno">Juno 84 Dreamy</button>
      </div>
    </div>
    <div class="pg-toggles">
      <label><input type="checkbox" data-chk="followCurves" checked /> Follow Learned Build Curves</label>
      <label><input type="checkbox" data-chk="drumsOn" checked /> Orig Drums</label>
      ${song.audio_files.vocal_only ? `<label><input type="checkbox" data-chk="vocalOn" checked /> Orig Vocal</label>` : ""}
      <span style="margin-left:auto" data-role="status">Ready · loads verified notes on Play</span>
    </div>
    <div class="pg-grid">
      <div class="knob"><div class="knob-top"><span>LP Cutoff Offset</span><b data-val="lpOffsetOct">0.0 oct</b></div><input type="range" data-k="lpOffsetOct" min="-3.0" max="3.0" step="0.05" value="0.0" /></div>
      <div class="knob"><div class="knob-top"><span>Filter Resonance (Q)</span><b data-val="resonance">2.2</b></div><input type="range" data-k="resonance" min="0.5" max="16.0" step="0.2" value="2.2" /></div>
      <div class="knob"><div class="knob-top"><span>Analog ↔ DX7 FM Blend</span><b data-val="fmBlend">15%</b></div><input type="range" data-k="fmBlend" min="0" max="1" step="0.02" value="0.15" /></div>
      <div class="knob"><div class="knob-top"><span>FM Ratio</span><b data-val="fmRatio">2:1</b></div><input type="range" data-k="fmRatio" min="1" max="14" step="0.5" value="2" /></div>
      <div class="knob"><div class="knob-top"><span>Supersaw Detune</span><b data-val="detuneCents">14¢</b></div><input type="range" data-k="detuneCents" min="0" max="42" step="1" value="14" /></div>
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

  function syncUI() {
    for (const inp of box.querySelectorAll('input[data-k]')) {
      const k = inp.dataset.k;
      inp.value = state[k];
      const vEl = box.querySelector(`[data-val="${k}"]`);
      if (k === "lpOffsetOct") vEl.textContent = `${state[k] >= 0 ? "+" : ""}${Number(state[k]).toFixed(2)} oct`;
      else if (k === "resonance") vEl.textContent = Number(state[k]).toFixed(1);
      else if (["fmBlend", "drive", "reverbWet", "delayWet", "sidechainDepth"].includes(k)) vEl.textContent = `${Math.round(state[k] * 100)}%`;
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
    let lpHz = leadSyn ? leadSyn.base_patch.base_lp_hz : 2200;
    let hpHz = 30;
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
    const isBass = trName.toLowerCase().includes("bass") || pitch < 45;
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

    const analogGain = ctx.createGain();
    analogGain.gain.value = (1.0 - 0.85 * state.fmBlend) * 0.48;
    analogGain.connect(env);
    const oscType = bp && bp.osc_mix.pulse > bp.osc_mix.saw ? "square" : "sawtooth";
    for (const det of [-state.detuneCents, 0, state.detuneCents]) {
      const o = ctx.createOscillator();
      o.type = isBass ? "sawtooth" : oscType;
      o.frequency.setValueAtTime(f0, when);
      o.detune.setValueAtTime(det, when);
      o.connect(analogGain);
      o.start(when); o.stop(when + playDur + rel + 0.03);
    }

    if (state.fmBlend > 0.02 || (bp && bp.osc_mix.fm > 0.18)) {
      const fmAmp = ctx.createGain();
      fmAmp.gain.value = Math.max(state.fmBlend, bp ? bp.osc_mix.fm * 0.65 : 0.1) * 0.85;
      fmAmp.connect(env);
      const car = ctx.createOscillator(), mod = ctx.createOscillator(), modGain = ctx.createGain();
      car.type = "sine"; mod.type = "sine";
      car.frequency.setValueAtTime(f0, when);
      mod.frequency.setValueAtTime(f0 * state.fmRatio, when);
      const modDepth = f0 * (0.6 + 4.5 * state.fmBlend);
      modGain.gain.setValueAtTime(modDepth, when);
      modGain.gain.exponentialRampToValueAtTime(Math.max(10, modDepth * 0.2), when + Math.min(0.35, playDur + 0.05));
      mod.connect(modGain); modGain.connect(car.frequency); car.connect(fmAmp);
      car.start(when); mod.start(when);
      car.stop(when + playDur + rel + 0.03); mod.stop(when + playDur + rel + 0.03);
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
    toggleBtn.textContent = "▶ Play Live Synth";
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
    matched: { lpOffsetOct: 0.0, resonance: 2.2, fmBlend: Math.min(0.9, leadFm), fmRatio: 2, detuneCents: 14, envScale: 1.0, drive: 0.12, delayWet: Math.min(0.6, leadDelay), reverbWet: 0.22, sidechainDepth: Math.min(0.85, leadSc), followCurves: true },
    pump:    { lpOffsetOct: 0.8, resonance: 2.8, fmBlend: 0.05, fmRatio: 2, detuneCents: 36, envScale: 1.05, drive: 0.22, delayWet: 0.34, reverbWet: 0.34, sidechainDepth: 0.82, followCurves: true },
    dx7:     { lpOffsetOct: 1.2, resonance: 1.2, fmBlend: 0.95, fmRatio: 3.5, detuneCents: 4, envScale: 0.85, drive: 0.08, delayWet: 0.22, reverbWet: 0.30, sidechainDepth: 0.08, followCurves: true },
    acid:    { lpOffsetOct: -1.4, resonance: 13.5, fmBlend: 0.05, fmRatio: 1, detuneCents: 3, envScale: 0.65, drive: 0.78, delayWet: 0.18, reverbWet: 0.12, sidechainDepth: 0.35, followCurves: true },
    juno:    { lpOffsetOct: -0.6, resonance: 3.5, fmBlend: 0.0, fmRatio: 2, detuneCents: 24, envScale: 1.45, drive: 0.15, delayWet: 0.28, reverbWet: 0.55, sidechainDepth: 0.15, followCurves: true },
  };
  for (const pb of box.querySelectorAll('button[data-preset]')) pb.onclick = () => { Object.assign(state, PRESETS[pb.dataset.preset]); syncUI(); };

  syncUI();
  return { el: box, stop };
}

function createSongCard(song) {
  const card = document.createElement("section");
  const isHeldout = song.tier === "heldout";
  card.className = `card${isHeldout ? " heldout" : ""}`;
  const durS = song.dur;

  const sources = {};
  for (const [key, label] of AUDIO_LABELS) {
    if (song.audio_files[key]) sources[key] = { label, url: resolveUrl(song.song_id, song.audio_files[key]), group: "mix" };
  }
  for (const [key, label] of V1_LABELS) {
    if (song.audio_files[key]) sources[key] = { label, url: resolveUrl(song.song_id, song.audio_files[key]), group: "v1" };
  }
  for (const [key, label] of V2_LABELS) {
    if (song.audio_files[key]) sources[key] = { label, url: resolveUrl(song.song_id, song.audio_files[key]), group: "v2" };
  }
  for (const [pkey, info] of Object.entries(song.remixes || {})) {
    sources[`remix:${pkey}`] = { label: info.label, url: resolveUrl(song.song_id, info.file), group: "remix" };
    if (info.full_file) sources[`remix_full:${pkey}`] = { label: `${info.label} (+Vox)`, url: resolveUrl(song.song_id, info.full_file), group: "remix_vox" };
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
  const bl = m.baselines || {};
  const diag = song.residual_diagnostics || {};
  const env5 = diag.env_5ms_l1 || {};

  let cmpStr = "";
  if (bl.v1) cmpStr += ` <span class="vtag">(v1: ${bl.v1.v1_comparable_loss})</span>`;
  if (bl.v2) cmpStr += ` <span class="vtag" style="color:var(--teal)">(v2: ${bl.v2.v1_comparable_loss})</span>`;

  let v3Cmp = "";
  if (bl.v1) v3Cmp += ` <span class="vtag">(v1: ${bl.v1.v3_mix_loss})</span>`;
  if (bl.v2) v3Cmp += ` <span class="vtag" style="color:var(--teal)">(v2: ${bl.v2.v3_mix_loss})</span>`;

  const droppedPills = (song.dropped_tracks || []).map(
    st => `<div class="pill dropped">Dropped Vocal Bleed: <b>${st.track_name}</b> (${st.dropped_vocal_bleed}/${st.deflammed_count})</div>`
  ).join("");
  const jumpPills = (song.basin_jumps || []).map(
    j => `<div class="pill jump">Basin Jump: <b>${j.track}</b> (${j.probe}: ${j.loss_before}→${j.loss_after})</div>`
  ).join("");

  card.innerHTML = `
    <div class="card-head">
      <div>
        <h2>${song.title} <span class="tier-badge${isHeldout ? " heldout" : ""}">${isHeldout ? "Tier 2 Held-Out" : "Tier 1 Dev"}</span></h2>
        <p class="sub">${song.subtitle} · ${durS.toFixed(1)}s @ ${song.bpm} BPM (drum-est ${song.measured_drum_bpm} BPM) · ${song.kick_hits_detected} kicks · fitted in ${song.wall_time_s}s</p>
      </div>
      <div class="metrics">
        <div class="pill">v3 Loss: <b>${m.final_v3_mix_loss}</b> (vl: <b>${m.final_v3_vocalless_loss}</b>)${v3Cmp}</div>
        <div class="pill">v1-Eq Loss: <b>${m.final_mix_loss}</b>${cmpStr}</div>
        <div class="pill">Brightness r: <b>${m.spectral_centroid_corr}</b></div>
        <div class="pill diag">4-Bucket: On-Comb LM <b>${diag.on_comb_lowmid_sc ?? "?"}</b> · Hi <b>${diag.band_sc?.high ?? "?"}</b> · 5ms Env <b>${env5.low ?? "?"}/${env5.mid ?? "?"}/${env5.high ?? "?"}</b></div>
        <div class="pill">Vocal-less: <b>${(song.vocalless_spans || []).map(s => `${s[0]}–${s[1]}s`).join(", ") || "none"}</b></div>
        ${droppedPills}${jumpPills}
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

  const mixGroup = document.createElement("div"); mixGroup.className = "btn-group"; mixGroup.innerHTML = `<span class="btn-label">Orig vs v3</span>`;
  const blGroup = document.createElement("div"); blGroup.className = "btn-group"; blGroup.innerHTML = `<span class="btn-label">v1 / v2 Baselines</span>`;
  const remixGroup = document.createElement("div"); remixGroup.className = "btn-group"; remixGroup.innerHTML = `<span class="btn-label">v3 Remixes</span>`;
  const soloGroup = document.createElement("div"); soloGroup.className = "btn-group"; soloGroup.innerHTML = `<span class="btn-label">v3 Solos</span>`;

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
    if (info.group === "v1") b.classList.add("v1-btn");
    if (info.group === "v2") b.classList.add("v2-btn");
    if (info.group.startsWith("remix")) b.classList.add("remix-btn");
    if (key === currentKey) b.classList.add("active");
    b.onclick = () => switchTrack(key);
    allButtons[key] = b;
    if (info.group === "mix") mixGroup.appendChild(b);
    else if (info.group === "v1" || info.group === "v2") blGroup.appendChild(b);
    else if (info.group === "solo") soloGroup.appendChild(b);
    else remixGroup.appendChild(b);
  }

  const seekRow = document.createElement("div"); seekRow.className = "seek-row";
  const slider = document.createElement("input");
  slider.type = "range"; slider.min = 0; slider.max = durS; slider.step = 0.05; slider.value = 0;
  const tc = document.createElement("span"); tc.className = "timecode"; tc.textContent = `0:00.0 / ${fmtTime(durS)}`;
  slider.oninput = () => { audio.currentTime = parseFloat(slider.value); livePlayhead = parseFloat(slider.value); drawAll(); };

  seekRow.append(playBtn, slider, tc);
  transport.append(seekRow, mixGroup);
  if (blGroup.children.length > 1) transport.appendChild(blGroup);
  if (remixGroup.children.length > 1) transport.appendChild(remixGroup);
  if (soloGroup.children.length > 1) transport.appendChild(soloGroup);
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
    const canvas = document.createElement("canvas"); canvas.width = 1100; canvas.height = 150;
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
    `<span><i class="dot" style="background:${COLORS.orig}"></i>Orig Melodic</span><span><i class="dot" style="background:${COLORS.reb}"></i>v3 Rebuilt Synths</span>`,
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
      `<b>${syn.name}</b> (${syn.archetype}) — Learned Beat-Synced Automation Curves`,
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
    const bp = syn.base_patch, st = syn.snap_stats || {}, tn = syn.tournament || {}, om = bp.osc_mix;
    const lpMin = Math.min(...syn.curves.lp_cutoff_hz).toFixed(0), lpMax = Math.max(...syn.curves.lp_cutoff_hz).toFixed(0);
    const fm = bp.formant || {}, dl = bp.delay || {}, sc = bp.sidechain || {};
    const eqMin = bp.body_eq_db ? Math.min(...bp.body_eq_db).toFixed(1) : "0";
    const eqMax = bp.body_eq_db ? Math.max(...bp.body_eq_db).toFixed(1) : "0";
    const fmTineMax = bp.fm_tine_ratios ? Math.max(...Object.values(bp.fm_tine_ratios)).toFixed(2) : "0";
    const fmBodyMax = bp.fm_body_ratios ? Math.max(...Object.values(bp.fm_body_ratios)).toFixed(2) : "0";
    const pc = document.createElement("div"); pc.className = "patch-card";
    pc.innerHTML = `
      <h3>
        <span>${syn.name} <span class="arch-badge">${syn.archetype} (${tn.family || "?"})</span></span>
        <span style="color:var(--muted);font-weight:400">${st.kept_count || 0} notes · spread ${tn.basin_spread ?? "?"}</span>
      </h3>
      <div class="bar-mini">
        <div style="width:${om.saw*100}%;background:#38bdf8"></div>
        <div style="width:${om.pulse*100}%;background:#fbbf24"></div>
        <div style="width:${om.sub*100}%;background:#818cf8"></div>
        <div style="width:${om.fm*100}%;background:#c084fc"></div>
        <div style="width:${om.noise*100}%;background:#94a3b8"></div>
        <div style="width:${(om.wt||0)*100}%;background:#34d399"></div>
      </div>
      <div class="kv">
        <div class="k">Osc Mix</div><div class="v">Saw ${(om.saw*100).toFixed(0)}% · Pul ${(om.pulse*100).toFixed(0)}% · Sub ${(om.sub*100).toFixed(0)}% · FM ${(om.fm*100).toFixed(0)}% · WT ${((om.wt||0)*100).toFixed(0)}%</div>
        <div class="k">Dual DX7 FM</div><div class="v">Body max ${fmBodyMax} (${((bp.fm_body_decay_s||0.2)*1000).toFixed(0)}ms) · Tine/Wood max ${fmTineMax} (${((bp.fm_tine_decay_s||0.04)*1000).toFixed(0)}ms)</div>
        <div class="k">7v Supersaw</div><div class="v">Detune ${bp.unison_detune_cents}¢ · Mix ${(bp.unison_mix*100).toFixed(0)}% · PW ${bp.pulse_width} · Spread ${(bp.stereo_spread*100).toFixed(0)}%</div>
        <div class="k">Causal OLA LP</div><div class="v">${lpMin}–${lpMax} Hz · Env ${bp.filter_env_oct}oct (${((bp.filter_decay_s||0.15)*1000).toFixed(0)}ms) · Res ${(bp.base_resonance*100).toFixed(0)}%</div>
        <div class="k">Formant/0-TiltEQ</div><div class="v">Formant ${((fm.mix||0)*100).toFixed(0)}% (${fm.f1_hz||0}/${fm.f2_hz||0}Hz) · BodyEQ [${eqMin}, +${eqMax}]dB</div>
        <div class="k">Delay / Rev</div><div class="v">Delay ${((dl.wet||0)*100).toFixed(0)}% (fb ${((dl.feedback||0)*100).toFixed(0)}%) · Rev ${(bp.base_reverb_wet*100).toFixed(0)}% (${bp.reverb_decay_s}s, pd ${bp.reverb_predelay_ms||0}ms)</div>
        <div class="k">Sidechain</div><div class="v">Depth ${((sc.depth||0)*100).toFixed(0)}% · Rel ${sc.release_ms||0}ms · LP duck ${sc.lp_duck_oct||0}oct · Chorus ${(bp.chorus_wet*100).toFixed(0)}%</div>
        <div class="k">Hit Snap</div><div class="v">raw ${st.raw_count} → kept ${st.kept_count} (−${st.dropped_ghosts} ghosts, −${st.dropped_vocal_bleed||0} vox) · Δ ${st.median_abs_shift_ms?.toFixed(1)}ms</div>
      </div>
    `;
    patches.appendChild(pc);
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
  ctx.clearRect(0, 0, W, H); ctx.fillStyle = "#12161f"; ctx.fillRect(0, 0, W, H);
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

const root = document.getElementById("root");
for (const song of DATA) root.appendChild(createSongCard(song));
</script>
</body>
</html>
"""


def main() -> None:
    summary_path = OUT_ROOT / "summary.json"
    data = json.loads(summary_path.read_text())
    html = HTML_TEMPLATE.replace("__DATA_JSON__", json.dumps(data))
    out_html = OUT_ROOT / "index.html"
    out_html.write_text(html)
    print(f"Wrote {out_html} ({len(html)} bytes)")


if __name__ == "__main__":
    main()
