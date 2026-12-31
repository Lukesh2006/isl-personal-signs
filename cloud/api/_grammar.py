"""Rule-based grammar for five languages: sentences in, sign names out; signs in, sentences out.

Two jobs:

  parse(text, known, lang)        "இது பஸ்" / "this is a bus" / "yeh bus hai" -> the signs to play, in
                                  ISL order (time first, verbs last, fillers and unknown words skipped)
  suggest(labels, lang, pos)      recognized signs ["i", "good"] -> sentences a person could mean,
                                  "I am good" / "நான் நன்றாக இருக்கிறேன்" / "मैं अच्छा हूँ" ...

Everything is table-driven from _lexicon.py (generated from cloud/lexicon/words.py). Present tense
only, no free translation; the limits are listed in docs/languages-and-grammar.md.
"""

from __future__ import annotations

import re
import unicodedata

from _lexicon import FILLERS, LANGUAGES, PRONOUNS, VERBS, WORDS

LANGS = list(LANGUAGES)  # en ta hi te ml
_LANG_INDEX = {code: position for position, code in enumerate(LANGS)}

# Word types a person can pick when teaching a sign the dictionary does not know.
POS = ("noun", "verb", "adjective", "pronoun", "greeting", "place", "time", "question")

PEOPLE = {"teacher", "student", "doctor", "baby", "husband", "uncle", "aunt", "grandfather", "grandmother", "woman", "police",
          "son", "daughter", "mother", "father", "man", "sister", "wife", "queen", "president", "neighbour", "boy",
          "girl", "child", "adult", "friend", "crowd", "reporter"}
FEMININE = {"daughter", "mother", "sister", "wife", "queen", "girl", "she", "aunt", "grandmother", "woman"}
# Hindi nouns that take feminine adjective endings (-ी instead of -ा).
HI_FEMININE = FEMININE | {"bus", "car", "bicycle", "fish", "bird", "cow", "medicine", "pocket", "dress", "key", "ring",
                          "pencil", "death", "location", "pant", "t-shirt",
                          "tea", "bread", "book", "chair", "window", "clock", "shop", "kitchen", "road", "rain", "ball", "picture",
                          "shirt", "hat", "light", "fire", "cat", "police", "pen", "movie"}  # by the Hindi word used in the lexicon
MOTION_VERBS = {"go", "come"}


# Words ------------------------------------------------------------------------------------------

def readable(label: str) -> str:
    return (label or "").replace("_", " ")


def word_type(label: str, taught: str | None = None) -> str:
    """The dictionary's type, else the type chosen when the sign was taught, else noun."""
    if label in WORDS:
        return WORDS[label][0]
    if label in VERBS:
        return "verb"
    if taught in POS:
        return taught
    return "noun"


def display(label: str, lang: str = "en") -> str:
    """The word for a sign in a language; English (the sign's name) when the dictionary lacks it."""
    position = _LANG_INDEX.get(lang, 0)
    if label in WORDS:
        return WORDS[label][1 + position]
    if label in VERBS:
        return VERBS[label].get(lang) or VERBS[label]["en"]
    return readable(label)


def in_dictionary(label: str) -> bool:
    return label in WORDS or label in VERBS


# Parsing sentences -------------------------------------------------------------------------------

_MARKS = {"Mn", "Mc"}


def canon(text: str) -> str:
    """Letters and vowel signs only, lower-cased, so spelling variants compare equal."""
    text = unicodedata.normalize("NFC", (text or "").lower())
    return "".join(ch for ch in text if ch.isalnum() or unicodedata.category(ch) in _MARKS)


_SYNONYMS = {
    "thanks": "thank_you", "thx": "thank_you", "thankyouverymuch": "thank_you", "thankyou": "thank_you",
    "hi": "hello", "hey": "hello", "im": "i", "ive": "i", "ok": "alright", "okay": "alright", "allright": "alright",
    "howru": "how_are_you", "howryou": "how_are_you", "u": "you", "ur": "you", "tshirt": "t-shirt",
}

# Case endings that may be glued to a word in the Indian languages ("பள்ளிக்கு" = to school).
_SUFFIXES = sorted({
    "ுக்கு", "க்கு", "ில்", "யில்", "வில்", "ல்", "ை", "யை", "வை", "ோடு", "ுடன்", "ால்", "கள்", "ாக", "வுக்கு", "த்துக்கு", "த்தில்",
    "ని", "ను", "కి", "కు", "లో", "తో", "లు", "గా", "ానికి", "ంలో",
    "യെ", "നെ", "ക്ക്", "ിലേക്ക്", "ിൽ", "ിന്", "ോട്", "കൾ", "ിനെ", "യിൽ", "യിലേക്ക്", "ത്തിൽ", "ത്തിലേക്ക്",
}, key=len, reverse=True)
_VIRAMA = {"ta": "\u0bcd", "te": "\u0c4d", "ml": "\u0d4d"}
_ML_CHILLU = {"\u0d28": "\u0d7b", "\u0d30": "\u0d7c", "\u0d32": "\u0d7d", "\u0d33": "\u0d7e", "\u0d23": "\u0d7a"}

_index_cache: dict | None = None


def _index() -> dict[str, str]:
    """canon(form) -> dictionary label, for every word form in every language."""
    global _index_cache
    if _index_cache is not None:
        return _index_cache
    index: dict[str, str] = {}
    primary: list[tuple[str, str]] = []
    extras: list[tuple[str, str]] = []
    for label, (_type, *forms, extra) in WORDS.items():
        primary.append((label, label))
        primary.extend((form, label) for form in forms)
        extras.extend((form, label) for form in extra)
    for label, verb in VERBS.items():
        primary.append((label, label))
        primary.extend((verb[code], label) for code in LANGS)
        extras.extend((form, label) for form in verb.get("extra", []))
    for label, entry in PRONOUNS.items():
        for code in LANGS:
            primary.extend((form, label) for form in entry[code])
    for label in VERBS:  # conjugated forms: போகிறேன், जा रहा हूँ, చూస్తున్నాను ...
        if _is_dative(label):
            continue
        for person in _TA_VERB_END:
            primary.append((_verb(label, "ta", person), label))
            primary.append((_verb(label, "te", person), label))
            primary.append((_verb(label, "hi", person), label))
        for ending in ("ता हूँ", "ती हूँ", "ते हो", "ता है", "ती है", "ते हैं", "ता", "ती", "ते"):
            primary.append((VERBS[label]["hi"] + ending, label))
    for form, label in primary + extras:  # a main word always beats another word's extra spelling
        index.setdefault(canon(form), label)
    _index_cache = index
    return index


def _script_of(word: str) -> str | None:
    for ch in word:
        if "\u0b80" <= ch <= "\u0bff":
            return "ta"
        if "\u0c00" <= ch <= "\u0c7f":
            return "te"
        if "\u0d00" <= ch <= "\u0d7f":
            return "ml"
        if "\u0900" <= ch <= "\u097f":
            return "hi"
    return None


def _lookup(candidate: str, index: dict[str, str]) -> str | None:
    if not candidate:
        return None
    for form in (candidate, _SYNONYMS.get(candidate), candidate[:-1] if candidate.endswith("s") else None,
                 candidate[:-2] if candidate.endswith("es") else None):
        if form and form in index:
            return index[form]
    script = _script_of(candidate)
    if script in _VIRAMA:
        for suffix in _SUFFIXES:
            if candidate.endswith(suffix) and len(candidate) > len(suffix) + 1:
                stem = candidate[: -len(suffix)]
                tries = [stem, stem + _VIRAMA[script]]
                if script == "ml" and stem[-1] in _ML_CHILLU:
                    tries.append(stem[:-1] + _ML_CHILLU[stem[-1]])
                for attempt in tries:
                    if attempt in index:
                        return index[attempt]
    return None


_FILLER_CANON = {canon(word) for word in FILLERS}
_TOKEN_SPLIT = re.compile(r"[\s,.!?;:()\[\]\"“”«»/\\\-]+")


def tokenize(text: str) -> list[str]:
    text = (text or "").replace("'", "").replace("’", "")
    return [word for word in _TOKEN_SPLIT.split(text) if word]


def parse(text: str, known: set[str], lang: str = "en") -> list[dict]:
    """Typed or spoken words -> parts in the typed order.

    Each part: word (as typed), label (a sign the team can show, or None), lexicon (the dictionary word it
    matched, even when nobody taught that sign yet), filler (a word ISL leaves out), type.
    Longest match first, so "thank you" and "காலை வணக்கம்" are one sign each.
    """
    index = _index()
    known_by_canon: dict[str, str] = {}
    for label in sorted(known):
        known_by_canon.setdefault(canon(label), label)
    words = tokenize(text[:400])
    parts: list[dict] = []
    position = 0
    while position < len(words):
        match = None
        for length in (4, 3, 2, 1):
            if position + length > len(words):
                continue
            joined = canon("".join(words[position:position + length]))
            if length == 1 and len(words) > 1 and joined in _FILLER_CANON and joined not in known_by_canon:
                break  # "this", "is", "இது", "है" ... are left out of a sentence (a single "it" can still be shown)
            if joined in known_by_canon:
                match = (known_by_canon[joined], known_by_canon[joined], length)
                break
            lexicon = _lookup(joined, index)
            if lexicon:
                label = lexicon if lexicon in known else known_by_canon.get(canon(lexicon))
                match = (label, lexicon, length)
                break
        if match:
            label, lexicon, length = match
            parts.append({"word": " ".join(words[position:position + length]), "label": label, "lexicon": lexicon,
                          "filler": False, "type": word_type(label or lexicon)})
            position += length
        else:
            word = words[position]
            parts.append({"word": word, "label": None, "lexicon": None, "filler": canon(word) in _FILLER_CANON, "type": None})
            position += 1
    return parts


