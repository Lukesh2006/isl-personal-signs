"""Export avatar motions (joint trajectories per sign) for the website's 3D signing avatar.

Reads the retargeted animations built by the mini-project (mini_project/src/isl_avatar:
MediaPipe landmarks of INCLUDE videos -> avatar joint positions, one chosen take per sign)
and writes one small JSON per sign to cloud/public/motions/<label>.json plus an index.

  python cloud/export_motions.py --project C:/Users/admin/Documents/mini_project

Classes the mini-project's selector never covered (its held-out "unknown" classes, or every class when the
selector file is absent) get their take chosen here with the same rule: the medoid of the class's takes under
dynamic time warping on elbows, wrists and fingertips, after dropping takes whose hands were tracked in
fewer than half of the frames. Motions already exported are kept unless --rebuild is given.

Joint order (48): L_shoulder, L_elbow, L_wrist, R_shoulder, R_elbow, R_wrist, L_hand_0..20, R_hand_0..20.
Units: metres-like, x = viewer's right, y = up, z = towards the viewer. The figure faces the viewer.
Motion source: INCLUDE (Sridhar et al., ACM MM 2020, CC BY 4.0, https://zenodo.org/records/4010759).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "api"))

import _core as core  # noqa: E402

ATTRIBUTION = ("Motion: MediaPipe landmarks of INCLUDE dataset videos (Sridhar et al., ACM Multimedia 2020, "
               "CC BY 4.0, https://zenodo.org/records/4010759), retargeted to an avatar rig.")


def canonical(text: str) -> str:
    return "".join(ch for ch in text.lower() if ch.isalnum())


# joints used to compare takes: elbows, wrists and the five fingertips of each hand (same as the mini-project)
FEATURE_JOINTS = [1, 2, 4, 5] + [6 + t for t in (4, 8, 12, 16, 20)] + [27 + t for t in (4, 8, 12, 16, 20)]
MIN_HAND_TRACKED = 0.5


def motion_features(positions: np.ndarray, length: int = 32) -> np.ndarray:
    """(frames, 48, 3) -> (length, F): the comparison joints resampled to a fixed number of frames."""
    flat = positions[:, FEATURE_JOINTS].reshape(len(positions), -1).astype(np.float64)
    t_src = np.linspace(0.0, 1.0, len(flat))
    t_dst = np.linspace(0.0, 1.0, length)
    return np.stack([np.interp(t_dst, t_src, flat[:, j]) for j in range(flat.shape[1])], axis=1)


def dtw_distance(a: np.ndarray, b: np.ndarray, band: int = 6) -> float:
    """Dynamic time warping distance (mean per-step distance) with a Sakoe-Chiba band."""
    n, m = len(a), len(b)
    cost = np.sqrt(((a[:, None, :] - b[None, :, :]) ** 2).sum(-1))
    acc = np.full((n + 1, m + 1), np.inf)
    acc[0, 0] = 0.0
    steps = np.zeros((n + 1, m + 1))
    for i in range(1, n + 1):
        for j in range(max(1, i - band), min(m, i + band) + 1):
            choices = (acc[i - 1, j], acc[i, j - 1], acc[i - 1, j - 1])
            k = int(np.argmin(choices))
            previous = ((i - 1, j), (i, j - 1), (i - 1, j - 1))[k]
            acc[i, j] = cost[i - 1, j - 1] + choices[k]
            steps[i, j] = steps[previous] + 1
    return float(acc[n, m] / max(steps[n, m], 1))


def choose_medoids(animations: list[dict], project: Path) -> dict[str, dict]:
    """One take per class: the medoid under DTW among the takes whose hands were tracked well enough."""
    by_class: dict[str, list[dict]] = {}
    for entry in animations:
        by_class.setdefault(entry["class_id"], []).append(entry)
    chosen = {}
    for class_name, takes in by_class.items():
        good = [t for t in takes if min(t.get("hand_detected_fraction", {}).get(side, 0.0) for side in ("L", "R")) >= MIN_HAND_TRACKED]
        candidates = good or takes
        loaded = []
        for take in candidates:
            path = project / take["file"]
            if path.exists():
                with np.load(path) as data:
                    loaded.append((take, motion_features(data["positions"].astype(np.float32))))
        if not loaded:
            continue
        if len(loaded) == 1:
            best = loaded[0][0]
        else:
            totals = [sum(dtw_distance(fa, fb) for other, fb in loaded if other is not take) for take, fa in loaded]
            best = loaded[int(np.argmin(totals))][0]
        chosen[class_name] = {"file": best["file"], "official_path": best.get("official_path"), "how": f"medoid of {len(loaded)} takes"}
    return chosen


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--project", required=True, help="the mini_project folder")
    parser.add_argument("--version", default="avatar_motion_v3")
    parser.add_argument("--out", default=str(HERE / "public" / "motions"))
    parser.add_argument("--labels", default=str(HERE.parent / "data" / "include_features"),
                        help="folder whose sub-folders are the website's sign names (to match class names)")
    parser.add_argument("--rebuild", action="store_true", help="re-export motions that already exist")
    args = parser.parse_args()

    project = Path(args.project)
    selector_path = project / "models" / args.version.replace("avatar_motion", "isl_avatar_motion") / "selector.json"
    selector = json.loads(selector_path.read_text("utf-8")) if selector_path.exists() else {"exemplars": {}}
    website_labels = {canonical(p.name): p.name for p in Path(args.labels).iterdir() if p.is_dir()} if Path(args.labels).is_dir() else {}
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    index_path = out / "index.json"
    index = json.loads(index_path.read_text("utf-8"))["signs"] if index_path.exists() and not args.rebuild else {}

    chosen = dict(selector["exemplars"])
    library_index = project / "data" / "isl" / args.version / "index.json"
    if library_index.exists():
        for class_name, info in choose_medoids(json.loads(library_index.read_text("utf-8"))["animations"], project).items():
            chosen.setdefault(class_name, info)

    for class_name, info in sorted(chosen.items()):
        label = website_labels.get(canonical(class_name)) or core.label_key(class_name.replace("_", " "))
        if label in index and not args.rebuild:
            continue
        npz_path = project / info["file"]
        if not npz_path.exists():
            print(f"   missing {npz_path.name}")
            continue
        print(f"   {label:14s} <- {info.get('official_path')}  ({info.get('how', 'selector')})")
        data = np.load(npz_path)
        positions = data["positions"].astype(np.float32)          # frames x 48 x 3
        fps = float(data["fps"])
        hands = data["hand_state"].astype(int).tolist()            # frames x 2 (1 = tracked, 2 = filled in)
        frames = [[round(float(v), 3) for v in frame.reshape(-1)] for frame in positions]
        motion = {"label": label, "fps": fps, "joints": 48, "frames": frames, "hand_state": hands,
                  "source": info.get("official_path"), "attribution": ATTRIBUTION}
        (out / f"{label}.json").write_text(json.dumps(motion, separators=(",", ":")), "utf-8")
        index[label] = {"frames": len(frames), "fps": fps, "seconds": round(len(frames) / fps, 2)}
    (out / "index.json").write_text(json.dumps({"attribution": ATTRIBUTION, "signs": index}, separators=(",", ":")), "utf-8")
    # The API needs the same list (it cannot read the static files at run time on Vercel).
    labels_module = HERE / "api" / "_motion_labels.py"
    labels_module.write_text(
        '"""Signs with an avatar motion in public/motions (written by export_motions.py)."""\n\n'
        "MOTION_LABELS = frozenset(" + json.dumps(sorted(index), indent=4) + ")\n", "utf-8")
    total = sum(p.stat().st_size for p in out.glob("*.json"))
    print(f"Wrote {len(index)} motions to {out} ({total / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
