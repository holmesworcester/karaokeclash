import { prepareWorkspace, createChoiceList, preference, remember as storePreference } from './workspace.js';
import { keyLane } from './song-keys.js';
import { createAudience, clockLabel } from './player.js';
import { showRecording } from './recording.js';
import { isSongPage, searchKey, recordingEditions } from './library.js';
import { createRhythmPicker } from './rhythm-picker.js';
import { atBar, correspondingBars, fitHints, place, placeRange, resize } from './grid.js';

const $ = (id) => document.getElementById(id);
const audio = $('audio');
const preferChants = $('prefer-chants');
preferChants.checked = preference('prefer-chants', true);
const audience = createAudience($('karaoke'));
let position = 0,
  sheetController,
  frameId,
  clockTick,
  reviewedSong,
  draggingBoundary = false;
let targetRange = null;
const targets = { section: new Map(), pattern: new Map() };
const leadsFor = () => ({ shared: [0], duet: [0, 3], trio: [0, 3, 2] })[draft.leadLayout || 'shared'];
const blankDrafts = new WeakSet();
const params = new URLSearchParams(location.search);
const opt = (text, value) => new Option(text, value);
const node = (tag, text = '', cls = '') =>
  Object.assign(document.createElement(tag), { textContent: text, className: cls });
const items = (id, options) => $(id).replaceChildren(...options);
const num = (id) => Number($(id).value);
const message = (text) => {
  $('status').textContent = text;
};
const enc = encodeURIComponent;
let editionLabels = new Map();
const leadSheets = new WeakMap();
let catalog = [],
  song,
  draft,
  drafts = [],
  currentKey = '',
  caches = new Map(),
  sources = new Map();
let songGeneration = 0,
  matchGeneration = 0,
  searchGeneration = 0,
  pickGeneration = 0,
  versionGeneration = 0;
let bar = 0,
  mic = 1,
  page = 0,
  picked,
  pending = false,
  versionId = null,
  visibleSize;
let audioGeneration = 0,
  audioState,
  objectUrl,
  audioController;
const edited = new WeakSet();
const libraryMatches = new WeakSet();
let rankedSources = [],
  rankingRequest,
  rankingKey,
  buildRequest,
  pendingDonor;
const optionContexts = new WeakMap();
let editRevision = 0,
  pendingAudioKind = null,
  outdatedGrid = false;
const width = () => (innerWidth <= 680 ? 4 : 8);
const count = () => song.bars.length - 1;
const number = (index) => index + (song.firstBar ?? 1);
const active = () => atBar(draft.parts, mic, bar);
const sourceSection = (part) => sources.get(part?.sourceSong)?.sections.find((s) => s.id === part.section);
const selectedSection = () => picked?.source.sections.find((s) => s.id === picked.sectionId);
const labelOf = (part) => sourceSection(part)?.label || part.section;
const sourceTitle = (part) =>
  sources.get(part.sourceSong)?.title ||
  catalog.find((record) => record.id === part.sourceSong)?.title ||
  part.sourceSong;
