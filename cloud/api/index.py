"""Personal ISL Signs, cloud API (Vercel Python function).

The browser runs MediaPipe and sends feature frames; this API runs the
reliability gate, saves examples to Supabase under the caller's account, and
recognizes signs against every account's examples. People only ever see their
own examples listed.

Environment (set in Vercel):
  SUPABASE_URL               the project address, e.g. https://abcd1234.supabase.co
  SUPABASE_PUBLISHABLE_KEY   the public key (sb_publishable_... or the older "anon" key)
  SUPABASE_SECRET_KEY        the server-only key (sb_secret_... or the older "service_role" key)
  CRON_SECRET                optional: Vercel sends it with the daily keep-alive call
GEMINI_API_KEY             optional: AI sentences where the grammar rules give up (see _ai.py)
GEMINI_MODEL               optional: a model name; otherwise a Flash model is picked automatically
"""

from __future__ import annotations

import json
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile  # noqa: E402
from pydantic import BaseModel  # noqa: E402
from starlette.concurrency import run_in_threadpool  # noqa: E402

import _ai as ai  # noqa: E402
import _core as core  # noqa: E402
import _grammar as grammar  # noqa: E402
import _supabase as store  # noqa: E402

try:
    from _motion_labels import MOTION_LABELS  # noqa: E402
except ImportError:  # no motions exported
    MOTION_LABELS = frozenset()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("personal_signs_cloud")

VERSION = "cloud-2.4"
MAX_CLIP_BYTES = 4 * 1024 * 1024  # Vercel accepts request bodies up to 4.5 MB

app = FastAPI(title="Personal ISL Signs (cloud)", version=VERSION, docs_url=None, redoc_url=None)


class _VercelPath:
    """vercel.json rewrites /api/<path> to /api/index?__path=<path>; give FastAPI the original path back."""

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and b"__path=" in scope.get("query_string", b""):
            from urllib.parse import parse_qsl, urlencode

            pairs = parse_qsl(scope["query_string"].decode("latin-1"), keep_blank_values=True)
            wanted = next((value for key, value in pairs if key == "__path"), "")
            rest = [(key, value) for key, value in pairs if key != "__path"]
            path = "/api/" + wanted.lstrip("/")
            scope = {**scope, "path": path, "raw_path": path.encode(), "query_string": urlencode(rest).encode()}
        await self.inner(scope, receive, send)


app.add_middleware(_VercelPath)
store.warm_up()  # start loading the examples now, not on the first request


async def _call(function, *args):
    try:
        return await run_in_threadpool(function, *args)
    except store.AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc) or "Please log in again.") from exc
    except store.NotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except store.UpstreamError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


async def _user(authorization: str | None) -> dict:
    return await _call(store.verify_user, authorization or "")


@app.get("/api/health")
async def health():
    return {"status": "ok", "version": VERSION, "ai": "gemini" if ai.enabled() else "off"}


@app.get("/api/config")
async def config():
    """Where the page signs people in (public; no secrets)."""
    url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    return {"supabase_url": url, "supabase_key": store.publishable_key(), "min_examples_per_sign": core.MIN_EXAMPLES_PER_SIGN,
            "frames": core.FRAME_COUNT, "predict_frames": core.PREDICT_FRAMES, "metric": core.METRIC_VERSION}


@app.get("/api/keepalive")
async def keepalive(authorization: str | None = Header(None)):
    """Called once a day by the Vercel cron so the free Supabase project is never paused for inactivity."""
    secret = os.environ.get("CRON_SECRET", "")
    if secret and authorization != f"Bearer {secret}":
        raise HTTPException(status_code=401, detail="Not allowed.")
    await _call(store.keep_alive)
    return {"status": "ok"}


@app.get("/api/stats")
async def stats(authorization: str | None = Header(None)):
    """How big the team vocabulary is (counts only: no sign names, no people)."""
    await _user(authorization)
    return core.vocabulary_stats(await _call(store.team_examples))


def _group_own(records: list[dict]) -> dict:
    signs: dict[str, dict] = {}
    for record in records:
        sign = signs.setdefault(record["label"], {"kind": record.get("kind") or core.DEFAULT_KIND, "samples": []})
        sign["samples"].append({"id": record["id"], "created": record.get("created"), "gate": record.get("gate")})
    return signs


@app.get("/api/me/examples")
async def my_examples(authorization: str | None = Header(None)):
    """The caller's own signs and examples. Nobody else's are ever listed."""
    user = await _user(authorization)
    records = await _call(store.own_examples, user["id"])
    return {"user": {"name": user["name"], "email": user["email"]}, "signs": _group_own(records)}


