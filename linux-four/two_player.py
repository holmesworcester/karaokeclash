"""Project the saved performance onto Red (instruments) and Blue (voices).

Mic numbers here are .oke's A=0, B=1, C=2, D=3. Keep the full take immutable.
"""
from collections import defaultdict
from dataclasses import replace
from itertools import groupby
from pathlib import Path
from typing import NamedTuple

from song_builder_audio import carrier_tracks, lead_lanes


class Run(NamedTuple):
    first: int
    end: int
    mics: tuple


def teams(draft):
    """Mics sharing one declaration contribute a single instrument, even in unison."""
    groups = {}
    for singer in draft.get("okeLevels", {}).get("singers", ()):
        team = (singer["mic"], *singer.get("partners", ()))
        for mic in team:
            groups[mic] = team
    for p in draft["parts"]:
        if "duet" not in p and "-lane-" in p["section"]:  # Saved before the duet field.
            base = p["section"].rsplit("-lane-", 1)[0]
            members = {q["mic"] for q in draft["parts"] if q["section"].rsplit("-lane-", 1)[0] == base}
            groups[p["section"]] = tuple(sorted(members))
    return groups


def plan(draft, lead):
    """Choose an instrument only where its score actually plays. Keep rests in the grid."""
    levels = draft.get("okeLevels", {})
    duo = levels.get("duo", {})
    groups = teams(draft)
    unavailable = set(duo.get("drop", ())) | set(duo.get("lead", ())) | set(lead_lanes(draft))
    bars = lead["bars"]
    active = [{} for _ in bars[:-1]]
    for p in draft["parts"]:
        if p["mic"] in duo.get("lead", ()):
            continue
        for bar in range(p["startBar"], p["endBar"]):
            active[bar][p["mic"]] = p
    chosen = []
    returns = defaultdict(list)
    labels = {t["id"]: t.get("label", "") for t in carrier_tracks(lead)}
    preferred = {i: mic for a, b, mic in duo.get("prefer", ()) for i in range(a, b)}
    for i, parts in enumerate(active):
        priority = preferred.get(i, 1)
        usable = parts.keys() - unavailable
        mic = priority if priority in usable else min(usable, default=None)
        if mic is None:
            chosen.append(())
            continue
        p = parts[mic]
        team = p.get("duet") or groups.get(p["section"]) or groups.get(mic, (mic,))
        chosen.append(tuple(m for m in team if m not in unavailable))
    for i, (group, parts) in enumerate(zip(chosen, active)):
        # Leave a one-bar hole in a phrase as a breath. A new chant there would
        # start and immediately be cut off. Its instrument stays in the bed.
        if (group and 1 not in group and i not in preferred and 0 < i < len(chosen)-1
                and 1 in chosen[i-1] and 1 in chosen[i+1]):
            chosen[i] = group = ()
        if "full" in levels or ("backing" in levels and levels["backing"][0] <= i < levels["backing"][1]):
            continue
        live = {key for m in group if m in parts for key in parts[m]["instruments"]}
        for part in parts.values():
            for key in set(part["instruments"]) - live:
                name = labels.get(key, key).casefold()
                role = next((r for r in ("bass", "guitar", "piano") if r in name), "other")
                if name == "chords":
                    role = "piano"
                if role == "bass" and "bass" in levels:
                    continue
                returns[role].append(i)
    runs = []
    for group, entries in groupby(enumerate(chosen), lambda item: item[1]):
        indices = [i for i, _ in entries]
        if group:
            runs.append(Run(indices[0], indices[-1]+1, group))
    return runs, returns


def return_media(draft, lead, roles=None):
    """Archive only missing instruments. Older libraries have a stereo instrumental and drums."""
    if roles is None:
        _, roles = plan(draft, lead)
    stems = lead["_stems"]
    if not roles:
        return {}
    if all("inst:" + role in stems for role in roles):
        return {"return:" + role: stems["inst:" + role] for role in roles}
    if "backing" in stems:
        return {"return:music": stems["backing"]}
    if "drums" in stems:
        for ext in ("wav", "wv", "opus"):
            bed = Path(stems["drums"]).with_name("backing." + ext)
            if bed.is_file():
                return {"return:music": str(bed)}
    return {}


def ranges(indices, bars, end):
    for _, group in groupby(enumerate(sorted(set(indices))), lambda item: item[1]-item[0]):
        block = [i for _, i in group]
        yield max(0., bars[block[0]]), min(end, bars[block[-1]+1])


