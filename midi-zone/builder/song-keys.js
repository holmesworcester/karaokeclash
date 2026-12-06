// Edits belong to the current draft. Saving a version freezes its resolved timeline.
export function bindSongKeys(context, changed) {
  const el = (id) => document.getElementById(id);
  const passage = el('key-passage'),
    choice = el('key-choice');
  const from = el('key-from'),
    to = el('key-to'),
    feedback = el('key-status');
  for (const mode of ['major', 'minor', 'Dorian', 'Mixolydian'])
    for (const root of 'C Db D Eb E F Gb G Ab A Bb B'.split(' ')) {
      const key = root + ' ' + mode;
      choice.add(new Option(key, key));
    }
  let spans = [];
  const time = (ms) => Math.floor(ms / 60000) + ':' + ((ms % 60000) / 1000).toFixed(3).padStart(6, '0');
  function show(index, start) {
    const row = spans[index];
    if (!row) return;
    passage.selectedIndex = index;
    from.value = ((start ?? row.startMs) / 1000).toFixed(3);
    to.value = (row.endMs / 1000).toFixed(3);
    const key = row.source === 'edited' ? row.key : '';
    if (key && !Array.from(choice.options).some((o) => o.value === key)) choice.add(new Option(key, key));
    choice.value = key;
  }
  function draw(at = 0) {
    const { song, draft } = context();
    const duration = Math.round(song.seconds * 1000);
    const base = song.detectedKeys || [],
      edits = draft.keyChanges || [];
    const edges = [
      ...new Set([0, duration, ...[...base, ...edits].flatMap((r) => [r.startMs, r.endMs])]),
    ].sort((a, b) => a - b);
    spans = [];
    for (let i = 0; i < edges.length - 1; i++) {
      const startMs = edges[i],
        endMs = edges[i + 1];
      const contains = (r) => r.startMs <= startMs && startMs < r.endMs;
      const edit = edits.find(contains),
        row = edit || base.find(contains);
      const key = row?.key || 'Unknown',
        source = edit ? 'edited' : row?.source || 'unknown';
      const previous = spans.at(-1);
      if (previous && previous.key === key && previous.source === source) previous.endMs = endMs;
      else spans.push({ startMs, endMs, key, source });
    }
    passage.replaceChildren(
      ...spans.map(
        (r) => new Option(time(r.startMs) + '–' + time(r.endMs) + ' · ' + r.key + ' (' + r.source + ')'),
      ),
    );
    from.max = to.max = duration / 1000;
    show(
      Math.max(
        0,
        spans.findIndex((r) => r.startMs <= at && at < r.endMs),
      ),
    );
    feedback.textContent = '';
  }
  passage.onchange = () => show(passage.selectedIndex);
  el('key-playhead').onclick = () => {
    const { song, position } = context();
    const at = Math.max(0, Math.min(Math.round(song.seconds * 1000) - 1, Math.round(position * 1000)));
    show(
      spans.findIndex((r) => r.startMs <= at && at < r.endMs),
      at,
    );
  };
  el('key-apply').onclick = () => {
    const { song, draft } = context();
    const startMs = Math.round(from.valueAsNumber * 1000),
      endMs = Math.round(to.valueAsNumber * 1000);
    if (
      !(
        from.validity.valid &&
        to.validity.valid &&
        0 <= startMs &&
        startMs < endMs &&
        endMs <= Math.round(song.seconds * 1000)
      )
    ) {
      feedback.textContent = 'Choose a start before the end, inside this recording.';
      return;
    }
    const changes = [];
    for (const row of draft.keyChanges || []) {
      if (row.endMs <= startMs || row.startMs >= endMs) changes.push(row);
      else {
        if (row.startMs < startMs) changes.push({ ...row, endMs: startMs });
        if (row.endMs > endMs) changes.push({ ...row, startMs: endMs });
      }
    }
    if (choice.value) changes.push({ startMs, endMs, key: choice.value });
    draft.keyChanges = changes.sort((a, b) => a.startMs - b.startMs);
    changed();
    draw(startMs);
    feedback.textContent = 'Applied to draft. Save a version to use it on the desk.';
  };
  return draw;
}
