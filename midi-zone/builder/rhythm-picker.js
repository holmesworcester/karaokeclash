// The song search is read-only. A candidate becomes an editable option only
// after the user asks to build with that recording.
export function createRhythmPicker({ request, context, applyDraft, label, searchKey }) {
  const $ = (id) => document.getElementById(id);
  const view = $('rhythm-picker'),
    select = $('rhythm-song'),
    input = $('rhythm-search');
  const find = $('rhythm-find'),
    apply = $('rhythm-apply'),
    status = $('rhythm-status');
  let rows = [],
    selected = '',
    requestNumber = 0,
    controller,
    busy = false,
    searched = false;
  let scoreKey, lastBounds, candidateReference;
  function bounds() {
    if ($('rhythm-scope').value === 'whole') return {};
    const { bar, song } = context();
    return { firstBar: bar, endBar: Math.min(song.bars.length - 1, bar + 4) };
  }
  function setBar() {
    const next = bounds(),
      key = JSON.stringify(next);
    if (key === lastBounds) return;
    const hadResults = searched;
    clear();
    lastBounds = key;
    const out = $('rhythm-bars');
    out.hidden = next.firstBar === undefined;
    if (!out.hidden) {
      const first = context().song.firstBar ?? 1;
      out.textContent = 'Lead bars ' + (first + next.firstBar) + '–' + (first + next.endBar - 1);
    }
    if (hadResults) status.textContent = 'Reference passage changed. Find matches for this passage.';
  }
  const idOf = (row) => row.song ?? row.id;
  function details() {
    const row = rows.find((item) => idOf(item) === selected);
    const facts = [];
    if (row) {
      if (row.sectionLabel) facts.push(row.sectionLabel);
      if (row.voiceLabel) facts.push(row.voiceLabel);
      facts.push(Math.round(row.score * 100) + '% matched section fit');
      if (Number.isFinite(row.originalSpeed)) facts.push(row.originalSpeed.toFixed(2) + '× original pace');
      if (row.targetLabels?.length) facts.push('Rhythm from ' + row.targetLabels.join(' + '));
      if (Number.isFinite(row.attackCoverage)) {
        facts.push(Math.round(row.attackCoverage * 100) + '% of backing attacks align');
        if (Number.isFinite(row.wordCoverage))
          facts.push(Math.round(row.wordCoverage * 100) + '% align with word entrances');
      } else if (row.reason) facts.push(row.reason);
      const firstBar = context().song.firstBar ?? 1;
      if (Number.isInteger(row.strongestStartBar) && row.strongestEndBar > row.strongestStartBar)
        facts.push(
          'Best fit at bars ' +
            (row.strongestStartBar + firstBar) +
            '–' +
            (row.strongestEndBar - 1 + firstBar),
        );
    }
    $('rhythm-fit').textContent = facts.join(' · ');
    select.disabled = busy || !row;
    apply.disabled = busy || !row;
  }
  function draw() {
    const tokens = searchKey(input.value).trim().split(/\s+/);
    const filtered = rows.filter((row) => {
      const text = searchKey(label(idOf(row), row.title, row.artist));
      return tokens.every((token) => text.includes(token));
    });
    if (!filtered.some((row) => idOf(row) === selected)) selected = filtered.length ? idOf(filtered[0]) : '';
    select.replaceChildren(
      ...filtered.map(
        (row) =>
          new Option(
            Math.round(row.score * 100) + '% · ' + label(idOf(row), row.title, row.artist),
            idOf(row),
          ),
      ),
    );
    select.value = selected;
    if (rows.length && !busy)
      status.textContent = filtered.length
        ? filtered.length + ' matching recordings'
        : 'No candidates match this search.';
    $('rhythm-options').hidden = !rows.length;
    details();
  }
  function busyState(on) {
    busy = on;
    find.disabled = on;
    details();
  }
  function clear() {
    requestNumber++;
    controller?.abort();
    rows = [];
    candidateReference = null;
    selected = '';
    searched = false;
    input.value = '';
    status.textContent = '';
    find.textContent = 'Find rhythm matches in the library';
    busyState(false);
    draw();
  }
  async function search() {
    const token = ++requestNumber,
      active = context();
    controller?.abort();
    controller = new AbortController();
    searched = true;
    busyState(true);
    status.textContent = 'Comparing vocal rhythms…';
    try {
      const reference = {
        song: active.song.id,
        arrangement: active.song.arrangement,
        leadRevision: active.song.revision,
        instrument: $('rhythm-instrument').value || undefined,
        preferChants: $('prefer-chants').checked,
        ...bounds(),
      };
      const candidates = await request('rhythm-candidates', reference, 'json', controller.signal);
      if (token !== requestNumber) return;
      if (!Array.isArray(candidates)) throw Error('Could not read the candidate list.');
      rows = candidates;
      candidateReference = reference;
      if (!rows.length)
        status.textContent = 'No other recordings have usable vocal rhythm matches for this song.';
      find.textContent = 'Refresh rhythm matches';
      busyState(false);
      draw();
    } catch (error) {
      if (token === requestNumber) {
        status.textContent = error.message;
        busyState(false);
      }
    }
  }
  async function prepareDraft(row, reference, sequence, signal) {
    const draft = await request(
      'rhythm-draft',
      {
        ...reference,
        donor: idOf(row),
        sequence,
        leadRevision: row.leadRevision,
        donorRevision: row.sourceRevision,
      },
      'json',
      signal,
    );
    signal.throwIfAborted();
    if (!draft?.parts?.length)
      throw Error('This recording has no usable whole-song arrangement. Choose another vocal source.');
    const ids = [...new Set([draft.song, ...draft.parts.map((p) => p.sourceSong)])];
    const scores = await Promise.all(
      ids.map((id) => {
        const query =
          id === draft.song && draft.arrangement
            ? '?arrangement=' + encodeURIComponent(draft.arrangement)
            : '';
        return request('songs/' + encodeURIComponent(id) + query, undefined, 'json', signal);
      }),
    );
    if (scores.some((s) => draft.sourceRevisions?.[s.id] && draft.sourceRevisions[s.id] !== s.revision))
      throw Error('A recording changed while arranging. Refresh the rhythm matches and try again.');
    return { draft, sources: new Map(scores.map((s) => [s.id, s])) };
  }
  async function build() {
    const row = rows.find((item) => idOf(item) === selected);
    if (!row || busy) return;
    const active = context(),
      token = ++requestNumber;
    controller?.abort();
    controller = new AbortController();
    busyState(true);
    status.textContent = 'Arranging vocals from ' + row.title + '…';
    try {
      const take = await prepareDraft(row, candidateReference, $('rhythm-sequence').value, controller.signal);
      if (token !== requestNumber) return;
      const opened = applyDraft(take.draft, take.sources, active);
      status.textContent = opened
        ? 'Using vocals from ' + row.title + '.'
        : 'Ready in Auto match. Your current edit is still open.';
    } catch (error) {
      if (token === requestNumber) status.textContent = error.message;
    } finally {
      if (token === requestNumber) busyState(false);
    }
  }
  $('rhythm-scope').onchange = setBar;
  input.oninput = draw;
  select.onchange = () => {
    selected = select.value;
    details();
  };
  $('rhythm-instrument').onchange = () => {
    const rerun = searched;
    clear();
    if (rerun) search();
  };
  find.onclick = search;
  apply.onclick = build;
  return {
    prepareDraft,
    clear,
    setBar,
    setLead(song) {
      const key = JSON.stringify([song.id, song.arrangement, song.revision]);
      if (key === scoreKey) return;
      clear();
      scoreKey = key;
      lastBounds = null;
      $('rhythm-instrument').replaceChildren(
        new Option('Automatic', ''),
        ...song.parts.map((instrument) => new Option(instrument.label, instrument.id)),
      );
    },
    refresh: () => {
      if (searched && view.open && !busy) return search();
    },
  };
}
