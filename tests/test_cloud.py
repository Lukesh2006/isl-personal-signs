"""Tests for the cloud version (cloud/api): same results as the engine, and the API.

PocketBase is replaced by an in-memory fake, so these run offline.
Run: python -m unittest discover -s tests -v
"""

import importlib
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from personal_signs import engine

CLOUD_API = Path(__file__).resolve().parents[1] / "cloud" / "api"
sys.path.insert(0, str(CLOUD_API))
core = importlib.import_module("_core")
pb = importlib.import_module("_pocketbase")


def _sequence(offset=0.0, motion=0.15, seed=0, frames=16, hands=True, face=False):
    rng = np.random.default_rng(seed)
    base = np.random.default_rng(42).uniform(0.2, 0.8, size=(75, 3)).astype(np.float32)
    rows = []
    for index in range(frames):
        points = base.copy()
        points[:, 0] += offset + motion * np.sin(index / 2.0)
        points += rng.normal(0.0, 0.001, size=points.shape).astype(np.float32)
        if not hands:
            points[33:] = 0.0
        values = np.zeros(core.FEATURE_COUNT, dtype=np.float32)
        values[: core.LANDMARK_VALUE_COUNT] = points.reshape(-1)
        if face:
            values[core.LANDMARK_VALUE_COUNT:core.FACE_PRESENT_INDEX] = rng.uniform(0, 1, 52)
            values[core.FACE_PRESENT_INDEX] = 1.0
        rows.append(values.tolist())
    return rows


class SameAsEngine(unittest.TestCase):
    def test_constants_match(self):
        for name in ["FEATURE_COUNT", "LANDMARK_VALUE_COUNT", "FACE_PRESENT_INDEX", "FRAME_COUNT", "PREDICT_FRAMES",
                     "MIN_HANDS_RATIO", "MIN_BODY_RATIO", "MIN_MOTION", "CONSISTENCY_MAX", "VERY_DIFFERENT_MAX",
                     "CONFUSION_MARGIN", "FIRST_CLIP_CONFUSION_MAX", "ACCEPT_DISTANCE", "ACCEPT_GAP",
                     "CONFIRM_DISTANCE", "PREDICT_MIN_HANDS_RATIO", "NEAREST_EXAMPLES"]:
            self.assertEqual(getattr(core, name), getattr(engine, name), name)

    def test_distances_match(self):
        rng = np.random.default_rng(1)
        for trial in range(20):
            first = np.asarray(_sequence(offset=rng.uniform(-0.1, 0.1), seed=trial, face=trial % 2 == 0,
                                         frames=int(rng.integers(4, 17))), dtype=np.float32)
            second = np.asarray(_sequence(seed=trial + 100, face=trial % 3 == 0, hands=trial % 5 != 0),
                                dtype=np.float32)
            self.assertAlmostEqual(core.sequence_distance(first, second), engine.sequence_distance(first, second), places=6)

    def test_gate_matches(self):
        same = [np.asarray(_sequence(seed=s), dtype=np.float32) for s in range(3)]
        others = {"thank_you": [np.asarray(_sequence(offset=0.3, seed=s), dtype=np.float32) for s in range(3)]}
        for query in [_sequence(seed=9), _sequence(offset=0.5, seed=9), _sequence(motion=0.0, seed=9),
                      _sequence(hands=False, seed=9), _sequence(offset=0.31, seed=9)]:
            self.assertEqual(core.assess_sample(query, same, others), engine.assess_sample(query, same, others))
            self.assertEqual(core.assess_sample(query, [], {}), engine.assess_sample(query, [], {}))


