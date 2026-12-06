import ambiguousCuts from './beat-ambiguous.json';
const options = new URLSearchParams(location.search);
const initialSong = location.hash.slice(1);
let patterns, patternEnd = null, patternButton = null;
const el = id => document.getElementById(id);
const make = (tag, text) => Object.assign(document.createElement(tag), {textContent: text});
const colors = ['#ffa582','#94d5b0','#a4c7ff','#e1be88','#c4a7ee','#74c9cc','#f7c47d','#b1c984'];
const timeLabel = t => Math.floor(Math.max(0,t)/60)+':'+String(Math.floor(Math.max(0,t)%60)).padStart(2,'0');
let catalog=[],song,cut,version,tracks=[],engine,context,sequencer,loadedAsset;
let sound,soloChannels=null,loopFrom=0;
let generation=0, requestId=0, audioQueue=Promise.resolve(), playing=false, wantPlay=false, recorded=false, position=0, loop=false, lastDraw=0;
const reference=new Audio();
reference.preload='metadata';
async function fetchOK(url, method, options){
  const response=await fetch(url,options);
  if(!response.ok)throw Error('Could not load '+url+' ('+response.status+')');
  return response[method]();
}
function message(text){el('state').textContent=text;}
function failure(err){if(!patterns)el('pattern-count').textContent='Could not load arrangement data.';wantPlay=false;playing=false;el('play').textContent='▶ Play';message(err.message);}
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
      const {Sequencer,WorkletSynthesizer}=await import('spessasynth_lib');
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
  if(position>=cut.seconds-.09 && !loop)position=0;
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
  const mode=el('sound').value;
  for(const [i,channel] of sound.midiChannels.entries()){
    if(i%16===9)continue;
    const parts=tracks.filter(p=>p.channel===i);
    channel.setSystemParameter('presetLock',false);
    if(mode==='vox' || (mode==='lead' && parts.some(p=>vocalRole(p.name)==='lead'))){
      sound.programChange(i,54); // GM Synth Voice
      channel.setSystemParameter('presetLock',true);
    }else if(parts.length)sound.programChange(i,parts[0].program??0);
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
  if(sound)for(let i=0;i<sound.midiChannels.length;i++)sound.midiChannels[i].setSystemParameter('isMuted',soloChannels!==null&&!soloChannels.has(i));
  for(const b of document.querySelectorAll('#parts button'))b.setAttribute('aria-pressed',String(soloChannels?.has(Number(b.dataset.channel)) ?? false));
}
let activeSection=null, lyricFrame=null;
function drawLyrics(seconds){
  const box=el('karaoke'), t=seconds*1000;
  const lines=cut.lyricLines||[];
  box.hidden=!lines.length;
  const from=activeSection?.lyricStart??0, to=activeSection?.lyricEnd??Infinity;
  const visible=lines.filter(line=>line[0][1]<to && line.at(-1)[2]>from);
  let current=visible.filter(line=>line[0][1]<=t && line.at(-1)[2]>t);
  if(!current.length){
    const next=visible.find(line=>line[0][1]>t);
    current=next?[next]:[];
  }
  const frame=current.map(line=>[line,line.findIndex(([,a,b])=>a<=t&&t<b)]);
  if(lyricFrame && frame.length===lyricFrame.length &&
      frame.every(([line,i],n)=>line===lyricFrame[n][0]&&i===lyricFrame[n][1]))return;
  lyricFrame=frame;box.replaceChildren();
  for(const [line,wordIndex] of frame){
    const row=make('div','');
    line.forEach(([text,a,b],i)=>{
      if(a>=to||b<=from)return;
      const word=make('span',text);
      if(i===wordIndex)word.className='current-word';
      row.append(word,' ');
    });
    box.append(row);
  }
}
let practiceAnchor=null;
function sectionAt(ms){
  return cut.lyricSections?.find(section=>section.lyricStart<=ms && ms<section.lyricEnd);
}
function barLabel(i){return cut.firstBar+i<1?'Pickup':'Bar '+(cut.firstBar+i);}
function practiceLoop(anchor, autoplay=true){
  const lines=cut.lyricLines||[], grid=cut.bars, size=el('practice-size').selectedOptions[0];
  const lineCount=Number(size.dataset.lines)||0;
  const line=lines[anchor.line];
  const t=anchor.ms;
  const section=anchor.section??sectionAt(t);
  let first=Math.max(0,Math.min(grid.length-2,Math.floor(barPosition(t/1000))));
  let end=first+1, from, to, caption;
  if(size.value==='section' && section){
    ({first,end}=section);from=section.lyricStart;to=section.lyricEnd;caption='section';
  }else if(lineCount&&line){
    const block=[line];
    for(const next of lines.slice(anchor.line+1,anchor.line+lineCount)){
      if(section && next[0][1]>=section.lyricEnd)break;
      block.push(next);
    }
    from=line[0][1];to=Math.max(...block.map(row=>row.at(-1)[2]));
    first=Math.max(0,Math.min(grid.length-2,Math.floor(barPosition(from/1000))));
    end=Math.max(first+1,Math.min(grid.length-1,Math.ceil(barPosition(to/1000))));
    caption=block.length===1?'line':block.length+' lines';
  }else{
    end=Math.min(grid.length-1,first+(Number(size.dataset.bars)||1));
    from=grid[first]*1000;to=grid[end]*1000;caption=end-first===1?'bar':(end-first)+' bars';
  }
  const exact=(size.value==='section' && section?.fullLength) ||
    (lineCount && line && !el('snap-lines').checked);
  const start=Math.max(0,exact?from/1000:grid[first]);
  const stopTime=Math.min(cut.seconds,exact?to/1000:grid[end]);
  if(!recorded && version.range && (start<version.range[0] || stopTime>version.range[1])){
    message('This loop extends outside the arrangement’s playable passage.');return;
  }
  stop();clearPatternLoop();practiceAnchor=anchor;lyricFrame=null;
  activeSection={lyricStart:from,lyricEnd:to};soloChannels=null;applySolo();
  patternButton=anchor.button;setPracticePressed(true);
  loopFrom=start;patternEnd=stopTime;loop=true;
  el('practice-bar').value=String(first);
  el('loop').textContent='Loop '+caption;el('loop').setAttribute('aria-pressed','true');
  seek(anchor.fromLine ? anchor.ms/1000 : start);if(autoplay)play();
}
function checkPracticeRange(){
  if(practiceAnchor && !recorded && version.range &&
     (loopFrom<version.range[0] || patternEnd>version.range[1]))clearPatternLoop();
}
function setPracticePressed(pressed){
  if(patternButton?.hasAttribute('data-section-index')){
    for(const button of document.querySelectorAll('[data-section-index="'+CSS.escape(patternButton.dataset.sectionIndex)+'"]')){
      button.setAttribute('aria-pressed',String(pressed));
    }
  }else patternButton?.setAttribute('aria-pressed',String(pressed));
}
function wholeSectionButton(section,index,disabled){
  const button=make('button','▶ Loop '+section.label);
  button.dataset.sectionIndex=index;
  button.disabled=disabled;
  button.setAttribute('aria-pressed','false');
  button.onclick=()=>{
    if(practiceAnchor?.section===section && patternButton?.hasAttribute('data-section-index') && el('practice-size').value==='section' && wantPlay){
      stop();clearPatternLoop();draw();return;
    }
    el('practice-size').value='section';updateSnap();
    practiceLoop({section,ms:section.lyricStart,line:(cut.lyricLines||[]).findIndex(line=>line.at(-1)[2]>section.lyricStart),button});
  };
  return button;
}
function cutSection(cut){
  const onset=cut.id==='full'?(cut.musicStart||0):0;
  const first=cut.id==='full'
    ?cut.bars.findIndex((time,index)=>cut.firstBar+index>=1 && time>=onset && time<cut.seconds)
    :0;
  // A short or partially charted recording can have no numbered downbeat within the audio.
  const start=cut.id==='full' && first>=0?cut.bars[first]:onset;
  return {label:cut.label||'Full song',fullLength:true,first:Math.max(first,0),end:cut.bars.length-1,
    lyricStart:start*1000,lyricEnd:cut.seconds*1000};
}
function cutButton(target,section,disabled){
  let button;
  if(target===cut){
    button=wholeSectionButton(section,'cut-'+target.id,disabled);
    button.setAttribute('aria-current','true');
  }else{
    button=make('button','▶ Loop '+target.label);
    button.onclick=async()=>{
      try{
        const useRecording=recorded;
        const pending=selectCut(target,version.id);
        const selection=generation;
        await pending;
        if(selection!==generation)return;
        if(useRecording && (version.recording||cut.recording)){
          recorded=true;updateReference(version);showSections();
        }
        if(!recorded&&!tracks.length)return;
        const active=el('lyric-sections').querySelector('[aria-current="true"]');
        active.click();
      }catch(err){failure(err);}
    };
  }
  button.dataset.cutId=target.id;
  button.append(make('small',timeLabel(target.seconds)));
  return button;
}
let renderedCut;
function showSections(){
  const list=el('lyric-sections'), sheet=el('lyric-sheet'), picker=el('practice-bar');
  const lines=cut.lyricLines||[], disabled=!recorded&&!tracks.length;
  const patternSections=el('pattern-section-buttons');
  picker.disabled=disabled;
  if(renderedCut===cut){
    for(const button of [...list.querySelectorAll('button'),...sheet.querySelectorAll('button'),...patternSections.querySelectorAll('button')])button.disabled=disabled && (!button.dataset.cutId || button.dataset.cutId===cut.id);
    return;
  }
  renderedCut=cut;
  list.replaceChildren();sheet.replaceChildren();picker.replaceChildren(new Option('Choose bar',''));
  cut.bars.slice(0,-1).forEach((_,i)=>picker.add(new Option(barLabel(i),i)));
  patternSections.replaceChildren();
  const sections=cut.lyricSections||[];
  const current=cutSection(cut);
  const cuts=[...song.cuts].sort((a,b)=>b.seconds-a.seconds || Number(b.id==='full')-Number(a.id==='full'));
  for(const target of cuts){
    list.append(cutButton(target,current,disabled));
    patternSections.append(cutButton(target,current,disabled));
  }
  el('pattern-sections').hidden=false;
  renderBeatReview();
  for(const [index,section] of sections.entries()){
    const button=wholeSectionButton(section,index,disabled);
    patternSections.append(wholeSectionButton(section,index,disabled));
    const first=cut.firstBar+section.first, last=cut.firstBar+section.end-1;
    button.append(make('small',barLabel(section.first)+(last>first?'–'+last:'')+
      (section.estimated?' · Estimated':'')));
    list.append(button);
  }
  let previous;
  lines.forEach((row,i)=>{
    const ms=row[0][1],section=sectionAt(ms);
    if(section && section!==previous){
      const heading=make('h3','');
      heading.append(wholeSectionButton(section,sections.indexOf(section),disabled));
      sheet.append(heading);
    }
    previous=section;
    const button=make('button',row.map(word=>word[0]).join(' '));
    button.prepend(make('small',timeLabel(ms/1000)));
    button.disabled=disabled;button.setAttribute('aria-pressed','false');
    button.onclick=()=>practiceLoop({ms,line:i,section,button,fromLine:true});
    sheet.append(button);
  });
  sheet.hidden=!lines.length;
}
function updateSnap(){
  el('snap-lines').disabled=!el('practice-size').selectedOptions[0].dataset.lines;
}
el('practice-size').onchange=el('snap-lines').onchange=()=>{
  updateSnap();if(practiceAnchor)practiceLoop(practiceAnchor,wantPlay);
};
el('practice-bar').onchange=e=>{
  if(e.target.value==='')return;
  const ms=Math.max(0,cut.bars[Number(e.target.value)]*1000);
  if(!el('practice-size').selectedOptions[0].dataset.bars)el('practice-size').value='bar';
  updateSnap();
  practiceLoop({ms,line:(cut.lyricLines||[]).findIndex(line=>line.at(-1)[2]>ms),button:e.target});
};
function draw(){
  const canvas=el('roll'), g=canvas.getContext('2d'), w=canvas.clientWidth, h=canvas.clientHeight;
  if(!w||!h||!cut)return;
  const dpr=window.devicePixelRatio||1;
  if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);}
  g.setTransform(dpr,0,0,dpr,0,0);g.fillStyle='#223530';g.fillRect(0,0,w,h);
  const t=now(), span=Math.min(14,cut.seconds),left=Math.max(0,Math.min(cut.seconds-span,t-span*.23));
  drawLyrics(t);
  const x=s=>(s-left)*w/span;const y=k=>h-8-(k-rollLo)*(h-15)/(rollHi-rollLo+1);
  g.strokeStyle='#354c42';g.lineWidth=1;
  for(let k=Math.ceil(rollLo/12)*12;k<=rollHi;k+=12){
    g.beginPath();g.moveTo(0,y(k));g.lineTo(w,y(k));g.stroke();
  }
  const phase=barPosition(t), number=cut.firstBar+Math.floor(phase);
  const beat=1+Math.floor((phase-Math.floor(phase))*4);
  const full=song.cuts.find(c=>c.id==='full');
  const positionInFull=t+(cut.start||0)-(full?.start||0);
  const builder=new URLSearchParams({song:song.id,bar:Math.floor(phase),time:positionInFull.toFixed(2)});
  if(full?.versions.some(v=>v.id===version?.id))builder.set('arrangement',version.id);
  el('open-builder').href='./builder/?'+builder;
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
  return patternEnd ?? barTime(barPosition(loopFrom)+4);
}
function userSeek(t){
  if(practiceAnchor && t>=loopFrom && t<patternEnd){seek(t);return;}
  clearPatternLoop();seek(t);if(loop)loopFrom=position;
}
function checkPlaybackBoundary(){
  if(!playing)return;
  const t=now(),end=!recorded&&version.range?version.range[1]:cut.seconds;
  const boundary=loop?Math.min(end,loopEnd()):end;
  if(loop && t>=boundary){
    const length=boundary-loopFrom;
    seek(patternEnd!==null||length<=0?loopFrom:loopFrom+(t-loopFrom)%length);
    if(recorded?reference.paused:sequencer.paused)play();
  }else if(t>=end-.06 || (recorded?reference.ended:sequencer?.paused)){
    stop();if(loop){seek(loopFrom);play();}else seek(end);
  }
}
reference.addEventListener('timeupdate',()=>{if(recorded)checkPlaybackBoundary();});
setInterval(checkPlaybackBoundary,30);
function animation(stamp){
  if(playing && stamp-lastDraw>45){draw();lastDraw=stamp;}
  requestAnimationFrame(animation);
}
let approvals=null, savingApproval=false;
function isApproved(s,id){return approvals?.[s.id]?.includes(id)??false;}
function unresolved(s,id){return ambiguousCuts[s.key]?.[id]&&!isApproved(s,id);}
function unresolvedCount(s){return Object.keys(ambiguousCuts[s.key]||{}).filter(id=>(!s.activeCuts || s.activeCuts.includes(id)) && unresolved(s,id)).length;}
function renderBeatReview(){
  if(!song||!cut)return;
  for(const button of document.querySelectorAll('button[data-cut-id]')){
    const target=song.cuts.find(c=>c.id===button.dataset.cutId);
    if(!target)continue;
    const suffix=isApproved(song,target.id)?' · Beat approved':unresolved(song,target.id)?' · Beat ambiguous':'';
    button.querySelector('small').textContent=timeLabel(target.seconds)+suffix;
  }
  const approved=isApproved(song,cut.id);
  el('approve-beat').textContent=approved?'Undo beat approval':'Approve beat';
  el('approve-beat').disabled=savingApproval||!approvals;
  el('approval-state').textContent=savingApproval?'Saving…':!approvals?'Beat approvals unavailable.':approved?'Beat approved':'';
  el('beat-note').hidden=!unresolved(song,cut.id);
  el('beat-reason').textContent=ambiguousCuts[song.key]?.[cut.id]||'';
  el('beat-report').href='./downbeats/catalog-review-20261205/unresolved.html#'+encodeURIComponent(song.id);
}
el('approve-beat').onclick=async()=>{
  if(!approvals||savingApproval)return;
  const request={song:song.id,cut:cut.id,approved:!isApproved(song,cut.id),
    grid:[cut.start??0,cut.seconds,cut.firstBar,cut.bars]};
  savingApproval=true;renderBeatReview();
  let error;
  try{
    const response=await fetch('./beat-approvals/',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(request)});
    if(!response.ok)throw Error('Could not save beat approval ('+response.status+'). '+(response.status===409?'Reload the cut.':''));
    approvals=await response.json();
  }catch(e){error=e.message;}
  savingApproval=false;renderBeatReview();library();
  if(error)el('approval-state').textContent=error;
};
function library(){
  const query=el('search').value.toLocaleLowerCase();
  const status=el('review-filter').value;
  const filtered=catalog.filter(s=>(!el('beat-ambiguous').checked||unresolvedCount(s))&&(!status||s.review===status)&&(!el('compared').checked||s.compared)&&(s.title+' '+s.artist).toLocaleLowerCase().includes(query));
  el('count').textContent=filtered.length+' songs';const nav=el('library');nav.replaceChildren();
  for(const s of filtered){
    const b=make('button','');b.className='entry';b.dataset.id=s.id;b.setAttribute('aria-current',String(s.id===song?.id));
    b.append(make('b',s.title),make('small',s.artist));
    const count=unresolvedCount(s);
    if(count){
      b.append(make('small','Beat ambiguous · '+count+(count===1?' cut':' cuts')));
    }
    b.onclick=()=>selectSong(s.id).catch(failure);nav.append(b);
  }
  if(!filtered.length)nav.append(make('p','No matching songs.'));
  return filtered;
}
async function selectSong(id, requestedCut){
  stop();const gen=++generation;el('play').disabled=true;
  const s=await fetchOK('./songs/'+encodeURIComponent(id)+'.json','json',{cache:'no-store'});if(gen!==generation)return;
  s.cuts=s.cuts.filter(c=>!c.retiredPractice);
  song=s;history.replaceState(null,'','#'+s.id);library();el('artist').textContent=s.artist;el('title').textContent=s.title;document.title=s.title+' · MIDI Zone';
  const full=s.cuts.find(c=>c.id==='full');
  const flagged=el('beat-ambiguous').checked && (unresolved(s,'full')?full:s.cuts.find(c=>unresolved(s,c.id)));
  await selectCut(s.cuts.find(c=>c.id===requestedCut)||flagged||full||s.cuts[0]);
}
async function selectCut(c,preferredVersion){
  stop();clearPatternLoop();cut=c;loop=false;loopFrom=0;el('loop').setAttribute('aria-pressed','false');recorded=false;el('sound').disabled=false;position=c.musicStart||0;loopFrom=position;
  if(!c.bars||c.bars.length<2)c.bars=[0,240/c.bpm];
  c.firstBar??=1;
  renderBeatReview();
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
  const initialVersion = song.id===initialSong && c.versions.find(v=>v.id===options.get('arrangement'));
  await selectVersion(c.versions.find(v=>v.id===preferredVersion) || initialVersion || c.versions[0]);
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
  const resume=wantPlay;stop();
  if(!practiceAnchor)clearPatternLoop();
  patterns=null;tracks=[];
  el('saved-patterns').href='./patterns/'+encodeURIComponent(song.id)+'.html#'+encodeURIComponent(cut.id+'-'+v.id);
  el('pattern-list').replaceChildren();el('pattern-part').hidden=true;el('pattern-help').hidden=true;
  el('pattern-count').textContent='Loading patterns…';
  wantPlay=resume;const gen=++generation;version=v;soloChannels=null;applySolo();el('play').disabled=true;
  updateReference(v);
  checkPracticeRange();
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
  showSections();showPatterns();
  let meta;
  try{
    meta=await fetchOK('./assets/'+v.asset+'.json','json');
  }catch(err){
    if(gen!==generation)return;
    throw err;
  }
  if(gen!==generation)return;
  tracks=meta.tracks;let lo=128,hi=0;const parts=el('parts');parts.replaceChildren();tracks.forEach((p,i)=>{
    for(const n of p.notes){lo=Math.min(lo,n[2]);hi=Math.max(hi,n[2]);}
    const row=make('div','');row.className='part';const dot=make('i','');dot.style.background=colors[i%colors.length];row.append(dot,make('span',p.name),make('small',p.notes.length.toLocaleString()));const solo=make('button','Solo');solo.className='solo';solo.dataset.channel=p.channel;solo.setAttribute('aria-pressed','false');solo.setAttribute('aria-label','Solo '+p.name);
    solo.onclick=()=>{clearPatternLoop();soloChannels=soloChannels?.has(p.channel)?null:new Set([p.channel]);applySolo();if(playing&&!recorded)sequencer.currentTime=now();};
    row.append(solo);parts.append(row);
  });
  showSections();showPatterns();
  rollLo=Math.min(lo,55)-2;rollHi=Math.max(hi,72)+2;
  message(tracks.length?'':'This cut has no scored notes.');el('play').disabled=!tracks.length&&!recorded;seek(position);
  if(wantPlay)await play();
}
function clearPatternLoop(){
  if(patternEnd===null)return;
  practiceAnchor=null;activeSection=null;lyricFrame=null;patternEnd=null;loop=false;soloChannels=null;applySolo();
  setPracticePressed(false);patternButton=null;
  el('loop').textContent='Loop 4 bars';el('loop').setAttribute('aria-pressed','false');
}
function audition(pattern, bar, button){
  stop();clearPatternLoop();recorded=false;updateReference(version);
  soloChannels=new Set(patternTracks(pattern).map(i=>tracks[i].channel));applySolo();
  seek(cut.bars[bar]);loopFrom=position;patternEnd=cut.bars[bar+pattern.length];loop=true;
  patternButton=button;button.setAttribute('aria-pressed','true');
  el('loop').textContent='Loop phrase';el('loop').setAttribute('aria-pressed','true');play();
}
function patternTracks(pattern){return pattern.tracks ?? [pattern.track];}

