const assert = require('node:assert/strict');
const puppeteer = require('puppeteer-core');

(async () => {
  const [base, song, version] = process.argv.slice(2);
  const browser = await puppeteer.launch({
    executablePath: process.env.CHROME_BIN || '/usr/bin/google-chrome',
    headless: true,
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--password-store=basic', '--mute-audio'],
  });
  try {
    const url = new URL(base);
    url.searchParams.set('song', song);
    url.searchParams.set('version', version);
    const page = await browser.newPage();
    await page.goto(url.href);
    await page.waitForFunction(id => document.querySelector('#version')?.value === id, {}, version);
    if (await page.$('#open-save')) await page.click('#open-save');
    await page.$eval('#name', el => {
      el.value = 'Chorus mic check';
      el.dispatchEvent(new Event('input', {bubbles: true}));
    });
    const [response] = await Promise.all([
      page.waitForResponse(r => new URL(r.url()).pathname.endsWith('/api/versions') &&
        r.request().method() === 'POST'),
      page.click('#save'),
    ]);
    assert.equal(response.status(), 201, await response.text());
    const take = await response.json();
    assert.notEqual(take.id, version);
    assert.equal(take.name, 'Chorus mic check');
    assert.ok(take.parts.length > 0);
    process.stdout.write(JSON.stringify(take));
  } finally {
    await browser.close();
  }
})().catch(err => { console.error(err); process.exitCode = 1; });
