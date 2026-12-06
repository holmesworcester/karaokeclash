import { createAudience, clockLabel } from './player.js';
import { renderReview } from './review.js';

const $ = (id) => document.getElementById(id);
const make = (tag, cls = '', text = '') =>
  Object.assign(document.createElement(tag), { className: cls, textContent: text });
const clamp = (n, lo, hi) => Math.min(hi, Math.max(lo, n));
const searchText = (s) =>
  String(s || '')
    .normalize('NFD')
    .replace(/\p{M}/gu, '')
    .toLocaleLowerCase();
const percent = (n) => Math.round(n * 100) + '%';
const tones = ['#e5ca8e', '#f0a18a', '#91c5e4', '#a8d6ad'];
const layouts = ['pane', 'timeline', 'list'];
const layoutFrom = (name) => (layouts.includes(name) ? name : 'pane');
const byName = new Intl.Collator(undefined, { sensitivity: 'base', numeric: true });

async function open() {
  const response = await fetch('data.json');
  if (!response.ok) throw Error('The song passage could not be loaded.');
  const data = await response.json();
  const song = data.song,
    clip = data.window,
    bars = clip.bars,
    length = clip.duration;
  const singers = new Map(data.mics.map((m) => [m.mic, m]));
  const kept = new Map(data.mics.map((m) => [m.mic, m.defaultId])),
    chosen = new Map(kept);
  const choice = (mic) => singers.get(mic).options.find((o) => o.id === chosen.get(mic));
  // Keep the original lead at bottom right. Use the neighbouring panes first;
  // the first accompaniment mic stays available in every layout.
  const leadPanes = { shared: [0], duet: [0, 3], trio: [0, 3, 2] };
  const preferenceKey = 'song-page/lead-layout/' + data.versionId;
  let leadLayout = data.leadLayout || 'shared';
  try { leadLayout = localStorage.getItem(preferenceKey) || leadLayout; } catch {}
  if (!Object.hasOwn(leadPanes, leadLayout)) leadLayout = 'shared';
  const isLead = lane => leadPanes[leadLayout].includes(lane);
  let mic = 1,
    bar = bars[0],
    layout,
    openPicker = false,
    cursor = 0,
    filterResults = [];
  let sortColumn = 'length',
    sortDirection = 'desc';
  let ctx,
    master,
    playing = false,
    pending = false,
    clockStart = 0,
    position = 0,
    run = 0,
    raf;
  const buffers = new Map(),
    voices = new Map();

  $('title').textContent = song.title;
  $('artist').textContent = song.artist;
  $('passage').textContent = 'Bars ' + bars[0].number + '–' + bars.at(-1).number;
  $('bar').replaceChildren(...bars.map((b) => new Option(b.number, b.number)));
  $('seek').max = length;
  const audience = createAudience($('mic-panes'));
  const panels = new Map(),
    slots = new Map();
  for (const pane of $('mic-panes').children) {
    const lane = Number(pane.dataset.mic),
      header = pane.querySelector('header'),
      label = header.querySelector('h3');
    panels.set(lane, pane);
    pane.classList.add('mic-pane');
    header.classList.add('mic-head');
    const source = pane.querySelector('.audience-source');
    source.classList.add('source');
    header.after(source);
    pane.querySelector('.audience-lines').classList.add('lyrics');
    if (lane) {
      const select = make('button', 'mic-name', 'Mic ' + lane);
      select.setAttribute('aria-label', 'Edit mic ' + lane);
      select.onclick = () => selectMic(lane);
      pane.addEventListener('click', (event) => {
        if (layout === 'list' && !event.target.closest('button')) selectMic(lane);
      });
      label.replaceChildren(select);
      const slot = make('div', 'pane-pick');
      slots.set(lane, slot);
      pane.append(slot);
      label.append(make('span', 'reserved-lead', 'Lead'));
    } else {
      const leadLabel = make('label', 'lead-label');
      const mode = make('select');
      mode.id = 'lead-mode';
      mode.setAttribute('aria-label', 'Lead monitoring');
      mode.append(
        new Option('Real lead', 'real'),
        new Option('MIDI lead', 'midi'),
        new Option('No lead', 'none'),
      );
      mode.onchange = () => replaceAudio('lead').catch(showError);
      leadLabel.append(mode);
      pane.append(leadLabel);
    }
  }
  function setWords(lane) {
    const panel = panels.get(lane);
    panel.dataset.role = isLead(lane) ? 'lead' : 'accompaniment';
    panel.setAttribute('aria-label', isLead(lane) ? 'Lead lyrics' : 'Mic ' + lane + ' lyrics');
    const leadLabel = panel.querySelector('.reserved-lead');
    if (leadLabel) leadLabel.hidden = !isLead(lane);
    const option = isLead(lane) ? null : choice(lane);
    const part = leadPanes[leadLayout].indexOf(lane);
    const words = option ? option.words : leadLayout === 'shared' ? data.leadWords
      : data.leadParts?.[part]?.words || (part === 0 ? data.leadWords : []);
    const rests = [];
    if (option) {
      for (const b of bars) {
        if (option.notes.some(([a, z]) => a < b.end && z > b.start)) continue;
        const tail = rests.at(-1);
        if (tail?.end === b.start) tail.end = b.end;
        else rests.push({ start: b.start, end: b.end });
      }
      for (const rest of rests) rest.returns = rest.end < length - 0.001;
    }
    audience.setLane(
      lane,
      words,
      words.length ? [{ title: option?.title || song.title, end: length }] : [],
      isLead(lane) ? 'No lead line in these bars' : 'No sung words',
      rests,
      [...bars.map((b) => b.start), length],
    );
  }
  for (const lane of panels.keys()) setWords(lane);
  function showError(error) {
    $('status').textContent = error.message;
  }
  function audioContext() {
    if (!ctx) {
      ctx = new AudioContext();
      master = ctx.createGain();
      master.gain.value = 0.73;
      master.connect(ctx.destination);
    }
    return ctx;
  }
  function buffer(file) {
    if (!buffers.has(file)) {
      const task = (async () => {
        const res = await fetch(file);
        if (!res.ok) throw Error('Could not open the audio clip. Try playing again.');
        return audioContext().decodeAudioData(await res.arrayBuffer());
      })();
      buffers.set(file, task);
      task.catch(() => buffers.delete(file));
    }
    return buffers.get(file);
  }
  function fileFor(key) {
    if (key === 'drums') return data.audio.drums;
    if (key === 'lead')
      return { real: data.audio.lead, midi: data.audio.leadMidi, none: null }[$('lead-mode').value];
    return isLead(key) ? null : choice(key).audio;
  }
  const trackKeys = ['drums', 'lead', 1, 2, 3];
  function time(at = ctx?.currentTime || 0) {
    if (!playing) return position;
    const t = position + Math.max(0, at - clockStart);
    return $('loop').checked ? t % length : Math.min(t, length);
  }
  function retire(key, at, fade = 0.012) {
    const old = voices.get(key);
    if (!old) return;
    voices.delete(key);
    const level = old.gain.gain;
    level.cancelScheduledValues(at);
    level.setValueAtTime(level.value, at);
    level.linearRampToValueAtTime(0, at + fade);
    old.source.stop(at + fade + 0.001);
  }
  function playTrack(key, audioBuffer, at, offset) {
    retire(key, at);
    if (!audioBuffer) return;
    const source = ctx.createBufferSource(),
      gain = ctx.createGain();
    source.buffer = audioBuffer;
    source.loop = $('loop').checked;
    source.loopEnd = Math.min(length, audioBuffer.duration);
    gain.gain.setValueAtTime(0, at);
    gain.gain.linearRampToValueAtTime(1, at + 0.012);
    source.connect(gain);
    gain.connect(master);
    source.onended = () => {
      source.disconnect();
      gain.disconnect();
    };
    source.start(at, Math.min(offset, audioBuffer.duration - 0.001));
    voices.set(key, { source, gain });
  }
  async function replaceAudio(key) {
    if (!playing) return;
    const token = run,
      file = fileFor(key),
      sound = file ? await buffer(file) : null;
    if (!playing || token !== run || file !== fileFor(key)) return;
    const at = ctx.currentTime + 0.006;
    playTrack(key, sound, at, time(at));
  }
  function pause() {
    position = time();
    playing = false;
    pending = false;
    run++;
    for (const key of [...voices.keys()]) retire(key, ctx.currentTime);
    $('play').textContent = '▶ Play';
    cancelAnimationFrame(raf);
    paint();
  }
  async function play() {
    if (playing || pending) {
      pause();
      return;
    }
    const token = ++run;
    pending = true;
    $('play').textContent = 'Loading…';
    $('status').textContent = '';
    try {
      await audioContext().resume();
      while (token === run) {
        const paths = trackKeys.map(fileFor),
          sounds = await Promise.all(paths.map((path) => (path ? buffer(path) : null)));
        if (token !== run) return;
        if (paths.some((p, i) => p !== fileFor(trackKeys[i]))) continue;
        if (position >= length - 0.01) position = 0;
        clockStart = ctx.currentTime + 0.025;
        playing = true;
        pending = false;
        trackKeys.forEach((key, i) => playTrack(key, sounds[i], clockStart, position));
        $('play').textContent = 'Ⅱ Pause';
        tick();
        return;
      }
    } catch (error) {
      if (token === run) {
        pause();
        showError(error);
      }
    }
  }
  function seek(t) {
    position = clamp(t, 0, length);
    if (playing) {
      if (position >= length - 0.001) position = $('loop').checked ? 0 : length;
      clockStart = ctx.currentTime + 0.006;
      for (const key of trackKeys) replaceAudio(key).catch(showError);
    }
    paint();
  }
  $('play').onclick = play;
  $('seek').oninput = () => seek(Number($('seek').value));
  $('loop').onchange = () => {
    if (playing) {
      // Rebase on the audible phase before changing the clocks' wrap behavior.
      const elapsed = position + Math.max(0, ctx.currentTime - clockStart);
      position = elapsed % length;
      clockStart = ctx.currentTime;
      for (const voice of voices.values()) voice.source.loop = $('loop').checked;
    }
    paint();
  };

  const laneSlots = new Map();
  function setBar(b, move) {
    bar = b;
    $('bar').value = b.number;
    drawOriginal();
    for (const tick of $('original-grid').querySelectorAll('[data-bar]'))
      tick.setAttribute('aria-pressed', String(Number(tick.dataset.bar) === b.number));
    if (move) seek(b.start);
    drawChoices();
  }
  $('bar').onchange = () =>
    setBar(
      bars.find((b) => b.number === Number($('bar').value)),
      true,
    );
  function gridRow(title) {
    const row = make('div', 'grid-row'),
      rail = make('div', 'grid-content');
    row.append(make('span', 'row-name', title), rail);
    $('original-grid').append(row);
    return rail;
  }
  function drawOriginal() {
    $('original-grid').replaceChildren();
    const ticks = gridRow('Bar');
    for (const b of bars) {
      const btn = make('button', 'bar-tick', String(b.number));
      btn.dataset.bar = b.number;
      btn.setAttribute('aria-pressed', String(b.index === bar.index));
      btn.onclick = () => setBar(b, true);
      ticks.append(btn);
    }
    const section = song.sections.find((s) => s.startBar <= bar.index && s.endBar > bar.index);
    if (section) {
      const box = make(
        'span',
        'grid-span',
        section.label +
          ' · bars ' +
          (section.startBar + song.firstBar) +
          '–' +
          (section.endBar + song.firstBar - 1),
      );
      box.style.gridColumn = '1/-1';
      gridRow('Lyrics').append(box);
    }
    const ids = new Map([...data.tracks, ...(data.review?.parts || [])].map((t) => [t.id, t.label]));
    const backing = new Set(data.tracks.map((t) => t.id));
    const overlapping = song.patterns.filter(
      (p) =>
        p.instruments.some((id) => backing.has(id)) &&
        p.hits.some((a) => a <= bar.index && a + p.length > bar.index),
    );
    const anchors = singers.get(mic).anchorIds;
    const pattern =
      overlapping.find((p) => p.instruments.some((id) => anchors.includes(id))) || overlapping[0];
    if (pattern) {
      const names = pattern.instruments.map((id) => ids.get(id) || id).join(' + ');
      const starts = pattern.hits.map((i) => i + song.firstBar),
        closest = [...starts]
          .sort((a, b) => Math.abs(a - bar.number) - Math.abs(b - bar.number))
          .slice(0, 4)
          .sort((a, b) => a - b);
      const detail = make('details', 'grid-span pattern-entry');
      detail.append(
        make('summary', '', names + ' · starts ' + closest.join(', ')),
        make('p', '', pattern.length + '-bar pattern · all starts: ' + starts.join(', ')),
      );
      detail.style.gridColumn = '1/-1';
      gridRow('Pattern').append(detail);
    }
  }
  function drawLanes() {
    // Detach the one live picker before replacing a timeline row that contains it.
    if ($('lanes').contains($('picker'))) document.body.append($('picker'));
    $('lanes').replaceChildren();
    laneSlots.clear();
    for (const m of data.mics) {
      if (isLead(m.mic)) continue;
      const o = choice(m.mic),
        row = make('div', 'lane-row'),
        rail = make('div', 'grid-content');
      row.dataset.mic = m.mic;
      row.dataset.active = String(m.mic === mic);
      const name = make('button', 'lane-mic', 'Mic ' + m.mic);
      name.dataset.mic = m.mic;
      name.setAttribute('aria-pressed', String(m.mic === mic));
      name.title = m.anchorLabels.join(' + ');
      name.onclick = () => selectMic(m.mic);
      const part = make('button', 'lane-block');
      part.dataset.mic = m.mic;
      part.style.gridColumn = '1/-1';
      part.append(make('strong', '', o.sectionLabel), make('small', '', o.title));
      part.title = o.sectionLabel + ' – ' + o.title + ' · ' + m.anchorLabels.join(' + ');
      part.onclick = (e) => {
        const rect = rail.getBoundingClientRect();
        const target =
          e.detail && rect.width > 0
            ? bars[
                clamp(Math.floor(((e.clientX - rect.left) * bars.length) / rect.width), 0, bars.length - 1)
              ]
            : null;
        selectMic(m.mic);
        if (target) setBar(target, true);
      };
      rail.append(part);
      const slot = make('div', 'timeline-pick');
      laneSlots.set(m.mic, slot);
      row.append(name, rail, slot);
      $('lanes').append(row);
    }
  }
  function mountPicker() {
    const dock = layout === 'list' ? $('list-dock') : (layout === 'timeline' ? laneSlots : slots).get(mic);
    if ($('picker').parentElement !== dock) dock.append($('picker'));
    $('picker').hidden = false;
    $('picker-title').textContent = 'Mic ' + mic + ' · Bar ' + bar.number;
    $('open-picker').firstChild.textContent =
      (chosen.get(mic) === kept.get(mic) ? 'Choose vocal' : 'Review audition') + ' ';
    $('open-picker').setAttribute('aria-label', 'Choose a vocal for mic ' + mic + ' at bar ' + bar.number);
    const visible = openPicker || layout === 'list';
    $('pick-menu').hidden = !visible;
    $('open-picker').setAttribute('aria-expanded', String(visible));
    $('choices').tabIndex = layout === 'list' ? 0 : -1;
  }
  function togglePicker(show, focus = false) {
    openPicker = show;
    mountPicker();
    if (show) {
      drawChoices();
      if (focus && !matchMedia('(pointer:coarse)').matches) $('source-query').focus({ preventScroll: true });
    }
  }
  $('open-picker').onclick = () => togglePicker(!openPicker, true);
  $('close-picker').onclick = () => {
    togglePicker(false);
    $('open-picker').focus({ preventScroll: true });
  };
  function selectMic(number) {
    if (isLead(number)) return;
    if (number !== mic) {
      if (layout !== 'list' && chosen.get(mic) !== kept.get(mic)) {
        chosen.set(mic, kept.get(mic));
        setWords(mic);
        replaceAudio(mic).catch(showError);
      }
      mic = number;
      if (layout !== 'list') $('source-query').value = '';
      cursor = 0;
    }
    document.documentElement.style.setProperty('--active', tones[mic]);
    $('vox-label').textContent = 'Mic ' + mic + ' vox';
    for (const [id, pane] of panels) {
      pane.dataset.active = String(id === mic);
      pane.querySelector('.mic-name')?.setAttribute('aria-pressed', String(id === mic));
    }
    drawOriginal();
    drawLanes();
    mountPicker();
    drawChoices();
    paint();
  }
  $('lead-layout').onchange = event => {
    const next = event.target.value;
    if (!Object.hasOwn(leadPanes, next)) return;
    const previous = leadPanes[leadLayout];
    leadLayout = next;
    try { localStorage.setItem(preferenceKey, next); } catch {}
    for (const lane of panels.keys()) {
      setWords(lane);
      if (lane && previous.includes(lane) !== isLead(lane)) replaceAudio(lane).catch(showError);
    }
    if (isLead(mic)) openPicker = false;
    selectMic(isLead(mic) ? 1 : mic);
  };
  function rangeFor(o) {
    const fit = o.barFit.find((b) => b.index === bar.index);
    if (!fit?.matched) return { count: 0, range: '' };
    if (Number.isInteger(fit.fitStartBar) && Number.isInteger(fit.fitEndBar))
      return {
        count: fit.contiguousBars,
        range:
          fit.fitStartBar +
          song.firstBar +
          (fit.contiguousBars > 1 ? '–' + (fit.fitEndBar - 1 + song.firstBar) : ''),
      };
    let start = bar.index,
      end = bar.index + 1;
    while (o.matchedBars.includes(start - 1)) start--;
    while (o.matchedBars.includes(end)) end++;
    return {
      count: end - start,
      range: start + song.firstBar + (end - start > 1 ? '–' + (end - 1 + song.firstBar) : ''),
    };
  }
  function audition(o) {
    if (chosen.get(mic) === o.id) return;
    chosen.set(mic, o.id);
    setWords(mic);
    const oldFocus = document.activeElement === $('source-query');
    drawLanes();
    mountPicker();
    drawChoices();
    paint();
    if (oldFocus) $('source-query').focus({ preventScroll: true });
    replaceAudio(mic).catch(showError);
  }
  function comparePicks(a, b) {
    const runDifference = rangeFor(a).count - rangeFor(b).count;
    const fitDifference = a.fit - b.fit;
    if (layout !== 'list') return -runDifference || -fitDifference;
    let primary;
    if (sortColumn === 'length') primary = runDifference;
    else if (sortColumn === 'fit') primary = fitDifference;
    else {
      const key = sortColumn === 'section' ? 'sectionLabel' : sortColumn;
      primary = byName.compare(a[key], b[key]);
    }
    return (
      (sortDirection === 'asc' ? primary : -primary) ||
      -fitDifference ||
      -runDifference ||
      byName.compare(a.title, b.title) ||
      byName.compare(a.sectionLabel, b.sectionLabel)
    );
  }
  const sortButtons = [...$('list-headers').querySelectorAll('button[data-sort]')];
  function updateHeaders() {
    for (const button of sortButtons) {
      const active = button.dataset.sort === sortColumn;
      const name = button.textContent;
      button.setAttribute('aria-pressed', String(active));
      if (active) button.dataset.direction = sortDirection;
      else delete button.dataset.direction;
      button.setAttribute(
        'aria-label',
        active
          ? name + ', sorted ' + (sortDirection === 'asc' ? 'ascending' : 'descending') + '. Reverse order'
          : 'Sort by ' + name,
      );
    }
  }
  for (const button of sortButtons)
    button.onclick = () => {
      const next = button.dataset.sort;
      if (next === sortColumn) sortDirection = sortDirection === 'asc' ? 'desc' : 'asc';
      else sortDirection = ['length', 'fit'].includes(next) ? 'desc' : 'asc';
      sortColumn = next;
      updateHeaders();
      drawChoices();
    };
  updateHeaders();

  function pickCells(o, run) {
    const length = run.count + (run.count === 1 ? ' bar' : ' bars');
    const fields = { title: o.title, artist: o.artist, section: o.sectionLabel, fit: percent(o.fit), length };
    return Object.entries(fields).map(([key, value]) => {
      const cell = make('span', 'cell-' + key, value);
      cell.title = key === 'length' && run.count ? length + ' (bars ' + run.range + ')' : value;
      return cell;
    });
  }
  function drawChoices() {
    const query = searchText($('source-query').value).trim().split(/\s+/);
    filterResults = singers
      .get(mic)
      .options.filter((o) =>
        query.every((term) =>
          searchText([o.title, o.artist, o.sectionLabel, o.excerpt].join(' ')).includes(term),
        ),
      );
    filterResults.sort(comparePicks);
    cursor = clamp(cursor, 0, Math.max(0, filterResults.length - 1));
    const frag = document.createDocumentFragment();
    filterResults.forEach((o, i) => {
      const button = make('button', 'choice');
      button.type = 'button';
      button.dataset.id = o.id;
      button.id = 'choice-' + i;
      button.setAttribute('role', 'option');
      button.setAttribute('aria-selected', String(o.id === chosen.get(mic)));
      button.classList.toggle('cursor', layout !== 'list' && i === cursor);
      const tagged = o.id === kept.get(mic) ? ' · Kept' : '';
      const run = rangeFor(o),
        range = run.count
          ? run.count + (run.count === 1 ? ' bar' : ' bars') + ' (' + run.range + ')'
          : 'No run here';
      if (layout === 'list') {
        button.tabIndex = -1;
        button.append(...pickCells(o, run));
        button.setAttribute(
          'aria-label',
          [o.title, o.artist, o.sectionLabel, range, percent(o.fit) + ' fit' + tagged].join(', '),
        );
      } else {
        button.append(
          make('strong', '', o.title + ' · ' + o.artist),
          make('small', '', o.sectionLabel + ' · ' + range + ' · ' + percent(o.fit) + ' fit' + tagged),
        );
      }
      button.onclick = () => {
        cursor = i;
        audition(o);
        if (layout === 'list') $('choices').focus({ preventScroll: true });
      };
      frag.append(button);
    });
    if (!filterResults.length) frag.append(make('p', 'rest', 'No matching vocals.'));
    $('choices').replaceChildren(frag);
    if (layout === 'list') {
      const row = $('choices').querySelector('[aria-selected=true]');
      if (row) $('choices').setAttribute('aria-activedescendant', row.id);
      else $('choices').removeAttribute('aria-activedescendant');
    }
    $('source-query').setAttribute('aria-activedescendant', filterResults.length ? 'choice-' + cursor : '');
    const o = choice(mic),
      diff = kept.get(mic) !== o.id,
      run = rangeFor(o);
    $('option-detail').textContent =
      (run.count
        ? 'Fits at ' + (run.count === 1 ? 'bar ' : 'bars ') + run.range
        : 'No continuous fit at bar ' + bar.number) +
      ' · ' +
      o.rate +
      '× speed · ' +
      percent(o.coverage) +
      ' of attacks aligned';
    $('try-state').textContent = diff ? 'Auditioning' : 'Current choice';
    $('keep').disabled = $('revert').disabled = !diff;
    $('picker-title').textContent = 'Mic ' + mic + ' · Bar ' + bar.number;
  }
  $('source-query').oninput = () => {
    cursor = 0;
    drawChoices();
  };
  $('picker').onkeydown = (e) => {
    if (e.key === 'Escape') {
      if (layout === 'list') return;
      e.preventDefault();
      togglePicker(false);
      $('open-picker').focus({ preventScroll: true });
      return;
    }
    if (
      (!openPicker && layout !== 'list') ||
      !(e.target === $('source-query') || e.target.closest('#choices'))
    )
      return;
    if (layout === 'list' && ['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(e.key)) {
      if (e.target === $('source-query') && ['Home', 'End'].includes(e.key)) return;
      e.preventDefault();
      if (!filterResults.length) return;
      const index = filterResults.findIndex((o) => o.id === chosen.get(mic));
      const direction = e.key === 'ArrowDown' ? 1 : -1;
      if (e.key === 'Home' || (index < 0 && direction > 0)) cursor = 0;
      else if (e.key === 'End' || index < 0) cursor = filterResults.length - 1;
      else cursor = clamp(index + direction, 0, filterResults.length - 1);
      audition(filterResults[cursor]);
      const row = document.getElementById('choice-' + cursor);
      row?.scrollIntoView({ block: 'nearest' });
      return;
    }
    if (layout === 'list' && (e.key === 'Enter' || (e.key === ' ' && e.target === $('choices')))) {
      e.preventDefault();
      const selected = filterResults.find((o) => o.id === chosen.get(mic));
      if (filterResults.length) audition(selected || filterResults[0]);
      return;
    }
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      cursor = clamp(cursor + (e.key === 'ArrowDown' ? 1 : -1), 0, Math.max(0, filterResults.length - 1));
      drawChoices();
      document.getElementById('choice-' + cursor)?.scrollIntoView({ block: 'nearest' });
      $('source-query').focus({ preventScroll: true });
    } else if (e.key === 'Enter' && filterResults[cursor]) {
      e.preventDefault();
      audition(filterResults[cursor]);
    }
  };
  function finishChoice() {
    if (layout === 'list') {
      $('choices').focus({ preventScroll: true });
    } else {
      togglePicker(false);
      $('open-picker').focus({ preventScroll: true });
    }
  }
  $('keep').onclick = () => {
    kept.set(mic, chosen.get(mic));
    drawChoices();
    finishChoice();
  };
  $('revert').onclick = () => {
    audition(singers.get(mic).options.find((o) => o.id === kept.get(mic)));
    finishChoice();
  };
  function setLayout(next) {
    layout = layoutFrom(next);
    document.body.dataset.layout = layout;
    for (const id of layouts) {
      const link = $('layout-' + id);
      if (layout === id) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    }
    mountPicker();
    drawChoices();
    paint();
  }
  for (const name of layouts)
    $('layout-' + name).onclick = (e) => {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      if (layout !== name) {
        const url = new URL(location.href);
        url.searchParams.set('layout', name);
        history.pushState(null, '', url);
        setLayout(name);
      }
    };
  addEventListener('popstate', () => setLayout(new URL(location.href).searchParams.get('layout')));

  const roll = $('roll'),
    brush = roll.getContext('2d');
  const parts = data.tracks.map((t) => t.contextNotes || t.notes);
  const notes = parts
    .flat()
    .concat(
      data.leadContextNotes || data.leadNotes,
      ...data.mics.flatMap((m) => m.options.map((o) => o.notes)),
    );
  const lo = Math.max(0, Math.floor(Math.min(...notes.map((n) => n[2])) / 12) * 12),
    hi = Math.min(127, Math.ceil(Math.max(...notes.map((n) => n[2])) / 12) * 12);
  function piano(t) {
    const width = roll.clientWidth,
      height = roll.clientHeight;
    if (!width || !height) return;
    const scale = window.devicePixelRatio || 1;
    if (roll.width !== Math.round(width * scale) || roll.height !== Math.round(height * scale)) {
      roll.width = Math.round(width * scale);
      roll.height = Math.round(height * scale);
    }
    brush.setTransform(scale, 0, 0, scale, 0, 0);
    const gutter = 31,
      head = 15,
      usable = width - gutter,
      span = length * (width > 480 ? 0.83 : 0.65),
      left = t - span * 0.32;
    const x = (at) => gutter + ((at - left) * usable) / span,
      step = (height - head) / (hi - lo + 1),
      y = (note) => head + (hi - note) * step;
    brush.fillStyle = '#101e19';
    brush.fillRect(0, 0, width, height);
    brush.font = '10px system-ui';
    brush.textBaseline = 'middle';
    for (let pitch = lo; pitch <= hi; pitch += 12) {
      const top = y(pitch);
      brush.fillStyle = '#304537';
      brush.fillRect(gutter, top, usable, 0.8);
      brush.fillStyle = '#a6b9ab';
      brush.fillText('C' + (pitch / 12 - 1), 3, top);
    }
    brush.save();
    brush.beginPath();
    brush.rect(gutter, 0, usable, height);
    brush.clip();
    for (const b of data.context.bars) {
      if (b.end < left || b.start > left + span) continue;
      for (let i = 0; i < 4; i++) {
        const line = x(b.start + ((b.end - b.start) * i) / 4);
        brush.fillStyle = i ? '#273b30' : '#4b6351';
        brush.fillRect(line, head, i ? 0.6 : 1, height - head);
      }
      brush.fillStyle = '#c0cebf';
      brush.fillText(String(b.number), x(b.start) + 3, 8);
    }
    function drawNotes(list, color, h) {
      brush.fillStyle = color;
      for (const [a, z, p] of list)
        if (z >= left && a <= left + span) brush.fillRect(x(a), y(p), Math.max(1, x(z) - x(a)), h);
    }
    for (const track of parts) drawNotes(track, '#6d927a', Math.max(1, step));
    drawNotes(data.leadContextNotes || data.leadNotes, '#bba77d', Math.max(1, step));
    drawNotes(choice(mic).notes, tones[mic], Math.max(2, step));
    brush.fillStyle = '#fff8da';
    brush.fillRect(x(t), 0, 1.6, height);
    brush.restore();
    roll.dataset.time = t.toFixed(4);
    roll.dataset.mic = mic;
    roll.dataset.bar = bar.number;
  }
  function paint() {
    const t = time();
    $('seek').value = t;
    $('transport').dataset.time = t.toFixed(4);
    $('transport').dataset.playing = String(playing);
    $('clock').textContent = clockLabel(clip.startSeconds + t);
    audience.update(t);
    piano(t);
  }
  function tick() {
    if (!playing) return;
    if (!$('loop').checked && time() >= length) {
      pause();
      return;
    }
    paint();
    raf = requestAnimationFrame(tick);
  }
  drawOriginal();
  drawLanes();
  const params = new URL(location.href).searchParams;
  layout = layoutFrom(params.get('layout'));
  const initiallyOpen = params.get('picker') === 'open' || layout === 'list';
  const firstMic = Number(params.get('mic')) || (initiallyOpen ? 2 : 1);
  const firstBar =
    bars.find((b) => params.has('bar') && b.number === Number(params.get('bar'))) ||
    bars[initiallyOpen ? 1 : 0];
  $('workspace').hidden = false;
  $('status').textContent = '';
  position = firstBar.start + (initiallyOpen ? 0.3 : 0);
  setBar(firstBar, false);
  $('lead-layout').querySelector('input[value="' + leadLayout + '"]').checked = true;
  selectMic(singers.has(firstMic) && !isLead(firstMic) ? firstMic : 1);
  setLayout(layout);
  if (initiallyOpen) togglePicker(true);
  renderReview(data);
  new ResizeObserver(() => paint()).observe(roll);
  document.body.dataset.ready = 'true';
}
open().catch((error) => {
  $('status').textContent = error.message;
});
