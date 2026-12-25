// The media element owns transport, looping and seeking. Rehearsal stems use
// its song clock and the existing four-bar preview endpoints.
export function createMixer(audio, host, status, getState, loadClip) {
  let context, master, base, rows = [], chunks = new Map(), generation = 0;
  function connect() {
    if (!context) {
      context = new AudioContext({ sampleRate: 24000 });
      master = context.createGain();
      master.connect(context.destination);
      base = context.createGain();
      context.createMediaElementSource(audio).connect(base).connect(context.destination);
    }
    return context.resume();
  }
  function unschedule(clip) {
    clip.source?.stop();
    clip.source?.disconnect();
    clip.gain?.disconnect();
    clip.source = clip.gain = null;
  }
  function clear() {
    generation++;
    for (const clip of chunks.values()) {
      clip.controller.abort();
      unschedule(clip);
    }
    chunks.clear();
    if (base) base.gain.value = 1;
    status.textContent = '';
  }
  function reset(tracks) {
    clear();
    rows = tracks.map(track => ({ ...track, on: track.kind === 'stem' || track.kind === 'mic', solo: false }));
    host.replaceChildren();
    for (const row of rows) {
      const line = document.createElement('div');
      const label = document.createElement('span');
      label.textContent = row.label;
      line.append(label);
      for (const [key, title] of [['on', 'On'], ['solo', 'Solo']]) {
        const button = document.createElement('button');
        const caption = () => key === 'on' && !row.on ? 'Off' : title;
        button.textContent = caption();
        button.setAttribute('aria-label', title + ' ' + row.label);
        button.setAttribute('aria-pressed', String(row[key]));
        button.onclick = async () => {
          try {
            await connect();
            row[key] = !row[key];
            button.textContent = caption();
            button.setAttribute('aria-pressed', String(row[key]));
            update();
          } catch (error) { status.textContent = error.message; }
        };
        line.append(button);
      }
      host.append(line);
    }
  }
  function prepare(row, first) {
    const key = JSON.stringify([row.kind, row.id, first]);
    if (!chunks.has(key)) {
      const controller = new AbortController(), clip = { first, row, controller }, token = generation;
      chunks.set(key, clip);
      loadClip(row, first, controller.signal)
        .then(data => context.decodeAudioData(data))
        .then(buffer => {
          if (generation === token && !controller.signal.aborted) clip.buffer = buffer;
        })
        .catch(error => { if (!controller.signal.aborted) clip.error = error.message; });
    }
    return chunks.get(key);
  }
  function schedule(clip, state, now) {
    if (!clip.buffer || clip.source) return;
    const delta = Math.max(0, state.bars[clip.first]) - now;
    if (-delta >= clip.buffer.duration) return;
    const source = context.createBufferSource();
    source.buffer = clip.buffer;
    const gain = context.createGain();
    gain.gain.value = 0;
    clip.gain = gain;
    source.connect(gain).connect(master);
    source.playbackRate.value = audio.playbackRate;
    source.start(context.currentTime + Math.max(0, delta) / audio.playbackRate, Math.max(0, -delta));
    clip.source = source;
  }
  function update() {
    if (!context) return;
    const state = getState();
    const solo = rows.some(row => row.solo);
    const custom = solo || rows.some(row => row.on !== (row.kind === 'stem' || row.kind === 'mic'));
    if (!state || !custom) {
      if (chunks.size || base.gain.value !== 1) clear();
      return;
    }
    if (audio.paused || audio.seeking || audio.readyState < 3) return;
    const now = audio.currentTime + state.start;
    const bar = Math.min(state.bars.length - 2, state.bars.findLastIndex(t => t <= now));
    const first = Math.floor(Math.max(0, bar) / 4) * 4;
    const selected = rows.filter(row => (solo ? row.solo : row.on) && row.available !== false);
    const current = [];
    for (const index of [first, first + 4]) {
      if (index >= state.end) break;
      for (const row of selected) {
        const clip = prepare(row, index);
        if (index === first) current.push(clip);
      }
    }
    // Switch only when all newly requested parts can join on this beat.
    const ready = current.every(clip => clip.buffer);
    for (const [key, clip] of chunks) {
      if (clip.first < first || clip.first > first + 4) {
        clip.controller.abort();
        unschedule(clip);
        chunks.delete(key);
      } else {
        schedule(clip, state, now);
        if (ready && clip.gain)
          clip.gain.gain.value = selected.includes(clip.row) ? (clip.row.level ?? 1) : 0;
      }
    }
    if (ready) base.gain.value = 0;
    master.gain.value = base.gain.value || audio.muted ? 0 : audio.volume;
    const message = current.find(clip => clip.error)?.error || (ready ? '' : 'Loading mix…');
    if (status.textContent !== message) status.textContent = message;
  }
  for (const event of ['pause', 'seeking', 'waiting', 'ratechange', 'ended']) {
    audio.addEventListener(event, () => {
      for (const clip of chunks.values()) unschedule(clip);
    });
  }
  // The browser can suspend animation frames when the tab is in the background.
  audio.addEventListener('timeupdate', update);
  audio.addEventListener('playing', update);
  audio.addEventListener('volumechange', update);
  return { reset, clear, update };
}
