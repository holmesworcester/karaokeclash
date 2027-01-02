"""Build the Continuous Mix Cue-Point Playground & Strategy Showcase for tailnet review.

1. Analyzes all bounced Continuous Mix tracks with `cue_points.py`.
2. Encodes compact stereo MP3s of each full track for sample-accurate Web Audio playback.
3. Renders real stem-aware transition showcase clips demonstrating all 5 cue-point
   selection strategies, Early-vs-Ride malleability, and all 4 transition styles
   (Clean Cut, real stem-separated Chant Carry, Space Cut, and Short 2-Bar Blend).
4. Emits `data/playground.json` into the target output directory (e.g.
   `/mnt/storage/holmes-karaoke/tracks/cue-playground`).
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Any

import numpy as np
from scipy import signal

_HERE = Path(__file__).resolve().parent
_REPO = _HERE.parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import cue_points
import oke_graph
import oke_mix

RATE = 48000

TRACK_FILES: dict[str, str] = {
    "die_hard":             "00a-die-hard-opener.oke",
    "strange_days_rhrn":    "00b-strange-days-right-here-right-now.oke",
    "right_here_right_now": "00-right-here-right-now-opener.oke",
    "sweet_dreams":         "01-sweet-dreams-milkshake-warmup.oke",
    "blue_monday":          "02-blue-monday-technologic.oke",
    "around_the_world_intro": "03a-around-the-world-bright.oke",
    "around_the_world":     "03a-around-the-world-bright.oke",
    "girls":                "04-girls-into-be-a-man.oke",
    "be_a_man":             "04-girls-into-be-a-man.oke",
    "nine_to_five":         "05d-9-to-5-arp-fork.oke",
    "stronger":             "06-stronger-harder-better.oke",
    "doin_it_right":        "07a-doin-it-right-beez.oke",
    "bitter_sweet":         "08-bitter-sweet-symphony.oke",
    "wonderwall":           "09-wonderwall-clean.oke",
    "long_drive":           "09b-long-drive-wonderwall-808.oke",
    "two_weeks":            "13a-two-weeks-finale.oke",
    "we_found_love":        "10a-we-found-love-meow.oke",
    "no_scrubs":            "10b-no-scrubs-meow.oke",
    "global_deejays":       "10c-global-deejays-meow-bass.oke",
    "gotye_splice":         "10b-somebody-that-i-used-to-know.oke",
    "teardrop":             "11-teardrop-soulja-duet.oke",
    "all_of_the_lights":    "12-all-of-the-lights.oke",
    "baby_encore":          "13d-baby-closer.oke",
    "always_forever_freek": "14-i-love-you-always-forever-freek-a-leek.oke",
    "cloud_atlas":          "15-cloud-atlas-someone-already-does.oke",
    "last_song_card":       "16-last-song-thank-you.oke",
}

TRACK_STAGE_THEMES: dict[str, tuple[str, str]] = {
    "die_hard":             ("laserdisc", "Laserdisc · Mic C ends 'We gon\\' make it through'"),
    "strange_days_rhrn":    ("laserdisc", "Laserdisc · Muffled Pad Slow Build"),
    "around_the_world":     ("rio", "Rio at Dusk (theme = rio)"),
    "no_scrubs":            ("toms", "Single Toms — Cats Dating App (theme = toms)"),
    "we_found_love":        ("mochi", "Mochi Kittens — Meow Build (theme = mochi)"),
    "global_deejays":       ("sideshow", "Sideshow — World Cities Tour (theme = sideshow)"),
    "cloud_atlas":          ("laserdisc", "Laserdisc + Petals · Mic D ends 'We gon\\' make it through'"),
    "last_song_card":       ("black", "Black Theme — \"This is the last song, no mics, thank you so much!\""),
}

TRACK_META_OVERRIDES: dict[str, dict[str, Any]] = {
    "die_hard": {
        "title": "Die Hard (1988) — Tell Her John Said Sorry (Laserdisc Opener)",
        "key": "C minor",
        "chants": [],
        "notes": "Act I · Track 00A: 2-singer bilingual EN/ZH retro laserdisc film scene opener (theme = laserdisc). Ends cleanly straight into Strange Days × Right Here, Right Now muffled pad strings!",
    },
    "strange_days_rhrn": {
        "title": "Strange Days × Right Here, Right Now (Slow Build → Technologic)",
        "key": "G minor",
        "chants": ["technologic"],
        "notes": "Act I · Track 00B (125.0 BPM): Bars 1..22 Strange Days 2-mic dialogue over Fatboy Slim's muffled pad strings → Bars 23..26 4 bars looping 'Right here, right now' → Bars 27..30 4-measure Technologic build slamming directly into Sweet Dreams at exact 125.0 BPM!",
    },
    "blue_monday": {
        "title": "Blue Monday × Can't Get You Out Of My Head (Classic Mashup) — New Order × Kylie Minogue",
        "key": "D minor",
        "chants": ["technologic"],
        "notes": "Act I · Blue Monday (130.4 BPM, D minor) + Classic Kylie Minogue Mashup! Verse 1 ('How does it feel ... feel today', b73..108) drops straight into Kylie's 'La la la' (b109..116, 8 bars) → 'I just can't get you out of my head' (b117..128, 12 bars) → 'Won't you stay / Forever and ever and ever and ever' (b129..140, 12 bars), exiting on an 'and ever' vocal loop across the chant change, Rio Funk beat switch, and Rio visualization switch (theme = rio) into ATC!",
    },
    "long_drive": {
        "title": "With You, Friends (Long Drive) · Wonderwall 808 — Skrillex",
        "key": "D major",
        "chants": [],
        "notes": "Act III · 120.0 BPM D major (1-Camelot-step V → I resolution from Wonderwall!): Bars 1..16 real Wonderwall Causal 808 percussive vocal bursts ('you're my · won · der · wall', 'lights', 'maybe') handing off cleanly into the 4-singer AutoTune Advanced Long Drive hooks!",
    },
    "around_the_world_intro": {
        "title": "Around the World · Funk Tease Intro (Interchanged Notes → Beat Drop-Out Reveal)",
        "key": "C major",
        "chants": ["milkshake"],
        "notes": "Act I · Standalone Carrot Green & Trepanado Dekmantel funk intro (126 BPM): 16 bars of notes-interchanged bell tease over the Brazilian funk beat (b1..16), then BEAT DROPS OUT as the un-switched true ATC riff blooms solo (b17..20), then the funk beat slams back in (b21..28)! Own Cue-Ins & Cue-Outs before the full Around the World song.",
    },
    "around_the_world": {
        "title": "Around the World (La La La · Funk Beat Arrangement) — ATC",
        "key": "C major",
        "chants": ["milkshake", "get-low"],
        "notes": "Act I · Full Around the World with 4-measure intro (b1..4 before 'The kisses' at b5) keeping the Carrot Green & Trepanado Brazilian funk beat across the song, ready to drag in Girls / Be a Man's Pon de Floor beat on the outro!",
    },
    "girls": {
        "title": "Run the World (Girls) — Beyoncé",
        "key": "C minor",
        "chants": ["pon-de-floor", "who-run-the-world"],
        "notes": "Act II · Run the World (Girls) split cleanly from Be a Man so you can exit Girls early (Chorus 3 drop b57 or pre-Verse 3 b65) straight into Be a Man's 4-bar marching snare intro without skipping Mulan!",
    },
    "be_a_man": {
        "title": "I'll Make a Man Out of You (Be a Man) — Mulan",
        "key": "G major",
        "chants": ["pon-de-floor", "be-a-man"],
        "notes": "Act II · Be a Man standalone starting on the 4-bar marching-snare key pivot (Ab2 -> G2, b1..4) right into 'Let's get down to business' (b5)!",
    },
    "no_scrubs": {
        "title": "No Scrubs (Cat Meow Formants · Whole Song · Single Toms) — TLC",
        "key": "Ab minor",
        "chants": [],
        "notes": "Act IV · Vanilla TLC — No Scrubs (WHOLE SONG, zero chants, clean drums/bass/lead) with the iconic harpsichord/guitar/keys riff run through the native C++ Cat Meow formant talker + Single Toms (cats dating app, theme = toms) visualization! Exits into spacious silence while We Found Love's meow chant builds.",
    },
    "global_deejays": {
        "title": "The Sound of San Francisco (Meow Chant Bassline · World Cities) — Global Deejays",
        "key": "Gb minor",
        "chants": ["meow"],
        "notes": "Act IV · 130.43 BPM Gb minor (exact 0.0% BPM lock with We Found Love!): runs the kitten meow chant through the electric bassline while Sideshow (theme = sideshow) tours world cities (Paris, London, LA, Chicago, San Francisco)! Exits into a spacious breath + 4 exact measures of UNVOCODED 'booty booty booty' before vocoding into Always Forever.",
    },
    "cloud_atlas": {
        "title": "Cloud Atlas (2012) — Someone Already Does (+ 'We gon\\' make it through')",
        "key": "C minor",
        "chants": [],
        "notes": "Epilogue · 4-mic bilingual EN/ZH retro laserdisc scene (cherry blossom petals on) following Always Forever quieting down + spacious silence, ending with Mic D delivering 'We gon\\' make it through' right after 'Someone already does.'!",
    },
    "last_song_card": {
        "title": "This is the last song, no mics, thank you so much!",
        "key": "C major",
        "chants": [],
        "notes": "Final Screen · Pure black background (theme = black) with normal karaoke letters: \"This is the last song, no mics, thank you so much!\" following spacious silence after Cloud Atlas.",
    },
    "teardrop": {
        "title": "Teardrop (Soulja Boy TalkBox + Yuuu Piano Hammer) — Massive Attack",
        "key": "A minor",
        "chants": ["crank-that"],
        "notes": "Act II → Arena Bridge · V3 Leading Teardrop (76.9 BPM): 1× Soulja Boy 'Crank That' TalkBox arp on harpsichord + dual-layer 'Now watch me → Yuuu' piano hammer + Elizabeth Fraser dub vocals. Hands off straight into All Of The Lights via the accelerating 4-measure Soulja Boy horn-riff loop!",
    },
    "all_of_the_lights": {
        "title": "All Of The Lights (Crank That Horns · 4 Singers) — Kanye West",
        "key": "Bb minor",
        "chants": ["crank-that"],
        "notes": "Act II Arena Peak · 4-singer All Of The Lights (71.0 BPM / 142 BPM horn riff): Rihanna/Group/Fergie/Whoa (Mic A), HornRobot 'Crank That' Soulja Boy (Mic B), Kanye/Kid Cudi/Elton (Mic C), driven Shouts & wide Choir (Mic D). Enters from Teardrop via a slow 4-measure accelerating horn-riff loop that mutes for the loud opening 'ALL OF THE LIGHTS!' shout!",
    },
}

CURATED_SETS: list[dict[str, Any]] = [
    {
        "id": "mainline_classic",
        "name": "Mainline Classic (18 songs · Full Finale Arc)",
        "description": "Complete Continuous Mix arc: Die Hard (+ 'We gon\\' make it through') → Strange Days × RHRN → Sweet Dreams → Blue Monday (× Kylie → 'and ever' loop into Rio Funk & theme = rio) → ATC → Stronger → Doin' It Right (4b untuned dry call-in!) → Bitter Sweet → Wonderwall → Long Drive → Two Weeks → All Of The Lights → No Scrubs (Meow Formants whole song · Single Toms cats dating app) → spacious silence → We Found Love (meow build) → Global Deejays (meow bassline · Sideshow world cities) → 4b unvocoded Booty → Always Forever → quiets down + silence → Cloud Atlas (+ 'We gon\\' make it through') → Black closing card ('This is the last song, no mics, thank you so much!').",
        "nodes": [
            "die_hard", "strange_days_rhrn", "sweet_dreams", "blue_monday",
            "around_the_world", "stronger", "doin_it_right", "bitter_sweet",
            "wonderwall", "long_drive", "two_weeks", "all_of_the_lights",
            "no_scrubs", "we_found_love", "global_deejays", "always_forever_freek",
            "cloud_atlas", "last_song_card",
        ],
    },
    {
        "id": "gotye_teardrop_epic",
        "name": "Dolly Bridge + Gotye Splice + Teardrop → All Of The Lights",
        "description": "9 to 5 exact relative-minor bridge into Stronger, We Found Love <-> Gotye/Kimbra 130.4 BPM splice, Teardrop -> accelerating Soulja Boy loop into All Of The Lights -> Always Forever x Freek-A-Leek.",
        "nodes": [
            "right_here_right_now", "sweet_dreams", "blue_monday", "around_the_world",
            "nine_to_five", "stronger", "doin_it_right", "bitter_sweet",
            "wonderwall", "two_weeks", "we_found_love", "gotye_splice",
            "teardrop", "all_of_the_lights", "always_forever_freek",
        ],
    },
    {
        "id": "party_sprint",
        "name": "High-Energy Party Sprint (8 songs)",
        "description": "Tight high-malleability club arc showcasing early-out Girls -> Be a Man pacing and locked BPM cuts through Baby encore.",
        "nodes": [
            "right_here_right_now", "sweet_dreams", "around_the_world",
            "girls", "be_a_man", "doin_it_right", "we_found_love", "baby_encore",
        ],
    },
]


def _encode_mp3(src_wav: Path, dst_mp3: Path, bitrate: str = "160k") -> None:
    dst_mp3.parent.mkdir(parents=True, exist_ok=True)
    if dst_mp3.is_file() and dst_mp3.stat().st_mtime >= src_wav.stat().st_mtime:
        return
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(src_wav), "-b:a", bitrate, str(dst_mp3)],
        check=True,
    )


def _encode_wav_array_mp3(audio: np.ndarray, dst_mp3: Path, bitrate: str = "128k", *, force: bool = False) -> None:
    dst_mp3.parent.mkdir(parents=True, exist_ok=True)
    if not force and dst_mp3.is_file() and dst_mp3.stat().st_size > 10_000:
        return
    with tempfile.TemporaryDirectory(prefix="cue-enc-") as td:
        wav_p = Path(td) / "stem.wav"
        oke_mix.write_wav_float32(wav_p, audio.astype(np.float32), RATE)
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(wav_p), "-b:a", bitrate, str(dst_mp3)],
            check=True,
        )


def _ensure_split_girls_and_be_a_man(bounces_dir: Path) -> None:
    """Slice the combined `girls_be_a_man` bounce cleanly at bar 118 (t = 221.18s) into
    two standalone bounced tracks under `bounces_dir`:
      - `girls/`    (bars 1..117, 0.00..221.18s: Beyoncé Run the World (Girls))
      - `be_a_man/` (bars 118..209 renumbered 1..91, 221.18..395.74s: 4-bar marching-snare
                     key-pivot intro b1..4 -> Donny Osmond 'Let's get down to business' b5+)
    Original `recording` timestamps are preserved so library lyrics & sections align exactly.
    """
    src = bounces_dir / "girls_be_a_man"
    girls_dir = bounces_dir / "girls"
    be_dir = bounces_dir / "be_a_man"
    if not (src / "full.wav").is_file() or not (src / "bounce.json").is_file():
        return
    if (girls_dir / "full.wav").is_file() and (be_dir / "full.wav").is_file() and (girls_dir / "bounce.json").is_file() and (be_dir / "bounce.json").is_file():
        return

    bj = json.loads((src / "bounce.json").read_text(encoding="utf-8"))
    bt = bj.get("barTimes") or []
    split_bt = next((b for b in bt if int(b["bar"]) == 118), None)
    if not split_bt:
        return
    split_sec = float(split_bt["wav"])
    split_idx = int(round(split_sec * RATE))
    girls_dir.mkdir(parents=True, exist_ok=True)
    be_dir.mkdir(parents=True, exist_ok=True)

    stem_names = ("full.wav", "backing.wav", "mic-A.wav", "mic-B.wav", "mic-C.wav", "mic-D.wav")
    for sname in stem_names:
        sp = src / sname
        if not sp.is_file():
            continue
        arr, sr = oke_mix.read_wav_stereo(sp)
        idx = min(len(arr), split_idx)
        oke_mix.write_wav_float32(girls_dir / sname, arr[:idx].astype(np.float32), sr)
        oke_mix.write_wav_float32(be_dir / sname, arr[idx:].astype(np.float32), sr)

    # Emit bounce.json for Girls (bars 1..117)
    g_bt = [b for b in bt if int(b["bar"]) <= 117]
    g_bj = dict(bj)
    g_bj["bars"] = [1, 117]
    g_bj["seconds"] = round(split_sec, 4)
    g_bj["recording"] = [float(bj["recording"][0]), round(float(split_bt["recording"]), 4)]
    g_bj["barTimes"] = g_bt
    g_bj["files"] = {k: str(girls_dir / Path(v).name) for k, v in (bj.get("files") or {}).items()}
    (girls_dir / "bounce.json").write_text(json.dumps(g_bj, indent=2), encoding="utf-8")

    # Emit bounce.json for Be a Man (bars 118..209 -> 1..91, wav shifted to 0.0, recording preserved!)
    b_bt = [
        {
            "bar": int(b["bar"]) - 117,
            "recording": float(b["recording"]),
            "wav": round(max(0.0, float(b["wav"]) - split_sec), 4),
        }
        for b in bt
        if int(b["bar"]) >= 118
    ]
    b_bj = dict(bj)
    b_bj["bars"] = [1, len(b_bt)]
    b_bj["seconds"] = round(max(0.0, float(bj["seconds"]) - split_sec), 4)
    b_bj["recording"] = [round(float(split_bt["recording"]), 4), float(bj["recording"][1])]
    b_bj["barTimes"] = b_bt
    b_bj["files"] = {k: str(be_dir / Path(v).name) for k, v in (bj.get("files") or {}).items()}
    (be_dir / "bounce.json").write_text(json.dumps(b_bj, indent=2), encoding="utf-8")
    print(f"Split girls_be_a_man -> girls ({len(g_bt)} bars, {g_bj['seconds']}s) + be_a_man ({len(b_bt)} bars, {b_bj['seconds']}s)", flush=True)


def _ensure_atc_extra_intro_bar(bounces_dir: Path) -> None:
    """Fill Around the World's dead-silent bar 1 (0.00..1.90s, -91 dB) with a clean copy of
    bar 2's Milkshake intro (1.90..3.81s) into `around_the_world_4b/` so singers get FOUR full
    measures (b1..4, 7.62s) to get ready before 'The kisses' kicks in at bar 5 — without shifting
    any downstream bar numbers!
    """
    src = bounces_dir / "around_the_world"
    dst = bounces_dir / "around_the_world_4b"
    if not (src / "full.wav").is_file() or not (src / "bounce.json").is_file():
        return
    if (dst / "full.wav").is_file() and (dst / "bounce.json").is_file():
        return

    bj = json.loads((src / "bounce.json").read_text(encoding="utf-8"))
    bt = bj.get("barTimes") or []
    if len(bt) < 4:
        return
    t1 = float(bt[0]["wav"])
    t2 = float(bt[1]["wav"])
    t3 = float(bt[2]["wav"])
    i1 = int(round(t1 * RATE))
    i2 = int(round(t2 * RATE))
    i3 = int(round(t3 * RATE))
    bar1_len = i2 - i1
    bar2_len = i3 - i2
    if bar1_len < int(0.8 * RATE) or bar2_len < int(0.8 * RATE):
        return

    dst.mkdir(parents=True, exist_ok=True)
    for stem_name in ("full.wav", "backing.wav", "mic-A.wav", "mic-B.wav", "mic-C.wav", "mic-D.wav"):
        sp = src / stem_name
        if not sp.is_file():
            continue
        arr, sr = oke_mix.read_wav_stereo(sp)
        out = arr.copy()
        bar2_seg = arr[i2:i3].copy()
        if len(bar2_seg) >= bar1_len:
            fill = bar2_seg[:bar1_len].copy()
        else:
            fill = np.zeros((bar1_len, 2), dtype=np.float32)
            fill[:len(bar2_seg)] = bar2_seg
        fi = min(len(fill), int(0.008 * RATE))
        fill[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)[:, None]
        xf = min(int(0.010 * RATE), len(fill), len(out) - i2)
        if xf > 4:
            u = np.linspace(0.0, 1.0, xf, dtype=np.float32)[:, None]
            out[i1:i2 - xf] = fill[:-xf]
            out[i2 - xf:i2] = fill[-xf:] * (1.0 - u) + out[i2:i2 + xf] * u
        else:
            out[i1:i2] = fill
        oke_mix.write_wav_float32(dst / stem_name, out.astype(np.float32), sr)
    (dst / "bounce.json").write_text(json.dumps(bj, indent=2), encoding="utf-8")
    print("Built around_the_world_4b/ with full 4-measure Milkshake intro (b1..4 -> vocals b5)", flush=True)


def _ensure_blue_monday_kylie_mashup(bounces_dir: Path) -> None:
    """Build `blue_monday_kylie/` appending Kylie Minogue's 'Can't Get You Out Of My Head'
    classic mashup section (32 exact 4/4 bars = b109..140) immediately after Blue Monday
    Verse 1 + 2-bar Technologic turnaround (b1..108):
      - b109..116 (8 bars):  Kylie 'La la la, la la la la la' (Kylie b16..23) over Blue Monday
                             pounding octave bass + 4/4 drums + Technologic (choir pad muted).
      - b117..128 (12 bars): Kylie 'I just can't get you out of my head ... Just to be there in
                             your arms' (Kylie b32..43) over Blue Monday groove + soft choir pad.
      - b129..140 (12 bars): Kylie 'Won't you stay...' (4b) -> 'Won't you stay...' (4b) ->
                             'Forever, and ever, and ever, and ever!' (4b) over Blue Monday
                             groove + full Emulator II Choir Pad!
    Both tracks are in D minor (0-semitone pitch shift; bar-locked Rubber Band 125.0 -> 130.435 BPM).
    """
    src = bounces_dir / "blue_monday"
    dst = bounces_dir / "blue_monday_kylie"
    kdir = oke_graph.DEFAULT_LIBRARY / "Songs/Kylie Minogue — Can't Get You Out of My Head"
    k_guide = kdir / "guide.wv"
    k_ana = kdir / "analysis.json"
    if not (src / "full.wav").is_file() or not (src / "bounce.json").is_file():
        return
    if not k_guide.is_file() or not k_ana.is_file():
        return
    if (dst / "full.wav").is_file() and (dst / "bounce.json").is_file():
        try:
            old_bj = json.loads((dst / "bounce.json").read_text(encoding="utf-8"))
            if old_bj.get("kylie_section") == [109, 140]:
                return
        except Exception:
            pass

    bj = json.loads((src / "bounce.json").read_text(encoding="utf-8"))
    bt = bj.get("barTimes") or []
    b109_entry = next((b for b in bt if int(b["bar"]) == 109), None)
    b60_entry = next((b for b in bt if int(b["bar"]) == 60), None)
    b64_entry = next((b for b in bt if int(b["bar"]) == 64), None)
    if not (b109_entry and b60_entry and b64_entry):
        return

    cut_sec = float(b109_entry["wav"])
    cut_idx = int(round(cut_sec * RATE))
    bar_sec = 240.0 / float(bj.get("bpm") or 130.43478)
    g0 = int(round(float(b60_entry["wav"]) * RATE))
    g1 = int(round(float(b64_entry["wav"]) * RATE))
    loop4_n = g1 - g0

    # Decode Kylie's clean isolated studio vocal stem (`guide.wv`) once
    ka = json.loads(k_ana.read_text(encoding="utf-8"))
    kbars = [float(x) for x in (ka.get("downbeats") or [])]
    if len(kbars) < 57:
        return
    with tempfile.TemporaryDirectory(prefix="bm-kylie-") as td:
        kw = Path(td) / "kylie_guide.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(k_guide), "-ar", str(RATE), "-ac", "2", str(kw)],
            check=True,
        )
        k_vox, _ = oke_mix.read_wav_stereo(kw)

    # High-pass Kylie vocal gently at 160 Hz + subtle pop presence + tight 1/8 stereo delay
    sos_hp = signal.butter(2, 160.0 / (0.5 * RATE), btype="highpass", output="sos")
    k_vox = signal.sosfilt(sos_hp, k_vox.astype(np.float64), axis=0).astype(np.float32)

    def warp_kylie_bars(start_b: int, count: int) -> np.ndarray:
        bounds = [kbars[start_b - 1 + i] for i in range(count + 1)]
        return oke_mix.warp_bar_sequence(k_vox, bounds, [bar_sec] * count, RATE)

    # 32 exact 4/4 bars: 8b La La La (b16..23) + 12b Can't Get You Out Of My Head (b32..43) + 12b Won't You Stay / Forever (b44..55)
    k_seg1 = warp_kylie_bars(16, 8)
    k_seg2 = warp_kylie_bars(32, 12)
    k_seg3 = warp_kylie_bars(44, 12)
    kylie_32 = np.vstack((k_seg1, k_seg2, k_seg3)).astype(np.float32)
    target_32_n = int(round(32.0 * bar_sec * RATE))
    if len(kylie_32) < target_32_n:
        kylie_32 = np.pad(kylie_32, ((0, target_32_n - len(kylie_32)), (0, 0)))
    else:
        kylie_32 = kylie_32[:target_32_n]

    # Normalize Kylie vocal to sit forward and crystal-clear over Blue Monday's bass+Technologic
    k_rms = float(np.sqrt(np.mean(kylie_32.mean(axis=1) ** 2)))
    if k_rms > 1e-4:
        kylie_32 = (kylie_32 * (0.145 / k_rms)).astype(np.float32)
    # Add light 1/8-note stereo ping-pong echo (classic Kylie sheen)
    d_8th = int(round(0.5 * (bar_sec / 4.0) * RATE))
    if len(kylie_32) > d_8th * 2:
        sos_lp = signal.butter(2, 3400.0 / (0.5 * RATE), btype="lowpass", output="sos")
        echo_src = signal.sosfilt(sos_lp, kylie_32.astype(np.float64), axis=0).astype(np.float32)
        k_wet = kylie_32.copy()
        k_wet[d_8th:, 0] += echo_src[:-d_8th, 1] * 0.22
        k_wet[d_8th * 2:, 1] += echo_src[:-d_8th * 2, 0] * 0.14
        kylie_32 = k_wet

    # Build 32-bar Blue Monday instrumental groove (8 cycles of 4-bar D-F-D-G groove b60..63)
    def tile_4b_to_32(arr_src: np.ndarray, gains_by_chunk: tuple[float, float, float]) -> np.ndarray:
        unit = arr_src[g0:g1].copy()
        # Micro de-click at 4-bar loop edges
        xf = min(int(0.008 * RATE), len(unit) // 8)
        if xf > 2:
            unit[:xf] *= np.linspace(0.0, 1.0, xf, dtype=np.float32)[:, None]
            unit[-xf:] *= np.linspace(1.0, 0.0, xf, dtype=np.float32)[:, None]
        # 8 bars (2x4), 12 bars (3x4), 12 bars (3x4)
        chunks = [
            np.tile(unit, (2, 1)) * gains_by_chunk[0],
            np.tile(unit, (3, 1)) * gains_by_chunk[1],
            np.tile(unit, (3, 1)) * gains_by_chunk[2],
        ]
        out_32 = np.vstack(chunks).astype(np.float32)
        if len(out_32) < target_32_n:
            out_32 = np.pad(out_32, ((0, target_32_n - len(out_32)), (0, 0)))
        return out_32[:target_32_n]

    back_raw, sr = oke_mix.read_wav_stereo(src / "backing.wav")
    micA_raw, _ = oke_mix.read_wav_stereo(src / "mic-A.wav")
    micB_raw, _ = oke_mix.read_wav_stereo(src / "mic-B.wav")
    micC_raw, _ = oke_mix.read_wav_stereo(src / "mic-C.wav")
    micD_raw, _ = oke_mix.read_wav_stereo(src / "mic-D.wav")

    back_32 = tile_4b_to_32(back_raw, (0.94, 0.92, 0.95))
    micB_32 = tile_4b_to_32(micB_raw, (0.96, 0.92, 0.95))
    # Choir pad (C+D): muted during 'La la la' (b109..116), soft under verse (b117..128), full swell on 'Won't you stay / Forever' (b129..140)!
    micC_32 = tile_4b_to_32(micC_raw, (0.0, 0.42, 0.95))
    micD_32 = tile_4b_to_32(micD_raw, (0.0, 0.42, 0.95))

    def stitch_head_tail(head_arr: np.ndarray, tail_arr: np.ndarray) -> np.ndarray:
        h = head_arr[:min(len(head_arr), cut_idx)].copy()
        xf = min(int(0.012 * RATE), len(h), len(tail_arr))
        if xf > 4:
            u = np.linspace(0.0, 1.0, xf, dtype=np.float32)[:, None]
            mid = h[-xf:] * np.cos(u * 0.5 * math.pi) + tail_arr[:xf] * np.sin(u * 0.5 * math.pi)
            return np.vstack((h[:-xf], mid, tail_arr[xf:])).astype(np.float32)
        return np.vstack((h, tail_arr)).astype(np.float32)

    out_back = stitch_head_tail(back_raw, back_32)
    out_A = stitch_head_tail(micA_raw, kylie_32)
    out_B = stitch_head_tail(micB_raw, micB_32)
    out_C = stitch_head_tail(micC_raw, micC_32)
    out_D = stitch_head_tail(micD_raw, micD_32)
    n_all = min(len(out_back), len(out_A), len(out_B), len(out_C), len(out_D))
    out_full = oke_mix.soft_limit(
        (out_back[:n_all] + out_A[:n_all] + out_B[:n_all] + out_C[:n_all] + out_D[:n_all]).astype(np.float32),
        -1.0,
    )

    dst.mkdir(parents=True, exist_ok=True)
    for fname, arr in (
        ("full.wav", out_full),
        ("backing.wav", out_back[:n_all]),
        ("mic-A.wav", out_A[:n_all]),
        ("mic-B.wav", out_B[:n_all]),
        ("mic-C.wav", out_C[:n_all]),
        ("mic-D.wav", out_D[:n_all]),
    ):
        oke_mix.write_wav_float32(dst / fname, arr, sr)

    # Build updated barTimes: original bars 1..108 + 32 exact Kylie bars (109..140)
    new_bt = [b for b in bt if int(b["bar"]) <= 108]
    last_rec = float(b109_entry["recording"])
    for k in range(32):
        new_bt.append({
            "bar": 109 + k,
            "recording": round(last_rec + k * bar_sec, 4),
            "wav": round(cut_sec + k * bar_sec, 4),
        })
    new_bj = dict(bj)
    new_bj["bars"] = [1, 140]
    new_bj["seconds"] = round(n_all / RATE, 4)
    new_bj["barTimes"] = new_bt
    new_bj["kylie_section"] = [109, 140]
    new_bj["files"] = {k: str(dst / Path(v).name) for k, v in (bj.get("files") or {}).items()}
    (dst / "bounce.json").write_text(json.dumps(new_bj, indent=2), encoding="utf-8")
    print(f"Built blue_monday_kylie/ (b1..108 Blue Monday + b109..140 Kylie Classic Mashup, {new_bj['seconds']:.1f}s)", flush=True)


def _read_stereo_stems(bounce_dir: Path, node_id: str = "", oke_text: str = "") -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Return (full, backing, lead, chants) as float32 stereo arrays at 48 kHz.

    - Routes dry non-autotuned `sings` mics (e.g. Nicki/2 Chainz `mic-D` on Doin' It Right)
      into `lead` instead of `chants` so verse pickups like 'Man, I'm' can be cleanly erased
      while the vocoded chant (`mic-B` + `mic-C`) continues uninterrupted!
    - For tracks in `cue_points.LYRIC_GATE_LEAD_TRACKS` (e.g. Blue Monday), gates `lead`
      to ONLY actual sung lyric phrases so non-lyric Demucs choir bleed is completely removed.
    """
    if not oke_text and node_id in TRACK_FILES:
        oke_p = _REPO / "examples/continuous-mix" / TRACK_FILES[node_id]
        if oke_p.is_file():
            oke_text = oke_p.read_text(encoding="utf-8")
    dry_lead_mics = cue_points.parse_dry_lead_mics(oke_text) if oke_text else set()

    full, _ = oke_mix.read_wav_stereo(bounce_dir / "full.wav")
    backing_raw, _ = oke_mix.read_wav_stereo(bounce_dir / "backing.wav")
    backing = backing_raw.copy()
    lead = np.zeros_like(full)
    if (bounce_dir / "mic-A.wav").is_file():
        lead_raw, _ = oke_mix.read_wav_stereo(bounce_dir / "mic-A.wav")
        lead = lead_raw.copy()
    chants = np.zeros_like(full)

    # Blue Monday intro (bars 1..72, before "How does it feel" enters at bar 73):
    # Mute all backing synths/pads/choir — keep ONLY pure `drums.wv` beat + `mic-B` Technologic arp!
    bm_intro_cut_idx = 0
    if node_id == "blue_monday" and (bounce_dir / "bounce.json").is_file():
        bj_bm = json.loads((bounce_dir / "bounce.json").read_text(encoding="utf-8"))
        bt_bm = bj_bm.get("barTimes") or []
        b73 = next((b for b in bt_bm if int(b["bar"]) == 73), None)
        if b73:
            bm_intro_cut_idx = min(len(backing), int(round(float(b73["wav"]) * RATE)))
            drums_cache = bounce_dir / "intro_drums.wav"
            if not drums_cache.is_file():
                try:
                    import library_songs
                    folder = library_songs.SongFolders(oke_graph.DEFAULT_LIBRARY).folder(str(bj_bm.get("song", "")))
                    drums_wv = folder / "drums.wv"
                    if drums_wv.is_file():
                        with tempfile.TemporaryDirectory(prefix="bm-drums-") as td:
                            dwav = Path(td) / "drums.wav"
                            subprocess.run(
                                ["ffmpeg", "-y", "-v", "error", "-i", str(drums_wv), "-ar", str(RATE), "-ac", "2", str(dwav)],
                                check=True,
                            )
                            d_arr, _ = oke_mix.read_wav_stereo(dwav)
                            intro_bt = [b for b in bt_bm if int(b["bar"]) <= 73]
                            rec_starts = [float(b["recording"]) for b in intro_bt]
                            wav_durs = [
                                max(0.2, float(intro_bt[k + 1]["wav"]) - float(intro_bt[k]["wav"]))
                                for k in range(len(intro_bt) - 1)
                            ]
                            warped = oke_mix.warp_bar_sequence(d_arr * 0.68, rec_starts, wav_durs, RATE)
                            pad0 = int(round(float(intro_bt[0]["wav"]) * RATE))
                            out_d = np.zeros((bm_intro_cut_idx, 2), dtype=np.float32)
                            take = min(len(warped), max(0, bm_intro_cut_idx - pad0))
                            if take > 0:
                                out_d[pad0:pad0 + take] = warped[:take]
                            oke_mix.write_wav_float32(drums_cache, out_d, RATE)
                except Exception as exc:
                    print(f"  [warn] blue_monday intro_drums build failed: {exc}", flush=True)
            if drums_cache.is_file():
                d_intro, _ = oke_mix.read_wav_stereo(drums_cache)
                n_d = min(len(d_intro), bm_intro_cut_idx, len(backing))
                xf = min(int(0.025 * RATE), n_d, len(backing) - n_d)
                backing[:n_d] = d_intro[:n_d]
                if xf > 4:
                    u = np.linspace(0.0, 1.0, xf, dtype=np.float32)[:, None]
                    backing[n_d - xf:n_d] = d_intro[n_d - xf:n_d] * (1.0 - u) + backing_raw[n_d - xf:n_d] * u

    for m_lbl in ("B", "C", "D"):
        p = bounce_dir / f"mic-{m_lbl}.wav"
        if p.is_file():
            arr_raw, _ = oke_mix.read_wav_stereo(p)
            arr = arr_raw.copy()
            # Mute C+D choir synth pad during Blue Monday's drums+arp-only intro (bars 1..72)
            if bm_intro_cut_idx > 0 and m_lbl in ("C", "D"):
                cut_n = min(len(arr), bm_intro_cut_idx)
                arr[:cut_n] = 0.0
                fi = min(int(0.025 * RATE), max(0, len(arr) - cut_n))
                if fi > 4:
                    arr[cut_n:cut_n + fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)[:, None]
            n = min(len(full), len(arr))
            if m_lbl in dry_lead_mics:
                lead[:n] += arr[:n]
            else:
                chants[:n] += arr[:n]

    if node_id in cue_points.LYRIC_GATE_LEAD_TRACKS and (bounce_dir / "bounce.json").is_file():
        bj = json.loads((bounce_dir / "bounce.json").read_text(encoding="utf-8"))
        rec_id = str(bj.get("song", ""))
        bpm = float(bj.get("bpm") or 120.0)
        total_rec = float((bj.get("recording") or [0.0, bj.get("seconds") or 0.0])[-1])
        rows_sec, _, _ = cue_points._load_library_lyrics_and_sections(rec_id, bpm, total_rec)
        if rows_sec:
            gated = cue_points.lyric_gate_audio(lead, RATE, bj.get("barTimes") or [], rows_sec)
            k_sec = bj.get("kylie_section")
            if isinstance(k_sec, list) and len(k_sec) == 2:
                # Preserve Kylie's clean isolated studio vocal stem on bars 109..140!
                b_k0 = next((b for b in (bj.get("barTimes") or []) if int(b["bar"]) == int(k_sec[0])), None)
                if b_k0 is not None:
                    k_idx = max(0, min(len(lead), int(round(float(b_k0["wav"]) * RATE))))
                    gated[k_idx:] = lead[k_idx:]
            lead = gated
            n = min(len(backing), len(lead), len(chants))
            full = oke_mix.soft_limit((backing[:n] + lead[:n] + chants[:n]).astype(np.float32), -1.0)
    return full, backing, lead, chants


def _synthesize_vocal_hold(
    lead: np.ndarray,
    search_t0: float,
    search_t1: float,
    dur_sec: float = 3.8,
) -> tuple[np.ndarray, float]:
    """Synthesize a smooth, phase-locked sustained vocal vowel hold (e.g. Donny Osmond's
    'MOOOOOON' held across silence into Daft Punk's chant) using autocorrelation pitch-period
    alignment + Hann overlap-add + lush hall reverb tail.

    Returns (stereo_hold_audio, splice_sec) where `splice_sec` is the exact timestamp in `lead`
    where the held vowel takes over seamlessly from the real sung word.
    """
    n_tot = len(lead)
    i0 = max(0, min(n_tot - 1, int(round(search_t0 * RATE))))
    i1 = max(i0 + 1, min(n_tot, int(round(search_t1 * RATE))))
    seg = lead[i0:i1]
    if len(seg) < int(0.35 * RATE):
        return np.zeros((int(round(dur_sec * RATE)), 2), dtype=np.float32), search_t1

    mono = seg.mean(axis=1).astype(np.float64)
    # Find the loudest steady 0.55s vowel core inside [search_t0 .. search_t1]
    win_n = int(0.55 * RATE)
    step_n = int(0.05 * RATE)
    best_pos = max(0, len(mono) - win_n)
    best_rms = -1e9
    for pos in range(0, max(1, len(mono) - win_n), step_n):
        chunk = mono[pos:pos + win_n]
        r = float(np.sqrt(np.mean(chunk * chunk)))
        # Prefer later sustain inside the held note (right before release!)
        score = r * (0.85 + 0.30 * (pos / max(1, len(mono) - win_n)))
        if score > best_rms:
            best_rms = score
            best_pos = pos

    core = seg[best_pos:best_pos + win_n].astype(np.float64)
    core_m = core.mean(axis=1)
    # Estimate fundamental pitch period via autocorrelation (140..600 Hz)
    c0 = core_m[:min(len(core_m), int(0.12 * RATE))]
    c0 = c0 - np.mean(c0)
    ac = np.correlate(c0, c0, mode="full")[len(c0) - 1:]
    lo_lag, hi_lag = int(RATE / 600), min(len(ac) - 1, int(RATE / 140))
    lag = lo_lag + int(np.argmax(ac[lo_lag:hi_lag])) if hi_lag > lo_lag else 120

    # Build a phase-aligned grain (integer multiple of pitch period ~0.34s) and overlap-add with 50% Hann!
    n_periods = max(12, int(round(0.34 * RATE / max(1, lag))))
    grain_n = min(len(core) - 4, n_periods * lag)
    if grain_n < 256:
        grain_n = min(len(core), int(0.25 * RATE))
    hop = max(64, (grain_n // 2 // max(1, lag)) * lag)
    grain_n = hop * 2
    grain = core[:grain_n].copy()
    hann = np.hanning(grain_n)[:, None]
    out_n = int(round(dur_sec * RATE))
    out = np.zeros((out_n + grain_n, 2), dtype=np.float64)
    wsum = np.zeros((out_n + grain_n, 1), dtype=np.float64)
    pos = 0
    # Slight alternating stereo shimmer so the artificial hold feels alive and heroic
    idx_g = 0
    while pos < out_n:
        g_cur = grain
        if idx_g % 2 == 1 and len(core) >= grain_n + lag * 4:
            # Tiny 4-period offset on alternating grains prevents static comb ringing
            off = min(len(core) - grain_n, lag * 4)
            g_cur = core[off:off + grain_n]
        out[pos:pos + grain_n] += g_cur * hann
        wsum[pos:pos + grain_n] += hann
        pos += hop
        idx_g += 1
    held = (out[:out_n] / np.maximum(wsum[:out_n], 1e-4)).astype(np.float32)

    # Add subtle stereo hall width (9 ms R delay + warm reverb wash)
    sh = int(0.009 * RATE)
    held_wide = held.copy()
    if len(held) > sh:
        held_wide[sh:, 1] = 0.72 * held[sh:, 1] + 0.36 * held[:-sh, 0]
    verb = _warm_tail(held_wide[:min(len(held_wide), int(0.8 * RATE))], len(held_wide), cutoff_hz=3200.0)
    held_wide = (held_wide + verb * 0.28).astype(np.float32)

    # Shape envelope: crisp 60ms seamless splice-in, hold steady at 100% for first 62% of duration,
    # then smooth cosine melt-out over the last 38% (into Song B's opening chant!)
    fi = min(len(held_wide), int(0.06 * RATE))
    held_wide[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)[:, None]
    hold_n = int(len(held_wide) * 0.62)
    fo_n = len(held_wide) - hold_n
    if fo_n > 16:
        u = np.linspace(0.0, 1.0, fo_n, dtype=np.float32)
        held_wide[hold_n:] *= (0.5 * (1.0 + np.cos(u * math.pi)))[:, None]

    splice_sec = search_t0 + (best_pos + int(0.25 * RATE)) / RATE
    return held_wide, splice_sec


SFX_DIR = Path("/mnt/storage/holmes-tmp/cue-playground-sfx")


def _extract_isolated_drum_bar(rec_id: str, rec_start: float, rec_end: float) -> np.ndarray | None:
    """Fast-extract an isolated 1-bar stereo 48 kHz drum loop from the library song's `drums.wv`."""
    if not rec_id or rec_end <= rec_start + 0.3:
        return None
    try:
        import library_songs
        folder = library_songs.SongFolders(oke_graph.DEFAULT_LIBRARY).folder(rec_id)
        drums_wv = folder / "drums.wv"
        if not drums_wv.is_file():
            return None
        dur = min(5.0, rec_end - rec_start)
        with tempfile.TemporaryDirectory(prefix="beat-bar-") as td:
            out_w = Path(td) / "bar.wav"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error",
                    "-ss", f"{max(0.0, rec_start):.4f}",
                    "-t", f"{dur:.4f}",
                    "-i", str(drums_wv),
                    "-ar", str(RATE), "-ac", "2", str(out_w),
                ],
                check=True,
            )
            arr, _ = oke_mix.read_wav_stereo(out_w)
            if len(arr) > int(0.3 * RATE) and cue_points._rms_db(arr.mean(axis=1)) > -38.0:
                return arr.astype(np.float32)
    except Exception:
        pass
    return None


def _extract_chant_source_drum_bar(oke_text: str) -> np.ndarray | None:
    """Extract a clean 1-bar isolated drum loop from the chant source song declared in `oke_text`
    (e.g. `in playlist-nicki-minaj-feat-2-chainz-beez-in-the-trap--eeb80d617765e5` on Bitter Sweet!).
    """
    if not oke_text:
        return None
    stripped = re.sub(r"//.*", "", oke_text)
    stripped = re.sub(r'"[^"]*"', '""', stripped)
    m = re.search(r"\bin\s+([a-zA-Z0-9_]+-[a-zA-Z0-9._-]+)", stripped)
    if not m:
        return None
    slug = m.group(1)
    try:
        import library_songs
        sf = library_songs.SongFolders(oke_graph.DEFAULT_LIBRARY)
        folder = sf.folder(slug)
        drums_wv = folder / "drums.wv"
        timing_p = folder / "timing.json"
        if not drums_wv.is_file() or not timing_p.is_file():
            return None
        tj = json.loads(timing_p.read_text(encoding="utf-8"))
        bars = tj.get("bars") or tj.get("downbeats") or []
        # Pick a strong bar after the intro (bar 8..16) where the beat is fully dropped in
        for idx in (8, 9, 10, 12, 4, 2, 0):
            if idx + 1 < len(bars):
                b0, b1 = float(bars[idx]), float(bars[idx + 1])
                arr = _extract_isolated_drum_bar(slug, b0, b1)
                if arr is not None and cue_points._rms_db(arr.mean(axis=1)) > -26.0:
                    return arr
    except Exception:
        pass
    return None


def _synthesize_dry_doin_it_right_callin(bpm: float = 89.038) -> np.ndarray | None:
    """Synthesize a 100% DRY, UNTUNED 2-bar alternating human vocal chant of 'Doin' It Right'
    (ZERO vocoder, ZERO autotune!) so singers get 4 full measures of dry chant over Stronger's
    final 4 bars before the tuned Daft Punk vocoder switches ON at Beat 1 of Doin' It Right!
      Bar 1, Beats 1..2   (Singer 1, Left -42%):  'Doin' it right'
      Bar 1, Beats 2.5..4 (Singer 2, Right +42%): 'Everybody will be dancing and we'll'
      Bar 2, Beats 1..2   (Singer 1, Left -42%):  'Feeling it right'
      Bar 2, Beats 2.5..4 (Singer 2, Right +42%): 'Everybody will be dancing and be'
    """
    bar_sec = 240.0 / max(40.0, bpm)
    beat_sec = bar_sec / 4.0
    total_n = int(round(2.0 * bar_sec * RATE))
    kdir = Path("/mnt/storage/holmes-karaoke/private/linux-four/kokoro-v1")
    lines = [
        (0.0, 1.55 * beat_sec, ("Doing", "it", "right"), "am_echo.bin", -0.42),
        (1.60 * beat_sec, 2.35 * beat_sec, ("Everybody", "will", "be", "dancing", "and", "we'll"), "am_michael.bin", +0.42),
        (bar_sec + 0.0, 1.55 * beat_sec, ("Feeling", "it", "right"), "am_echo.bin", -0.42),
        (bar_sec + 1.60 * beat_sec, 2.35 * beat_sec, ("Everybody", "will", "be", "dancing", "and", "be"), "am_michael.bin", +0.42),
    ]
    try:
        import onnxruntime as ort
        import neural_voice
        nv = neural_voice.NeuralVoice(kdir, ort)
        styles_cache: dict[str, np.ndarray] = {}
        buf = np.zeros((total_n, 2), dtype=np.float32)
        sos_hp = signal.butter(2, 140.0 / (0.5 * RATE), btype="highpass", output="sos")
        for start_s, max_dur_s, words, style_file, pan in lines:
            sf_p = kdir / style_file
            if style_file not in styles_cache:
                styles_cache[style_file] = np.fromfile(sf_p, "<f4").reshape(510, 1, 256) if sf_p.is_file() else nv.styles
            nv.styles = styles_cache[style_file]
            nv._words.cache_clear()
            chunks = nv.words(words)
            mono = np.concatenate([c.astype(np.float32) / 32768.0 for c in chunks if c is not None and len(c) > 0])
            if len(mono) == 0:
                continue
            act = np.flatnonzero(np.abs(mono) > 0.012)
            if len(act):
                mono = mono[max(0, act[0] - 120):min(len(mono), act[-1] + 240)]
            if len(mono) / RATE > max_dur_s:
                st = np.column_stack((mono, mono)).astype(np.float32)
                st = oke_mix.time_stretch_rubberband(st, int(round(max_dur_s * RATE)), RATE)
                mono = st.mean(axis=1)
            mono = signal.sosfilt(sos_hp, mono.astype(np.float64)).astype(np.float32)
            rms = float(np.sqrt(np.mean(mono * mono)))
            if rms > 1e-4:
                mono = mono * (0.19 / rms)
            fi, fo = min(len(mono), int(0.010 * RATE)), min(len(mono), int(0.020 * RATE))
            if fi > 2:
                mono[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)
            if fo > 2:
                mono[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)
            ang = (pan + 1.0) * 0.25 * math.pi
            gl, gr = math.cos(ang), math.sin(ang)
            s0 = int(round(start_s * RATE))
            take = min(total_n - s0, len(mono))
            if take > 0:
                buf[s0:s0 + take, 0] += mono[:take] * gl
                buf[s0:s0 + take, 1] += mono[:take] * gr
        return oke_mix.soft_limit(buf, -0.8)
    except Exception as exc:
        print(f"  [warn] dry doin_it_right callin failed: {exc}", flush=True)
        return None


def _extract_unvocoded_callin_chant(
    node_id: str,
    oke_text: str,
    track: cue_points.TrackAnalysis,
) -> tuple[np.ndarray | None, float]:
    """Extract a CLEAN / DRY / UNVOCODED 2-4 bar vocal chant loop for `next_chant_call_in`
    so pulling Song B's chant into Song A NEVER clashes with Song A's key!
    Returns `(stereo_48k_float32, native_bpm)`.
    """
    if node_id == "doin_it_right":
        dry_dir = _synthesize_dry_doin_it_right_callin(bpm=89.038)
        if dry_dir is not None:
            return dry_dir, 89.038
    songs_root = oke_graph.DEFAULT_LIBRARY / "Songs"
    # Curated dry unvocoded source clips (exact bar-locked dry vocals — zero Song-B vocoder pitch!)
    dry_specs: dict[str, tuple[Path, float, float, float]] = {
        "always_forever_freek": (
            songs_root / "Donna Lewis vs. Petey Pablo — I Love You Always Forever x Freek-A-Leek/parts/booty.wv",
            39.323, 48.55, 103.76,
        ),
        "be_a_man": (
            songs_root / "Major Lazer — Pon de Floor/guide.wv",
            90.58, 98.14, 125.0,
        ),
        "girls": (
            songs_root / "Major Lazer — Pon de Floor/guide.wv",
            90.58, 98.14, 125.0,
        ),
        "bitter_sweet": (
            songs_root / "Nicki Minaj feat. 2 Chainz — Beez In The Trap/guide.wv",
            19.03, 25.43, 75.0,
        ),
        "doin_it_right": (
            songs_root / "Nicki Minaj feat. 2 Chainz — Beez In The Trap/guide.wv",
            19.03, 25.43, 75.0,
        ),
        "two_weeks": (
            songs_root / "FKA twigs — Two Weeks/parts/lead-a.wv",
            52.49, 61.08, 111.11,
        ),
        "stronger": (
            songs_root / "Kanye West — Stronger · Daft Punk/guide.wav",
            0.12, 4.74, 103.90,
        ),
        "teardrop": (
            songs_root / "Soulja Boy Tell'em — Crank That (Soulja Boy)/guide.wav",
            14.5716, 21.4290, 140.0,
        ),
        "all_of_the_lights": (
            songs_root / "Soulja Boy Tell'em — Crank That (Soulja Boy)/guide.wav",
            14.5716, 21.4290, 140.0,
        ),
    }
    spec = dry_specs.get(node_id)
    if spec is not None and spec[0].is_file():
        src_p, t0, t1, native_bpm = spec
        try:
            with tempfile.TemporaryDirectory(prefix="callin-") as td:
                out_w = Path(td) / "dry.wav"
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-v", "error",
                        "-ss", f"{t0:.4f}", "-t", f"{max(0.5, t1 - t0):.4f}",
                        "-i", str(src_p),
                        "-ar", str(RATE), "-ac", "2", str(out_w),
                    ],
                    check=True,
                )
                arr, _ = oke_mix.read_wav_stereo(out_w)
                if len(arr) > RATE and cue_points._rms_db(arr.mean(axis=1)) > -38.0:
                    # Clean high-pass at 200 Hz + light stereo spread so dry speech/rap sits crisp over Song A!
                    sos_hp = signal.butter(2, min(0.42, 200.0 / (0.5 * RATE)), btype="highpass", output="sos")
                    hp = signal.sosfilt(sos_hp, arr.astype(np.float64), axis=0).astype(np.float32)
                    rms = float(np.sqrt(np.mean(np.square(hp.mean(axis=1).astype(np.float64)))))
                    if rms > 1e-4:
                        hp = oke_mix.soft_limit((hp * (0.16 / rms)).astype(np.float32), -0.8)
                    return hp, native_bpm
        except Exception:
            pass
    return None, float(track.bpm or 120.0)