const placementLabel = (part) => labelOf(part) + ' – ' + sourceTitle(part);
const clamp = (n, lo, hi) => Math.max(lo, Math.min(hi, n));
const matchesText = (query, value) => query.split(/\s+/).every((word) => searchKey(value).includes(word));
function blankDraft() {
  const value = {
    song: song.id,
    arrangement: song.arrangement,
    leadLayout: 'shared',
    name: 'Blank arrangement',
    previewAudio: song.blankPreview,
    parts: [],
    glideByBar: {},
    sourceRevisions: song.revision ? { [song.id]: song.revision } : {},
  };
  blankDrafts.add(value);
  return value;
}
function pinSource(source) {
  if (source.revision) {
    draft.sourceRevisions ||= {};
    draft.sourceRevisions[source.id] ??= source.revision;
  }
}
async function request(route, body, type = 'json', signal) {
  const options = { cache: 'no-store', signal };
  if (body !== undefined)
    Object.assign(options, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
  const res = await fetch('api/' + route, options);
  if (!res.ok) {
    const text = await res.text();
    let error;
    try {
      const data = JSON.parse(text);
      error = data.error || data.message;
    } catch {}
    throw Error(error || 'Request failed (' + res.status + ')');
  }
  return type === 'response' ? res : res.json();
}
function action(fn) {
  return async (...args) => {
    try {
      await fn(...args);
    } catch (error) {
      if (error.name !== 'AbortError') message(error.message);
    }
  };
}
function stopAudio() {
  audioGeneration++;
  audioController?.abort();
  audioController = undefined;
  audio.pause();
  audio.removeAttribute('src');
  audio.load();
  audio.hidden = true;
  if (objectUrl) URL.revokeObjectURL(objectUrl);
  objectUrl = null;
  audioState = null;
  pendingAudioKind = null;
  $('stop').disabled = true;
  $('play').textContent = '▶ Play';
  $('phrase-lyrics').hidden = true;
  cancelAnimationFrame(frameId);
  document.querySelectorAll('.play-marker').forEach((n) => n.remove());
  clockTick?.removeAttribute('aria-current');
  clockTick = null;
}
function indexCatalog(rows) {
  catalog = rows;
  editionLabels = recordingEditions(rows);
}
function recordingLabel(id, title, artist) {
  return [title, artist, editionLabels.get(id)].filter(Boolean).join(' · ');
}
function leadWords(song) {
  if (Array.isArray(song.leadWords)) return song.leadWords;
  if (!leadSheets.has(song)) {
    const words = new Map();
    for (const section of song.sections)
      for (const [text, start, end] of section.words) {
        const key = JSON.stringify([text, start, end]);
        words.set(key, { mic: 0, text, start, end });
      }
    leadSheets.set(
      song,
      [...words.values()].sort((a, b) => a.start - b.start),
    );
  }
  return leadSheets.get(song);
}
function favorites() {
  const on = !!catalog.find((s) => s.id === song?.id)?.favorite;
  $('favorite').disabled = !song;
  $('favorite').setAttribute('aria-pressed', String(on));
  $('favorite').textContent = on ? '★ Top song' : '☆ Top song';
}
function syncMatchSelection() {
  const index = drafts.indexOf(draft);
  $('match').value = pendingDonor ? 'donor:' + pendingDonor : String(index);
  if (!$('match').value && index >= 0) $('match').value = String(index);
  if (!$('match').value) $('match').value = '';
  $('match').disabled = !drafts.length && !rankedSources.length;
}
function drawChoices() {
  const local = [],
    working = [];
  drafts.forEach((d, i) => {
    const group = libraryMatches.has(d) || edited.has(d) || blankDrafts.has(d) || d.id ? working : local;
    group.push(opt((edited.has(d) ? 'Edited · ' : '') + (d.name || 'Option ' + (i + 1)), i));
  });
  items('match-local', local);
  items('match-working', working);
  $('match-local').hidden = !local.length;
  $('match-working').hidden = !working.length;
  syncMatchSelection();
  $('version').value = versionId || '';
}
function drawRankedSources() {
  const chants = [], others = [];
  for (const row of rankedSources) {
    const group = preferChants.checked && row.chant ? chants : others;
    group.push(opt(Math.round(row.score * 100) + '% · ' + recordingLabel(row.song, row.title, row.artist),
      'donor:' + row.song));
  }
  items('match-chants', chants);
  items('match-sources', others);
  $('match-chants').hidden = !chants.length;
  $('match-sources').hidden = !others.length;
  $('match-count').textContent =
    rankedSources.length +
    ' source recording' +
    (rankedSources.length === 1 ? '' : 's') +
    ' for mic ' + mic;
  syncMatchSelection();
}
function cancelPrimaryBuild() {
  buildRequest?.abort();
  buildRequest = null;
  pendingDonor = '';
  $('match-status').textContent = '';
}
function micReference() {
  return { mic, instruments: active()?.instruments };
}
async function loadRankedSources(force = false) {
  // Candidates describe the latest published grid, even when the member is listening to an older saved take.
  const reference = { song: song.id, arrangement: song.arrangement, preferChants: preferChants.checked, ...micReference() };
  const key = JSON.stringify([song.id, song.arrangement, catalog.find((s) => s.id === song.id)?.revision, reference.mic, reference.instruments]);
  if (!force && rankingKey === key) return;
  const changed = key !== rankingKey;
  rankingKey = key;
  rankingRequest?.abort();
  const controller = new AbortController();
  rankingRequest = controller;
  if (changed) {
    rankedSources = [];
    drawRankedSources();
    $('match-count').textContent = '';
  }
  $('match-retry').hidden = true;
  if (!pendingDonor) $('match-status').textContent = 'Finding vocal matches…';
  try {
    const rows = await request('rhythm-candidates', reference, 'json', controller.signal);
    if (controller.signal.aborted) return;
    if (!Array.isArray(rows)) throw Error('Could not read the candidate list.');
    rankedSources = rows;
    drawRankedSources();
    if (!pendingDonor)
      $('match-status').textContent = rows.length
        ? ''
        : 'No singable matches for this mic.';
  } catch (err) {
    if (controller.signal.aborted) return;
    rankingKey = null;
    $('match-status').textContent = err.message;
    $('match-retry').hidden = false;
  }
}
function preferredVersion(records) {
  const final = records.find((record) => record.final);
  if (final) return final;
  const newest = records[0];
  if (newest?.example?.style !== 'ordered' || !newest.example.collection) return newest;
  // Keep collections together without skipping a more recent take saved by the member.
  for (const record of records) {
    if (record.example?.collection !== newest.example.collection) break;
    if (record.example.style === 'matched') return record;
  }
  return newest;
}
async function versions(selected = versionId) {
  const id = song.id,
    token = ++versionGeneration;
  const saved = await request('versions?song=' + enc(id));
  if (token !== versionGeneration || id !== song?.id) return;
  items('version', [
    opt('Choose a version', ''),
    ...saved.map((v) => opt((v.final ? '★ ' : '') + v.name, v.id)),
  ]);
  $('version').value = selected || '';
}
function remember() {
  if (song && draft && currentKey)
    caches.set(currentKey, { song, draft, drafts, versionId, sources, bar, mic, page });
}
function retainCurrentOption() {
  if (!drafts.includes(draft)) drafts.push(draft);
  optionContexts.set(draft, { song, sources, versionId, currentKey, outdatedGrid, bar, mic, page });
}
function openOption(value) {
  const remembered = optionContexts.get(value);
  ({ song, sources, versionId, currentKey, outdatedGrid } = remembered);
  if (remembered.bar != null) {
    ({ bar, mic, page } = remembered);
  }
  rhythmPicker.setLead(song);
  selectDraft(value, versionId);
}
const rhythmPicker = createRhythmPicker({
  request,
  searchKey,
  label: recordingLabel,
  context: () => ({ song, draft, editRevision, bar }),
  applyDraft: installLibraryDraft,
});
function installLibraryDraft(value, newSources, original) {
  const open = draft === original.draft && editRevision === original.editRevision;
  retainCurrentOption();
  const lead = newSources.get(value.song);
  optionContexts.set(value, {
    song: lead,
    sources: newSources,
    versionId: null,
    currentKey: JSON.stringify([lead.id, lead.arrangement]),
    outdatedGrid: false,
  });
  libraryMatches.add(value);
  drafts.push(value);
  if (open) {
    stopAudio();
    openOption(value);
    message('');
  } else drawChoices();
  return open;
}
function updateLink() {
  const url = new URL(location.href);
  url.searchParams.set('song', song.id);
  url.searchParams.set('arrangement', song.arrangement);
  for (const key of ['version', 'blank', 'bar', 'time']) url.searchParams.delete(key);
  if (versionId) url.searchParams.set('version', versionId);
  else if (blankDrafts.has(draft)) url.searchParams.set('blank', '1');
  history.replaceState(null, '', url);
}
function displayTime(t) {
  position = clamp(t || 0, 0, song.seconds);
  $('seek').value = position;
  const label = clockLabel(position);
  if ($('played').textContent !== label) {
    $('played').textContent = label;
    $('seek').setAttribute('aria-valuetext', label + ' of ' + clockLabel(song.seconds));
  }
  audience.update(position);
}
function hydrateAudience() {
  sheetController?.abort();
  const controller = new AbortController();
  sheetController = controller;
  const { signal } = controller;
  const assignments = [[{ title: song.title, end: song.seconds }], [], [], []];
  for (const part of [...draft.parts].sort((a, b) => a.startBar - b.startBar))
    assignments[part.mic].push({
      title:
        sources.get(part.sourceSong)?.title ||
        catalog.find((s) => s.id === part.sourceSong)?.title ||
        part.sourceSong,
      end: song.bars[part.endBar],
    });
  const fill = (words, lead = leadWords(song), missingWords = 'No timed words', rests = {}) => {
    const leads = leadsFor();
    for (const [j, lane] of leads.entries()) {
      const sheet = j ? song.otherLeads?.[j - 1] : { words: lead, label: song.title };
      const singer =
        leads.length > 1 && song.otherLeads?.length ? sheet?.label.match(/\(([^()]+)\)$/)?.[1] : null;
      audience.setLane(
        lane,
        sheet?.words || [],
        sheet ? [{ title: singer || sheet.label, end: song.seconds }] : [],
        sheet ? 'No timed lead lyrics' : 'No separate lead sheet',
      );
    }
    for (let i = 1; i <= 3; i++) {
      if (leads.includes(i)) continue;
      const empty = assignments[i].length ? missingWords : 'No vocal assigned';
      audience.setLane(
        i,
        words.filter((w) => w.mic === i),
        assignments[i],
        empty,
        rests[i],
        song.bars,
      );
    }
    displayTime(position);
  };
  fill([], undefined, 'Loading lyrics…');
  if (!draft.parts.length) return;
  const route = versionId && !edited.has(draft) ? 'versions/' + enc(versionId) + '/lyrics' : 'lyrics';
  request(route, route === 'lyrics' ? { draft } : undefined, 'json', signal)
    .then((sheet) => {
      if (!signal.aborted) fill(sheet.words, sheet.leadWords, undefined, sheet.rests);
    })
    .catch((err) => {
      if (!signal.aborted) {
        fill([], undefined, 'Lyrics unavailable');
        message('Could not load microphone lyrics. ' + err.message);
      }
    });
}
function selectDraft(value, savedId = null) {
  draft = value;
  versionId = savedId;
  draft.parts ||= [];
  draft.leadLayout ||= 'shared';
  renderLeadLayout();
  if (reviewedSong !== song) {
    reviewedSong = song;
    targetRange = null;
    populateTargets();
    showRecording(song, action(auditionOriginalPart), action(playFromSection), focusTarget);
  }
  $('open-save').disabled = false;
  $('save-status').textContent = edited.has(draft) ? 'Unsaved edits' : '';
  $('final').checked = !!draft.final;
  $('name').value = draft.name || song.title;
  drawChoices();
  selectBar(bar, mic);
  const evidence = value.summary;
  const summary = typeof evidence === 'string' ? evidence : evidence?.description || evidence?.text || '';
  $('summary').textContent = summary;
  $('summary').hidden = !summary;
  showSourceFilters();
  refreshSections();
  hydrateAudience();
  updateLink();
}
function dirty(audioChanged = true) {
  editRevision++;
  if (!drafts.includes(draft) && !versionId) drafts.push(draft);
  edited.add(draft);
  if (audioChanged) {
    delete draft.previewAudio;
    delete draft.summary;
    $('summary').hidden = true;
  }
  drawChoices();
  $('save-status').textContent = 'Unsaved edits';
  if (audioChanged) {
    if (audioState?.kind === 'mix' || pendingAudioKind === 'mix') stopAudio();
    hydrateAudience();
  }
}
function settings() {
  return {
    musicalVariation: $('variation').value,
    lyricVariety: $('variety').value,
    relationship: $('relationship').value,
  };
}
async function matchSong(autoSelect = true) {
  const generation = ++matchGeneration,
    token = songGeneration,
    original = draft;
  const options = await request('matches', {
    song: song.id,
    arrangement: song.arrangement,
    preferences: settings(),
  });
  if (generation !== matchGeneration || token !== songGeneration) return;
  const wasEditing = edited.has(original);
  drafts = [...options, ...drafts.filter((d) => edited.has(d) || libraryMatches.has(d))];
  if (
    options.length &&
    autoSelect &&
    draft === original &&
    !wasEditing &&
    !pendingDonor &&
    !audioState &&
    !pendingAudioKind
  ) {
    stopAudio();
    selectDraft(options[0]);
  } else drawChoices();
  message(options.length ? '' : 'No same-song matches are available. You can start blank.');
  return options;
}
async function openingMatch() {
  if (!preferChants.checked || !catalog.some((entry) => entry.chant && entry.id !== song.id))
    return matchSong();
  const lead = song, original = { draft, editRevision }, audioToken = audioGeneration;
  const untouched = () => song === lead && draft === original.draft && editRevision === original.editRevision &&
    audioGeneration === audioToken && !pendingDonor && !buildRequest;
  const reference = { song: lead.id, arrangement: lead.arrangement, leadRevision: lead.revision };
  const [options, result] = await Promise.all([
    matchSong(false),
    request('chant-match', reference).then((take) => ({ take }), (error) => ({ error })),
  ]);
  if (!options || !untouched()) return;
  if (result.take && preferChants.checked) {
    const take = result.take;
    try {
      const ids = Object.keys(take.sourceRevisions).filter((id) => id !== lead.id);
      const donors = await Promise.all(ids.map((id) => request('songs/' + enc(id))));
      if (!untouched()) return;
      if (preferChants.checked && donors.every((d) => d.revision === take.sourceRevisions[d.id])) {
        installLibraryDraft(take, new Map([lead, ...donors].map(s => [s.id, s])), original);
        return;
      }
    } catch (error) {
      result.error = error;
    }
  }
  if (!untouched()) return;
  if (options.length) selectDraft(options[0]);
  if (result.error) message('Could not load the chant match. ' + result.error.message);
}
function prefsFrom(value) {
  const p = value.preferences;
  if (!p) return;
  for (const [id, key] of [
    ['variation', 'musicalVariation'],
    ['variety', 'lyricVariety'],
    ['relationship', 'relationship'],
  ])
    if (p[key]) $(id).value = p[key];
}
async function openSong(id, arrangement, initial = {}, saved = null) {
  const token = ++songGeneration;
  ++versionGeneration;
  sheetController?.abort();
  rhythmPicker.clear();
  cancelPrimaryBuild();
  if (id !== song?.id) {
    rankingRequest?.abort();
    rankingKey = null;
    rankedSources = [];
    drawRankedSources();
  }
  ++matchGeneration;
  ++pickGeneration;
  ++searchGeneration;
  remember();
  stopAudio();
  message('Loading recording…');
  $('workspace').hidden = song?.id !== id;
  $('open-save').disabled = true;
  $('workspace').setAttribute('aria-busy', 'true');
  if (!saved && !initial.options && !initial.blank && (initial.version || !arrangement)) {
    let prefer = initial.version;
    if (!prefer) {
      const records = await request('versions?song=' + enc(id));
      if (token !== songGeneration) return;
      prefer = preferredVersion(records)?.id;
    }
    if (prefer) {
      saved = await request('versions/' + enc(prefer));
      if (token !== songGeneration) return;
      if (saved.song !== id) throw Error('This saved version belongs to another recording.');
      arrangement = saved.arrangement;
    }
  }
  const qs = new URLSearchParams();
  if (arrangement) qs.set('arrangement', arrangement);
  if (saved?.id) qs.set('version', saved.id);
  const loaded = await request('songs/' + enc(id) + '?' + qs);
  if (songGeneration !== token) return;
  currentKey = JSON.stringify([id, loaded.arrangement]);
  const existing = !saved && !initial.options && !initial.blank && caches.get(currentKey);
  const latestDrafts = caches.get(currentKey)?.drafts;
  if (saved) currentKey = '';
  song = loaded;
  outdatedGrid = false;
  sources = new Map([[song.id, song]]);
  bar = clamp(Number(initial.bar) || 0, 0, count() - 1);
  mic = 1;
  versionId = null;
  drafts = [];
  if (initial.time != null && Number.isFinite(Number(initial.time))) {
    bar = clamp(
      song.bars.findLastIndex((t) => t <= Number(initial.time)),
      0,
      count() - 1,
    );
  }
  page = Math.floor(bar / width()) * width();
  if (existing) {
    ({ song, drafts, versionId, sources, bar, mic, page } = existing);
  }
  position =
    initial.time != null && Number.isFinite(Number(initial.time))
      ? clamp(Number(initial.time), 0, song.seconds)
      : Math.max(0, song.bars[bar]);
  if (initial.bar == null && initial.time == null) position = 0;
  $('seek').max = song.seconds;
  $('duration').textContent = clockLabel(song.seconds);
  $('seek').setAttribute('aria-valuetext', clockLabel(position) + ' of ' + clockLabel(song.seconds));
  $('range').value = 'whole';
  $('solo').value = '';
  $('loop').checked = false;
  rhythmPicker.setLead(song);
  $('artist').textContent = [song.artist, editionLabels.get(song.id)].filter(Boolean).join(' · ');
  $('title').textContent = song.title;
  document.title = song.title + ' · MIDI Zone';
  favorites();
  items(
    'arrangement',
    song.arrangements.map((a) => opt(a.label, a.id)),
  );
  $('arrangement').value = song.arrangement;
  $('workspace').hidden = false;
  $('workspace').removeAttribute('aria-busy');
  $('lyrics-search').value = '';
  $('source-filter').value = 'current';
  if (saved && latestDrafts) drafts = latestDrafts;
  if (initial.options) drafts = initial.options;
  selectDraft(saved || initial.chosen || existing?.draft || blankDraft(), saved?.id ?? versionId);
  prefsFrom(draft);
  message('');
  if (song.stemStatus && (!song.stemStatus.guide || !song.stemStatus.drums))
    $('placed').textContent +=
      ' · Missing recorded ' +
      [!song.stemStatus.guide && 'lead', !song.stemStatus.drums && 'drums'].filter(Boolean).join(' and ');
  loadRankedSources();
  const work = [versions()];
  if (saved) {
    const pinnedSources = sources;
    const ids = [...new Set(saved.parts.map((p) => p.sourceSong))].filter((s) => s !== id);
    const hydration = Promise.all(ids.map((s) => request('songs/' + enc(s) + '?version=' + enc(saved.id))));
    work.push(
      hydration.then((donors) => {
        for (const source of donors) pinnedSources.set(source.id, source);
        if (songGeneration !== token || draft !== saved) return;
        if (donors.length) {
          showSourceFilters();
          drawTimeline();
          if (!pending) selectBar(bar, mic);
        }
      }),
    );
  }
  if (!existing && !initial.options && (!saved || !drafts.length))
    work.push(saved || initial.blank ? matchSong(false) : openingMatch());
  await Promise.all(work);
}
function selectBar(value, lane) {
  const oldBar = bar;
  bar = clamp(Math.round(value) || 0, 0, count() - 1);
  if (oldBar !== bar && audioState?.kind !== 'mix') displayTime(Math.max(0, song.bars[bar]));
  if (targetRange && (bar < targetRange.startBar || bar >= targetRange.endBar)) {
    clearTarget();
  }
  const nextMic = leadsFor().includes(lane) ? 1 : lane;
  if (mic !== nextMic && buildRequest) cancelPrimaryBuild();
  mic = nextMic;
  rhythmPicker.setBar();
  if (bar < page || bar >= page + width()) page = Math.floor(bar / width()) * width();
  const part = active();
  const section = sourceSection(part);
  picked = section ? { source: sources.get(part.sourceSong), sectionId: section.id } : undefined;
  pending = false;
  ++pickGeneration;
  $('mic').value = mic;
  $('match-mic').value = mic;
  for (const option of $('match-mic').options) option.disabled = leadsFor().includes(Number(option.value));
  loadRankedSources();
  drawTimeline();
  drawInspector();
}
function labelRange(part) {
  return number(part.startBar) + '–' + number(part.endBar - 1);
}
function drawTimeline() {
  if (!draft) return;
  const size = Math.min(width(), count() - page),
    target = $('timeline');
  visibleSize = width();
  target.replaceChildren();
  target.style.setProperty('--count', size);
  $('jump').min = number(0);
  $('jump').max = number(count() - 1);
  $('jump').value = number(bar);
  $('previous').disabled = page <= 0;
  $('next').disabled = page + size >= count();
  const selected = active();
  $('timeline-selection').textContent =
    'Editing mic ' + mic + ' · Bar ' + number(bar) + ' · ' + (selected ? placementLabel(selected) : 'Empty');
  paintRoll(size);
  drawTargetTracks(size);
  if (targetRange)
    $('timeline-selection').textContent =
      targetRange.label + ' · Bars ' + labelRange(targetRange) + ' · Mic ' + mic;
  for (let lane = 0; lane <= 3; lane++) {
    const row = node('div', '', 'lane'),
      rail = node('div', '', lane ? 'rail m' + lane : 'rail ticks');
    row.append(node('span', lane ? 'Mic ' + lane : 'Bar', 'lane-name'), rail);
    rail.dataset.lane = lane;
    for (let i = 0; i < size; i++) {
      const b = page + i,
        cell = node('button', lane ? '' : number(b), lane ? 'cell' : 'tick');
      cell.classList.toggle('current', b === bar && (!lane || lane === mic));
      cell.classList.toggle('in-scope', !!targetRange && b >= targetRange.startBar && b < targetRange.endBar);
      if (lane && leadsFor().includes(lane)) cell.disabled = true;
      cell.dataset.bar = b;
      cell.setAttribute('aria-label', (lane ? 'Mic ' + lane + ', ' : '') + 'bar ' + number(b));
      cell.onclick = () => selectBar(b, lane || mic);
      rail.append(cell);
    }
    if (lane && !leadsFor().includes(lane))
      for (const part of draft.parts.filter(
        (p) => p.mic === lane && p.startBar < page + size && p.endBar > page,
      )) {
        const block = node('div', '', 'block'),
          left = Math.max(page, part.startBar),
          right = Math.min(page + size, part.endBar);
        block.classList.toggle('active', part === active());
        block.style.left = ((left - page) * 100) / size + '%';
        block.style.width = ((right - left) * 100) / size + '%';
        const select = node('button', '', 'chunk');
        select.append(
          node('span', labelOf(part), 'chunk-section'),
          node('span', ' – ', 'chunk-separator'),
          node('span', sourceTitle(part), 'chunk-source'),
        );
        select.title = placementLabel(part) + ' · bars ' + labelRange(part);
        select.setAttribute('aria-label', select.title);
        select.onclick = (e) => {
          const r = rail.getBoundingClientRect();
          const targetBar = e.detail ? page + Math.floor(((e.clientX - r.left) / r.width) * size) : left;
          selectBar(clamp(targetBar, left, right - 1), lane);
          if (picked) action(playPhrase)();
        };
        if (part.startBar >= page) block.append(edge(rail, part, 'startBar', size));
        block.append(select);
        if (part.endBar <= page + size) block.append(edge(rail, part, 'endBar', size));
        rail.append(block);
      }
    target.append(row);
    if (!lane)
      target.append(
        keyLane(song, draft, page, size, number, (index) => {
          dirty(false);
          selectBar(index, mic);
          target.querySelector('.bar-key[data-bar="' + index + '"] select')?.focus({ preventScroll: true });
        }),
      );
  }
}
function edge(rail, part, side, size) {
  const handle = node('button', '│', 'edge');
  handle.setAttribute(
    'aria-label',
    'Drag ' + (side === 'startBar' ? 'start' : 'end') + ' of ' + placementLabel(part) + ' on mic ' + part.mic,
  );
  handle.title = handle.getAttribute('aria-label');
  handle.onpointerdown = (e) => {
    e.preventDefault();
    handle.setPointerCapture(e.pointerId);
    draggingBoundary = true;
    handle.onlostpointercapture = () => {
      draggingBoundary = false;
    };
    const startX = e.clientX,
      original = part[side],
      step = rail.getBoundingClientRect().width / size;
    const marker = node('div', '', 'play-marker');
    rail.append(marker);
    const indicate = (event) => {
      const proposed = original + Math.round((event.clientX - startX) / step);
      marker.style.left = clamp(((proposed - page) / size) * 100, 0, 100) + '%';
      return proposed;
    };
    indicate(e);
    handle.onpointermove = indicate;
    handle.onpointercancel = () => {
      marker.remove();
      handle.onpointermove = null;
    };
    handle.onpointerup = (event) => {
      const value = indicate(event);
      marker.remove();
      handle.onpointermove = handle.onpointerup = null;
      resize(draft.parts, part, side, value, count());
      dirty();
      selectBar(clamp(bar, part.startBar, part.endBar - 1), part.mic);
    };
  };
  return handle;
}
function inheritedGlide() {
  const entries = Object.entries(draft.glideByBar?.[mic] || {}).filter(([b]) => Number(b) <= bar);
  entries.sort((a, b) => Number(b[0]) - Number(a[0]));
  return entries[0]?.[1] ?? active()?.glideMs ?? 0;
}
function showReview(section) {
  const review = section?.review || {},
    analysis = section?.lyricAnalysis || {};
  $('lyric-review').hidden = !section;
  if (!section) return;
  $('moods').value = (review.mood || analysis.mood || []).join(', ');
  $('themes').value = (review.themes || analysis.themes || []).join(', ');
  const reviewed = Object.keys(review).length > 0 || analysis.confidence === 'reviewed';
  $('tag-evidence').textContent =
    (reviewed
      ? 'Reviewed tags'
      : analysis.confidence === 'inferred'
        ? 'Suggested tags'
        : 'No confident automatic tags') +
    (analysis.evidence?.length ? ' · ' + analysis.evidence.join(', ') : '');
  $('reset-tags').disabled = !reviewed;
  $('tag-status').textContent = '';
}
async function saveReview(reset = false) {
  const section = selectedSection(),
    source = picked?.source;
  if (!section || !source) return;
  const tags = (id) => [
    ...new Set(
      $(id)
        .value.split(',')
        .map((t) => t.trim().toLocaleLowerCase())
        .filter(Boolean),
    ),
  ];
  const data = reset ? { reset: true } : { mood: tags('moods'), themes: tags('themes') };
  $('save-tags').disabled = true;
  $('reset-tags').disabled = true;
  try {
    const result = await request('section-reviews', { song: source.id, section: section.id, ...data });
    if (reset) delete section.review;
    else section.review = { mood: data.mood, themes: data.themes };
    if (result.lyricAnalysis) section.lyricAnalysis = result.lyricAnalysis;
    else {
      // Read the current review independently of the editor's saved musical snapshot.
      const fresh = await request('songs/' + enc(source.id) + '?arrangement=' + enc(source.arrangement));
      section.lyricAnalysis = fresh.sections.find((s) => s.id === section.id)?.lyricAnalysis;
    }
    if (selectedSection() === section) {
      showReview(section);
      $('tag-status').textContent = reset ? 'Using automatic tags.' : 'Tags saved for this lyric section.';
    }
    if (source.id === song.id) await matchSong(false);
  } finally {
    $('save-tags').disabled = false;
    const current = selectedSection();
    $('reset-tags').disabled = !current?.review && current?.lyricAnalysis?.confidence !== 'reviewed';
  }
}
function showSheetNote() {
  const source = picked?.source,
    line = source?.voices.find((v) => v.id === $('voice').value);
  const alternate = line && (line.id !== source.voices[0]?.id || /backing|harmony|choir/i.test(line.label));
  $('sheet-note').hidden = !alternate;
  $('sheet-note').textContent = alternate
    ? 'Words follow the recording’s shared lyric sheet. MIDI follows ' + line.label + '.'
    : '';
  $('hear-guide').title = line?.sourceAudioLabel || 'The recorded guide may include several singers.';
}
function showFit() {
  const section = selectedSection(),
    el = $('fit-hint');
  let hints = [];
  if (section) {
    const part = active();
    const first = part && !pending ? part.startBar : bar;
    const same = part?.startBar === first;
    const end = same
      ? part.endBar
      : Math.min(
          count(),
          ...draft.parts.filter((p) => p.mic === mic && p.startBar > first).map((p) => p.startBar),
        );
    hints = fitHints(song, picked.source, section, first, end, num('rate'), num('offset'));
  }
  el.textContent = hints.join(' ');
  el.hidden = !hints.length;
}
function drawInspector() {
  const part = active(),
    section = selectedSection(),
    source = picked?.source;
  const editing = part && !pending;
  $('position').textContent = 'Bar ' + number(bar) + ' · Mic ' + mic;
  $('placed').textContent = part
    ? labelOf(part) + ' · bars ' + labelRange(part) + (part.reason ? ' · ' + part.reason : '')
    : 'Empty bar';
  const words = leadWords(song).filter((w) => w.start < song.bars[bar + 1] && w.end > song.bars[bar]);
  $('lead-words').textContent = words.length ? 'Lead lyric · ' + words.map((w) => w.text).join(' ') : '';
  $('lead-words').hidden = !words.length;
  $('source-name').textContent = section
    ? section.label + ' · ' + source.title + ' — ' + section.text
    : 'Choose a vocal section.';
  const voices = ((section && source?.voices) || []).filter((v) =>
    v.notes.some(([a, b]) => a < section.end && b > section.start),
  );
  items('voice', voices.length ? voices.map((v) => opt(v.label, v.id)) : [opt('No usable vocal MIDI', '')]);
  if (part && voices.some((v) => v.id === part.voice)) $('voice').value = part.voice;
  $('voice').disabled = !voices.length;
  $('audition').disabled = !section || !voices.length;
  $('hear-guide').hidden = !section || !source?.stemStatus?.guide;
  showSheetNote();
  showReview(section);
  $('add').disabled = !section || !voices.length || !song.parts.length;
  $('add').textContent = targetRange ? 'Place in ' + targetRange.label : 'Place at bar ' + number(bar);
  $('place-choice').disabled = $('add').disabled;
  $('place-choice').textContent = 'Place · ' + (targetRange ? labelRange(targetRange) : number(bar));
  const selected = new Set(part?.instruments || (song.parts.length ? [song.parts[0].id] : []));
  const anchors = $('anchors');
  anchors.replaceChildren();
  for (const inst of song.parts) {
    const label = node('label'),
      check = node('input');
    check.type = 'checkbox';
    check.value = inst.id;
    check.checked = selected.has(inst.id);
    check.onchange = () => applySettings();
    label.append(check, document.createTextNode(inst.label));
    anchors.append(label);
  }
  const values = {
    mode: part?.mode || 'gated',
    rate: part?.rate ?? 1,
    glide: inheritedGlide(),
    sustain: part?.sustainMs ?? 0,
    offset: part?.offsetBeats ?? 0,
    delay: part?.delay?.beats ?? 0,
    decay: Math.round((part?.delay?.decay ?? 0.4) * 100),
    reset: part?.delay?.resetBar != null ? number(part.delay.resetBar) : '',
  };
  for (const [id, value] of Object.entries(values)) {
    const el = $(id);
    if (el.tagName === 'SELECT') {
      const option = [...el.options].find(
        (o) => o.value === String(value) || Number(o.value) === Number(value),
      );
      if (!option) el.add(opt(String(value), value));
      el.value = option?.value ?? String(value);
    } else el.value = value;
  }
  showFit();
  $('reset').min = number(0);
  $('reset').max = number(count());
  $('edges').hidden = !editing;
  if (editing) {
    $('start').value = number(part.startBar);
    $('end').value = number(part.endBar - 1);
    for (const id of ['start', 'end']) {
      $(id).min = number(0);
      $(id).max = number(count() - 1);
    }
  }
  drawReturns();
  choices.highlight(source?.id, section?.id);
}
function inputPart() {
  const section = selectedSection();
  if (!section || !$('voice').value) throw Error('Choose a section with a sung MIDI line.');
  const instruments = [...$('anchors').querySelectorAll('input:checked')].map((e) => e.value);
  if (!instruments.length) throw Error('Choose at least one MIDI part to cover.');
  for (const id of ['glide', 'offset', 'sustain', 'decay', 'reset']) {
    if (!$(id).reportValidity()) throw Error('Check the value for ' + $(id).labels[0].textContent + '.');
  }
  const reset = $('reset').value;
  return {
    mic,
    startBar: bar,
    sourceSong: picked.source.id,
    section: section.id,
    voice: $('voice').value,
    instruments,
    mode: $('mode').value,
    rate: num('rate'),
    glideMs: num('glide'),
    offsetBeats: num('offset'),
    sustainMs: num('sustain'),
    delay: {
      beats: num('delay'),
      decay: num('decay') / 100,
      resetBar: reset === '' ? null : num('reset') - number(0),
    },
  };
}
function applySettings() {
  showFit();
  const part = active();
  if (pending || !part || !picked) return;
  try {
    const values = inputPart();
    delete values.startBar;
    if (targetRange) {
      const copy = { ...part, ...values, phraseStartBar: part.phraseStartBar ?? part.startBar };
      delete copy.reason;
      placeRange(draft.parts, copy, targetRange.startBar, targetRange.endBar);
    } else {
      Object.assign(part, values);
      delete part.reason;
    }
    dirty();
    drawReturns();
    message('');
  } catch (err) {
    message(err.message);
  }
}
function drawReturns() {
  const section = selectedSection(),
    box = $('return-list');
  box.replaceChildren();
  $('returns').hidden = true;
  if (!section) return;
  const instruments = [...$('anchors').querySelectorAll('input:checked')].map((e) => e.value);
  const bars = correspondingBars(song.patterns, bar, instruments).filter((i) => i >= 0 && i < count());
  const family = (s) =>
    s.label
      .toLowerCase()
      .replace(/[\d\W]+/g, ' ')
      .trim();
  const source = picked.source,
    alternatives = source.sections.filter((s) => s.id !== section.id && family(s) === family(section));
  for (const i of bars) {
    const row = node('div'),
      here = atBar(draft.parts, mic, i),
      label = node('label', '', 'return-label');
    const check = node('input');
    check.type = 'checkbox';
    check.value = i;
    label.append(
      check,
      document.createTextNode('Bar ' + number(i) + ' · ' + (here ? labelOf(here) : 'Empty')),
    );
    const choice = node('select');
    choice.setAttribute('aria-label', 'Vocal section for bar ' + number(i));
    for (const s of [section, ...alternatives]) choice.add(opt(s.label, s.id));
    row.append(label, choice);
    box.append(row);
  }
  $('returns').hidden = !bars.length;
}
let searchTimer;
function showSourceFilters() {
  const filter = $('source-filter'),
    previous = filter.value;
  for (const option of filter.querySelectorAll('[data-source]')) option.remove();
  const used = new Set(draft.parts.map((p) => p.sourceSong));
  for (const id of used) {
    if (id === song.id || !sources.has(id)) continue;
    const option = opt('Vocal source · ' + sources.get(id).title, 'donor:' + id);
    option.dataset.source = id;
    filter.append(option);
  }
  if (previous && [...filter.options].some((o) => o.value === previous)) filter.value = previous;
  const only = used.size === 1 ? [...used][0] : null;
  if (only && only !== song.id && filter.value === 'current') filter.value = 'donor:' + only;
}
function refreshSections() {
  clearTimeout(searchTimer);
  const token = ++searchGeneration;
  const query = searchKey($('lyrics-search').value).trim(),
    filter = $('source-filter').value;
  const local =
    filter === 'current' ? song : filter.startsWith('donor:') ? sources.get(filter.slice(6)) : null;
  if (local) {
    const hits = local.sections.filter((s) =>
      matchesText(query, s.label + ' ' + s.text + ' ' + local.title + ' ' + local.artist),
    );
    showResults(hits.map((s) => ({ ...s, song: local.id, title: local.title, artist: local.artist })));
  } else {
    searchTimer = setTimeout(
      action(async () => {
        const hits = await request(
          'sections?q=' + enc(query) + (filter === 'favorites' ? '&favorites=1' : ''),
        );
        if (token === searchGeneration) showResults(hits);
      }),
      query ? 100 : 0,
    );
  }
}
function showResults(rows) {
  const box = $('sections');
  choices.set(rows);
  $('section-count').textContent = rows.length + ' found';
  if (!rows.length) {
    const favorites = $('source-filter').value === 'favorites';
    const hint =
      favorites && !catalog.some((s) => s.favorite)
        ? 'Star a lead recording with ☆ Top song to browse its vocal sections here.'
        : favorites
          ? 'No vocal sections in your top songs match this search.'
          : 'No matching vocal sections.';
    box.append(node('p', hint, 'muted'));
  }
}
prepareWorkspace(message);
const choices = createChoiceList(
  action(async (row) => {
    const generation = ++pickGeneration;
    let source = sources.get(row.song);
    if (!source) source = await request('songs/' + enc(row.song));
    if (generation !== pickGeneration) return;
    sources.set(source.id, source);
    picked = { source, sectionId: row.id };
    pending = true;
    drawInspector();
    if ($('voice').value) await playPhrase();
    else if (source.stemStatus?.guide) await playPhrase(true);
    else message('This section has no usable sung MIDI line.');
  }),
  () => (targetRange ? targetRange.endBar - targetRange.startBar : 0),
);
function updateKaraoke() {
  if (!audioState || audio.hidden) return;
  const state = audioState,
    t = audio.currentTime + state.start,
    box = $('phrase-lyrics');
  if (state.kind !== 'phrase') displayTime(t);
  if (state.kind === 'phrase') {
    const fragment = document.createDocumentFragment(),
      frame = [];
    for (const [micNumber, words] of state.lanes) {
      // Use binary search on word onsets so full-song highlighting stays inexpensive.
      let lo = 0,
        hi = words.length;
      while (lo < hi) {
        const mid = (lo + hi) >> 1;
        if (words[mid].start <= t) lo = mid + 1;
        else hi = mid;
      }
      const i = Math.max(0, lo - 1),
        current = words[i];
      if (!current) continue;
      const hit = current.start <= t && t < current.end;
      const index = hit ? i : lo;
      if (!hit && (!words[index] || words[index].start - t > 1.5)) continue;
      frame.push(micNumber + ':' + index + ':' + Number(hit));
      const line = node('div', '', 'lyrics-line');
      line.append(
        node('small', state.kind === 'phrase' ? 'Lyrics' : micNumber ? 'Mic ' + micNumber : 'Lead'),
      );
      for (let j = Math.max(0, index - 2); j < Math.min(index + 5, words.length); j++) {
        const word = words[j];
        if (Math.abs(word.start - t) > 4 && j !== index) continue;
        line.append(node(j === index && hit ? 'mark' : 'span', word.text), ' ');
      }
      fragment.append(line);
    }
    if (state.frame !== frame.join('|')) {
      box.replaceChildren(fragment);
      state.frame = frame.join('|');
      box.hidden = !box.children.length;
    }
  }
  if (state.kind !== 'phrase') updateTimelineClock(t);
}
function updateTimelineClock(t) {
  const index = clamp(
    song.bars.findLastIndex((v) => v <= t),
    0,
    count() - 1,
  );
  if ($('follow-playback').checked && !draggingBoundary && (index < page || index >= page + width())) {
    page = Math.floor(index / width()) * width();
    drawTimeline();
  }
  const tick = $('timeline').querySelector('.tick[data-bar="' + index + '"]');
  if (tick !== clockTick) {
    clockTick?.removeAttribute('aria-current');
    tick?.setAttribute('aria-current', 'time');
    clockTick = tick;
  }
  const fraction = clamp((t - song.bars[index]) / (song.bars[index + 1] - song.bars[index]), 0, 1);
  const size = Math.min(width(), count() - page);
  for (const rail of $('timeline').querySelectorAll('.rail')) {
    let marker = rail.querySelector('.playback-position');
    if (!tick) {
      marker?.remove();
    } else {
      if (!marker) {
        marker = node('div', '', 'play-marker playback-position');
        rail.append(marker);
      }
      marker.style.left = ((index + fraction - page) * 100) / size + '%';
    }
  }
}
function tick() {
  updateKaraoke();
  if (!audio.paused && audioState) frameId = requestAnimationFrame(tick);
}
audio.onplay = () => {
  cancelAnimationFrame(frameId);
  if (audioState && audioState.kind !== 'phrase') $('play').textContent = 'Ⅱ Pause';
  frameId = requestAnimationFrame(tick);
};
audio.onpause = () => {
  $('play').textContent = '▶ Play';
  updateKaraoke();
};
audio.ontimeupdate = audio.onseeking = audio.onseeked = updateKaraoke;
audio.onended = () => {
  $('play').textContent = '▶ Play';
  if (!audio.loop) $('stop').disabled = true;
};
function grouped(words, solo) {
  const lanes = new Map();
  for (const w of words) {
    if (solo && w.mic !== solo) continue;
    if (!lanes.has(w.mic)) lanes.set(w.mic, []);
    lanes.get(w.mic).push(w);
  }
  for (const row of lanes.values()) row.sort((a, b) => a.start - b.start);
  return lanes;
}
async function startAudio(kind, load, fromSeconds = 0) {
  stopAudio();
  const token = audioGeneration;
  const controller = new AbortController();
  audioController = controller;
  pendingAudioKind = kind;
  message(
    kind === 'phrase' ? 'Loading vocal section…' : load.url ? 'Opening song audio…' : 'Rendering preview…',
  );
  $('stop').disabled = false;
  try {
    // Saved performance URLs support range requests; attach before the first await
    // to preserve the tap that authorizes playback on mobile.
    const result = typeof load === 'function' ? await load(controller.signal) : load;
    if (audioGeneration !== token) return;
    objectUrl = result.blob ? URL.createObjectURL(result.blob) : null;
    audio.src = result.url || objectUrl;
    audio.loop = kind === 'mix' && $('loop').checked;
    pendingAudioKind = null;
    audioState = { kind, ...result, blob: undefined };
    audio.hidden = false;
    if (fromSeconds > 0) audio.currentTime = fromSeconds;
    await audio.play();
    if (audioGeneration === token) {
      $('stop').disabled = false;
      message('');
      updateKaraoke();
    }
  } catch (error) {
    if (audioGeneration === token) {
      if (error.name === 'NotAllowedError' && audioState) {
        message('Tap Play on the audio player.');
        return;
      }
      stopAudio();
      throw error;
    }
  }
}
async function playPhrase(guide = false) {
  const s = selectedSection();
  if (!s || (!guide && !$('voice').value)) return;
  const params = new URLSearchParams({
    song: picked.source.id,
    section: s.id,
    voice: $('voice').value,
    arrangement: picked.source.arrangement,
  });
  if (guide) params.set('monitor', 'guide');
  if (draft.id || draft.baseVersion) params.set('version', draft.id || draft.baseVersion);
  await startAudio('phrase', async (signal) => {
    const res = await request('phrase?' + params, undefined, 'response', signal);
    const start = res.headers.has('X-Phrase-Start') ? Number(res.headers.get('X-Phrase-Start')) : s.start;
    return {
      blob: await res.blob(),
      start,
      lanes: grouped(
        s.words.map(([text, start, end]) => ({ text, start, end, mic: 0 })),
        null,
      ),
    };
  });
}
async function playMix(replace = false) {
  const whole = $('range').value === 'whole';
  const selection = $('range').value === 'selection' ? targetRange : null;
  const first = whole ? 0 : (selection?.startBar ?? bar);
  const end = whole ? count() : (selection?.endBar ?? Math.min(count(), bar + num('range'))),
    solo = num('solo') || null;
  const start = whole ? 0 : Math.max(0, song.bars[first]);
  const current =
    !audio.ended && (whole || replace) && position < Math.min(song.seconds, song.bars[end])
      ? Math.max(0, position - start)
      : 0;
  const selected = { draft, first, end, solo };
  if (whole && versionId && !edited.has(draft)) {
    const url = 'api/versions/' + enc(versionId) + '/mix.mp3' + (solo ? '?solo=' + solo : '');
    await startAudio('mix', { url, start, first, end }, current);
  } else if (whole && !solo && draft.previewAudio) {
    await startAudio('mix', { url: draft.previewAudio, start, first, end }, current);
  } else {
    await startAudio(
      'mix',
      async (signal) => {
        const res = await request('preview', selected, 'response', signal);
        return { blob: await res.blob(), start, first, end };
      },
      current,
    );
  }
}
async function auditionOriginalPart(part) {
  let first = bar;
  if (part.notes) {
    const end = song.bars[Math.min(count(), first + 4)];
    const notes = part.notes.filter((n) => n[3] > 0);
    if (!notes.some((n) => n[1] > song.bars[first] && n[0] < end)) {
      const next = notes.find((n) => n[0] >= end) || notes[0];
      first = clamp(
        song.bars.findLastIndex((t) => t <= next[0]),
        0,
        count() - 1,
      );
    }
  }
  const data = new URLSearchParams({
    song: song.id,
    arrangement: song.arrangement,
    kind: part.kind,
    part: part.id,
    first,
  });
  const saved = versionId || draft.baseVersion;
  if (saved) data.set('version', saved);
  selectBar(first, mic);
  await startAudio('part', {
    url: 'api/original-part?' + data,
    first,
    end: Math.min(count(), first + 4),
    start: Math.max(0, song.bars[first]),
  });
  if (audioState?.kind === 'part') message('Solo · ' + part.label);
}
async function playFromSection(section) {
  stopAudio();
  focusTarget('section', section.id);
  displayTime(section.start);
  $('range').value = 'whole';
  $('solo').value = '';
  await playMix();
}
async function chooseMatch() {
  const value = $('match').value;
  cancelPrimaryBuild();
  if (!value) return;
  const chosen = drafts[Number(value)];
  if (value.startsWith('donor:')) {
    const donor = value.slice(6),
      row = rankedSources.find((r) => r.song === donor);
    if (!row) return;
    const controller = new AbortController(),
      original = { draft, editRevision };
    const base = structuredClone(draft), baseSources = new Map(sources), reference = micReference();
    buildRequest = controller;
    pendingDonor = donor;
    $('match-retry').hidden = true;
    $('match-status').textContent = 'Arranging vocals from ' + row.title + '…';
    try {
      const take = await rhythmPicker.prepareDraft(
        row,
        { song: song.id, arrangement: song.arrangement, ...reference },
        'matched',
        controller.signal,
      );
      if (controller.signal.aborted) return;
      if (baseSources.get(base.song)?.revision !== row.leadRevision)
        throw Error('This saved grid has changed. Open the current song to match this mic.');
      const keep = base.parts.filter(p => p.mic !== reference.mic);
      const keptIds = new Set(keep.map(p => p.sourceSong));
      if (keptIds.has(donor) && base.sourceRevisions?.[donor] && base.sourceRevisions[donor] !== row.sourceRevision)
        throw Error('Another mic uses an older edition of this recording.');
      const combined = { ...base, name: take.draft.name, parts: [...keep, ...take.draft.parts],
        baseVersion: base.id || base.baseVersion, final: false,
        sourceRevisions: { ...Object.fromEntries(Object.entries(base.sourceRevisions || {}).filter(([k]) => keptIds.has(k))),
          ...take.draft.sourceRevisions } };
      for (const field of ['id', 'summary', 'previewAudio', 'micMatches', 'rhythmMatch', 'example']) delete combined[field];
      pendingDonor = '';
      const opened = installLibraryDraft(combined, new Map([...baseSources, ...take.sources]), original);
      $('match-status').textContent = opened
        ? 'Using vocals from ' + row.title + '.'
        : 'Ready in Working arrangements. Your current edit is still open.';
    } catch (err) {
      if (!controller.signal.aborted) {
        $('match-status').textContent = err.message;
        $('match-retry').hidden = false;
      }
    } finally {
      if (!controller.signal.aborted) {
        buildRequest = null;
        pendingDonor = '';
        syncMatchSelection();
      }
    }
    return;
  }
  if (!chosen) return;
  const playing = audioState?.kind === 'mix' && !audio.paused;
  if (edited.has(draft) || libraryMatches.has(draft)) retainCurrentOption();
  if (optionContexts.has(chosen)) {
    openOption(chosen);
    if (playing) await playMix(true);
    else stopAudio();
  } else if (versionId || outdatedGrid) {
    // A saved edition can have a different grid from a new auto match.
    await openSong(chosen.song, chosen.arrangement, { bar, chosen, options: drafts });
    if (playing) await playMix();
  } else {
    selectDraft(chosen);
    if (playing) await playMix(true);
    else stopAudio();
  }
}
$('arrangement').onchange = action(() => openSong(song.id, $('arrangement').value, { bar }));
$('favorite').onclick = action(async () => {
  const current = catalog.find((s) => s.id === song.id);
  if (!current) return;
  $('favorite').disabled = true;
  try {
    await request('favorites', { song: current.id, favorite: !current.favorite });
    current.favorite = !current.favorite;
    if ($('source-filter').value === 'favorites') refreshSections();
  } finally {
    favorites();
  }
});
$('blank').onclick = () => {
  cancelPrimaryBuild();
  if (edited.has(draft) && !drafts.includes(draft)) drafts.push(draft);
  stopAudio();
  selectDraft(blankDraft());
  message('');
};
$('match').onchange = action(chooseMatch);
preferChants.onchange = action(async () => {
  storePreference('prefer-chants', preferChants.checked);
  await Promise.all([loadRankedSources(true), rhythmPicker.refresh()]);
});
$('match-retry').onclick = () => loadRankedSources(true);
$('rematch').onclick = action(async () => {
  message('Finding same-song matches…');
  await matchSong(!edited.has(draft) && !versionId);
});
$('version').onchange = action(async () => {
  const id = $('version').value;
  if (id)
    await openSong(song.id, null, {
      version: id,
      bar,
      time: position < song.seconds - 0.2 ? position : 0,
    });
});
$('mic').onchange = () => selectBar(bar, num('mic'));
$('match-mic').onchange = () => { cancelPrimaryBuild(); selectBar(bar, num('match-mic')); };
function browseBar(index) {
  if (audioState?.kind === 'mix' && (index < page || index >= page + width()))
    $('follow-playback').checked = false;
  selectBar(index, mic);
}
$('jump').onchange = () => browseBar(num('jump') - number(0));
$('previous').onclick = () => browseBar(Math.max(0, page - width()));
$('next').onclick = () => browseBar(Math.min(count() - 1, page + width()));
$('follow-playback').onchange = () => updateTimelineClock(position);
addEventListener('resize', () => {
  if (draft && width() !== visibleSize) {
    page = Math.floor(bar / width()) * width();
    drawTimeline();
  }
});
$('lyrics-search').oninput = $('source-filter').onchange = refreshSections;
$('seek').oninput = () => {
  const seek = num('seek');
  if (audioState && audioState.kind !== 'phrase') {
    if (seek >= audioState.start && seek <= Math.min(song.seconds, song.bars[audioState.end]))
      audio.currentTime = seek - audioState.start;
    else stopAudio();
  }
  displayTime(seek);
  updateTimelineClock(seek);
};
$('play').onclick = action(async () => {
  if (pendingAudioKind === 'mix') return;
  if (!audioState || audioState.kind === 'phrase' || audio.ended) await playMix();
  else if (audio.paused) await audio.play();
  else audio.pause();
});
$('stop').onclick = () => {
  const start = audioState && audioState.kind !== 'phrase' ? audioState.start : null;
  stopAudio();
  if (start != null) displayTime(start);
  message('');
};
$('audition').onclick = action(() => playPhrase());
$('hear-guide').onclick = action(() => playPhrase(true));
$('save-tags').onclick = action(() => saveReview(false));
$('reset-tags').onclick = action(() => saveReview(true));
$('loop').onchange = () => {
  if (audioState?.kind === 'mix') audio.loop = $('loop').checked;
};
$('solo').onchange = action(async () => {
  if (audioState?.kind === 'mix') await playMix(true);
});
$('range').onchange = action(async () => {
  if (audioState?.kind === 'mix') await playMix();
});
$('add').onclick = action(() => {
  const part = inputPart();
  pinSource(picked.source);
  if (targetRange) placeRange(draft.parts, part, targetRange.startBar, targetRange.endBar);
  else place(draft.parts, part, count());
  stopAudio();
  dirty();
  selectBar(bar, mic);
  message('Placed ' + labelOf(part) + ' on mic ' + mic + ' at bar ' + number(bar) + '.');
});
$('voice').onchange = action(async () => {
  showSheetNote();
  applySettings();
  await playPhrase();
});
for (const id of ['mode', 'rate', 'offset', 'sustain', 'delay', 'decay', 'reset'])
  $(id).onchange = applySettings;
$('glide').onchange = () => {
  if (!$('glide').reportValidity()) return;
  draft.glideByBar ||= {};
  draft.glideByBar[mic] ||= {};
  draft.glideByBar[mic][bar] = num('glide');
  dirty();
};
for (const [id, side] of [
  ['start', 'startBar'],
  ['end', 'endBar'],
])
  $(id).onchange = () => {
    if (!$(id).reportValidity()) return;
    const part = active();
    if (!part) return;
    resize(draft.parts, part, side, num(id) - number(0) + (id === 'end' ? 1 : 0), count());
    dirty();
    selectBar(clamp(bar, part.startBar, part.endBar - 1), mic);
  };
$('remove').onclick = () => {
  const part = active();
  if (!part) return;
  if (targetRange) placeRange(draft.parts, { mic }, targetRange.startBar, targetRange.endBar, true);
  else draft.parts.splice(draft.parts.indexOf(part), 1);
  dirty();
  selectBar(bar, mic);
};
$('apply-returns').onclick = action(() => {
  const part = inputPart(),
    rows = [...$('return-list').children];
  const selected = rows.filter((row) => row.querySelector('input').checked);
  if (selected.length) pinSource(picked.source);
  for (const row of selected) {
    const startBar = Number(row.querySelector('input').value);
    const repeated = { ...structuredClone(part), startBar, section: row.querySelector('select').value };
    place(draft.parts, repeated, count());
  }
  if (selected.length) {
    dirty();
    selectBar(bar, mic);
    message('Placed ' + selected.length + ' matching returns.');
  }
});
$('name').oninput = () => {
  draft.name = $('name').value;
  dirty(false);
};
$('final').onchange = () => {
  draft.final = $('final').checked;
  dirty(false);
};
$('save').onclick = action(async () => {
  const name = $('name').value.trim();
  if (!name) {
    $('name').focus();
    throw Error('Enter a version name.');
  }
  $('save').disabled = true;
  const generation = songGeneration,
    original = draft,
    revision = editRevision;
  try {
    const copy = { ...draft, name, final: $('final').checked };
    delete copy.example;
    delete copy.previewAudio;
    const saved = await request('versions', copy);
    if (generation !== songGeneration || original !== draft) return;
    await versions(saved.id);
    if (generation !== songGeneration || original !== draft) return;
    if (revision !== editRevision) {
      drawChoices();
      $('save-status').textContent = 'Saved ' + name + ' · Subsequent edits are still open';
      return;
    }
    edited.delete(original);
    selectDraft(saved, saved.id);
    $('save-version').hidePopover();
    $('save-status').textContent = 'Saved ' + name + (saved.final ? ' · Final for performance' : '');
  } finally {
    $('save').disabled = false;
  }
});
let refreshing = false;
const refreshLibrary = action(async () => {
  if (!song || refreshing) return;
  refreshing = true;
  try {
    const was = song.id,
      old = catalog.find((s) => s.id === was)?.revision;
    const latest = await request('songs');
    const oldRows = new Map(catalog.map((row) => [row.id, row]));
    const catalogChanged =
      oldRows.size !== latest.length || latest.some((row) => {
        const old = oldRows.get(row.id);
        return old?.revision !== row.revision || old?.chant !== row.chant;
      });
    indexCatalog(latest);
    favorites();
    const fresh = latest.find((s) => s.id === was)?.revision;
    if (old != null && fresh != null && old !== fresh && song.id === was) {
      if (!versionId && !edited.has(draft)) {
        currentKey = '';
        caches.delete(JSON.stringify([song.id, song.arrangement]));
        await openSong(song.id, song.arrangement, { bar });
      } else {
        outdatedGrid = true;
        await matchSong(false);
        message('Auto matches updated. Your current arrangement is open.');
      }
    }
    if (catalogChanged && song?.id === was) {
      loadRankedSources(true);
      await rhythmPicker.refresh();
    }
  } finally {
    refreshing = false;
  }
});
addEventListener('focus', refreshLibrary);
setInterval(() => {
  if (!document.hidden && song) refreshLibrary();
}, 60000);
$('place-choice').onclick = () => $('add').click();

await action(async () => {
  indexCatalog(await request('songs'));
  const explicitVersion = params.get('version');
  const requested =
    params.get('song') || (explicitVersion ? (await request('versions/' + enc(explicitVersion))).song : null);
  if (document.referrer) {
    const previous = new URL(document.referrer);
    if (
      previous.origin === location.origin &&
      previous.pathname === location.pathname &&
      !isSongPage(previous.searchParams)
    )
      $('back-songs').href = './' + previous.search;
  }
  const initial = requested
    ? catalog.find((s) => s.id === requested) || (explicitVersion ? { id: requested } : null)
    : catalog.find((s) => s.id === 'blue-da-ba-dee-d3c63f') || catalog[0];
  if (!initial) {
    message(requested ? 'This recording is unavailable.' : 'The library is empty.');
    return;
  }
  await openSong(initial.id, params.get('arrangement'), {
    version: explicitVersion,
    blank: !explicitVersion && params.get('blank') === '1',
    bar: params.get('bar'),
    time: params.get('time'),
  });
})();

function renderLeadLayout() {
  const leads = leadsFor();
  for (const input of $('lead-layout').querySelectorAll('input')) {
    input.checked = input.value === draft.leadLayout;
    input.onchange = () => {
      draft.leadLayout = input.value;
      renderLeadLayout();
      selectBar(bar, mic);
      dirty();
    };
  }
  for (const panel of $('karaoke').children) {
    const lane = Number(panel.dataset.mic),
      i = leads.indexOf(lane);
    const name = i < 0 ? 'Mic ' + lane : leads.length === 1 ? 'Lead' : 'Lead ' + (i + 1);
    panel.querySelector('h3').textContent = name;
    panel.setAttribute('aria-label', name + ' lyrics');
    panel.onclick = () => {
      if (i < 0 && mic !== lane) selectBar(bar, lane);
    };
  }
  for (const option of $('mic').options) option.disabled = leads.includes(Number(option.value));
}
function populateTargets() {
  targets.section.clear();
  targets.pattern.clear();
  for (const s of song.sections) targets.section.set(s.id, s);
  const names = new Map(song.parts.map((p) => [p.id, p.label]));
  (song.patterns || []).forEach((pattern, i) => {
    const label = pattern.instruments.map((id) => names.get(id) || id).join(' + ') || 'Pattern ' + (i + 1);
    for (const hit of pattern.hits)
      if (hit >= 0 && hit + pattern.length <= count())
        targets.pattern.set(i + '-' + hit, { label, startBar: hit, endBar: hit + pattern.length });
  });
  clearTarget();
}
function markTarget(kind, id) {
  const host = $('original-recording');
  host.querySelector('[aria-pressed="true"]')?.setAttribute('aria-pressed', 'false');
  if (kind)
    host
      .querySelector('[data-target="' + kind + '"][data-id="' + CSS.escape(id) + '"]')
      ?.setAttribute('aria-pressed', 'true');
}
function clearTarget() {
  targetRange = null;
  markTarget();
  if ($('range').value === 'selection') $('range').value = 'whole';
  $('range').querySelector('[value=selection]').hidden = true;
  choices.render();
}
function focusTarget(kind, id) {
  const target = targets[kind].get(id);
  if (!target) return;
  targetRange = { ...target, kind, id };
  markTarget(kind, id);
  choices.render();
  stopAudio();
  selectBar(targetRange.startBar, mic);
  displayTime(Math.max(0, song.bars[bar]));
  $('range').querySelector('[value=selection]').hidden = false;
  $('range').value = 'selection';
}
function drawTargetTracks(size) {
  const host = $('target-tracks');
  host.replaceChildren();
  for (const kind of ['section', 'pattern']) {
    const lane = node('div', '', 'target-lane');
    lane.setAttribute('aria-label', kind === 'section' ? 'Lyric sections' : 'Note patterns');
    let previous = page;
    const sorted = [...targets[kind]].sort(
      (a, b) => a[1].startBar - b[1].startBar || b[1].endBar - a[1].endBar,
    );
    for (const [id, target] of sorted) {
      const { startBar: start, endBar: end } = target;
      const selected = targetRange?.kind === kind && targetRange.id === id;
      if (end <= page || start >= page + size || (Math.max(page, start) < previous && !selected)) continue;
      const left = Math.max(page, start),
        right = Math.min(page + size, end);
      const button = node('button', target.label);
      button.style.left = ((left - page) * 100) / size + '%';
      button.style.width = ((right - left) * 100) / size + '%';
      button.setAttribute('aria-pressed', String(selected));
      button.title = target.label + ' · ' + labelRange(target);
      button.onclick = () => focusTarget(kind, id);
      lane.append(button);
      previous = right;
    }
    if (lane.children.length) host.append(lane);
  }
}
function paintRoll(size) {
  const canvas = $('piano-roll'),
    ctx = canvas.getContext('2d');
  const w = (canvas.width = Math.max(200, canvas.clientWidth)),
    h = (canvas.height = 65);
  const first = song.bars[page],
    end = song.bars[page + size],
    scale = w / (end - first);
  ctx.fillStyle = '#334a3e';
  for (const t of song.bars.slice(page, page + size + 1)) ctx.fillRect((t - first) * scale, 0, 1, h);
  const visible = [];
  for (const track of song.parts)
    for (const n of track.notes) {
      if (n[0] >= end) break;
      if (n[1] > first) visible.push(n);
    }
  if (!visible.length) return;
  let low = 127,
    high = 0;
  for (const n of visible) {
    low = Math.min(low, n[2]);
    high = Math.max(high, n[2]);
  }
  ctx.fillStyle = '#a0bdab';
  for (const [a, b, pitch] of visible)
    ctx.fillRect(
      (a - first) * scale,
      3 + ((high - pitch) * (h - 7)) / Math.max(1, high - low),
      Math.max(2, (b - a) * scale),
      2,
    );
}
