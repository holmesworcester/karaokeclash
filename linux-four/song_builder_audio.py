"""Compile bar-anchored singer parts and render them with MIDI Zone's Synth Voice."""
from bisect import bisect_left, bisect_right
from contextlib import ExitStack, contextmanager
import ctypes
import ctypes.util
from functools import lru_cache
from itertools import pairwise
import json
import math
import os
from pathlib import Path
import re
import subprocess
import threading
import wave

import numpy as np

from recording_timing import at_phase, phase_at, read_timing, timing_path

SAMPLE_RATE = 24000


def bar_phase(bars, seconds):
    i = max(0, min(len(bars) - 2, bisect_right(bars, seconds) - 1))
    return i + (seconds - bars[i]) / (bars[i + 1] - bars[i])


def bar_time(bars, phase):
    i = max(0, min(len(bars) - 2, math.floor(phase)))
    return bars[i] + (phase - i) * (bars[i + 1] - bars[i])


def song_phase(song, seconds):
    return phase_at(song["timing"], seconds) if song.get("timing") else bar_phase(song["bars"], seconds)


def song_time(song, phase):
    return at_phase(song["timing"], phase) if song.get("timing") else bar_time(song["bars"], phase)


def catalog(zone_path):
    return json.loads((Path(zone_path) / 'library.json').read_text())


def _edition(zone_path, song_id):
    if not re.fullmatch(r'[A-Za-z0-9_-]+', song_id):
        raise ValueError('Invalid recording ID')
    data = json.loads((Path(zone_path) / 'songs' / (song_id + '.json')).read_text())
    cut = next((c for c in data['cuts'] if c['id'] == 'full'), None)
    if cut is None:
        raise ValueError('This recording has no full cut')
    return data, cut


def lead_words(lines, seconds):
    """Keep full-sheet line IDs, even where no selectable lyric section exists."""
    words = []
    seen = set()
    for line_id, line in enumerate(lines):
        for text, start_ms, stop_ms in line:
            a, b = max(0., start_ms / 1000), min(seconds, stop_ms / 1000)
            key = text, a, b
            if a < b and text.strip() and key not in seen:
                words.append(dict(mic=0, text=text, start=a, end=b, line=line_id))
                seen.add(key)
    return sorted(words, key=lambda w: (w["start"], w["line"]))


def saved_lead_words(song):
    if "leadWords" in song:
        return song["leadWords"]
    # Old immutable snapshots may predate saving the complete lyric sheet.
    seen = set()
    result = []
    for section in song.get("sections", ()):
        for text, a, b in section["words"]:
            if (text, a, b) not in seen and b > a:
                seen.add((text, a, b))
                result.append(dict(mic=0, text=text, start=a, end=b))
    return sorted(result, key=lambda w: w["start"])


def sections_from_cut(cut, timing=None):
    items = []
    moved = timing and timing["bars"] != cut["bars"]
    words = [w for line in cut.get('lyricLines', []) for w in line]
    for section in cut.get('lyricSections', []):
        first, end = section['first'], section['end']
        if first < 0 or end <= first or end >= len(cut['bars']):
            continue
        a = max(0, section.get('lyricStart', round(cut['bars'][first] * 1000)))
        b = min(round(cut['seconds'] * 1000), section.get('lyricEnd', round(cut['bars'][end] * 1000)))
        if b <= a:
            continue
        if moved:
            # A pickup or release can cross a boundary after a bar edit.
            # Keep the recorded words and section identities on their original clock.
            first = max(0, math.floor(phase_at(timing, a/1000)))
            end = min(len(timing["bars"])-1, math.ceil(phase_at(timing, b/1000)))
        sung = [[w, max(a, x)/1000, min(y, b)/1000] for w, x, y in words if x < b and a < y]
        items.append(dict(id=f's-{a}-{b}', label=section['label'], startBar=first,
                          endBar=end, start=a/1000, end=b/1000, words=sung,
                          text=' '.join(w[0] for w in sung)))
    return items


def lyric_lines(zone_path, song_id):
    _, cut = _edition(zone_path, song_id)
    return [" ".join(word[0] for word in line) for line in cut.get("lyricLines", [])]


def section_index(zone_path, song_id):
    return sections_from_cut(_edition(zone_path, song_id)[1])


def vocal_score(record, start, seconds):
    """Put harmony entries and effective keys on the saved version's zero-based clock."""
    from song_key import key_timeline, vocal_key_source
    lo, hi = round(start * 1000), round((start + seconds) * 1000)
    harmony = [[max(a, lo) - lo, min(b, hi) - lo, notes]
               for a, b, notes in record.get("backingHarmonyMs", []) if a < hi and b > lo]
    tuning = vocal_key_source(record)
    if "keyTimeline" in tuning or tuning.get("keyChanges"):
        keys = [dict(row, startMs=max(lo, row["startMs"]) - lo, endMs=row["endMs"] - lo)
                for row in key_timeline(tuning, hi) if row["endMs"] > lo and row["key"]]
    else:
        from song_builder_keys import source_keys
        fallback = tuning.get("key") if tuning.get("keySource") != "detected" else None
        keys = source_keys(tuning.get("keyDetection", {}), fallback, start, seconds)
    result = dict(backingHarmonyMs=harmony, detectedKeys=keys)
    if pitch := record.get("leadPitch"):
        step = pitch["stepMs"]
        result["leadPitch"] = dict(pitch, cents=pitch["cents"][round(lo / step):round(hi / step)])
    return result


@lru_cache(maxsize=512)
def _import_audio(path, mtime):
    manifest = json.loads(path.read_text())
    cuts = {}
    for cut in manifest["cuts"]:
        folder = path.parent / cut["audio"]
        score = {k: manifest[k] for k in ("key", "keySource") if k in manifest}
        if cut["id"] == "full" and "keyDetection" in manifest:
            score["keyDetection"] = manifest["keyDetection"]
        score.update({k: cut[k] for k in ("key", "keySource", "keyDetection", "backingHarmonyMs", "leadPitch") if k in cut})
        if manifest.get("keySource") == "provided" and cut.get("keySource") != "provided":
            score.update(key=manifest["key"], keySource="provided")
        cuts[cut["id"]] = dict(id=path.parent.name + "/" + cut["id"], bed=folder / "backing.wav",
                               guide=folder / "guide.wav", rows=cut.get("rows", {}),
                               family=manifest.get("loopFamily"), role=cut.get("loopRole"),
                               end=cut.get("end"), **score)
    return cuts


def _import_vocal_score(entry, imports):
    sidecar = entry["bed"].with_name("backing-harmonies.json")
    if "backingHarmonyMs" in entry or not sidecar.is_file():
        return entry
    from prepare_backing_harmonies import current_chart
    chart = json.loads(sidecar.read_bytes())
    group, sep, cut = chart.get("backingId", "").partition("/")
    if not sep or group in (".", "..") or not group:
        return entry
    manifest = imports / group / "song.json"
    if manifest.is_file():
        other = _import_audio(manifest, manifest.stat().st_mtime_ns).get(cut)
        if current_chart(chart, entry, other, entry["bed"]):
            return dict(entry, backingHarmonyMs=chart["backingHarmonyMs"])
    return entry


