"""Talking to Supabase: logins, the team's sign examples, and the video clips.

Two kinds of access:

* A visitor's own Supabase login token, checked with ``/auth/v1/user``.
  It only tells us who is calling.
* The server-only secret key (``SUPABASE_SECRET_KEY``), used to read every
  example for recognition, to save new ones after the reliability gate, and to
  store clips in the private ``sign-clips`` bucket. Visitors never see it; the
  table's row-level security lets people read only their own examples.
"""

from __future__ import annotations

import gzip
import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)

TABLE = "sign_examples"
BUCKET = "sign-clips"
PAGE_SIZE = 1000  # Supabase returns at most 1000 rows per request by default
TIMEOUT = 15
BULK_TIMEOUT = 60  # the first load of every example can be tens of MB
TOKEN_CACHE_SECONDS = 60
FULL_RELOAD_SECONDS = 10 * 60
RECORD_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


class AuthError(Exception):
    """The visitor's login is missing or no longer valid (HTTP 401)."""


class UpstreamError(Exception):
    """Supabase is not reachable or answered unexpectedly (HTTP 503)."""


class NotFound(Exception):
    """The record does not exist or belongs to someone else (HTTP 404)."""


def base_url() -> str:
    url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    if not url:
        raise UpstreamError("The server is not set up yet: SUPABASE_URL is missing.")
    return url


def publishable_key() -> str:
    return os.environ.get("SUPABASE_PUBLISHABLE_KEY", "").strip()


def _secret_key() -> str:
    key = os.environ.get("SUPABASE_SECRET_KEY", "").strip()
    if not key:
        raise UpstreamError("The server is not set up yet: SUPABASE_SECRET_KEY is missing.")
    return key


def _key_headers(key: str) -> dict[str, str]:
    # New keys (sb_publishable_… / sb_secret_…) go only in "apikey"; the older
    # JWT-style anon / service_role keys also go in Authorization.
    headers = {"apikey": key}
    if not key.startswith("sb_"):
        headers["Authorization"] = f"Bearer {key}"
    return headers


# HTTP --------------------------------------------------------------------------

def _error_text(raw: bytes) -> str:
    try:
        data = json.loads(raw or b"{}")
    except ValueError:
        return ""
    if not isinstance(data, dict):
        return ""
    for name in ("message", "msg", "error_description", "error"):
        if data.get(name):
            return str(data[name])
    return ""


