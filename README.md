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
understand the whole project from one page. Section 1 is for everyone; sections 5–8 are for
people who will change the code.

---

## Contents

1. [What it does, in one minute](#1-what-it-does-in-one-minute)
2. [Why it exists](#2-why-it-exists)
3. [Using the site](#3-using-the-site)
4. [How it works](#4-how-it-works)
5. [Architecture and data](#5-architecture-and-data)
6. [Accuracy so far](#6-accuracy-so-far)
7. [For developers](#7-for-developers)
8. [The original laptop engine](#8-the-original-laptop-engine)
9. [Limitations and known gaps](#9-limitations-and-known-gaps)
10. [Roadmap](#10-roadmap)
11. [Privacy, credits and license](#11-privacy-credits-and-license)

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

It was first a FastAPI server on a laptop (section 8); it now runs free in the cloud for the
whole team.

## 3. Using the site

### 3.1 Getting in

1. Open https://signs.signbridgeco.xyz in **Chrome or Edge** (Safari/Firefox lack speech
   recognition; everything else works). On a phone, use the front camera in portrait.
2. **Create account** with your e-mail and a password (no e-mail confirmation needed). You
   stay logged in on that device; **Log out** is in the header.
3. Allow the **camera** when asked, and the **microphone** if you want voice input.

### 3.2 Teaching a sign

- **Start camera**, stand back so your head, shoulders and both hands are inside the outline.
- Type the sign name (e.g. `thank you`). If a teammate already taught that sign, **use the
  same name** so the clips pool together (the box suggests team names).
- Choose the type: *My way of an ISL sign* (a real ISL sign as you make it) or *My own
  gesture* (something you invented). A custom gesture is never presented as standard ISL.
- Optional **Word type** (noun, verb, adjective …) for words the built-in dictionary does not
  know; it lets the sentence suggestions use the word properly. Dictionary words are typed
  automatically.
- Press **Record example**: 3-2-1 countdown, 2.5 s recording, then the check. Three saved
  clips make the sign recognizable (the progress bar shows *3 of 3 · ready ✨*). Vary the
  angle and distance a little between clips.
- If the check says the clip is doubtful you can **Save anyway** or **Discard**; a clip with
  hands out of frame or no motion is rejected with the reason.
- **Your signs** at the bottom lists only your own signs and clips, each with **Undo**.

### 3.3 Recognizing

- **Recognize once:** press the button, make the sign during the 2.5 s window. You get a
  verdict, the word (in your chosen language), a confidence bar, the ranking of the closest
  signs, and **"Did you mean…"** sentence chips. Answer **Yes / No / It was this** — your
  answer is saved as a new example, so the recognizer improves with use.
- **Live:** press **🎥 Live** and sign naturally, pausing about half a second between signs.
  Each detected sign appears as a word chip: green = recognized, amber **X?** = tap ✓ to
  confirm (it learns from it) or ✕ to pick the right one, red **?** = not recognized. Turn on
  **🔊 Speak** to hear each word, **🎬 Show** to see the avatar sign it in the corner. The
  suggestion row under the chips offers sentences for the last few words.

### 3.4 Showing a sign

Type words or a whole sentence — in any of the five languages, in its own script or typed in
Latin letters (`vanakkam nandri`, `mujhe bus chahiye`) — or tap **🎤** and say it. Press
**Show**: the avatar signs the taught words one after another; words ISL leaves out (*is,
the, இது, है*) and words nobody has taught are greyed in the captions. **🐢 Slow** plays at
half speed. Tap a word chip to add it to the box. Signs that have a recorded motion are
played by the avatar; a sign a teammate taught without a motion plays as their video clip.

### 3.5 Choosing a language

The 🌐 menu in the header switches the words everywhere (results, chips, captions, your
signs list), the language the 🎤 listens in, and the voice used by 🔊. The page text itself
stays English. The choice is remembered on the device.

### 3.6 Tips for good clips

Plain background, light on your face and hands, both hands in the frame, the sign made once
inside the 2.5 s window, no walking. Teach a sign the way you would really sign it; the
system adapts to you, not the other way round.

## 4. How it works

### 4.1 From a clip to a decision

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

### 4.2 It keeps learning from your answers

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

### 4.3 Live mode (continuous signing)

The browser samples the camera every 90 ms and watches hand movement. A sign starts after
140 ms of movement, ends after a 300 ms pause (or at 3.2 s), and segments shorter than 450 ms
are ignored. Each segment is resampled to 12 frames and recognized like a normal clip while
you continue signing (`cloud/public/js/live.js`).

### 4.4 Showing a sign: the avatar

The avatar (`cloud/public/js/avatar.js`, three.js) is a simple figure with a face, articulated
arms and tapered fingers. Its movements are **recorded from real signers**: the INCLUDE ISL
dataset (CC BY 4.0) was run through the same MediaPipe pipeline and, for 99 signs, the most
typical take was exported to `cloud/public/motions/<sign>.json` (`cloud/export_motions.py`).
The avatar replays those joint positions with smoothing and blends from one sign to the next.
Team signs without a motion file are shown as the teammate's own recorded clip (the person's
own clip is preferred when they have one, otherwise the most typical clip of that sign).

### 4.5 Languages and grammar

A built-in dictionary (`cloud/lexicon/words.py`) holds the 110 reference signs in five
languages with their word type, the pronouns, 14 common verbs and the "filler" words each
language leaves out when signing. From it, `cloud/api/_grammar.py` does two jobs:

- **Sentence → signs:** words are matched on letters only, longest match first (*thank you*,
  *காலை வணக்கம்*), with plurals, synonyms, glued case endings (*பள்ளிக்கு* → school) and
  conjugated verbs handled. Fillers and untaught words are skipped quietly. The signs are
  put in ISL order: time words first, verbs last. A sign name a teammate taught always wins
  over the dictionary.
- **Signs → sentences:** rule patterns on word types produce natural present-tense sentences
  in the chosen language (subject–object–verb, case endings, Hindi gender agreement from a
  noun list, dative forms for feelings/want/like). They are offered as suggestions only; the
  recognized sign is never changed.

Voice input uses the browser's speech recognition (`ta-IN`, `hi-IN`, …); speech output uses
the browser's voices and falls back to English when the device has no voice for the
language. Full details and the limitations list: [docs/languages-and-grammar.md](docs/languages-and-grammar.md).

## 5. Architecture and data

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
  | POST | `/api/phrase` | `{labels, lang}` → the words in that language + sentence suggestions |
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
  the INCLUDE dataset, so new teams can recognize and show standard signs from day one.
- **Secrets:** `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SECRET_KEY` (and optional
  `CRON_SECRET`) are set in Vercel only. The browser never receives the secret key.

## 6. Accuracy so far

| Check | Result |
| --- | --- |
| Team clips, body-relative metric (metric 2) | **88 %** correct on real clips, up from 75 % with the plain metric; new signers 54–81 %, up from 29–44 % ([docs/accuracy.md](docs/accuracy.md)) |
| INCLUDE reference set, 108 signs, cross-signer | **71 %** top-1; only **2.5 %** of untaught signs wrongly accepted |
| Original single-signer study | an untaught sign was wrongly accepted 75 % of the time with the old cut-offs → the gap rule and the wider "Was this X?" band were introduced ([docs/testing-with-signers.md](docs/testing-with-signers.md)) |
| Automated tests | **90** offline tests (MediaPipe and Supabase are simulated): features, gate, DTW, bands, API, languages/grammar |

`python cloud/tune.py --key-file …` measures accuracy on the team's real data and suggests
cut-offs. More signers always help: each new person's clips are compared with everyone's.

## 7. For developers

### 7.1 Set up and test

```bash
git clone https://github.com/Lukesh2006/isl-personal-signs.git
cd isl-personal-signs
python -m venv .venv
# Windows: .venv\Scripts\activate      Linux/macOS: source .venv/bin/activate
pip install -e ".[test]"
python -m pytest -q tests              # 90 tests, no camera or internet needed
```

### 7.2 Run the cloud site locally

The function can serve the pages itself; point it at a Supabase project (or a stand-in):

```bash
cd cloud/api
SUPABASE_URL=https://<project>.supabase.co SUPABASE_PUBLISHABLE_KEY=sb_publishable_… \
SUPABASE_SECRET_KEY=sb_secret_… PERSONAL_SIGNS_LOCAL_STATIC=1 uvicorn index:app --port 8770
```

Then open http://127.0.0.1:8770/login. `tests/test_cloud.py` contains `FakeSupabase`, an
in-memory stand-in you can wire in for offline UI work.

### 7.3 Deploying

Pushing to `main` deploys automatically (Vercel project root `cloud`, region `bom1`,
`cloud/vercel.json` holds the rewrite `/api/(.*)` → the function, the daily cron and the
security headers — the `Permissions-Policy` must allow `camera` and `microphone`). Check
`https://signs.signbridgeco.xyz/api/health` for the version. Full setup of a fresh Vercel +
Supabase pair, DNS and free-tier limits: [docs/cloud-hosting.md](docs/cloud-hosting.md).

### 7.4 Tools (all take `--key-file <file with the sb_secret key>`; never paste the key in chat or code)

| Tool | What it does |
| --- | --- |
| `cloud/import_old_signs.py <folder> <email>` | upload clips recorded with the laptop engine into an account |
| `cloud/import_include.py extract / upload` | run MediaPipe over the INCLUDE dataset and upload the good takes to the reference account |
| `cloud/rename_sign.py old new --email …` | rename / merge a sign in one account (e.g. `thankyou` → `thank you`) |
| `cloud/tune.py` | accuracy and cut-off study on the team's data |
| `cloud/export_motions.py` | write the avatar motion files from the reference examples |
| `cloud/lexicon/build.py` | regenerate `api/_lexicon.py` and `public/lexicon.json` after editing `words.py` (a test fails if stale) |

### 7.5 Repository layout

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
                            motions/ (99 recorded signs), lexicon.json
  supabase_setup.sql        table, policies, bucket · vercel.json · requirements.txt
  import_*.py, rename_sign.py, tune.py, export_motions.py   admin tools
src/personal_signs/         the original laptop engine (section 8)
tests/                      90 offline tests (test_cloud.py covers the cloud API and grammar)
docs/                       how-it-works, accuracy, languages-and-grammar, cloud-hosting,
                            self-hosting-ubuntu, testing-with-signers, research
deploy/ubuntu/              installer, systemd units and tunnel config for the laptop engine
samples/                    tiny standalone code samples
```

### 7.6 Adding a word to the dictionary

```python
# cloud/lexicon/words.py
"water": ("noun", "water", "தண்ணீர்", "पानी", "నీరు", "വെള്ളം", ["thanni", "paani", "neeru", "vellam"]),
```

then `python cloud/lexicon/build.py` and run the tests. Teaching and recognizing signs never
need this; the dictionary only affects translation, display and suggestions.

## 8. The original laptop engine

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

## 9. Limitations and known gaps

- **It recognizes isolated signs**, not fluent signing: live mode needs a short pause between
  signs, and signs that flow into each other are cut wrongly or merged.
- **Accuracy depends on the examples.** A sign with three clips from one person works for that
  person; for teammates it needs their clips too. Visually similar signs (same hand shape,
  nearby location) are confused most; the gap rule turns them into "Was this X?".
- **Hands must be visible.** Clips with hands out of frame, very dark pictures or a black
  camera picture are rejected at teaching time and give "not recognized" otherwise.
- **The avatar is approximate.** Its motions are recorded joint positions, so finger detail
  and facial grammar (eyebrows, mouth) are simplified; signs taught by the team have no
  motion unless one is exported.
- **Grammar is rule-based** and present tense only; Telugu and Malayalam sentences still need
  a native speaker's review; the interface text stays English. See
  [docs/languages-and-grammar.md](docs/languages-and-grammar.md) for the full list.
- **Voice** needs Chrome/Edge and the internet, and a device voice for the language (Telugu
  and Malayalam voices are often missing on Windows).
- **Free-tier hosting:** Supabase pauses after a week without traffic (the daily cron prevents
  that) and the bucket is 1 GB — about 10 000 small clips; the cloud function has a cold start
  of a few seconds after idling.
- **Not validated with Deaf signers at scale.** The numbers above come from a handful of
  signers and the INCLUDE dataset; a proper study with native ISL users is still to be done.

## 10. Roadmap

- Record 5+ signers per sign and re-tune the cut-offs with `cloud/tune.py`.
- A "none of these" model so untaught signs are rejected more reliably.
- Fluent signing without pauses (sign spotting inside a stream).
- Facial grammar and finger refinement for the avatar; motions for team-taught signs.
- Native-speaker review of the Telugu and Malayalam sentences; interface translations.

## 11. Privacy, credits and license

**Privacy.** Clips and features are personal data. In the cloud version they are stored in the
team's own Supabase project, filed under the account that recorded them; only that account can
list or play them, and other teammates' recognitions use the features only. **Undo** deletes a
clip and its video. The laptop engine keeps everything in its local `data/` folder. Nothing is
sent to any third party except the browser's own speech recognition when you press 🎤.

**Credits.** Pose/hand/face tracking by [MediaPipe](https://developers.google.com/mediapipe);
3D by [three.js](https://threejs.org); reference signs and avatar movements from the
**INCLUDE** Indian Sign Language dataset (Sridhar et al., ACM Multimedia 2020, CC BY 4.0);
hosting by Vercel and Supabase free plans.

**License.** MIT © 2026 [Lukesh2006](https://github.com/Lukesh2006). MediaPipe model files are
downloaded from Google's model storage under their own license.
