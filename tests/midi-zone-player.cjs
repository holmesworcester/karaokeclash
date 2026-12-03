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
      const playMedia=HTMLMediaElement.prototype.play;
      HTMLMediaElement.prototype.play=function(...args){
        window.lastPlayedReference=this.src;
        return playMedia.apply(this,args);
      };
      const connect=AudioNode.prototype.connect;
      AudioNode.prototype.connect=function(dest,...rest){
        const result=connect.call(this,dest,...rest);
        if(dest===this.context.destination){
          const analyser=this.context.createAnalyser();
          connect.call(this,analyser);
          window.spectrum=()=>{
            const bins=new Float32Array(analyser.frequencyBinCount);
            analyser.getFloatFrequencyData(bins);
            return Array.from(bins.slice(5,160),v=>10**(v/20));
          };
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
    assert.equal(await page.$eval('#results li a', e=>e.href),'https://example.org/score');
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

    assert.equal(await page.$eval('#sound',e=>e.value),'vox');
    async function spectrum(){
      return page.evaluate(async()=>{
        const sum=window.spectrum().map(()=>0);
        for(let i=0;i<18;i++){
          await new Promise(r=>setTimeout(r,28));
          window.spectrum().forEach((x,k)=>sum[k]+=x);
        }
        const total=sum.reduce((a,b)=>a+b);
        return sum.map(x=>x/total);
      });
    }
    const vox=await spectrum();
    await page.select('#sound','written');
    const piano=await spectrum();
    assert.ok(vox.reduce((v,x,i)=>v+Math.abs(x-piano[i]),0)>.20,'voice and piano sound different across written program changes');
    await page.select('#sound','vox');
    await page.click('#play');
    for(const [t,label] of [[0,'Pickup'],[.25,'Bar 1 · Beat 1'],[1.9,'Bar 2 · Beat 3'],[2.5,'Bar 3 · Beat 1']]){
      await page.$eval('#seek',(e,t)=>{e.value=t;e.dispatchEvent(new Event('input'));},t);
      assert.equal(await page.$eval('#bar',e=>e.textContent),label);
    }
    await page.$eval('#seek',e=>{e.value=.55;e.dispatchEvent(new Event('input'));});
    await page.click('#loop');await page.click('#play');
    // Four measured bars from .55 end at 4.8 after crossing the longer second bar.
    const edge=await page.evaluate(()=>new Promise((resolve,reject)=>{
      let highest=0;
      const timer=setInterval(()=>{
        const t=Number(document.querySelector('#seek').value);
        if(highest>3&&t<1){clearInterval(timer);clearTimeout(timeout);resolve(highest);}
        highest=Math.max(t,highest);
      },12);
      const timeout=setTimeout(()=>{clearInterval(timer);reject(Error('Four-bar loop never returned'));},8500);
    }));
    assert.ok(edge>=4.68&&edge<4.85,'loop follows the measured fourth downbeat');
    await page.click('#loop');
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
    await page.click('#versions button:nth-child(3)');
    await page.waitForSelector('button[aria-label="Solo Backing vocals"]');
    assert.equal(await page.$eval('#recording',e=>e.textContent),'Hear backing and vocals');
    await page.click('button[aria-label="Solo Backing vocals"]');
    assert.equal(await page.$eval('#parts [aria-pressed="true"]',e=>e.dataset.channel),'1');
    await page.click('#play');
    await page.waitForFunction(()=>window.level?.()>.004);
    await page.click('#play');
    await page.click('#recording');
    await page.waitForFunction(()=>window.lastPlayedReference?.endsWith('/assets/vocal-source.wav')&&document.querySelector('#recording').textContent==='Return to MIDI');
    await page.click('#recording');
    await page.click('#versions button:first-child');
    await page.waitForFunction(()=>document.querySelector('#recording').textContent==='Hear recording');
    await page.click('#compared');await page.type('#search','Another');
    await page.click('.entry');
    await page.waitForFunction(()=>document.querySelector('#title').textContent==='Second song');
    await page.waitForFunction(()=>+document.querySelector('#seek').value===1.5);
    await page.select('#cut','main');
    await page.waitForFunction(()=>+document.querySelector('#seek').value===0);
    assert.deepEqual(errors,[]);
    console.log('Passed browser playback, audible MIDI, same-position comparisons, solo, loop, recording and library navigation.');
  } finally {
    if(browser)await browser.close();
    await new Promise(resolve=>server.close(resolve));
  }
}
run().catch(err=>{console.error(err);process.exitCode=1;});
