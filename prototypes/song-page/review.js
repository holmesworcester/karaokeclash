const make = (tag, content, className) => {
  const element = document.createElement(tag);
  if (content !== undefined) element.textContent = content;
  if (className) element.className = className;
  return element;
};

function disclosure(title, count) {
  const details = make('details');
  const summary = make('summary', title);
  summary.append(make('small', String(count)));
  details.append(summary);
  return details;
}

function barRange(part) {
  if (!Number.isFinite(part.firstBar) || !Number.isFinite(part.lastBar)) return '';
  if (part.firstBar === part.lastBar) return 'Bar ' + part.firstBar;
  return 'Bars ' + part.firstBar + '–' + part.lastBar;
}

function approval(noun) {
  const button = make('button', 'Approve ' + noun);
  button.type = 'button';
  button.setAttribute('aria-pressed', 'false');
  button.addEventListener('click', () => {
    const on = button.getAttribute('aria-pressed') !== 'true';
    button.setAttribute('aria-pressed', String(on));
    button.textContent = on ? 'Undo ' + noun + ' approval' : 'Approve ' + noun;
  });
  return button;
}

export function renderReview(data) {
  const host = document.getElementById('recording-review');
  const review = data.review;
  if (!host || !review) return;

  const section = make('section', undefined, 'source-review');
  section.setAttribute('aria-labelledby', 'source-review-title');
  const heading = make('h2', 'Original recording');
  heading.id = 'source-review-title';
  const columns = make('div', undefined, 'source-columns');

  const parts = disclosure('Original parts', review.parts.length);
  const trackList = make('ul');
  const kinds = { instrument: 'MIDI', voice: 'Vocal MIDI', percussion: 'Drum MIDI', stem: 'Audio stem' };
  for (const part of review.parts) {
    const row = make('li');
    row.append(make('strong', part.label));
    const label = [kinds[part.kind] || part.kind, barRange(part)].filter(Boolean).join(' · ');
    row.append(make('span', label, 'source-detail'));
    trackList.append(row);
  }
  parts.append(trackList);

  const verses = disclosure('Original lyric sections', review.sections.length);
  const lyricList = make('ol');
  for (const entry of review.sections) {
    const row = make('li');
    row.append(make('strong', entry.label), make('span', barRange(entry), 'source-detail'));
    row.append(make('p', entry.text));
    lyricList.append(row);
  }
  verses.append(lyricList);
  columns.append(parts, verses);
  const controls = make('div', undefined, 'source-approvals');
  controls.append(approval('beat'), approval('MIDI extraction'), approval('karaoke timing'));
  section.append(heading, columns, controls, make('small', 'Approvals apply only to this mockup.', 'source-detail'));
  host.replaceChildren(section);
}
