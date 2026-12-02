const {strict: assert}=require('node:assert');
const fs=require('node:fs');
const path=require('node:path');
const http=require('node:http');
const puppeteer=require('puppeteer-core');

async function run() {
  const root=process.argv[2];
  const server=http.createServer((req,res)=>{
    const file=path.join(root,new URL(req.url,'http://localhost').pathname);
    const mime={'.js':'text/javascript','.json':'application/json','.html':'text/html','.css':'text/css','.wav':'audio/wav'};
    const target=file===root || file===root+'/'?path.join(root,'index.html'):file;
    if(!fs.existsSync(target)){res.writeHead(404);res.end();return;}
    const size=fs.statSync(target).size;
    res.writeHead(200,{'Content-Type':mime[path.extname(target)]||'application/octet-stream','Content-Length':size});
    fs.createReadStream(target).pipe(res);
  });
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  let browser;
  try {
    browser=await puppeteer.launch({executablePath:process.env.CHROME_BIN||'/usr/bin/google-chrome',headless:true,
      args:['--no-sandbox','--disable-dev-shm-usage','--password-store=basic','--autoplay-policy=no-user-gesture-required']});
    const page=await browser.newPage();
    const errors=[];page.on('pageerror',error=>errors.push(error.message));
    await page.evaluateOnNewDocument(()=>{
      const connect=AudioNode.prototype.connect;
      AudioNode.prototype.connect=function(dest,...rest){
        const result=connect.call(this,dest,...rest);
        if(dest===this.context.destination){
          const analyser=this.context.createAnalyser();
          connect.call(this,analyser);
          window.level=()=>{
            const samples=new Float32Array(analyser.fftSize);
            analyser.getFloatTimeDomainData(samples);
            return Math.max(...samples.map(Math.abs));
          };
        }
        return result;
      };
    });
    await page.goto('http://127.0.0.1:'+server.address().port);
    await page.waitForSelector('#play:enabled');
    assert.equal(await page.$eval('#count',e=>e.textContent),'2 songs');
    await page.select('#review-filter','retained');
    assert.deepEqual(await page.$$eval('.entry',rows=>rows.map(r=>r.dataset.id)),['other']);
    await page.select('#review-filter','updated');
    assert.deepEqual(await page.$$eval('.entry',rows=>rows.map(r=>r.dataset.id)),['firework-test']);
    await page.select('#review-filter','');
    await page.click('#compared');
    assert.equal(await page.$eval('#count',e=>e.textContent),'1 songs');
    // Switch while the initial MIDI download is still in flight.
    await page.setRequestInterception(true);
    let stalled, entered;
    const waiting=new Promise(resolve=>{entered=resolve;});
    page.on('request',req=>{
      if(req.url().endsWith('.mid')&&!stalled){stalled=req;entered();}else req.continue();
    });
    await page.click('#play');await waiting;
    await page.click('#versions button:nth-child(2)');
    await stalled.continue();
    await page.waitForFunction(()=>window.level?.()>.004);
    await page.click('#versions button:first-child');
    await page.waitForFunction(()=>!document.querySelector('#play').disabled&&document.querySelector('#play').textContent.includes('Pause'));

    await page.click('#chorus');
    await page.click('#versions button:nth-child(2)');
    await page.waitForFunction(()=>document.querySelector('#play').textContent.includes('Pause')&&+document.querySelector('#seek').value>=2);
    await page.click('#parts button');
    assert.equal(await page.$eval('#parts button',e=>e.getAttribute('aria-pressed')),'true');
    await page.select('#speed','1.25');
    await page.click('#loop');
    await page.waitForFunction(()=>document.querySelector('#loop').getAttribute('aria-pressed')==='true');
    await page.click('#recording');
    await page.waitForFunction(()=>document.querySelector('#play').textContent.includes('Pause')&&document.querySelector('#recording').textContent.includes('Return'));
    const at=await page.$eval('#seek',e=>Number(e.value));
    assert.ok(at>=1.95&&at<5,'recording shares the MIDI playhead');
    await page.click('#recording');
    await page.waitForFunction(()=>document.querySelector('#play').textContent.includes('Pause')&&window.level?.()>.001);
    await page.select('#cut','main');
    await page.waitForFunction(()=>document.querySelector('#play').textContent.includes('Play')&&+document.querySelector('#seek').value<.1);
    await page.click('#compared');await page.type('#search','Another');
    await page.click('.entry');
    await page.waitForFunction(()=>document.querySelector('#title').textContent==='Second song');
    assert.deepEqual(errors,[]);
    console.log('Passed browser playback, audible MIDI, same-position comparisons, solo, loop, recording and library navigation.');
  } finally {
    if(browser)await browser.close();
    await new Promise(resolve=>server.close(resolve));
  }
}
run().catch(err=>{console.error(err);process.exitCode=1;});
