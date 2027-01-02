"""Load an immutable web arrangement into the desk's three singer panes."""
from contextlib import suppress
import ctypes as C
from dataclasses import dataclass, replace
from itertools import pairwise
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

import numpy as np

from clip_clock import bar_grid_bpm as version_bpm, native_grid
import lead_pitch
import stem_fill
from recording_timing import attach
from song_builder_audio import (carrier_tracks, chord_onsets, lead_lanes, compile_draft, render_preview, singer_cues,
                                saved_lead_words, recorded_phrases, choose_chant, chant_passes, find_section)
from song_voice_presets import DEFAULT, SOUNDS, VOICE_IDS, effective_sound
from song_builder_store import VersionStore, database_path, vocal_mode
from song_builder_passages import cycle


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
    full = dict(song, _stems={"drums": media["performance"]}) if "performance" in media else song
    for name, track in [('drums.wav', dict(song, _stems={'drums':media['drums']})), ('backing.wav', full)]:
        final = folder / name
        if final.is_file():
            continue
        with tempfile.NamedTemporaryFile(dir=folder, suffix='.wav', delete=False) as handle:
            temp = Path(handle.name)
        try:
            render_preview(dict(track, bars=[0., song['seconds']]), {}, {'parts':[]}, 0, 1, None, temp)
            with temp.open("rb") as written:
                os.fsync(written.fileno())
            temp.replace(final)
        finally:
            with suppress(FileNotFoundError):
                temp.unlink()
    return folder / 'backing.wav'


def _rows(words, mic, *, keep_lines=False):
    line = None
    rows = []
    keep_lines = keep_lines and any(w['mic'] == mic and ("line" in w or w.get("lineStart"))
                                    for w in words)
    for w in words:
        if w['mic'] != mic:
            continue
        start, end = round(1000*w['start']), round(1000*w['end'])
        if keep_lines:
            new_line = w.get("lineStart") or w.get("line") != line
            line = w.get("line")
        else:
            new_line = rows and (len(rows[-1][0]) >= 8 or start - rows[-1][1][-1][1] > 600)
        if not rows or new_line:
            rows.append(([], []))
        rows[-1][0].append(w['text'])
        rows[-1][1].append([start, end])
    return rows


@dataclass(frozen=True)
class Passage:
    start: float
    end: float
    title: str
    mics: tuple = ()
    first_bar: int = 0
    last_bar: int = 0
    pickup: float = 0.
    replies: tuple = ()

    @property
    def entry(self):
        return max(0., self.start + self.pickup)

    @property
    def label(self):
        if not self.first_bar:
            return self.title
        bars = (f"bars {self.first_bar}–{self.last_bar}" if self.first_bar != self.last_bar
                else f"bar {self.first_bar}")
        return f"{self.title} · {bars}"


def duet_clip(section):
    return next((clip for clip in section.get("clips", ()) if "turns" in clip), None)


