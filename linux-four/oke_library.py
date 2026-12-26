"""The recordings and arrangements visible in Compose, independent of the play queue."""
from collections import defaultdict
import os
from pathlib import Path
import re
import tempfile
import karaoke_files as files

from desk_catalog import SectionLoop
from lyric_censor import censor_text
from song_builder_store import VersionStore, database_path


def normalized(text):
    return "".join(re.findall(r"\w+", text.casefold()))


def source_name(title):
    return "".join(word[:1].upper() + word[1:] for word in re.findall(r"\w+", title))


def original_lines(desk, key):
    """Yield timed rows and named instrumental passages on the full recording clock."""
    loops = desk.loops.get(key, {})
    full = loops.get("full")
    song = desk.songs[full.source if full else key]
    start = song.get("start", 0)
    events = []
    for lane in song.get("rows", {}).values():
        for words, spans in lane:
            if words:
                events.append((spans[0][0] / 1000 if spans else 0, 1, censor_text(" ".join(words))))
    for role, section in loops.items():
        if role.startswith("section/") and isinstance(section, SectionLoop):
            events.append((section.begin - start, 0, section.label))
    for seconds, lyric, text in sorted(events, key=lambda e: e[:2]):
        stamp = int(max(0, seconds))
        yield f"{stamp // 60}:{stamp % 60:02}", bool(lyric), text


def save_piece(directory, pieces, key, title, text, version=None):
    """Keep a stable identity across renames, including copies with identical names."""
    directory.mkdir(parents=True, exist_ok=True)
    if key is None:
        stem = re.sub(r"[^\w]+", "-", title.casefold()).strip("-") or "untitled"
        stem = stem[:50]
        slug = stem
        n = 1
        while "oke:" + slug in pieces or (directory / (slug + ".oke")).exists():
            n += 1
            slug = f"{stem}-{n}"
        key = "oke:" + slug
    # Reserve a separate folder for edits to imported arrangements.
    if key.startswith("arr:"):
        directory = directory / "imported"
        directory.mkdir(exist_ok=True)
    filename = key.split(":", 1)[-1] + ".oke"
    if Path(filename).name != filename:
        raise ValueError("Invalid arrangement name")
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            temp.replace(directory / filename)
        finally:
            temp.unlink(missing_ok=True)
    pieces[key] = dict(title=title, text=text, version=version)
    return key


