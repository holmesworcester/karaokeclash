"""Run Option A (Per-Track 2D Song Wavetable + Transient Bank) on one or more benchmark clips.

IMPORTANT for fair GPU sharing: invoke with ONE song_id per `gpu_run.sh` call so sibling agents
interleave cleanly between clips!
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

from fit_wavetable import fit_song_wavetable

SONGS_ROOT = Path("/mnt/storage/holmes-karaoke/Karaoke/Songs")
OUT_ROOT = Path("/mnt/storage/holmes-karaoke/tracks/track-2d-wavetable")

SD_DIR = SONGS_ROOT / "Eurythmics — Sweet Dreams"
WFL_DIR = SONGS_ROOT / "Rihanna & Calvin Harris — We Found Love"
WFL_LEAD = WFL_DIR / "mdx-karaoke2-c5c67e3fc34f11dd185c81746f4bf1a49c245de00e4d144b2beeb3c020b353c6" / "lead.flac"
BGC_DIR = SONGS_ROOT / "Beverly Glenn-Copeland — Let Us Dance"
TLC_DIR = SONGS_ROOT / "TLC — No Scrubs"


def _std_aux(sdir: Path) -> dict[str, Path]:
    return {
        k: sdir / f"{k}.wv"
        for k in ("bass", "piano", "guitar", "other")
        if (sdir / f"{k}.wv").is_file()
    }


BENCHMARK_CLIPS = [
    dict(
        song_id="we-found-love-intro",
        title="We Found Love — Pure Synth Intro → Verse",
        subtitle="0–28s · Wide glassy EDM plucks + stereo unison + phantom vocal-bleed guitar dropped",
        backing_path=WFL_DIR / "backing.wv",
        drums_path=WFL_DIR / "drums.wv",
        vocal_path=WFL_LEAD,
        midi_path=WFL_DIR / "backing-only.mid",
        aux_stem_paths=_std_aux(WFL_DIR),
        t0=0.0,
        dur=28.0,
        bpm=128.0,
    ),
    dict(
        song_id="sweet-dreams-intro",
        title="Sweet Dreams — Intro + Synth Pad",
        subtitle="0–32s · 2D Register Morph test: dark C2 bass + bright snarling Eb3 lead in same MIDI track + hollow choir",
        backing_path=SD_DIR / "backing.wav",
        drums_path=SD_DIR / "drums.wav",
        vocal_path=SD_DIR / "cuts/1/Sweet Dreams - Guide.m4a",
        vocal_gain=2.2,
        midi_path=SD_DIR / "backing-only.mid",
        aux_stem_paths=None,
        t0=0.0,
        dur=32.0,
        bpm=126.0,
    ),
    dict(
        song_id="let-us-dance-dx7",
        title="Beverly Glenn-Copeland — Let Us Dance (DX7 Kalimba/Marimba)",
        subtitle="6–42s · 2D Attack→Sustain Morph + Transient Bank test: 1986 DX7 glassy tine/kalimba/pads (drum BPM)",
        backing_path=BGC_DIR / "backing.wv",
        drums_path=BGC_DIR / "drums.wv",
        vocal_path=BGC_DIR / "guide.wv",
        midi_path=BGC_DIR / "backing-only.mid",
        aux_stem_paths=_std_aux(BGC_DIR),
        t0=6.0,
        dur=36.0,
        bpm=None,
    ),
    dict(
        song_id="we-found-love-build-drop",
        title="We Found Love — Build Sweep → Massive Drop",
        subtitle="48–84s · 16s resonant ladder build into massive wide Calvin Harris kick-sidechained supersaw drop",
        backing_path=WFL_DIR / "backing.wv",
        drums_path=WFL_DIR / "drums.wv",
        vocal_path=WFL_LEAD,
        midi_path=WFL_DIR / "backing-only.mid",
        aux_stem_paths=_std_aux(WFL_DIR),
        t0=48.0,
        dur=36.0,
        bpm=128.0,
    ),
    dict(
        song_id="no-scrubs-pluck",
        title="TLC — No Scrubs (Organic Acoustic/Harpsichord Pluck)",
        subtitle="0–32s · Organic timbre stress test: crisp plucked acoustic/harpsichord intro + dense R&B vocals",
        backing_path=TLC_DIR / "backing.wv",
        drums_path=TLC_DIR / "drums.wv",
        vocal_path=TLC_DIR / "guide.wv",
        midi_path=TLC_DIR / "backing-only.mid",
        aux_stem_paths=_std_aux(TLC_DIR),
        t0=0.0,
        dur=32.0,
        bpm=None,
    ),
]


def refresh_summary() -> list[dict]:
    """Assemble summary.json from all completed clip result.json files in canonical order."""
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    results = []
    for cfg in BENCHMARK_CLIPS:
        res_p = OUT_ROOT / cfg["song_id"] / "result.json"
        if res_p.is_file():
            results.append(json.loads(res_p.read_text()))
    (OUT_ROOT / "summary.json").write_text(json.dumps(results, indent=2))
    return results


def main() -> None:
    args = sys.argv[1:]
    if not args:
        print("Usage: python run_experiments.py <song_id> [more_song_ids...]", flush=True)
        print("Available:", [c["song_id"] for c in BENCHMARK_CLIPS], flush=True)
        sys.exit(1)

    selected = set(args)
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    for cfg in BENCHMARK_CLIPS:
        sid = cfg["song_id"]
        if sid not in selected:
            continue
        print(f"\n=== Option A [2D Song Wavetable] {sid}: {cfg['title']} ===", flush=True)
        fit_song_wavetable(out_dir=OUT_ROOT / sid, **cfg)
        refresh_summary()

    print(f"\nUpdated {OUT_ROOT / 'summary.json'}", flush=True)


if __name__ == "__main__":
    main()
