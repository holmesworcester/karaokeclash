const rows = document.getElementById('ranked');
const search = document.getElementById('find');
const sort = document.getElementById('sort');
const count = document.getElementById('count');
const feedback = document.getElementById('feedback');
const collator = new Intl.Collator(undefined, { sensitivity: 'base', numeric: true });
const key = text => text.normalize('NFKD').replace(/\p{M}/gu, '').toLocaleLowerCase();
let recordings = [];
let saving = false;
let generation = 0;

function element(tag, text) {
  const el = document.createElement(tag);
  el.textContent = text;
  return el;
}

function draw() {
  const terms = key(search.value).trim().split(/\s+/);
  const matches = recordings.filter(song => terms.every(term => key(song.title + ' ' + song.artist).includes(term)));
  if (sort.value === 'title') {
    matches.sort((a, b) => collator.compare(a.title, b.title) || collator.compare(a.artist, b.artist) || a.id.localeCompare(b.id));
  }
  const fragment = document.createDocumentFragment();
  for (const song of matches) {
    const tr = document.createElement('tr');
    tr.dataset.song = song.id;
    const label = tr.insertCell();
    const link = element('a', song.title);
    link.href = './?song=' + encodeURIComponent(song.id);
    label.append(link, element('small', [song.artist, song.playlist ? 'Playlist recording' : 'MIDI Zone'].filter(Boolean).join(' · ')));
    const score = tr.insertCell();
    score.append(element('strong', song.score == null ? '—' : song.score + ' / 5'));
    const reason = song.rating != null ? 'Your rating' : song.favorite ? 'Top song' :
      song.score == null ? 'Unrated' : 'Suggested';
    score.append(element('small', reason));
    if (reason === 'Suggested') score.title = song.evidence;
    const cell = tr.insertCell();
    const select = document.createElement('select');
    select.setAttribute('aria-label', 'Fun rating for ' + song.title + ' by ' + song.artist);
    select.add(new Option('Auto', ''));
    for (let n = 5; n >= 1; n--) select.add(new Option(String(n), String(n)));
    select.value = song.rating == null ? '' : String(song.rating);
    select.disabled = saving;
    cell.append(select);
    fragment.append(tr);
  }
  rows.replaceChildren(fragment);
  count.textContent = matches.length ? matches.length + (matches.length === 1 ? ' recording' : ' recordings') : 'No matching recordings.';
}

async function refresh() {
  const ticket = ++generation;
  const response = await fetch('api/songs?sort=fun');
  if (!response.ok) throw Error('Could not load the recordings.');
  const latest = await response.json();
  if (ticket !== generation) return;
  recordings = latest;
  draw();
}

rows.addEventListener('change', async event => {
  const field = event.target;
  if (!field.matches('select') || saving) return;
  const id = field.closest('tr').dataset.song;
  const song = recordings.find(entry => entry.id === id);
  const rating = field.value === '' ? null : Number(field.value);
  saving = true;
  rows.querySelectorAll('select').forEach(control => { control.disabled = true; });
  feedback.textContent = 'Saving…';
  try {
    const response = await fetch('api/fun-rating', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ song: id, rating }),
    });
    if (!response.ok) throw Error('Could not save the rating. Try again.');
    await refresh();
    feedback.textContent = rating == null ? 'Using the automatic score for ' + song.title + '.' :
      'Saved ' + rating + ' / 5 for ' + song.title + '.';
  } catch (error) {
    feedback.textContent = error.message;
  } finally {
    saving = false;
    draw();
    rows.querySelector('tr[data-song="' + CSS.escape(id) + '"] select')?.focus({ preventScroll: true });
  }
});

function load() {
  refresh().catch(error => { count.textContent = error.message; });
}
document.getElementById('reload').addEventListener('click', () => { if (!saving) load(); });
search.addEventListener('input', draw);
sort.addEventListener('change', draw);
document.addEventListener('visibilitychange', () => { if (!document.hidden && !saving) load(); });
window.addEventListener('pageshow', event => { if (event.persisted) load(); });
load();
