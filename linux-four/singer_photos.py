"""Singer photo store, API, and installable PWA server for the karaokeclash slideshow theme.

Photos uploaded during the night are selected by default so the photographer only has to tap
to unselect photos they want hidden. Still-selected photos from the last 24 hours appear in
the Godot ``slideshow`` stage theme with a classic iPhoto / Ken Burns pan-and-zoom effect.
"""

from __future__ import annotations

import argparse
import base64
import email.parser
import email.policy
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

WINDOW_SECONDS = 24 * 60 * 60
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
DEFAULT_PORT = 8787
MANIFEST_NAME = "manifest.json"
WEB_ROOT = Path(__file__).resolve().parent / "singer_photos_web"

EXT_BY_TYPE = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}

TYPE_BY_EXT = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}

STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json; charset=utf-8"),
    "/sw.js": ("sw.js", "application/javascript; charset=utf-8"),
    "/icon.svg": ("icon.svg", "image/svg+xml"),
}

PHOTO_ID_RE = re.compile(r"^[a-f0-9]{12,32}$")
FILENAME_RE = re.compile(r"^[a-f0-9]{12,32}\.(jpg|png|webp)$")


def default_photos_dir() -> Path:
    env = os.environ.get("KARAOKE_PHOTOS_DIR")
    if env:
        return Path(env).expanduser()
    storage = Path("/mnt/storage")
    if storage.is_dir() and os.access(storage, os.W_OK):
        return storage / "karaoke-photos"
    return Path.home() / ".config/karaoke-playground-four/photos"


