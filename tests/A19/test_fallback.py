import unittest

from apps.recommendations.services.fallback import rank_fallback


class FallbackTest(unittest.TestCase):
    def setUp(self):
        self.request = {
            "preferences": {"comfort": 0.6, "lighting": 0.8},
            "candidates": [
                {"feature_key": "comfort", "category_key": "comfort"},
                {"feature_key": "light_b", "category_key": "lighting"},
                {"feature_key": "light_a", "category_key": "lighting"},
            ],
        }

    def test_limit_sort_and_null_components(self):
        rows = rank_fallback(self.request, limit=2)
        self.assertEqual([row["feature_key"] for row in rows], ["light_a", "light_b"])
        for row in rows:
            self.assertAlmostEqual(row["score"], 0.8)
            self.assertIsNone(row["knn_score"])
            self.assertIsNone(row["catboost_score"])
            self.assertEqual(row["model_version"], "fallback")

    def test_empty_profile_and_limit(self):
        self.assertEqual(rank_fallback(self.request, 0), [])
        self.request["preferences"] = {"comfort": 0, "lighting": 0}
        self.assertEqual(rank_fallback(self.request), [])
