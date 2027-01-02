"""Tests for Cantonese/Mandarin CJK romanized forced alignment and tokenization."""

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "linux-four"))
sys.path.insert(0, "/mnt/storage/holmes-karaoke/private/song-analysis/packages")

import song_models  # noqa: E402
import transcript_audit  # noqa: E402


def test_cantonese_expand_rows_preserves_hanzi_and_emits_ascii_jyutping():
    rows = [(17.17, ["斜陽無限", "無奈只一息間燦爛"]), (30.0, ["唔該你喺度", "等佢"])]
    display, spoken = song_models.expand_rows(song_models.sung_rows(rows, "yue"), "yue")
    assert display[0][1] == list("斜陽無限無奈只一息間燦爛")
    assert len(display[0][1]) == len(spoken[0][1])
    assert all(w.isascii() and w.isalpha() for w in spoken[0][1])
    # Cantonese 夕/斜/陽/無/限 should use Jyutping readings (ce, joeng, mou, haan), not Mandarin (xie, yang, wu, xian)
    assert spoken[0][1][0] == "ce"
    assert spoken[0][1][1] == "joeng"
    assert spoken[0][1][2] == "mou"
    # Colloquial Cantonese glyphs should romanize cleanly
    assert len(display[1][1]) == len(spoken[1][1])
    assert all(w.isascii() and w.isalpha() for w in spoken[1][1])


def test_mandarin_expand_rows_handles_mixed_cjk_latin_and_punctuation():
    rows = [(11.83, ["給你一張過去的CD", "怎麼會情動?", "…"])]
    display, spoken = song_models.expand_rows(song_models.sung_rows(rows, "zh"), "zh")
    assert display[0][1] == ["給", "你", "一", "張", "過", "去", "的", "CD", "怎", "麼", "會", "情", "動"]
    assert len(display[0][1]) == len(spoken[0][1])
    assert spoken[0][1][:4] == ["gei", "ni", "yi", "zhang"]
    assert spoken[0][1][7] == "CD"
    # ü / v mapped to u for MMS_FA acoustics
    d2, s2 = song_models.expand_rows([(1.0, ["女人花"])], "zh")
    assert d2[0][1] == ["女", "人", "花"]
    assert s2[0][1] == ["nu", "ren", "hua"]


def test_english_rows_unchanged():
    rows = [(5.0, ["Don't", "stop", "me", "now!"])]
    display, spoken = song_models.expand_rows(song_models.sung_rows(rows, "en"), "en")
    assert display == [(5.0, ["Don't", "stop", "me", "now!"])]
    assert spoken == [(5.0, ["Don't", "stop", "me", "now"])]


def test_transcript_audit_tokens_splits_cjk_and_keeps_latin_words():
    assert transcript_audit.tokens("斜陽無限 CD don't stop") == ["斜", "陽", "無", "限", "cd", "don't", "stop"]
    assert transcript_audit.tokens("I'm ready, 100%!") == ["i'm", "ready", "100"]


def test_recognition_words_clamps_swapped_whisper_cjk_token_offsets():
    rows = [
        {"text": "斜陽", "offsets": {"from": 1520, "to": 1500}},
        {"text": "無限", "offsets": {"from": 1520, "to": 1900}},
    ]
    assert transcript_audit.recognition_words(rows) == [
        [1520, 1520, "斜"],
        [1520, 1520, "陽"],
        [1520, 1900, "無"],
        [1520, 1900, "限"],
    ]