class ComposeCatalog:
    def __init__(self, desk):
        self.desk = desk
        self.works = {}
        self.using = defaultdict(set)

    def refresh(self):
        import oke
        d = self.desk
        self.by_id = {d.recordings.get(k, k): k for k in d.browser_songs}
        self.by_title = defaultdict(list)
        for key in d.browser_songs:
            self.by_title[normalized(d.songs[key]["title"])].append(key)
        if d.versions.library:
            works = files.scan(d.versions.library, d.versions.details)
        else:
            works = self._legacy_works()
        self.works = works
        self.using.clear()
        rows = {}
        for key, work in works.items():
            text = work.get("text") or ""
            try:
                meta = oke.metadata(text)
            except ValueError:
                meta = dict(status=None, starred=False, tags=[])
            work["status"] = meta["status"]
            work["starred"] = meta["starred"]
            work["tags"] = meta["tags"]
            lead = self.by_id.get(work.get("lead"), work.get("lead"))
            sources = {self.by_id.get(k, k) for k in work.get("sources", [])}
            if not work.get("version"):
                for label, part in re.findall(r"^A leads ([\w-]+)\.([\w-]+)", text, re.M):
                    lead = self.resolve(label)
                    if not lead and part != "full":
                        options = [k for k in self.by_title[normalized(label)] if d.songs[k].get("playlist")]
                        if len(options) == 1:
                            lead = options[0]
                for label in re.findall(r'" in ([\w-]+)', text):
                    sources.add(self.resolve(label))
            sources.discard(None)
            if lead:
                sources.add(lead)
            work["song"] = lead
            source = d.songs.get(lead) or d.versions.extra.get(lead, {})
            words = [text, str(work.get("path", ""))]
            if meta["starred"]:
                words.extend(("star", "starred", "approved", "★"))
            if meta["status"]:
                words.append(meta["status"])
            for tag in meta["tags"]:
                words.extend((tag, "#" + tag))
            for song in sources:
                self.using[song].add(key)
                s = d.songs.get(song) or d.versions.extra.get(song, {})
                words.extend((song, s.get("artist", ""), s.get("title", ""), s.get("words", "")))
            source_title = source.get("title", "")
            rows[key] = dict(
                title=source_title or work["title"],
                artist=("⚠ " + work["error"] if work.get("error") else work["title"] if source_title else ""),
                bpm=source.get("bpm"),
                words=" ".join(words),
                available=(False, False, False),
                arrangement=True,
                starred=meta["starred"],
                status=meta["status"],
                tags=meta["tags"],
            )
        return rows

    def _legacy_works(self):
        d = self.desk
        works = {}
        for rec, options in d.versions.by_song.items():
            for vid, name, _ in options:
                meta = d.versions.details.get(vid, {})
                works["arr:" + vid] = dict(title=name, text=meta.get("text"), version=vid,
                                           lead=rec, sources=meta.get("sources", [rec]))
        for key, piece in d.session.get("oke_pieces", {}).items():
            base = d.versions.details.get(piece.get("version"), {})
            works[key] = {**base, **piece}
        return works

    def directory(self, piece):
        path = self.works.get(piece, {}).get("path")
        if path:
            return path.parent
        if self.desk.versions.library:
            return self.desk.versions.library / "Arrangements"
        from desk import STATE
        return STATE.parent / "pieces"

    def write(self, key, title, text, version, previous):
        library = self.desk.versions.library
        if not library:
            return save_piece(self.directory(key), self.desk.session.setdefault("oke_pieces", {}),
                              key, title, text, version)
        directory = library / "Arrangements"
        work = self.works.get(key)
        if key and not work:
            raise ValueError("This arrangement moved or was deleted. Reopen it or Save As.")
        if work:
            path = work["path"]
            if previous is None:
                raise ValueError("Reopen the current file or use Save As.")
            target = path
            if title != work["title"]:
                prefix = path.stem.partition(" — ")[0] + " — " if " — " in path.stem else ""
                target = path.with_name(prefix + files.safe_name(title) + ".oke")
                if path.read_text(encoding="utf-8") != previous:
                    raise ValueError("This arrangement changed on disk. Reopen it or Save As.")
            files.save_file(library, target, text, previous=previous if target == path else None)
            if target != path:
                files.revisions(library, path, path.read_bytes())
                path.unlink()
        else:
            target = files.available(directory / (files.safe_name(title) + ".oke"))
            files.save_file(library, target, text)
        if version:
            files.remember(library, target, version, text)
        return "oke:" + str(target.relative_to(directory))

    def add_lyrics(self, rows):
        # Reuse the searchable recording sheets already indexed by SongLibrary.
        for song, keys in self.using.items():
            if song in rows:
                for key in keys:
                    rows[key].terms += " " + rows[song].terms

    def resolve(self, label):
        if label in self.by_id:
            return self.by_id[label]
        candidates = self.by_title.get(normalized(label), ())
        if len(candidates) == 1:
            return candidates[0]
        return None

    def label(self, key):
        title = self.desk.songs[key]["title"]
        rec = self.desk.recordings.get(key, key)
        name = source_name(title)
        if not rec.startswith("playlist-") and name and self.resolve(name) == key:
            return name
        if re.fullmatch(r"[\w-]+", rec):
            return rec
        return name

    def text(self, key):
        if key not in self.works:
            return f"A leads {self.label(key)}.full\n"
        work = self.works[key]
        if work.get("text") is None:
            # Older Song Builder takes have a score but no authored text. Don't
            # extract the media or interpret this approximation to play them.
            from song_builder_desk import _synthesize_oke
            store = VersionStore(database_path(), read_only=True)
            draft = store.read(work["version"])
            sources = store.sources(work["version"], audio=False)
            work["text"] = _synthesize_oke(draft, sources[draft["song"]], sources)
        return work["text"]