def backing_returns(draft, lead, roles):
    if not roles:
        return []
    levels, stems = draft.get("okeLevels", {}), lead["_stems"]
    media = {k: v for k, v in stems.items() if k.startswith("return:")}
    if not media:
        media = return_media(draft, lead, roles)
    if not media:
        # Previously saved desk takes retained only the stems used in four-player mode.
        import karaoke_files
        from library_songs import SongFolders
        from backing_instruments import discover_folder_stems
        library = karaoke_files.root()
        if library:
            try:
                folder, info = SongFolders(library).get(lead["id"])
                found = {"inst:" + s["id"]: s["path"] for s in discover_folder_stems(folder, info)}
                bed = folder / (info.get("backing") or "backing.wav")
                if not bed.is_file():
                    bed = bed.with_suffix(".wv")
                if bed.is_file():
                    found["backing"] = str(bed)
                media = return_media(draft, dict(lead, _stems=found), roles)
            except KeyError:
                pass
    gain = 10 ** (levels.get("drums", 0) / 20)
    if "return:music" in media:
        roles = {"music": [i for bars in roles.values() for i in bars]}
    result = []
    for role, indices in roles.items():
        path = media.get("return:" + role)
        if path:
            spans = list(ranges(indices, lead["bars"], lead["seconds"]))
            result.append(dict(path=path, role=role, spans=spans, gain=gain,
                               offset=lead.get("cutStart", 0), subtract=role == "music"))
    return result


def backing_windows(runs, draft, lead, songs):
    """Start the next chant at its pickup, with one patch in charge up to the handoff."""
    bars = lead["bars"]
    windows = []
    for first, end, group in runs:
        pickup = min((p.get("pickup", 0.) for p in draft["parts"]
                      if p["mic"] in group and p["startBar"] == first), default=0.)
        # Library chants have their own pickups, independent of the chart.
        beat = (bars[first+1] - bars[first]) / 4
        incoming = [a for m in group for *_, a, b in songs[m].get("recordedPhrases", ())
                    if bars[first] - beat <= a < bars[first] < b]
        start = max(0., min([bars[first] + pickup, *incoming]))
        stop = min(lead["seconds"], bars[end])
        if windows:
            a, b, prev = windows[-1]
            windows[-1] = (a, min(b, start), prev)
        windows.append((start, stop, group))
    return windows


def lines(song):
    return sorted((r for rows in song["rows"].values() for r in rows if r[0] and r[1]),
                  key=lambda r: r[1][0][0])


def lead_windows(songs, draft, lead, returns):
    """Take whole guest lines in the lead's rests. An explicit splice owns its full passage."""
    end = lead["seconds"]
    duo = draft.get("okeLevels", {}).get("duo", {})
    slots = []
    for p in draft["parts"]:
        # A lead mic's one-word chant on each attack is its riff, not a guest's verse.
        if p["mic"] in duo.get("lead", ()) and "-attacks-" not in p["section"]:
            slots.append((max(0., lead["bars"][p["startBar"]] + p.get("pickup", 0)),
                          min(end, lead["bars"][p["endBar"]]), p["mic"]))
    occupied = list(slots)
    for mic in dict.fromkeys([*lead_lanes(draft), *duo.get("drop", ())]):
        song = songs[mic]
        lost = []
        dropped = mic in duo.get("drop", ())
        for _, times in lines(song):
            a, b = times[0][0]/1000, times[-1][1]/1000
            if dropped or any(x < b-.05 and y > a+.05 and source != mic for x, y, source in occupied):
                if mic and not dropped:
                    lost.append((max(0., a-.04), min(end, b+.08)))
                continue
            occupied.append((a, b, mic))
            if mic:
                slots.append((a, b, mic))
        if dropped:
            lost = [(0., end)]
        if lost and song.get("continuousGuide"):
            returns.append(dict(path=song["continuousGuide"], role="voice", spans=lost, gain=.5))
    windows = []
    cursor = 0.
    for a, b, mic in sorted(slots):
        # Keep one voice and its effects through breaths inside a guest verse.
        if (windows and windows[-1][2] == (mic,) and a - cursor < 1.
                and not any(m != mic and x < a and y > cursor for x, y, m in occupied)):
            cursor = max(cursor, b)
            windows[-1] = windows[-1][0], cursor, (mic,)
            continue
        if a > cursor:
            windows.append((cursor, a, (0,)))
        elif (a < cursor and windows and mic in duo.get("lead", ()) and windows[-1][2][0] in duo.get("lead", ())
                and windows[-1][2] != (mic,)):
            # The next guest's pickup takes over while the last one still holds a note.
            windows[-1] = windows[-1][0], a, windows[-1][2]
            cursor = a
        if b > cursor:
            windows.append((max(a, cursor), b, (mic,)))
            cursor = b
    if cursor < end:
        windows.append((cursor, end, (0,)))
    return windows


