"""Turn INCLUDE dataset videos into a shared "ISL reference" vocabulary.

INCLUDE (Sridhar et al., ACM MM 2020, CC-BY-4.0, https://zenodo.org/records/4010759)
holds about 9 videos per sign by several signers, sorted as
<root>/<Category>/<NN. Sign name>/<video>.MOV.

Two steps, so the slow part runs once:

  1. extract  - MediaPipe features (16 frames) for every video of the chosen
                categories, saved as <out>/<label>/<video>.json with the video's
                shape and a quality check. Resumes where it stopped.
  2. upload   - puts the good examples into Supabase under one account (created
                if missing, with a random password nobody needs). The most typical
                few videos of each sign are re-encoded small and attached as clips,
                so "Show a sign" can play them; the rest carry only the numbers.

  python cloud/import_include.py extract --root ".../references/include" --categories Greetings Pronouns People Adjectives
  python cloud/import_include.py upload --email isl.reference@signbridgeco.xyz --clips-per-sign 2 [--dry-run]
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "api"))
sys.path.insert(0, str(HERE.parent / "src"))

import _core as core  # noqa: E402

DEFAULT_OUT = HERE.parent / "data" / "include_features"
DEFAULT_URL = "https://ougnrebgjikgpvyxzggv.supabase.co"
VIDEO_TYPES = ("*.MOV", "*.mov", "*.mp4", "*.MP4", "*.webm")
MAX_WIDTH = 640  # MediaPipe does not need 1080p; smaller frames decode and track faster


# Extract -------------------------------------------------------------------------

def sign_label(folder_name: str) -> str:
    name = re.sub(r"^\d+\.\s*", "", folder_name)          # "48. Hello" -> "Hello"
    name = name.replace("(", " ").replace(")", " ")        # "you (plural)" -> "you plural"
    return core.label_key(re.sub(r"\s+", " ", name).strip())


def decode_frames(path: Path) -> tuple[list, float]:
    """Every frame of a video (BGR, scaled to MAX_WIDTH) and its width / height."""
    import cv2

    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise ValueError("cannot open")
    frames = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if frame.shape[1] > MAX_WIDTH:
            scale = MAX_WIDTH / frame.shape[1]
            frame = cv2.resize(frame, (MAX_WIDTH, int(frame.shape[0] * scale)), interpolation=cv2.INTER_AREA)
        frames.append(frame)
        if len(frames) > 900:
            break
    cap.release()
    if len(frames) < 4:
        raise ValueError("too few frames")
    # Phone videos may carry a rotation flag; trust the decoded frame's shape.
    height, width = frames[0].shape[:2]
    return frames, float(width / height)


def even_indices(start: int, end: int, count: int) -> list[int]:
    return sorted(set(np.linspace(start, end, count).astype(int).tolist()))


def extract_sequence(engine, frames: list, indices: list[int]) -> list[list[float]]:
    features = list(engine._extract_executor().map(engine._features_for_frame, [frames[i] for i in indices]))
    return [[round(float(v), 5) for v in row] for row in features]


def extract(args) -> None:
    from personal_signs import engine

    root = Path(args.root)
    out = Path(args.out)
    categories = args.categories or [p.name for p in root.iterdir() if p.is_dir()]
    jobs = []
    for category in categories:
        folder = root / category
        if not folder.is_dir():
            print(f"!! no such category folder: {folder}")
            continue
        for sign_dir in sorted(p for p in folder.iterdir() if p.is_dir()):
            label = sign_label(sign_dir.name)
            videos = sorted({p.resolve() for pattern in VIDEO_TYPES for p in sign_dir.glob(pattern)})
            jobs.append((category, sign_dir, label, videos))
    total_videos = sum(len(v) for *_, v in jobs)
    print(f"{len(jobs)} signs, {total_videos} videos in {', '.join(categories)}")

    engine.warm_up_extractors()
    done = skipped = failed = 0
    started = time.time()
    for category, sign_dir, label, videos in jobs:
        target = out / label
        target.mkdir(parents=True, exist_ok=True)
        (target / "_label.json").write_text(json.dumps({"label": label, "kind": "isl_variant", "category": category,
                                                        "source": "INCLUDE", "licence": "CC-BY-4.0"}), "utf-8")
        for video in videos:
            record_path = target / (video.stem + ".json")
            if record_path.exists() and json.loads(record_path.read_text("utf-8")).get("pass") == 2:
                skipped += 1
                continue
            try:
                frames, aspect = decode_frames(video)
                total = len(frames)
                # Pass 1: the whole video. Pass 2: the same number of frames inside the part
                # where the hands are up, so a long rest at either end does not eat the samples.
                indices = even_indices(0, total - 1, core.FRAME_COUNT)
                sequence = extract_sequence(engine, frames, indices)
                start, end = core.active_span(np.asarray(sequence, dtype=np.float32))
                window = [indices[start], indices[min(end, len(indices)) - 1]]
                if (start, end) != (0, len(indices)):
                    step = max(1, (total - 1) // (core.FRAME_COUNT - 1))
                    first, last = max(0, window[0] - step), min(total - 1, window[1] + step)
                    sequence = extract_sequence(engine, frames, even_indices(first, last, core.FRAME_COUNT))
                    window = [first, last]
                signals = core.signal_diagnostics(np.asarray(sequence, dtype=np.float32))
                count = max(signals["frames_analyzed"], 1)
                reasons = []
                if signals["hands_frames"] / count < core.MIN_HANDS_RATIO:
                    reasons.append("hands")
                if signals["body_frames"] / count < core.MIN_BODY_RATIO:
                    reasons.append("body")
                if signals["motion_score"] < core.MIN_MOTION:
                    reasons.append("motion")
                record = {"sequence": sequence, "aspect": aspect, "video": str(video.relative_to(root)).replace("\\", "/"),
                          "frames_total": total, "active_window": window, "pass": 2, "signals": signals,
                          "ok": not reasons, "rejected_for": reasons, "source": "INCLUDE", "licence": "CC-BY-4.0",
                          "created_at": time.time()}
                record_path.write_text(json.dumps(record, separators=(",", ":")), "utf-8")
                done += 1
            except Exception as exc:  # noqa: BLE001 - keep going, report at the end
                failed += 1
                print(f"   failed {video.name}: {exc}")
            if (done + failed) % 10 == 0:
                rate = (time.time() - started) / max(done + failed, 1)
                left = total_videos - done - failed - skipped
                print(f"   {done + skipped + failed}/{total_videos} ({label}) ~{left * rate / 60:.0f} min left", flush=True)
    engine.shutdown_extractors()
    print(f"Done: extracted {done}, already had {skipped}, failed {failed}. Features in {out}")


# Upload --------------------------------------------------------------------------

def load_features(out: Path, only_source: str | None = None) -> dict[str, list[dict]]:
    """Good examples per sign; `only_source` keeps one dataset's folders (the _label.json "source")."""
    signs: dict[str, list[dict]] = {}
    for sign_dir in sorted(p for p in out.iterdir() if p.is_dir()):
        meta = json.loads((sign_dir / "_label.json").read_text("utf-8")) if (sign_dir / "_label.json").exists() else {}
        label = meta.get("label") or sign_dir.name
        dataset = meta.get("source") or "INCLUDE"
        if only_source and dataset != only_source:
            continue
        for record_path in sorted(p for p in sign_dir.glob("*.json") if not p.name.startswith("_")):
            record = json.loads(record_path.read_text("utf-8"))
            if not record.get("ok"):
                continue
            signs.setdefault(label, []).append({"label": label, "kind": meta.get("kind") or core.DEFAULT_KIND,
                                                "frames": np.asarray(record["sequence"], dtype=np.float32),
                                                "aspect": record.get("aspect"), "video": record.get("video"),
                                                "signals": record.get("signals"), "stem": record_path.stem, "owner": "include",
                                                "source": dataset, "licence": meta.get("licence") or "CC-BY-4.0"})
    return signs


