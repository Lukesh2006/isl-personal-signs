"""Add daily-life signs from ISL-Connect to the shared "ISL reference" vocabulary.

ISL-Connect (bsenselab, CC BY 4.0): 500 isolated ISL signs by 15 experienced Deaf signers, about 174 clips
per word, 30 fps, recorded on tablets.  Videos: https://huggingface.co/datasets/bsenselab/1SL-500-videos
(files <user>/<Word>__session<N>__clip<N>.mp4).  Data card: https://huggingface.co/spaces/bsenselab/ISL-Connect-DataCard

Stages (each resumable; run them in this order):

  plan     list the dataset once (cached) and choose CLIPS_PER_WORD clips per word from different signers
           -> <save>/_plan.json
  fetch    download the chosen clips (parallel) and re-encode them to 480p -> <save>/<label>/<user>__<session>__<clip>.mp4
  extract  MediaPipe features (16 frames) for the recognizer -> data/include_features/<label>/*.json
  motions  raw landmarks -> the mini-project's avatar retargeting -> mini_project/data/isl/avatar_motion_v3/<LABEL>/*.npz
           (+ index.json), then cloud/export_motions.py writes cloud/public/motions/<label>.json
  upload   the examples into Supabase under the reference account (clips attached), via import_include.upload

  python cloud/import_islconnect.py plan
  python cloud/import_islconnect.py fetch
  python cloud/import_islconnect.py extract
  python cloud/import_islconnect.py motions --project C:/Users/admin/Documents/mini_project
  python cloud/import_islconnect.py upload --clips-per-sign 3 [--dry-run]

New words also need their five-language entries in cloud/lexicon/words.py (then `python cloud/lexicon/build.py`).
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "api"))
sys.path.insert(0, str(HERE.parent / "src"))

import _core as core  # noqa: E402
import import_include as inc  # noqa: E402

DATASET = "bsenselab/1SL-500-videos"
API = f"https://huggingface.co/api/datasets/{DATASET}/tree/main"
RESOLVE = f"https://huggingface.co/datasets/{DATASET}/resolve/main/"
SIGNERS = [f"user{n:03d}" for n in range(1, 16)]
SOURCE = "ISL-Connect"
LICENCE = "CC-BY-4.0"
ATTRIBUTION = ("ISL-Connect: isolated Indian Sign Language recordings by 15 Deaf signers (bsenselab, CC BY 4.0, "
               "https://huggingface.co/datasets/bsenselab/1SL-500-videos)")
DEFAULT_SAVE = Path(r"D:\new trained signs")
CLIPS_PER_WORD = 3
PARALLEL = 6
COARSE_STRIDE = 4      # frames between the coarse hand-visibility samples (about 7 per second)
WINDOW_MARGIN = 6      # frames kept before the first and after the last frame with a visible hand
WINDOW_RULE = "hands-v2"
IMPORT_MIN_HANDS_RATIO = 0.5   # signs made at the face or body lose a few hand detections; half the frames is enough here


def hands_visible(sequence: np.ndarray) -> np.ndarray:
    """Per frame: at least one hand with enough tracked points (the recognizer's own rule)."""
    left = (np.linalg.norm(sequence[:, 99:162].reshape(len(sequence), 21, 3), axis=2) > 1e-5).sum(axis=1)
    right = (np.linalg.norm(sequence[:, 162:225].reshape(len(sequence), 21, 3), axis=2) > 1e-5).sum(axis=1)
    return (left >= core.MIN_HAND_POINTS) | (right >= core.MIN_HAND_POINTS)

# Dataset word -> our sign label, in priority order (the fetch stage works through the list from the top).
WORDS = [
    # verbs already in the dictionary but without a sign
    ("Eat", "eat"), ("Drink", "drink"), ("Go", "go"), ("Give", "give"), ("Help", "help"), ("Work", "work"),
    # more everyday verbs
    ("Sit", "sit"), ("Walk", "walk"), ("Cook", "cook"), ("Wait", "wait"), ("Open", "open"), ("Close", "close"),
    ("Clean", "clean"), ("Call", "call"), ("Cry", "cry"), ("Dance", "dance"), ("Swim", "swim"), ("Catch", "catch"),
    ("Find", "find"), ("Touch", "touch"), ("Travel", "travel"), ("Finish", "finish"), ("Stay", "stay"),
    ("Change", "change"), ("Exercise", "exercise"), ("Join", "join"), ("Marry", "marry"), ("Bath", "bathe"),
    ("Washhands", "wash_hands"), ("Washface", "wash_face"), ("Feel", "feel"),
    # question words, yes / no / please, quantities and positions
    ("What", "what"), ("Where", "where"), ("Which", "which"), ("Why", "why"), ("Yes", "yes"), ("No", "no"),
    ("Please", "please"), ("Same", "same"), ("All", "all"), ("Some", "some"), ("Few", "few"), ("Alot", "a_lot"),
    ("Little", "little"), ("Half", "half"), ("Up", "up"), ("Before", "before"), ("After", "after"), ("Next", "next"),
    ("Soon", "soon"), ("We", "we"), ("They", "they"),
    # time
    ("Today", "today"), ("Tomorrow", "tomorrow"), ("Yesterday", "yesterday"), ("Tonight", "tonight"),
    ("Morning", "morning"), ("Evening", "evening"), ("Night", "night"), ("Noon", "noon"), ("Day", "day"),
    ("Time", "time"), ("Year", "year"), ("Monday", "monday"), ("Tuesday", "tuesday"), ("Wednesday", "wednesday"),
    ("Saturday", "saturday"), ("Sunday", "sunday"), ("Birthday", "birthday"), ("Holiday", "holiday"),
    # people
    ("Family", "family"), ("Teacher", "teacher"), ("Student", "student"), ("Doctor", "doctor"), ("Baby", "baby"),
    ("Husband", "husband"), ("Uncle", "uncle"), ("Aunt", "aunt"), ("Grandfather", "grandfather"),
    ("Grandmother", "grandmother"), ("Woman", "woman"), ("Police", "police"), ("Deaf", "deaf"),
    # food and drink
    ("Food", "food"), ("Water", "water"), ("Tea", "tea"), ("Bread", "bread"), ("Lunch", "lunch"), ("Mango", "mango"),
    ("Tomato", "tomato"), ("Potato", "potato"), ("Onion", "onion"), ("Salt", "salt"), ("Oil", "oil"),
    ("Thirsty", "thirsty"),
    # adjectives and feelings
    ("Sad", "sad"), ("Big", "big"), ("Small", "small"), ("Hot", "hot"), ("Fast", "fast"), ("Easy", "easy"),
    ("Hard", "hard"), ("Cheap", "cheap"), ("Expensive", "expensive"), ("Rich", "rich"), ("Nice", "nice"),
    ("Fine", "fine"), ("Ready", "ready"), ("Tall", "tall"), ("Short", "short"), ("Fat", "fat"), ("Thin", "thin"),
    ("Heavy", "heavy"), ("Dark", "dark"), ("Quiet", "quiet"), ("Wet", "wet"), ("Better", "better"),
    ("Pain", "pain"), ("Fear", "fear"),
    # colours
    ("Black", "black"), ("White", "white"), ("Red", "red"), ("Green", "green"), ("Pink", "pink"),
    # places
    ("Shop", "shop"), ("Market", "market"), ("Library", "library"), ("Kitchen", "kitchen"), ("Bathroom", "bathroom"),
    ("Garden", "garden"), ("Road", "road"), ("Beach", "beach"), ("Town", "town"), ("Airport", "airport"),
    # things, animals, nature, body
    ("Door", "door"), ("Window", "window"), ("Chair", "chair"), ("Clock", "clock"), ("Glass", "glass"),
    ("Spoon", "spoon"), ("Knife", "knife"), ("Book", "book"), ("Pen", "pen"), ("Paper", "paper"), ("Bag", "bag"),
    ("Computer", "computer"), ("Laptop", "laptop"), ("Ball", "ball"), ("Music", "music"), ("Movie", "movie"),
    ("Picture", "picture"), ("Letter", "letter"), ("Gift", "gift"), ("Shirt", "shirt"), ("Hat", "hat"),
    ("Light", "light"), ("Fire", "fire"), ("Rain", "rain"), ("Sun", "sun"), ("Moon", "moon"), ("Flower", "flower"),
    ("Dog", "dog"), ("Cat", "cat"), ("Horse", "horse"), ("Monkey", "monkey"), ("Elephant", "elephant"),
    ("Lion", "lion"), ("Snake", "snake"), ("Cycle", "bicycle_islc"), ("Truck", "truck"), ("Aeroplane", "aeroplane"),
    ("Head", "head"), ("Mouth", "mouth"),
]
# "Cycle" would duplicate INCLUDE's bicycle; keep it out unless wanted.
WORDS = [pair for pair in WORDS if pair[1] != "bicycle_islc"]


def log(message: str) -> None:
    print(time.strftime("%H:%M:%S"), message, flush=True)


# Plan ----------------------------------------------------------------------------

def _get(url: str) -> tuple[bytes, str]:
    request = urllib.request.Request(url, headers={"User-Agent": "personal-isl-signs/1.0"})
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310 - fixed host
        return response.read(), response.headers.get("Link", "")


def list_signer(user: str, cache_dir: Path) -> list[str]:
    """All clip paths of one signer (one listing, cached on disk)."""
    cache = cache_dir / f"{user}.json"
    if cache.exists():
        return json.loads(cache.read_text("utf-8"))
    url = f"{API}/{user}?limit=1000"
    paths: list[str] = []
    while url:
        body, link = _get(url)
        paths.extend(entry["path"] for entry in json.loads(body) if entry.get("type") == "file")
        match = re.search(r'<([^>]+)>;\s*rel="next"', link)
        url = match.group(1) if match else None
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(paths), "utf-8")
    return paths


