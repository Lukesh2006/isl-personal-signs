# Languages and grammar

The site works in **English, Tamil, Hindi, Telugu and Malayalam**. Pick the language with the 🌐
menu in the header (it is remembered on that device). The language changes:

| Where | What happens |
| --- | --- |
| Recognize / Live | Each recognized sign is shown as the word in your language (English underneath), and 🔊 Speak says it in that language. Below the result, **"Did you mean…"** lists sentences the sign could be part of ("good" → *I am good*, *It is good*, *I am very good*). Tap one to hear it and watch the avatar sign it. The recognized sign itself is never changed by a suggestion. |
| Show a sign | Type a sentence in any of the five languages (any script, or Indian words typed in Latin letters such as *vanakkam nandri*, *mujhe bus chahiye*), or tap 🎤 and say it. Only the words the team has taught are signed; everything else is greyed out in the captions. |
| Teach a sign | A **word type** (noun, verb, adjective …) can be chosen for signs the dictionary does not know, so the suggestions can build sentences with them. Dictionary words are typed automatically. |

The pages, buttons and messages stay in English; the *words* are what change.

## How it works

- **Dictionary.** `cloud/lexicon/words.py` holds every reference sign (about 280 words) in the five
  languages with a word type, the pronoun tables, 14 common verbs with their present-tense forms,
  and the filler words each language leaves out when signing (*is, the, இது, है, ఇది, ആണ് …*).
  Extra spellings cover romanised typing (*nandri*, *namaste*, *amma*, *ja raha hoon*).
  After editing it run `python cloud/lexicon/build.py`; that writes `cloud/api/_lexicon.py`
  (used by the server) and `cloud/public/lexicon.json` (used by the page). A test fails when they
  are out of date.
- **Sentence → signs** (`_grammar.parse`): words are matched on letters only, longest match first
  (*thank you*, *காலை வணக்கம்*), with plurals, synonyms and glued case endings stripped
  (*பள்ளிக்கு* → school, *అమ్మని* → mother, *സ്കൂളിൽ* → school). Conjugated verbs are known
  (*போகிறேன்*, *जा रहा हूँ*, *చూస్తున్నాను*). The signs are then put in ISL order: time words
  first, verbs last, the rest as typed. Words nobody taught are skipped quietly (greyed). A sign
  name a teammate taught always wins over the dictionary (your *thankyou* stays *thankyou*).
- **Signs → sentences** (`_grammar.suggest`): rule patterns keyed on word types. Pronoun +
  adjective (*I am good*), noun + adjective (*The bus is good* / *This is a good bus*), pronoun +
  noun (*This is my bus*), place (*I am going to school* / *I am at school*), verb (*I am going*,
  *Are you going?*), noun + verb (*I am eating fish*), greetings and time words as prefixes
  (*Hello, I am good*; *On Thursday, I am going to school*), "want/like" with dative subjects
  (*எனக்கு பஸ் வேண்டும்*, *मुझे बस चाहिए*). Verbs agree with the subject (Tamil endings, Hindi
  progressive, Telugu endings), places take case endings (*பள்ளிக்கு / பள்ளியில்*,
  *పాఠశాలకి / పాఠశాలలో*, *സ്കൂളിലേക്ക് / സ്കൂളിൽ*), Hindi adjectives agree in gender with the
  nouns in the dictionary (*बस अच्छी है*), and feelings use the natural dative forms
  (*எனக்கு குளிர்கிறது*, *मुझे ठंड लग रही है*, *എനിക്ക് സുഖമാണ്*). A run of signs without a verb
  is read as one noun phrase — owner, adjectives, noun(s), colour — and becomes one sentence:
  *father beautiful bedroom brown* → *My father's beautiful bedroom is brown* / *என் அப்பாவின்
  அழகான படுக்கையறை பழுப்பு நிறமாக இருக்கிறது* / *मेरे पिता का सुंदर शयनकक्ष भूरा है*; *father bedroom*
  → *This is my father's bedroom* / *Where is my father's bedroom?*. In Show mode the same
  sentence appears under the words as **"As a sentence"** while you type.
