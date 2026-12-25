from pathlib import Path
import unittest
from unittest.mock import Mock

from apps.recommendations.services.catalog_release import load_catalog_release
from apps.recommendations.services.model_runtime import LoadedModel
from apps.recommendations.services.recommendation_flow import calculate_recommendations


RAW = Path(__file__).resolve().parents[2] / "ml/data/raw"


class RecommendationServiceTest(unittest.TestCase):
    def setUp(self):
        release = load_catalog_release(RAW)
        self.runtime = Mock()
        self.runtime.get.return_value = LoadedModel(None, None, "Модель отсутствует")
        self.inputs = dict(
            user_id=1, owner_id=1, release=release, runtime=self.runtime,
            car=dict(car_key="MINI:F56", year=2021, head_unit="HU_NBT_EVO", equipment={}),
            features=[dict(row, feature_id=i, active=True)
                      for i, row in enumerate(release.features_by_key.values(), 1)],
            rules=list(release.rules_by_key.values()),
            preferences={key: int(key == "multimedia") for key in release.categories_by_key},
        )

    def test_owner_and_profile_checked_before_runtime(self):
        with self.assertRaises(PermissionError):
            calculate_recommendations(**(self.inputs | {"user_id": 2}))
        with self.assertRaises(ValueError):
            calculate_recommendations(**(self.inputs | {"preferences": {"multimedia": 1}}))
        self.runtime.get.assert_not_called()

    def test_outside_release_never_loads_model(self):
        result = calculate_recommendations(**(self.inputs | {"car": {"car_key": "BMW:G20", "year": 1900}}))
        self.assertTrue(result.selection.outside_catalog)
        self.assertEqual(result.ranking.rows, [])
        self.runtime.get.assert_not_called()

    def test_only_current_features_and_history_reach_ranker(self):
        first = calculate_recommendations(**self.inputs, limit=1)
        self.assertTrue(first.ranking.fallback)
        self.assertEqual(len(first.ranking.rows), 1)
        allowed_key = first.selection.eligible[0]["feature_key"]
        ranker = Mock(return_value=[])
        self.runtime.get.return_value = LoadedModel(ranker, {"model_version": "v1"}, None)
        self.inputs["features"].append(dict(self.inputs["features"][0], feature_key="stale"))
        result = calculate_recommendations(**self.inputs, history={"stale": 5, allowed_key: 0})
        request = ranker.call_args.args[0]
        self.assertEqual(request["history"], {allowed_key: 0})
        self.assertEqual(request["candidates"], result.selection.ml_candidates())
        self.assertNotIn("stale", {row["feature_key"] for row in request["candidates"]})