def sign_order(parts: list[dict]) -> list[dict]:
    """ISL order for signing back: time words first, verbs last, everything else as typed."""
    if sum(1 for part in parts if part.get("label")) < 2:
        return list(parts)
    time = [part for part in parts if part.get("label") and part.get("type") == "time"]
    verbs = [part for part in parts if part.get("label") and part.get("type") == "verb"]
    middle = [part for part in parts if part not in time and part not in verbs]
    return time + middle + verbs


# Building sentences ------------------------------------------------------------------------------

_BE = {
    "en": {"1s": "am", "2s": "are", "3m": "is", "3f": "is", "3n": "is", "3h": "is", "2p": "are", "1p": "are", "3p": "are"},
    "ta": {"1s": "இருக்கிறேன்", "2s": "இருக்கிறாய்", "3m": "இருக்கிறான்", "3f": "இருக்கிறாள்", "3n": "இருக்கிறது",
           "3h": "இருக்கிறார்", "2p": "இருக்கிறீர்கள்", "1p": "இருக்கிறோம்", "3p": "இருக்கிறார்கள்"},
    "hi": {"1s": "हूँ", "2s": "हो", "3m": "है", "3f": "है", "3n": "है", "3h": "हैं", "2p": "हैं", "1p": "हैं", "3p": "हैं"},
    "te": {"1s": "ఉన్నాను", "2s": "ఉన్నావు", "3m": "ఉన్నాడు", "3f": "ఉంది", "3n": "ఉంది", "3h": "ఉన్నారు", "2p": "ఉన్నారు",
           "1p": "ఉన్నాము", "3p": "ఉన్నారు"},
    "ml": {"1s": "ആണ്", "2s": "ആണ്", "3m": "ആണ്", "3f": "ആണ്", "3n": "ആണ്", "3h": "ആണ്", "2p": "ആണ്", "1p": "ആണ്", "3p": "ആണ്"},
}
_TA_VERB_END = {"1s": "ேன்", "2s": "ாய்", "3m": "ான்", "3f": "ாள்", "3n": "து", "3h": "ார்", "2p": "ீர்கள்", "1p": "ோம்", "3p": "ார்கள்"}
_HI_PROGRESSIVE = {"1s": "रहा हूँ", "2s": "रहे हो", "3m": "रहा है", "3f": "रही है", "3n": "रहा है", "3h": "रहे हैं", "2p": "रहे हैं",
                   "1p": "रहे हैं", "3p": "रहे हैं"}
_TE_VERB_END = {"1s": "ాను", "2s": "ావు", "3m": "ాడు", "3h": "ారు", "2p": "ారు", "1p": "ాము", "3p": "ారు"}

_WORDS = {  # small function words the patterns need
    "very": {"en": "very", "ta": "மிகவும்", "hi": "बहुत", "te": "చాలా", "ml": "വളരെ"},
    "here": {"en": "here", "ta": "இங்கே", "hi": "यहाँ", "te": "ఇక్కడ", "ml": "ഇവിടെ"},
    "now": {"en": "now", "ta": "இப்போது", "hi": "अभी", "te": "ఇప్పుడు", "ml": "ഇപ്പോൾ"},
    "this": {"en": "this", "ta": "இது", "hi": "यह", "te": "ఇది", "ml": "ഇത്"},
    "this_person": {"en": "this", "ta": "இவர்", "hi": "यह", "te": "ఈయన", "ml": "ഇത്"},
    "where": {"en": "where", "ta": "எங்கே", "hi": "कहाँ", "te": "ఎక్కడ", "ml": "എവിടെ"},
    "what": {"en": "what", "ta": "என்ன", "hi": "क्या", "te": "ఏమి", "ml": "എന്ത്"},
    "which": {"en": "which", "ta": "எந்த", "hi": "कौन सा", "te": "ఏ", "ml": "ഏത്"},
    "why": {"en": "why", "ta": "ஏன்", "hi": "क्यों", "te": "ఎందుకు", "ml": "എന്തുകൊണ്ട്"},
    "please": {"en": "please", "ta": "தயவுசெய்து", "hi": "कृपया", "te": "దయచేసి", "ml": "ദയവായി"},
    "and": {"en": "and", "ta": "மற்றும்", "hi": "और", "te": "మరియు", "ml": "ഒപ്പം"},
}

# Adjective forms used after "I am ..." (predicates). Tamil adjectives need an adverbial form,
# Telugu takes -గా, Malayalam -ആണ്; some feelings are said with a dative subject ("எனக்கு குளிர்கிறது").
_TA_PREDICATE = {"good": "நன்றாக", "bad": "மோசமாக", "happy": "மகிழ்ச்சியாக", "pleased": "மகிழ்ச்சியாக", "beautiful": "அழகாக",
                 "new": "புதிதாக", "old": "பழையதாக", "young": "இளமையாக", "poor": "ஏழையாக", "tight": "இறுக்கமாக",
                 "low": "தாழ்வாக", "shallow": "ஆழமற்றதாக", "alive": "உயிருடன்", "famous": "பிரபலமாக", "long": "நீளமாக",
                 "wide": "அகலமாக", "narrow": "குறுகலாக", "slow": "மெதுவாக", "dry": "உலர்ந்ததாக", "healthy": "ஆரோக்கியமாக",
                 "warm": "வெதுவெதுப்பாக",
                 "sad": "சோகமாக", "big": "பெரியதாக", "small": "சிறியதாக", "hot": "சூடாக", "fast": "வேகமாக", "easy": "எளிதாக",
                 "hard": "கடினமாக", "cheap": "மலிவாக", "expensive": "விலை அதிகமாக", "rich": "பணக்காரராக", "nice": "நன்றாக",
                 "fine": "நன்றாக", "ready": "தயாராக", "tall": "உயரமாக", "short": "குட்டையாக", "fat": "குண்டாக", "thin": "ஒல்லியாக",
                 "heavy": "கனமாக", "dark": "இருட்டாக", "quiet": "அமைதியாக", "wet": "ஈரமாக", "better": "சிறப்பாக",
                 "same": "ஒரே மாதிரியாக", "deaf": "காது கேளாதவராக", "little": "சிறியதாக", "all": "எல்லாமாக"}
_TA_FEELING = {"sick": "உடம்பு சரியில்லை", "cold": "குளிர்கிறது", "thirsty": "தாகமாக இருக்கிறது", "pain": "வலிக்கிறது",
               "fear": "பயமாக இருக்கிறது"}  # "{dative} ..."
_HI_FEELING = {"cold": "ठंड लग रही है", "warm": "गर्मी लग रही है", "thirsty": "प्यास लगी है", "pain": "दर्द हो रहा है",
               "fear": "डर लग रहा है"}
_TE_PREDICATE = {"beautiful": "అందంగా", "long": "పొడవుగా", "wide": "వెడల్పుగా", "narrow": "ఇరుకుగా", "old": "పాతగా",
                 "poor": "పేదగా", "low": "తక్కువగా", "shallow": "లోతు తక్కువగా", "dry": "పొడిగా", "alive": "బ్రతికే",
                 "famous": "ప్రసిద్ధిగా", "bad": "చెడ్డగా", "young": "చిన్నగా",
                 "sad": "బాధగా", "big": "పెద్దగా", "small": "చిన్నగా", "hot": "వేడిగా", "easy": "సులభంగా", "hard": "కష్టంగా",
                 "cheap": "చౌకగా", "expensive": "ఖరీదుగా", "rich": "ధనవంతుడిగా", "nice": "బాగా", "fine": "బాగా",
                 "ready": "సిద్ధంగా", "tall": "పొడవుగా", "short": "పొట్టిగా", "fat": "లావుగా", "heavy": "బరువుగా",
                 "dark": "చీకటిగా", "quiet": "నిశ్శబ్దంగా", "wet": "తడిగా", "better": "మెరుగ్గా", "same": "అదే",
                 "deaf": "బధిరుడిగా"}
_TE_GOOD = {"1s": "బాగున్నాను", "2s": "బాగున్నావు", "3m": "బాగున్నాడు", "3f": "బాగుంది", "3n": "బాగుంది", "3h": "బాగున్నారు", "2p": "బాగున్నారు",
            "1p": "బాగున్నాము", "3p": "బాగున్నారు"}
_TE_FEELING = {"cold": "చలిగా ఉంది", "warm": "వేడిగా ఉంది", "sick": "ఆరోగ్యం బాగాలేదు", "thirsty": "దాహంగా ఉంది",
               "pain": "నొప్పిగా ఉంది", "fear": "భయంగా ఉంది"}