def performance_passages(lead, sources, draft, *, chant_windows=None):
    """Read the actual saved part placements, including pre-navigation .oke versions."""
    bars, seconds = lead["bars"], lead["seconds"]
    names = {track["id"]: track.get("label", track["id"]) for track in carrier_tracks(lead)}
    parts = draft["parts"]
    backing = draft.get("okeLevels", {}).get("backing")
    edges = set(backing or [])
    passes = set()
    checks, short = {}, {}
    duet_entries = {}
    for p in parts:
        a, b = p["startBar"], p["endBar"]
        if not (0 <= a < b < len(bars)):
            continue
        edges.update((a, b))
        section = find_section(sources[p["sourceSong"]], p["section"])
        period = cycle(section) if p.get("repeat") else b - a
        if not period or period <= 0:
            period = max(1, b - a)
        if p.get("chantChoice"):
            # A carrier can play a short fill before there's room to sing.
            # Audition a complete pass actually present in the test recording.
            for first, start, _, _ in chant_passes(lead, p, section):
                last = min(first + period, b)
                if not (0 <= first < len(bars)):
                    continue
                passes.update((first, last))
                window = first, last, min(0., start-bars[first])
                (checks if last - first == period else short).setdefault(p["mic"], []).append(window)
                if chant_windows is not None:
                    chant_windows[start] = window
                    if "fillLines" in section:
                        # A live switch can enter on any bar line of the phrase.
                        chant_windows.update((bars[i], window) for i in range(first+1, min(last, len(bars))))
        else:
            passes.update(range(a, b, period))
            pickup = p.get("pickup", 0.)
            clip = duet_clip(section)
            if clip and clip.get("wordOffsets"):
                # Both stems share an audio file start, but only the caller
                # sings the pickup. The response may run to the very last beat.
                pickup = min(0., pickup + clip["wordOffsets"][0][0])
                duet_entries.setdefault(a, {})[p["mic"]] = pickup
            checks.setdefault(p["mic"], []).append((a, min(a + period, b), pickup))

    # Audition a cut-off pass only if this singer never has room for a whole one.
    checks = short | checks

    def spans(boundaries):
        result = []
        for a, b in pairwise(sorted(boundaries)):
            active = [p for p in parts if p["startBar"] <= a < p["endBar"]]
            full = backing and backing[0] <= a < backing[1]
            if not (0 <= a < b < len(bars)):
                continue
            start, end = max(0., bars[a]), min(seconds, bars[b])
            if (not active and not full) or start >= end:
                continue
            labels = dict.fromkeys([names.get(key, key) for p in active for key in p["instruments"]]
                                   + [p["partLabel"] for p in active if "partLabel" in p])
            if full:
                labels["Backing"] = None
            mics = tuple(sorted({p["mic"] for p in active}))
            entries = duet_entries.get(a, {})
            result.append(Passage(start, end, " + ".join(labels), mics, a+1, b,
                                  min(entries.values(), default=0.),
                                  tuple(mic for mic, offset in entries.items() if not offset)))
        return result

    def first_complete(items):
        return next((p for p in items if bars[p[0]] + p[2] >= 0 and bars[p[1]] <= seconds), items[0])

    sec_list = spans(edges)
    rep_list = spans(edges | passes)
    explicit_sections = draft.get("okeLevels", {}).get("sections") or ()
    if explicit_sections:
        built = []
        for item in explicit_sections:
            a, b = item["startBar"], item["endBar"]
            if not (0 <= a < b < len(bars)):
                continue
            start, end = max(0., bars[a]), min(seconds, bars[b])
            if start >= end:
                continue
            active = [p for p in parts if p["startBar"] < b and p["endBar"] > a]
            mics = tuple(sorted({p["mic"] for p in active}))
            label = item.get("label") or f"Section bars {a+1}–{b}"
            built.append(Passage(start, end, label, mics, a+1, b))
        if built:
            sec_list = built
            if not rep_list:
                rep_list = list(built)
    elif not sec_list:
        # Automatic fallback for full-song / multi-part `.oke` arrangements without short clip `parts`:
        # derive non-overlapping loopable passages directly from `lead["sections"]` (song sections or part spans).
        raw_secs = [s for s in (lead.get("sections") or ()) if isinstance(s, dict)]
        song_secs = [s for s in raw_secs if not str(s.get("id") or "").startswith("part-")]
        part_secs = [s for s in raw_secs if str(s.get("id") or "").startswith("part-")]
        built = []
        if song_secs:
            seen_bounds = set()
            ordered = sorted(song_secs, key=lambda s: (float(s.get("start", 0.)), float(s.get("end", 0.))))
            for idx_s, s in enumerate(ordered):
                s_start = max(0., float(s.get("start", 0.)))
                s_end = min(seconds, float(s.get("end", 0.)))
                if idx_s + 1 < len(ordered):
                    nxt_start = max(0., float(ordered[idx_s + 1].get("start", s_end)))
                    if nxt_start > s_start:
                        s_end = min(s_end, nxt_start)
                if s_end <= s_start or (round(s_start * 1000), round(s_end * 1000)) in seen_bounds:
                    continue
                seen_bounds.add((round(s_start * 1000), round(s_end * 1000)))
                a = min(range(len(bars)), key=lambda i: abs(bars[i] - s_start)) if bars else 0
                b = min(range(len(bars)), key=lambda i: abs(bars[i] - s_end)) if bars else 0
                if b <= a and a + 1 < len(bars):
                    b = a + 1
                label = str(s.get("label") or f"Section {len(built) + 1}")
                built.append(Passage(s_start, s_end, label, (), a + 1, max(a + 1, b)))
        elif part_secs and bars:
            p_edges = {0, len(bars) - 1}
            for s in part_secs:
                a, b = int(s.get("startBar", 0)), int(s.get("endBar", 0))
                if 0 <= a < b < len(bars):
                    p_edges.update((a, b))
            for a, b in pairwise(sorted(p_edges)):
                if not (0 <= a < b < len(bars)):
                    continue
                start, end = max(0., bars[a]), min(seconds, bars[b])
                if end <= start:
                    continue
                active_labels = list(dict.fromkeys(
                    str(s.get("label") or s.get("id") or "Part")
                    for s in part_secs
                    if int(s.get("startBar", 0)) <= a < int(s.get("endBar", 0))
                ))
                label = " + ".join(active_labels) if active_labels else f"Bars {a + 1}–{b}"
                built.append(Passage(start, end, label, (), a + 1, b))
        if built:
            sec_list = built
            if not rep_list:
                rep_list = list(built)

    return sec_list, rep_list, {mic: first_complete(opts) for mic, opts in checks.items()}


