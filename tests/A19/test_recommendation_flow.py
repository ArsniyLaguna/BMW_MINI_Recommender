"""Локальная проверка цепочки A05 → A07 → резервное ранжирование A19."""

import json
from pathlib import Path
import unittest

from apps.recommendations.services.candidates import select_candidates
from apps.recommendations.services.catalog_release import load_catalog_release
from apps.recommendations.services.ranking import rank_recommendations


ROOT = Path(__file__).resolve().parents[2]


class RecommendationFlowTest(unittest.TestCase):
    def test_same_car_different_preferences_and_installed_items(self):
        release = load_catalog_release(ROOT / "ml/data/raw")
        profiles = json.loads((Path(__file__).with_name("smoke_candidates.json")).read_text(encoding="utf-8"))
        self.assertEqual(release.version, profiles["catalog_version"])
        profile = profiles["profiles"]["MINI:F56"]
        mdl = release.models_by_key
        features = [dict(row, active=True) for row in release.features_by_key.values()]
        rules = list(release.rules_by_key.values())
        # Simulate the DTOs supplied by the ORM, including a stale unapproved row.
        features.append(dict(features[0], feature_key="demo_unsafe"))
        allowed = [
            row for row in features
            if release.matches_feature(row, [r for r in rules if r["feature_key"] == row["feature_key"]])
        ]
        self.assertNotIn("demo_unsafe", {row["feature_key"] for row in allowed})
        selected = select_candidates(profile["car"], allowed, rules, mdl)
        self.assertEqual(sorted(row["feature_key"] for row in selected.eligible), profile["candidates"])

        def rank(selection, category):
            preferences = dict.fromkeys(release.categories_by_key, 0)
            preferences[category] = 1
            by_key = {feature["feature_key"]: i for i, feature in enumerate(features, 1)}
            request = {"preferences": preferences, "candidates": selection.ml_candidates()}
            result = rank_recommendations(request, by_key, limit=1)
            self.assertTrue(result.fallback)
            [row] = result.rows
            self.assertEqual(row["score"], 1)
            return next(key for key, value in by_key.items() if value == row["feature_id"])

        first = rank(selected, "climate")
        second = rank(selected, "multimedia")
        self.assertNotEqual(first, second)
        updated = select_candidates(profile["car"], allowed, rules, mdl, installed_feature_keys={first})
        self.assertNotIn(first, [row["feature_key"] for row in updated.eligible])
        self.assertNotEqual(rank(updated, "climate"), first)