def _build_sfx_waveforms() -> tuple[np.ndarray | None, np.ndarray | None, float]:
    """Build trimmed, punchy stereo 48 kHz waveforms for:
      - `pulsed_airhorn`: 3 aggressive rapid stabs leading right into a huge beat-1 blast
        (`BWA! BWA! BWA! BWAAAAA!!`), with beat-1 blast aligned at `horn_hit_sec = 0.52s`.
      - `dj_bomb`: Funkmaster Flex bomb explosion trimmed directly to sample-0 impact.
    """
    horn_out: np.ndarray | None = None
    bomb_out: np.ndarray | None = None
    horn_hit_sec = 0.52

    hp = SFX_DIR / "airhorn1.wav"
    if hp.is_file():
        raw, _ = oke_mix.read_wav_stereo(hp)
        m = raw.mean(axis=1)
        idx0 = int(np.argmax(np.abs(m) > 0.04))
        src = raw[idx0:min(len(raw), idx0 + int(2.4 * RATE))].astype(np.float32)
        pk = float(np.max(np.abs(src))) or 1.0
        src = src / pk * 0.90

        def stab(dur_s: float, amp: float = 0.92) -> np.ndarray:
            n = min(len(src), int(round(dur_s * RATE)))
            seg = src[:n].copy() * amp
            fo = min(n, int(0.018 * RATE))
            if fo > 4:
                seg[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)[:, None]
            return seg

        total_n = int(round((horn_hit_sec + 1.95) * RATE))
        buf = np.zeros((total_n, 2), dtype=np.float32)
        # 3 aggressive rapid stabs leading right into beat-1 giant blast!
        for t_off, dur_s, amp in ((0.00, 0.145, 0.88), (0.17, 0.145, 0.94), (0.34, 0.155, 1.00)):
            s = stab(dur_s, amp)
            p0 = int(round(t_off * RATE))
            buf[p0:p0 + len(s)] += s
        # Beat-1 main sustained blast (starts cleanly at horn_hit_sec = 0.52s)
        main_s = stab(1.85, 1.00)
        fo_m = min(len(main_s), int(0.55 * RATE))
        if fo_m > 8:
            u = np.linspace(0.0, 1.0, fo_m, dtype=np.float32)
            main_s[-fo_m:] *= (0.5 * (1.0 + np.cos(u * math.pi)))[:, None]
        p_hit = int(round(horn_hit_sec * RATE))
        take = min(len(main_s), len(buf) - p_hit)
        buf[p_hit:p_hit + take] += main_s[:take]
        horn_out = oke_mix.soft_limit(buf, -0.8)

    bp = SFX_DIR / "bomb1.wav"
    if bp.is_file():
        raw, _ = oke_mix.read_wav_stereo(bp)
        m = raw.mean(axis=1)
        idx0 = int(np.argmax(np.abs(m) > 0.04))
        seg = raw[idx0:min(len(raw), idx0 + int(3.4 * RATE))].astype(np.float32)
        pk = float(np.max(np.abs(seg))) or 1.0
        seg = seg / pk * 0.92
        fo = min(len(seg), int(0.95 * RATE))
        if fo > 8:
            u = np.linspace(0.0, 1.0, fo, dtype=np.float32)
            seg[-fo:] *= (0.5 * (1.0 + np.cos(u * math.pi)))[:, None]
        bomb_out = oke_mix.soft_limit(seg, -0.8)

    return horn_out, bomb_out, horn_hit_sec


