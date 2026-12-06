// Review the original recording on its own bar clock, independent of the mic assignments.
const element = (tag, text, className = '') =>
  Object.assign(document.createElement(tag), { textContent: text, className });

export function showRecording(song, hearPart, hearSection, editSection) {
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
    const heading = element('div', '', 'review-section-head');
    const play = element('button', 'Play from here');
    play.setAttribute('aria-label', 'Play from ' + section.label);
    play.onclick = () => hearSection(section);
    const label = element('button', section.label);
    label.setAttribute('aria-label', 'Edit ' + section.label);
    label.onclick = () => editSection(section);
    label.append(
      element('small', 'Bars ' + barNumber(section.startBar) + '–' + barNumber(section.endBar - 1)),
    );
    heading.append(play, label);
    heading.style.flexDirection = 'row-reverse';
    row.append(heading, element('p', section.text));
    verses.append(row);
  }
  if (!sections.length) verses.append(element('li', 'No labeled lyric sections available.'));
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
