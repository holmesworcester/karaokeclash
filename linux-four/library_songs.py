"""One original per Songs/.../song.json. Relative media paths move with the folder."""
import math
import re

from karaoke_files import files, local, read_json, stamp


def media(folder, name):
    path = local(folder, name)
    if not path.is_file() or not path.stat().st_size:
        raise ValueError(f"Missing or empty file: {name}")
    return path


class SongFolders:
    def __init__(self, root):
        self.library = root
        self.songs = root / "Songs"
        self.items = {}
        self.errors = {}
        self.cache = {}
        self.ready = False

    def signature(self):
        return [(path, stamp(path)) for path in files(self.songs, (".json",".mid",".wav",".wv",".flac"))]

    def refresh(self):
        items, errors, cache = {}, {}, {}
        for path in files(self.songs, ".json"):
            if path.name != "song.json":
                continue
            signature = stamp(path)
            try:
                if path in self.cache and signature == self.cache[path][0]:
                    entry = self.cache[path][1]
                else:
                    entry = read_json(path)
                if not isinstance(entry, dict) or not isinstance(entry.get("title"), str) or not entry["title"].strip():
                    raise ValueError("Missing song title")
                if not isinstance(entry.get("artist", ""), str):
                    raise ValueError("Invalid artist")
                key = entry["id"]
                if not isinstance(key, str) or not re.fullmatch(r"[\w-]+", key):
                    raise ValueError("Expected a stable id using letters, digits, underscores or hyphens")
                if "editions" not in entry and not key.startswith("playlist-"):
                    key = "playlist-" + key
                if key in items:
                    raise ValueError(f"Duplicate recording id {key}")
                cache[path] = signature, entry
                items[key] = (path.parent, entry)
            except (ValueError, TypeError, KeyError, OSError) as exc:
                errors[path] = str(exc)
        self.cache, self.items, self.errors, self.ready = cache, items, errors, True

    def get(self, key):
        if not self.ready:
            self.refresh()
        if key not in self.items:
            raise KeyError(f"No song.json for {key}")
        return self.items[key]

    def folder(self, key):
        return self.get(key)[0]

    def source(self, key):
        folder, item = self.get(key)
        path = folder / "source.json"
        data = read_json(path) if path.exists() else {}
        return dict(data, seconds=item.get("seconds", data.get("seconds")))

    def analysis(self, key):
        folder, item = self.get(key)
        if "analysis" in item:
            return read_json(media(folder, item["analysis"]))
        data = dict(item)
        if "lyrics" in item:
            data["rows"] = read_json(media(folder, item["lyrics"]))
        data.setdefault("rows", [])
        if not data.get("downbeats"):
            bpm = float(data["bpm"])
            length = float(data["seconds"])
            if not (math.isfinite(bpm) and math.isfinite(length) and 0 < bpm and 0 < length):
                raise ValueError("Expected positive bpm and duration")
            data["downbeats"] = [i*240/bpm for i in range(math.ceil(length*bpm/240)+1)]
        data.setdefault("extraction", {"parts": {"score": dict(midi=item["midi"], role="instrument", label="Score")}})
        return data

    def recordings(self):
        self.refresh()
        rows = []
        for key, (folder, info) in self.items.items():
            path = folder / "song.json"
            try:
                row = dict(id=key, title=info["title"], artist=info.get("artist",""), chant=info.get("chant",False))
                if "editions" in info:
                    row.update(key=info["key"], revision=str(path.stat().st_mtime_ns))
                else:
                    for field in ("backing", "guide", "drums", "midi"):
                        media(folder, info[field])
                    row.update(playlist=True, revision=str(self.revision(key)))
                rows.append(row)
            except (ValueError, TypeError, KeyError, OSError) as exc:
                self.errors[path] = str(exc)
        return rows

    def revision(self, key):
        folder, info = self.get(key)
        names = ["song.json", "timing.json", "source.json", "parts/parts.json",
                 *(info[k] for k in ("backing","drums","guide","midi","analysis","lyrics") if k in info)]
        return max((s[1] for n in names if (s := stamp(folder / n))), default=0)

    def score(self, key):
        folder, item = self.get(key)
        if not item.get("score"):
            raise ValueError(f"{item['title']} has no arranged score")
        score = read_json(media(folder, item["score"]))
        stems = {role:str(media(folder, path)) for role,path in score.pop("stems").items()}
        score.update(title=item["title"], artist=item.get("artist", ""), _stems=stems,
                     revision=str(self.revision(key)))
        font = self.library / "Scores/soundfont.sf2"
        if font.is_file():
            score["_soundfont"] = str(font)
        if (folder / "continuous").is_dir():
            score["_continuous"] = str(folder / "continuous")
        return score

    def editions(self, *, rescan=True):
        if rescan:
            self.refresh()
        result = {}
        for key, (folder, info) in self.items.items():
            if "editions" not in info:
                continue
            try:
                cuts = {}
                for source in info["editions"]:
                    cut = dict(source)
                    for attr in ("bed", "drums", "guide", "keyChangeBacking", "carrierBacking"):
                        if cut.get(attr):
                            cut[attr] = media(folder, cut[attr])
                    if cut["id"] == info["key"]:
                        cut.update(title=info["title"], artist=info.get("artist",""))
                    cuts[cut["id"]] = cut
                if info["key"] not in cuts or cuts.keys() & result.keys():
                    raise ValueError("Duplicate or missing edition")
                result.update(cuts)
            except (OSError, ValueError, TypeError, KeyError) as error:
                self.errors[folder/"song.json"] = str(error)
        return result
