// All placement and boundary edits use the lead recording's zero-based bar indices.
export function atBar(parts, mic, bar) {
  return parts.find((p) => p.mic === mic && p.startBar <= bar && bar < p.endBar);
}

export function place(parts, part, barCount) {
  const start = part.startBar;
  const sameLane = parts.filter((p) => p.mic === part.mic);
  const old = sameLane.find((p) => p.startBar === start);
  if (old) {
    part.endBar = old.endBar;
    parts.splice(parts.indexOf(old), 1);
  } else {
    const previous = atBar(sameLane, part.mic, start);
    if (previous) {
      previous.endBar = start;
      delete previous.reason;
    }
    part.endBar = Math.min(barCount, ...sameLane.filter((p) => p.startBar > start).map((p) => p.startBar));
  }
  parts.push(part);
  return part;
}

export function resize(parts, part, side, requested, barCount) {
  const lane = parts.filter((p) => p.mic === part.mic && p !== part);
  const left = lane.filter((p) => p.endBar <= part.startBar).sort((a, b) => b.endBar - a.endBar)[0];
  const right = lane.filter((p) => p.startBar >= part.endBar).sort((a, b) => a.startBar - b.startBar)[0];
  const clamp = (value, min, max) => Math.max(min, Math.min(value, max));
  if (side === 'startBar') {
    const shared = left && left.endBar === part.startBar;
    const value = clamp(requested, shared ? left.startBar + 1 : (left?.endBar ?? 0), part.endBar - 1);
    if (value !== part.startBar) {
      delete part.reason;
      if (shared) {
        left.endBar = value;
        delete left.reason;
      }
    }
    part.startBar = value;
  } else {
    const shared = right && right.startBar === part.endBar;
    const value = clamp(
      requested,
      part.startBar + 1,
      shared ? right.endBar - 1 : (right?.startBar ?? barCount),
    );
    if (value !== part.endBar) {
      delete part.reason;
      if (shared) {
        right.startBar = value;
        delete right.reason;
      }
    }
    part.endBar = value;
  }
}

export function correspondingBars(patterns, bar, instruments) {
  const result = new Set();
  for (const pattern of patterns || []) {
    if (pattern.instruments?.length && !pattern.instruments.some((id) => instruments.includes(id))) continue;
    const hit = pattern.hits.find((start) => start <= bar && bar < start + pattern.length);
    if (hit === undefined) continue;
    for (const start of pattern.hits) if (start !== hit) result.add(start + bar - hit);
  }
  return [...result].sort((a, b) => a - b);
}

function phaseAt(bars, t) {
  const i = Math.max(
    0,
    Math.min(
      bars.length - 2,
      bars.findLastIndex((b) => b <= t),
    ),
  );
  return i + (t - bars[i]) / (bars[i + 1] - bars[i]);
}
function timeAt(bars, phase) {
  const i = Math.max(0, Math.min(bars.length - 2, Math.floor(phase)));
  return bars[i] + (phase - i) * (bars[i + 1] - bars[i]);
}

// Match the renderer's bar-phase mapping, including pickups and both tempo maps.
export function fitHints(lead, source, section, startBar, endBar, rate, offsetBeats) {
  const hints = [];
  const project = (phase) => startBar + offsetBeats / 4 + (phase - (section.originPhase ?? section.startBar)) / rate;
  const from = phaseAt(source.bars, section.start),
    to = phaseAt(source.bars, section.end);
  const targetStart = timeAt(lead.bars, project(from)),
    targetEnd = timeAt(lead.bars, project(to));
  const speed = (section.end - section.start) / (targetEnd - targetStart);
  if (Number.isFinite(speed) && (speed >= 1.25 || speed <= 0.8)) {
    hints.push('The phrase plays at ' + speed.toFixed(2) + '× its recorded speed.');
  }
  const cutoff = Math.min(lead.seconds, lead.bars[endBar]);
  if (targetEnd > cutoff + 0.025) {
    const where =
      endBar === lead.bars.length - 1 ? 'the end of the song' : 'bar ' + (endBar + (lead.firstBar ?? 1));
    hints.push('The end of the phrase is trimmed at ' + where + '.');
  }

  for (let s = Math.max(0, Math.floor(from)); s < Math.min(source.bars.length - 1, Math.ceil(to)); s++) {
    const destFirst = Math.max(startBar, Math.floor(project(Math.max(s, from))));
    const destEnd = Math.min(endBar, Math.ceil(project(Math.min(s + 1, to)) - 1e-9));
    for (let d = destFirst; d < destEnd; d++) {
      const a = source.observedBeatsByBar?.[s],
        b = lead.observedBeatsByBar?.[d];
      if ((a == null && b == null) || (a ?? 4) === (b ?? 4)) continue;
      const sourceCount = a == null ? 'the 4-beat playback grid' : a + ' detected beats';
      const leadCount = b == null ? 'the 4-beat playback grid' : b + ' detected beats';
      hints.push(
        'Source bar ' +
          (s + (source.firstBar ?? 1)) +
          ' uses ' +
          sourceCount +
          ' and lead bar ' +
          (d + (lead.firstBar ?? 1)) +
          ' uses ' +
          leadCount +
          '. The tracker estimates beats per bar. The meter still needs a listening check.',
      );
      return hints;
    }
  }
  return hints;
}

// Replace only the selected bars. Keep the source phrase on its original clock on either side.
export function placeRange(parts, part, first, end, remove = false) {
  const next = [];
  for (const old of parts) {
    if (old.mic !== part.mic || old.endBar <= first || old.startBar >= end) next.push(old);
    else {
      if (old.startBar < first) next.push({ ...old, endBar: first });
      if (old.endBar > end)
        next.push({ ...old, startBar: end, phraseStartBar: old.phraseStartBar ?? old.startBar });
    }
  }
  if (!remove) next.push({ ...part, startBar: first, endBar: end });
  parts.splice(0, parts.length, ...next);
}
