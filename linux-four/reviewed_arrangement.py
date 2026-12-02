"""Build a fresh desk publication from reviewed, recording-clock stem transcriptions."""
import argparse
import hashlib
from collections import defaultdict
import json
import os
from pathlib import Path
import shutil
import statistics

from carrier import carrier, read_score, save_score, signature
from import_bass import cut_bass
from import_job import BAR, phrase_grid
from performance_midi import write_parts


def merge_notes(notes):
    pitches = defaultdict(list)
    for start, end, key in sorted(notes):
        spans = pitches[key]
        if spans and start < spans[-1][1]:
            spans[-1][1] = max(spans[-1][1], end)
        else:
            spans.append([start, end, key])
    return sorted(note for spans in pitches.values() for note in spans)


def desk_tracks(parts, performances, *, vocal_ensemble=False):
    """Use the same names, dynamics and stereo placement for the desk and the web trial."""
    names = {'bass': ('Vocal bass', 53) if vocal_ensemble else ('Electric bass', 33),
             'piano': ('Piano', 0), 'guitar': ('Guitar', 29), 'other': ('Keys and sustained instruments', 81),
             'choir': ('Backing vocals', 52), 'lead': ('Lead vocal melody', 53)}
    volumes = {'Lead vocal melody': 110, 'Backing vocals': 87, 'Keys and sustained instruments': 78}
    for role, layer in parts.items():
        if role not in names:
            names[role] = (layer['name'], layer['program'])
    tracks = {}
    for role, (name, program) in names.items():
        notes = performances.get(role, [])
        if not notes:
            continue
        layer = parts[role]
        name = layer.get('name', name)
        pan = layer.get('pan', {})
        position = statistics.median(pan.get(str(n[2]), 0) for n in notes)
        if 'volume' in layer:
            volumes[name] = layer['volume']
        tracks[role] = (name, layer.get('program', program),
                        round(63.5+63.5*max(-1,min(1,position))), notes)
    return tracks, volumes


