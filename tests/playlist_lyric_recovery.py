"""Replay misheard vocals with no saved lyric choices, clocks, or corrections."""
from contextlib import contextmanager
import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from import_queue import read, save
from published_clock import corroborated

DATA = Path(os.environ.get("KARAOKE_DATA","/mnt/storage/holmes-karaoke"))
CHECKOUT = Path(__file__).resolve().parents[1]


def backfill(env):
    subprocess.run([CHECKOUT/"scripts/backfill-playlist-lyrics","--workers","1","--retry-passes","0"],
                   env=env,check=True)


@contextmanager
def recovered(artist, title, folder):
    """Run the backfill on an isolated copy that holds only the recording and what recognition heard."""
    job_source, = (DATA/"private/playlist-extraction/recordings").glob(folder+"--*")
    with TemporaryDirectory() as tmp:
        isolated = Path(tmp)
        job = isolated/"private/playlist-extraction/recordings"/job_source.name
        job.mkdir(parents=True)
        downloads = isolated/"private/playlist-masters"
        downloads.mkdir()
        web = isolated/"tracks/chord-progressions"
        web.mkdir(parents=True)
        track = f"{artist} - {title}"
        save(downloads/"manifest.json",{track:read(job_source/"source.json")["manifest"]})
        env = dict(os.environ,KARAOKE_DATA=str(isolated),
                   KARAOKE_LYRIC_INDEX=str(DATA/"private/published-lyrics/index.sqlite3"),
                   KARAOKE_DETTATO_HOME=str(DATA/"private/dettato-2.0.1"),
                   KARAOKE_SONG_MODELS=str(DATA/"private/song-analysis"),
                   KARAOKE_ANALYSIS_PYTHON=str(DATA/"private/voice-transform/env/bin/python"))
        for name in ("source.json","rows.json","guide.wv"):
            (job/name).symlink_to(job_source/name)
        raw = read(job/"rows.json")
        meta = dict(artist=artist,title=title,rows=raw,lyricTiming=read(job_source/"lyric-timing.json"))
        save(job/"analysis.json",meta)
        save(job/"complete.json",dict(lyrics=meta["lyricTiming"]["method"],wordCount=sum(len(ws) for ws,_ in raw)))
        backfill(env)
        assert title in (web/"lyric-review.html").read_text()
        assert read(job/"published-form.json").get("publishedAlignment"), read(job/"published-clock-review.json")
        assert read(job/"rows.json")==raw
        yield job, env, raw


def sung(rows):
    return [w.strip(".,!?").casefold() for ws,_ in rows for w in ws]


def count(words, phrase):
    phrase = phrase.split()
    return sum(words[i:i+len(phrase)]==phrase for i in range(len(words)))


def album_words_replace_mishearings():
    with recovered("Chumbawamba","Tubthumping","chumbawamba-tubthumping") as (job,env,raw):
        recognized = [w for ws,_ in raw for w in ws]
        assert "towel" in recognized and "tiny" in recognized
        displayed = read(job/"analysis.json")
        words = sung(displayed["rows"])
        hook, danny = count(words,"i get knocked down"), count(words,"danny boy")
        # The 28th is sung at 3:53, in the fade-out.
        assert hook == 28 and danny == 3 and "tiny" not in words and "towel" not in words, (hook,danny)
        assert {"verse","chorus"} <= {r["kind"] for r in displayed["lyricRegions"]}
        stamp = (job/"analysis.json").stat().st_mtime_ns
        backfill(env)
        assert (job/"analysis.json").stat().st_mtime_ns==stamp
        print(json.dumps(dict(hooks=hook,dannyBoy=danny)))


def the_voice_overrules_recognition():
    """Recognition took this song for Welsh. The timing model hears the published words anyway."""
    with recovered("The Cure","Close to Me","the-cure-close-to-me") as (job,_,raw):
        review, clock = read(job/"published-clock-review.json"), read(job/"published-clock.json")
        assert (review["recognizedLanguage"],review["alignmentLanguage"]) == ("cy","en"), review
        assert not corroborated(clock["windows"]), clock["windows"]
        words = sung(read(job/"analysis.json")["rows"])
        assert words == sung(clock["rows"]), "a misheard word is still on the sheet"
        assert count(words,"close to me") >= 2 and count(sung(raw),"close to me") < count(words,"close to me"), words
        print(json.dumps(dict(closeToMe=count(words,"close to me"),source=clock["source"],voiceFit=clock["voiceFit"])))


if __name__ == "__main__":
    album_words_replace_mishearings()
    the_voice_overrules_recognition()
