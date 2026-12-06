"""Recording-local text analysis for lyric matching and editable section tags."""
from collections import Counter, defaultdict
from functools import lru_cache
import math
import re
import unicodedata

WORD = re.compile(r"[^\W_]+(?:'[^\W_]+)*", re.UNICODE)
CLAUSE = re.compile(r"[,;:.!?\n]+|\b(?:but|although|yet|however)\b")
STOP = frozenset("""a an the my your their his her our i me we us you he she it they them to of at in and or
    as is am are was be been this that these those oh yeah la doo ah who how what when
    got get do did does then just so i'm you're it's i'll i've don't won't not no can""".split())
NEGATE = {"no", "not", "never", "without", "hardly", "nothing", "cannot"}
BOOST = {"very": 1.5, "really": 1.4, "so": 1.3, "deeply": 1.5, "totally": 1.5,
         "slightly": 0.5, "barely": 0.5, "somewhat": 0.7, "almost": 0.7}
# Each evidence word belongs to a bipolar dimension. Inversion of a negated
# cue is weaker than a direct cue, e.g. "not sad" is weak evidence of joy.
POLES = {
    "closeness": (("affectionate", "together stay stays hug hugs kiss adore love embrace cherish beloved darling tender close"),
                  ("distant", "alone lonely gone goodbye leave leaves left apart distant abandoned estranged leaving")),
    "joy": (("joyful", "happy joy cheerful glad smile smiles laugh laughing delight celebrate pleasure ecstatic elated bliss giddy"),
            ("sad", "sad unhappy sorrow cry crying tears misery hurt hurts pain grief miserable grieving mourn mournful heartbroken")),
    "hope": (("hopeful", "hope hopeful dream dreams dawn believe faith tomorrow optimism possibility wish"),
             ("despairing", "despair hopeless doubt surrender defeated futile doomed desolate disillusioned")),
    "calm": (("calm", "calm quiet safe peace peaceful restful gentle relief tranquil serene soothe"),
             ("tense", "afraid fear dread panic frantic rage angry chaos scream terrified anxious alarm furious startled")),
    "confidence": (("confident", "strong confident brave bold fearless courage powerful fearless triumph conquer victory"),
                   ("vulnerable", "shaken fragile weak helpless insecure broken ashamed exposed uncertain pleading")),
    "play": (("playful", "silly tease teasing cheeky playful games joking giggle tickle mischief"),
             ("solemn", "solemn serious somber solemnly grave funeral farewell reverent")),
}
MOOD_WORDS = {}
OPPOSITES = {}
DIMENSION = {}
for dimension, ((positive, positive_words), (negative, negative_words)) in POLES.items():
    OPPOSITES.update({positive: negative, negative: positive})
    DIMENSION.update({positive: dimension, negative: dimension})
    for tag, cues in ((positive, positive_words), (negative, negative_words)):
        MOOD_WORDS.update(dict.fromkeys(cues.split(), tag))
VALENCE = dict.fromkeys(("joyful", "hopeful", "affectionate", "calm", "confident"), 1)
VALENCE.update(dict.fromkeys(("sad", "despairing", "tense", "distant"), -1))
TOPICS = {tag: set(words.split()) for tag, words in {
    "contact": "call calling called calls phone telephone ring answer answered letter message text dial",
    "home": "home house room door window family bed hometown",
    "time": "yesterday tomorrow forever clock minute hour memory remember tonight",
    "travel": "road drive train car ride miles run wander plane walk",
    "music": "sing song beat drum dance dancing rhythm",
    "water": "water rain ocean river sea wave flood tears",
    "light": "sun moon light dark stars dawn shadow",
    "love": "love lover heart romance kiss darling sweetheart",
}.items()}


def norm(text):
    return unicodedata.normalize("NFKC", text).casefold().replace("’", "'")


@lru_cache(maxsize=4096)
def tokens(text):
    return tuple(w for w in WORD.findall(norm(text)) if w not in STOP)


def _unit(weights):
    magnitude = math.sqrt(sum(x * x for x in weights.values()))
    return {k: v / magnitude for k, v in weights.items()} if magnitude else {}


def _dot(a, b):
    if len(a) > len(b):
        a, b = b, a
    return sum(value * b.get(key, 0) for key, value in a.items())


def _tags(section, key):
    review = section.get("review", {})
    if key not in review:
        return None
    return sorted({norm(label).strip() for label in review[key] if label.strip()})


