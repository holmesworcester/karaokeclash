"""Run the YourMT3+ CPU export and write a recording-clock MIDI Zone trial."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

from performance_midi import write_parts
from rhythm_review import retrigger_notes

SEGMENT_SECONDS = 32767 / 16000


def melodic_parts(notes, programs, duration):
    """Use YourMT3's instrument families and map its voice tokens to GM voices."""
    families = defaultdict(list)
    end = round(duration * 1000)
    for note in notes:
        if note.is_drum or str(note.program) not in programs:
            continue
        program, name = programs[str(note.program)]
        program = {100: 53, 101: 52}.get(program, program)
        start = max(0, round(note.onset * 1000))
        stop = min(end, round(note.offset * 1000))
        if stop - start >= 40:
            families[name, program].append([start, stop, note.pitch])
    return [(name, program, 64, retrigger_notes(family))
            for (name, program), family in sorted(families.items())]


def decode_segments(segments, vocab, duration):
    from mt3_infer.models.yourmt3.utils.event2note import (
        event2note_event, merge_zipped_note_events_and_ties_to_notes,
    )
    from mt3_infer.models.yourmt3.utils.note_event_dataclasses import Event

    events = [Event(*pair) for pair in vocab["events"]]
    notes = []
    for channel in zip(*segments, strict=True):
        chunks = []
        for index, tokens in enumerate(channel):
            start = index * SEGMENT_SECONDS
            onsets, ties, held, _ = event2note_event([events[t] for t in tokens], start)
            chunks.append((onsets, ties, held, start))
        merged, _ = merge_zipped_note_events_and_ties_to_notes(chunks)
        notes.extend(merged)
    return melodic_parts(notes, vocab["programs"], duration)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--onnx", required=True, type=Path, help="Pinned ONNX export and its Python runner")
    parser.add_argument("--decoder", required=True, type=Path, help="OpenMIRLab mt3-infer checkout")
    parser.add_argument("--bpm", required=True, type=float, help="Tempo of the recording")
    parser.add_argument("--bars", type=Path, help="JSON array of downbeats in recording seconds")
    parser.add_argument("--threads", default=4, type=int)
    args = parser.parse_args()
    sys.path[:0] = [str(args.onnx.resolve()), str(args.decoder.resolve())]
    from ort_infer import make_sessions, transcribe_segments
    from ymt3_common import load_audio_16k, slice_segments

    audio = load_audio_16k(str(args.audio))
    sessions = make_sessions(args.onnx, threads=args.threads)
    segments, _ = transcribe_segments(*sessions, slice_segments(audio), bsz=4)
    duration = len(audio) / 16000
    vocab = json.loads((args.onnx / "vocab.json").read_text())
    parts = decode_segments(segments, vocab, duration)
    bars = json.loads(args.bars.read_text()) if args.bars else []
    write_parts(args.output, args.audio.stem, parts, duration, args.bpm, bars)


if __name__ == "__main__":
    main()
