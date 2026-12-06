// Run after MIDI Zone has exported its catalog, bar grids and note assets.
import fs from 'node:fs';
import path from 'node:path';
import {patternSummary} from './patterns.js';

const root = process.argv[2];
const directory = path.join(root, 'patterns');
fs.mkdirSync(directory, {recursive:true});
const read = file => JSON.parse(fs.readFileSync(path.join(root,file),'utf8'));
function write(file, contents) {
  const tmp = file+'.'+process.pid+'.tmp';
  fs.writeFileSync(tmp, contents);
  fs.renameSync(tmp, file);
}
const escape = value => String(value).replace(/[&<>"']/g, c => ({
  '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'
})[c]);
function page(title, body) {
  return '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+escape(title)+'</title><link rel="stylesheet" href="../zone.css"><main class="saved-patterns"><h1>'+escape(title)+'</h1><p><a href="guide.html">Pattern matching guide</a></p>'+body+'</main></html>';
}
function locations(pattern, cut) {
  const runs = [];
  for (const bar of pattern.hits) {
    const last = runs.at(-1);
    if (last && last.end===bar) last.end += pattern.length;
    else runs.push({start:bar, end:bar+pattern.length});
  }
  return runs.map(({start,end})=>end-start===1 ? cut.firstBar+start :
    (cut.firstBar+start)+'–'+(cut.firstBar+end-1)).join(', ');
}
write(path.join(directory,'guide.html'),fs.readFileSync(new URL('./patterns/guide.html',import.meta.url)));
const library = read('library.json');
for (const {id} of library) {
  const file = 'songs/'+id+'.json';
  const song = read(file);
  const sections = [];
  for (const cut of song.cuts.filter(c=>!c.retiredPractice)) {
    for (const version of cut.versions) {
      const {tracks} = read('assets/'+version.asset+'.json');
      Object.assign(version, patternSummary(tracks, cut, version.range));
      const patterns = [...version.groupPatterns, ...version.patterns];
      const anchor = cut.id+'-'+version.id;
      const player = '../?'+new URLSearchParams({cut:cut.id,arrangement:version.id,view:'patterns'})+'#'+encodeURIComponent(id);
      const rows = patterns.map(p=>{
        const seconds = cut.bars[p.hits[0]+p.length]-cut.bars[p.hits[0]];
        return '<tr><td>'+escape((p.tracks ?? [p.track]).map(i=>tracks[i].name).join(' + '))+'</td><td>'+p.length+'</td><td>'+seconds.toFixed(1)+'</td><td>'+p.hits.length+'</td><td>'+locations(p,cut)+'</td></tr>';
      }).join('');
      sections.push('<section id="'+escape(anchor)+'"><h2>'+escape(cut.label+' · '+version.label)+'</h2><p>'+patterns.length+' repeated patterns · <a href="'+escape(player)+'">Audition in MIDI Zone</a></p>'+
        (rows?'<table><thead><tr><th>Part</th><th>Bars</th><th>Seconds</th><th>Occurrences</th><th>Bars covered</th></tr></thead><tbody>'+rows+'</tbody></table>':'')+'</section>');
    }
  }
  write(path.join(directory,id+'.html'),page(song.title+' · repeated patterns',sections.join('')));
  write(path.join(root,file),JSON.stringify(song));
}
write(path.join(directory,'index.html'),page('Saved patterns',library.map(s=>'<p><a href="'+encodeURIComponent(s.id)+'.html">'+escape(s.title+' · '+s.artist)+'</a></p>').join('')));