def clip_word(path: str) -> str:
    return path.split("/")[-1].split("__")[0]


def plan(args) -> None:
    save = Path(args.save)
    cache_dir = save / "_index"
    by_word_user: dict[str, dict[str, list[str]]] = {}
    for user in SIGNERS:
        for path in list_signer(user, cache_dir):
            word = clip_word(path)
            if word.startswith("Clips_"):
                continue
            by_word_user.setdefault(word, {}).setdefault(user, []).append(path)
        log(f"listed {user}")
    rng = random.Random(7)
    chosen = []
    missing = []
    for index, (word, label) in enumerate(WORDS):
        users = by_word_user.get(word, {})
        if not users:
            missing.append(word)
            continue
        order = sorted(users)
        order = order[index % len(order):] + order[:index % len(order)]  # spread the load over the signers
        picks: list[tuple[str, str]] = []
        round_robin = 0
        while len(picks) < args.clips_per_word and round_robin < 4:
            for user in order:
                remaining = [p for p in users[user] if (user, p) not in picks]
                if remaining and len(picks) < args.clips_per_word:
                    picks.append((user, rng.choice(remaining)))
            round_robin += 1
        for user, path in picks:
            chosen.append({"word": word, "label": label, "user": user, "path": path, "url": RESOLVE + urllib.parse.quote(path)})
    (save / "_plan.json").write_text(json.dumps({"attribution": ATTRIBUTION, "licence": LICENCE, "clips": chosen}, indent=1), "utf-8")
    log(f"planned {len(chosen)} clips for {len(WORDS) - len(missing)} words -> {save / '_plan.json'}")
    if missing:
        log(f"not in the dataset: {', '.join(missing)}")