def ffmpeg_path() -> str | None:
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return None


def small_clip(source: Path, ffmpeg: str) -> bytes | None:
    """Re-encode a dataset video to a small MP4 (480p, no sound) that browsers can play."""
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / "clip.mp4"
        command = [ffmpeg, "-y", "-loglevel", "error", "-i", str(source), "-vf", "scale=-2:480", "-an",
                   "-c:v", "libx264", "-preset", "veryfast", "-crf", "28", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(target)]
        try:
            subprocess.run(command, check=True, timeout=180)
        except (subprocess.SubprocessError, OSError) as exc:
            print(f"   could not re-encode {source.name}: {exc}")
            return None
        data = target.read_bytes()
        return data if len(data) <= 10 * 1024 * 1024 else None


def typical_order(items: list[dict]) -> list[dict]:
    """Examples sorted from most typical (smallest total distance to the others) to least."""
    pool = items[:16]
    totals = [sum(core.sequence_distance(a, b) for j, b in enumerate(pool) if j != i) for i, a in enumerate(pool)]
    ranked = [pool[i] for i in np.argsort(totals)]
    return ranked + items[16:]


def ensure_account(email: str, name: str):
    import _supabase as store
    from import_old_signs import find_user

    try:
        return find_user(email)
    except SystemExit:
        pass
    body = json.dumps({"email": email, "password": secrets.token_urlsafe(24), "email_confirm": True,
                       "user_metadata": {"name": name}}).encode("utf-8")
    created = store._admin("POST", "/auth/v1/admin/users", body=body, content_type="application/json")
    print(f"Created account {email} (random password; nobody needs to log in as it).")
    return {"id": created["id"], "email": email, "name": name}


