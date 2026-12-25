// Review the original recording on its own bar clock, independent of the mic assignments.
const element = (tag, text, className = '') =>
  Object.assign(document.createElement(tag), { textContent: text, className });

export function patternGroups(song) {
  const tracks = new Map([...song.parts, ...(song.voices || [])].map((track) => [track.id, track]));
  return (song.patterns || []).map((pattern, index) => {
    const label = pattern.instruments.map((id) => tracks.get(id)?.label || id).join(' + ') || 'Pattern ' + (index + 1);
    const channels = new Set(pattern.instruments.map((id) => tracks.get(id)?.channel ?? id));
    const runs = [];
    for (const startBar of [...pattern.hits].sort((a, b) => a - b)) {
      const endBar = startBar + pattern.length;
      if (startBar < 0 || endBar >= song.bars.length) continue;
      const previous = runs.at(-1);
      if (previous && startBar <= previous.endBar) previous.endBar = Math.max(previous.endBar, endBar);
      else runs.push({ id: index + '-' + startBar, label, startBar, endBar });
    }
    let channelLabel = channels.size === 1 ? 'Single channel' : channels.size + ' channels';
    if (pattern.instruments.length > channels.size)
      channelLabel += ' · ' + pattern.instruments.length + ' tracks';
    return { label, channelLabel, runs };
  }).filter((group) => group.runs.length);
}

export function showRecording(song, groups, hearPart, hearSection, selectTarget) {
  const parts = document.getElementById('original-parts');
  const verses = document.getElementById('original-sections');
  const barNumber = (i) => i + (song.firstBar ?? 1);
  const entries = [
    ...Object.entries(song.stemStatus || {})
      .filter(([, available]) => available)
      .map(([id]) => ({
        kind: 'stem',
        id,
        label: id === 'guide' ? 'Lead vocal recording' : id === 'drums' ? 'Drums' : id,
      })),
    ...song.voices.map((v) => ({ ...v, kind: 'voice' })),
    ...song.parts.map((p) => ({ ...p, kind: 'instrument' })),
    ...(song.percussion || []).map((p) => ({ ...p, kind: 'percussion' })),
  ];
  parts.replaceChildren();
  for (const part of entries) {
    const row = element('li', '');
    row.dataset.kind = part.kind;
    row.dataset.part = part.id;
    const label = element('span', part.label);
    const written = part.program != null || !!part.presets?.length;
    const type = {
      stem: 'Recorded stem',
      voice: 'Vocal MIDI',
      instrument: 'Instrument MIDI',
      percussion: 'Percussion MIDI',
    }[part.kind];
    label.append(
      element('small', part.kind === 'stem' || written ? type : type + ' · written sound unavailable'),
    );
    const play = element('button', 'Solo 4 bars');
    play.disabled = part.kind !== 'stem' && (!written || !part.notes.some((n) => n[3] > 0));
    play.setAttribute('aria-label', 'Solo four bars of ' + part.label);
    play.onclick = () => hearPart(part);
    row.append(label, play);
    parts.append(row);
  }
  if (!entries.length) parts.append(element('li', 'No original parts available.'));
  verses.replaceChildren();
  const sections = [...song.sections].sort((a, b) => a.start - b.start);
  for (const section of sections) {
    const row = element('li', '');
    row.dataset.section = section.id;
    const choose = element('button', '', 'section-choice');
    choose.dataset.target = 'section';
    choose.dataset.id = section.id;
    choose.dataset.start = section.startBar;
    choose.dataset.end = section.endBar;
    choose.setAttribute('aria-pressed', 'false');
    choose.append(
      element('strong', section.label),
      element('small', barNumber(section.startBar) + '–' + barNumber(section.endBar - 1)),
      element('span', section.text),
    );
    choose.onclick = () => selectTarget('section', section.id);
    const play = element('button', '▶', 'section-play');
    play.setAttribute('aria-label', 'Play from ' + section.label);
    play.onclick = () => hearSection(section);
    row.append(choose, play);
    verses.append(row);
  }
  if (!sections.length) verses.append(element('li', 'No labeled lyric sections available.'));
  const patterns = document.getElementById('original-patterns');
  patterns.replaceChildren();
  for (const group of groups) {
    const row = element('li', ''),
      heading = element('div', '', 'pattern-name');
    heading.append(
      element('strong', group.label),
      element('small', group.channelLabel),
      element('small', group.runs.length + (group.runs.length === 1 ? ' unbroken run' : ' unbroken runs')),
    );
    const hits = element('div', '', 'pattern-hits');
    for (const run of group.runs) {
      const label = barNumber(run.startBar) + (run.endBar > run.startBar + 1 ? '–' + barNumber(run.endBar - 1) : '');
      const hit = element('button', label);
      hit.dataset.target = 'pattern';
      hit.dataset.id = run.id;
      hit.setAttribute('aria-pressed', 'false');
      hit.setAttribute('aria-label', heading.firstChild.textContent + ' · bars ' + label);
      hit.onclick = () => selectTarget('pattern', hit.dataset.id);
      hits.append(hit);
    }
    row.append(heading, hits);
    patterns.append(row);
  }
  if (!patterns.children.length) patterns.append(element('li', 'No repeating MIDI patterns found.'));
  const lines = document.getElementById('original-lines');
  lines.replaceChildren();
  const words = song.leadWords || [];
  let last, line;
  for (const word of words) {
    if (!line || last.line !== word.line || word.start - last.end > 0.7) {
      line = element('p', '');
      lines.append(line);
    }
    line.append((line.textContent ? ' ' : '') + word.text);
    last = word;
  }
  lines.parentElement.hidden = !words.length;
}
