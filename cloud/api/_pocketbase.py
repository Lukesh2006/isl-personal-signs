"""Talking to the hosted PocketBase: logins, and the team's sign examples.

Two kinds of access:

* A visitor's own PocketBase login token, checked with ``users/auth-refresh``.
  It only tells us who is calling.
* A server-only superuser login (``PB_SUPERUSER_EMAIL`` / ``PB_SUPERUSER_PASSWORD``)
  used to read every example for recognition and to save new ones after the
  reliability gate. Visitors never see this login; the collection's own rules
  let people list only their own examples.
"""

from __future__ import annotations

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

import numpy as np

logger = logging.getLogger(__name__)

COLLECTION = "sign_examples"
USERS = "users"
PAGE_SIZE = 500
TIMEOUT = 15
TOKEN_CACHE_SECONDS = 60
SUPERUSER_TOKEN_SECONDS = 30 * 60
FULL_RELOAD_SECONDS = 10 * 60
RECORD_ID = re.compile(r"^[A-Za-z0-9_]{1,32}$")


class AuthError(Exception):
    """The visitor's login is missing or no longer valid (HTTP 401)."""


class UpstreamError(Exception):
    """PocketBase is not reachable or answered unexpectedly (HTTP 503)."""


class NotFound(Exception):
    """The record does not exist or belongs to someone else (HTTP 404)."""


def base_url() -> str:
    url = os.environ.get("PB_URL", "").strip().rstrip("/")
    if not url:
        raise UpstreamError("The server is not set up yet: PB_URL is missing.")
    return url


# HTTP --------------------------------------------------------------------------

def _request(method: str, path: str, token: str | None = None, body: bytes | None = None,
             content_type: str | None = None) -> dict:
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = token
    if content_type:
        headers["Content-Type"] = content_type
    request = urllib.request.Request(base_url() + path, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:  # noqa: S310 - configured URL
            raw = response.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = json.loads(exc.read() or b"{}").get("message", "")
        except ValueError:
            pass
        if exc.code in (401, 403):
            raise AuthError(detail or "Please log in again.") from exc
        if exc.code == 404:
            raise NotFound(detail or "Not found.") from exc
        if exc.code == 400:
            raise ValueError(detail or "PocketBase refused the request.") from exc
        logger.warning("PocketBase answered %s for %s %s: %s", exc.code, method, path, detail)
        raise UpstreamError("The account server had a problem. Try again.") from exc
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        logger.warning("PocketBase not reachable for %s %s: %s", method, path, exc)
        raise UpstreamError("The account server is not reachable.") from exc


def _json_body(data: dict) -> tuple[bytes, str]:
    return json.dumps(data).encode("utf-8"), "application/json"


def _multipart(fields: dict[str, str], file_field: str | None = None, file_name: str = "",
               file_bytes: bytes = b"", file_type: str = "application/octet-stream") -> tuple[bytes, str]:
    boundary = "----signs" + uuid.uuid4().hex
    parts: list[bytes] = []
    for name, value in fields.items():
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'.encode() + value.encode("utf-8") + b"\r\n"
        )
    if file_field and file_bytes:
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{file_field}"; filename="{file_name}"\r\n'
            f"Content-Type: {file_type}\r\n\r\n".encode() + file_bytes + b"\r\n"
        )
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


# Visitors -------------------------------------------------------------------------

_token_cache: dict[str, tuple[dict, float]] = {}
_token_lock = threading.Lock()


def verify_user(token: str) -> dict:
    """{'id', 'email', 'name'} for a visitor's PocketBase login token."""
    token = (token or "").removeprefix("Bearer ").strip()
    if not token:
        raise AuthError("Please log in first.")
    now = time.monotonic()
    with _token_lock:
        cached = _token_cache.get(token)
        if cached and cached[1] > now:
            return cached[0]
    try:
        record = _request("POST", f"/api/collections/{USERS}/auth-refresh", token=token)["record"]
    except (AuthError, NotFound, ValueError) as exc:
        raise AuthError("Please log in again.") from exc
    except KeyError as exc:
        raise UpstreamError("The account server answered unexpectedly.") from exc
    user = {"id": str(record.get("id", "")), "email": str(record.get("email") or ""), "name": str(record.get("name") or "")}
    if not RECORD_ID.fullmatch(user["id"]):
        raise AuthError("Please log in again.")
    with _token_lock:
        if len(_token_cache) > 1000:
            _token_cache.clear()
        _token_cache[token] = (user, now + TOKEN_CACHE_SECONDS)
    return user


# Server login -----------------------------------------------------------------------

_superuser = {"token": "", "until": 0.0}
_superuser_lock = threading.Lock()


