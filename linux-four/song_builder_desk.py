"""Load an immutable web arrangement into the desk's three singer panes."""
from contextlib import suppress
import ctypes as C
import hashlib
import json
import os
from pathlib import Path
from statistics import median
import tempfile

import numpy as np

from song_builder_audio import lead_lanes, compile_draft, render_preview, singer_cues, saved_lead_words
from song_voice_presets import DEFAULT, SOUNDS, VOICE_IDS, effective_sound
from song_builder_store import VersionStore, database_path


def choices():
    path = database_path()
    if not path.is_file():
        return []
    return [(v['id'], ('★ ' if v['final'] else '') + v['name'] + ' · ' + v['song'])
            for v in VersionStore(path, read_only=True).list_versions()]


def _bed(path, song):
    media = song.get('_stems', {})
    if 'drums' not in media:
        raise ValueError('This recording has no prepared drum stem for the desk')
    # Rehearsals and saved versions sharing the exact recording reuse its decoded bed.
    signature = [(p, os.stat(p).st_size, os.stat(p).st_mtime_ns) for p in media.values()]
    signature += ['full-cut-clock', song.get('cutStart', 0), song['seconds']]
    key = hashlib.sha256(json.dumps(signature).encode()).hexdigest()
    folder = path.parent / 'performance-audio' / key
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name, track in [('drums.wav', dict(song, _stems={'drums':media['drums']})), ('backing.wav', song)]:
        final = folder / name
        if final.is_file():
            continue
        with tempfile.NamedTemporaryFile(dir=folder, suffix='.wav', delete=False) as handle:
            temp = Path(handle.name)
        try:
            render_preview(dict(track, bars=[0., song['seconds']]), {}, {'parts':[]}, 0, 1, None, temp)
            temp.replace(final)
        finally:
            with suppress(FileNotFoundError):
                temp.unlink()
    return folder / 'backing.wav'


def _rows(words, mic):
    rows = []
    for w in words:
        if w['mic'] != mic:
            continue
        start, end = round(1000*w['start']), round(1000*w['end'])
        if not rows or len(rows[-1][0]) >= 8 or start - rows[-1][1][-1][1] > 600:
            rows.append(([], []))
        rows[-1][0].append(w['text'])
        rows[-1][1].append([start, end])
    return rows


def prepare_version(path, version):
    store = VersionStore(path, read_only=True)
    draft = store.read(version)
    sources = store.sources(version)
    lead = sources[draft['song']]
    # The native delay repeats the rendered live singer. Only the direct score goes to its carrier.
    dry = dict(draft, parts=[dict(p, delay=None) for p in draft['parts']])
    score = compile_draft(lead, sources, dry)
    cues = singer_cues(lead, score)
    bars = lead['bars']
    bpm = 240 / median(b-a for a,b in zip(bars,bars[1:]))
    bed = _bed(path, lead)
    songs = {}
    lead_slots = lead_lanes(draft.get("leadLayout", "shared"))
    sheets = [saved_lead_words(lead), *(sheet["words"] for sheet in lead.get("otherLeads", []))]
    timeline = draft.get("keyTimeline", [])
    override = draft.get("globalVoice", DEFAULT) if draft.get("globalVoiceOn") else None
    mic_voices = draft.get("micVoices", {})
    for mic in ((1,2,3,0) if "leadLayout" in draft else (1,2,3)):
        is_lead = mic in lead_slots
        words = cues["words"]
        if is_lead:
            index = lead_slots.index(mic)
            words = [dict(w, mic=mic) for w in sheets[index]] if index < len(sheets) else []
        key = f'built-{version}-mic-{mic}'
        title = f"{draft['name']} · Mic {mic}"
        notes = [[e['start'],e['end'],e['pitch'],e['previousPitch'],e['glideMs']/1000,e['velocity']/127]
                 for e in score['events'] if e['mic']==mic]
        effects = []
        presets = []
        for p in draft['parts']:
            if is_lead or p['mic']!=mic:
                continue
            presets.append(effective_sound(draft, p))
            delay = p.get('delay') or {}
            end = min(lead['seconds'],bars[p['endBar']])
            reset = delay.get('resetBar')
            effects.append([max(0,bars[p['startBar']]), end, min(end,bars[reset]) if reset is not None else end,
                            delay.get('beats',0),delay.get('decay',0),p.get('sustainMs',0)/1000])
        songs[key] = dict(id=key,title=title,label=title,artist=lead['artist'],part='',
                          track=f'built-{version}', loopFamily=key, loopScheme='song-sections-v1',
                          # On a built version "Full" is its lead + drums and "Stripped" its drums.
                          cuts=True, bed=bed, guide=None, start=0.,end=lead['seconds'],loop=False,
                          bpm=bpm, beat_zero=bars[0],downbeats=bars,rows={'lead':_rows(words,mic)},
                          cue=[],key=timeline[0]['key'] if timeline else '',keyTimeline=timeline,scoreId=key,backingScoreId=key, builderVersion=version,
                          builderNotes=notes, builderEffects=effects, builderPresets=presets, builderMic=mic or 4, builderLead=is_lead,
                          builderGlobalVoice=override, builderMicVoice=mic_voices.get(str(mic or 4)))
    first = next(iter(songs.values()))
    first["builderFourthVoice"] = mic_voices.get("4")
    first["builderVersionName"] = draft["name"]
    first["builderLeadRows"] = _rows(sheets[0], 0)
    first["performanceControls"] = draft.get("performanceControls", [])
    return songs


