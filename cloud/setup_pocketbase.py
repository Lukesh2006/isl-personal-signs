"""Create (or update) the `sign_examples` collection in your hosted PocketBase.

Run it once on your own computer after creating the PocketBase instance:

    python cloud/setup_pocketbase.py https://YOUR-INSTANCE.pockethost.io you@example.com

It asks for your PocketBase superuser password (typed by you, never stored).
Needs PocketBase v0.23 or newer. Uses only the Python standard library.
"""

from __future__ import annotations

import getpass
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

COLLECTION = "sign_examples"


def call(base: str, method: str, path: str, token: str | None = None, body: dict | None = None) -> dict:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = token
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(base + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310 - URL given by the user
            raw = response.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")
        raise SystemExit(f"PocketBase answered {exc.code} for {method} {path}:\n{detail}") from exc


def collection_body(users_id: str) -> dict:
    owner_only = "owner = @request.auth.id"
    return {
        "name": COLLECTION,
        "type": "base",
        # People can list and view only their own examples. Saving and deleting go
        # through the website's server (it runs the quality check), so they are
        # superuser-only here.
        "listRule": owner_only,
        "viewRule": owner_only,
        "createRule": None,
        "updateRule": None,
        "deleteRule": None,
        "fields": [
            {"name": "owner", "type": "relation", "required": True, "collectionId": users_id,
             "cascadeDelete": True, "maxSelect": 1},
            {"name": "owner_email", "type": "text", "max": 200},
            {"name": "label", "type": "text", "required": True, "max": 60},
            {"name": "kind", "type": "select", "required": True, "maxSelect": 1,
             "values": ["isl_variant", "custom_gesture"]},
            {"name": "frames", "type": "json", "required": True, "maxSize": 2_000_000},
            {"name": "gate", "type": "json", "maxSize": 200_000},
            {"name": "clip", "type": "file", "maxSelect": 1, "maxSize": 10_485_760, "protected": True},
            {"name": "created", "type": "autodate", "onCreate": True, "onUpdate": False},
            {"name": "updated", "type": "autodate", "onCreate": True, "onUpdate": True},
        ],
        "indexes": [
            f"CREATE INDEX idx_{COLLECTION}_owner ON {COLLECTION} (owner)",
            f"CREATE INDEX idx_{COLLECTION}_label ON {COLLECTION} (label)",
            f"CREATE INDEX idx_{COLLECTION}_updated ON {COLLECTION} (updated)",
        ],
    }


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    base = sys.argv[1].rstrip("/")
    email = sys.argv[2]
    password = getpass.getpass(f"PocketBase superuser password for {email}: ")

    token = call(base, "POST", "/api/collections/_superusers/auth-with-password",
                 body={"identity": email, "password": password})["token"]
    users = call(base, "GET", "/api/collections/users", token)
    names = {field.get("name") for field in users.get("fields", [])}
    if "name" not in names:
        users["fields"].append({"name": "name", "type": "text", "max": 255})
        call(base, "PATCH", "/api/collections/users", token, {"fields": users["fields"]})
        print("Added a 'name' field to users.")

    body = collection_body(users["id"])
    existing = call(base, "GET", "/api/collections?perPage=200&filter=" + urllib.parse.quote(f'name="{COLLECTION}"'), token)
    if existing.get("items"):
        call(base, "PATCH", f"/api/collections/{COLLECTION}", token, body)
        print(f"Updated the '{COLLECTION}' collection.")
    else:
        call(base, "POST", "/api/collections", token, body)
        print(f"Created the '{COLLECTION}' collection.")

    signup = users.get("createRule")
    print("Sign-up is", "open to anyone with the link." if signup == "" else f"restricted (createRule = {signup!r}).")
    print("Done. Next: add PB_URL, PB_SUPERUSER_EMAIL and PB_SUPERUSER_PASSWORD in Vercel (see docs/cloud-hosting.md).")


if __name__ == "__main__":
    main()
