"""Comprehensive tests for KaraokeClash singer photos store, HTTP API, PWA assets, and theme safety."""

from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

REPO = Path(__file__).resolve().parents[1]
LINUX_FOUR = REPO / "linux-four"
if str(LINUX_FOUR) not in sys.path:
    sys.path.insert(0, str(LINUX_FOUR))

import singer_photos as sp  # noqa: E402
import stage_effects  # noqa: E402

# Minimal valid 1x1 JPEG bytes
TINY_JPEG = bytes.fromhex(
    "ffd8ffe000104a46494600010101004800480000"
    "ffdb004300080606070605080707070909080a0c"
    "140d0c0b0b0c1912130f141d1a1f1e1d1a1c1c20"
    "242e2720222c231c1c2837292c30313434341f27"
    "393d38323c2e333432ffc0000b08000100010101"
    "1100ffc400140001000000000000000000000000"
    "00000009ffc40014100100000000000000000000"
    "000000000000ffda0008010100003f00d2cf20ffd9"
)

# Minimal valid 1x1 PNG bytes
TINY_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de"
    "0000000c49444154789c63f8cfc000000301010018dd8db00000000049454e44ae426082"
)


def _request(url: str, method: str = "GET", data: bytes | None = None, headers: dict | None = None):
    req = Request(url, data=data, method=method, headers=headers or {})
    with urlopen(req, timeout=5) as resp:
        return resp.status, resp.headers, resp.read()


def _multipart_upload(field: str, filename: str, content_type: str, data: bytes) -> tuple[bytes, str]:
    boundary = "----KaraokeTestBoundary7MA4YWxkTrZu0gW"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode("utf-8") + data + f"\r\n--{boundary}--\r\n".encode("utf-8")
    return body, f"multipart/form-data; boundary={boundary}"


def test_theme_is_discovered_and_test_photos_opt_in():
    names = stage_effects.theme_names()
    assert "slideshow" in names
    info = {t["name"]: t for t in stage_effects.theme_info()}
    slide = info["slideshow"]
    assert slide["title"]
    assert slide["auto"] is False
    switch = slide.get("switch")
    assert switch and switch["title"] and switch["about"]
    # Critical production safety: bundled stock test photos MUST be opt-in (OFF by default).
    assert switch.get("opt_in") is True


def test_main_gd_defaults_opt_in_switch_off():
    main_gd = (REPO / "stage/core/main.gd").read_text(encoding="utf-8")
    assert "_extra_set" in main_gd
    assert 'opt_in' in main_gd
    slideshow_gd = (REPO / "stage/themes/slideshow/theme.gd").read_text(encoding="utf-8")
    assert "var use_test_photos := false" in slideshow_gd
    assert 'stage.get("_extra_set") == true' in slideshow_gd


def test_store_defaults_selected_and_enforces_exact_24h_boundary(tmp_path: Path):
    store = sp.PhotoStore(tmp_path)
    now = 1_800_000_000.0

    just_inside = store.add_photo(TINY_JPEG, "image/jpeg", created_at=now - sp.WINDOW_SECONDS + 1)
    just_outside = store.add_photo(TINY_PNG, "image/png", created_at=now - sp.WINDOW_SECONDS - 1)

    assert just_inside["selected"] is True
    assert just_outside["selected"] is True

    all_recent = store.list_photos(now=now)
    assert [p["id"] for p in all_recent] == [just_inside["id"]]

    slideshow = store.list_photos(now=now, selected_only=True)
    assert [p["id"] for p in slideshow] == [just_inside["id"]]

    updated = store.set_selected(just_inside["id"], False)
    assert updated is not None and updated["selected"] is False
    assert [p["id"] for p in store.list_photos(now=now)] == [just_inside["id"]]
    assert store.list_photos(now=now, selected_only=True) == []

    toggled = store.toggle_selected(just_inside["id"])
    assert toggled is not None and toggled["selected"] is True
    assert [p["id"] for p in store.list_photos(now=now, selected_only=True)] == [just_inside["id"]]

    assert len(store.list_photos(now=now, include_expired=True)) == 2