def _request(method: str, path: str, headers: dict[str, str], body: bytes | None = None,
             content_type: str | None = None, timeout: float = TIMEOUT) -> object:
    headers = {"Accept": "application/json", "Accept-Encoding": "gzip", **headers}
    if content_type:
        headers["Content-Type"] = content_type
    request = urllib.request.Request(base_url() + path, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - configured URL
            raw = response.read()
            if response.headers.get("Content-Encoding", "").lower() == "gzip":
                raw = gzip.decompress(raw)
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = _error_text(exc.read())
        if exc.code in (401, 403):
            raise AuthError(detail or "Please log in again.") from exc
        if exc.code == 404:
            raise NotFound(detail or "Not found.") from exc
        if exc.code in (400, 413, 422):
            raise ValueError(detail or "Supabase refused the request.") from exc
        logger.warning("Supabase answered %s for %s %s: %s", exc.code, method, path, detail)
        raise UpstreamError("The account server had a problem. Try again.") from exc
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        logger.warning("Supabase not reachable for %s %s: %s", method, path, exc)
        raise UpstreamError("The account server is not reachable.") from exc


def _admin(method: str, path: str, body: bytes | None = None, content_type: str | None = None,
           extra: dict[str, str] | None = None, timeout: float = TIMEOUT) -> object:
    try:
        return _request(method, path, {**_key_headers(_secret_key()), **(extra or {})}, body, content_type, timeout)
    except AuthError as exc:
        logger.error("Supabase refused the server's secret key")
        raise UpstreamError("The server's Supabase key is wrong. Check the Vercel settings.") from exc


def _rows(query: dict[str, str]) -> list[dict]:
    """Every row matching a PostgREST query, a page at a time."""
    items: list[dict] = []
    offset = 0
    while True:
        page = {**query, "limit": str(PAGE_SIZE), "offset": str(offset)}
        page.setdefault("order", "id")
        batch = _admin("GET", f"/rest/v1/{TABLE}?" + urllib.parse.urlencode(page), timeout=BULK_TIMEOUT) or []
        if not isinstance(batch, list):
            raise UpstreamError("The account server answered unexpectedly.")
        items.extend(batch)
        if len(batch) < PAGE_SIZE:
            return items
        offset += PAGE_SIZE


# Visitors -------------------------------------------------------------------------

_token_cache: dict[str, tuple[dict, float]] = {}
_token_lock = threading.Lock()


def verify_user(token: str) -> dict:
    """{'id', 'email', 'name'} for a visitor's Supabase login token."""
    token = (token or "").removeprefix("Bearer ").strip()
    if not token:
        raise AuthError("Please log in first.")
    now = time.monotonic()
    with _token_lock:
        cached = _token_cache.get(token)
        if cached and cached[1] > now:
            return cached[0]
    key = publishable_key() or _secret_key()
    try:
        record = _request("GET", "/auth/v1/user", {"apikey": key, "Authorization": f"Bearer {token}"})
    except (AuthError, NotFound, ValueError) as exc:
        raise AuthError("Please log in again.") from exc
    if not isinstance(record, dict):
        raise UpstreamError("The account server answered unexpectedly.")
    metadata = record.get("user_metadata") or {}
    user = {"id": str(record.get("id", "")), "email": str(record.get("email") or ""),
            "name": str(metadata.get("name") or "")}
    if not RECORD_ID.fullmatch(user["id"]):
        raise AuthError("Please log in again.")
    with _token_lock:
        if len(_token_cache) > 1000:
            _token_cache.clear()
        _token_cache[token] = (user, now + TOKEN_CACHE_SECONDS)
    return user


# The team's examples, cached between requests on a warm server -------------------------

_examples: dict[str, dict] = {}
_state = {"latest": "", "loaded_at": 0.0}
_examples_lock = threading.Lock()
_EXAMPLE_FIELDS = "id,label,kind,owner,frames,updated_at,clip_path,aspect:gate->>aspect,pos:gate->>pos"


def _to_example(record: dict) -> dict | None:
    try:
        frames = np.asarray(record["frames"], dtype=np.float32)
    except (KeyError, TypeError, ValueError):
        return None
    if frames.ndim != 2 or frames.shape[1] != 278 or len(frames) < 4:
        return None
    try:
        aspect = float(record["aspect"]) if record.get("aspect") not in (None, "") else None
    except (TypeError, ValueError):
        aspect = None
    return {"id": str(record["id"]), "label": record["label"], "kind": record.get("kind") or "isl_variant",
            "owner": str(record.get("owner") or ""), "frames": frames, "updated": record.get("updated_at") or "",
            "clip_path": record.get("clip_path") or None, "aspect": aspect, "pos": record.get("pos") or None}


def team_examples() -> list[dict]:
    """Every example from every account, kept in sync without reloading everything each time."""
    with _examples_lock:
        now = time.monotonic()
        if not _examples or now - _state["loaded_at"] > FULL_RELOAD_SECONDS:
            records = _rows({"select": _EXAMPLE_FIELDS})
            _examples.clear()
            _state["loaded_at"] = now
        else:
            records = _rows({"select": _EXAMPLE_FIELDS, "updated_at": f"gte.{_state['latest']}"})
            # Pick up examples deleted elsewhere (another server instance or the dashboard).
            ids = {str(item["id"]) for item in _rows({"select": "id"})}
            for gone in set(_examples) - ids:
                _examples.pop(gone, None)
        for record in records:
            example = _to_example(record)
            if example:
                _examples[example["id"]] = example
                _state["latest"] = max(_state["latest"], example["updated"])
        return list(_examples.values())


def _forget(record_id: str) -> None:
    with _examples_lock:
        _examples.pop(record_id, None)


def own_examples(user_id: str) -> list[dict]:
    """The caller's examples without the frames (for the 'Your signs' list)."""
    if not RECORD_ID.fullmatch(user_id or ""):
        raise AuthError("Please log in again.")
    rows = _rows({"select": "id,label,kind,gate,created_at", "owner": f"eq.{user_id}", "order": "created_at,id"})
    return [{**row, "id": str(row["id"]), "created": row.get("created_at")} for row in rows]


def own_frames(user_id: str) -> list[dict]:
    return [example for example in team_examples() if example["owner"] == user_id]


def _upload_clip(owner: str, label: str, clip: bytes, clip_type: str) -> str:
    extension = "mp4" if "mp4" in clip_type else "webm"
    path = f"{owner}/{label}/{int(time.time())}_{uuid.uuid4().hex[:8]}.{extension}"
    _admin("POST", f"/storage/v1/object/{BUCKET}/{path}", body=clip,
           content_type="video/mp4" if extension == "mp4" else "video/webm")
    return path


def _remove_clip(path: str) -> None:
    try:
        _admin("DELETE", f"/storage/v1/object/{BUCKET}/{urllib.parse.quote(path)}")
    except (UpstreamError, NotFound, ValueError) as exc:  # the row is what matters; a stray file is harmless
        logger.warning("Could not delete clip %s: %s", path, exc)


def create_example(user: dict, label: str, kind: str, frames: list[list[float]], gate: dict,
                   clip: bytes, clip_type: str) -> dict:
    clip_path = _upload_clip(user["id"], label, clip, clip_type) if clip else None
    row = {"owner": user["id"], "owner_email": user["email"], "label": label, "kind": kind,
           "frames": frames, "gate": gate, "clip_path": clip_path}
    try:
        created = _admin("POST", f"/rest/v1/{TABLE}", body=json.dumps(row, separators=(",", ":")).encode("utf-8"),
                         content_type="application/json", extra={"Prefer": "return=representation"})
    except Exception:
        if clip_path:
            _remove_clip(clip_path)
        raise
    record = created[0] if isinstance(created, list) and created else {}
    record = {**record, "id": str(record.get("id", ""))}
    example = _to_example({**record, "frames": frames})
    if example:
        with _examples_lock:
            if _examples:  # only add to a loaded cache; an empty one reloads everything anyway
                _examples[example["id"]] = example
    return record


def delete_example(user_id: str, record_id: str) -> None:
    if not RECORD_ID.fullmatch(record_id or "") or not RECORD_ID.fullmatch(user_id or ""):
        raise NotFound("That example no longer exists.")
    query = urllib.parse.urlencode({"id": f"eq.{record_id}", "owner": f"eq.{user_id}", "select": "id,clip_path"})
    deleted = _admin("DELETE", f"/rest/v1/{TABLE}?{query}", extra={"Prefer": "return=representation"})
    if not deleted:
        raise NotFound("That example no longer exists.")
    _forget(record_id)
    clip_path = deleted[0].get("clip_path") if isinstance(deleted, list) else None
    if clip_path:
        _remove_clip(clip_path)


def signed_clip_url(clip_path: str, expires_seconds: int = 600) -> str:
    """A short-lived link to a clip in the private bucket (the browser plays it directly)."""
    body = json.dumps({"expiresIn": expires_seconds}).encode("utf-8")
    quoted = "/".join(urllib.parse.quote(part) for part in clip_path.split("/"))
    data = _admin("POST", f"/storage/v1/object/sign/{BUCKET}/{quoted}", body=body, content_type="application/json")
    signed = data.get("signedURL") if isinstance(data, dict) else None
    if not signed:
        raise UpstreamError("Could not prepare the video link.")
    return base_url() + "/storage/v1" + signed


def describe_key(key: str) -> str:
    """What kind of key this looks like, without revealing it."""
    key = (key or "").strip()
    if not key:
        return "empty (nothing was pasted)"
    if key.startswith("sb_secret_"):
        return f"a secret key, {len(key)} characters, starting {key[:13]}..."
    if key.startswith("sb_publishable_"):
        return f"a PUBLISHABLE key ({key[:18]}...), not a secret key"
    if key.startswith("eyJ"):
        return f"a legacy JWT key, {len(key)} characters (works if it is the service_role one)"
    return f"not a Supabase key: {len(key)} characters starting {key[:6]!r}"


def check_secret_key() -> None:
    """Fail early with a clear message when the secret key does not belong to SUPABASE_URL."""
    key = os.environ.get("SUPABASE_SECRET_KEY", "")
    host = base_url().split("//", 1)[-1]
    print(f"Key looks like {describe_key(key)}; checking it against {host} ...")
    try:
        _admin("GET", f"/rest/v1/{TABLE}?select=id&limit=1")
    except UpstreamError as exc:
        raise UpstreamError(
            f"{host} refused this key. Open THAT project in Supabase (its address must be {host}), "
            "go to Project Settings -> API Keys -> Secret keys, and copy the sb_secret_... key from there. "
            "A key from another project (for example one Vercel created) will not work."
        ) from exc
    print("Key accepted.")


def load_secret_key(key_file: str | None = None) -> None:
    """Put the secret key into the environment: from a file, or typed at a hidden prompt."""
    import getpass

    if os.environ.get("SUPABASE_SECRET_KEY"):
        return
    if key_file:
        os.environ["SUPABASE_SECRET_KEY"] = Path(key_file).read_text("utf-8").strip().strip('"').strip()
        return
    host = base_url().split("//", 1)[-1]
    os.environ["SUPABASE_SECRET_KEY"] = getpass.getpass(f"Secret key of the Supabase project {host} (sb_secret_..., hidden): ").strip()


def warm_up() -> None:
    """Load the team's examples in the background right after a cold start."""
    if not os.environ.get("SUPABASE_URL") or not os.environ.get("SUPABASE_SECRET_KEY"):
        return

    def load() -> None:
        try:
            team_examples()
        except Exception as exc:  # noqa: BLE001 - the next request simply loads again
            logger.warning("Warm-up load failed: %s", exc)

    threading.Thread(target=load, name="warm-up", daemon=True).start()


def keep_alive() -> int:
    """A tiny query so the free Supabase project counts as active (called by the daily Vercel cron)."""
    return len(_admin("GET", f"/rest/v1/{TABLE}?select=id&limit=1") or [])