class Recognition(unittest.TestCase):
    def _examples(self):
        items = []
        for label, offset, owner in [("hello", 0.0, "a"), ("hello", 0.0, "b"), ("hello", 0.0, "b"),
                                      ("water", 0.4, "a"), ("water", 0.4, "a"), ("water", 0.4, "a"),
                                      ("rare", 0.8, "c")]:
            items.append({"label": label, "kind": "isl_variant", "owner": owner,
                          "frames": np.asarray(_sequence(offset=offset, seed=len(items)), dtype=np.float32)})
        return items

    def test_uses_everyones_examples(self):
        result = core.recognize(_sequence(seed=50, frames=8), self._examples())
        self.assertEqual(result["decision"], "accepted")
        self.assertEqual(result["label"], "hello")
        self.assertEqual(result["taught_by"], 2)  # people a and b, never named
        self.assertNotIn("rare", [item["label"] for item in result["ranking"]])  # fewer than 3 examples

    def test_needs_two_ready_signs(self):
        with self.assertRaises(ValueError):
            core.recognize(_sequence(frames=8), self._examples()[:4])

    def test_stats_are_counts_only(self):
        self.assertEqual(core.vocabulary_stats(self._examples()), {"signs": 2, "examples": 7, "people": 3})

    def test_label_key(self):
        self.assertEqual(core.label_key("  Thank   you "), "thank_you")
        with self.assertRaises(ValueError):
            core.label_key("../etc")

    def test_parse_frames_checks_shape(self):
        with self.assertRaises(ValueError):
            core.parse_frames([[0.0] * 10] * 8, 16)
        with self.assertRaises(ValueError):
            core.parse_frames([[float("nan")] * 278] * 8, 16)
        self.assertEqual(core.parse_frames(_sequence(frames=8), 16).shape, (8, 278))


class FakePocketBase:
    """Stands in for _pocketbase: users by token, examples in memory."""

    def __init__(self):
        self.users = {"tok-a": {"id": "useraaaaaaaaaaa", "email": "a@x.com", "name": "A"},
                      "tok-b": {"id": "userbbbbbbbbbbb", "email": "b@x.com", "name": "B"}}
        self.records = {}
        self.counter = 0

    def verify_user(self, token):
        user = self.users.get((token or "").removeprefix("Bearer ").strip())
        if not user:
            raise pb.AuthError("Please log in again.")
        return user

    def team_examples(self):
        return [{"id": rid, **{k: r[k] for k in ("label", "kind", "owner")}, "frames": np.asarray(r["frames"], dtype=np.float32)}
                for rid, r in self.records.items()]

    def own_examples(self, user_id):
        return [{"id": rid, "label": r["label"], "kind": r["kind"], "gate": r["gate"], "created": "2026-12-09 10:00:00.000Z"}
                for rid, r in self.records.items() if r["owner"] == user_id]

    def own_frames(self, user_id):
        return [e for e in self.team_examples() if e["owner"] == user_id]

    def create_example(self, user, label, kind, frames, gate, clip, clip_type):
        self.counter += 1
        rid = f"rec{self.counter:012d}"
        self.records[rid] = {"owner": user["id"], "email": user["email"], "label": label, "kind": kind,
                             "frames": frames, "gate": gate, "clip": clip}
        return {"id": rid}

    def delete_example(self, user_id, record_id):
        record = self.records.get(record_id)
        if not record or record["owner"] != user_id:
            raise pb.NotFound("That example no longer exists.")
        del self.records[record_id]