_ML_FEELING = {"good": "സുഖമാണ്", "happy": "സന്തോഷമാണ്", "pleased": "സന്തോഷമാണ്", "sick": "അസുഖമാണ്", "cold": "തണുക്കുന്നു",
               "warm": "ചൂടാണ്", "healthy": "ആരോഗ്യമുണ്ട്", "thirsty": "ദാഹിക്കുന്നു", "pain": "വേദനിക്കുന്നു", "fear": "പേടിയാണ്",
               "sad": "സങ്കടമാണ്"}
_ML_PREDICATE = {"alive": "ജീവനോടെയുണ്ട്"}

# Places: "to X" and "at X" (irregular forms; the rest follow the rules in _place_form).
_PLACE_EN = {"house": ("home", "at home"), "school": ("to school", "at school"), "india": ("to India", "in India"),
             "city": ("to the city", "in the city"), "bedroom": ("to the bedroom", "in the bedroom"),
             "kitchen": ("to the kitchen", "in the kitchen"), "bathroom": ("to the bathroom", "in the bathroom"),
             "garden": ("to the garden", "in the garden"), "library": ("to the library", "in the library"),
             "town": ("to town", "in town"), "road": ("to the road", "on the road")}
_PLACE_TA = {"house": ("வீட்டுக்கு", "வீட்டில்")}
_PLACE_HI = {"house": ("घर", "घर पर")}
_PLACE_TE = {"house": ("ఇంటికి", "ఇంట్లో")}
_PLACE_ML = {"house": ("വീട്ടിലേക്ക്", "വീട്ടിൽ")}
_NO_ARTICLE = {"shoes", "clothing", "medicine", "transportation", "india", "water", "food", "tea", "bread", "salt", "oil",
               "music", "rain", "lunch", "fire", "light", "paper"}

_GREETINGS = {
    "hello": [("Hello!", "வணக்கம்!", "नमस्ते!", "నమస్కారం!", "നമസ്കാരം!"),
              ("Hello, how are you?", "வணக்கம், எப்படி இருக்கிறீர்கள்?", "नमस्ते, आप कैसे हैं?", "నమస్కారం, మీరు ఎలా ఉన్నారు?", "നമസ്കാരം, സുഖമാണോ?")],
    "how_are_you": [("How are you?", "எப்படி இருக்கிறீர்கள்?", "आप कैसे हैं?", "మీరు ఎలా ఉన్నారు?", "സുഖമാണോ?"),
                    ("How are you? I am good.", "எப்படி இருக்கிறீர்கள்? நான் நன்றாக இருக்கிறேன்.", "आप कैसे हैं? मैं अच्छा हूँ।", "మీరు ఎలా ఉన్నారు? నేను బాగున్నాను.", "സുഖമാണോ? എനിക്ക് സുഖമാണ്.")],
    "alright": [("Alright.", "சரி.", "ठीक है।", "సరే.", "ശരി."),
                ("I am alright.", "நான் நன்றாக இருக்கிறேன்.", "मैं ठीक हूँ।", "నేను బాగున్నాను.", "എനിക്ക് കുഴപ്പമില്ല.")],
    "good_morning": [("Good morning!", "காலை வணக்கம்!", "सुप्रभात!", "శుభోదయం!", "സുപ്രഭാതം!"),
                     ("Good morning, how are you?", "காலை வணக்கம், எப்படி இருக்கிறீர்கள்?", "सुप्रभात, आप कैसे हैं?", "శుభోదయం, మీరు ఎలా ఉన్నారు?", "സുപ്രഭാതം, സുഖമാണോ?")],
    "good_afternoon": [("Good afternoon!", "மதிய வணக்கம்!", "शुभ दोपहर!", "శుభ మధ్యాహ్నం!", "ശുഭ ഉച്ച!")],
    "good_evening": [("Good evening!", "மாலை வணக்கம்!", "शुभ संध्या!", "శుభ సాయంత్రం!", "ശുഭ സായാഹ്നം!")],
    "good_night": [("Good night!", "இனிய இரவு!", "शुभ रात्रि!", "శుభ రాత్రి!", "ശുഭ രാത്രി!"),
                   ("Good night, sleep well.", "இனிய இரவு, நன்றாக தூங்குங்கள்.", "शुभ रात्रि, अच्छे से सोना।", "శుభ రాత్రి, బాగా నిద్రపోండి.", "ശുഭ രാത്രി, നന്നായി ഉറങ്ങൂ.")],
    "yes": [("Yes.", "ஆம்.", "हाँ।", "అవును.", "അതെ.")],
    "no": [("No.", "இல்லை.", "नहीं।", "కాదు.", "അല്ല.")],
    "please": [("Please.", "தயவுசெய்து.", "कृपया।", "దయచేసి.", "ദയവായി.")],
    "thank_you": [("Thank you!", "நன்றி!", "धन्यवाद!", "ధన్యవాదాలు!", "നന്ദി!"),
                  ("Thank you very much.", "மிக்க நன்றி.", "बहुत धन्यवाद।", "చాలా ధన్యవాదాలు.", "വളരെ നന്ദി."),
                  ("Thank you for your help.", "உங்கள் உதவிக்கு நன்றி.", "आपकी मदद के लिए धन्यवाद।", "మీ సహాయానికి ధన్యవాదాలు.", "നിങ്ങളുടെ സഹായത്തിന് നന്ദി.")],
}
_TIME_PHRASES = {
    "thursday": [("Today is Thursday.", "இன்று வியாழன்.", "आज गुरुवार है।", "ఈరోజు గురువారం.", "ഇന്ന് വ്യാഴാഴ്ചയാണ്."),
                 ("On Thursday.", "வியாழன் அன்று.", "गुरुवार को।", "గురువారం నాడు.", "വ്യാഴാഴ്ച.")],
    "month": [("One month.", "ஒரு மாதம்.", "एक महीना।", "ఒక నెల.", "ഒരു മാസം."),
              ("Next month.", "அடுத்த மாதம்.", "अगले महीने।", "వచ్చే నెల.", "അടുത്ത മാസം.")],
    "hour": [("One hour.", "ஒரு மணி நேரம்.", "एक घंटा।", "ఒక గంట.", "ഒരു മണിക്കൂർ."),
             ("After one hour.", "ஒரு மணி நேரம் கழித்து.", "एक घंटे बाद।", "ఒక గంట తర్వాత.", "ഒരു മണിക്കൂർ കഴിഞ്ഞ്.")],
    "minute": [("One minute.", "ஒரு நிமிடம்.", "एक मिनट।", "ఒక నిమిషం.", "ഒരു മിനിറ്റ്."),
               ("Wait a minute.", "ஒரு நிமிடம் காத்திருங்கள்.", "एक मिनट रुको।", "ఒక నిమిషం ఆగండి.", "ഒരു മിനിറ്റ് കാത്തിരിക്കൂ.")],
}
_TIME_PREFIX = {
    "thursday": ("On Thursday", "வியாழன் அன்று", "गुरुवार को", "గురువారం", "വ്യാഴാഴ്ച"),
    "month": ("Next month", "அடுத்த மாதம்", "अगले महीने", "వచ్చే నెల", "അടുത്ത മാസം"),
    "hour": ("In one hour", "ஒரு மணி நேரத்தில்", "एक घंटे में", "ఒక గంటలో", "ഒരു മണിക്കൂറിൽ"),
    "minute": ("In one minute", "ஒரு நிமிடத்தில்", "एक मिनट में", "ఒక నిమిషంలో", "ഒരു മിനിറ്റിൽ"),
    "today": ("Today", "இன்று", "आज", "ఈరోజు", "ഇന്ന്"),
    "tomorrow": ("Tomorrow", "நாளை", "कल", "రేపు", "നാളെ"),
    "yesterday": ("Yesterday", "நேற்று", "कल", "నిన్న", "ഇന്നലെ"),
    "tonight": ("Tonight", "இன்று இரவு", "आज रात", "ఈ రాత్రి", "ഇന്ന് രാത്രി"),
    "morning": ("In the morning", "காலையில்", "सुबह", "ఉదయం", "രാവിലെ"),
    "evening": ("In the evening", "மாலையில்", "शाम को", "సాయంత్రం", "വൈകുന്നേരം"),
    "night": ("At night", "இரவில்", "रात को", "రాత్రి", "രാത്രി"),
    "noon": ("At noon", "மதியம்", "दोपहर को", "మధ్యాహ్నం", "ഉച്ചയ്ക്ക്"),
    "monday": ("On Monday", "திங்கள் அன்று", "सोमवार को", "సోమవారం", "തിങ്കളാഴ്ച"),
    "tuesday": ("On Tuesday", "செவ்வாய் அன்று", "मंगलवार को", "మంగళవారం", "ചൊവ്വാഴ്ച"),
    "wednesday": ("On Wednesday", "புதன் அன்று", "बुधवार को", "బుధవారం", "ബുധനാഴ്ച"),
    "saturday": ("On Saturday", "சனி அன்று", "शनिवार को", "శనివారం", "ശനിയാഴ്ച"),
    "sunday": ("On Sunday", "ஞாயிறு அன்று", "रविवार को", "ఆదివారం", "ഞായറാഴ്ച"),
    "birthday": ("On my birthday", "என் பிறந்தநாளில்", "मेरे जन्मदिन पर", "నా పుట్టినరోజున", "എന്റെ ജന്മദിനത്തിൽ"),
    "holiday": ("On the holiday", "விடுமுறையில்", "छुट्टी में", "సెలవు రోజున", "അവധി ദിവസം"),
    "before": ("Before that", "அதற்கு முன்பு", "उससे पहले", "దానికి ముందు", "അതിന് മുമ്പ്"),
    "after": ("After that", "அதற்குப் பிறகு", "उसके बाद", "ఆ తర్వాత", "അതിന് ശേഷം"),
    "next": ("Next", "அடுத்து", "अगली बार", "తర్వాత", "അടുത്തത്"),
    "soon": ("Soon", "விரைவில்", "जल्दी", "త్వరలో", "ഉടൻ"),
}


