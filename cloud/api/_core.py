"""Matching logic for the cloud version: numpy only, no MediaPipe or OpenCV.

The browser turns each clip into feature frames (278 numbers each, the same
layout as ``personal_signs.landmarks``) and sends only those numbers.

Metric version 2 (``sequence_distance``) compares signs in body-relative units:
every frame is centred on the shoulders and divided by the shoulder width, the
y axis is put into the same units as x (the video's shape), and the arm pose,
each hand's position and each hand's shape are compared separately. That makes
a sign look the same from a phone held upright, a laptop webcam, near or far.
Cut-offs come from 40 real clips of two signers (see docs/accuracy.md).

``legacy_sequence_distance`` is the original screen-coordinate metric of
``personal_signs.engine``; ``tests/test_cloud.py`` checks it still matches.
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
LEFT_HAND_OFFSET = POSE_POINTS * 3  # 99
RIGHT_HAND_OFFSET = LEFT_HAND_OFFSET + HAND_POINTS * 3  # 162

FRAME_COUNT = 16  # frames per teaching clip
PREDICT_FRAMES = 8  # frames per recognition clip
METRIC_VERSION = 2

SAFE_LABEL = re.compile(r"^[\w -]{1,40}$", re.UNICODE)
KINDS = {"isl_variant", "custom_gesture"}
KIND_NAMES = {"isl_variant": "your way of an ISL sign", "custom_gesture": "your own custom gesture"}
DEFAULT_KIND = "isl_variant"

# Reliability gate. Tracking limits are as in personal_signs.engine; the distance
# limits are in metric-2 units (same signer, same sign: median 0.44, max 0.78;
# same signer, different signs: 1st percentile 0.31).
MIN_HANDS_RATIO = 0.6
MIN_BODY_RATIO = 0.6
MIN_MOTION = 0.012
CONSISTENCY_MAX = 0.55  # above this a clip is saved with a "differs from the others" note
VERY_DIFFERENT_MAX = 0.80  # above this (to its closest examples) a clip needs the user's OK
CONFUSION_MARGIN = 0.05
FIRST_CLIP_CONFUSION_MAX = 0.30

# Prediction bands (metric 2). Same-signer correct matches: median 0.38, 90th
# percentile 0.50. A sign taught only by someone else: median 0.71, so the
# confirm band reaches 0.80 and "Yes" turns it into the person's own example.
ACCEPT_DISTANCE = 0.45
ACCEPT_GAP = 0.08
CONFIRM_DISTANCE = 0.80
PREDICT_MIN_HANDS_RATIO = 0.5
# A sign's score is the mean distance to its few closest examples (2 scored best
# on real clips: robust to one odd example without diluting a sign taught 3 times).
NEAREST_EXAMPLES = 2

# A sign joins the shared vocabulary once the team has taught it this many times.
MIN_EXAMPLES_PER_SIGN = 3

# Body-relative features ----------------------------------------------------------
# Upper-body points that move when signing: nose, elbows, wrists and the pose
# model's own finger points (they survive when the hand model misses a hand).
BODY_POINTS = [0, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22]
LEFT_SHOULDER, RIGHT_SHOULDER = 11, 12
WEIGHT_BODY = 1.0  # mean point distance, in shoulder widths
WEIGHT_HAND_LOCATION = 0.5  # wrist position, in shoulder widths
WEIGHT_HAND_SHAPE = 0.5  # finger points relative to the wrist, in hand sizes
WEIGHT_FACE = 0.0  # expression scores are too take-dependent to help isolated signs
PENALTY_BODY_MISSING = 0.5  # body tracked in one frame but not the other
PENALTY_HAND_MISSING = 0.3  # a hand seen in one frame but not the other
MIN_HAND_POINTS = 12
# Shoulder width / nose-to-shoulder height in isotropic units is about 1.66 for
# adults; it recovers a clip's video shape when the browser did not send it.
BODY_ASPECT_CONSTANT = 1.66
DEFAULT_ASPECT = 4 / 3
ASPECT_LIMITS = (0.45, 2.2)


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


def parse_aspect(value) -> float | None:
    """The video's width / height as the browser reported it, or None when unknown."""
    try:
        aspect = float(value)
    except (TypeError, ValueError):
        return None
    if not np.isfinite(aspect) or not ASPECT_LIMITS[0] <= aspect <= ASPECT_LIMITS[1]:
        return None
    return aspect


