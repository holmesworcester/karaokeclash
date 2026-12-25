"""Replay the original misheard vocal with no saved lyric choices, clocks, or corrections."""
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from import_queue import read, save


def main():
    data = Path(os.environ.get("KARAOKE_DATA","/mnt/storage/holmes-karaoke"))
    root = data/"private/playlist-extraction/recordings"
    job_source, = root.glob("chumbawamba-tubthumping--*")
    checkout = Path(__file__).resolve().parents[1]
    with TemporaryDirectory() as tmp:
        isolated = Path(tmp)
        job = isolated/"private/playlist-extraction/recordings"/job_source.name
        job.mkdir(parents=True)
        downloads = isolated/"private/playlist-masters"
        downloads.mkdir()
        web = isolated/"tracks/chord-progressions"
        web.mkdir(parents=True)
        track = "Chumbawamba - Tubthumping"
        save(downloads/"manifest.json",{track:read(job_source/"source.json")["manifest"]})
        env = dict(os.environ,KARAOKE_DATA=str(isolated),
                   KARAOKE_LYRIC_INDEX=str(data/"private/published-lyrics/index.sqlite3"),
                   KARAOKE_DETTATO_HOME=str(data/"private/dettato-2.0.1"),
                   KARAOKE_SONG_MODELS=str(data/"private/song-analysis"),
                   KARAOKE_ANALYSIS_PYTHON=str(data/"private/voice-transform/env/bin/python"))
        for name in ("source.json","rows.json","guide.wv"):
            (job/name).symlink_to(job_source/name)
        raw = read(job/"rows.json")
        recognized = [w for ws,_ in raw for w in ws]
        assert "towel" in recognized and "tiny" in recognized
        meta = dict(artist="Chumbawamba",title="Tubthumping",rows=raw,lyricTiming=read(job_source/"lyric-timing.json"))
        save(job/"analysis.json",meta)
        save(job/"complete.json",dict(lyrics=meta["lyricTiming"]["method"],wordCount=len(recognized)))
        subprocess.run([checkout/"scripts/backfill-playlist-lyrics","--workers","1","--retry-passes","0"],
                       env=env,check=True)
        assert "Tubthumping" in (web/"lyric-review.html").read_text()
        report = read(job/"published-form.json")
        assert report.get("publishedAlignment"), read(job/"published-clock-review.json")
        displayed = read(job/"analysis.json")
        words = [w.strip(".,!?").casefold() for ws,_ in displayed["rows"] for w in ws]
        hook = sum(words[i:i+4]==["i","get","knocked","down"] for i in range(len(words)))
        danny = sum(words[i:i+2]==["danny","boy"] for i in range(len(words)))
        assert hook == 27 and danny == 3 and "tiny" not in words and "towel" not in words
        assert {"verse","chorus"} <= {r["kind"] for r in displayed["lyricRegions"]}
        assert read(job/"rows.json")==raw
        stamp = (job/"analysis.json").stat().st_mtime_ns
        subprocess.run([sys.executable,checkout/"linux-four/playlist_extraction.py","--one",track],
                       env=env,check=True)
        assert (job/"analysis.json").stat().st_mtime_ns==stamp
        print(json.dumps(dict(hooks=hook, dannyBoy=danny, alignment=report["publishedAlignment"])))


if __name__ == "__main__":
    main()