def _save(user: dict, label: str, kind: str | None, confirm: bool, frames_text: str, clip: bytes, clip_type: str,
          aspect: float | None = None, pos: str | None = None) -> dict:
    key = core.label_key(label)
    if kind is not None and kind not in core.KINDS:
        raise ValueError("kind must be isl_variant or custom_gesture.")
    if pos is not None and pos not in grammar.POS:
        raise ValueError("Word type must be one of: " + ", ".join(grammar.POS) + ".")
    try:
        frames = core.parse_frames(json.loads(frames_text or "null"), core.FRAME_COUNT)
    except json.JSONDecodeError as exc:
        raise ValueError("Frames must be JSON.") from exc
    if len(clip) > MAX_CLIP_BYTES:
        raise ValueError("The clip is too large (max 4 MB). Record a shorter clip.")

    mine = store.own_frames(user["id"])
    same = [item for item in mine if item["label"] == key]
    stored_kind = next((item["kind"] for item in mine if item["label"] == key), None)
    if stored_kind and kind and kind != stored_kind:
        raise ValueError(
            f"'{core.readable(key)}' is already saved as {core.KIND_NAMES[stored_kind]}. "
            f"Use a different name for {core.KIND_NAMES[kind]}."
        )
    resolved_kind = stored_kind or kind or core.DEFAULT_KIND
    others: dict[str, list] = {}
    for item in mine:
        if item["label"] != key:
            others.setdefault(item["label"], []).append(item)

    gate = core.assess_sample(frames, same, others, aspect)
    result = {
        "label": key, "kind": resolved_kind, "decision": gate["decision"], "reasons": gate["reasons"],
        "checks": gate["checks"], "saved": False, "sample_id": None, "samples_for_sign": len(same),
    }
    if gate["decision"] == "rejected" or (gate["decision"] == "needs_confirmation" and not confirm):
        return result

    rounded = [[round(float(value), 5) for value in row] for row in frames.tolist()]
    stored_gate = {**gate, "confirmed_by_user": gate["decision"] == "needs_confirmation", "aspect": aspect}
    if pos:
        stored_gate["pos"] = pos
    record = store.create_example(user, key, resolved_kind, rounded, stored_gate, clip, clip_type)
    result.update(saved=True, sample_id=record.get("id"), samples_for_sign=len(same) + 1)
    return result


@app.post("/api/examples")
async def add_example(
    label: str = Form(...),
    frames: str = Form(...),
    kind: str | None = Form(None),
    confirm: bool = Form(False),
    aspect: str | None = Form(None),
    pos: str | None = Form(None),
    clip: UploadFile | None = File(None),
    authorization: str | None = Header(None),
):
    """Gate a new example (16 feature frames + the video); saved only when reliable or confirmed.

    pos (optional) is the word type (noun, verb, adjective ...) used by the sentence suggestions for
    signs the built-in dictionary does not know.
    """
    user = await _user(authorization)
    clip_bytes = await clip.read() if clip is not None else b""
    clip_type = (clip.content_type or "") if clip is not None else ""
    return await _call(_save, user, label, kind, confirm, frames, clip_bytes, clip_type, core.parse_aspect(aspect), pos or None)


@app.delete("/api/examples/{record_id}")
async def remove_example(record_id: str, authorization: str | None = Header(None)):
    """Undo one of your own examples."""
    user = await _user(authorization)
    await _call(store.delete_example, user["id"], record_id)
    return {"deleted": True, "id": record_id}


class RecognizeBody(BaseModel):
    frames: list[list[float]]
    aspect: float | None = None  # the video's width / height; estimated from the body when missing


def _recognize(frames, aspect) -> dict:
    sequence = core.parse_frames(frames, core.FRAME_COUNT)
    return core.recognize(sequence, store.team_examples(), core.parse_aspect(aspect))


@app.post("/api/recognize")
async def recognize(body: RecognizeBody, authorization: str | None = Header(None)):
    """Recognize a clip against the signs taught by everyone on the team."""
    await _user(authorization)
    result = await _call(_recognize, body.frames, body.aspect)
    logger.info("recognize decision=%s ranking=%s", result["decision"],
                ", ".join(f"{item['label']}={item['distance']:.3f}" for item in result["ranking"]))
    return result


@app.get("/api/vocabulary")
async def vocabulary(authorization: str | None = Header(None)):
    """The team's sign names (no owners) with their word type, for the "Show a sign" word list."""
    await _user(authorization)
    signs = core.vocabulary(await _call(store.team_examples))
    known = {sign["label"] for sign in signs}
    for sign in signs:
        sign["has_motion"] = sign["label"] in MOTION_LABELS
    for label in sorted(MOTION_LABELS - known):
        signs.append({"label": label, "examples": 0, "ready": False, "has_clip": False, "has_motion": True, "kind": core.DEFAULT_KIND, "pos": None})
    for sign in signs:
        sign["type"] = grammar.word_type(sign["label"], sign.get("pos"))
        sign["in_dictionary"] = grammar.in_dictionary(sign["label"])
    signs.sort(key=lambda sign: sign["label"])
    return {"signs": signs}


