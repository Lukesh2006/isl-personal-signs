"""Export avatar motions (joint trajectories per sign) for the website's 3D signing avatar.

Reads the retargeted animations built by the mini-project (mini_project/src/isl_avatar:
MediaPipe landmarks of INCLUDE videos -> avatar joint positions, one chosen take per sign)
and writes one small JSON per sign to cloud/public/motions/<label>.json plus an index.

  python cloud/export_motions.py --project C:/Users/admin/Documents/mini_project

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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--project", required=True, help="the mini_project folder")
    parser.add_argument("--version", default="avatar_motion_v3")
    parser.add_argument("--out", default=str(HERE / "public" / "motions"))
    parser.add_argument("--labels", default=str(HERE.parent / "data" / "include_features"),
                        help="folder whose sub-folders are the website's sign names (to match class names)")
    args = parser.parse_args()

    project = Path(args.project)
    selector = json.loads((project / "models" / args.version.replace("avatar_motion", "isl_avatar_motion") / "selector.json").read_text("utf-8"))
    website_labels = {canonical(p.name): p.name for p in Path(args.labels).iterdir() if p.is_dir()} if Path(args.labels).is_dir() else {}
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    index = {}
    for class_name, info in sorted(selector["exemplars"].items()):
        label = website_labels.get(canonical(class_name)) or core.label_key(class_name.replace("_", " "))
        npz_path = project / info["file"]
        if not npz_path.exists():
            print(f"   missing {npz_path.name}")
            continue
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