def test_store_persists_across_restarts_and_recovers_corrupt_manifest(tmp_path: Path):
    store = sp.PhotoStore(tmp_path)
    now = time.time()
    p1 = store.add_photo(TINY_JPEG, "image/jpeg", created_at=now - 10)
    store.set_selected(p1["id"], False)

    # Re-open fresh PhotoStore instance against same dir
    reloaded = sp.PhotoStore(tmp_path)
    items = reloaded.list_photos(now=now)
    assert len(items) == 1
    assert items[0]["id"] == p1["id"]
    assert items[0]["selected"] is False

    # Corrupt manifest should not crash reads or subsequent writes
    (tmp_path / sp.MANIFEST_NAME).write_text("{not valid json", encoding="utf-8")
    assert reloaded.list_photos(now=now) == []
    p2 = reloaded.add_photo(TINY_PNG, "image/png", created_at=now)
    assert [p["id"] for p in reloaded.list_photos(now=now)] == [p2["id"]]


def test_store_concurrent_uploads_and_toggles(tmp_path: Path):
    store = sp.PhotoStore(tmp_path)
    now = time.time()

    def worker(i: int):
        p = store.add_photo(TINY_JPEG if i % 2 == 0 else TINY_PNG, created_at=now + i * 0.01)
        if i % 3 == 0:
            store.set_selected(p["id"], False)
        return p["id"]

    with ThreadPoolExecutor(max_workers=8) as pool:
        ids = list(pool.map(worker, range(24)))

    all_items = store.list_photos(now=now + 1)
    assert {p["id"] for p in all_items} == set(ids)
    selected, total = store.counts(now=now + 1)
    assert total == 24
    assert selected == 16  # 24 - 8 multiples of 3


def test_store_rejects_invalid_empty_oversize_and_traversal(tmp_path: Path):
    store = sp.PhotoStore(tmp_path)
    with pytest.raises(ValueError):
        store.add_photo(b"", "image/jpeg")
    with pytest.raises(ValueError):
        store.add_photo(b"not an image", "text/plain")
    with pytest.raises(ValueError):
        store.add_photo(b"\xff\xd8\xff" + b"0" * (sp.MAX_UPLOAD_BYTES + 1), "image/jpeg")
    assert store.photo_path("../manifest.json") is None
    assert store.photo_path("not-a-valid-id.jpg") is None
    assert store.set_selected("../bad", False) is None
    assert store.delete_photo("../bad") is False