def topup(args) -> None:
    """Add clips to the plan for words that have fewer than CLIPS_PER_WORD usable examples after extraction."""
    save = Path(args.save)
    out = Path(args.out)
    plan_path = save / "_plan.json"
    planned = json.loads(plan_path.read_text("utf-8"))
    cache_dir = save / "_index"
    by_word_user: dict[str, dict[str, list[str]]] = {}
    for user in SIGNERS:
        for path in list_signer(user, cache_dir):
            word = clip_word(path)
            if not word.startswith("Clips_"):
                by_word_user.setdefault(word, {}).setdefault(user, []).append(path)
    taken = {item["path"] for item in planned["clips"]}
    rng = random.Random(11)
    added = 0
    for word, label in WORDS:
        folder = out / label
        usable = sum(1 for p in folder.glob("*.json") if not p.name.startswith("_") and json.loads(p.read_text("utf-8")).get("ok")) if folder.is_dir() else 0
        fetched = len(list((save / label).glob("*.mp4"))) if (save / label).is_dir() else 0
        if fetched == 0 or usable >= args.target:
            continue
        need = args.target - usable
        users = by_word_user.get(word, {})
        used_users = {item["user"] for item in planned["clips"] if item["label"] == label}
        order = sorted(users, key=lambda u: (u in used_users, u))  # new signers first
        for user in order:
            if need <= 0:
                break
            remaining = [p for p in users[user] if p not in taken]
            if remaining:
                path = rng.choice(remaining)
                taken.add(path)
                planned["clips"].append({"word": word, "label": label, "user": user, "path": path, "url": RESOLVE + urllib.parse.quote(path), "topup": True})
                need -= 1
                added += 1
        log(f"{label:14s} usable {usable}, fetched {fetched} -> +{args.target - usable - need}")
    plan_path.write_text(json.dumps(planned, indent=1), "utf-8")
    log(f"added {added} clips to the plan; run fetch, extract and motions again")


