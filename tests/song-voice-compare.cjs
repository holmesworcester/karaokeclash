const { strict: assert } = require('node:assert');
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');
const puppeteer = require('puppeteer-core');

async function run() {
  // Independent tones on the two channels let the test hear which take reaches the speaker.
  const rate = 48000, frames = 4 * rate;
  const wav = Buffer.alloc(44 + frames * 4);
  wav.write('RIFF'); wav.writeUInt32LE(wav.length - 8, 4); wav.write('WAVEfmt ', 8);
  wav.writeUInt32LE(16, 16); wav.writeUInt16LE(1, 20); wav.writeUInt16LE(2, 22);
  wav.writeUInt32LE(rate, 24); wav.writeUInt32LE(rate * 4, 28); wav.writeUInt16LE(4, 32);
  wav.writeUInt16LE(16, 34); wav.write('data', 36); wav.writeUInt32LE(frames * 4, 40);
  for (let i = 0; i < frames; i++) {
    wav.writeInt16LE(Math.round(16000 * Math.sin(2 * Math.PI * 220 * i / rate)), 44 + 4 * i);
    wav.writeInt16LE(Math.round(16000 * Math.sin(2 * Math.PI * 880 * i / rate)), 46 + 4 * i);
  }
  const script = fs.readFileSync(path.join(__dirname, 'song_voice_compare.js'));
  const server = http.createServer((req, res) => {
    if (req.url === '/take.wav') {
      res.writeHead(200, { 'Content-Type': 'audio/wav', 'Content-Length': wav.length }); res.end(wav);
    } else if (req.url === '/compare.js') {
      res.writeHead(200, { 'Content-Type': 'text/javascript' }); res.end(script);
    } else {
      res.end('<div data-comparison="take.wav" hidden><button>Original</button><button>Desk</button>'
        + '<audio controls hidden></audio><span role="status"></span></div><script src="compare.js"></script>');
    }
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  let browser;
  try {
    browser = await puppeteer.launch({executablePath: process.env.CHROME_BIN || '/usr/bin/google-chrome',
      args: ['--no-sandbox', '--disable-dev-shm-usage', '--autoplay-policy=no-user-gesture-required']});
    const page = await browser.newPage();
    await page.evaluateOnNewDocument(() => {
      const connect = AudioNode.prototype.connect;
      AudioNode.prototype.connect = function (dest, ...args) {
        if (dest instanceof AudioDestinationNode) {
          if (!window.monitor) {
            window.monitor = this.context.createAnalyser();
            connect.call(window.monitor, dest);
          }
          return connect.call(this, window.monitor);
        }
        return connect.call(this, dest, ...args);
      };
      window.dominates = (a, b) => {
        const m = window.monitor;
        if (!m) return false;
        const bins = new Float32Array(m.frequencyBinCount);
        m.getFloatFrequencyData(bins);
        const level = hz => bins[Math.round(hz * m.fftSize / m.context.sampleRate)];
        return level(a) > -55 && level(a) > level(b) + 15;
      };
    });
    await page.goto('http://127.0.0.1:' + server.address().port);
    await page.click('button:first-child');
    await page.waitForFunction(() => dominates(220, 880));
    await page.$eval('audio', el => { el.currentTime = 2; });
    await page.waitForFunction(() => document.querySelector('audio').currentTime >= 2);
    await page.click('button:nth-child(2)');
    await page.waitForFunction(() => dominates(880, 220));
    assert.ok(await page.$eval('audio', el => !el.paused && el.currentTime >= 2));
    assert.equal(await page.$eval('button:nth-child(2)', el => el.getAttribute('aria-pressed')), 'true');
    await page.$eval('audio', el => el.pause());
    await page.click('button:first-child');
    await page.waitForFunction(() => dominates(220, 880));
    assert.ok(await page.$eval('audio', el => !el.paused && el.currentTime >= 2));
  } finally {
    if (browser) await browser.close();
    await new Promise(resolve => server.close(resolve));
  }
}
run().catch(error => { console.error(error); process.exitCode = 1; });