def sheet(songs, windows):
    """Unison is printed once. Keep both halves of a relay and skip overlapping echoes."""
    rows, phrases = [], []
    for start, stop, group in windows:
        left, right = round(1000*start), round(1000*stop)
        picked = []
        for mic in group:
            song = songs[mic]
            for words, times in lines(song):
                if times[-1][1] <= left or times[0][0] >= right:
                    continue
                keep = [(word, [a, min(b, right)]) for word, (a, b) in zip(words, times)
                        if left <= a < right]
                if not keep:
                    continue
                a, b = keep[0][1][0], keep[-1][1][1]
                if any(a < y-60 and b > x+60 and source != mic for x, y, source in picked):
                    continue
                picked.append((a, b, mic))
                rows.append(([w for w, _ in keep], [t for _, t in keep]))
        for mic in group:
            song = songs[mic]
            clips = song.get("recordedPhrases", ())
            if guide := song.get("continuousGuide"):
                clips = [(guide, 0, song["end"], 0, song["end"], 0, song["end"])]
            pieces = [(start, stop)] if len(group) == 1 else [
                (max(start, a/1000-.012), min(stop, b/1000+.012)) for a, b, m in picked if m == mic]
            for *clip, a, b in clips:
                for lo, hi in pieces:
                    if max(a, lo) < min(b, hi):
                        phrases.append((*clip, max(a, lo), min(b, hi)))
    rows.sort(key=lambda r: r[1][0][0])
    return dict(rows={"lead": rows}, recordedPhrases=sorted(phrases, key=lambda p: p[5]))


def score(red, songs, runs, windows):
    """Copy the actual note events, effect presets and gain shapes on the same clock."""
    from song_builder_desk import mic_envelope
    notes, shapes, effects, presets, blends = {}, [], [], [], []
    for run, (lo, hi, group) in zip(runs, windows, strict=True):
        for mic in group:
            for a, b, key, *rest in songs[mic]["builderNotes"]:
                if b > lo and a < hi:
                    note = [max(a, lo), min(b, hi), key, *rest]
                    notes.setdefault(tuple(note[:3]), note)
        source = songs[group[0]]
        for i, (a, b, reset, *fx) in enumerate(source["builderEffects"]):
            if a >= hi or b <= lo:
                continue
            effects.append([max(a, lo), min(b, hi), min(reset, hi), *fx])
            presets.append(source["builderPresets"][i])
            blends.append(source["builderBlends"][i] if "builderBlends" in source else None)
            if source.get("builderEnvelopeParts"):
                p, _, _ = source["builderEnvelopeParts"][i]
                first = max(run.first, p["startBar"])
                part = dict(p, startBar=first, endBar=min(run.end, p["endBar"]))
                if first != p["startBar"]:
                    part.pop("fadeBars", None)
                shapes.append((part, min(b, hi)))
    red.update(builderLead=False, leadPitch=None, backingHarmonyMs=[],
               builderRobotDefault=any(songs[m].get("builderRobotDefault") for r in runs for m in r.mics),
               builderNotes=sorted(notes.values()), builderPresets=presets, builderEffects=effects,
               builderDuetHold=any(songs[i].get("builderDuetHold") for r in runs for i in r.mics))
    for key in ("builderEnvelope", "builderEnvelopeParts", "builderBlends"):
        red.pop(key, None)
    if any(v is not None for v in blends):
        red["builderBlends"] = blends
    if shapes and notes:
        red["builderEnvelopeParts"] = [(p, b, red["downbeats"][shapes[i+1][0]["startBar"]]
                                       if i+1 < len(shapes) else float("inf"))
                                      for i, (p, b) in enumerate(shapes)]
        if envelope := mic_envelope(red):
            red["builderEnvelope"] = envelope


def cues(events, target, windows):
    """Recall a source's current knobs at each switch, resetting keys it doesn't own."""
    if not windows:
        return []
    out = []
    steps = [e for e in events if "mic" in e and "until" not in e]
    state = {}
    for i, (a, b, group) in enumerate(windows):
        primary = group[0]
        if not i:
            a = 0.
        current = {}
        for event in steps:
            if event["mic"] != primary or event["time"] > a:
                continue
            current.update(event["values"])
        if len(group) > 1:
            current["pan"] = 0
            # A joined mono lead and chord carrier need the chord patch's polyphony.
            if any(e["mic"] in group and e["time"] <= a and e["values"].get("tal.polymode") for e in steps):
                current["tal.polymode"] = 1
        if target == 0 and primary != 0:
            current["mute"] = False
        patch = {key: None for key in state.keys()-current.keys()}
        patch.update({k: v for k, v in current.items() if state.get(k) != v})
        if patch:
            out.append(dict(time=a, mic=target, values=patch))
        state = current
        for event in events:
            if event.get("mic") not in group:
                continue
            t = event["time"]
            if "until" in event:
                if t < b and event["until"] > a:
                    out.append(dict(event, mic=target, time=max(a, t), until=min(b, event["until"])))
            elif a < t < b and event["mic"] == primary:
                state.update(event["values"])
                out.append(dict(event, mic=target))
    return out


