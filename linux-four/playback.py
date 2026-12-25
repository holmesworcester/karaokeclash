"""Playback stems on the clock of each prepared catalog entry."""
import json
from functools import lru_cache

from audio import DATA
import library
from song_key import published_keys
from prepare_backing_harmonies import current_chart, recorded_guide_chart
from prepare_vocal_leads import cache_dir, cached_leads
from vocal_leads import apply_leads, extraction_leads
from library import catalog as runtime_catalog

# These alternate lyric parts share their parent arrangement and clock.
SHARED = {"2Fly - Rap": "2Fly", "Doin' It Right - Vocoder": "Doin' It Right",
          "O Superman - Ah": "O Superman"}


def playback_files(song):
    if song.get("drums"):
        return song["bed"], song["drums"]
    if song.get("playlist"):
        return song["bed"], song["bed"].with_name("drums.wv")
    if song.get("cuts"):
        return song["bed"], song["bed"].with_name("drums.wav")
    if song.get("radioMix"):
        folder = DATA / "private/linux-four/playback/Bellissima - Radio Mix"
        return folder / "backing.wav", folder / "drums.wav"
    name = "Get Low" if song.get("performance") else SHARED.get(song["id"], song["id"])
    folder = DATA / "private/linux-four/playback" / name
    return folder / "backing.wav", folder / "drums.wav"


@lru_cache(maxsize=256)
def manifest_keys(path, size, modified):
    return published_keys(json.loads(path.read_bytes()))


def catalog():
    songs = runtime_catalog()
    radio = DATA / "private/linux-four/playback/Bellissima - Radio Mix"
    if "Bellissima" in songs and all((radio / f).is_file() for f in ("backing.wav", "drums.wav")):
        songs["Bellissima"].update(radioMix=True, artist="DJ Quicksilver", part="Radio Mix",
                                   label="Bellissima · Radio Mix", bpm=135.98, beat_zero=.069,
                                   bed=radio / "backing.wav", guide=None, teaserBar=0)
    keys = {}
    for song in songs.values():
        if song.get("cuts"):
            edition, cut_id = song["id"].split("/", 1)
            if edition not in keys:
                manifest = library.IMPORTS / edition / "song.json"
                try:
                    st = manifest.stat()
                    keys[edition] = manifest_keys(manifest, st.st_size, st.st_mtime_ns)
                except FileNotFoundError:
                    keys[edition] = {}
            song.update(keys[edition].get(cut_id, {}))
            if not song.get("vocalLeads"):
                leads = cached_leads(cache_dir(DATA), library.IMPORTS, song["id"])
                if not leads and song.get("extraction"):
                    leads = extraction_leads(song["extraction"], library.IMPORTS/edition,
                                             song.get("rows", {}).get("lead", []))
                apply_leads(song, leads)
        backing = playback_files(song)[0]
        if backing and song.get("cuts") and "backingHarmonyMs" not in song:
            score = backing.with_name("backing-harmonies.json")
            if score.is_file():
                line = json.loads(score.read_bytes())
                if current_chart(line, song, songs.get(line.get("backingId")), backing):
                    song["backingHarmonyMs"] = line["backingHarmonyMs"]
        if backing and not song.get("cuts") and "backingHarmonyMs" not in song:
            chart = recorded_guide_chart(DATA/"private/linux-four/playback"/song["id"], song["id"],
                                         song.get("guide"), backing, song.get("rows", {}).get("lead", []))
            if chart:
                song["backingHarmonyMs"] = chart
        song["carrierBacking"] = backing
    return songs