# Fetch ---------------------------------------------------------------------------

def target_path(save: Path, item: dict) -> Path:
    stem = item["path"].split("/")[-1].rsplit(".", 1)[0]  # Eat__session112__clip008
    return save / item["label"] / f"{item['user']}__{stem.split('__', 1)[1]}.mp4"


def download(url: str, target: Path) -> int:
    request = urllib.request.Request(url, headers={"User-Agent": "personal-isl-signs/1.0"})
    total = 0
    with urllib.request.urlopen(request, timeout=300) as response, open(target, "wb") as out:  # noqa: S310
        while True:
            chunk = response.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)
            total += len(chunk)
    return total


def transcode(ffmpeg: str, source: Path, target: Path) -> None:
    command = [ffmpeg, "-y", "-loglevel", "error", "-i", str(source), "-vf", "scale=-2:480", "-an",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(target)]
    subprocess.run(command, check=True, timeout=300)


def fetch_one(item: dict, save: Path, ffmpeg: str) -> str:
    target = target_path(save, item)
    if target.exists() and target.stat().st_size > 0:
        return "kept"
    target.parent.mkdir(parents=True, exist_ok=True)
    scratch = save / "_tmp"
    scratch.mkdir(exist_ok=True)
    for attempt in range(3):
        try:
            with tempfile.TemporaryDirectory(dir=scratch) as folder:  # same drive as the target, so the move is instant
                original = Path(folder) / "clip.mp4"
                size = download(item["url"], original)
                small = Path(folder) / "small.mp4"
                transcode(ffmpeg, original, small)
                shutil.move(str(small), str(target))
            return f"{size / 1e6:.1f} MB"
        except (urllib.error.URLError, OSError, subprocess.SubprocessError) as exc:
            last = exc
            time.sleep(5 * (attempt + 1))
    return f"FAILED ({last})"


def fetch(args) -> None:
    save = Path(args.save)
    items = json.loads((save / "_plan.json").read_text("utf-8"))["clips"]
    ffmpeg = inc.ffmpeg_path()
    if not ffmpeg:
        sys.exit("imageio-ffmpeg is not installed (pip install imageio-ffmpeg)")
    (save / "ATTRIBUTION.txt").write_text(ATTRIBUTION + "\nRe-encoded to 480p for the Personal ISL Signs project.\n", "utf-8")
    todo = [item for item in items if not target_path(save, item).exists()]
    log(f"{len(items)} clips planned, {len(items) - len(todo)} already here, {len(todo)} to fetch")
    done = failed = 0
    started = time.time()
    with ThreadPoolExecutor(max_workers=args.parallel) as pool:
        futures = {pool.submit(fetch_one, item, save, ffmpeg): item for item in todo}
        for future in as_completed(futures):
            item = futures[future]
            result = future.result()
            if result.startswith("FAILED"):
                failed += 1
            else:
                done += 1
            elapsed = time.time() - started
            rate = elapsed / max(done + failed, 1)
            log(f"{item['label']:14s} {item['user']}  {result:14s}  {done + failed}/{len(todo)}  ~{(len(todo) - done - failed) * rate / 60:.0f} min left")
    log(f"fetched {done}, failed {failed}")


# Extract (recognizer features) -----------------------------------------------------

