// Each audience pane has its own lyric sheet, all expressed on the lead recording's clock.
const make = (tag, cls, text = '') =>
  Object.assign(document.createElement(tag), { className: cls, textContent: text });

export function clockLabel(t) {
  const secs = Math.max(0, Math.floor(t) || 0);
  return Math.floor(secs / 60) + ':' + String(secs % 60).padStart(2, '0');
}

function phrases(words) {
  const rows = [];
  for (const word of [...words].sort((a, b) => a.start - b.start)) {
    if (!word.text || !Number.isFinite(word.start) || !Number.isFinite(word.end)) continue;
    const row = rows.at(-1),
      previous = row?.words.at(-1);
    if (!previous || word.line !== previous.line || word.start - previous.end > 0.6 || row.words.length >= 8)
      rows.push({ words: [word], end: word.end });
    else {
      row.words.push(word);
      row.end = Math.max(row.end, word.end);
    }
  }
  return rows;
}

export function createAudience(container) {
  const lanes = [];
  for (const mic of [1, 2, 3, 0]) {
    const panel = make('article', 'audience-pane');
    panel.dataset.mic = String(mic);
    const title = mic === 0 ? 'Lead' : 'Mic ' + mic;
    panel.setAttribute('aria-label', title + ' lyrics');
    const header = make('header', 'audience-heading'),
      label = make('h3', '', title);
    const source = make('span', 'audience-source'),
      body = make('div', 'audience-lines');
    header.append(label, source);
    panel.append(header, body);
    container.append(panel);
    lanes[mic] = { source, body, panel, rows: [], assignments: [], nodes: [] };
  }
  function setLane(mic, words, assignments, emptyLabel, rests = [], bars = []) {
    const lane = lanes[mic];
    lane.rows = phrases(words);
    lane.assignments = assignments;
    lane.emptyLabel = emptyLabel;
    lane.rowIndex = -1;
    lane.rests = rests;
    lane.bars = bars;
    lane.countdown = null;
  }
  function update(t) {
    for (const lane of lanes) {
      const rest =
        lane.assignments.length && lane.rests?.find((r) => r.start <= t && (t < r.end || !r.returns));
      const source = rest
        ? ''
        : (lane.assignments.find((a) => a.end > t) || lane.assignments.at(-1))?.title || '';
      if (source !== lane.source.textContent) lane.source.textContent = source;
      let leadIn = false;
      if (rest) {
        let text = rest.start === 0 ? 'No sung part' : 'Finished';
        if (rest.returns) {
          const phase = (at) => {
            const i = Math.max(
              0,
              Math.min(
                lane.bars.length - 2,
                lane.bars.findLastIndex((b) => b <= at),
              ),
            );
            return i + (at - lane.bars[i]) / (lane.bars[i + 1] - lane.bars[i]);
          };
          const left = Math.max(1, Math.ceil(phase(rest.end) - phase(t) - 1e-8));
          leadIn = left <= 2;
          text = 'Back in ' + left + (left === 1 ? ' bar' : ' bars');
        }
        if (!leadIn && lane.countdown !== text) {
          lane.body.replaceChildren(make('p', 'audience-rest mic-countdown', text));
          lane.countdown = text;
          lane.nodes = [];
          lane.rowIndex = -1;
        }
        if (!leadIn) continue;
      }
      lane.countdown = null;
      let lo = 0,
        hi = lane.rows.length;
      while (lo < hi) {
        const mid = (lo + hi) >> 1;
        if (lane.rows[mid].end <= t) lo = mid + 1;
        else hi = mid;
      }
      if (lo !== lane.rowIndex) {
        lane.rowIndex = lo;
        lane.nodes = [];
        const fragment = document.createDocumentFragment();
        for (const row of lane.rows.slice(lo, lo + 4)) {
          const line = make('div', 'audience-line');
          for (const word of row.words) {
            const span = make('span', 'sung-word', word.text);
            span.dataset.start = String(word.start);
            span.dataset.end = String(word.end);
            line.append(span, ' ');
            lane.nodes.push({ span, word });
          }
          fragment.append(line);
        }
        if (!lane.nodes.length)
          fragment.append(make('p', 'audience-rest', lane.rows.length ? 'Finished' : lane.emptyLabel));
        lane.body.replaceChildren(fragment);
        lane.body.scrollTop = 0;
      }
      for (const { span, word } of lane.nodes) {
        const on = t >= word.start && t < word.end;
        if (on && !span.classList.contains('current') && lane.body.scrollHeight > lane.body.clientHeight) {
          const wordBox = span.getBoundingClientRect(),
            viewport = lane.body.getBoundingClientRect();
          if (wordBox.bottom > viewport.bottom) lane.body.scrollTop += wordBox.bottom - viewport.bottom;
          else if (wordBox.top < viewport.top) lane.body.scrollTop -= viewport.top - wordBox.top;
        }
        span.classList.toggle('current', on);
        span.classList.toggle('swept', t >= word.end);
        if (on) span.style.setProperty('--sweep', ((t - word.start) * 100) / (word.end - word.start) + '%');
      }
    }
  }
  return { setLane, update };
}