- **Voice.** Input uses the browser's speech recognition (`webkitSpeechRecognition`) with
  `ta-IN`, `hi-IN`, `te-IN`, `ml-IN` or `en-IN`; output uses the browser's `speechSynthesis`
  voices.
- **API.** `POST /api/show {text, lang}` or `{labels, lang}`; `POST /api/phrase {labels, lang}`
  returns the words in that language and the suggestions; `POST /api/examples` accepts `pos`;
  `GET /api/vocabulary` lists each sign's `type`.

## Limitations (kept up to date)

1. **Present tense only.** Sentences are built in the present (progressive in English and
   Hindi). No past or future, no negatives, no plurals, no commands.
2. **Gender-neutral by default.** Hindi uses masculine forms for *I/you* (*मैं जा रहा हूँ*);
   feminine agreement is applied only through the nouns the dictionary marks feminine. Telugu and
   Malayalam third-person forms are the respectful/neutral ones.
3. **Dictionary words only.** Translations exist for the reference signs (about 280), 40 verbs and the
   pronouns. A sign taught outside the dictionary appears in the sentence by its English name
   (*நான் run.*) unless it is added to `words.py`. Users do not need to add words to teach or
   recognize signs; the dictionary only affects display, translation and suggestions.
4. **Not a translator.** Typed sentences are matched word by word; idioms, long compound words
   and words with unlisted spellings are not understood. Case endings are stripped by rule, so a
   few irregular forms (for example a doubled consonant, *வீட்டுக்கு*) may not match; typing the
   base word always works.
5. **Some verbs have no reference sign.** INCLUDE has almost no verbs; ISL-Connect added 32 (eat,
   drink, go, give, help, work, sit, walk, cook, wait, open, close ...), but buy, come, like, play,
   see, sleep, study and want still have to be taught by the team; until then a sentence with one of
   them signs the verb only once a teammate has taught it (the suggestion text is still produced).
6. **Pattern coverage.** The rules cover one to three content words at a time (plus greetings and
   time words); longer runs are split into chunks and joined. Unusual combinations fall back to
   the plain words.
7. **Language quality.** English, Tamil and Hindi sentences were written with care. **Telugu and
   Malayalam** were written from rules and need a native speaker's review; corrections go into
   `words.py` and `cloud/api/_grammar.py` (the `_TE_*` / `_ML_*` tables).
8. **Voice depends on the browser and device.** Speech recognition works in Chrome and Edge and
   needs the internet. Speech output needs an installed voice: Windows and Android usually have
   Hindi and Tamil; Telugu and Malayalam voices are often missing, in which case the English
   sentence is spoken and a note is shown. Speech recognition for the Indian languages is less
   accurate than English, so check the words it heard before pressing Show.
9. **Interface language.** Labels, hints and error messages remain in English.
10. **Spoken sentence ≠ ISL grammar.** The suggestions are natural sentences in the chosen
    language for hearing people; the avatar signs their content words in ISL order, not the
    sentence word for word.
11. **One reading per phrase.** A run of nouns and adjectives is read as *owner → adjectives →
    noun(s) → colour/adjective*; other readings (*brown father*, two unrelated things) are not
    offered, and runs longer than seven signs or containing a verb fall back to the simpler
    patterns. Noun chains (*bedroom colour*) are joined with *का/की* in Hindi only.
12. **AI readings are guesses.** When the rules cannot cover a run (two verbs, more than seven
    signs, five unrelated nouns) and `GEMINI_API_KEY` is set, `cloud/api/_ai.py` asks Gemini for
    at most two readings with a strict prompt (use exactly these words, present tense, add
    nothing). They come first, marked ✨, and the rule sentences follow; they can still read the
    signs differently from what was meant. Answers are cached per run; a missing key, a slow or
    failing service or an exhausted quota simply leaves the rule sentences.

## Adding or correcting words

Edit `cloud/lexicon/words.py`:

```python
"water": ("noun", "water", "தண்ணீர்", "पानी", "నీరు", "വെള്ളം", ["thanni", "paani", "neeru", "vellam"]),
```

Then `python cloud/lexicon/build.py` and run the tests. Types: greeting, pronoun, noun,
adjective, colour, time, place, verb (verbs live in `VERBS` with their present stems).
