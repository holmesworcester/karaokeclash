/* Interactive Continuous Mix Cue-Point Strategy Playground
 * Lightweight dual-deck streaming <audio> + Web Audio seam engine (low memory, instant HTTP Range seeking).
 */
(() => {
  "use strict";

  const state = {
    data: null,
    setId: "mainline_classic",
    strategyId: "chant_bridge",
    styleOverride: null,      // null = use plan's recommended style
    currentIndex: 0,
    nextTargetOverride: null, // fork override target node_id
    selectedOutBar: null,     // user-selected or armed cue-out bar on Deck A
    selectedInBar: null,      // user-selected cue-in bar on Deck B
    customInByTrack: {},      // nodeId -> custom Cue-In bar remembered across navigation
    armed: false,
    autoExitMode: true,
    rideToEnd: false,
    startAtCueIn: true,
    arpOnly: false,           // live toggle: fade Deck A backing down to pure vocoded arp!

    // Dual 2-stem streaming <audio> deck engine (bed + arp per deck, zero full-song PCM decoding!)
    ctx: null,
    decks: [],                // two reusable { el, arpEl, hasArp, hpf, lpf, bedGain, arpGain, gain, echoDelay, echoSend, trackId }
    activeDeckIdx: 0,
    playing: false,
    playheadSec: 0,
    lastCheckedSec: 0,
    rotating: false,          // strict single-flight lock preventing concurrent rotations
    blendInProgress: false,
    callInActive: false,      // true while next_chant_call_in is previewing Deck B's arp over Deck A's build
    pendingTimers: [],
    rafId: null,
    watchTimerId: null,
    lastUiTick: 0,
  };

  const $ = (id) => document.getElementById(id);

  function fmtTime(sec) {
    if (!Number.isFinite(sec) || sec < 0) return "0:00";
    const s = Math.floor(sec);
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  }

  function currentSet() {
    return state.data.sets.find((s) => s.id === state.setId) || state.data.sets[0];
  }

  function currentNodeId() {
    const nodes = currentSet().nodes;
    return nodes[Math.max(0, Math.min(nodes.length - 1, state.currentIndex))];
  }

  function nextNodeId() {
    const nodes = currentSet().nodes;
    if (state.nextTargetOverride && state.data.tracks[state.nextTargetOverride]) {
      return state.nextTargetOverride;
    }
    if (state.currentIndex + 1 < nodes.length) return nodes[state.currentIndex + 1];
    return nodes[0];
  }

  function currentTrack() {
    return state.data.tracks[currentNodeId()];
  }

  function nextTrack() {
    return state.data.tracks[nextNodeId()];
  }

  function activePlan() {
    const key = `${currentNodeId()}->${nextNodeId()}`;
    const byStrat = state.data.plans[state.strategyId] || {};
    if (byStrat[key]) return byStrat[key];
    const anyKey = Object.keys(byStrat).find((k) => k.startsWith(`${currentNodeId()}->`));
    const fallbackOut = anyKey ? byStrat[anyKey] : null;
    const targetIns = (state.data.standalone_ins[state.strategyId] || {})[nextNodeId()] || [];
    const cueIn = targetIns[0] || {
      bar: 1, time_sec: 0, runway_bars: 0, section_label: "Intro",
      reason: "Start of track", vocal_continuity: 75, chant_bridge: false, slot: "primary",
    };
    return {
      strategy_id: state.strategyId,
      source_id: currentNodeId(),
      target_id: nextNodeId(),
      cue_in: cueIn,
      cue_in_alts: targetIns.slice(1),
      cue_outs: fallbackOut ? fallbackOut.cue_outs : [{
        slot: "ride", bar: currentTrack().bars[currentTrack().bars.length - 1].b,
        time_sec: currentTrack().duration, score: 75, vocal_continuity: 80,
        chant_bridge: false, section_label: "Outro", lyric_context: "",
        breath_bars: cueIn.runway_bars, reason: "End of track",
      }],
      default_out_slot: fallbackOut ? fallbackOut.default_out_slot : "ride",
      recommended_style: fallbackOut ? fallbackOut.recommended_style : "clean_cut",
      bpm_ratio: null, bpm_pct: null, tempo_relation: "direct",
      camelot_steps: null, key_relation: "unknown", shared_chants: [],
      vocal_continuity_score: fallbackOut ? fallbackOut.vocal_continuity_score : 75,
      malleability_score: fallbackOut ? fallbackOut.malleability_score : 70,
      max_wait_bars: fallbackOut ? fallbackOut.max_wait_bars : 16,
      summary: "",
    };
  }

  function effectiveStyle(plan) {
    return state.styleOverride || (plan ? plan.recommended_style : "clean_cut");
  }

  function windowChants(track, startIdx, count = 3) {
    const out = [];
    for (let k = startIdx; k < Math.min(track.bars.length, startIdx + count); k++) {
      for (const c of (track.bars[k].ac || [])) {
        if (!out.includes(c)) out.push(c);
      }
    }
    return out;
  }

  function barsUntilLead(track, startIdx, maxLook = 24) {
    for (let off = 0; off < maxLook; off++) {
      const idx = startIdx + off;
      if (idx >= track.bars.length) return off;
      if (track.bars[idx].ld >= 0.16 || track.bars[idx].lyr) return off;
    }
    return maxLook;
  }

  function trailingRestBars(track, endIdx, maxLook = 8) {
    let rest = 0;
    for (let back = 0; back < maxLook; back++) {
      const idx = endIdx - back;
      if (idx < 0) break;
      const b = track.bars[idx];
      if (b.ld < 0.16 && !b.lyr) rest += 1;
      else break;
    }
    return rest;
  }

  function buildCustomCueIn(track, barNum) {
    const idx = barIndexByNum(track, barNum);
    const b = track.bars[idx];
    const runway = barsUntilLead(track, idx, 24);
    const ac = windowChants(track, idx, 3);
    let nextLyr = `(${b.sl})`;
    for (let k = idx; k < Math.min(track.bars.length, idx + 6); k++) {
      if (track.bars[k].lyr) {
        nextLyr = k === idx ? `"${track.bars[k].lyr}"` : `"${track.bars[k].lyr}" (in ${k - idx}b)`;
        break;
      }
    }
    return {
      kind: "in",
      slot: "custom",
      bar: b.b,
      time_sec: b.t0,
      score: 90,
      vocal_continuity: (runway >= 2 && runway <= 12) ? 90 : 72,
      chant_bridge: ac.length > 0 || b.ch > 0.14,
      section_label: b.sl,
      lyric_context: nextLyr,
      runway_bars: runway,
      active_chants: ac,
      reason: `Custom bar ${b.b} · ${runway}b runway${ac.length ? " · " + ac.join(", ") : ""}`,
    };
  }

  function buildCustomCueOut(track, barNum, inCue) {
    const idx = barIndexByNum(track, barNum);
    const b = track.bars[idx];
    const ac = windowChants(track, Math.max(0, idx - 1), 2);
    const restA = trailingRestBars(track, idx, 8);
    const runwayB = inCue ? (inCue.runway_bars || 0) : 4;
    return {
      kind: "out",
      slot: "custom",
      bar: b.b,
      time_sec: b.t1,
      score: 85,
      vocal_continuity: b.mw ? 45 : 88,
      chant_bridge: ac.length > 0 || b.ch > 0.14,
      section_label: b.sl,
      lyric_context: b.lyr || `(${b.sl})`,
      runway_bars: runwayB,
      breath_bars: restA + runwayB,
      active_chants: ac,
      reason: b.mw ? "⚠ Mid-word cut warning" : `Custom exit · ${b.sl}${ac.length ? " · " + ac.join(", ") : ""}`,
    };
  }

  function allInCandidates(plan) {
    const list = [plan.cue_in, ...(plan.cue_in_alts || [])];
    const customBar = state.selectedInBar != null ? state.selectedInBar : state.customInByTrack[plan.target_id];
    if (customBar != null && !list.some((c) => c.bar === customBar)) {
      const trB = state.data.tracks[plan.target_id];
      if (trB) list.unshift(buildCustomCueIn(trB, customBar));
    }
    return list;
  }

  function selectedCueIn(plan) {
    const all = allInCandidates(plan);
    const wantBar = state.selectedInBar != null ? state.selectedInBar : state.customInByTrack[plan.target_id];
    if (wantBar != null) {
      const hit = all.find((c) => c.bar === wantBar);
      if (hit) return hit;
      const trB = state.data.tracks[plan.target_id];
      if (trB) return buildCustomCueIn(trB, wantBar);
    }
    return plan.cue_in;
  }

  function allOutCandidates(plan) {
    const list = [...(plan.cue_outs || [])];
    if (plan && plan.silence_out && !list.some((c) => c.slot === "silence")) {
      list.push(plan.silence_out);
    }
    if (state.selectedOutBar != null && !list.some((c) => c.bar === state.selectedOutBar)) {
      const trA = state.data.tracks[plan.source_id];
      if (trA) {
        list.push(buildCustomCueOut(trA, state.selectedOutBar, selectedCueIn(plan)));
        list.sort((a, b) => a.bar - b.bar);
      }
    }
    return list;
  }

  function selectedCueOut(plan) {
    const outs = allOutCandidates(plan);
    if (state.selectedOutBar != null) {
      const hit = outs.find((c) => c.bar === state.selectedOutBar);
      if (hit) return hit;
      const trA = state.data.tracks[plan.source_id];
      if (trA) return buildCustomCueOut(trA, state.selectedOutBar, selectedCueIn(plan));
    }
    return outs.find((c) => c.slot === plan.default_out_slot) || outs[0];
  }

  function barIndexByNum(track, barNum) {
    const idx = track.bars.findIndex((b) => b.b === barNum);
    if (idx >= 0) return idx;
    return Math.max(0, Math.min(track.bars.length - 1, barNum - 1));
  }

  function barAtTime(track, sec) {
    const bars = track.bars;
    if (!bars.length) return null;
    let lo = 0, hi = bars.length - 1;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      if (bars[mid].t0 <= sec) lo = mid;
      else hi = mid - 1;
    }
    return bars[lo];
  }

  function activeDeck() {
    return state.decks[state.activeDeckIdx] || null;
  }

  function standbyDeck() {
    return state.decks[1 - state.activeDeckIdx] || null;
  }

  function currentPlayhead() {
    const dk = activeDeck();
    if (dk && dk.el && Number.isFinite(dk.el.currentTime) && dk.trackId === currentNodeId()) {
      return dk.el.currentTime;
    }
    return state.playheadSec;
  }

  function setStatus(msg, cls = "") {
    const el = $("audioStatus");
    if (!el) return;
    el.textContent = msg;
    el.className = "status-pill" + (cls ? " " + cls : "");
  }

  function clearPendingTimers() {
    while (state.pendingTimers.length) {
      clearTimeout(state.pendingTimers.pop());
    }
  }

  function addTimer(fn, ms) {
    const id = setTimeout(() => {
      const idx = state.pendingTimers.indexOf(id);
      if (idx >= 0) state.pendingTimers.splice(idx, 1);
      fn();
    }, ms);
    state.pendingTimers.push(id);
    return id;
  }

  // ==================== DUAL 2-STEM STREAMING <AUDIO> + WEB AUDIO ENGINE ====================
  function ensureAudioEngine() {
    if (!state.ctx) {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      state.ctx = new Ctx();
      for (let i = 0; i < 2; i++) {
        // Stem 1: Backing + Lead ("bed") -> hpf -> lpf -> bedGain -> gain -> destination
        const el = new Audio();
        el.preload = "auto";
        el.crossOrigin = "anonymous";
        const src = state.ctx.createMediaElementSource(el);
        const hpf = state.ctx.createBiquadFilter();
        hpf.type = "highpass";
        hpf.frequency.value = 20;
        const lpf = state.ctx.createBiquadFilter();
        lpf.type = "lowpass";
        lpf.frequency.value = 20000;
        const bedGain = state.ctx.createGain();
        bedGain.gain.value = 1.0;

        // Stem 2: Vocoded Arp / Chants (mic-B/C/D) -> arpGain -> gain -> destination
        const arpEl = new Audio();
        arpEl.preload = "auto";
        arpEl.crossOrigin = "anonymous";
        const arpSrc = state.ctx.createMediaElementSource(arpEl);
        const arpGain = state.ctx.createGain();
        arpGain.gain.value = 1.0;

        // Master deck gain
        const gain = state.ctx.createGain();
        gain.gain.value = 1.0;

        // Single-tap bounded echo branch off the vocoded arp (ZERO cyclic feedback!)
        const echoDelay = state.ctx.createDelay(1.0);
        echoDelay.delayTime.value = 0.25;
        const echoSend = state.ctx.createGain();
        echoSend.gain.value = 0.0;

        src.connect(hpf);
        hpf.connect(lpf);
        lpf.connect(bedGain);
        bedGain.connect(gain);

        arpSrc.connect(arpGain);
        arpGain.connect(gain);
        arpGain.connect(echoSend);
        echoSend.connect(echoDelay);
        echoDelay.connect(state.ctx.destination);

        gain.connect(state.ctx.destination);

        state.decks.push({
          el, arpEl, hasArp: false, src, arpSrc,
          hpf, lpf, bedGain, arpGain, gain, echoDelay, echoSend,
          trackId: null,
        });
      }
      // Dedicated unvocoded dry-chant carry overlay player (e.g. Right Here, Right Now's
      // dry 2-singer "Right here, right now" continuing across Sweet Dreams b2..9 up to Window/Wall b10!)
      const carryEl = new Audio();
      carryEl.preload = "auto";
      carryEl.crossOrigin = "anonymous";
      carryEl.loop = true;
      const carrySrc = state.ctx.createMediaElementSource(carryEl);
      const carryGain = state.ctx.createGain();
      carryGain.gain.value = 0.0;
      carrySrc.connect(carryGain);
      carryGain.connect(state.ctx.destination);
      state.carryEl = carryEl;
      state.carryGain = carryGain;

      // Dedicated DJ SFX one-shot player (Aggressive Pulsed Airhorn & DJ Bomb Explosion!)
      const sfxEl = new Audio();
      sfxEl.preload = "auto";
      sfxEl.crossOrigin = "anonymous";
      const sfxSrc = state.ctx.createMediaElementSource(sfxEl);
      const sfxGain = state.ctx.createGain();
      sfxGain.gain.value = 0.85;
      sfxSrc.connect(sfxGain);
      sfxGain.connect(state.ctx.destination);
      state.sfxEl = sfxEl;
      state.sfxGain = sfxGain;
    }
    if (state.ctx.state === "suspended") {
      state.ctx.resume().catch(() => {});
    }
    return state.ctx;
  }

  function resetDeckParams(dk, gainVal = 1.0) {
    if (!dk || !state.ctx) return;
    const now = state.ctx.currentTime;
    dk.gain.gain.cancelScheduledValues(now);
    dk.gain.gain.setValueAtTime(gainVal, now);
    dk.bedGain.gain.cancelScheduledValues(now);
    dk.bedGain.gain.setValueAtTime(1.0, now);
    dk.arpGain.gain.cancelScheduledValues(now);
    dk.arpGain.gain.setValueAtTime(1.0, now);
    dk.hpf.frequency.cancelScheduledValues(now);
    dk.hpf.frequency.setValueAtTime(20, now);
    dk.lpf.frequency.cancelScheduledValues(now);
    dk.lpf.frequency.setValueAtTime(20000, now);
    dk.echoSend.gain.cancelScheduledValues(now);
    dk.echoSend.gain.setValueAtTime(0.0, now);
    dk.el.playbackRate = 1.0;
    dk.arpEl.playbackRate = 1.0;
  }

  function loadAudioEl(el, url, clampSec) {
    return new Promise((resolve) => {
      const seekAndFinish = () => {
        try {
          if (Math.abs((el.currentTime || 0) - clampSec) > 0.06) {
            el.currentTime = clampSec;
          }
        } catch (_) {}
        resolve();
      };
      if (el.src === url && el.readyState >= 1) {
        seekAndFinish();
        return;
      }
      let done = false;
      const finish = () => {
        if (done) return;
        done = true;
        el.removeEventListener("loadedmetadata", finish);
        el.removeEventListener("canplay", finish);
        el.removeEventListener("error", onErr);
        seekAndFinish();
      };
      const onErr = () => {
        if (done) return;
        done = true;
        el.removeEventListener("loadedmetadata", finish);
        el.removeEventListener("canplay", finish);
        el.removeEventListener("error", onErr);
        resolve();
      };
      el.addEventListener("loadedmetadata", finish, { once: true });
      el.addEventListener("canplay", finish, { once: true });
      el.addEventListener("error", onErr, { once: true });
      el.src = url;
      el.load();
      setTimeout(finish, 3000);
    });
  }

  async function loadDeck(dk, track, targetSec = 0) {
    const clampSec = Math.max(0, Math.min(Math.max(0, track.duration - 0.1), targetSec || 0));
    const useStems = Boolean(track.bed_audio && track.arp_audio);
    const bedUrl = new URL(useStems ? track.bed_audio : track.audio, window.location.href).href;
    dk.trackId = track.id;
    dk.hasArp = useStems;
    if (useStems) {
      const arpUrl = new URL(track.arp_audio, window.location.href).href;
      await Promise.all([
        loadAudioEl(dk.el, bedUrl, clampSec),
        loadAudioEl(dk.arpEl, arpUrl, clampSec),
      ]);
    } else {
      try { dk.arpEl.pause(); } catch (_) {}
      await loadAudioEl(dk.el, bedUrl, clampSec);
    }
    return dk;
  }

  function seekDeck(dk, sec) {
    if (!dk) return;
    try { dk.el.currentTime = sec; } catch (_) {}
    if (dk.hasArp) {
      try { dk.arpEl.currentTime = sec; } catch (_) {}
    }
  }

  function pauseDeck(dk) {
    if (!dk) return;
    try { dk.el.pause(); } catch (_) {}
    try { dk.arpEl.pause(); } catch (_) {}
  }

  async function playDeck(dk) {
    if (!dk) return;
    if (dk.hasArp) {
      try {
        if (Math.abs((dk.arpEl.currentTime || 0) - (dk.el.currentTime || 0)) > 0.03) {
          dk.arpEl.currentTime = dk.el.currentTime;
        }
      } catch (_) {}
      await Promise.all([
        dk.el.play().catch(() => {}),
        dk.arpEl.play().catch(() => {}),
      ]);
    } else {
      await dk.el.play();
    }
  }

  function prestageStandby() {
    if (!state.decks.length || state.rotating || state.blendInProgress) return;
    const dkB = standbyDeck();
    const trB = nextTrack();
    const plan = activePlan();
    const inCue = selectedCueIn(plan);
    const inSec = inCue ? inCue.time_sec : 0;
    if (!dkB || !trB) return;
    if (!dkB.el.paused || !dkB.arpEl.paused) return; // Don't disturb an outgoing wash/arp carry!
    loadDeck(dkB, trB, inSec);
  }

  function triggerSfx(kind, gainVal = 0.78) {
    ensureAudioEngine();
    const sfx = state.data && state.data.sfx;
    if (!sfx || !sfx[kind] || !state.sfxEl || !state.sfxGain) return;
    const url = new URL(sfx[kind], window.location.href).href;
    if (state.sfxEl.src !== url) state.sfxEl.src = url;
    try { state.sfxEl.currentTime = 0; } catch (_) {}
    state.sfxGain.gain.cancelScheduledValues(state.ctx.currentTime);
    state.sfxGain.gain.setValueAtTime(gainVal, state.ctx.currentTime);
    state.sfxEl.play().catch(() => {});
  }

  function stopCarryOverlay() {
    if (state.carryEl) {
      try { state.carryEl.pause(); } catch (_) {}
      try { state.carryEl.currentTime = 0; } catch (_) {}
    }
    if (state.carryGain && state.ctx) {
      state.carryGain.gain.cancelScheduledValues(state.ctx.currentTime);
      state.carryGain.gain.setValueAtTime(0.0, state.ctx.currentTime);
    }
  }

  function stopPlayback() {
    clearPendingTimers();
    stopCarryOverlay();
    state.rotating = false;
    state.blendInProgress = false;
    state.callInActive = false;
    const dk = activeDeck();
    if (dk && dk.el && Number.isFinite(dk.el.currentTime) && dk.trackId === currentNodeId()) {
      state.playheadSec = dk.el.currentTime;
    }
    for (const d of state.decks) {
      pauseDeck(d);
      resetDeckParams(d, 1.0);
    }
    state.playing = false;
    updatePlayButton();
  }

  async function startPlaybackAt(offsetSec) {
    ensureAudioEngine();
    clearPendingTimers();
    state.rotating = false;
    state.blendInProgress = false;

    const tr = currentTrack();
    const dkA = activeDeck();
    const dkB = standbyDeck();
    pauseDeck(dkB);
    resetDeckParams(dkB, 0.0);

    setStatus(`Loading ${tr.title}…`, "busy");
    state.callInActive = false;
    await loadDeck(dkA, tr, offsetSec);
    resetDeckParams(dkA, 1.0);
    if (state.arpOnly && dkA.hasArp) {
      dkA.bedGain.gain.setValueAtTime(0.06, state.ctx.currentTime);
    }
    state.playheadSec = dkA.el.currentTime || offsetSec;
    state.lastCheckedSec = state.playheadSec;

    try {
      await playDeck(dkA);
      state.playing = true;
      setStatus(dkA.hasArp ? "2-Stem Streaming · Continuous Arp" : "Streaming · Low RAM", "ready");
    } catch (err) {
      state.playing = false;
      setStatus("Click Play to start audio", "busy");
    }
    updatePlayButton();
    updateArmedBanner();
    drawTimelineA();
    prestageStandby();
  }

  async function executeRotation(styleOverride = null) {
    if (state.rotating) return;
    state.rotating = true;
    clearPendingTimers();

    const ctx = ensureAudioEngine();
    const plan = activePlan();
    const trA = currentTrack();
    const trB = nextTrack();
    const inCue = selectedCueIn(plan);
    const inSec = inCue ? inCue.time_sec : 0;
    const style = styleOverride || effectiveStyle(plan);
    const beatA = 60 / Math.max(40, trA.bpm || 120);

    const dkA = activeDeck();
    const dkB = standbyDeck();

    // Immediately schedule Deck A's sample-accurate hardware mute BEFORE awaiting Deck B's play()
    // so Chrome playback startup latency NEVER lets Deck A overshoot into bar `out + 1`'s beat-1 note
    // (e.g. Blue Monday bar 109's kick/synth attack at -20ms before barline)!
    const outCueNow = selectedCueOut(plan);
    const remBeforeCut = outCueNow ? Math.max(0.0, outCueNow.time_sec - currentPlayhead() - 0.020) : 0.0;
    const hardCutAt = ctx.currentTime + Math.min(0.08, remBeforeCut);
    if (style === "clean_cut" || style === "drum_fade_arp_cut" || style === "next_chant_call_in" || style === "next_beat_loop" || style === "carry_prev_chant" || style === "vocal_hold" || style === "pulsed_airhorn" || style === "dj_bomb" || style === "prev_beat_loop" || style === "chant_beat_loop" || style === "chant_ramp_shout_drop" || style === "work_it_hihat_surprise") {
      dkA.bedGain.gain.cancelScheduledValues(ctx.currentTime);
      dkA.bedGain.gain.setValueAtTime(dkA.bedGain.gain.value, hardCutAt);
      dkA.bedGain.gain.linearRampToValueAtTime(0.0, hardCutAt + 0.012);
      if (style === "clean_cut" || style === "next_beat_loop" || style === "carry_prev_chant" || style === "vocal_hold" || style === "pulsed_airhorn" || style === "dj_bomb" || style === "prev_beat_loop" || style === "chant_beat_loop" || style === "chant_ramp_shout_drop" || style === "work_it_hihat_surprise") {
        dkA.arpGain.gain.cancelScheduledValues(ctx.currentTime);
        dkA.arpGain.gain.setValueAtTime(dkA.arpGain.gain.value, hardCutAt);
        dkA.arpGain.gain.linearRampToValueAtTime(0.0, hardCutAt + 0.012);
      }
    }

    // Ensure Deck B (both bed + arp) is cued right at its Cue-In before cutting Deck A (ZERO silence!)
    await loadDeck(dkB, trB, inSec);
    if (Math.abs((dkB.el.currentTime || 0) - inSec) > 0.08) {
      seekDeck(dkB, inSec);
    }

    // Check if Deck B has beat-1 arp; if not, carry Deck A's pure arp stem 1.5 beats across the seam!
    const inBarObj = inCue ? trB.bars[barIndexByNum(trB, inCue.bar)] : null;
    const bHasInstantArp = Boolean(inBarObj && inBarObj.ch >= 0.25);

    // Start Deck B muted FIRST so Chrome audio decoder is already running before Deck A cuts!
    resetDeckParams(dkB, 0.0);
    await playDeck(dkB);
    const now = ctx.currentTime;

    if (style === "clean_cut" || style === "drum_fade_arp_cut" || style === "next_chant_call_in" || style === "next_beat_loop" || style === "pulsed_airhorn" || style === "dj_bomb") {
      if (state.callInActive) {
        stopCarryOverlay();
        state.callInActive = false;
      }
      state.hornFired = false;
      if (style === "dj_bomb") {
        triggerSfx("bomb", 0.85);
      } else if (style === "pulsed_airhorn" && !state.hornPreFired) {
        triggerSfx("airhorn", 0.72);
      }
      state.hornPreFired = false;
      // Cut Deck A's backing cleanly in 12 ms while handing off the vocoded arp seamlessly!
      dkA.bedGain.gain.cancelScheduledValues(now);
      dkA.bedGain.gain.setValueAtTime(dkA.bedGain.gain.value, now);
      dkA.bedGain.gain.linearRampToValueAtTime(0.0, now + 0.012);

      dkB.gain.gain.cancelScheduledValues(now);
      dkB.gain.gain.setValueAtTime(0.0, now);
      dkB.gain.gain.linearRampToValueAtTime(1.0, now + 0.012);

      if (style === "drum_fade_arp_cut" && dkA.hasArp && !bHasInstantArp) {
        // Carry Deck A's pure vocoded arp 1.5 beats across the seam so arps NEVER stop!
        const carryDur = Math.min(1.6 * beatA, 1.1);
        dkA.arpGain.gain.cancelScheduledValues(now);
        dkA.arpGain.gain.setValueAtTime(0.95, now);
        dkA.arpGain.gain.exponentialRampToValueAtTime(0.001, now + carryDur);
        addTimer(() => {
          pauseDeck(dkA);
          resetDeckParams(dkA, 1.0);
          prestageStandby();
        }, Math.round((carryDur + 0.12) * 1000));
        finalizeDeckSwap(trB.id, inSec, /*skipPrestage*/ true);
      } else {
        dkA.gain.gain.cancelScheduledValues(now);
        dkA.gain.gain.setValueAtTime(1.0, now);
        dkA.gain.gain.linearRampToValueAtTime(0.0, now + 0.015);
        addTimer(() => {
          pauseDeck(dkA);
          resetDeckParams(dkA, 1.0);
        }, 60);
        finalizeDeckSwap(trB.id, inSec);
      }

    } else if (style === "carry_prev_chant") {
      // Carry Song A's UNVOCODED dry/crowd chant (e.g. Right Here, Right Now's 2-singer
      // "Right here, right now") forward across Song B's open intro runway (Sweet Dreams b2..9)
      // stopping cleanly on beat 1 of Song B's first fill or vocal entrance (Window/Wall b10)!
      dkA.gain.gain.cancelScheduledValues(now);
      dkA.gain.gain.setValueAtTime(1.0, now);
      dkA.gain.gain.linearRampToValueAtTime(0.0, now + 0.015);
      addTimer(() => {
        pauseDeck(dkA);
        resetDeckParams(dkA, 1.0);
      }, 60);

      // Compute exact stop bar on Deck B (first bar after cue-in with lead vocal OR secondary fill like Window/Wall!)
      const inIdx = inCue ? barIndexByNum(trB, inCue.bar) : 0;
      let stopIdx = inIdx + 1;
      while (stopIdx < trB.bars.length && (stopIdx - inIdx) < 8) {
        const bf = trB.bars[stopIdx];
        if (bf.ld >= 0.25 || bf.ch2 >= 0.45) break;
        stopIdx += 1;
      }
      const stopBarObj = trB.bars[Math.min(trB.bars.length - 1, stopIdx)];
      const carryDurSec = Math.max(2.0, Math.min(20.0, (stopBarObj ? stopBarObj.t0 : (inSec + 8.0 * beatA)) - inSec));

      dkB.gain.gain.cancelScheduledValues(now);
      dkB.gain.gain.setValueAtTime(0.0, now);
      dkB.gain.gain.linearRampToValueAtTime(1.0, now + 0.015);

      if (trA.carry_audio && state.carryEl && state.carryGain) {
        const carryUrl = new URL(trA.carry_audio, window.location.href).href;
        state.carryEl.loop = true;
        if (state.carryEl.src !== carryUrl) {
          state.carryEl.src = carryUrl;
        }
        try { state.carryEl.currentTime = 0; } catch (_) {}
        const ratio = (trA.bpm && trB.bpm) ? (trB.bpm / trA.bpm) : 1.0;
        state.carryEl.playbackRate = (ratio > 0.78 && ratio < 1.28) ? ratio : 1.0;
        state.carryGain.gain.cancelScheduledValues(now);
        state.carryGain.gain.setValueAtTime(1.05, now);
        state.carryGain.gain.setValueAtTime(1.05, now + Math.max(0.1, carryDurSec - 0.06));
        state.carryGain.gain.linearRampToValueAtTime(0.0, now + carryDurSec);
        // Duck Deck B's vocoded arp slightly so the unvocoded 2-singer chant stands out clearly!
        if (dkB.hasArp) {
          dkB.arpGain.gain.cancelScheduledValues(now);
          dkB.arpGain.gain.setValueAtTime(0.62, now);
          dkB.arpGain.gain.setValueAtTime(0.62, now + Math.max(0.1, carryDurSec - 0.08));
          dkB.arpGain.gain.linearRampToValueAtTime(1.0, now + carryDurSec);
        }
        state.carryEl.play().catch(() => {});
        addTimer(() => {
          stopCarryOverlay();
        }, Math.round((carryDurSec + 0.08) * 1000));
      }
      finalizeDeckSwap(trB.id, inSec);

    } else if (style === "vocal_hold") {
      // Artificially hold Song A's final sung vowel/word (e.g. Be a Man "MOOOOOON") across the
      // silence pocket and straight into Song B's opening chant (e.g. Stronger Daft Punk HBFS)!
      dkA.gain.gain.cancelScheduledValues(now);
      dkA.gain.gain.setValueAtTime(1.0, now);
      dkA.gain.gain.linearRampToValueAtTime(0.0, now + 0.02);
      addTimer(() => {
        pauseDeck(dkA);
        resetDeckParams(dkA, 1.0);
      }, 60);

      dkB.gain.gain.cancelScheduledValues(now);
      dkB.gain.gain.setValueAtTime(0.0, now);
      dkB.gain.gain.linearRampToValueAtTime(1.0, now + 0.02);

      if (trA.hold_audio && state.carryEl && state.carryGain) {
        const holdUrl = new URL(trA.hold_audio, window.location.href).href;
        state.carryEl.loop = false;
        state.carryEl.playbackRate = 1.0;
        if (state.carryEl.src !== holdUrl) {
          state.carryEl.src = holdUrl;
        }
        try { state.carryEl.currentTime = 0; } catch (_) {}
        state.carryGain.gain.cancelScheduledValues(now);
        state.carryGain.gain.setValueAtTime(1.15, now);
        state.carryGain.gain.setValueAtTime(1.15, now + 2.0);
        state.carryGain.gain.linearRampToValueAtTime(0.0, now + 3.6);
        state.carryEl.play().catch(() => {});
        addTimer(() => {
          stopCarryOverlay();
        }, 3750);
      }
      finalizeDeckSwap(trB.id, inSec);

    } else if (style === "prev_beat_loop" || style === "chant_beat_loop") {
      // Loop a 1-bar isolated drum beat from either Song A (`prev_beat_loop`) or the chant source
      // (`chant_beat_loop`) across Song B's beatless intro until Song B's own drums enter (lo >= 0.65)!
      dkA.gain.gain.cancelScheduledValues(now);
      dkA.gain.gain.setValueAtTime(1.0, now);
      dkA.gain.gain.linearRampToValueAtTime(0.0, now + 0.015);
      addTimer(() => {
        pauseDeck(dkA);
        resetDeckParams(dkA, 1.0);
      }, 60);

      const inIdx = inCue ? barIndexByNum(trB, inCue.bar) : 0;
      let stopIdx = inIdx + 1;
      while (stopIdx < trB.bars.length && (stopIdx - inIdx) < 12) {
        if (trB.bars[stopIdx].lo >= 0.65) break;
        stopIdx += 1;
      }
      const stopBarObj = trB.bars[Math.min(trB.bars.length - 1, stopIdx)];
      const beatDurSec = Math.max(2.0, Math.min(28.0, (stopBarObj ? stopBarObj.t0 : (inSec + 8.0 * beatA)) - inSec));

      dkB.gain.gain.cancelScheduledValues(now);
      dkB.gain.gain.setValueAtTime(0.0, now);
      dkB.gain.gain.linearRampToValueAtTime(1.0, now + 0.015);

      const loopRel = (style === "chant_beat_loop" && trB.chant_beat_audio)
        ? trB.chant_beat_audio
        : (trA.beat_audio || trB.chant_beat_audio || "");
      if (loopRel && state.carryEl && state.carryGain) {
        const loopUrl = new URL(loopRel, window.location.href).href;
        state.carryEl.loop = true;
        if (state.carryEl.src !== loopUrl) state.carryEl.src = loopUrl;
        try { state.carryEl.currentTime = 0; } catch (_) {}
        const ratio = (style === "prev_beat_loop" && trA.bpm && trB.bpm) ? (trB.bpm / trA.bpm) : 1.0;
        state.carryEl.playbackRate = (ratio > 0.72 && ratio < 1.38) ? ratio : 1.0;
        state.carryGain.gain.cancelScheduledValues(now);
        state.carryGain.gain.setValueAtTime(0.95, now);
        state.carryGain.gain.setValueAtTime(0.95, now + Math.max(0.1, beatDurSec - 0.04));
        state.carryGain.gain.linearRampToValueAtTime(0.0, now + beatDurSec);
        state.carryEl.play().catch(() => {});
        addTimer(() => {
          stopCarryOverlay();
        }, Math.round((beatDurSec + 0.08) * 1000));
      }
      finalizeDeckSwap(trB.id, inSec);

    } else if (style === "chant_carry") {
      // Backing cuts cleanly; Deck A's vocoded arp carries cleanly over Deck B's intro!
      const tailDur = Math.min(2.2 * beatA, 1.5);
      dkA.bedGain.gain.cancelScheduledValues(now);
      dkA.bedGain.gain.setValueAtTime(dkA.bedGain.gain.value, now);
      dkA.bedGain.gain.linearRampToValueAtTime(0.0, now + 0.02);

      dkA.echoDelay.delayTime.setValueAtTime(Math.min(0.42, beatA * 0.5), now);
      dkA.echoSend.gain.cancelScheduledValues(now);
      dkA.echoSend.gain.setValueAtTime(0.42, now);
      dkA.echoSend.gain.linearRampToValueAtTime(0.0, now + tailDur);
      dkA.arpGain.gain.cancelScheduledValues(now);
      dkA.arpGain.gain.setValueAtTime(0.85, now);
      dkA.arpGain.gain.exponentialRampToValueAtTime(0.001, now + tailDur);

      dkB.gain.gain.cancelScheduledValues(now);
      dkB.gain.gain.setValueAtTime(0.0, now);
      dkB.gain.gain.linearRampToValueAtTime(1.0, now + 0.018);

      addTimer(() => {
        pauseDeck(dkA);
        resetDeckParams(dkA, 1.0);
        prestageStandby();
      }, Math.round((tailDur + 0.22) * 1000));
      finalizeDeckSwap(trB.id, inSec, /*skipPrestage*/ true);

    } else if (style === "chant_ramp_shout_drop") {
      // Teardrop -> All Of The Lights Soulja Boy speedup loop (4 measures, 77 -> 142 BPM)
      // followed by a 0.865s muted-chant spotlight for the real & loud "ALL OF THE LIGHTS!" shout,
      // then dropping straight onto Bar 2 of All Of The Lights!
      pauseDeck(dkB);
      seekDeck(dkB, inSec);
      dkA.gain.gain.cancelScheduledValues(now);
      dkA.gain.gain.setValueAtTime(1.0, now);
      dkA.gain.gain.linearRampToValueAtTime(0.0, now + 0.015);
      addTimer(() => {
        pauseDeck(dkA);
        resetDeckParams(dkA, 1.0);
      }, 60);

      if (trB.ramp_bridge_audio && state.carryEl && state.carryGain) {
        const bridgeUrl = new URL(trB.ramp_bridge_audio, window.location.href).href;
        const bridgeDur = trB.ramp_bridge_dur || 19.575;
        const shoutAt = trB.ramp_shout_sec || Math.max(1.0, bridgeDur - 0.865);
        state.carryEl.loop = false;
        state.carryEl.playbackRate = 1.0;
        if (state.carryEl.src !== bridgeUrl) state.carryEl.src = bridgeUrl;
        try { state.carryEl.currentTime = 0; } catch (_) {}
        state.carryGain.gain.cancelScheduledValues(now);
        state.carryGain.gain.setValueAtTime(0.0, now);
        state.carryGain.gain.linearRampToValueAtTime(1.0, now + 0.015);
        state.carryEl.play().catch(() => {});

        updateArmedBanner("SOULJA BOY SPEEDUP LOOP (16 bars · 77 → 142 BPM)…");
        addTimer(() => {
          updateArmedBanner("CHANT MUTED → \"ALL OF THE LIGHTS!\" SHOUT DROP!");
        }, Math.round(shoutAt * 1000));

        let dropped = false;
        const dropIntoB = async () => {
          if (dropped || !state.playing) return;
          dropped = true;
          state.carryEl.removeEventListener("ended", dropIntoB);
          stopCarryOverlay();
          const t2 = ctx.currentTime;
          resetDeckParams(dkB, 0.0);
          seekDeck(dkB, inSec);
          dkB.gain.gain.setValueAtTime(0.0, t2);
          dkB.gain.gain.linearRampToValueAtTime(1.0, t2 + 0.012);
          await playDeck(dkB);
          finalizeDeckSwap(trB.id, inSec);
        };
        state.carryEl.addEventListener("ended", dropIntoB, { once: true });
        addTimer(dropIntoB, Math.round(Math.max(0.2, bridgeDur - 0.035) * 1000));
      } else {
        const t2 = ctx.currentTime;
        resetDeckParams(dkB, 0.0);
        dkB.gain.gain.setValueAtTime(0.0, t2);
        dkB.gain.gain.linearRampToValueAtTime(1.0, t2 + 0.015);
        await playDeck(dkB);
        finalizeDeckSwap(trB.id, inSec);
      }

    } else if (style === "spacious_silence") {
      // Generous spacious transition: smooth fade-out of Deck A + 3.0s clean open silence
      // before starting Deck B (e.g. No Scrubs -> We Found Love meow build, Always Forever -> Cloud Atlas, Cloud Atlas -> Black Closing Card!)
      pauseDeck(dkB);
      seekDeck(dkB, inSec);
      const fadeSec = (trA.id === "always_forever_freek") ? 3.2 : 2.0;
      const gapSec = 3.0;
      dkA.gain.gain.cancelScheduledValues(now);
      dkA.gain.gain.setValueAtTime(1.0, now);
      dkA.gain.gain.linearRampToValueAtTime(0.0, now + fadeSec);
      updateArmedBanner(`QUIETING DOWN → SPACIOUS SILENCE (${gapSec.toFixed(1)}s)…`);

      addTimer(() => {
        pauseDeck(dkA);
        resetDeckParams(dkA, 1.0);
        if (trB.stage_theme_label) {
          updateArmedBanner(`SPACIOUS SILENCE → VISUALS: ${trB.stage_theme_label}`);
        }
      }, Math.round(fadeSec * 1000));

      addTimer(async () => {
        const t2 = ctx.currentTime;
        resetDeckParams(dkB, 0.0);
        seekDeck(dkB, inSec);
        dkB.gain.gain.setValueAtTime(0.0, t2);
        dkB.gain.gain.linearRampToValueAtTime(1.0, t2 + 0.02);
        await playDeck(dkB);
        finalizeDeckSwap(trB.id, inSec);
      }, Math.round((fadeSec + gapSec) * 1000));

    } else if (style === "booty_dry_to_vocoded") {
      // Global Deejays -> Always Forever: spacious breath + 4 exact measures of UNVOCODED dry
      // 'booty booty booty' before turning the vocoder ON and starting Always Forever on Beat 1!
      pauseDeck(dkB);
      seekDeck(dkB, inSec);
      dkA.gain.gain.cancelScheduledValues(now);
      dkA.gain.gain.setValueAtTime(1.0, now);
      dkA.gain.gain.linearRampToValueAtTime(0.0, now + 1.2);
      addTimer(() => {
        pauseDeck(dkA);
        resetDeckParams(dkA, 1.0);
      }, 1250);

      if (trB.booty_bridge_audio && state.carryEl && state.carryGain) {
        const bridgeUrl = new URL(trB.booty_bridge_audio, window.location.href).href;
        const bridgeDur = trB.booty_bridge_dur || 11.25;
        const dryAt = trB.booty_dry_sec || 2.0;
        state.carryEl.loop = false;
        state.carryEl.playbackRate = 1.0;
        if (state.carryEl.src !== bridgeUrl) state.carryEl.src = bridgeUrl;
        try { state.carryEl.currentTime = 0; } catch (_) {}
        state.carryGain.gain.cancelScheduledValues(now);
        state.carryGain.gain.setValueAtTime(1.0, now);
        state.carryEl.play().catch(() => {});

        updateArmedBanner("SPACIOUS BREATH → 4 MEASURES UNVOCODED 'BOOTY BOOTY BOOTY'…");
        addTimer(() => {
          updateArmedBanner("4 MEASURES UNVOCODED 'BOOTY BOOTY BOOTY' (VOCODER OFF → VOCODE ON BEAT 1!)");
        }, Math.round(dryAt * 1000));

        let dropped = false;
        const dropIntoB = async () => {
          if (dropped || !state.playing) return;
          dropped = true;
          state.carryEl.removeEventListener("ended", dropIntoB);
          stopCarryOverlay();
          const t2 = ctx.currentTime;
          resetDeckParams(dkB, 0.0);
          seekDeck(dkB, inSec);
          dkB.gain.gain.setValueAtTime(0.0, t2);
          dkB.gain.gain.linearRampToValueAtTime(1.0, t2 + 0.012);
          await playDeck(dkB);
          finalizeDeckSwap(trB.id, inSec);
        };
        state.carryEl.addEventListener("ended", dropIntoB, { once: true });
        addTimer(dropIntoB, Math.round(Math.max(0.2, bridgeDur - 0.035) * 1000));
      } else {
        const t2 = ctx.currentTime;
        resetDeckParams(dkB, 0.0);
        dkB.gain.gain.setValueAtTime(0.0, t2);
        dkB.gain.gain.linearRampToValueAtTime(1.0, t2 + 0.02);
        await playDeck(dkB);
        finalizeDeckSwap(trB.id, inSec);
      }

    } else if (style === "kylie_forever_rio_bridge") {
      // Blue Monday (Kylie 'forever and ever and ever and ever') -> ATC Rio Funk:
      // 4 exact 4/4 measures gliding 130.4 -> 126.0 BPM with 'and ever' loop across
      // Technologic -> ATC Rio Funk arps (M1-2) and Blue Monday beat -> Rio Funk beat +
      // Rio visuals (theme = rio) at Measure 3 Beat 1, landing on ATC Bar 1 (4b intro)!
      pauseDeck(dkB);
      seekDeck(dkB, inSec);
      dkA.gain.gain.cancelScheduledValues(now);
      dkA.gain.gain.setValueAtTime(1.0, now);
      dkA.gain.gain.linearRampToValueAtTime(0.0, now + 0.015);
      addTimer(() => {
        pauseDeck(dkA);
        resetDeckParams(dkA, 1.0);
      }, 60);

      if (trB.kylie_rio_bridge_audio && state.carryEl && state.carryGain) {
        const bridgeUrl = new URL(trB.kylie_rio_bridge_audio, window.location.href).href;
        const bridgeDur = trB.kylie_rio_bridge_dur || 7.48;
        const switchAt = trB.kylie_rio_switch_sec || Math.max(1.0, bridgeDur * 0.5);
        state.carryEl.loop = false;
        state.carryEl.playbackRate = 1.0;
        if (state.carryEl.src !== bridgeUrl) state.carryEl.src = bridgeUrl;
        try { state.carryEl.currentTime = 0; } catch (_) {}
        state.carryGain.gain.cancelScheduledValues(now);
        state.carryGain.gain.setValueAtTime(0.0, now);
        state.carryGain.gain.linearRampToValueAtTime(1.0, now + 0.015);
        state.carryEl.play().catch(() => {});

        updateArmedBanner("LOOPING 'AND EVER' (M1–2) → CHANT SWAP TO ATC RIO FUNK ARPS…");
        addTimer(() => {
          updateArmedBanner("M3–4: BEAT SWITCH TO RIO FUNK + VISUALS → RIO (theme = rio)!");
        }, Math.round(switchAt * 1000));

        let dropped = false;
        const dropIntoB = async () => {
          if (dropped || !state.playing) return;
          dropped = true;
          state.carryEl.removeEventListener("ended", dropIntoB);
          stopCarryOverlay();
          const t2 = ctx.currentTime;
          resetDeckParams(dkB, 0.0);
          seekDeck(dkB, inSec);
          dkB.gain.gain.setValueAtTime(0.0, t2);
          dkB.gain.gain.linearRampToValueAtTime(1.0, t2 + 0.012);
          await playDeck(dkB);
          finalizeDeckSwap(trB.id, inSec);
        };
        state.carryEl.addEventListener("ended", dropIntoB, { once: true });
        addTimer(dropIntoB, Math.round(Math.max(0.2, bridgeDur - 0.035) * 1000));
      } else {
        const t2 = ctx.currentTime;
        resetDeckParams(dkB, 0.0);
        dkB.gain.gain.setValueAtTime(0.0, t2);
        dkB.gain.gain.linearRampToValueAtTime(1.0, t2 + 0.015);
        await playDeck(dkB);
        finalizeDeckSwap(trB.id, inSec);
      }

    } else if (style === "work_it_hihat_surprise") {
      // All Of The Lights -> Stronger: clean break of silence, then 8 measures of alternating dry
      // "Work it / Make it / Do it / Makes us" over a simple hi-hat cue (HBFS muted!), revealing
      // the Daft Punk vocoder as a surprise on Measure 7–8 right before full unmuted Stronger!
      pauseDeck(dkB);
      seekDeck(dkB, inSec);
      dkA.gain.gain.cancelScheduledValues(now);
      dkA.gain.gain.setValueAtTime(1.0, now);
      dkA.gain.gain.linearRampToValueAtTime(0.0, now + 0.35);
      addTimer(() => {
        pauseDeck(dkA);
        resetDeckParams(dkA, 1.0);
      }, 420);

      if (trB.workit_bridge_audio && state.carryEl && state.carryGain) {
        const bridgeUrl = new URL(trB.workit_bridge_audio, window.location.href).href;
        const bridgeDur = trB.workit_bridge_dur || 19.88;
        const vocAt = trB.workit_vocoder_sec || Math.max(1.4, bridgeDur - 4.62);
        state.carryEl.loop = false;
        state.carryEl.playbackRate = 1.0;
        if (state.carryEl.src !== bridgeUrl) state.carryEl.src = bridgeUrl;
        try { state.carryEl.currentTime = 0; } catch (_) {}
        state.carryGain.gain.cancelScheduledValues(now);
        state.carryGain.gain.setValueAtTime(1.0, now);
        state.carryEl.play().catch(() => {});

        updateArmedBanner("SILENCE BREAK → DRY 'WORK IT / MAKE IT' + HI-HAT (HBFS MUTED · 8 MEASURES)…");
        addTimer(() => {
          updateArmedBanner("VOCODER SURPRISE (M7–8) → FULL UNMUTED STRONGER DROP!");
        }, Math.round(vocAt * 1000));

        let dropped = false;
        const dropIntoB = async () => {
          if (dropped || !state.playing) return;
          dropped = true;
          state.carryEl.removeEventListener("ended", dropIntoB);
          stopCarryOverlay();
          const t2 = ctx.currentTime;
          resetDeckParams(dkB, 0.0);
          seekDeck(dkB, inSec);
          dkB.gain.gain.setValueAtTime(0.0, t2);
          dkB.gain.gain.linearRampToValueAtTime(1.0, t2 + 0.012);
          await playDeck(dkB);
          finalizeDeckSwap(trB.id, inSec);
        };
        state.carryEl.addEventListener("ended", dropIntoB, { once: true });
        addTimer(dropIntoB, Math.round(Math.max(0.2, bridgeDur - 0.035) * 1000));
      } else {
        const t2 = ctx.currentTime;
        resetDeckParams(dkB, 0.0);
        dkB.gain.gain.setValueAtTime(0.0, t2);
        dkB.gain.gain.linearRampToValueAtTime(1.0, t2 + 0.015);
        await playDeck(dkB);
        finalizeDeckSwap(trB.id, inSec);
      }

    } else if (style === "space_cut") {
      // Pause Deck B briefly during the 2-beat breath pocket
      pauseDeck(dkB);
      seekDeck(dkB, inSec);
      const gapSec = Math.min(2.0 * beatA, 1.35);
      dkA.lpf.frequency.cancelScheduledValues(now);
      dkA.lpf.frequency.setValueAtTime(2200, now);
      dkA.lpf.frequency.exponentialRampToValueAtTime(550, now + gapSec * 0.75);
      dkA.gain.gain.cancelScheduledValues(now);
      dkA.gain.gain.setValueAtTime(0.65, now);
      dkA.gain.gain.exponentialRampToValueAtTime(0.001, now + gapSec * 0.75);

      updateArmedBanner("SPACE CUT · 2-beat breath pocket…");

      addTimer(async () => {
        pauseDeck(dkA);
        resetDeckParams(dkA, 1.0);
        const t2 = ctx.currentTime;
        resetDeckParams(dkB, 0.0);
        dkB.gain.gain.setValueAtTime(0.0, t2);
        dkB.gain.gain.linearRampToValueAtTime(1.0, t2 + 0.015);
        await playDeck(dkB);
        finalizeDeckSwap(trB.id, inSec);
      }, Math.round(gapSec * 1000));

    } else {
      // short_blend: smooth 1.5s tempo-nudged crossfade into Deck B
      const blendSec = Math.min(1.6, Math.max(0.7, 2.0 * beatA));
      const ratio = (trA.bpm && trB.bpm) ? (trA.bpm / trB.bpm) : 1.0;
      const startRate = (ratio > 0.85 && ratio < 1.17) ? ratio : 1.0;

      dkB.el.playbackRate = startRate;
      dkB.arpEl.playbackRate = startRate;
      dkB.gain.gain.cancelScheduledValues(now);
      dkB.gain.gain.setValueAtTime(0.0, now);
      dkB.gain.gain.linearRampToValueAtTime(1.0, now + blendSec);

      dkA.lpf.frequency.cancelScheduledValues(now);
      dkA.lpf.frequency.setValueAtTime(14000, now);
      dkA.lpf.frequency.exponentialRampToValueAtTime(1200, now + blendSec);
      dkA.gain.gain.cancelScheduledValues(now);
      dkA.gain.gain.setValueAtTime(1.0, now);
      dkA.gain.gain.linearRampToValueAtTime(0.0, now + blendSec);

      addTimer(() => {
        pauseDeck(dkA);
        resetDeckParams(dkA, 1.0);
        dkB.el.playbackRate = 1.0;
        dkB.arpEl.playbackRate = 1.0;
        prestageStandby();
      }, Math.round((blendSec + 0.1) * 1000));
      finalizeDeckSwap(trB.id, inSec, /*skipPrestage*/ true);
    }
  }

  function finalizeDeckSwap(targetId, inSec, skipPrestage = false) {
    state.activeDeckIdx = 1 - state.activeDeckIdx;
    const nodes = currentSet().nodes;
    const idx = nodes.indexOf(targetId);
    if (idx >= 0) {
      state.currentIndex = idx;
    } else {
      nodes.splice(state.currentIndex + 1, 0, targetId);
      state.currentIndex += 1;
    }
    state.nextTargetOverride = null;
    state.selectedOutBar = null;
    state.selectedInBar = null;
    state.armed = false;
    state.rideToEnd = false;
    state.arpOnly = false;
    const arpBtn = $("btnArpSolo");
    if (arpBtn) arpBtn.classList.remove("active");
    state.playheadSec = inSec;
    state.lastCheckedSec = inSec;
    state.playing = true;
    state.rotating = false;
    state.blendInProgress = false;

    renderAllLive();
    updatePlayButton();
    if (!skipPrestage) prestageStandby();
  }

  // ==================== OPERATOR ACTIONS ====================
  async function handleSkipForward() {
    if (state.rotating) return;
    const plan = activePlan();
    const tr = currentTrack();
    const nowSec = currentPlayhead();
    const outs = plan.cue_outs || [];

    // Second tap while armed and >6 bars away -> jump straight to -4 bars before the exit!
    if (state.armed && state.selectedOutBar != null) {
      const armedOut = outs.find((c) => c.bar === state.selectedOutBar);
      if (armedOut) {
        const curBar = barAtTime(tr, nowSec);
        const barsLeft = armedOut.bar - (curBar ? curBar.b : tr.bars[0].b);
        if (barsLeft > 6) {
          await jumpBeforeBar(armedOut.bar, 4);
          return;
        }
      }
    }

    const upcoming = outs.find((c) => c.time_sec > nowSec + 0.35);
    if (upcoming) {
      state.selectedOutBar = upcoming.bar;
      state.armed = true;
      state.rideToEnd = false;
      renderDeckACues();
      updateArmedBanner();
      drawTimelineA();
      prestageStandby();
      if (!state.playing) {
        await jumpBeforeBar(upcoming.bar, 4);
      }
    } else {
      await executeRotation();
    }
  }

  function handleLetItRide() {
    if (state.rotating) return;
    const plan = activePlan();
    const outs = allOutCandidates(plan);
    const nowSec = currentPlayhead();
    const curOut = selectedCueOut(plan);

    if (state.rideToEnd) return;

    // Step forward along the Cue-Out ladder (Early -> Mid -> Main -> Ride -> End of Track)
    const idx = curOut ? outs.findIndex((c) => c.bar === curOut.bar) : -1;
    const later = outs.slice(idx + 1).find((c) => c.time_sec > nowSec + 0.4);
    if (later) {
      state.selectedOutBar = later.bar;
      state.armed = false;
      state.rideToEnd = false;
    } else {
      state.armed = false;
      state.rideToEnd = true;
    }
    renderDeckACues();
    renderSeamBridge();
    updateArmedBanner();
    drawTimelineA();
  }

  async function jumpBeforeBar(targetBar, leadBars = 4) {
    const tr = currentTrack();
    const idx = barIndexByNum(tr, targetBar);
    const startIdx = Math.max(0, idx - leadBars + 1);
    const t = tr.bars[startIdx].t0;
    state.selectedOutBar = targetBar;
    state.armed = true;
    state.rideToEnd = false;
    renderDeckACues();
    updateArmedBanner();
    await startPlaybackAt(t);
  }

  async function selectTrackIndex(idx, { autoplay = true, overrideStartSec = null } = {}) {
    stopPlayback();
    state.currentIndex = idx;
    state.nextTargetOverride = null;
    state.selectedOutBar = null;
    state.selectedInBar = null;
    state.armed = false;
    state.rideToEnd = false;

    const tr = currentTrack();
    let startSec = 0;
    if (overrideStartSec != null) {
      startSec = overrideStartSec;
    } else if (state.startAtCueIn) {
      const customBar = state.customInByTrack[tr.id];
      if (customBar != null) {
        const idxB = barIndexByNum(tr, customBar);
        startSec = tr.bars[idxB].t0;
      } else {
        const ins = (state.data.standalone_ins[state.strategyId] || {})[tr.id];
        if (ins && ins.length) startSec = ins[0].time_sec;
      }
    }
    state.playheadSec = startSec;
    renderAllLive();
    if (autoplay) {
      await startPlaybackAt(startSec);
    }
  }

  // ==================== UI RENDERING ====================
  function renderSetSelect() {
    const sel = $("setSelect");
    sel.innerHTML = "";
    for (const s of state.data.sets) {
      const opt = document.createElement("option");
      opt.value = s.id;
      opt.textContent = s.name;
      if (s.id === state.setId) opt.selected = true;
      sel.appendChild(opt);
    }
    $("setDesc").textContent = currentSet().description;
  }

  function renderTrackList() {
    const list = $("trackList");
    list.innerHTML = "";
    const nodes = currentSet().nodes;
    const nxtId = nextNodeId();

    nodes.forEach((nid, i) => {
      const tr = state.data.tracks[nid];
      if (!tr) return;
      const nextForI = nodes[(i + 1) % nodes.length];
      const p = (state.data.plans[state.strategyId] || {})[`${nid}->${nextForI}`];
      const mal = p ? Math.round(p.malleability_score) : null;

      const li = document.createElement("li");
      li.className = "track-row" + (i === state.currentIndex ? " is-current" : nid === nxtId ? " is-next" : "");
      li.innerHTML = `
        <span class="tr-idx">${i === state.currentIndex ? "▶" : i + 1}</span>
        <div>
          <div class="tr-name">${tr.title}</div>
          <div class="tr-sub">${Math.round(tr.bpm)} BPM · ${tr.camelot || "?"}${tr.chants.length ? " · " + tr.chants.slice(0, 2).join(", ") : ""}</div>
        </div>
        ${mal != null ? `<span class="tr-badge ${mal >= 75 ? "good" : ""}" title="Song Malleability score">M ${mal}</span>` : "<span></span>"}
      `;
      li.addEventListener("click", () => selectTrackIndex(i, { autoplay: true }));
      list.appendChild(li);
    });
  }

  function renderStrategyAndStylePills() {
    const plan = activePlan();
    const sRow = $("strategyPills");
    sRow.innerHTML = "";
    state.data.strategies.forEach((st, idx) => {
      const b = document.createElement("button");
      b.className = "pill" + (st.id === state.strategyId ? " active" : "");
      b.textContent = `${idx + 1}. ${st.short}`;
      b.title = st.tagline;
      b.addEventListener("click", () => {
        state.strategyId = st.id;
        state.selectedOutBar = null;
        state.selectedInBar = null;
        renderAllLive();
        prestageStandby();
      });
      sRow.appendChild(b);
    });

    const tRow = $("stylePills");
    tRow.innerHTML = "";
    const eff = effectiveStyle(plan);
    state.data.styles.forEach((st) => {
      const b = document.createElement("button");
      const isRec = plan && st.id === plan.recommended_style;
      b.className = "pill" + (st.id === eff ? " active" : "") + (isRec ? " recommended" : "");
      b.textContent = st.short;
      b.title = st.description + (isRec ? " (Recommended for this pair)" : "");
      b.addEventListener("click", () => {
        state.styleOverride = (st.id === plan.recommended_style) ? null : st.id;
        renderStrategyAndStylePills();
      });
      tRow.appendChild(b);
    });

    const activeStrat = state.data.strategies.find((s) => s.id === state.strategyId);
    const activeStyle = state.data.styles.find((s) => s.id === eff);
    $("strategyExplain").innerHTML = `
      <strong>${activeStrat.name}:</strong> ${activeStrat.tagline}
      &nbsp;·&nbsp; <strong>Seam:</strong> ${activeStyle.name} (${activeStyle.description})
    `;
  }

  function renderDeckACues() {
    const tr = currentTrack();
    const plan = activePlan();
    const outs = allOutCandidates(plan);
    const sel = selectedCueOut(plan);
    const nowSec = currentPlayhead();

    $("deckATitle").textContent = tr.title;
    $("deckAMeta").textContent = `${tr.bpm} BPM · ${tr.key || "?"} (${tr.camelot}) · ${tr.bars.length} bars · ${fmtTime(tr.duration)}`;
    $("deckABadges").innerHTML = `
      ${tr.chants.length ? `<span class="badge cyan">Chants: ${tr.chants.join(", ")} (${tr.chant_period}b cycle)</span>` : ""}
      <span class="badge green">Malleability ${Math.round(plan.malleability_score)}/100</span>
      <span class="badge">Max wait ${plan.max_wait_bars}b</span>
    `;
    $("deckAMalleability").textContent = `${outs.length} safe gates · worst-case wait ${plan.max_wait_bars} bars`;

    const wrap = $("cueOutPills");
    wrap.innerHTML = "";
    const willFire = (state.armed || state.autoExitMode) && !state.rideToEnd;
    outs.forEach((c) => {
      const isSel = willFire && sel && c.bar === sel.bar;
      const isPassed = c.time_sec < nowSec - 0.2;
      const div = document.createElement("div");
      div.className = "cue-card" + (isSel ? " selected-out" : "") + (isPassed ? " passed" : "");
      const slotLbl = c.slot === "max" ? "max (full song)" : c.slot === "silence" ? "end (ride to silence)" : c.slot;
      const fadeTxt = (c.backing_fade_bars || 0) >= 4 ? ` · fade ${c.backing_fade_bars}b` : "";
      div.innerHTML = `
        <div class="cue-top">
          <span class="cue-slot" style="color:var(--out)">${slotLbl}${c.slot === plan.default_out_slot ? " · default" : ""}</span>
          <span class="cue-bar">Bar ${c.bar} (${fmtTime(c.time_sec)})</span>
        </div>
        <div class="cue-reason">${c.section_label} · ${c.reason}</div>
        <div class="cue-foot">
          <span>VC ${Math.round(c.vocal_continuity)} · ${c.breath_bars.toFixed(1)}b breath${fadeTxt}${c.chant_bridge ? " · 🎙 chant" : ""}</span>
          <button class="cue-mini-btn" title="Jump before this exit and arm rotation">⚡ Seam</button>
        </div>
      `;
      div.addEventListener("click", (e) => {
        if (e.target.classList.contains("cue-mini-btn")) {
          e.stopPropagation();
          const lead = (c.backing_fade_bars || 0) >= 4 ? c.backing_fade_bars + 1 : 4;
          jumpBeforeBar(c.bar, lead);
          return;
        }
        state.selectedOutBar = c.bar;
        state.armed = true;
        state.rideToEnd = false;
        renderDeckACues();
        renderSeamBridge();
        updateArmedBanner();
        drawTimelineA();
        prestageStandby();
      });
      wrap.appendChild(div);
    });
  }

  function renderDeckBCues() {
    const trB = nextTrack();
    const plan = activePlan();
    const ins = allInCandidates(plan);
    const sel = selectedCueIn(plan);

    $("deckBTitle").textContent = trB.title;
    $("deckBMeta").textContent = `${trB.bpm} BPM · ${trB.key || "?"} (${trB.camelot}) · ${trB.bars.length} bars · ${fmtTime(trB.duration)}`;
    $("deckBBadges").innerHTML = `
      ${trB.chants.length ? `<span class="badge cyan">Chants: ${trB.chants.join(", ")}</span>` : ""}
      <span class="badge green">Runway: ${sel.runway_bars}b before lead</span>
    `;
    $("deckBRunway").textContent = sel.runway_bars >= 4
      ? `Open ${sel.runway_bars}-bar instrumental/chant runway → Deck A can exit tight after a hook`
      : `Tight ${sel.runway_bars}-bar vocal entry → Deck A prefers a turnaround/breath before cutting`;

    const wrap = $("cueInPills");
    wrap.innerHTML = "";
    ins.forEach((c) => {
      const isSel = sel && c.bar === sel.bar;
      const div = document.createElement("div");
      div.className = "cue-card" + (isSel ? " selected-in" : "");
      const slotLbl = c.slot === "primary" ? "Auto In" : c.slot === "custom" ? "Custom In ★" : c.slot.toUpperCase();
      const chTxt = (c.active_chants && c.active_chants.length) ? ` · 🎙 ${c.active_chants.join(", ")}` : "";
      div.innerHTML = `
        <div class="cue-top">
          <span class="cue-slot" style="color:var(--in)">${slotLbl}</span>
          <span class="cue-bar">Bar ${c.bar} (${fmtTime(c.time_sec)})</span>
        </div>
        <div class="cue-reason">${c.section_label} · ${c.reason}</div>
        <div class="cue-foot">
          <span>${c.runway_bars}b runway${chTxt}</span>
          <button class="cue-mini-btn" title="Audition Deck B from this Cue-In bar">▶ In</button>
        </div>
      `;
      div.addEventListener("click", (e) => {
        setDeckBCueIn(c.bar);
        if (e.target.classList.contains("cue-mini-btn")) {
          e.stopPropagation();
          auditionDeckBIn();
        }
      });
      wrap.appendChild(div);
    });
  }

  function setDeckBCueIn(barNum) {
    const trB = nextTrack();
    const idx = barIndexByNum(trB, barNum);
    const clampedBar = trB.bars[idx].b;
    state.selectedInBar = clampedBar;
    state.customInByTrack[trB.id] = clampedBar;
    renderDeckBCues();
    renderSeamBridge();
    updateArmedBanner();
    drawTimelineB();
    prestageStandby();
  }

  function nudgeDeckBCueIn(deltaBars) {
    const trB = nextTrack();
    const cur = selectedCueIn(activePlan());
    const idx = barIndexByNum(trB, cur ? cur.bar : trB.bars[0].b);
    const nxtIdx = Math.max(0, Math.min(trB.bars.length - 1, idx + deltaBars));
    setDeckBCueIn(trB.bars[nxtIdx].b);
  }

  function nudgeDeckACueOut(deltaBars) {
    const trA = currentTrack();
    const cur = selectedCueOut(activePlan());
    const idx = barIndexByNum(trA, cur ? cur.bar : trA.bars[0].b);
    const nxtIdx = Math.max(0, Math.min(trA.bars.length - 1, idx + deltaBars));
    state.selectedOutBar = trA.bars[nxtIdx].b;
    state.armed = true;
    renderDeckACues();
    renderSeamBridge();
    updateArmedBanner();
    drawTimelineA();
  }

  async function auditionDeckBIn() {
    const trB = nextTrack();
    const inCue = selectedCueIn(activePlan());
    const nodes = currentSet().nodes;
    let idx = nodes.indexOf(trB.id);
    if (idx < 0) {
      nodes.splice(state.currentIndex + 1, 0, trB.id);
      idx = state.currentIndex + 1;
    }
    await selectTrackIndex(idx, { autoplay: true, overrideStartSec: inCue ? inCue.time_sec : 0 });
  }

  function renderSeamBridge() {
    const trA = currentTrack();
    const trB = nextTrack();
    const plan = activePlan();
    const outCue = selectedCueOut(plan);
    const inCue = selectedCueIn(plan);

    const bpmTxt = plan.bpm_pct != null
      ? `${trA.bpm}→${trB.bpm} BPM (${plan.tempo_relation}, ${plan.bpm_pct}%)`
      : `${trA.bpm}→${trB.bpm} BPM`;
    const keyTxt = plan.camelot_steps != null
      ? `${trA.camelot}→${trB.camelot} (${plan.key_relation.replace("_", " ")})`
      : `${trA.camelot}→${trB.camelot}`;

    const outChants = (outCue && outCue.active_chants && outCue.active_chants.length)
      ? outCue.active_chants
      : windowChants(trA, Math.max(0, barIndexByNum(trA, outCue ? outCue.bar : trA.bars[0].b) - 1), 2);
    const inChants = (inCue && inCue.active_chants && inCue.active_chants.length)
      ? inCue.active_chants
      : windowChants(trB, barIndexByNum(trB, inCue ? inCue.bar : trB.bars[0].b), 3);
    const exactShared = outChants.filter((c) => inChants.includes(c));
    const restA = outCue ? trailingRestBars(trA, barIndexByNum(trA, outCue.bar), 8) : 0;
    const liveBreath = restA + (inCue ? (inCue.runway_bars || 0) : 0);

    const switches = plan.chant_switches || [];
    const bestSwap = switches[0];
    const nextChantName = (inChants[0] || (trB.chants && trB.chants[0]) || "");
    const outIdxA = outCue ? barIndexByNum(trA, outCue.bar) : 0;
    const callInIdx = Math.max(0, outIdxA - 3);
    const callInBar = trA.bars[callInIdx] ? trA.bars[callInIdx].b : (outCue ? outCue.bar : 1);
    let chantBadge = "";
    if (exactShared.length) {
      chantBadge = `<span class="badge cyan">✓ Continuous chant: ${exactShared.join(", ")}</span>`;
    } else if (nextChantName) {
      const teaseTxt = (bestSwap && bestSwap.kind === "early_tease") ? ` · or ${bestSwap.label}` : "";
      chantBadge = `<span class="badge pink" title="Call in ${nextChantName} 4 bars before your chosen exit (or early on Chorus 1) so the chant carries seamlessly into ${trB.title}">🎙 Call in ${nextChantName} @ b${callInBar}${teaseTxt}</span>`;
    } else if (bestSwap) {
      chantBadge = `<span class="badge pink" title="${bestSwap.reason}">🎙 Arp-Chant Swap → ${bestSwap.to_chant || "new"} @ ${bestSwap.label}</span>`;
    }

    $("seamMetrics").innerHTML = `
      <span class="badge amber">Out b${outCue ? outCue.bar : "—"} → In b${inCue ? inCue.bar : "—"}</span>
      <span class="badge green">Breath ${liveBreath.toFixed(1)}b (${inCue ? inCue.runway_bars : 0}b in)</span>
      ${chantBadge}
      <span class="badge">${bpmTxt}</span>
      <span class="badge">${keyTxt}</span>
    `;

    const forksWrap = $("seamForks");
    forksWrap.innerHTML = "";
    const forks = trA.forks || [];
    if (forks.length > 1) {
      const lbl = document.createElement("span");
      lbl.className = "group-label";
      lbl.textContent = "Branch next:";
      forksWrap.appendChild(lbl);
      const activeNext = nextNodeId();
      forks.forEach((f) => {
        const b = document.createElement("button");
        b.className = "fork-btn" + (f.target === activeNext ? " active" : "");
        b.textContent = state.data.tracks[f.target] ? state.data.tracks[f.target].title.split("(")[0].trim() : f.target;
        b.addEventListener("click", () => {
          state.nextTargetOverride = f.target;
          state.selectedOutBar = null;
          state.selectedInBar = null;
          renderAllLive();
          prestageStandby();
        });
        forksWrap.appendChild(b);
      });
    }
  }

  function updateArmedBanner(customMsg = null) {
    const plan = activePlan();
    const trA = currentTrack();
    const trB = nextTrack();
    const outCue = selectedCueOut(plan);
    const inCue = selectedCueIn(plan);
    const banner = $("armedBanner");
    const badge = $("armedBadge");
    const text = $("armedText");
    const cd = $("armedCountdown");
    const btnSkip = $("btnSkipOut");

    const nowSec = currentPlayhead();
    const curBar = barAtTime(trA, nowSec);
    const isArmed = (state.armed || state.autoExitMode) && !state.rideToEnd;

    btnSkip.classList.toggle("armed", state.armed);

    if (trA && trA.id === "last_song_card" && !customMsg && !state.rotating) {
      banner.className = "armed-banner";
      banner.style.background = "#000000";
      banner.style.borderColor = "#222222";
      banner.style.color = "#ffffff";
      badge.textContent = "BLACK THEME";
      text.textContent = "This is the last song, no mics, thank you so much!";
      text.style.fontSize = "1.25rem";
      text.style.fontWeight = "700";
      cd.textContent = "NO MICS";
      return;
    }
    banner.style.background = "";
    banner.style.borderColor = "";
    banner.style.color = "";
    text.style.fontSize = "";
    text.style.fontWeight = "";
    const themeSuffix = (trA && trA.stage_theme_label) ? ` · Visuals: ${trA.stage_theme_label}` : "";

    if (customMsg || state.rotating) {
      banner.className = "armed-banner is-rotating";
      badge.textContent = "ROTATING";
      text.textContent = customMsg || `Switching to ${trB.title} at Bar ${inCue.bar} (${effectiveStyle(plan).replace("_", " ")})…`;
      cd.textContent = "NOW";
      return;
    }

    if (isArmed && outCue && outCue.time_sec > nowSec - 0.1) {
      banner.className = "armed-banner is-armed";
      badge.textContent = state.armed ? "SKIP ARMED" : "AUTO-EXIT";
      const remSec = outCue.time_sec - nowSec;
      const barDur = 240 / Math.max(40, trA.bpm);
      const remBars = Math.max(0, remSec / barDur);
      text.textContent = `Will rotate out at Bar ${outCue.bar} (${outCue.slot}, ${outCue.section_label}) → ${trB.title} Bar ${inCue.bar} (${inCue.runway_bars}b runway)${themeSuffix}`;
      cd.textContent = remSec > 0 ? `in ${remBars.toFixed(1)} bars (${remSec.toFixed(1)}s)` : "NOW";
    } else {
      banner.className = "armed-banner";
      badge.textContent = "RIDING";
      const nextGate = (plan.cue_outs || []).find((c) => c.time_sec > nowSec + 0.4);
      text.textContent = (nextGate
        ? `Riding past earlier exits · Next safe exit: Bar ${nextGate.bar} (${nextGate.slot}, ${nextGate.section_label}) — press Skip Forward (N) to arm it.`
        : `Riding to end of track → will rotate to ${trB.title} Bar ${inCue.bar}.`) + themeSuffix;
      cd.textContent = curBar ? `Bar ${curBar.b}/${trA.bars[trA.bars.length - 1].b}` : "";
    }
  }

  function updatePlayButton() {
    const btn = $("btnPlay");
    btn.classList.toggle("playing", state.playing);
    btn.textContent = state.playing ? "⏸ Pause" : "▶ Play";
  }

  // ==================== CANVAS TIMELINES ====================
  const SEC_COLORS = {
    intro: "#334155",
    verse: "#1e3a5f",
    "pre-chorus": "#4c1d95",
    chorus: "#7c2d12",
    bridge: "#064e3b",
    instrumental: "#3f3f46",
    outro: "#1f2937",
    refrain: "#7c2d12",
  };

  function drawTimeline(canvas, track, { isDeckA, cueOuts, selectedOut, cueIns, selectedIn, playSec, chantSwaps }) {
    if (!canvas || !track) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const rect = canvas.getBoundingClientRect();
    if (rect.width < 10) return; // Hidden tab: don't resize/draw
    const w = Math.max(320, Math.min(4096, Math.floor(rect.width)));
    const h = parseInt(canvas.dataset.height, 10) || 120;
    const targetW = Math.round(w * dpr);
    const targetH = Math.round(h * dpr);
    if (canvas.width !== targetW || canvas.height !== targetH) {
      canvas.width = targetW;
      canvas.height = targetH;
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    const dur = Math.max(1, track.duration);
    const xOf = (t) => (t / dur) * w;
    const secH = 19;
    const bodyTop = secH + 2;
    const bodyH = h - bodyTop - 16;

    ctx.font = "600 10px system-ui, sans-serif";
    ctx.textBaseline = "middle";
    for (const s of track.sections || []) {
      const x0 = xOf(s.start_sec);
      const x1 = xOf(s.end_sec);
      const bw = Math.max(1, x1 - x0);
      ctx.fillStyle = SEC_COLORS[s.kind] || "#1e293b";
      ctx.fillRect(x0, 0, bw - 1, secH);
      if (bw > 34) {
        ctx.fillStyle = "#e2e8f0";
        ctx.fillText(s.label, x0 + 4, secH / 2, bw - 8);
      }
    }

    if (!isDeckA && selectedIn) {
      const xIn = xOf(selectedIn.time_sec);
      const startIdx = barIndexByNum(track, selectedIn.bar);
      const endBarIdx = Math.min(track.bars.length - 1, startIdx + (selectedIn.runway_bars || 0));
      const xRunEnd = xOf(track.bars[endBarIdx] ? track.bars[endBarIdx].t0 : selectedIn.time_sec);
      ctx.fillStyle = "rgba(52, 211, 153, 0.16)";
      ctx.fillRect(xIn, bodyTop, Math.max(3, xRunEnd - xIn), bodyH);
    }

    const laneH = bodyH / 3;
    for (const b of track.bars) {
      const x0 = xOf(b.t0);
      const x1 = xOf(b.t1);
      const bw = Math.max(1.2, x1 - x0 - 0.6);

      if (b.p8) {
        ctx.fillStyle = "rgba(148, 163, 184, 0.09)";
        ctx.fillRect(x0, bodyTop, 1, bodyH);
      }

      const hBack = Math.max(1, b.bk * (laneH - 2));
      ctx.fillStyle = "rgba(245, 158, 11, 0.58)";
      ctx.fillRect(x0, bodyTop + laneH * 3 - hBack, bw, hBack);

      // Primary Chant (Mic B, bright cyan) vs Secondary Fill Chant (Mics C/D, violet)
      const ch1 = b.ch1 != null ? b.ch1 : b.ch;
      const ch2 = b.ch2 != null ? b.ch2 : 0;
      if (ch2 > 0.08 && ch1 <= 0.14) {
        const hCh2 = Math.max(1.5, ch2 * (laneH - 2));
        ctx.fillStyle = "rgba(167, 139, 250, 0.78)";
        ctx.fillRect(x0, bodyTop + laneH * 2 - hCh2, bw, hCh2);
      } else if (ch1 > 0.06) {
        const hCh1 = Math.max(1.5, ch1 * (laneH - 2));
        ctx.fillStyle = "rgba(34, 211, 238, 0.82)";
        ctx.fillRect(x0, bodyTop + laneH * 2 - hCh1, bw, hCh1);
      } else if (b.ch > 0.06) {
        const hCh = Math.max(1.5, b.ch * (laneH - 2));
        ctx.fillStyle = "rgba(34, 211, 238, 0.55)";
        ctx.fillRect(x0, bodyTop + laneH * 2 - hCh, bw, hCh);
      }

      if (b.ld > 0.06) {
        const hLd = Math.max(1.5, b.ld * (laneH - 2));
        ctx.fillStyle = "rgba(244, 114, 182, 0.85)";
        ctx.fillRect(x0, bodyTop + laneH - hLd, bw, hLd);
      }
    }

    ctx.strokeStyle = "rgba(255,255,255,0.06)";
    ctx.lineWidth = 1;
    for (let k = 1; k <= 2; k++) {
      const y = bodyTop + laneH * k;
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(w, y);
      ctx.stroke();
    }

    if (isDeckA && cueOuts) {
      for (const c of cueOuts) {
        const x = xOf(c.time_sec);
        const isSel = selectedOut && c.bar === selectedOut.bar;
        ctx.strokeStyle = isSel ? "#fb923c" : "rgba(251, 146, 60, 0.55)";
        ctx.lineWidth = isSel ? 2.5 : 1.5;
        ctx.beginPath();
        ctx.moveTo(x, bodyTop);
        ctx.lineTo(x, h - 14);
        ctx.stroke();

        const tag = `${c.slot === "max" ? "MAX" : c.slot.toUpperCase()} b${c.bar}`;
        ctx.font = "700 9.5px ui-monospace, monospace";
        const tw = ctx.measureText(tag).width + 8;
        const bx = Math.max(2, Math.min(w - tw - 2, x - tw / 2));
        ctx.fillStyle = isSel ? "#fb923c" : "#1f2937";
        ctx.fillRect(bx, h - 15, tw, 14);
        ctx.fillStyle = isSel ? "#0b0e14" : "#fdba74";
        ctx.fillText(tag, bx + 4, h - 8);
      }
    }

    if (!isDeckA && cueIns) {
      for (const c of cueIns) {
        const x = xOf(c.time_sec);
        const isSel = selectedIn && c.bar === selectedIn.bar;
        ctx.strokeStyle = isSel ? "#34d399" : "rgba(52, 211, 153, 0.45)";
        ctx.lineWidth = isSel ? 2.5 : 1.5;
        ctx.beginPath();
        ctx.moveTo(x, bodyTop);
        ctx.lineTo(x, h - 14);
        ctx.stroke();

        const tag = `${c.slot === "primary" ? "IN" : c.slot.toUpperCase()} b${c.bar}`;
        ctx.font = "700 9.5px ui-monospace, monospace";
        const tw = ctx.measureText(tag).width + 8;
        const bx = Math.max(2, Math.min(w - tw - 2, x - tw / 2));
        ctx.fillStyle = isSel ? "#34d399" : "#1f2937";
        ctx.fillRect(bx, h - 15, tw, 14);
        ctx.fillStyle = isSel ? "#0b0e14" : "#6ee7b7";
        ctx.fillText(tag, bx + 4, h - 8);
      }
    }

    // 5b. Dedicated Arp-Chant Swap markers (4b pre-out / 4b post-in / instrumental break)
    if (chantSwaps && chantSwaps.length) {
      for (const sw of chantSwaps) {
        const x = xOf(sw.time_sec);
        ctx.save();
        ctx.setLineDash([3, 3]);
        ctx.strokeStyle = sw.non_competing ? "#22d3ee" : "#f472b6";
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.moveTo(x, bodyTop);
        ctx.lineTo(x, h - 16);
        ctx.stroke();
        ctx.restore();
        const tag = `SWAP b${sw.bar}`;
        ctx.font = "700 9px ui-monospace, monospace";
        const tw = ctx.measureText(tag).width + 6;
        const bx = Math.max(2, Math.min(w - tw - 2, x - tw / 2));
        ctx.fillStyle = "rgba(34, 211, 238, 0.22)";
        ctx.fillRect(bx, bodyTop + 2, tw, 12);
        ctx.fillStyle = "#a5f3fc";
        ctx.fillText(tag, bx + 3, bodyTop + 8);
      }
    }

    if (isDeckA && playSec != null) {
      const px = xOf(playSec);
      ctx.strokeStyle = "#ffffff";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(px, 0);
      ctx.lineTo(px, h);
      ctx.stroke();
    }
  }

  function drawTimelineA() {
    const plan = activePlan();
    const trA = currentTrack();
    const trB = nextTrack();
    const outCue = selectedCueOut(plan);
    const inCue = selectedCueIn(plan);
    const swapsA = (plan.chant_switches || []).filter((s) => s.deck === "A" && s.kind === "early_tease").slice(0, 1);
    // Dynamically place a Pre-Out (-4b) chant call-in marker relative to WHICHEVER Cue-Out is selected!
    if (outCue && outCue.slot !== "silence") {
      const nextChant = (inCue && inCue.active_chants && inCue.active_chants[0]) || (trB.chants && trB.chants[0]) || "";
      const callIdx = Math.max(0, barIndexByNum(trA, outCue.bar) - 3);
      const cb = trA.bars[callIdx];
      if (cb && nextChant && !swapsA.some((s) => Math.abs(s.bar - cb.b) < 3)) {
        swapsA.push({ deck: "A", kind: "call_in", bar: cb.b, time_sec: cb.t0, to_chant: nextChant, non_competing: !cb.lyr });
      }
    }
    drawTimeline($("canvasA"), trA, {
      isDeckA: true,
      cueOuts: allOutCandidates(plan),
      selectedOut: outCue,
      playSec: currentPlayhead(),
      chantSwaps: swapsA,
    });
  }

  function drawTimelineB() {
    const plan = activePlan();
    const swapsB = (plan.chant_switches || []).filter((s) => s.deck === "B").slice(0, 1);
    drawTimeline($("canvasB"), nextTrack(), {
      isDeckA: false,
      cueIns: allInCandidates(plan),
      selectedIn: selectedCueIn(plan),
      chantSwaps: swapsB,
    });
  }

  function renderAllLive() {
    renderSetSelect();
    renderTrackList();
    renderStrategyAndStylePills();
    renderDeckACues();
    renderSeamBridge();
    renderDeckBCues();
    updateArmedBanner();
    drawTimelineA();
    drawTimelineB();
  }

  // ==================== ANIMATION & UNMISSABLE ROTATION WATCHER ====================
  function checkRotationClock() {
    if (!state.data || !state.playing || state.rotating) return;
    const tr = currentTrack();
    const nowSec = currentPlayhead();
    const prevSec = state.lastCheckedSec;
    state.lastCheckedSec = nowSec;

    const plan = activePlan();
    const outCue = selectedCueOut(plan);
    const shouldRotate = (state.armed || state.autoExitMode) && !state.rideToEnd;
    const style = effectiveStyle(plan);
    const leadSec = (style === "short_blend") ? 1.2 : 0.065;

    if (shouldRotate && outCue) {
      // Keep bed + arp stems sample-tight (resync only if drift > 45 ms)
      const dkA = activeDeck();
      if (dkA && dkA.hasArp && !dkA.el.paused && Math.abs((dkA.arpEl.currentTime || 0) - (dkA.el.currentTime || 0)) > 0.045) {
        try { dkA.arpEl.currentTime = dkA.el.currentTime; } catch (_) {}
      }

      // True 2-stem Backing Fade leaving 100% pure vocoded arp!
      // Starts right after the Chorus ends (e.g. 7 bars before b77 on La La La!) or 2 bars before normal arp cuts.
      // Also erases outgoing 1-2 word verse pickups (e.g. Nicki "Man, I'm" on b62, "Inside" on b37)
      // on Deck A's bed stem right at `pks` while keeping the vocoded chant (`arpGain`) 100% continuous!
      if (dkA && state.ctx) {
        const beatA = 60 / Math.max(40, tr.bpm || 120);
        const fadeBars = Math.max(2, outCue.backing_fade_bars || 2);
        const fadeWin = 4.0 * fadeBars * beatA;
        const rem = outCue.time_sec - nowSec;
        const outBarObj = tr.bars[barIndexByNum(tr, outCue.bar)];
        const inPickupMute = Boolean(
          outBarObj && outBarObj.pks > 0 && nowSec >= outBarObj.pks - 0.03 && nowSec <= outCue.time_sec + 0.05
        );
        if (inPickupMute && dkA.hasArp) {
          dkA.bedGain.gain.setTargetAtTime(0.0, state.ctx.currentTime, 0.008);
          dkA.arpGain.gain.setTargetAtTime(1.0, state.ctx.currentTime, 0.02);
        } else if (state.arpOnly && dkA.hasArp) {
          dkA.bedGain.gain.setTargetAtTime(0.06, state.ctx.currentTime, 0.08);
          dkA.hpf.frequency.setTargetAtTime(220, state.ctx.currentTime, 0.08);
        } else if (style === "chant_ramp_shout_drop" && rem > 0 && rem < 8.0 * beatA) {
          // Gently pull back Teardrop's drums/backing over the final 2 bars while keeping the
          // Soulja Boy chant rock-steady at 100% into the accelerating All Of The Lights horn loop!
          const u = Math.max(0, Math.min(1, 1 - rem / (8.0 * beatA)));
          const smooth = 0.5 * (1 - Math.cos(u * Math.PI));
          if (dkA.hasArp) {
            dkA.bedGain.gain.setTargetAtTime(1.0 - 0.72 * smooth, state.ctx.currentTime, 0.04);
            dkA.arpGain.gain.setTargetAtTime(1.0, state.ctx.currentTime, 0.02);
          }
          dkA.hpf.frequency.setTargetAtTime(20 * Math.pow(240 / 20, smooth), state.ctx.currentTime, 0.04);
        } else if (style === "drum_fade_arp_cut" && rem > 0 && rem < fadeWin) {
          const u = Math.max(0, Math.min(1, 1 - rem / fadeWin));
          const smooth = 0.5 * (1 - Math.cos(u * Math.PI));
          if (dkA.hasArp) {
            const targetBed = fadeBars >= 4 ? (1.0 - 0.92 * smooth) : (1.0 - 0.72 * smooth);
            dkA.bedGain.gain.setTargetAtTime(targetBed, state.ctx.currentTime, 0.04);
            dkA.hpf.frequency.setTargetAtTime(20 * Math.pow(360 / 20, smooth), state.ctx.currentTime, 0.04);
          } else {
            dkA.hpf.frequency.setTargetAtTime(20 * Math.pow(360 / 20, smooth), state.ctx.currentTime, 0.04);
          }
        } else if (style === "pulsed_airhorn" && rem > 0 && rem <= ((state.data.sfx && state.data.sfx.airhorn_hit_sec) || 0.52) + 0.03) {
          // Pre-fire the 3 aggressive airhorn stabs 520ms before cut so the big blast lands ON beat 1!
          if (!state.hornPreFired) {
            state.hornPreFired = true;
            triggerSfx("airhorn", 0.72);
          }
        } else if (style === "next_beat_loop" && rem > 0 && rem < 16.0 * beatA) {
          // Live Next-Song Beat Drag-In: high-pass Deck A's drums over the final 4-bar outro
          // and drag Song B's isolated 1-bar drum loop (`trB.beat_audio`) tempo-matched to Song A!
          const u = Math.max(0, Math.min(1, 1 - rem / (16.0 * beatA)));
          const smooth = 0.5 * (1 - Math.cos(u * Math.PI));
          dkA.hpf.frequency.setTargetAtTime(20 * Math.pow(240 / 20, smooth), state.ctx.currentTime, 0.05);
          const trB = nextTrack();
          if (trB && trB.beat_audio && state.carryEl && state.carryGain && !state.callInActive) {
            state.callInActive = true;
            const beatUrl = new URL(trB.beat_audio, window.location.href).href;
            const ratio = (tr.bpm && trB.bpm) ? (tr.bpm / trB.bpm) : 1.0;
            const rate = (ratio > 0.72 && ratio < 1.38) ? ratio : 1.0;
            state.carryEl.loop = true;
            if (state.carryEl.src !== beatUrl) state.carryEl.src = beatUrl;
            try { state.carryEl.currentTime = 0; } catch (_) {}
            state.carryEl.playbackRate = rate;
            state.carryGain.gain.cancelScheduledValues(state.ctx.currentTime);
            state.carryGain.gain.setValueAtTime(0.25, state.ctx.currentTime);
            state.carryGain.gain.linearRampToValueAtTime(0.95, state.ctx.currentTime + 1.5);
            state.carryEl.play().catch(() => {});
          }
        } else if (style === "next_chant_call_in" && rem > 0 && rem < 16.0 * beatA) {
          // Live Next-Chant Call-In: duck Deck A's old arp over the final 4-bar build and bring in
          // Song B's CLEAN / UNVOCODED dry chant (`trB.callin_audio`, NEVER tuned to Song B's key!)
          // tempo-matched to Song A's BPM — hands off cleanly to Song B's tuned vocoder on beat 1!
          const u = Math.max(0, Math.min(1, 1 - rem / (16.0 * beatA)));
          const smooth = 0.5 * (1 - Math.cos(u * Math.PI));
          dkA.arpGain.gain.setTargetAtTime(1.0 - 0.85 * smooth, state.ctx.currentTime, 0.06);
          const trB = nextTrack();
          if (trB && trB.callin_audio && state.carryEl && state.carryGain && !state.callInActive) {
            state.callInActive = true;
            if (tr.id === "stronger" && trB.id === "doin_it_right") {
              updateArmedBanner("UNTUNED 'DOIN' IT RIGHT' CHANT (4 MEASURES · VOCODER OFF UNTIL DROP!)");
            }
            const callUrl = new URL(trB.callin_audio, window.location.href).href;
            const srcBpm = trB.callin_bpm || trB.bpm || 120;
            const ratio = (tr.bpm && srcBpm) ? (tr.bpm / srcBpm) : 1.0;
            const rate = (ratio > 0.68 && ratio < 1.45) ? ratio : 1.0;
            state.carryEl.loop = true;
            if (state.carryEl.src !== callUrl) state.carryEl.src = callUrl;
            try { state.carryEl.currentTime = 0; } catch (_) {}
            state.carryEl.playbackRate = rate;
            state.carryGain.gain.cancelScheduledValues(state.ctx.currentTime);
            state.carryGain.gain.setValueAtTime(0.0, state.ctx.currentTime);
            state.carryGain.gain.linearRampToValueAtTime(0.95, state.ctx.currentTime + 0.35);
            state.carryEl.play().catch(() => {});
          }
        } else {
          dkA.bedGain.gain.setTargetAtTime(1.0, state.ctx.currentTime, 0.05);
          dkA.arpGain.gain.setTargetAtTime(1.0, state.ctx.currentTime, 0.05);
          dkA.hpf.frequency.setTargetAtTime(20, state.ctx.currentTime, 0.05);
        }
      }

      const triggerAt = outCue.time_sec - leadSec;
      // Fire cleanly on monotonic crossing of triggerAt (never accidentally if user manually scrubbed past it)
      if (nowSec >= triggerAt && prevSec <= outCue.time_sec + 0.1) {
        executeRotation();
        return;
      }
    } else {
      const dkA = activeDeck();
      if (dkA && dkA.hasArp && !dkA.el.paused && Math.abs((dkA.arpEl.currentTime || 0) - (dkA.el.currentTime || 0)) > 0.045) {
        try { dkA.arpEl.currentTime = dkA.el.currentTime; } catch (_) {}
      }
      if (dkA && state.ctx) {
        dkA.bedGain.gain.setTargetAtTime(state.arpOnly && dkA.hasArp ? 0.06 : 1.0, state.ctx.currentTime, 0.08);
        dkA.hpf.frequency.setTargetAtTime(state.arpOnly && dkA.hasArp ? 220 : 20, state.ctx.currentTime, 0.08);
      }
    }
    if (nowSec >= tr.duration - 0.15) {
      executeRotation("clean_cut");
    }
  }

  function tick(ts) {
    if (state.data && (state.playing || ts - state.lastUiTick > 250)) {
      state.lastUiTick = ts;
      const tr = currentTrack();
      const nowSec = currentPlayhead();
      const bar = barAtTime(tr, nowSec);
      $("clockBar").textContent = bar ? `Bar ${bar.b} · ${bar.sl}` : "Bar —";
      $("clockTime").textContent = `${fmtTime(nowSec)} / ${fmtTime(tr.duration)}`;

      if (bar) {
        const curIdx = barIndexByNum(tr, bar.b);
        const nextB = tr.bars[Math.min(tr.bars.length - 1, curIdx + 1)];
        const chantMark = bar.ch > 0.14 ? "🎙 " : "";
        let txt = bar.lyr || (nextB && nextB.lyr ? `Next: "${nextB.lyr}"` : `(${bar.sl})`);
        const plan = activePlan();
        const outCue = selectedCueOut(plan);
        const inCue = selectedCueIn(plan);
        const isExitBar = outCue && (state.armed || state.autoExitMode) && !state.rideToEnd && bar.b === outCue.bar;
        if (isExitBar) {
          // Hide outgoing bar+1's orphan 1-word pickup and display incoming song's 1-word pickup!
          if (bar.pk && txt.endsWith(bar.pk)) {
            txt = txt.slice(0, txt.length - bar.pk.length).trim();
          }
          const trB = nextTrack();
          if (trB && inCue) {
            const inIdx = barIndexByNum(trB, inCue.bar);
            const prevInB = inIdx > 0 ? trB.bars[inIdx - 1] : null;
            if (prevInB && prevInB.pk) {
              txt = `${txt}   → [${trB.title.split("(")[0].trim()} pickup: "${prevInB.pk}"]`;
            }
          }
        }
        $("deckALyrics").textContent = chantMark + txt;
      }

      if (state.playing) {
        checkRotationClock();
        updateArmedBanner();
        drawTimelineA();
      }
    }
    state.rafId = requestAnimationFrame(tick);
  }

  // ==================== SHOWCASE & MATRIX TABS ====================
  function renderShowcase() {
    const ov = $("strategyOverview");
    ov.innerHTML = "";
    for (const s of state.data.strategies) {
      const card = document.createElement("div");
      card.className = "strat-card";
      card.innerHTML = `
        <h4>${s.name}</h4>
        <p>${s.tagline}</p>
        <div class="rule"><b>Cue-In:</b> ${s.cue_in_rule}</div>
        <div class="rule out"><b>Cue-Out:</b> ${s.cue_out_rule}</div>
      `;
      ov.appendChild(card);
    }

    const groups = {
      strategies: $("showcaseStrategies"),
      malleability: $("showcaseMalleability"),
      styles: $("showcaseStyles"),
    };
    Object.values(groups).forEach((el) => { el.innerHTML = ""; });

    for (const clip of state.data.showcase || []) {
      const host = groups[clip.group] || groups.strategies;
      const card = document.createElement("div");
      card.className = "clip-card";
      const stratObj = state.data.strategies.find((s) => s.id === clip.strategy);
      const styleObj = state.data.styles.find((s) => s.id === clip.actual_style);

      card.innerHTML = `
        <div class="clip-head">
          <div class="clip-title">${clip.title}</div>
        </div>
        <div class="clip-meta">
          <span class="badge">${stratObj ? stratObj.short : clip.strategy}</span>
          <span class="badge amber">${styleObj ? styleObj.short : clip.actual_style}</span>
          <span class="badge green">VC ${Math.round(clip.vocal_continuity)}</span>
          <span class="badge cyan">Mal ${Math.round(clip.malleability)}</span>
          <span class="badge">${clip.bpm_a}→${clip.bpm_b} BPM</span>
        </div>
        <p class="clip-desc">${clip.highlight}</p>
        <div class="clip-detail">
          OUT Bar ${clip.out_bar} (${clip.out_section}) · ${clip.out_reason}<br>
          IN&nbsp; Bar ${clip.in_bar} (${clip.in_section}, ${clip.in_runway}b runway) · ${clip.breath_bars.toFixed(1)}b vocal breath · cut @ ${clip.cut_sec}s
        </div>
        <div class="clip-audio-row">
          <audio controls preload="none" src="${clip.audio}"></audio>
          <button class="btn btn-jump" style="padding:6px 10px;font-size:11.5px;white-space:nowrap;">Live -4b</button>
        </div>
      `;
      card.querySelector(".btn-jump").addEventListener("click", () => {
        openPairInLive(clip.src, clip.dst, clip.strategy, clip.out_bar, clip.in_bar, clip.actual_style);
      });
      host.appendChild(card);
    }
  }

  function renderMatrix() {
    const tbl = $("matrixTable");
    const nodes = currentSet().nodes;
    const strats = state.data.strategies;

    let html = `<thead><tr><th>Transition (A → B)</th>`;
    for (const s of strats) html += `<th>${s.short}</th>`;
    html += `</tr></thead><tbody>`;

    let totalVC = 0, totalMal = 0, count = 0;

    for (let i = 0; i < nodes.length - 1; i++) {
      const a = nodes[i], b = nodes[i + 1];
      const trA = state.data.tracks[a], trB = state.data.tracks[b];
      html += `<tr><td><strong>${i + 1}. ${trA.title.split("(")[0].trim()}</strong><br><span class="mc-sub">→ ${trB.title.split("(")[0].trim()} · ${Math.round(trA.bpm)}→${Math.round(trB.bpm)} BPM</span></td>`;
      for (const s of strats) {
        const p = (state.data.plans[s.id] || {})[`${a}->${b}`];
        if (!p) {
          html += `<td>—</td>`;
          continue;
        }
        const defOut = p.cue_outs.find((o) => o.slot === p.default_out_slot) || p.cue_outs[0];
        const earlyOut = p.cue_outs[0];
        const rideOut = p.cue_outs[p.cue_outs.length - 1];
        if (s.id === state.strategyId) {
          totalVC += defOut.vocal_continuity;
          totalMal += p.malleability_score;
          count++;
        }
        html += `<td class="matrix-cell" data-src="${a}" data-dst="${b}" data-strat="${s.id}" data-out="${defOut.bar}" data-in="${p.cue_in.bar}">
          <div class="mc-bars">Out b${defOut.bar} → In b${p.cue_in.bar}</div>
          <div class="mc-sub">Ladder: b${earlyOut.bar}…b${rideOut.bar} (${p.cue_outs.length} gates, ${p.cue_in.runway_bars}b in)</div>
          <div class="mc-scores">VC ${Math.round(defOut.vocal_continuity)} · Mal ${Math.round(p.malleability_score)} · ${defOut.breath_bars.toFixed(1)}b breath</div>
        </td>`;
      }
      html += `</tr>`;
    }
    html += `</tbody>`;
    tbl.innerHTML = html;

    if (count > 0) {
      $("matrixSummary").innerHTML = `<span class="badge green">Avg Vocal Continuity: ${(totalVC / count).toFixed(1)}</span> <span class="badge cyan">Avg Malleability: ${(totalMal / count).toFixed(1)}</span>`;
    }

    tbl.querySelectorAll(".matrix-cell").forEach((cell) => {
      cell.addEventListener("click", () => {
        openPairInLive(
          cell.dataset.src,
          cell.dataset.dst,
          cell.dataset.strat,
          parseInt(cell.dataset.out, 10),
          parseInt(cell.dataset.in, 10),
          null,
        );
      });
    });
  }

  async function openPairInLive(srcId, dstId, stratId, outBar, inBar, styleOverride) {
    switchTab("live");
    state.strategyId = stratId;
    state.styleOverride = styleOverride;
    const nodes = currentSet().nodes;
    let idx = nodes.indexOf(srcId);
    if (idx < 0) {
      const foundSet = state.data.sets.find((s) => s.nodes.includes(srcId));
      if (foundSet) {
        state.setId = foundSet.id;
        idx = foundSet.nodes.indexOf(srcId);
      } else {
        nodes.push(srcId);
        idx = nodes.length - 1;
      }
    }
    stopPlayback();
    state.currentIndex = idx;
    state.nextTargetOverride = (currentSet().nodes[idx + 1] === dstId) ? null : dstId;
    state.selectedOutBar = outBar;
    state.selectedInBar = inBar;
    state.armed = true;
    renderAllLive();
    await jumpBeforeBar(outBar, 4);
  }

  function switchTab(tabId) {
    document.querySelectorAll(".tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === tabId));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${tabId}`));
    if (tabId === "live") {
      setTimeout(() => { drawTimelineA(); drawTimelineB(); }, 20);
    } else if (tabId === "matrix") {
      renderMatrix();
    }
  }

  // ==================== EVENT BINDINGS ====================
  function bindEvents() {
    document.querySelectorAll(".tab").forEach((b) => {
      b.addEventListener("click", () => switchTab(b.dataset.tab));
    });

    $("setSelect").addEventListener("change", (e) => {
      state.setId = e.target.value;
      selectTrackIndex(0, { autoplay: false });
      renderMatrix();
    });

    $("startAtCueIn").addEventListener("change", (e) => {
      state.startAtCueIn = e.target.checked;
    });

    $("autoExitMode").addEventListener("change", (e) => {
      state.autoExitMode = e.target.checked;
      if (state.autoExitMode) state.rideToEnd = false;
      renderDeckACues();
      updateArmedBanner();
      drawTimelineA();
    });

    $("btnPlay").addEventListener("click", async () => {
      if (state.playing) stopPlayback();
      else await startPlaybackAt(state.playheadSec);
    });

    $("btnSkipOut").addEventListener("click", handleSkipForward);
    $("btnRide").addEventListener("click", handleLetItRide);

    $("btnJumpSeam").addEventListener("click", async () => {
      const plan = activePlan();
      const outCue = selectedCueOut(plan);
      if (outCue) {
        const lead = Math.max(4, (outCue.backing_fade_bars || 0) >= 4 ? outCue.backing_fade_bars + 1 : 4);
        await jumpBeforeBar(outCue.bar, lead);
      }
    });

    const toggleArpSolo = () => {
      state.arpOnly = !state.arpOnly;
      const btn = $("btnArpSolo");
      if (btn) btn.classList.toggle("active", state.arpOnly);
      const dkA = activeDeck();
      if (dkA && state.ctx && dkA.hasArp) {
        dkA.bedGain.gain.setTargetAtTime(state.arpOnly ? 0.06 : 1.0, state.ctx.currentTime, 0.08);
        dkA.hpf.frequency.setTargetAtTime(state.arpOnly ? 220 : 20, state.ctx.currentTime, 0.08);
      }
    };
    const arpSoloEl = $("btnArpSolo");
    if (arpSoloEl) arpSoloEl.addEventListener("click", toggleArpSolo);

    $("canvasA").addEventListener("click", async (e) => {
      const rect = e.target.getBoundingClientRect();
      const frac = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
      const tr = currentTrack();
      const t = frac * tr.duration;
      const b = barAtTime(tr, t);
      const targetSec = b ? b.t0 : t;
      state.playheadSec = targetSec;
      state.lastCheckedSec = targetSec;
      if (state.playing) {
        const dk = activeDeck();
        if (dk && dk.trackId === tr.id && dk.el.readyState >= 1) {
          seekDeck(dk, targetSec);
        } else {
          await startPlaybackAt(targetSec);
        }
      }
      drawTimelineA();
      updateArmedBanner();
    });

    // Click ANYWHERE on Deck B timeline to pick THAT EXACT bar as Deck B's Cue-In!
    $("canvasB").addEventListener("click", (e) => {
      const rect = e.target.getBoundingClientRect();
      const frac = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
      const trB = nextTrack();
      const clickSec = frac * trB.duration;
      const b = barAtTime(trB, clickSec);
      if (b) {
        setDeckBCueIn(b.b);
      }
    });

    // Deck B Cue-In nudge & audition buttons
    $("btnInM4").addEventListener("click", () => nudgeDeckBCueIn(-4));
    $("btnInM1").addEventListener("click", () => nudgeDeckBCueIn(-1));
    $("btnInP1").addEventListener("click", () => nudgeDeckBCueIn(1));
    $("btnInP4").addEventListener("click", () => nudgeDeckBCueIn(4));
    $("btnAuditionIn").addEventListener("click", auditionDeckBIn);
    $("btnInAuto").addEventListener("click", () => {
      const trB = nextTrack();
      delete state.customInByTrack[trB.id];
      state.selectedInBar = null;
      renderDeckBCues();
      renderSeamBridge();
      updateArmedBanner();
      drawTimelineB();
      prestageStandby();
    });

    // Deck A Cue-Out nudge & pin buttons
    $("btnOutM4").addEventListener("click", () => nudgeDeckACueOut(-4));
    $("btnOutM1").addEventListener("click", () => nudgeDeckACueOut(-1));
    $("btnOutP1").addEventListener("click", () => nudgeDeckACueOut(1));
    $("btnOutP4").addEventListener("click", () => nudgeDeckACueOut(4));
    $("btnOutPin").addEventListener("click", () => {
      const trA = currentTrack();
      const b = barAtTime(trA, currentPlayhead());
      if (b) {
        state.selectedOutBar = b.b;
        state.armed = true;
        renderDeckACues();
        renderSeamBridge();
        updateArmedBanner();
        drawTimelineA();
      }
    });
    $("btnOutAuto").addEventListener("click", () => {
      state.selectedOutBar = null;
      renderDeckACues();
      renderSeamBridge();
      updateArmedBanner();
      drawTimelineA();
    });

    window.addEventListener("resize", () => {
      drawTimelineA();
      drawTimelineB();
    });

    window.addEventListener("keydown", (e) => {
      if (e.target.tagName === "INPUT" || e.target.tagName === "SELECT" || e.target.tagName === "TEXTAREA") return;
      if (e.code === "Space") {
        e.preventDefault();
        $("btnPlay").click();
      } else if (e.key === "n" || e.key === "N" || e.code === "ArrowRight") {
        e.preventDefault();
        handleSkipForward();
      } else if (e.key === "j" || e.key === "J") {
        e.preventDefault();
        $("btnJumpSeam").click();
      } else if (e.key === "r" || e.key === "R") {
        e.preventDefault();
        handleLetItRide();
      } else if (e.key === "b" || e.key === "B") {
        e.preventDefault();
        toggleArpSolo();
      } else if (e.key >= "1" && e.key <= "6") {
        const idx = parseInt(e.key, 10) - 1;
        if (state.data && state.data.strategies[idx]) {
          state.strategyId = state.data.strategies[idx].id;
          state.selectedOutBar = null;
          state.selectedInBar = null;
          renderAllLive();
          prestageStandby();
        }
      }
    });
  }

  async function init() {
    try {
      const resp = await fetch("data/playground.json");
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      state.data = await resp.json();
      bindEvents();
      renderAllLive();
      renderShowcase();
      renderMatrix();
      setStatus(`Ready · ${Object.keys(state.data.tracks).length} songs · ${state.data.showcase.length} clips`, "ready");
      state.rafId = requestAnimationFrame(tick);
      if (!state.watchTimerId) {
        state.watchTimerId = setInterval(checkRotationClock, 20);
      }
    } catch (err) {
      setStatus(`Failed to load: ${err.message}`, "busy");
      console.error(err);
    }
  }

  init();
})();
