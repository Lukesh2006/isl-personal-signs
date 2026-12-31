"""Tests for the cloud version (cloud/api): same results as the engine, and the API.

Supabase is replaced by an in-memory fake, so these run offline.
Run: python -m unittest discover -s tests -v
"""

import importlib
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock
from unittest.mock import patch

import numpy as np

from personal_signs import engine

CLOUD_API = Path(__file__).resolve().parents[1] / "cloud" / "api"
sys.path.insert(0, str(CLOUD_API))
core = importlib.import_module("_core")
store = importlib.import_module("_supabase")
grammar = importlib.import_module("_grammar")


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
        # Frame layout and tracking limits are shared; the distance cut-offs are metric-2 values.
        for name in ["FEATURE_COUNT", "LANDMARK_VALUE_COUNT", "FACE_PRESENT_INDEX", "FRAME_COUNT", "PREDICT_FRAMES",
                     "MIN_HANDS_RATIO", "MIN_BODY_RATIO", "MIN_MOTION", "PREDICT_MIN_HANDS_RATIO"]:
            self.assertEqual(getattr(core, name), getattr(engine, name), name)

    def test_legacy_distances_match(self):
        rng = np.random.default_rng(1)
        for trial in range(20):
            first = np.asarray(_sequence(offset=rng.uniform(-0.1, 0.1), seed=trial, face=trial % 2 == 0,
                                         frames=int(rng.integers(4, 17))), dtype=np.float32)
            second = np.asarray(_sequence(seed=trial + 100, face=trial % 3 == 0, hands=trial % 5 != 0),
                                dtype=np.float32)
            self.assertAlmostEqual(core.legacy_sequence_distance(first, second), engine.sequence_distance(first, second), places=6)

    def test_tracking_rejections_match(self):
        # Hard rejections (hands, body, movement) are the same rules as the engine.
        for query in [_sequence(motion=0.0, seed=9), _sequence(hands=False, seed=9)]:
            ours, theirs = core.assess_sample(query, [], {}), engine.assess_sample(query, [], {})
            self.assertEqual((ours["decision"], ours["reasons"]), (theirs["decision"], theirs["reasons"]))


def _person(frames=16, seed=0, shift=(0.0, 0.0), scale=1.0, aspect=4 / 3, motion=0.15, hands=True):
    """A signer with shoulders, arms and hands, moved/resized/reshaped like a different camera."""
    rng = np.random.default_rng(seed)
    rows = []
    for index in range(frames):
        values = np.zeros(core.FEATURE_COUNT, dtype=np.float32)
        pose = np.zeros((33, 3), dtype=np.float32)
        swing = motion * np.sin(index / 2.0)
        lift = abs(motion) * np.cos(index / 2.0)
        pose[0] = (0.5, 0.26, 0)                       # nose
        pose[11], pose[12] = (0.60, 0.42, 0), (0.40, 0.42, 0)  # shoulders (width 0.2)
        pose[13], pose[14] = (0.66 + swing / 2, 0.55 - lift / 2, 0), (0.34 - swing / 2, 0.55 - lift / 2, 0)  # elbows
        pose[15], pose[16] = (0.62 + swing, 0.40 - lift, 0), (0.38 - swing, 0.40 - lift, 0)  # wrists
        for point in (17, 19, 21):
            pose[point] = pose[15] + (0.02, -0.03, 0)
        for point in (18, 20, 22):
            pose[point] = pose[16] + (-0.02, -0.03, 0)
        for point in range(23, 33):
            pose[point] = (0.5, 0.9, 0)
        hand = np.zeros((21, 3), dtype=np.float32)
        if hands:
            hand[:, 0] = np.linspace(0, 0.06, 21)
            hand[:, 1] = -np.linspace(0, 0.08, 21)
            hand[9] = (0.02, -0.05, 0)
        left = hand + pose[15]
        right = hand * (1, 1, 1) + pose[16]
        if not hands:
            left[:] = 0
            right[:] = 0
        # camera: shift, zoom, and the picture's shape. y is stored as a fraction of the
        # height, so the same figure in a taller picture has smaller y spans.
        for group in (pose, left, right):
            seen = np.linalg.norm(group, axis=1) > 1e-5
            group[:, 0] = np.where(seen, (group[:, 0] - 0.5) * scale + 0.5 + shift[0], 0)
            group[:, 1] = np.where(seen, (group[:, 1] - 0.45) * scale * aspect / (4 / 3) + 0.45 + shift[1], 0)
        values[:99] = pose.reshape(-1)
        values[99:162] = left.reshape(-1)
        values[162:225] = right.reshape(-1)
        values[:225] += rng.normal(0, 0.0005, 225).astype(np.float32) * (values[:225] != 0)
        rows.append(values.tolist())
    return rows


