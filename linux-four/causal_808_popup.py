"""Native GTK3 + WebKit2 popup hosting the multi-channel Causal 808 Lyric Looper & Auto-Tune Studio."""
from __future__ import annotations

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import re
import subprocess
import threading
import time
from urllib.parse import parse_qs, unquote, urlsplit
import webbrowser

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk

WebKit2 = None
for _wk_ver in ("4.1", "4.0"):
    try:
        gi.require_version("WebKit2", _wk_ver)
        from gi.repository import WebKit2 as _WK  # type: ignore

        WebKit2 = _WK
        break
    except (ImportError, ValueError):
        continue

DEFAULT_TRACKS_ROOT = Path("/mnt/storage/holmes-karaoke/tracks")
DEFAULT_KARAOKE_ROOT = Path("/mnt/storage/holmes-karaoke/Karaoke")
DEFAULT_CACHE_ROOT = Path("/mnt/storage/holmes-tmp/causal-808-cache")
DEFAULT_STUDIO_SLUG = "wonderwall-full-edm"
DEFAULT_ARRANGEMENT_FILE = "user-master-arrangement.json"
DEFAULT_BUILDER = Path(__file__).resolve().parent.parent / "scripts" / "build-wonderwall-causal-808"
WONDERWALL_IDS = {
    "playlist-oasis-wonderwall-causal-808",
    "playlist-oasis-wonderwall--30f46d86bc0f2c",
}
SONG_ID = "playlist-oasis-wonderwall-causal-808"

CHANNEL_META = (
    {"lane": 0, "letter": "A", "name": "Blue", "color": "#4ea8ff"},
    {"lane": 1, "letter": "B", "name": "Red", "color": "#fb7185"},
    {"lane": 2, "letter": "C", "name": "Gold", "color": "#fbbf24"},
    {"lane": 3, "letter": "D", "name": "Green", "color": "#4ade80"},
)

NOTE_TO_PC = {
    "C": 0, "B#": 0,
    "C#": 1, "Db": 1,
    "D": 2,
    "D#": 3, "Eb": 3,
    "E": 4, "Fb": 4,
    "F": 5, "E#": 5,
    "F#": 6, "Gb": 6,
    "G": 7,
    "G#": 8, "Ab": 8,
    "A": 9,
    "A#": 10, "Bb": 10,
    "B": 11, "Cb": 11,
}
PC_NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]

_EXTRA_MIME = {
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".wv": "audio/x-wavpack",
    ".json": "application/json; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
}