def _find_stems(root, key, cut):
    """Resolve only assets from this edition on the desk playback clock."""
    desk = root / 'private/linux-four'
    runtime_config = Path.home() / '.config/karaokeclash/runtime'
    runtime = os.environ.get('KARAOKE_RUNTIME') or (runtime_config.read_text().strip()
                                                     if runtime_config.is_file() else None)
    guides = []
    imports = Path(os.environ.get('KARAOKE_IMPORTS', desk / 'songs'))
    imported = None
    if '/' in key:
        group, cut_id = key.split('/', 1)
        manifest = imports / group / 'song.json'
        if manifest.is_file():
            imported = _import_audio(manifest, manifest.stat().st_mtime_ns).get(cut_id)
        if imported is None:
            return {}, {}
    else:
        # A legacy family can acquire a Full master while keeping its old catalog key.
        # Look for the authored full-role cut on this recording's clock.
        for manifest in sorted(imports.glob('*/song.json')):
            for candidate in _import_audio(manifest, manifest.stat().st_mtime_ns).values():
                end = candidate["end"]
                if candidate["family"] == key and candidate["role"] == "full" and end is not None and abs(
                        end - (cut.get('start', 0) + cut['seconds'])) < .01:
                    imported = candidate
                    break
            if imported:
                break
    if imported:
        folder = imported["bed"].parent
        guides.append(folder / 'guide.wav')
    else:
        folder = desk / 'playback' / key
        guides.append(folder / 'guide.wav')
        parent = {"Doin' It Right - Vocoder": "Doin' It Right", '2Fly - Rap': '2Fly',
                  'O Superman - Ah': 'O Superman'}.get(key, key)
        folder = desk / 'playback' / parent
        if key == 'Bellissima' and (desk / 'playback/Bellissima - Radio Mix/drums.wav').is_file():
            folder = desk / 'playback/Bellissima - Radio Mix'
            guides = []
        roots = [Path(os.environ.get('KARAOKE_FOUR_LIBRARY', root / 'chants-lbd/media')),
                 root / 'playground-integrated/o-superman']
        if runtime:
            roots.append(Path(runtime) / 'assets/chants')
            if key == 'Get Low':
                guides.append(Path(runtime) / 'mockups/four-mics/media/get-low/guide.m4a')
        if not (key == 'Bellissima' and folder.name == 'Bellissima - Radio Mix'):
            guides.extend(f / (key + ' - Guide.m4a') for f in roots)
    candidates = {'guide': guides, 'drums': [folder / 'drums.wav']}
    record = _import_vocal_score(imported, imports) if imported else {}
    backing = folder / 'backing.wav'
    sidecar = backing.with_suffix('.key.json')
    if not record.get('keyDetection') and backing.is_file() and sidecar.is_file():
        observed = json.loads(sidecar.read_bytes())
        stamp = backing.stat()
        if observed.get('audioStamp') == [stamp.st_size, stamp.st_mtime_ns]:
            record = dict(record, keyDetection=observed)
    stems = {role: str(next(p for p in paths if p.is_file())) for role, paths in candidates.items()
             if any(p.is_file() for p in paths)}
    if not imported and "guide" in stems:
        from prepare_backing_harmonies import recorded_guide_chart
        chart = recorded_guide_chart(desk/"playback"/key, key, stems["guide"], backing)
        if chart:
            record = dict(record, backingHarmonyMs=chart)
    return stems, vocal_score(record, cut.get("start", 0), cut["seconds"])


def _other_leads(zone, key, cut, stems):
    """Pair singer editions only when their backing file and cut clock are identical."""
    if "/" not in key or "drums" not in stems:
        return []
    group, cut_id = key.split("/", 1)
    root = Path(os.environ.get("KARAOKE_DATA", zone.parent.parent))
    imports = Path(os.environ.get("KARAOKE_IMPORTS", root / "private/linux-four/songs"))
    folder = Path(stems["drums"]).parent
    master = folder / "backing.wav"
    if not master.is_file() or master.stat().st_nlink < 2:
        return []
    matches = {}
    for other in imports.glob("*/" + folder.name + "/backing.wav"):
        if other.parent == folder or not other.samefile(master):
            continue
        matches[other.parent.parent.name + "/" + cut_id] = other
    sheets = []
    if matches:
        for entry in catalog(zone):
            if entry.get("key") not in matches:
                continue
            data, sibling = _edition(zone, entry["id"])
            if abs(sibling.get("start",0)-cut.get("start",0)) > .002 or abs(sibling["seconds"]-cut["seconds"]) > .002:
                continue
            lines = sibling.get("lyricLines", [])
            if lines and lines != cut.get("lyricLines"):
                _, score = _find_stems(root, entry["key"], sibling)
                sheets.append(dict(label=data["title"], words=lead_words(lines, cut["seconds"]),
                                   backingHarmonyMs=score.get("backingHarmonyMs", [])))
    return sheets


def lead_lanes(draft):
    """Mics that sing a lead sheet in a natural voice, in the order of the sheets."""
    if "leadMics" in draft:
        return tuple(draft["leadMics"])
    return {"shared": (0,), "duet": (0,3), "trio": (0,3,2)}[draft.get("leadLayout", "shared")]


def _tracks(zone, version):
    return json.loads((zone / 'assets' / (version['asset'] + '.json')).read_text())['tracks']


def section_voice(section, voice_id):
    words = section.get("wordsByVoice", {}).get(voice_id)
    if words is None:
        return section
    return dict(section, words=words, text=" ".join(w[0] for w in words))


def resolved_voices(root, key, cut):
    if "vocalLeads" in cut:
        return cut["vocalLeads"]
    if not re.fullmatch(r"[\w-]+/[\w-]+", key):
        return []
    from prepare_vocal_leads import cached_leads, cache_dir, source_files
    from vocal_leads import cut_voices
    songs = Path(os.environ.get("KARAOKE_IMPORTS", root/"private/linux-four/songs"))
    leads = cached_leads(cache_dir(root), songs, key)
    if not leads and (songs/key.split("/")[0]/"song.json").is_file():
        try:
            song, _ = source_files(songs,key)
        except StopIteration:
            return []
        leads = song.get("vocalLeads", {})
    return cut_voices(leads, cut.get("start",0), cut["seconds"])