def estimate_aspect(frames: np.ndarray) -> float:
    """Guess width / height from body proportions (shoulder width vs nose-to-shoulder height)."""
    pose = np.asarray(frames, dtype=np.float32)[:, :99].reshape(len(frames), 33, 3)
    seen = np.linalg.norm(pose, axis=2) > 1e-5
    ok = seen[:, 0] & seen[:, LEFT_SHOULDER] & seen[:, RIGHT_SHOULDER]
    if not ok.any():
        return DEFAULT_ASPECT
    pose = pose[ok]
    width = np.abs(pose[:, LEFT_SHOULDER, 0] - pose[:, RIGHT_SHOULDER, 0])
    height = np.abs(pose[:, 0, 1] - (pose[:, LEFT_SHOULDER, 1] + pose[:, RIGHT_SHOULDER, 1]) / 2)
    good = (width > 1e-3) & (height > 1e-3)
    if not good.any():
        return DEFAULT_ASPECT
    ratio = float(np.median(width[good] / height[good]))
    return float(np.clip(BODY_ASPECT_CONSTANT / ratio, *ASPECT_LIMITS))


# Hands hanging at the sides are this many shoulder widths below the shoulder line
# or more; frames like that at the start and end of a clip are not part of the sign.
REST_WRIST_Y = 1.5
MIN_ACTIVE_FRAMES = 6


def active_span(frames) -> tuple[int, int]:
    """[start, end) of the frames where at least one wrist is raised above rest position."""
    raw = np.asarray(frames, dtype=np.float32)
    count = len(raw)
    if count <= MIN_ACTIVE_FRAMES:
        return 0, count
    pose = raw[:, :99].reshape(count, 33, 3)
    seen = np.linalg.norm(pose, axis=2) > 1e-5
    shoulders = seen[:, LEFT_SHOULDER] & seen[:, RIGHT_SHOULDER]
    centre_y = (pose[:, LEFT_SHOULDER, 1] + pose[:, RIGHT_SHOULDER, 1]) / 2
    width = np.maximum(np.abs(pose[:, LEFT_SHOULDER, 0] - pose[:, RIGHT_SHOULDER, 0]), 1e-3)

    def resting(index: int) -> bool:
        if not shoulders[index]:
            return True
        heights = [(pose[index, wrist, 1] - centre_y[index]) / width[index] for wrist in (15, 16) if seen[index, wrist]]
        return all(height > REST_WRIST_Y for height in heights) if heights else True

    start, end = 0, count
    while end - start > MIN_ACTIVE_FRAMES and resting(start):
        start += 1
    while end - start > MIN_ACTIVE_FRAMES and resting(end - 1):
        end -= 1
    return start, end


def trim_rest(frames) -> np.ndarray:
    """The frames of a clip without the rest position at its start and end."""
    raw = np.asarray(frames, dtype=np.float32)
    start, end = active_span(raw)
    return raw[start:end]


def prepare(frames, aspect: float | None = None) -> dict:
    """Body-relative groups and presence masks for a sequence of raw 278-number frames.

    Rest frames at both ends are dropped first, so a clip that starts with the
    arms down compares like one that starts mid-sign.
    """
    raw = trim_rest(frames)
    count = len(raw)
    aspect = aspect or estimate_aspect(raw)
    pose = raw[:, :99].reshape(count, 33, 3).copy()
    left = raw[:, LEFT_HAND_OFFSET:LEFT_HAND_OFFSET + 63].reshape(count, 21, 3).copy()
    right = raw[:, RIGHT_HAND_OFFSET:RIGHT_HAND_OFFSET + 63].reshape(count, 21, 3).copy()
    # Put y into the same units as x (fractions of the width) so shapes are not squashed.
    for group in (pose, left, right):
        seen = np.linalg.norm(group, axis=2) > 1e-5
        group[:, :, 1] = np.where(seen, group[:, :, 1] / aspect, group[:, :, 1])

    pose_seen = np.linalg.norm(pose, axis=2) > 1e-5
    pose_ok = pose_seen[:, LEFT_SHOULDER] & pose_seen[:, RIGHT_SHOULDER]
    centre = (pose[:, LEFT_SHOULDER, :2] + pose[:, RIGHT_SHOULDER, :2]) / 2
    scale = np.linalg.norm(pose[:, LEFT_SHOULDER, :2] - pose[:, RIGHT_SHOULDER, :2], axis=1)
    scale = np.where(scale > 1e-3, scale, 0.25)
    body = (pose[:, BODY_POINTS, :2] - centre[:, None, :]) / scale[:, None, None]
    body_mask = pose_ok[:, None] & pose_seen[:, BODY_POINTS]

    hands = []
    for hand in (left, right):
        seen = (np.linalg.norm(hand, axis=2) > 1e-5).sum(axis=1) >= MIN_HAND_POINTS
        wrist = hand[:, 0, :2]
        location = (wrist - centre) / scale[:, None]
        size = np.linalg.norm(hand[:, 9, :2] - wrist, axis=1)  # wrist to middle-finger base
        size = np.where(size > 1e-4, size, 0.05)
        shape = (hand[:, 1:, :2] - wrist[:, None, :]) / size[:, None, None]
        hands.append({"seen": seen & pose_ok, "location": location, "shape": shape})

    return {
        "frames": count,
        "aspect": aspect,
        "body": body,
        "body_mask": body_mask,
        "pose_ok": pose_ok,
        "hands": hands,
        "face": raw[:, LANDMARK_VALUE_COUNT:FACE_PRESENT_INDEX],
        "face_seen": raw[:, FACE_PRESENT_INDEX] > 0.5,
    }


