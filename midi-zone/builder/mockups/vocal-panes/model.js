export const colours = {
  cyan: ['Cyan', '#53b8cd', '#bcf7ff'],
  amber: ['Amber', '#dba34b', '#ffe8ad'],
  lilac: ['Lilac', '#ba94d7', '#f0d6ff'],
  mint: ['Mint', '#68ba92', '#c1ffdb'],
};
export const paneNames = ['Top left', 'Top right', 'Bottom left', 'Bottom right'];
export const lanes = [1, 2, 3, 4];
const preferred = [4, 1, 2, 3]; // The builder's existing single lead is at bottom right.
export const partsAt = (routes, pane) => Object.keys(routes).filter((part) => routes[part] === pane);
export const countLeads = (routes) => new Set(Object.values(routes)).size;

export function arrange(parts, previous, count) {
  const occupied = [...new Set(parts.map((part) => previous[part]).filter((p) => lanes.includes(p)))];
  const chosen = [...new Set([...occupied, ...preferred])].slice(0, count);
  const routes = Object.fromEntries(
    parts.map((part) => [part, chosen.includes(previous[part]) ? previous[part] : chosen[0]]),
  );
  for (const pane of chosen) {
    if (partsAt(routes, pane).length) continue;
    const donor = chosen.reduce((a, b) =>
      partsAt(routes, a).length >= partsAt(routes, b).length ? a : b,
    );
    const group = partsAt(routes, donor);
    routes[group[1]] = pane;
  }
  return routes;
}

export function version(song, name, count) {
  return { name, songId: song.id, routes: arrange(song.parts, {}, count), accompaniment: {} };
}

// A pane reclaimed for a lead frees its donor lane. Keep the other assignments when possible.
export function donorRoutes(routes, previous) {
  const empty = lanes.filter((p) => !partsAt(routes, p).length);
  const avail = new Set([1, 2, 3]);
  const result = {};
  for (const p of empty) {
    if (avail.delete(previous[p])) result[p] = previous[p];
  }
  for (const p of empty) {
    if (result[p]) continue;
    result[p] = avail.has(p) ? p : avail.values().next().value;
    avail.delete(result[p]);
  }
  return result;
}

function line(start, words) {
  return words.split(' ').map((text, i) => [text, start + i * 0.42, start + i * 0.42 + 0.39]);
}

export const quartet = {
  id: 'after-hours-round',
  title: 'After Hours (round)',
  note: 'Four-part demo · guide tones',
  duration: 12,
  start: 0,
  parts: ['cyan', 'amber', 'lilac', 'mint'],
  lines: {
    cyan: [
      line(0.12, 'Meet me outside'),
      line(4.12, 'Under the station lights'),
      line(8.12, 'I hear the last train'),
    ],
    amber: [
      line(0.62, 'I have the keys'),
      line(4.62, 'The doors are open'),
      line(8.62, 'Come on through'),
    ],
    lilac: [
      line(0.32, 'Down by the water'),
      line(4.32, 'The river keeps time'),
      line(8.32, 'Follow it home'),
    ],
    mint: [line(0.88, 'Wait for me'), line(4.88, 'One more minute'), line(8.88, 'I am right here')],
  },
};
export const trio = {
  ...quartet,
  id: 'after-hours',
  title: 'After Hours',
  note: 'Three-part demo · guide tones',
  parts: ['cyan', 'amber', 'lilac'],
};
export const donors = [
  { title: 'Offbeat', words: 'Hey hey', pitch: 185, start: 0.62 },
  { title: 'Sustained', words: 'Ooh oh', pitch: 147, start: 0.14 },
  { title: 'Pulse', words: 'Ba da da', pitch: 220, start: 0.92 },
].map((d) => ({ ...d, lines: [0, 2, 4, 6, 8, 10].map((t) => line(t + d.start, d.words)) }));

export function placePart(routes, part, target) {
  const from = routes[part];
  if (from === target) return routes;
  const sourceGroup = partsAt(routes, from);
  const targetGroup = partsAt(routes, target);
  const next = { ...routes };
  if (!targetGroup.length) {
    for (const key of sourceGroup) next[key] = target;
  } else {
    if (sourceGroup.length === 1) for (const key of targetGroup) next[key] = from;
    next[part] = target;
  }
  return next;
}