class BodyRelativeMetric(unittest.TestCase):
    def test_same_sign_from_another_camera_is_close(self):
        base = _person()
        shifted = _person(shift=(0.15, -0.1), scale=0.6, seed=1)     # further away, off-centre
        portrait = _person(aspect=9 / 16, scale=0.5, seed=2)         # phone held upright, further away
        other = _person(motion=-0.15, seed=3)                        # arms swing the other way
        near = core.sequence_distance(base, shifted)
        self.assertLess(near, 0.15)
        self.assertLess(core.sequence_distance(base, portrait, 4 / 3, 9 / 16), 0.15)
        self.assertGreater(core.sequence_distance(base, other), 3 * near)

    def test_aspect_is_estimated_from_the_body(self):
        self.assertAlmostEqual(core.estimate_aspect(np.asarray(_person(aspect=9 / 16, scale=0.5))), 9 / 16, delta=0.08)
        self.assertAlmostEqual(core.estimate_aspect(np.asarray(_person(aspect=4 / 3))), 4 / 3, delta=0.15)
        self.assertEqual(core.parse_aspect("abc"), None)
        self.assertEqual(core.parse_aspect(5), None)
        self.assertEqual(core.parse_aspect("1.333"), 1.333)

    def test_rest_frames_at_the_ends_are_ignored(self):
        sign = np.asarray(_person(), dtype=np.float32)
        rest = sign[:1].copy()
        rest[:, 15 * 3 + 1] = rest[:, 16 * 3 + 1] = 0.95   # both wrists down by the hips (shoulders at y 0.42, width 0.2)
        padded = np.concatenate([np.repeat(rest, 4, axis=0), sign, np.repeat(rest, 4, axis=0)])
        self.assertEqual(core.active_span(padded), (4, 4 + len(sign)))
        self.assertLess(core.sequence_distance(padded, sign), 0.05)
        self.assertEqual(core.active_span(sign[:5]), (0, 5))  # too short to trim

    def test_missing_hand_costs_a_penalty(self):
        with_hands, without = _person(), _person(hands=False)
        self.assertGreater(core.sequence_distance(with_hands, without), 0.1)

    def test_prepared_dicts_are_cached_on_examples(self):
        example = {"label": "a", "frames": _person(), "aspect": 4 / 3}
        core.sequence_distance(example, _person(seed=5))
        self.assertIn("prepared", example)
        self.assertEqual(example["prepared"]["aspect"], 4 / 3)


class TextToSign(unittest.TestCase):
    def test_words_map_to_longest_labels(self):
        labels = {"hello", "thank_you", "good_morning", "water"}
        parts = core.words_to_labels("Hello, thank you! water please", labels)
        self.assertEqual([(p["word"], p["label"]) for p in parts],
                         [("hello", "hello"), ("thank you", "thank_you"), ("water", "water"), ("please", None)])
        self.assertTrue(parts[3]["filler"])

    def test_spellings_synonyms_plurals_and_fillers(self):
        labels = {"hello", "thank_you", "i", "good", "friend", "father", "how_are_you", "t-shirt", "you_plural"}
        parts = core.words_to_labels("Hi! I'm good. thankyou friends, how are you dad? tshirt for you all", labels)
        self.assertEqual([p["label"] for p in parts],
                         ["hello", "i", "good", "thank_you", "friend", "how_are_you", "father", "t-shirt", None, "you_plural"])
        self.assertEqual([p["word"] for p in parts if p.get("filler")], ["for"])

    def test_best_example_prefers_own_clip_and_typical_take(self):
        items = [{"label": "hi", "owner": "a", "frames": _person(seed=1), "clip_path": "a/1"},
                 {"label": "hi", "owner": "b", "frames": _person(seed=2), "clip_path": "b/1"},
                 {"label": "hi", "owner": "b", "frames": _person(seed=3, motion=-0.15), "clip_path": "b/odd"},
                 {"label": "hi", "owner": "b", "frames": _person(seed=4), "clip_path": "b/2"},
                 {"label": "hi", "owner": "c", "frames": _person(seed=5), "clip_path": None}]
        self.assertEqual(core.best_example(items, prefer_owner="a")["clip_path"], "a/1")
        self.assertIn(core.best_example(items, prefer_owner="b")["clip_path"], {"b/1", "b/2"})  # never the odd take
        self.assertIsNone(core.best_example(items[4:], prefer_owner="c"))

    def test_vocabulary_lists_names_only(self):
        items = [{"label": "hi", "owner": "a", "frames": _person(), "clip_path": "x", "kind": "isl_variant"}] * 3
        self.assertEqual(core.vocabulary(items), [{"label": "hi", "examples": 3, "ready": True, "has_clip": True, "kind": "isl_variant", "pos": None}])
        items[0] = {**items[0], "pos": "verb"}
        self.assertEqual(core.vocabulary(items)[0]["pos"], "verb")