def extract(args) -> None:
    from personal_signs import engine

    save = Path(args.save)
    out = Path(args.out)
    labels = [label for _word, label in WORDS if (save / label).is_dir() and (not args.labels or label in args.labels)]
    jobs = [(label, sorted(p for p in (save / label).glob("*.mp4"))) for label in labels]
    total = sum(len(videos) for _label, videos in jobs)
    log(f"{len(jobs)} signs, {total} videos")
    engine.warm_up_extractors()
    done = skipped = failed = 0
    for label, videos in jobs:
        target = out / label
        target.mkdir(parents=True, exist_ok=True)
        meta_path = target / "_label.json"
        if not meta_path.exists():
            meta_path.write_text(json.dumps({"label": label, "kind": "isl_variant", "category": SOURCE, "source": SOURCE, "licence": LICENCE}), "utf-8")
        for video in videos:
            record_path = target / (video.stem + ".json")
            if record_path.exists() and json.loads(record_path.read_text("utf-8")).get("window_rule") == WINDOW_RULE:
                skipped += 1
                continue
            try:
                frames, aspect = inc.decode_frames(video)
                count_total = len(frames)
                # These clips are 4-6 s long and the hands rest below the frame before and after the sign, so a
                # coarse pass finds the frames in which a hand is visible, and the 16 frames are taken from that span.
                coarse = list(range(0, count_total, COARSE_STRIDE))
                coarse_sequence = np.asarray(inc.extract_sequence(engine, frames, coarse), dtype=np.float32)
                visible = hands_visible(coarse_sequence)
                if visible.any():
                    first_seen, last_seen = coarse[int(np.argmax(visible))], coarse[len(visible) - 1 - int(np.argmax(visible[::-1]))]
                    first, last = max(0, first_seen - WINDOW_MARGIN), min(count_total - 1, last_seen + WINDOW_MARGIN)
                else:
                    first, last = 0, count_total - 1
                if last - first + 1 < core.FRAME_COUNT:  # a very short sign: widen so 16 distinct frames exist
                    first, last = max(0, first - core.FRAME_COUNT), min(count_total - 1, last + core.FRAME_COUNT)
                window = [first, last]
                sequence = inc.extract_sequence(engine, frames, inc.even_indices(first, last, core.FRAME_COUNT))
                signals = core.signal_diagnostics(np.asarray(sequence, dtype=np.float32))
                count = max(signals["frames_analyzed"], 1)
                reasons = []
                if signals["hands_frames"] / count < IMPORT_MIN_HANDS_RATIO:
                    reasons.append("hands")
                if signals["body_frames"] / count < core.MIN_BODY_RATIO:
                    reasons.append("body")
                if signals["motion_score"] < core.MIN_MOTION:
                    reasons.append("motion")
                record = {"sequence": sequence, "aspect": aspect, "video": str(video.relative_to(save)).replace("\\", "/"),
                          "frames_total": count_total, "active_window": window, "pass": 2, "window_rule": WINDOW_RULE, "signals": signals,
                          "ok": not reasons, "rejected_for": reasons, "source": SOURCE, "licence": LICENCE, "created_at": time.time()}
                record_path.write_text(json.dumps(record, separators=(",", ":")), "utf-8")
                done += 1
                log(f"{label:14s} {video.name:40s} {'ok' if not reasons else 'rejected: ' + ','.join(reasons)}")
            except Exception as exc:  # noqa: BLE001 - keep going
                failed += 1
                log(f"{label:14s} {video.name:40s} failed: {exc}")
    engine.shutdown_extractors()
    log(f"extracted {done}, already had {skipped}, failed {failed} -> {out}")


# Motions (avatar) --------------------------------------------------------------------