def load_song(zone_path, song_id, arrangement=None, *, vocals_only=False):
    zone = Path(zone_path)
    data, cut = _edition(zone, song_id)
    import backing_midi as bed
    versions = list(cut['versions'])
    stems, score = ({}, {}) if vocals_only and arrangement != bed.OPTION else _find_stems(
        Path(os.environ.get('KARAOKE_DATA', zone.parent.parent)), data.get('key', song_id), cut)
    guide = bed.guide_path(zone, song_id)
    if 'drums' in stems and guide.is_file():
        path = Path(stems['drums']).with_name(bed.SCORE)
        if path.is_file():
            versions.append(dict(id=bed.OPTION, label=bed.LABEL, asset=bed.OPTION + '-' + song_id))
    version = next((v for v in versions if v['id'] == (arrangement or 'dettato')), None)
    if version is None:
        if arrangement or not versions:
            raise ValueError('Arrangement unavailable for this recording')
        version = versions[0]
    parts, voices, percussion = [], [], []
    by_track = {}
    def read_version(item, vocal_only=False):
        for i, track in enumerate(_tracks(zone, item)):
            if not track['notes']:
                continue
            drum = track['channel'] == 9
            label = track['name']
            is_voice = item['id'] == 'melody' or bool(re.search(
                r'\b(voices?|vocals?|singers?|choir|oohs?|aahs?)\b', label, re.I))
            if vocal_only and (drum or not is_voice):
                continue
            lane = dict(id=f"{item['asset']}:{i}", label=label, notes=[
                [x/1000, y/1000, k, v] for x, y, k, v in track['notes'] if y > x])
            lane.update(channel=track['channel'], program=track.get('program', 0),
                        bank=track.get('bank', 128 if drum else 0))
            (percussion if drum else voices if is_voice else parts).append(lane)
            if not vocal_only and not drum:
                by_track[i] = lane['id']

    if version['id'] == bed.OPTION:
        if not vocals_only:
            parts, percussion = bed.lanes(path, cut.get('start', 0), cut['seconds'])
        notes = [[a/1000, b/1000, k, v] for a,b,k,v in json.loads(guide.read_bytes())]
        if notes:
            voices.append(dict(id='bed-vocals', label='Isolated vocals', notes=notes,
                               channel=0, bank=0, program=52))
    else:
        read_version(version, vocal_only=vocals_only)
    if not voices and version['id'] != bed.OPTION:
        # An instrumental arrangement can borrow the edition's scored vocal on the same cut clock.
        for alternate_id in ('dettato', 'melody'):
            alternate = next((v for v in versions if v['id'] == alternate_id and v != version), None)
            if alternate is not None:
                read_version(alternate, vocal_only=True)
                if voices:
                    break
    # Reviewed lead first, then the named isolated/combined vocal stem, then model tracks.
    voices.sort(key=lambda p: (0 if 'lead vocal' in p['label'].lower() else
                                1 if 'lead' in p['label'].lower() else 2))
    patterns = []
    for p in [*version.get('patterns', []), *version.get('groupPatterns', [])]:
        ids = [by_track[i] for i in p.get('tracks', [p.get('track')]) if i in by_track]
        if ids:
            patterns.append(dict(length=p['length'], hits=p['hits'], instruments=ids))
    timing = read_timing(timing_path(zone, song_id), cut["seconds"], cut["bars"],
                         [data.get("key", song_id),cut.get("start",0)])
    sections = sections_from_cut(cut, timing)
    root = Path(os.environ.get("KARAOKE_DATA", zone.parent.parent))
    resolved = resolved_voices(root, data.get("key", song_id), cut)
    if resolved:
        for section in sections:
            a,b = section["start"],section["end"]
            section["wordsByVoice"] = {
                v["id"]: [[w,max(a,x),min(b,y)] for w,x,y in v["words"] if x < b and a < y]
                for v in resolved}
        voices = [{k:v[k] for k in ("id","label","notes")} for v in resolved] + voices
    if 'guide' in stems:
        for voice in voices:
            voice['sourceAudioLabel'] = 'Recorded vocal guide (may include other singers)'
    return dict(**score, timing=timing, id=song_id, title=data['title'], artist=data.get('artist', ''), arrangement=version['id'],
                arrangements=[dict(id=v['id'], label=v['label']) for v in versions],
                key=data.get('key', song_id), asset=version['asset'], bars=timing['bars'] if timing else cut['bars'],
                firstBar=cut.get('firstBar', 1), seconds=cut['seconds'], cutStart=cut.get('start', 0),
                parts=parts, voices=voices, percussion=percussion, sections=sections, patterns=patterns,
                leadWords=lead_words(cut.get("lyricLines", []), cut["seconds"]),
                otherLeads=_other_leads(zone, data.get("key", song_id), cut, stems),
                stemStatus={k: k in stems for k in ('guide', 'drums')}, _stems=stems,
                _soundfont=str(zone / 'soundfont.sf2'))


def carrier_tracks(song):
    """Pitched tracks on the backing clock, independent of the singer's words."""
    # Saved instruments and vocal lanes can share an ID. Keep the original
    # instrument keys and give vocal carriers their own keys in the draft.
    return [*song.get("parts", ()),
            *(dict(v, id=f"voice:{v['id']}") for v in song.get("voices", ()) if v.get("notes"))]


def _find(items, identifier, what):
    for item in items:
        if item['id'] == identifier:
            return item
    raise ValueError(f'Unavailable {what}: {identifier}')


def find_section(song, identifier):
    for section in song['sections']:
        if section['id'] == identifier:
            return section
    from song_builder_passages import match_sections
    return _find(match_sections(song), identifier, 'lyric section')


def choose_chant(draft, option):
    """Swap only the singer's words and guide. All choices use one carrier score."""
    binding = {k: option[k] for k in ("sourceSong", "voice", "section")}
    return dict(draft, parts=[dict(p, **binding) if p.get("chantChoice") else p
                              for p in draft["parts"]])


def _fill_bounds(bars, index, period, end_bar, stop, section):
    """Return unclipped and clamped pass bounds for a filling chant, preserving pickups."""
    lines = section["fillLines"]
    count = min(period, end_bar - index)
    step = (len(lines) - 1) / period
    seg0_end = bar_time(lines, step)
    pickup = 0.
    if section["start"] < lines[0] and seg0_end > lines[0] and index + 1 < len(bars):
        pickup = (section["start"] - lines[0]) / (seg0_end - lines[0]) * (bars[index + 1] - bars[index])
    raw_start = bars[index] + pickup
    raw_end = bars[index + count]
    if count == period and index + count < len(bars):
        last_start = bar_time(lines, (count - 1) * step)
        last_end = bar_time(lines, count * step)
        if last_start < section["end"] < last_end:
            frac = (section["end"] - last_start) / (last_end - last_start)
            raw_end = bars[index + count - 1] + frac * (bars[index + count] - bars[index + count - 1])
    return raw_start, raw_end, max(0., raw_start), min(stop, raw_end)


def chant_passes(song, part, section):
    """Share the exact placement of each continuous clip between lyrics and test audio."""
    bars = song["bars"]
    offset = section["chantOffset"]
    length = section["end"] - section["start"]
    period = section["cycleBars"]
    stop = min(song["seconds"], bars[part["endBar"]])
    first = part["startBar"]
    if bars[first] < 0 and first + 1 < part["endBar"]:
        first += 1
    if "fillLines" in section:
        # Sing as much as fits when a passage ends inside the phrase. The voice
        # opens the robot, so a rest here would also silence the carrier.
        for index in range(first, part["endBar"], period):
            _, _, start, end = _fill_bounds(bars, index, period, part["endBar"], stop, section)
            if index + period < part["endBar"]:
                _, _, next_start, _ = _fill_bounds(bars, index + period, period, part["endBar"], stop, section)
                end = min(end, next_start)
            if end > start:
                yield index, start, end, stop
        return
    for index in range(first, part["endBar"] - period + 1, period):
        # Never speed up a partial pass to cram it into the tail of a run.
        start = max(0., bars[index] + offset)
        following = min(stop, bars[index + period] + offset)
        if start >= stop or following <= start:
            continue
        if following < start + length and not section["fitPeriod"]:
            raise ValueError("Chant overlaps its next pickup. Extend the period or set overflow = fit_period")
        if index + period == part["endBar"] and stop < bars[index + period] and start + length > stop:
            continue
        yield index, start, min(start + length, following), stop


