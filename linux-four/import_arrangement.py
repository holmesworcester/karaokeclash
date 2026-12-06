"""Project the current transcription into desk scores and MIDI without re-extracting cuts."""
import shutil

import mido

from carrier import save_score, signature
from dettato_voices import _note_track
from import_bass import cut_bass
from midi_reference import read_parts


def load_arrangement(path):
    return [{**part, "notes": [[round(a*1000), round(b*1000), k, v] for a, b, k, v in part["notes"]
                               if round(a*1000) < round(b*1000)]} for part in read_parts(path)]


def install_arrangement(parts, source, backing, seconds, bpm, primary, *, grid=None, bars=None, gate=None):
    bar_seconds = 240 / bpm
    pitches, lead, bass, pan = [], [], [], {}
    target = backing.with_name("all-parts.mid")
    mid = mido.MidiFile(type=1, ticks_per_beat=960)
    tempo = mido.bpm2tempo(bpm)
    if grid is not None:
        conductor = mid.add_track("Cut clock")
        conductor.append(mido.MetaMessage("set_tempo", tempo=tempo))
        conductor.append(mido.MetaMessage("end_of_track", time=round(mido.second2tick(seconds, 960, tempo))))
    for part in parts:
        notes = part["notes"]
        is_lead = part["name"] == primary
        if grid is not None:
            if gate and is_lead:
                notes = [[max(a,gate[0]), min(b,gate[1]), k, v] for a,b,k,v in notes
                         if a < gate[1] and b > gate[0]]
            notes = cut_bass(notes, grid, bars, bar_seconds)
            ticks = []
            for a,b,k,v in notes:
                lo, hi = [round(mido.second2tick(ms / 1000, 960, tempo)) for ms in (a,b)]
                if hi > lo:
                    ticks.append([lo, hi, k, v])
            _note_track(mid, part["name"], part["channel"], part["program"], part["pan"], ticks)
        if part["channel"] == 9:
            continue
        spans = [[a,b,k] for a,b,k,_ in notes]
        (lead if is_lead else pitches).extend(spans)
        if 32 <= part["program"] <= 39:
            bass.extend(spans)
        pan.update({str(k): (part["pan"]-64) / 64 for _,_,k in spans})
    if grid is None:
        shutil.copyfile(source, target)
    else:
        mid.save(target)
    save_score(backing, dict(source=signature(backing), duration=seconds, notes=sorted(pitches),
                             leadMelody=sorted(lead), pan=pan, completeReview=True))
    return sorted(bass)
