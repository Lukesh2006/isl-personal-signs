"""Matching logic for the cloud version: numpy only, no MediaPipe or OpenCV.

The browser turns each clip into feature frames (278 numbers each, the same
layout as ``personal_signs.landmarks``) and sends only those numbers. This
module is a copy of the distance, reliability-gate and recognition rules in
``personal_signs.engine``; ``tests/test_cloud_core.py`` checks that both give
the same results, so change them together.
"""

from __future__ import annotations

import re

import numpy as np

POSE_POINTS = 33
HAND_POINTS = 21
LANDMARK_VALUE_COUNT = (POSE_POINTS + 2 * HAND_POINTS) * 3  # 225
FACE_BLENDSHAPE_COUNT = 52
FACE_PRESENT_INDEX = LANDMARK_VALUE_COUNT + FACE_BLENDSHAPE_COUNT  # 277
FEATURE_COUNT = FACE_PRESENT_INDEX + 1  # 278

FRAME_COUNT = 16  # frames per teaching clip
PREDICT_FRAMES = 8  # frames per recognition clip

SAFE_LABEL = re.compile(r"^[\w -]{1,40}$", re.UNICODE)
KINDS = {"isl_variant", "custom_gesture"}
KIND_NAMES = {"isl_variant": "your way of an ISL sign", "custom_gesture": "your own custom gesture"}
DEFAULT_KIND = "isl_variant"

# Reliability gate (same values as personal_signs.engine).
MIN_HANDS_RATIO = 0.6
MIN_BODY_RATIO = 0.6
MIN_MOTION = 0.012
CONSISTENCY_MAX = 0.09
VERY_DIFFERENT_MAX = 0.20
CONFUSION_MARGIN = 0.01
FIRST_CLIP_CONFUSION_MAX = 0.05

# Prediction bands.
ACCEPT_DISTANCE = 0.10
ACCEPT_GAP = 0.004
CONFIRM_DISTANCE = 0.14
PREDICT_MIN_HANDS_RATIO = 0.5
NEAREST_EXAMPLES = 3

# A sign joins the shared vocabulary once the team has taught it this many times.
MIN_EXAMPLES_PER_SIGN = 3


# Labels ------------------------------------------------------------------------

def label_key(label: str) -> str:
    """Validate a sign name and return its stored key ("Thank you" -> "thank_you")."""
    label = (label or "").strip()
    if not SAFE_LABEL.fullmatch(label) or label in {".", ".."}:
        raise ValueError("Use a sign name with letters, numbers, spaces, _ or - (max 40 characters).")
    return re.sub(r"\s+", " ", label).lower().replace(" ", "_")


def readable(key: str) -> str:
    return (key or "").replace("_", " ").upper()


# Frames ------------------------------------------------------------------------

def parse_frames(frames, expected: int) -> np.ndarray:
    """Check the frames a browser sent: `expected` rows (4 or more accepted) of 278 finite numbers."""
    try:
        array = np.asarray(frames, dtype=np.float32)
    except (TypeError, ValueError) as exc:
        raise ValueError("Frames must be a list of number lists.") from exc
    if array.ndim != 2 or array.shape[1] != FEATURE_COUNT:
        raise ValueError(f"Each frame must have {FEATURE_COUNT} numbers.")
    if not 4 <= len(array) <= expected:
        raise ValueError(f"Send between 4 and {expected} frames.")
    if not np.isfinite(array).all():
        raise ValueError("Frames contain invalid numbers.")
    return array


# Distances (copy of personal_signs.engine) ---------------------------------------

