const { strict: assert } = require('node:assert');
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');
const puppeteer = require('puppeteer-core');

function stereoWav(hz) {
  const rate = 48000, frames = rate * 3, wav = Buffer.alloc(44 + frames * 4);
  wav.write('RIFF'); wav.writeUInt32LE(wav.length - 8, 4); wav.write('WAVEfmt ', 8);
  wav.writeUInt32LE(16, 16); wav.writeUInt16LE(1, 20); wav.writeUInt16LE(2, 22);
  wav.writeUInt32LE(rate, 24); wav.writeUInt32LE(rate * 4, 28); wav.writeUInt16LE(4, 32);
  wav.writeUInt16LE(16, 34); wav.write('data', 36); wav.writeUInt32LE(frames * 4, 40);
  for (let i = 0; i < frames; i++) {
    wav.writeInt16LE(Math.round(16000 * Math.sin(2 * Math.PI * hz * i / rate)), 44 + i * 4);
    wav.writeInt16LE(Math.round(10000 * Math.sin(4 * Math.PI * hz * i / rate)), 46 + i * 4);
  }
  return wav;
}

async function run() {
  const script = fs.readFileSync(path.join(__dirname, 'song_voice_compare.js'));
  const wavs = {'/original.wav': stereoWav(220), '/desk.wav': stereoWav(330)};
  const server = http.createServer((req, res) => {
    if (wavs[req.url]) {
      res.writeHead(200, {'Content-Type': 'audio/wav', 'Content-Length': wavs[req.url].length}); res.end(wavs[req.url]);
    } else if (req.url === '/compare.js') {
      res.writeHead(200, {'Content-Type': 'text/javascript'}); res.end(script);
    } else {
      res.end('<div class="comparison"><audio id="original" controls src="/original.wav"></audio>'
        + '<audio id="desk" controls src="/desk.wav"></audio><button data-switch hidden>Switch at current time</button>'
        + '</div><script src="/compare.js"></script>');
    }
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  let browser;
  try {
    browser = await puppeteer.launch({executablePath: process.env.CHROME_BIN || '/usr/bin/google-chrome',
      args: ['--no-sandbox', '--disable-dev-shm-usage', '--autoplay-policy=no-user-gesture-required']});
    const page = await browser.newPage();
    await page.goto('http://127.0.0.1:' + server.address().port);
    await page.$eval('#original', a => { a.currentTime = 1.2; return a.play(); });
    await page.waitForFunction(() => document.querySelector('#original').currentTime > 1.25);
    await page.click('[data-switch]');
    await page.waitForFunction(() => !document.querySelector('#desk').paused && document.querySelector('#desk').currentTime >= 1.25);
    assert.ok(await page.$eval('#original', a => a.paused));
    await page.waitForFunction(() => Number.isFinite(document.querySelector('#desk').duration));
    await page.$eval('#desk', a => { a.currentTime = a.duration - .10; });
    await page.waitForFunction(() => document.querySelector('#desk').ended);
    assert.ok(await page.$eval('#original', a => a.paused));
    assert.ok(await page.$eval('[data-switch]', button => button.hidden));
    // Each WAV also plays independently from its own playhead.
    await page.$eval('#desk', a => { a.currentTime = .1; return a.play(); });
    await page.$eval('#original', a => { a.currentTime = .4; return a.play(); });
    await page.waitForFunction(() => document.querySelector('#desk').paused);
    assert.ok(await page.$eval('#original', a => !a.paused && a.currentTime < 1.2));
  } finally {
    if (browser) await browser.close();
    await new Promise(resolve => server.close(resolve));
  }
}
run().catch(e => { console.error(e); process.exitCode = 1; });
