import { scrollList } from './scroll-list.js';
export const searchKey = (value) =>
  String(value || '')
    .toLocaleLowerCase()
    .normalize('NFD')
    .replace(/\p{M}/gu, '');

export function isSongPage(params) {
  // Recognize older direct arrangement and bar links alongside current song and version links.
  return ['song', 'version', 'arrangement', 'bar', 'time', 'blank'].some((key) => params.has(key));
}

export function recordingEditions(rows) {
  const groups = new Map(),
    editions = new Map();
  for (const row of rows) {
    const key = searchKey(row.artist) + '/' + searchKey(row.title);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(row);
  }
  for (const group of groups.values()) {
    if (group.length < 2) continue;
    for (const row of group) {
      const siblings = group
        .filter((other) => !!other.playlist === !!row.playlist)
        .sort((a, b) => a.id.localeCompare(b.id));
      const edition = row.playlist ? 'Playlist recording' : 'Published recording';
      editions.set(row.id, edition + (siblings.length > 1 ? ' ' + (siblings.indexOf(row) + 1) : ''));
    }
  }
  return editions;
}

export function openLibrary() {
  const search = document.getElementById('song-search'),
    order = document.getElementById('song-order');
  const list = document.getElementById('song-list'),
    status = document.getElementById('song-count'),
    retry = document.getElementById('retry-library');
  const params = new URLSearchParams(location.search);
  search.value = params.get('q') || '';
  order.value = params.get('sort') === 'fun' ? 'fun' : 'title';
  let entries = [],
    controller;
  function address() {
    const url = new URL(location.href);
    for (const [key, value] of [
      ['q', search.value.trim()],
      ['sort', order.value === 'fun' ? 'fun' : ''],
    ]) {
      if (value) url.searchParams.set(key, value);
      else url.searchParams.delete(key);
    }
    history.replaceState(null, '', url);
  }
  const listing = scrollList(list, document.getElementById('song-list-end'), ({ song, edition }) => {
    const li = document.createElement('li'),
      link = document.createElement('a'),
      name = document.createElement('strong'),
      artist = document.createElement('span');
    link.href = '?song=' + encodeURIComponent(song.id);
    link.dataset.song = song.id;
    name.textContent = song.title;
    artist.textContent = [song.artist, edition].filter(Boolean).join(' · ');
    link.append(name, artist);
    if (song.favorite || order.value === 'fun') {
      const score = document.createElement('small');
      score.textContent = [
        song.favorite && '★ Top song',
        order.value === 'fun' &&
          Number.isFinite(song.score) &&
          (song.rating != null ? 'Your rating ' : 'Fun score ') + song.score + '/5',
      ]
        .filter(Boolean)
        .join(' · ');
      if (score.textContent) link.append(score);
    }
    li.append(link);
    return li;
  });
  function draw(preserveDepth = false) {
    const terms = searchKey(search.value).trim().split(/\s+/);
    const matches = entries.filter((row) => terms.every((term) => row.search.includes(term)));
    listing.reset(matches, preserveDepth);
    status.textContent = matches.length
      ? matches.length + (matches.length === 1 ? ' recording' : ' recordings')
      : entries.length
        ? 'No recordings match your search.'
        : 'No recordings in the library yet.';
  }
  async function load(preserveDepth = false) {
    controller?.abort();
    controller = new AbortController();
    const { signal } = controller;
    retry.hidden = true;
    status.textContent = 'Loading songs…';
    try {
      const response = await fetch('api/songs' + (order.value === 'fun' ? '?sort=fun' : ''), {
        signal,
        cache: 'no-store',
      });
      if (!response.ok) throw Error('Could not load the library (' + response.status + ').');
      const rows = await response.json();
      if (signal.aborted) return;
      if (order.value === 'title')
        rows.sort(
          (a, b) =>
            a.title.localeCompare(b.title) ||
            (a.artist || '').localeCompare(b.artist || '') ||
            a.id.localeCompare(b.id),
        );
      const editions = recordingEditions(rows);
      entries = rows.map((song) => ({
        song,
        edition: editions.get(song.id),
        search: searchKey([song.title, song.artist, editions.get(song.id)].filter(Boolean).join(' ')),
      }));
      draw(preserveDepth === true);
    } catch (error) {
      if (!signal.aborted) {
        status.textContent = error.message;
        retry.hidden = false;
      }
    }
  }
  search.oninput = () => {
    address();
    draw();
  };
  order.onchange = () => {
    address();
    load();
  };
  retry.onclick = load;
  addEventListener('pageshow', (event) => {
    if (event.persisted) load(true);
  });
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) load(true);
  });
  setInterval(() => {
    if (!document.hidden) load(true);
  }, 60000);
  load();
}
