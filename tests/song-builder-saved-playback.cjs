/* Open each exact member-facing song in Chromium and audition both saved takes. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const puppeteer = require('puppeteer-core');

const [base, manifestFile, evidenceDir, onlySong] = process.argv.slice(2);
const manifest = JSON.parse(fs.readFileSync(manifestFile, 'utf8'));
const songs = manifest.songs.filter((song) => !onlySong || onlySong === 'all' || song.slug === onlySong);
assert.ok(songs.length, 'Expected saved songs in the manifest');
fs.mkdirSync(evidenceDir, { recursive: true });

function probes(words, length, mic) {
  const lane = words.filter((w) => w.mic === mic && w.end > w.start + 0.075);
  assert.ok(lane.length, 'Missing timed words on lane ' + mic);
  const fraction = mic === 0 ? 0.27 : mic / 4;
  const candidates = lane
    .map((w) => ({ word: w, time: (w.start + w.end) / 2 }))
    .sort((a, b) => Math.abs(a.time - fraction * length) - Math.abs(b.time - fraction * length));
  const all = words.filter((w) => w.mic === mic);
  const sample = candidates.find(
    ({ time }) => all.filter((w) => w.start <= time && time < w.end).length === 1,
  );
  assert.ok(sample, 'Expected an unambiguous word on lane ' + mic);
  return sample;
}

async function request(page, route, data) {
  return page.evaluate(
    async ({ route, data }) => {
      const response = await fetch(
        'api/' + route,
        data
          ? {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify(data),
            }
          : {},
      );
      if (!response.ok) throw Error(route + ' failed with HTTP ' + response.status);
      return response.json();
    },
    { route, data },
  );
}

async function checkPanels(page) {
  await page.waitForFunction(() => document.querySelectorAll('#karaoke [data-mic]').length === 4);
  const boxes = await page.$$eval('#karaoke [data-mic]', (panels) =>
    panels
      .map((p) => {
        const { x, y, width, height } = p.getBoundingClientRect();
        return { mic: Number(p.dataset.mic), x, y, width, height };
      })
      .sort((a, b) => ((a.mic + 3) % 4) - ((b.mic + 3) % 4)),
  );
  assert.deepEqual(
    boxes.map((p) => p.mic),
    [1, 2, 3, 0],
  );
  assert.ok(
    boxes.every((p) => p.width > 80 && p.height > 40),
    'Each singer needs a visible panel',
  );
  assert.ok(Math.abs(boxes[0].y - boxes[1].y) < 2 && Math.abs(boxes[2].y - boxes[3].y) < 2);
  assert.ok(boxes[1].x > boxes[0].x && boxes[2].y > boxes[0].y);
}

async function audition(page, entry, version) {
  const enc = encodeURIComponent;
  await page.waitForFunction(
    (id) =>
      document.querySelector('#version')?.value === id &&
      new URL(location.href).searchParams.get('version') === id,
    {},
    version.id,
  );
  assert.equal(await page.$eval('#title', (e) => e.textContent), entry.title);
  await checkPanels(page);
  const [draft, lead] = await Promise.all([
    request(page, 'versions/' + enc(version.id)),
    request(page, 'songs/' + enc(entry.id) + '?version=' + enc(version.id)),
  ]);
  assert.equal(draft.song, entry.id);
  const actualDonors = new Set(draft.parts.map((p) => p.sourceSong));
  assert.ok(!actualDonors.has(lead.id), 'Expected external vocal sources');
  assert.equal(actualDonors.size, entry.slug === 'blue' ? 3 : 1);
  for (const lane of version.donors) {
    const parts = draft.parts.filter((p) => p.mic === lane.mic).sort((a, b) => a.startBar - b.startBar);
    assert.equal(parts[0].startBar, 0);
    assert.equal(parts.at(-1).endBar, lead.bars.length - 1);
    assert.ok(parts.every((p, i) => p.sourceSong === lane.id && (!i || p.startBar === parts[i - 1].endBar)));
  }
  const wordsExpected = (await request(page, 'lyrics', { draft })).words.filter((w) => w.mic > 0);
  const leadWords = lead.leadWords;
  assert.ok(leadWords?.length, 'Missing full lead sheet');
  const normalized = leadWords.map((w) =>
    Array.isArray(w) ? { mic: 0, text: w[0], start: w[1], end: w[2] } : { ...w, mic: 0 },
  );
  const words = [...normalized, ...wordsExpected];
  const sources = new Map(
    await Promise.all(
      [...actualDonors].map(async (id) => [
        id,
        await request(page, 'songs/' + enc(id) + '?version=' + enc(version.id)),
      ]),
    ),
  );
  const started = Date.now();
  await page.click('#play');
  await page.waitForFunction(() => {
    const a = document.querySelector('#audio');
    return a.readyState >= 2 && !a.paused && a.currentTime > 0.24;
  });
  const duration = await page.$eval('#audio', (a) => a.duration);
  assert.ok(
    Math.abs(duration - lead.seconds) < 0.15,
    'Expected the complete song, got ' + duration + ' of ' + lead.seconds,
  );
  const startupSeconds = (Date.now() - started) / 1000;
  const activeWords = [];
  for (let mic = 0; mic < 4; mic++) {
    const { word, time } = probes(words, duration, mic);
    if (mic) {
      const placement = draft.parts.find(
        (p) => p.mic === mic && lead.bars[p.startBar] <= time && time < lead.bars[p.endBar],
      );
      assert.ok(placement, 'Missing placement for an audible mic word');
      const section = sources.get(placement.sourceSong).sections.find((s) => s.id === placement.section);
      assert.ok(
        section?.words.some(([text]) => text === word.text),
        'Expected a word from the placed section',
      );
    }
    await page.$eval(
      '#audio',
      (a, t) => {
        a.pause();
        a.currentTime = t;
      },
      time,
    );
    await page.waitForFunction(
      ({ mic, word, time }) => {
        const a = document.querySelector('#audio');
        const current = document.querySelector('#karaoke [data-mic="' + mic + '"] .current');
        return (
          !a.seeking &&
          Math.abs(a.currentTime - time) < 0.03 &&
          current?.textContent.trim() === word.text.trim() &&
          Math.abs(Number(current.dataset.start) - word.start) < 0.025 &&
          Math.abs(Number(current.dataset.end) - word.end) < 0.025
        );
      },
      { timeout: 4500 },
      { mic, word, time },
    );
    const paint = await page.$eval('#karaoke [data-mic="' + mic + '"] .current', (el) => {
      const style = getComputedStyle(el);
      return {
        decoration: style.textDecorationLine,
        clip: style.backgroundClip,
        gradient: style.backgroundImage,
      };
    });
    assert.equal(paint.decoration, 'none');
    assert.equal(paint.clip, 'text');
    assert.match(paint.gradient, /linear-gradient\(to right,/);
    const stops = [...paint.gradient.matchAll(/([\d.]+)%/g)].map((stop) => Number(stop[1]));
    assert.equal(stops.length, 2);
    assert.ok(
      stops.every((stop) => Math.abs(stop - 50) < 3),
      'Sweep bisects the word at its midpoint',
    );
    activeWords.push({ mic, time, text: word.text });
  }
  // Sample the decoded mix at a bar where the seed verified an audible carrier.
  // Check the same word clock while the media element is actually advancing.
  const sample = version.micChecks[0];
  const rms = await page.evaluate(async ({ seconds, mic }) => {
    const audio = document.querySelector('#audio');
    if (!window.checkAudio) {
      const ctx = new AudioContext();
      const source = ctx.createMediaElementSource(audio);
      const analyser = ctx.createAnalyser();
      source.connect(analyser).connect(ctx.destination);
      window.checkAudio = { ctx, analyser };
    }
    const { ctx, analyser } = window.checkAudio;
    await ctx.resume();
    audio.currentTime = Math.max(0, seconds - 0.12);
    await audio.play();
    const begin = audio.currentTime,
      wait = performance.now();
    const buffer = new Float32Array(analyser.fftSize);
    let peak = 0,
      synced = false;
    while (audio.currentTime - begin < 0.55 && performance.now() - wait < 4000) {
      await new Promise(requestAnimationFrame);
      analyser.getFloatTimeDomainData(buffer);
      peak = Math.max(peak, Math.sqrt(buffer.reduce((sum, x) => sum + x * x, 0) / buffer.length));
      const now = audio.currentTime;
      const marks = document.querySelectorAll('#karaoke [data-mic="' + mic + '"] .current');
      if ([...marks].some((el) => Number(el.dataset.start) <= now && now < Number(el.dataset.end)))
        synced = true;
    }
    if (!synced || audio.currentTime - begin < 0.5) throw Error('Lyric clock stopped during playback');
    audio.pause();
    return peak;
  }, sample);
  assert.ok(rms > 0.0001, 'Rendered full mix is silent at the verified singer entrance');
  // Seek through the ending so a short loop or a clipped render cannot pass as a song.
  await page.$eval('#audio', async (a) => {
    a.currentTime = a.duration - 0.48;
    a.loop = false;
    await a.play();
  });
  await page.waitForFunction(() => document.querySelector('#audio').ended);
  return {
    version: version.id,
    name: version.name,
    donors: [...actualDonors],
    duration,
    startupSeconds,
    rms,
    activeWords,
  };
}

// The visible ticks use measured recording bars. Exercise both an arbitrary
// scrub and a natural page turn without selecting the editor's current bar.
async function followBars(page, size, lead, draft, sources) {
  await page.setViewport(size);
  await page.waitForFunction(() => document.querySelectorAll('#timeline .ticks [data-bar]').length >= 2);
  const duration = lead.seconds;
  if (await page.$eval('#audio', (a) => a.paused || a.ended)) await page.click('#play');
  await page.waitForFunction(() => !document.querySelector('#audio').paused);
  async function scrub(seconds) {
    await page.$eval(
      '#seek',
      (el, t) => {
        el.value = String(t);
        el.dispatchEvent(new Event('input', { bubbles: true }));
      },
      seconds,
    );
  }
  const pageSize = await page.$$eval('#timeline .ticks [data-bar]', (ticks) => ticks.length);
  const interior = pageSize + 2;
  await scrub((lead.bars[interior] + lead.bars[interior + 1]) / 2);
  async function waitForBar(bar) {
    await page.waitForFunction(
      (index) =>
        !document.querySelector('#audio').paused &&
        !document.querySelector('#audio').seeking &&
        Number(document.querySelector('#timeline .ticks [aria-current="time"]')?.dataset.bar) === index,
      { timeout: 4500 },
      bar,
    );
  }
  await waitForBar(interior);
  const last = await page.$$eval('#timeline .ticks [data-bar]', (ticks) => Number(ticks.at(-1).dataset.bar));
  const boundary = lead.bars[last + 1];
  assert.ok(boundary > 0.9 && boundary < duration - 2);
  await scrub(boundary - 0.8);
  await waitForBar(last);
  const start = await page.$eval('#audio', (a) => ({ src: a.currentSrc, time: a.currentTime }));
  await waitForBar(last + 1);
  const crossing = await page.$eval('#audio', (a) => ({ src: a.currentSrc, time: a.currentTime }));
  assert.equal(crossing.src, start.src);
  assert.ok(
    start.time < boundary && crossing.time >= boundary - 0.035 && crossing.time - start.time > 0.45,
    'The song clock should advance across the last tick without another seek or a restarted mix',
  );
  const expected = [1, 2, 3].map((mic) => {
    const part = draft.parts.find((p) => p.mic === mic && p.startBar <= last + 1 && p.endBar > last + 1);
    const source = sources.get(part.sourceSong);
    return { mic, source: source.title, section: source.sections.find((s) => s.id === part.section).label };
  });
  // A listener may scroll the performance into view. The karaoke screens,
  // transport and all three labeled mic rows must then fit simultaneously.
  const scene = await page.evaluate(
    ({ expected, breakpoint }) => {
      const box = (el) => {
        const { x, y, right, bottom, width, height } = el.getBoundingClientRect();
        return { x, y, right, bottom, width, height };
      };
      const timeline = document.querySelector('#timeline'),
        screens = document.querySelector('#karaoke');
      const required = [screens, timeline, document.querySelector('#play'), document.querySelector('#seek')];
      const initial = required.map(box);
      const middle = (Math.min(...initial.map((b) => b.y)) + Math.max(...initial.map((b) => b.bottom))) / 2;
      window.scrollBy({ top: middle - innerHeight / 2, behavior: 'instant' });
      const geometry = required.map(box);
      const voices = expected.map(({ mic, source, section }) => {
        const rail = timeline.querySelector('.rail[data-lane="' + mic + '"]');
        const chunks = Array.from(rail.querySelectorAll('.chunk'));
        const chunk = chunks.find(
          (el) => el.textContent.includes(source) && el.textContent.includes(section),
        );
        return {
          mic,
          source,
          section,
          labels: chunks.map((el) => el.textContent),
          matched: !!chunk,
          rail: box(rail),
          chunk: chunk && box(chunk),
        };
      });
      return {
        width: innerWidth,
        height: innerHeight,
        documentWidth: document.documentElement.scrollWidth,
        screens: box(screens),
        timeline: box(timeline),
        geometry,
        voices,
        breakpoint,
        firstTick: Number(timeline.querySelector('.ticks [data-bar]').dataset.bar),
      };
    },
    { expected, breakpoint: last + 1 },
  );
  assert.equal(scene.firstTick, last + 1, 'Timeline page must move to the playing bar');
  assert.ok(scene.documentWidth <= size.width + 1, JSON.stringify(scene));
  assert.ok(
    scene.geometry.every(
      (b) =>
        b.x >= -1 && b.y >= -1 && b.right <= size.width + 1 && b.bottom <= size.height + 1 && b.height > 0,
    ),
    'Transport, lyrics and timeline must fit together: ' + JSON.stringify(scene),
  );
  for (const voice of scene.voices) {
    assert.ok(
      voice.matched && voice.chunk.width >= 20 && voice.rail.width >= 110,
      'Expected a visible placed source and lyric section on mic ' + voice.mic + ': ' + JSON.stringify(voice),
    );
  }
  if (size.width >= 1000) {
    assert.ok(
      scene.screens.right <= scene.timeline.x + 2 || scene.timeline.right <= scene.screens.x + 2,
      'Desktop puts karaoke screens and timeline side by side',
    );
  } else {
    assert.ok(
      scene.screens.bottom <= scene.timeline.y + 2,
      'On a phone the timeline stacks below the lyrics',
    );
  }
  return { size, pageSize, boundaryBar: last + 1, time: crossing.time, singers: expected };
}

async function checkBlueWorkspace(page, entry, version) {
  const versionsRoute = 'versions?song=' + encodeURIComponent(entry.id);
  const before = await request(page, versionsRoute);
  const [stored, lead] = await Promise.all([
    request(page, 'versions/' + version.id),
    request(page, 'songs/' + entry.id + '?version=' + version.id),
  ]);
  const records = new Map(
    await Promise.all(
      version.donors.map(async (d) => [
        d.id,
        await request(page, 'songs/' + d.id + '?version=' + version.id),
      ]),
    ),
  );
  const layout = [];
  for (const size of [
    { width: 390, height: 844 },
    { width: 1366, height: 768 },
  ]) {
    layout.push(await followBars(page, size, lead, stored, records));
  }
  await page.$eval('#audio', (a) => a.pause());
  await verifyRecordingReview(page, lead);
  await verifyMicRest(page, stored, lead, version.donors.find((d) => d.mic === 3).title);
  const donor = 'technologic-cd4715',
    value = 'donor:' + donor;
  const saveRequests = [];
  const recordWrites = (req) => {
    if (req.method() === 'POST' && new URL(req.url()).pathname.endsWith('/api/versions'))
      saveRequests.push(req.url());
  };
  page.on('request', recordWrites);
  try {
    await page.waitForFunction(
      (v) => Array.from(document.querySelector('#match')?.options || []).some((o) => o.value === v),
      { timeout: 90000 },
      value,
    );
    const unfiltered = await page.$$eval(
      '#match option',
      (opts) => opts.filter((o) => o.value.startsWith('donor:')).length,
    );
    assert.ok(unfiltered > 10, 'Automatic matches should include more than a short hand-selected list');
    const controls = await page.evaluate(() =>
      ['version', 'match', 'match-filter', 'match-count'].map((id) => {
        const el = document.getElementById(id);
        return { id, visible: !!el?.getClientRects().length, inPerformance: !!el?.closest('.performance') };
      }),
    );
    assert.ok(
      controls.every((el) => el.visible && el.inPerformance),
      JSON.stringify(controls),
    );
    await page.type('#match-filter', 'technologic');
    await page.waitForFunction(
      (v) => {
        const donors = Array.from(document.querySelector('#match').options).filter((o) =>
          o.value.startsWith('donor:'),
        );
        return (
          donors.some((o) => o.value === v) &&
          donors.every((o) => o.textContent.toLowerCase().includes('technologic'))
        );
      },
      {},
      value,
    );
    const filtered = await page.$$eval(
      '#match option',
      (opts) => opts.filter((o) => o.value.startsWith('donor:')).length,
    );
    assert.ok(filtered > 0 && filtered < unfiltered);
    const selectedResponse = page.waitForResponse(
      (r) =>
        new URL(r.url()).pathname.endsWith('/api/rhythm-draft') && r.request().postData()?.includes(donor),
    );
    await page.select('#match', value);
    const response = await selectedResponse;
    assert.equal(response.status(), 200);
    const selected = await response.json();
    const draft = selected.draft || selected;
    assert.equal(draft.song, entry.id);
    assert.equal(draft.sequence, 'matched');
    assert.deepEqual([...new Set(draft.parts.map((p) => p.sourceSong))], [donor]);
    assert.deepEqual([...new Set(draft.parts.map((p) => p.mic))].sort(), [1, 2, 3]);
    await page.waitForFunction(
      (name) =>
        document.getElementById('match').selectedOptions[0]?.textContent === name &&
        document.getElementById('name').value === name &&
        document.querySelector('#version').value === '' &&
        Array.from(document.querySelectorAll('#timeline .chunk')).some((el) =>
          el.textContent.includes('Technologic'),
        ),
      {},
      draft.name,
    );
    const outgoing = page.waitForResponse(
      (r) => new URL(r.url()).pathname.endsWith('/api/preview') && r.request().postData()?.includes(donor),
      { timeout: 90000 },
    );
    await page.click('#play');
    const mix = await outgoing;
    assert.equal(mix.status(), 200);
    const rendered = JSON.parse(mix.request().postData());
    assert.deepEqual(rendered.draft.parts, draft.parts);
    await page.waitForFunction(() => {
      const a = document.querySelector('#audio');
      return !a.paused && a.currentTime > 0.2 && a.readyState >= 2;
    });
    const sheet = await request(page, 'lyrics', { draft });
    const { time, word } = probes(sheet.words, lead.seconds, 1);
    const donorRms = await page.evaluate(
      async ({ time, word }) => {
        const a = document.querySelector('#audio'),
          { ctx, analyser } = window.checkAudio;
        await ctx.resume();
        await new Promise((resolve) => {
          a.addEventListener('seeked', resolve, { once: true });
          a.currentTime = (word.start + word.end) / 2;
        });
        const mark = document.querySelector('#karaoke [data-mic="1"] .current');
        let synced = mark?.textContent.trim() === word.text.trim();
        const samples = new Float32Array(analyser.fftSize);
        let peak = 0;
        const begin = a.currentTime,
          timeout = performance.now() + 3500;
        while (a.currentTime - begin < 0.4 && performance.now() < timeout) {
          await new Promise(requestAnimationFrame);
          const current = document.querySelector('#karaoke [data-mic="1"] .current');
          if (
            current?.textContent.trim() === word.text.trim() &&
            Math.abs(Number(current.dataset.start) - word.start) < 0.025
          )
            synced = true;
          analyser.getFloatTimeDomainData(samples);
          peak = Math.max(peak, Math.sqrt(samples.reduce((sum, x) => sum + x * x, 0) / samples.length));
        }
        if (!synced || a.currentTime - begin < 0.3)
          throw Error('New audition must play the borrowed singer at the matching lyric time ' + time);
        a.pause();
        return peak;
      },
      { time, word },
    );
    assert.ok(donorRms > 0.0001, 'Expected audible PCM from the selected donor arrangement');
    assert.deepEqual(await request(page, versionsRoute), before);
    assert.deepEqual(await request(page, 'versions/' + version.id), stored);
    assert.deepEqual(saveRequests, [], 'Choosing and listening must never save a version');
    return { layout, suggestedDonor: donor, unfiltered, filtered, donorRms, borrowedWord: word.text };
  } finally {
    page.off('request', recordWrites);
  }
}

async function verifyRecordingReview(page, lead) {
  assert.equal(await page.$('#song-search'), null, 'The lead library search belongs outside the song');
  assert.ok(await page.$('#back-songs'));
  const parts = await page.$$eval('#original-parts li', (rows) => rows.map((row) => row.innerText));
  const stems = Object.values(lead.stemStatus).filter(Boolean).length;
  const scored = [...lead.parts, ...lead.voices, ...(lead.percussion || [])];
  assert.equal(parts.length, scored.length + stems);
  for (const p of scored) assert.ok(parts.some((label) => label.includes(p.label)));
  assert.deepEqual(
    await page.$$eval('#original-sections li', (rows) => rows.map((r) => r.dataset.section)),
    [...lead.sections].sort((a, b) => a.start - b.start).map((s) => s.id),
  );
  assert.equal(
    await page.$$eval('#original-lines p', (rows) => rows.map((r) => r.textContent).join(' ')),
    lead.leadWords.map((word) => word.text).join(' '),
  );
  const instrument = lead.parts.find((p) => p.notes.length);
  await page.$eval('#original-parts', e=>e.closest('details').open=true);
  const solo = await page.$(
    '#original-parts li[data-kind="instrument"][data-part="' + instrument.id + '"] button',
  );
  assert.ok(solo);
  await solo.click();
  await page.waitForFunction(() => {
    const a = document.querySelector('#audio');
    return a.currentSrc.includes('/api/original-part?') && !a.paused && a.currentTime > 0.1;
  });
  const section = [...lead.sections].sort((a, b) => a.start - b.start)[1];
  await page.click('#original-sections [data-section="' + section.id + '"] .section-play');
  await page.waitForFunction(
    (t) => {
      const a = document.querySelector('#audio');
      return a.currentSrc.includes('/mix.mp3') && !a.paused && Math.abs(a.currentTime - t) < 2;
    },
    {},
    section.start,
  );
}

async function verifyMicRest(page, draft, lead, sourceTitle) {
  const sheet = await request(page, 'versions/' + draft.id + '/lyrics');
  const rest = sheet.rests['3'].find((gap) => gap.returns && gap.start > 0 && lead.bars.filter(t=>t>=gap.start && t<gap.end).length >= 4);
  assert.ok(rest, 'Expected a full-bar break in Blue’s ' + sourceTitle + ' lane');
  const index = lead.bars.findIndex((t, i) => t >= rest.start && lead.bars[i + 1] < rest.end);
  assert.ok(index >= 0);
  const silence = await page.evaluate(
    async ({ draft, index }) => {
      const res = await fetch('api/preview', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ draft, first: index, end: index + 1, solo: 3 }),
      });
      if (!res.ok) throw Error('Could not render Mic 3 alone');
      const ctx = new OfflineAudioContext(1, 1, 24000);
      const decoded = await ctx.decodeAudioData(await res.arrayBuffer());
      return decoded.getChannelData(0).every((sample) => sample === 0);
    },
    { draft, index },
  );
  assert.ok(silence, 'Mic 3 must actually be silent throughout the counted bar');
  await page.$eval(
    '#audio',
    (a, t) => {
      a.pause();
      a.currentTime = t;
    },
    (lead.bars[index] + lead.bars[index + 1]) / 2,
  );
  const lane = '#karaoke [data-mic="3"]';
  await page.waitForSelector(lane + ' .mic-countdown');
  assert.match(await page.$eval(lane + ' .mic-countdown', (e) => e.textContent), /Back in \d+ bars?/);
  assert.equal(await page.$(lane + ' .sung-word'), null);
  assert.equal(await page.$eval(lane + ' .audience-source', (e) => e.textContent), '');
  const next = sheet.words.find((w) => w.mic === 3 && w.start >= rest.end && w.end - w.start > 0.08);
  assert.ok(next);
  const early = lead.bars.findLast(t => t < rest.end - .05);
  await page.$eval('#audio', (a,t)=>{ a.currentTime=t; }, early);
  await page.waitForSelector(lane + ' .sung-word');
  assert.equal(await page.$(lane + ' .current'), null);
  await page.$eval(
    '#audio',
    (a, t) => {
      a.currentTime = t;
    },
    (next.start + next.end) / 2,
  );
  await page.waitForFunction(
    ({ lane, text }) => document.querySelector(lane + ' .current')?.textContent === text,
    {},
    { lane, text: next.text },
  );
  assert.equal(await page.$(lane + ' .mic-countdown'), null);
  assert.equal(await page.$eval(lane + ' .audience-source', (e) => e.textContent), sourceTitle);
}

(async () => {
  const browser = await puppeteer.launch({
    executablePath: process.env.CHROME_BIN || '/usr/bin/google-chrome',
    headless: true,
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--autoplay-policy=no-user-gesture-required'],
  });
  const report = [];
  try {
    for (const entry of songs) {
      const page = await browser.newPage(),
        errors = [];
      page.on('pageerror', (e) => errors.push(e.message));
      page.on('response', (r) => {
        if (r.url().includes('/api/') && r.status() >= 400) errors.push(r.status() + ' ' + r.url());
      });
      page.setDefaultTimeout(90000);
      await page.setViewport({ width: 390, height: 844 });
      const first = entry.versions[0];
      const url = new URL(base);
      url.searchParams.set('song', entry.id);
      url.searchParams.set('version', first.id);
      console.log('Opening', entry.title);
      try {
        const response = await page.goto(url.href);
        assert.equal(response.status(), 200);
        assert.ok(entry.versions.length >= 2, 'Each example needs a switchable alternate take');
        const checked = [];
        for (const [index, version] of entry.versions.entries()) {
          if (index) await page.select('#version', version.id);
          checked.push(await audition(page, entry, version));
        }
        assert.notDeepEqual(
          checked[0].activeWords.slice(1),
          checked[1].activeWords.slice(1),
          'Expected musically different versions',
        );
        await page.select('#version', first.id);
        await page.waitForFunction(
          (id) => new URL(location.href).searchParams.get('version') === id,
          {},
          first.id,
        );
        const workspace = entry.slug === 'blue' ? await checkBlueWorkspace(page, entry, first) : undefined;
        assert.deepEqual(errors, []);
        report.push({ title: entry.title, url: url.href, checked, workspace });
        fs.writeFileSync(path.join(evidenceDir, 'playback.json'), JSON.stringify(report, null, 2));
        console.log('Verified', entry.title, checked.map((v) => v.name).join(' / '));
      } catch (error) {
        await page.screenshot({ path: path.join(evidenceDir, 'failed-' + entry.slug + '.png') });
        fs.writeFileSync(
          path.join(evidenceDir, 'failed-' + entry.slug + '.txt'),
          JSON.stringify(
            {
              url: page.url(),
              errors,
              status: await page
                .locator('#status')
                .map((el) => el.textContent)
                .wait(),
              audio: await page.$eval('#audio', (a) => ({
                paused: a.paused,
                time: a.currentTime,
                duration: a.duration,
              })),
              panels: await page.$eval('#karaoke', (el) => el.innerText),
            },
            null,
            2,
          ),
        );
        throw new Error(entry.title + ': ' + error.message, { cause: error });
      } finally {
        await page.close();
      }
    }
  } finally {
    await browser.close();
  }
})().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
