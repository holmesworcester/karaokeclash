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
    assert.ok(stops.every((stop) => Math.abs(stop - 50) < 3), 'Sweep bisects the word at its midpoint');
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
        assert.deepEqual(errors, []);
        report.push({ title: entry.title, url: url.href, checked });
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
