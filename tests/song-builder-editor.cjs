const { strict: assert } = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const puppeteer = require('puppeteer-core');

async function run() {
  const base = process.argv[2],
    song = process.argv[3] || 'firework-test';
  const browser = await puppeteer.launch({
    executablePath: process.env.CHROME_BIN || '/usr/bin/google-chrome',
    headless: true,
    args: [
      '--no-sandbox',
      '--disable-dev-shm-usage',
      '--password-store=basic',
      '--autoplay-policy=no-user-gesture-required',
    ],
  });
  const page = await browser.newPage(),
    errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  const text = (selector) => page.$eval(selector, (el) => el.textContent);
  const value = (selector) => page.$eval(selector, (el) => el.value);
  const input = (id, val, type = 'change') =>
    page.$eval(
      id,
      (el, [val, type]) => {
        el.value = val;
        el.dispatchEvent(new Event(type, { bubbles: true }));
      },
      [String(val), type],
    );
  async function readyAudio() {
    await page.waitForFunction(() => {
      const a = document.querySelector('#audio');
      return !a.hidden && a.readyState >= 2 && a.currentTime > 0;
    });
  }
  async function pick(term) {
    await input('#lyrics-search', term, 'input');
    await page.waitForSelector('.result');
    await page.click('.result');
    await readyAudio();
  }
  try {
    await page.goto(base + '?song=' + encodeURIComponent(song) + '&arrangement=2&bar=2');
    await page.waitForFunction(() => document.querySelector('#match')?.options.length >= 4);
    assert.equal(await value('#jump'), '2', 'retains pickup bar numbering from MIDI Zone');
    assert.ok(await page.$('.block'), 'first attempt arranges the full song');
    await page.select('#match', '1');
    assert.equal(await value('#name'), 'Same song 2');
    await page.click('#preferences > summary');
    await page.select('#relationship', 'opposite');
    await page.select('#variety', 'varied');
    await Promise.all([
      page.waitForResponse((r) => r.url().endsWith('api/matches') && r.ok()),
      page.click('#rematch'),
    ]);
    await page.click('#blank');
    assert.equal((await page.$$('.block')).length, 0);
    await page.select('#mic', '2');
    await pick('Come');
    assert.equal(await value('#jump'), '2', 'phrase audition preserves bar selection');
    assert.equal((await page.$$('.block')).length, 0);
    await page.waitForFunction(() => !document.querySelector('#karaoke').hidden);
    assert.match(await text('#karaoke'), /Come|back/);
    if (!(await page.$eval('#hear-guide', (el) => el.hidden))) {
      const listen = page.waitForResponse((r) => r.url().includes('monitor=guide') && r.ok());
      await page.click('#hear-guide');
      await listen;
      await readyAudio();
    }
    await page.click('#stop');
    const voices = await page.$$eval('#voice option', (opts) => opts.map((o) => o.value));
    await page.select('#voice', voices[1]);
    await readyAudio();
    assert.match(await text('#sheet-note'), /shared lyric sheet.*Backing vocals/);
    await page.click('#stop');
    await page.select('#voice', voices[0]);
    await readyAudio();
    await page.click('#stop');
    await page.click('#lyric-review summary');
    await input('#moods', 'hopeful, playful');
    await input('#themes', 'home, leaving');
    const section = await page.$eval('.result.selected', (e) => e.dataset.section);
    await Promise.all([
      page.waitForResponse((r) => r.url().endsWith('api/matches') && r.ok()),
      page.click('#save-tags'),
    ]);
    const annotated = await (await fetch(base + 'api/songs/' + song + '?arrangement=2')).json();
    assert.deepEqual(annotated.sections.find((s) => s.id === section).review, {
      mood: ['hopeful', 'playful'],
      themes: ['home', 'leaving'],
    });
    assert.equal(
      (await page.$$('.block')).length,
      0,
      'tag review refreshes suggestions but preserves the blank draft',
    );
    await Promise.all([
      page.waitForResponse((r) => r.url().endsWith('api/matches') && r.ok()),
      page.click('#reset-tags'),
    ]);
    assert.equal(
      (await (await fetch(base + 'api/songs/' + song + '?arrangement=2')).json()).sections.find(
        (s) => s.id === section,
      ).review,
      undefined,
    );
    assert.equal(
      await page.$eval('#fit-hint', (el) => el.hidden),
      true,
      'an exact tempo and grid match needs no advisory',
    );
    await page.select('#mode', 'hold');
    await page.select('#rate', '2');
    // A longer measured bar makes nominal double speed 1.86× over this phrase.
    assert.match(await text('#fit-hint'), /1\.86×/);
    await page.click('#add');
    await input('#end', 2);
    assert.match(await text('#fit-hint'), /trimmed at bar 3/);
    await input('#end', 8);
    assert.doesNotMatch(await text('#fit-hint'), /trimmed/);
    const meter = await page.evaluate(async () => {
      const { fitHints } = await import('./grid.js');
      const lead = { bars: [0, 2, 4], observedBeatsByBar: { 0: 4 }, seconds: 4 };
      return fitHints(
        lead,
        { ...lead, observedBeatsByBar: { 0: 3 } },
        { start: 0, end: 2, startBar: 0 },
        0,
        1,
        1,
        0,
      ).join(' ');
    });
    assert.match(meter, /3 detected beats.*4 detected beats.*tracker/i);
    assert.equal(await value('#start'), '2');
    assert.equal(await value('#end'), '8');
    await input('#jump', 4);
    await pick('First');
    await page.click('#add');
    assert.equal((await page.$$('.block')).length, 2);
    const handle = await page.$('.rail.m2 .block.active .edge');
    await handle.scrollIntoView();
    const rect = await handle.boundingBox();
    const width = await page.$eval(
      '.ticks',
      (el) => el.getBoundingClientRect().width / el.querySelectorAll('button').length,
    );
    await page.mouse.move(rect.x + rect.width / 2, rect.y + rect.height / 2);
    await page.mouse.down();
    await page.mouse.move(rect.x + rect.width / 2 + width, rect.y + rect.height / 2, { steps: 6 });
    await page.mouse.up();
    assert.equal(await value('#start'), '5', 'dragged a shared boundary one original recording bar');
    await input('#glide', 145);
    await page.click('#timing > summary');
    await page.select('#delay', '.5');
    await input('#decay', 37);
    await input('#reset', 7);
    await page.click('#song-voices > summary');
    await page.select('#song-voice-global', 'hide-and-seek');
    await page.select('#song-voice-mic', 'voice-of-energy');
    await page.click('#song-voice-global-on');
    assert.match(await text('#song-voice-effective'), /Song override.*Hide and Seek/);
    await page.click('#song-voice-fold-defaults');
    assert.match(await text('#song-voice-effective'), /Copied to 0 parts/);
    await page.click('#song-voice-global-on');
    assert.match(await text('#song-voice-effective'), /The Voice of Energy/);
    await page.select('#song-voice-mic', '');
    await page.select('#song-voice-part', 'desk-clear');
    await page.click('#song-voice-fold-defaults');
    assert.match(await text('#song-voice-effective'), /Copied to 1 part/);
    assert.equal(await value('#song-voice-part'), 'desk-clear', 'preserve explicitly selected default');
    await page.click('#song-voice-global-on');
    await input('#name', 'Browser arrangement');
    await page.click('#final');
    await page.click('#save');
    await page.waitForFunction(() =>
      document.querySelector('#save-status').textContent.startsWith('Saved Browser arrangement'),
    );
    const id = await value('#version'),
      saved = await (await fetch(base + 'api/versions/' + encodeURIComponent(id))).json();
    const lane = saved.parts.sort((a, b) => a.startBar - b.startBar);
    assert.deepEqual(
      lane.map((p) => [p.mic, p.startBar, p.endBar]),
      [
        [2, 2, 5],
        [2, 5, 9],
      ],
    );
    assert.deepEqual(lane.map(p => p.voicePreset), ['hide-and-seek', 'desk-clear']);
    assert.equal(saved.globalVoiceOn, true);
    assert.equal(lane[0].rate, 2);
    assert.equal(lane[0].mode, 'hold');
    assert.equal(lane[1].delay.beats, 0.5);
    assert.equal(lane[1].delay.decay, 0.37);
    assert.equal(lane[1].delay.resetBar, 7);
    assert.equal(saved.glideByBar['2']['5'], 145);
    assert.equal(saved.final, true);
    const direct = await fetch(base + 'api/lyrics', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ draft: saved }),
    });
    assert.ok((await direct.json()).words.some((w) => w.mic === 2 && w.text === 'First'));
    await page.select('#range', '1');
    await page.select('#solo', '2');
    await page.click('#play');
    await readyAudio();
    assert.equal(await page.$eval('#audio', (a) => a.loop), true);
    await page.click('#stop');
    await page.click('#blank');
    assert.equal((await page.$$('.block')).length, 0);
    await page.select('#version', id);
    await page.waitForFunction(() => document.querySelectorAll('.block').length === 2);
    await input('#jump', 5);
    await page.select('#mic', '2');
    assert.equal(await value('#glide'), '145');
    assert.match(await text('#song-voice-effective'), /Song override.*Hide and Seek/);
    await page.click('#song-voice-global-on');
    assert.match(await text('#song-voice-effective'), /Mic 2 · Desk default/);
    await page.select('#song-voice-global', 'fragments-of-time');
    await page.click('#song-voice-fold-all');
    assert.match(await text('#song-voice-effective'), /Copied to 2 parts/);
    assert.equal(await value('#song-voice-part'), 'fragments-of-time');
    assert.equal(await page.$eval('#song-voice-global-on', el => el.checked), false);
    await page.click('#song-voices > summary');
    await page.select('#source-filter', 'all');
    await input('#lyrics-search', 'firework Come', 'input');
    await page.waitForFunction(
      () =>
        document.querySelectorAll('.result').length === 1 &&
        document.querySelector('.result').textContent.includes('Come'),
    );
    async function setStar(value) {
      const pressed = await page.$eval('#favorite', (el) => el.getAttribute('aria-pressed'));
      if (pressed !== String(value)) await page.click('#favorite');
      await page.waitForFunction(
        (v) => document.querySelector('#favorite').getAttribute('aria-pressed') === String(v),
        {},
        value,
      );
    }
    await setStar(false);
    await page.select('#source-filter', 'favorites');
    await input('#lyrics-search', '', 'input');
    await page.waitForFunction(() =>
      document.querySelector('#sections').textContent.includes('Star a lead recording'),
    );
    await setStar(true);
    await page.waitForFunction(
      (id) =>
        document.querySelectorAll('.result').length === 2 &&
        [...document.querySelectorAll('.result')].every((el) => el.dataset.song === id),
      {},
      song,
    );
    await input('#lyrics-search', 'come', 'input');
    await page.waitForFunction(
      () =>
        document.querySelectorAll('.result').length === 1 &&
        document.querySelector('.result').textContent.includes('Come'),
    );
    await setStar(false);
    await page.waitForFunction(() => !document.querySelector('.result'));

    await page.setViewport({ width: 390, height: 844, isMobile: true, deviceScaleFactor: 1 });
    await page.waitForFunction(() => document.querySelector('#match')?.options.length >= 4);
    assert.ok(
      await page.evaluate(() => document.documentElement.scrollWidth <= 391),
      'phone layout fits viewport',
    );
    await page.click('#blank');
    await input('#name', 'Empty version');
    await page.click('#save');
    await page.waitForFunction(() =>
      document.querySelector('#save-status').textContent.startsWith('Saved Empty version'),
    );
    // Let a real save reach SQLite, then delay its response while the operator keeps editing.
    await page.evaluate(() => {
      const original = window.fetch.bind(window);
      window.fetch = async (...args) => {
        const response = await original(...args);
        if (String(args[0]) === window.delayRoute) {
          window.delayRoute = null;
          await new Promise((resolve) => {
            window.releaseResponse = resolve;
          });
        }
        return response;
      };
      window.delayRoute = 'api/versions';
    });
    await input('#name', 'Save while editing');
    await page.click('#save');
    await page.waitForFunction(() => typeof window.releaseResponse === 'function');
    await input('#glide', 270);
    await page.evaluate(() => {
      window.releaseResponse();
      delete window.releaseResponse;
    });
    await page.waitForFunction(() =>
      document.querySelector('#save-status').textContent.includes('Subsequent edits'),
    );
    assert.equal(await value('#glide'), '270');
    // A rendered mix may arrive after a control was changed. It must never start playing.
    await page.evaluate(() => {
      window.delayRoute = 'api/preview';
    });
    await page.click('#play');
    await page.waitForFunction(() => typeof window.releaseResponse === 'function');
    await input('#glide', 290);
    await page.evaluate(() => {
      window.releaseResponse();
      delete window.releaseResponse;
    });
    await page.waitForFunction(
      () => document.querySelector('#audio').hidden && document.querySelector('#stop').disabled,
    );
    await page.click('#blank');
    await input('#jump', 4);
    await page.select('#mic', '3');
    await pick('Come');
    await page.click('#add');
    await page.click('#returns > summary');
    const target = '#return-list input[value="6"]';
    assert.ok(await page.$(target), 'second bar of the repeated Keys pattern corresponds to bar 6');
    await page.click(target);
    await page.click('#apply-returns');
    await page.waitForFunction(() => document.querySelectorAll('.rail.m3 .block').length === 2);
    await input('#jump', 6);
    assert.equal(await value('#start'), '6');
    assert.equal(await value('#end'), '8');
    await input('#jump', 4);
    assert.equal(await value('#start'), '4');
    assert.equal(await value('#end'), '5');
    // Find an external sung line while keeping the lead and an unsaved manual option.
    await input('#name', 'My unsaved mic edits', 'input');
    await page.click('#rhythm-picker > summary');
    await page.evaluate(() => {
      const original = window.fetch.bind(window);
      window.fetch = async (path, ...args) => {
        if (path === 'api/rhythm-candidates' && !window.triedRhythm) {
          window.triedRhythm = true;
          return new Response(JSON.stringify({ error: 'Temporarily unavailable' }), { status: 503 });
        }
        return original(path, ...args);
      };
    });
    await page.click('#rhythm-find');
    await page.waitForFunction(
      () => document.querySelector('#rhythm-status').textContent === 'Temporarily unavailable',
    );
    assert.equal(await value('#name'), 'My unsaved mic edits');
    await page.click('#rhythm-find');
    await page.waitForSelector('#rhythm-song option[value="rhythm-donor"]');
    const keys = await page.$eval(
      '#rhythm-instrument',
      (s) => [...s.options].find((o) => o.text === 'Keys').value,
    );
    const reranked = page.waitForResponse(
      (r) =>
        r.url().endsWith('api/rhythm-candidates') &&
        JSON.parse(r.request().postData()).instrument === keys &&
        r.ok(),
    );
    await page.select('#rhythm-instrument', keys);
    await reranked;
    await page.waitForSelector('#rhythm-song option[value="rhythm-donor"]');
    await page.select('#rhythm-scope', 'local');
    assert.ok(
      await page.$eval('#rhythm-options', (e) => e.hidden),
      'changing the search passage clears its stale scores',
    );
    await input('#jump', 3);
    assert.match(await text('#rhythm-bars'), /Lead bars 3–6/);
    async function findLocal(first, end) {
      const request = page.waitForResponse((r) => {
        if (!r.url().endsWith('api/rhythm-candidates')) return false;
        const data = JSON.parse(r.request().postData());
        return data.firstBar === first && data.endBar === end && data.instrument === keys && r.ok();
      });
      await page.click('#rhythm-find');
      await request;
      await page.waitForSelector('#rhythm-song option[value="rhythm-donor"]');
    }
    await findLocal(3, 7);
    await input('#jump', 4);
    assert.ok(
      await page.$eval('#rhythm-options', (e) => e.hidden),
      'selecting a different reference bar clears its candidates',
    );
    await findLocal(4, 8);
    await input('#rhythm-search', 'not in this library', 'input');
    assert.equal(await page.$eval('#rhythm-apply', (el) => el.disabled), true);
    await input('#rhythm-search', 'Fixture vocalist', 'input');
    await page.select('#rhythm-song', 'rhythm-donor');
    assert.match(await text('#rhythm-fit'), /% matched section fit.*× vocal speed/);
    await page.evaluate(() => {
      window.delayRoute = 'api/rhythm-draft';
    });
    const loopRequest = page.waitForResponse((r) => {
      if (!r.url().endsWith('api/rhythm-draft')) return false;
      const data = JSON.parse(r.request().postData());
      return (
        data.firstBar === 4 &&
        data.endBar === 8 &&
        data.instrument === keys &&
        data.sequence === 'loop' &&
        r.ok()
      );
    });
    await page.click('#rhythm-apply');
    await loopRequest;
    await page.waitForFunction(() => typeof window.releaseResponse === 'function');
    await input('#name', 'Still editing mic 3', 'input');
    await page.evaluate(() => {
      window.releaseResponse();
      delete window.releaseResponse;
    });
    await page.waitForFunction(() =>
      document.querySelector('#rhythm-status').textContent.includes('Ready in Auto match'),
    );
    assert.equal(await value('#name'), 'Still editing mic 3');
    const loopOption = await page.$eval('#match', (el) => el.options[el.options.length - 1].value);
    await page.select('#match', loopOption);
    await page.waitForFunction(() => document.querySelector('#name').value !== 'Still editing mic 3');
    assert.equal(await text('#title'), 'Firework fixture');
    assert.equal(await value('#version'), '', 'choosing a cross-song option does not save a version');
    await input('#name', 'One external vocal source', 'input');
    await page.click('#save');
    await page.waitForFunction(() =>
      document.querySelector('#save-status').textContent.startsWith('Saved One external'),
    );
    const externalId = await value('#version'),
      savedCross = await (await fetch(base + 'api/versions/' + externalId)).json();
    assert.ok(savedCross.parts.length > 0 && savedCross.parts.every((p) => p.sourceSong === 'rhythm-donor'));
    assert.equal(savedCross.song, song);
    const audible = savedCross.parts[0];
    await input('#jump', audible.startBar);
    await page.select('#mic', String(audible.mic));
    assert.match(await text('#source-name'), /Pulse calls/);
    assert.ok(await page.$('#source-filter option[value="donor:rhythm-donor"]'));
    await page.select('#range', '1');
    await page.select('#solo', '');
    await page.click('#play');
    await readyAudio();
    await page.click('#stop');
    const manualOption = await page.$eval(
      '#match',
      (s) => [...s.options].find((o) => o.text.includes('Still editing mic 3')).value,
    );
    await page.select('#match', manualOption);
    assert.equal(await value('#name'), 'Still editing mic 3');
    assert.equal((await page.$$('.rail.m3 .block')).length, 2);
    await input('#jump', 4);
    await findLocal(4, 8);
    await page.select('#rhythm-song', 'rhythm-donor');
    await page.select('#rhythm-sequence', 'ordered');
    const ordered = page.waitForResponse(
      (r) =>
        r.url().endsWith('api/rhythm-draft') &&
        JSON.parse(r.request().postData()).sequence === 'ordered' &&
        JSON.parse(r.request().postData()).instrument === keys &&
        r.ok(),
    );
    await page.click('#rhythm-apply');
    await ordered;
    await page.waitForFunction(() =>
      document.querySelector('#rhythm-status').textContent.includes('Using vocals from'),
    );
    await page.click('#blank');
    await page.select('#version', externalId);
    await page.waitForFunction(() => document.querySelector('#name').value === 'One external vocal source');
    await input('#jump', audible.startBar);
    await page.select('#mic', String(audible.mic));
    assert.match(await text('#source-name'), /Pulse calls/);
    const funPage = await browser.newPage();
    funPage.on('pageerror', (e) => errors.push(e.message));
    await funPage.setViewport({ width: 390, height: 844, isMobile: true });
    const funLink = await page.$eval('a.fun-view', (a) => a.href);
    await funPage.goto(funLink);
    const other = '#ranked tr[data-song="other"] select';
    await funPage.waitForSelector(other);
    await funPage.select(other, '5');
    await funPage.waitForFunction(
      () =>
        document.querySelector('#ranked tr').dataset.song === 'other' &&
        document.querySelector('#feedback').textContent.startsWith('Saved 5'),
    );
    await funPage.reload();
    await funPage.waitForSelector(other);
    assert.equal(await funPage.$eval(other, (e) => e.value), '5');
    await funPage.select('#sort', 'title');
    assert.equal(await funPage.$eval('#ranked tr', (e) => e.dataset.song), song);
    await funPage.type('#find', 'another artist');
    assert.equal(await funPage.$$eval('#ranked tr', (es) => es.length), 1);
    assert.equal(await funPage.$eval('#ranked a', (e) => new URL(e.href).searchParams.get('song')), 'other');
    assert.ok(await funPage.evaluate(() => document.documentElement.scrollWidth <= 390));
    await funPage.select(other, '');
    await funPage.waitForFunction(() =>
      document.querySelector('#feedback').textContent.includes('automatic score'),
    );
    await funPage.click('#ranked a');
    await funPage.waitForFunction(() => document.querySelector('#title')?.textContent === 'Second song');
    await funPage.close();
    assert.deepEqual(errors, []);
    console.log('Song builder browser tests passed.');
  } catch (err) {
    const out = process.env.BUILDER_TEST_EVIDENCE || 'build/evidence/song-builder';
    fs.mkdirSync(out, { recursive: true });
    await page.screenshot({ path: path.join(out, 'editor-failure.png'), fullPage: true });
    fs.writeFileSync(
      path.join(out, 'editor-failure.txt'),
      JSON.stringify({ errors, status: await text('#status'), body: await text('main') }, null, 2),
    );
    throw err;
  } finally {
    await browser.close();
  }
}
run().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
