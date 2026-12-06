import assert from 'node:assert/strict';
import {findPatterns} from '../midi-zone/patterns.js';

// Two-bar alternating riff, with a rest between runs and a missed transcription attack.
const cut = {seconds:16, bars:Array.from({length:17}, (_, i)=>i)};
const starts = [1,3,5,11,13];
const notes = starts.flatMap(start => Array.from({length:8}, (_, i) => {
  const t = (start + i / 4) * 1000 + (start === 5 ? 12 : 0);
  return [t, t+90, (i < 4 ? 48 : 55) + i%4, 80];
}).slice(0, start === 13 ? 7 : 8));
const tracks = [{notes}, {notes:[]}];
const patterns = findPatterns(tracks, cut);
assert.equal(patterns.length,1);
assert.equal(patterns[0].length,2);
assert.deepEqual(patterns[0].hits,starts);
assert.deepEqual(findPatterns(tracks,cut,[10,15])[0].hits,[11,13]);
assert.deepEqual(findPatterns(tracks,cut,[0,3]),[]);

// A recurring kick and snare groove precedes the pitched riff in asset track order.
const kit = {name:'Kit', channel:9, notes:Array.from({length:64}, (_, i) => [
  i*250, i*250+80, i%4===2 ? 38 : 36, 100
])};
const pitched = {name:'Steel drums', channel:3, notes};
assert.deepEqual(findPatterns([kit], cut), []);
assert.deepEqual(findPatterns([kit, pitched], cut), [{...patterns[0], track:1}]);

// All three voices return together after a gap. A fourth voice changes pitch
// each bar, and the kit doubles the rhythm. Neither belongs to the group.
const voice = (bars, pitch) => ({notes:bars.map(bar=>[bar*1000,bar*1000+300,pitch,90])});
const ensemble = [voice([1,5,9],60), voice([1,5,9],48), kit, voice([1,9],72),
  {notes: Array.from({length:16},(_,i)=>[i*1000,i*1000+300,60+i,90])}];
const grouped = findPatterns(ensemble,cut).filter(p=>p.tracks);
assert.deepEqual(grouped[0],{tracks:[0,1,3],length:1,hits:[1,9]});
assert.ok(grouped.some(p=>p.tracks.length===2 && p.hits.join(',')==='1,5,9'));
assert.ok(grouped.every(p=>!p.tracks.includes(2) && !p.tracks.includes(4)));
assert.ok(findPatterns(ensemble,cut,[2,8]).every(p=>!p.tracks));
