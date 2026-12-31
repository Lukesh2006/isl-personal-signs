# Personal ISL Signs

**A website where a team teaches a sign-language recognizer their own signs, then uses it in
both directions: sign → text/speech, and text/speech → a 3D avatar that signs back.**

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB)
![MediaPipe](https://img.shields.io/badge/MediaPipe-pose%20%7C%20hands%20%7C%20face-0F9D58)
![Method](https://img.shields.io/badge/Matching-Dynamic%20Time%20Warping-6A5ACD)
![Hosting](https://img.shields.io/badge/Hosting-Vercel%20%2B%20Supabase%20(free)-black)
![License](https://img.shields.io/badge/License-MIT-blue)

> **Live site:** https://signs.signbridgeco.xyz — part of the SignBridge project (https://signbridgeco.xyz).

This README is written so that a new teammate, a reviewer or a future developer can
understand the whole project from one page. Sections 1–4 are for everyone; sections 8–9 are
for people who will change the code.

---

## Contents

1. [What it does, in one minute](#1-what-it-does-in-one-minute)
2. [Why it exists](#2-why-it-exists)
3. [All features](#3-all-features)
4. [Advantages over other sign-language recognizers](#4-advantages-over-other-sign-language-recognizers)
5. [Using the site](#5-using-the-site)
6. [How it works](#6-how-it-works)
7. [Architecture and data](#7-architecture-and-data)
8. [Accuracy so far](#8-accuracy-so-far)
9. [For developers](#9-for-developers)
10. [The original laptop engine](#10-the-original-laptop-engine)
11. [Limitations and known gaps](#11-limitations-and-known-gaps)
12. [Roadmap](#12-roadmap)
13. [Privacy, credits and license](#13-privacy-credits-and-license)

---

## 1. What it does, in one minute

Most sign-language recognizers are trained once on other people's videos, so they struggle
with *your* signing: regional Indian Sign Language (ISL) variants, a different hand size or
speed, or a gesture your group invented. Here the users teach the system themselves.

| Mode | What happens |
| --- | --- |
| ✋ **Teach a sign** | Type a sign name, record the sign 3 times (2.5 s each). Every clip is quality-checked before it is kept. |
| 🔍 **Recognize** | Make a sign once; the site answers **match**, **"Was this X?"** or **not recognized** — never a blind guess. Your Yes/No answers become new training clips. |
| 🎥 **Live** | Sign one sign after another; each sign is cut out automatically when you pause and recognized on the fly, with optional speech. |
| 🗣️ **Show a sign** | Type or **speak** a sentence; a 3D avatar signs the words the team has taught, in ISL order. |
| 🌐 **Five languages** | English, Tamil, Hindi, Telugu, Malayalam for the words, voice input and speech. A recognized sign comes with sentence suggestions in your language (*good* → "I am good" / "நான் நன்றாக இருக்கிறேன்"). |

Every teammate has their own account. **Nobody sees anyone else's clips or sign list, but
recognition uses everyone's examples**, so the team's vocabulary grows together. Nothing is
installed: it runs in the browser (Chrome/Edge, laptop or phone), with a small cloud
function and a free database behind it.

## 2. Why it exists

The project started as a college mini project (SignBridge) on ISL recognition. The usual
approach — collect a dataset, train a neural network, ship a fixed vocabulary — does not work
for personal or regional signs and needs a GPU to retrain. This project takes the opposite
route:

1. **You teach it** with a handful of clips; no training run, no GPU. A new sign is usable
   the moment three clips are saved.
2. **It checks every clip** (hands visible? enough movement? consistent with the other clips
   of that sign?) so bad recordings never pollute the vocabulary.
3. **It answers honestly** with three bands instead of always picking something, and it
   learns from the user's corrections.
4. **It signs back**, so hearing people can type or speak and a Deaf teammate sees ISL.

It was first a FastAPI server on a laptop (section 10); it now runs free in the cloud for the
whole team.

## 3. All features

Everything below is live today at https://signs.signbridgeco.xyz.

### Accounts and team

- One account per person (e-mail + password, no confirmation mail), password reset by link,
  1-hour login tokens refreshed automatically; you stay signed in on the device.
- **Private by account, shared by team:** your sign list and clips are visible only to you;
  recognition for everyone runs against every account's examples, pooled by sign name.
- Header counters: your signs, your clips, team signs (with 3+ clips), teammates.
- A built-in **reference vocabulary** of about 280 standard ISL signs: 108 from the INCLUDE
  dataset (about 770 examples) and 172 everyday words from ISL-Connect (3 takes each by
  different Deaf signers: verbs, question words, yes/no/please, time, people, food, adjectives,
  colours, places, things), so a new team can recognize and show standard signs on day one.

### Teaching a sign

- 3-2-1 countdown, 2.5-second recording, 16 evenly spaced frames analysed in the browser.
- **Reliability gate** on every clip: hands tracked in enough frames, body tracked, real
  movement, consistency with the other clips of that sign and distance from other signs.
  Rejected clips show the reason; doubtful ones can be **saved anyway** (the confirmation
  is stored with the clip) or **discarded**.
- Sign type: *my way of an ISL sign* or *my own custom gesture* — fixed after the first clip,
  so a custom gesture is never shown as standard ISL.
- **Word type** (noun, verb, adjective, pronoun, greeting, place, time, question) for words
  the dictionary does not know; dictionary words are typed automatically.
- Team sign names are suggested while typing so clips pool under one name; quick-pick chips
  of your own signs; a progress bar (*2 of 3 clips* → *ready ✨*).
- **Your signs** list with each clip's date and gate result, and **Undo** per clip (deletes
  the video too).
- Camera helpers: outline guide, front/back camera switch, a warning when the picture is
  black or very dark, automatic head-crop retry when the face is small in full-body framing.

### Recognizing

- **Recognize once:** verdict (✅ / 🤔 / ❌), the word in your language, a confidence bar,
  the ranking of nearest signs with their distances, **"It was this"** buttons on the
  runners-up, and **Yes / No / Which sign was it?** — every answer is saved as a new example.
- **"Did you mean…"** sentence suggestions under the result, in your language; tap one to
  hear it and watch the avatar sign it (the recognition itself is never changed).
- **Live mode:** continuous signing with automatic segmentation (sign starts after 140 ms
  of movement, ends after a 300 ms pause, 0.45–3.2 s long); each segment is recognized while
  you keep signing. Word chips: green = recognized, amber **X?** with ✓ (teach it) / ✕
  (choose among the runners-up), red **?** = not recognized. **🔊 Speak** each word,
  **🎬 Show** the sign in a picture-in-picture avatar, **Clear**, live frame-rate badge, and
  suggestions for the last few words.
- Camera-independent matching: shoulder-centred, shoulder-width-scaled, aspect-ratio-
  corrected features; rest frames trimmed; a sign is scored by its two nearest examples from
  any teammate; accept / "was this X?" / reject bands with a lead rule over the runner-up.

### Showing a sign (text or speech → ISL)

- Type words or a whole sentence; only the words the team has taught are signed, in **ISL
  order** (time words first, verbs last); *is, the, இது, है …* and untaught words are greyed
  in the captions, never guessed.
- **🎤 voice input** in the chosen language (browser speech recognition).
- **3D avatar** with face, articulated arms and tapered fingers, driven by **recorded
  movements of real signers** for all 110 reference signs; signs without a motion play as the teammate's
  own clip (your own clip preferred, otherwise the most typical take). The signs of a sentence
  play as **one continuous signing**: every motion is fetched first, the idle lead-in and
  lead-out of each take are cut, and the hands blend straight from one sign into the next.
  Captions above the stage, **🐢 Slow** at half speed.
- **"As a sentence"**: the words you typed or picked are turned into a proper sentence in your
  language (*father beautiful bedroom brown* → "My father's beautiful bedroom is brown");
  tap it to hear it and sign it. Grammar rules write it whenever the words fit a known
  pattern; for the rest (two verbs, long runs) an AI model (Gemini, optional) offers up to two
  readings marked ✨ — only the sign words are sent, never names, clips or frames.
- Word chips in your language (English underneath) with a filter as you type; tap to add.

### Languages

- 🌐 English, Tamil, Hindi, Telugu, Malayalam — words in results, chips, captions and your
  sign list; voice input and speech output per language (English fallback with a note when
  the device has no voice); the choice is remembered on the device.
- Input in any script **or typed in Latin letters** (*vanakkam nandri*, *mujhe bus chahiye*,
  *enikku bus venam*); glued case endings and conjugated verbs are understood.
- **Sentence suggestions** built by grammar rules: subject–object–verb order, case endings,
  verb agreement, Hindi gender agreement, natural dative forms for feelings and want/like,
  possessive noun phrases (*my father's beautiful bedroom colour is brown*), greetings and
  time words as prefixes.
- A dictionary of about 280 words with word types, pronouns, 40 verbs and fillers, editable in one file.

### Platform and operations

- Runs in the browser (MediaPipe on the GPU, CPU fallback); **only 278 numbers per frame
  leave the browser** when recognizing — the video stays on the device.
- Free hosting: Vercel Python function (Mumbai region) + Supabase (auth, table with row-level
  security, private clip bucket with signed links). A daily keep-alive keeps the free
  database from pausing; cold-start mitigations (compressed responses, warm-up thread,
  client retries).
- Admin tools: import old laptop clips, import the INCLUDE and ISL-Connect reference sets, rename/merge a
  sign, measure accuracy and suggest cut-offs, export avatar motions, rebuild the dictionary.
- 90 offline automated tests; the original laptop engine with CLI, API and a free
  self-hosting recipe is kept and compatible (section 10).

## 4. Advantages over other sign-language recognizers

Typical published ISL/ASL recognizers (see [docs/research.md](docs/research.md): INCLUDE,
WLASL, Video Swin, Sign Language Transformers) are neural networks trained once on a large
dataset with a **fixed list of signs**. They are the right tool for a big shared vocabulary,
but they have practical problems for a small team with its own signs. This project is built
around those problems.

| | Typical trained recognizer | Personal ISL Signs |
| --- | --- | --- |
| **Adding a sign** | Collect hundreds of clips, retrain on a GPU (hours), redeploy | Record **3 clips** in the browser; usable immediately, no training step |
| **Your own way of signing** | Must match the dataset's signers; regional variants and invented gestures are errors | Learns **your** variant; custom gestures are a first-class, clearly labelled type |
| **Unknown or untaught signs** | A classifier always outputs *some* sign (softmax) | Three honest answers: match / "Was this X?" / not recognized, with a lead rule and a shown ranking |
| **Bad training clips** | Silently degrade the model | A **reliability gate** rejects or questions each clip before it is kept |
| **Learning after deployment** | None without a retraining cycle | Every Yes/No/"it was this" answer becomes a new example at once |
| **Hardware** | GPU for training, often for inference | Phone or laptop browser + a tiny CPU function; recognition in well under a second |
| **Camera setup** | Trained for a given framing, scale and aspect ratio | Shoulder-relative, scale- and aspect-corrected features: phone portrait and laptop webcam agree |
| **Team use** | One model, usually one data owner | Per-account privacy with team-wide recognition; nobody sees others' clips |
| **Direction** | Sign → text only | Also text/speech → **avatar signing back** with real signers' recorded motions |
| **Languages** | Usually English labels | Five Indian-market languages for words, voice in and out, and sentence suggestions |
| **Explainability** | A score from a black box | Distances to the nearest examples are shown; cut-offs are plain numbers that `tune.py` measures |
| **Cost to run** | Server with a GPU or a paid API | Free tiers end to end |
| **Cold start** | Needs its dataset | Ships with about 280 reference ISL signs; a new team starts with a working vocabulary |

Where the trained models win: with thousands of clips per sign and many signers they reach
higher accuracy across strangers on a fixed vocabulary, and sentence-level models handle
fluent signing. This project trades some of that peak accuracy for teachability, honesty and
zero infrastructure; its numbers are in section 8 and its limits in section 11.

## 5. Using the site

### 5.1 Getting in

1. Open https://signs.signbridgeco.xyz in **Chrome or Edge** (Safari/Firefox lack speech
   recognition; everything else works). On a phone, use the front camera in portrait.
2. **Create account** with your e-mail and a password (no e-mail confirmation needed). You
   stay logged in on that device; **Log out** is in the header.
3. Allow the **camera** when asked, and the **microphone** if you want voice input.

### 5.2 Teaching a sign

- **Start camera**, stand back so your head, shoulders and both hands are inside the outline.
- Type the sign name (e.g. `thank you`). If a teammate already taught that sign, **use the
  same name** so the clips pool together (the box suggests team names).
- Choose the type: *My way of an ISL sign* or *My own gesture*.
- Optional **Word type** for words the built-in dictionary does not know.
- Press **Record example**: countdown, 2.5 s recording, then the check. Three saved clips
  make the sign recognizable. Vary the angle and distance a little between clips.
- If the check says the clip is doubtful you can **Save anyway** or **Discard**; a clip with
  hands out of frame or no motion is rejected with the reason.

### 5.3 Recognizing

- **Recognize once:** press the button, make the sign during the 2.5 s window, then answer
  **Yes / No / It was this** — your answer teaches it.
- **Live:** press **🎥 Live** and sign naturally, pausing about half a second between signs.
  Tap ✓ on an amber chip to confirm, ✕ to pick the right sign. Turn on **🔊 Speak** and
  **🎬 Show** as you like; the row under the chips suggests sentences.

### 5.4 Showing a sign

Type words or a whole sentence in any of the five languages (own script or Latin letters), or
tap **🎤** and say it, then **Show**. Grey captions = words that are left out or not taught
yet. **🐢 Slow** halves the speed. Tap a chip to add that word.

### 5.5 Choosing a language

The 🌐 menu in the header switches the words everywhere, the language the 🎤 listens in, and
the voice used by 🔊. The page text itself stays English.

### 5.6 Tips for good clips

Plain background, light on your face and hands, both hands in the frame, the sign made once
inside the 2.5 s window, no walking. Teach a sign the way you would really sign it; the
system adapts to you, not the other way round.

## 6. How it works

### 6.1 From a clip to a decision

```mermaid
flowchart TD
    A["📷 Camera clip<br/>2.5 s in the browser"] --> B["🎞️ Evenly spaced frames<br/>16 to teach · 8 to recognize · 12 in live mode"]
    B --> C["🧍 MediaPipe in the browser, per frame<br/>body 33 pts · hands 2×21 pts · face 52 expression scores"]
    C --> D["🔢 278 numbers per frame<br/>(only these leave the browser)"]
    D --> E{"Teach or<br/>recognize?"}
    E -- "Teach" --> F["🛡️ Reliability gate on the server"]
    F --> G[("💾 Supabase: features + clip,<br/>filed under your account")]
    E -- "Recognize" --> H["📏 Body-relative Dynamic Time Warping<br/>against every teammate's examples"]
    G -.-> H
    H --> I["🏆 Each sign scored by its 2 closest examples"]
    I --> J{"Best sign's distance"}
    J -- "below 0.45 and ahead by 0.08" --> K["✅ Match"]
    J -- "below 0.80" --> L["❓ Was this X?"]
    J -- "otherwise" --> M["❌ Not recognized"]
```

**Features.** The browser runs Google MediaPipe (pose, hands, face) on each frame and turns it
into 278 numbers: 33 body points, 21 points for each hand in fixed left/right slots, and 52
face-expression scores. If the face is small in full-body framing the head area is cropped,
enlarged and tried again. Only these numbers (plus the clip when teaching) are sent to the
server, so recognition is fast and the server stays tiny.

**Metric.** Before comparing, every frame is re-expressed relative to the signer: centred on
the shoulders, scaled by shoulder width, with the camera's aspect ratio corrected. So a phone
held upright and a laptop webcam, a child and an adult, near and far, all compare fairly. The
distance between two frames mixes body position, hand location and hand shape; rest frames at
the start and end of a clip are trimmed first.

**Matching.** Dynamic Time Warping (DTW) lines up two clips even if one is signed faster or
slower. The whole frame-distance table is computed at once with NumPy. A sign's score is the
mean distance to its two nearest examples, from any teammate. A sign only takes part once it
has at least three examples. Cut-offs: accept below 0.45 with a lead of 0.08 over the runner-
up, "Was this X?" below 0.80, otherwise rejected (`cloud/api/_core.py`).

**Reliability gate (teaching).** Hard rejections: hands visible in too few frames, body not
tracked, almost no motion. Soft checks: the clip must be reasonably close to the other clips
of the same sign and not closer to another sign — doubtful clips need the user's OK, and
that confirmation is recorded with the clip.

### 6.2 It keeps learning from your answers

```mermaid
flowchart TD
    R["🤟 Make the sign → Recognize"] --> Q{"Answer"}
    Q -- "✅ Match" --> S["Shows the word + sentence suggestions"]
    Q -- "❓ Was this X?" --> Y{"You tap"}
    Y -- "Yes" --> ADD["➕ The clip is saved as a new example of X"]
    Y -- "No / It was this" --> PICK["Pick the right sign (or skip)"]
    Q -- "❌ Not recognized" --> PICK
    PICK --> ADD
    ADD --> T["Used immediately by everyone's next recognition"]
    T --> R
```

### 6.3 Live mode (continuous signing)

The browser samples the camera every 90 ms and watches hand movement. A sign starts after
140 ms of movement, ends after a 300 ms pause (or at 3.2 s), and segments shorter than 450 ms
are ignored. Each segment is resampled to 12 frames and recognized like a normal clip while
you continue signing (`cloud/public/js/live.js`).

### 6.4 Showing a sign: the avatar

The avatar (`cloud/public/js/avatar.js`, three.js) is a simple figure with a face, articulated
arms and tapered fingers. Its movements are **recorded from real signers**: the INCLUDE and
ISL-Connect datasets (both CC BY 4.0) were run through the same MediaPipe pipeline and, for all
282 signs, the most typical take (the DTW medoid of the sign's takes) was exported to
`cloud/public/motions/<sign>.json` (`cloud/export_motions.py`).
The avatar replays those joint positions with smoothing and blends from one sign to the next.
Team signs without a motion file are shown as the teammate's own recorded clip (the person's
own clip is preferred when they have one, otherwise the most typical clip of that sign).

### 6.5 Languages and grammar

A built-in dictionary (`cloud/lexicon/words.py`) holds the reference signs (about 280) in five
languages with their word type, the pronouns, 40 common verbs and the "filler" words each
language leaves out when signing. From it, `cloud/api/_grammar.py` does two jobs:

- **Sentence → signs:** words are matched on letters only, longest match first (*thank you*,
  *காலை வணக்கம்*), with plurals, synonyms, glued case endings (*பள்ளிக்கு* → school) and
  conjugated verbs handled. Fillers and untaught words are skipped quietly. The signs are
  put in ISL order: time words first, verbs last. A sign name a teammate taught always wins
  over the dictionary.
- **Signs → sentences:** rule patterns on word types produce natural present-tense sentences
  in the chosen language (subject–object–verb, case endings, Hindi gender agreement from a
  noun list, dative forms for feelings/want/like, owner + adjectives + noun(s) + colour
  phrases). They are offered as suggestions only; the recognized sign is never changed.

Voice input uses the browser's speech recognition (`ta-IN`, `hi-IN`, …); speech output uses
the browser's voices and falls back to English when the device has no voice for the
language. Full details and the limitations list: [docs/languages-and-grammar.md](docs/languages-and-grammar.md).

## 7. Architecture and data

```mermaid
flowchart LR
    subgraph Browser["🖥️📱 Browser (Chrome / Edge)"]
        UI["index.html · app.js<br/>camera, MediaPipe, live segmenter,<br/>avatar, speech"]
    end
    subgraph Vercel["☁️ Vercel (free) · region bom1"]
        API["Python function cloud/api/index.py<br/>FastAPI + NumPy: gate, DTW, grammar"]
        ST["Static files: pages, js, css,<br/>motions/, lexicon.json"]
    end
    subgraph Supabase["🗄️ Supabase (free) · Mumbai"]
        AUTH["Auth: one account per teammate"]
        TBL[("Table sign_examples<br/>owner · label · kind · 278-number frames · gate")]
        BKT[("Private bucket sign-clips<br/>the videos")]
    end
    UI -- "login (REST)" --> AUTH
    UI -- "/api/… with the login token" --> API
    UI --> ST
    API -- "server key" --> TBL
    API -- "signed links" --> BKT
```

- **Pages** (`cloud/public/`): `login.html` (sign in, create account, password reset) and
  `index.html` (the app). No frameworks; plain ES modules. `js/session.js` talks to Supabase
  Auth over REST and refreshes the 1-hour token; `js/features.js` wraps MediaPipe
  (`@mediapipe/tasks-vision`), GPU with CPU fallback.
- **API** (`cloud/api/index.py`, one Vercel Python function, 60 s limit, body ≤ 4.5 MB):

  | Method | Path | Purpose |
  | --- | --- | --- |
  | GET | `/api/health`, `/api/config` | version; Supabase address + public key for the page |
  | GET | `/api/stats` | team counts only (signs, examples, people) |
  | GET | `/api/me/examples` | the caller's own signs and clips — nobody else's |
  | POST | `/api/examples` | gate + save a clip (`label, frames, kind, confirm, aspect, pos, clip`) |
  | DELETE | `/api/examples/{id}` | remove one of your own clips |
  | POST | `/api/recognize` | `{frames, aspect}` → decision, suggestion, ranking, confidence |
  | GET | `/api/vocabulary` | the team's sign names with word types (no owners) |
  | POST | `/api/show` | `{text, lang}` or `{labels, lang}` → the signs to play, in ISL order, with clip links |
  | POST | `/api/phrase` | `{labels, lang}` or `{text, lang}` → the words in that language + sentence suggestions (`source`: rules or ai) |
  | GET | `/api/keepalive` | hit daily by a Vercel cron so the free database is never paused |

  Every call except health/config/keepalive needs the Supabase login token
  (`Authorization: Bearer …`). `_core.py` holds the matching rules, `_supabase.py` the
  database client with an in-memory cache of all examples (incremental refresh),
  `_grammar.py` + `_lexicon.py` the language layer, `_motion_labels.py` the list of avatar motions.
- **Database rules:** row-level security lets a user read only their own rows; all writes go
  through the server's secret key. Clips live in a private bucket at
  `<user id>/<sign>/<time>.webm` and are served through short-lived signed links. Created
  with `cloud/supabase_setup.sql`.
- **Accounts:** teammates' accounts, plus a **reference account**
  (`isl.reference@signbridgeco.xyz`) that holds about 770 examples of 108 ISL signs taken from
  the INCLUDE dataset plus about 510 examples of 172 everyday signs from ISL-Connect, so new
  teams can recognize and show standard signs from day one.
- **Secrets:** `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SECRET_KEY` (and optional
  `CRON_SECRET`) are set in Vercel only. The browser never receives the secret key.

## 8. Accuracy so far

| Check | Result |
| --- | --- |
| Team clips, body-relative metric (metric 2) | **88 %** correct on real clips, up from 75 % with the plain metric; new signers 54–81 %, up from 29–44 % ([docs/accuracy.md](docs/accuracy.md)) |
| INCLUDE reference set, 108 signs, cross-signer | **71 %** top-1; only **2.5 %** of untaught signs wrongly accepted |
| Original single-signer study | an untaught sign was wrongly accepted 75 % of the time with the old cut-offs → the gap rule and the wider "Was this X?" band were introduced ([docs/testing-with-signers.md](docs/testing-with-signers.md)) |
| Speed | about 0.7 s to recognize and 1.3 s to gate-and-save a clip on a laptop CPU (laptop engine); the cloud function answers in well under a second once warm |
| Automated tests | **90** offline tests (MediaPipe and Supabase are simulated): features, gate, DTW, bands, API, languages/grammar |

`python cloud/tune.py --key-file …` measures accuracy on the team's real data and suggests
cut-offs. More signers always help: each new person's clips are compared with everyone's.

## 9. For developers

### 9.1 Set up and test

```bash
git clone https://github.com/Lukesh2006/isl-personal-signs.git
cd isl-personal-signs
python -m venv .venv
# Windows: .venv\Scripts\activate      Linux/macOS: source .venv/bin/activate
pip install -e ".[test]"
python -m pytest -q tests              # 90 tests, no camera or internet needed
```

### 9.2 Run the cloud site locally

The function can serve the pages itself; point it at a Supabase project (or a stand-in):

```bash
cd cloud/api
SUPABASE_URL=https://<project>.supabase.co SUPABASE_PUBLISHABLE_KEY=sb_publishable_… \
SUPABASE_SECRET_KEY=sb_secret_… PERSONAL_SIGNS_LOCAL_STATIC=1 uvicorn index:app --port 8770
```

Then open http://127.0.0.1:8770/login. `tests/test_cloud.py` contains `FakeSupabase`, an
in-memory stand-in you can wire in for offline UI work.

### 9.3 Deploying

Pushing to `main` deploys automatically (Vercel project root `cloud`, region `bom1`,
`cloud/vercel.json` holds the rewrite `/api/(.*)` → the function, the daily cron and the
security headers — the `Permissions-Policy` must allow `camera` and `microphone`). Check
`https://signs.signbridgeco.xyz/api/health` for the version. Full setup of a fresh Vercel +
Supabase pair, DNS and free-tier limits: [docs/cloud-hosting.md](docs/cloud-hosting.md).

### 9.4 Tools (all take `--key-file <file with the sb_secret key>`; never paste the key in chat or code)

| Tool | What it does |
| --- | --- |
| `cloud/import_old_signs.py <folder> <email>` | upload clips recorded with the laptop engine into an account |
| `cloud/import_include.py extract / upload` | run MediaPipe over the INCLUDE dataset and upload the good takes to the reference account |
| `cloud/import_islconnect.py plan / fetch / extract / motions / upload` | pick 3 takes per word from ISL-Connect, keep 480p copies, extract features, retarget avatar motions, upload |
| `cloud/rename_sign.py old new --email …` | rename / merge a sign in one account (e.g. `thankyou` → `thank you`) |
| `cloud/tune.py` | accuracy and cut-off study on the team's data |
| `cloud/export_motions.py` | write the avatar motion files from the reference examples |
| `cloud/lexicon/build.py` | regenerate `api/_lexicon.py` and `public/lexicon.json` after editing `words.py` (a test fails if stale) |

### 9.5 Repository layout

```text
cloud/                      the live site
  api/index.py              FastAPI routes (one Vercel function)
  api/_core.py              features layout, reliability gate, metric, DTW, decision bands
  api/_supabase.py          Supabase REST client + cached team examples
  api/_grammar.py           five-language parsing, ISL order, sentence suggestions
  api/_lexicon.py           GENERATED from lexicon/words.py
  api/_motion_labels.py     GENERATED list of signs with an avatar motion
  lexicon/words.py          the dictionary (edit this) · lexicon/build.py
  public/                   login.html, index.html, css/, js/ (app, session, features, live, avatar),
                            motions/ (110 recorded signs), lexicon.json
  supabase_setup.sql        table, policies, bucket · vercel.json · requirements.txt
  import_*.py, rename_sign.py, tune.py, export_motions.py   admin tools
src/personal_signs/         the original laptop engine (section 10)
tests/                      90 offline tests (test_cloud.py covers the cloud API and grammar)
docs/                       how-it-works, accuracy, languages-and-grammar, cloud-hosting,
                            self-hosting-ubuntu, testing-with-signers, research
deploy/ubuntu/              installer, systemd units and tunnel config for the laptop engine
samples/                    tiny standalone code samples
```

### 9.6 Adding a word to the dictionary

```python
# cloud/lexicon/words.py
"water": ("noun", "water", "தண்ணீர்", "पानी", "నీరు", "വെള്ളം", ["thanni", "paani", "neeru", "vellam"]),
```

then `python cloud/lexicon/build.py` and run the tests. Teaching and recognizing signs never
need this; the dictionary only affects translation, display and suggestions.

## 10. The original laptop engine

Before the cloud version, the recognizer was a FastAPI server you run on your own machine
(`src/personal_signs/`). It is still maintained, uses the same features and gate, decodes the
clips itself with MediaPipe in Python, and keeps everything in a local `data/` folder.

```bash
personal-signs download-models     # MediaPipe pose, hand and face models (~20 MB)
personal-signs serve               # then open http://127.0.0.1:8000
personal-signs add hello clip1.mp4 # or: train · recognize test.mp4 · list · tune
```

Web API: `GET /health`, `GET /signs`, `POST /signs/{label}` (MP4/WebM bytes), `DELETE
/signs/{label}/{id}`, `POST /train`, `POST /recognize`; `X-User` picks a profile and
`PERSONAL_SIGNS_API_KEY` protects it online. It can be self-hosted free on a spare Ubuntu
laptop behind a Cloudflare Tunnel (`deploy/ubuntu/install.sh`,
[docs/self-hosting-ubuntu.md](docs/self-hosting-ubuntu.md)). Old clips from it can be moved to
the cloud with `cloud/import_old_signs.py`.

## 11. Limitations and known gaps

Honest list, kept current as the project changes.

### Recognition

- **Isolated signs only.** Live mode needs a short pause (≈ 0.3 s) between signs; signs that
  flow into each other are cut wrongly or merged. Fluent sentence-level signing is future work.
- **Accuracy depends on the examples.** A sign with three clips from one person works best for
  that person; for teammates it needs their clips too. Expect about 70–90 % on taught signs
  (section 8), lower for new signers until they add clips.
- **Similar signs get confused** (same hand shape, nearby location, differing mainly in a
  small movement). The gap rule turns most of those into "Was this X?" rather than a wrong
  match, but not all.
- **Untaught signs are sometimes accepted** as the nearest taught sign (2.5 % on the reference
  set, more when the vocabulary is tiny, because there is little to compete with).
- **Hands must be tracked.** Hands out of frame, overlapping hands, very dark pictures, strong
  backlight or a covered camera give rejections or "not recognized". Fast finger-only
  movements can be blurred at webcam frame rates.
- **Not a fixed-vocabulary neural model.** With many signers and signs, a trained network on
  a large dataset is usually more accurate across strangers; this project chooses teachability
  and honesty over peak accuracy (section 4).
- **2.5-second window / 16 frames.** Very long or very slow signs are cut; teaching captures
  the first 2.5 s only.

### Data and operations

- **Three clips per sign minimum**, two signs minimum before recognition works at all.
- **Free-tier hosting:** the database pauses after a week without traffic (the daily cron
  prevents that), the clip bucket is 1 GB (≈ 10 000 small clips), the function has a cold
  start of a few seconds after idling, and request bodies are limited to 4.5 MB (clips are
  capped at 4 MB).
- **One sign type per name:** a name saved as a custom gesture cannot later become an ISL
  sign without renaming.
- **No admin interface:** merging, renaming and bulk imports are command-line tools that need
  the server key.

### Avatar

- **Approximate signing.** The avatar replays recorded joint positions: finger detail,
  hand orientation subtleties and facial grammar (eyebrows, mouth) are simplified, and the
  movement quality depends on how well MediaPipe tracked the reference signer.
- **Only the 282 reference signs have an avatar motion**; signs taught by the team play as video
  clips until a motion is exported for them. ISL-Connect takes are framed at chest height, so the
  hands enter and leave the picture; the player cuts those idle parts, and the arms hang when the
  hands were out of view.

### Languages and grammar

- **Present tense only;** no negatives, plurals, past/future or commands in the rule-made
  suggestions. Where the rules give up and `GEMINI_API_KEY` is set, a language model writes
  the sentence: it is fluent but can read the signs differently from what was meant, so its
  readings are marked ✨ and must be checked before trusting them. On Google's free tier the
  prompts (the sign words and the language) may be used by Google to improve its models; the
  free tier is rate-limited and not for EU/UK users. Without the key, rules only.
- **Hindi defaults to masculine** for *I/you*; feminine agreement comes only from the nouns
  the dictionary marks feminine. Telugu and Malayalam use neutral/respectful forms.
- **Dictionary words only** have translations (about 280 signs, 40 verbs, pronouns); other taught
  signs appear by their English name until added to `words.py`.
- **Word matching, not translation:** idioms, long compounds and unlisted spellings are not
  understood; a few irregular case forms may not strip (type the base word).
- **Few verbs** in the reference vocabulary, so verb sentences only sign the verb when a
  teammate has taught it.
- **Telugu and Malayalam sentences need a native speaker's review**; English, Tamil and Hindi
  were written with care.
- **Interface text stays English.**
- Full list: [docs/languages-and-grammar.md](docs/languages-and-grammar.md).

### Voice and browsers

- Speech recognition works in **Chrome and Edge only**, needs the internet, and is less
  accurate in the Indian languages than in English — check the words it heard.
- Speech output needs an installed voice: Windows and Android usually have Hindi and Tamil;
  **Telugu and Malayalam voices are often missing**, in which case the English sentence is
  spoken and a note is shown.
- iOS Safari: camera and avatar work; voice input does not.

### Validation

- **Not validated with Deaf signers at scale.** Numbers come from a handful of signers and
  the INCLUDE dataset; a study with native ISL users, and a check of the suggested sentences
  by Deaf and hearing speakers of each language, are still to be done.

## 12. Roadmap

- Record 5+ signers per sign and re-tune the cut-offs with `cloud/tune.py`.
- A "none of these" model so untaught signs are rejected more reliably.
- Fluent signing without pauses (sign spotting inside a stream).
- Facial grammar and finger refinement for the avatar; motions for team-taught signs.
- Native-speaker review of the Telugu and Malayalam sentences; interface translations.
- A small admin page for renaming/merging signs.

## 13. Privacy, credits and license

**Privacy.** Clips and features are personal data. In the cloud version they are stored in the
team's own Supabase project, filed under the account that recorded them; only that account can
list or play them, and other teammates' recognitions use the features only. **Undo** deletes a
clip and its video. The laptop engine keeps everything in its local `data/` folder. Nothing is
sent to any third party except the browser's own speech recognition when you press 🎤.

**Credits.** Pose/hand/face tracking by [MediaPipe](https://developers.google.com/mediapipe);
3D by [three.js](https://threejs.org); reference signs and avatar movements from the
**INCLUDE** Indian Sign Language dataset (Sridhar et al., ACM Multimedia 2020, CC BY 4.0) and
**ISL-Connect** (bsenselab, 15 Deaf signers, CC BY 4.0, https://huggingface.co/datasets/bsenselab/1SL-500-videos);
hosting by Vercel and Supabase free plans.

**License.** MIT © 2026 [Lukesh2006](https://github.com/Lukesh2006). MediaPipe model files are
downloaded from Google's model storage under their own license.