def _superuser_token(force: bool = False) -> str:
    with _superuser_lock:
        if not force and _superuser["token"] and _superuser["until"] > time.monotonic():
            return _superuser["token"]
        email = os.environ.get("PB_SUPERUSER_EMAIL", "").strip()
        password = os.environ.get("PB_SUPERUSER_PASSWORD", "")
        if not email or not password:
            raise UpstreamError("The server is not set up yet: PB_SUPERUSER_EMAIL / PB_SUPERUSER_PASSWORD are missing.")
        body, kind = _json_body({"identity": email, "password": password})
        try:
            token = _request("POST", "/api/collections/_superusers/auth-with-password", body=body, content_type=kind)["token"]
        except (AuthError, ValueError, KeyError) as exc:
            logger.error("The server's PocketBase superuser login was refused")
            raise UpstreamError("The server's PocketBase login is wrong. Check the Vercel settings.") from exc
        _superuser.update(token=token, until=time.monotonic() + SUPERUSER_TOKEN_SECONDS)
        return token


def _admin(method: str, path: str, body: bytes | None = None, content_type: str | None = None) -> dict:
    try:
        return _request(method, path, token=_superuser_token(), body=body, content_type=content_type)
    except AuthError:
        # The saved token expired early (e.g. PocketBase restarted with new keys): log in once more.
        return _request(method, path, token=_superuser_token(force=True), body=body, content_type=content_type)


def _list(filter_text: str = "", fields: str = "", sort: str = "") -> list[dict]:
    items: list[dict] = []
    page = 1
    while True:
        query = {"page": str(page), "perPage": str(PAGE_SIZE), "skipTotal": "1"}
        if filter_text:
            query["filter"] = filter_text
        if fields:
            query["fields"] = fields
        if sort:
            query["sort"] = sort
        data = _admin("GET", f"/api/collections/{COLLECTION}/records?" + urllib.parse.urlencode(query))
        batch = data.get("items") or []
        items.extend(batch)
        if len(batch) < PAGE_SIZE:
            return items
        page += 1


# The team's examples, cached between requests on a warm server -------------------------

_examples: dict[str, dict] = {}
_state = {"latest": "", "loaded_at": 0.0}
_examples_lock = threading.Lock()
_EXAMPLE_FIELDS = "id,label,kind,owner,frames,updated"


def _to_example(record: dict) -> dict | None:
    try:
        frames = np.asarray(record["frames"], dtype=np.float32)
    except (KeyError, TypeError, ValueError):
        return None
    if frames.ndim != 2 or frames.shape[1] != 278 or len(frames) < 4:
        return None
    return {"id": record["id"], "label": record["label"], "kind": record.get("kind") or "isl_variant",
            "owner": record.get("owner") or "", "frames": frames, "updated": record.get("updated") or ""}


def team_examples() -> list[dict]:
    """Every example from every account, kept in sync without reloading everything each time."""
    with _examples_lock:
        now = time.monotonic()
        if not _examples or now - _state["loaded_at"] > FULL_RELOAD_SECONDS:
            records = _list(fields=_EXAMPLE_FIELDS)
            _examples.clear()
            _state["loaded_at"] = now
        else:
            records = _list(filter_text=f'updated >= "{_state["latest"]}"', fields=_EXAMPLE_FIELDS)
            # Pick up examples deleted elsewhere (another server instance or the admin page).
            ids = {item["id"] for item in _list(fields="id")}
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
    return _list(filter_text=f'owner = "{user_id}"', fields="id,label,kind,gate,created", sort="created")


def own_frames(user_id: str) -> list[dict]:
    return [example for example in team_examples() if example["owner"] == user_id]


def create_example(user: dict, label: str, kind: str, frames: list[list[float]], gate: dict,
                   clip: bytes, clip_type: str) -> dict:
    extension = "mp4" if "mp4" in clip_type else "webm"
    body, content_type = _multipart(
        {
            "owner": user["id"],
            "owner_email": user["email"],
            "label": label,
            "kind": kind,
            "frames": json.dumps(frames, separators=(",", ":")),
            "gate": json.dumps(gate, separators=(",", ":")),
        },
        file_field="clip" if clip else None,
        file_name=f"{label}_{int(time.time())}.{extension}",
        file_bytes=clip,
        file_type="video/mp4" if extension == "mp4" else "video/webm",
    )
    record = _admin("POST", f"/api/collections/{COLLECTION}/records", body=body, content_type=content_type)
    example = _to_example({**record, "frames": frames})
    if example:
        with _examples_lock:
            if _examples:  # only add to a loaded cache; an empty one reloads everything anyway
                _examples[example["id"]] = example
    return record


def delete_example(user_id: str, record_id: str) -> None:
    if not RECORD_ID.fullmatch(record_id or ""):
        raise NotFound("That example no longer exists.")
    record = _admin("GET", f"/api/collections/{COLLECTION}/records/{record_id}?fields=id,owner")
    if record.get("owner") != user_id:
        raise NotFound("That example no longer exists.")
    _admin("DELETE", f"/api/collections/{COLLECTION}/records/{record_id}")
    _forget(record_id)