def _warm_tail(audio: np.ndarray, tail_samples: int, cutoff_hz: float = 2600.0) -> np.ndarray:
    """Create a warm low-passed decaying echo tail for chant_carry and space_cut."""
    if tail_samples <= 0 or len(audio) < 64:
        return np.zeros((max(0, tail_samples), 2), dtype=np.float32)
    grab = min(len(audio), max(int(0.4 * RATE), tail_samples))
    snippet = audio[-grab:].copy()
    sos = signal.butter(2, min(0.42, cutoff_hz / (0.5 * RATE)), btype="lowpass", output="sos")
    warm = signal.sosfilt(sos, snippet.astype(np.float64), axis=0).astype(np.float32)
    out = np.zeros((tail_samples, 2), dtype=np.float32)
    taps = [(0, 0.62), (int(0.16 * RATE), 0.34), (int(0.32 * RATE), 0.18)]
    for delay, g in taps:
        if delay >= tail_samples:
            continue
        take = min(len(warm), tail_samples - delay)
        out[delay:delay + take] += warm[-take:] * g
    env = np.exp(-np.linspace(0.0, 4.8, tail_samples, dtype=np.float32))[:, None]
    return (out * env).astype(np.float32)


def _build_aotl_ramp_shout_bridge(
    bounce_b: Path,
    start_bpm: float = 76.923,
) -> tuple[np.ndarray, float]:
    """Build the Teardrop -> All Of The Lights Soulja Boy speedup intro loop + muted shout drop:

    1. Takes All Of The Lights' 4-riff-bar HornRobot + horn-ducked backing loop (bars 2..3 in
       71-BPM notation, `0.865..7.625s` = `Yuuu crank dat Soulja Boy` x3 + `now watch me yuuu`).
    2. Loops it over 4 full 4/4 measures (8 horn-riff bars = 16 half-time beats), starting slow
       at Teardrop's exact tempo (`76.92 BPM`) and geometrically accelerating pitch-preservingly
       via Rubber Band up to All Of The Lights' full horn-riff speed (`142.0 BPM`), with a warm
       low-pass bloom opening as the energy climbs.
    3. Cuts the chant and backing completely silent for `0.865s` (2 beats at 142 BPM) while
       ONLY the opening `"ALL OF THE LIGHTS!"` singer (`mic-D` `0.00..0.865s`) blasts through
       with a punchy, loud, real arena-mic presence/saturation/room effect — landing directly on
       Bar 2 (`0.8646s`) where All Of The Lights continues at full speed!

    Returns `(stereo_float32_48k, shout_start_sec)`.
    """
    full_b, _ = oke_mix.read_wav_stereo(bounce_b / "full.wav")
    back_b, _ = oke_mix.read_wav_stereo(bounce_b / "backing.wav")
    mic_b, _ = oke_mix.read_wav_stereo(bounce_b / "mic-B.wav")
    mic_d, _ = oke_mix.read_wav_stereo(bounce_b / "mic-D.wav")
    gain_b = oke_mix.compute_level_gain(full_b)

    bj = json.loads((bounce_b / "bounce.json").read_text(encoding="utf-8"))
    bt = bj.get("barTimes") or []
    t0 = float(next((b["wav"] for b in bt if int(b["bar"]) == 2), 0.8646))
    t2 = float(next((b["wav"] for b in bt if int(b["bar"]) == 3), t0 + 3.3803))
    t4 = float(next((b["wav"] for b in bt if int(b["bar"]) == 4), t0 + 6.7606))
    t1 = 0.5 * (t0 + t2)
    t3 = 0.5 * (t2 + t4)
    riff_bounds = [t0, t1, t2, t3, t4]
    riff_bar_dur = max(0.5, (t4 - t0) / 4.0)
    end_bpm = 240.0 / riff_bar_dur  # ~142.0 BPM

    n_min = min(len(back_b), len(mic_b))
    riff_src = ((mic_b[:n_min] * 1.18 + back_b[:n_min] * 0.82) * gain_b).astype(np.float32)

    # 16 horn-riff bars (= 4 complete cycles of the 4-bar 'Yuuu crank dat Soulja Boy x3 + now watch me yuuu'
    # riff, 8 half-time measures) so the slow intro holds hypnotically at Teardrop's 76.9 BPM before
    # gradually accelerating smoothly all the way to All Of The Lights' full 142.0 BPM (~35s)!
    n_riff_bars = 16
    # Gentle S-curve acceleration: stays unhurriedly slow through Cycle 1, builds steadily through
    # Cycles 2 & 3, and locks crisply into 142.0 BPM through Cycle 4.
    bpms = []
    for k in range(n_riff_bars):
        u_k = k / float(n_riff_bars - 1)
        ease = 0.5 * (1.0 - math.cos(u_k * math.pi))
        bpms.append(start_bpm * ((end_bpm / start_bpm) ** ease))
    durs = [240.0 / max(40.0, b) for b in bpms]

    passes = [
        oke_mix.warp_bar_sequence(riff_src, riff_bounds, durs[p_idx * 4:(p_idx + 1) * 4], RATE)
        for p_idx in range(4)
    ]

    # Smooth micro-overlap join across all 4 passes
    seam = int(0.012 * RATE)
    ramp_audio = passes[0].astype(np.float32)
    for nxt_p in passes[1:]:
        s_len = min(seam, len(ramp_audio), len(nxt_p))
        if s_len > 4:
            u = np.linspace(0.0, 1.0, s_len, dtype=np.float32)[:, None]
            mid = ramp_audio[-s_len:] * np.cos(u * 0.5 * math.pi) + nxt_p[:s_len] * np.sin(u * 0.5 * math.pi)
            ramp_audio = np.vstack((ramp_audio[:-s_len], mid, nxt_p[s_len:])).astype(np.float32)
        else:
            ramp_audio = np.vstack((ramp_audio, nxt_p)).astype(np.float32)

    # Gentle warm-to-bright opening across the first half + level contour into All Of The Lights
    n_r = len(ramp_audio)
    sos_warm = signal.butter(2, min(0.45, 4200.0 / (0.5 * RATE)), btype="lowpass", output="sos")
    warm_copy = signal.sosfilt(sos_warm, ramp_audio.astype(np.float64), axis=0).astype(np.float32)
    u_r = np.linspace(0.0, 1.0, n_r, dtype=np.float32)
    bright_mix = np.clip(u_r / 0.55, 0.0, 1.0)[:, None]
    level_env = (1.30 - 0.30 * (0.5 * (1.0 - np.cos(u_r * math.pi))))[:, None]
    ramp_audio = ((warm_copy * (1.0 - bright_mix) + ramp_audio * bright_mix) * level_env).astype(np.float32)

    # Crisp 16 ms gate mute at the exact end of riff bar 16 + brief 240 ms dead-silent breath
    # so the Soulja Boy chant drops completely out right before the real/loud "ALL OF THE LIGHTS!" shout!
    mute_fo = min(n_r, int(0.016 * RATE))
    if mute_fo > 4:
        ramp_audio[-mute_fo:] *= np.linspace(1.0, 0.0, mute_fo, dtype=np.float32)[:, None]
    ramp_fi = min(n_r, int(0.014 * RATE))
    if ramp_fi > 4:
        ramp_audio[:ramp_fi] *= np.linspace(0.0, 1.0, ramp_fi, dtype=np.float32)[:, None]
    pre_shout_silence = np.zeros((int(round(0.24 * RATE)), 2), dtype=np.float32)

    shout_start_sec = len(ramp_audio) / RATE

    # Muted-chant spotlight (`0.0000s .. t0` = ~0.865s): ONLY the opening "ALL OF THE LIGHTS!" singer
    # enhanced with a punchy, real, loud arena-mic vocal chain (clarity shelf + parallel saturation +
    # tight stereo early-reflection room + spotlight boost), landing dead-on Bar 2!
    shout_n = max(1, int(round(t0 * RATE)))
    shout_raw = (mic_d[:min(len(mic_d), shout_n)] * gain_b).astype(np.float32)
    if len(shout_raw) < shout_n:
        pad = np.zeros((shout_n, 2), dtype=np.float32)
        pad[:len(shout_raw)] = shout_raw
        shout_raw = pad

    sos_hp = signal.butter(2, min(0.45, 115.0 / (0.5 * RATE)), btype="highpass", output="sos")
    shout_hp = signal.sosfilt(sos_hp, shout_raw.astype(np.float64), axis=0).astype(np.float32)
    sos_pres = signal.butter(2, [2100.0 / (0.5 * RATE), 5600.0 / (0.5 * RATE)], btype="bandpass", output="sos")
    shout_pres = signal.sosfilt(sos_pres, shout_hp.astype(np.float64), axis=0).astype(np.float32)
    shout_real = (shout_hp + 0.55 * shout_pres).astype(np.float32)

    # Parallel warm saturation for visceral real-voice punch without harsh clipping
    shout_sat = np.tanh(shout_real * 2.1).astype(np.float32) / 2.1
    shout_punch = (0.72 * shout_real + 0.36 * shout_sat).astype(np.float32)

    # Tight live arena room early reflections (17 ms L / 29 ms R, damped above 4.2 kHz)
    sos_room = signal.butter(2, min(0.45, 4200.0 / (0.5 * RATE)), btype="lowpass", output="sos")
    room_src = signal.sosfilt(sos_room, shout_punch.astype(np.float64), axis=0).astype(np.float32)
    room = np.zeros_like(shout_punch)
    d1, d2 = int(0.017 * RATE), int(0.029 * RATE)
    if len(room) > d1:
        room[d1:, 0] += room_src[:-d1, 1] * 0.22
    if len(room) > d2:
        room[d2:, 1] += room_src[:-d2, 0] * 0.20

    shout_out = oke_mix.soft_limit(((shout_punch + room) * 1.42).astype(np.float32), -1.0)
    sh_fi = min(len(shout_out), int(0.008 * RATE))
    sh_fo = min(len(shout_out), int(0.010 * RATE))
    if sh_fi > 2:
        shout_out[:sh_fi] *= np.linspace(0.0, 1.0, sh_fi, dtype=np.float32)[:, None]
    if sh_fo > 2:
        shout_out[-sh_fo:] *= np.linspace(1.0, 0.0, sh_fo, dtype=np.float32)[:, None]

    bridge = oke_mix.soft_limit(np.vstack((ramp_audio, pre_shout_silence, shout_out)).astype(np.float32), -1.0)
    return bridge, round(shout_start_sec, 4)


def _extract_stronger_closed_hihat() -> np.ndarray:
    """Extract a crisp real closed hi-hat hit from Stronger's own drums.wv (t=27.38s, >4.5 kHz)."""
    drums_wv = oke_graph.DEFAULT_LIBRARY / "Songs/Kanye West — Stronger/drums.wv"
    hat_n = int(0.068 * RATE)
    if drums_wv.is_file():
        try:
            with tempfile.TemporaryDirectory(prefix="stronger-hat-") as td:
                w = Path(td) / "hat.wav"
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-v", "error",
                        "-ss", "27.365", "-t", "0.10",
                        "-i", str(drums_wv),
                        "-ar", str(RATE), "-ac", "2", str(w),
                    ],
                    check=True,
                )
                arr, _ = oke_mix.read_wav_stereo(w)
                sos_hp = signal.butter(4, 4800.0 / (0.5 * RATE), btype="highpass", output="sos")
                hp = signal.sosfilt(sos_hp, arr.astype(np.float64), axis=0).astype(np.float32)
                # Snap to transient onset peak
                env = np.abs(hp).mean(axis=1)
                pk_i = int(np.argmax(env[:min(len(env), int(0.04 * RATE))]))
                s0 = max(0, pk_i - int(0.002 * RATE))
                clip = hp[s0:s0 + hat_n].copy()
                if len(clip) < hat_n:
                    clip = np.pad(clip, ((0, hat_n - len(clip)), (0, 0)))
                t_e = np.linspace(0.0, 1.0, len(clip), dtype=np.float32)
                decay = np.exp(-5.2 * t_e)[:, None]
                fi = min(len(clip), int(0.0015 * RATE))
                clip[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)[:, None]
                clip *= decay
                pk = float(np.max(np.abs(clip)))
                if pk > 1e-4:
                    return (clip / pk * 0.28).astype(np.float32)
        except Exception:
            pass
    # Deterministic fallback: crisp band-limited closed hi-hat pulse
    rng = np.random.default_rng(10435)
    noise = rng.standard_normal((hat_n, 2)).astype(np.float64)
    sos_bp = signal.butter(4, [6500.0 / (0.5 * RATE), 14000.0 / (0.5 * RATE)], btype="bandpass", output="sos")
    hp = signal.sosfilt(sos_bp, noise, axis=0).astype(np.float32)
    t_e = np.linspace(0.0, 1.0, hat_n, dtype=np.float32)
    hp *= np.exp(-6.0 * t_e)[:, None]
    pk = float(np.max(np.abs(hp)))
    return (hp / max(pk, 1e-6) * 0.24).astype(np.float32)


def _synthesize_dry_workit_singers(beat_sec: float) -> list[np.ndarray]:
    """Synthesize dry (unvocoded) alternating human singers for the 4 quarter-note beats:
      Beat 1: 'Work it'   (Singer 1: Kokoro am_echo, panned Left)
      Beat 2: 'Make it'   (Singer 2: Kokoro am_michael, panned Right)
      Beat 3: 'Do it'     (Singer 1: Kokoro am_echo, panned Left)
      Beat 4: 'Makes us'  (Singer 2: Kokoro am_michael, panned Right)
    """
    beat_n = int(round(beat_sec * RATE))
    phrases = [
        (("Work", "it"), "am_echo.bin", -0.52),
        (("Make", "it"), "am_michael.bin", +0.52),
        (("Do", "it"), "am_echo.bin", -0.52),
        (("Makes", "us"), "am_michael.bin", +0.52),
    ]
    kdir = Path("/mnt/storage/holmes-karaoke/private/linux-four/kokoro-v1")
    out_beats: list[np.ndarray] = []
    try:
        import onnxruntime as ort
        import neural_voice
        nv = neural_voice.NeuralVoice(kdir, ort)
        styles_cache: dict[str, np.ndarray] = {}
        for words, style_file, pan in phrases:
            sf_p = kdir / style_file
            if style_file not in styles_cache:
                styles_cache[style_file] = np.fromfile(sf_p, "<f4").reshape(510, 1, 256) if sf_p.is_file() else nv.styles
            nv.styles = styles_cache[style_file]
            nv._words.cache_clear()
            chunks = nv.words(words)
            mono = np.concatenate([c.astype(np.float32) / 32768.0 for c in chunks if c is not None and len(c) > 0])
            if len(mono) == 0:
                out_beats.append(np.zeros((beat_n, 2), dtype=np.float32))
                continue
            # Trim dead leading/trailing silence so each phrase hits crisply ON the beat!
            act = np.flatnonzero(np.abs(mono) > 0.012)
            if len(act):
                mono = mono[max(0, act[0] - 120):min(len(mono), act[-1] + 240)]
            max_dur = beat_sec * 0.90
            if len(mono) / RATE > max_dur:
                st = np.column_stack((mono, mono)).astype(np.float32)
                st = oke_mix.time_stretch_rubberband(st, int(round(max_dur * RATE)), RATE)
                mono = st.mean(axis=1)
            # Clean live-mic HPF + subtle warmth + natural stereo placement (L vs R singers!)
            sos_hp = signal.butter(2, 120.0 / (0.5 * RATE), btype="highpass", output="sos")
            mono = signal.sosfilt(sos_hp, mono.astype(np.float64)).astype(np.float32)
            rms = float(np.sqrt(np.mean(mono * mono)))
            if rms > 1e-4:
                mono = mono * (0.20 / rms)
            fi, fo = min(len(mono), int(0.008 * RATE)), min(len(mono), int(0.018 * RATE))
            if fi > 2:
                mono[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)
            if fo > 2:
                mono[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)
            angle = (pan + 1.0) * 0.25 * math.pi
            gl, gr = math.cos(angle), math.sin(angle)
            slot = np.zeros((beat_n, 2), dtype=np.float32)
            take = min(beat_n, len(mono))
            slot[:take, 0] = mono[:take] * gl
            slot[:take, 1] = mono[:take] * gr
            out_beats.append(slot)
        return out_beats
    except Exception as exc:
        print(f"  [warn] dry kokoro synthesis failed, falling back: {exc}", flush=True)
        return []


def _build_stronger_workit_hihat_bridge(bounce_stronger: Path) -> tuple[np.ndarray, float, float]:
    """Build the All Of The Lights -> Stronger bridge:
      1. Clean 1.40s break of silence after All Of The Lights resolves/fades into piano.
      2. 8 measures (4 x 2-bar cycles at Stronger's exact 104.35 BPM):
         - Odd measures (M1, M3, M5, M7): 'Work it' (L) / 'Make it' (R) / 'Do it' (L) / 'Makes us' (R)
           alternating between singers on beats 1-2-3-4.
         - Even measures (M2, M4, M6, M8): 'Harder, better, faster, stronger' COMPLETELY MUTED!
         - Simple crisp closed hi-hat cue (extracted from Stronger's own drums.wv) ticking every
           quarter-note beat across all 8 measures so the room stays locked in the pocket.
         - VOCODER SURPRISE: Measures 1..6 (first 3 cycles) are 100% DRY human voices; on
           Measure 7 (the 4th & final cycle) the REAL Daft Punk vocoder kicks in as a surprise
           before Measure 8's muted hi-hat bar drops straight into the real fully unmuted Stronger!

    Returns `(stereo_float32_48k, vocals_start_sec, vocoder_surprise_sec)`.
    """
    full_s, _ = oke_mix.read_wav_stereo(bounce_stronger / "full.wav")
    mic_b, _ = oke_mix.read_wav_stereo(bounce_stronger / "mic-B.wav")
    mic_c, _ = oke_mix.read_wav_stereo(bounce_stronger / "mic-C.wav")
    gain_s = oke_mix.compute_level_gain(full_s)

    bj = json.loads((bounce_stronger / "bounce.json").read_text(encoding="utf-8"))
    bt = bj.get("barTimes") or []
    t_b2 = float(next((b["wav"] for b in bt if int(b["bar"]) == 2), 0.12))
    t_b3 = float(next((b["wav"] for b in bt if int(b["bar"]) == 3), t_b2 + 2.31))
    bar_sec = max(1.8, t_b3 - t_b2)
    beat_sec = bar_sec / 4.0
    bar_n = int(round(bar_sec * RATE))
    beat_n = int(round(beat_sec * RATE))

    # Extract real vocoded "Work it / Make it / Do it / Makes us" bar from stronger_4x (bar 2)
    # and pan beats 1 & 3 Left, beats 2 & 4 Right so the singers trade on the vocoder reveal too!
    n_mc = min(len(mic_b), len(mic_c))
    voc_raw = ((mic_b[:n_mc] + mic_c[:n_mc]) * gain_s).astype(np.float32)
    i0 = max(0, int(round(t_b2 * RATE)))
    voc_bar_src = voc_raw[i0:min(len(voc_raw), i0 + bar_n)].copy()
    if len(voc_bar_src) < bar_n:
        voc_bar_src = np.pad(voc_bar_src, ((0, bar_n - len(voc_bar_src)), (0, 0)))
    voc_rms = float(np.sqrt(np.mean(voc_bar_src.mean(axis=1) ** 2)))
    if voc_rms > 1e-4:
        voc_bar_src = voc_bar_src * (0.21 / voc_rms)
    voc_bar = np.zeros((bar_n, 2), dtype=np.float32)
    for bi, pan in enumerate((-0.48, +0.48, -0.48, +0.48)):
        s0, s1 = bi * beat_n, min(bar_n, (bi + 1) * beat_n)
        chunk = voc_bar_src[s0:s1].copy()
        fo = min(len(chunk), int(0.015 * RATE))
        if fo > 2:
            chunk[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)[:, None]
        mono = chunk.mean(axis=1)
        angle = (pan + 1.0) * 0.25 * math.pi
        voc_bar[s0:s1, 0] = mono * math.cos(angle)
        voc_bar[s0:s1, 1] = mono * math.sin(angle)

    # Synthesize DRY alternating singers (am_echo L vs am_michael R)
    dry_beats = _synthesize_dry_workit_singers(beat_sec)
    if len(dry_beats) == 4:
        dry_bar = np.zeros((bar_n, 2), dtype=np.float32)
        for bi, b_arr in enumerate(dry_beats):
            s0 = bi * beat_n
            take = min(bar_n - s0, len(b_arr))
            if take > 0:
                dry_bar[s0:s0 + take] += b_arr[:take]
    else:
        dry_bar = voc_bar.copy()

    # Build straight 4/4 quarter-note closed hi-hat cue bar (from Stronger's own drums.wv)
    hat_hit = _extract_stronger_closed_hihat()
    hat_bar = np.zeros((bar_n, 2), dtype=np.float32)
    for bi, vel in enumerate((1.00, 0.72, 0.86, 0.72)):
        s0 = bi * beat_n
        take = min(bar_n - s0, len(hat_hit))
        if take > 0:
            hat_bar[s0:s0 + take] += hat_hit[:take] * vel

    # Assemble: 1.40s clean silence break + 6 dry warmup measures (3 x 2-bar cycles)
    # ZERO extra muted cycle after the first robot reveal: Measure 7 IS Stronger b8
    # (first robot-coded 'Work it / Make it / Do it / Makes us'), continuing UNMUTED through b9
    # ('Harder, better, faster, stronger') straight into Kanye b10!
    silence_sec = 1.40
    silence_n = int(round(silence_sec * RATE))
    chunks: list[np.ndarray] = [np.zeros((silence_n, 2), dtype=np.float32)]

    for _cycle in range(3):
        # Odd measure (M1, M3, M5): dry alternating singers establishing the chant over hi-hat
        odd_bar = hat_bar.copy() + dry_bar
        # Even measure (M2, M4, M6): HBFS space / hi-hat pocket before the vocoder reveal at Stronger b8
        even_bar = hat_bar.copy()
        chunks.append(odd_bar.astype(np.float32))
        chunks.append(even_bar.astype(np.float32))

    bridge = oke_mix.soft_limit(np.vstack(chunks).astype(np.float32), -1.0)
    vocoder_surprise_sec = round(silence_sec + 6.0 * bar_sec, 4)
    return bridge, round(silence_sec, 4), vocoder_surprise_sec


