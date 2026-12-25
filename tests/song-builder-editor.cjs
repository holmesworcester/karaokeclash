const { strict: assert } = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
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
  async function openSave() {
    if (!(await page.$eval('#save-version', (e) => e.matches(':popover-open'))))
      await page.click('#open-save');
  }
  async function readyAudio() {
    await page.waitForFunction(() => {
      const a = document.querySelector('#audio');
      return !a.hidden && a.readyState >= 2 && a.currentTime > 0;
    });
  }
  async function pick(term) {
    await input('#lyrics-search', 'firework ' + term, 'input');
    await page.waitForFunction(
      (term) =>
        document.querySelectorAll('.result').length === 1 &&
        document.querySelector('.result').textContent.includes(term),
      {},
      term,
    );
    await page.click('.result');
    await readyAudio();
  }
  try {
    await page.goto(base + '?song=' + encodeURIComponent(song) + '&arrangement=2&bar=2');
    await page.waitForSelector('#match-chants option[value="donor:rhythm-donor"]');
    await page.waitForFunction(() => document.querySelector('#name').value === 'Pulse calls · Matched phrases');
    assert.equal(await page.$eval('#prefer-chants', (el) => el.checked), true);
    await page.click('#play');
    await readyAudio();
    await page.click('#stop');
    await page.click('#preferences > summary');
    await page.click('#prefer-chants');
    await page.waitForSelector('#match-sources option[value="donor:rhythm-donor"]');
    assert.equal(await value('#name'), 'Pulse calls · Matched phrases', 'changing the preference keeps the open take');
    await page.goto(base + '?song=' + encodeURIComponent(song) + '&arrangement=2&bar=2');
    await page.waitForFunction(() => document.querySelector('#name').value === 'Same song 1');
    assert.equal(await page.$eval('#prefer-chants', (el) => el.checked), false);
    await page.waitForSelector('#match optgroup[label="This song"] option[value="1"]');
    assert.equal(await value('#jump'), '2', 'retains pickup bar numbering from MIDI Zone');
    assert.ok(await page.$('.block'), 'first attempt arranges the full song');
    assert.equal(await value('#range'), 'whole');
    assert.equal(await page.$eval('#loop', (el) => el.checked), false);
    assert.equal(
      await page.$$eval('#karaoke [data-mic]', (panels) => panels.map((p) => p.dataset.mic).join(',')),
      '1,2,3,0',
    );
    await page.waitForSelector('#karaoke :is([data-mic="1"],[data-mic="2"],[data-mic="3"]) .sung-word');
    assert.match(await text('#karaoke [data-mic="0"] .audience-source'), /Firework/);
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
    await page.waitForFunction(() => !document.querySelector('#phrase-lyrics').hidden);
    assert.match(await text('#phrase-lyrics'), /Come|back/);
    assert.equal(await text('#karaoke [data-mic="2"] .audience-rest'), 'No vocal assigned');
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
    assert.equal(await page.$('#lyric-review, #moods, #themes'), null, 'picking a vocal opens no lyric tag controls');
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
    await page.select('#song-voice-lead', 'fragments-of-time');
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
    await openSave();
    await page.click('#final');
    await page.click('#desk-controls summary');
    await page.waitForSelector('#desk-target option');
    assert.equal(await value('#lead-vocal-mode'), 'autoharmony');
    assert.equal(await value('#lead-vocal-engine'), '');
    await page.select('#lead-vocal-engine', 'rubberband');
    await page.select('#lead-vocal-mode', 'off');
    assert.equal(await page.$eval('#lead-vocal-engine', el => el.disabled), true);
    await page.select('#desk-target', 'dj.eq.low');
    await page.click('#desk-add');
    await page.select('#desk-knobs select', 'note');
    await page.$eval('#desk-knobs input', n => {n.value = 42; n.dispatchEvent(new Event('change'));});
    await page.click('#desk-controls summary');
    await openSave();
    await page.click('#save');
    await page.waitForFunction(() =>
      document.querySelector('#save-status').textContent.startsWith('Saved Browser arrangement'),
    );
    const id = await value('#version'),
      saved = await (await fetch(base + 'api/versions/' + encodeURIComponent(id))).json();
    assert.equal(saved.vocalMode, 'off');
    assert.equal(saved.vocalEngine, 'rubberband');
    assert.deepEqual(saved.performanceControls, [{id:'dj.eq.low',value:42,
      mapping:{source:['*',1,'note',0],mode:'toggle',min:0,max:1}}]);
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
    assert.equal(saved.micVoices[4], 'fragments-of-time');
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
    await page.click('#loop');
    await page.select('#range', '1');
    await page.click('#playback-mixer summary');
    await page.click('#play');
    await readyAudio();
    await page.$eval('#audio', audio => {
      window.mixInterruptions = [];
      for (const event of ['pause', 'emptied'])
        audio.addEventListener(event, () => window.mixInterruptions.push(event), { once: true });
    });
    // Meter the Web Audio outputs while keeping the real browser routing intact.
    await page.evaluate(() => {
      const connect = AudioNode.prototype.connect;
      window.mixMeters = [];
      AudioNode.prototype.connect = function(destination, ...args) {
        if (this instanceof GainNode && destination instanceof AudioDestinationNode) {
          const meter = this.context.createAnalyser();
          connect.call(this, meter);
          window.mixMeters.push(meter);
        }
        return connect.call(this, destination, ...args);
      };
    });
    await page.click('#mix-tracks [aria-label="Solo Keys"]');
    await page.waitForFunction(() => {
      const levels = window.mixMeters.map(meter => {
        const data = new Float32Array(meter.fftSize);
        meter.getFloatTimeDomainData(data);
        return data.some(sample => Math.abs(sample) > .0001);
      });
      return levels[0] && levels[1] === false;
    });
    await page.click('#mix-tracks [aria-label="Solo Keys"]');
    const isolatedMic = page.waitForResponse(response =>
      response.url().endsWith('/api/preview') && JSON.parse(response.request().postData()).solo === 2);
    await page.click('#mix-tracks [aria-label="Solo Mic 2"]');
    assert.equal((await isolatedMic).status(), 200);
    await page.waitForFunction(() => !document.querySelector('#mix-status').textContent);
    await page.click('#mix-tracks [aria-label="On Mic 2"]');
    await page.click('#mix-tracks [aria-label="Solo Mic 2"]');
    assert.equal(await page.$eval('#mix-tracks [aria-label="On Mic 2"]', b => b.getAttribute('aria-pressed')), 'false');
    assert.deepEqual(await page.evaluate(() => window.mixInterruptions), []);
    assert.equal(await page.$eval('#audio', a => a.paused), false);
    assert.equal(await page.$eval('#audio', (a) => a.loop), true);
    await page.click('#stop');
    await page.click('#blank');
    assert.equal((await page.$$('.block')).length, 0);
    assert.equal(new URL(page.url()).searchParams.get('version'), null);
    assert.equal(new URL(page.url()).searchParams.get('blank'), '1');
    await page.reload();
    await page.waitForSelector('#match optgroup[label="This song"] option[value="1"]');
    assert.equal((await page.$$('.block')).length, 0, 'blank page survives reload when versions exist');
    await page.select('#version', id);
    await page.waitForFunction(() => document.querySelectorAll('.block').length === 2);
    assert.equal(await value('#lead-vocal-mode'), 'off');
    assert.equal(await value('#lead-vocal-engine'), 'rubberband');
    await input('#jump', 5);
    await page.select('#mic', '2');
    assert.equal(await value('#glide'), '145');
    assert.match(await text('#song-voice-effective'), /Song override.*Hide and Seek/);
    await page.click('#song-voices > summary');
    assert.equal(await value('#song-voice-lead'), 'fragments-of-time');
    await page.click('#song-voice-global-on');
    assert.match(await text('#song-voice-effective'), /Mic 2 · Desk default/);
    await page.select('#song-voice-global', 'fragments-of-time');
    await page.click('#song-voice-fold-all');
    assert.match(await text('#song-voice-effective'), /Copied to 2 parts/);
    assert.equal(await value('#song-voice-part'), 'fragments-of-time');
    assert.equal(await page.$eval('#song-voice-global-on', el => el.checked), false);
    await page.click('#song-voices > summary');
    assert.equal(await page.$('#source-filter'), null);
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
    await input('#lyrics-search', '', 'input');
    await page.waitForSelector('.result[data-song="rhythm-donor"]');
    await setStar(true);
    await page.waitForSelector('.result[data-song="rhythm-donor"]');
    await setStar(false);
    await input('#lyrics-search', 'no such lyric in this fixture', 'input');
    await page.waitForFunction(
      () => document.querySelector('#sections').textContent === 'No matching vocal sections.',
    );

    await page.setViewport({ width: 390, height: 844, isMobile: true, deviceScaleFactor: 1 });
    await page.waitForSelector('#match optgroup[label="This song"] option[value="1"]');
    assert.ok(
      await page.evaluate(() => document.documentElement.scrollWidth <= 391),
      'phone layout fits viewport',
    );
    await page.click('#blank');
    await input('#name', 'Empty version');
    await openSave();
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
    await openSave();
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
    assert.match(await text('#rhythm-fit'), /% matched section fit.*× original pace/);
    assert.equal(
      await value('#rhythm-sequence'),
      'matched',
      'new donors default to phrase-by-phrase matching',
    );
    await page.select('#rhythm-sequence', 'loop');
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
    await openSave();
    await page.click('#save');
    await page.waitForFunction(() =>
      document.querySelector('#save-status').textContent.startsWith('Saved One external'),
    );
    const externalId = await value('#version'),
      savedCross = await (await fetch(base + 'api/versions/' + externalId)).json();
    assert.ok(savedCross.parts.length > 0 && savedCross.parts.every((p) => p.sourceSong === 'rhythm-donor'));
    assert.equal(savedCross.song, song);
    const exact = new URL(page.url());
    assert.equal(exact.searchParams.get('version'), externalId);
    assert.equal(exact.searchParams.get('song'), song);
    const sheet = await (await fetch(base + 'api/versions/' + externalId + '/lyrics')).json();
    const changedLane = sheet.words.find((w) => w.end > w.start + 0.1);
    assert.ok(changedLane);
    const seek = (changedLane.start + changedLane.end) / 2;
    await input('#seek', seek, 'input');
    await page.waitForFunction(
      ({ w, t }) => {
        const words = [...document.querySelectorAll('#karaoke [data-mic="' + w.mic + '"] .current')];
        return words.some(
          (el) => el.textContent === w.text && Number(el.dataset.start) <= t && t < Number(el.dataset.end),
        );
      },
      {},
      { w: changedLane, t: seek },
    );
    assert.match(await text('#karaoke [data-mic="' + changedLane.mic + '"] .audience-source'), /Pulse calls/);
    const audible = savedCross.parts[0];
    await input('#jump', audible.startBar);
    await page.select('#mic', String(audible.mic));
    assert.match(await text('#source-name'), /Pulse calls/);
    await input('#lyrics-search', 'firework Come', 'input');
    await page.waitForSelector('.result[data-song="' + song + '"]');
    await page.select('#range', '1');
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
    await findLocal(4, 8);
    await page.select('#rhythm-song', 'rhythm-donor');
    await page.select('#rhythm-sequence', 'matched');
    const matchedRequest = page.waitForResponse(
      (r) =>
        r.url().endsWith('api/rhythm-draft') &&
        JSON.parse(r.request().postData()).sequence === 'matched' &&
        r.ok(),
    );
    await page.click('#rhythm-apply');
    const matched = await (await matchedRequest).json();
    assert.ok(matched.parts.length && matched.parts.every((part) => part.sourceSong === 'rhythm-donor'));
    await page.waitForFunction((name) => document.querySelector('#name').value === name, {}, matched.name);
    assert.ok(await page.$('.block'));
    await page.click('#blank');
    await page.select('#version', externalId);
    await page.waitForFunction(() => document.querySelector('#name').value === 'One external vocal source');
    await input('#jump', audible.startBar);
    await page.select('#mic', String(audible.mic));
    assert.match(await text('#source-name'), /Pulse calls/);
    await page.evaluate(async () => {
      await fetch('api/fun-rating', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ song: 'other', rating: 5 }),
      });
    });
    assert.equal(await page.$('#song-search'), null, 'song detail only contains vocal-source searches');
    await Promise.all([page.waitForNavigation(), page.click('#back-songs')]);
    const links = '#song-list a[data-song]';
    await page.waitForSelector(links);
    assert.equal(await page.$('#workspace'), null, 'library and editor are separate views');
    await page.select('#song-order', 'fun');
    await page.waitForFunction(() => document.querySelector('#song-list a')?.dataset.song === 'other');
    assert.match(await text('#song-list li:first-child'), /5\/5/);
    await page.select('#song-order', 'title');
    await page.waitForFunction(
      () => document.querySelector('#song-list a')?.dataset.song === 'firework-test',
    );
    await input('#song-search', 'Fixture vocalist', 'input');
    assert.equal((await page.$$(links)).length, 1);
    const destination = await page.$eval(links, (link) => link.href);
    assert.equal(new URL(destination).searchParams.get('song'), 'rhythm-donor');
    await Promise.all([page.waitForNavigation(), page.click(links)]);
    await page.waitForFunction(() => document.querySelector('#title')?.textContent === 'Pulse calls');
    await page.goBack();
    await page.waitForSelector(links);
    assert.equal(await value('#song-search'), 'Fixture vocalist');
    assert.equal((await page.$$(links)).length, 1);
    await page.goForward();
    await page.waitForFunction(() => document.querySelector('#title')?.textContent === 'Pulse calls');
    await Promise.all([page.waitForNavigation(), page.click('#back-songs')]);
    await page.waitForSelector(links);
    assert.equal(await value('#song-search'), 'Fixture vocalist');
    // A final take, an explicit non-final take and a blank URL remain distinct after reload.
    await page.goto(base + '?song=' + song);
    await page.waitForFunction((id) => document.querySelector('#version').value === id, {}, id);
    assert.equal(await value('#seek'), '0');
    assert.equal(await value('#range'), 'whole');
    await page.goto(exact.href);
    await page.waitForFunction((id) => document.querySelector('#version').value === id, {}, externalId);
    await page.waitForSelector('#karaoke [data-mic="1"] .sung-word');
    const mobile = await page.$$eval('#karaoke [data-mic]', (panels) =>
      panels.map((p) => {
        const { x, y, width } = p.getBoundingClientRect();
        return { x, y, width };
      }),
    );
    assert.equal(mobile[0].y, mobile[1].y);
    assert.equal(mobile[2].y, mobile[3].y);
    assert.ok(mobile[2].y > mobile[0].y && mobile[0].width > 130);
    await page.click('#play');
    await readyAudio();
    assert.ok(
      await page.$eval(
        '#audio',
        (a, id) => a.currentSrc.endsWith('/versions/' + id + '/mix.mp3'),
        externalId,
      ),
    );
    assert.ok(await page.$eval('#audio', (a) => a.currentTime < 1.5));
    await page.$eval(
      '#audio',
      (a, t) => {
        a.pause();
        a.currentTime = t;
      },
      seek,
    );
    await page.waitForFunction(
      (w) =>
        [...document.querySelectorAll('#karaoke [data-mic="' + w.mic + '"] .current')].some(
          (el) => el.textContent === w.text,
        ),
      {},
      changedLane,
    );
    await page.select('#version', id);
    await page.waitForFunction(
      (id) =>
        document.querySelector('#version').value === id &&
        new URL(location.href).searchParams.get('version') === id &&
        document.querySelector('#audio').hidden,
      {},
      id,
    );
    assert.ok(
      Math.abs(Number(await value('#seek')) - seek) < 0.05,
      'switching versions keeps the position on the lead clock',
    );
    // An operator can change their mind while the first pin's grid is loading.
    await page.evaluate((id) => {
      const previous = window.fetch.bind(window);
      window.fetch = async (...args) => {
        const result = await previous(...args);
        if (
          String(args[0]).startsWith('api/songs/') &&
          String(args[0]).includes('version=' + id) &&
          !window.releaseGrid
        ) {
          await new Promise((resolve) => {
            window.releaseGrid = resolve;
          });
        }
        return result;
      };
    }, externalId);
    await page.select('#version', externalId);
    await page.waitForFunction(() => typeof window.releaseGrid === 'function');
    assert.ok(await page.$eval('#version', (el) => el.offsetWidth > 0 && !el.disabled));
    await page.select('#version', id);
    await page.waitForFunction(
      (id) =>
        new URL(location.href).searchParams.get('version') === id &&
        !document.querySelector('#workspace').hasAttribute('aria-busy'),
      {},
      id,
    );
    await page.evaluate(() => window.releaseGrid());
    await page.waitForFunction((id) => document.querySelector('#version').value === id, {}, id);
    // The player ranks vocal sources automatically while keeping saved performances playable.
    await page.evaluate(() => localStorage.setItem('builder/prefer-chants', 'true'));
    const rankedOption = '#match-chants option[value="donor:rhythm-donor"]';
    const savedRows = async () => (await fetch(base + 'api/versions?song=' + song)).json();
    const readTake = async (key) => (await fetch(base + 'api/versions/' + key)).json();
    const originals = await Promise.all([readTake(id), readTake(externalId)]);
    const beforeMatches = await savedRows();
    const builds = [], chantRequests = [];
    const trackBuild = (r) => {
      if (r.url().endsWith('/api/chant-match')) chantRequests.push(r.url());
      if (r.url().endsWith('/api/rhythm-draft')) builds.push(JSON.parse(r.postData()));
    };
    page.on('request', trackBuild);
    await page.goto(exact.href);
    await page.waitForFunction((id) => document.querySelector('#version').value === id, {}, externalId);
    await page.waitForSelector(rankedOption);
    assert.ok(await page.$eval('#match', (el) => el.offsetWidth > 0 && !!el.closest('.performance')));
    assert.ok(!(await page.$eval('#rhythm-picker', (el) => el.open)));
    assert.deepEqual(
      builds,
      [],
      'opening a saved performance lists donor titles without arranging any donor',
    );
    assert.match(await text(rankedOption), /Pulse calls/);
    await page.goto(base + '?song=' + song + '&arrangement=2&blank=1');
    await page.waitForSelector(rankedOption);
    assert.equal((await page.$$('.block')).length, 0);
    assert.deepEqual(builds, [], 'loading ranked donor titles preserves a blank start');
    assert.deepEqual(chantRequests, [], 'saved performances and blank starts skip the automatic chant');
    assert.equal(await page.$('#match-filter'), null);
    assert.match(await text(rankedOption), /Fixture vocalist/);
    const draftResponse = page.waitForResponse((r) => r.url().endsWith('/api/rhythm-draft') && r.ok());
    await page.select('#match', 'donor:rhythm-donor');
    const proposed = await (await draftResponse).json();
    assert.equal(builds.length, 1);
    assert.equal(builds[0].song, song);
    assert.equal(builds[0].donor, 'rhythm-donor');
    assert.equal(builds[0].sequence, 'matched');
    assert.equal(builds[0].instrument, undefined);
    assert.equal(builds[0].firstBar, undefined);
    assert.equal(builds[0].endBar, undefined);
    await page.waitForFunction((name) => document.querySelector('#name').value === name, {}, proposed.name);
    const grid = await (await fetch(base + 'api/songs/' + song + '?arrangement=2')).json();
    assert.equal(proposed.song, song);
    assert.equal(builds[0].mic, 1);
    assert.ok(proposed.parts.length);
    assert.ok(proposed.parts.every((p) => p.mic === 1 && p.sourceSong === 'rhythm-donor' && p.instruments.length));
    assert.ok(await page.$('.rail.m1 .block'));
    assert.equal(await page.$('.rail.m2 .block'), null);
    assert.equal(await page.$('.rail.m3 .block'), null);
    assert.equal(await value('#version'), '');
    assert.equal(new URL(page.url()).searchParams.get('version'), null);
    assert.equal(await value('#range'), 'whole');
    const rendered = page.waitForResponse((r) => r.url().endsWith('/api/preview') && r.ok());
    await page.click('#play');
    const mix = await rendered;
    const submitted = JSON.parse(mix.request().postData());
    assert.deepEqual(submitted.draft.parts, proposed.parts);
    assert.equal(submitted.first, 0);
    assert.equal(submitted.end, grid.bars.length - 1);
    await readyAudio();
    assert.ok(
      await page.$eval('#audio', (a, seconds) => Math.abs(a.duration - seconds) < 0.01, grid.seconds),
    );
    await page.click('#stop');
    assert.deepEqual(await savedRows(), beforeMatches, 'previewing a match creates no version');
    await input('#name', 'Player suggested Pulse calls', 'input');
    await openSave();
    await page.click('#save');
    await page.waitForFunction(() =>
      document.querySelector('#save-status').textContent.startsWith('Saved Player suggested'),
    );
    const playerTake = await value('#version');
    assert.notEqual(playerTake, externalId);
    assert.deepEqual((await readTake(playerTake)).parts, proposed.parts);
    assert.equal((await savedRows()).length, beforeMatches.length + 1);
    assert.deepEqual(await Promise.all([readTake(id), readTake(externalId)]), originals);
    const micOptions = page.waitForResponse(r => r.url().endsWith('/api/rhythm-candidates') &&
      r.request().postData() && JSON.parse(r.request().postData()).mic === 2 && r.ok());
    await page.select('#match-mic', '2');
    await micOptions;
    await page.waitForSelector(rankedOption);
    const twoMics = page.waitForRequest(r => r.url().endsWith('/api/lyrics') &&
      JSON.parse(r.postData()).draft.parts.some(p => p.mic === 2));
    await page.select('#match', 'donor:rhythm-donor');
    const combined = JSON.parse((await twoMics).postData()).draft;
    assert.deepEqual(combined.parts.filter(p => p.mic === 1), proposed.parts);
    assert.ok(combined.parts.some(p => p.mic === 2));
    assert.equal(combined.parts.some(p => p.mic === 3), false);
    // A timeline selection confines the new take to the chosen bars and mic.
    const selection = await page.$eval('#original-sections .section-choice', (button) => ({
      firstBar: Number(button.dataset.start), endBar: Number(button.dataset.end),
    }));
    const scopedRank = page.waitForResponse(r => r.url().endsWith('/api/rhythm-candidates') &&
      JSON.parse(r.request().postData()).firstBar === selection.firstBar && r.ok());
    await page.$eval('#original-sections .section-choice', (button) => button.click());
    await scopedRank;
    await page.waitForSelector(rankedOption);
    const scopedRequest = page.waitForResponse(r => r.url().endsWith('/api/rhythm-draft') && r.ok());
    await page.select('#match', 'donor:rhythm-donor');
    const scoped = await (await scopedRequest).json();
    assert.equal(builds.at(-1).endBar, selection.endBar);
    assert.ok(scoped.parts.length && scoped.parts.every(p => p.mic === 2 &&
      p.startBar >= selection.firstBar && p.endBar <= selection.endBar));
    page.off('request', trackBuild);
    async function holdPlayerDonor() {
      await page.goto(base + '?song=' + song + '&arrangement=2&blank=1');
      await page.waitForSelector(rankedOption);
      await page.evaluate(() => {
        const fetchOriginal = window.fetch.bind(window);
        window.fetch = async (path, ...rest) => {
          const response = await fetchOriginal(path, ...rest);
          if (path !== 'api/rhythm-draft') return response;
          // Consume the real response first. An abort after delivery cannot retract its bytes.
          const body = await response.text();
          await new Promise((resolve) => {
            window.releaseDonor = resolve;
          });
          const delivered = new Response(body, { status: response.status, headers: response.headers });
          const parse = delivered.json.bind(delivered);
          delivered.json = async () => {
            const parsed = await parse();
            window.donorArrivedAfterAbort = !!rest[0]?.signal?.aborted;
            return parsed;
          };
          return delivered;
        };
      });
      await page.select('#match', 'donor:rhythm-donor');
      await page.waitForFunction(() => typeof window.releaseDonor === 'function');
    }
    await holdPlayerDonor();
    await input('#name', 'Leave this blank arrangement open', 'input');
    await page.evaluate(() => window.releaseDonor());
    await page.waitForFunction(
      (name) =>
        [...document.querySelectorAll('#match-working option')].some((o) => o.textContent.includes(name)),
      {},
      proposed.name,
    );
    assert.equal(await value('#name'), 'Leave this blank arrangement open');
    assert.equal((await page.$$('.block')).length, 0);
    assert.equal(await value('#version'), '');
    await holdPlayerDonor();
    await page.select('#version', id);
    await page.waitForFunction((id) => new URL(location.href).searchParams.get('version') === id, {}, id);
    await page.evaluate(() => window.releaseDonor());
    await page.waitForFunction(() => window.donorArrivedAfterAbort === true);
    assert.equal(await value('#version'), id, 'a late donor cannot replace a newer saved-version choice');
    assert.equal(await value('#name'), originals[0].name);
    for (const part of originals[0].parts) {
      await input('#jump', part.startBar); // The fixture starts at bar 0.
      await page.select('#mic', String(part.mic));
      assert.equal(Number(await value('#start')), part.startBar);
      assert.equal(Number(await value('#end')), part.endBar - 1);
      const selected = await page.$eval(
        '.rail.m' + part.mic + ' .block.active .chunk-section',
        (el) => el.textContent,
      );
      const source = await (await fetch(base + 'api/songs/' + part.sourceSong + '?version=' + id)).json();
      assert.equal(selected, source.sections.find((section) => section.id === part.section).label);
    }
    assert.equal((await savedRows()).length, beforeMatches.length + 1);
    await page.goto(base + '?song=rhythm-donor&version=' + id);
    await page.waitForFunction(() =>
      document.querySelector('#status').textContent.includes('another recording'),
    );
    assert.ok(await page.$eval('#workspace', (el) => el.hidden));
    const donorPage = base + '?song=rhythm-donor';
    async function seedTake(style, name) {
      const response = await fetch(base + 'api/versions', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          song: 'rhythm-donor',
          name,
          parts: [],
          final: false,
          example: { collection: 'Fixture collection', style, name },
        }),
      });
      assert.ok(response.ok, 'fixture example saved');
      return response.json();
    }
    const seed = await seedTake('matched', 'First rehearsal');
    const alternate = await seedTake('ordered', 'Second rehearsal');
    await page.goto(donorPage);
    await page.waitForFunction((id) => document.querySelector('#version').value === id, {}, seed.id);
    await page.goto(donorPage + '&version=' + alternate.id);
    await page.waitForFunction((id) => document.querySelector('#version').value === id, {}, alternate.id);
    await input('#name', 'My new rehearsal', 'input');
    await openSave();
    await page.click('#save');
    await page.waitForFunction(() =>
      document.querySelector('#save-status').textContent.startsWith('Saved My new rehearsal'),
    );
    const manual = await value('#version');
    assert.equal((await (await fetch(base + 'api/versions/' + manual)).json()).example, undefined);
    await page.goto(donorPage);
    await page.waitForFunction((id) => document.querySelector('#version').value === id, {}, manual);
    // A reverse proxy can mount the tool under a room-specific directory.
    const prefix = '/rooms/studio/songs/';
    const mounted = http.createServer((incoming, outgoing) => {
      if (!incoming.url.startsWith(prefix)) {
        outgoing.writeHead(404).end();
        return;
      }
      const destination = new URL(incoming.url.slice(prefix.length), base);
      const headers = { ...incoming.headers, host: destination.host };
      if (headers.origin) headers.origin = destination.origin;
      const forwarded = http.request(destination, { method: incoming.method, headers }, (response) => {
        outgoing.writeHead(response.statusCode, response.headers);
        response.pipe(outgoing);
      });
      forwarded.on('error', () => outgoing.destroy());
      incoming.pipe(forwarded);
    });
    await new Promise((resolve) => mounted.listen(0, '127.0.0.1', resolve));
    try {
      const nested = 'http://127.0.0.1:' + mounted.address().port + prefix;
      await page.goto(nested + '?q=Pulse');
      await page.waitForSelector('#song-list a');
      assert.equal(await page.$eval('#song-list a', (a) => a.href), nested + '?song=rhythm-donor');
      await Promise.all([page.waitForNavigation(), page.click('#song-list a')]);
      await page.waitForFunction((id) => document.querySelector('#version')?.value === id, {}, manual);
      assert.equal(await page.$eval('#back-songs', (a) => a.href), nested + '?q=Pulse');
    } finally {
      mounted.closeAllConnections();
      await new Promise((resolve) => mounted.close(resolve));
    }
    await page.goto(base + '?song=' + encodeURIComponent(song) + '&blank=1');
    const soloButton = '#original-parts [data-kind="instrument"] button:not(:disabled)';
    await page.click('.source-details details:first-child > summary');
    await page.waitForSelector(soloButton, {visible: true});
    assert.equal(await value('#midi-release'), '0');
    for (const ms of [0, 5, 120]) {
      await input('#midi-release', ms);
      const response = page.waitForResponse((res) => res.url().includes('api/original-part?'));
      await page.click(soloButton);
      const wav = await response;
      assert.equal(wav.status(), 200);
      assert.equal(new URL(wav.url()).searchParams.get('releaseMs'), String(ms));
      await readyAudio();
      await page.click('#stop');
    }
    assert.deepEqual(errors, []);
    await page.goto(base + '?song=' + song + '&blank=1');
    async function changeKey(bar, key) {
      const selector = '.bar-key[data-bar="' + bar + '"] select';
      await page.focus(selector);
      await page.select(selector, key);
    }
    await page.waitForSelector('.key-lane');
    assert.equal(await page.$('#song-keys'), null);
    await changeKey(2, 'G minor');
    await changeKey(3, 'F major');
    await changeKey(3, 'remove');
    assert.match(await page.$eval('.bar-key[data-bar="3"]', (e) => e.title), /G minor/);
    await page.click('#open-save');
    await input('#name', 'Key editor browser take', 'input');
    await openSave();
    await page.click('#save');
    await page.waitForFunction(() =>
      document.querySelector('#save-status').textContent.includes('Saved Key editor browser take'),
    );
    const keyTake = await value('#version');
    await page.goto(base + '?version=' + keyTake);
    await page.waitForSelector('.bar-key.authored[data-bar="2"]');
    if (!(await page.$('.bar-key[data-bar="5"]'))) await page.click('#next');
    assert.match(await page.$eval('.bar-key[data-bar="5"]', (e) => e.title), /Ab major/);
    {
      await page.setViewport({ width: 1440, height: 900, isMobile: false });
      await page.goto(base + '?song=' + song + '&arrangement=2&blank=1');
      await page.waitForSelector('#original-sections .section-choice');
      await page.waitForSelector('.result');
      const bounds = (selector) =>
        page.$eval(selector, (el) => {
          const r = el.getBoundingClientRect();
          return { x: r.x, y: r.y, width: r.width, height: r.height, bottom: r.bottom };
        });
      const stage = await bounds('.stage-column'),
        list = await bounds('#picker'),
        arrangement = await bounds('.arrangement-view');
      assert.ok(stage.x < list.x && list.x < arrangement.x);
      assert.ok(
        Math.abs(stage.width - stage.height) < 2 &&
          Math.abs(stage.bottom - list.bottom) < 2 &&
          Math.abs(stage.bottom - arrangement.bottom) < 2,
      );
      const geometry = await page.$eval('.list-scroll', (e) => ({
        width: e.clientWidth,
        full: e.scrollWidth,
        height: e.clientHeight,
      }));
      assert.ok(geometry.height > stage.height * 0.7 && geometry.full > geometry.width);
      await page.$eval('.list-scroll', (e) => (e.scrollLeft = 100));
      assert.ok(await page.$eval('.list-scroll', (e) => e.scrollLeft > 0));
      await page.$eval('.list-scroll', (e) => (e.scrollLeft = 0));
      async function dragBy(selector, dx) {
        const h = await page.$(selector);
        await h.scrollIntoView();
        const b = await h.boundingBox();
        const x = b.x + b.width / 2,
          y = b.y + b.height / 2;
        await page.mouse.move(x, y);
        await page.mouse.down();
        await page.mouse.move(x + dx, y, { steps: 5 });
        await page.mouse.up();
      }
      await dragBy('[aria-label="Resize arrangement"]', -65);
      assert.ok((await bounds('.arrangement-view')).width > arrangement.width + 55);
      const titleCol = await bounds('[data-field=title]');
      await dragBy('[aria-label="Resize Song column"]', 40);
      assert.ok((await bounds('[data-field=title]')).width > titleCol.width + 35);
      await page.focus('[data-field=title] button');
      await page.keyboard.down('Alt');
      await page.keyboard.press('ArrowRight');
      await page.keyboard.up('Alt');
      assert.equal(await page.$eval('#pick-columns .column-heading', (e) => e.dataset.field), 'artist');
      const target = await page.$eval('#original-sections .section-choice', (e) => ({
        id: e.dataset.id,
        first: +e.dataset.start,
        end: +e.dataset.end,
      }));
      await page.click('#original-sections .section-choice');
      assert.equal(await value('#range'), 'selection');
      await input('#lyrics-search', 'Come', 'input');
      await page.click('.result span:first-child');
      await page.waitForFunction(() => !document.querySelector('#place-choice').disabled);
      await page.click('#place-choice');
      assert.equal(await value('#end'), String(target.end + grid.firstBar - 1));
      const headings = await page.$$eval('#original-patterns .pattern-name', (rows) =>
        rows.map((row) => Array.from(row.children, (el) => el.textContent)),
      );
      assert.deepEqual(headings, [
        ['Keys', 'Single channel', '1 unbroken run'],
        ['Keys + Lead vocal melody', '2 channels', '1 unbroken run'],
      ]);
      const patternButtons = '#original-patterns li:first-child .pattern-hits button';
      assert.deepEqual(await page.$$eval(patternButtons, (buttons) => buttons.map((b) => b.textContent)), [
        (grid.firstBar + 3) + '–' + (grid.firstBar + 6),
      ]);
      const separated = await page.evaluate(async () => {
        const { patternGroups } = await import('./recording.js');
        const [group] = patternGroups({
          bars: Array(12), parts: [], patterns: [{ instruments: [], length: 2, hits: [9, 2, 1, 4] }],
        });
        return group.runs.map(({ startBar, endBar }) => [startBar, endBar]);
      });
      assert.deepEqual(separated, [[1, 6], [9, 11]]);
      await page.click('#original-patterns .pattern-hits button');
      assert.equal(
        await page.$eval('#original-patterns .pattern-hits button', (e) => e.getAttribute('aria-pressed')),
        'true',
      );
      assert.equal(await page.$('#original-sections [aria-pressed=true]'), null);
      assert.equal(await value('#range'), 'selection');
      await page.click('.result span:first-child');
      await page.waitForFunction(() => !document.querySelector('#place-choice').disabled);
      await page.click('#place-choice');
      assert.equal(await value('#jump'), String(grid.firstBar + 3));
      assert.equal(await value('#end'), String(grid.firstBar + 6));
      await page.click('#lead-layout label:has([value=duet])');
      assert.equal(await text('#karaoke [data-mic="3"] h3'), 'Lead 2');
      await page.click('#karaoke', { clickCount: 2 });
      await page.waitForFunction(
        () =>
          document.fullscreenElement?.id === 'karaoke' || document.querySelector('#karaoke.preview-overlay'),
      );
      await page.evaluate(() =>
        document.fullscreenElement
          ? document.exitFullscreen()
          : document.querySelector('#karaoke').dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })),
      );
      await input('#name', 'Duet section take', 'input');
      await openSave();
      await page.click('#save');
      await page.waitForFunction(() =>
        document.querySelector('#save-status').textContent.includes('Saved Duet section take'),
      );
      const duetId = await value('#version');
      await page.goto(base + '?version=' + duetId);
      await page.waitForSelector('#lead-layout [value=duet]:checked');
      assert.equal(await page.$eval('#pick-columns .column-heading', (e) => e.dataset.field), 'artist');
      await page.click('#back-songs');
      await page.waitForSelector('#song-list');
    }
    // Exercise the normal Songs entry point with more than two pages of recordings.
    await page.setRequestInterception(true);
    page.on('request', (req) => {
      if (new URL(req.url()).pathname.endsWith('/api/songs')) {
        const songs = Array.from({ length: 145 }, (_, i) => ({
          id: 's' + i,
          title: 'Track ' + String(i).padStart(3, '0'),
          artist: 'Test',
        }));
        req.respond({ contentType: 'application/json', body: JSON.stringify(songs) });
      } else req.continue();
    });
    await page.goto(base);
    await page.waitForSelector('#song-list a[data-song="s0"]');
    for (const id of [60, 120]) {
      await page.$eval('#song-list-end', (e) => e.scrollIntoView());
      await page.waitForSelector('#song-list a[data-song="s' + id + '"]');
    }
    assert.equal(
      await page.$$eval('#song-list a', (rows) => new Set(rows.map((r) => r.dataset.song)).size),
      145,
    );
    await input('#song-search', '144', 'input');
    assert.equal(await page.$$eval('#song-list a', (rows) => rows.map((r) => r.dataset.song).join()), 's144');
    const cues = await page.evaluate(async () => {
      const { createAudience } = await import('./player.js');
      const host = document.createElement('div'),
        audience = createAudience(host);
      const bars = [0, 2, 4, 6.2, 8.2, 10.4];
      audience.setLane(
        1,
        [{ text: 'Come', start: 8.2, end: 8.6, line: 0 }],
        [{ title: 'Singer', start: 0, end: 10.4 }],
        '',
        [{ start: 0, end: 8.2, returns: true }],
        bars,
      );
      return [1, 4.01, 7.9, 8.3].map((t) => {
        audience.update(t);
        const lane = host.querySelector('[data-mic="1"]');
        return [
          lane.querySelector('.mic-countdown')?.textContent,
          lane.querySelector('.sung-word')?.textContent,
          !!lane.querySelector('.current'),
        ];
      });
    });
    assert.deepEqual(cues, [
      ['Back in 4 bars', null, false],
      [null, 'Come', false],
      [null, 'Come', false],
      [null, 'Come', true],
    ]);
    const swap = await page.evaluate(async (songId) => {
      const { createLiveVox } = await import('./live-vox.js');
      // The fixture's recorded drums supply both the clock and a decodable sample at offset zero.
      const clip = 'api/original-part?' + new URLSearchParams({
        song: songId, arrangement: '2', kind: 'stem', part: 'drums', first: '1',
      });
      const clock = new Audio(clip);
      const vox = createLiveVox(clock, clip + '&sample=');
      const originalStart = AudioBufferSourceNode.prototype.start;
      const scheduled = [];
      AudioBufferSourceNode.prototype.start = function (when, offset, duration) {
        scheduled.push(duration);
        return originalStart.call(this, when, offset, duration);
      };
      try {
        await vox.resume();
        await vox.setScore([[0, 1, 0, 90, 1]], 0);
        await clock.play();
        const start = clock.currentTime;
        scheduled.length = 0;
        await vox.setScore([[start, start + .24, 0, 90, 2]], start);
        await new Promise(resolve => setTimeout(resolve, 50));
        return { playing: !clock.paused && clock.currentTime > start, durations: scheduled };
      } finally {
        clock.pause();
        AudioBufferSourceNode.prototype.start = originalStart;
      }
    }, song);
    assert.ok(swap.playing);
    assert.ok(swap.durations.some(duration => duration > 0 && duration <= .241), 'new score sounds on the running clock');
    console.log('Song builder browser tests passed.');
  } catch (err) {
    const out = process.env.BUILDER_TEST_EVIDENCE || 'build/evidence/song-builder';
    fs.mkdirSync(out, { recursive: true });
    await page.screenshot({ path: path.join(out, 'editor-failure.png'), fullPage: true });
    fs.writeFileSync(
      path.join(out, 'editor-failure.txt'),
      JSON.stringify(
        {
          errors,
          status: await page.evaluate(
            () => (document.querySelector('#status') || document.querySelector('#song-count'))?.textContent,
          ),
          body: await text('main'),
        },
        null,
        2,
      ),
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