def holding_passages(lead, sources, draft):
    """Build holding-pattern passages from `hold bars A..B` directives."""
    holds = draft.get("okeLevels", {}).get("holds") or ()
    if not holds:
        return ()
    bars, seconds = lead["bars"], lead["seconds"]
    parts = draft.get("parts", ())
    result = []
    for item in holds:
        a, b = item["startBar"], item["endBar"]
        if not (0 <= a < b < len(bars)):
            continue
        start, end = max(0., bars[a]), min(seconds, bars[b])
        if start >= end:
            continue
        active = [p for p in parts if p["startBar"] < b and p["endBar"] > a]
        mics = tuple(sorted({p["mic"] for p in active}))
        pickups = []
        duet_entries = {}
        for p in active:
            if not (p["startBar"] <= a < p["endBar"]):
                continue
            section = find_section(sources[p["sourceSong"]], p["section"])
            period = cycle(section) if p.get("repeat") else p["endBar"] - p["startBar"]
            if not period or period <= 0:
                period = max(1, p["endBar"] - p["startBar"])
            if p.get("chantChoice"):
                for first, pass_start, _, _ in chant_passes(lead, p, section):
                    if first == a:
                        pickups.append(min(0., pass_start - bars[a]))
                        break
            elif (a - p["startBar"]) % period == 0:
                pickup = p.get("pickup", 0.)
                clip = duet_clip(section)
                if clip and clip.get("wordOffsets"):
                    pickup = min(0., pickup + clip["wordOffsets"][0][0])
                    duet_entries[p["mic"]] = pickup
                pickups.append(pickup)
        pickup = min(pickups, default=0.)
        if start + pickup < 0.:
            pickup = -start
        replies = tuple(mic for mic, offset in duet_entries.items() if not offset)
        title = item.get("label") or "Hold"
        result.append(Passage(start, end, title, mics, a + 1, b, pickup, replies))
    return tuple(result)


def part_envelope(part, bars, notes, end, *, first, next_start=np.inf):
    """Stereo mic gain on the recording clock. One strike per chord, including repeated keys."""
    start = max(0., bars[part["startBar"]])
    fade = part.get("fadeBars", 0)
    strike = part.get("strikeDb", 0)
    decay = part.get("decayDb", 0)
    if not (fade or strike or decay) or start >= end:
        return []
    times, gains = [start], [1.]
    if strike or decay:
        length = part.get("strikeMs", 100) / 1000
        peak = 10 ** (strike / 20)
        attacks = chord_onsets(n for n in notes if start <= n[0] < end)
        for at, following in zip(attacks, [*attacks[1:], end]):
            # Retrigger from the current tail, even if the singer is still holding a vowel.
            gap = following - at
            span = min(length, gap)
            if at > times[-1]:
                times.append(at)
                gains.append(gains[-1])
            rise = min(.004, span * .1)
            x = [rise, span * .15, span * .4, span]
            y = [peak, 1 + .72*(peak-1), 1 + .28*(peak-1), 1.]
            if decay:
                # A linear fall in dB gives a ringing string's exponential amplitude
                # decay. Sample it before playback and leave the room tail alone.
                duration = part["decayMs"] / 1000
                t = np.union1d(x, np.linspace(rise, min(gap, rise + duration), 25))
                y = np.interp(t, x, y) * 10 ** (decay / 20 * np.minimum(1., (t - rise) / duration))
                x = t
            times.extend(min(following, at + dt) for dt in x)
            gains.extend(y)
        if decay and attacks:
            # Let the synth release at its faded level before returning the mic to unity.
            release = part.get("tailMs", 2) / 1000
            reset = max(end, min(end + max(.3, release) + .3, next_start))
            hold = max(start, min(max((end + reset) / 2, end + release), reset - .004))
            # Adjacent parts can share a bar line. Reserve a few ms for the
            # transition instead of switching gain in a single sample.
            while times[-1] > hold:
                times.pop()
                gains.pop()
            if hold > times[-1]:
                times.append(hold)
                gains.append(gains[-1])
            times.append(reset)
            gains.append(1.)
    if fade:
        stop = min(end, bars[part["startBar"] + fade])
        # A cubic rise keeps the first few plucks well under the beat.
        grid = np.linspace(start, stop, fade * 4 + 1)
        points = np.union1d(times, grid)
        gain = np.interp(points, times, gains)
        gain *= np.minimum(1., (points - start) / (stop - start)) ** 3
        # A later loop on this mic must leave the preceding part at unity.
        before = [] if first else [(start, 1.)]
        return before + list(zip(points, gain))
    return list(zip(times, gains))