def _guess_mime(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in _EXTRA_MIME:
        return _EXTRA_MIME[ext]
    ctype, _ = mimetypes.guess_type(str(path))
    return ctype or "application/octet-stream"


def _parse_range(header: str, size: int) -> tuple[int, int] | None:
    if not header or not header.startswith("bytes="):
        return None
    spec = header[6:].split(",", 1)[0].strip()
    if "-" not in spec:
        return None
    start_s, end_s = spec.split("-", 1)
    try:
        if start_s == "":
            suffix = int(end_s)
            if suffix <= 0:
                return None
            start = max(0, size - suffix)
            end = size - 1
        else:
            start = int(start_s)
            end = int(end_s) if end_s else size - 1
    except ValueError:
        return None
    if start < 0 or start >= size or end < start:
        return None
    return start, min(end, size - 1)


def parse_key_signature(key_str: str | None) -> dict:
    """Parse a key like 'A major' or 'F# minor' into root PC, mode, and scale intervals."""
    raw = (key_str or "A major").strip()
    m = re.match(r"^([A-Ga-g][#b]?)\s*(.*)$", raw)
    if not m:
        return {"key": "A major", "rootPc": 9, "mode": "major", "scalePcs": [9, 11, 1, 2, 4, 6, 8]}
    root_name = m.group(1)[0].upper() + m.group(1)[1:]
    rest = m.group(2).strip().lower()
    root_pc = NOTE_TO_PC.get(root_name, 9)
    if "min" in rest and "maj" not in rest:
        intervals = [0, 2, 3, 5, 7, 8, 10]
        mode = "minor"
    elif "mixo" in rest:
        intervals = [0, 2, 4, 5, 7, 9, 10]
        mode = "mixolydian"
    elif "dor" in rest:
        intervals = [0, 2, 3, 5, 7, 9, 10]
        mode = "dorian"
    else:
        intervals = [0, 2, 4, 5, 7, 9, 11]
        mode = "major"
    return {
        "key": f"{PC_NAMES[root_pc]} {mode}",
        "rootPc": root_pc,
        "mode": mode,
        "scalePcs": [(root_pc + iv) % 12 for iv in intervals],
    }


def _extract_rows_from_obj(obj: dict | None) -> list:
    if not isinstance(obj, dict):
        return []
    rows = obj.get("rows")
    if isinstance(rows, list) and rows:
        return rows
    if isinstance(rows, dict):
        for key in ("lead", "vocals", "recorded-lead"):
            cand = rows.get(key)
            if isinstance(cand, list) and cand:
                return cand
        for cand in rows.values():
            if isinstance(cand, list) and cand:
                return cand
    return []


def _resolve_song_folder(clip: dict | None, library_root: Path | None = None) -> Path | None:
    if not isinstance(clip, dict):
        return None
    for k in ("folder", "dir", "songDir", "path"):
        val = clip.get(k)
        if val:
            p = Path(val)
            if p.is_dir():
                return p
            if p.is_file():
                return p.parent
    for k in ("guide", "backing", "carrierBacking", "audio"):
        val = clip.get(k)
        if val:
            p = Path(val)
            if p.is_file():
                return p.parent
    sid = clip.get("id") or clip.get("source")
    lib = Path(library_root or DEFAULT_KARAOKE_ROOT) / "Songs"
    if sid and lib.is_dir():
        for sj in lib.glob("*/song.json"):
            try:
                if json.loads(sj.read_text(encoding="utf-8")).get("id") == sid:
                    return sj.parent
            except Exception:
                continue
    return None


def _channel_clip(desk, lane: int) -> dict:
    if desk is None or lane < 0 or lane >= 4:
        return {}
    clip = None
    if hasattr(desk, "pane_transport"):
        try:
            clip = desk.pane_transport(lane)[0]
        except Exception:
            clip = None
    if not isinstance(clip, dict) or not _extract_rows_from_obj(clip):
        songs = getattr(desk, "songs", None) or {}
        strips = getattr(desk, "strips", None) or []
        if lane < len(strips):
            lyr_id = strips[lane].get("lyrics")
            if lyr_id and lyr_id in songs:
                clip = songs[lyr_id]
    return clip if isinstance(clip, dict) else {}


def channel_has_lyrics(desk, lane: int) -> bool:
    """Return True if this desk mic channel currently carries timed lyrics (or is Lead A in standalone mode)."""
    if lane < 0 or lane >= 4:
        return False
    if desk is None:
        return lane == 0
    clip = _channel_clip(desk, lane)
    if _extract_rows_from_obj(clip):
        return True
    if clip.get("lyricLines") or clip.get("sections"):
        return True
    folder = _resolve_song_folder(clip)
    if folder and (folder / "analysis.json").is_file():
        try:
            data = json.loads((folder / "analysis.json").read_text(encoding="utf-8"))
            if _extract_rows_from_obj(data):
                return True
        except Exception:
            pass
    # Lead mic (Blue / A) always stays available as the primary vocal looper channel when a song is loaded
    if lane == 0 and getattr(desk, "backing", None):
        return True
    return False


def describe_lyric_channels(desk) -> list[dict]:
    """Return metadata for all 4 mic channels, marking which ones have lyrics."""
    out = []
    for meta in CHANNEL_META:
        lane = meta["lane"]
        clip = _channel_clip(desk, lane)
        has_lyr = channel_has_lyrics(desk, lane)
        rows = _extract_rows_from_obj(clip)
        folder = _resolve_song_folder(clip)
        if not rows and folder and (folder / "analysis.json").is_file():
            try:
                rows = _extract_rows_from_obj(json.loads((folder / "analysis.json").read_text(encoding="utf-8")))
            except Exception:
                rows = []
        word_count = sum(len(r[0]) for r in rows if isinstance(r, (list, tuple)) and len(r) >= 2 and isinstance(r[0], list))
        sid = str(clip.get("id") or clip.get("source") or (SONG_ID if lane == 0 else ""))
        title = str(clip.get("title") or ("Wonderwall (Causal 808)" if lane == 0 else ""))
        artist = str(clip.get("artist") or ("Oasis" if lane == 0 else ""))
        bpm = float(clip.get("bpm") or 88.24)
        key = str(clip.get("key") or "A major")
        out.append({
            **meta,
            "has_lyrics": has_lyr or (desk is None and lane == 0),
            "is_lead": lane == 0,
            "song_id": sid,
            "title": title,
            "artist": artist,
            "bpm": round(bpm, 2),
            "key": key,
            "word_count": word_count,
            "folder": str(folder) if folder else None,
        })
    return out


def _nearest_beat_idx(beats_rel: list[float], t_rel: float) -> int:
    if not beats_rel:
        return 0
    best = 0
    best_d = abs(beats_rel[0] - t_rel)
    for idx, bt in enumerate(beats_rel):
        d = abs(bt - t_rel)
        if d < best_d:
            best_d = d
            best = idx
    return best


def build_channel_manifest(
    folder: Path,
    song_id: str,
    lane: int = 0,
    title: str = "",
    artist: str = "",
    tracks_root: Path | None = None,
) -> tuple[dict, float, float]:
    """Build a Causal 808 Studio manifest dynamically from any Karaoke library song folder."""
    analysis = json.loads((folder / "analysis.json").read_text(encoding="utf-8"))
    rows = _extract_rows_from_obj(analysis)
    ext = analysis.get("extraction") or {}
    raw_beats = [float(x) for x in (ext.get("beats") or [])]
    raw_downbeats = [float(x) for x in (analysis.get("downbeats") or ext.get("downbeats") or [])]
    bpm = float(analysis.get("bpm") or 100.0)
    key_info = parse_key_signature(analysis.get("key"))

    if not raw_beats and raw_downbeats:
        for a, b in zip(raw_downbeats, raw_downbeats[1:]):
            for k in range(4):
                raw_beats.append(a + (b - a) * k / 4.0)
    if not raw_beats:
        step = 60.0 / max(40.0, bpm)
        raw_beats = [i * step for i in range(320)]
    if not raw_downbeats:
        raw_downbeats = raw_beats[::4]

    # Parse timed lyric rows -> normalized word spans
    parsed_rows = []
    for r in rows:
        if not (isinstance(r, (list, tuple)) and len(r) >= 2):
            continue
        words_txt, spans = r[0], r[1]
        if not isinstance(words_txt, list) or not isinstance(spans, list):
            continue
        wlist = []
        for wt, sp in zip(words_txt, spans):
            if not isinstance(sp, (list, tuple)) or len(sp) < 2:
                continue
            t0, t1 = float(sp[0]) / 1000.0, float(sp[1]) / 1000.0
            if t1 > t0:
                wlist.append({"text": str(wt), "t0": t0, "t1": t1})
        if wlist:
            parsed_rows.append({"t0": wlist[0]["t0"], "t1": wlist[-1]["t1"], "words": wlist})

    first_vox = parsed_rows[0]["t0"] if parsed_rows else raw_downbeats[0]
    last_vox = parsed_rows[-1]["t1"] if parsed_rows else raw_beats[-1]

    # Anchor SONG_T0 cleanly to the downbeat right at (or just before) the first lyric word
    t0_anchor = 0.0
    for db in raw_downbeats:
        if db <= first_vox + 0.12:
            t0_anchor = db
        else:
            break
    t1_end = min(raw_beats[-1] + 2.0, last_vox + 12.0)
    if t1_end <= t0_anchor + 8.0:
        t1_end = t0_anchor + max(24.0, (raw_beats[-1] - t0_anchor))

    # Build relative beats list with bar/beat/chord metadata
    beats_out = []
    rel_beats = []
    bar_idx = 0
    for bt in raw_beats:
        if bt < t0_anchor - 0.02 or bt > t1_end:
            continue
        while bar_idx + 1 < len(raw_downbeats) and raw_downbeats[bar_idx + 1] <= bt + 0.03:
            bar_idx += 1
        rel = round(bt - t0_anchor, 4)
        beat_in_bar = (len(beats_out) % 4) + 1
        beats_out.append({
            "i": len(beats_out),
            "t": rel,
            "bar": bar_idx + 1,
            "beat": beat_in_bar,
            "chord": key_info["key"],
        })
        rel_beats.append(rel)

    # Convert lyric rows to relative seconds
    lyrics_out = []
    for pr in parsed_rows:
        if pr["t1"] < t0_anchor or pr["t0"] > t1_end:
            continue
        lyrics_out.append({
            "t0": round(max(0.0, pr["t0"] - t0_anchor), 3),
            "t1": round(max(0.0, pr["t1"] - t0_anchor), 3),
            "words": [
                {
                    "text": w["text"],
                    "t0": round(max(0.0, w["t0"] - t0_anchor), 3),
                    "t1": round(max(0.0, w["t1"] - t0_anchor), 3),
                }
                for w in pr["words"]
            ],
        })

    # Build clean fixed 16-kick / 32-kick section loops from lyricRegions or evenly chunked 16-beat sections
    loops_out = []
    regions = analysis.get("lyricRegions") or (analysis.get("publishedLyrics") or {}).get("regions") or []
    seen_starts = set()
    sec_counts: dict[str, int] = {}
    for reg in regions:
        rt0 = float(reg.get("startMs", 0)) / 1000.0 - t0_anchor
        rt1 = float(reg.get("endMs", 0)) / 1000.0 - t0_anchor
        if rt1 <= 0 or rt0 >= (t1_end - t0_anchor):
            continue
        s0 = max(0, (_nearest_beat_idx(rel_beats, max(0.0, rt0)) // 4) * 4)
        s1 = _nearest_beat_idx(rel_beats, max(0.0, rt1))
        span = max(16, min(32, ((max(s1 - s0 + 4, 16) + 3) // 4) * 4))
        if s0 in seen_starts or s0 >= len(rel_beats) - 4:
            continue
        seen_starts.add(s0)
        kind = str(reg.get("kind") or "Section").replace("-", " ").title()
        sec_counts[kind] = sec_counts.get(kind, 0) + 1
        label = f"{kind} {sec_counts[kind]}"
        loops_out.append({
            "id": f"sec_{len(loops_out)}",
            "name": label,
            "sub": f"{span} kicks · bar {beats_out[s0]['bar']}+",
            "startStep": s0,
            "len": min(span, max(8, len(rel_beats) - s0)),
        })

    if not loops_out:
        chunk = 16
        for idx, s0 in enumerate(range(0, max(1, len(rel_beats) - 4), chunk)):
            loops_out.append({
                "id": f"sec_{idx}",
                "name": f"Section {idx + 1}",
                "sub": f"{min(chunk, len(rel_beats) - s0)} kicks",
                "startStep": s0,
                "len": min(chunk, len(rel_beats) - s0),
            })
            if len(loops_out) >= 12:
                break

    # Auto-harvest starter lanes from prominent 2-3 word hooks across the channel's lyrics
    palette = ["#5ce1e6", "#6ea8ff", "#a78bfa", "#f472b6", "#fbbf24", "#fb7185", "#34d399", "#ff6b35", "#60a5fa", "#2dd4bf"]
    lanes_out = []
    seen_labels = set()
    for row_idx, lr in enumerate(lyrics_out):
        ws = lr["words"]
        if not ws:
            continue
        # Pick the ending 2-3 word hook of every 2nd/3rd lyric line (most memorable echoes!)
        take = ws[-2:] if len(ws) >= 2 else ws
        lbl = " ".join(w["text"] for w in take).strip(" ,.!?;:")
        key_lbl = lbl.lower()
        if not lbl or key_lbl in seen_labels or len(lbl) < 3:
            continue
        seen_labels.add(key_lbl)
        t0_w = take[0]["t0"]
        t1_w = take[-1]["t1"]
        dur = min(2.4, max(0.32, (t1_w - t0_w) + 0.10))
        st_start = _nearest_beat_idx(rel_beats, t0_w)
        st_unlock = min(len(rel_beats) - 1, max(st_start + 1, _nearest_beat_idx(rel_beats, t1_w)))
        lanes_out.append({
            "id": f"auto-{len(lanes_out)}",
            "label": lbl,
            "color": palette[len(lanes_out) % len(palette)],
            "t0": round(t0_w, 3),
            "t1": round(t1_w, 3),
            "dur": round(dur, 3),
            "step_start": st_start,
            "step_unlock": st_unlock,
            "tone": "wide" if len(lanes_out) % 3 == 1 else ("kanye" if len(lanes_out) % 4 == 3 else "clean"),
            "originEcho": True,
        })
        if len(lanes_out) >= 14:
            break

    manifest = {
        "songId": song_id,
        "lane": lane,
        "channelName": CHANNEL_META[lane]["name"],
        "channelLetter": CHANNEL_META[lane]["letter"],
        "title": title or str(analysis.get("title") or folder.name),
        "artist": artist or str(analysis.get("artist") or ""),
        "bpm": round(bpm, 2),
        "key": key_info["key"],
        "keyInfo": key_info,
        "t0Offset": round(t0_anchor, 4),
        "duration": round(t1_end - t0_anchor, 3),
        "beats": beats_out,
        "lyrics": lyrics_out,
        "loops": loops_out,
        "lanes": lanes_out,
        "isWonderwall": song_id in WONDERWALL_IDS,
    }
    return manifest, t0_anchor, t1_end


class Causal808Server:
    """Loopback HTTP server serving the multi-channel Causal 808 Studio assets and desk bridge API."""

    def __init__(
        self,
        desk=None,
        tracks_root: Path | None = None,
        karaoke_root: Path | None = None,
        cache_root: Path | None = None,
        studio_slug: str = DEFAULT_STUDIO_SLUG,
        builder_script: Path | None = None,
        on_shipped=None,
    ):
        self.desk = desk
        self.tracks_root = Path(tracks_root or DEFAULT_TRACKS_ROOT).resolve()
        self.karaoke_root = Path(karaoke_root or DEFAULT_KARAOKE_ROOT).resolve()
        self.cache_root = Path(cache_root or DEFAULT_CACHE_ROOT).resolve()
        self.studio_slug = studio_slug
        self.builder_script = Path(builder_script) if builder_script is not None else DEFAULT_BUILDER
        self.on_shipped = on_shipped
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._audio_locks: dict[str, threading.Lock] = {}
        self._build_state = {
            "building": False,
            "last_ok": None,
            "message": "Ready",
            "updated_at": None,
        }

    @property
    def arrangement_path(self) -> Path:
        return self.tracks_root / self.studio_slug / DEFAULT_ARRANGEMENT_FILE

    def channel_arrangement_path(self, song_id: str, lane: int) -> Path:
        if not song_id or song_id in WONDERWALL_IDS:
            return self.arrangement_path
        safe = re.sub(r"[^a-zA-Z0-9._-]+", "_", song_id)[:90]
        return self.karaoke_root / "Arrangements" / ".causal-808" / f"{safe}-mic{lane + 1}.json"

    @property
    def port(self) -> int:
        if self._httpd is None:
            return 0
        return int(self._httpd.server_address[1])

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def studio_url_for_lane(self, lane: int = 0) -> str:
        return f"{self.base_url}/{self.studio_slug}/?popup=1&channel={int(lane)}"

    @property
    def studio_url(self) -> str:
        return self.studio_url_for_lane(0)

    def build_status(self) -> dict:
        with self._lock:
            return dict(self._build_state)

    def _channel_info(self, lane: int) -> dict:
        channels = describe_lyric_channels(self.desk)
        if 0 <= lane < len(channels):
            return channels[lane]
        return channels[0]

    def get_channel_manifest(self, lane: int) -> dict:
        info = self._channel_info(lane)
        song_id = info.get("song_id") or SONG_ID
        folder_s = info.get("folder")
        if song_id in WONDERWALL_IDS or not folder_s:
            # Use our ultra-detailed Wonderwall manifest + audio-verified chords!
            w_man_path = self.tracks_root / "wonderwall-808" / "manifest.json"
            w_man = json.loads(w_man_path.read_text(encoding="utf-8")) if w_man_path.is_file() else {"beats": [], "lyrics": [], "lanes": []}
            w_man["songId"] = SONG_ID
            w_man["lane"] = lane
            w_man["channelName"] = CHANNEL_META[lane]["name"]
            w_man["channelLetter"] = CHANNEL_META[lane]["letter"]
            w_man["title"] = "Wonderwall (Causal 808)"
            w_man["artist"] = "Oasis"
            w_man["bpm"] = 88.24
            w_man["key"] = "A major"
            w_man["keyInfo"] = parse_key_signature("A major")
            w_man["isWonderwall"] = True
            return w_man

        folder = Path(folder_s)
        manifest, _t0, _t1 = build_channel_manifest(
            folder,
            song_id=song_id,
            lane=lane,
            title=info.get("title", ""),
            artist=info.get("artist", ""),
            tracks_root=self.tracks_root,
        )
        saved_p = self.channel_arrangement_path(song_id, lane)
        if saved_p.is_file():
            try:
                manifest["savedArrangement"] = json.loads(saved_p.read_text(encoding="utf-8"))
            except Exception:
                pass
        return manifest

    def get_channel_audio_file(self, lane: int, stem: str) -> Path | None:
        info = self._channel_info(lane)
        song_id = info.get("song_id") or SONG_ID
        folder_s = info.get("folder")

        if song_id in WONDERWALL_IDS or not folder_s:
            ww_map = {
                "lead": self.tracks_root / self.studio_slug / "stem-lead.mp3",
                "kick": self.tracks_root / self.studio_slug / "stem-kick.mp3",
                "drums": self.tracks_root / self.studio_slug / "stem-kick.mp3",
                "tambourine": self.tracks_root / self.studio_slug / "stem-tambourine.mp3",
                "acc": self.tracks_root / self.studio_slug / "stem-acc.mp3",
                "backing": self.tracks_root / self.studio_slug / "stem-fm-pad.mp3",
            }
            p = ww_map.get(stem)
            return p if (p and p.is_file()) else None

        folder = Path(folder_s)
        manifest, t0, t1 = build_channel_manifest(folder, song_id=song_id, lane=lane, tracks_root=self.tracks_root)
        dur = max(1.0, t1 - t0)
        src_candidates = {
            "lead": ["guide.wv", "guide.wav", "vocals.wv", "backing.wv"],
            "backing": ["backing.wv", "backing.wav"],
            "drums": ["drums.wv", "drums.wav", "backing.wv"],
            "kick": ["drums.wv", "drums.wav"],
        }.get(stem, [])
        src = next((folder / c for c in src_candidates if (folder / c).is_file()), None)
        if src is None:
            return None

        safe = re.sub(r"[^a-zA-Z0-9._-]+", "_", song_id)[:80]
        cache_dir = self.cache_root / safe
        cache_dir.mkdir(parents=True, exist_ok=True)
        out_mp3 = cache_dir / f"{stem}-{int(round(t0 * 100))}-{int(round(dur * 100))}.mp3"

        with self._lock:
            alock = self._audio_locks.setdefault(str(out_mp3), threading.Lock())
        with alock:
            if out_mp3.is_file() and out_mp3.stat().st_size > 1024:
                return out_mp3
            tmp_mp3 = out_mp3.with_suffix(".tmp.mp3")
            proc = subprocess.run(
                [
                    "ffmpeg", "-v", "error", "-y",
                    "-ss", f"{t0:.4f}", "-t", f"{dur:.4f}",
                    "-i", str(src),
                    "-ac", "2", "-ar", "48000",
                    "-c:a", "libmp3lame", "-b:a", "192k",
                    str(tmp_mp3),
                ],
                capture_output=True,
                check=False,
            )
            if proc.returncode == 0 and tmp_mp3.is_file():
                os.replace(tmp_mp3, out_mp3)
                return out_mp3
            tmp_mp3.unlink(missing_ok=True)
            return None

    def save_arrangement(self, payload: dict, rebuild: bool = False, song_id: str | None = None, lane: int = 0) -> dict:
        if not isinstance(payload, dict):
            raise ValueError("Arrangement payload must be a JSON object")
        if not isinstance(payload.get("lanes"), list) or not isinstance(payload.get("hits"), list):
            raise ValueError("Arrangement payload must include 'lanes' and 'hits' lists")

        sid = song_id or payload.get("songId") or SONG_ID
        target = self.channel_arrangement_path(str(sid), int(lane))
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(f".{target.name}.{os.getpid()}.{time.time_ns()}.tmp")
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, target)

        started_build = False
        if rebuild and str(sid) in WONDERWALL_IDS:
            started_build = self._trigger_rebuild(target)
        elif rebuild:
            with self._lock:
                self._build_state = {
                    "building": False,
                    "last_ok": True,
                    "message": f"Saved channel {CHANNEL_META[int(lane) % 4]['letter']} arrangement ({len(payload['hits'])} hits)",
                    "updated_at": time.time(),
                }

        return {
            "ok": True,
            "saved": str(target),
            "song_id": str(sid),
            "lane": int(lane),
            "hits": len(payload["hits"]),
            "lanes": len(payload["lanes"]),
            "rebuilding": started_build,
        }

    def _trigger_rebuild(self, arrangement_path: Path) -> bool:
        if not self.builder_script or not self.builder_script.is_file():
            with self._lock:
                self._build_state = {
                    "building": False,
                    "last_ok": False,
                    "message": f"Builder not found: {self.builder_script}",
                    "updated_at": time.time(),
                }
            return False

        with self._lock:
            if self._build_state["building"]:
                return True
            self._build_state = {
                "building": True,
                "last_ok": None,
                "message": "Rebuilding Wonderwall (Causal 808) stems…",
                "updated_at": time.time(),
            }

        def _worker():
            env = os.environ.copy()
            if Path("/mnt/storage/holmes-tmp").is_dir():
                env.setdefault("TMPDIR", "/mnt/storage/holmes-tmp")
            try:
                proc = subprocess.run(
                    [
                        "python3",
                        str(self.builder_script),
                        "--arrangement",
                        str(arrangement_path),
                        "--update-web",
                    ],
                    capture_output=True,
                    text=True,
                    env=env,
                    check=False,
                )
                ok = proc.returncode == 0
                msg = (
                    "Shipped to Deck (stems rebuilt)"
                    if ok
                    else (proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else f"Build failed (rc={proc.returncode})")
                )
            except Exception as exc:  # pragma: no cover - defensive
                ok = False
                msg = f"Build error: {exc}"

            with self._lock:
                self._build_state = {
                    "building": False,
                    "last_ok": ok,
                    "message": msg,
                    "updated_at": time.time(),
                }
            if ok and callable(self.on_shipped):
                try:
                    self.on_shipped()
                except Exception:
                    pass

        t = threading.Thread(target=_worker, name="causal-808-rebuild", daemon=True)
        t.start()
        return True

    def autocompose_channel(self, lane: int) -> dict:
        from causal_808_autocompose import auto_compose_arrangement

        info = self._channel_info(lane)
        folder_s = info.get("folder")
        if not folder_s:
            # Fallback to Oasis — Wonderwall when running standalone
            cand = self.karaoke_root / "Songs" / "Oasis — Wonderwall"
            if cand.is_dir():
                folder_s = str(cand)
        if not folder_s or not (Path(folder_s) / "analysis.json").is_file():
            raise ValueError("No analyzed song folder available on this channel")
        arr = auto_compose_arrangement(
            Path(folder_s),
            song_id=info.get("song_id") or SONG_ID,
            lane=lane,
            measure_bass=True,
        )
        return arr

    def start(self) -> str:
        if self._httpd is not None:
            return self.studio_url

        server_ref = self

        class _Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format, *args):  # noqa: A002
                return

            def _send_json(self, code: int, obj: dict) -> None:
                data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                try:
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def _send_file(self, fpath: Path, send_body: bool) -> None:
                size = fpath.stat().st_size
                mime = _guess_mime(fpath)
                range_hdr = self.headers.get("Range")
                if range_hdr:
                    span = _parse_range(range_hdr, size)
                    if span is None:
                        self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                        self.send_header("Content-Range", f"bytes */{size}")
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                    start, end = span
                    length = end - start + 1
                    self.send_response(HTTPStatus.PARTIAL_CONTENT)
                    self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                else:
                    start, end = 0, size - 1
                    length = size
                    self.send_response(HTTPStatus.OK)

                self.send_header("Content-Type", mime)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(length))
                if fpath.suffix.lower() in (".html", ".json", ".js", ".css"):
                    self.send_header("Cache-Control", "no-cache")
                self.end_headers()

                if not send_body or length <= 0:
                    return

                try:
                    with fpath.open("rb") as fp:
                        fp.seek(start)
                        remaining = length
                        while remaining > 0:
                            chunk = fp.read(min(65536, remaining))
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                            remaining -= len(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def _resolve_static(self, raw_path: str) -> Path | None:
                rel = unquote(urlsplit(raw_path).path).lstrip("/")
                if not rel:
                    rel = f"{server_ref.studio_slug}/index.html"
                candidate = (server_ref.tracks_root / rel).resolve()
                try:
                    candidate.relative_to(server_ref.tracks_root)
                except ValueError:
                    return None
                if candidate.is_dir():
                    candidate = candidate / "index.html"
                return candidate if candidate.is_file() else None

            def _handle_read(self, send_body: bool) -> None:
                parsed = urlsplit(self.path)
                path = parsed.path

                if path == "/api/status":
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "ok": True,
                            "studio": server_ref.studio_slug,
                            "arrangement_path": str(server_ref.arrangement_path),
                            "has_builder": bool(server_ref.builder_script and server_ref.builder_script.is_file()),
                        },
                    )
                    return

                if path == "/api/build-status":
                    self._send_json(HTTPStatus.OK, server_ref.build_status())
                    return

                if path == "/api/channels":
                    self._send_json(HTTPStatus.OK, {"ok": True, "channels": describe_lyric_channels(server_ref.desk)})
                    return

                m_man = re.match(r"^/api/channel/([0-3])/manifest$", path)
                if m_man:
                    lane = int(m_man.group(1))
                    try:
                        self._send_json(HTTPStatus.OK, server_ref.get_channel_manifest(lane))
                    except Exception as exc:
                        self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})
                    return

                m_aud = re.match(r"^/api/channel/([0-3])/audio/([a-z0-9_-]+)$", path)
                if m_aud:
                    lane = int(m_aud.group(1))
                    stem = m_aud.group(2)
                    fpath = server_ref.get_channel_audio_file(lane, stem)
                    if fpath is None:
                        self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": f"Audio stem '{stem}' unavailable"})
                        return
                    self._send_file(fpath, send_body=send_body)
                    return

                fpath = self._resolve_static(self.path)
                if fpath is None:
                    self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Not found"})
                    return
                self._send_file(fpath, send_body=send_body)

            def do_HEAD(self) -> None:  # noqa: N802
                self._handle_read(send_body=False)

            def do_GET(self) -> None:  # noqa: N802
                self._handle_read(send_body=True)

            def do_POST(self) -> None:  # noqa: N802
                parsed = urlsplit(self.path)
                m_ac = re.match(r"^/api/channel/([0-3])/autocompose$", parsed.path)
                if m_ac:
                    lane = int(m_ac.group(1))
                    try:
                        arr = server_ref.autocompose_channel(lane)
                        self._send_json(HTTPStatus.OK, {"ok": True, "arrangement": arr})
                    except Exception as exc:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
                    return
                if parsed.path != "/api/save-arrangement":
                    self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Unknown endpoint"})
                    return
                try:
                    clen = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid Content-Length"})
                    return
                if clen <= 0 or clen > 4 * 1024 * 1024:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Payload size out of bounds"})
                    return
                raw = self.rfile.read(clen)
                try:
                    body = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": f"Invalid JSON: {exc}"})
                    return

                rebuild = False
                song_id = None
                lane = 0
                payload = body
                if isinstance(body, dict) and "state" in body and isinstance(body["state"], dict):
                    rebuild = bool(body.get("rebuild", False))
                    song_id = body.get("songId") or body["state"].get("songId")
                    lane = int(body.get("lane", body["state"].get("lane", 0)))
                    payload = body["state"]
                elif isinstance(body, dict):
                    rebuild = bool(body.pop("rebuild", False))
                    song_id = body.get("songId")
                    lane = int(body.get("lane", 0))

                try:
                    res = server_ref.save_arrangement(payload, rebuild=rebuild, song_id=song_id, lane=lane)
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
                    return
                self._send_json(HTTPStatus.OK, res)

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        httpd.daemon_threads = True
        self._httpd = httpd
        self._thread = threading.Thread(target=httpd.serve_forever, name="causal-808-http", daemon=True)
        self._thread.start()
        return self.studio_url

    def close(self) -> None:
        httpd = self._httpd
        self._httpd = None
        if httpd is not None:
            try:
                httpd.shutdown()
            except Exception:
                pass
            try:
                httpd.server_close()
            except Exception:
                pass


