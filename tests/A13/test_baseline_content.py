import unittest

from ml.baseline import build_baseline, score_baseline
from ml.content_based import score_content


def make_request():
    # A00 mini-catalog, with the amp available so both candidates can be scored.
    return {
        "user_key": None,
        "budget_rub": 5000,
        "retrofit_allowed": False,
        "preferences": {
            "comfort": 0,
            "multimedia": 0.8,
            "lighting": 0.6,
            "instruments": 0,
            "driver_assistance": 0,
            "climate": 0,
            "exterior": 0,
        },
        "car": {
            "car_key": "BMW:G20",
            "year": 2021,
            "region": None,
            "head_unit": None,
            "equipment": {"amp": True},
            "sa_codes": None,
        },
        "history": {},
        "candidates": [
            {
                "feature_key": "demo_light",
                "category_key": "lighting",
                "implementation_type": "coding",
                "complexity": "low",
                "price_min": 1000,
                "price_max": 3000,
            },
            {
                "feature_key": "demo_audio",
                "category_key": "multimedia",
                "implementation_type": "activation",
                "complexity": "medium",
                "price_min": None,
                "price_max": None,
            },
        ],
    }


class BaselineTests(unittest.TestCase):
    def test_build_counts_explicit_train_targets_and_ignores_views(self):
        rows = [
            {"feature_key": "demo_light", "target": 1},
            {"feature_key": "demo_light", "target": 1},
            {"feature_key": "demo_light", "target": 0},
            {"feature_key": "demo_light", "target": None},
            {"feature_key": "demo_audio", "target": None},
            {"feature_key": "demo_other", "target": 0},
        ]
        expected = {"demo_light": 3 / 5, "demo_other": 1 / 3}
        self.assertEqual(build_baseline(iter(rows)), expected)
        self.assertEqual(build_baseline(reversed(rows)), expected)

    def test_rejects_nonbinary_train_target(self):
        with self.assertRaises(ValueError):
            build_baseline([{"feature_key": "demo_light", "target": 3}])

    def test_scores_only_candidates_and_marks_unobserved_candidates(self):
        request = make_request()
        request["history"] = {"demo_audio": 5}
        baseline = {"demo_light": 0.6, "demo_other": 1 / 3}
        self.assertEqual(
            score_baseline(request, baseline),
            {"demo_light": 0.6, "demo_audio": None},
        )

    def test_empty_training_labels(self):
        self.assertEqual(build_baseline([]), {})
        self.assertEqual(
            score_baseline(make_request(), {}),
            {"demo_light": None, "demo_audio": None},
        )

    def test_empty_candidates(self):
        self.assertEqual(score_baseline({"candidates": []}, {"demo_light": 0.6}), {})


class ContentTests(unittest.TestCase):
    def test_cosine_with_a00_preferences(self):
        request = make_request()
        scores = score_content(request)
        self.assertEqual(set(scores), {"demo_light", "demo_audio"})
        self.assertAlmostEqual(scores["demo_light"], 0.6)
        self.assertAlmostEqual(scores["demo_audio"], 0.8)

        request["preferences"] = dict(reversed(list(request["preferences"].items())))
        self.assertEqual(score_content(request), scores)

    def test_cosine_is_invariant_to_scaling_nonzero_preferences(self):
        request = make_request()
        scores = score_content(request)

        request["preferences"] = {
            category: interest * 1e-16
            for category, interest in request["preferences"].items()
        }
        scaled_scores = score_content(request)
        for feature_key, score in scores.items():
            self.assertAlmostEqual(scaled_scores[feature_key], score)

    def test_zero_category_interest_preserves_available_zero(self):
        request = make_request()
        request["preferences"]["lighting"] = 0.5
        request["preferences"]["multimedia"] = 0
        self.assertEqual(score_content(request), {"demo_light": 1.0, "demo_audio": 0.0})

    def test_zero_profile_has_no_available_scores(self):
        request = make_request()
        request["preferences"] = dict.fromkeys(request["preferences"], 0)
        self.assertEqual(score_content(request), {"demo_light": None, "demo_audio": None})

    def test_empty_candidates(self):
        self.assertEqual(score_content({"candidates": []}), {})