function drawPhrase(canvas,members,bar,length){
  // One lane per instrument, one equal-width column per measured bar.
  const width=720,lane=24;
  canvas.width=width;canvas.height=members.length*lane;
  canvas.style.height=canvas.height+'px';
  canvas.setAttribute('role','img');
  canvas.setAttribute('aria-label',members.map(i=>tracks[i].name).join(', ')+
    ' from bar '+(cut.firstBar+bar)+' for '+length+' bars, one lane per part in order.');
  const g=canvas.getContext('2d');
  const from=cut.bars[bar],to=cut.bars[bar+length];
  const x=t=>(barPosition(t)-bar)*width/length;
  for(let i=0;i<length*4;i++){
    g.fillStyle=i%4?'#34483e':'#829989';
    g.fillRect(i*width/(length*4),0,1,canvas.height);
  }
  members.forEach((track,index)=>{
    const notes=tracks[track].notes.filter(([a,b])=>a<to*1000&&b>from*1000);
    let lo=127,hi=0;
    for(const [,,k] of notes){lo=Math.min(lo,k);hi=Math.max(hi,k);}
    g.fillStyle=colors[track%colors.length];
    for(const [a,b,k] of notes){
      const left=x(Math.max(from,a/1000)),right=x(Math.min(to,b/1000));
      g.fillRect(left,index*lane+2+(hi-k)*(lane-6)/Math.max(1,hi-lo),Math.max(2,right-left),3);
    }
  });
}
function vocalRole(name){
  const part=name.trim().toLowerCase();
  if((version.id==='extra' && version.label==='Backing vocals') || version.id.startsWith('archive-choir-'))return 'backing';
  if(version.id==='melody' || version.id.startsWith('archive-lead-'))return 'lead';
  if(part==='voices (lead and backing)')return 'lead';
  if(/\b(backing|backup|harmony)\b.*\b(vocals?|voices?)\b|\bvocal (backup|bass)\b|^choir$/.test(part))return 'backing';
  const singers=(song.artist||'').toLowerCase().split(/\s+(?:feat\.?|ft\.?|&)\s+/);
  if(singers.includes(part) || /^(?:written lead|lead melody|lead vocals?)\b|^(?:singing voice|voice|vocal melody)$|\bvocals?$/.test(part))return 'lead';
  return 'instrument';
}
function showPatterns(){
  const filter=el('pattern-part');
  if(!Array.isArray(version.patterns)||!Array.isArray(version.patternParts)){
    el('pattern-count').textContent='Saved patterns are unavailable for this arrangement.';return;
  }
  const roles=version.patternParts.map(vocalRole);
  if(!patterns){
    patterns=[...(version.groupPatterns ?? []), ...version.patterns];
    filter.replaceChildren(new Option('With lead vocals · longest first','lead'),
      new Option('Accompaniment only · longest first','accompaniment'),new Option('All patterns',''));
    if(!patterns.some(p=>patternTracks(p).some(i=>roles[i]==='lead'))){
      filter.value=patterns.some(p=>patternTracks(p).every(i=>roles[i]==='instrument'))?'accompaniment':'';
    }
    if(patterns.some(p=>p.tracks))filter.add(new Option('Multiple parts together','groups'));
    version.patternParts.forEach((name,i)=>{if(patterns.some(p=>patternTracks(p).includes(i)))filter.add(new Option(name,i));});
    filter.hidden=!patterns.length;
    el('pattern-help').hidden=!patterns.length;
  }
  const list=el('pattern-list');list.replaceChildren();
  const shown=patterns.filter(p=>{
    const members=patternTracks(p);
    switch(filter.value){
      case 'lead': return members.some(i=>roles[i]==='lead');
      case 'accompaniment': return members.every(i=>roles[i]==='instrument');
      case 'groups': return Boolean(p.tracks);
      case '': return true;
      default: return members.includes(Number(filter.value));
    }
  });
  if(filter.value==='lead'||filter.value==='accompaniment')shown.sort((a,b)=>b.length-a.length);
  el('pattern-count').textContent=shown.length+' repeated '+(shown.length===1?'pattern':'patterns')+' · '+version.label;
  const widest=shown.reduce((max,p)=>Math.max(max,patternTracks(p).length),0);
  if(widest>1)el('pattern-count').textContent+=' · up to '+widest+' parts together';
  const partNumbers=new Map();
  for(const p of shown){
    const members=patternTracks(p), key=members.join(',');
    const number=(partNumbers.get(key)||0)+1;partNumbers.set(key,number);
    const title=members.map(i=>version.patternParts[i]).join(' + ')+' · phrase '+number, row=make('article','');
    row.className='pattern-row';
    row.append(make('strong',title));
    const start=p.hits[0], duration=cut.bars[start+p.length]-cut.bars[start];
    let longest=1, streak=1;
    for(let i=1;i<p.hits.length;i++){
      streak=p.hits[i]===p.hits[i-1]+p.length ? streak+1 : 1;
      longest=Math.max(longest,streak);
    }
    row.append(make('small',p.length+(p.length===1?' bar':' bars')+' · '+duration.toFixed(1)+' s · '+p.hits.length+' occurrences · longest run '+(longest*p.length)+' bars'));
    const strip=make('div','');strip.className='pattern-strip';strip.setAttribute('aria-hidden','true');
    const occurrence=make('select','');occurrence.setAttribute('aria-label','Occurrence of '+title);
    for(const i of p.hits){
      const mark=make('i','');mark.style.left=100*cut.bars[i]/cut.seconds+'%';
      mark.style.width=100*(cut.bars[i+p.length]-cut.bars[i])/cut.seconds+'%';
      mark.style.background=colors[members[0]%colors.length];mark.classList.toggle('chosen',i===start);strip.append(mark);
      const bar=cut.firstBar+i;
      occurrence.add(new Option('Bar '+bar+' · '+timeLabel(cut.bars[i]),i));
    }
    const controls=make('div','');controls.className='phrase-controls';
    const label='Loop '+p.length+(p.length===1?' bar':' bars');
    const button=make('button','▶ '+label);button.setAttribute('aria-label',label+' · '+title);
    button.setAttribute('aria-pressed','false');
    button.disabled=occurrence.disabled=!tracks.length;
    const listen=()=>{
      if(!tracks.length)return;
      const bar=Number(occurrence.value);
      for(const [index,mark] of Array.from(strip.children).entries())mark.classList.toggle('chosen',p.hits[index]===bar);
      if(tracks.length)drawPhrase(preview,members,bar,p.length);
      audition(p,bar,button);
    };
    strip.onclick=event=>{
      const bounds=strip.getBoundingClientRect();
      const t=(event.clientX-bounds.left)*cut.seconds/bounds.width;
      const index=p.hits.find(i=>cut.bars[i]<=t && t<cut.bars[i+p.length]);
      if(index!==undefined){occurrence.value=index;listen();}
    };
    button.onclick=()=>{if(patternButton===button&&wantPlay){stop();clearPatternLoop();}else listen();};
    occurrence.onchange=listen;
    const preview=document.createElement('canvas');preview.className='phrase-preview';
    controls.append(button,occurrence);row.append(strip,controls);
    if(tracks.length){row.append(preview);drawPhrase(preview,members,start,p.length);}
    list.append(row);
  }
}
el('pattern-part').onchange=()=>{if(patternEnd!==null&&!practiceAnchor){stop();clearPatternLoop();}showPatterns();};
el('play').onclick=()=>{if(wantPlay){stop();draw();}else play();};
el('search').oninput=el('review-filter').onchange=el('compared').onchange=library;
el('beat-ambiguous').onchange=()=>{
  const enabled=el('beat-ambiguous').checked;
  const url=new URL(location.href);
  if(enabled){
    url.searchParams.set('beat','ambiguous');url.searchParams.delete('cut');
  }else url.searchParams.delete('beat');
  history.replaceState(null,'',url);
  const matches=library();
  if(enabled && matches.length && (!song||!unresolved(song,cut?.id))){
    const next=matches.find(s=>s.id===song?.id)||matches[0];
    selectSong(next.id).catch(failure);
  }
};
el('seek').oninput=e=>userSeek(Number(e.target.value));el('chorus').onclick=()=>userSeek(cut.chorus);
el('loop').onclick=()=>{if(patternEnd!==null){clearPatternLoop();return;}loop=!loop;loopFrom=now();el('loop').setAttribute('aria-pressed',String(loop));};
const soundChoice='midi-zone-sound';
try{
  const saved=localStorage.getItem(soundChoice);
  if([...el('sound').options].some(o=>o.value===saved))el('sound').value=saved;
}catch{}
el('sound').onchange=()=>{
  try{localStorage.setItem(soundChoice,el('sound').value);}catch{}
  if(!sequencer||recorded)return;
  const t=now();applyVoice();sequencer.currentTime=t;
};
el('speed').onchange=()=>{const rate=Number(el('speed').value);if(sequencer)sequencer.playbackRate=rate;reference.playbackRate=rate;};
el('recording').onclick=async()=>{const resume=wantPlay;stop();if(!practiceAnchor)clearPatternLoop();recorded=!recorded;updateReference(version);checkPracticeRange();showSections();
  if(resume||recorded)await play();else draw();};
el('roll').onclick=e=>{if(!cut)return;const r=e.target.getBoundingClientRect(),span=Math.min(14,cut.seconds);
  userSeek(Math.max(0,Math.min(cut.seconds-span,now()-span*.23))+(e.clientX-r.left)/r.width*span);};
window.addEventListener('resize',draw);
try{[catalog,approvals]=await Promise.all([fetchOK('./library.json','json',{cache:'no-store'}),
  fetchOK('./beat-approvals/','json',{cache:'no-store'}).catch(()=>null)]);
  el('beat-ambiguous').checked=options.get('beat')==='ambiguous';
  const matches=library();
  const init=matches.find(s=>s.id===initialSong)||matches.find(s=>s.key==='studio-firework/full')||matches[0]||catalog[0];
  await selectSong(init.id,init.id===initialSong?options.get('cut'):null);
  if(options.get('view')==='patterns')el('patterns').scrollIntoView();
  requestAnimationFrame(animation);
}catch(err){failure(err);}
