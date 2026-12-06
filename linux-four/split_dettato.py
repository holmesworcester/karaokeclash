"""Export Dettato instrument tracks and one percussion part on their native MIDI clock."""

import argparse
import json
from pathlib import Path
import shutil

import mido


def split_dettato(source, output):
    midi = mido.MidiFile(source)
    if midi.type != 1:
        raise ValueError("Expected Dettato's multitrack MIDI")
    clock, groups = [], {}
    for index, track in enumerate(midi.tracks):
        channels = {msg.channel for msg in track if msg.type == "note_on" and msg.velocity}
        if not channels:
            if any(not msg.is_meta for msg in track):
                raise ValueError("Expected a metadata-only Dettato conductor")
            clock.append(track)
            continue
        if len(channels) != 1 or any(msg.type == "set_tempo" for msg in track):
            raise ValueError("Expected one channel per Dettato part and a separate tempo track")
        key = "percussion" if channels == {9} else f"track-{index}"
        groups.setdefault(key, []).append(track)
    if not groups:
        raise ValueError("No sounding Dettato parts")
    output.mkdir(parents=True, exist_ok=True)
    parts = {}
    for key, tracks in groups.items():
        label = "Percussion" if key == "percussion" else tracks[0].name or key
        role = "instrument"
        if key == "percussion":
            role = "percussion"
        elif label.casefold() == "voice":
            role = "mixed-vocals"
        part = mido.MidiFile(type=1, ticks_per_beat=midi.ticks_per_beat)
        part.tracks.extend(clock)
        part.tracks.append(mido.merge_tracks(tracks) if len(tracks) > 1 else tracks[0])
        filename = f"dettato-{key}.mid"
        if (output / filename).resolve() == source.resolve():
            raise ValueError("Choose a separate output for the model parts")
        part.save(output / filename)
        parts[key] = dict(role=role, label=label, midi=filename, source="Dettato whole-mix estimate")
    raw = output / "dettato-raw.mid"
    if raw.resolve() != source.resolve():
        shutil.copyfile(source, raw)
    return dict(rawMidi=raw.name, parts=parts)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("midi", type=Path)
    cli.add_argument("job", type=Path)
    args = cli.parse_args()
    print(json.dumps(split_dettato(args.midi, args.job), indent=2))