def mic_envelope(song, overrides=None):
    """Rebuild only gain points during a live edit, retaining the written fades and rests."""
    points = []
    for i, (part, end, following) in enumerate(song["builderEnvelopeParts"]):
        points.extend(part_envelope({**part, **(overrides or {})}, song["downbeats"], song["builderNotes"],
                                    end, first=i == 0, next_start=following))
    return points


def finished_lines(words, end):
    """Leave out the lines an early ending cuts off before the singer is half way through."""
    lines = {}
    for word in words:
        lines.setdefault(word.get("line", word["start"]), []).append(word["start"] < end)
    return [w for w in words
            if (sung := lines[w.get("line", w["start"])]) and sum(sung) * 2 >= len(sung)]


def prepare_version(path, version, *, two_player=False, live_cues=None):
    store = VersionStore(path, read_only=True)
    draft = store.read(version)
    if live_cues is not None:
        draft["micCues"] = live_cues
    sources = store.sources(version)
    lead = sources[draft['song']]
    # The native delay repeats the rendered live singer. Only the direct score goes to its carrier.
    dry = dict(draft, parts=[dict(p, delay=None) for p in draft['parts']])
    score = compile_draft(lead, sources, dry)
    cues = singer_cues(lead, score)
    bars = lead['bars']
    repeat = draft.get("okeLevels", {}).get("repeat")
    bpm = version_bpm(bars)
    if bpm is None:
        raise ValueError("The saved version has no usable bar grid")
    bed_source = lead
    if draft.get("testLead") or draft.get("okeLevels", {}).get("instrumental"):
        # Gold is an independent mic. The backing must not contain its guide.
        stems = lead["_stems"]
        bed_source = dict(lead, _stems={k: v for k, v in stems.items() if k in ("drums", "performance")})
    bed = _bed(path, bed_source)
    from backing_instruments import (
        _library_song_folder,
        discover_folder_stems,
        resolve_midi_for_song,
        resolve_obp_for_song_stem,
    )
    lead_id = lead.get("id") or draft.get("song")
    song_midi = resolve_midi_for_song(lead_id)
    instrument_stems = []
    for item in lead.get("instrumentMeta") or ():
        role = item.get("role")
        stem_path = lead.get("_stems", {}).get(role) if role else None
        if stem_path and Path(stem_path).is_file():
            is_drums = bool(item.get("isDrums", False))
            obp = resolve_obp_for_song_stem(lead_id, str(item["id"]), stem_path, is_drums=is_drums)
            instrument_stems.append(dict(
                id=item["id"],
                label=item["label"],
                isDrums=is_drums,
                gain=float(item.get("gain", 1.0)),
                path=stem_path,
                obp=obp,
                midi=str(song_midi) if (not is_drums and song_midi is not None) else None,
            ))
    if len(instrument_stems) < 2 and draft.get("oke"):
        instrument_stems = []  # The chart has chosen its backing: the prepared bed is all of it.
    elif len(instrument_stems) < 2:
        folder = _library_song_folder(lead_id)
        discovered = discover_folder_stems(folder) if folder is not None else []
        instrument_stems = discovered if len(discovered) >= 2 else []
    if fills := draft.get("okeLevels", {}).get("fills"):
        # The stems that are played need the same gaps filled as the mix.
        for spec in instrument_stems:
            if spec["id"].casefold() in ("drums", "bass"):
                spec["path"] = stem_fill.fill_file(spec["path"], lead["bars"], fills, path.parent / "performance-audio" / "fills")
    songs = {}
    lead_slots = lead_lanes(draft)
    primary = dict(words=saved_lead_words(lead), backingHarmonyMs=lead.get("backingHarmonyMs", []),
                   singers=lead.get("leadSingers", []), leadPitch=lead.get("leadPitch") or lead_pitch.archived(lead["_stems"].get("guide")))
    sheets = [primary, *lead.get("otherLeads", [])]
    assigned = {part["mic"] for part in draft["parts"]}
    timeline = draft.get("keyTimeline") or lead.get("detectedKeys", [])
    override = draft.get("globalVoice", DEFAULT) if draft.get("globalVoiceOn") else None
    mic_voices = draft.get("micVoices", {})
    if draft.get("oke"):
        sections, repeats, checks = performance_passages(lead, sources, draft)
        holds = holding_passages(lead, sources, draft)
    else:
        holds = ()
    song_start = 0.
    start_bar = (draft.get("okeLevels") or {}).get("startBar")
    if start_bar is not None:
        start_idx = int(start_bar) - int(lead.get("firstBar", 1))
        if 0 <= start_idx < len(bars):
            song_start = max(0., float(bars[start_idx]))
    song_end = float(lead['seconds'])
    end_bar = (draft.get("okeLevels") or {}).get("endBar")
    if end_bar is not None:
        end_idx = int(end_bar) - int(lead.get("firstBar", 1)) + 1
        if 0 < end_idx < len(bars):
            song_end = min(song_end, float(bars[end_idx]))
    if song_start >= song_end:
        song_start = 0.
    if end_bar is not None:
        sheets = [dict(sheet, words=finished_lines(sheet["words"], song_end)) for sheet in sheets]
        primary = sheets[0]
    for mic in (1, 2, 3, 0):
        is_lead = mic in lead_slots
        words, together = cues["words"], []
        # A spare mic switched to dry voice can double the primary singer. An
        # authored accompaniment keeps its own score and a distinct lead its own chart.
        chart = primary["backingHarmonyMs"] if mic not in assigned else []
        sung = primary["leadPitch"] if mic not in assigned else None
        if is_lead:
            index = lead_slots.index(mic)
            sheet = sheets[index] if index < len(sheets) else primary
            words = [dict(w, mic=mic) for w in sheet["words"]]
            chart = sheet.get("backingHarmonyMs", [])
            sung = sheet.get("leadPitch")
            if len(sheet.get("singers", ())) > 1:
                together = sheet["singers"]
        key = f'built-{version}-mic-{mic}'
        if mic == 0 and "leadLayout" not in draft:
            key = f"built-{version}-lead"
        title = f"{draft['name']} · {draft.get('micLabels', {}).get(str(mic)) or f'Mic {mic or 4}'}"
        notes = [[e['start'],e['end'],e['pitch'],e['previousPitch'],e['glideMs']/1000,e['velocity']/127]
                 for e in score['events'] if e['mic']==mic]
        effects = []
        shape_parts = []
        presets = []
        blends = []
        parts = sorted((p for p in draft["parts"] if not is_lead and p["mic"] == mic),
                       key=lambda p: p["startBar"])
        for p, following in pairwise([*parts, None]):
            presets.append(effective_sound(draft, p))
            blends.append(p.get("robotVocal"))
            delay = p.get('delay') or {}
            end = min(lead['seconds'], bars[p['endBar']] + p.get("stopOffset", 0))
            next_start = bars[following["startBar"]] + following.get("pickup", 0) if following else np.inf
            shape_parts.append((p, end, next_start))
            reset = delay.get('resetBar')
            effects.append([max(0, bars[p['startBar']] + p.get("pickup", 0)), end, min(end,bars[reset]) if reset is not None else end,
                            delay.get('beats',0),delay.get('decay',0),float("elide" in p or "elideByBar" in p)])
        songs[key] = dict(id=key,title=title,label=title,artist=lead['artist'],part='',
                          track=f'built-{version}', loopFamily=key, loopScheme='song-sections-v1',
                          # On a built version "Full" is its lead + drums and "Stripped" its drums.
                          cuts=True, bed=bed, guide=None, start=song_start,end=song_end,loop=False,
                          percussion=lead.get("percussion", ()),
                          instrumentStems=instrument_stems,
                          bpm=bpm, beat_zero=bars[0],downbeats=bars,rows={'lead':_rows(words, mic, keep_lines=bool(draft.get('oke')))},
                          cue=[],key=timeline[0]['key'] if timeline else '',keyTimeline=timeline,scoreId=key,backingScoreId=key, builderVersion=version,
                          backingHarmonyMs=chart, leadPitch=sung,
                          builderNotes=notes, builderEffects=effects, builderPresets=presets, builderMic=mic or 4, builderLead=is_lead,
                          builderGlobalVoice=override, builderMicVoice=mic_voices.get(str(mic or 4)))
        songs[key]["builderDips"] = dips(w for w in words if w["mic"] == mic)
        if together:
            # One window keeps a line and a color for each singer.
            roles = ["lead", *("part:" + s["id"] for s in together[1:])]
            songs[key]["singers"] = {role: s["label"] for role, s in zip(roles, together)}
            songs[key]["rows"] = {role: _rows([dict(w, mic=mic) for w in s["words"]], mic, keep_lines=True)
                                  for role, s in zip(roles, together)}
        if draft.get("testLead") and is_lead and mic == 0:
            songs[key]["continuousGuide"] = lead["_stems"]["guide"]
        elif str(mic) in draft.get("partGuides", {}):
            songs[key]["continuousGuide"] = lead["_stems"][draft["partGuides"][str(mic)]]
        if str(mic) in draft.get("partScoreGuides", {}):
            songs[key]["scoreGuide"] = lead["_stems"][draft["partScoreGuides"][str(mic)]]
        if any(value is not None for value in blends):
            songs[key]["builderBlends"] = blends
            # An authored dry blend or voice preset needs its original engine.
            if (draft.get("oke") and not any(blends) and not override and
                    str(mic) not in mic_voices and
                    not any(p.get("voicePreset") for p in draft["parts"] if p["mic"] == mic)):
                songs[key]["builderRobotDefault"] = True
        if shape_parts and notes:
            songs[key]["builderEnvelopeParts"] = shape_parts
            if envelope := mic_envelope(songs[key]):
                songs[key]["builderEnvelope"] = envelope
        if draft.get("oke") and not is_lead and mic in assigned:
            # Keep the actual authored period. A duet may only enter every
            # other line, so its two singers must share the same bar range.
            songs[key]["checkBars"] = checks.get(mic)
            songs[key]["chantSpans"] = [(p["startBar"], p["endBar"]) for p in draft["parts"] if p["mic"] == mic]
            songs[key]["builderDuetHold"] = any(
                p["mic"] == mic and duet_clip(find_section(sources[p["sourceSong"]], p["section"]))
                for p in draft["parts"])
            songs[key]["naturalTakes"] = any(p["mic"] == mic and ("pickup" in p or p.get("chantChoice"))
                                             for p in draft["parts"])
            songs[key]["recordedPhrases"] = list(recorded_phrases(lead, sources, draft["parts"], mic))
        for option in draft.get("chantOptions", []):
            if option["mic"] != mic:
                continue
            selected = choose_chant(draft, option)
            sheet = compile_draft(lead, sources, selected, words_only=True)
            windows = {}
            _, option_repeats, option_checks = performance_passages(lead, sources, selected, chant_windows=windows)
            donor_src = sources[option["sourceSong"]]
            sec = find_section(donor_src, option["section"])
            fill_lines = sec.get("fillLines")
            if not fill_lines:
                first_b = max(0, round(sec.get("originPhase", sec.get("startBar", 0))))
                n_b = max(1, int(sec.get("cycleBars") or 1))
                donor_bars = donor_src["bars"]
                if first_b + n_b < len(donor_bars):
                    fill_lines = [float(donor_bars[first_b + i]) for i in range(n_b + 1)]
                else:
                    fill_lines = [float(sec["start"]), float(sec["end"])]
            option_entry = dict(
                id=f"arr-{option['label']}",
                label=option["label"],
                recording=option["sourceSong"],
                naturalBars=max(1, len(fill_lines) - 1),
                continuous=False,
                start=float(sec["start"]),
                end=float(sec["end"]),
                cutStart=float(donor_src.get("cutStart", 0.0)),
                fillLines=list(fill_lines),
                words=sec.get("words", []),
                lineStarts=sec.get("lineStarts", [0]),
                guide=donor_src.get("_stems", {}).get("guide"),
            )
            songs[key].setdefault("chants", {})[option["label"]] = dict(
                okeRepeats=option_repeats, checkBars=option_checks.get(mic), chantWindows=windows,
                rows={"lead": _rows(sheet["words"], mic, keep_lines=True)},
                recordedPhrases=list(recorded_phrases(lead, sources, selected["parts"], mic)),
                entry=option_entry)
        if draft.get("oke") and (opening := draft.get("libraryChants", {}).get(str(mic))):
            import chant_library
            # Use the same projection as the live picker, backed by the archived guide.
            entry = opening["entry"]
            guide = sources[entry["recording"]]["_stems"]["guide"]
            song = songs[key]
            take = chant_library.project_chant(entry, song, requested_bars=opening["bars"],
                                               speed_mult=opening["speed"], spans=song["chantSpans"],
                                               guide_path=guide)
            song.update(take)
            options = {entry["label"]: dict(take, entry=dict(entry, guide=guide), okeRepeats=repeats)}
            for name, other in song.get("chants", {}).items():
                options.setdefault(name, other)
            song["chants"] = options
    for item in songs.values():
        attach(item, lead.get("timing"), lead.get("tempoOriginal", False))
        if lead.get("tempoOriginal") and not lead.get("timing"):
            item["eighths"] = [bars[0], bars[0]+30/bpm]
            item["tempoOriginal"] = True
    first = next(iter(songs.values()))
    if draft.get("oke"):
        first.update(okeSections=sections, okeRepeats=repeats, okeText=draft["oke"],
                     micCues=draft.get("micCues", []))
        if holds:
            first["okeHolds"] = holds
        if repeat:
            first["repeatForever"] = (Passage(0., lead["seconds"], "Whole song") if repeat == "full"
                                      else Passage(bars[repeat[0]], bars[repeat[1]],
                                                   f"Bars {repeat[0]+1}–{repeat[1]}"))
    else:
        first["okeText"] = _synthesize_oke(draft, lead, sources)
    first["leadVocalMode"] = vocal_mode(draft)
    first["leadVocalEngine"] = draft.get("vocalEngine")
    first["builderVersionName"] = draft["name"]
    first["performanceControls"] = draft.get("performanceControls", [])
    if two_player:
        from two_player import project
        return project(songs, draft, lead)
    return songs