class Languages(unittest.TestCase):
    """The five-language dictionary and the rule-based grammar (cloud/api/_grammar.py)."""

    KNOWN = set(grammar.WORDS) | {"go", "eat", "help", "want", "like", "thankyou", "water"}

    def labels(self, text, lang="en"):
        parts = grammar.parse(text, self.KNOWN, lang)
        return [p["label"] if p["label"] else ("~" if p["filler"] else "?") for p in parts]

    def test_lexicon_files_are_up_to_date(self):
        import subprocess

        build = Path(__file__).resolve().parents[1] / "cloud" / "lexicon" / "build.py"
        result = subprocess.run([sys.executable, str(build), "--check"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        page = json.loads((Path(__file__).resolve().parents[1] / "cloud" / "public" / "lexicon.json").read_text(encoding="utf-8"))
        self.assertEqual(list(page["languages"]), ["en", "ta", "hi", "te", "ml"])
        self.assertEqual(page["words"]["bus"], {"type": "noun", "en": "bus", "ta": "பஸ்", "hi": "बस", "te": "బస్సు", "ml": "ബസ്"})

    def test_every_word_has_all_five_languages(self):
        for label, entry in grammar.WORDS.items():
            self.assertEqual(len(entry), 7, label)
            self.assertTrue(all(entry[1:6]), label)
        for label, verb in grammar.VERBS.items():
            self.assertTrue(all(verb[code] for code in grammar.LANGS), label)

    def test_only_the_taught_word_is_signed(self):
        # "this is bus" -> just BUS; the fillers are marked so the page can grey them out
        self.assertEqual(self.labels("this is bus"), ["~", "~", "bus"])
        self.assertEqual(self.labels("இது பஸ்", "ta"), ["~", "bus"])
        self.assertEqual(self.labels("यह बस है", "hi"), ["~", "bus", "~"])
        self.assertEqual(self.labels("ఇది బస్సు", "te"), ["~", "bus"])
        self.assertEqual(self.labels("ഇത് ബസ് ആണ്", "ml"), ["~", "bus", "~"])
        self.assertEqual(self.labels("it"), ["it"])  # alone, the IT sign itself

    def test_any_script_and_romanised_spellings(self):
        self.assertEqual(self.labels("vanakkam nandri"), ["hello", "thank_you"])
        self.assertEqual(self.labels("main school ja raha hoon", "hi"), ["i", "school", "go", "~", "~"])
        self.assertEqual(self.labels("நான் பள்ளிக்கு போகிறேன்", "ta"), ["i", "school", "go"])  # glued case ending, conjugated verb
        self.assertEqual(self.labels("ഞാൻ സ്കൂളിൽ ആണ്", "ml"), ["i", "school", "~"])
        self.assertEqual(self.labels("నేను అమ్మని చూస్తున్నాను", "te"), ["i", "mother", "?"])  # "see" not taught: skipped
        self.assertEqual(self.labels("thankyou water"), ["thank_you", "water"])  # the taught name wins over the dictionary

    def test_isl_order_time_first_verbs_last(self):
        parts = grammar.parse("Thursday I go to school", self.KNOWN)
        self.assertEqual([p["label"] for p in grammar.sign_order(parts) if p["label"]], ["thursday", "i", "school", "go"])

    def test_word_types_and_display(self):
        self.assertEqual(grammar.word_type("good"), "adjective")
        self.assertEqual(grammar.word_type("go"), "verb")
        self.assertEqual(grammar.word_type("water"), "noun")
        self.assertEqual(grammar.word_type("run", "verb"), "verb")
        self.assertEqual(grammar.display("thank_you", "ta"), "நன்றி")
        self.assertEqual(grammar.display("my_sign", "hi"), "my sign")  # not in the dictionary: the sign's name

    def test_suggestions_in_five_languages(self):
        expected = {"en": "I am good.", "ta": "நான் நன்றாக இருக்கிறேன்.", "hi": "मैं अच्छा हूँ।", "te": "నేను బాగున్నాను.", "ml": "എനിക്ക് സുഖമാണ്."}
        for lang, sentence in expected.items():
            self.assertEqual(grammar.suggest(["good"], lang)[0]["text"], sentence, lang)
            self.assertEqual(grammar.suggest(["i", "good"], lang)[0]["text"], sentence, lang)
        self.assertEqual([s["text"] for s in grammar.suggest(["bus"])], ["This is a bus.", "I want a bus.", "Where is the bus?"])
        self.assertEqual(grammar.suggest(["i", "school", "go"], "ta")[0]["text"], "நான் பள்ளிக்கு போகிறேன்.")
        self.assertEqual(grammar.suggest(["i", "school", "go"], "hi")[0]["text"], "मैं स्कूल जा रहा हूँ।")
        self.assertEqual(grammar.suggest(["i", "mother", "help"], "te")[0]["text"], "నేను మా అమ్మకి సహాయం చేస్తున్నాను.")
        self.assertEqual(grammar.suggest(["i", "house", "go"], "ml")[0]["text"], "ഞാൻ വീട്ടിലേക്ക് പോകുന്നു.")
        self.assertEqual(grammar.suggest(["hello", "i", "good"])[0]["text"], "Hello, I am good.")
        self.assertEqual(grammar.suggest(["thursday", "i", "school", "go"])[0]["text"], "On Thursday, I am going to school.")
        self.assertEqual(grammar.suggest(["you", "go"])[1]["text"], "Are you going?")
        self.assertEqual(grammar.suggest(["bus", "good"], "hi")[0]["text"], "बस अच्छी है।")  # feminine agreement
        self.assertEqual(grammar.suggest(["cold"], "ta")[0]["text"], "எனக்கு குளிர்கிறது.")  # dative feeling
        self.assertEqual(grammar.suggest([]), [])

    def test_noun_phrase_sentences(self):
        """Owner + adjectives + noun(s) + colour become one sentence instead of three-sign chunks."""
        signs = ["father", "beautiful", "bedroom", "brown"]
        self.assertEqual(grammar.suggest(signs)[0]["text"], "My father's beautiful bedroom is brown.")
        self.assertEqual(grammar.suggest(signs, "ta")[0]["text"], "என் அப்பாவின் அழகான படுக்கையறை பழுப்பு நிறமாக இருக்கிறது.")
        self.assertEqual(grammar.suggest(signs, "hi")[0]["text"], "मेरे पिता का सुंदर शयनकक्ष भूरा है।")
        self.assertEqual(grammar.suggest(signs, "te")[0]["text"], "మా నాన్న అందమైన పడకగది గోధుమ రంగుగా ఉంది.")
        self.assertEqual(grammar.suggest(signs, "ml")[0]["text"], "എന്റെ അച്ഛന്റെ സുന്ദരമായ കിടപ്പുമുറി തവിട്ടാണ്.")
        self.assertEqual(grammar.suggest(["i", "father", "beautiful", "bedroom", "colour", "brown"], "hi")[0]["text"],
                         "मेरे पिता के सुंदर शयनकक्ष का रंग भूरा है।")  # noun chain, masculine रंग
        self.assertEqual([s["text"] for s in grammar.suggest(["father", "beautiful", "bedroom"])],
                         ["My father's bedroom is beautiful.", "This is my father's beautiful bedroom."])
        self.assertEqual([s["text"] for s in grammar.suggest(["you", "mother", "house"])],
                         ["This is your mother's house.", "Where is your mother's house?"])
        self.assertEqual(grammar.suggest(["beautiful", "bedroom", "brown"])[0]["text"], "The beautiful bedroom is brown.")
        self.assertEqual(grammar.suggest(["bedroom", "brown"], "ta")[0]["text"], "அது பழுப்பு நிறமாக இருக்கிறது.")  # colour predicate
        self.assertEqual(grammar.suggest(["bus", "good"])[0]["text"], "The bus is good.")  # simple pairs unchanged
        self.assertEqual(grammar.suggest(["i", "school", "go"])[0]["text"], "I am going to school.")  # verbs unchanged

    def test_taught_word_type_drives_the_pattern(self):
        self.assertEqual(grammar.suggest(["run"], "en", {"run": "verb"})[0]["text"], "I am running.")
        self.assertEqual(grammar.suggest(["water"])[0]["text"], "This is water.")  # unknown type: noun
        self.assertEqual(grammar.suggest(["i", "run"], "ta", {"run": "verb"})[0]["text"], "நான் run.")  # no translation: English word


class Recognition(unittest.TestCase):
    def _examples(self):
        items = []
        for label, motion, owner in [("hello", 0.15, "a"), ("hello", 0.15, "b"), ("hello", 0.15, "b"),
                                      ("water", -0.15, "a"), ("water", -0.15, "a"), ("water", -0.15, "a"),
                                      ("rare", 0.3, "c")]:
            items.append({"label": label, "kind": "isl_variant", "owner": owner,
                          "frames": np.asarray(_person(motion=motion, seed=len(items)), dtype=np.float32)})
        return items

    def test_uses_everyones_examples(self):
        result = core.recognize(_person(seed=50)[::2], self._examples())
        self.assertEqual(result["decision"], "accepted")
        self.assertEqual(result["label"], "hello")
        self.assertEqual(result["taught_by"], 2)  # people a and b, never named
        self.assertNotIn("rare", [item["label"] for item in result["ranking"]])  # fewer than 3 examples

    def test_needs_two_ready_signs(self):
        with self.assertRaises(ValueError):
            core.recognize(_person(frames=8), self._examples()[:4])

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


class FakeSupabase:
    """Stands in for _supabase: users by token, examples in memory."""

    def __init__(self):
        self.users = {"tok-a": {"id": "useraaaaaaaaaaa", "email": "a@x.com", "name": "A"},
                      "tok-b": {"id": "userbbbbbbbbbbb", "email": "b@x.com", "name": "B"}}
        self.records = {}
        self.counter = 0

    def verify_user(self, token):
        user = self.users.get((token or "").removeprefix("Bearer ").strip())
        if not user:
            raise store.AuthError("Please log in again.")
        return user

    def team_examples(self):
        return [{"id": rid, **{k: r[k] for k in ("label", "kind", "owner")}, "frames": np.asarray(r["frames"], dtype=np.float32),
                 "clip_path": f"{r['owner']}/{r['label']}/{rid}.webm" if r["clip"] else None,
                 "aspect": (r["gate"] or {}).get("aspect"), "pos": (r["gate"] or {}).get("pos")}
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
            raise store.NotFound("That example no longer exists.")
        del self.records[record_id]

    def signed_clip_url(self, clip_path, expires_seconds=600):
        return f"https://abc.supabase.co/storage/v1/object/sign/sign-clips/{clip_path}?token=t"


class CloudApi(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient

        self.fake = FakeSupabase()
        self.patches = [patch.object(store, name, getattr(self.fake, name)) for name in
                        ["verify_user", "team_examples", "own_examples", "own_frames", "create_example", "delete_example",
                         "signed_clip_url"]]
        for p in self.patches:
            p.start()
        os.environ["SUPABASE_URL"] = "https://abc.supabase.co"
        os.environ["SUPABASE_PUBLISHABLE_KEY"] = "sb_publishable_test"
        self.index = importlib.import_module("index")
        self.client = TestClient(self.index.app)

    def tearDown(self):
        for p in self.patches:
            p.stop()
        os.environ.pop("SUPABASE_URL", None)
        os.environ.pop("SUPABASE_PUBLISHABLE_KEY", None)

    def add(self, token, label, offset, seed, confirm=False, kind=None, pos=None):
        data = {"label": label, "frames": json.dumps(_person(motion=0.15 - offset, seed=seed)), "confirm": str(confirm).lower(),
                "aspect": "1.3333"}
        if kind:
            data["kind"] = kind
        if pos:
            data["pos"] = pos
        return self.client.post("/api/examples", data=data, files={"clip": ("c.webm", b"\x1a\x45\xdf\xa3data", "video/webm")},
                                headers={"Authorization": f"Bearer {token}"})

    def test_login_required(self):
        self.assertEqual(self.client.get("/api/me/examples").status_code, 401)
        self.assertEqual(self.client.get("/api/me/examples", headers={"Authorization": "Bearer nope"}).status_code, 401)
        self.assertEqual(self.client.get("/api/health").status_code, 200)
        config = self.client.get("/api/config").json()
        self.assertEqual((config["supabase_url"], config["supabase_key"]), ("https://abc.supabase.co", "sb_publishable_test"))

    def test_new_account_sees_no_signs_but_recognizes_team_signs(self):
        for seed in range(3):
            self.assertTrue(self.add("tok-a", "Hello", 0.0, seed).json()["saved"])
            self.assertTrue(self.add("tok-a", "Water", 0.4, seed + 10).json()["saved"])
        # B is new: nothing listed...
        mine = self.client.get("/api/me/examples", headers={"Authorization": "Bearer tok-b"}).json()
        self.assertEqual(mine["signs"], {})
        self.assertEqual(mine["user"]["email"], "b@x.com")
        # ...but recognition uses A's examples.
        response = self.client.post("/api/recognize", json={"frames": _person(seed=77)[::2], "aspect": 4 / 3},
                                    headers={"Authorization": "Bearer tok-b"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["label"], "hello")
        self.assertEqual(response.json()["metric"], 2)
        stats = self.client.get("/api/stats", headers={"Authorization": "Bearer tok-b"}).json()
        self.assertEqual(stats, {"signs": 2, "examples": 6, "people": 1})

    def test_examples_are_filed_under_the_callers_email(self):
        self.add("tok-b", "hello", 0.0, 1)
        record = next(iter(self.fake.records.values()))
        self.assertEqual((record["owner"], record["email"], record["label"]), ("userbbbbbbbbbbb", "b@x.com", "hello"))
        self.assertTrue(record["clip"])
        self.assertAlmostEqual(record["gate"]["aspect"], 1.3333)

    def test_gate_rejects_bad_clip_and_asks_before_doubtful(self):
        rejected = self.client.post("/api/examples", data={"label": "x", "frames": json.dumps(_sequence(motion=0.0))},
                                    headers={"Authorization": "Bearer tok-a"}).json()
        self.assertEqual((rejected["decision"], rejected["saved"]), ("rejected", False))
        for seed in range(3):
            self.add("tok-a", "hello", 0.0, seed)
        doubtful = self.add("tok-a", "hello", 0.3, 9).json()
        self.assertEqual((doubtful["decision"], doubtful["saved"]), ("needs_confirmation", False), doubtful)
        self.assertTrue(self.add("tok-a", "hello", 0.3, 9, confirm=True).json()["saved"])

    def test_kind_conflict_and_delete_only_own(self):
        self.add("tok-a", "hello", 0.0, 1, kind="isl_variant")
        conflict = self.add("tok-a", "hello", 0.0, 2, kind="custom_gesture")
        self.assertEqual(conflict.status_code, 400)
        record_id = next(iter(self.fake.records))
        self.assertEqual(self.client.delete(f"/api/examples/{record_id}", headers={"Authorization": "Bearer tok-b"}).status_code, 404)
        self.assertEqual(self.client.delete(f"/api/examples/{record_id}", headers={"Authorization": "Bearer tok-a"}).status_code, 200)
        self.assertEqual(self.fake.records, {})

    def test_vercel_rewrite_path_is_restored(self):
        # vercel.json sends /api/health to /api/index?__path=health
        self.assertEqual(self.client.get("/api/index?__path=health").json()["status"], "ok")
        response = self.client.get("/api/index?__path=me/examples&x=1", headers={"Authorization": "Bearer tok-a"})
        self.assertEqual(response.status_code, 200, response.text)

    def test_show_sign_returns_clip_links_in_order(self):
        for seed in range(3):
            self.add("tok-a", "Hello", 0.0, seed)
            self.add("tok-a", "Thank you", 0.4, seed + 10)
        vocabulary = self.client.get("/api/vocabulary", headers={"Authorization": "Bearer tok-b"}).json()["signs"]
        taught = [s for s in vocabulary if s["examples"]]
        self.assertEqual([s["label"] for s in taught], ["hello", "thank_you"])
        self.assertNotIn("owner", vocabulary[0])
        # signs that only have an avatar motion are listed too, so they can be signed back
        self.assertTrue(all(s["has_motion"] for s in vocabulary if not s["examples"]))
        shown = self.client.post("/api/show", json={"text": "thank you hello xylophone"},
                                 headers={"Authorization": "Bearer tok-b"}).json()["parts"]
        self.assertEqual([p["label"] for p in shown], ["thank_you", "hello", None])
        self.assertEqual([p["motion"] for p in shown], ["thank_you" in self.index.MOTION_LABELS, "hello" in self.index.MOTION_LABELS, False])
        self.assertTrue(shown[0]["url"].startswith("https://abc.supabase.co/storage/v1/object/sign/sign-clips/useraaaaaaaaaaa/thank_you/"))
        self.assertFalse(shown[0]["own"])
        self.assertIsNone(shown[2]["url"])

    def test_bad_frames_are_refused(self):
        response = self.client.post("/api/recognize", json={"frames": [[0.0] * 5]}, headers={"Authorization": "Bearer tok-a"})
        self.assertEqual(response.status_code, 400)

    def test_show_in_tamil_and_from_suggestion_labels(self):
        for seed in range(3):
            self.add("tok-a", "bus", 0.0, seed)
        headers = {"Authorization": "Bearer tok-b"}
        shown = self.client.post("/api/show", json={"text": "இது பஸ்", "lang": "ta"}, headers=headers).json()
        self.assertEqual(shown["lang"], "ta")
        self.assertEqual([(p["label"], p["filler"]) for p in shown["parts"]], [(None, True), ("bus", False)])
        self.assertEqual(shown["parts"][1]["text"], "பஸ்")
        self.assertTrue(shown["parts"][1]["url"])
        # A suggestion plays its exact signs, in the order given; unknown signs have no url
        shown = self.client.post("/api/show", json={"labels": ["i", "bus"], "lang": "hi"}, headers=headers).json()
        self.assertEqual([(p["label"], p["text"], bool(p["url"])) for p in shown["parts"]],
                         [("i" if "i" in self.index.MOTION_LABELS else None, "मैं", False), ("bus", "बस", True)])
        self.assertEqual(self.client.post("/api/show", json={"text": "x", "lang": "xx"}, headers=headers).json()["lang"], "en")

    def test_phrase_suggestions_and_taught_word_type(self):
        headers = {"Authorization": "Bearer tok-a"}
        self.assertEqual(self.client.post("/api/examples", data={"label": "run", "frames": json.dumps(_person()), "pos": "dance"},
                                          headers=headers).status_code, 400)
        for seed in range(3):
            self.assertTrue(self.add("tok-a", "run", 0.0, seed, pos="verb").json()["saved"])
        record = next(iter(self.fake.records.values()))
        self.assertEqual(record["gate"]["pos"], "verb")
        vocabulary = self.client.get("/api/vocabulary", headers=headers).json()["signs"]
        run = next(s for s in vocabulary if s["label"] == "run")
        self.assertEqual((run["pos"], run["type"], run["in_dictionary"]), ("verb", "verb", False))
        self.assertEqual(next(s for s in vocabulary if s["label"] == "good")["type"], "adjective")
        phrase = self.client.post("/api/phrase", json={"labels": ["i", "run"], "lang": "en"}, headers=headers).json()
        self.assertEqual(phrase["suggestions"][0]["text"], "I am running.")
        self.assertEqual(phrase["words"]["run"], {"text": "run", "en": "run", "type": "verb"})
        phrase = self.client.post("/api/phrase", json={"labels": ["good"], "lang": "ta"}, headers=headers).json()
        self.assertEqual(phrase["words"]["good"]["text"], "நல்ல")
        self.assertEqual(phrase["suggestions"][0]["text"], "நான் நன்றாக இருக்கிறேன்.")
        self.assertEqual(phrase["suggestions"][0]["labels"], ["good"])
        self.assertEqual(self.client.post("/api/phrase", json={"labels": [], "lang": "ta"}, headers=headers).json()["suggestions"], [])
        self.assertEqual(self.client.post("/api/phrase", json={"labels": ["good"]}).status_code, 401)
        # typed words are parsed to the known signs first (Show mode): fillers out, ISL order, then the sentence
        typed = self.client.post("/api/phrase", json={"text": "my father's beautiful bedroom color is brown", "lang": "en"}, headers=headers).json()
        self.assertEqual(typed["suggestions"][0]["labels"], ["i", "father", "beautiful", "bedroom", "colour", "brown"])
        self.assertEqual(typed["suggestions"][0]["text"], "My father's beautiful bedroom colour is brown.")
        self.assertEqual(self.client.post("/api/phrase", json={"text": "   ", "lang": "en"}, headers=headers).json()["suggestions"], [])
        self.assertTrue(all(s["source"] == "rules" for s in typed["suggestions"]))

    def test_ai_sentences_only_where_the_rules_give_up(self):
        """Gemini is asked only for runs the rules cannot cover, its readings come first and are marked; no key = rules only."""
        ai = importlib.import_module("_ai")
        headers = {"Authorization": "Bearer tok-a"}
        calls = []

        def fake_request(method, path, body=None):
            calls.append((method, path.split("?")[0], body))
            if path.startswith("models?"):
                return {"models": [{"name": "models/gemini-9.9-pro", "supportedGenerationMethods": ["generateContent"]},
                                   {"name": "models/gemini-9.9-flash", "supportedGenerationMethods": ["generateContent"]},
                                   {"name": "models/gemini-9.9-flash-lite", "supportedGenerationMethods": ["generateContent"]},
                                   {"name": "models/gemini-9.9-flash-lite-preview", "supportedGenerationMethods": ["generateContent"]},
                                   {"name": "models/embedding-1", "supportedGenerationMethods": ["embedContent"]}]}
            prompt = body["contents"][0]["parts"][0]["text"]
            self.assertIn("I, fish, eat, school, go", prompt)
            self.assertIn("Tamil", prompt)
            reply = {"sentences": [{"text": "நான் மீன் சாப்பிட்டு பள்ளிக்கு போகிறேன்.", "en": "I eat fish and go to school."},
                                   {"text": "  ", "en": ""}, {"text": "நான் மீன் சாப்பிட்டு பள்ளிக்கு போகிறேன்.", "en": "duplicate"}]}
            return {"candidates": [{"content": {"parts": [{"text": json.dumps(reply, ensure_ascii=False)}]}}]}

        with mock.patch.object(ai, "_request", fake_request), mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}):
            ai._cache.clear()
            ai._model = None
            self.assertEqual(self.client.get("/api/health").json()["ai"], "gemini")
            # covered by the rules: no call to the model
            good = self.client.post("/api/phrase", json={"labels": ["good"], "lang": "ta"}, headers=headers).json()
            self.assertEqual(good["suggestions"][0]["source"], "rules")
            self.assertEqual(calls, [])
            # two verbs: the rules only join chunks, so the model is asked (once; the answer is cached)
            two_verbs = {"labels": ["i", "fish", "eat", "school", "go"], "lang": "ta"}
            first = self.client.post("/api/phrase", json=two_verbs, headers=headers).json()["suggestions"]
            self.assertEqual([(s["source"], s["text"]) for s in first][:2],
                             [("ai", "நான் மீன் சாப்பிட்டு பள்ளிக்கு போகிறேன்."), ("rules", first[1]["text"])])
            self.assertEqual(first[0]["en"], "I eat fish and go to school.")
            self.assertEqual([c[1] for c in calls], ["models", "models/gemini-9.9-flash-lite:generateContent"])
            self.client.post("/api/phrase", json=two_verbs, headers=headers)
            self.assertEqual(len(calls), 2)
            # the model failing or answering nonsense never breaks the page
            with mock.patch.object(ai, "_request", side_effect=OSError("down")):
                ai._cache.clear()
                broken = self.client.post("/api/phrase", json={"labels": ["you", "go", "come"], "lang": "en"}, headers=headers).json()
                self.assertTrue(broken["suggestions"] and all(s["source"] == "rules" for s in broken["suggestions"]))
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            self.assertEqual(self.client.get("/api/health").json()["ai"], "off")
            self.assertFalse(ai.suggest(["i", "eat", "go"], ["I", "eat", "go"], "en"))

    def test_questions_requests_and_new_pronouns(self):
        """ISL-Connect words: question words, please-requests, we/they, person subjects, time prefixes."""
        self.assertEqual(grammar.suggest(["where", "you", "go"])[0]["text"], "Where are you going?")
        self.assertEqual(grammar.suggest(["where", "you", "go"], "ta")[0]["text"], "நீ எங்கே போகிறாய்?")
        self.assertEqual(grammar.suggest(["where", "you", "go"], "te")[0]["text"], "నువ్వు ఎక్కడికి వెళ్తున్నావు?")
        self.assertEqual(grammar.suggest(["what", "you", "eat"], "hi")[0]["text"], "तुम क्या खा रहे हो?")
        self.assertEqual(grammar.suggest(["what", "time"])[0]["text"], "What is the time?")
        self.assertEqual(grammar.suggest(["why", "sad"])[0]["text"], "Why are you sad?")
        self.assertEqual(grammar.suggest(["which", "bus"], "hi")[0]["text"], "कौन सी बस?")
        self.assertEqual(grammar.suggest(["please", "help"], "ta")[0]["text"], "தயவுசெய்து எனக்கு உதவுங்கள்.")
        self.assertEqual(grammar.suggest(["please", "help"], "hi")[0]["text"], "कृपया मेरी मदद कीजिए।")
        self.assertEqual(grammar.suggest(["please", "water"], "ml")[0]["text"], "ദയവായി വെള്ളം തരൂ.")
        self.assertEqual(grammar.suggest(["please", "door", "open"])[0]["text"], "Please open the door.")
        self.assertEqual(grammar.suggest(["please", "sit"], "ml")[0]["text"], "ദയവായി ഇരിക്കൂ.")
        self.assertEqual(grammar.suggest(["we", "school", "go"], "ta")[0]["text"], "நாங்கள் பள்ளிக்கு போகிறோம்.")
        self.assertEqual(grammar.suggest(["they", "happy"], "hi")[0]["text"], "वे खुश हैं।")
        self.assertEqual(grammar.suggest(["mother", "cook"])[0]["text"], "My mother is cooking.")  # a person is the subject
        self.assertEqual(grammar.suggest(["i", "mother", "help"])[0]["text"], "I am helping my mother.")  # ... unless the verb takes one
        self.assertEqual(grammar.suggest(["today", "i", "market", "go"], "hi")[0]["text"], "आज, मैं बाज़ार जा रहा हूँ।")
        self.assertEqual(grammar.suggest(["yes", "i", "ready"], "hi")[0]["text"], "हाँ, मैं तैयार हूँ।")
        self.assertEqual(grammar.suggest(["i", "thirsty"], "ta")[0]["text"], "எனக்கு தாகமாக இருக்கிறது.")

    def test_rule_coverage(self):
        self.assertTrue(grammar.covered(["good"]))
        self.assertTrue(grammar.covered(["father", "beautiful", "bedroom", "brown"]))
        self.assertTrue(grammar.covered(["hello", "i", "school", "go"]))
        self.assertFalse(grammar.covered(["i", "fish", "eat", "school", "go"]))     # two verbs
        self.assertFalse(grammar.covered(["bus", "car", "boat", "bird", "fish"]))   # no pattern for five things
        self.assertFalse(grammar.covered(["i", "school", "go", "mother", "father", "house", "bus", "good"]))  # too long


class SupabaseClient(unittest.TestCase):
    USER = "0b8f1c9e-1111-4222-8333-944455556666"
    RECORD = "9a8b7c6d-1111-4222-8333-944455556666"

    def setUp(self):
        os.environ.update(SUPABASE_URL="https://abc.supabase.co", SUPABASE_SECRET_KEY="sb_secret_x")
        store._token_cache.clear()
        store._examples.clear()

    def tearDown(self):
        for name in ("SUPABASE_URL", "SUPABASE_SECRET_KEY"):
            os.environ.pop(name, None)
        store._examples.clear()

    def test_gzip_responses_are_decoded(self):
        import gzip
        import io

        class FakeResponse(io.BytesIO):
            headers = {"Content-Encoding": "gzip"}

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        payload = gzip.compress(json.dumps([{"id": "r1"}]).encode())
        with patch.object(store.urllib.request, "urlopen", lambda request, timeout: FakeResponse(payload)):
            self.assertEqual(store._request("GET", "/rest/v1/x", {"apikey": "k"}), [{"id": "r1"}])

    def test_key_headers(self):
        self.assertEqual(store._key_headers("sb_secret_x"), {"apikey": "sb_secret_x"})
        self.assertEqual(store._key_headers("eyJ.old.jwt"), {"apikey": "eyJ.old.jwt", "Authorization": "Bearer eyJ.old.jwt"})

    def test_verify_user_reads_name_and_caches(self):
        calls = []

        def fake_request(method, path, headers, body=None, content_type=None):
            calls.append((method, path, headers["Authorization"]))
            return {"id": self.USER, "email": "a@x.com", "user_metadata": {"name": "A"}}

        with patch.object(store, "_request", fake_request):
            self.assertEqual(store.verify_user("Bearer tok"), {"id": self.USER, "email": "a@x.com", "name": "A"})
            store.verify_user("tok")
        self.assertEqual(calls, [("GET", "/auth/v1/user", "Bearer tok")])

    def test_bad_token_is_an_auth_error(self):
        def refuse(*args, **kwargs):
            raise store.AuthError("bad jwt")

        with patch.object(store, "_request", refuse), self.assertRaises(store.AuthError):
            store.verify_user("nope")

    def test_cache_drops_deleted_records(self):
        calls = []

        def fake_rows(query):
            calls.append(query)
            frames = _sequence(frames=4)
            if query["select"] == "id":
                return [{"id": "r1"}]  # r2 was deleted elsewhere
            if "updated_at" in query:
                return []  # nothing changed since the first load
            return [{"id": "r1", "label": "a", "owner": "u", "frames": frames, "updated_at": "2026-01-01T00:00:00+00:00"},
                    {"id": "r2", "label": "b", "owner": "u", "frames": frames, "updated_at": "2026-01-02T00:00:00+00:00"}]

        with patch.object(store, "_rows", fake_rows):
            self.assertEqual(len(store.team_examples()), 2)
            self.assertEqual([e["id"] for e in store.team_examples()], ["r1"])
            self.assertEqual(calls[-2]["updated_at"], "gte.2026-01-02T00:00:00+00:00")

    def test_create_uploads_clip_then_saves_row(self):
        calls = []

        def fake_admin(method, path, body=None, content_type=None, extra=None):
            calls.append((method, path.split("?")[0], content_type))
            if path.startswith("/rest/"):
                row = json.loads(body)
                self.assertEqual((row["owner_email"], row["label"]), ("a@x.com", "hello"))
                self.assertTrue(row["clip_path"].startswith(f"{self.USER}/hello/"))
                return [{"id": self.RECORD, **row}]
            return {"Key": "ok"}

        user = {"id": self.USER, "email": "a@x.com", "name": "A"}
        with patch.object(store, "_admin", fake_admin):
            record = store.create_example(user, "hello", "isl_variant", _sequence(frames=4), {}, b"VIDEO", "video/webm")
        self.assertEqual(record["id"], self.RECORD)
        self.assertEqual([c[0] for c in calls], ["POST", "POST"])
        self.assertTrue(calls[0][1].startswith("/storage/v1/object/sign-clips/"))
        self.assertEqual(calls[0][2], "video/webm")

    def test_failed_save_removes_the_uploaded_clip(self):
        calls = []

        def fake_admin(method, path, body=None, content_type=None, extra=None):
            calls.append((method, path))
            if path.startswith("/rest/"):
                raise store.UpstreamError("down")
            return {}

        with patch.object(store, "_admin", fake_admin), self.assertRaises(store.UpstreamError):
            store.create_example({"id": self.USER, "email": "a@x.com"}, "hello", "isl_variant", [], {}, b"V", "video/webm")
        self.assertEqual(calls[-1][0], "DELETE")

    def test_delete_only_own_and_removes_clip(self):
        calls = []

        def fake_admin(method, path, body=None, content_type=None, extra=None):
            calls.append((method, path))
            if path.startswith("/rest/"):
                return [{"id": self.RECORD, "clip_path": "u/hello/1.webm"}] if f"owner=eq.{self.USER}" in path else []
            return {}

        with patch.object(store, "_admin", fake_admin):
            store.delete_example(self.USER, self.RECORD)
            self.assertEqual(calls[-1], ("DELETE", "/storage/v1/object/sign-clips/u/hello/1.webm"))
            with self.assertRaises(store.NotFound):
                store.delete_example("0b8f1c9e-0000-4222-8333-944455556666", self.RECORD)
            with self.assertRaises(store.NotFound):
                store.delete_example(self.USER, "../etc")


if __name__ == "__main__":
    unittest.main()
