"""Tests for bilingual shadow lyric grouping in audience.py and stage_pages.py."""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "linux-four"))

import audience  # noqa: E402
import stage_pages  # noqa: E402


def test_shadow_row_for_matches_exact_lane_and_span():
    song = {
        "shadowRows": {
            "lead": [[["啊！该死！"], [[0, 1458]]]],
            "part:b": [[["我在，约翰。"], [[7048, 8716]]]],
        }
    }
    assert audience.shadow_row_for(song, "lead", [[0, 1458]]) == (["啊！该死！"], [[0, 1458]])
    assert audience.shadow_row_for(song, "part:b", [[7048, 8716]]) == (["我在，约翰。"], [[7048, 8716]])
    # Wrong lane or span must not match.
    assert audience.shadow_row_for(song, "part:b", [[0, 1458]]) is None
    assert audience.shadow_row_for(song, "lead", [[0, 999]]) is None
    assert audience.shadow_row_for({}, "lead", [[0, 1458]]) is None


def test_stage_pages_line_supports_optional_shadow():
    plain = stage_pages.Line(0, (("Hello", 0.0, 0.5, 1, ()),))
    assert plain.shadow == ""
    bi = stage_pages.Line(0, (("Hello", 0.0, 0.5, 1, ()),), "你好")
    assert bi.shadow == "你好"


def test_real_movie_songs_pair_every_row_with_shadow():
    songs_dir = pathlib.Path("/mnt/storage/holmes-karaoke/Karaoke/Songs")
    for name in (
        "Die Hard (1988) — Tell Her John Said Sorry",
        "Cloud Atlas (2012) — Someone Already Does",
    ):
        path = songs_dir / name / "song.json"
        if not path.is_file():
            continue
        song = json.loads(path.read_text(encoding="utf-8"))
        for lane, rows in song["rows"].items():
            assert len(rows) > 0
            for _, spans in rows:
                match = audience.shadow_row_for(song, lane, spans)
                assert match is not None, f"Missing shadow row for {name} {lane} {spans[0][0]}..{spans[-1][1]}"
                assert match[0]
    pesenka_path = songs_dir / "Руки Вверх! — Pesenka" / "song.json"
    if pesenka_path.is_file():
        ed = json.loads(pesenka_path.read_text(encoding="utf-8"))["editions"][0]
        assert ed["rows"]["lead"]
        for _, spans in ed["rows"]["lead"]:
            match = audience.shadow_row_for(ed, "lead", spans)
            assert match is not None, f"Missing shadow row for Pesenka lead {spans[0][0]}..{spans[-1][1]}"
            assert match[0]