def _w(key: str, lang: str) -> str:
    return _WORDS[key].get(lang) or _WORDS[key]["en"]


def _pronoun(label: str, lang: str, case: str = "subject") -> str:
    forms = PRONOUNS[label][lang]
    position = {"subject": 0, "object": 1, "possessive": 2, "dative": 3}[case]
    if lang == "en" and case == "dative":
        position = 0  # "I want", not "me want"
    return forms[min(position, len(forms) - 1)]


def _possessive(owner: str, noun: str, lang: str) -> str:
    """'my' agreeing with the noun: Hindi gender (मेरा/मेरी), Telugu family 'మా' (our) for one's own relatives."""
    if owner not in PRONOUNS:
        return ""
    word = _pronoun(owner, lang, "possessive")
    if lang == "hi" and noun in HI_FEMININE and word.endswith("ा"):
        return word[:-1] + "ी"
    if lang == "te" and owner == "i" and noun in PEOPLE:
        return "మా"
    return word


def _person(label: str, kind: str) -> str:
    if kind == "pronoun" and label in PRONOUNS:
        return PRONOUNS[label]["person"]
    if label in PEOPLE:
        return "3h"
    return "3n"


_DOUBLE_FINAL = {"swim", "shop", "stop", "plan", "drop", "chat", "wrap", "grab", "clap", "slip", "trip", "skip", "knit",
                 "quit", "spit", "spin", "grin", "scan", "step", "swap", "trim", "trap", "slam", "travel"}


def _english_ing(verb: str) -> str:
    if verb.endswith("ie"):
        return verb[:-2] + "ying"
    if verb.endswith("e") and not verb.endswith("ee"):
        return verb[:-1] + "ing"
    if (len(verb) <= 3 and re.search(r"[^aeiou][aeiou][^aeiouwxy]$", verb)) or verb in _DOUBLE_FINAL:
        return verb + verb[-1] + "ing"  # sit -> sitting, swim -> swimming; open -> opening, wait -> waiting
    return verb + "ing"


def _english_s(verb: str) -> str:
    if re.search(r"[^aeiou]y$", verb):
        return verb[:-1] + "ies"
    if re.search(r"(o|s|x|z|ch|sh)$", verb):
        return verb + "es"
    return verb + "s"


def _is_dative(verb: str) -> bool:
    return bool(VERBS.get(verb, {}).get("dative"))


def _verb(verb: str, lang: str, person: str) -> str:
    """Present-tense form of a verb for a subject (progressive in English and Hindi)."""
    entry = VERBS.get(verb)
    if entry is None:  # a sign taught outside the dictionary: English only
        base = readable(verb)
        if lang == "en":
            return f"{_BE['en'][person]} {_english_ing(base)}"
        return base
    if entry.get("dative"):
        return entry[lang] if lang != "en" else (entry["en"] if person in ("1s", "2s", "2p", "1p", "3p") else _english_s(entry["en"]))
    if lang == "en":
        return f"{_BE['en'][person]} {_english_ing(entry['en'])}"
    if lang == "ta":
        return entry["ta"] + _TA_VERB_END[person]
    if lang == "hi":
        return f"{entry['hi']} {_HI_PROGRESSIVE[person]}"
    if lang == "te":
        form = entry["te"]
        if person in ("3f", "3n"):
            return form[:-7] + "ుంది" if form.endswith("ున్నాను") else form
        return form[:-3] + _TE_VERB_END[person] if form.endswith("ాను") else form
    return entry["ml"]


def _question(verb_form: str, lang: str) -> str:
    """'you are going' -> 'are you going?' in each language (suffix questions in the Indian ones)."""
    if lang == "ta":
        return (verb_form[:-1] if verb_form.endswith("\u0bcd") else verb_form) + "ா"
    if lang == "te":
        return (verb_form[:-1] + "ా") if verb_form.endswith("ు") else verb_form + "ా"
    if lang == "ml":
        return (verb_form[:-1] + "ോ") if verb_form.endswith("ു") else verb_form + "ോ"
    return verb_form


def _article(label: str, lang: str) -> str:
    word = display(label, "en")
    if lang != "en" or label in _NO_ARTICLE or label in PEOPLE or not in_dictionary(label):
        return display(label, lang)
    return ("an " if word[0].lower() in "aeiou" else "a ") + word


def _hi_adjective(adjective: str, subject_label: str, subject_kind: str) -> str:
    feminine = subject_label in HI_FEMININE or (subject_kind == "pronoun" and subject_label == "she")
    if feminine and adjective.endswith("ा"):
        return adjective[:-1] + "ी"
    if subject_kind == "pronoun" and subject_label in ("you", "you_plural") and adjective.endswith("ा"):
        return adjective[:-1] + "े"
    return adjective


def _ta_adverb(label: str) -> str:
    if label in _TA_PREDICATE:
        return _TA_PREDICATE[label]
    word = display(label, "ta")
    if not in_dictionary(label):
        return word
    if word_type(label) == "colour":  # "பழுப்பு நிறமாக" (brown-coloured), "நீல நிறமாக"
        return (word[:-2] if word.endswith("ம்") else word) + " நிறமாக"
    if word.endswith("ான"):
        return word[:-2] + "ாக"
    if word.endswith("\u0bcd"):
        return word[:-1] + "ாக"
    if word[-1] in "ைிீே":
        return word + "யாக"
    if word[-1] in "ாூு":
        return word + "வாக"
    return word + "தாக"


def _te_adverb(label: str) -> str:
    if label in _TE_PREDICATE:
        return _TE_PREDICATE[label]
    word = display(label, "te")
    if not in_dictionary(label) or word.endswith("గా"):
        return word
    return word + "గా"


def _ml_predicate(label: str) -> str:
    if label in _ML_PREDICATE:
        return _ML_PREDICATE[label]
    word = display(label, "ml")
    if not in_dictionary(label):
        return word + " ആണ്"
    if word.endswith("ം"):
        return word[:-1] + "മാണ്"
    if word.endswith("\u0d4d"):
        return word[:-1] + "ാണ്"
    chillu = {"\u0d7b": "നാണ്", "\u0d7c": "റാണ്", "\u0d7d": "ലാണ്", "\u0d7e": "ളാണ്", "\u0d7a": "ണാണ്"}
    if word[-1] in chillu:
        return word[:-1] + chillu[word[-1]]
    if unicodedata.category(word[-1]) in _MARKS or word_type(label) == "colour":
        return word + "യാണ്"
    return word + "താണ്"


def _predicate(adjective: str, lang: str, subject: str, subject_kind: str, very: bool = False) -> str:
    """'I am good' with the subject already chosen: subject word + the right adjective predicate."""
    person = _person(subject, subject_kind)
    pronoun = subject_kind == "pronoun" and subject in PRONOUNS
    feeling = pronoun and subject != "it"  # "I feel cold" forms are for people, not things
    very_word = (_w("very", lang) + " ") if very else ""
    if lang == "en":
        who = _pronoun(subject, "en") if pronoun else ("my " if subject in PEOPLE else "the ") + display(subject, "en")
        who = who[0].upper() + who[1:]
        return f"{who} {_BE['en'][person]} {very_word}{display(adjective, 'en')}"
    if lang == "ta":
        if adjective in _TA_FEELING and feeling:
            return f"{_pronoun(subject, 'ta', 'dative')} {very_word}{_TA_FEELING[adjective]}"
        who = _pronoun(subject, "ta") if pronoun else (("என் " if subject in PEOPLE else "") + display(subject, "ta"))
        return f"{who} {very_word}{_ta_adverb(adjective)} {_BE['ta'][person]}"
    if lang == "hi":
        if adjective in _HI_FEELING and feeling:
            return f"{_pronoun(subject, 'hi', 'dative')} {very_word}{_HI_FEELING[adjective]}"
        who = _pronoun(subject, "hi") if pronoun else ((_possessive("i", subject, "hi") + " ") if subject in PEOPLE else "") + display(subject, "hi")
        return f"{who} {very_word}{_hi_adjective(display(adjective, 'hi'), subject, subject_kind)} {_BE['hi'][person]}"
    if lang == "te":
        if adjective in _TE_FEELING and feeling:
            return f"{_pronoun(subject, 'te', 'dative')} {very_word}{_TE_FEELING[adjective]}"
        who = _pronoun(subject, "te") if pronoun else (("మా " if subject in PEOPLE else "") + display(subject, "te"))
        if adjective == "good":
            return f"{who} {very_word}{_TE_GOOD[person]}"
        return f"{who} {very_word}{_te_adverb(adjective)} {_BE['te'][person]}"
    if adjective in _ML_FEELING and feeling:
        return f"{_pronoun(subject, 'ml', 'dative')} {very_word}{_ML_FEELING[adjective]}"
    who = _pronoun(subject, "ml") if pronoun else (("എന്റെ " if subject in PEOPLE else "") + display(subject, "ml"))
    return f"{who} {very_word}{_ml_predicate(adjective)}"


