"""Rename a sign in Supabase so examples pool together ("thankyou" -> "thank_you").

  python cloud/rename_sign.py thankyou "thank you"            # everyone's examples
  python cloud/rename_sign.py thankyou "thank you" --email me@example.com   # one account only

Asks for the Supabase secret key (typed by you, never stored).
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "api"))

import _core as core  # noqa: E402

DEFAULT_URL = "https://ougnrebgjikgpvyxzggv.supabase.co"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("old")
    parser.add_argument("new")
    parser.add_argument("--email", help="only this account's examples")
    parser.add_argument("--url", default=os.environ.get("SUPABASE_URL") or DEFAULT_URL)
    args = parser.parse_args()
    old, new = core.label_key(args.old), core.label_key(args.new)

    import _supabase as store

    os.environ["SUPABASE_URL"] = args.url
    if not os.environ.get("SUPABASE_SECRET_KEY"):
        os.environ["SUPABASE_SECRET_KEY"] = getpass.getpass("Supabase secret key (sb_secret_..., hidden as you type): ").strip()
    query = {"label": f"eq.{old}", "select": "id"}
    if args.email:
        from import_old_signs import find_user

        query["owner"] = f"eq.{find_user(args.email)['id']}"
    rows = store._rows(query)
    if not rows:
        raise SystemExit(f"No examples named {core.readable(old)}.")
    print(f"Renaming {len(rows)} examples: {core.readable(old)} -> {core.readable(new)}")
    body = json.dumps({"label": new}).encode("utf-8")
    store._admin("PATCH", f"/rest/v1/{store.TABLE}?" + urllib.parse.urlencode({k: v for k, v in query.items() if k != "select"}),
                 body=body, content_type="application/json")
    print("Done. The website picks the change up within a few minutes.")


if __name__ == "__main__":
    main()
