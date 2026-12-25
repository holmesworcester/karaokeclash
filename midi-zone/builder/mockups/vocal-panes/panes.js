import {
  arrange,
  colours,
  countLeads,
  donorRoutes,
  donors,
  lanes,
  paneNames,
  partsAt,
  placePart,
  quartet,
  trio,
  version,
} from './model.js';
import recording from './recording.js';

const $ = (id) => document.getElementById(id);
const element = (tag, cls, text) =>
  Object.assign(document.createElement(tag), { className: cls, textContent: text });
const option = (value, label) => new Option(label, value);
const songs = new Map([recording, trio, quartet].filter(Boolean).map((s) => [s.id, s]));
const params = new URLSearchParams(location.search);
const audience = params.has('display');
const onePane = Number(params.get('display')) || 0;
const session = audience ? params.get('session') : crypto.randomUUID();
const room = 'midi-zone-pane-preview/' + session;
const channel = new BroadcastChannel(room);
const audio = new Audio();
const sampleTime = () => performance.timeOrigin + performance.now();
const defaults = ['Shared', 'Duet', 'Trio', 'Quartet'];
let song,
  draft,
  selected,
  collection,
  active = false,
  epoch = 0,
  held = 0;
let context,
  tones = new Set(),
  phraseNodes = new Map(),
  paneNodes = new Map();

function read(key, fallback) {
  try {
    return JSON.parse(localStorage.getItem(key)) ?? fallback;
  } catch {
    return fallback;
  }
}
const storageKey = () => 'midi-zone-vocal-mock/v1/' + song.id;
function position() {
  const current = !active ? held : (sampleTime() - epoch) / 1000;
  return Math.max(0, Math.min(song.duration, current));
}
const clock = (t) => Math.floor(t / 60) + ':' + String(Math.floor(t % 60)).padStart(2, '0');
function stopTones() {
  for (const osc of tones) {
    try {
      osc.stop();
    } catch {}
  }
  tones.clear();
}
function publish() {
  if (audience) return;
  const state = { song: song.id, draft, position: position(), active, stamp: sampleTime() };
  channel.postMessage(state);
  sessionStorage.setItem(room, JSON.stringify(state));
}
function setTransport(time, playing) {
  stopTones();
  held = time;
  active = playing;
  epoch = sampleTime() - held * 1000;
  if (!audience) {
    if (song.audio) {
      if (Math.abs(audio.currentTime - time) > 0.04) audio.currentTime = time;
      if (playing)
        audio.play().catch(() => {
          if (active && song.audio) {
            setTransport(position(), false);
            $('status').textContent = 'Could not play the recording.';
          }
        });
      else audio.pause();
    }
    if (playing) scheduleTones(held);
    $('play').textContent = playing ? 'Ⅱ Pause' : '▶ Play';
    $('play').setAttribute('aria-label', playing ? 'Pause preview' : 'Play preview');
    publish();
  }
  paint();
}
function scheduleTones(t) {
  if (!context || !active || audience) return;
  const tracks = Object.values(draft.accompaniment).map((n) => donors[n - 1]);
  if (!song.audio)
    song.parts.forEach((id, i) =>
      tracks.push({ lines: song.lines[id], pitch: [330, 392, 494, 587][i] }),
    );
  for (const track of tracks)
    for (const line of track.lines)
      for (const [, start, end] of line) {
        if (end <= t + 0.025 || start >= song.duration) continue;
        const at = context.currentTime + Math.max(0, start - t);
        const duration = Math.min(0.33, end - Math.max(start, t));
        const osc = context.createOscillator(),
          gain = context.createGain();
        osc.type = 'sine';
        osc.frequency.value = track.pitch;
        gain.gain.setValueAtTime(0, at);
        gain.gain.linearRampToValueAtTime(0.048, at + 0.02);
        gain.gain.linearRampToValueAtTime(0, at + duration);
        osc.connect(gain).connect(context.destination);
        osc.start(at);
        osc.stop(at + duration);
        tones.add(osc);
        osc.onended = () => {
          tones.delete(osc);
          osc.disconnect();
          gain.disconnect();
        };
      }
}

