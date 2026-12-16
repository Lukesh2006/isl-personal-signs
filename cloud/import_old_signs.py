"""Copy signs taught with the old engine (laptop / pendrive) into a cloud account.

The old engine keeps each clip as <sign>/<id>.webm plus <id>.json holding its
16-frame features. This uploads both to Supabase under one account, exactly as
if that person had taught them on the website. Running it twice is safe: clips
already imported are skipped.

The account must exist first (sign up on the website). The script asks for the
Supabase secret key; type it yourself, it is not saved anywhere.

  python cloud/import_old_signs.py data/training_samples/default you@example.com
  python cloud/import_old_signs.py /var/lib/personal-signs/data/training_samples/<id> you@example.com --dry-run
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
import _supabase as store  # noqa: E402

DEFAULT_URL = "https://ougnrebgjikgpvyxzggv.supabase.co"


def find_user(email: str) -> dict:
    page = 1
    while True:
        query = urllib.parse.urlencode({"page": page, "per_page": 200})
        data = store._admin("GET", f"/auth/v1/admin/users?{query}")
        users = data.get("users", []) if isinstance(data, dict) else []
        for user in users:
            if (user.get("email") or "").lower() == email.lower():
                name = (user.get("user_metadata") or {}).get("name") or ""
                return {"id": user["id"], "email": user["email"], "name": name}
        if len(users) < 200:
            raise SystemExit(f"No account for {email} yet. Sign up on the website first, then run this again.")
        page += 1


def old_clips(folder: Path):
    for sign_dir in sorted(p for p in folder.iterdir() if p.is_dir() and not p.name.startswith(".")):
        meta = json.loads((sign_dir / "_label.json").read_text("utf-8")) if (sign_dir / "_label.json").exists() else {}
        label = core.label_key(meta.get("label") or sign_dir.name)
        kind = meta.get("kind") if meta.get("kind") in core.KINDS else core.DEFAULT_KIND
        for clip in sorted(list(sign_dir.glob("*.webm")) + list(sign_dir.glob("*.mp4"))):
            features = clip.with_suffix(".json")
            record = json.loads(features.read_text("utf-8")) if features.exists() else {}
            yield label, kind, clip, record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path, help="the old engine's folder for one person (holds one folder per sign)")
    parser.add_argument("email", help="the cloud account to file the signs under")
    parser.add_argument("--url", default=os.environ.get("SUPABASE_URL") or DEFAULT_URL)
    parser.add_argument("--key-file", help="a text file holding the secret key (instead of the hidden prompt)")
    parser.add_argument("--dry-run", action="store_true", help="only list what would be imported")
    args = parser.parse_args()

    clips = list(old_clips(args.folder))
    print(f"Found {len(clips)} clips in {args.folder}")
    os.environ["SUPABASE_URL"] = args.url
    user, done = {"id": "", "email": args.email}, set()
    if not args.dry_run:
        store.load_secret_key(args.key_file)
        store.check_secret_key()
        user = find_user(args.email)
        print(f"Account: {user['email']} ({user['id']})")
        done = {str((row.get("gate") or {}).get("imported_from")) for row in store.own_examples(user["id"])}

    added = skipped = failed = 0
    for label, kind, clip, record in clips:
        source = f"{args.folder.name}/{clip.parent.name}/{clip.name}"
        if source in done:
            skipped += 1
            continue
        sequence = record.get("sequence")
        if not sequence:
            try:  # features not cached yet: extract them with the old engine (needs mediapipe + models)
                from personal_signs.engine import extract_sequence
                sequence = extract_sequence(clip.read_bytes())
            except Exception as exc:  # noqa: BLE001
                print(f"  skip {source}: no saved features and could not extract them ({exc})")
                failed += 1
                continue
        try:
            frames = core.parse_frames(sequence, core.FRAME_COUNT)
        except ValueError as exc:
            print(f"  skip {source}: {exc}")
            failed += 1
            continue
        rounded = [[round(float(v), 5) for v in row] for row in frames.tolist()]
        gate = {**(record.get("gate") or {}), "imported_from": source}
        if args.dry_run:
            print(f"  would add {label:<14} {clip.name}")
            added += 1
            continue
        clip_type = "video/mp4" if clip.suffix == ".mp4" else "video/webm"
        store.create_example(user, label, kind, rounded, gate, clip.read_bytes(), clip_type)
        print(f"  added {label:<14} {clip.name}")
        added += 1

    verb = "would add" if args.dry_run else "added"
    print(f"Done: {verb} {added}, already there {skipped}, skipped {failed}.")


if __name__ == "__main__":
    main()