def sniff_image_type(data: bytes, declared: str = "") -> str | None:
    """Return normalized MIME type from magic bytes (falling back only when valid)."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    declared_clean = declared.split(";", 1)[0].strip().lower()
    if declared_clean in EXT_BY_TYPE:
        return "image/jpeg" if declared_clean == "image/jpg" else declared_clean
    return None


def _parse_data_url(raw: str) -> tuple[bytes, str]:
    text = raw.strip()
    declared = "image/jpeg"
    if text.startswith("data:"):
        header, sep, body = text.partition(",")
        if not sep:
            raise ValueError("Invalid data URL")
        meta = header[5:]
        if ";base64" not in meta:
            raise ValueError("Only base64 data URLs are supported")
        declared = meta.split(";", 1)[0].strip() or "image/jpeg"
        text = body
    data = base64.b64decode(text, validate=True)
    return data, declared


def _parse_multipart(content_type: str, body: bytes) -> tuple[bytes, str]:
    header = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("latin-1")
    message = email.parser.BytesParser(policy=email.policy.default).parsebytes(header + body)
    if not message.is_multipart():
        raise ValueError("Expected multipart form data")
    for part in message.iter_parts():
        filename = part.get_filename()
        part_type = part.get_content_type()
        if filename or part_type.startswith("image/"):
            payload = part.get_payload(decode=True)
            if payload:
                return payload, part_type
    raise ValueError("No image file found in upload")


class PhotoStore:
    """Thread-safe JSON-backed photo store with atomic manifest writes."""

    def __init__(self, root: Path | str | None = None, window_seconds: int = WINDOW_SECONDS):
        self.root = Path(root) if root is not None else default_photos_dir()
        self.window_seconds = int(window_seconds)
        self.manifest_path = self.root / MANIFEST_NAME
        self._lock = threading.Lock()
        self.root.mkdir(parents=True, exist_ok=True)
        with self._lock:
            if not self.manifest_path.exists():
                self._write_manifest_locked([])

    def _read_manifest_locked(self) -> list[dict]:
        try:
            raw = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        photos = raw.get("photos") if isinstance(raw, dict) else None
        if not isinstance(photos, list):
            return []
        return [item for item in photos if isinstance(item, dict) and item.get("id") and item.get("filename")]

    def _write_manifest_locked(self, photos: list[dict]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 1,
            "window_seconds": self.window_seconds,
            "updated_at": time.time(),
            "photos": photos,
        }
        tmp = self.manifest_path.with_name(f"{MANIFEST_NAME}.{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(self.manifest_path)

    def _public(self, item: dict) -> dict:
        return {
            "id": str(item["id"]),
            "filename": str(item["filename"]),
            "url": f"/photos/{item['filename']}",
            "created_at": float(item["created_at"]),
            "selected": bool(item.get("selected", True)),
            "content_type": str(item.get("content_type", "image/jpeg")),
            "size": int(item.get("size", 0)),
        }

    def list_photos(
        self,
        *,
        now: float | None = None,
        selected_only: bool = False,
        include_expired: bool = False,
    ) -> list[dict]:
        cutoff = (time.time() if now is None else now) - self.window_seconds
        with self._lock:
            items = self._read_manifest_locked()
        result = []
        for item in items:
            created = float(item.get("created_at", 0.0))
            if not include_expired and created < cutoff:
                continue
            if selected_only and not bool(item.get("selected", True)):
                continue
            result.append(self._public(item))
        result.sort(key=lambda p: p["created_at"], reverse=True)
        return result

    def counts(self, now: float | None = None) -> tuple[int, int]:
        photos = self.list_photos(now=now)
        selected = sum(1 for p in photos if p["selected"])
        return selected, len(photos)

    def add_photo(
        self,
        data: bytes,
        content_type: str = "image/jpeg",
        *,
        created_at: float | None = None,
    ) -> dict:
        if not data:
            raise ValueError("Image data is empty")
        if len(data) > MAX_UPLOAD_BYTES:
            raise ValueError(f"Image exceeds {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit")
        norm_type = sniff_image_type(data, content_type)
        if norm_type is None:
            raise ValueError("Unsupported image type; expected JPEG, PNG, or WebP")
        ext = EXT_BY_TYPE[norm_type]
        photo_id = uuid.uuid4().hex[:16]
        filename = f"{photo_id}{ext}"
        target = self.root / filename
        tmp = target.with_name(f".{filename}.{os.getpid()}.tmp")
        tmp.write_bytes(data)
        tmp.replace(target)

        record = {
            "id": photo_id,
            "filename": filename,
            "created_at": time.time() if created_at is None else float(created_at),
            "selected": True,  # Selected by default so the user unselects unwanted shots.
            "content_type": norm_type,
            "size": len(data),
        }
        with self._lock:
            photos = self._read_manifest_locked()
            photos.append(record)
            self._write_manifest_locked(photos)
        return self._public(record)

    def set_selected(self, photo_id: str, selected: bool) -> dict | None:
        if not PHOTO_ID_RE.match(photo_id):
            return None
        with self._lock:
            photos = self._read_manifest_locked()
            for item in photos:
                if item.get("id") == photo_id:
                    item["selected"] = bool(selected)
                    self._write_manifest_locked(photos)
                    return self._public(item)
        return None

    def toggle_selected(self, photo_id: str) -> dict | None:
        if not PHOTO_ID_RE.match(photo_id):
            return None
        with self._lock:
            photos = self._read_manifest_locked()
            for item in photos:
                if item.get("id") == photo_id:
                    item["selected"] = not bool(item.get("selected", True))
                    self._write_manifest_locked(photos)
                    return self._public(item)
        return None

    def delete_photo(self, photo_id: str) -> bool:
        if not PHOTO_ID_RE.match(photo_id):
            return False
        removed_filename = None
        with self._lock:
            photos = self._read_manifest_locked()
            remaining = []
            for item in photos:
                if item.get("id") == photo_id:
                    removed_filename = item.get("filename")
                else:
                    remaining.append(item)
            if removed_filename is None:
                return False
            self._write_manifest_locked(remaining)
        path = self.photo_path(str(removed_filename))
        if path and path.exists():
            try:
                path.unlink()
            except OSError:
                pass
        return True

    def photo_path(self, filename: str) -> Path | None:
        if not FILENAME_RE.match(filename):
            return None
        candidate = (self.root / filename).resolve()
        root_resolved = self.root.resolve()
        if candidate.parent != root_resolved:
            return None
        return candidate


def make_handler(store: PhotoStore, web_root: Path = WEB_ROOT):
    class Handler(BaseHTTPRequestHandler):
        server_version = "KaraokeSingerPhotos/1.0"

        def log_message(self, format: str, *args) -> None:  # noqa: A002
            if os.environ.get("KARAOKE_PHOTOS_LOG"):
                super().log_message(format, *args)

        def _send_json(self, code: int, payload: dict) -> None:
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _send_bytes(self, code: int, data: bytes, content_type: str, cache: str = "no-cache") -> None:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", cache)
            self.end_headers()
            self.wfile.write(data)

        def _read_body(self) -> bytes:
            length_raw = self.headers.get("Content-Length")
            if not length_raw:
                return b""
            length = int(length_raw)
            if length > MAX_UPLOAD_BYTES + 1024 * 1024:
                raise ValueError("Request body too large")
            return self.rfile.read(length)

        def do_GET(self) -> None:  # noqa: N802
            path = urlparse(self.path).path

            if path in STATIC_FILES:
                filename, content_type = STATIC_FILES[path]
                file_path = web_root / filename
                if not file_path.is_file():
                    self._send_json(404, {"error": "Static asset missing"})
                    return
                cache = "no-cache" if path in ("/", "/index.html", "/sw.js") else "public, max-age=300"
                self._send_bytes(200, file_path.read_bytes(), content_type, cache=cache)
                return

            if path == "/api/health":
                selected_count, total_count = store.counts()
                self._send_json(200, {
                    "ok": True,
                    "photos_dir": str(store.root),
                    "selected_count": selected_count,
                    "total_count": total_count,
                    "window_seconds": store.window_seconds,
                })
                return

            if path == "/api/photos":
                now = time.time()
                photos = store.list_photos(now=now)
                selected_count = sum(1 for p in photos if p["selected"])
                self._send_json(200, {
                    "photos": photos,
                    "selected_count": selected_count,
                    "total_count": len(photos),
                    "window_seconds": store.window_seconds,
                    "now": now,
                })
                return

            if path == "/api/slideshow":
                now = time.time()
                photos = store.list_photos(now=now, selected_only=True)
                self._send_json(200, {
                    "photos": photos,
                    "count": len(photos),
                    "window_seconds": store.window_seconds,
                    "now": now,
                })
                return

            if path.startswith("/photos/"):
                filename = path[len("/photos/"):]
                photo_path = store.photo_path(filename)
                if not photo_path or not photo_path.is_file():
                    self._send_json(404, {"error": "Photo not found"})
                    return
                content_type = TYPE_BY_EXT.get(photo_path.suffix.lower(), "application/octet-stream")
                self._send_bytes(200, photo_path.read_bytes(), content_type, cache="private, max-age=86400")
                return

            self._send_json(404, {"error": "Not found"})

        def do_POST(self) -> None:  # noqa: N802
            path = urlparse(self.path).path

            if path == "/api/photos":
                try:
                    content_type = (self.headers.get("Content-Type") or "").strip()
                    body = self._read_body()
                    lower_ct = content_type.lower()
                    if lower_ct.startswith("application/json"):
                        payload = json.loads(body.decode("utf-8"))
                        raw_image = payload.get("image") or payload.get("data") or ""
                        if not isinstance(raw_image, str) or not raw_image:
                            raise ValueError("Missing 'image' field")
                        data, img_type = _parse_data_url(raw_image)
                    elif lower_ct.startswith("multipart/form-data"):
                        data, img_type = _parse_multipart(content_type, body)
                    else:
                        data, img_type = body, content_type or "image/jpeg"
                    created = store.add_photo(data, img_type)
                    self._send_json(201, created)
                except ValueError as exc:
                    self._send_json(400, {"error": str(exc)})
                return

            toggle_match = re.fullmatch(r"/api/photos/([a-f0-9]{12,32})/toggle", path)
            if toggle_match:
                updated = store.toggle_selected(toggle_match.group(1))
                if updated is None:
                    self._send_json(404, {"error": "Photo not found"})
                else:
                    self._send_json(200, updated)
                return

            self._send_json(404, {"error": "Not found"})

        def do_PATCH(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            match = re.fullmatch(r"/api/photos/([a-f0-9]{12,32})", path)
            if not match:
                self._send_json(404, {"error": "Not found"})
                return
            try:
                body = self._read_body()
                payload = json.loads(body.decode("utf-8")) if body else {}
                if "selected" not in payload or not isinstance(payload["selected"], bool):
                    raise ValueError("Expected JSON body with boolean 'selected'")
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            updated = store.set_selected(match.group(1), payload["selected"])
            if updated is None:
                self._send_json(404, {"error": "Photo not found"})
            else:
                self._send_json(200, updated)

        def do_DELETE(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            match = re.fullmatch(r"/api/photos/([a-f0-9]{12,32})", path)
            if not match:
                self._send_json(404, {"error": "Not found"})
                return
            if store.delete_photo(match.group(1)):
                self._send_json(200, {"ok": True, "id": match.group(1)})
            else:
                self._send_json(404, {"error": "Photo not found"})

    return Handler


class _ReuseHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True


class PhotoServer:
    """Background HTTP server for the singer photo PWA."""

    def __init__(self, store: PhotoStore | None = None, host: str = "127.0.0.1", port: int = DEFAULT_PORT):
        self.store = store or PhotoStore()
        self.host = host
        self.port = int(port)
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def url(self) -> str:
        port = self._httpd.server_address[1] if self._httpd else self.port
        return f"http://{self.host}:{port}"

    @property
    def bound_port(self) -> int:
        return self._httpd.server_address[1] if self._httpd else self.port

    def start(self) -> None:
        if self._httpd is not None:
            return
        self._httpd = _ReuseHTTPServer((self.host, self.port), make_handler(self.store))
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._httpd is None:
            return
        self._httpd.shutdown()
        self._httpd.server_close()
        self._httpd = None
        self._thread = None


def _tailscale_ipv4() -> str | None:
    try:
        out = subprocess.check_output(["tailscale", "ip", "-4"], stderr=subprocess.DEVNULL, text=True, timeout=2)
        first = out.strip().splitlines()
        return first[0].strip() if first else None
    except (OSError, subprocess.SubprocessError):
        return None


def _tailscale_serve_url(local_port: int) -> str | None:
    """Return the HTTPS Tailscale Serve URL proxying to ``127.0.0.1:<local_port>``, if configured."""
    try:
        out = subprocess.check_output(["tailscale", "serve", "status"], stderr=subprocess.DEVNULL, text=True, timeout=2)
    except (OSError, subprocess.SubprocessError):
        return None
    current_origin: str | None = None
    target = f"http://127.0.0.1:{int(local_port)}"
    for line in out.splitlines():
        stripped = line.strip()
        if stripped.startswith("https://"):
            current_origin = stripped.split(" ", 1)[0].rstrip("/")
        elif current_origin and stripped.startswith("|-- / ") and target in stripped:
            return current_origin + "/"
    return None


def public_url(local_port: int = DEFAULT_PORT) -> str:
    """Best phone-scannable URL for the Singers Cam PWA."""
    override = os.environ.get("KARAOKE_PHOTOS_PUBLIC_URL", "").strip()
    if override:
        return override
    served = _tailscale_serve_url(local_port)
    if served:
        return served
    ts_ip = _tailscale_ipv4()
    if ts_ip:
        return f"http://{ts_ip}:{int(local_port)}/"
    return f"http://127.0.0.1:{int(local_port)}/"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the KaraokeClash singer photos PWA server")
    parser.add_argument("--host", default=os.environ.get("KARAOKE_PHOTOS_HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("KARAOKE_PHOTOS_PORT", str(DEFAULT_PORT))))
    parser.add_argument("--dir", type=Path, default=None, help="Directory for stored photos and manifest.json")
    args = parser.parse_args(argv)

    store = PhotoStore(args.dir)
    httpd = ThreadingHTTPServer((args.host, args.port), make_handler(store))
    port = httpd.server_address[1]
    print(f"KaraokeClash Singer Photos PWA")
    print(f"  Photos dir: {store.root}")
    print(f"  Local URL:  http://127.0.0.1:{port}/")
    ts_ip = _tailscale_ipv4()
    if ts_ip and args.host in ("0.0.0.0", "::", ts_ip):
        print(f"  Tailnet:    http://{ts_ip}:{port}/")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping.")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