def pairwise_frame_distances(first: np.ndarray, second: np.ndarray) -> np.ndarray:
    first_points = first[:, :LANDMARK_VALUE_COUNT].reshape(len(first), 75, 3)
    second_points = second[:, :LANDMARK_VALUE_COUNT].reshape(len(second), 75, 3)
    first_seen = np.linalg.norm(first_points, axis=2) > 1e-5
    second_seen = np.linalg.norm(second_points, axis=2) > 1e-5
    common = first_seen[:, None, :] & second_seen[None, :, :]
    common_count = common.sum(axis=2)
    union_count = (first_seen[:, None, :] | second_seen[None, :, :]).sum(axis=2)
    mismatch_count = (first_seen[:, None, :] ^ second_seen[None, :, :]).sum(axis=2)
    point_gaps = np.linalg.norm(first_points[:, None] - second_points[None, :], axis=3)
    landmark = np.where(
        common_count >= 5,
        (point_gaps * common).sum(axis=2) / np.maximum(common_count, 1)
        + 0.025 * mismatch_count / np.maximum(union_count, 1),
        0.35,
    )
    first_face = first[:, FACE_PRESENT_INDEX] > 0.5
    second_face = second[:, FACE_PRESENT_INDEX] > 0.5
    both_faces = first_face[:, None] & second_face[None, :]
    one_face = first_face[:, None] ^ second_face[None, :]
    face = np.abs(
        first[:, None, LANDMARK_VALUE_COUNT:FACE_PRESENT_INDEX] - second[None, :, LANDMARK_VALUE_COUNT:FACE_PRESENT_INDEX]
    ).mean(axis=2)
    return np.where(both_faces, 0.70 * landmark + 0.30 * face, landmark + 0.03 * one_face)


def sequence_distance(first: np.ndarray, second: np.ndarray) -> float:
    """Dynamic time warping over feature frames, normalized by path length."""
    rows, columns = len(first), len(second)
    local = pairwise_frame_distances(
        np.asarray(first, dtype=np.float32), np.asarray(second, dtype=np.float32)
    ).tolist()
    previous = [0.0] + [float("inf")] * columns
    for row in range(rows):
        current = [float("inf")] * (columns + 1)
        local_row = local[row]
        for column in range(1, columns + 1):
            current[column] = local_row[column - 1] + min(previous[column], current[column - 1], previous[column - 1])
        previous = current
    return previous[columns] / max(rows + columns, 1)


def sign_score(distances: list[float]) -> float:
    return float(np.mean(sorted(distances)[:NEAREST_EXAMPLES]))


def signal_diagnostics(sequence: np.ndarray) -> dict:
    frames = np.asarray(sequence, dtype=np.float32)
    pose = frames[:, :99].reshape(len(frames), 33, 3)
    left_hand = frames[:, 99:162].reshape(len(frames), 21, 3)
    right_hand = frames[:, 162:225].reshape(len(frames), 21, 3)
    pose_points = (np.linalg.norm(pose, axis=2) > 1e-5).sum(axis=1)
    left_points = (np.linalg.norm(left_hand, axis=2) > 1e-5).sum(axis=1)
    right_points = (np.linalg.norm(right_hand, axis=2) > 1e-5).sum(axis=1)
    return {
        "frames_analyzed": int(len(frames)),
        "body_frames": int((pose_points >= 15).sum()),
        "left_hand_frames": int((left_points >= 12).sum()),
        "right_hand_frames": int((right_points >= 12).sum()),
        "hands_frames": int(((left_points >= 12) | (right_points >= 12)).sum()),
        "face_frames": int((frames[:, FACE_PRESENT_INDEX] > 0.5).sum()),
        "motion_score": round(float(np.abs(np.diff(frames[:, :LANDMARK_VALUE_COUNT], axis=0)).mean()), 4)
        if len(frames) > 1
        else 0.0,
    }


# Reliability gate (copy of personal_signs.engine.assess_sample) -------------------