def test_http_server_pwa_and_photo_lifecycle(tmp_path: Path):
    store = sp.PhotoStore(tmp_path)
    server = sp.PhotoServer(store, host="127.0.0.1", port=0)
    server.start()
    try:
        base = server.url

        # PWA shell assets
        for path, expected_ct in [
            ("/", "text/html"),
            ("/app.js", "application/javascript"),
            ("/styles.css", "text/css"),
            ("/manifest.webmanifest", "application/manifest+json"),
            ("/sw.js", "application/javascript"),
            ("/icon.svg", "image/svg+xml"),
        ]:
            status, headers, body = _request(base + path)
            assert status == 200
            assert expected_ct in headers["Content-Type"]
            assert len(body) > 0

        # Upload raw JPEG
        status, _, raw = _request(
            base + "/api/photos",
            method="POST",
            data=TINY_JPEG,
            headers={"Content-Type": "image/jpeg"},
        )
        assert status == 201
        photo1 = json.loads(raw)
        assert photo1["selected"] is True
        assert photo1["url"].startswith("/photos/")

        # Upload JSON base64 PNG data URL
        data_url = "data:image/png;base64," + base64.b64encode(TINY_PNG).decode("ascii")
        status, _, raw = _request(
            base + "/api/photos",
            method="POST",
            data=json.dumps({"image": data_url}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        assert status == 201
        photo2 = json.loads(raw)
        assert photo2["selected"] is True
        assert photo2["filename"].endswith(".png")

        # Upload multipart/form-data JPEG
        mp_body, mp_ct = _multipart_upload("file", "singer.jpg", "image/jpeg", TINY_JPEG)
        status, _, raw = _request(
            base + "/api/photos",
            method="POST",
            data=mp_body,
            headers={"Content-Type": mp_ct},
        )
        assert status == 201
        photo3 = json.loads(raw)
        assert photo3["selected"] is True

        # Fetch actual image back
        status, headers, img_bytes = _request(base + photo1["url"])
        assert status == 200
        assert headers["Content-Type"] == "image/jpeg"
        assert img_bytes == TINY_JPEG

        # Health matches live counts
        _, _, raw = _request(base + "/api/health")
        health = json.loads(raw)
        assert health["ok"] is True
        assert health["total_count"] == 3
        assert health["selected_count"] == 3

        # Unselect photo1 via PATCH
        status, _, raw = _request(
            base + f"/api/photos/{photo1['id']}",
            method="PATCH",
            data=json.dumps({"selected": False}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        assert status == 200
        assert json.loads(raw)["selected"] is False

        # Slideshow excludes photo1
        _, _, raw = _request(base + "/api/slideshow")
        slide = json.loads(raw)
        assert slide["count"] == 2
        assert photo1["id"] not in [p["id"] for p in slide["photos"]]

        # Bad PATCH payload returns 400
        with pytest.raises(HTTPError) as exc:
            _request(
                base + f"/api/photos/{photo1['id']}",
                method="PATCH",
                data=json.dumps({"selected": "yes"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
        assert exc.value.code == 400

        # Toggle photo1 back in
        status, _, raw = _request(base + f"/api/photos/{photo1['id']}/toggle", method="POST")
        assert status == 200
        assert json.loads(raw)["selected"] is True

        # Unknown ID and path traversal return 404
        with pytest.raises(HTTPError) as exc:
            _request(base + "/photos/../manifest.json")
        assert exc.value.code == 404

        with pytest.raises(HTTPError) as exc:
            _request(base + "/api/photos/0000000000000000/toggle", method="POST")
        assert exc.value.code == 404

        # Delete photo2
        status, _, _ = _request(base + f"/api/photos/{photo2['id']}", method="DELETE")
        assert status == 200
        _, _, raw = _request(base + "/api/slideshow")
        assert json.loads(raw)["count"] == 2
    finally:
        server.stop()


def test_photo_server_reuse_address_restart(tmp_path: Path):
    store = sp.PhotoStore(tmp_path)
    s1 = sp.PhotoServer(store, host="127.0.0.1", port=0)
    s1.start()
    port = s1.bound_port
    s1.stop()

    s2 = sp.PhotoServer(store, host="127.0.0.1", port=port)
    s2.start()
    try:
        status, _, raw = _request(s2.url + "/api/health")
        assert status == 200
        assert json.loads(raw)["ok"] is True
    finally:
        s2.stop()


def test_qr_matrix_and_public_url(monkeypatch):
    import qr_matrix

    monkeypatch.setenv("KARAOKE_PHOTOS_PUBLIC_URL", "https://example.ts.net:8450/")
    url = sp.public_url(8787)
    assert url == "https://example.ts.net:8450/"

    matrix = qr_matrix.encode_qr(url)
    size = len(matrix)
    assert size >= 21 and size % 4 == 1
    assert all(len(row) == size for row in matrix)
    # Verify top-left, top-right, and bottom-left finder cores (3x3 dark squares inside 7x7 rings).
    for tr, tc in ((0, 0), (0, size - 7), (size - 7, 0)):
        for dr in range(7):
            for dc in range(7):
                expected = dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4)
                assert matrix[tr + dr][tc + dc] is expected
    # Dark module at (size - 8, 8) per ISO/IEC 18004.
    assert matrix[size - 8][8] is True
