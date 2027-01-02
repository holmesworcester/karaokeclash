"""Serve per-section review checkoffs for Tailscale track review pages on loopback."""
import argparse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import tempfile
import threading

DEFAULT_STORE_DIR = Path("/mnt/storage/holmes-karaoke/private/track-reviews")
DEFAULT_TRACKS_DIR = Path("/mnt/storage/holmes-karaoke/tracks")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
VALID_STATUSES = ("pending", "good_enough", "approved")
MAX_BODY_BYTES = 1_000_000
MAX_FIELD_CHARS = 10_000


def is_valid_slug(value):
    return isinstance(value, str) and SLUG_RE.fullmatch(value) is not None


def utc_now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def atomic_write_json(target: Path, payload: dict):
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=target.parent,
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        ) as fh:
            tmp_path = Path(fh.name)
            json.dump(payload, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, target)
        tmp_path = None
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


class TrackReviews(BaseHTTPRequestHandler):
    store_dir = DEFAULT_STORE_DIR
    tracks_dir = DEFAULT_TRACKS_DIR
    origin = ""
    lock = threading.Lock()

    def reply(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def parse_page(self):
        raw_path = self.path.split("?", 1)[0]
        if not raw_path.startswith("/"):
            raise ValueError("Invalid page path")
        page = raw_path[1:]
        if not is_valid_slug(page):
            raise ValueError("Invalid page slug")
        return page

    def page_file(self, page):
        return self.store_dir / f"{page}.json"

    def load_page(self, page):
        path = self.page_file(page)
        if not path.is_file():
            return {"page": page, "items": {}}
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"page": page, "items": {}}
        items = data.get("items")
        if not isinstance(items, dict):
            items = {}
        result = {"page": page, "items": items}
        if isinstance(data.get("updatedAt"), str):
            result["updatedAt"] = data["updatedAt"]
        return result

    def load_all(self):
        pages = {}
        if self.store_dir.is_dir():
            for path in sorted(self.store_dir.glob("*.json")):
                slug = path.stem
                if not is_valid_slug(slug):
                    continue
                try:
                    pages[slug] = self.load_page(slug)
                except (OSError, json.JSONDecodeError):
                    continue
        manifests = []
        if self.tracks_dir and self.tracks_dir.is_dir():
            for mpath in sorted(self.tracks_dir.glob("*/review-manifest.json")):
                try:
                    m = json.loads(mpath.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                if isinstance(m, dict) and is_valid_slug(m.get("page", "")):
                    manifests.append(m)
        return {"pages": pages, "manifests": manifests}

    def do_GET(self):
        raw_path, _, query = self.path.partition("?")
        try:
            page = self.parse_page()
        except ValueError as exc:
            return self.reply(400, {"error": str(exc)})
        if page == "approval-queue" and "all=1" in query.split("&"):
            with self.lock:
                payload = self.load_all()
            return self.reply(200, payload)
        with self.lock:
            payload = self.load_page(page)
        self.reply(200, payload)

    def do_POST(self):
        content_type = (self.headers.get("Content-Type") or "").lower()
        if self.headers.get("Origin") != self.origin or not content_type.startswith("application/json"):
            return self.reply(403, {"error": "Invalid origin or content type"})
        try:
            page = self.parse_page()
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= MAX_BODY_BYTES:
                raise ValueError("Invalid request size")
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError("JSON body must be an object")
            item_id = data["id"]
            if not is_valid_slug(item_id):
                raise ValueError("Invalid item id")
            has_status = "status" in data
            has_done = "done" in data
            if not has_done and not has_status:
                raise KeyError("done")
            status_val = None
            if has_status:
                raw_status = data["status"]
                if raw_status not in VALID_STATUSES:
                    raise ValueError(f"Invalid status: {raw_status!r}")
                status_val = raw_status
            if has_done:
                done = data["done"]
                if type(done) is not bool:
                    raise ValueError("done must be a boolean")
            else:
                done = status_val in ("approved", "good_enough")
            updates = {}
            for field in ("pick", "pickLabel", "note"):
                if field in data:
                    val = data[field]
                    if val is None:
                        updates[field] = None
                    elif isinstance(val, str) and len(val) <= MAX_FIELD_CHARS:
                        updates[field] = val
                    else:
                        raise ValueError(f"Invalid {field}")
        except (KeyError, TypeError, ValueError) as exc:
            return self.reply(400, {"error": str(exc)})

        with self.lock:
            doc = self.load_page(page)
            now = utc_now_iso()
            items = doc["items"]
            entry = dict(items.get(item_id, {})) if isinstance(items.get(item_id), dict) else {}
            if status_val is not None:
                entry["status"] = status_val
                entry["done"] = status_val in ("approved", "good_enough") if not has_done else done
            else:
                entry["done"] = done
                if not done:
                    entry["status"] = "pending"
                elif entry.get("status") != "good_enough":
                    entry["status"] = "approved"
            for field, val in updates.items():
                if val is None:
                    entry.pop(field, None)
                else:
                    entry[field] = val
            entry["updatedAt"] = now
            items[item_id] = entry
            doc["updatedAt"] = now
            atomic_write_json(self.page_file(page), doc)
        self.reply(200, doc)


def make_handler(store_dir: Path, origin: str, tracks_dir: Path = DEFAULT_TRACKS_DIR):
    lock = threading.Lock()

    class BoundTrackReviews(TrackReviews):
        pass

    BoundTrackReviews.store_dir = Path(store_dir)
    BoundTrackReviews.tracks_dir = Path(tracks_dir) if tracks_dir is not None else None
    BoundTrackReviews.origin = origin
    BoundTrackReviews.lock = lock
    return BoundTrackReviews


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("store_dir", nargs="?", type=Path, default=DEFAULT_STORE_DIR)
    parser.add_argument("--tracks-dir", type=Path, default=DEFAULT_TRACKS_DIR)
    parser.add_argument("--port", type=int, default=8772)
    parser.add_argument("--origin", required=True)
    args = parser.parse_args()
    args.store_dir.mkdir(parents=True, exist_ok=True)
    handler = make_handler(args.store_dir, args.origin, tracks_dir=args.tracks_dir)
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler) as server:
        print(server.server_port, flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
