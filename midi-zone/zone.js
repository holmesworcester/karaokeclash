import {Sequencer, WorkletSynthesizer} from 'spessasynth_lib';
const el = id => document.getElementById(id);
const make = (tag, text) => Object.assign(document.createElement(tag), {textContent: text});
const colors = ['#ffa582','#94d5b0','#a4c7ff','#e1be88','#c4a7ee','#74c9cc','#f7c47d','#b1c984'];
const timeLabel = t => Math.floor(Math.max(0,t)/60)+':'+String(Math.floor(Math.max(0,t)%60)).padStart(2,'0');
let catalog=[],song,cut,version,tracks=[],engine,context,sequencer,loadedAsset;
let sound,soloChannel=null,loopFrom=0;
let generation=0, requestId=0, audioQueue=Promise.resolve(), playing=false, wantPlay=false, recorded=false, position=0, loop=false, lastDraw=0;
const reference=new Audio();
reference.preload='metadata';
async function fetchOK(url, method){
  const response=await fetch(url);
  if(!response.ok)throw Error('Could not load '+url+' ('+response.status+')');
  return response[method]();
}
function message(text){el('state').textContent=text;}
function failure(err){wantPlay=false;playing=false;el('play').textContent='▶ Play';message(err.message);}
function now(){return playing ? (recorded ? reference.currentTime : sequencer?.currentTime ?? position) : position;}
function stop(){
  position=now();wantPlay=false;playing=false;requestId++;
  if(sequencer&&!sequencer.paused)sequencer.pause();
  reference.pause();el('play').textContent='▶ Play';
}
function seek(seconds){
  position=Math.max(0,Math.min(cut?.seconds||0,seconds));
  if(sequencer&&loadedAsset===version?.asset)sequencer.currentTime=position;
  if(reference.readyState)reference.currentTime=position;
  el('seek').value=position;draw();
}
async function initEngine(){
  if(!engine){
    context=new AudioContext();
    engine=(async()=>{
      await context.audioWorklet.addModule('./processor.js');
      const synth=new WorkletSynthesizer(context);
      sound=synth;
      synth.connect(context.destination);
      await synth.soundBankManager.addSoundBank(await fetchOK('./soundfont.sf2','arrayBuffer'),'gm');
      await synth.isReady;
      const seq=new Sequencer(synth,{skipToFirstNoteOn:false});
      seq.loopCount=0;seq.skipToFirstNoteOn=false;
      return seq;
    })().catch(e=>{engine=null;throw e;});
  }
  await context.resume();
  return engine;
}
async function play(){
  if(!cut||!version)return;
  const id=++requestId, target=version;
  wantPlay=true;el('play').textContent='Ⅱ Pause';
  if(position>=cut.seconds-.09)position=0;
  if(!recorded&&target.range&&(position<target.range[0]||position>=target.range[1]))position=target.range[0];
  message('Loading audio…');
  try{
    if(recorded){
      reference.currentTime=position; reference.playbackRate=Number(el('speed').value);await reference.play();
    }else{
      const seq=await initEngine();sequencer=seq;
      if(id!==requestId)return;
      const work=audioQueue.catch(()=>{}).then(async()=>{
        if(id!==requestId||loadedAsset===target.asset)return;
        const bytes=await fetchOK('./assets/'+target.asset+'.mid','arrayBuffer');
        if(id!==requestId)return;
        await new Promise((resolve,reject)=>{
          const key='load-'+id;
          const timer=setTimeout(()=>{seq.eventHandler.removeEvent('songChange',key);reject(Error('MIDI loading timed out'));},15000);
          seq.eventHandler.addEvent('songChange',key,()=>{clearTimeout(timer);seq.eventHandler.removeEvent('songChange',key);resolve();});
          seq.loadNewSongList([{binary:bytes,fileName:target.label+'.mid'}]);
        });
        loadedAsset=target.asset;
      });
      audioQueue=work;await work;if(id!==requestId)return;
      applyVoice();applySolo();
      seq.currentTime=position;seq.playbackRate=Number(el('speed').value);seq.play();
    }
    if(id!==requestId)return;
    playing=true;el('play').textContent='Ⅱ Pause';message('');
  }catch(err){if(id===requestId)failure(err);}
}
function applyVoice(){
  if(!sound)return;
  const vox=el('sound').value==='vox';
  for(const [i,channel] of sound.midiChannels.entries()){
    if(i%16===9)continue;
    channel.setSystemParameter('presetLock',false);
    if(vox){
      sound.programChange(i,54); // GM Synth Voice
      channel.setSystemParameter('presetLock',true);
    }else{
      const part=tracks.find(p=>p.channel===i);
      if(part)sound.programChange(i,part.program??0);
    }
  }
}
function barPosition(t){
  const bars=cut.bars, i=Math.min(bars.length-2,Math.max(0,bars.findLastIndex(b=>b<=t)));
  return i+(t-bars[i])/(bars[i+1]-bars[i]);
}
function barTime(phase){
  const bars=cut.bars,i=Math.min(bars.length-2,Math.max(0,Math.floor(phase)));
  return bars[i]+(phase-i)*(bars[i+1]-bars[i]);
}
function applySolo(){
  if(sound)for(let i=0;i<sound.midiChannels.length;i++)sound.midiChannels[i].setSystemParameter('isMuted',soloChannel!==null&&i!==soloChannel);
  for(const b of document.querySelectorAll('#parts button'))b.setAttribute('aria-pressed',String(Number(b.dataset.channel)===soloChannel));
}
function draw(){
  const canvas=el('roll'), g=canvas.getContext('2d'), w=canvas.clientWidth, h=canvas.clientHeight;
  if(!w||!h||!cut)return;
  const dpr=window.devicePixelRatio||1;
  if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);}
  g.setTransform(dpr,0,0,dpr,0,0);g.fillStyle='#223530';g.fillRect(0,0,w,h);
  const t=now(), span=Math.min(14,cut.seconds),left=Math.max(0,Math.min(cut.seconds-span,t-span*.23));
  const x=s=>(s-left)*w/span;const y=k=>h-8-(k-rollLo)*(h-15)/(rollHi-rollLo+1);
  g.strokeStyle='#354c42';g.lineWidth=1;
  for(let k=Math.ceil(rollLo/12)*12;k<=rollHi;k+=12){
    g.beginPath();g.moveTo(0,y(k));g.lineTo(w,y(k));g.stroke();
  }
  const phase=barPosition(t), number=cut.firstBar+Math.floor(phase);
  const beat=1+Math.floor((phase-Math.floor(phase))*4);
  el('bar').textContent=number<1?'Pickup':'Bar '+number+' · Beat '+beat;
  for(let q=Math.ceil(barPosition(left)*4);q<=Math.floor(barPosition(left+span)*4);q++){
    const xx=Math.round(x(barTime(q/4)))+.5,down=q%4===0;
    g.strokeStyle=down?'#789181':'#34483e';g.beginPath();g.moveTo(xx,0);g.lineTo(xx,h);g.stroke();
    const n=cut.firstBar+q/4;
    if(down&&n>0){g.fillStyle='#c2d3c5';g.fillText(String(n),xx+3,12);}
  }
  tracks.forEach((p,i)=>{
    g.fillStyle=colors[i%colors.length];const min=left*1000,max=(left+span)*1000;
    for(const [a,b,k] of p.notes){if(a>max)break;if(b<min)continue;
      g.fillRect(Math.max(0,x(a/1000)),y(k),Math.max(2,x(Math.min(b,max)/1000)-Math.max(0,x(a/1000))-1),Math.max(2,(h-15)/(rollHi-rollLo+1)-.6));}
  });
  g.fillStyle='#f9f4d8';g.fillRect(Math.min(w-2,x(t)),0,2,h);
  el('time').textContent=timeLabel(t)+' / '+timeLabel(cut.seconds);
  if(document.activeElement!==el('seek')||playing)el('seek').value=t;
}
let rollLo=40,rollHi=80;
function loopEnd(){
  return barTime(barPosition(loopFrom)+4);
}
function userSeek(t){seek(t);if(loop)loopFrom=position;}
function animation(stamp){
  if(playing&&stamp-lastDraw>45){
    const t=now(),end=!recorded&&version.range?version.range[1]:cut.seconds;
    if(loop&&t>=Math.min(end,loopEnd())){const length=Math.min(end,loopEnd())-loopFrom;seek(length>0?loopFrom+(t-loopFrom)%length:loopFrom);if(!recorded&&sequencer.paused)play();}
    else if(t>=end-.06||(!recorded&&sequencer?.paused)||recorded&&reference.ended){
      stop();if(loop){seek(loopFrom);play();}else seek(end);
    }else draw();lastDraw=stamp;
  }
  requestAnimationFrame(animation);
}
function library(){
  const query=el('search').value.toLocaleLowerCase();
  const status=el('review-filter').value;
  const filtered=catalog.filter(s=>(!status||s.review===status)&&(!el('compared').checked||s.compared)&&(s.title+' '+s.artist).toLocaleLowerCase().includes(query));
  el('count').textContent=filtered.length+' songs';const nav=el('library');nav.replaceChildren();
  for(const s of filtered){
    const b=make('button','');b.className='entry';b.dataset.id=s.id;b.setAttribute('aria-current',String(s.id===song?.id));
    b.append(make('b',s.title),make('small',s.artist));b.onclick=()=>selectSong(s.id).catch(failure);nav.append(b);
  }
  if(!filtered.length)nav.append(make('p','No matching songs.'));
}
async function selectSong(id){
  stop();const gen=++generation;el('play').disabled=true;
  const s=await fetchOK('./songs/'+encodeURIComponent(id)+'.json','json');if(gen!==generation)return;
  song=s;history.replaceState(null,'','#'+s.id);library();el('artist').textContent=s.artist;el('title').textContent=s.title;document.title=s.title+' · MIDI Zone';
  el('cut').replaceChildren();for(const c of s.cuts){const option=make('option',c.label);option.value=c.id;el('cut').append(option);}
  await selectCut(s.cuts.find(c=>c.id==='full')||s.cuts[0]);
}
async function selectCut(c){
  stop();cut=c;loop=false;loopFrom=0;el('loop').setAttribute('aria-pressed','false');recorded=false;el('sound').disabled=false;el('cut').value=c.id;position=c.musicStart||0;loopFrom=position;
  if(!c.bars||c.bars.length<2)c.bars=[0,240/c.bpm];
  c.firstBar??=1;
  el('tempo').textContent=c.bpm+' BPM';el('seek').max=c.seconds;
  el('chorus').hidden=!c.chorus;
  el('analysis').hidden=!c.measures?.length&&!c.findings?.length&&!c.leadCheck?.length&&!c.sources?.length;
  const results=el('results');results.replaceChildren();
  for(const text of c.findings||[])results.append(make('p',text));
  if(c.sources?.length){
    const list=make('ul');
    for(const source of c.sources){
      const url=new URL(source.url,document.baseURI);
      if(!['https:','http:'].includes(url.protocol))continue;
      const link=make('a',source.title);link.href=url.href;link.target='_blank';link.rel='noreferrer';
      const item=make('li');item.append(link);list.append(item);
    }
    if(list.childElementCount)results.append(make('h3','Arrangement references'),list);
  }
  if(c.measures?.length){
    const table=make('table',''),head=table.insertRow();
    for(const text of ['Method','Sparse P / R','Dense P / R'])head.append(make('th',text));
    for(const row of c.measures){
      const r=table.insertRow();r.append(make('td',row.method));for(const band of ['sparse','dense']){
        const cell=row[band];r.append(make('td',cell.frames?Math.round(cell.precision*100)+' / '+Math.round(cell.recall*100):'—'));
      }
    }
    results.append(table,make('small','Percent pitch-frame precision / recall against the fitted chart. Sparse = 1–2 written pitches. Dense = 4 or more. The chart-assisted method uses the reference; its score measures agreement. Arrangers may voice chords differently.'));
  }
  if(c.leadCheck?.length){
    results.append(make('h3','Independent vocal check'));
    const table=make('table',''),head=table.insertRow();
    for(const label of ['Lead part','Pitch precision','Voiced coverage'])head.append(make('th',label));
    for(const row of c.leadCheck){
      const tr=table.insertRow();
      for(const value of [row.method,Math.round(100*row.precision)+'%',Math.round(100*row.recall)+'%'])tr.append(make('td',value));
    }
    results.append(table,make('small','Praat measured the isolated singer independently of the chart fit. This checks pitches within half a semitone on confident, voiced lyric frames. It covers the lead vocal only.'));
  }
  await selectVersion(c.versions[0]);
}
function updateReference(v){
  const src=v.recording||cut.recording;
  if(src){
    if(reference.getAttribute('src')!==src)reference.src=src;
  }else{
    reference.removeAttribute('src');recorded=false;
  }
  const button=el('recording');
  button.hidden=!src;
  button.textContent=recorded?'Return to MIDI':(v.recordingLabel||cut.recordingLabel||'Hear recording');
  button.setAttribute('aria-pressed',String(recorded));
  el('sound').disabled=recorded;
}
async function selectVersion(v){
  const resume=wantPlay;stop();wantPlay=resume;const gen=++generation;version=v;soloChannel=null;applySolo();el('play').disabled=true;
  updateReference(v);
  if(!recorded&&v.range){
    if(position<v.range[0]||position>=v.range[1])position=v.range[0];
    if(loopFrom<v.range[0]||loopFrom>=v.range[1])loopFrom=position;
  }
  el('variant-title').textContent=v.label;el('download').href='./assets/'+v.asset+'.mid';el('download').download=song.title+' - '+v.label+'.mid';
  el('versions').replaceChildren();for(const item of cut.versions){
    const b=make('button',item.label);b.setAttribute('aria-pressed',String(v===item));b.onclick=()=>selectVersion(item).catch(failure);el('versions').append(b);
  }
  const note=el('note');note.replaceChildren(document.createTextNode(v.description||''));
  if(v.range)note.append(document.createTextNode(' Reference passage '+timeLabel(v.range[0])+'–'+timeLabel(v.range[1])+'. '));
  if(v.url){const a=make('a','Arrangement source');a.href=v.url;a.target='_blank';a.rel='noreferrer';note.append(a);}
  const meta=await fetchOK('./assets/'+v.asset+'.json','json');if(gen!==generation)return;
  tracks=meta.tracks;let lo=128,hi=0;const parts=el('parts');parts.replaceChildren();tracks.forEach((p,i)=>{
    for(const n of p.notes){lo=Math.min(lo,n[2]);hi=Math.max(hi,n[2]);}
    const row=make('div','');row.className='part';const dot=make('i','');dot.style.background=colors[i%colors.length];row.append(dot,make('span',p.name),make('small',p.notes.length.toLocaleString()));const solo=make('button','Solo');solo.className='solo';solo.dataset.channel=p.channel;solo.setAttribute('aria-pressed','false');solo.setAttribute('aria-label','Solo '+p.name);
    solo.onclick=()=>{soloChannel=soloChannel===p.channel?null:p.channel;applySolo();if(playing&&!recorded)sequencer.currentTime=now();};
    row.append(solo);parts.append(row);
  });
  rollLo=Math.min(lo,55)-2;rollHi=Math.max(hi,72)+2;
  message(tracks.length?'':'This cut has no scored notes.');el('play').disabled=!tracks.length&&!recorded;seek(position);
  if(wantPlay)await play();
}
el('play').onclick=()=>{if(wantPlay){stop();draw();}else play();};
el('search').oninput=el('review-filter').onchange=el('compared').onchange=library;
el('cut').onchange=()=>selectCut(song.cuts.find(c=>c.id===el('cut').value)).catch(failure);
el('seek').oninput=e=>userSeek(Number(e.target.value));el('chorus').onclick=()=>userSeek(cut.chorus);
el('loop').onclick=()=>{loop=!loop;loopFrom=now();el('loop').setAttribute('aria-pressed',String(loop));};
el('sound').onchange=()=>{
  if(!sequencer||recorded)return;
  const t=now();applyVoice();sequencer.currentTime=t;
};
el('speed').onchange=()=>{const rate=Number(el('speed').value);if(sequencer)sequencer.playbackRate=rate;reference.playbackRate=rate;};
el('recording').onclick=async()=>{const resume=wantPlay;stop();recorded=!recorded;updateReference(version);
  if(resume||recorded)await play();else draw();};
el('roll').onclick=e=>{if(!cut)return;const r=e.target.getBoundingClientRect(),span=Math.min(14,cut.seconds);
  userSeek(Math.max(0,Math.min(cut.seconds-span,now()-span*.23))+(e.clientX-r.left)/r.width*span);};
window.addEventListener('resize',draw);
try{catalog=await fetchOK('./library.json','json');library();
  const init=catalog.find(s=>s.id===location.hash.slice(1))||catalog.find(s=>s.key==='studio-firework/full')||catalog[0];
  await selectSong(init.id);requestAnimationFrame(animation);
}catch(err){failure(err);}