def _place_form(label: str, lang: str, case: str) -> str:
    """'to school' / 'at school' in each language ('to' = dative, 'at' = locative)."""
    to = case == "to"
    overrides = {"en": _PLACE_EN, "ta": _PLACE_TA, "hi": _PLACE_HI, "te": _PLACE_TE, "ml": _PLACE_ML}[lang]
    if label in overrides:
        return overrides[label][0 if to else 1]
    word = display(label, lang)
    if lang == "en" or not in_dictionary(label):
        return ("to the " if to else "at the ") + word if lang == "en" else word
    if lang == "hi":
        return word if to else word + " में"
    if lang == "ta":
        if word.endswith("ம்"):
            return word[:-2] + ("த்துக்கு" if to else "த்தில்")
        if word.endswith("\u0bcd"):
            return word[:-1] + ("ுக்கு" if to else "ில்")
        if word[-1] in "ாூ":
            return word + ("வுக்கு" if to else "வில்")
        if word[-1] in "ிீைே":
            return word + ("க்கு" if to else "யில்")
        if word[-1] == "ு":
            return word[:-1] + ("ுக்கு" if to else "ில்")
        return word + ("வுக்கு" if to else "வில்")
    if lang == "te":
        if word.endswith("ం"):
            return word[:-1] + "ానికి" if to else word + "లో"
        if word.endswith("\u0c4d"):
            return word + "\u200c" + ("కి" if to else "లో")
        return word + ("కి" if to else "లో")
    # Malayalam
    if word.endswith("ം"):
        return word[:-1] + ("ത്തിലേക്ക്" if to else "ത്തിൽ")
    if word.endswith("\u0d4d"):
        return word[:-1] + ("ിലേക്ക്" if to else "ിൽ")
    chillu = {"\u0d7b": "ന", "\u0d7c": "റ", "\u0d7d": "ല", "\u0d7e": "ള", "\u0d7a": "ണ"}
    if word[-1] in chillu:
        return word[:-1] + chillu[word[-1]] + ("ിലേക്ക്" if to else "ിൽ")
    return word + ("യിലേക്ക്" if to else "യിൽ")


def _object_form(label: str, lang: str, verb: str | None = None, possessive: str | None = None) -> str:
    """A noun as the object of a verb ('my mother' / 'அம்மாவை'); things stay in the plain form."""
    word = display(label, lang)
    person = label in PEOPLE
    if lang == "en":
        owner = (_possessive(possessive, label, "en") + " ") if possessive and person else ""
        if owner or label in _NO_ARTICLE or verb == "like" or word_type(label) == "colour":
            return owner + word  # "I like fish", "I like blue"
        return _article(label, "en")
    if not in_dictionary(label):
        return word
    owner = (_possessive(possessive, label, lang) + " ") if possessive and person else ""
    if not person:
        return owner + word
    if lang == "hi":
        return owner + (word + " की" if verb == "help" else word)
    if lang == "ta":
        if verb == "help":
            return owner + (word[:-1] + "ுக்கு" if word.endswith("\u0bcd") else word + ("க்கு" if word[-1] in "ிீைே" else "வுக்கு"))
        if word.endswith("\u0bcd"):
            return owner + word[:-1] + "ை"
        return owner + word + ("யை" if word[-1] in "ிீைே" else "வை")
    if lang == "te":
        if verb == "help":
            return owner + word + "కి"
        if word.endswith("ుడు"):
            return owner + word[:-2] + "డిని"
        return owner + word + "ని"
    chillu = {"\u0d7b": "നെ", "\u0d7c": "റെ", "\u0d7d": "ലെ", "\u0d7e": "ളെ", "\u0d7a": "ണെ"}
    if word[-1] in chillu:
        return owner + word[:-1] + chillu[word[-1]]
    if word.endswith("\u0d4d"):
        return owner + word[:-1] + "ിനെ"
    return owner + word + "യെ"


def _subject(label: str | None, lang: str, verb: str | None = None) -> tuple[str, str, str]:
    """(subject word, person key, kind) for a sentence; 'I' when no pronoun was signed."""
    label = label or "i"
    kind = "pronoun" if label in PRONOUNS else word_type(label)
    person = _person(label, kind)
    if kind == "pronoun":
        case = "dative" if verb and _is_dative(verb) else "subject"
        return _pronoun(label, lang, case), person, kind
    owner = (_possessive("i", label, lang) + " ") if label in PEOPLE else ""
    return owner + display(label, lang), person, kind


def _clause(lang: str, subject: str | None, verb: str | None, obj: str | None, place: str | None,
            adjective: str | None, now: bool = False, question: bool = False) -> str:
    """One present-tense sentence from the roles that were signed (SOV in the Indian languages)."""
    if adjective and not verb:
        who = subject or "i"
        kind = "pronoun" if who in PRONOUNS else word_type(who)
        return _predicate(adjective, lang, who, kind)
    who, person, _kind = _subject(subject, lang, verb)
    if not verb:
        if obj:
            return _own_sentence(lang, subject or "i", obj)
        if place:
            return _at_place(lang, subject or "i", place)
        return _here_sentence(lang, subject or "i")
    verb_form = _verb(verb, lang, person)
    dative = _is_dative(verb)
    object_word = _object_form(obj, lang, verb, possessive=(subject or "i") if obj in PEOPLE else None) if obj else ""
    if dative and not obj and not place:
        object_word = _w("this", lang)
    place_word = _place_form(place, lang, "to" if verb in MOTION_VERBS else "at") if place else ""
    now_word = _w("now", lang) if now else ""
    if lang == "en":
        parts = [who, verb_form, object_word, place_word, now_word]
        sentence = " ".join(part for part in parts if part)
        if question and subject == "you":
            words = sentence.split(" ")
            sentence = " ".join([words[1], words[0]] + words[2:])
        return sentence
    if lang == "hi" and question:
        return "क्या " + " ".join(part for part in [who, now_word, object_word, place_word, verb_form] if part)
    parts = [who, now_word, object_word, place_word, _question(verb_form, lang) if question else verb_form]
    return " ".join(part for part in parts if part)


def _own_sentence(lang: str, owner: str, noun: str, explicit: bool = False) -> str:
    """'This is my mother' / 'This is a bus' / 'This is my bus' (when the pronoun was signed too)."""
    person = noun in PEOPLE
    owned = person or explicit
    if lang == "en":
        thing = f"{_possessive(owner, noun, 'en')} {display(noun, 'en')}" if owned else _article(noun, "en")
        return f"This is {thing}"
    possessive = (_possessive(owner, noun, lang) + " ") if owned else ""
    this = _w("this_person" if person else "this", lang)
    if lang == "te" and person and noun in FEMININE:
        this = "ఈమె"
    if lang == "hi":
        return f"{this} {possessive}{display(noun, 'hi')} है"
    if lang == "ml":
        return f"{this} {possessive}{display(noun, 'ml')} ആണ്"
    return f"{this} {possessive}{display(noun, lang)}"


def _want_sentence(lang: str, owner: str, noun: str) -> str:
    who = _pronoun(owner, lang, "dative")
    verb = VERBS["want"]
    if lang == "en":
        return f"{who[0].upper() + who[1:]} {_verb('want', 'en', PRONOUNS[owner]['person'])} {_article(noun, 'en')}"
    return f"{who} {display(noun, lang)} {verb[lang]}"


def _at_place(lang: str, subject: str, place: str, going: bool = False) -> str:
    who, person, _kind = _subject(subject, lang)
    if going:
        return _clause(lang, subject, "go", None, place, None)
    if lang == "en":
        return f"{who[0].upper() + who[1:]} {_BE['en'][person]} {_place_form(place, 'en', 'at')}"
    be = {"ta": _BE["ta"][person], "hi": _BE["hi"][person], "te": _BE["te"][person], "ml": "ഉണ്ട്"}[lang]
    return f"{who} {_place_form(place, lang, 'at')} {be}"


def _here_sentence(lang: str, subject: str) -> str:
    who, person, _kind = _subject(subject, lang)
    if lang == "en":
        return f"{who[0].upper() + who[1:]} {_BE['en'][person]} here"
    be = {"ta": _BE["ta"][person], "hi": _BE["hi"][person], "te": _BE["te"][person], "ml": "ഉണ്ട്"}[lang]
    return f"{who} {_w('here', lang)} {be}"


def _where(lang: str, noun: str, owner: str | None = None) -> str:
    person = noun in PEOPLE
    if lang == "en":
        thing = ("my " + display(noun, "en")) if person else ("the " + display(noun, "en") if noun not in _NO_ARTICLE else display(noun, "en"))
        return f"Where is {thing}?"
    possessive = (_possessive(owner or "i", noun, lang) + " ") if person else ""
    word = possessive + display(noun, lang)
    if lang == "hi":
        return f"{word} कहाँ {'हैं' if person else 'है'}?"
    return f"{word} {_w('where', lang)}?"