def chant_lines(song, part, section):
    """Pair recording times with backing times, one list per pass.

    Most chants keep their own speed between two ends. A chant that fills its
    bars also meets the backing on every bar line, even if the tempo drifts.
    A leading pickup extends bar 1 backward at bar 1's tempo so the main
    downbeat lands on the bar line without a splice seam.
    """
    bars = song["bars"]
    period = section["cycleBars"]
    for index, start, end, stop in chant_passes(song, part, section):
        lines = section.get("fillLines")
        if not lines:
            yield [section["start"], section["end"]], [start, end], stop
            continue
        count = min(period, part["endBar"] - index)
        step = (len(lines) - 1) / period
        src = [bar_time(lines, i * step) for i in range(count + 1)]
        dst = [bars[index + i] for i in range(count + 1)]
        raw_start, raw_end, _, _ = _fill_bounds(bars, index, period, part["endBar"], stop, section)
        if section["start"] < lines[0]:
            src[0] = section["start"]
            dst[0] = raw_start
        if count == period and src[-2] < section["end"] < src[-1]:
            src[-1] = section["end"]
            dst[-1] = raw_end
        yield src, dst, min(stop, end)


def turn_beat(song, index, beats):
    timing = song.get("timing")
    if timing:
        position = timing["starts"][index] + beats
        if position >= len(timing["pulses"]):
            return math.inf  # A partial final pass has no such beat.
        return timing["pulses"][position]
    return bar_time(song["bars"], index+beats/4)


def _turn_start(song, index, take):
    bars = song["bars"]
    if "accentBeats" in take:
        return turn_beat(song, index, take["accentBeats"]) + take["pickup"]
    if "accent" in take:
        return bar_time(bars, index + take["accent"]) + take["pickup"]
    return bars[index] + take["offset"]


def _project(source, song, part, section, pairs, *, clip=True, notes=False):
    """Map the entire phrase from its source bar, including any silence before its entrance."""
    if section.get("clips") and "wordOffsets" in section["clips"][0]:
        pairs = list(pairs)
        payloads = iter(value for _, _, value in pairs)
        turns = []
        for take in section["clips"]:
            if notes:
                # Singer mode projects the source melody, which may have
                # several notes per word and notes outside this singer's turn.
                lo = take.get("sourceStart", take["start"])
                speed = take.get("speed", 1.)
                if "turns" in take:
                    ranges = [(lo + a*speed, lo + b*speed)
                              for a, _, b in take["turns"][take["channel"]::2]]
                else:
                    ranges = [(lo, take["end"])]
                offsets = [((max(x,a)-lo)/speed, (min(y,b)-lo)/speed, value)
                           for x,y in ranges for a,b,value in pairs if a < y and b > x]
            else:
                offsets = [(a, b, next(payloads)) for a, b in take["wordOffsets"]]
            turns.append((take, offsets))
        stop = min(song["seconds"], song["bars"][part["endBar"]] + part.get("stopOffset", 0))
        for index in range(part["startBar"], part["endBar"], section["cycleBars"]):
            for take, offsets in turns:
                at = _turn_start(song, index, take)
                for a, b, value in offsets:
                    x, y = max(0., at + a), min(stop, at + b)
                    if x < y:
                        yield x, y, value
        return
    if part.get("chantChoice"):
        pairs = [(max(a,section["start"]), min(b,section["end"]), value)
                 for a,b,value in pairs if a < section["end"] and b > section["start"]]
        for lines, times, stop in chant_lines(song, part, section):
            for a, b, payload in pairs:
                if a >= lines[-1]:
                    continue
                x, y = (float(v) for v in np.interp((a, b), lines, times))
                if clip:
                    x = max(0., x)
                if x < stop and y > x:
                    yield x, min(stop,y) if clip else y, payload
        return
    dest_bars = song['bars']
    rate = float(part.get('rate', 1))
    if not math.isfinite(rate) or rate <= 0:
        raise ValueError('Phrase speed must be positive')
    origin = part.get('phraseStartBar', part['startBar']) + float(part.get('offsetBeats', 0))/4
    repeats = part.get('repeat', False)
    from song_builder_passages import cycle, origin as source_origin
    stride = cycle(section) / rate
    # A selected phrase can be fitted inside an explicit loop period.
    rate *= section.get("fitRate", 1)
    anchor = source_origin(section)
    def project(point):
        phase = song_phase(source, point)
        value = shift + (phase-anchor) / rate
        return song_time(song, value)
    target_end = min(song['seconds'], dest_bars[part['endBar']] + part.get("stopOffset", 0))
    target_start = max(0, dest_bars[part['startBar']] + part.get("pickup", 0))
    # Keep complete phrases a constant number of musical beats even when tempo varies.
    mapped = [(max(a, section['start']), min(b, section['end']), payload) for a, b, payload in pairs
              if a < section['end'] and b > section['start']]
    shift = origin
    passes = 0
    while shift < part['endBar'] and ('sourcePasses' not in part or passes < part['sourcePasses']):
        passes += 1
        # A first-word fit changes the speed of one uncut clip as a unit.
        # Use the identical two endpoints for its interior words and notes.
        fitted = section.get("firstWordFit")
        if fitted:
            lo, hi = section["start"], section["end"]
            base, finish = project(lo), project(hi)
            scale = (finish-base)/(hi-lo)
        for a, b, payload in mapped:
            if fitted:
                start, end = base+(a-lo)*scale, base+(b-lo)*scale
            else:
                start, end = project(a), project(b)
            if clip:
                start, end = max(target_start, start), min(target_end, end)
            if end > start:
                yield start, end, payload
        if not repeats or not mapped:
            break
        shift += stride


def recorded_phrases(song, sources, parts, mic):
    """Keep full loop timing separate from the cut so a partial pass plays at normal speed."""
    for part in parts:
        if part["mic"] != mic:
            continue
        source = sources[part["sourceSong"]]
        section = find_section(source, part["section"])
        start, end = section["start"], section["end"]
        first = max(0., song["bars"][part["startBar"]])
        last = min(song["seconds"], song["bars"][part["endBar"]])
        guide = source["_stems"]["guide"]
        if part.get("chantChoice"):
            for lines, times, stop in chant_lines(song, part, section):
                for (lo, hi), (a, b) in zip(pairwise(lines), pairwise(times)):
                    clip_a, clip_b = max(0., a), min(b, stop)
                    if clip_b > clip_a:
                        yield guide, lo + source.get("cutStart", 0), hi - lo, a, b, clip_a, clip_b
            continue
        if section.get("clips"):
            # Lock each entrance to the backing. Never stretch an individual
            # call to make up the difference between two beat grids.
            last = min(song["seconds"], song["bars"][part["endBar"]] + part.get("stopOffset", 0))
            for bar in range(part["startBar"], part["endBar"], section["cycleBars"]):
                for take in section["clips"]:
                    a = _turn_start(song, bar, take)
                    duration = take["end"] - take["start"]
                    b = a + duration
                    if min(b, last) > max(a, 0):
                        if "stem" in take:
                            recording, offset = source["_stems"][take["stem"]], 0.
                        else:
                            recording, offset = guide, take["start"] + source.get("cutStart", 0)
                        yield recording, offset, duration, a, b, max(0, a), min(b, last)
            continue
        for a, b, _ in _project(source, song, part, section, [(start, end, None)], clip=False):
            if a < last and b > first:
                yield (guide, start + source.get("cutStart", 0), end - start,
                       a, b, max(a, first), min(b, last))


