// Compare attacks on the recording's measured bar grid. Keep MIDI timing for playback.
export function findPatterns(tracks, cut, range = [0, cut.seconds]) {
  const bars = cut.bars;
  const count = bars.length - 1;
  const patterns = [];
  const parts = [];
  for (const [track, part] of tracks.entries()) {
    if (part.channel === 9) continue; // General MIDI drum channel (one-based channel 10).
    const cells = Array.from({length: count}, () => new Set());
    let bar = 0;
    for (const [start, , pitch] of part.notes) {
      const time = start / 1000;
      while (bar < count && time >= bars[bar + 1]) bar++;
      if (bar >= count || time < bars[bar]) continue;
      const slot = Math.round(16 * (time - bars[bar]) / (bars[bar + 1] - bars[bar]));
      cells[bar + Math.floor(slot / 16)]?.add((slot % 16) * 128 + pitch);
    }
    const candidates = [];
    const used = new Set();
    const similarity = cells.map((a, i) => cells.map((b, j) => {
      if (i === j) return a.size;
      let common = 0;
      for (const key of a) if (b.has(key)) common++;
      return common;
    }));
    function match(a, b, length) {
      let common = 0, total = 0;
      for (let k = 0; k < length; k++) {
        common += similarity[a+k][b+k];
        total += cells[a+k].size + cells[b+k].size;
      }
      return total ? 2 * common / total : 0;
    }
    parts.push({track, cells, match});
    for (const length of [1, 2, 4, 8]) {
      const valid = i => i + length <= count && bars[i] >= range[0] - .001 &&
        bars[i+length] <= range[1] + .001 && cells[i].size && cells[i+length-1].size;
      for (let seed = 0; seed + length <= count; seed++) {
        if (!valid(seed)) continue;
        if (length > 1 && match(seed, seed + length/2, length/2) >= .76) continue;
        const hits = [];
        for (let i = 0; i + length <= count; i++) {
          if (!valid(i) || (i !== seed && Math.abs(seed-i) < length)) continue;
          if (match(seed, i, length) >= .76) { hits.push(i); i += length-1; }
        }
        if (hits.length >= 2) candidates.push({length, hits, seed});
      }
    }
    // Prefer the phrase that explains the most repeated bars, then peel off its coverage.
    while (candidates.length) {
      let best, gain = 0;
      for (const candidate of candidates) {
        const hits = candidate.hits.filter(i => {
          for (let k = 0; k < candidate.length; k++) if (used.has(i+k)) return false;
          return true;
        });
        if (!hits.includes(candidate.seed)) continue;
        const score = (hits.length-1) * candidate.length;
        if (score > gain) { gain = score; best = {...candidate, hits}; }
      }
      if (!best) break;
      for (const i of best.hits) for (let k=0; k<best.length; k++) used.add(i+k);
      patterns.push({...best, track});
    }
  }
  const groups = ensemblePatterns(parts, bars, range);
  return groups.concat(patterns.sort((a,b) => b.hits.length*b.length - a.hits.length*a.length));
}

// Compare the original aligned windows before single-part coverage is reserved.
// For each pair of starts, take every sounding part that matches independently.
function ensemblePatterns(parts, bars, range) {
  if (parts.length < 2) return [];
  const candidates = [];
  const byTrack = new Map(parts.map(part => [part.track, part]));
  for (const length of [1, 2, 4, 8]) {
    const starts = bars.map((_, i) => i).filter(i => i + length < bars.length &&
      bars[i] >= range[0] - .001 && bars[i + length] <= range[1] + .001);
    for (const seed of starts) {
      const active = parts.filter(p => p.cells.slice(seed, seed + length).some(cell => cell.size));
      if (active.length < 2) continue;
      const matches = [];
      const groups = new Map();
      for (const next of starts) {
        if (next < seed + length) continue;
        const members = active.filter(p => p.match(seed, next, length) >= .76).map(p => p.track);
        if (members.length < 2) continue;
        const soundingAt = bar => members.some(i => byTrack.get(i).cells[bar].size);
        if (![seed, next, seed+length-1, next+length-1].every(soundingAt)) continue;
        groups.set(members.join(','), members);
        matches.push({next, members});
      }
      for (const members of groups.values()) {
        const hits = [seed];
        for (const match of matches) {
          if (match.next >= hits.at(-1) + length && members.every(i => match.members.includes(i)) &&
              [match.next, match.next+length-1].every(bar => members.some(i => byTrack.get(i).cells[bar].size))) {
            hits.push(match.next);
          }
        }
        candidates.push({tracks:members, length, hits});
      }
    }
  }
  // Keep the widest ensemble first. Prefer more covered bars and then the shorter loop.
  candidates.sort((a,b) => b.tracks.length - a.tracks.length ||
    b.hits.length*b.length - a.hits.length*a.length || a.length - b.length);
  const used = new Map();
  const result = [];
  for (const candidate of candidates) {
    const {tracks, length} = candidate;
    const occupied = used.get(tracks.join(',')) ?? new Set();
    const free = start => {
      for (let i = start; i < start + length; i++) if (occupied.has(i)) return false;
      return true;
    };
    if (!free(candidate.hits[0])) continue;
    const hits = candidate.hits.filter(free);
    if (hits.length < 2) continue;
    for (const start of hits) for (let i=start; i<start+length; i++) occupied.add(i);
    used.set(tracks.join(','), occupied);
    result.push({tracks, length, hits});
  }
  return result;
}

export function patternSummary(tracks, cut, range) {
  const matches = findPatterns(tracks, cut, range);
  return {
    patternParts: tracks.map(track => track.name),
    patterns: matches.filter(p => !p.tracks).map(({track, length, hits}) => ({track, length, hits})),
    groupPatterns: matches.filter(p => p.tracks)
  };
}