def assess_sample(sequence, same_label: list[np.ndarray], other_labels: dict[str, list[np.ndarray]]) -> dict:
    query = np.asarray(sequence, dtype=np.float32)
    signals = signal_diagnostics(query)
    frames = max(int(signals["frames_analyzed"]), 1)
    hands_ratio = signals["hands_frames"] / frames
    body_ratio = signals["body_frames"] / frames
    checks: dict = {
        "hands_ratio": round(hands_ratio, 3),
        "body_ratio": round(body_ratio, 3),
        "motion_score": signals["motion_score"],
        "same_sign_clips": len(same_label),
    }

    rejections = []
    if hands_ratio < MIN_HANDS_RATIO:
        rejections.append(f"Hands were tracked in only {round(hands_ratio * 100)}% of the clip. Keep both hands in frame.")
    if body_ratio < MIN_BODY_RATIO:
        rejections.append(
            f"Your body was tracked in only {round(body_ratio * 100)}% of the clip. "
            "Step back so shoulders and elbows are visible."
        )
    if signals["motion_score"] < MIN_MOTION:
        rejections.append("Almost no movement was detected. Make the sign once while recording.")
    if rejections:
        return {"decision": "rejected", "reasons": rejections, "checks": checks}

    warnings: list[str] = []
    notes: list[str] = []
    own_score = None
    if same_label:
        own_distances = [sequence_distance(query, example) for example in same_label]
        own_median = float(np.median(own_distances))
        own_score = sign_score(own_distances)
        checks["own_median_distance"] = round(own_median, 4)
        checks["own_nearest_distance"] = round(own_score, 4)
        if own_score > VERY_DIFFERENT_MAX:
            warnings.append("This clip is very different from all your examples of this sign. Was it the right sign?")
        elif own_median > CONSISTENCY_MAX:
            notes.append("This one differs from your other examples (new angle or distance). That's good: variety helps.")
    if other_labels:
        nearest_distance, nearest_label = min(
            (sign_score([sequence_distance(query, example) for example in examples]), label)
            for label, examples in other_labels.items()
        )
        checks["nearest_other_label"] = nearest_label
        checks["nearest_other_distance"] = round(nearest_distance, 4)
        name = readable(nearest_label)
        if own_score is not None:
            if nearest_distance + CONFUSION_MARGIN < own_score:
                warnings.append(f"This clip looks more like your {name} examples than this sign.")
        elif nearest_distance < FIRST_CLIP_CONFUSION_MAX:
            warnings.append(f"This clip looks very similar to your {name} examples.")

    if warnings:
        return {"decision": "needs_confirmation", "reasons": warnings, "checks": checks}
    return {"decision": "accepted", "reasons": notes, "checks": checks}


# Recognition against the whole team's examples -----------------------------------

def recognize(sequence, examples: list[dict]) -> dict:
    """Match a clip to every example (dicts with label, kind, owner, frames).

    Only signs the team has taught at least MIN_EXAMPLES_PER_SIGN times take part.
    The answer never names who taught a sign.
    """
    query = np.asarray(sequence, dtype=np.float32)
    signals = signal_diagnostics(query)
    by_label: dict[str, list[dict]] = {}
    for item in examples:
        by_label.setdefault(item["label"], []).append(item)
    ready = {label: items for label, items in by_label.items() if len(items) >= MIN_EXAMPLES_PER_SIGN}
    if len(ready) < 2:
        raise ValueError(
            "Not enough signs to recognize yet. The team needs at least 2 signs with "
            f"{MIN_EXAMPLES_PER_SIGN} or more examples each."
        )

    ranked = sorted(
        (sign_score([sequence_distance(query, item["frames"]) for item in items]), label)
        for label, items in ready.items()
    )
    best_distance, best_label = ranked[0]
    gap = (ranked[1][0] - best_distance) if len(ranked) > 1 else 0.0
    hands_ok = signals["hands_frames"] >= PREDICT_MIN_HANDS_RATIO * max(int(signals["frames_analyzed"]), 1)
    confidence = max(0.0, min(1.0, 1.0 - best_distance / CONFIRM_DISTANCE))
    if hands_ok and best_distance < ACCEPT_DISTANCE and (len(ranked) == 1 or gap > ACCEPT_GAP):
        decision, reason = "accepted", "Matched sign examples."
    elif hands_ok and best_distance < CONFIRM_DISTANCE:
        decision, reason = "confirm", "Close match. Please confirm whether this was the sign."
    elif not hands_ok:
        decision, reason = "rejected", "Hands were not visible enough. Please repeat with both hands in frame."
    else:
        decision, reason = "rejected", "Uncertain; please repeat or add more examples."

    best_items = ready[best_label]
    kinds = [item.get("kind") or DEFAULT_KIND for item in best_items]
    kind = max(sorted(set(kinds)), key=kinds.count)
    accepted = decision == "accepted"
    return {
        "label": best_label if accepted else "",
        "suggestion": best_label,
        "confidence": round(confidence, 3),
        "accepted": accepted,
        "decision": decision,
        "kind": kind,
        "reason": reason,
        "ranking": [{"label": label, "distance": round(distance, 4)} for distance, label in ranked[:3]],
        "taught_by": len({item.get("owner") for item in best_items}),
        "signals": signals,
    }


def vocabulary_stats(examples: list[dict]) -> dict:
    """Counts only (no sign names, no people), for the page header."""
    counts: dict[str, int] = {}
    for item in examples:
        counts[item["label"]] = counts.get(item["label"], 0) + 1
    return {
        "signs": sum(1 for count in counts.values() if count >= MIN_EXAMPLES_PER_SIGN),
        "examples": len(examples),
        "people": len({item.get("owner") for item in examples}),
    }
