"""Serve per-cut approval of the published MIDI Zone bar grid on loopback."""
import argparse
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3


class Approvals(BaseHTTPRequestHandler):
    def reply(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def song_grids(self, song, catalog):
        if song not in catalog or Path(song).name != song:
            raise ValueError("Unknown song")
        book = json.loads((self.site / "songs" / (song + ".json")).read_text())
        return {c["id"]: [c.get("start", 0), c["seconds"], c.get("firstBar", 1), c["bars"]]
                for c in book["cuts"]}

    @property
    def catalog(self):
        return {s["id"] for s in json.loads((self.site / "library.json").read_text())}

    def do_GET(self):
        result, grids = {}, {}
        catalog = self.catalog
        with closing(sqlite3.connect(self.db)) as db:
            for song, cut, grid in db.execute("SELECT song, cut, grid FROM approvals"):
                try:
                    if song not in grids:
                        grids[song] = self.song_grids(song, catalog)
                    if grids[song].get(cut) == json.loads(grid):
                        result.setdefault(song, []).append(cut)
                except (ValueError, FileNotFoundError):
                    continue
        self.reply(200, result)

    def do_POST(self):
        if self.headers.get("Origin") != self.origin or self.headers.get("Content-Type") != "application/json":
            return self.reply(403, "Invalid origin or content type")
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 1000000:
                raise ValueError("Invalid request size")
            data = json.loads(self.rfile.read(length))
            song, cut, approved = data["song"], data["cut"], data["approved"]
            if not isinstance(song, str) or not isinstance(cut, str) or type(approved) is not bool:
                raise ValueError("Invalid approval")
            grid = self.song_grids(song, self.catalog)[cut]
            if grid != data["grid"]:
                return self.reply(409, "The beat grid changed. Reload this cut before approving it.")
        except (KeyError, TypeError, ValueError, FileNotFoundError) as exc:
            return self.reply(400, str(exc))
        with closing(sqlite3.connect(self.db)) as db, db:
            if approved:
                db.execute("INSERT OR REPLACE INTO approvals VALUES (?, ?, ?)", (song, cut, json.dumps(grid)))
            else:
                db.execute("DELETE FROM approvals WHERE song=? AND cut=?", (song, cut))
        self.do_GET()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    parser.add_argument("db", type=Path)
    parser.add_argument("--port", type=int, default=8767)
    parser.add_argument("--origin", required=True)
    args = parser.parse_args()
    Approvals.site, Approvals.db = args.site, args.db
    Approvals.origin = args.origin
    with closing(sqlite3.connect(args.db)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS approvals (song TEXT, cut TEXT, grid TEXT, PRIMARY KEY(song,cut))")
    with ThreadingHTTPServer(("127.0.0.1", args.port), Approvals) as server:
        print(server.server_port, flush=True)
        server.serve_forever()