def _elide_at(bars, default_elide, changes, time):
    if changes and bars:
        pos = bar_phase(bars, time)
        before = bisect_right(changes, (math.floor(pos + 1e-8), math.inf))
        if before:
            return changes[before - 1][1]
    return 1.0 if default_elide is None else default_elide


def chord_onsets(notes, cluster_s=0.030):
    """Group simultaneous chord attacks so polyphonic notes share the next chord's onset."""
    onsets = []
    for a in sorted(n[0] for n in notes):
        if not onsets or a - onsets[-1] >= cluster_s:
            onsets.append(a)
    return onsets


def _carrier_notes(track, lo, hi, hold, *, bars=None, elide=None, elide_by_bar=None):
    notes = track['notes']
    if elide is None and not elide_by_bar:
        if not hold:
            for a, b, key, velocity in notes:
                if a >= hi:
                    break
                if b > lo:
                    yield max(lo, a), min(hi, b), key, velocity
            return
        # Stretch rests after a chord as a group. A long written note can cross later attacks.
        onsets = sorted({a for a, _, _, _ in notes})
        for a, b, key, velocity in notes:
            if a >= hi:
                break
            # A held syllable may bridge rests inside this part. A completed note
            # from an earlier part cannot supply its first chord.
            if b <= lo:
                continue
            j = bisect_right(onsets, a)
            end = max(b, onsets[j] if j < len(onsets) else hi)
            if end > lo:
                yield max(lo, a), min(hi, end), key, velocity
        return

    changes = sorted((int(bar), float(val)) for bar, val in (elide_by_bar or ()))
    chords = chord_onsets(notes)
    for a, b, key, velocity in notes:
        if a >= hi:
            break
        if b <= lo:
            continue
        e = max(0.0, min(1.0, float(_elide_at(bars, elide, changes, a))))
        j = bisect_right(chords, a + 0.030)
        next_onset = min(hi, chords[j] if j < len(chords) else hi)
        if e >= 0.9999:
            end = max(b, next_onset)
        else:
            ioi = max(0.0, next_onset - a)
            written = max(0.0, min(hi, b) - a)
            min_hit = min(written, 0.065)
            max_clean = max(min_hit, ioi - 0.015) if ioi > 0.015 else written
            dur50 = min(written, max(min_hit, 0.61 * ioi), max_clean)
            if e <= 0.5:
                duty_cap = (0.22 + 0.78 * e) * ioi
                dur = min(written, max(min_hit, duty_cap), max_clean)
            else:
                # Cap intermediate rest-bridging so an isolated hit before a long breakdown
                # doesn't turn into a multi-bar drone unless elide reaches 100%.
                dur100 = max(written, min(ioi, max(written, 1.5)))
                t = (e - 0.5) / 0.5
                dur = dur50 + t * (dur100 - dur50)
            end = min(hi, a + dur)
        if end > lo and end > a:
            yield max(lo, a), min(hi, end), key, velocity


def _gates(projected, sustain, hold, hi):
    windows = []
    for a, b, _ in sorted(projected):
        if hold:
            return [(a, hi)]
        b = min(hi, b + sustain)
        if windows and a < windows[-1][1] - 1e-7:
            windows[-1] = windows[-1][0], max(b, windows[-1][1])
        else:
            windows.append((a, b))
    return windows


def _glide(song, part, changes, time):
    pos = bar_phase(song['bars'], time)
    before = bisect_right(changes, (math.floor(pos + 1e-8), math.inf))
    return changes[before-1][1] if before else part.get('glideMs', 0)


def _events(song, part, track, windows, changes):
    lo = max(0, song['bars'][part['startBar']])
    hi = min(song['seconds'], song['bars'][part['endBar']])
    starts = [w[0] for w in windows]
    events = []
    for a, b, pitch, velocity in _carrier_notes(
            track, lo, hi, part.get('mode') == 'hold',
            bars=song.get('bars'), elide=part.get('elide'), elide_by_bar=part.get('elideByBar')):
        i = max(0, bisect_right(starts, a)-1)
        while i < len(windows) and windows[i][0] < b:
            start, end = max(windows[i][0], a), min(windows[i][1], b)
            if start < end:
                events.append(dict(mic=part['mic'], instrument=track['id'], start=start, end=end,
                                   pitch=pitch, previousPitch=pitch, glideMs=_glide(song, part, changes, start),
                                   velocity=velocity, gain=1., echo=False))
            i += 1
    events.sort(key=lambda e: (e['start'],e['pitch']))
    # For polyphony, glide each new note from the closest pitch of the preceding chord.
    prev, chord, onset = [], [], -1
    for event in events:
        if event['start'] != onset:
            prev, chord, onset = chord, [], event['start']
        if prev and event['glideMs'] > 0:
            near = [p for p in prev if abs(event['start'] - p['end']) <= .05]
            if near:
                event['previousPitch'] = min(near, key=lambda p: abs(p['pitch']-event['pitch']))['pitch']
        chord.append(event)
    return events


def _echoes(events, delay, song, edge, lo, hi):
    bars = song["bars"]
    if not delay:
        return
    step, decay = delay.get('beats', 0)/4, delay.get('decay', 0)
    if not step or not decay:
        return
    if not math.isfinite(step) or step < 1/64 or not 0 < decay <= 1:
        raise ValueError('Delay requires a positive beat interval and a decay fraction between zero and one')
    reset = delay.get('resetBar')
    cutoff = min(edge, bars[reset]) if reset is not None else edge
    last_onset = min(cutoff, hi)
    for event in events:
        a, b, gain = song_phase(song, event['start']), song_phase(song, event['end']), decay
        # Recompute from the recording grid for each tap so echoes follow tempo changes.
        index = max(1, math.floor((song_phase(song, lo)-b)/step) + 1)
        gain = decay ** index
        while gain >= .02:
            start = song_time(song, a + index*step)
            if start >= last_onset:
                break
            yield dict(event, start=start, end=min(cutoff, song_time(song, b + index*step)), gain=gain, echo=True)
            gain *= decay
            index += 1


def _arranged_parts(song, sources, draft, lo, hi, solo=None):
    bars = song['bars']
    reserved = lead_lanes(draft)
    for part in draft['parts']:
        if part['mic'] in reserved:
            continue
        if not 0 <= part['startBar'] < part['endBar'] < len(bars):
            raise ValueError('Part lies outside this recording')
        if solo is not None and solo != part['mic']:
            continue
        if bars[part['endBar']] <= lo or bars[part['startBar']] >= hi:
            continue
        source = sources.get(part['sourceSong'])
        if source is None:
            raise ValueError('Source recording unavailable')
        section = find_section(source, part['section'])
        voice = _find(source['voices'], part['voice'], 'vocal line')
        yield part, source, section_voice(section, voice['id']), voice