class ShowBody(BaseModel):
    text: str = ""
    lang: str = "en"          # en, ta, hi, te, ml: the language the text is typed or spoken in
    labels: list[str] | None = None  # or the exact signs to play (from a suggestion), already in order


def _taught_pos(examples: list[dict]) -> dict[str, str]:
    """Word types chosen when teaching, per sign (the most common one wins)."""
    votes: dict[str, dict[str, int]] = {}
    for item in examples:
        pos = item.get("pos")
        if pos:
            counts = votes.setdefault(item["label"], {})
            counts[pos] = counts.get(pos, 0) + 1
    return {label: max(counts, key=counts.get) for label, counts in votes.items()}


def _show(user: dict, text: str, lang: str, labels: list[str] | None) -> dict:
    examples = store.team_examples()
    by_label: dict[str, list[dict]] = {}
    for item in examples:
        by_label.setdefault(item["label"], []).append(item)
    known = set(by_label) | set(MOTION_LABELS)
    lang = lang if lang in grammar.LANGUAGES else "en"
    if labels:
        parts = [{"word": grammar.display(label, lang), "label": label if label in known else None, "lexicon": label,
                  "filler": False, "type": grammar.word_type(label)} for label in labels[:40] if isinstance(label, str)]
    else:
        parts = grammar.sign_order(grammar.parse(text[:400], known, lang))
    for part in parts:
        part["url"] = None
        part["text"] = grammar.display(part["label"] or part.get("lexicon") or "", lang) if (part["label"] or part.get("lexicon")) else part["word"]
        part["motion"] = bool(part["label"] and part["label"] in MOTION_LABELS)
        if part["label"] and part["label"] in by_label:
            chosen = core.best_example(by_label[part["label"]], prefer_owner=user["id"])
            if chosen is not None:
                part["url"] = store.signed_clip_url(chosen["clip_path"])
                part["own"] = chosen.get("owner") == user["id"]
                part["kind"] = chosen.get("kind") or core.DEFAULT_KIND
    return {"parts": parts, "lang": lang}


@app.post("/api/show")
async def show(body: ShowBody, authorization: str | None = Header(None)):
    """Typed or spoken words, in any of the five languages -> the signs to play, in ISL order.

    Words nobody has taught and words ISL leaves out (is, the, இது, है ...) come back without a url
    so the page can grey them out; own clips are preferred when a sign has several.
    """
    user = await _user(authorization)
    return await _call(_show, user, body.text, body.lang, body.labels)


class PhraseBody(BaseModel):
    labels: list[str] | None = None  # signs, in order ...
    text: str = ""                   # ... or words typed in `lang`, parsed to the known signs first
    lang: str = "en"


def _phrase(labels: list[str] | None, text: str, lang: str) -> dict:
    lang = lang if lang in grammar.LANGUAGES else "en"
    examples = store.team_examples()
    if labels is None:
        known = {item["label"] for item in examples} | set(MOTION_LABELS)
        labels = [part["label"] for part in grammar.sign_order(grammar.parse(text[:400], known, lang)) if part["label"]]
    clean = [label for label in labels[:12] if isinstance(label, str) and label]
    pos = _taught_pos(examples)
    suggestions = grammar.suggest(clean, lang, pos)
    if clean and not grammar.covered(clean, pos):  # the rules only joined chunks: ask the model (if configured)
        suggestions = ai.suggest(clean, [grammar.display(label, "en") for label in clean], lang) + suggestions
    seen: set[str] = set()
    unique = []
    for suggestion in suggestions:
        if suggestion["text"] not in seen:
            seen.add(suggestion["text"])
            unique.append({**suggestion, "source": suggestion.get("source", "rules")})
    return {
        "lang": lang,
        "words": {label: {"text": grammar.display(label, lang), "en": grammar.display(label, "en"),
                          "type": grammar.word_type(label, pos.get(label))} for label in clean},
        "suggestions": unique[:4],
    }


@app.post("/api/phrase")
async def phrase(body: PhraseBody, authorization: str | None = Header(None)):
    """Recognized signs -> the words in the chosen language plus sentence suggestions (never a correction)."""
    await _user(authorization)
    return await _call(_phrase, body.labels, body.text, body.lang)


# Local preview only: `PERSONAL_SIGNS_LOCAL_STATIC=1 uvicorn index:app` serves the pages too.
if os.environ.get("PERSONAL_SIGNS_LOCAL_STATIC") == "1":  # pragma: no cover - local tool
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "..", "public"), html=True))