def upload(args) -> None:
    import _supabase as store

    signs = load_features(Path(args.features), getattr(args, "only_source", None))
    total = sum(len(v) for v in signs.values())
    print(f"{len(signs)} signs, {total} good examples to consider")
    root = Path(args.root) if args.root else None
    ffmpeg = ffmpeg_path()
    if args.clips_per_sign and not ffmpeg:
        print("!! imageio-ffmpeg is not installed, so no clips will be attached (pip install imageio-ffmpeg)")
    if args.dry_run:
        for label, items in signs.items():
            print(f"   {core.readable(label):22s} {len(items)} examples, {min(args.clips_per_sign, len(items))} with a clip")
        return

    os.environ["SUPABASE_URL"] = args.url
    store.load_secret_key(args.key_file)
    store.check_secret_key()
    user = ensure_account(args.email, "ISL reference (INCLUDE)")
    print(f"Account: {user['email']} ({user['id']})")
    done = {str((row.get("gate") or {}).get("imported_from")) for row in store.own_examples(user["id"])}

    added = skipped = 0
    for label, items in signs.items():
        ordered = typical_order(items)
        for rank, item in enumerate(ordered):
            source = f"{item['source']}/" + (item["video"] or item["stem"])
            if source in done:
                skipped += 1
                continue
            clip = b""
            if rank < args.clips_per_sign and ffmpeg and root and item["video"]:
                clip = small_clip(root / item["video"], ffmpeg) or b""
            gate = {"decision": "accepted", "reasons": [], "checks": item["signals"], "imported_from": source,
                    "aspect": item["aspect"], "source": item["source"], "licence": item["licence"], "typical_rank": rank}
            frames = [[round(float(v), 5) for v in row] for row in item["frames"].tolist()]
            store.create_example(user, label, item["kind"], frames, gate, clip, "video/mp4")
            added += 1
        print(f"   {core.readable(label):22s} {len(items)} examples ({'clips' if ffmpeg else 'no clips'})", flush=True)
    print(f"Done: added {added}, already there {skipped}.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    ex = sub.add_parser("extract", help="MediaPipe features for the dataset videos")
    ex.add_argument("--root", required=True, help="the INCLUDE folder holding the category folders")
    ex.add_argument("--categories", nargs="*", help="category folder names (default: all)")
    ex.add_argument("--out", default=str(DEFAULT_OUT))
    up = sub.add_parser("upload", help="put the extracted examples into Supabase")
    up.add_argument("--features", default=str(DEFAULT_OUT))
    up.add_argument("--root", help="the INCLUDE folder (needed to attach clips)")
    up.add_argument("--email", default="isl.reference@signbridgeco.xyz")
    up.add_argument("--url", default=os.environ.get("SUPABASE_URL") or DEFAULT_URL)
    up.add_argument("--key-file", help="a text file holding the secret key (instead of the hidden prompt)")
    up.add_argument("--clips-per-sign", type=int, default=2)
    up.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    extract(args) if args.command == "extract" else upload(args)


if __name__ == "__main__":
    main()