def _prepared(item, aspect: float | None = None) -> dict:
    """`prepare` for raw frames, an example dict (cached under "prepared") or an already prepared dict."""
    if isinstance(item, dict):
        if "body" in item:
            return item
        cached = item.get("prepared")
        if cached is None:
            cached = item["prepared"] = prepare(item["frames"], parse_aspect(item.get("aspect")))
        return cached
    return prepare(item, aspect)


# Distances ------------------------------------------------------------------------

def pairwise_frame_distances(first: dict, second: dict) -> np.ndarray:
    """Distance between every frame of `first` and every frame of `second` (prepared dicts)."""
    table = np.zeros((first["frames"], second["frames"]), dtype=np.float32)

    both = first["pose_ok"][:, None] & second["pose_ok"][None, :]
    one = first["pose_ok"][:, None] ^ second["pose_ok"][None, :]
    common = first["body_mask"][:, None, :] & second["body_mask"][None, :, :]
    gaps = np.linalg.norm(first["body"][:, None] - second["body"][None, :], axis=3)
    count = common.sum(axis=2)
    body = np.where(count > 0, (gaps * common).sum(axis=2) / np.maximum(count, 1), 0.0)
    table += WEIGHT_BODY * np.where(both, body, np.where(one, PENALTY_BODY_MISSING, 0.0))

    for hand_a, hand_b in zip(first["hands"], second["hands"]):
        both = hand_a["seen"][:, None] & hand_b["seen"][None, :]
        one = hand_a["seen"][:, None] ^ hand_b["seen"][None, :]
        location = np.linalg.norm(hand_a["location"][:, None] - hand_b["location"][None, :], axis=2)
        shape = np.linalg.norm(hand_a["shape"][:, None] - hand_b["shape"][None, :], axis=3).mean(axis=2)
        table += np.where(both, WEIGHT_HAND_LOCATION * location + WEIGHT_HAND_SHAPE * shape,
                          np.where(one, PENALTY_HAND_MISSING, 0.0))

    if WEIGHT_FACE:
        both = first["face_seen"][:, None] & second["face_seen"][None, :]
        face = np.abs(first["face"][:, None] - second["face"][None, :]).mean(axis=2)
        table += WEIGHT_FACE * np.where(both, face, 0.0)
    return table


def _dtw(local: np.ndarray) -> float:
    rows, columns = local.shape
    local = local.tolist()
    previous = [0.0] + [float("inf")] * columns
    for row in range(rows):
        current = [float("inf")] * (columns + 1)
        local_row = local[row]
        for column in range(1, columns + 1):
            current[column] = local_row[column - 1] + min(previous[column], current[column - 1], previous[column - 1])
        previous = current
    return previous[columns] / max(rows + columns, 1)


def sequence_distance(first, second, first_aspect: float | None = None, second_aspect: float | None = None) -> float:
    """Dynamic time warping between two signs in body-relative units (metric 2).

    Each argument is raw frames (with an optional known aspect), an example dict
    or a prepared dict.
    """
    return _dtw(pairwise_frame_distances(_prepared(first, first_aspect), _prepared(second, second_aspect)))


