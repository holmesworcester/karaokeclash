"""Disk library. Paths determine membership. Cached takes never add a browser row."""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
from time import time_ns
import zlib


def root():
    override = os.environ.get("KARAOKE_LIBRARY")
    if override:
        return Path(override).expanduser().absolute()
    if os.environ.get("KARAOKE_SONG_BUILDER_DB") or os.environ.get("KARAOKE_STATE"):
        return None  # Isolated test sessions and alternate stores opt in explicitly.
    folder = Path(os.environ.get("KARAOKE_DATA", "/mnt/storage/holmes-karaoke")) / "Karaoke"
    return folder if folder.is_dir() else None


def safe_name(label):
    return re.sub(r'[/\\:\x00-\x1f]+', ' - ', label).strip(" .")[:110] or "Untitled"


def available(path):
    candidate = path
    n = 1
    while candidate.exists() or candidate.is_symlink():
        n += 1
        if path.suffix.lower() == ".oke":
            candidate = path.with_name(f"{path.stem} ({n}){path.suffix}")
        else:
            candidate = path.with_name(f"{path.name} ({n})")
    return candidate


@contextmanager
def atomic(path, *, new=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
        temp = Path(output.name)
        try:
            yield output
            output.flush()
            os.fsync(output.fileno())
            output.close()
            if new:
                os.link(temp, path)
            else:
                temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def write_json(path, obj):
    with atomic(path) as out:
        out.write(json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2).encode())


def read_json(path):
    return json.loads(path.read_bytes())