def _carried_events(song, part, voice, carriers, glides):
    """A singer's words over other tracks of the backing. The tracks can change at a bar."""
    rows = part['carriers']
    for (bar, ids), end in zip(rows, [*(bar for bar, _ in rows[1:]), part['endBar']]):
        first, end = max(bar, part['startBar']), min(end, part['endBar'])
        if first >= end:
            continue
        window = [(max(0., song['bars'][first]), min(song['seconds'], song['bars'][end]))]
        # A chord holds until the next one, as it does under a loop, so a short stab can carry a word.
        span = dict(part, startBar=first, endBar=end, mode='hold' if ids else 'singer')
        for track in [_find(carriers, i, 'carrier') for i in ids] or [voice]:
            yield from _events(song, span, track, window, glides)


def _note_events(song, draft, arranged, lo, hi):
    carriers = carrier_tracks(song)
    changes = {str(mic): sorted((int(b), float(ms)) for b, ms in edits.items())
               for mic, edits in draft.get('glideByBar', {}).items()}
    for part, source, section, voice in arranged:
        edge = min(song['seconds'], song['bars'][part['endBar']])
        if part.get('carriers'):
            yield from _carried_events(song, part, voice, carriers, changes.get(str(part['mic']), []))
            continue
        if part.get('mode') == 'singer':
            projected = _project(source, song, part, section,
                                 ((a, b, (k, v)) for a, b, k, v in voice['notes'] if v > 0), notes=True)
            notes = sorted((a, b, k, v) for a, b, (k, v) in projected)
            tracks = [dict(id=voice['id'], notes=notes)]
            windows = [(max(0., song['bars'][part['startBar']]), edge)]
        else:
            if part.get("chantChoice") or (section.get("clips") and "wordOffsets" in section["clips"][0]):
                # Changing the chant must never retime the carrier or retrigger its envelope.
                windows = [(max(0., song['bars'][part['startBar']]), edge)]
            else:
                gates = _project(source, song, part, section, ((a,b,k) for a,b,k,_ in voice['notes']))
                windows = _gates(gates, part.get('sustainMs', 0)/1000, part.get('mode') == 'hold', edge)
                if not windows:
                    continue
            tracks = [_find(carriers, identifier, 'carrier') for identifier in dict.fromkeys(part['instruments'])]
        for track in tracks:
            direct = _events(song, part, track, windows, changes.get(str(part['mic']), []))
            yield from (e for e in direct if e['end'] > lo and e['start'] < hi)
            yield from _echoes(direct, part.get('delay'), song, edge, lo, hi)


def compile_draft(song, sources, draft, *, words_only=False):
    result = dict(events=[], words=[])
    arranged = list(_arranged_parts(song, sources, draft, 0, song['seconds']))
    for part, source, section, _ in arranged:
        breaks = set(section.get("lineStarts", ()))
        word_spans = [(a, b, (w, i)) for i, (w, a, b) in enumerate(section['words'])]
        for a, b, (w, i) in _project(source, song, part, section, word_spans):
            word = dict(mic=part['mic'], start=a, end=b, text=w)
            if section.get("clips") or part.get("chantChoice"):
                word["anchored"] = True
            if i in breaks:
                word["lineStart"] = True
            result['words'].append(word)
    result['words'].sort(key=lambda e: (e['start'], e['mic']))
    if not words_only:
        result['events'] = sorted(_note_events(song, draft, arranged, 0, song['seconds']),
                                  key=lambda e: (e['start'], e['mic']))
    return result


def singer_cues(song, score):
    """Suppress words during a mic's full-bar rests on the lead recording's clock."""
    bars, duration = song['bars'], song['seconds']
    rests, rest_ends = {}, {}
    for mic in (1, 2, 3):
        gaps = []
        last_end = 0.
        for event in score['events']:
            if event['mic'] != mic or event['echo'] or event['velocity'] <= 0:
                continue
            start = event['start']
            if start > last_end and bar_phase(bars, start) - bar_phase(bars, last_end) >= 1 - 1e-8:
                gaps.append(dict(start=last_end, end=start, returns=True))
            last_end = max(last_end, event['end'])
        if last_end < duration:
            gaps.append(dict(start=last_end, end=duration, returns=False))
        rests[mic] = gaps
        rest_ends[mic] = [r['end'] for r in gaps]

    cues = []
    for word in score['words']:
        if word.get("anchored"):
            # Deliberately sung pickups can precede the first carrier note.
            cues.append(word)
            continue
        mic, start, end = word['mic'], word['start'], word['end']
        gaps = rests[mic]
        i = bisect_right(rest_ends[mic], start)
        while i < len(gaps) and gaps[i]['start'] < end:
            gap = gaps[i]
            if start < gap['start']:
                cues.append(dict(word, start=start, end=gap['start']))
            start = max(start, gap['end'])
            i += 1
        if start < end:
            cues.append(dict(word, start=start, end=end))
    return dict(words=sorted(cues, key=lambda w: (w['start'], w['mic'])), rests=rests)


class _Vox:
    """Capture individual GM Synth Voice notes. Gate and glide each voice independently."""
    def __init__(self, soundfont):
        library = ctypes.util.find_library('fluidsynth')
        if not library:
            raise RuntimeError('Install libfluidsynth3 to preview Synth Vox')
        lib = self.lib = ctypes.CDLL(library)
        ptr, integer, char = ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p
        for name, result, args in [
            ('new_fluid_settings', ptr, []), ('delete_fluid_settings', None, [ptr]),
            ('fluid_settings_setnum', integer, [ptr, char, ctypes.c_double]),
            ('fluid_settings_setint', integer, [ptr, char, integer]),
            ('new_fluid_synth', ptr, [ptr]), ('delete_fluid_synth', None, [ptr]),
            ('fluid_synth_sfload', integer, [ptr, char, integer]),
            ('fluid_synth_program_select', integer, [ptr, integer, integer, integer, integer]),
            ('fluid_synth_noteon', integer, [ptr, integer, integer, integer]),
            ('fluid_synth_all_sounds_off', integer, [ptr, integer]),
            ('fluid_synth_noteoff', integer, [ptr, integer, integer]),
            ('fluid_synth_write_float', integer, [ptr, integer, ptr, integer, integer, ptr, integer, integer]),
        ]:
            fn = getattr(lib, name)
            fn.restype, fn.argtypes = result, args
        self.settings = lib.new_fluid_settings()
        if not self.settings:
            raise RuntimeError('Fluidsynth settings unavailable')
        lib.fluid_settings_setnum(self.settings, b'synth.sample-rate', SAMPLE_RATE)
        lib.fluid_settings_setnum(self.settings, b'synth.gain', 0.8)
        for effect in (b'synth.reverb.active', b'synth.chorus.active'):
            lib.fluid_settings_setint(self.settings, effect, 0)
        self.soundfont = os.fsencode(soundfont)
        self.lock = threading.Lock()
        self.samples = {}

    def __del__(self):
        if getattr(self, 'settings', None):
            self.lib.delete_fluid_settings(self.settings)

    def capture(self, pitch, frames):
        with self.lock:
            cached = self.samples.get(pitch)
            if cached is not None and len(cached) >= frames:
                return cached
            # A block multiple resets the FluidSynth internal 64-frame cursor between captures.
            length = max(65536, 1 << (frames-1).bit_length())
            buffer = np.zeros((length, 2), np.float32)
            # Each reference starts from identical SF2 state, even when other previews
            # populated the sample cache in a different order.
            synth = self.lib.new_fluid_synth(self.settings)
            if not synth:
                raise RuntimeError('Fluidsynth initialization failed')
            try:
                font_id = self.lib.fluid_synth_sfload(synth, self.soundfont, 0)
                if font_id < 0 or self.lib.fluid_synth_program_select(synth, 0, font_id, 0, 54) != 0:
                    raise RuntimeError('The soundfont has no playable GM Synth Voice (bank 0, program 54)')
                self.lib.fluid_synth_noteon(synth, 0, pitch, 100)
                status = self.lib.fluid_synth_write_float(synth, length, buffer.ctypes.data, 0, 2,
                                                          buffer.ctypes.data, 1, 2)
                if status:
                    raise RuntimeError('Synth Voice render failed')
            finally:
                self.lib.delete_fluid_synth(synth)
            mono = buffer.mean(axis=1)
            # Do not retain entire song-length held notes in the process cache.
            if length <= SAMPLE_RATE*10:
                self.samples[pitch] = mono
            return mono