def prepare_plugins(audio, mic, names):
    engines = {SOUNDS[key].engine for key in names if key}
    for engine, label in [('TAL', 'TAL-Vocoder-2'), ('Chorale', 'Chorale')]:
        if engine in engines and not audio.call('builder_plugin', mic-1, int(engine=='Chorale')):
            raise ValueError(f'{label} is required for this version on Mic {mic}')


def install_scores(audio, songs):
    pointer = C.POINTER(C.c_double)
    for key,song in songs.items():
        if audio.backing_ids.get(key)==key:
            continue
        notes = np.ascontiguousarray(song['builderNotes'], dtype=np.float64).reshape(-1,6)
        effects = np.ascontiguousarray(song['builderEffects'], dtype=np.float64).reshape(-1,6)
        bars = np.ascontiguousarray(song['downbeats'], dtype=np.float64)
        names = song['builderPresets']
        patches = np.ascontiguousarray([SOUNDS[name].parameters() for name in names], dtype=np.float64)
        sounds = [song.get('builderGlobalVoice') or song.get('builderMicVoice')] if song.get('builderLead') else names
        prepare_plugins(audio, song['builderMic'], sounds)
        args = (key.encode(), notes.ctypes.data_as(pointer), len(notes), effects.ctypes.data_as(pointer),
                len(effects), patches.ctypes.data_as(pointer), song['bpm'], bars.ctypes.data_as(pointer), len(bars))
        carrier = song.get('builderCarrier')
        if carrier is None:
            audio.call('builder_score_voiced', *args)
        else:
            partials = np.asarray(carrier, dtype=np.float64).reshape(-1, 5)
            indices = partials[:, :3]
            if (not np.isfinite(partials).all() or np.any(indices != np.floor(indices))
                    or np.any(np.abs(partials[:,3:]) > np.finfo(np.float32).max)
                    or np.any(indices < [0, 1, 0]) or np.any(indices >= [len(notes), 65, 24])):
                raise ValueError('Invalid note index, harmonic or speech band in carrier')
            partials = np.ascontiguousarray(partials[np.argsort(indices[:, 0], kind='stable')])
            audio.call('builder_score_carrier', *args, partials.ctypes.data_as(pointer), len(partials))
        audio.backing_ids[key]=key
        audio.version_labels[key]={'all':'Built arrangement'}


def activate(desk, songs, *, playlist=False, play=False):
    install_scores(desk.audio,songs)
    if playlist and len(songs) == 3:
        first = next(iter(songs.values()))
        prepare_plugins(desk.audio, 4, [first.get('builderGlobalVoice') or first.get('builderFourthVoice')])
    # Waiting until the entire score and bed are ready keeps the outgoing performance intact.
    desk.audio.call('transport',0,0)
    desk.audio.call('backing_enabled',False)
    desk.cancel_launch()
    for i in range(3):
        desk.test.buttons[i].set_active(False)
        desk.audio.call('hear',i,-1)
        for name,value in [('pulse.enabled',False),('delay.enabled',False),('reverb',0)]:
            desk.preset_controls[i].set_control(name,value)
    desk.ready=False
    desk.resume_playing=False
    desk.resume_at=0
    desk.selected_mix=None
    desk.active_path=None
    desk.active_assignment=None
    desk.backing=None
    desk.duration=0
    desk.master_clock=None
    desk.playing_slot=None
    desk.slot_clocks.clear()
    desk.actions.clear()
    desk.bar_pairs.clear()
    keep = set() if playlist or len(songs) == 4 else {desk.strips[3]['lyrics'],desk.strips[3]['anchor']}
    for key in list(desk.builder_songs):
        if key not in keep and key not in songs:
            del desk.builder_songs[key]
            desk.songs.pop(key, None)
    desk.builder_songs.update(songs)
    desk.songs.update(songs)
    for i,key in enumerate(songs):
        song = songs[key]
        voice = VOICE_IDS.get(song.get('builderMicVoice'), 0) if song['builderLead'] else 1
        desk.strips[i].update(lyrics=key,anchor='natural',voice=voice,midi_version='all',playback_mode='full',muted=False)
    if playlist and len(songs) == 3:
        first = next(iter(songs.values()))
        key = "built-" + first["builderVersion"] + "-lead"
        lead = dict(first, id=key, loopFamily=key, rows={"lead":first["builderLeadRows"]}, builderMic=4, builderLead=True,
                    builderNotes=[], builderEffects=[], builderPresets=[], builderMicVoice=first.get("builderFourthVoice"))
        desk.songs[key] = desk.builder_songs[key] = lead
        desk.strips[3].update(lyrics=key, anchor="natural", voice=VOICE_IDS.get(lead["builderMicVoice"],0), midi_version="all", playback_mode="full")
    desk.refresh_lists()
    for i in range(3):
        desk.mix_controls[i+1].set_active_id('full')
    desk.tempo.set_value(next(iter(songs.values()))['bpm'])
    desk.source_buttons[1].set_active(True)
    desk.apply_mutes()
    desk.configure()
    desk.resume_playing = play and desk.open_audio()
    desk.select_source()
    desk.refresh_loop_controls()
    desk.save()
