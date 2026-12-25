import unittest

from apps.recommendations.services.saved_results import saved_recommendations_context
import test_recommendation_service


class SavedResultsTest(unittest.TestCase):
    def setUp(self):
        fixture = test_recommendation_service.RecommendationServiceTest()
        fixture.setUp()
        self.inputs = {k: v for k, v in fixture.inputs.items() if k not in {"runtime", "preferences"}}
        ids = {x["feature_key"]: x["feature_id"] for x in self.inputs["features"]}
        self.audio = ids["bluetooth_audio_streaming"]
        self.ringtone = ids["idrive_ringtone"]
        self.rows = [
            dict(feature_id=key, score=score, reason="Архивная оценка", model_version="fallback")
            for key, score in [(self.audio, 0.4), (self.ringtone, 0.9)]
        ]

    def test_keeps_saved_order_scores_and_current_labels(self):
        context = saved_recommendations_context(
            **self.inputs, saved_rows=self.rows, favorite_feature_ids={self.audio},
        )
        self.assertTrue(context["fallback"])
        self.assertEqual([x["feature_id"] for x in context["recommendations"]], [self.audio, self.ringtone])
        self.assertEqual(context["recommendations"][0]["score_100"], 40)
        self.assertTrue(context["recommendations"][0]["is_favorite"])

    def test_hides_installed_and_moves_unknown_to_unscored_section(self):
        context = saved_recommendations_context(
            **self.inputs, saved_rows=self.rows, installed_feature_keys={"bluetooth_audio_streaming"},
        )
        self.assertEqual([x["feature_id"] for x in context["recommendations"]], [self.ringtone])
        self.inputs["car"]["head_unit"] = None
        context = saved_recommendations_context(**self.inputs, saved_rows=self.rows)
        self.assertEqual(context["recommendations"], [])
        [row] = [x for x in context["unknown"] if x["feature_id"] == self.ringtone]
        self.assertNotIn("score", row)

    def test_rejects_foreign_vehicle_before_reading_result(self):
        with self.assertRaises(PermissionError):
            saved_recommendations_context(**(self.inputs | {"user_id": 2}), saved_rows=None)