@lru_cache(maxsize=2)
def _vox(soundfont):
    return _Vox(soundfont)


def _font(song):
    for p in [song.get('_soundfont'), os.environ.get('KARAOKE_SOUNDFONT'),
              '/usr/share/sounds/sf2/TimGM6mb.sf2']:
        if p and Path(p).is_file():
            return str(p)
    raise ValueError('Install the MIDI Zone soundfont to play Synth Vox')


def _synth_events(song, events, start, end, audio, *, origin=None, frame_offset=0):
    origin = start if origin is None else origin
    synth = None
    for e in events:
        if e['end'] <= start or e['start'] >= end:
            continue
        if synth is None:
            synth = _vox(_font(song))
        first = round((e['start']-origin)*SAMPLE_RATE) - frame_offset
        last = round((e['end']-origin)*SAMPLE_RATE) - frame_offset
        a, b = max(0, first), min(len(audio), last)
        if b <= a:
            continue
        t = (np.arange(a, b, dtype=np.float64) - first)/SAMPLE_RATE
        glide = e['glideMs']/1000
        interval = (e['previousPitch']-e['pitch'])*math.log(2)/12
        if glide > 0 and interval != 0:
            # Integrate the playback rate for a linear-in-semitones pitch slide.
            s = np.minimum(glide, t)
            times = math.exp(interval)*glide*(-np.expm1(-interval*s/glide))/interval + t-s
        else:
            times = t
        times *= SAMPLE_RATE
        frames = max(2, math.ceil(float(times[-1]))+2)
        samples = synth.capture(e['pitch'], frames)
        base = times.astype(np.intp)
        tone = samples[base] + (times-base)*(samples[base+1]-samples[base])
        # Short ramps keep a hard lyric mask from clicking.
        release = np.minimum(1, (last-np.arange(a, b))/(SAMPLE_RATE*.003))
        tone *= np.minimum(release, np.minimum(1, t/.002)) * e['velocity']/110 * e['gain']
        pan = (e['mic'] - 2)*.28
        audio[a:b, 0] += tone*math.sqrt((1-pan)*.5)
        audio[a:b, 1] += tone*math.sqrt((1+pan)*.5)


def _stem(path, start, duration, frames, *, allow_short=False):
    args = ['ffmpeg', '-nostdin', '-v', 'error', '-ss', str(start), '-i', str(path), '-t', str(duration),
            '-vn', '-ac', '2', '-ar', str(SAMPLE_RATE), '-f', 'f32le', 'pipe:1']
    audio = np.frombuffer(subprocess.check_output(args), '<f4').reshape(-1, 2)
    if not allow_short and len(audio) + SAMPLE_RATE*.05 < frames:
        raise ValueError(f'{Path(path).name} ends before the selected bars')
    return audio[:frames]


def _write(output_path, audio):
    with wave.open(str(output_path), 'wb') as wav:
        wav.setparams((2, 2, SAMPLE_RATE, 0, 'NONE', 'not compressed'))
        # Fixed mix level is consistent across loops, versions and solos.
        wav.writeframes(np.rint(32767*np.tanh(audio)).astype('<i2').tobytes())


@contextmanager
def _stem_reader(path, start, span):
    args = ['ffmpeg', '-nostdin', '-v', 'error', '-ss', str(start), '-i', str(path), '-t', str(span),
            '-vn', '-ac', '2', '-ar', str(SAMPLE_RATE), '-f', 'f32le', 'pipe:1']
    with subprocess.Popen(args, stdout=subprocess.PIPE) as proc:
        try:
            yield proc.stdout
            # Rounding the cut's frame count can leave one frame in the pipe.
            proc.stdout.read()
            if proc.wait():
                raise ValueError(f'Could not decode {Path(path).name}')
        finally:
            proc.stdout.close()
            if proc.poll() is None:
                proc.terminate()


def render_preview(song, sources, draft, first, end, solo, output_path):
    if not 0 <= first < end < len(song['bars']):
        raise ValueError('Invalid preview bars')
    if solo is not None and solo not in (1, 2, 3):
        raise ValueError('Invalid mic')
    start = max(0., song['bars'][first])
    stop = min(song['seconds'], song['bars'][end])
    if stop <= start:
        raise ValueError('Selected bars lie outside the recording')
    frames = round((stop-start)*SAMPLE_RATE)
    arranged = _arranged_parts(song, sources, draft, start, stop, solo)
    events = list(_note_events(song, draft, arranged, start, stop))
    # A long duet with a recorded lead and drums should take the same bounded
    # PCM working memory as a short rehearsal loop, including during encoding.
    block = 4 * SAMPLE_RATE
    with ExitStack() as exits, wave.open(str(output_path), 'wb') as wav:
        wav.setparams((2, 2, SAMPLE_RATE, frames, 'NONE', 'not compressed'))
        beds = []
        if solo is None:
            for role, level in [('drums', .70), ('guide', .78)]:
                path = song.get('_stems', {}).get(role)
                if path:
                    reader = exits.enter_context(_stem_reader(path, start + song.get('cutStart', 0), stop - start))
                    beds.append((reader, role, level))
        for offset in range(0, frames, block):
            length = min(block, frames - offset)
            mix = np.zeros((length, 2), np.float32)
            for reader, role, level in beds:
                samples = np.frombuffer(reader.read(length * 8), '<f4').reshape(-1, 2)
                if role == 'drums' and len(samples) < length and offset + len(samples) < frames - SAMPLE_RATE * .05:
                    raise ValueError('The drum recording ends before the selected bars')
                mix[:len(samples)] += samples * level
            _synth_events(song, events, start + offset / SAMPLE_RATE, start + (offset + length) / SAMPLE_RATE,
                          mix, origin=start, frame_offset=offset)
            wav.writeframesraw(np.rint(32767 * np.tanh(mix)).astype('<i2').tobytes())


def render_phrase(song, section_id, voice_id, output_path):
    section = find_section(song, section_id)
    voice = _find(song['voices'], voice_id, 'vocal line')
    start, end = section['start'], section['end']
    notes = [dict(start=max(start, a), end=min(end, b), pitch=k, velocity=v,
                  previousPitch=k, glideMs=0, mic=2, gain=1) for a,b,k,v in voice['notes']
             if a < end and b > start]
    if not notes:
        raise ValueError('This vocal line has no notes in the selected section')
    mix = np.zeros((round((end-start)*SAMPLE_RATE), 2), np.float32)
    _synth_events(song, notes, start, end, mix)
    _write(output_path, mix)