class CloudApi(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient

        self.fake = FakePocketBase()
        self.patches = [patch.object(pb, name, getattr(self.fake, name)) for name in
                        ["verify_user", "team_examples", "own_examples", "own_frames", "create_example", "delete_example"]]
        for p in self.patches:
            p.start()
        os.environ["PB_URL"] = "https://pb.example"
        self.index = importlib.import_module("index")
        self.client = TestClient(self.index.app)

    def tearDown(self):
        for p in self.patches:
            p.stop()
        os.environ.pop("PB_URL", None)

    def add(self, token, label, offset, seed, confirm=False, kind=None):
        data = {"label": label, "frames": json.dumps(_sequence(offset=offset, seed=seed)), "confirm": str(confirm).lower()}
        if kind:
            data["kind"] = kind
        return self.client.post("/api/examples", data=data, files={"clip": ("c.webm", b"\x1a\x45\xdf\xa3data", "video/webm")},
                                headers={"Authorization": f"Bearer {token}"})

    def test_login_required(self):
        self.assertEqual(self.client.get("/api/me/examples").status_code, 401)
        self.assertEqual(self.client.get("/api/me/examples", headers={"Authorization": "Bearer nope"}).status_code, 401)
        self.assertEqual(self.client.get("/api/health").status_code, 200)
        self.assertEqual(self.client.get("/api/config").json()["pocketbase_url"], "https://pb.example")

    def test_new_account_sees_no_signs_but_recognizes_team_signs(self):
        for seed in range(3):
            self.assertTrue(self.add("tok-a", "Hello", 0.0, seed).json()["saved"])
            self.assertTrue(self.add("tok-a", "Water", 0.4, seed + 10).json()["saved"])
        # B is new: nothing listed...
        mine = self.client.get("/api/me/examples", headers={"Authorization": "Bearer tok-b"}).json()
        self.assertEqual(mine["signs"], {})
        self.assertEqual(mine["user"]["email"], "b@x.com")
        # ...but recognition uses A's examples.
        response = self.client.post("/api/recognize", json={"frames": _sequence(seed=77, frames=8)},
                                    headers={"Authorization": "Bearer tok-b"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["label"], "hello")
        stats = self.client.get("/api/stats", headers={"Authorization": "Bearer tok-b"}).json()
        self.assertEqual(stats, {"signs": 2, "examples": 6, "people": 1})

    def test_examples_are_filed_under_the_callers_email(self):
        self.add("tok-b", "hello", 0.0, 1)
        record = next(iter(self.fake.records.values()))
        self.assertEqual((record["owner"], record["email"], record["label"]), ("userbbbbbbbbbbb", "b@x.com", "hello"))
        self.assertTrue(record["clip"])

    def test_gate_rejects_bad_clip_and_asks_before_doubtful(self):
        rejected = self.client.post("/api/examples", data={"label": "x", "frames": json.dumps(_sequence(motion=0.0))},
                                    headers={"Authorization": "Bearer tok-a"}).json()
        self.assertEqual((rejected["decision"], rejected["saved"]), ("rejected", False))
        for seed in range(3):
            self.add("tok-a", "hello", 0.0, seed)
        doubtful = self.add("tok-a", "hello", 0.5, 9).json()
        self.assertEqual((doubtful["decision"], doubtful["saved"]), ("needs_confirmation", False))
        self.assertTrue(self.add("tok-a", "hello", 0.5, 9, confirm=True).json()["saved"])

    def test_kind_conflict_and_delete_only_own(self):
        self.add("tok-a", "hello", 0.0, 1, kind="isl_variant")
        conflict = self.add("tok-a", "hello", 0.0, 2, kind="custom_gesture")
        self.assertEqual(conflict.status_code, 400)
        record_id = next(iter(self.fake.records))
        self.assertEqual(self.client.delete(f"/api/examples/{record_id}", headers={"Authorization": "Bearer tok-b"}).status_code, 404)
        self.assertEqual(self.client.delete(f"/api/examples/{record_id}", headers={"Authorization": "Bearer tok-a"}).status_code, 200)
        self.assertEqual(self.fake.records, {})

    def test_bad_frames_are_refused(self):
        response = self.client.post("/api/recognize", json={"frames": [[0.0] * 5]}, headers={"Authorization": "Bearer tok-a"})
        self.assertEqual(response.status_code, 400)


class PocketBaseClient(unittest.TestCase):
    def test_multipart_contains_fields_and_file(self):
        body, content_type = pb._multipart({"label": "hello"}, "clip", "c.webm", b"VIDEO", "video/webm")
        self.assertIn("multipart/form-data; boundary=", content_type)
        self.assertIn(b'name="label"\r\n\r\nhello', body)
        self.assertIn(b'filename="c.webm"', body)
        self.assertIn(b"VIDEO", body)

    def test_cache_drops_deleted_records(self):
        calls = []

        def fake_list(filter_text="", fields="", sort=""):
            calls.append((filter_text, fields))
            frames = _sequence(frames=4)
            if fields == "id":
                return [{"id": "r1"}]  # r2 was deleted elsewhere
            if filter_text:
                return []  # nothing changed since the first load
            return [{"id": "r1", "label": "a", "owner": "u", "frames": frames, "updated": "2026-01-01"},
                    {"id": "r2", "label": "b", "owner": "u", "frames": frames, "updated": "2026-01-02"}]

        with patch.object(pb, "_list", fake_list):
            pb._examples.clear()
            self.assertEqual(len(pb.team_examples()), 2)
            self.assertEqual([e["id"] for e in pb.team_examples()], ["r1"])
            self.assertEqual(calls[-2][0], 'updated >= "2026-01-02"')
        pb._examples.clear()


if __name__ == "__main__":
    unittest.main()