function loadSong(id, desired) {
  song = songs.get(id) ?? songs.values().next().value;
  const initial = Object.fromEntries(
    song.parts.map((_, i) => [defaults[i], version(song, defaults[i], i + 1)]),
  );
  const saved = read(storageKey(), {});
  collection = Object.assign(Object.create(null), initial, saved.versions);
  const name = desired ?? saved.selected ?? defaults[Math.min(song.parts.length, 3) - 1];
  selected = Object.hasOwn(collection, name) ? name : defaults[0];
  draft = structuredClone(collection[selected]);
  draft.accompaniment = donorRoutes(draft.routes, draft.accompaniment);
  if (!audience) {
    $('song').value = song.id;
    $('version').replaceChildren(...Object.keys(collection).map((key) => option(key, key)));
    $('version').value = selected;
    $('name').value = selected;
    $('seek').max = song.duration;
    $('media-note').textContent = song.note;
    audio.pause();
    audio.removeAttribute('src');
    if (song.audio) audio.src = song.audio;
    audio.load();
  }
  held = song.initial ?? 1;
  active = false;
  build();
  setTransport(held, false);
}
function change(routes = draft.routes, accompaniment = draft.accompaniment) {
  draft.routes = routes;
  draft.accompaniment = donorRoutes(routes, accompaniment);
  stopTones();
  scheduleTones(position());
  build();
  publish();
}
function pop(pane) {
  publish();
  const url = new URL(location.href);
  url.search = new URLSearchParams({ display: String(pane), session, song: song.id });
  const other = window.open(url.href, 'pane_' + session + '_' + pane);
  if (other) other.focus();
}
function buildControls() {
  const count = countLeads(draft.routes);
  $('counts').replaceChildren(
    ...song.parts.map((_, i) => {
      const n = i + 1,
        b = element('button', '', String(n));
      b.setAttribute('aria-label', n + ' lead ' + (n === 1 ? 'pane' : 'panes'));
      b.setAttribute('aria-pressed', n === count);
      b.onclick = () => change(arrange(song.parts, draft.routes, n));
      return b;
    }),
  );
  $('summary').textContent = count + ' lead · ' + (4 - count) + ' accompaniment';
  const head = element('div', 'matrix-row');
  head.append(element('span', '', ''), ...lanes.map((p) => element('span', 'column', 'Pane ' + p)));
  $('matrix').replaceChildren(head);
  for (const part of song.parts) {
    const [name, ready] = colours[part];
    const row = element('div', 'matrix-row');
    row.style.setProperty('--ready', ready);
    const label = element('span', 'part-name');
    label.append(element('i', 'dot'), name);
    row.append(label);
    for (const p of lanes) {
      const b = element('button', 'route', String(p));
      b.setAttribute('aria-label', name + ' in pane ' + p + ', ' + paneNames[p - 1]);
      b.setAttribute('aria-pressed', draft.routes[part] === p);
      b.onclick = () => change(placePart(draft.routes, part, p));
      row.append(b);
    }
    $('matrix').append(row);
  }
  $('donor-section').hidden = count === 4;
  $('donors').replaceChildren();
  for (const [pane, donor] of Object.entries(draft.accompaniment)) {
    const label = element('label', 'donor', 'Pane ' + pane);
    const select = document.createElement('select');
    select.setAttribute('aria-label', 'Pane ' + pane + ' accompaniment');
    select.replaceChildren(...donors.map((d, i) => option(i + 1, d.title)));
    select.value = donor;
    select.onchange = () => {
      const next = { ...draft.accompaniment };
      const swap = Object.keys(next).find((p) => next[p] === Number(select.value));
      if (swap) next[swap] = donor;
      next[pane] = Number(select.value);
      change(draft.routes, next);
    };
    label.append(select);
    $('donors').append(label);
  }
  $('status').textContent = 'Saves in this browser.';
}
function build() {
  if (!audience) buildControls();
  paneNodes.clear();
  phraseNodes.clear();
  $('stage').replaceChildren();
  for (const p of lanes.filter((p) => !onePane || p === onePane)) {
    const parts = partsAt(draft.routes, p);
    const panel = element('article', 'pane');
    panel.dataset.pane = p;
    panel.setAttribute('aria-label', 'Pane ' + p + ', ' + (parts.length ? 'lead' : 'accompaniment'));
    if (!audience) {
      const heading = element('div', 'pane-meta', p + ' · ' + (parts.length ? 'Lead' : 'Accompaniment'));
      const open = element('button', 'open-pane', '↗');
      open.setAttribute('aria-label', 'Open pane ' + p + ' in its own window');
      open.onclick = () => pop(p);
      heading.append(open);
      panel.append(heading);
    }
    const lines = element('div', 'lines');
    panel.append(lines);
    $('stage').append(panel);
    const entries = parts.length
      ? parts.map((part) => [part, song.lines[part]])
      : [['donor', donors[draft.accompaniment[p] - 1].lines]];
    paneNodes.set(p, [lines, entries]);
  }
  paint();
}
function paint() {
  const t = position();
  for (const [p, [parent, tracks]] of paneNodes) {
    const lines = tracks.map(([key, rows]) => [
      key,
      rows.find((row) => row.at(-1)[2] > t && row[0][1] <= t + 4),
    ]);
    const old = phraseNodes.get(p);
    if (!old || lines.some(([, r], i) => r !== old.lines[i][1])) {
      parent.replaceChildren();
      const words = [];
      for (const [key, row] of lines) {
        if (!row) continue;
        const line = element('div', 'phrase');
        const [, ready, swept] = colours[key] ?? ['', '#a7aba8', '#ffffff'];
        line.style.setProperty('--ready', ready);
        line.style.setProperty('--swept', swept);
        line.dataset.colour = key;
        for (const [word, a, b] of row) {
          if (line.childNodes.length) line.append(' ');
          const node = element('span', 'word', word);
          line.append(node);
          words.push([node, a, b]);
        }
        parent.append(line);
      }
      phraseNodes.set(p, { lines, words });
    }
    for (const [node, a, b] of phraseNodes.get(p).words)
      node.style.setProperty(
        '--fill',
        (100 * Math.max(0, Math.min(1, (t - a) / (b - a)))).toFixed(1) + '%',
      );
  }
  if (!audience) {
    $('seek').value = t;
    $('clock').textContent =
      clock((song.start ?? 0) + t) + ' / ' + clock((song.start ?? 0) + song.duration);
  }
}
function tick() {
  if (active) {
    if (!audience && song.audio && audio.readyState >= 2 && !audio.paused)
      epoch = sampleTime() - audio.currentTime * 1000;
    const t = position();
    paint();
    if (!audience && t >= song.duration - 0.005) setTransport(song.duration, false);
  }
  requestAnimationFrame(tick);
}
if (audience) {
  document.body.classList.add('audience');
  if (onePane) document.body.classList.add('single');
  const sync = (state) => {
    if (!songs.has(state?.song)) return;
    const redraw = song?.id !== state.song || JSON.stringify(draft) !== JSON.stringify(state.draft);
    song = songs.get(state.song);
    draft = state.draft;
    held = state.position;
    active = state.active;
    epoch = state.stamp - held * 1000;
    if (redraw) build();
    else paint();
    document.title = onePane ? 'Pane ' + onePane + ' · ' + song.title : song.title + ' · Singer display';
  };
  channel.onmessage = (e) => sync(e.data);
  const initial = sessionStorage.getItem(room);
  if (initial) sync(JSON.parse(initial));
  else loadSong(params.get('song'));
  channel.postMessage('sync');
} else {
  channel.onmessage = (e) => {
    if (e.data === 'sync') publish();
  };
  $('song').replaceChildren(...[...songs.values()].map((s) => option(s.id, s.title)));
  $('song').onchange = () => loadSong($('song').value);
  $('version').onchange = () => loadSong(song.id, $('version').value);
  $('play').onclick = async () => {
    if (!active) {
      context ??= new AudioContext();
      await context.resume();
    }
    const t = position();
    setTransport(t >= song.duration - 0.01 ? 0 : t, !active);
  };
  audio.onended = () => {
    if (active) setTransport(song.duration, false);
  };
  $('seek').oninput = () => setTransport(Number($('seek').value), active);
  $('popout').onclick = () => pop(0);
  $('save').onsubmit = (e) => {
    e.preventDefault();
    const name = $('name').value.trim();
    if (!name) return;
    if (name !== selected && Object.hasOwn(collection, name)) {
      $('status').textContent = 'Choose a new name or open the existing version.';
      return;
    }
    draft.name = name;
    collection[name] = structuredClone(draft);
    try {
      localStorage.setItem(storageKey(), JSON.stringify({ selected: name, versions: collection }));
    } catch {
      $('status').textContent = 'This browser could not save the version.';
      return;
    }
    selected = name;
    $('version').replaceChildren(...Object.keys(collection).map((n) => option(n, n)));
    $('version').value = name;
    $('status').textContent = 'Saved “' + name + '” in this browser.';
    publish();
  };
  loadSong(params.get('song'), params.get('version'));
  // Refresh a separate display even if the builder tab is in the background.
  setInterval(() => {
    if (!active) return;
    if (position() >= song.duration) setTransport(song.duration, false);
    else publish();
  }, 500);
}
requestAnimationFrame(tick);
