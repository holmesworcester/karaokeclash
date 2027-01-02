"""Run Synth-Match v3 across the Tier 1 6-Song Dev Matrix & Tier 2 4-Song Held-Out Set."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import time

from fit_song import fit_song_clip

SONGS_ROOT = Path("/mnt/storage/holmes-karaoke/Karaoke/Songs")
OUT_ROOT = Path("/mnt/storage/holmes-karaoke/tracks/synth-match-v3")

SD_DIR = SONGS_ROOT / "Eurythmics — Sweet Dreams"
WFL_DIR = SONGS_ROOT / "Rihanna & Calvin Harris — We Found Love"
WFL_LEAD = WFL_DIR / "mdx-karaoke2-c5c67e3fc34f11dd185c81746f4bf1a49c245de00e4d144b2beeb3c020b353c6" / "lead.flac"
BGC_DIR = SONGS_ROOT / "Beverly Glenn-Copeland — Let Us Dance"
CONF_DIR = SONGS_ROOT / "New Order — Confusion (Pump Panel Reconstruction Mix)"
ALICE_DIR = SONGS_ROOT / "Alice DJ — Better Off Alone (UK Short Cut)"
TLC_DIR = SONGS_ROOT / "TLC — No Scrubs"

# Held-out Tier 2 validation songs (run cold without hand-tuning)
BM_DIR = SONGS_ROOT / "New Order — Blue Monday (2)"
KYLIE_DIR = SONGS_ROOT / "Kylie Minogue — Can't Get You Out of My Head"
BICEP_DIR = SONGS_ROOT / "Bicep — Glue"
MJ_DIR = SONGS_ROOT / "Michael Jackson — Billie Jean"


def _std_aux(sdir: Path) -> dict[str, Path]:
    return {
        k: sdir / f"{k}.wv"
        for k in ("bass", "piano", "guitar", "other")
        if (sdir / f"{k}.wv").is_file()
    }


DEV_EXPERIMENTS = [
    dict(
        tier="dev",
        song_id="sweet-dreams-intro",
        title="Sweet Dreams — Intro + Synth Pad",
        subtitle="0–32s · 80s analog riff + hollow formant choir + quiet guide vocal (v1/v2/v3 baseline)",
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
        tier="dev",
        song_id="sweet-dreams-break",
        title="Sweet Dreams — Instrumental Break (4 Synths)",
        subtitle="88–124s · 17s vocal-less break with synth lead, synth voice, piano & strings (v1/v2/v3 baseline)",
        backing_path=SD_DIR / "backing.wav",
        drums_path=SD_DIR / "drums.wav",
        vocal_path=SD_DIR / "cuts/1/Sweet Dreams - Guide.m4a",
        vocal_gain=2.2,
        midi_path=SD_DIR / "backing-only.mid",
        aux_stem_paths=None,
        t0=88.0,
        dur=36.0,
        bpm=126.0,
    ),
    dict(
        tier="dev",
        song_id="we-found-love-intro",
        title="We Found Love — Pure Synth Intro -> Verse",
        subtitle="0–28s · EDM plucks + phantom vocal-bleed guitar dropped + verse transition (v1/v2/v3 baseline)",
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
        tier="dev",
        song_id="we-found-love-build-drop",
        title="We Found Love — Build Sweep -> Massive Drop",
        subtitle="48–84s · 16s filter build into 16s Calvin Harris kick-sidechained supersaw drop (v1/v2/v3 baseline)",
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
        tier="dev",
        song_id="let-us-dance-dx7",
        title="Beverly Glenn-Copeland — Let Us Dance (DX7 FM)",
        subtitle="6–42s · Real 1986 Yamaha DX7 FM kalimba/marimba/pads split across 6 mislabeled GM tracks (drum BPM)",
        backing_path=BGC_DIR / "backing.wv",
        drums_path=BGC_DIR / "drums.wv",
        vocal_path=BGC_DIR / "guide.wv",
        midi_path=BGC_DIR / "backing-only.mid",
        aux_stem_paths=_std_aux(BGC_DIR),
        t0=6.0,
        dur=36.0,
        bpm=None,  # Auto-measure from drums!
    ),
    dict(
        tier="dev",
        song_id="confusion-acid-303",
        title="New Order — Confusion (Pump Panel 303 Acid)",
        subtitle="168–204s · Pure 2-track acid 303 resonant filter sweeps & hard drive (tests causal OLA ladder LP)",
        backing_path=CONF_DIR / "backing.wv",
        drums_path=CONF_DIR / "drums.wv",
        vocal_path=CONF_DIR / "guide.wv",
        midi_path=CONF_DIR / "backing-only.mid",
        aux_stem_paths=_std_aux(CONF_DIR),
        t0=168.0,
        dur=36.0,
        bpm=None,
    ),
    dict(
        tier="dev",
        song_id="better-off-alone-trance",
        title="Alice DJ — Better Off Alone (Trance Pluck Control)",
        subtitle="28–60s · Clean 3-track MIDI control: iconic trance supersaw riff + tempo ping-pong delay -> chorus",
        backing_path=ALICE_DIR / "backing.wv",
        drums_path=ALICE_DIR / "drums.wv",
        vocal_path=ALICE_DIR / "guide.wv",
        midi_path=ALICE_DIR / "backing-only.mid",
        aux_stem_paths=_std_aux(ALICE_DIR),
        t0=28.0,
        dur=32.0,
        bpm=None,
    ),
    dict(
        tier="dev",
        song_id="no-scrubs-pluck",
        title="TLC — No Scrubs (Organic Pluck + Heavy Vocals)",
        subtitle="0–32s · 7s crisp plucked acoustic/harpsichord intro + 25s dense R&B vocals (2D vocal mask stress test)",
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

HELDOUT_EXPERIMENTS = [
    dict(
        tier="heldout",
        song_id="blue-monday-heldout",
        title="[Held-Out] New Order — Blue Monday",
        subtitle="50–82s · Iconic 80s synth bass + choir pad + arpeggio (run cold, zero hand-tuning)",
        backing_path=BM_DIR / "backing.wv",
        drums_path=BM_DIR / "drums.wv",
        vocal_path=BM_DIR / "guide.wv",
        midi_path=BM_DIR / "backing-only.mid",
        aux_stem_paths=_std_aux(BM_DIR),
        t0=50.0,
        dur=32.0,
        bpm=None,
    ),
    dict(
        tier="heldout",
        song_id="kylie-heldout",
        title="[Held-Out] Kylie Minogue — Can't Get You Out of My Head",
        subtitle="0–32s · Pulsing nu-disco synth bass + electric piano stabs -> vocals (run cold)",
        backing_path=KYLIE_DIR / "backing.wv",
        drums_path=KYLIE_DIR / "drums.wv",
        vocal_path=KYLIE_DIR / "guide.wv",
        midi_path=KYLIE_DIR / "backing-only.mid",
        aux_stem_paths=_std_aux(KYLIE_DIR),
        t0=0.0,
        dur=32.0,
        bpm=None,
    ),
    dict(
        tier="heldout",
        song_id="bicep-glue-heldout",
        title="[Held-Out] Bicep — Glue",
        subtitle="24–56s · Lush atmospheric analog breakbeat chords + warm sub (run cold)",
        backing_path=BICEP_DIR / "backing.wv",
        drums_path=BICEP_DIR / "drums.wv",
        vocal_path=BICEP_DIR / "guide.wv",
        midi_path=BICEP_DIR / "backing-only.mid",
        aux_stem_paths=_std_aux(BICEP_DIR),
        t0=24.0,
        dur=32.0,
        bpm=None,
    ),
    dict(
        tier="heldout",
        song_id="billie-jean-heldout",
        title="[Held-Out] Michael Jackson — Billie Jean",
        subtitle="14–46s · Tight synth-bass groove + iconic stab chords -> verse vocals (run cold)",
        backing_path=MJ_DIR / "backing.wv",
        drums_path=MJ_DIR / "drums.wv",
        vocal_path=MJ_DIR / "guide.wv",
        midi_path=MJ_DIR / "backing-only.mid",
        aux_stem_paths=_std_aux(MJ_DIR),
        t0=14.0,
        dur=32.0,
        bpm=None,
    ),
]

ALL_EXPERIMENTS = DEV_EXPERIMENTS + HELDOUT_EXPERIMENTS


def main() -> None:
    args = sys.argv[1:]
    if not args:
        selected = {c["song_id"] for c in DEV_EXPERIMENTS}
    elif args == ["--all"]:
        selected = {c["song_id"] for c in ALL_EXPERIMENTS}
    elif args == ["--heldout"]:
        selected = {c["song_id"] for c in HELDOUT_EXPERIMENTS}
    else:
        selected = set(args)

    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    results = []
    t0 = time.time()
    for cfg in ALL_EXPERIMENTS:
        sid = cfg["song_id"]
        if sid not in selected:
            res_file = OUT_ROOT / sid / "result.json"
            if res_file.exists():
                results.append(json.loads(res_file.read_text()))
            continue
        fit_cfg = {k: v for k, v in cfg.items() if k != "tier"}
        print(f"\n=== Running v3 [{cfg['tier']}] {sid}: {cfg['title']} ===", flush=True)
        res = fit_song_clip(out_dir=OUT_ROOT / sid, **fit_cfg)
        res["tier"] = cfg["tier"]
        (OUT_ROOT / sid / "result.json").write_text(json.dumps(res, indent=2))
        results.append(res)

    (OUT_ROOT / "summary.json").write_text(json.dumps(results, indent=2))
    print(f"\nAll done in {time.time() - t0:.1f}s -> {OUT_ROOT / 'summary.json'}", flush=True)


if __name__ == "__main__":
    main()
