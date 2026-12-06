/* Exercise the two static song-page design alternatives with their real rendered excerpt. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const puppeteer = require('puppeteer-core');

const [pageUrl, evidenceDir] = process.argv.slice(2);
if (!pageUrl || !evidenceDir) throw Error('Usage: node tests/song-page-picker-mockups.cjs baseURL evidenceDir');
fs.mkdirSync(evidenceDir, { recursive: true });

function observePlayback() {
  // Read the normal Web Audio graph. No test oscillators, output taps or audio are added.
  const buffers = new WeakMap(), decoded = new WeakMap(), edges = new WeakMap(), started = new Set();
  const read = Response.prototype.arrayBuffer;
  Response.prototype.arrayBuffer = async function (...args) {
    const bytes = await read.apply(this, args);
    buffers.set(bytes, this.url);
    return bytes;
  };
  const decode = BaseAudioContext.prototype.decodeAudioData;
  BaseAudioContext.prototype.decodeAudioData = function (bytes, ...args) {
    const promise = decode.call(this, bytes, ...args);
    promise.then((buffer) => decoded.set(buffer, buffers.get(bytes)), () => {});
    return promise;
  };
  const connect = AudioNode.prototype.connect, disconnect = AudioNode.prototype.disconnect;
  AudioNode.prototype.connect = function (target, ...args) {
    const value = connect.call(this, target, ...args);
    if (!edges.has(this)) edges.set(this, new Set());
    edges.get(this).add(target);
    return value;
  };
  AudioNode.prototype.disconnect = function (...args) {
    const value = disconnect.apply(this, args);
    if (args[0] instanceof AudioNode) edges.get(this)?.delete(args[0]);
    else edges.delete(this);
    return value;
  };
  const start = AudioBufferSourceNode.prototype.start;
  AudioBufferSourceNode.prototype.start = function (when, offset, ...rest) {
    const value = start.call(this, when, offset, ...rest);
    const source = { node: this, when: when || this.context.currentTime, offset: offset || 0 };
    started.add(source);
    this.addEventListener('ended', () => started.delete(source), { once: true });
    return value;
  };
  function routed(node, visited) {
    if (node instanceof AudioDestinationNode) return node.context.state === 'running';
    if (visited.has(node) || (node instanceof GainNode && node.gain.value <= .0001)) return false;
    visited.add(node);
    return [...(edges.get(node) || [])].some((next) => routed(next, visited));
  }
  function playing() {
    return [...started].filter(({ node, when }) =>
      when <= node.context.currentTime && routed(node, new Set()));
  }
  window.probePlaying = () => playing().map(({ node }) => decoded.get(node.buffer)).filter(Boolean);
  window.probePositions = () => Object.fromEntries(playing().map(({ node, when, offset }) => [
    decoded.get(node.buffer), (offset + node.context.currentTime - when) % (node.loopEnd || node.buffer.duration)
  ]));
}

async function check(page, layout, size) {
  const url = new URL(pageUrl);
  url.searchParams.set('layout', layout);
  url.searchParams.set('picker', 'open');
  await page.goto(url.href);
  await page.waitForSelector('body[data-ready=true]');
  assert.equal(await page.$eval('body', (body) => body.dataset.layout), layout);
  async function firstScreen(open) {
    return page.evaluate(({ height, width, open, layout }) => {
      window.scrollTo(0, 0);
      const rect = (el) => {
        const { left, right, top, bottom, height, width } = el.getBoundingClientRect();
        return { left, right, top, bottom, height, width };
      };
      const panes = [...document.querySelectorAll('#mic-panes .mic-pane[data-mic]')];
      const elements = [...panes, document.querySelector('#roll')];
      const menu = rect(document.querySelector('#pick-menu'));
      const geometry = elements.map((el) => ({ id: el.id || el.dataset.mic, ...rect(el) }));
      const inside = geometry.every((r) => r.height >= 35 && r.width >= 100 && r.top >= -1 &&
        r.bottom <= height + 1 && r.left >= -1 && r.right <= width + 1);
      const clear = !open || layout !== 'timeline' || geometry.every((r) => r.top >= menu.bottom - 1 ||
        r.bottom <= menu.top + 1 || r.right <= menu.left + 1 || r.left >= menu.right - 1);
      return { geometry, inside, clear, allMics: panes.map((p) => Number(p.dataset.mic)).sort() };
    }, { ...page.viewport(), open, layout });
  }
  await page.waitForSelector('#pick-menu', { visible: true });
  assert.equal(await page.$eval('#roll', (el) => el.dataset.mic), '2');
  assert.equal(await page.$eval('#bar', (el) => el.value), '68');
  const openScreen = await firstScreen(true);
  assert.deepEqual(openScreen.allMics, [0, 1, 2, 3]);
  assert.ok(openScreen.inside && openScreen.clear, 'open picker, four singers and complete roll on first screen: ' +
    JSON.stringify(openScreen));
  await page.click('#close-picker');
  const closedScreen = await firstScreen(false);
  assert.ok(closedScreen.inside, 'closed first-screen geometry: ' + JSON.stringify(closedScreen.geometry));
  const data = await page.evaluate(async () => {
    const response = await fetch('data.json');
    if (!response.ok) throw Error('Missing mock recording data');
    return response.json();
  });
  const duration = data.window.duration, bars = data.window.bars;
  assert.ok(duration > 3 && bars.length >= 3);
  const mic = data.mics.find((m) => m.mic === 2);
  const original = mic.options.find((o) => o.id === mic.defaultId);
  const candidates = mic.options.filter((o) => o.title !== original.title && o.audio && o.words.length && o.notes.length);
  assert.ok(candidates.length);
  const choice = candidates.find((o) => /Technologic/i.test(o.title)) || candidates[0];
  const assetUrl = (audio) => new URL(audio, url).href;
  async function audible(on, off = []) {
    await page.waitForFunction((positive, negative) => {
      const urls = window.probePlaying();
      return positive.every((url) => urls.includes(url)) && negative.every((url) => !urls.includes(url));
    }, { timeout: 8000 }, on.map(assetUrl), off.map(assetUrl));
  }
  async function seek(seconds) {
    await page.$eval('#seek', (el, time) => {
      el.value = time;
      el.dispatchEvent(new Event('input', { bubbles: true }));
    }, seconds);
  }
  async function search(query) {
    const selector = '#source-query';
    await page.click(selector);
    await page.keyboard.down('Control');
    await page.keyboard.press('a');
    await page.keyboard.up('Control');
    await page.keyboard.press('Backspace');
    if (query) await page.type(selector, query);
  }
  const option = '#choices [role=option][data-id=' + JSON.stringify(choice.id) + ']';
  async function assertPhase(mark) {
    const delta = await page.$eval('#transport', (el, { mark, duration }) => {
      const predicted = (mark.time + (performance.now() - mark.wall) / 1000) % duration;
      const error = Math.abs(Number(el.dataset.time) - predicted);
      return { playing: el.dataset.playing, error: Math.min(error, duration - error) };
    }, { mark, duration });
    assert.equal(delta.playing, 'true', 'audition leaves the singer clock playing');
    assert.ok(delta.error < .45, 'audition should retain phase (error ' + delta.error + 's)');
  }
  async function markClock() {
    return page.$eval('#transport', (el) => ({ time: Number(el.dataset.time), wall: performance.now() }));
  }
  const third = data.mics.find((m) => m.mic === 3);
  const thirdSource = third.options.find((o) => o.id === third.defaultId);
  assert.equal(thirdSource.title, 'HOT TO GO!');
  const entrance = thirdSource.words.find((w) => w.start >= bars[1].start && w.start < bars[1].end);
  assert.ok(entrance, 'saved Mic 3 needs a real sung word in printed bar 68');
  const rms = await page.evaluate(async ({ file, bars }) => {
    const context = new OfflineAudioContext(2, 1, 24000);
    const buffer = await context.decodeAudioData(await (await fetch(file)).arrayBuffer());
    return bars.slice(0, 2).map(({ start, end }) => {
      const lo = Math.round(start * buffer.sampleRate), hi = Math.round(end * buffer.sampleRate);
      let energy = 0;
      for (let ch = 0; ch < buffer.numberOfChannels; ch++) {
        const samples = buffer.getChannelData(ch);
        for (let i = lo; i < hi; i++) energy += samples[i] ** 2;
      }
      return Math.sqrt(energy / ((hi - lo) * buffer.numberOfChannels));
    });
  }, { file: thirdSource.audio, bars });
  assert.ok(rms[0] < .00001 && rms[1] > .0001, 'the original third vocal is silent in 67 and audible in 68');
  await seek(.7);
  const lane3 = '#mic-panes [data-mic="3"]';
  await page.waitForSelector(lane3 + ' .mic-countdown', { visible: true });
  assert.equal(await page.$eval(lane3 + ' .mic-countdown', (el) => el.textContent), 'Back in 1 bar');
  assert.equal(await page.$(lane3 + ' .sung-word'), null);
  assert.equal(await page.$eval(lane3 + ' .audience-source', (el) => el.textContent), '');
  await seek((entrance.start + entrance.end) / 2);
  await page.waitForFunction((word) => [...document.querySelectorAll('#mic-panes [data-mic="3"] .current')].some(
    (el) => el.textContent === word.text && Math.abs(Number(el.dataset.start) - word.start) < .001), {}, entrance);
  assert.equal(await page.$eval(lane3 + ' .audience-source', (el) => el.textContent), thirdSource.title);
  await page.select('#bar', String(bars.at(-1).number));
  const placement = await page.$('#lanes .lane-block[data-mic="3"]');
  await placement.scrollIntoView();
  const box = await placement.boundingBox(), x = box.x + box.width / 3, y = box.y + box.height / 2;
  if (size === 'phone') await page.touchscreen.tap(x, y);
  else await page.mouse.click(x, y);
  await page.waitForFunction(({ printed, seconds }) => {
    const roll = document.querySelector('#roll');
    return roll.dataset.mic === '3' && document.querySelector('#bar').value === String(printed) &&
      Number(roll.dataset.bar) === printed && Math.abs(Number(roll.dataset.time) - seconds) < .02;
  }, {}, { printed: bars[1].number, seconds: bars[1].start });
  await page.click('#lanes button[data-mic="2"]');
  await page.select('#bar', String(bars[1].number));
  await page.waitForFunction((t) => Math.abs(Number(document.querySelector('#roll').dataset.time) - t) < .07,
    {}, bars[1].start);
  assert.equal(await page.$eval('#roll', (el) => el.dataset.mic), '2');
  assert.equal(await page.$eval('#roll', (el) => el.dataset.bar), String(bars[1].number));
  await page.click('#open-picker');
  await page.waitForSelector(option, { visible: true });
  await search('No matching vocalist 928');
  assert.equal(await page.$(option), null);
  await search(choice.title);
  await page.waitForSelector(option, { visible: true });
  assert.ok((await page.$eval(option, (el) => el.textContent)).includes(choice.title));
  await search('');
  await page.waitForSelector(option, { visible: true });
  const boxes = await page.evaluate(() => {
    const box = (el) => {
      const { left, right, top, bottom, width, height } = el.getBoundingClientRect();
      return { left, right, top, bottom, width, height };
    };
    return { screen: window.innerWidth, width: document.documentElement.scrollWidth,
      roll: box(document.querySelector('#roll')), picker: box(document.querySelector('#pick-menu')),
      choices: box(document.querySelector('#choices')) };
  });
  assert.ok(boxes.width <= page.viewport().width + 1 && boxes.screen <= page.viewport().width + 1,
    'open picker fits the requested viewport');
  assert.ok(boxes.choices.height > 40 && boxes.roll.width > 160 && boxes.roll.height > 40);
  const anchorSelector = layout === 'pane' ? '#mic-panes [data-mic="2"] #open-picker' : '#arrangement #open-picker';
  assert.ok(await page.$(anchorSelector), 'the open menu is anchored to the selected pane or track');
  if (layout === 'timeline') {
    const p = boxes.picker, r = boxes.roll;
    assert.ok(p.top >= r.bottom - 1 || p.bottom <= r.top + 1 || p.left >= r.right - 1 || p.right <= r.left + 1,
      'timeline picker must leave the MIDI roll unobstructed');
  }
  // Freeze the same phrase shortly after the selected bar starts so that the
  // comparison shows the ongoing karaoke word and advancing MIDI playhead.
  await seek(bars[1].start + .33);
  await page.waitForFunction((t) => Math.abs(Number(document.querySelector('#roll').dataset.time) - t) < .01,
    {}, bars[1].start + .33);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: path.join(evidenceDir, layout + '-' + size + '-open.png'), fullPage: true });
  await page.select('#lead-mode', 'real');
  await seek(1.25);
  await page.click('#play');
  await audible([original.audio, data.audio.lead], [data.audio.leadMidi, choice.audio]);
  const initial = await markClock();
  await page.click(option);
  await audible([choice.audio, data.audio.lead], [original.audio]);
  await assertPhase(initial);
  const error = await page.evaluate((args) => {
    const at = Number(document.querySelector('#transport').dataset.time);
    const sources = window.probePositions();
    return args.urls.map((url) => {
      const delta = Math.abs(at - sources[url]);
      return Math.min(delta, args.duration - delta);
    });
  }, { urls: [assetUrl(choice.audio), assetUrl(data.audio.lead)], duration });
  assert.ok(error.every((x) => x < .14), 'actual donor and recorded lead play on the visible loop clock');
  await page.select('#lead-mode', 'midi');
  await audible([choice.audio, data.audio.leadMidi], [data.audio.lead]);
  await page.select('#lead-mode', 'none');
  await audible([choice.audio], [data.audio.lead, data.audio.leadMidi]);
  // A canceled comparison restores the previous source without restarting the loop.
  const beforeRevert = await markClock();
  await page.click('#revert');
  await audible([original.audio], [choice.audio]);
  await assertPhase(beforeRevert);
  await page.click('#play');
  await page.waitForFunction(() => document.querySelector('#transport').dataset.playing === 'false');
  const word = choice.words.find((w) => w.end - w.start >= .15 && w.start > .1 && w.end < duration - .1);
  assert.ok(word, 'real donor needs a timed lyric probe');
  const t = (word.start + word.end) / 2;
  await seek(t);
  await page.waitForFunction((t) => Math.abs(Number(document.querySelector('#roll').dataset.time) - t) < .06, {}, t);
  const originalRoll = await page.$eval('#roll', (el) => el.toDataURL());
  await page.click('#open-picker');
  await page.waitForSelector(option, { visible: true });
  await page.click(option);
  await page.click('#keep');
  await page.waitForFunction(({ t, label }) => {
    const transport = document.querySelector('#transport');
    const roll = document.querySelector('#roll');
    const current = [...document.querySelectorAll('#mic-panes [data-mic="2"] .sung-word.current')];
    return transport.dataset.playing === 'false' && Math.abs(Number(roll.dataset.time) - t) < .06 &&
      current.some((el) => el.textContent.trim() === label &&
        Number(el.dataset.start) <= t && Number(el.dataset.end) >= t);
  }, {}, { t, label: word.text });
  assert.notEqual(await page.$eval('#roll', (el) => el.toDataURL()), originalRoll,
    'the MIDI roll must redraw the changed part on the same stopped frame');
  async function wordSweep(fraction) {
    const clock = word.start + fraction * (word.end - word.start);
    await seek(clock);
    await page.waitForFunction((t) => Math.abs(Number(document.querySelector('#roll').dataset.time) - t) < .01, {}, clock);
    return page.$eval('#mic-panes [data-mic="2"] .sung-word.current', (el) => {
      const style = getComputedStyle(el);
      return { sweep: parseFloat(style.getPropertyValue('--sweep')), decoration: style.textDecorationLine,
        gradient: [style, getComputedStyle(el, '::before'), getComputedStyle(el, '::after')].some((s) =>
          s.backgroundImage.includes('gradient(')) };
    });
  }
  const early = await wordSweep(.25), late = await wordSweep(.75);
  assert.ok(early.gradient && late.gradient && early.decoration === 'none' && late.decoration === 'none',
    'active words fill with a gradient without an underline');
  assert.ok(Number.isFinite(early.sweep) && late.sweep > early.sweep, 'word fill advances with its timed syllable');
  await page.click('#play');
  await audible([choice.audio], [original.audio]);
  const beforeLayout = await markClock();
  const alternate = layout === 'pane' ? 'timeline' : 'pane';
  await page.click('#layout-' + alternate);
  await page.waitForSelector('body[data-layout="' + alternate + '"]');
  await assertPhase(beforeLayout);
  await audible([choice.audio], [original.audio]);
  await page.click('#layout-' + layout);
  await page.click('#play');
  const details = await page.$$('#recording-review details');
  assert.equal(details.length, 2);
  for (const [i, entries] of [data.review.parts, data.review.sections].entries()) {
    const group = details[i];
    const summary = await group.$('summary');
    assert.equal(await summary.$eval('small', (el) => Number(el.textContent)), entries.length);
    await summary.click();
    assert.ok(await group.evaluate((el) => el.open));
    const listed = await group.$$eval('li', (items) => items.map((el) => ({
      name: el.querySelector('strong').textContent, lyrics: el.querySelector('p')?.textContent,
    })));
    assert.deepEqual(listed.map((item) => item.name), entries.map((item) => item.label));
    if (i === 1) assert.deepEqual(listed.map((item) => item.lyrics), entries.map((item) => item.text));
    await summary.click();
  }
  const approvals = await page.$$('#recording-review button[aria-pressed]');
  assert.equal(approvals.length, 3);
  for (const [i, noun] of ['beat', 'MIDI extraction', 'karaoke timing'].entries()) {
    const button = approvals[i];
    assert.ok((await button.evaluate((el) => el.textContent)).includes(noun));
    const states = () => page.$$eval('#recording-review button[aria-pressed]', (buttons) =>
      buttons.map((b) => b.getAttribute('aria-pressed')));
    const before = await states();
    await button.click();
    assert.deepEqual(await states(), before.map((s, n) => n === i ? String(s !== 'true') : s));
    await button.click();
    assert.deepEqual(await states(), before);
  }
  const changeLeads = mode => page.click('#lead-layout input[value="' + mode + '"] + span');
  const laneCount = count => page.waitForFunction(n =>
    document.querySelectorAll('#mic-panes [data-role="lead"]').length === n &&
    document.querySelectorAll('#lanes .lane-row').length === 4 - n, {}, count);
  const thirdMic = data.mics.find(m => m.mic === 3);
  const thirdAudio = thirdMic.options.find(o => o.id === thirdMic.defaultId).audio;
  await page.select('#lead-mode', 'real');
  await page.click('#play');
  await audible([data.audio.lead, thirdAudio]);
  const beforeSwitch = await markClock();
  await changeLeads('duet');
  await laneCount(2);
  await audible([data.audio.lead], [thirdAudio]);
  await changeLeads('trio');
  await laneCount(3);
  await assertPhase(beforeSwitch);
  assert.equal(await page.$eval('#roll', el => el.dataset.mic), '1');
  await page.click('#play');
  await page.reload();
  await page.waitForSelector('body[data-ready=true]');
  await laneCount(3);
  assert.equal(await page.$eval('#lead-layout :checked', el => el.value), 'trio');
  assert.ok(await page.$eval('#mic-panes [data-mic="3"] .lyrics', el => el.textContent.includes('No lead line')));
  await changeLeads('shared');
  await laneCount(1);
  await page.click('#play');
  await audible([data.audio.lead, thirdAudio]);
  await page.click('#play');
  await page.screenshot({path: path.join(evidenceDir, 'lead-switch-' + layout + '-' + size + '.png')});
  return { layout, size, donor: choice.title, source: original.title, bar: bars[1].number, word: word.text,
    wordTime: t, mic3FirstTwoBarsRms: rms, openScreen, closedScreen, boxes };
}

async function run() {
  const browser = await puppeteer.launch({ executablePath: process.env.CHROME_BIN || '/usr/bin/google-chrome',
    headless: true, args: ['--no-sandbox', '--disable-dev-shm-usage', '--autoplay-policy=no-user-gesture-required'] });
  const results = [];
  try {
    for (const [size, width, height] of [['phone', 390, 844], ['desktop', 1365, 960]]) {
      for (const layout of ['pane', 'timeline']) {
        const page = await browser.newPage();
        const errors = [];
        page.on('pageerror', (e) => errors.push(e.message));
        try {
          await page.setViewport({ width, height, deviceScaleFactor: 1, isMobile: size === 'phone', hasTouch: size === 'phone' });
          await page.evaluateOnNewDocument(observePlayback);
          results.push(await check(page, layout, size));
          assert.deepEqual(errors, []);
        } catch (err) {
          await page.screenshot({ path: path.join(evidenceDir, layout + '-' + size + '-failure.png'), fullPage: true });
          throw err;
        } finally { await page.close(); }
      }
    }
    fs.writeFileSync(path.join(evidenceDir, 'browser-checks.json'), JSON.stringify(results, null, 2) + '\n');
    console.log('Passed both picker layouts on phone and desktop.');
  } finally { await browser.close(); }
}
run().catch((err) => { console.error(err); process.exitCode = 1; });