def sign_score(distances: list[float]) -> float:
    return float(np.mean(sorted(distances)[:NEAREST_EXAMPLES]))


# The original metric (screen coordinates), kept for comparison and the parity test --

def legacy_pairwise_frame_distances(first: np.ndarray, second: np.ndarray) -> np.ndarray:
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


def legacy_sequence_distance(first, second) -> float:
    """The metric of personal_signs.engine.sequence_distance (screen coordinates)."""
    return _dtw(legacy_pairwise_frame_distances(np.asarray(first, dtype=np.float32), np.asarray(second, dtype=np.float32)))


# Diagnostics ---------------------------------------------------------------------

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
        "left_hand_frames": int((left_points >= MIN_HAND_POINTS).sum()),
        "right_hand_frames": int((right_points >= MIN_HAND_POINTS).sum()),
        "hands_frames": int(((left_points >= MIN_HAND_POINTS) | (right_points >= MIN_HAND_POINTS)).sum()),
        "face_frames": int((frames[:, FACE_PRESENT_INDEX] > 0.5).sum()),
        "motion_score": round(float(np.abs(np.diff(frames[:, :LANDMARK_VALUE_COUNT], axis=0)).mean()), 4)
        if len(frames) > 1
        else 0.0,
    }


# Reliability gate ------------------------------------------------------------------

def assess_sample(sequence, same_label: list, other_labels: dict[str, list], aspect: float | None = None) -> dict:
    """Decide whether a new clip is reliable enough to become an example.

    Tracking failures are hard rejections. Inconsistency with the person's other
    clips of the same sign, or closeness to a different sign, only asks them.
    `same_label` / `other_labels` hold raw frames or example dicts.
    """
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

    prepared_query = prepare(query, aspect)
    warnings: list[str] = []
    notes: list[str] = []
    own_score = None
    if same_label:
        own_distances = [sequence_distance(prepared_query, example) for example in same_label]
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
            (sign_score([sequence_distance(prepared_query, example) for example in examples]), label)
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

def ready_signs(examples: list[dict]) -> dict[str, list[dict]]:
    """Examples grouped by sign, keeping signs taught at least MIN_EXAMPLES_PER_SIGN times."""
    by_label: dict[str, list[dict]] = {}
    for item in examples:
        by_label.setdefault(item["label"], []).append(item)
    return {label: items for label, items in by_label.items() if len(items) >= MIN_EXAMPLES_PER_SIGN}


