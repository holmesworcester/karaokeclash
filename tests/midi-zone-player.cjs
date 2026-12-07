const {strict: assert}=require('node:assert');
const fs=require('node:fs');
const path=require('node:path');
const http=require('node:http');
const puppeteer=require('puppeteer-core');

async function run() {
  const root=process.argv[2];
  let approvalPort;
  const server=http.createServer((req,res)=>{
    if(req.url==='/beat-approvals/'){
      const forward=http.request({host:'127.0.0.1',port:approvalPort,path:'/',method:req.method,headers:req.headers},up=>{
        res.writeHead(up.statusCode,up.headers);up.pipe(res);
      });
      req.pipe(forward);return;
    }
    const file=path.join(root,new URL(req.url,'http://localhost').pathname);
    const mime={'.js':'text/javascript','.json':'application/json','.html':'text/html','.css':'text/css','.wav':'audio/wav'};
    const target=file===root || file===root+'/'?path.join(root,'index.html'):file;
    if(!fs.existsSync(target)){res.writeHead(404);res.end();return;}
    const size=fs.statSync(target).size;
    res.writeHead(200,{'Content-Type':mime[path.extname(target)]||'application/octet-stream','Content-Length':size});
    fs.createReadStream(target).pipe(res);
  });
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const base='http://127.0.0.1:'+server.address().port;
  const service=require('node:child_process').spawn('/usr/bin/python3',[
    process.env.BEAT_APPROVAL_SERVER,root,path.join(__dirname,'approvals.sqlite3'),'--port','0','--origin',base]);
  let browser;
  try {
    approvalPort=await new Promise((resolve,reject)=>{
      service.stdout.once('data',data=>resolve(Number(data.toString().trim())));
      service.once('exit',code=>reject(Error('Approval service exited: '+code)));
    });
    browser=await puppeteer.launch({executablePath:process.env.CHROME_BIN||'/usr/bin/google-chrome',headless:true,
      args:['--no-sandbox','--disable-dev-shm-usage','--password-store=basic','--autoplay-policy=no-user-gesture-required']});
    const beats=await browser.newPage();
    await beats.goto(base+'/?beat=ambiguous');
    await beats.waitForSelector('#play:enabled');
    assert.equal(await beats.$('#cut'),null);
    assert.deepEqual(await beats.$$eval('#lyric-sections button',bs=>bs.map(b=>b.dataset.cutId||b.dataset.sectionIndex)),['full','main','0','1']);
    assert.equal(await beats.$$eval('#library .entry',rows=>rows.length),1);
    assert.match(await beats.$eval('#library .entry',e=>e.textContent),/Beat ambiguous/);
    assert.equal(await beats.$eval('#lyric-sections [aria-current=true]',e=>e.dataset.cutId),'main');
    assert.match(await beats.$eval('#lyric-sections [aria-current=true]',e=>e.textContent),/Beat ambiguous/);
    assert.equal(await beats.$eval('#beat-note',e=>e.hidden),false);
    await beats.click('#approve-beat');
    await beats.waitForFunction(()=>document.querySelector('#approval-state').textContent==='Beat approved');
    assert.equal(await beats.$eval('#beat-note',e=>e.hidden),true);
    const independent=await browser.createBrowserContext();
    const second=await independent.newPage();
    await second.goto(base+'/?cut=main#firework-test');
    await second.waitForSelector('#approve-beat:enabled');
    assert.equal(await second.$eval('#approve-beat',e=>e.textContent),'Undo beat approval');
    await second.click('#lyric-sections [data-cut-id="full"]');
    assert.equal(await second.$eval('#approve-beat',e=>e.textContent),'Approve beat');
    // A newly published grid must not inherit a decision made about earlier bar boundaries.
    const bookFile=path.join(root,'songs/firework-test.json');
    const original=fs.readFileSync(bookFile,'utf8');
    const updated=JSON.parse(original);
    updated.cuts.find(c=>c.id==='main').bars[2]+=.05;
    fs.writeFileSync(bookFile,JSON.stringify(updated));
    try{
      await second.reload();
      await second.waitForSelector('#approve-beat:enabled');
      assert.equal(await second.$eval('#approve-beat',e=>e.textContent),'Approve beat');
      await beats.click('#approve-beat');
      await beats.waitForFunction(()=>document.querySelector('#approval-state').textContent.includes('409'));
    }finally{fs.writeFileSync(bookFile,original);}
    await independent.close();
    await beats.click('#approve-beat');
    await beats.waitForFunction(()=>!document.querySelector('#beat-note').hidden);
    await beats.click('#lyric-sections [data-cut-id="full"]');
    assert.equal(await beats.$eval('#beat-note',e=>e.hidden),true);
    assert.doesNotMatch(await beats.$eval('#lyric-sections [aria-current=true]',e=>e.textContent),/Beat ambiguous/);
    await beats.click('#beat-ambiguous');
    assert.equal(await beats.$$eval('#library .entry',rows=>rows.length),2);
    await beats.click('#beat-ambiguous');
    await beats.waitForFunction(()=>document.querySelector('#lyric-sections [aria-current=true]')?.dataset.cutId==='main');
    await beats.type('#search','Second');
    assert.equal(await beats.$eval('#library',e=>e.textContent),'No matching songs.');
    await beats.close();
    const saved=await browser.newPage();
    await saved.setJavaScriptEnabled(false);
    await saved.goto(base+'/patterns/firework-test.html#main-2');
    const exported=JSON.parse(fs.readFileSync(path.join(root,'songs/firework-test.json')));
    for(const cut of exported.cuts){
      for(const version of cut.versions){
        assert.ok(Array.isArray(version.patterns));
        const section='#'+cut.id+'-'+version.id;
        assert.equal(await saved.$$eval(section+' tbody tr',rows=>rows.length),version.patterns.length+version.groupPatterns.length);
      }
    }
    const deepLink=await saved.$eval('#main-2 a',a=>a.href);
    assert.equal(new URL(deepLink).searchParams.get('view'),'patterns');
    const guide=await saved.$eval('a[href="guide.html"]',a=>a.href);
    assert.equal((await saved.goto(guide)).status(),200);
    assert.equal(await saved.$eval('#export h2',e=>e.textContent),'Where matching belongs in export');
    const preview=await browser.newPage();
    await preview.setRequestInterception(true);
    let notes;
    preview.on('request',req=>{
      if(req.url().includes('/assets/')&&req.url().endsWith('.json'))notes=req;
      else req.continue();
    });
    await preview.goto(deepLink,{waitUntil:'domcontentloaded'});
    await preview.waitForSelector('.pattern-row');
    assert.equal(await preview.$eval('#lyric-sections [aria-current=true]',e=>e.dataset.cutId),'main');
    assert.equal(await preview.$eval('#variant-title',e=>e.textContent),'Dettato · with vocals');
    assert.equal(await preview.$eval('.pattern-row button',e=>e.disabled),true);
    assert.equal(await preview.$eval('#pattern-part',e=>e.value),'lead');
    const lengths=await preview.$$eval('.pattern-row',rows=>rows.map(row=>{
      if(!row.querySelector('strong').textContent.includes('Lead vocal melody'))throw Error('Missing lead part');
      return parseInt(row.querySelector('small').textContent);
    }));
    assert.ok(new Set(lengths).size>1);
    assert.deepEqual(lengths,[...lengths].sort((a,b)=>b-a));
    await preview.select('#pattern-part','accompaniment');
    assert.deepEqual(await preview.$$eval('.pattern-row strong',rows=>[...new Set(rows.map(e=>e.textContent.split(' · ')[0]))]),['Keys']);
    await notes.continue();
    await preview.waitForSelector('.pattern-row button:enabled');
    await saved.close();await preview.close();
    const page=await browser.newPage();
    const errors=[];page.on('pageerror',error=>errors.push(error.message));
    await page.evaluateOnNewDocument(()=>{
      // Record the program each synth channel reports, as the worklet itself announces it.
      window.programs={};
      const Worklet=window.AudioWorkletNode;
      window.AudioWorkletNode=class extends Worklet{
        constructor(...args){
          super(...args);
          this.port.addEventListener('message',e=>{
            for(const m of [].concat(e.data)){
              if(m?.type==='eventCall'&&m.data?.type==='programChange')window.programs[m.data.data.channel]=m.data.data.program;
            }
          });
        }
      };
      const playMedia=HTMLMediaElement.prototype.play;
      HTMLMediaElement.prototype.play=function(...args){
        window.lastPlayedReference=this.src;
        window.referencePlayer=this;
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
    await page.waitForSelector('#patterns .pattern-row button',{visible:true});
    assert.equal(await page.$('#patterns summary'),null);
    assert.equal(await page.$eval('#patterns .pattern-row select',e=>e.selectedOptions[0].text.startsWith('Bar ')),true);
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

    // A browser with no saved choice plays Keys on piano and Bass on fingered bass, as written.
    assert.equal(await page.$eval('#sound',e=>e.value),'written');
    const programs=expected=>page.waitForFunction(expected=>Object.entries(expected).every(
      ([channel,program])=>window.programs[channel]===program),{timeout:5000,polling:20},expected);
    await programs({0:0,1:33});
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
    const piano=await spectrum();
    await page.select('#sound','vox');
    await programs({0:54,1:54});
    const vox=await spectrum();
    assert.ok(vox.reduce((v,x,i)=>v+Math.abs(x-piano[i]),0)>.20,'voice and piano sound different across written program changes');
    // All parts has no sung part, so the lead-vocal choice restores both written programs mid-playback.
    await page.select('#sound','lead');
    await programs({0:0,1:33});
    const reopened=await browser.newPage();
    await reopened.goto(base);
    await reopened.waitForSelector('#play:enabled');
    assert.equal(await reopened.$eval('#sound',e=>e.value),'lead','the sound choice survives a reload');
    await reopened.close();
    await page.click('#play');
    for(const [t,label] of [[0,'Pickup'],[.25,'Bar 1 · Beat 1'],[1.9,'Bar 2 · Beat 3'],[2.5,'Bar 3 · Beat 1']]){
      await page.$eval('#seek',(e,t)=>{e.value=t;e.dispatchEvent(new Event('input'));},t);
      assert.equal(await page.$eval('#bar',e=>e.textContent),label);
    }
    const builderLink=new URL(await page.$eval('#open-builder',e=>e.href));
    assert.equal(builderLink.pathname,'/builder/');
    assert.equal(builderLink.searchParams.get('song'),'firework-test');
    assert.equal(builderLink.searchParams.get('bar'),'3');
    assert.equal(Number(builderLink.searchParams.get('time')),2.5);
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
    assert.ok(at>=1.95&&at<5,'recording shares the MIDI playhead: '+at);
    await page.click('#recording');
    await page.waitForFunction(()=>document.querySelector('#play').textContent.includes('Pause')&&window.level?.()>.001);
    await page.click('#lyric-sections [data-cut-id="main"]');
    await page.waitForSelector('#lyric-sections [data-cut-id="main"][aria-pressed=true]');
    assert.equal(await page.$eval('#variant-title',e=>e.textContent),'Raw extraction');
    await page.click('#lyric-sections [data-cut-id="main"]');
    await page.click('#versions button:nth-child(3)');
    await page.waitForSelector('button[aria-label="Solo Backing vocals"]');
    assert.equal(await page.$eval('#recording',e=>e.textContent),'Hear backing and vocals');
    await page.click('button[aria-label="Solo Backing vocals"]');
    assert.equal(await page.$eval('#parts [aria-pressed="true"]',e=>e.dataset.channel),'1');
    await page.click('#play');
    await page.waitForFunction(()=>window.level?.()>.004);
    // Only the lead vocal melody takes Synth Vox. Keys and the choir keep their written programs.
    await programs({0:0,1:52,2:54});
    await page.click('button[aria-label="Solo Lead vocal melody"]');
    const sungVox=await spectrum();
    await page.select('#sound','written');
    await programs({0:0,1:52,2:0});
    const sungWritten=await spectrum();
    assert.ok(sungVox.reduce((v,x,i)=>v+Math.abs(x-sungWritten[i]),0)>.20,'the lead melody changes sound when Synth Vox is applied to it alone');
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
    const full='#pattern-section-buttons [data-cut-id="full"]';
    await page.waitForSelector(full+':enabled');
    assert.match(await page.$eval(full,b=>b.textContent),/Loop Full song/);
    await page.click(full);
    // The reviewed entrance is at 1.5 s, between downbeats. The first playable one is 2.5 s.
    await page.waitForFunction(()=>+document.querySelector('#seek').value>=2.5 &&
      +document.querySelector('#seek').value<2.8 && window.level?.()>.001);
    await page.$eval('#seek',e=>{e.value=7.7;e.dispatchEvent(new Event('input'));});
    await page.waitForFunction(()=>+document.querySelector('#seek').value>=2.5 &&
      +document.querySelector('#seek').value<2.8);
    await page.click(full);
    await page.click('#lyric-sections [data-cut-id="main"]');
    await page.waitForSelector('#lyric-sections [data-cut-id="main"][aria-pressed=true]');
    await page.waitForSelector('.pattern-row');
    assert.equal(await page.$eval('#pattern-part',e=>e.value),'accompaniment');
    const row='.pattern-row:first-child';
    await page.select('#pattern-part','groups');
    assert.match(await page.$eval(row+' strong',e=>e.textContent),/Keys \+ Bass/);
    assert.match(await page.$eval(row+' canvas',e=>e.getAttribute('aria-label')),/Keys, Bass/);
    const occurrences=await page.$$eval(row+' option',options=>options.map(o=>o.value));
    assert.ok(occurrences.length>=2);
    assert.equal(await page.$$eval(row+' .pattern-strip i',marks=>marks.length),occurrences.length);
    await page.select(row+' select',occurrences[1]);
    await page.waitForFunction(()=>window.level?.()>.004 && document.querySelector('#loop').textContent==='Loop phrase');
    assert.equal(await page.$eval('#parts button',e=>e.getAttribute('aria-pressed')),'true');
    assert.equal(await page.$$eval('#parts button[aria-pressed=true]',els=>els.length),2);
    const start=[-.75,.25,1.25,2.5,3.5,4.5,5.5,6.5,7.5][Number(occurrences[1])];
    await page.waitForFunction(start=>{
      const t=Number(document.querySelector('#seek').value);
      if(t>start+.7)window.reachedPhraseEnd=true;
      return window.reachedPhraseEnd && t>=start-.01 && t<start+.15;
    },{timeout:5000,polling:20},start);
    await page.click(row+' button');
    assert.equal(await page.$eval('#loop',e=>e.textContent),'Loop 4 bars');
    assert.deepEqual(await page.$$eval('#lyric-sections button',bs=>bs.map(b=>b.dataset.cutId)),['full','main']);
    await page.click('#search',{clickCount:3});await page.keyboard.press('Backspace');
    await page.click('.entry[data-id="firework-test"]');
    await page.waitForSelector('#lyric-sections [data-section-index="1"]:enabled');
    await page.click('#lyric-sections [data-cut-id="full"]');
    await page.waitForFunction(()=>+document.querySelector('#seek').value>=.25 &&
      +document.querySelector('#seek').value<.55 && window.level?.()>.001);
    await page.click('#lyric-sections [data-cut-id="full"]');
    await page.click('#parts button');
    await page.click('#pattern-section-buttons [data-section-index="1"]');
    assert.equal(await page.$$eval('#parts button[aria-pressed=true]',buttons=>buttons.length),0);
    await page.waitForFunction(()=>document.querySelector('#karaoke .current-word')?.textContent==='Note');
    await page.waitForFunction(()=>document.querySelector('#karaoke .current-word')?.textContent==='Come');
    await page.click('#lyric-sheet h3:last-of-type button');
    assert.equal(await page.$eval('#pattern-section-buttons [data-section-index="1"]',b=>b.getAttribute('aria-pressed')),'false');
    await page.click('#lyric-sheet h3:last-of-type button');
    await page.waitForFunction(()=>document.querySelector('#karaoke .current-word')?.textContent==='back');
    await page.waitForFunction(()=>document.querySelector('#karaoke .current-word')?.textContent==='Come');
    assert.equal(await page.$eval('#loop',e=>e.textContent),'Loop section');
    assert.equal(await page.$eval('#lyric-sections [data-section-index="1"]',e=>e.getAttribute('aria-pressed')),'true');
    // A lyric inside the chorus cues its own timestamp, then wraps to the chorus entrance.
    await page.click('#lyric-sheet > button:last-child');
    await page.waitForFunction(()=>document.querySelector('#karaoke .current-word')?.textContent==='Note' &&
      +document.querySelector('#seek').value>=3.9);
    await page.waitForFunction(()=>document.querySelector('#karaoke .current-word')?.textContent==='Come');
    await page.click('#lyric-sections [data-section-index="1"]');
    // Keep the same chorus on the recording and while scrubbing near its final downbeat.
    await page.click('#recording');
    await page.waitForFunction(()=>document.querySelector('#recording').textContent==='Return to MIDI');
    await page.$eval('#seek',e=>{e.value=5.33;e.dispatchEvent(new Event('input'));});
    await page.waitForFunction(()=>+document.querySelector('#seek').value>=1.25 &&
      +document.querySelector('#seek').value<1.7 && document.querySelector('#karaoke .current-word')?.textContent==='Come');
    assert.equal(await page.$eval('#lyric-sections [data-section-index="1"]',e=>e.getAttribute('aria-pressed')),'true');
    // A background tab can keep playing audio while its animation frames are suspended.
    await page.evaluate(()=>{
      window.resumeFrames=window.requestAnimationFrame;
      window.requestAnimationFrame=callback=>{window.pendingFrame=callback;return 0;};
    });
    await new Promise(resolve=>setTimeout(resolve,100));
    await page.$eval('#seek',e=>{e.value=5.33;e.dispatchEvent(new Event('input'));});
    await page.waitForFunction(()=>window.referencePlayer.currentTime>=1.25 &&
      window.referencePlayer.currentTime<1.7,{polling:20,timeout:2500});
    await page.evaluate(()=>{
      window.requestAnimationFrame=window.resumeFrames;
      if(window.pendingFrame)requestAnimationFrame(window.pendingFrame);
    });
    await page.click('#recording');
    await page.click('#versions button:nth-child(2)');
    await page.waitForSelector('#play:enabled');
    assert.equal(await page.$eval('#loop',e=>e.textContent),'Loop section');
    await page.$eval('#seek',e=>{e.value=5.33;e.dispatchEvent(new Event('input'));});
    await page.waitForFunction(()=>document.querySelector('#karaoke .current-word')?.textContent==='Come');
    await page.select('#practice-size','line');
    await page.click('#snap-lines');
    await page.waitForFunction(()=>document.querySelector('#karaoke .current-word')?.textContent==='back');
    await page.waitForFunction(()=>document.querySelector('#karaoke .current-word')?.textContent==='Come');
    await page.select('#practice-size','four');
    assert.equal(await page.$eval('#loop',e=>e.textContent),'Loop 4 lines');
    await page.waitForFunction(()=>document.querySelector('#karaoke .current-word')?.textContent==='Note');
    await page.waitForFunction(()=>document.querySelector('#karaoke .current-word')?.textContent==='Come');
    await page.click('#lyric-sheet > button:nth-last-child(2)');
    assert.equal(await page.$eval('#loop',e=>e.textContent),'Loop 2 lines');
    await page.waitForFunction(()=>document.querySelector('#karaoke .current-word')?.textContent==='This');
    await page.select('#practice-bar','5');
    assert.equal(await page.$eval('#loop',e=>e.textContent),'Loop bar');
    await page.waitForFunction(()=>document.querySelector('#bar').textContent==='Bar 5 · Beat 2');
    await page.waitForFunction(()=>document.querySelector('#bar').textContent==='Bar 5 · Beat 1');
    assert.deepEqual(errors,[]);
    console.log('Passed browser playback, audible MIDI, same-position comparisons, solo, loop, recording and library navigation.');
  } finally {
    service.kill();
    if(browser)await browser.close();
    await new Promise(resolve=>server.close(resolve));
  }
}
run().catch(err=>{console.error(err);process.exitCode=1;});
