"""Sentences from signs with a language model (Gemini), used only where the grammar rules give up.

The rules in _grammar.py are deterministic and never change the meaning of the signs; they cover the
common shapes. For the rest (two verbs, long runs, words outside the dictionary) this module asks Gemini
for at most two short readings, with a strict prompt: use exactly these words, present tense, add no
information. Everything here is optional: without GEMINI_API_KEY, or when the service is slow, down or
out of quota, suggest() returns [] and the page shows the rule sentences as before.

Environment:
    GEMINI_API_KEY   an API key from Google AI Studio (free tier is enough)
    GEMINI_MODEL     optional model name; otherwise a Flash model is picked from the models list

Only the sign words (dictionary words such as "father, bedroom, brown") and the language code are sent,
never names, e-mails, clips or frames.
"""
from __future__ import annotations

import json
import logging
import os
import re
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request

LOG = logging.getLogger("personal_signs.ai")
BASE = "https://generativelanguage.googleapis.com/v1beta"
TIMEOUT = 6.0            # seconds; a Vercel function has 10 s in total
MAX_SENTENCE_CHARS = 160
CACHE_LIMIT = 500
LANGUAGE_NAMES = {"en": "English", "ta": "Tamil", "hi": "Hindi", "te": "Telugu", "ml": "Malayalam"}
PREFERRED = ("flash-lite", "flash")  # cheapest first; both are in the free tier

_cache: dict[tuple, list[dict]] = {}
_model_lock = threading.Lock()
_model: str | None = None


def enabled() -> bool:
    return bool(os.environ.get("GEMINI_API_KEY", "").strip())


def _key() -> str:
    return os.environ.get("GEMINI_API_KEY", "").strip()


def _request(method: str, path: str, body: dict | None = None) -> dict:
    url = f"{BASE}/{path}{'&' if '?' in path else '?'}{urllib.parse.urlencode({'key': _key()})}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:  # noqa: S310 - fixed Google host
        return json.loads(response.read().decode("utf-8") or "{}")


def _pick_model() -> str:
    """The configured model, or the newest Flash-Lite / Flash model the key can use (looked up once)."""
    global _model
    configured = os.environ.get("GEMINI_MODEL", "").strip()
    if configured:
        return configured
    with _model_lock:
        if _model:
            return _model
        names = [m.get("name", "").removeprefix("models/") for m in _request("GET", "models?pageSize=200").get("models", [])
                 if "generateContent" in (m.get("supportedGenerationMethods") or [])]
        for wanted in PREFERRED:
            candidates = sorted((n for n in names if wanted in n and "preview" not in n and "exp" not in n), reverse=True)
            if candidates:
                _model = candidates[0]
                return _model
        if names:
            _model = sorted(names, reverse=True)[0]
            return _model
    raise RuntimeError("no Gemini model available for this key")


def _prompt(words: list[str], lang: str) -> str:
    language = LANGUAGE_NAMES.get(lang, "English")
    return (
        "These are Indian Sign Language glosses, in the order they were signed:\n"
        f"{', '.join(words)}\n\n"
        f"Write what the signer most likely means as ONE short, natural {language} sentence in the present tense.\n"
        "Rules:\n"
        "- Use every gloss (in its natural form in the sentence) and keep their order of events.\n"
        "- Add only small function words (is, my, the, to, and ...). Do not add any other content, names, numbers or facts.\n"
        "- Do not guess beyond the glosses; when two readings are equally likely, give both (at most 2).\n"
        '- Answer with JSON only: {"sentences": [{"text": "<sentence in ' + language + '>", "en": "<the same in English>"}]}'
    )


def _clean(value: object) -> str:
    sentence = re.sub(r"\s+", " ", str(value or "")).strip()
    return sentence if 0 < len(sentence) <= MAX_SENTENCE_CHARS else ""


def suggest(labels: list[str], words: list[str], lang: str) -> list[dict]:
    """Up to two AI readings: [{"text", "en", "labels", "source": "ai"}], or [] when unavailable."""
    if not enabled() or not labels:
        return []
    key = (tuple(labels), lang)
    if key in _cache:
        return list(_cache[key])
    try:
        model = _pick_model()
        body = {
            "contents": [{"role": "user", "parts": [{"text": _prompt(words, lang)}]}],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 300, "responseMimeType": "application/json"},
        }
        reply = _request("POST", f"models/{model}:generateContent", body)
        raw = "".join(part.get("text", "") for part in reply["candidates"][0]["content"]["parts"])
        parsed = json.loads(raw)
        out: list[dict] = []
        seen: set[str] = set()
        for item in (parsed.get("sentences") or [])[:2]:
            sentence = _clean(item.get("text") if isinstance(item, dict) else item)
            english = _clean(item.get("en") if isinstance(item, dict) else "") or (sentence if lang == "en" else "")
            if sentence and sentence not in seen:
                seen.add(sentence)
                out.append({"text": sentence, "en": english or sentence, "labels": list(labels), "source": "ai"})
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, KeyError, IndexError, ValueError, RuntimeError, OSError) as exc:
        LOG.warning("AI sentences unavailable: %s", exc)
        print(f"AI sentences unavailable: {exc}", file=sys.stderr)
        return []
    if len(_cache) >= CACHE_LIMIT:
        _cache.clear()
    _cache[key] = out
    return list(out)