def build(folder, destination, meta, parts, *, vocal_ensemble=False, previous_files=None):
    def copy_asset(src, dst):
        if Path(src).suffix == '.wav':
            os.link(src, dst)
        else:
            shutil.copy2(src, dst)

    # An existing publication stays playable while all its replacements are written.
    shutil.copytree(folder, destination, copy_function=copy_asset)
    doc = json.loads((folder/'song.json').read_text())
    for cut in doc['cuts']:
        path = destination / cut['audio']
        backing = path/'backing.wav'
        old = read_score(backing)
        if old is None:
            raise ValueError(f'Stale source score for {backing}')
        full = cut['id'] == 'full'
        if not full:
            if cut['id'] in meta.get('sections', {}):
                phrases = meta['sections'][cut['id']]
            elif cut['id'] == 'teaser':
                phrases = [meta['teaser']]
            elif cut['id'].startswith('hook-'):
                phrases = [meta['hooks'][int(cut['id'].split('-')[1])-1]]
            else:
                raise ValueError(f'No source phrase for {cut["id"]}')
            sections = []
            for phrase in phrases:
                grid = phrase['grid'] if 'grid' in phrase else phrase_grid(meta['downbeats'], phrase)
                bars = cut['bars'] if len(phrases) == 1 else len(grid)-1
                sections.append((phrase, grid, bars))
            if sum(bars for _, _, bars in sections) != cut['bars']:
                raise ValueError('Source sections do not cover the published cut')

        projected = {}
        performances = {}
        for role, layer in parts.items():
            notes = layer['notes']
            if not full:
                # The sung lead follows the same gated phrase as the guide. Ensemble
                # vocals can form the accompaniment throughout the remaining bars.
                joined = []
                elapsed = 0
                for phrase, grid, bars in sections:
                    absolute = notes
                    if role == 'lead' and 'voice_ms' in phrase:
                        a, b = phrase['voice_ms']
                        absolute = [[max(a, s), min(b, e), *note] for s, e, *note in notes if s < b and e > a]
                    offset = round(elapsed*BAR*1000)
                    joined.extend([a+offset,min(b+offset,round(cut['end']*1000)),*tail]
                                  for a,b,*tail in cut_bass(absolute, grid, bars, BAR)
                                  if a+offset<round(cut['end']*1000))
                    elapsed += bars
                notes = joined
            projected[role] = merge_notes(n[:3] for n in notes)
            performances[role] = notes
        tracks, volumes = desk_tracks(parts, performances, vocal_ensemble=vocal_ensemble)
        positions = defaultdict(list)
        for role, notes in projected.items():
            for key in {n[2] for n in notes}:
                positions[key].append(parts[role].get('pan', {}).get(str(key), 0))
        clock = cut.get('downbeats')
        if clock is None:
            clock = [i*BAR for i in range(cut['bars']+1)]
        def midi(name, selected):
            write_parts(path/name, doc['title'], list(selected), cut['end'], cut['bpm'], clock, levels=volumes)
        midi('all-parts.mid', tracks.values())
        former_midi = folder/cut['audio']/'all-parts.mid'
        previous = path/'previous-all-parts.mid'
        if previous_files and cut['id'] in previous_files:
            former_midi = Path(previous_files[cut['id']])
        if former_midi.read_bytes() != (path/'all-parts.mid').read_bytes() or not previous.exists():
            if previous.exists() and previous.read_bytes() != former_midi.read_bytes():
                archive = path/'midi-history'
                archive.mkdir(exist_ok=True)
                digest = hashlib.sha256(previous.read_bytes()).hexdigest()[:16]
                shutil.copy2(previous, archive/(digest+'.mid'))
            shutil.copy2(former_midi, previous)
            old['previousAllParts'] = {'notes': merge_notes(old['notes'] + old.get('leadMelody', []) +
                                                           cut.get('carrierNotesMs', [])),
                                       'pan': old.get('pan', {})}
            if previous_files:
                from midi_reference import read_parts
                original = read_parts(former_midi)
                old['previousAllParts'] = {
                    'notes': merge_notes([round(a*1000), round(b*1000), k]
                                         for p in original for a,b,k,_ in p['notes']),
                    'pan': {str(k): (p['pan']-64)/64 for p in original for _,_,k,_ in p['notes']}}
        for role, filename in [('choir', 'backing-vocals.mid'), ('lead', 'lead-vocal.mid')]:
            if role in tracks:
                midi(filename, [tracks[role]])
            prior = folder/cut['audio']/filename
            if prior.is_file() and (prior.read_bytes() != (path/filename).read_bytes() or role not in tracks):
                history = path/'midi-part-history'/role
                history.mkdir(parents=True, exist_ok=True)
                digest = hashlib.sha256(prior.read_bytes()).hexdigest()[:16]
                shutil.copy2(prior, history/(digest+'.mid'))
                if role == 'lead' and role not in tracks:
                    from midi_reference import read_parts
                    old['soloMelody'] = [[round(a*1000),round(b*1000),k] for part in read_parts(prior)
                                         for a,b,k,_ in part['notes']]
        inst = merge_notes(n for r, arr in projected.items() if r not in ('choir','lead') for n in arr)
        save_score(backing, dict(old, source=signature(backing), completeReview=True, notes=inst,
                                 leadMelody=projected['lead'], leadPan=parts['lead']['pan'],
                                 backingVocalPan=parts['choir']['pan'],
                                 pan={str(k):statistics.median(v) for k,v in positions.items()}))
        if projected['choir']:
            cut.update(carrierNotesMs=projected['choir'], carrierNotesLabel='Backing vocals')
        else:
            cut.pop('carrierNotesMs', None)
            cut.pop('carrierNotesLabel', None)
        if 'scoreId' not in cut:
            old_bass = cut.get('score', {}).get('bassNotesMs')
            cut['score'] = carrier(backing, clock)
            if projected['bass'] or old_bass is not None:
                cut['score']['bassNotesMs'] = projected['bass'] or old_bass
    (destination/'song.json').write_text(json.dumps(doc, separators=(',', ':')))
    return doc


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ['song_folder', 'destination', 'analysis_json', 'parts_json']:
        parser.add_argument(arg, type=Path)
    parser.add_argument('--vocal-ensemble', action='store_true')
    args = parser.parse_args()
    build(args.song_folder, args.destination, json.loads(args.analysis_json.read_text()),
          json.loads(args.parts_json.read_text()), vocal_ensemble=args.vocal_ensemble)