def _finish(sentence: str, lang: str, question: bool = False) -> str:
    sentence = re.sub(r"\s+", " ", sentence).strip()
    if lang == "en" and sentence:
        sentence = sentence[0].upper() + sentence[1:]
    if sentence and sentence[-1] not in ".!?।":
        sentence += "?" if question else ("।" if lang == "hi" else ".")
    return sentence


def _after_comma(sentence: str, lang: str) -> str:
    """'I am good.' -> 'i am good.' is wrong in English: lower-case only when the first word is not I."""
    if lang != "en" or not sentence or sentence.startswith("I ") or sentence.startswith("I'"):
        return sentence
    return sentence[0].lower() + sentence[1:]


PERSON_OBJECT_VERBS = {"help", "see", "like", "want", "call", "find", "catch", "touch", "give", "marry", "join", "wait"}
_QUESTION_WORDS = ("what", "where", "which", "why")
_TE_IMPERATIVE = {"go": "వెళ్ళండి", "come": "రండి", "eat": "తినండి", "drink": "తాగండి", "see": "చూడండి", "give": "ఇవ్వండి",
                  "help": "సహాయం చేయండి", "sleep": "నిద్రపోండి", "work": "పని చేయండి", "study": "చదవండి", "play": "ఆడండి",
                  "buy": "కొనండి", "sit": "కూర్చోండి", "walk": "నడవండి", "cook": "వండండి", "wait": "వేచి ఉండండి",
                  "open": "తెరవండి", "close": "మూయండి", "clean": "శుభ్రం చేయండి", "call": "పిలవండి", "dance": "డాన్స్ చేయండి",
                  "swim": "ఈదండి", "catch": "పట్టుకోండి", "find": "కనుగొనండి", "touch": "తాకండి", "travel": "ప్రయాణం చేయండి",
                  "finish": "ముగించండి", "stay": "ఉండండి", "change": "మార్చండి", "exercise": "వ్యాయామం చేయండి", "join": "చేరండి",
                  "marry": "పెళ్లి చేసుకోండి", "bathe": "స్నానం చేయండి", "wash_hands": "చేతులు కడగండి", "wash_face": "ముఖం కడగండి"}
_HI_IRREGULAR_IMPERATIVE = {"कर": "कीजिए", "दे": "दीजिए", "ले": "लीजिए", "पी": "पीजिए", "हो": "होइए"}


def _english_be_front(sentence: str) -> str:
    """'my mother is cooking' -> 'is my mother cooking' (for a question word in front)."""
    words = sentence.split(" ")
    for index, word in enumerate(words):
        if word in ("am", "is", "are") and index > 0:
            moved = [w if w == "I" else w.lower() for w in words[:index]]
            return " ".join([word] + moved + words[index + 1:])
    return sentence


def _question_sentence(lang: str, question: str, pronoun: str | None, verb: str | None, noun: str | None,
                       place: str | None, adjective: str | None) -> str:
    """'where you go' -> 'Where are you going?', 'what time' -> 'What is the time?', 'why sad' -> 'Why are you sad?'."""
    word = _w(question, lang)
    if question == "where" and verb in MOTION_VERBS:
        word = {"te": "ఎక్కడికి", "ml": "എവിടേക്ക്"}.get(lang, word)
    if verb:
        subject = pronoun or "you"
        obj = None if question == "what" else noun
        where = None if question == "where" else place
        if lang == "en":
            clause = _clause("en", subject, verb, obj, where, None)
            return _finish(f"{word} {_english_be_front(clause)}", "en", question=True)
        who, person, _kind = _subject(subject, lang, verb)
        object_word = _object_form(obj, lang, verb, possessive=subject if obj in PEOPLE else None) if obj else ""
        place_word = _place_form(where, lang, "to" if verb in MOTION_VERBS else "at") if where else ""
        parts = [who, word, object_word, place_word, _verb(verb, lang, person)]
        return _finish(" ".join(part for part in parts if part), lang, question=True)
    if adjective:
        subject = pronoun or "you"
        kind = "pronoun" if subject in PRONOUNS else word_type(subject)
        sentence = _predicate(adjective, lang, subject, kind)
        if lang == "en":
            return _finish(f"{word} {_english_be_front(sentence)}", "en", question=True)
        first, _space, rest = sentence.partition(" ")
        return _finish(f"{first} {word} {rest}", lang, question=True)
    thing = noun or place
    if not thing:
        return ""
    if question == "where":
        return _finish(_where(lang, thing), lang, question=True)
    shown = display(thing, lang)
    if question == "what":
        the = ("my " if thing in PEOPLE else "" if thing in _NO_ARTICLE else "the ") + display(thing, "en")
        forms = {"en": f"What is {the}", "ta": f"{shown} என்ன",
                 "hi": f"{shown} क्या है", "te": f"{shown} ఏమిటి", "ml": f"{shown} എന്താണ്"}
        return _finish(forms[lang], lang, question=True)
    if question == "which":
        which = "कौन सी" if (lang == "hi" and thing in HI_FEMININE) else word
        return _finish(f"{which} {shown}", lang, question=True)
    return ""


def _ta_imperative(stem: str) -> str:
    """'போகிற' -> 'போங்கள்', 'படிக்கிற' -> 'படியுங்கள்', 'செய்கிற' -> 'செய்யுங்கள்' (polite imperative)."""
    base = stem[:-3] if stem.endswith("கிற") else stem
    if base.endswith("க்"):
        base = base[:-2]
    if base.endswith("ய்"):
        return base + "யுங்கள்"
    if base.endswith("\u0bcd"):
        return base[:-1] + "ுங்கள்"
    if base[-1] in "ிீைே":
        return base + "யுங்கள்"
    return base + "ங்கள்"


def _hi_imperative(stem: str) -> str:
    """'मदद कर' -> 'मदद कीजिए', 'जा' -> 'जाइए', 'बैठ' -> 'बैठिए' (polite imperative)."""
    head, _space, last = stem.rpartition(" ")
    if last in _HI_IRREGULAR_IMPERATIVE:
        form = _HI_IRREGULAR_IMPERATIVE[last]
    elif last[-1] in "ािीुूेैोौ":
        form = last + "इए"
    else:
        form = last + "िए"
    return f"{head} {form}".strip()


def _ml_imperative(form: str) -> str:
    """'സഹായിക്കുന്നു' -> 'സഹായിക്കൂ'."""
    return form[:-5] + "ൂ" if form.endswith("ുന്നു") else form


def _please_sentence(lang: str, verb: str | None, noun: str | None, place: str | None) -> str:
    """'please help' -> 'Please help me.', 'please water' -> 'Please give me water.', 'please door open' -> 'Please open the door.'."""
    please = _w("please", lang)
    if verb and verb in VERBS and not _is_dative(verb):
        entry = VERBS[verb]
        me = {"en": "me", "ta": "எனக்கு", "hi": "मेरी", "te": "నాకు", "ml": "എന്നെ"}[lang] if verb == "help" else ""
        if lang == "en" and noun and not me:
            object_word = ("the " if noun not in _NO_ARTICLE and noun not in PEOPLE else "my " if noun in PEOPLE else "") + display(noun, "en")
        else:
            object_word = me or (_object_form(noun, lang, verb) if noun else "")
        place_word = _place_form(place, lang, "to" if verb in MOTION_VERBS else "at") if place else ""
        if lang == "en":
            words = [please, entry["en"], object_word, place_word]
        else:
            imperative = {"ta": lambda: _ta_imperative(entry["ta"]), "hi": lambda: _hi_imperative(entry["hi"]),
                          "te": lambda: _TE_IMPERATIVE.get(verb, entry["te"]), "ml": lambda: _ml_imperative(entry["ml"])}[lang]()
            words = [please, object_word, place_word, imperative]
        return _finish(" ".join(word for word in words if word), lang)
    if noun and not verb:
        shown = _object_form(noun, lang, "give")
        forms = {"en": f"Please give me {shown}", "ta": f"தயவுசெய்து {shown} கொடுங்கள்", "hi": f"कृपया {shown} दीजिए",
                 "te": f"దయచేసి {shown} ఇవ్వండి", "ml": f"ദയവായി {shown} തരൂ"}
        return _finish(forms[lang], lang)
    return ""


def _roles(items: list[tuple[str, str]]) -> dict:
    roles = {"pronoun": None, "verb": None, "adjective": None, "place": None, "nouns": [], "extra": []}
    for label, kind in items:
        if kind == "pronoun" and roles["pronoun"] is None:
            roles["pronoun"] = label
        elif kind == "verb" and roles["verb"] is None:
            roles["verb"] = label
        elif kind in ("adjective", "colour") and roles["adjective"] is None:
            roles["adjective"] = label
        elif kind == "place" and roles["place"] is None:
            roles["place"] = label
        elif kind in ("noun", "place"):
            roles["nouns"].append(label)
        else:
            roles["extra"].append(label)
    return roles


def _what_want(lang: str, verb: str) -> str:
    who = _pronoun("you", lang, "dative")
    if lang == "en":
        return f"What do you {VERBS[verb]['en']}"
    if lang == "hi":
        return f"{who} क्या {VERBS[verb]['hi']}"
    return f"{who} {_w('what', lang)} {VERBS[verb][lang]}"