def link_media(source, dest):
    """Only immutable media are shared. Do not follow links in the destination."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        return
    try:
        os.link(source.resolve(strict=True), dest)
    except FileExistsError:
        return
    except OSError:
        try:
            with atomic(dest, new=True) as out, source.open("rb") as f:
                shutil.copyfileobj(f, out, 1024*1024)
            shutil.copystat(source, dest)
        except FileExistsError:
            return


def local(directory, name):
    if not name or Path(name).is_absolute() or ".." in Path(name).parts:
        raise ValueError(f"Expected a relative filename under {directory.name}")
    path = directory / name
    if not path.resolve().is_relative_to(directory.resolve()):
        raise ValueError(f"Outside {directory.name}: {name}")
    return path


def _scan_dir(directory, suffix, *, with_stamp=False):
    try:
        entries = list(os.scandir(directory))
    except OSError:
        return
    entries.sort(key=lambda e: e.name)
    subdirs = []
    for entry in entries:
        try:
            is_link = entry.is_symlink()
        except OSError:
            continue
        if is_link:
            continue
        try:
            if entry.is_dir(follow_symlinks=False):
                subdirs.append(entry.path)
                continue
            if not entry.name.lower().endswith(suffix) or not entry.is_file(follow_symlinks=False):
                continue
            if with_stamp:
                st = entry.stat(follow_symlinks=False)
                yield Path(entry.path), (st.st_ino, st.st_mtime_ns, st.st_ctime_ns, st.st_size)
            else:
                yield Path(entry.path)
        except OSError:
            continue
    for sub in subdirs:
        yield from _scan_dir(sub, suffix, with_stamp=with_stamp)


def files(folder, suffix):
    yield from _scan_dir(folder, suffix, with_stamp=False)


def stamped_files(folder, suffix):
    yield from _scan_dir(folder, suffix, with_stamp=True)


def stamp(path):
    try:
        st = path.stat()
        return (st.st_ino, st.st_mtime_ns, st.st_ctime_ns, st.st_size)
    except OSError:
        return None


def arrangement_stamp(library):
    return [item for folder, suffix in (("Arrangements", ".oke"), ("Sounds", ".sound"),
            ("Arrangements", (".sound", ".chant")), ("Chants", ".chant"))
            for item in stamped_files(library / folder, suffix)]


def fingerprint(text, directory):
    import oke
    from oke_sounds import import_file
    digest = sha256(oke.strip_metadata(text).encode())
    for filename in re.findall(r'^import [\w-]+ from "([^"]+)"\s*$', text, re.M):
        try:
            data = import_file(directory, filename).read_bytes()
        except (OSError, ValueError):
            return None
        digest.update(sha256(data).digest())
    return digest.hexdigest()


def revisions(library, path, data):
    """History is outside the watched folders, so old text never reappears."""
    name = path.relative_to(library)
    archive = library / "History" / "Edits" / name / sha256(data).hexdigest()
    if not archive.is_file():
        with atomic(archive) as out:
            out.write(data)


def save_file(library, path, text, *, previous=None):
    directory = library / "Arrangements"
    if not path.is_relative_to(directory) or path.is_symlink():
        raise ValueError("Choose a local arrangement")
    local(directory, path.relative_to(directory))
    before = path.read_text(encoding="utf-8") if path.exists() else None
    if before != previous:
        raise ValueError("This file changed on disk. Reopen it or Save As to keep both edits.")
    if before is not None:
        revisions(library, path, path.read_bytes())
    with atomic(path, new=before is None) as out:
        out.write(text.encode())


def remember(library, path, version, text):
    """Keep the take ID only while the file and imported settings match."""
    key = str(path.relative_to(library / "Arrangements"))
    signature = fingerprint(text, path.parent)
    if signature:
        write_json(library / "History" / "Links" / (sha256(key.encode()).hexdigest()+".json"),
                   dict(file=key, version=version, signature=signature, saved=time_ns()))


def publish(library, text, title, version, source):
    target = available(library / "Arrangements" / (safe_name(source) + " — " + safe_name(title) + ".oke"))
    save_file(library, target, text)
    remember(library, target, version, text)
    return target


def scan(library, details):
    directory = library / "Arrangements"
    rows = {}
    links = {}
    for entry in files(library / "History" / "Links", ".json"):
        try:
            item = read_json(entry)
            if (isinstance(item, dict) and item["version"] in details and item.get("signature")
                    and isinstance(item.get("file"), str)):
                local(directory, item["file"])
                links[item["file"]] = item
        except (KeyError, TypeError, ValueError, OSError):
            continue  # A damaged cache must never suppress an arrangement.
    for path in files(directory, ".oke"):
        key = str(path.relative_to(directory))
        name = path.stem.split(" — ", 1)[-1]
        item = dict(path=path, title=name, version=None, text="")
        rows["oke:"+key] = item
        try:
            text = item["text"] = path.read_text(encoding="utf-8")
            if "\x00" in text:
                item["text"] = ""
                raise ValueError("Expected a UTF-8 arrangement")
            if path.name.endswith(".graph.oke"):
                from oke_graph import parse_graph
                graph = parse_graph(text, source_path=path)
                item.update(graph=graph, title=graph.title)
                continue
            signature = fingerprint(text, path.parent)
            match = links.get(key)
            if not match:
                # A rename should retain the exact mix. Copies remain independent.
                candidates = [x for x in links.values() if x["signature"] == signature
                              and not local(directory, x["file"]).exists()]
                if len(candidates) == 1:
                    match = candidates[0]
            if match and signature and signature == match["signature"]:
                import oke
                oke.metadata(text)  # Still report malformed status/tag directives on cached takes.
                version = match["version"]
                meta = details[version]
                if meta.get("text") is None or oke.strip_metadata(meta["text"]) == oke.strip_metadata(text):
                    item.update(version=version, lead=meta["lead"], sources=meta["sources"])
            if not item["version"]:
                import oke
                oke.parse(text, directory=path.parent)
        except (OSError, ValueError, KeyError, TypeError) as error:
            item["error"] = str(error)
    return rows


def archive_version(library, store, db, draft):
    """Store an immutable take outside SQLite, deduplicating scores and audio."""
    history = library / "History"
    sources = {}
    for song, digest, packed in db.execute("SELECT song,hash,data FROM sources JOIN snapshots USING(hash) "
                                            "WHERE version=?", (draft["id"],)):
        sources[song] = digest
        target = history / "Scores" / (digest+".json")
        if target.exists():
            continue
        raw = zlib.decompress(packed)
        score = json.loads(raw)
        assets = set(score.get("_media", {}).values())
        if score.get("_fontDigest"):
            assets.add(score["_fontDigest"])
        for token in assets:
            dest = history / "Media" / token
            if not dest.exists():
                link_media(Path(store.materialize(db, token)), dest)
        with atomic(target) as out:
            out.write(raw)
    write_json(history / "Versions" / (draft["id"] + ".json"), dict(draft=draft, sources=sources))


def index_versions(library, db):
    """Reconstruct a missing index without copying gigabytes of audio into it."""
    import logging
    history = library / "History"
    for path in files(history / "Versions", ".json"):
        try:
            item = read_json(path)
            draft = item["draft"]
            score_rows = []
            for song, digest in item["sources"].items():
                raw = local(history / "Scores", digest + ".json").read_bytes()
                if sha256(raw).hexdigest() != digest:
                    raise ValueError(f"Archived score is damaged: {digest}")
                score_rows.append((song, digest, raw))
            db.execute("INSERT OR IGNORE INTO versions VALUES(?,?,?,?,?,?)",
                       (draft["id"], draft["song"], draft["name"], draft["final"], draft["created"],
                        json.dumps(draft, ensure_ascii=False)))
            for song, digest, raw in score_rows:
                db.execute("INSERT OR IGNORE INTO snapshots VALUES (?,?)", (digest, zlib.compress(raw, 3)))
                db.execute("INSERT OR IGNORE INTO sources VALUES (?,?,?)", (draft["id"], song, digest))
        except (OSError, ValueError, KeyError, TypeError, zlib.error) as exc:
            logging.warning("Skipping damaged archived version %s: %s", path.name, exc)
    if (history / "Reviews.json").exists():
        try:
            reviews = read_json(history / "Reviews.json")
            if isinstance(reviews, dict):
                for table, values in reviews.items():
                    if table in TABLES and isinstance(values, list) and values and isinstance(values[0], list):
                        db.executemany(f"INSERT OR IGNORE INTO {table} VALUES ({','.join('?'*len(values[0]))})", values)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            logging.warning("Skipping damaged Reviews.json: %s", exc)


TABLES = ("favorites", "fun_ratings", "lyric_reviews")


def archive_reviews(library, db):
    if library:
        write_json(library / "History" / "Reviews.json", {
            name: [list(row) for row in db.execute("SELECT * FROM " + name)] for name in TABLES})


MIX_KEYS = ("version_sounds", "version_robots", "version_midi", "named_playlists")