def recognize(sequence, examples: list[dict], aspect: float | None = None) -> dict:
    """Match a clip to every example (dicts with label, kind, owner, frames).

    Only signs the team has taught at least MIN_EXAMPLES_PER_SIGN times take part.
    The answer never names who taught a sign.
    """
    query = np.asarray(sequence, dtype=np.float32)
    signals = signal_diagnostics(query)
    ready = ready_signs(examples)
    if len(ready) < 2:
        raise ValueError(
            "Not enough signs to recognize yet. The team needs at least 2 signs with "
            f"{MIN_EXAMPLES_PER_SIGN} or more examples each."
        )

    prepared_query = prepare(query, aspect)
    ranked = sorted(
        (sign_score([sequence_distance(prepared_query, item) for item in items]), label)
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
        "gap": round(gap, 4),
        "taught_by": len({item.get("owner") for item in best_items}),
        "metric": METRIC_VERSION,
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


# Showing a sign (text to sign) -------------------------------------------------------

def vocabulary(examples: list[dict]) -> list[dict]:
    """Every taught sign by name: how many examples, whether it can be recognized and shown, its word type."""
    by_label: dict[str, list[dict]] = {}
    for item in examples:
        by_label.setdefault(item["label"], []).append(item)
    signs = []
    for label, items in sorted(by_label.items()):
        pos_votes = [item.get("pos") for item in items if item.get("pos")]
        signs.append({
            "label": label,
            "examples": len(items),
            "ready": len(items) >= MIN_EXAMPLES_PER_SIGN,
            "has_clip": any(item.get("clip_path") for item in items),
            "kind": max(sorted({item.get("kind") or DEFAULT_KIND for item in items}),
                        key=[item.get("kind") or DEFAULT_KIND for item in items].count),
            "pos": max(sorted(set(pos_votes)), key=pos_votes.count) if pos_votes else None,
        })
    return signs


# Words that ISL leaves out (articles, "is/am/are", most prepositions) are skipped
# quietly when signing a sentence back, unless someone has taught them as a sign.
FILLER_WORDS = {"a", "an", "the", "is", "am", "are", "was", "were", "be", "to", "of", "for", "and", "please", "do", "does",
                "did", "will", "very", "so", "at", "in", "on", "with"}

# Spellings and near-synonyms mapped onto sign names (compared on letters only).
SYNONYMS = {
    "thanks": "thankyou", "thx": "thankyou", "thankyouverymuch": "thankyou",
    "hi": "hello", "hey": "hello", "namaste": "hello", "namaskar": "hello",
    "im": "i", "me": "i", "myself": "i", "ive": "i",
    "ok": "alright", "okay": "alright", "allright": "alright", "fine": "alright",
    "morning": "goodmorning", "gm": "goodmorning", "evening": "goodevening", "night": "goodnight", "gn": "goodnight",
    "afternoon": "goodafternoon", "howru": "howareyou", "howryou": "howareyou", "howdoyoudo": "howareyou",
    "u": "you", "ur": "you", "yall": "youplural", "youall": "youplural", "everyone": "youplural",
    "dad": "father", "papa": "father", "appa": "father", "mom": "mother", "mum": "mother", "amma": "mother",
    "kid": "child", "children": "child", "kids": "child", "lady": "woman", "guy": "man",
    "ill": "sick", "unwell": "sick", "glad": "happy", "pleased": "happy",
    "phone": "telephone", "mobile": "telephone", "cell": "telephone", "tshirt": "tshirt", "tee": "tshirt",
    "doctor": "medicine", "home": "house", "auto": "car", "cycle": "bicycle", "bike": "bicycle", "aeroplane": "plane",
    "airplane": "plane", "flight": "plane", "station": "trainstation", "ticket": "trainticket",
}


def _canonical(text: str) -> str:
    return "".join(ch for ch in text.lower() if ch.isalnum())


def words_to_labels(text: str, labels: set[str]) -> list[dict]:
    """Split a sentence into sign names, as forgiving as possible.

    "Thank-you", "thankyou" and "thank you" all find thank_you; plurals and
    synonyms are tried; words ISL does not sign are marked as filler.
    """
    by_canon: dict[str, str] = {}
    for label in sorted(labels):
        by_canon.setdefault(_canonical(label), label)
    text = (text or "").replace("'", "").replace("’", "")
    words = [w for w in re.split(r"[^\w]+", text.lower()) if w]
    found: list[dict] = []
    index = 0

    def lookup(candidate: str) -> str | None:
        for form in (candidate, SYNONYMS.get(candidate, ""), candidate[:-1] if candidate.endswith("s") else "",
                     candidate[:-2] if candidate.endswith("es") else "", SYNONYMS.get(candidate[:-1] if candidate.endswith("s") else "", "")):
            if form and form in by_canon:
                return by_canon[form]
        return None

    while index < len(words):
        match = None
        for length in (4, 3, 2, 1):
            label = lookup(_canonical("".join(words[index:index + length]))) if index + length <= len(words) else None
            if label:
                match = (label, length)
                break
        if match:
            found.append({"word": " ".join(words[index:index + match[1]]), "label": match[0]})
            index += match[1]
        else:
            found.append({"word": words[index], "label": None, "filler": words[index] in FILLER_WORDS})
            index += 1
    return found


_MEDOID_LIMIT = 12


def best_example(items: list[dict], prefer_owner: str | None = None) -> dict | None:
    """The most typical example with a video of a sign: the person's own if they have one.

    Typical = the example with the smallest total distance to the sign's other
    examples (the medoid), so an odd take is never the one shown.
    """
    with_clip = [item for item in items if item.get("clip_path")]
    if not with_clip:
        return None
    own = [item for item in with_clip if prefer_owner and item.get("owner") == prefer_owner]
    pool = own or with_clip
    if len(pool) <= 2:
        return pool[0]
    pool = pool[:_MEDOID_LIMIT]
    totals = []
    for index, item in enumerate(pool):
        totals.append(sum(sequence_distance(item, other) for j, other in enumerate(pool) if j != index))
    return pool[int(np.argmin(totals))]