def _synthesize_oke(draft, lead, sources):
    """Readable .oke representation for built versions saved without raw .oke text."""
    lines = ["// Reconstructed from a saved score", f"// {draft.get('name', lead.get('title', 'Built arrangement'))}"]
    mic_letters = {1: "B", 2: "C", 3: "D", 0: "A", 4: "A"}
    names = {track["id"]: track.get("label", track["id"]) for track in carrier_tracks(lead)}
    for part in draft.get("parts", ()):
        src = sources.get(part.get("sourceSong"), {})
        sec = find_section(src, part.get("section")) if src else None
        phrase = (sec.get("label") or sec.get("text") or part.get("section") or "phrase") if sec else "phrase"
        letter = mic_letters.get(part.get("mic"), "B")
        rec = part.get("sourceSong") or lead.get("id", "song")
        if part.get("repeat") and sec and cycle(sec):
            lines.append(f'{letter} loops "{phrase}" in {rec} every {cycle(sec)} bars')
        else:
            lines.append(f'{letter} sings "{phrase}" in {rec}')
        carriers = [f'"{names.get(cid, cid)}"' for cid in part.get("instruments", ())]
        if carriers:
            lines.append("  carrier = " + " + ".join(carriers))
        if part.get("startBar") is not None and part.get("endBar") is not None:
            lines.append(f"  during = bars {part['startBar'] + 1}..{part['endBar']}")
    lines.append("")
    lines.append(f"A leads {lead.get('id', draft.get('song', 'song'))}.full")
    return "\n".join(lines) + "\n"