def _build_kylie_forever_rio_bridge(
    bounce_bm: Path,
    bounce_atc: Path,
) -> tuple[np.ndarray, float]:
    """Build the 4-exact-measure Blue Monday (Kylie 'forever and ever and ever and ever')
    -> ATC Rio Funk bridge:
      - 4 exact 4/4 measures smoothly gliding 130.435 BPM -> 126.0 BPM (~7.50s total).
      - Vocal loop (Measures 1..4): Kylie's isolated 'and ever' 2-beat phrase from studio
        `guide.wv` (b53: 100.14..102.04s = 'and ever, and ever' on beats 1-2 & 3-4) looped
        cleanly across all 4 measures with stereo ping-pong dub echo!
      - Chant change (Measures 1..2): Blue Monday's Technologic arp (`mic-B`) fades smoothly out
        as ATC's Rio Funk arps (`around_the_world_funk/mic-B.wav`) fade IN on Measure 1 Beat 1
        and lock at 100% by Measure 3!
      - Beat switch + Rio Visuals switch (Measure 3 Beat 1, `rio_switch_sec`):
        Blue Monday's 4/4 kick/snare (Measures 1..2) switches cleanly on Beat 1 of Measure 3
        into the Carrot Green & Trepanado Rio Funk beat (`funk_drums_1b_126.wav`) while firing
        the stage visualization switch to Rio (`theme = rio`)!
      - Lands dead-on Measure 5 Beat 1 = ATC Around the World Bar 1 (4 exact measures of Rio
        Funk groove b1..4 -> 'The kisses' b5 -> 'La la la' b14)!

    Returns `(stereo_float32_48k, rio_switch_sec)`.
    """
    bm_bj = json.loads((bounce_bm / "bounce.json").read_text(encoding="utf-8"))
    bm_bt = bm_bj.get("barTimes") or []
    bm_bpm = float(bm_bj.get("bpm") or 130.43478)
    atc_bpm = 126.0
    bpms = [bm_bpm + (atc_bpm - bm_bpm) * (k / 3.0) for k in range(4)]
    durs = [240.0 / b for b in bpms]
    rio_switch_sec = round(durs[0] + durs[1], 4)

    # 1. Kylie 'and ever, and ever' 1-bar vocal loop (Kylie b53..54 = 100.14..102.04s) warped to each of the 4 measures
    kdir = oke_graph.DEFAULT_LIBRARY / "Songs/Kylie Minogue — Can't Get You Out of My Head"
    ka = json.loads((kdir / "analysis.json").read_text(encoding="utf-8"))
    kbars = [float(x) for x in (ka.get("downbeats") or [])]
    with tempfile.TemporaryDirectory(prefix="kylie-ever-") as td:
        kw = Path(td) / "ever.wav"
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-ss", f"{kbars[52]:.4f}", "-t", f"{(kbars[53] - kbars[52]):.4f}",
                "-i", str(kdir / "guide.wv"),
                "-ar", str(RATE), "-ac", "2", str(kw),
            ],
            check=True,
        )
        ever_1b, _ = oke_mix.read_wav_stereo(kw)
    sos_hp = signal.butter(2, 180.0 / (0.5 * RATE), btype="highpass", output="sos")
    ever_1b = signal.sosfilt(sos_hp, ever_1b.astype(np.float64), axis=0).astype(np.float32)
    e_rms = float(np.sqrt(np.mean(ever_1b.mean(axis=1) ** 2)))
    if e_rms > 1e-4:
        ever_1b = (ever_1b * (0.165 / e_rms)).astype(np.float32)
    # Softly de-click 1-bar loop boundary
    xf_e = min(int(0.010 * RATE), len(ever_1b) // 8)
    ever_1b[:xf_e] *= np.linspace(0.0, 1.0, xf_e, dtype=np.float32)[:, None]
    ever_1b[-xf_e:] *= np.linspace(1.0, 0.0, xf_e, dtype=np.float32)[:, None]

    ever_dur_src = len(ever_1b) / RATE
    ever_bars = [
        oke_mix.warp_bar_sequence(ever_1b, [0.0, ever_dur_src], [d], RATE)
        for d in durs
    ]
    ever_4b = np.vstack(ever_bars).astype(np.float32)
    n_tot = len(ever_4b)
    # Add hypnotic stereo ping-pong dub echo across the 4-bar 'and ever' loop
    d_beat = int(round((durs[2] / 4.0) * RATE))
    sos_dub = signal.butter(2, 2900.0 / (0.5 * RATE), btype="lowpass", output="sos")
    dub_src = signal.sosfilt(sos_dub, ever_4b.astype(np.float64), axis=0).astype(np.float32)
    ever_dub = ever_4b.copy()
    if n_tot > d_beat * 2:
        ever_dub[d_beat:, 0] += dub_src[:-d_beat, 1] * 0.34
        ever_dub[d_beat * 2:, 1] += dub_src[:-d_beat * 2, 0] * 0.22
    # Gentle cosine taper over final 2 beats of Measure 4 so 'and ever' clears cleanly into ATC Bar 1!
    taper_n = min(n_tot, int(round(0.45 * durs[3] * RATE)))
    ever_dub[-taper_n:] *= (0.5 * (1.0 + np.cos(np.linspace(0.0, 1.0, taper_n, dtype=np.float32) * math.pi)))[:, None]

    # 2. Outgoing Blue Monday beat + Technologic arp (Measures 1..2, fading cleanly out)
    bm_full, _ = oke_mix.read_wav_stereo(bounce_bm / "full.wav")
    bm_back, _ = oke_mix.read_wav_stereo(bounce_bm / "backing.wav")
    bm_micB, _ = oke_mix.read_wav_stereo(bounce_bm / "mic-B.wav")
    gain_bm = oke_mix.compute_level_gain(bm_full)
    b60_w = float(next((b["wav"] for b in bm_bt if int(b["bar"]) == 60), 107.14))
    b62_w = float(next((b["wav"] for b in bm_bt if int(b["bar"]) == 62), b60_w + 3.68))
    b64_w = float(next((b["wav"] for b in bm_bt if int(b["bar"]) == 64), b60_w + 7.36))
    bm_bounds = [b60_w, 0.5 * (b60_w + b62_w), b62_w, 0.5 * (b62_w + b64_w), b64_w]
    bm_back_4b = oke_mix.warp_bar_sequence(bm_back * gain_bm, bm_bounds, durs, RATE)[:n_tot]
    bm_arp_4b = oke_mix.warp_bar_sequence(bm_micB * gain_bm, bm_bounds, durs, RATE)[:n_tot]

    # 3. Incoming ATC Rio Funk arps (Measures 1..4) + Carrot Green & Trepanado Rio Funk beat (Measures 3..4!)
    atc_full, _ = oke_mix.read_wav_stereo(bounce_atc / "full.wav")
    atc_micB, _ = oke_mix.read_wav_stereo(bounce_atc / "mic-B.wav")
    gain_atc = oke_mix.compute_level_gain(atc_full)
    atc_bj = json.loads((bounce_atc / "bounce.json").read_text(encoding="utf-8"))
    atc_bt = atc_bj.get("barTimes") or []
    atc_bounds = [float(atc_bt[k]["wav"]) for k in range(5)] if len(atc_bt) >= 5 else [k * (240.0 / 126.0) for k in range(5)]
    atc_arp_4b = oke_mix.warp_bar_sequence(atc_micB * gain_atc, atc_bounds, durs, RATE)[:n_tot]

    rio_beat_p = Path("/mnt/storage/holmes-tmp/atc-ref/funk_drums_1b_126.wav")
    if rio_beat_p.is_file():
        rio_1b, _ = oke_mix.read_wav_stereo(rio_beat_p)
        r_rms = float(np.sqrt(np.mean(rio_1b.mean(axis=1) ** 2)))
        if r_rms > 1e-4:
            rio_1b = (rio_1b * (0.20 / r_rms)).astype(np.float32)
        rb_src_dur = len(rio_1b) / RATE
        rio_bars = [oke_mix.warp_bar_sequence(rio_1b, [0.0, rb_src_dur], [d], RATE) for d in durs]
        rio_beat_4b = np.vstack(rio_bars).astype(np.float32)[:n_tot]
    else:
        atc_back, _ = oke_mix.read_wav_stereo(bounce_atc / "backing.wav")
        rio_beat_4b = oke_mix.warp_bar_sequence(atc_back * gain_atc, atc_bounds, durs, RATE)[:n_tot]

    # Match exact lengths
    n_min = min(n_tot, len(bm_back_4b), len(bm_arp_4b), len(atc_arp_4b), len(rio_beat_4b))
    ever_dub = ever_dub[:n_min]
    bm_back_4b = bm_back_4b[:n_min]
    bm_arp_4b = bm_arp_4b[:n_min]
    atc_arp_4b = atc_arp_4b[:n_min]
    rio_beat_4b = rio_beat_4b[:n_min]

    # Envelopes locked to exact measure boundaries:
    #   - Chant swap (Measures 1..2): Technologic 1 -> 0, ATC Rio Funk arp 0.15 -> 1.0 (full across M3..4!)
    #   - Beat switch (Measure 3 Beat 1!): Blue Monday beat holds M1..2 -> cuts cleanly into Rio Funk beat M3..4!
    sw_idx = min(n_min - 1, int(round(rio_switch_sec * RATE)))
    u_m12 = np.linspace(0.0, 1.0, max(1, sw_idx), dtype=np.float32)
    env_bm_arp = np.zeros(n_min, dtype=np.float32)
    env_bm_arp[:sw_idx] = 0.5 * (1.0 + np.cos(u_m12 * math.pi))

    env_atc_arp = np.ones(n_min, dtype=np.float32)
    env_atc_arp[:sw_idx] = 0.18 + 0.82 * (0.5 * (1.0 - np.cos(u_m12 * math.pi)))

    xf_sw = min(int(0.020 * RATE), sw_idx, n_min - sw_idx)
    env_bm_beat = np.zeros(n_min, dtype=np.float32)
    env_bm_beat[:sw_idx] = 0.92
    if xf_sw > 2:
        env_bm_beat[sw_idx - xf_sw:sw_idx] = np.linspace(0.92, 0.0, xf_sw, dtype=np.float32)

    env_rio_beat = np.zeros(n_min, dtype=np.float32)
    env_rio_beat[sw_idx:] = 1.05
    if xf_sw > 2:
        env_rio_beat[sw_idx:sw_idx + xf_sw] = np.linspace(0.0, 1.05, xf_sw, dtype=np.float32)

    mix = (
        bm_back_4b * env_bm_beat[:, None]
        + bm_arp_4b * env_bm_arp[:, None]
        + atc_arp_4b * (env_atc_arp[:, None] * 1.12)
        + rio_beat_4b * env_rio_beat[:, None]
        + ever_dub * 1.18
    ).astype(np.float32)
    bridge = oke_mix.soft_limit(mix, -1.0)
    return bridge, rio_switch_sec


def _build_booty_unvocoded_to_vocoded_bridge(bounce_af: Path) -> tuple[np.ndarray, float]:
    """Build the Global Deejays -> Always Forever transition:
      1. Spacious 2.0s clean breath/silence pocket after Global Deejays resolves.
      2. 4 EXACT 4/4 MEASURES at Always Forever's exact 103.76 BPM (`~9.25s`) of
         100% UNVOCODED / DRY 'booty booty booty' vocal chant (from studio `parts/booty.wv`,
         zero vocoder, natural live-mic clarity + subtle stereo room),
      3. Drops straight into Always Forever Bar 1 where the vocoder switches ON!

    Returns `(stereo_float32_48k, dry_start_sec)`.
    """
    af_bj = json.loads((bounce_af / "bounce.json").read_text(encoding="utf-8"))
    af_bpm = float(af_bj.get("bpm") or 103.76)
    bar_sec = 240.0 / af_bpm
    four_bars_n = int(round(4.0 * bar_sec * RATE))
    breath_sec = 2.0
    breath_n = int(round(breath_sec * RATE))

    booty_wv = oke_graph.DEFAULT_LIBRARY / "Songs/Donna Lewis vs. Petey Pablo — I Love You Always Forever x Freek-A-Leek/parts/booty.wv"
    dry_4b = np.zeros((four_bars_n, 2), dtype=np.float32)
    if booty_wv.is_file():
        with tempfile.TemporaryDirectory(prefix="booty-dry-") as td:
            bw = Path(td) / "booty.wav"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error",
                    "-ss", "39.323", "-t", f"{4.0 * bar_sec + 0.5:.4f}",
                    "-i", str(booty_wv),
                    "-ar", str(RATE), "-ac", "2", str(bw),
                ],
                check=True,
            )
            arr, _ = oke_mix.read_wav_stereo(bw)
        sos_hp = signal.butter(2, 160.0 / (0.5 * RATE), btype="highpass", output="sos")
        arr = signal.sosfilt(sos_hp, arr.astype(np.float64), axis=0).astype(np.float32)
        rms = float(np.sqrt(np.mean(arr.mean(axis=1) ** 2)))
        if rms > 1e-4:
            arr = (arr * (0.20 / rms)).astype(np.float32)
        take = min(four_bars_n, len(arr))
        dry_4b[:take] = arr[:take]
        if take < four_bars_n and take > int(bar_sec * RATE):
            reps = int(math.ceil(four_bars_n / take))
            dry_4b = np.tile(arr[:take], (reps, 1))[:four_bars_n]
        # Clean head/tail micro-fades
        fi = min(len(dry_4b), int(0.018 * RATE))
        fo = min(len(dry_4b), int(0.016 * RATE))
        dry_4b[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)[:, None]
        dry_4b[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)[:, None]

    silence = np.zeros((breath_n, 2), dtype=np.float32)
    bridge = oke_mix.soft_limit(np.vstack((silence, dry_4b)).astype(np.float32), -1.0)
    return bridge, breath_sec