def _possessed_predicate(lang: str, owner: str, noun: str, adjective: str) -> str:
    """'My bus is good' / 'என் பஸ் நன்றாக இருக்கிறது'."""
    person = _person(noun, "noun")
    possessive = _possessive(owner, noun, lang)
    word = display(noun, lang)
    if lang == "en":
        return f"{possessive} {word} {_BE['en'][person]} {display(adjective, 'en')}"
    if lang == "ta":
        return f"{possessive} {word} {_ta_adverb(adjective)} {_BE['ta'][person]}"
    if lang == "hi":
        return f"{possessive} {word} {_hi_adjective(display(adjective, 'hi'), noun, 'noun')} {_BE['hi'][person]}"
    if lang == "te":
        return f"{possessive} {word} {_TE_GOOD[person] if adjective == 'good' else _te_adverb(adjective) + ' ' + _BE['te'][person]}"
    return f"{possessive} {word} {_ml_predicate(adjective)}"


def _attributive(lang: str, adjective: str, noun: str) -> str:
    """'This is a good bus' / 'இது நல்ல பஸ்'."""
    adjective_word = display(adjective, lang)
    noun_word = display(noun, lang)
    if lang == "en":
        article = "an" if adjective_word[0].lower() in "aeiou" else "a"
        return f"This is {article} {adjective_word} {noun_word}"
    if lang == "hi":
        return f"यह {_hi_adjective(adjective_word, noun, 'noun')} {noun_word} है"
    if lang == "ml":
        return f"ഇത് {adjective_word} {noun_word} ആണ്"
    return f"{_w('this', lang)} {adjective_word} {noun_word}"


def _and_list(lang: str, nouns: list[str]) -> str:
    words = [display(noun, lang) for noun in nouns]
    if lang in ("ta", "ml") and all(in_dictionary(noun) for noun in nouns):
        return " ".join(_conjunctive(word, lang) for word in words)  # அப்பாவும் அம்மாவும் / അച്ഛനും അമ്മയും
    return ", ".join(words[:-1]) + f" {_w('and', lang)} " + words[-1]


def _conjunctive(word: str, lang: str) -> str:
    """X-um ('and X') in Tamil and Malayalam."""
    if lang == "ta":
        if word.endswith("\u0bcd"):
            return word[:-1] + "ும்"
        if word[-1] in "ிீைே":
            return word + "யும்"
        return word + "வும்"
    chillu = {"\u0d7b": "നും", "\u0d7c": "റും", "\u0d7d": "ലും", "\u0d7e": "ളും", "\u0d7a": "ണും"}
    if word[-1] in chillu:
        return word[:-1] + chillu[word[-1]]
    if word.endswith("\u0d4d"):
        return word[:-1] + "ും"
    if word.endswith("ം"):
        return word[:-1] + "വും"
    return word + "യും"


def _ta_genitive(word: str) -> str:
    """அப்பா -> அப்பாவின் ('father's')."""
    if word.endswith("\u0bcd"):
        return word[:-1] + "ின்"
    if word[-1] in "ிீைே":
        return word + "யின்"
    return word + "வின்"


def _ml_genitive(word: str) -> str:
    """അച്ഛൻ -> അച്ഛന്റെ, അമ്മ -> അമ്മയുടെ."""
    chillu = {"\u0d7b": "ന്റെ", "\u0d7c": "റിന്റെ", "\u0d7d": "ലിന്റെ", "\u0d7e": "ളിന്റെ", "\u0d7a": "ണിന്റെ"}
    if word[-1] in chillu:
        return word[:-1] + chillu[word[-1]]
    if word.endswith("ം"):
        return word[:-1] + "ത്തിന്റെ"
    if word.endswith("\u0d4d"):
        return word[:-1] + "ിന്റെ"
    return word + "യുടെ"


def _owner_phrase(lang: str, pronoun: str | None, person: str | None, head: str, oblique: bool = False) -> str:
    """'my father's' / 'your' / 'என் அப்பாவின்' / 'मेरे पिता का' — the possessor of a noun phrase."""
    if person is None:
        return _possessive(pronoun or "i", head, lang) if pronoun else ""
    who = pronoun or "i"
    word = display(person, lang)
    if lang == "en":
        return f"{_possessive(who, person, 'en')} {word}'s"
    if lang == "ta":
        return f"{_possessive(who, person, 'ta')} {_ta_genitive(word)}" if in_dictionary(person) else f"{_possessive(who, person, 'ta')} {word}"
    if lang == "hi":
        mine = _possessive(who, person, "hi")
        if mine.endswith("ा"):
            mine = mine[:-1] + ("ी" if person in HI_FEMININE else "े")  # oblique before the postposition: मेरे पिता का
        link = "के" if oblique else ("की" if head in HI_FEMININE else "का")
        return f"{mine} {word} {link}"
    if lang == "te":
        return f"{_possessive(who, person, 'te')} {word}"
    return f"{_possessive(who, person, 'ml')} {_ml_genitive(word)}" if in_dictionary(person) else f"{_possessive(who, person, 'ml')} {word}"


def _attributive_word(lang: str, adjective: str, head: str) -> str:
    word = display(adjective, lang)
    if lang == "hi":
        return _hi_adjective(word, head, "noun")
    if lang == "ml" and in_dictionary(adjective) and word.endswith("ം"):
        return word[:-1] + "മായ"  # സുന്ദരം -> സുന്ദരമായ
    return word


def _heads_phrase(lang: str, heads: list[str]) -> str:
    """'bedroom colour' — a chain of nouns, the earlier ones owning the later ones."""
    words = [display(head, lang) for head in heads]
    if lang == "hi":
        out = words[0]
        for previous, head, word in zip(heads, heads[1:], words[1:]):
            out += (" की " if head in HI_FEMININE else " का ") + word
        return out
    return " ".join(words)


def _phrase_is(lang: str, phrase: str, head: str, adjective: str) -> str:
    """'<phrase> is <adjective>' with the subject already written out."""
    person = _person(head, "noun")
    if lang == "en":
        return f"{phrase} {_BE['en'][person]} {display(adjective, 'en')}"
    if lang == "ta":
        return f"{phrase} {_ta_adverb(adjective)} {_BE['ta'][person]}"
    if lang == "hi":
        return f"{phrase} {_hi_adjective(display(adjective, 'hi'), head, 'noun')} {_BE['hi'][person]}"
    if lang == "te":
        return f"{phrase} {_TE_GOOD[person] if adjective == 'good' else _te_adverb(adjective) + ' ' + _BE['te'][person]}"
    return f"{phrase} {_ml_predicate(adjective)}"


def _phrase_roles(items: list[tuple[str, str]]) -> dict | None:
    """Owner, attributes, head noun(s) and predicate of a run of signs without a verb; None when it is not one."""
    pronoun = person = None
    attributes: list[str] = []
    heads: list[str] = []
    predicate = None
    for index, (label, kind) in enumerate(items):
        later_thing = any(k in ("noun", "place") and l not in PEOPLE for l, k in items[index + 1:])
        if kind == "pronoun":
            if pronoun is None and not heads and (later_thing or any(k == "noun" for _l, k in items[index + 1:])):
                pronoun = label
            else:
                return None
        elif kind in ("noun", "place"):
            if label in PEOPLE and person is None and not heads and later_thing:
                person = label
            elif not predicate:
                heads.append(label)
            else:
                return None
        elif kind in ("adjective", "colour"):
            if not heads:
                attributes.append(label)
            elif predicate is None:
                predicate = label
            else:
                return None
        else:
            return None
    if not heads or len(heads) > 2:  # three or more nouns in a row are a list ("bus, car and boat"), not one phrase
        return None
    owned = pronoun is not None or person is not None
    if not owned and not attributes and not predicate:
        return None  # plain nouns: "This is a bus" / "bus and car" come from the simpler patterns
    if not owned and len(heads) == 1 and not (attributes and predicate):
        return None  # "bus good", "beautiful bedroom": the simpler patterns cover these
    return {"pronoun": pronoun, "person": person, "attributes": attributes, "heads": heads, "predicate": predicate}


def _noun_phrase_sentences(items: list[tuple[str, str]], lang: str) -> list[tuple[str, str]]:
    """'father beautiful bedroom brown' -> 'My father's beautiful bedroom is brown.' (and a second reading)."""
    roles = _phrase_roles(items)
    if roles is None:
        return []
    heads, attributes, predicate = roles["heads"], list(roles["attributes"]), roles["predicate"]
    head = heads[-1]

    def phrase(code: str, adjectives: list[str]) -> str:
        owner = _owner_phrase(code, roles["pronoun"], roles["person"], head, oblique=len(heads) > 1)
        if code == "en" and not owner and heads[0] not in _NO_ARTICLE:
            owner = "the"
        words = [owner] + [_attributive_word(code, adjective, heads[0]) for adjective in adjectives] + [_heads_phrase(code, heads)]
        return " ".join(word for word in words if word)

    def is_sentence(code: str, adjectives: list[str], adjective: str) -> str:
        return _finish(_phrase_is(code, phrase(code, adjectives), head, adjective), code)

    def this_is(code: str, adjectives: list[str]) -> str:
        noun_phrase = phrase(code, adjectives)
        if code == "en":
            sentence = f"This is {noun_phrase}"
        elif code == "hi":
            sentence = f"यह {noun_phrase} है"
        elif code == "ml":
            sentence = f"ഇത് {noun_phrase} ആണ്"
        else:
            sentence = f"{_w('this', code)} {noun_phrase}"
        return _finish(sentence, code)

    out: list[tuple[str, str]] = []
    if predicate:
        out.append((is_sentence("en", attributes, predicate), is_sentence(lang, attributes, predicate)))
        if word_type(predicate) != "colour":
            out.append((this_is("en", attributes + [predicate]), this_is(lang, attributes + [predicate])))
    elif attributes:
        last = attributes[-1]
        out.append((is_sentence("en", attributes[:-1], last), is_sentence(lang, attributes[:-1], last)))
        out.append((this_is("en", attributes), this_is(lang, attributes)))
    else:
        out.append((this_is("en", []), this_is(lang, [])))
        where_en = _finish(f"Where is {phrase('en', [])}", "en", question=True)
        where_lang = where_en if lang == "en" else _finish(f"{phrase(lang, [])} {'कहाँ है' if lang == 'hi' else _w('where', lang)}", lang, question=True)
        out.append((where_en, where_lang))
    return out


