// Run under mise run test-song-builder with its pinned Chromium automation dependencies.
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const http = require('node:http');
const path = require('node:path');
const puppeteer = require('puppeteer-core');

async function run() {
  const root = path.resolve('midi-zone/builder/mockups/vocal-panes');
  const content = {
    'index.html': 'text/html',
    'model.js': 'text/javascript',
    'panes.js': 'text/javascript',
    'recording.js': 'text/javascript',
    'panes.css': 'text/css',
  };
  const server = http.createServer(async (request, response) => {
    const name = new URL(request.url, 'http://localhost').pathname.slice(1) || 'index.html';
    if (!Object.hasOwn(content, name)) {
      response.writeHead(404).end();
      return;
    }
    response
      .writeHead(200, { 'content-type': content[name] })
      .end(await fs.readFile(path.join(root, name)));
  });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const browser = await puppeteer.launch({
    executablePath: process.env.CHROME_BIN || '/usr/bin/google-chrome',
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--autoplay-policy=no-user-gesture-required'],
  });
  const folder = 'build/evidence/song-builder';
  await fs.mkdir(folder, { recursive: true });
  const page = await browser.newPage(),
    errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  page.setDefaultTimeout(10000);
  const popup = async (selector, pane) => {
    const targetReady = browser.waitForTarget(
      (t) => {
        if (t.opener() !== page.target()) return false;
        return new URL(t.url()).searchParams.get('display') === String(pane);
      },
      { timeout: 8000 },
    );
    await page.click(selector);
    return (await targetReady).page();
  };
  const count = (n) => page.click('#counts button:nth-child(' + n + ')');
  const route = (colour, p) => page.click('.route[aria-label^="' + colour + ' in pane ' + p + ',"]');
  const contains = (p, k) => '[data-pane="' + p + '"] .phrase[data-colour="' + k + '"]';
  const until = (p, n) =>
    page.waitForFunction(([k, size]) => document.querySelectorAll(k).length === size, {}, [p, n]);
  try {
    const url = process.argv[2] || 'http://127.0.0.1:' + server.address().port + '/';
    await page.goto(url + '?song=after-hours-round&version=Trio');
    await page.waitForSelector('#stage .phrase');
    await until('.pane[aria-label$="lead"]', 3);
    await until('.pane[aria-label$="accompaniment"]', 1);
    await count(1);
    await route('Amber', 2);
    await until('[data-pane="2"] .phrase', 4);
    await until('.pane[aria-label$="accompaniment"]', 3);
    await count(4);
    await until('.pane[aria-label$="lead"]', 4);
    await count(3);
    await count(2);
    await route('Mint', 3);
    await page.waitForSelector(contains(3, 'mint'));
    const donorSelects = await page.$$('#donors select');
    const previously = await page.$$eval('#donors select', (els) => els.map((e) => e.value));
    await donorSelects[0].select(previously[1]);
    assert.deepEqual(
      await page.$$eval('#donors select', (els) => els.map((e) => e.value)),
      previously.reverse(),
    );
    const expected = await page.$$eval('.route[aria-pressed=true]', (els) =>
      els.map((e) => e.ariaLabel),
    );
    await page.$eval('#name', (e) => {
      e.value = 'Floor show';
    });
    await page.click('#save button');
    await page.select('#version', 'Shared');
    await until('.pane[aria-label$="lead"]', 1);
    await page.select('#version', 'Floor show');
    await page.goto(url + '?song=after-hours-round');
    await page.waitForFunction(() => document.getElementById('version')?.value === 'Floor show');
    assert.deepEqual(
      await page.$$eval('.route[aria-pressed=true]', (els) => els.map((e) => e.ariaLabel)),
      expected,
    );
    assert.deepEqual(await page.$$eval('#donors select', (els) => els.map((e) => e.value)), previously);
    console.log('Saved assignments and reopened both versions.');
    const single = await popup('button[aria-label="Open pane 3 in its own window"]', 3);
    await single.waitForSelector(contains(3, 'mint'));
    assert.equal((await single.$$('.pane')).length, 1);
    await page.bringToFront();
    await page.select('#version', 'Shared');
    await single.waitForSelector(contains(3, 'donor'));
    await page.select('#version', 'Trio');
    console.log('Independent singer window followed the version change.');
    const display = await popup('#popout', 0);
    await display.waitForSelector('.pane');
    assert.equal((await display.$$('.pane')).length, 4);
    await page.bringToFront();
    await page.click('#play');
    await page.waitForFunction(() => Number(document.querySelector('#seek').value) > 1.4);
    await page.click('#play');
    await page.$eval('#seek', (e) => {
      e.value = 5.65;
      e.dispatchEvent(new Event('input'));
    });
    await display.waitForFunction(() =>
      document.getElementById('stage').textContent.includes('station'),
    );
    assert.equal(await display.$eval('.pane-meta', () => true).catch(() => false), false);
    await page.select('#song', 'after-hours');
    await route('Cyan', 3);
    const second = await popup('button[aria-label="Open pane 1 in its own window"]', 1);
    await single.waitForSelector(contains(3, 'cyan'));
    await second.waitForSelector(contains(1, 'amber'));
    await page.bringToFront();
    await route('Amber', 3);
    await single.waitForSelector(contains(3, 'amber'));
    await second.waitForSelector(contains(1, 'cyan'));
    await until('.pane[aria-label$="lead"]', 3);
    assert.equal((await page.$$('.phrase[data-colour=mint]')).length, 0);
    await page.setViewport({ width: 390, height: 844, deviceScaleFactor: 1 });
    await page.screenshot({ path: folder + '/vocal-pane-phone.png', fullPage: true });
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    assert.deepEqual(errors, []);
    console.log(
      'Verified shared, duet, trio and quartet layouts, routing, accompaniment, saved versions and linked singer windows.',
    );
  } catch (error) {
    await page.bringToFront().catch(() => {});
    await page.screenshot({ path: folder + '/vocal-pane-failure.png', fullPage: true }).catch(() => {});
    throw error;
  } finally {
    await browser.close();
    server.close();
  }
}
run().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
