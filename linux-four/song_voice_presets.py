"""Versioned song sounds. Saved IDs identify immutable patches across editor and desk."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Sound:
    label: str
    source: str
    engine: str = "Clear"
    bands: int = 24
    low: int = 80
    high: int = 8400
    formant: float = 0
    attack: float = 5
    release: float = 35
    consonants: float = 0.5
    brightness: float = 0.75
    unison: float = 0
    through: float = 0
    bass_db: float = 0
    air_db: float = 0
    # TAL's internal MIDI-driven oscillator levels and ensemble.
    saw: float = 0.8
    pulse: float = 0.3
    chorus: float = 0
    vocal_ensemble: bool = False

    def parameters(self):
        # The native BuilderEngine enum uses this order.
        engines = ("Clear", "Hold", "Talk box", "Fixed", "TAL", "Tunelet", "Chorale",
                   "Syllable loop", "Articulated Hold", "TAL vocal ensemble", "Desk clear")
        return [
            engines.index("TAL vocal ensemble" if self.vocal_ensemble else self.engine),
            self.bands,
            self.low,
            self.high,
            self.formant,
            self.attack,
            self.release,
            self.consonants,
            self.brightness,
            self.unison,
            self.through,
            self.saw,
            self.pulse,
            self.chorus,
            self.bass_db,
            self.air_db,
        ]


SOUNDS = {
    "desk-clear": Sound("Desk default", "Original builder vocoder", "Desk clear"),
    "love-lockdown": Sound(
        "Kanye West · Love Lockdown", "Auto-Tune on a solo vocal", "Tunelet", bass_db=-1.5, air_db=-5
    ),
    "hide-and-seek": Sound(
        "Imogen Heap · Hide and Seek",
        "DigiTech Vocalist Workstation EX harmonizer",
        "Chorale",
        through=.64,
        bass_db=6,
        air_db=-7,
    ),
    "doin-it-right": Sound(
        "Daft Punk · Doin’ It Right",
        "Vocoder chant, attributed to the Sennheiser VSM 201",
        "Articulated Hold",
        bands=20,
        low=60,
        high=6400,
        formant=0.7,
        attack=1.2,
        release=9,
        consonants=0.42,
        brightness=0.94,
        unison=0.5,
        through=0.25,
        bass_db=-6,
        air_db=-5,
    ),
    "fragments-of-time": Sound(
        "Daft Punk · Fragments of Time",
        "Wordless talk-box synth solo after Todd Edwards’s chorus",
        "Talk box",
        bands=22,
        low=280,
        high=5200,
        formant=1,
        attack=4,
        release=48,
        consonants=0,
        through=0,
        bass_db=-10,
        air_db=-3,
    ),
    "o-superman": Sound(
        "Laurie Anderson · O Superman",
        "Roland VP-330 chord voice. Sing the lead here and use a second mic for the ha loop.",
        "TAL",
        release=25,
        bass_db=1,
        air_db=1,
        consonants=.4,
        saw=.86,
        pulse=.12,
        chorus=.22,
        vocal_ensemble=True,
    ),
    "o-superman-ha": Sound(
        "Laurie Anderson · O Superman (ha pulse)",
        "Eventide-style loop of one breathy ha. Voice it once on a separate mic.",
        "Syllable loop",
    ),
    "voice-of-energy": Sound(
        "Kraftwerk · The Voice of Energy",
        "Fixed-pitch vocoded speech. Exact unit unconfirmed.",
        "Fixed",
        22,
        65,
        8200,
        0,
        1.8,
        17,
        0.40,
        0.98,
        0,
        0,
        bass_db=-1,
        air_db=2,
    ),
    "vp330-strings": Sound(
        "Roland VP-330 strings",
        "String ensemble and vocoder",
        "TAL",
        release=155,
        air_db=6,
        bass_db=1,
        consonants=0.70,
        saw=0.95,
        pulse=0.48,
        chorus=1,
    ),
    "vc10": Sound("Korg VC-10", "Keyboard vocoder", "Hold", 20, 140, 7000, 1, 8, 68, 0.42, 0.64, 0, 0.1),
    "ems2000": Sound(
        "EMS Vocoder 2000", "16-band filter bank", "Clear", 16, 100, 8000, 0, 4, 44, 0.74, 0.9, 0, 0.18
    ),
    "vsm201": Sound(
        "Sennheiser VSM 201",
        "20-channel studio vocoder",
        "Clear",
        20,
        100,
        8000,
        0,
        3,
        35,
        0.83,
        0.84,
        0,
        0.36,
    ),
    "juno-poly": Sound(
        "Juno-style polysynth",
        "Saw and pulse with chorus",
        "TAL",
        release=95,
        through=0.66,
        consonants=0.16,
        saw=0.68,
        pulse=0.35,
        chorus=0.64,
        air_db=-3,
    ),
    "microkorg": Sound(
        "microKORG", "Eight-band keyboard vocoder", "Hold", 8, 130, 6500, 2, 6, 66, 0.51, 0.97, 0.21, 0.14
    ),
}
DEFAULT = "desk-clear"
# These desk voice IDs are saved in sessions and mapped by MIDI. Keep them stable.
LIVE_VOICES = {
    -100: "desk-clear", -101: "love-lockdown", -102: "hide-and-seek",
    -103: "doin-it-right", -104: "fragments-of-time", -105: "o-superman",
    -106: "o-superman-ha", -107: "voice-of-energy", -108: "vp330-strings",
    -109: "vc10", -110: "ems2000", -111: "vsm201", -112: "juno-poly", -113: "microkorg",
}
VOICE_IDS = {key: voice for voice, key in LIVE_VOICES.items()}


def effective_sound(draft, part):
    if draft.get("globalVoiceOn"):
        return draft.get("globalVoice", DEFAULT)
    return part.get("voicePreset") or draft.get("micVoices", {}).get(str(part["mic"]), DEFAULT)


def validate_sounds(draft):
    def check(value):
        if not isinstance(value, str) or value not in SOUNDS:
            raise ValueError("Unknown voice preset")

    if type(draft.get("globalVoiceOn", False)) is not bool:
        raise ValueError("Invalid global voice switch")
    check(draft.get("globalVoice", DEFAULT))
    mics = draft.get("micVoices", {})
    if not isinstance(mics, dict) or set(mics) - {"1", "2", "3", "4"}:
        raise ValueError("Invalid mic voice selection")
    for value in mics.values():
        check(value)
    for part in draft["parts"]:
        if "voicePreset" in part:
            check(part["voicePreset"])


# Production notes are separate from the parameters used to approximate those recordings.
SOURCES = {
    "love-lockdown": "https://pitchfork.com/news/30194-kanye-rerecords-love-lockdown-defends-auto-tune/",
    "hide-and-seek": "https://www.musicradar.com/artists/imogen-heap-hide-and-seek",
    "doin-it-right": "https://bjango.com/articles/daftpunkvocaleffects/",
    "fragments-of-time": "https://bjango.com/articles/daftpunkvocaleffects/#memory-tapes",
    "o-superman": "https://www.theguardian.com/culture/2016/apr/19/how-we-made-laurie-anderson-o-superman",
    "voice-of-energy": "https://www.youtube.com/watch?v=Hnl8oQacj8Y",
}
SOURCES["o-superman-ha"] = SOURCES["o-superman"]
