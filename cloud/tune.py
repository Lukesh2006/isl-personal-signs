"""Measure recognition accuracy on real examples and check the cut-offs.

Works on the team's examples in Supabase, or on folders saved by the old engine
(<sign>/<clip>.json with 16-frame features). Each example is recognized against
all the others (leave-one-out), with the same code the website uses.

  python cloud/tune.py --supabase https://xxxx.supabase.co          # asks for the secret key
  python cloud/tune.py --folder data/training_samples/default --folder /path/to/another/person

Prints per-sign accuracy, what a new signer gets for signs taught only by
others, how often an untaught sign is wrongly accepted, and suggested values
for ACCEPT_DISTANCE / CONFIRM_DISTANCE (change them in api/_core.py by hand).
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent / "api"))

import _core as core  # noqa: E402


def load_folder(folder: Path, owner: str) -> list[dict]:
    examples = []
    for sign_dir in sorted(p for p in folder.iterdir() if p.is_dir() and not p.name.startswith(".")):
        meta_path = sign_dir / "_label.json"
        meta = json.loads(meta_path.read_text("utf-8")) if meta_path.exists() else {}
        label = core.label_key(meta.get("label") or sign_dir.name)
        for path in sorted(p for p in sign_dir.glob("*.json") if not p.name.startswith("_")):
            record = json.loads(path.read_text("utf-8"))
            sequence = record.get("sequence")
            if record.get("ok") is False or not sequence or len(sequence) < 4:
                continue
            examples.append({"id": f"{owner}/{sign_dir.name}/{path.stem}", "label": label, "owner": owner,
                             "kind": meta.get("kind") or core.DEFAULT_KIND,
                             "frames": np.asarray(sequence, dtype=np.float32), "aspect": core.parse_aspect(record.get("aspect"))})
    return examples


def load_supabase(url: str, key_file: str | None = None) -> list[dict]:
    import _supabase as store

    os.environ["SUPABASE_URL"] = url
    store.load_secret_key(key_file)
    store.check_secret_key()
    rows = store._rows({"select": "id,label,kind,owner,owner_email,frames,aspect:gate->>aspect"})
    examples = []
    for row in rows:
        example = store._to_example({**row, "updated_at": ""})
        if example:
            example["owner"] = row.get("owner_email") or example["owner"]
            examples.append(example)
    return examples


def query_of(frames: np.ndarray) -> np.ndarray:
    indices = [int(i * (len(frames) - 1) / (core.PREDICT_FRAMES - 1)) for i in range(core.PREDICT_FRAMES)]
    return frames[indices]


def run_loo(examples: list[dict], pool_filter=None) -> list[dict]:
    rows = []
    for index, item in enumerate(examples):
        pool = [other for j, other in enumerate(examples) if j != index and (pool_filter is None or pool_filter(item, other))]
        try:
            result = core.recognize(query_of(item["frames"]), pool, item.get("aspect"))
        except ValueError:
            continue  # fewer than two ready signs in this pool
        rows.append({"label": item["label"], "owner": item["owner"], "pred": result["suggestion"],
                     "decision": result["decision"], "distance": result["ranking"][0]["distance"],
                     "gap": result["gap"], "ok": result["suggestion"] == item["label"]})
    return rows


def report(title: str, rows: list[dict]) -> None:
    print(f"\n== {title}: {len(rows)} queries")
    if not rows:
        print("   (nothing to test)")
        return
    correct = [r for r in rows if r["ok"]]
    print(f"   top-1 accuracy: {len(correct)}/{len(rows)} = {100 * len(correct) / len(rows):.0f}%")
    per_sign: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for r in rows:
        per_sign[r["label"]][1] += 1
        per_sign[r["label"]][0] += r["ok"]
    for label, (good, total) in sorted(per_sign.items()):
        print(f"   {core.readable(label):20s} {good}/{total}")
    decisions = Counter((r["ok"], r["decision"]) for r in rows)
    print("   decisions:", ", ".join(f"{'right' if ok else 'wrong'} {d}: {n}" for (ok, d), n in sorted(decisions.items())))
    confusions = Counter((r["label"], r["pred"]) for r in rows if not r["ok"])
    if confusions:
        print("   confusions:", ", ".join(f"{core.readable(a)}->{core.readable(b)} x{n}" for (a, b), n in confusions.most_common(6)))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--folder", action="append", type=Path, default=[], help="an old-engine user folder (one per person)")
    parser.add_argument("--supabase", metavar="URL", help="download every example from this Supabase project")
    parser.add_argument("--key-file", help="a text file holding the secret key (instead of the hidden prompt)")
    args = parser.parse_args()

    examples: list[dict] = []
    for folder in args.folder:
        examples += load_folder(folder, folder.name)
    if args.supabase:
        examples += load_supabase(args.supabase, args.key_file)
    if not examples:
        raise SystemExit("Nothing to measure: pass --folder and/or --supabase.")

    owners = sorted({e["owner"] for e in examples})
    signs = Counter(e["label"] for e in examples)
    print(f"{len(examples)} examples, {len(signs)} signs, {len(owners)} people")
    print("   " + ", ".join(f"{core.readable(l)} x{n}" for l, n in sorted(signs.items())))

    # Names that are probably the same sign spelt differently ("thankyou" / "thank you").
    by_letters: dict[str, set[str]] = defaultdict(set)
    for label in signs:
        by_letters["".join(ch for ch in label if ch.isalnum())].add(label)
    duplicates = [sorted(group) for group in by_letters.values() if len(group) > 1]
    if duplicates:
        print("\n!! These look like the same sign under different names (they are matched separately):")
        for group in duplicates:
            print("   " + " / ".join(core.readable(l) for l in group))
        print("   Ask everyone to pick the sign name from the list when teaching.")

    pooled = run_loo(examples)
    report("Everyone's examples pooled (each clip against all the others)", pooled)
    if len(owners) > 1:
        report("New signer: only OTHER people's examples", run_loo(examples, lambda item, other: other["owner"] != item["owner"]))
        report("Own examples only", run_loo(examples, lambda item, other: other["owner"] == item["owner"]))

    # Untaught sign: recognize against the other signs only; it should not be accepted.
    untaught = []
    for index, item in enumerate(examples):
        pool = [other for j, other in enumerate(examples) if j != index and other["label"] != item["label"]]
        try:
            untaught.append(core.recognize(query_of(item["frames"]), pool, item.get("aspect"))["decision"])
        except ValueError:
            pass
    if untaught:
        counts = Counter(untaught)
        print(f"\n== Untaught sign (should be asked or rejected): {len(untaught)} queries")
        print("   " + ", ".join(f"{d}: {n} ({100 * n / len(untaught):.0f}%)" for d, n in sorted(counts.items())))

    correct = [r["distance"] for r in pooled if r["ok"]]
    if len(correct) >= 10:
        accept = float(np.percentile(correct, 75))
        confirm = max(float(np.percentile(correct, 95)), accept + 0.1)
        print("\n== Cut-offs (api/_core.py)")
        print(f"   current: ACCEPT_DISTANCE {core.ACCEPT_DISTANCE}  ACCEPT_GAP {core.ACCEPT_GAP}  CONFIRM_DISTANCE {core.CONFIRM_DISTANCE}")
        print(f"   suggested from this data: ACCEPT_DISTANCE {accept:.2f}  CONFIRM_DISTANCE {confirm:.2f}")
        print("   (75th / 95th percentile of correct-match distances; keep CONFIRM_DISTANCE at least 0.8 while")
        print("    teammates still sign words only others have taught, so they get asked instead of refused)")


if __name__ == "__main__":
    main()