def render_transition_example(
    track_a: cue_points.TrackAnalysis,
    track_b: cue_points.TrackAnalysis,
    bounce_a: Path,
    bounce_b: Path,
    out_bar: int,
    in_bar: int,
    style: str,
    out_mp3: Path,
    *,
    bars_before: int = 5,
    bars_after: int = 6,
    backing_fade_bars: int = 2,
) -> dict[str, Any]:
    """Render a real stem-aware transition clip (A's last `bars_before` -> B's first `bars_after`)."""
    full_a, back_a, lead_a, chant_a = _read_stereo_stems(bounce_a, track_a.node_id)
    full_b, back_b, lead_b, chant_b = _read_stereo_stems(bounce_b, track_b.node_id)

    gain_a = oke_mix.compute_level_gain(full_a)
    gain_b = oke_mix.compute_level_gain(full_b)

    if style == "drum_fade_arp_cut" and backing_fade_bars >= 4:
        bars_before = max(bars_before, backing_fade_bars + 2)

    idx_a_end = track_a.bar_index(out_bar)
    idx_a_start = max(0, idx_a_end - bars_before + 1)
    idx_b_start = track_b.bar_index(in_bar)
    idx_b_end = min(len(track_b.bars) - 1, idx_b_start + bars_after - 1)

    t_a0 = track_a.bars[idx_a_start].wav_start
    t_a1 = track_a.bars[idx_a_end].wav_end
    t_b0 = track_b.bars[idx_b_start].wav_start
    t_b1 = track_b.bars[idx_b_end].wav_end

    def sl(arr: np.ndarray, t0: float, t1: float) -> np.ndarray:
        i0 = max(0, int(round(t0 * RATE)))
        i1 = min(len(arr), int(round(t1 * RATE)))
        return arr[i0:i1]

    # 1-WORD PICKUP OWNERSHIP ON TRANSITIONS:
    #   - Outgoing Song A: if `out_bar` ends with a 1-word pickup belonging to `out_bar + 1`
    #     (e.g. Girls b65 "It's" or Stronger b91 "Work"), cleanly mute ONLY `lead_a` from
    #     `pickup_cut_sec` to `t_a1` so the orphan pickup disappears when we cut `out_bar + 1`!
    #   - Incoming Song B: if `in_bar - 1` holds a 1-word pickup belonging to `in_bar`
    #     (e.g. Blue Monday b72 "How" right before b73), bring ONLY `lead_b`'s pickup onto
    #     the final beat of Song A so the pickup arrives with `in_bar`!
    out_bf = track_a.bars[idx_a_end]
    if out_bf.pickup_cut_sec and t_a0 < out_bf.pickup_cut_sec < t_a1:
        lead_a = lead_a.copy()
        p_idx = int(round(out_bf.pickup_cut_sec * RATE))
        e_idx = min(len(lead_a), int(round(t_a1 * RATE)))
        fade_n = min(p_idx, int(0.04 * RATE))
        if fade_n > 4:
            lead_a[p_idx - fade_n:p_idx] *= np.linspace(1.0, 0.0, fade_n, dtype=np.float32)[:, None]
        if e_idx > p_idx:
            lead_a[p_idx:e_idx] = 0.0
        n_f = min(len(back_a), len(lead_a), len(chant_a))
        full_a = oke_mix.soft_limit((back_a[:n_f] + lead_a[:n_f] + chant_a[:n_f]).astype(np.float32), -1.0)

    b_lead_pickup = None
    if idx_b_start > 0:
        prev_b = track_b.bars[idx_b_start - 1]
        if prev_b.pickup_cut_sec and prev_b.wav_start <= prev_b.pickup_cut_sec < t_b0:
            pk = (sl(lead_b, prev_b.pickup_cut_sec, t_b0) * gain_b).astype(np.float32)
            if len(pk) > 32 and cue_points._rms_db(pk.mean(axis=1)) > -40.0:
                fi = min(len(pk), int(0.025 * RATE))
                pk[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)[:, None]
                b_lead_pickup = pk

    seg_a_full = (sl(full_a, t_a0, t_a1) * gain_a).astype(np.float32)
    seg_b_full = (sl(full_b, t_b0, t_b1) * gain_b).astype(np.float32)
    # Trim any -20ms pre-downbeat synth/kick attack belonging to bar `out + 1` (e.g. Blue Monday b109!)
    # with a tight 24 ms fade-out at the very end of Song A so Song A's next note NEVER bleeds into Song B's beat 1!
    pre_trim = min(len(seg_a_full), int(0.024 * RATE))
    if pre_trim > 8:
        seg_a_full = seg_a_full.copy()
        seg_a_full[-pre_trim:] *= np.linspace(1.0, 0.0, pre_trim, dtype=np.float32)[:, None]
    if b_lead_pickup is not None and len(seg_a_full) >= len(b_lead_pickup):
        seg_a_full = seg_a_full.copy()
        seg_a_full[-len(b_lead_pickup):] += b_lead_pickup

    beat_a = 60.0 / max(40.0, track_a.bpm)
    ratio, pct, rel = oke_graph.tempo_comparison(track_a.bpm, track_b.bpm)

    # Short 2-bar beat-match blend if requested and BPMs are within 16%
    actual_style = style
    if style == "short_blend" and (pct is None or pct > 16.0 or idx_a_end < 2 or idx_b_start + 2 >= len(track_b.bars)):
        actual_style = "clean_cut"

    if actual_style == "clean_cut":
        xfade = min(int(0.012 * RATE), len(seg_a_full), len(seg_b_full))
        if xfade > 2:
            u = np.linspace(0.0, 1.0, xfade, dtype=np.float32)
            fa, fb = np.cos(u * 0.5 * math.pi), np.sin(u * 0.5 * math.pi)
            mid = seg_a_full[-xfade:] * fa[:, None] + seg_b_full[:xfade] * fb[:, None]
            combined = np.vstack((seg_a_full[:-xfade], mid, seg_b_full[xfade:]))
        else:
            combined = np.vstack((seg_a_full, seg_b_full))
        cut_sec = len(seg_a_full) / RATE

    elif actual_style == "drum_fade_arp_cut":
        # True stem-aware Drum/Backing Fade + Continuous Arp Cut:
        # Smoothly fade outgoing backing/drums over `backing_fade_bars` (2 bars default, or the
        # entire 6-7 bar post-chorus turnaround on songs like Around the World!) while keeping
        # the vocoded arp/chant (mic-B/C/D) rock-steady at 100%, then snap cleanly into Song B
        # with continuous arp pickup/carry so the arp NEVER drops to silence!
        seg_a_back = (sl(back_a, t_a0, t_a1) * gain_a).astype(np.float32)
        seg_a_lead = (sl(lead_a, t_a0, t_a1) * gain_a).astype(np.float32)
        seg_a_chant = (sl(chant_a, t_a0, t_a1) * gain_a).astype(np.float32)
        n_a = min(len(seg_a_back), len(seg_a_lead), len(seg_a_chant))
        seg_a_back, seg_a_lead, seg_a_chant = seg_a_back[:n_a], seg_a_lead[:n_a], seg_a_chant[:n_a]

        fade_bars = max(2, int(backing_fade_bars or 2))
        fade_bars_len = min(n_a, int(round(4.0 * fade_bars * beat_a * RATE)))
        a_low, a_hi = oke_mix.split_low_high(seg_a_back, 190.0, RATE)
        env_low = np.ones(n_a, dtype=np.float32)
        env_hi = np.ones(n_a, dtype=np.float32)
        if fade_bars_len > 32:
            u = np.linspace(0.0, 1.0, fade_bars_len, dtype=np.float32)
            ramp = 0.5 * (1.0 - np.cos(u * math.pi))
            if fade_bars >= 4:
                # Full post-chorus backing fade: drums & backing melt almost completely out,
                # leaving pure vocoded arp carrying the crowd straight into Song B!
                env_low[-fade_bars_len:] = 1.0 - 0.98 * ramp
                env_hi[-fade_bars_len:] = 1.0 - 0.90 * ramp
            else:
                env_low[-fade_bars_len:] = 1.0 - 0.90 * ramp
                env_hi[-fade_bars_len:] = 1.0 - 0.66 * ramp

        # Keep vocoded arp/chant 100% steady all the way to the barline!
        a_mixed = (a_low * env_low[:, None] + a_hi * env_hi[:, None] + seg_a_lead + seg_a_chant).astype(np.float32)
        if b_lead_pickup is not None and len(a_mixed) >= len(b_lead_pickup):
            a_mixed[-len(b_lead_pickup):] += b_lead_pickup

        # Continuous Arp Pickup: if Song B's vocoded chant has a pre-barline pickup right before
        # t_b0 (e.g. Around the World Milkshake's "my" in the 0.70s before bar 2!), blend ONLY
        # B's chant pickup over the final ~0.70s of A so the chant flows seamlessly onto beat 1!
        if t_b0 >= 0.75:
            pickup_len = min(len(a_mixed), int(round(0.70 * RATE)))
            b_pickup = (sl(chant_b, t_b0 - pickup_len / RATE, t_b0) * gain_b).astype(np.float32)
            if len(b_pickup) > 32 and cue_points._rms_db(b_pickup.mean(axis=1)) > -38.0:
                n_pk = min(len(a_mixed), len(b_pickup))
                fi = min(n_pk, int(0.04 * RATE))
                b_pickup[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)[:, None]
                a_mixed[-n_pk:] += b_pickup[:n_pk] * 0.92

        b_in = seg_b_full.copy()
        # Continuous Arp Carry: if B's vocoded chant is silent on beat 1 (e.g. Girls b2) while
        # A's arp was carrying strong, let A's arp glide 1.5 beats across the downbeat!
        b_head_chant = sl(chant_b, t_b0, min(track_b.duration, t_b0 + 0.40))
        if (len(seg_a_chant) > 64
                and cue_points._rms_db(seg_a_chant[-min(len(seg_a_chant), int(0.5 * RATE)):].mean(axis=1)) > -38.0
                and (len(b_head_chant) == 0 or cue_points._rms_db(b_head_chant.mean(axis=1)) < -40.0)):
            carry_s = min(len(b_in), int(round(1.6 * beat_a * RATE)))
            extra_a = (sl(chant_a, t_a1, min(track_a.duration, t_a1 + carry_s / RATE)) * gain_a).astype(np.float32)
            if len(extra_a) > 32:
                n_c = min(len(b_in), len(extra_a), carry_s)
                u_c = np.linspace(0.0, 1.0, n_c, dtype=np.float32)
                fade_c = (0.5 * (1.0 + np.cos(u_c * math.pi)))[:, None]
                b_in[:n_c] += extra_a[:n_c] * fade_c * 0.85

        xfade = min(int(0.012 * RATE), len(a_mixed), len(b_in))
        if xfade > 2:
            u = np.linspace(0.0, 1.0, xfade, dtype=np.float32)
            fa, fb = np.cos(u * 0.5 * math.pi), np.sin(u * 0.5 * math.pi)
            mid = a_mixed[-xfade:] * fa[:, None] + b_in[:xfade] * fb[:, None]
            combined = np.vstack((a_mixed[:-xfade], mid, b_in[xfade:]))
        else:
            combined = np.vstack((a_mixed, b_in))
        cut_sec = len(a_mixed) / RATE

    elif actual_style == "next_chant_call_in":
        # Transition Type: Call In Next Song's Chant over Song A's final 4-bar build!
        # ALWAYS uses Song B's CLEAN / UNVOCODED dry chant (NEVER Song B's key-tuned vocoder!)
        # so calling in e.g. Always Forever's "Booty booty" over We Found Love (Gb major vs C major)
        # NEVER clashes harmonically — then hands off cleanly to Song B on beat 1!
        seg_a_back = (sl(back_a, t_a0, t_a1) * gain_a).astype(np.float32)
        seg_a_lead = (sl(lead_a, t_a0, t_a1) * gain_a).astype(np.float32)
        seg_a_chant = (sl(chant_a, t_a0, t_a1) * gain_a).astype(np.float32)
        n_a = min(len(seg_a_back), len(seg_a_lead), len(seg_a_chant))
        seg_a_back, seg_a_lead, seg_a_chant = seg_a_back[:n_a], seg_a_lead[:n_a], seg_a_chant[:n_a]

        call_bars = min(4, idx_a_end - idx_a_start + 1)
        call_start_idx = max(0, idx_a_end - call_bars + 1)
        call_t0 = track_a.bars[call_start_idx].wav_start
        call_len = min(n_a, int(round((t_a1 - call_t0) * RATE)))

        # Duck A's old chant smoothly over the 4-bar call-in window so B's dry chant shines cleanly
        env_old_chant = np.ones(n_a, dtype=np.float32)
        if call_len > 64:
            u = np.linspace(0.0, 1.0, call_len, dtype=np.float32)
            env_old_chant[-call_len:] = 1.0 - 0.85 * (0.5 * (1.0 - np.cos(u * math.pi)))
        a_mixed = (seg_a_back + seg_a_lead + seg_a_chant * env_old_chant[:, None]).astype(np.float32)

        warped_b_chant = None
        dry_callin, dry_bpm = _extract_unvocoded_callin_chant(track_b.node_id, "", track_b)
        a_bar_durs = [
            max(0.4, track_a.bars[call_start_idx + k].wav_end - track_a.bars[call_start_idx + k].wav_start)
            for k in range(call_bars)
        ]
        if dry_callin is not None and call_len > 64:
            # Warp dry unvocoded chant bar-for-bar onto Song A's exact tempo grid (zero pitch shift / zero wrong-key clash!)
            bar_sec_src = 240.0 / max(40.0, dry_bpm)
            n_src_bars = max(1, int(round((len(dry_callin) / RATE) / bar_sec_src)))
            src_starts = [min(len(dry_callin) / RATE, k * bar_sec_src) for k in range(n_src_bars + 1)]
            # Build warped 1..n_src_bars chunk at Song A's bar duration, then tile cleanly across `call_bars`
            avg_a_bar = float(np.mean(a_bar_durs))
            warped_unit = oke_mix.warp_bar_sequence(dry_callin, src_starts, [avg_a_bar] * n_src_bars, RATE)
            if len(warped_unit) > 64:
                reps = int(math.ceil(call_len / len(warped_unit)))
                warped_b_chant = np.tile(warped_unit, (reps, 1))[:call_len]
        else:
            # Fallback only when no dry source clip exists: high-passed speech-band gated chant
            b_ch_idx = next(
                (k for k, bf in enumerate(track_b.bars) if bf.chant_norm >= 0.45 and k + call_bars <= len(track_b.bars)),
                None,
            )
            if b_ch_idx is not None and call_len > 64:
                b_bar_starts = [track_b.bars[b_ch_idx + k].wav_start for k in range(call_bars)] + [
                    track_b.bars[b_ch_idx + call_bars - 1].wav_end
                ]
                warped_b_chant = oke_mix.warp_bar_sequence(chant_b * gain_b, b_bar_starts, a_bar_durs, RATE)

        if warped_b_chant is not None and call_len > 64:
            n_w = min(len(a_mixed), len(warped_b_chant), call_len)
            if n_w > 64:
                u_in = np.linspace(0.0, 1.0, min(n_w, int(0.35 * RATE)), dtype=np.float32)
                w_seg = warped_b_chant[:n_w].copy()
                w_seg[:len(u_in)] *= (0.5 * (1.0 - np.cos(u_in * math.pi)))[:, None]
                a_mixed[-n_w:] += w_seg * 0.92

        b_in = seg_b_full.copy()
        # If Song B's intro has no vocoded chant yet (e.g. Always Forever b2..16), carry a quiet,
        # gated/high-passed naked whisper of the called-in chant for 2 bars so it lands naturally!
        b_head_ch = sl(chant_b, t_b0, min(track_b.duration, t_b0 + 1.0))
        if warped_b_chant is not None and len(warped_b_chant) > 64 and (len(b_head_ch) == 0 or cue_points._rms_db(b_head_ch.mean(axis=1)) < -40.0):
            tail_s = min(len(b_in), len(warped_b_chant), int(round(8.0 * (60.0 / max(40.0, track_b.bpm)) * RATE)))
            sos_hp = signal.butter(2, min(0.42, 340.0 / (0.5 * RATE)), btype="highpass", output="sos")
            naked = signal.sosfilt(sos_hp, warped_b_chant[:tail_s].astype(np.float64), axis=0).astype(np.float32)
            # Soft noise gate so only crisp spoken/chant syllables pass through!
            env_sig = np.abs(naked).mean(axis=1)
            gate = np.clip((env_sig - 0.015) / 0.025, 0.0, 1.0).astype(np.float32)
            fade = (0.5 * (1.0 + np.cos(np.linspace(0.0, 1.0, tail_s, dtype=np.float32) * math.pi)))
            b_in[:tail_s] += naked * (gate * fade * 0.34)[:, None]

        xfade = min(int(0.012 * RATE), len(a_mixed), len(b_in))
        if xfade > 2:
            u = np.linspace(0.0, 1.0, xfade, dtype=np.float32)
            fa, fb = np.cos(u * 0.5 * math.pi), np.sin(u * 0.5 * math.pi)
            mid = a_mixed[-xfade:] * fa[:, None] + b_in[:xfade] * fb[:, None]
            combined = np.vstack((a_mixed[:-xfade], mid, b_in[xfade:]))
        else:
            combined = np.vstack((a_mixed, b_in))
        cut_sec = len(a_mixed) / RATE

    elif actual_style == "carry_prev_chant":
        # Carry Song A's outgoing chant / crowd hook across Song B's open intro bars
        # with two panned singers right up to Song B's first fill or vocal entrance
        # (e.g. Right Here Right Now's "Right here, right now" across Sweet Dreams b2..9
        # stopping cleanly on beat 1 of bar 10 right as "To the window, to the wall" enters!).
        # Determine how many open intro bars Song B has before its first fill/vocal:
        stop_b_idx = idx_b_start
        while stop_b_idx < idx_b_end:
            bf = track_b.bars[stop_b_idx]
            if stop_b_idx > idx_b_start and (bf.lead_active or bf.secondary_chant_norm >= 0.45):
                break
            stop_b_idx += 1
        carry_bars = max(2, min(8, stop_b_idx - idx_b_start))

        # Choose Song A's outgoing chant source: prefer `chant_a` if active at exit, else `lead_a`
        # (e.g. Right Here Right Now bars 34..41 have "Right here, right now" on `lead_a`!).
        src_a_tail = sl(chant_a, max(0.0, t_a1 - 4.0 * beat_a), t_a1)
        use_lead_chant = len(src_a_tail) < 64 or cue_points._rms_db(src_a_tail.mean(axis=1)) < -36.0
        chant_src = lead_a if use_lead_chant else chant_a

        # Grab the last `carry_bars` bars of Song A's chant and tempo-warp onto Song B's intro grid!
        src_start_idx = max(0, idx_a_end - carry_bars + 1)
        actual_src_bars = idx_a_end - src_start_idx + 1
        a_starts = [track_a.bars[src_start_idx + k].wav_start for k in range(actual_src_bars)] + [t_a1]
        b_durs = [
            max(0.4, track_b.bars[idx_b_start + k].wav_end - track_b.bars[idx_b_start + k].wav_start)
            for k in range(actual_src_bars)
        ]
        warped_carry = oke_mix.warp_bar_sequence(chant_src * gain_a, a_starts, b_durs, RATE)

        # Tile if Song B's intro is longer than `actual_src_bars`
        target_end_t = track_b.bars[min(len(track_b.bars) - 1, idx_b_start + carry_bars - 1)].wav_end
        target_len = min(len(seg_b_full), int(round((target_end_t - t_b0) * RATE)))
        if len(warped_carry) > 64 and target_len > 64:
            reps = int(math.ceil(target_len / len(warped_carry)))
            tiled = np.tile(warped_carry, (reps, 1))[:target_len]
            # Create natural two-singer stereo spread: Singer 1 panned left, Singer 2 panned right
            # with a subtle 14 ms human micro-offset & slight warmth so it feels like 2 live singers!
            mono_c = tiled.mean(axis=1)
            shift_s = int(0.014 * RATE)
            s2 = np.concatenate((np.zeros(shift_s, dtype=np.float32), mono_c[:-shift_s])) if len(mono_c) > shift_s else mono_c
            # Gentle high-pass at 180 Hz so the carried chant sits cleanly over Song B's bass/arp
            sos_hp = signal.butter(2, min(0.42, 180.0 / (0.5 * RATE)), btype="highpass", output="sos")
            s1_hp = signal.sosfilt(sos_hp, mono_c.astype(np.float64)).astype(np.float32)
            s2_hp = signal.sosfilt(sos_hp, s2.astype(np.float64)).astype(np.float32)
            duet = np.column_stack((0.76 * s1_hp + 0.28 * s2_hp, 0.28 * s1_hp + 0.76 * s2_hp)).astype(np.float32)
            # Clean 60 ms fade-out right before Window/Wall (or Song B's next entrance) slams in!
            fo = min(len(duet), int(0.06 * RATE))
            duet[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)[:, None]
            # Duck Song B's vocoded chant stem slightly (-4 dB) during the open intro carry window
            # so the unvocoded two-singer "Right here, right now" cuts clearly over Sweet Dreams' synth!
            b_back_seg = (sl(back_b, t_b0, t_b1) * gain_b).astype(np.float32)
            b_lead_seg = (sl(lead_b, t_b0, t_b1) * gain_b).astype(np.float32)
            b_chant_seg = (sl(chant_b, t_b0, t_b1) * gain_b).astype(np.float32)
            n_b = min(len(b_back_seg), len(b_lead_seg), len(b_chant_seg), len(seg_b_full))
            b_ch_env = np.ones(n_b, dtype=np.float32)
            b_ch_env[:min(n_b, target_len)] = 0.58
            b_in = (b_back_seg[:n_b] + b_lead_seg[:n_b] + b_chant_seg[:n_b] * b_ch_env[:, None]).astype(np.float32)
            b_in[:min(n_b, target_len)] += duet[:min(n_b, target_len)] * 1.05
        else:
            b_in = seg_b_full.copy()

        xfade = min(int(0.012 * RATE), len(seg_a_full), len(b_in))
        if xfade > 2:
            u = np.linspace(0.0, 1.0, xfade, dtype=np.float32)
            fa, fb = np.cos(u * 0.5 * math.pi), np.sin(u * 0.5 * math.pi)
            mid = seg_a_full[-xfade:] * fa[:, None] + b_in[:xfade] * fb[:, None]
            combined = np.vstack((seg_a_full[:-xfade], mid, b_in[xfade:]))
        else:
            combined = np.vstack((seg_a_full, b_in))
        cut_sec = len(seg_a_full) / RATE

    elif actual_style == "vocal_hold":
        # Artificially hold Song A's final sung word/vowel (e.g. Donny Osmond's "MOOOOOON")
        # cleanly across the ending button/silence pocket and straight into Song B's opening
        # vocoded chant (e.g. Daft Punk HBFS on Stronger)!
        # Find the last active vocal bar at or before `idx_a_end`:
        v_idx = idx_a_end
        while v_idx > idx_a_start and track_a.bars[v_idx].lead_norm < 0.55:
            v_idx -= 1
        v_bar = track_a.bars[v_idx]
        beat_b = 60.0 / max(40.0, track_b.bpm)
        # Hold across the rest of Song A's ending bar + 6 beats (~3s total) right into Song B's chant!
        rem_a_sec = max(0.4, t_a1 - v_bar.wav_end)
        into_b_sec = min(2.4, 5.0 * beat_b)
        hold_dur = rem_a_sec + into_b_sec + 0.65
        held_vox, splice_sec = _synthesize_vocal_hold(
            lead_a * gain_a, v_bar.wav_start, v_bar.wav_end, dur_sec=hold_dur
        )

        # Build Song A up to `t_a1`: let backing play naturally (the final orchestral button hit
        # resolves into open silence), while `lead_a` smoothly hands off into `held_vox` at `splice_sec`!
        seg_a_back = (sl(back_a, t_a0, t_a1) * gain_a).astype(np.float32)
        seg_a_lead = (sl(lead_a, t_a0, t_a1) * gain_a).astype(np.float32)
        seg_a_chant = (sl(chant_a, t_a0, t_a1) * gain_a).astype(np.float32)
        n_a = min(len(seg_a_back), len(seg_a_lead), len(seg_a_chant))
        seg_a_back, seg_a_lead, seg_a_chant = seg_a_back[:n_a], seg_a_lead[:n_a], seg_a_chant[:n_a]

        sp_rel = max(0, min(n_a - 1, int(round((splice_sec - t_a0) * RATE))))
        # Fade original `lead_a` out over 80 ms at `splice_sec` so `held_vox` takes over cleanly without doubling!
        fo_l = min(n_a - sp_rel, int(0.08 * RATE))
        if fo_l > 4:
            seg_a_lead = seg_a_lead.copy()
            seg_a_lead[sp_rel:sp_rel + fo_l] *= np.linspace(1.0, 0.0, fo_l, dtype=np.float32)[:, None]
            seg_a_lead[sp_rel + fo_l:] = 0.0

        a_base = (seg_a_back + seg_a_lead + seg_a_chant).astype(np.float32)
        combined = np.vstack((a_base, seg_b_full)).astype(np.float32)
        # Overlay the continuous sustained vocal hold from `sp_rel` straight across the silence & into Song B!
        n_h = min(len(held_vox), len(combined) - sp_rel)
        if n_h > 64:
            combined[sp_rel:sp_rel + n_h] += held_vox[:n_h] * 1.15
        cut_sec = len(a_base) / RATE

    elif actual_style in ("pulsed_airhorn", "dj_bomb"):
        # Clean downbeat cut + real aggressive YouTube Pulsed Airhorn (3 stabs into beat 1 blast!)
        # or Funkmaster Flex DJ Bomb Explosion right on beat 1!
        xfade = min(int(0.012 * RATE), len(seg_a_full), len(seg_b_full))
        if xfade > 2:
            u = np.linspace(0.0, 1.0, xfade, dtype=np.float32)
            fa, fb = np.cos(u * 0.5 * math.pi), np.sin(u * 0.5 * math.pi)
            mid = seg_a_full[-xfade:] * fa[:, None] + seg_b_full[:xfade] * fb[:, None]
            combined = np.vstack((seg_a_full[:-xfade], mid, seg_b_full[xfade:])).astype(np.float32)
        else:
            combined = np.vstack((seg_a_full, seg_b_full)).astype(np.float32)
        cut_idx = len(seg_a_full)
        cut_sec = cut_idx / RATE
        horn_wav, bomb_wav, horn_hit_sec = _build_sfx_waveforms()
        if actual_style == "pulsed_airhorn" and horn_wav is not None:
            p0 = max(0, cut_idx - int(round(horn_hit_sec * RATE)))
            take = min(len(horn_wav), len(combined) - p0)
            if take > 64:
                combined[p0:p0 + take] += horn_wav[:take] * 0.72
        elif actual_style == "dj_bomb" and bomb_wav is not None:
            p0 = max(0, cut_idx - int(0.015 * RATE))
            take = min(len(bomb_wav), len(combined) - p0)
            if take > 64:
                combined[p0:p0 + take] += bomb_wav[:take] * 0.85

    elif actual_style in ("prev_beat_loop", "chant_beat_loop"):
        # Carry a 1-bar isolated drum/beat loop from either:
        #   - `prev_beat_loop`: Song A's exit bar (e.g. Doin' It Right heavy drums)
        #   - `chant_beat_loop`: the chant source song (e.g. Beez in the Trap's 808 beat!)
        # Tempo-warped cleanly onto Song B's beatless intro bars, riding right up until
        # Song B's own drums enter (`low_norm >= 0.65`, e.g. Bitter Sweet b18) so it NEVER conflicts!
        stop_b_idx = idx_b_start
        while stop_b_idx < idx_b_end:
            bf = track_b.bars[stop_b_idx]
            if stop_b_idx > idx_b_start and bf.low_norm >= 0.65:
                break
            stop_b_idx += 1
        # If Song B already has drums at `idx_b_start`, still demonstrate 2 bars cleanly
        ride_bars = max(2, min(12, stop_b_idx - idx_b_start))

        beat_bar: np.ndarray | None = None
        if actual_style == "chant_beat_loop":
            oke_b_p = _REPO / "examples/continuous-mix" / TRACK_FILES.get(track_b.node_id, "")
            if oke_b_p.is_file():
                beat_bar = _extract_chant_source_drum_bar(oke_b_p.read_text(encoding="utf-8"))
        if beat_bar is None:
            # Extract Song A's isolated 1-bar drum loop at `idx_a_end` (or nearest heavy beat bar)
            src_idx = idx_a_end
            while src_idx > 0 and track_a.bars[src_idx].low_norm < 0.45:
                src_idx -= 1
            sb = track_a.bars[src_idx]
            beat_bar = _extract_isolated_drum_bar(track_a.recording_id, sb.rec_start, sb.rec_end)
            if beat_bar is None:
                # Fallback: low-end/percussive slice from backing_a
                beat_bar = (sl(back_a, sb.wav_start, sb.wav_end) * gain_a).astype(np.float32)

        b_in = seg_b_full.copy()
        if beat_bar is not None and len(beat_bar) > int(0.3 * RATE):
            # Normalize beat loop to punchy level matching Song B's full groove
            b_rms = float(np.sqrt(np.mean(np.square(beat_bar.mean(axis=1).astype(np.float64)))))
            if b_rms > 1e-4:
                beat_bar = (beat_bar * (0.14 / b_rms)).astype(np.float32)
            # Warp this single 1-bar beat loop to each bar duration of Song B's beatless intro!
            loop_chunks: list[np.ndarray] = []
            bar_dur_src = len(beat_bar) / RATE
            for k in range(ride_bars):
                bi = idx_b_start + k
                if bi >= len(track_b.bars):
                    break
                dst_dur = max(0.4, track_b.bars[bi].wav_end - track_b.bars[bi].wav_start)
                w_bar = oke_mix.warp_bar_sequence(beat_bar, [0.0, bar_dur_src], [dst_dur], RATE)
                loop_chunks.append(w_bar)
            if loop_chunks:
                beat_overlay = np.vstack(loop_chunks).astype(np.float32)
                n_ov = min(len(b_in), len(beat_overlay))
                # Clean 35ms fade-out right before Song B's own drums enter so zero clash!
                fo = min(n_ov, int(0.035 * RATE))
                if fo > 4:
                    beat_overlay[n_ov - fo:n_ov] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)[:, None]
                b_in[:n_ov] += beat_overlay[:n_ov] * 0.92

        xfade = min(int(0.012 * RATE), len(seg_a_full), len(b_in))
        if xfade > 2:
            u = np.linspace(0.0, 1.0, xfade, dtype=np.float32)
            fa, fb = np.cos(u * 0.5 * math.pi), np.sin(u * 0.5 * math.pi)
            mid = seg_a_full[-xfade:] * fa[:, None] + b_in[:xfade] * fb[:, None]
            combined = np.vstack((seg_a_full[:-xfade], mid, b_in[xfade:])).astype(np.float32)
        else:
            combined = np.vstack((seg_a_full, b_in)).astype(np.float32)
        cut_sec = len(seg_a_full) / RATE

    elif actual_style == "next_beat_loop":
        # Drag Song B's isolated 1-bar drum loop into Song A's final 4-bar outro/exit!
        # High-passes Song A's low-end drums cleanly over those final 4 bars so Song B's beat
        # (e.g. Be a Man / Pon de Floor marching-snare beat dragged onto Around the World's outro!)
        # takes over smoothly before cutting straight into Song B on beat 1!
        drag_bars = min(4, idx_a_end - idx_a_start + 1)
        drag_start_idx = max(0, idx_a_end - drag_bars + 1)
        drag_t0 = track_a.bars[drag_start_idx].wav_start
        drag_len = min(len(seg_a_full), int(round((t_a1 - drag_t0) * RATE)))

        beat_b: np.ndarray | None = None
        if track_b.node_id in ("be_a_man", "girls"):
            # Use Pon de Floor / Be a Man's iconic marching-snare drum bar!
            beat_b = _extract_isolated_drum_bar("playlist-major-lazer-pon-de-floor--01a5c537e6d687", 15.36, 17.28)
        if beat_b is None:
            hb_b = next((b for b in track_b.bars if b.low_norm >= 0.70 and b.bar >= 2), None)
            if hb_b is not None:
                beat_b = _extract_isolated_drum_bar(track_b.recording_id, hb_b.rec_start, hb_b.rec_end)
        if beat_b is None and len(track_b.bars) > idx_b_start:
            sb_b = track_b.bars[idx_b_start]
            beat_b = (sl(back_b, sb_b.wav_start, sb_b.wav_end) * gain_b).astype(np.float32)

        a_out = seg_a_full.copy()
        if beat_b is not None and len(beat_b) > int(0.3 * RATE) and drag_len > 64:
            rms_bb = float(np.sqrt(np.mean(np.square(beat_b.mean(axis=1).astype(np.float64)))))
            if rms_bb > 1e-4:
                beat_b = (beat_b * (0.16 / rms_bb)).astype(np.float32)
            bar_dur_src = len(beat_b) / RATE
            chunks_b: list[np.ndarray] = []
            for k in range(drag_bars):
                ai = drag_start_idx + k
                dst_dur = max(0.4, track_a.bars[ai].wav_end - track_a.bars[ai].wav_start)
                chunks_b.append(oke_mix.warp_bar_sequence(beat_b, [0.0, bar_dur_src], [dst_dur], RATE))
            ov_b = np.vstack(chunks_b).astype(np.float32)
            n_ov = min(len(a_out), len(ov_b), drag_len)
            # High-pass Song A's tail over the drag window so Song B's beat owns the low end cleanly!
            sos_hp = signal.butter(2, min(0.42, 230.0 / (0.5 * RATE)), btype="highpass", output="sos")
            a_tail_hp = signal.sosfilt(sos_hp, a_out[-n_ov:].astype(np.float64), axis=0).astype(np.float32)
            u = np.linspace(0.0, 1.0, n_ov, dtype=np.float32)[:, None]
            ramp = 0.5 * (1.0 - np.cos(u * math.pi))
            a_out[-n_ov:] = a_out[-n_ov:] * (1.0 - 0.85 * ramp) + a_tail_hp * (0.85 * ramp) + ov_b[:n_ov] * (0.35 + 0.65 * ramp)

        xfade = min(int(0.012 * RATE), len(a_out), len(seg_b_full))
        if xfade > 2:
            u = np.linspace(0.0, 1.0, xfade, dtype=np.float32)
            fa, fb = np.cos(u * 0.5 * math.pi), np.sin(u * 0.5 * math.pi)
            mid = a_out[-xfade:] * fa[:, None] + seg_b_full[:xfade] * fb[:, None]
            combined = np.vstack((a_out[:-xfade], mid, seg_b_full[xfade:])).astype(np.float32)
        else:
            combined = np.vstack((a_out, seg_b_full)).astype(np.float32)
        cut_sec = len(a_out) / RATE

    elif actual_style == "chant_carry":
        # Real stem-aware chant carry: A's backing cuts cleanly on the downbeat,
        # while A's vocoded chant stem + gentle tail wash glides over B's first ~2 beats!
        tail_s = min(len(seg_b_full), int(round(2.5 * beat_a * RATE)))
        # Also pull up to 0.5s of A's chant right after t_a1 if it continues, faded out cleanly
        extra_chant = sl(chant_a, t_a1, min(track_a.duration, t_a1 + 1.5 * beat_a)) * gain_a
        chant_tail = _warm_tail(sl(chant_a, max(0.0, t_a1 - 2.0 * beat_a), t_a1) * gain_a, tail_s, cutoff_hz=3600.0)
        back_tail = _warm_tail(sl(back_a, max(0.0, t_a1 - 1.5 * beat_a), t_a1) * gain_a, tail_s, cutoff_hz=1800.0) * 0.35

        a_out = seg_a_full.copy()
        b_in = seg_b_full.copy()
        declick = min(int(0.012 * RATE), len(a_out), len(b_in))
        if declick > 2:
            a_out[-declick:] *= np.linspace(1.0, 0.0, declick, dtype=np.float32)[:, None]
            b_in[:declick] *= np.linspace(0.0, 1.0, declick, dtype=np.float32)[:, None]

        carry = chant_tail + back_tail
        if len(extra_chant) > 8:
            n_ec = min(len(extra_chant), len(carry))
            fade = np.linspace(0.85, 0.0, n_ec, dtype=np.float32)[:, None]
            carry[:n_ec] += extra_chant[:n_ec] * fade
        b_in[:len(carry)] += carry * 0.85
        combined = np.vstack((a_out, b_in))
        cut_sec = len(a_out) / RATE

    elif actual_style == "space_cut":
        gap_s = int(round(2.0 * beat_a * RATE))
        a_out = seg_a_full.copy()
        declick = min(int(0.018 * RATE), len(a_out))
        if declick > 2:
            a_out[-declick:] *= np.linspace(1.0, 0.0, declick, dtype=np.float32)[:, None]
        space = np.zeros((gap_s, 2), dtype=np.float32)
        wash = _warm_tail(seg_a_full, min(gap_s, int(round(1.6 * beat_a * RATE))), cutoff_hz=2200.0) * 0.55
        space[:len(wash)] = wash
        combined = np.vstack((a_out, space, seg_b_full))
        cut_sec = (len(a_out) + gap_s) / RATE

    elif actual_style == "chant_ramp_shout_drop":
        # Teardrop -> All Of The Lights signature transition:
        #   1. Outgoing Song A gently fades drums/backing over the last 2 bars while keeping the
        #      Soulja Boy chant rock-steady to the barline.
        #   2. Hands off into the 4-measure (8 horn-riff-bar) slow-to-fast All Of The Lights
        #      HornRobot Soulja Boy intro loop accelerating 76.9 -> 142.0 BPM.
        #   3. Mutes the chant dead silent for 0.865s while the real/loud "ALL OF THE LIGHTS!"
        #      singer blasts in the spotlight, then slams straight into Bar 2 of All Of The Lights!
        seg_a_back = (sl(back_a, t_a0, t_a1) * gain_a).astype(np.float32)
        seg_a_lead = (sl(lead_a, t_a0, t_a1) * gain_a).astype(np.float32)
        seg_a_chant = (sl(chant_a, t_a0, t_a1) * gain_a).astype(np.float32)
        n_a = min(len(seg_a_back), len(seg_a_lead), len(seg_a_chant))
        seg_a_back, seg_a_lead, seg_a_chant = seg_a_back[:n_a], seg_a_lead[:n_a], seg_a_chant[:n_a]

        fade_len = min(n_a, int(round(8.0 * beat_a * RATE)))
        a_low, a_hi = oke_mix.split_low_high(seg_a_back, 190.0, RATE)
        env_low = np.ones(n_a, dtype=np.float32)
        env_hi = np.ones(n_a, dtype=np.float32)
        if fade_len > 32:
            u = np.linspace(0.0, 1.0, fade_len, dtype=np.float32)
            ramp_env = 0.5 * (1.0 - np.cos(u * math.pi))
            env_low[-fade_len:] = 1.0 - 0.90 * ramp_env
            env_hi[-fade_len:] = 1.0 - 0.58 * ramp_env
        a_mixed = (a_low * env_low[:, None] + a_hi * env_hi[:, None] + seg_a_lead + seg_a_chant).astype(np.float32)

        bridge, _ = _build_aotl_ramp_shout_bridge(bounce_b, start_bpm=max(40.0, track_a.bpm or 76.923))

        xf1 = min(int(0.014 * RATE), len(a_mixed), len(bridge))
        if xf1 > 4:
            u1 = np.linspace(0.0, 1.0, xf1, dtype=np.float32)[:, None]
            m1 = a_mixed[-xf1:] * np.cos(u1 * 0.5 * math.pi) + bridge[:xf1] * np.sin(u1 * 0.5 * math.pi)
            pre = np.vstack((a_mixed[:-xf1], m1, bridge[xf1:])).astype(np.float32)
        else:
            pre = np.vstack((a_mixed, bridge)).astype(np.float32)

        xf2 = min(int(0.010 * RATE), len(pre), len(seg_b_full))
        if xf2 > 4:
            u2 = np.linspace(0.0, 1.0, xf2, dtype=np.float32)[:, None]
            m2 = pre[-xf2:] * np.cos(u2 * 0.5 * math.pi) + seg_b_full[:xf2] * np.sin(u2 * 0.5 * math.pi)
            combined = np.vstack((pre[:-xf2], m2, seg_b_full[xf2:])).astype(np.float32)
        else:
            combined = np.vstack((pre, seg_b_full)).astype(np.float32)
        cut_sec = len(pre) / RATE

    elif actual_style == "spacious_silence":
        # Generous spacious transition: smooth 2.4s resolve/quiet-down on Song A + 3.0s clean
        # open silence before Song B begins (used before We Found Love's meow chant build,
        # between Always Forever quieting down and Cloud Atlas, and before the closing card!).
        a_out = seg_a_full.copy()
        fo_s = min(len(a_out), int(round((3.4 if track_a.node_id == "always_forever_freek" else 2.2) * RATE)))
        if fo_s > 16:
            u_f = np.linspace(0.0, 1.0, fo_s, dtype=np.float32)[:, None]
            a_out[-fo_s:] *= 0.5 * (1.0 + np.cos(u_f * math.pi))
        gap_sec = 3.2 if track_a.node_id == "always_forever_freek" else 2.8
        gap_s = int(round(gap_sec * RATE))
        space = np.zeros((gap_s, 2), dtype=np.float32)
        b_in = seg_b_full.copy()
        fi_b = min(len(b_in), int(0.018 * RATE))
        if fi_b > 2:
            b_in[:fi_b] *= np.linspace(0.0, 1.0, fi_b, dtype=np.float32)[:, None]
        combined = np.vstack((a_out, space, b_in)).astype(np.float32)
        cut_sec = (len(a_out) + gap_s) / RATE

    elif actual_style == "booty_dry_to_vocoded":
        # Global Deejays -> Always Forever: spacious resolve + 2.0s breath -> 4 exact measures of
        # 100% UNVOCODED dry 'booty booty booty' -> vocoder turns ON at Always Forever Bar 1!
        a_out = seg_a_full.copy()
        fo_a = min(len(a_out), int(1.4 * RATE))
        if fo_a > 8:
            u_a = np.linspace(0.0, 1.0, fo_a, dtype=np.float32)[:, None]
            a_out[-fo_a:] *= 0.5 * (1.0 + np.cos(u_a * math.pi))
        bridge, _ = _build_booty_unvocoded_to_vocoded_bridge(bounce_b)
        b_in = seg_b_full.copy()
        fi_b = min(len(b_in), int(0.012 * RATE))
        if fi_b > 2:
            b_in[:fi_b] *= np.linspace(0.0, 1.0, fi_b, dtype=np.float32)[:, None]
        combined = np.vstack((a_out, bridge, b_in)).astype(np.float32)
        cut_sec = (len(a_out) + len(bridge)) / RATE

    elif actual_style == "kylie_forever_rio_bridge":
        # Blue Monday (Kylie 'forever and ever and ever and ever') -> ATC Rio Funk:
        #   4 exact 4/4 measures gliding 130.4 -> 126.0 BPM:
        #     - Kylie 'and ever' vocal loop across all 4 measures (with dub echo)
        #     - Measures 1..2: Technologic fades out as ATC Rio Funk arps enter
        #     - Measure 3 Beat 1: Beat switches to Carrot Green & Trepanado Rio Funk beat
        #       + stage visualization switches to Rio (theme = rio)!
        #     - Measure 5 Beat 1: Drops straight into ATC Bar 1 (4 exact measures of Rio Funk
        #       intro b1..4 -> 'The kisses' b5 -> 'La la la' b14)!
        bridge, _ = _build_kylie_forever_rio_bridge(bounce_a, bounce_b)
        a_out = seg_a_full.copy()
        b_in = seg_b_full.copy()
        xf1 = min(int(0.012 * RATE), len(a_out), len(bridge))
        if xf1 > 4:
            u1 = np.linspace(0.0, 1.0, xf1, dtype=np.float32)[:, None]
            m1 = a_out[-xf1:] * np.cos(u1 * 0.5 * math.pi) + bridge[:xf1] * np.sin(u1 * 0.5 * math.pi)
            pre = np.vstack((a_out[:-xf1], m1, bridge[xf1:])).astype(np.float32)
        else:
            pre = np.vstack((a_out, bridge)).astype(np.float32)
        xf2 = min(int(0.012 * RATE), len(pre), len(b_in))
        if xf2 > 4:
            u2 = np.linspace(0.0, 1.0, xf2, dtype=np.float32)[:, None]
            m2 = pre[-xf2:] * np.cos(u2 * 0.5 * math.pi) + b_in[:xf2] * np.sin(u2 * 0.5 * math.pi)
            combined = np.vstack((pre[:-xf2], m2, b_in[xf2:])).astype(np.float32)
        else:
            combined = np.vstack((pre, b_in)).astype(np.float32)
        cut_sec = len(pre) / RATE

    elif actual_style == "work_it_hihat_surprise":
        # All Of The Lights -> Stronger transition:
        #   1. If exiting at max (b85), let 2.6s of All Of The Lights' sparse piano outro breathe
        #      and fade softly into the 1.40s break of silence!
        #   2. 8 measures at Stronger's BPM: alternating dry singers ("Work it" L / "Make it" R /
        #      "Do it" L / "Makes us" R) over a simple hi-hat cue with "Harder, better, faster,
        #      stronger" muted — revealing the Daft Punk vocoder as a surprise on Measure 7–8!
        #   3. Drops right at the end of Measure 8 into the real fully unmuted Stronger!
        if track_a.node_id == "all_of_the_lights" and out_bar >= 84 and t_a1 + 2.6 <= track_a.duration:
            piano_tail = (sl(full_a, t_a1, t_a1 + 2.6) * gain_a).astype(np.float32)
            a_out = np.vstack((seg_a_full, piano_tail)).astype(np.float32)
            fo_a = min(len(a_out), int(1.8 * RATE))
        else:
            a_out = seg_a_full.copy()
            fo_a = min(len(a_out), int(0.45 * RATE))
        if fo_a > 8:
            u_a = np.linspace(0.0, 1.0, fo_a, dtype=np.float32)[:, None]
            a_out[-fo_a:] *= 0.5 * (1.0 + np.cos(u_a * math.pi))

        bridge, _, _ = _build_stronger_workit_hihat_bridge(bounce_b)
        b_in = seg_b_full.copy()
        fi_b = min(len(b_in), int(0.010 * RATE))
        if fi_b > 2:
            b_in[:fi_b] *= np.linspace(0.0, 1.0, fi_b, dtype=np.float32)[:, None]
        combined = np.vstack((a_out, bridge, b_in)).astype(np.float32)
        cut_sec = (len(a_out) + len(bridge)) / RATE

    else:  # short_blend (2-bar beat-matched tempo ramp + low-end swap)
        ov = 2
        bpm_b_eff = oke_mix.effective_target_bpm(track_a.bpm, track_b.bpm, rel)
        mid_bpms = [track_a.bpm + (bpm_b_eff - track_a.bpm) * f for f in (0.33, 0.78)]
        durs = [240.0 / max(40.0, b) for b in mid_bpms]

        pre_a = (sl(full_a, t_a0, track_a.bars[idx_a_end - ov + 1].wav_start) * gain_a).astype(np.float32)
        post_b = (sl(full_b, track_b.bars[idx_b_start + ov].wav_start, t_b1) * gain_b).astype(np.float32)

        bars_a_ov = [track_a.bars[idx_a_end - ov + 1 + k].wav_start for k in range(ov)] + [t_a1]
        bars_b_ov = [track_b.bars[idx_b_start + k].wav_start for k in range(ov)] + [track_b.bars[idx_b_start + ov].wav_start]

        wa_back = oke_mix.warp_bar_sequence(back_a * gain_a, bars_a_ov, durs, RATE)
        wa_chant = oke_mix.warp_bar_sequence(chant_a * gain_a, bars_a_ov, durs, RATE)
        wa_lead = oke_mix.warp_bar_sequence(lead_a * gain_a, bars_a_ov, durs, RATE)
        wb_back = oke_mix.warp_bar_sequence(back_b * gain_b, bars_b_ov, durs, RATE)
        wb_chant = oke_mix.warp_bar_sequence(chant_b * gain_b, bars_b_ov, durs, RATE)
        wb_lead = oke_mix.warp_bar_sequence(lead_b * gain_b, bars_b_ov, durs, RATE)

        n_ov = min(len(wa_back), len(wb_back))
        wa_low, wa_hi = oke_mix.split_low_high(wa_back[:n_ov], 160.0, RATE)
        wb_low, wb_hi = oke_mix.split_low_high(wb_back[:n_ov], 160.0, RATE)

        fa_low = oke_mix._fade_curve(n_ov, 0.35, 0.65, fade_in=False)[:, None]
        fb_low = oke_mix._fade_curve(n_ov, 0.35, 0.65, fade_in=True)[:, None]
        fa_hi = oke_mix._fade_curve(n_ov, 0.15, 0.95, fade_in=False)[:, None]
        fb_hi = oke_mix._fade_curve(n_ov, 0.05, 0.85, fade_in=True)[:, None]
        fa_lead = oke_mix._fade_curve(n_ov, 0.0, 0.45, fade_in=False)[:, None]
        fb_lead = oke_mix._fade_curve(n_ov, 0.55, 1.0, fade_in=True)[:, None]

        ov_mix = (
            wa_low * fa_low + wb_low * fb_low
            + wa_hi * fa_hi + wb_hi * fb_hi
            + wa_chant[:n_ov] * fa_hi + wb_chant[:n_ov] * fb_hi
            + wa_lead[:n_ov] * fa_lead + wb_lead[:n_ov] * fb_lead
        ).astype(np.float32)

        combined = np.vstack((pre_a, ov_mix, post_b))
        cut_sec = (len(pre_a) + n_ov * 0.5) / RATE

    # Gentle head/tail fade-in/out & soft limiter
    fade_edge = min(int(0.08 * RATE), len(combined) // 8)
    if fade_edge > 4:
        combined[:fade_edge] *= np.linspace(0.0, 1.0, fade_edge, dtype=np.float32)[:, None]
        combined[-fade_edge:] *= np.linspace(1.0, 0.0, fade_edge, dtype=np.float32)[:, None]
    combined = oke_mix.soft_limit(combined, -1.0)

    with tempfile.TemporaryDirectory(prefix="cue-ex-") as td:
        wav_p = Path(td) / "clip.wav"
        oke_mix.write_wav_float32(wav_p, combined, RATE)
        out_mp3.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(wav_p), "-b:a", "192k", str(out_mp3)],
            check=True,
        )

    return {
        "duration": round(len(combined) / RATE, 2),
        "cut_sec": round(cut_sec, 2),
        "actual_style": actual_style,
    }


