// Read one recording's accepted bar grid and MIDI arrangements on the source clock.
import fs from 'node:fs';
import {patternSummary} from './patterns.js';

const {bars, seconds, arrangements} = JSON.parse(fs.readFileSync(0, 'utf8'));
const results = arrangements.map(({id, tracks}) => ({id, ...patternSummary(tracks, {bars, seconds})}));
process.stdout.write(JSON.stringify({firstBar: 1, bars, arrangements: results}));