def enrich_original_parts(frozen, current):
    """Recover written presets from an identical edition without replacing archived notes."""
    enriched = {}
    for group in ('parts', 'voices', 'percussion'):
        if group not in frozen:
            if group == 'percussion':
                enriched[group] = current.get(group, [])
            continue
        by_id = {lane['id']: lane for lane in current.get(group, [])}
        lanes = []
        for old in frozen[group]:
            lane = by_id.get(old['id'], {})
            if 'program' in old or 'presets' in old:
                lanes.append(old)
            elif 'program' in lane:
                lanes.append(dict(old, **{key: lane[key] for key in ('channel', 'bank', 'program') if key in lane}))
            elif 'presets' in lane and lane['notes'] == old['notes']:
                lanes.append(dict(old, presets=lane['presets']))
            else:
                lanes.append(old)
        enriched[group] = lanes
    return dict(frozen, **enriched)


def _written_notes(track):
    if 'program' in track:
        yield track.get('bank', 128 if track.get('channel') == 9 else 0), track['program'], track['notes']
    elif 'presets' in track:
        for preset in track['presets']:
            yield preset['bank'], preset['program'], (track['notes'][i] for i in preset['indices'])
    else:
        raise ValueError('The written MIDI sound is unavailable for this saved part')


def _render_pitched(lib, synth, notes, first, mix, scratch, tail):
    # Isolate each pitch so a held chord tone never masks another key's note-off.
    # Keep the patch sounding through the chosen fade instead of stacking its own release.
    last = first + len(mix)
    for onset, off, key, velocity in notes:
        stop = off + tail
        fade = tail or min(off - onset, round(.002 * SAMPLE_RATE))
        if lib.fluid_synth_noteon(synth, 0, key, velocity):
            raise RuntimeError('Written MIDI attack failed')
        position = onset
        while position < min(stop, last):
            # Consume full FluidSynth blocks so the next attack cannot inherit buffered audio.
            n = min(len(scratch), min(stop, last) - position)
            block = (n + 63) // 64 * 64
            if lib.fluid_synth_write_float(synth, block, scratch.ctypes.data, 0, 2, scratch.ctypes.data, 1, 2):
                raise RuntimeError('Written MIDI render failed')
            left = max(position, first)
            right = position + n
            if right > left:
                samples = scratch[left-position:n]
                if right > stop - fade:
                    samples *= np.minimum(1., (stop - np.arange(left, right)) / fade)[:, None]
                mix[left-first:right-first] += samples
            position = right
        lib.fluid_synth_all_sounds_off(synth, 0)
        # Drain the internal voice shutdown before starting another key.
        if lib.fluid_synth_write_float(synth, 256, scratch.ctypes.data, 0, 2, scratch.ctypes.data, 1, 2):
            raise RuntimeError("Written MIDI reset failed")


def _render_written(song, track, start, end, mix, release_ms=0):
    """Render real MIDI velocities, note-offs and drum tails with the recording's soundfont."""
    # Use a separate synth. Original-instrument solos must never change the
    # cached reference waveforms or SF2 program heard on the three singer mics.
    engine = _Vox(_font(song))
    lib = engine.lib
    scratch = np.empty((4096, 2), dtype=np.float32)
    first = round(start*SAMPLE_RATE)
    last = first + len(mix)
    for bank, program, notes in _written_notes(track):
        events = []
        tail = 0 if bank == 128 else round(release_ms * SAMPLE_RATE / 1000)
        for a, b, key, velocity in notes:
            if a < end and b + tail / SAMPLE_RATE > start and b > a and velocity > 0:
                onset = round(a * SAMPLE_RATE)
                release = max(onset + 1, round(b * SAMPLE_RATE))
                if bank == 128:
                    events.extend(((onset, velocity, key), (release, 0, key)))
                else:
                    events.append((onset, release, key, velocity))
        if not events:
            continue
        synth = lib.new_fluid_synth(engine.settings)
        if not synth:
            raise RuntimeError('FluidSynth initialization failed')
        try:
            font = lib.fluid_synth_sfload(synth, engine.soundfont, 0)
            channel = 9 if bank == 128 else 0
            if font < 0 or lib.fluid_synth_program_select(synth, channel, font, bank, program) != 0:
                raise ValueError(f'Written MIDI sound unavailable in this soundfont (bank {bank}, program {program})')
            if bank != 128:
                _render_pitched(lib, synth, events, first, mix, scratch, tail)
                continue
            # Render any held pickup before the excerpt so it does not reattack
            # at the selected bar. Bound temporary PCM to a fixed block size.
            position = min(first, min(t for t, _, _ in events))
            events.append((last, 0, 0))
            for time, velocity, key in sorted(events):
                until = min(time, last)
                while position < until:
                    n = min(len(scratch), until - position)
                    if lib.fluid_synth_write_float(synth, n, scratch.ctypes.data, 0, 2, scratch.ctypes.data, 1, 2):
                        raise RuntimeError('Written MIDI render failed')
                    skip = max(0, first - position)
                    if skip < n:
                        mix[position+skip-first:position+n-first] += scratch[skip:n]
                    position += n
                if time >= last:
                    break
                if velocity:
                    lib.fluid_synth_noteon(synth, channel, key, velocity)
                else:
                    lib.fluid_synth_noteoff(synth, channel, key)
        finally:
            lib.delete_fluid_synth(synth)


def render_original_part(song, kind, identifier, first, output_path, *, release_ms=0):
    """Audition four original bars of a single score part or recorded stem."""
    bars = song['bars']
    start = max(0., bars[first])
    end = min(song['seconds'], bars[min(first + 4, len(bars) - 1)])
    frames = round((end - start) * SAMPLE_RATE)
    if frames <= 0:
        raise ValueError('This part falls outside the recording')
    mix = np.zeros((frames, 2), np.float32)
    if kind == 'stem':
        if identifier not in ('guide', 'drums') or identifier not in song.get('_stems', {}):
            raise ValueError('This recorded stem is unavailable')
        samples = _stem(song['_stems'][identifier], start + song.get('cutStart', 0),
                        end - start, frames, allow_short=True)
        mix[:len(samples)] = samples
    else:
        groups = {'voice':'voices', 'instrument':'parts', 'percussion':'percussion'}
        if kind not in groups:
            raise ValueError('Unknown original part')
        track = _find(song.get(groups[kind], []), identifier, 'original MIDI part')
        _render_written(song, track, start, end, mix, release_ms)
    _write(output_path, mix)



def render_source_phrase(song, section_id, voice_id, output_path):
    """Audition the recording's vocal guide on the same clock as its displayed lyrics."""
    section = find_section(song, section_id)
    voice = _find(song['voices'], voice_id, 'vocal line')
    source = song.get('_stems', {}).get('guide')
    if not source or not voice.get('sourceAudioLabel'):
        raise ValueError('No recorded vocal guide is available for this edition')
    span = section['end'] - section['start']
    frames = round(span*SAMPLE_RATE)
    mix = np.zeros((frames, 2), np.float32)
    stem = _stem(source, section['start'] + song.get('cutStart', 0), span, frames, allow_short=True)
    mix[:len(stem)] = stem
    _write(output_path, mix)