def _compact_track_json(tr: cue_points.TrackAnalysis, audio_rel: str, forks: list[dict[str, str]], carry_rel: str = "", hold_rel: str = "", beat_rel: str = "", chant_beat_rel: str = "", callin_rel: str = "", callin_bpm: float = 0.0, ramp_bridge_rel: str = "", ramp_bridge_dur: float = 0.0, ramp_shout_sec: float = 0.0, workit_bridge_rel: str = "", workit_bridge_dur: float = 0.0, workit_vocoder_sec: float = 0.0, kylie_rio_bridge_rel: str = "", kylie_rio_bridge_dur: float = 0.0, kylie_rio_switch_sec: float = 0.0, booty_bridge_rel: str = "", booty_bridge_dur: float = 0.0, booty_dry_sec: float = 0.0) -> dict[str, Any]:
    st_theme, st_label = TRACK_STAGE_THEMES.get(tr.node_id, ("", ""))
    return {
        "id": tr.node_id,
        "title": tr.title,
        "recording_id": tr.recording_id,
        "bpm": tr.bpm,
        "key": tr.key,
        "camelot": tr.camelot,
        "duration": tr.duration,
        "chants": tr.chants,
        "mic_chants": tr.mic_chants,
        "chant_period": tr.chant_period,
        "phrase_phase": tr.phrase_phase,
        "stage_theme": st_theme,
        "stage_theme_label": st_label,
        "audio": audio_rel,
        "bed_audio": f"audio/{tr.node_id}_bed.mp3",
        "arp_audio": f"audio/{tr.node_id}_arp.mp3",
        "carry_audio": carry_rel,
        "hold_audio": hold_rel,
        "beat_audio": beat_rel,
        "chant_beat_audio": chant_beat_rel,
        "callin_audio": callin_rel,
        "callin_bpm": round(callin_bpm, 2) if callin_bpm else tr.bpm,
        "ramp_bridge_audio": ramp_bridge_rel,
        "ramp_bridge_dur": round(ramp_bridge_dur, 3) if ramp_bridge_dur else 0.0,
        "ramp_shout_sec": round(ramp_shout_sec, 3) if ramp_shout_sec else 0.0,
        "workit_bridge_audio": workit_bridge_rel,
        "workit_bridge_dur": round(workit_bridge_dur, 3) if workit_bridge_dur else 0.0,
        "workit_vocoder_sec": round(workit_vocoder_sec, 3) if workit_vocoder_sec else 0.0,
        "kylie_rio_bridge_audio": kylie_rio_bridge_rel,
        "kylie_rio_bridge_dur": round(kylie_rio_bridge_dur, 3) if kylie_rio_bridge_dur else 0.0,
        "kylie_rio_switch_sec": round(kylie_rio_switch_sec, 3) if kylie_rio_switch_sec else 0.0,
        "booty_bridge_audio": booty_bridge_rel,
        "booty_bridge_dur": round(booty_bridge_dur, 3) if booty_bridge_dur else 0.0,
        "booty_dry_sec": round(booty_dry_sec, 3) if booty_dry_sec else 0.0,
        "notes": tr.notes,
        "forks": forks,
        "sections": tr.sections,
        "bars": [
            {
                "b": b.bar,
                "t0": b.wav_start,
                "t1": b.wav_end,
                "bk": b.backing_norm,
                "lo": b.low_norm,
                "ld": b.lead_norm,
                "ch": b.chant_norm,
                "ch1": b.primary_chant_norm,
                "ch2": b.secondary_chant_norm,
                "ac": b.active_chants,
                "sk": b.section_kind,
                "sl": b.section_label,
                "lyr": b.lyric_snippet,
                "mw": int(b.mid_word_cut),
                "p4": int(b.phrase_aligned_4),
                "p8": int(b.phrase_aligned_8),
                "ce": int(b.chant_cycle_end),
                "ni": b.novelty_in,
                "no": b.novelty_out,
                "pk": b.pickup_word,
                "pks": b.pickup_cut_sec,
            }
            for b in tr.bars
        ],
    }