def _chunk_sentences(items: list[tuple[str, str]], lang: str) -> list[tuple[str, str]]:
    """Sentences (English, chosen language) for a short run of signs without greetings or time words."""
    roles = _roles(items)
    pronoun, verb, adjective, place = roles["pronoun"], roles["verb"], roles["adjective"], roles["place"]
    nouns = roles["nouns"]
    noun = nouns[0] if nouns else None
    labels = [label for label, _kind in items]

    def both(make) -> tuple[str, str]:
        return make("en"), make(lang)

    out: list[tuple[str, str]] = []
    question = next((label for label, kind in items if kind == "question" and label in _QUESTION_WORDS), None)
    if verb and pronoun is None and noun in PEOPLE and verb not in PERSON_OBJECT_VERBS:
        pronoun, noun = noun, None  # "mother cook": my mother is cooking (not: I am cooking my mother)
    if question:
        asked = both(lambda code: _question_sentence(code, question, pronoun, verb, noun, place, adjective))
        if asked[0]:
            out.append(asked)
    if verb:
        out.append(both(lambda code: _finish(_clause(code, pronoun, verb, noun, place, adjective), code)))
        if not noun and not place and not adjective:
            if _is_dative(verb):
                out.append(both(lambda code: _finish(_what_want(code, verb), code, question=True)))
            elif pronoun in (None, "i"):
                out.append(both(lambda code: _finish(_clause(code, pronoun, verb, None, None, None, now=True), code)))
            else:
                out.append(both(lambda code: _finish(_clause(code, pronoun, verb, None, None, None, question=True), code, question=True)))
        return out
    if adjective:
        subject = pronoun or noun or "i"
        if not pronoun and not noun and word_type(adjective) == "colour":
            out.append(both(lambda code: _finish(_predicate(adjective, code, "it", "pronoun"), code)))
            out.append(both(lambda code: _finish(_clause(code, "i", "like", adjective, None, None), code)))
        elif not pronoun and not noun:
            out.append(both(lambda code: _finish(_predicate(adjective, code, "i", "pronoun"), code)))
            out.append(both(lambda code: _finish(_predicate(adjective, code, "it", "pronoun"), code)))
            out.append(both(lambda code: _finish(_predicate(adjective, code, "i", "pronoun", very=True), code)))
        elif pronoun and noun:
            out.append(both(lambda code: _finish(_possessed_predicate(code, pronoun, noun, adjective), code)))
        else:
            kind = "pronoun" if subject in PRONOUNS else word_type(subject)
            out.append(both(lambda code: _finish(_predicate(adjective, code, subject, kind), code)))
            if noun and noun not in PEOPLE:
                out.append(both(lambda code: _finish(_attributive(code, adjective, noun), code)))
            else:
                out.append(both(lambda code: _finish(_predicate(adjective, code, subject, kind, very=True), code)))
        return out
    if place:
        subject = pronoun or "i"
        out.append(both(lambda code: _finish(_at_place(code, subject, place, going=True), code)))
        out.append(both(lambda code: _finish(_at_place(code, subject, place), code)))
        if not pronoun and not noun:
            out.append(both(lambda code: _finish(_where(code, place), code, question=True)))
        return out
    if noun:
        owner = pronoun or "i"
        if len(nouns) >= 2:
            out.append(both(lambda code: _finish(_and_list(code, nouns), code)))
            return out
        out.append(both(lambda code: _finish(_own_sentence(code, owner, noun, explicit=bool(pronoun)), code)))
        if noun in PEOPLE:
            out.append(both(lambda code: _finish(_here_sentence(code, noun), code)))
            out.append(both(lambda code: _finish(_where(code, noun, owner), code, question=True)))
        else:
            out.append(both(lambda code: _finish(_want_sentence(code, owner, noun), code)))
            out.append(both(lambda code: _finish(_where(code, noun), code, question=True)))
        return out
    if pronoun:
        out.append(both(lambda code: _finish(_here_sentence(code, pronoun), code)))
        out.append(both(lambda code: _finish(_predicate("good", code, pronoun, "pronoun"), code)))
        return out
    if labels:  # question words or unknown types: just the words
        out.append(both(lambda code: _finish(" ".join(display(label, code) for label in labels), code)))
    return out


def _items(labels: list[str], pos: dict[str, str] | None) -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []
    for label in labels:
        if label and (not items or items[-1][0] != label):  # the same sign twice in a row counts once
            items.append((label, word_type(label, (pos or {}).get(label))))
    return items


def covered(labels: list[str], pos: dict[str, str] | None = None) -> bool:
    """True when the rules build one sentence for the whole run; False when suggest() would join chunks of three."""
    rest = [(label, kind) for label, kind in _items(labels, pos) if kind not in ("greeting", "time")]
    if not rest:
        return True
    verbs = [label for label, kind in rest if kind == "verb"]
    if len(verbs) > 1 or len(rest) > 7:
        return False
    if not verbs and _phrase_roles(rest) is not None:
        return True
    return len(rest) <= 3


def suggest(labels: list[str], lang: str = "en", pos: dict[str, str] | None = None, limit: int = 4) -> list[dict]:
    """Sentences a person may mean by these signs, most likely first.

    Each: {"text": sentence in the chosen language, "en": the English sentence, "labels": the signs}.
    Only a suggestion: the recognized signs themselves are never changed.
    """
    lang = lang if lang in LANGUAGES else "en"
    items = _items(labels, pos)
    if not items:
        return []
    greetings = [label for label, kind in items if kind == "greeting"]
    times = [label for label, kind in items if kind == "time"]
    rest = [(label, kind) for label, kind in items if kind not in ("greeting", "time")]

    sentences: list[tuple[str, str]] = []
    if "please" in greetings and rest and len(rest) <= 3:
        roles = _roles(rest)
        if roles["pronoun"] is None and (roles["verb"] or roles["nouns"]):
            request = (_please_sentence("en", roles["verb"], roles["nouns"][0] if roles["nouns"] else None, roles["place"]),
                       _please_sentence(lang, roles["verb"], roles["nouns"][0] if roles["nouns"] else None, roles["place"]))
            if request[0]:
                sentences.append(request)
                greetings = [label for label in greetings if label != "please"]
    if rest and len(rest) <= 7 and not any(kind == "verb" for _label, kind in rest) and not sentences:
        sentences.extend(_noun_phrase_sentences(rest, lang))
    if rest and not sentences:
        chunks = [rest[index:index + 3] for index in range(0, len(rest), 3)]
        firsts = [_chunk_sentences(chunk, lang) for chunk in chunks]
        if len(chunks) == 1:
            sentences.extend(firsts[0])
        else:
            joined_en = " ".join(options[0][0] for options in firsts if options)
            joined_lang = " ".join(options[0][1] for options in firsts if options)
            sentences.append((joined_en, joined_lang))
    for label in reversed(times):
        prefix = _TIME_PREFIX.get(label)
        if sentences and prefix:
            sentences = [(f"{prefix[0]}, {_after_comma(en, 'en')}", f"{prefix[_LANG_INDEX[lang]]}, {_after_comma(other, lang)}")
                         for en, other in sentences]
        elif not sentences:
            sentences.extend((phrase[0], phrase[_LANG_INDEX[lang]]) for phrase in _TIME_PHRASES.get(label, [(display(label, "en"), display(label, lang))]))
    for label in reversed(greetings):
        phrases = _GREETINGS.get(label) or [(display(label, "en") + "!",) * 5]
        hello_en, hello_lang = phrases[0][0].rstrip("!.?"), phrases[0][_LANG_INDEX[lang]].rstrip("!.?।")
        if sentences:
            sentences = [(f"{hello_en}, {_after_comma(en, 'en')}", f"{hello_lang}, {_after_comma(other, lang)}")
                         for en, other in sentences]
        else:
            sentences.extend((phrase[0], phrase[_LANG_INDEX[lang]]) for phrase in phrases)
    seen: set[str] = set()
    out: list[dict] = []
    for en, other in sentences:
        if other in seen:
            continue
        seen.add(other)
        out.append({"text": other, "en": en, "labels": [label for label, _kind in items]})
        if len(out) >= limit:
            break
    return out