def lead_charts(blue, songs, windows):
    """Keep harmony and tuning targets on the same singer as the displayed words."""
    if all(group == (0,) for _, _, group in windows):
        return
    harmony = []
    pitch = next((s["leadPitch"] for s in songs.values() if s.get("leadPitch")), None)
    if pitch:
        step = pitch["stepMs"]
        pitch = dict(pitch, cents=[None] * round(blue["end"] * 1000 / step))
    for start, stop, (mic,) in windows:
        song = songs[mic]
        lo, hi = round(start*1000), round(stop*1000)
        for a, b, *notes in song.get("backingHarmonyMs", ()):
            if a < hi and b > lo:
                harmony.append([max(a, lo), min(b, hi), *notes])
        source = song.get("leadPitch")
        if pitch and source and source["stepMs"] == step:
            i, j = round(lo / step), min(round(hi / step), len(source["cents"]))
            if i < j:
                pitch["cents"][i:j] = source["cents"][i:j]
    blue.update(backingHarmonyMs=harmony, leadPitch=pitch)


def chant_take(song, take):
    """The live picker replaces only the chant the operator selected."""
    if "duoWindows" not in song:
        return take
    fixed, windows = song["duoWindows"]
    return dict(take, **sheet({**fixed, 1: take}, windows))


def passages(spans, runs, vocal_mics):
    """Keep the transport boundaries, including holds. Only the caller wraps a joined duet."""
    for span in spans:
        mics = []
        if any(run.first < span.last_bar and span.first_bar <= run.end for run in runs):
            mics.append(1)
        if vocal_mics.intersection(span.mics):
            mics.append(4)
        yield replace(span, mics=tuple(mics), replies=())


def project(prepared, draft, lead):
    from song_builder_desk import dips
    songs = {s["builderMic"] % 4: s for s in prepared.values()}
    runs, missing = plan(draft, lead)
    returns = backing_returns(draft, lead, missing)
    red_windows = backing_windows(runs, draft, lead, songs)
    blue_windows = lead_windows(songs, draft, lead, returns)
    red, blue = dict(songs[1]), dict(songs[0])
    score(red, songs, runs, red_windows)
    lead_charts(blue, songs, blue_windows)
    events = draft.get("micCues", [])
    mapped = [e for e in events if "crowd" in e] + cues(events, 1, red_windows) + cues(events, 0, blue_windows)
    red["micCues"] = sorted(mapped, key=lambda e: e["time"])
    red["chantSpans"] = [(r.first, r.end) for r in runs if 1 in r.mics]
    if any(1 not in group for _, _, group in red_windows):
        red["duoWindows"] = ({m: songs[m] for m in (2, 3)}, red_windows)
    red["chants"] = {name: chant_take(red, option) for name, option in songs[1].get("chants", {}).items()}
    vocal_mics = set(lead_lanes(draft)) | set(draft.get("okeLevels", {}).get("duo", {}).get("lead", ()))
    for field in ("okeSections", "okeRepeats", "okeHolds"):
        if field in red:
            red[field] = tuple(passages(red[field], runs, vocal_mics))
    for choice in red["chants"].values():
        choice["okeRepeats"] = tuple(passages(choice["okeRepeats"], runs, vocal_mics))
    output = {}
    for target, window, color in ((red, red_windows, "Red"), (blue, blue_windows, "Blue")):
        key = target["id"] + "-duo"
        label = draft["name"] + " · " + color
        target.update(id=key, scoreId=key, backingScoreId=key, loopFamily=key, title=label, label=label,
                      duoReturns=returns)
        if len(window) != 1 or len(window[0][2]) > 1 or window[0][2][0] != target["builderMic"] % 4:
            target.pop("continuousGuide", None)
            target.pop("singers", None)
            target.update(sheet(songs, window))
            target["naturalTakes"] = True
            target["builderDips"] = dips(dict(start=a/1000, text=w) for words, times in lines(target)
                                         for w, (a, _) in zip(words, times))
        output[key] = target
    return output