def prepare_plugins(audio, mic, names):
    engines = {SOUNDS[key].engine for key in names if key}
    for engine, label in [('TAL', 'TAL-Vocoder-2'), ('Chorale', 'Chorale')]:
        if engine in engines and not audio.call('builder_plugin', mic-1, int(engine=='Chorale')):
            raise ValueError(f'{label} is required for this version on Mic {mic}')


def dips(words):
    """When a robot drops for a moment: as each word that starts with a consonant begins. The sound of the
    record comes from its singer closing their mouth there. W, y and a silent h don't."""
    return sorted({w["start"] for w in words
                   if re.match(r"[^\W\d_aeiouwy]", text := re.sub(r"^\W+", "", w["text"].lower()))
                   and not re.match("hour|honest|heir|honou?r", text)})


def install_scores(audio, songs):
    pointer = C.POINTER(C.c_double)
    for key,song in songs.items():
        if audio.backing_ids.get(key)==key:
            continue
        notes = np.ascontiguousarray(song['builderNotes'], dtype=np.float64).reshape(-1,6)
        effects = np.ascontiguousarray(song['builderEffects'], dtype=np.float64).reshape(-1,6)
        grid, size = native_grid(song)
        bars = np.ascontiguousarray(grid, dtype=np.float64)
        # A score saved before per-part presets may have only timed notes.
        if len(notes) and not len(effects):
            start, end = notes[:, 0].min(), notes[:, 1].max()
            effects = np.array([[start, end, end, 0., 0., 0.]])
        names = song.get('builderPresets', [DEFAULT] * len(effects))
        if len(names) != len(effects):
            raise ValueError('Each builder effect requires one voice preset')
        blends = song.get("builderBlends", [None] * len(names))
        sounds = [replace(SOUNDS[name], high=5500, consonants=0,
                          attack=2, brightness=.38, air_db=-5)
                  if name == DEFAULT and blend is not None else SOUNDS[name]
                  for name, blend in zip(names, blends, strict=True)]
        patches = np.ascontiguousarray([s.parameters() for s in sounds], dtype=np.float64)
        sounds = [song.get('builderGlobalVoice') or song.get('builderMicVoice')] if song.get('builderLead') else names
        prepare_plugins(audio, song.get('builderMic', 1), sounds)
        args = (key.encode(), notes.ctypes.data_as(pointer), len(notes), effects.ctypes.data_as(pointer),
                len(effects), patches.ctypes.data_as(pointer), song['bpm'], bars.ctypes.data_as(pointer), size)
        carrier = song.get('builderCarrier')
        if carrier is not None:
            partials = np.asarray(carrier, dtype=np.float64).reshape(-1, 5)
            indices = partials[:, :3]
            if (not np.isfinite(partials).all() or np.any(indices != np.floor(indices))
                    or np.any(np.abs(partials[:,3:]) > np.finfo(np.float32).max)
                    or np.any(indices < [0, 1, 0]) or np.any(indices >= [len(notes), 65, 24])):
                raise ValueError('Invalid note index, harmonic or speech band in carrier')
            partials = np.ascontiguousarray(partials[np.argsort(indices[:, 0], kind='stable')])
            args += (partials.ctypes.data_as(pointer), len(partials))
        if song.get("builderEnvelope"):
            points = np.ascontiguousarray(song["builderEnvelope"], dtype=np.float64).reshape(-1, 2)
            if (not np.isfinite(points).all() or np.any(np.diff(points[:, 0]) < 0)
                    or np.any(points[:, 1] < 0) or np.any(points[:, 1] > 4) or points[-1, 1] != 1):
                raise ValueError("Invalid part gain envelope")
            if carrier is None:
                args += (None, 0)
            audio.call('builder_score_shaped', *args, points.ctypes.data_as(pointer), len(points))
        else:
            audio.call('builder_score_voiced' if carrier is None else 'builder_score_carrier', *args)
        if song.get("builderDips"):
            times = np.array(song["builderDips"], dtype=np.float64)
            audio.call('score_dips', key.encode(), times.ctypes.data_as(pointer), len(times))
        guide_path = Path(song["scoreGuide"]) if song.get("scoreGuide") else (
            Path(song["continuousGuide"]).with_suffix(".guide") if song.get("continuousGuide") else None
        )
        if guide_path and guide_path.is_file():
            guide_data = np.fromfile(guide_path, dtype=np.float32)
            if len(guide_data) >= 4 and len(guide_data) % 4 == 0:
                audio.call('score_guide', key.encode(),
                           guide_data.ctypes.data_as(C.POINTER(C.c_float)), len(guide_data) // 4)
        audio.backing_ids[key]=key
        audio.version_labels[key]={'all':'Built arrangement'}


def activate(desk, songs, *, playlist=False, play=False, continuous=False):
    install_scores(desk.audio,songs)
    # Waiting until the entire score and bed are ready keeps the outgoing performance intact.
    desk.audio.call('transport',0,0)
    desk.audio.call('backing_enabled',False)
    desk.cancel_launch()
    desk.test.set_inputs([False] * 4, start=False)
    for i in range(3):
        for name, value in [('pulse.enabled', False), ('delay.enabled', False), ('reverb', 0)]:
            desk.set_lane_control(i, name, value)
    desk.ready=False
    desk.resume_playing=False
    desk.resume_at=0
    desk.selected_mix=None
    desk.active_path=None
    desk.active_assignment=None
    desk.duration=0
    desk.backing=None
    desk.master_clock=None
    desk.playing_slot=None
    desk.slot_clocks.clear()
    desk.actions.clear()
    assign_singers(desk, songs)
    if hasattr(desk, "refresh_builder_lists"):
        desk.refresh_builder_lists(songs)
    else:
        desk.refresh_lists()
    for song in songs.values():
        desk.slot_clock(song["builderMic"], song["id"])
    target_bpm = next(iter(songs.values()))['bpm']
    if hasattr(desk, "apply_song_bpm"):
        desk.apply_song_bpm(target_bpm, continuous=continuous)
    else:
        desk.tempo.set_value(target_bpm)
    desk.active_source_slot = 1
    desk.apply_mutes()
    desk.configure()
    desk.resume_playing = play and desk.open_audio()
    desk.select_source()
    desk.update_pane_audio()
    desk.test.apply_sticky()
    desk.save()


def assign_singers(desk, songs, *, live=False, keep_mix=False):
    if hasattr(desk, "batch_configure"):
        with desk.batch_configure():
            return _assign_singers(desk, songs, live=live, keep_mix=keep_mix)
    return _assign_singers(desk, songs, live=live, keep_mix=keep_mix)


def _assign_singers(desk, songs, *, live=False, keep_mix=False):
    for key in list(desk.builder_songs):
        if key not in songs:
            del desk.builder_songs[key]
            desk.songs.pop(key, None)
    desk.builder_songs.update(songs)
    desk.songs.update(songs)
    version = next(iter(songs.values()))
    desk.sections.reset(version)
    lead_mode = version["leadVocalMode"]
    for strip in desk.strips:
        if strip["lyrics"] not in desk.songs:
            strip["lyrics"] = None
    for key, song in songs.items():
        lane = song["builderMic"] - 1
        voice = VOICE_IDS.get(song.get("builderMicVoice"), 0) if song["builderLead"] else 1
        strip = desk.strips[lane]
        strip["lyrics"] = key
        if keep_mix:
            continue
        strip.update(anchor="natural", voice=song.get("robotVoice", voice), midi_version="all")
        if not live:
            strip.update(playback_mode="full", muted=False)
        if song.get("builderBlends"):
            # The carrier supplies the pitch. Leave the direct voice unshifted.
            desk.vocal_modes[lane].set_active_id("off")
        if song["builderLead"]:
            if version.get("leadVocalEngine"):
                desk.vocal_engines[lane].set_active_id(version["leadVocalEngine"])
            desk.vocal_modes[lane].set_active_id(lead_mode)
            desk.strips[lane]["anchor"] = "natural" if lead_mode == "off" else "autotune"
