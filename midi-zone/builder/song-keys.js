const modes = ['major', 'minor', 'Dorian', 'Mixolydian'];
const roots = 'C Db D Eb E F Gb G Ab A Bb B'.split(' ');
const shortKey = (key) => (key === 'Unknown' ? 'Chr.' : key.replace(' major', '').replace(' minor', 'm'));
const optionTemplate = document.createDocumentFragment();
for (const mode of modes) {
  const group = document.createElement('optgroup');
  group.label = mode;
  for (const root of roots) {
    const key = root + ' ' + mode;
    group.append(new Option(key, key));
  }
  optionTemplate.append(group);
}
optionTemplate.append(new Option('Chromatic', 'Unknown'));

function keySpans(song, draft) {
  const duration = Math.round(song.seconds * 1000);
  const dots = new Map([[0, { key: 'Unknown', source: 'unknown' }]]);
  const base = song.detectedKeys || [],
    legacy = draft.keyChanges || [];
  const times = [...new Set([0, ...[...base, ...legacy].flatMap((r) => [r.startMs, r.endMs])])].sort(
    (a, b) => a - b,
  );
  let i = 0,
    j = 0;
  for (const at of times) {
    if (at >= duration) break;
    while (i < base.length && base[i].endMs <= at) i++;
    while (j < legacy.length && legacy[j].endMs <= at) j++;
    const edit = legacy[j],
      detected = base[i];
    dots.set(
      at,
      edit && edit.startMs <= at
        ? { key: edit.key, source: 'edited' }
        : detected && detected.startMs <= at
          ? detected
          : { key: 'Unknown', source: 'unknown' },
    );
  }
  // Keep legacy range edits and exact off-grid detections. A new event lasts to the next change.
  const changes = new Map();
  let previous;
  for (const [at, row] of dots) {
    if (row.key !== previous) changes.set(at, row);
    previous = row.key;
  }
  for (const event of draft.keyEvents || []) {
    const at = Math.max(0, Math.round(song.bars[event.bar] * 1000));
    changes.set(at, { key: event.key, source: 'edited', bar: event.bar });
  }
  return [...changes].sort(([a], [b]) => a - b);
}

export function keyLane(song, draft, page, size, number, changed) {
  const lane = document.createElement('div'),
    label = document.createElement('span'),
    rail = document.createElement('div');
  lane.className = 'lane key-lane';
  label.className = 'lane-name';
  label.textContent = 'Key';
  rail.className = 'key-rail';
  lane.append(label, rail);
  const changes = keySpans(song, draft);
  let cursor = 0;
  for (let index = page; index < page + size; index++) {
    const start = Math.max(0, Math.round(song.bars[index] * 1000));
    const end = Math.min(Math.round(song.seconds * 1000), Math.round(song.bars[index + 1] * 1000));
    while (cursor + 1 < changes.length && changes[cursor + 1][0] <= start) cursor++;
    const [at, row] = changes[cursor];
    const cell = document.createElement('label'),
      key = document.createElement('span'),
      menu = document.createElement('select');
    cell.className = 'bar-key';
    cell.dataset.bar = index;
    // In narrow bars, show the key only at a change and at the left edge of each page.
    key.textContent = index === page || at === start ? shortKey(row.key) : '';
    const readout = ['Bar ' + number(index) + ' · ' + row.key + ' (' + row.source + ')'];
    for (let i = cursor + 1; i < changes.length && changes[i][0] < end; i++) {
      const [t, inside] = changes[i],
        marker = document.createElement('i');
      marker.style.left = (100 * (t - start)) / (end - start) + '%';
      cell.append(marker);
      key.textContent = [key.textContent, shortKey(inside.key)].filter(Boolean).join('→');
      readout.push(inside.key + ' at ' + (t / 1000).toFixed(2) + ' s');
    }
    const event = (draft.keyEvents || []).find((e) => e.bar === index);
    cell.classList.toggle('authored', !!event);
    cell.title = readout.join(' · ');
    menu.setAttribute('aria-label', 'Key change at bar ' + number(index));
    menu.disabled = end <= start;
    // Build the native choices only when opened, keeping timeline redraws light.
    const placeholder = new Option(cell.title, '');
    placeholder.disabled = true;
    menu.add(placeholder);
    const populate = () => {
      if (menu.options.length > 1) return;
      if (event) menu.add(new Option('Remove key change', 'remove'));
      menu.append(optionTemplate.cloneNode(true));
      menu.value = '';
    };
    menu.onfocus = menu.onpointerdown = populate;
    menu.onchange = () => {
      if (!menu.value) return;
      const events = (draft.keyEvents || []).filter((e) => e.bar !== index);
      if (menu.value !== 'remove') events.push({ bar: index, key: menu.value });
      draft.keyEvents = events.sort((a, b) => a.bar - b.bar);
      changed(index);
    };
    cell.append(key, menu);
    rail.append(cell);
  }
  return lane;
}
