"""Run differentiable multi-synth v2 matching experiments on Sweet Dreams and We Found Love."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import time

_EXTRA_SP = "/mnt/storage/holmes-karaoke/private/voice-transform/env/lib/python3.12/site-packages"
if os.path.isdir(_EXTRA_SP) and _EXTRA_SP not in sys.path:
    sys.path.append(_EXTRA_SP)

from fit_song import fit_song_clip

SONGS_ROOT = Path("/mnt/storage/holmes-karaoke/Karaoke/Songs")
OUT_ROOT = Path("/mnt/storage/holmes-karaoke/tracks/synth-match")

SD_DIR = SONGS_ROOT / "Eurythmics — Sweet Dreams"
WFL_DIR = SONGS_ROOT / "Rihanna & Calvin Harris — We Found Love"
WFL_LEAD = WFL_DIR / "mdx-karaoke2-c5c67e3fc34f11dd185c81746f4bf1a49c245de00e4d144b2beeb3c020b353c6" / "lead.flac"


EXPERIMENTS = [
    dict(
        song_id="sweet-dreams-intro",
        title="Sweet Dreams — Intro + Synth Pad",
        subtitle="0–32s · 28s vocal-less intro + synth voice pad, then 'Sweet dreams are made of this' at 28.1s (126 BPM)",
        backing_path=SD_DIR / "backing.wav",
        drums_path=SD_DIR / "drums.wav",
        vocal_path=SD_DIR / "cuts/1/Sweet Dreams - Guide.m4a",
        vocal_gain=2.2,
        midi_path=SD_DIR / "backing-only.mid",
        aux_stem_paths=None,
        t0=0.0,
        dur=32.0,
        bpm=126.0,
        phase1_steps=140,
        phase2_steps=120,
        phase3_steps=40,
        beats_per_point=2.0,
    ),
    dict(
        song_id="sweet-dreams-break",
        title="Sweet Dreams — Instrumental Break (4 Synths)",
        subtitle="88–124s · 17s vocal-less break with synth lead, synth voice, piano & synth strings",
        backing_path=SD_DIR / "backing.wav",
        drums_path=SD_DIR / "drums.wav",
        vocal_path=SD_DIR / "cuts/1/Sweet Dreams - Guide.m4a",
        vocal_gain=2.2,
        midi_path=SD_DIR / "backing-only.mid",
        aux_stem_paths=None,
        t0=88.0,
        dur=36.0,
        bpm=126.0,
        phase1_steps=140,
        phase2_steps=120,
        phase3_steps=40,
        beats_per_point=2.0,
    ),
    dict(
        song_id="we-found-love-intro",
        title="We Found Love — Pure Synth Intro -> Verse",
        subtitle="0–28s · 8s vocal-less chord intro, phantom vocal-bleed guitar dropped, then verse + beat",
        backing_path=WFL_DIR / "backing.wv",
        drums_path=WFL_DIR / "drums.wv",
        vocal_path=WFL_LEAD,
        midi_path=WFL_DIR / "backing-only.mid",
        aux_stem_paths={"bass": WFL_DIR / "bass.wv", "other": WFL_DIR / "other.wv"},
        t0=0.0,
        dur=28.0,
        bpm=128.0,
        phase1_steps=140,
        phase2_steps=120,
        phase3_steps=40,
        beats_per_point=2.0,
    ),
    dict(
        song_id="we-found-love-build-drop",
        title="We Found Love — Build Sweep -> Massive Drop",
        subtitle="48–84s · 16s filter build into 16s vocal-less Calvin Harris electro drop (sidechain supersaw + bass)",
        backing_path=WFL_DIR / "backing.wv",
        drums_path=WFL_DIR / "drums.wv",
        vocal_path=WFL_LEAD,
        midi_path=WFL_DIR / "backing-only.mid",
        aux_stem_paths={"bass": WFL_DIR / "bass.wv", "other": WFL_DIR / "other.wv"},
        t0=48.0,
        dur=36.0,
        bpm=128.0,
        phase1_steps=140,
        phase2_steps=120,
        phase3_steps=40,
        beats_per_point=2.0,
    ),
]


def main() -> None:
    selected = set(sys.argv[1:]) if len(sys.argv) > 1 else None
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    results = []
    t0 = time.time()
    for cfg in EXPERIMENTS:
        if selected and cfg["song_id"] not in selected:
            res_file = OUT_ROOT / cfg["song_id"] / "result.json"
            if res_file.exists():
                results.append(json.loads(res_file.read_text()))
            continue
        print(f"\n=== Running v2 {cfg['song_id']}: {cfg['title']} ===", flush=True)
        res = fit_song_clip(out_dir=OUT_ROOT / cfg["song_id"], **cfg)
        results.append(res)

    (OUT_ROOT / "summary.json").write_text(json.dumps(results, indent=2))
    print(f"\nAll done in {time.time() - t0:.1f}s -> {OUT_ROOT / 'summary.json'}", flush=True)


if __name__ == "__main__":
    main()