def motions(args) -> None:
    project = Path(args.project)
    sys.path.insert(0, str(project / "src"))
    from isl_avatar import library as lib  # noqa: E402
    from isl_avatar.retarget import RetargetError, retarget  # noqa: E402
    from isl_recognition.extractor import LandmarkExtractor, extract_video_raw, stack_raw  # noqa: E402

    save = Path(args.save)
    models = HERE.parent / "models"
    extractor = LandmarkExtractor(hand_model=models / "hand_landmarker.task", pose_model=models / "pose_landmarker_full.task")
    index_path = lib.INDEX
    index = json.loads(index_path.read_text("utf-8")) if index_path.exists() else {"version": lib.VERSION, "animations": [], "failed": []}
    known = {entry["file"] for entry in index["animations"]}
    labels = [label for _word, label in WORDS if (save / label).is_dir() and (not args.labels or label in args.labels)]
    added = skipped = failed = 0
    for label in labels:
        class_id = label.upper()
        for video in sorted((save / label).glob("*.mp4")):
            relative = f"{SOURCE}/{label}/{video.name}"
            path = lib.animation_path(class_id, relative)
            if path.relative_to(lib.ROOT).as_posix() in known or path.exists():
                skipped += 1
                continue
            try:
                frames, info = extract_video_raw(video, extractor)
                raw = stack_raw(frames)
                raw["fps"] = float(info["fps"] or 30.0)
                anim = retarget(raw, fps=raw["fps"])
            except (RetargetError, OSError, ValueError, IOError) as exc:
                failed += 1
                index.setdefault("failed", []).append({"official_path": relative, "error": str(exc)})
                log(f"{label:14s} {video.name:40s} failed: {exc}")
                continue
            lib.save_animation(path, anim)
            hands = anim.hand_state
            index["animations"].append({
                "class_id": class_id, "include_label": f"{SOURCE}/{label}", "official_path": relative, "split": "train",
                "role": "islconnect", "file": path.relative_to(lib.ROOT).as_posix(), "frames": anim.frames, "fps": anim.fps,
                "duration_s": round(anim.duration_s, 2),
                "hand_detected_fraction": {"L": round(float((hands[:, 0] == 2).mean()), 3), "R": round(float((hands[:, 1] == 2).mean()), 3)},
                "source_video_on_disk": True, "reference_take": None, "landmark_cache": None, "quality": anim.quality,
                "source": SOURCE, "licence": LICENCE,
            })
            added += 1
            log(f"{label:14s} {video.name:40s} {anim.frames} frames, hands L {index['animations'][-1]['hand_detected_fraction']['L']} R {index['animations'][-1]['hand_detected_fraction']['R']}")
            index_path.write_text(json.dumps(index, indent=1, ensure_ascii=False) + "\n", "utf-8")
    if not extractor.close():
        log("MediaPipe did not close cleanly; continuing")
    log(f"motions: added {added}, already had {skipped}, failed {failed}")
    if not args.no_export:
        subprocess.run([sys.executable, str(HERE / "export_motions.py"), "--project", str(project)], check=True)


# Upload ------------------------------------------------------------------------------

def upload(args) -> None:
    args.root = str(args.save)
    args.features = str(args.out)
    args.source = SOURCE
    args.only_source = SOURCE
    inc.upload(args)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--save", default=str(DEFAULT_SAVE), help="where the clips are kept (one folder per sign)")
    parser.add_argument("--out", default=str(inc.DEFAULT_OUT), help="feature folder shared with the INCLUDE import")
    sub = parser.add_subparsers(dest="command", required=True)
    plan_parser = sub.add_parser("plan")
    plan_parser.add_argument("--clips-per-word", type=int, default=CLIPS_PER_WORD)
    topup_parser = sub.add_parser("topup")
    topup_parser.add_argument("--target", type=int, default=CLIPS_PER_WORD)
    fetch_parser = sub.add_parser("fetch")
    fetch_parser.add_argument("--parallel", type=int, default=PARALLEL)
    extract_parser = sub.add_parser("extract")
    extract_parser.add_argument("--labels", nargs="*", help="only these signs")
    motions_parser = sub.add_parser("motions")
    motions_parser.add_argument("--labels", nargs="*", help="only these signs")
    motions_parser.add_argument("--project", default=r"C:\Users\admin\Documents\mini_project")
    motions_parser.add_argument("--no-export", action="store_true")
    upload_parser = sub.add_parser("upload")
    upload_parser.add_argument("--email", default="isl.reference@signbridgeco.xyz")
    upload_parser.add_argument("--url", default=os.environ.get("SUPABASE_URL") or inc.DEFAULT_URL)
    upload_parser.add_argument("--key-file")
    upload_parser.add_argument("--clips-per-sign", type=int, default=3)
    upload_parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    {"plan": plan, "topup": topup, "fetch": fetch, "extract": extract, "motions": motions, "upload": upload}[args.command](args)


if __name__ == "__main__":
    main()