def build_playground(bounces_dir: Path, out_dir: Path) -> None:
    _ensure_split_girls_and_be_a_man(bounces_dir)
    _ensure_atc_extra_intro_bar(bounces_dir)
    _ensure_blue_monday_kylie_mashup(bounces_dir)
    graph_path = _REPO / "examples/continuous-mix/continuous-mix.graph.oke"
    graph = oke_graph.load_graph(graph_path)
    report = oke_graph.audit_graph(graph)

    available_ids = [
        nid for nid in TRACK_FILES
        if (bounces_dir / nid / "full.wav").is_file() and (bounces_dir / nid / "bounce.json").is_file()
    ]
    print(f"Found {len(available_ids)}/{len(TRACK_FILES)} bounced tracks: {', '.join(available_ids)}", flush=True)

    # 1. Analyze every available track + encode full MP3s in parallel
    tracks: dict[str, cue_points.TrackAnalysis] = {}
    carry_rel_by_id: dict[str, str] = {}
    hold_rel_by_id: dict[str, str] = {}
    beat_rel_by_id: dict[str, str] = {}
    chant_beat_rel_by_id: dict[str, str] = {}
    callin_rel_by_id: dict[str, str] = {}
    callin_bpm_by_id: dict[str, float] = {}
    ramp_bridge_rel_by_id: dict[str, str] = {}
    ramp_bridge_dur_by_id: dict[str, float] = {}
    ramp_shout_sec_by_id: dict[str, float] = {}
    workit_bridge_rel_by_id: dict[str, str] = {}
    workit_bridge_dur_by_id: dict[str, float] = {}
    workit_vocoder_sec_by_id: dict[str, float] = {}
    kylie_rio_bridge_rel_by_id: dict[str, str] = {}
    kylie_rio_bridge_dur_by_id: dict[str, float] = {}
    kylie_rio_switch_sec_by_id: dict[str, float] = {}
    booty_bridge_rel_by_id: dict[str, str] = {}
    booty_bridge_dur_by_id: dict[str, float] = {}
    booty_dry_sec_by_id: dict[str, float] = {}
    audio_dir = out_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    def analyze_and_encode(nid: str) -> tuple[str, cue_points.TrackAnalysis, str, str, str, str, str, float, str, float, float, str, float, float, str, float, float, str, float, float]:
        nd = report.nodes.get(nid)
        ov = TRACK_META_OVERRIDES.get(nid, {})
        oke_path = _REPO / "examples/continuous-mix" / TRACK_FILES[nid]
        bdir = bounces_dir / nid
        # Use Blue Monday × Kylie Minogue Classic Mashup bounce when built!
        if nid == "blue_monday" and (bounces_dir / "blue_monday_kylie" / "full.wav").is_file():
            bdir = bounces_dir / "blue_monday_kylie"
        # Use V3 Leading bounce for Teardrop (Soulja Boy TalkBox arp + Now-watch-me Yuuu piano hammer!)
        if nid == "teardrop" and (bounces_dir / "teardrop_v3" / "full.wav").is_file():
            bdir = bounces_dir / "teardrop_v3"
        # Use 10b-no-scrubs-meow.oke (Single Toms cats dating app visualization!)
        if nid == "no_scrubs" and not oke_path.is_file():
            ns_oke = Path("/mnt/storage/holmes-tmp/no_scrubs_meow.oke")
            if ns_oke.is_file():
                oke_path = ns_oke
        # Use funk-beat 4-bar intro Around the World (Carrot Green & Trepanado funk beat + 4b intro!)
        if nid == "around_the_world" and (bounces_dir / "around_the_world_funk" / "full.wav").is_file():
            bdir = bounces_dir / "around_the_world_funk"
        elif nid == "around_the_world" and (bounces_dir / "around_the_world_4b" / "full.wav").is_file():
            bdir = bounces_dir / "around_the_world_4b"
        # Use 4x-repeated HBFS intro Stronger (8 bars of Daft Punk chant before Kanye enters!)
        if nid == "stronger" and (bounces_dir / "stronger_4x" / "full.wav").is_file():
            bdir = bounces_dir / "stronger_4x"
        # Use full-song bounce for Right Here, Right Now (no forced bar-40 pre-end — use cue outs instead!)
        if nid == "right_here_right_now" and (bounces_dir / "right_here_right_now_full" / "full.wav").is_file():
            bdir = bounces_dir / "right_here_right_now_full"
            full_oke = Path("/mnt/storage/holmes-tmp/right_here_right_now_full.oke")
            if full_oke.is_file():
                oke_path = full_oke
        # Use our bounced Wonderwall + Two Weeks early chant tease variant if present!
        if nid == "wonderwall" and (bounces_dir / "wonderwall_twoweeks" / "full.wav").is_file():
            bdir = bounces_dir / "wonderwall_twoweeks"
            if (bounces_dir / "wonderwall_twoweeks.oke").is_file():
                oke_path = bounces_dir / "wonderwall_twoweeks.oke"
        oke_text = oke_path.read_text(encoding="utf-8") if oke_path.is_file() else ""
        chants_list = list(ov.get("chants")) if ("chants" in ov) else (list(nd.chants) if nd else [])
        if nid == "wonderwall" and bdir.name == "wonderwall_twoweeks" and "two-weeks" not in chants_list:
            chants_list.append("two-weeks")
        tr = cue_points.analyze_bounced_track(
            nid,
            str(ov.get("title") or (nd.label if nd else nid)),
            bdir,
            oke_text=oke_text,
            chants=chants_list,
            key_hint=str(ov.get("key") or (nd.key or "" if nd else "")),
            notes=str(ov.get("notes") or (nd.notes if nd else "")),
        )
        dry_lead_mics = cue_points.parse_dry_lead_mics(oke_text) if oke_text else set()
        force_gated = (nid in cue_points.LYRIC_GATE_LEAD_TRACKS) or (nid == "be_a_man") or (bdir.name in ("blue_monday_kylie", "wonderwall_twoweeks", "right_here_right_now_full", "around_the_world_4b", "around_the_world_funk", "around_the_world_intro", "stronger_4x", "teardrop_v3", "all_of_the_lights", "die_hard", "strange_days_rhrn", "long_drive", "global_deejays", "cloud_atlas", "last_song_card"))
        force_stems = force_gated or bool(dry_lead_mics) or (nid in ("girls", "be_a_man", "no_scrubs", "teardrop", "all_of_the_lights", "die_hard", "strange_days_rhrn", "long_drive", "global_deejays", "cloud_atlas", "last_song_card"))
        full_st, back_st, lead_st, chant_st = _read_stereo_stems(bdir, nid, oke_text=oke_text)
        n_st = min(len(back_st), len(lead_st), len(chant_st))
        bed_st = oke_mix.soft_limit((back_st[:n_st] + lead_st[:n_st]).astype(np.float32), -0.5)
        arp_st = oke_mix.soft_limit(chant_st[:n_st].astype(np.float32), -0.5)
        if force_gated:
            _encode_wav_array_mp3(full_st, audio_dir / f"{nid}.mp3", bitrate="160k", force=True)
        else:
            _encode_mp3(bdir / "full.wav", audio_dir / f"{nid}.mp3", bitrate="160k")
        _encode_wav_array_mp3(bed_st, audio_dir / f"{nid}_bed.mp3", bitrate="128k", force=force_stems)
        _encode_wav_array_mp3(arp_st, audio_dir / f"{nid}_arp.mp3", bitrate="128k", force=force_stems)

        # Export an unvocoded two-singer dry carry stem for tracks with a dry/crowd chant
        # (e.g. Right Here, Right Now bars 34..40 "Right here, right now" on mic-A.wav) so the
        # live browser playground can carry the exact unvocoded chant across Song B's intro!
        carry_rel = ""
        if nid == "right_here_right_now" and len(tr.bars) >= 40:
            b34 = tr.bar_by_num(34)
            b40 = tr.bar_by_num(40)
            if b34 and b40:
                i0 = max(0, min(len(lead_st) - 1, int(round(b34.wav_start * RATE))))
                i1 = max(i0 + 1, min(len(lead_st), int(round(b40.wav_end * RATE))))
                seg = lead_st[i0:i1]
                if len(seg) > RATE and cue_points._rms_db(seg.mean(axis=1)) > -32.0:
                    mono_c = seg.mean(axis=1)
                    shift_s = int(0.014 * RATE)
                    s2 = np.concatenate((np.zeros(shift_s, dtype=np.float32), mono_c[:-shift_s])) if len(mono_c) > shift_s else mono_c
                    sos_hp = signal.butter(2, min(0.42, 180.0 / (0.5 * RATE)), btype="highpass", output="sos")
                    s1_hp = signal.sosfilt(sos_hp, mono_c.astype(np.float64)).astype(np.float32)
                    s2_hp = signal.sosfilt(sos_hp, s2.astype(np.float64)).astype(np.float32)
                    duet = oke_mix.soft_limit(
                        np.column_stack((0.82 * s1_hp + 0.30 * s2_hp, 0.30 * s1_hp + 0.82 * s2_hp)).astype(np.float32),
                        -0.5,
                    )
                    _encode_wav_array_mp3(duet, audio_dir / f"{nid}_carry.mp3", bitrate="128k", force=True)
                    carry_rel = f"audio/{nid}_carry.mp3"
        elif len(tr.bars) >= 8 and tr.bars[-1].lead_active and tr.bars[-1].primary_chant_norm < 0.14:
            c_start_idx = max(0, len(tr.bars) - 8)
            while c_start_idx < len(tr.bars) - 2 and not tr.bars[c_start_idx].lead_active:
                c_start_idx += 1
            i0 = max(0, min(len(lead_st) - 1, int(round(tr.bars[c_start_idx].wav_start * RATE))))
            i1 = max(i0 + 1, min(len(lead_st), int(round(tr.bars[-1].wav_end * RATE))))
            seg = lead_st[i0:i1]
            if len(seg) > RATE and cue_points._rms_db(seg.mean(axis=1)) > -32.0:
                mono_c = seg.mean(axis=1)
                shift_s = int(0.014 * RATE)
                s2 = np.concatenate((np.zeros(shift_s, dtype=np.float32), mono_c[:-shift_s])) if len(mono_c) > shift_s else mono_c
                sos_hp = signal.butter(2, min(0.42, 180.0 / (0.5 * RATE)), btype="highpass", output="sos")
                s1_hp = signal.sosfilt(sos_hp, mono_c.astype(np.float64)).astype(np.float32)
                s2_hp = signal.sosfilt(sos_hp, s2.astype(np.float64)).astype(np.float32)
                duet = oke_mix.soft_limit(
                    np.column_stack((0.82 * s1_hp + 0.30 * s2_hp, 0.30 * s1_hp + 0.82 * s2_hp)).astype(np.float32),
                    -0.5,
                )
                _encode_wav_array_mp3(duet, audio_dir / f"{nid}_carry.mp3", bitrate="128k", force=True)
                carry_rel = f"audio/{nid}_carry.mp3"

        # Export an artificially sustained final vocal note hold stem (e.g. Be a Man's "MOOOOOON"
        # held across silence into Stronger's Daft Punk chant) for live browser `vocal_hold` playback!
        hold_rel = ""
        last_v = next((b for b in reversed(tr.bars) if b.lead_norm >= 0.70 and b.lyric_snippet), None)
        if last_v is not None and (nid == "be_a_man" or last_v.lead_tail_db > -20.0):
            held_vox, _ = _synthesize_vocal_hold(lead_st, last_v.wav_start, last_v.wav_end, dur_sec=3.8)
            if len(held_vox) > RATE and cue_points._rms_db(held_vox.mean(axis=1)) > -36.0:
                _encode_wav_array_mp3(oke_mix.soft_limit(held_vox, -0.5), audio_dir / f"{nid}_hold.mp3", bitrate="128k", force=(nid == "be_a_man"))
                hold_rel = f"audio/{nid}_hold.mp3"

        # Export 1-bar isolated drum loop (`_beat.mp3`) for `prev_beat_loop` & `next_beat_loop`
        # AND chant-source drum loop (`_chant_beat.mp3`) for `chant_beat_loop`!
        beat_rel = ""
        if nid in ("around_the_world", "around_the_world_intro") and Path("/mnt/storage/holmes-tmp/atc-ref/funk_drums_1b_126.wav").is_file():
            b_loop, _ = oke_mix.read_wav_stereo(Path("/mnt/storage/holmes-tmp/atc-ref/funk_drums_1b_126.wav"))
            _encode_wav_array_mp3(b_loop, audio_dir / f"{nid}_beat.mp3", bitrate="128k", force=True)
            beat_rel = f"audio/{nid}_beat.mp3"
        else:
            heavy_b = next((b for b in tr.bars if b.low_norm >= 0.75 and b.bar >= 4), None)
            if heavy_b is not None:
                b_loop = _extract_isolated_drum_bar(tr.recording_id, heavy_b.rec_start, heavy_b.rec_end)
                if b_loop is not None:
                    rms_b = float(np.sqrt(np.mean(np.square(b_loop.mean(axis=1).astype(np.float64)))))
                    if rms_b > 1e-4:
                        b_loop = oke_mix.soft_limit((b_loop * (0.14 / rms_b)).astype(np.float32), -0.8)
                        _encode_wav_array_mp3(b_loop, audio_dir / f"{nid}_beat.mp3", bitrate="128k")
                        beat_rel = f"audio/{nid}_beat.mp3"
        chant_beat_rel = ""
        cb_loop = _extract_chant_source_drum_bar(oke_text)
        if cb_loop is not None:
            # Warp chant-source 1-bar drum loop directly to this track's exact 1-bar duration!
            bar_dur_t = 240.0 / max(40.0, tr.bpm or 120.0)
            cb_warped = oke_mix.warp_bar_sequence(cb_loop, [0.0, len(cb_loop) / RATE], [bar_dur_t], RATE)
            rms_c = float(np.sqrt(np.mean(np.square(cb_warped.mean(axis=1).astype(np.float64)))))
            if rms_c > 1e-4:
                cb_warped = oke_mix.soft_limit((cb_warped * (0.14 / rms_c)).astype(np.float32), -0.8)
                _encode_wav_array_mp3(cb_warped, audio_dir / f"{nid}_chant_beat.mp3", bitrate="128k")
                chant_beat_rel = f"audio/{nid}_chant_beat.mp3"

        callin_rel = ""
        callin_bpm = float(tr.bpm or 120.0)
        dry_ci, dry_ci_bpm = _extract_unvocoded_callin_chant(nid, oke_text, tr)
        if dry_ci is not None:
            _encode_wav_array_mp3(dry_ci, audio_dir / f"{nid}_callin.mp3", bitrate="128k", force=True)
            callin_rel = f"audio/{nid}_callin.mp3"
            callin_bpm = dry_ci_bpm

        ramp_bridge_rel = ""
        ramp_bridge_dur = 0.0
        ramp_shout_sec = 0.0
        if nid == "all_of_the_lights":
            bridge_wav, shout_s = _build_aotl_ramp_shout_bridge(bdir, start_bpm=76.923)
            _encode_wav_array_mp3(bridge_wav, audio_dir / f"{nid}_ramp_bridge.mp3", bitrate="160k", force=True)
            ramp_bridge_rel = f"audio/{nid}_ramp_bridge.mp3"
            ramp_bridge_dur = round(len(bridge_wav) / RATE, 4)
            ramp_shout_sec = shout_s

        workit_bridge_rel = ""
        workit_bridge_dur = 0.0
        workit_vocoder_sec = 0.0
        if nid == "stronger":
            wi_wav, _, wi_voc_s = _build_stronger_workit_hihat_bridge(bdir)
            _encode_wav_array_mp3(wi_wav, audio_dir / f"{nid}_workit_bridge.mp3", bitrate="160k", force=True)
            workit_bridge_rel = f"audio/{nid}_workit_bridge.mp3"
            workit_bridge_dur = round(len(wi_wav) / RATE, 4)
            workit_vocoder_sec = wi_voc_s

        kylie_rio_bridge_rel = ""
        kylie_rio_bridge_dur = 0.0
        kylie_rio_switch_sec = 0.0
        if nid == "around_the_world":
            bm_src = (bounces_dir / "blue_monday_kylie") if (bounces_dir / "blue_monday_kylie" / "full.wav").is_file() else (bounces_dir / "blue_monday")
            if (bm_src / "full.wav").is_file():
                kr_wav, kr_sw = _build_kylie_forever_rio_bridge(bm_src, bdir)
                _encode_wav_array_mp3(kr_wav, audio_dir / f"{nid}_kylie_rio_bridge.mp3", bitrate="160k", force=True)
                kylie_rio_bridge_rel = f"audio/{nid}_kylie_rio_bridge.mp3"
                kylie_rio_bridge_dur = round(len(kr_wav) / RATE, 4)
                kylie_rio_switch_sec = kr_sw

        booty_bridge_rel = ""
        booty_bridge_dur = 0.0
        booty_dry_sec = 0.0
        if nid == "always_forever_freek":
            bt_wav, bt_dry_s = _build_booty_unvocoded_to_vocoded_bridge(bdir)
            _encode_wav_array_mp3(bt_wav, audio_dir / f"{nid}_booty_bridge.mp3", bitrate="160k", force=True)
            booty_bridge_rel = f"audio/{nid}_booty_bridge.mp3"
            booty_bridge_dur = round(len(bt_wav) / RATE, 4)
            booty_dry_sec = bt_dry_s

        return nid, tr, carry_rel, hold_rel, beat_rel, chant_beat_rel, callin_rel, callin_bpm, ramp_bridge_rel, ramp_bridge_dur, ramp_shout_sec, workit_bridge_rel, workit_bridge_dur, workit_vocoder_sec, kylie_rio_bridge_rel, kylie_rio_bridge_dur, kylie_rio_switch_sec, booty_bridge_rel, booty_bridge_dur, booty_dry_sec

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        for nid, tr, carry_rel, hold_rel, beat_rel, chant_beat_rel, callin_rel, callin_bpm, ramp_bridge_rel, ramp_bridge_dur, ramp_shout_sec, workit_bridge_rel, workit_bridge_dur, workit_vocoder_sec, kylie_rio_bridge_rel, kylie_rio_bridge_dur, kylie_rio_switch_sec, booty_bridge_rel, booty_bridge_dur, booty_dry_sec in ex.map(analyze_and_encode, available_ids):
            tracks[nid] = tr
            carry_rel_by_id[nid] = carry_rel
            hold_rel_by_id[nid] = hold_rel
            beat_rel_by_id[nid] = beat_rel
            chant_beat_rel_by_id[nid] = chant_beat_rel
            callin_rel_by_id[nid] = callin_rel
            callin_bpm_by_id[nid] = callin_bpm
            ramp_bridge_rel_by_id[nid] = ramp_bridge_rel
            ramp_bridge_dur_by_id[nid] = ramp_bridge_dur
            ramp_shout_sec_by_id[nid] = ramp_shout_sec
            workit_bridge_rel_by_id[nid] = workit_bridge_rel
            workit_bridge_dur_by_id[nid] = workit_bridge_dur
            workit_vocoder_sec_by_id[nid] = workit_vocoder_sec
            kylie_rio_bridge_rel_by_id[nid] = kylie_rio_bridge_rel
            kylie_rio_bridge_dur_by_id[nid] = kylie_rio_bridge_dur
            kylie_rio_switch_sec_by_id[nid] = kylie_rio_switch_sec
            booty_bridge_rel_by_id[nid] = booty_bridge_rel
            booty_bridge_dur_by_id[nid] = booty_bridge_dur
            booty_dry_sec_by_id[nid] = booty_dry_sec
            print(
                f"  analyzed {nid:22s} bpm={tr.bpm:5.1f} key={tr.key:12s} ({tr.camelot:3s}) "
                f"bars={len(tr.bars):3d} sections={len(tr.sections):2d} chant_per={tr.chant_period}",
                flush=True,
            )

    # 2. Collect all directed pairs (from graph edges + curated sets, remapping girls_be_a_man -> girls / be_a_man)
    pairs: set[tuple[str, str]] = set()
    forks_by_node: dict[str, list[dict[str, str]]] = {nid: [] for nid in available_ids}
    for e in graph.edges:
        src = "be_a_man" if e.source == "girls_be_a_man" else e.source
        dst = "girls" if e.target == "girls_be_a_man" else e.target
        if src in tracks and dst in tracks:
            pairs.add((src, dst))
            forks_by_node[src].append({
                "target": dst,
                "label": e.label or tracks[dst].title,
                "default": e.default,
                "feel": e.feel,
            })
    # Also wire girls -> be_a_man (default) and girls -> stronger (optional fork)
    if "girls" in tracks and "be_a_man" in tracks:
        pairs.add(("girls", "be_a_man"))
        forks_by_node["girls"].insert(0, {
            "target": "be_a_man",
            "label": tracks["be_a_man"].title,
            "default": True,
            "feel": "cut",
        })
        if "stronger" in tracks:
            pairs.add(("girls", "stronger"))
            forks_by_node["girls"].append({
                "target": "stronger",
                "label": tracks["stronger"].title,
                "default": False,
                "feel": "cut",
            })
    for cset in CURATED_SETS:
        nodes = [n for n in cset["nodes"] if n in tracks]
        for a, b in zip(nodes, nodes[1:]):
            pairs.add((a, b))
            if not any(f["target"] == b for f in forks_by_node[a]):
                forks_by_node[a].append({
                    "target": b,
                    "label": tracks[b].title,
                    "default": len(forks_by_node[a]) == 0,
                    "feel": "cut",
                })
        # Also allow wrapping from last song back to opener
        if len(nodes) >= 2:
            pairs.add((nodes[-1], nodes[0]))

    # Ensure key showcase/fork pairs stay in `plans` even when reordered in mainline_classic
    for extra_a, extra_b in (
        ("all_of_the_lights", "stronger"),
        ("be_a_man", "stronger"),
        ("be_a_man", "teardrop"),
        ("teardrop", "all_of_the_lights"),
        ("around_the_world", "girls"),
        ("around_the_world", "stronger"),
        ("stronger", "doin_it_right"),
        ("wonderwall", "long_drive"),
        ("wonderwall", "two_weeks"),
        ("we_found_love", "no_scrubs"),
        ("no_scrubs", "always_forever_freek"),
        ("we_found_love", "always_forever_freek"),
        ("no_scrubs", "we_found_love"),
        ("we_found_love", "global_deejays"),
        ("global_deejays", "always_forever_freek"),
        ("always_forever_freek", "cloud_atlas"),
        ("cloud_atlas", "last_song_card"),
        ("die_hard", "strange_days_rhrn"),
        ("strange_days_rhrn", "sweet_dreams"),
    ):
        if extra_a in tracks and extra_b in tracks:
            pairs.add((extra_a, extra_b))

    # 3. Compute PairCuePlan for EVERY strategy x EVERY pair, plus standalone Cue-In per track
    plans: dict[str, dict[str, Any]] = {sid: {} for sid in cue_points.STRATEGIES}
    standalone_ins: dict[str, dict[str, Any]] = {sid: {} for sid in cue_points.STRATEGIES}

    for sid in cue_points.STRATEGIES:
        for nid, tr in tracks.items():
            ins = cue_points.select_cue_ins(tr, sid)
            standalone_ins[sid][nid] = [c.to_dict() for c in ins]
        for a, b in sorted(pairs):
            plan = cue_points.plan_transition(tracks[a], tracks[b], sid)
            plans[sid][f"{a}->{b}"] = plan.to_dict()

    # 4. Render curated Strategy & Style Showcase transition clips (real stem audio!)
    showcase_specs: list[dict[str, Any]] = [
        # New Setlist Signature Transitions (Die Hard -> Strange Days -> Blue Monday × Kylie -> Rio Funk -> Stronger -> Doin' It Right dry call-in -> Wonderwall -> Long Drive!)
        {
            "id": "strat-bm-kylie-forever-rio-atc",
            "group": "strategies",
            "title": "Blue Monday × Kylie ('Forever & Ever' b140) → 4-Bar 'And Ever' Loop + Rio Funk Beat & Visuals Switch → ATC (b1..4 → 'The kisses')",
            "src": "blue_monday", "dst": "around_the_world",
            "strategy": "chant_bridge", "slot": "max", "style": "kylie_forever_rio_bridge",
            "override_out_bar": 140, "override_in_bar": 1,
            "override_bars_before": 6, "override_bars_after": 8,
            "highlight": "Classic Blue Monday × Kylie Minogue mashup ('La la la' starts right after Blue Monday Verse 1!) exiting on 'forever and ever and ever and ever' (b140) — looping 'and ever' cleanly across 4 exact 4/4 measures as Technologic swaps to ATC Rio Funk arps (M1–2) and the beat switches to the Carrot Green & Trepanado Rio Funk beat + Rio visuals (theme = rio, M3–4), dropping straight into ATC's 4-measure Rio Funk intro (b1..4 → 'The kisses' b5 → 'La la la' b14)!",
        },
        {
            "id": "strat-stronger-doinitright-dry-callin",
            "group": "strategies",
            "title": "Stronger → Doin' It Right (4 Measures UNTUNED/DRY 'Doin' It Right' Chant → Tuned Vocoder Turns ON at Beat 1!)",
            "src": "stronger", "dst": "doin_it_right",
            "strategy": "chant_bridge", "slot": "main", "style": "next_chant_call_in",
            "override_out_bar": 97, "override_in_bar": 3,
            "override_bars_before": 6, "override_bars_after": 6,
            "highlight": "Stronger moved right between ATC and Doin' It Right! Starts the 'Doin' it right / Everybody will be dancing' chant 4 exact measures before Stronger ends with 100% DRY, UNTUNED singers (zero vocoder/autotune!) to give singers time, then snaps into Doin' It Right Bar 3 where the tuned Daft Punk vocoder switches ON!",
        },
        {
            "id": "strat-wonderwall-longdrive",
            "group": "strategies",
            "title": "Wonderwall → Skrillex Long Drive (Wonderwall Causal 808 Carry!)",
            "src": "wonderwall", "dst": "long_drive",
            "strategy": "chant_bridge", "slot": "max", "style": "clean_cut",
            "override_in_bar": 2,
            "override_bars_before": 4, "override_bars_after": 8,
            "highlight": "Wonderwall hands straight off into Skrillex — With You, Friends (Long Drive) · Wonderwall 808 (1-Camelot-step V → I resolution, Bars 1..16 real Wonderwall Causal 808 vocal chops)!",
        },
        {
            "id": "strat-strangedays-sweet",
            "group": "strategies",
            "title": "Strange Days × Right Here, Right Now (4-Bar Technologic Build b27..30) → Sweet Dreams (125 BPM Lock!)",
            "src": "strange_days_rhrn", "dst": "sweet_dreams",
            "strategy": "chant_bridge", "slot": "max", "style": "clean_cut",
            "override_out_bar": 30, "override_in_bar": 2,
            "override_bars_before": 6, "override_bars_after": 6,
            "highlight": "Follows Die Hard opener: Strange Days dialogue over muffled pad strings -> 4 bars looping 'Right here, right now' -> 4-bar Technologic rising build (b27..30) slamming straight into Sweet Dreams at exact 125.0 BPM!",
        },
        {
            "id": "strat-noscrubs-silence-wfl-meow",
            "group": "strategies",
            "title": "No Scrubs (Meow Formants Whole Song · Single Toms) → Spacious Silence → We Found Love Meow Chant Build!",
            "src": "no_scrubs", "dst": "we_found_love",
            "strategy": "chant_bridge", "slot": "max", "style": "spacious_silence",
            "override_in_bar": 2, "override_bars_before": 4, "override_bars_after": 10,
            "highlight": "Plays the whole TLC No Scrubs Cat Meow formants version (Single Toms cats dating app visualization!), gives spacious silence, then lets We Found Love's kitten meow chant build from scratch at Bar 2!",
        },
        {
            "id": "strat-wfl-global-deejays-meow",
            "group": "strategies",
            "title": "We Found Love → Spacious Breath → Global Deejays (Meow Chant Bassline · World Cities Sideshow!)",
            "src": "we_found_love", "dst": "global_deejays",
            "strategy": "chant_bridge", "slot": "main", "style": "spacious_silence",
            "override_in_bar": 1, "override_bars_before": 4, "override_bars_after": 10,
            "highlight": "Spacious transition from We Found Love into Global Deejays — The Sound of San Francisco (exact 130.4 BPM) with a kitten meow chant bassline and the Sideshow world cities visualization!",
        },
        {
            "id": "strat-global-booty-dry-always",
            "group": "strategies",
            "title": "Global Deejays → Spacious Breath → 4 Measures UNVOCODED 'Booty Booty Booty' → Vocoded Always Forever!",
            "src": "global_deejays", "dst": "always_forever_freek",
            "strategy": "chant_bridge", "slot": "max", "style": "booty_dry_to_vocoded",
            "override_in_bar": 1, "override_bars_before": 4, "override_bars_after": 8,
            "highlight": "Spacious breath after Global Deejays, then 4 exact 4/4 measures of 100% UNVOCODED dry 'booty booty booty' before turning the vocoder ON and starting Always Forever x Freek-A-Leek on Beat 1!",
        },
        {
            "id": "strat-always-silence-cloud-atlas",
            "group": "strategies",
            "title": "Always Forever Quiets Down → Spacious Silence → Cloud Atlas (Laserdisc + 'We gon\\' make it through'!)",
            "src": "always_forever_freek", "dst": "cloud_atlas",
            "strategy": "chant_bridge", "slot": "max", "style": "spacious_silence",
            "override_in_bar": 1, "override_bars_before": 4, "override_bars_after": 6,
            "highlight": "Always Forever quiets down smoothly into spacious silence before Cloud Atlas's bilingual laserdisc scene begins (ending on Mic D 'We gon\\' make it through' -> pure black closing card)!",
        },
        # Group A: Strategy comparisons on iconic Continuous Mix seams
        {
            "id": "strat-rhrn-carry-sweet",
            "group": "strategies",
            "title": "Carry Chant Into Intro (2 Singers 'Right here, right now' → Window/Wall b10) · RHRN → Sweet Dreams",
            "src": "right_here_right_now", "dst": "sweet_dreams",
            "strategy": "chant_bridge", "slot": "early", "style": "carry_prev_chant",
            "override_out_bar": 40, "override_in_bar": 2,
            "override_bars_after": 12,
            "highlight": "Full Right Here, Right Now ingested (use Early b40 or ride the full song!): two panned singers carry unvocoded 'Right here, right now' straight across Sweet Dreams' opening 8-bar synth arp (b2..9), stopping cleanly on bar 10 right as 'To the window, to the wall' hits!",
        },
        {
            "id": "strat-arp-reentry-sweet-blue",
            "group": "strategies",
            "title": "Arp Re-Entry (Early, b37) → Blue Monday Singers (b73)",
            "src": "sweet_dreams", "dst": "blue_monday",
            "strategy": "arp_reentry", "slot": "early", "style": "drum_fade_arp_cut",
            "highlight": "Early compositional cut right when Sweet Dreams' arp returns at bar 38 after the first post-chorus Window/Wall (b32..37): gently fades drums while keeping the chant/arp steady, then cuts cleanly onto Blue Monday's singers ('How does it feel')!",
        },
        {
            "id": "strat-arp-reentry-sweet115-blue73",
            "group": "strategies",
            "title": "Arp Re-Entry (After 5th Window/Wall, b115) → Blue Monday Singers (b73)",
            "src": "sweet_dreams", "dst": "blue_monday",
            "strategy": "arp_reentry", "slot": "main", "style": "drum_fade_arp_cut",
            "highlight": "Let-it-ride compositional cut right when Sweet Dreams' arp returns at bar 116 after the 5th Window/Wall part (b110..115): fades drums, keeps arp steady, clean cut straight into Blue Monday's singers!",
        },
        {
            "id": "strat-arp-steady-sweet41-blue73",
            "group": "strategies",
            "title": "Steady Arp 4-Bar Drum-Fade (b41) → Blue Monday Singers (b73)",
            "src": "sweet_dreams", "dst": "blue_monday",
            "strategy": "arp_reentry", "slot": "early", "style": "drum_fade_arp_cut",
            "override_out_bar": 41, "override_in_bar": 73,
            "highlight": "Alternate take: lets Sweet Dreams' returning arp run 4 bars (b38..41) while fading drums down and keeping the arp rock-steady, then makes a clean arp cut right into 'How does it feel'!",
        },
        {
            "id": "strat-bm-atc-funk-intro",
            "group": "strategies",
            "title": "Blue Monday (b108) → Around the World Funk Tease Intro (Interchanged Notes → Beat Drop-Out True Riff Reveal!)",
            "src": "blue_monday", "dst": "around_the_world_intro",
            "strategy": "chant_bridge", "slot": "early", "style": "clean_cut",
            "override_out_bar": 108, "override_in_bar": 9, "override_bars_after": 16,
            "highlight": "Standalone Carrot Green & Trepanado funk tease intro! Enters on the interchanged-notes funk groove (b9..16), then AT BAR 17 THE BEAT COMPLETELY DROPS OUT as the un-switched true ATC riff blooms solo (b17..20), then the funk beat slams back in (b21..24)!",
        },
        {
            "id": "style-atc-drag-beaman-beat",
            "group": "styles",
            "title": "Style A/B: Next Song Beat Drag-In · Around the World (Funk Beat Outro) → Be a Man (Pon de Floor Beat Drag!)",
            "src": "around_the_world", "dst": "be_a_man",
            "strategy": "chant_bridge", "slot": "max", "style": "next_beat_loop",
            "override_out_bar": 114, "override_in_bar": 1,
            "highlight": "New transition style #13! Around the World rides the Carrot Green funk beat across the song, then drags Be a Man / Pon de Floor's beat smoothly across the final 4-bar outro right into Be a Man bar 1!",
        },
        {
            "id": "strat-bm-b108-atc",
            "group": "strategies",
            "title": "Blue Monday Out A (b108 · right after Verse 1 'today' + 2b loop finish) → Around the World (b2)",
            "src": "blue_monday", "dst": "around_the_world",
            "strategy": "chant_bridge", "slot": "early", "style": "drum_fade_arp_cut",
            "override_out_bar": 108, "override_in_bar": 1,
            "highlight": "Early velocity out (saves ~55% of song): finishes the exact 4-bar Technologic loop right after Verse 1's 'today' (b105..108, pos 4/4) and cuts cleanly into Around the World's full 4-measure Milkshake intro (b1..4) before 'The kisses'!",
        },
        {
            "id": "strat-bm-early-atc",
            "group": "strategies",
            "title": "Blue Monday × Kylie Mid Out (b116 · right after Kylie's 8-bar 'La la la'!) → Around the World (b1 · 4-Bar Intro)",
            "src": "blue_monday", "dst": "around_the_world",
            "strategy": "arp_reentry", "slot": "mid", "style": "drum_fade_arp_cut",
            "override_out_bar": 116, "override_in_bar": 1,
            "highlight": "Exits right after Kylie's 8-bar 'La la la, la la la la la' classic mashup section (b109..116, exact 4-bar hypermeasure) into Around the World's full 4-measure Rio Funk intro (b1..4)!",
        },
        {
            "id": "strat-bm-cold-atc",
            "group": "strategies",
            "title": "Blue Monday × Kylie Full Mashup Out (b140 · 'Forever & Ever') → Around the World (b1 · 4-Bar Intro)",
            "src": "blue_monday", "dst": "around_the_world",
            "strategy": "vocal_breath", "slot": "max", "style": "kylie_forever_rio_bridge",
            "override_out_bar": 140, "override_in_bar": 1,
            "highlight": "Full Blue Monday × Kylie mashup arc riding through 'La la la' -> 'I just can't get you out of my head' -> 'Won't you stay / Forever and ever and ever and ever' (b140), carrying 'and ever' across the chant swap & Rio Funk beat/visuals switch into ATC!",
        },
        {
            "id": "strat-lalala-main-fade-girls",
            "group": "strategies",
            "title": "La La La Mid Out (b73 · Exact 4-Bar Post-Chorus 2 Structural Fade!) → Girls",
            "src": "around_the_world", "dst": "girls",
            "strategy": "chant_bridge", "slot": "mid", "style": "drum_fade_arp_cut",
            "override_out_bar": 73,
            "highlight": "Exits cleanly on the exact 4-bar structural point after Chorus 2 (b70..73, pure Milkshake arp fade) — 3 bars earlier than off-grid b76 so it never wanders into no-man's-land!",
        },
        {
            "id": "strat-girls-drop-beaman",
            "group": "strategies",
            "title": "Early Out Girls (b57 + 'Pon de floor! Anywhere!' Chant Call-In) → Be a Man (b1)",
            "src": "girls", "dst": "be_a_man",
            "strategy": "arp_reentry", "slot": "early", "style": "next_chant_call_in",
            "override_out_bar": 57, "override_in_bar": 1,
            "highlight": "Drags Be a Man's 'Pon de floor! Anywhere!' marching-snare chant right across Beyoncé's Chorus 3 snare build (b54..57) so the chant carries straight into Be a Man's 4-bar key pivot (b1..4) → 'Let's get down to business'!",
        },
        {
            "id": "strat-girls-preverse3-beaman",
            "group": "strategies",
            "title": "Early Out Girls (b65 Pre-Verse 3) → Be a Man (b1 Marching Snare)",
            "src": "girls", "dst": "be_a_man",
            "strategy": "chant_bridge", "slot": "early", "style": "drum_fade_arp_cut",
            "override_out_bar": 65, "override_in_bar": 1,
            "highlight": "Exit Girls right before Verse 3 (b65, 'It's' pickup erased, saves 44% of Girls) straight into Be a Man's 4-bar marching snare build (b1) without skipping Mulan!",
        },
        {
            "id": "strat-beaman-callin-stronger",
            "group": "strategies",
            "title": "Project Chant Into Previous Song + 4× HBFS Intro · Be a Man → Stronger",
            "src": "be_a_man", "dst": "stronger",
            "strategy": "chant_bridge", "slot": "early", "style": "next_chant_call_in",
            "override_bars_after": 10,
            "highlight": "Projects Stronger's clean Daft Punk 'Work it, make it, do it, makes us / Harder, better, faster, stronger' chant into Be a Man's final 4 bars, then drops straight into Stronger's 4× repeated HBFS intro (8 full bars) so singers lock in before Kanye enters!",
        },
        {
            "id": "strat-beaman-early-stronger",
            "group": "strategies",
            "title": "Be a Man Early Out (After Chorus 1 'Be a man!') → Stronger (4× HBFS Intro)",
            "src": "be_a_man", "dst": "stronger",
            "strategy": "chant_bridge", "slot": "early", "style": "drum_fade_arp_cut",
            "highlight": "Standalone Be a Man early exit right after Chorus 1 ('Be a man!') straight into Kanye Stronger's 4× repeated Harder Better Faster Stronger intro!",
        },
        {
            "id": "strat-beaman-moon-hold-stronger",
            "group": "strategies",
            "title": "Vocal Note Hold ('MOOOOOON' Held Across Silence → Daft Punk Chant!) · Be a Man → Stronger",
            "src": "be_a_man", "dst": "stronger",
            "strategy": "chant_bridge", "slot": "max", "style": "vocal_hold",
            "override_out_bar": 90, "override_in_bar": 2,
            "highlight": "New transition style! Artificially holds Donny Osmond's final Ab4 'MOOOOOON' cleanly across the orchestral silence pocket right into Stronger's opening Daft Punk 'Work it harder' chant!",
        },
        {
            "id": "strat-beaman-teardrop-callin",
            "group": "strategies",
            "title": "Be a Man (b54 Early Out · Space Breath) → Teardrop Full Epic Massive Attack Start (b2 Heartbeat → b6..12 Soulja Boy Arp Fade-In → b16 Yuuu!)",
            "src": "be_a_man", "dst": "teardrop",
            "strategy": "chant_bridge", "slot": "early", "style": "space_cut",
            "override_out_bar": 54, "override_in_bar": 2,
            "override_bars_before": 4, "override_bars_after": 16,
            "highlight": "Unhurried epic Massive Attack start! Exits Be a Man after Chorus 5 (b54) with a clean 2-beat breath pocket straight into Teardrop Bar 2's iconic heartbeat kick & bass (b2..5), then fades the Soulja Boy TalkBox arp in slowly over 6 bars (b6..12) just like the real harpsichord before the Bar 16 'Now watch me → Yuuu' piano hammer slams in!",
        },
        {
            "id": "strat-beaman-moon-teardrop",
            "group": "strategies",
            "title": "Be a Man (b90 'MOOOOOON' Hold) → Teardrop Full Epic Massive Attack Start (b2 Heartbeat → b6..12 Soulja Boy Arp Fade-In!)",
            "src": "be_a_man", "dst": "teardrop",
            "strategy": "chant_bridge", "slot": "max", "style": "vocal_hold",
            "override_out_bar": 90, "override_in_bar": 2,
            "override_bars_before": 4, "override_bars_after": 16,
            "highlight": "Rides all of Be a Man through the final 'MOOOOOON' button chord (b90), floating Donny's held note right over Teardrop Bar 2's sparse Massive Attack heartbeat intro (b2..5) so the Soulja Boy TalkBox arp fades in naturally over 6 bars (b6..12) like the real song into the Bar 16 piano hammer!",
        },
        {
            "id": "strat-teardrop-ramp-aotl",
            "group": "strategies",
            "title": "Continuous Soulja Boy Arp (Teardrop b75) → 16-Bar Speedup Loop (77 → 142 BPM) → Muted 'ALL OF THE LIGHTS!' Shout Drop",
            "src": "teardrop", "dst": "all_of_the_lights",
            "strategy": "chant_bridge", "slot": "mid", "style": "chant_ramp_shout_drop",
            "override_out_bar": 75, "override_in_bar": 2,
            "override_bars_before": 4, "override_bars_after": 6,
            "highlight": "Continuous Soulja Boy arp exit (b75, zero harpsichord drop-out!) handing off seamlessly into a 16-bar (4 full cycles) unhurried All Of The Lights horn-riff speedup loop (76.9 → 142.0 BPM), then muting dead silent for the loud real 'ALL OF THE LIGHTS!' shout right before Bar 2 slams back in and continues into Rihanna!",
        },
        {
            "id": "style-ab-teardrop-ramp-aotl",
            "group": "styles",
            "title": "Style A/B: Continuous Soulja Boy Arp (Teardrop b33 Early) → 16-Bar Speedup Loop → Muted Shout Drop",
            "src": "teardrop", "dst": "all_of_the_lights",
            "strategy": "chant_bridge", "slot": "early", "style": "chant_ramp_shout_drop",
            "override_out_bar": 33, "override_in_bar": 2,
            "override_bars_before": 4, "override_bars_after": 6,
            "highlight": "Early Teardrop exit at the end of Chorus 1 (b33, Soulja Boy harpsichord arp 100% continuous!) into the 16-bar slow-to-fast All Of The Lights horn-riff loop (77 → 142 BPM), muted shout drop, and Bar 2!",
        },
        {
            "id": "strat-aotl-stronger",
            "group": "strategies",
            "title": "Silence Break → 8-Bar Alternating 'Work It' + Hi-Hat (HBFS Muted → Vocoder Surprise M7!) · All Of The Lights → Stronger",
            "src": "all_of_the_lights", "dst": "stronger",
            "strategy": "chant_bridge", "slot": "max", "style": "work_it_hihat_surprise",
            "override_out_bar": 85, "override_in_bar": 8,
            "override_bars_before": 4, "override_bars_after": 6,
            "highlight": "Clean break of silence after All Of The Lights' piano ending (b85), then 8 measures at Stronger's BPM with alternating dry singers (Left/Right) trading 'Work it / Make it / Do it / Makes us' over a simple hi-hat cue while 'Harder, better, faster, stronger' stays MUTED — revealing the Daft Punk vocoder as a surprise on Measure 7 before dropping right into the real fully unmuted Stronger (b8 -> b9 HBFS -> b10 Kanye)!",
        },
        {
            "id": "style-ab-aotl-stronger-workit",
            "group": "styles",
            "title": "Style A/B: Silence Break → 'Work It' Hi-Hat Vocoder Surprise · All Of The Lights (b33 Early) → Stronger (b8)",
            "src": "all_of_the_lights", "dst": "stronger",
            "strategy": "chant_bridge", "slot": "early", "style": "work_it_hihat_surprise",
            "override_out_bar": 33, "override_in_bar": 8,
            "override_bars_before": 3, "override_bars_after": 6,
            "highlight": "Same 8-measure alternating dry 'Work it / Make it / Do it / Makes us' + hi-hat cue (HBFS muted, vocoder surprise on M7 -> full unmuted Stronger!) launched from All Of The Lights' Chorus 2 early exit (b33)!",
        },
        {
            "id": "strat-chant-bridge-sweet-blue",
            "group": "strategies",
            "title": "Chant-Bridged Runway · Sweet Dreams → Blue Monday",
            "src": "sweet_dreams", "dst": "blue_monday",
            "strategy": "chant_bridge", "slot": "main", "style": "chant_carry",
            "highlight": "Technologic / Window-Wall chant bridges cleanly into Blue Monday's simple octave synth runway.",
        },
        {
            "id": "strat-vocal-breath-bitter-wonder",
            "group": "strategies",
            "title": "Harmonic 8/16-Bar Phrase Lock · Bitter Sweet Symphony → Wonderwall",
            "src": "bitter_sweet", "dst": "wonderwall",
            "strategy": "vocal_breath", "slot": "mid", "style": "clean_cut",
            "highlight": "Exact key lock (11B → 11B) & +2.9% BPM; exits strictly on a resolved 4/8/16-bar D→A string loop downbeat (never cutting mid-loop!) straight into Wonderwall.",
        },
        {
            "id": "strat-wonderwall-twoweeks-tease",
            "group": "strategies",
            "title": "Early Chant Tease ('Because maybe' b33) · Wonderwall → Two Weeks",
            "src": "wonderwall", "dst": "two_weeks",
            "strategy": "chant_bridge", "slot": "main", "style": "drum_fade_arp_cut",
            "highlight": "Brings in Two Weeks' 'Higher than a motherfucker / as my lover' chant early at Wonderwall's 'Because maybe' Chorus 1 (b33), then exits cleanly before the iconic piano outro riff straight into Two Weeks!",
        },
        {
            "id": "strat-wfl-noscrubs-meow",
            "group": "strategies",
            "title": "We Found Love (Meow) → TLC No Scrubs (Vanilla + Cat Meow Formant Talker!)",
            "src": "we_found_love", "dst": "no_scrubs",
            "strategy": "chant_bridge", "slot": "main", "style": "clean_cut",
            "highlight": "Right after We Found Love: drops cleanly onto vanilla TLC — No Scrubs (zero chants, whole song, no-silence entry at b2) with the iconic harpsichord/guitar riff transformed by our Cat Meow formant talker!",
        },
        {
            "id": "strat-wfl-postbuild-always",
            "group": "strategies",
            "title": "Call In Next Chant (Booty on Last Build b110) · We Found Love → Always Forever",
            "src": "we_found_love", "dst": "always_forever_freek",
            "strategy": "chant_bridge", "slot": "main", "style": "next_chant_call_in",
            "highlight": "New transition type! Calls in Always Forever's 'Booty Booty' chant right over We Found Love's final Chorus 3 build (b107..110) without baking it into We Found Love's .oke, then lands cleanly (with a quiet gated whisper) into Always Forever's opening synth!",
        },
        {
            "id": "strat-quick-hit-atc-girls",
            "group": "strategies",
            "title": "Quick-Hit Early Out · Around the World (b37) → Girls",
            "src": "around_the_world", "dst": "girls",
            "strategy": "quick_hit", "slot": "early", "style": "drum_fade_arp_cut",
            "highlight": "High-malleability early exit right after ATC's first Chorus 1 turnaround (b31..37 pure arp fade, 'Inside' pickup erased) straight into Beyoncé's locked 126 BPM drop.",
        },
        {
            "id": "strat-energy-drop-two-weeks-wfl",
            "group": "strategies",
            "title": "DJ Switch-Point (Energy Novelty) · Two Weeks → We Found Love",
            "src": "two_weeks", "dst": "we_found_love",
            "strategy": "energy_drop", "slot": "main", "style": "space_cut",
            "highlight": "Detects cathedral breakdown drop in Two Weeks and launches cleanly into We Found Love's Meow Build across a 111→130 BPM reset.",
        },
        {
            "id": "strat-phrase-snap-rhrn-sweet",
            "group": "strategies",
            "title": "Peak-to-Peak Phrase Snap · Right Here, Right Now → Sweet Dreams",
            "src": "right_here_right_now", "dst": "sweet_dreams",
            "strategy": "phrase_snap", "slot": "max", "style": "clean_cut",
            "highlight": "Exact 125→125 BPM lock snapping from the rising Technologic build climax straight onto Sweet Dreams' opening riff.",
        },
        {
            "id": "strat-relative-minor-9to5-stronger",
            "group": "strategies",
            "title": "Relative-Minor Glide · 9 to 5 → Stronger",
            "src": "nine_to_five", "dst": "stronger",
            "strategy": "chant_bridge", "slot": "main", "style": "chant_carry",
            "highlight": "0-step Camelot relative-minor lock (2B → 2A) and -3.4% BPM carrying Harder Better Faster Stronger right into Kanye.",
        },
        # Group B: Song Malleability — Early Out vs Chorus-4 Break vs Outro Chant vs Maximal Out!
        {
            "id": "malleability-stronger-early",
            "group": "malleability",
            "title": "Early Out · Stronger (b45 Chorus 2 'on ya' break) → Doin' It Right",
            "src": "stronger", "dst": "doin_it_right",
            "strategy": "chant_bridge", "slot": "early", "style": "drum_fade_arp_cut",
            "highlight": "Crisp early exit right after 'That's how long I been on ya' in Chorus 2 (b45), skipping the mushy 4-bar post-chorus tail straight into Doin' It Right!",
        },
        {
            "id": "malleability-stronger-onya",
            "group": "malleability",
            "title": "Chorus 4 'On Ya' Break (b97) · Stronger → Doin' It Right",
            "src": "stronger", "dst": "doin_it_right",
            "strategy": "arp_reentry", "slot": "main", "style": "drum_fade_arp_cut",
            "highlight": "Clean break right after 'That's how long I been on ya' in Chorus 4 (b97) right before the HBFS arp slams back in!",
        },
        {
            "id": "malleability-stronger-main",
            "group": "malleability",
            "title": "Outro Start / 'Told Ya' Repeatable Chant · Stronger → Doin' It Right",
            "src": "stronger", "dst": "doin_it_right",
            "strategy": "chant_bridge", "slot": "main", "style": "chant_carry",
            "highlight": "Exits cleanly at the start of Stronger's outro / repeatable 'told ya' chant carry straight into Doin' It Right's relative-major pocket!",
        },
        {
            "id": "malleability-stronger-ride",
            "group": "malleability",
            "title": "Maximal Out (Full Song, Tight End b141) · Stronger → Doin' It Right",
            "src": "stronger", "dst": "doin_it_right",
            "strategy": "chant_bridge", "slot": "max", "style": "chant_carry",
            "highlight": "Lets the ENTIRE song ride all the way to the tight full-energy 'work is never over' finish (b141, zero fade to silence!) into Doin' It Right.",
        },
        {
            "id": "malleability-beez-hooks",
            "group": "malleability",
            "title": "In-Chant Hook Exits (b14 / b30 / b50) · Doin' It Right x Beez → Bitter Sweet",
            "src": "doin_it_right", "dst": "bitter_sweet",
            "strategy": "quick_hit", "slot": "main", "style": "chant_carry",
            "highlight": "Exits right after Hook 3 ('beez in the trap', b50) while the Daft Punk robot chant loop is active — never outside the chant loop!",
        },
        # Group C: Transition Style A/B (same Cue-Out & Cue-In, 4 different seam treatments!)
        {
            "id": "style-ab-clean-cut",
            "group": "styles",
            "title": "Style A/B: Clean Downbeat Cut · Doin' It Right → Bitter Sweet",
            "src": "doin_it_right", "dst": "bitter_sweet",
            "strategy": "chant_bridge", "slot": "main", "style": "clean_cut",
            "highlight": "Zero overlap—pure barline snap from Beez robot beat straight onto Verve strings.",
        },
        {
            "id": "style-ab-chant-carry",
            "group": "styles",
            "title": "Style A/B: Chant-Carry Tail Wash · Doin' It Right → Bitter Sweet",
            "src": "doin_it_right", "dst": "bitter_sweet",
            "strategy": "chant_bridge", "slot": "main", "style": "chant_carry",
            "highlight": "Same cue points, but Doin' It Right's vocoded chant tail glides warmly over bar 1 of Bitter Sweet's strings.",
        },
        {
            "id": "style-ab-space-cut",
            "group": "styles",
            "title": "Style A/B: Space Cut (2-Beat Air) · Doin' It Right → Bitter Sweet",
            "src": "doin_it_right", "dst": "bitter_sweet",
            "strategy": "chant_bridge", "slot": "main", "style": "space_cut",
            "highlight": "Same cue points with a 2-beat breath pocket—dramatic reset before the orchestral strings enter.",
        },
        {
            "id": "style-ab-short-blend",
            "group": "styles",
            "title": "Style A/B: Short 2-Bar Beat-Match · Doin' It Right → Bitter Sweet",
            "src": "doin_it_right", "dst": "bitter_sweet",
            "strategy": "chant_bridge", "slot": "main", "style": "short_blend",
            "highlight": "Same cue points with a traditional 2-bar tempo-warped bass-swap blend for direct comparison against non-crossfaded cuts.",
        },
        {
            "id": "style-ab-pulsed-airhorn",
            "group": "styles",
            "title": "Style A/B: Aggressive Pulsed Airhorn · Doin' It Right (b62) → Bitter Sweet Beez (b10)",
            "src": "doin_it_right", "dst": "bitter_sweet",
            "strategy": "chant_bridge", "slot": "main", "style": "pulsed_airhorn",
            "highlight": "Real aggressive 3-stab pulsed dancehall airhorn (BWA-BWA-BWA-BWAAAA!) firing straight across Nicki's b62 exit into Bitter Sweet's chill Beez violin intro!",
        },
        {
            "id": "style-ab-dj-bomb",
            "group": "styles",
            "title": "Style A/B: DJ Bomb Explosion · Doin' It Right (b62) → Bitter Sweet Beez (b10)",
            "src": "doin_it_right", "dst": "bitter_sweet",
            "strategy": "chant_bridge", "slot": "main", "style": "dj_bomb",
            "highlight": "Funkmaster Flex-style DJ bomb explosion right on the downbeat cut from Doin' It Right x Beez into Bitter Sweet Symphony!",
        },
        {
            "id": "style-ab-prev-beat-loop",
            "group": "styles",
            "title": "Style A/B: Prior Song Beat Loop (Doin' It Right Drums b10..17 → Bitter Sweet Drums b18)",
            "src": "doin_it_right", "dst": "bitter_sweet",
            "strategy": "chant_bridge", "slot": "main", "style": "prev_beat_loop",
            "override_bars_after": 10,
            "highlight": "Carries Doin' It Right's isolated 1-bar drum groove (warped 89 → 85.7 BPM) across Bitter Sweet's 8-bar beatless string intro (b10..17), dropping out cleanly on beat 1 of bar 18 right as Bitter Sweet's drums enter!",
        },
        {
            "id": "style-ab-chant-beat-loop",
            "group": "styles",
            "title": "Style A/B: Chant Song Beat Loop (Beez in the Trap Drums b10..17 → Bitter Sweet Drums b18)",
            "src": "doin_it_right", "dst": "bitter_sweet",
            "strategy": "chant_bridge", "slot": "main", "style": "chant_beat_loop",
            "override_bars_after": 10,
            "highlight": "Brings in Beez in the Trap's isolated 808 drum loop (warped to 85.7 BPM) underneath Bitter Sweet's 8-bar beatless Beez string intro (b10..17), cutting cleanly on beat 1 of bar 18 before Bitter Sweet's drums hit!",
        },
    ]

    ex_dir = out_dir / "examples"
    ex_dir.mkdir(parents=True, exist_ok=True)
    showcase_out: list[dict[str, Any]] = []

    def render_one_showcase(spec: dict[str, Any]) -> dict[str, Any] | None:
        src, dst = spec["src"], spec["dst"]
        if src not in tracks or dst not in tracks:
            return None
        key = f"{src}->{dst}"
        plan = plans[spec["strategy"]].get(key)
        if not plan:
            plan = cue_points.plan_transition(tracks[src], tracks[dst], spec["strategy"]).to_dict()
            plans[spec["strategy"]][key] = plan
        outs = plan["cue_outs"]
        chosen_out = next((o for o in outs if o["slot"] == spec["slot"]), outs[-1] if spec["slot"] in ("ride", "max") else outs[0])
        chosen_in = plan["cue_in"]
        out_bar = int(spec.get("override_out_bar") or chosen_out["bar"])
        in_bar = int(spec.get("override_in_bar") or chosen_in["bar"])
        fade_bars = int(spec.get("override_fade_bars") or chosen_out.get("backing_fade_bars") or 2)
        bars_before = int(spec.get("override_bars_before") or 5)
        bars_after = int(spec.get("override_bars_after") or 6)
        mp3_path = ex_dir / f"{spec['id']}.mp3"
        def _resolve_bdir(nid_x: str) -> Path:
            if nid_x == "blue_monday" and (bounces_dir / "blue_monday_kylie" / "full.wav").is_file():
                return bounces_dir / "blue_monday_kylie"
            if nid_x == "teardrop" and (bounces_dir / "teardrop_v3" / "full.wav").is_file():
                return bounces_dir / "teardrop_v3"
            if nid_x == "wonderwall" and (bounces_dir / "wonderwall_twoweeks" / "full.wav").is_file():
                return bounces_dir / "wonderwall_twoweeks"
            if nid_x == "right_here_right_now" and (bounces_dir / "right_here_right_now_full" / "full.wav").is_file():
                return bounces_dir / "right_here_right_now_full"
            if nid_x == "around_the_world" and (bounces_dir / "around_the_world_funk" / "full.wav").is_file():
                return bounces_dir / "around_the_world_funk"
            if nid_x == "around_the_world" and (bounces_dir / "around_the_world_4b" / "full.wav").is_file():
                return bounces_dir / "around_the_world_4b"
            if nid_x == "stronger" and (bounces_dir / "stronger_4x" / "full.wav").is_file():
                return bounces_dir / "stronger_4x"
            return bounces_dir / nid_x
        src_bdir = _resolve_bdir(src)
        dst_bdir = _resolve_bdir(dst)
        meta = render_transition_example(
            tracks[src], tracks[dst],
            src_bdir, dst_bdir,
            out_bar, in_bar,
            spec["style"], mp3_path,
            bars_before=bars_before,
            bars_after=bars_after,
            backing_fade_bars=fade_bars,
        )
        return {
            **spec,
            "audio": f"examples/{spec['id']}.mp3",
            "out_bar": out_bar,
            "out_section": tracks[src].bar_by_num(out_bar).section_label if tracks[src].bar_by_num(out_bar) else chosen_out["section_label"],
            "out_reason": chosen_out["reason"] if out_bar == chosen_out["bar"] else f"4-bar returning arp drum-fade out at bar {out_bar}",
            "out_lyric": chosen_out["lyric_context"],
            "in_bar": in_bar,
            "in_section": tracks[dst].bar_by_num(in_bar).section_label if tracks[dst].bar_by_num(in_bar) else chosen_in["section_label"],
            "in_runway": chosen_in["runway_bars"] if in_bar == chosen_in["bar"] else 0,
            "in_reason": chosen_in["reason"] if in_bar == chosen_in["bar"] else f"Direct singer drop at bar {in_bar}",
            "breath_bars": chosen_out["breath_bars"],
            "vocal_continuity": chosen_out["vocal_continuity"],
            "malleability": plan["malleability_score"],
            "bpm_a": tracks[src].bpm,
            "bpm_b": tracks[dst].bpm,
            "key_a": f"{tracks[src].key} ({tracks[src].camelot})" if tracks[src].key else tracks[src].camelot,
            "key_b": f"{tracks[dst].key} ({tracks[dst].camelot})" if tracks[dst].key else tracks[dst].camelot,
            "shared_chants": plan["shared_chants"],
            **meta,
        }

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        for res in ex.map(render_one_showcase, showcase_specs):
            if res is not None:
                showcase_out.append(res)
                print(
                    f"  clip {res['id']:36s} out=b{res['out_bar']} -> in=b{res['in_bar']} "
                    f"vc={res['vocal_continuity']} mal={res['malleability']} ({res['duration']}s)",
                    flush=True,
                )

    # 5. Export transition SFX MP3s (pulsed airhorn + DJ bomb) & write data/playground.json
    sfx_urls: dict[str, str] = {}
    horn_wav, bomb_wav, horn_hit_sec = _build_sfx_waveforms()
    if horn_wav is not None:
        _encode_wav_array_mp3(horn_wav, audio_dir / "sfx_airhorn_pulsed.mp3", bitrate="160k", force=True)
        sfx_urls["airhorn"] = "audio/sfx_airhorn_pulsed.mp3"
        sfx_urls["airhorn_hit_sec"] = horn_hit_sec
    if bomb_wav is not None:
        _encode_wav_array_mp3(bomb_wav, audio_dir / "sfx_dj_bomb.mp3", bitrate="160k", force=True)
        sfx_urls["bomb"] = "audio/sfx_dj_bomb.mp3"

    data_dir = out_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "strategies": list(cue_points.STRATEGIES.values()),
        "styles": list(cue_points.TRANSITION_STYLES.values()),
        "sfx": sfx_urls,
        "sets": [
            {**s, "nodes": [n for n in s["nodes"] if n in tracks]}
            for s in CURATED_SETS
        ],
        "tracks": {
            nid: _compact_track_json(
                tracks[nid], f"audio/{nid}.mp3", forks_by_node[nid],
                carry_rel_by_id.get(nid, ""), hold_rel_by_id.get(nid, ""),
                beat_rel_by_id.get(nid, ""), chant_beat_rel_by_id.get(nid, ""),
                callin_rel_by_id.get(nid, ""), callin_bpm_by_id.get(nid, 0.0),
                ramp_bridge_rel_by_id.get(nid, ""), ramp_bridge_dur_by_id.get(nid, 0.0),
                ramp_shout_sec_by_id.get(nid, 0.0),
                workit_bridge_rel_by_id.get(nid, ""), workit_bridge_dur_by_id.get(nid, 0.0),
                workit_vocoder_sec_by_id.get(nid, 0.0),
                kylie_rio_bridge_rel_by_id.get(nid, ""), kylie_rio_bridge_dur_by_id.get(nid, 0.0),
                kylie_rio_switch_sec_by_id.get(nid, 0.0),
                booty_bridge_rel_by_id.get(nid, ""), booty_bridge_dur_by_id.get(nid, 0.0),
                booty_dry_sec_by_id.get(nid, 0.0),
            )
            for nid in available_ids
        },
        "standalone_ins": standalone_ins,
        "plans": plans,
        "showcase": showcase_out,
    }
    (data_dir / "playground.json").write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {data_dir / 'playground.json'} ({(data_dir / 'playground.json').stat().st_size / 1024:.1f} KB)", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Build Continuous Mix Cue-Point Playground")
    ap.add_argument("--bounces", type=Path, default=Path("/mnt/storage/holmes-tmp/cue-playground-bounces"))
    ap.add_argument("--out", type=Path, default=Path("/mnt/storage/holmes-karaoke/tracks/cue-playground"))
    args = ap.parse_args()
    build_playground(args.bounces, args.out)


if __name__ == "__main__":
    main()
