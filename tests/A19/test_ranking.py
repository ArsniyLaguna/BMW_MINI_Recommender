import unittest
from unittest.mock import Mock

from apps.recommendations.services.ranking import RankingContractError, rank_recommendations


def recommendation(key, **overrides):
    return dict(
        feature_key=key,
        score=0.8,
        content_score=0.6,
        knn_score=None,
        catboost_score=0.95,
        model_version="v1",
        reason="Учитывает интересы из анкеты.",
    ) | overrides


class RankingTest(unittest.TestCase):
    def setUp(self):
        self.request = {
            "preferences": {"lighting": 0.6, "multimedia": 0.8},
            "candidates": [
                {"feature_key": "b", "category_key": "lighting"},
                {"feature_key": "a", "category_key": "multimedia"},
                {"feature_key": "b", "category_key": "lighting"},
            ],
        }
        self.ids = {"a": 11, "b": 12, "outside": 13}
        self.artifacts = {"model_version": "v1", "knn": {}, "catboost": object()}

    def run_ranker(self, mock, limit=10):
        return rank_recommendations(
            self.request, self.ids, limit, ranker=mock, artifacts=self.artifacts,
        )

    def test_maps_ids_sorts_ties_and_keeps_cold_start(self):
        rows = [recommendation("b"), recommendation("a")]
        ranker = Mock(return_value=rows)
        output, fallback = self.run_ranker(ranker, limit=20)
        self.assertEqual([row["feature_id"] for row in output], [11, 12])
        self.assertTrue(all("feature_key" not in row for row in output))
        self.assertIsNone(output[0]["knn_score"])
        self.assertEqual(rows[0]["feature_key"], "b")
        self.assertFalse(fallback)
        request, artifacts, limit = ranker.call_args.args
        self.assertEqual([row["feature_key"] for row in request["candidates"]], ["b", "a"])
        self.assertEqual(len(self.request["candidates"]), 3)
        self.assertIs(artifacts, self.artifacts)
        self.assertEqual(limit, 10)

    def test_local_fallback_and_empty_result(self):
        result = rank_recommendations(self.request, self.ids)
        self.assertTrue(result.fallback)
        self.assertEqual([row["feature_id"] for row in result.rows], [11, 12])
        self.assertEqual(result.rows[0]["model_version"], "fallback")
        self.assertIsNone(result.rows[0]["catboost_score"])
        self.assertTrue(rank_recommendations(self.request, self.ids, 0).fallback)
        self.assertEqual(rank_recommendations(self.request, self.ids, 0).rows, [])

    def test_partial_artifacts_and_explicit_fallback(self):
        self.artifacts["knn"] = None
        self.assertTrue(self.run_ranker(Mock(return_value=[])).fallback)
        partial = self.run_ranker(Mock(return_value=[recommendation("a")]))
        self.assertTrue(partial.rows[0]["reason"].startswith("Резервный режим"))
        self.artifacts["catboost"] = None
        with self.assertRaises(RankingContractError):
            self.run_ranker(Mock(return_value=[recommendation("a")]))
        self.artifacts["catboost"] = object()
        self.artifacts["knn"] = {}
        row = recommendation("a", reason="Резервный режим. Популярность")
        self.assertTrue(self.run_ranker(Mock(return_value=[row])).fallback)

    def test_invalid_responses_are_rejected(self):
        for rows, limit in (
            ([recommendation("a"), recommendation("outside")], 2),
            ([recommendation("a"), recommendation("a")], 2),
            ([recommendation("a"), recommendation("b")], 1),
            ([recommendation("a", content_score=float("nan"))], 1),
            ([recommendation("a", catboost_score=float("inf"))], 1),
            ([recommendation("a", knn_score=-0.1)], 1),
            ([recommendation("a", score=True)], 1),
            ([recommendation("a", reason="")], 1),
            ([recommendation("a", model_version="v2")], 1),
            ([recommendation("a", feature_id=999)], 1),
            ([{"feature_key": "a", "score": 0.5}], 1),
            (None, 1),
        ):
            with self.subTest(rows=rows, limit=limit):
                with self.assertRaises(RankingContractError):
                    self.run_ranker(Mock(return_value=rows), limit)

    def test_invalid_candidate_mapping_and_ranker_failure(self):
        ranker = Mock(side_effect=RuntimeError("ML failure"))
        with self.assertRaisesRegex(RuntimeError, "ML failure"):
            self.run_ranker(ranker)
        self.ids["a"] = self.ids["b"]
        ranker.reset_mock()
        with self.assertRaises(RankingContractError):
            self.run_ranker(ranker)
        ranker.assert_not_called()