@lru_cache(maxsize=4096)
def _mood_cues(text):
    scores, cues = Counter(), defaultdict(set)
    for clause in CLAUSE.split(norm(text)):
        words = WORD.findall(clause)
        for i, word in enumerate(words):
            tag = MOOD_WORDS.get(word)
            if not tag:
                continue
            previous = words[max(0, i - 3):i]
            negated = sum(w in NEGATE or w.endswith("n't") for w in previous) % 2
            strength = BOOST.get(previous[-1], 1) if previous else 1
            if negated:
                tag = OPPOSITES[tag]
                strength *= .6
            scores[tag] += strength
            # Display the local evidence including modifiers or negation.
            phrase = [word]
            if negated:
                phrase = previous + phrase
            elif previous and previous[-1] in BOOST:
                phrase.insert(0, previous[-1])
            cues[tag].add(" ".join(phrase))
    strength = {tag: v - scores[OPPOSITES[tag]] for tag, v in scores.items() if v - scores[OPPOSITES[tag]] >= .5}
    chosen = sorted(strength, key=lambda k: (-strength[k], k))[:3]
    return tuple((key, min(1., strength[key])) for key in chosen), tuple(
        "“" + sorted(cues[key])[0] + "” suggests " + key for key in chosen)


class LyricModel:
    """TF-IDF vectors of nearby words and lyric windows, fitted to one recording.

    Two terms can have related window profiles without sharing their spelling.
    There is no downloaded model or cross-recording training. Reviewed tags
    apply to a whole section, including a placement that uses only its end.
    """

    def __init__(self, sections):
        self.sections = {s["id"]: s for s in sections}
        windows = {}
        for section in sections:
            terms = tokens(section["text"])
            for i in range(0, len(terms), 5):
                if terms[i:i + 10]:
                    windows.setdefault(terms[i:i + 10], None)
        doc_freq = Counter(term for window in windows for term in set(window))
        self.idf = {term: math.log((len(windows) + 1)/(freq + 1)) + 1 for term, freq in doc_freq.items()}
        self.postings = defaultdict(list)
        self.windows = list(windows)
        for i, window in enumerate(self.windows):
            for term, weight in self._weights(window).items():
                self.postings[term].append((i, weight))
        self.vector_cache = {}
        self.profile_cache = {}
        self.score_cache = {}
        # Tags are local examples, never external training text. A reviewed
        # tag can therefore describe a theme specific to this recording.
        self.reviewed_examples = [(sec, self._vector(sec["text"])[1]) for sec in sections
                                  if sec.get("review")]
        self.topic_vectors = {label: self._vector(" ".join(sorted(cues & self.idf.keys())))[1]
                              for label, cues in TOPICS.items() if cues & self.idf.keys()}

    def _weights(self, terms):
        return _unit({term: (1 + math.log(n)) * self.idf.get(term, 1) for term, n in Counter(terms).items()})

    def _vector(self, text):
        if text not in self.vector_cache:
            lexical = self._weights(tokens(text))
            windows = Counter()
            for term, weight in lexical.items():
                for i, doc_weight in self.postings[term]:
                    windows[i] += weight * doc_weight
            self.vector_cache[text] = lexical, _unit(windows)
        return self.vector_cache[text]

    def _profile(self, identifier, text):
        key = identifier, text
        if key in self.profile_cache:
            return self.profile_cache[key]
        section = self.sections.get(identifier, {})
        reviewed_moods, reviewed_themes = _tags(section, "mood"), _tags(section, "themes")
        mood, cues = _mood_cues(text)
        moods = dict(mood) if reviewed_moods is None else dict.fromkeys(reviewed_moods, 1.)
        terms = set(tokens(text))
        themes = set(reviewed_themes) if reviewed_themes is not None else {k for k, v in TOPICS.items() if terms & v}
        evidence = list(cues) if reviewed_moods is None else ["Reviewed mood"]
        if reviewed_themes is not None:
            evidence.append("Reviewed themes")
        elif themes:
            evidence.append("Theme cues: " + ", ".join(sorted(themes)))
        if reviewed_moods is None or reviewed_themes is None:
            context = self._vector(text)[1]
            nearby = sorted(((_dot(context, vec), sec) for sec, vec in self.reviewed_examples
                             if sec["id"] != identifier), key=lambda pair: -pair[0])
            for similarity, other in nearby:
                if similarity < .7:
                    break
                if reviewed_themes is None and not themes and _tags(other, "themes"):
                    themes.update(_tags(other, "themes"))
                    evidence.append("Themes inferred from reviewed " + other["label"])
                if reviewed_moods is None and not moods and similarity >= .85 and _tags(other, "mood"):
                    moods.update(dict.fromkeys(_tags(other, "mood"), .7))
                    evidence.append("Mood inferred from reviewed " + other["label"])
            if reviewed_themes is None and not themes:
                inferred = sorted(((round(_dot(context, vec), 3), label) for label, vec in self.topic_vectors.items()),
                                  reverse=True)
                themes.update(label for similarity, label in inferred[:2] if similarity >= .65)
                if themes:
                    evidence.append("Associated lyric passages suggest " + ", ".join(sorted(themes)))
        self.profile_cache[key] = moods, themes, evidence
        return moods, themes, evidence

    def annotations(self):
        result = {}
        for sec in self.sections.values():
            text = sec["text"]
            moods, themes, why = self._profile(sec["id"], text)
            mood_reviewed = _tags(sec, "mood") is not None
            themes_reviewed = _tags(sec, "themes") is not None
            result[sec["id"]] = dict(mood=list(moods), themes=sorted(themes), moodReviewed=mood_reviewed,
                                     themesReviewed=themes_reviewed, evidence=list(why),
                                     confidence="reviewed" if mood_reviewed else "inferred" if moods else "uncertain",
                                     moodConfidence="reviewed" if mood_reviewed else "inferred" if moods else "uncertain",
                                     themeConfidence="reviewed" if themes_reviewed else "inferred" if themes else "uncertain")
        return result

    def compare(self, a_id, a_text, b_id, b_text, mode):
        key = (a_id, a_text, b_id, b_text, mode)
        if key in self.score_cache:
            return self.score_cache[key]
        result = self._compare(a_id, a_text, b_id, b_text, mode)
        self.score_cache[key] = result
        return result

    def _compare(self, a_id, a_text, b_id, b_text, mode):
        if mode == "words":
            left, right = self._vector(a_text)[0], self._vector(b_text)[0]
            common = sorted(left.keys() & right.keys(), key=lambda k: (-left[k] * right[k], k))[:3]
            return _dot(left, right), ("shared words “" + ", ".join(common) + "”") if common else ""
        a_mood, a_themes, _ = self._profile(a_id, a_text)
        b_mood, b_themes, _ = self._profile(b_id, b_text)
        if mode == "themes":
            common = sorted(a_themes & b_themes)
            if common:
                return .9 + .1 * len(common)/len(a_themes | b_themes), "shared theme: " + ", ".join(common[:2])
            a_review = _tags(self.sections.get(a_id, {}), "themes")
            b_review = _tags(self.sections.get(b_id, {}), "themes")
            if (a_review is not None and b_review is not None) or a_review == [] or b_review == []:
                return 0., ""
            left = " ".join(a_review) if a_review else a_text
            right = " ".join(b_review) if b_review else b_text
            left_weights, left_context = self._vector(left)
            right_weights, right_context = self._vector(right)
            similarity = _dot(left_context, right_context)
            if similarity >= .2:
                support = max(left_context, key=lambda key: left_context[key] * right_context.get(key, 0))
                example = self.windows[support]
                lyric_a = max(example, key=lambda word: left_weights.get(word, 0))
                lyric_b = max(example, key=lambda word: right_weights.get(word, 0))
                return similarity * .85, f"related words in this song’s lyric passages: “{lyric_a}” / “{lyric_b}”"
        if mode == "opposite":
            contrasts = [(min(weight, b_mood[OPPOSITES[tag]]), tag, OPPOSITES[tag]) for tag, weight in a_mood.items()
                         if tag in OPPOSITES and OPPOSITES[tag] in b_mood]
            if contrasts:
                weight, a, b = max(contrasts)
                return weight, f"contrasting {DIMENSION[a]}: {a} / {b}"
            if set(a_mood) & set(b_mood):
                return -.25, ""
            # Less specific than confirmed opposites on the same dimension.
            general = [(min(aw, bw), a, b) for a, aw in a_mood.items() for b, bw in b_mood.items()
                       if VALENCE.get(a, 0) * VALENCE.get(b, 0) == -1]
            if general:
                weight, a, b = max(general)
                return .55 * weight, f"contrasting mood cues: {a} / {b}"
        return 0., ""


def annotate_sections(song):
    return LyricModel(song["sections"]).annotations()