class Causal808Popup:
    """Transient operator-desk popup window hosting the multi-channel Causal 808 Lyric Looper."""

    def __init__(
        self,
        desk,
        tracks_root: Path | None = None,
        karaoke_root: Path | None = None,
        cache_root: Path | None = None,
        studio_slug: str = DEFAULT_STUDIO_SLUG,
        builder_script: Path | None = None,
        use_webkit: bool = True,
    ):
        self.desk = desk
        self.use_webkit = use_webkit
        self.active_lane = 0
        self.server = Causal808Server(
            desk=desk,
            tracks_root=tracks_root,
            karaoke_root=karaoke_root,
            cache_root=cache_root,
            studio_slug=studio_slug,
            builder_script=builder_script,
            on_shipped=self._on_stems_shipped,
        )
        self.window: Gtk.Window | None = None
        self.webview = None
        self._status_label: Gtk.Label | None = None
        self._channel_buttons: list[Gtk.ToggleButton] = []
        self._syncing_ch = False
        self._visibility_callbacks: list = []

    def _on_stems_shipped(self) -> None:
        def _notify():
            if self._status_label is not None:
                self._status_label.set_text("Shipped to Deck — stems updated")
            if self.desk is not None:
                try:
                    self.desk.info = "Wonderwall (Causal 808) stems rebuilt"
                except Exception:
                    pass
                current_song = getattr(self.desk, "song", None) or getattr(self.desk, "current_song", None)
                if current_song == SONG_ID and hasattr(self.desk, "reload_performance"):
                    try:
                        self.desk.reload_performance()
                    except Exception:
                        pass
            return False

        GLib.idle_add(_notify)

    def on_visibility_changed(self, callback) -> None:
        self._visibility_callbacks.append(callback)

    def _emit_visibility(self, visible: bool) -> None:
        for cb in list(self._visibility_callbacks):
            try:
                cb(visible)
            except Exception:
                pass

    @property
    def visible(self) -> bool:
        return bool(self.window is not None and self.window.get_visible())

    def _sync_channel_buttons(self) -> None:
        if not self._channel_buttons:
            return
        channels = describe_lyric_channels(self.desk)
        self._syncing_ch = True
        try:
            for lane, btn in enumerate(self._channel_buttons):
                ch = channels[lane]
                btn.set_sensitive(bool(ch["has_lyrics"]))
                btn.set_active(lane == self.active_lane)
                tag = f"{ch['name']} ({ch['letter']})" + (" · Lead" if lane == 0 else "")
                btn.set_label(tag)
                tip = f"{ch['title']} ({ch['word_count']} words)" if ch["has_lyrics"] else "No lyrics on this channel"
                btn.set_tooltip_text(tip)
        finally:
            self._syncing_ch = False

    def select_channel(self, lane: int) -> None:
        self.active_lane = max(0, min(3, int(lane)))
        self._sync_channel_buttons()
        url = self.server.studio_url_for_lane(self.active_lane)
        if self._status_label is not None:
            meta = CHANNEL_META[self.active_lane]
            self._status_label.set_text(f"Channel {meta['letter']} ({meta['name']}) · {url}")
        if self.webview is not None:
            self.webview.load_uri(url)

    def open_channel(self, lane: int = 0) -> None:
        self.active_lane = max(0, min(3, int(lane)))
        was_created = self.window is not None
        self.show()
        if was_created:
            self.select_channel(self.active_lane)

    def _ensure_window(self) -> Gtk.Window:
        if self.window is not None:
            return self.window

        self.server.start()
        url = self.server.studio_url_for_lane(self.active_lane)

        win = Gtk.Window(title="Causal 808 Lyric Looper & Auto-Tune Studio")
        win.set_name("causal-808-popup")
        win.set_default_size(1400, 900)
        win.set_type_hint(Gdk.WindowTypeHint.NORMAL)
        parent_win = getattr(self.desk, "window", None)
        if isinstance(parent_win, Gtk.Window):
            win.set_transient_for(parent_win)

        def _on_delete(_w, _ev):
            win.hide()
            self._emit_visibility(False)
            return True  # keep state & audio graph alive across toggles

        win.connect("delete-event", _on_delete)
        win.connect("show", lambda _w: self._emit_visibility(True))
        win.connect("hide", lambda _w: self._emit_visibility(False))

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        # Compact dark utility bar with per-channel selector pills (all channels that have lyrics!)
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.set_border_width(6)
        title = Gtk.Label(label="Causal 808 Lyric Looper")
        title.set_xalign(0.0)
        bar.pack_start(title, False, False, 4)

        ch_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
        self._channel_buttons = []
        for meta in CHANNEL_META:
            lane = meta["lane"]
            b = Gtk.ToggleButton(label=f"{meta['name']} ({meta['letter']})")
            b.set_name(f"causal_808.channel.{lane + 1}")
            b.connect("toggled", lambda w, l=lane: (not self._syncing_ch and w.get_active() and self.select_channel(l)))
            ch_box.pack_start(b, False, False, 0)
            self._channel_buttons.append(b)
        bar.pack_start(ch_box, False, False, 6)

        status = self._status_label = Gtk.Label(label=f"Channel {CHANNEL_META[self.active_lane]['letter']} · {url}")
        status.set_xalign(0.0)
        bar.pack_start(status, True, True, 6)

        reload_btn = Gtk.Button(label="Reload")
        reload_btn.set_tooltip_text("Reload the Causal 808 Studio for the selected channel")
        reload_btn.connect("clicked", lambda _b: self.reload())
        bar.pack_end(reload_btn, False, False, 0)

        browser_btn = Gtk.Button(label="Open in Browser")
        browser_btn.set_tooltip_text("Open this studio URL in your system browser")
        browser_btn.connect("clicked", lambda _b: webbrowser.open(self.server.studio_url_for_lane(self.active_lane)))
        bar.pack_end(browser_btn, False, False, 0)

        root.pack_start(bar, False, False, 0)

        if self.use_webkit and WebKit2 is not None:
            view = WebKit2.WebView()
            settings = view.get_settings()
            settings.set_enable_javascript(True)
            settings.set_enable_webaudio(True)
            settings.set_enable_html5_local_storage(True)
            settings.set_enable_developer_extras(True)
            if hasattr(settings, "set_media_playback_requires_user_gesture"):
                settings.set_media_playback_requires_user_gesture(False)
            view.load_uri(url)
            self.webview = view
            root.pack_start(view, True, True, 0)
        else:
            fallback = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, valign=Gtk.Align.CENTER)
            fallback.set_border_width(24)
            msg = Gtk.Label(label=f"WebKit2 unavailable — Causal 808 Studio is live at:\n{url}")
            msg.set_selectable(True)
            fallback.pack_start(msg, False, False, 0)
            root.pack_start(fallback, True, True, 0)

        win.add(root)
        self.window = win
        self._sync_channel_buttons()
        return win

    def reload(self) -> None:
        self._sync_channel_buttons()
        if self.webview is not None:
            self.webview.load_uri(self.server.studio_url_for_lane(self.active_lane))

    def show(self) -> None:
        win = self._ensure_window()
        self._sync_channel_buttons()
        win.show_all()
        win.present()

    def hide(self) -> None:
        if self.window is not None:
            self.window.hide()

    def toggle(self, active: bool | None = None) -> bool:
        target = (not self.visible) if active is None else bool(active)
        if target:
            self.show()
        else:
            self.hide()
        return self.visible

    def close(self) -> None:
        self.server.close()
        if self.window is not None:
            try:
                self.window.destroy()
            except Exception:
                pass
            self.window = None
            self.webview = None
