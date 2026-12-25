"""Tailnet beat review. Bind to loopback, use the configured same-origin proxy."""
import argparse
from bisect import bisect_left
from collections import Counter
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
import subprocess
import threading
from urllib.parse import parse_qs, urlsplit

from recording_timing import analyze, publish, timing_path, fingerprint, preserve_speed, unsafe
from song_builder_audio import _edition, _find_stems
from song_builder_playlist import FinishedRecordings
from song_builder_store import VersionStore

LOCK = threading.Lock()


def revision(value):
    return sha256(value).hexdigest()


def recompute(record, identity, playlist, review):
    seconds, bars = record["seconds"], record["rawBars"]
    if fingerprint(seconds,bars,identity) != record["input"]:
        raise ValueError("The recording changed. Refresh the timing audit.")
    raw = dict(beats=record["detected"], downbeats=bars if playlist else [])
    result = analyze(seconds, bars, identity, raw, record["evidence"], legacy=not playlist, review=review)
    for k in ("source","detected","evidence","offset","seconds"):
        result[k] = record[k]
    return result


class Library:
    def __init__(self, root):
        self.root = root
        self.zone = root/"tracks/midi-zone"
        self.library = FinishedRecordings.for_zone(self.zone)
        self.refresh()

    def refresh(self):
        self.entries = {e["id"]: e for e in self.library.library() if timing_path(self.zone,e["id"]).exists()}

    def catalog(self):
        self.refresh()
        result = []
        database = self.root/"private/song-builder/versions.sqlite3"
        saved = Counter()
        if database.is_file():
            try:
                store = VersionStore(database, read_only=True)
                saved.update(v["song"] for v in store.list_versions())
            except sqlite3.Error:
                pass  # Review remains available during a database migration.
        for key, entry in self.entries.items():
            rec = json.loads(timing_path(self.zone,key).read_bytes())
            counts = Counter(rec["status"])
            positions = [bisect_left(rec["detected"], t) for t in rec["bars"]]
            triple = 0
            for i, (a,b) in enumerate(zip(positions, positions[1:])):
                triple = triple+1 if b-a in (3,6) and not rec["meter"][i] else 0
                if triple == 8:
                    counts["triple"] = i - 6
                    break
            safe = sum(not unsafe({"timing":rec},i,i+1) for i in range(len(rec["status"])))
            result.append(dict(id=key, title=entry["title"], artist=entry["artist"],
                               playlist=bool(entry.get("playlist")), flags=counts, safe=safe, fixed=preserve_speed(rec),
                               unavailable=not safe, saved=saved[key], repairs=len(rec["changes"]), verified=bool(rec["review"])))
        return result

    def audio(self, key, data):
        entry = self.entries[key]
        if entry.get("playlist"):
            meta = json.loads((self.library.folder(key)/"source.json").read_bytes())
            return self.root/"private/playlist-masters"/meta["manifest"]["file"]
        if data["source"] == "master.webm":
            return self.root/"private/linux-four/sources"/entry["key"].split("/")[0]/"master.webm"
        _, cut = _edition(self.zone, key)
        stems,_ = _find_stems(self.root,entry["key"],cut)
        return Path(stems["drums"]).with_name("backing.wav")

    def update(self, key, payload):
        entry = self.entries[key]
        path = timing_path(self.zone,key)
        with LOCK:
            contents = path.read_bytes()
            if revision(contents) != payload["revision"]:
                raise ValueError("This timing revision has changed. Reopen the recording.")
            record = json.loads(contents)
            playlist = bool(entry.get("playlist"))
            if playlist:
                folder = self.library.folder(key)
                meta = json.loads((folder/"source.json").read_bytes())
                identity = meta["sha256"]
                grid = json.loads((folder/"analysis.json").read_bytes())["downbeats"]
                seconds = meta["seconds"]
            else:
                data,cut = _edition(self.zone,key)
                identity = [data.get("key",key),cut.get("start",0)]
                grid,seconds = cut["bars"],cut["seconds"]
            if fingerprint(seconds,grid,identity) != record["input"]:
                raise ValueError("The recording changed. Run the timing audit again.")
            if payload.get("undo"):
                history = record.get("history", [])
                if not history:
                    raise ValueError("No previous edit to restore")
                review = history[-1]
                history = history[:-1]
            else:
                edit = payload["review"]
                bars = edit["bars"]
                meters = edit["meters"]
                if (not isinstance(bars,list) or not 2<=len(bars)<=10000
                        or any(type(t) not in (float,int) for t in bars)
                        or not isinstance(meters,dict) or not all(isinstance(v,str) for v in meters.values())):
                    raise ValueError("Invalid edit")
                review = dict(bars=bars, meters=meters)
                if "evenBars" in edit:
                    review["evenBars"] = edit["evenBars"]
                history = [*record.get("history",[]),record["review"]][-12:]
            updated = recompute(record, identity, playlist, review)
            if history:
                updated["history"] = history
            if payload.get("preview"):
                return dict(updated,revision=revision(contents))
            publish(path,updated)
            return dict(updated,revision=revision(path.read_bytes()))


class Handler(BaseHTTPRequestHandler):
    def reply(self, result, kind="application/json", status=200):
        data = result if type(result) is bytes else json.dumps(result,allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'")
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.owner and self.headers.get("Tailscale-User-Login") != self.owner:
            return self.reply({"error":"Sign in as the desk owner to review recordings"}, status=403)
        try:
            query = parse_qs(urlsplit(self.path).query)
            if not query or set(query) == {"filter"}:
                return self.reply(Path(__file__).with_name("timing_review.html").read_bytes(),"text/html; charset=utf-8")
            if "catalog" in query:
                return self.reply(self.library.catalog())
            key = self.library.entries[query["song"][0]]["id"]
            raw = timing_path(self.library.zone,key).read_bytes()
            record = json.loads(raw)
            if "preview" not in query:
                return self.reply(dict(record,revision=revision(raw)))
            start = float(query["preview"][0])
            if not 0 <= start < record["seconds"]:
                raise ValueError("Outside recording")
            source = self.library.audio(key, record)
            snippet = subprocess.check_output(["ffmpeg","-v","error","-nostdin","-ss",str(start+record["offset"]),
                "-i",str(source),"-map","0:a:0","-t","16","-ac","1","-ar","24000","-f","wav","pipe:1"],
                timeout=15,stderr=subprocess.DEVNULL)
            self.reply(snippet,"audio/wav")
        except (KeyError,TypeError,ValueError,OSError,subprocess.SubprocessError):
            self.reply({"error":"Recording or preview unavailable"},status=400)

    def do_POST(self):
        if (self.headers.get("Origin")!=self.origin or self.headers.get("Content-Type")!="application/json"
                or (self.owner and self.headers.get("Tailscale-User-Login") != self.owner)):
            return self.reply({"error":"Only the desk owner can save timing changes"},status=403)
        try:
            length = int(self.headers.get("Content-Length","0"))
            if not 0 < length <= 300000:
                raise ValueError("Invalid size")
            edit = json.loads(self.rfile.read(length))
            self.reply(self.library.update(edit["song"], edit))
        except (ValueError, KeyError, IndexError, TypeError, ArithmeticError):
            self.reply({"error":"Invalid or stale edit. Check bar order and spacing, then reload if needed."},status=409)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("/mnt/storage/holmes-karaoke"))
    parser.add_argument("--port", type=int, default=8788)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--owner")
    args = parser.parse_args()
    Handler.library = Library(args.data)
    Handler.origin = args.origin
    Handler.owner = args.owner
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()
