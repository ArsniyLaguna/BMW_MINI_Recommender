"""Проверки чистого отбора A19 на типизированных карточках и выпуске A05."""

from copy import deepcopy
import csv
import json
from pathlib import Path
import unittest

from apps.recommendations.services.candidates import ML_FIELDS, select_candidates


ROOT = Path(__file__).resolve().parents[2]


def feature(key, *, price_min=0, price_max=0, implementation_type="coding", active=True):
    return {
        "feature_key": key, "category_key": "comfort", "complexity": "low",
        "implementation_type": implementation_type, "active": active, "title": f"Функция {key}",
        "price_min": price_min, "price_max": price_max,
    }


def rule(key, outcome="compatible", equipment=()):
    return {
        "car_key": "BMW:G20", "feature_key": key,
        "year_from": None, "year_to": None, "verification_status": "verified",
        "outcome": outcome,
        "requirements": {
            "head_units_any": [], "regions_any": [], "sa_codes_all": [],
            "equipment_all": list(equipment),
        },
    }


class CandidateTest(unittest.TestCase):
    def setUp(self):
        self.car = {"car_key": "BMW:G20", "year": 2021, "equipment": {}}
        self.models = {"BMW:G20": {"year_from": 2021, "year_to": 2021}}

    def test_excludes_installed_inactive_and_prohibited(self):
        self.car["equipment"]["installed:hardware"] = True
        keys = ["hardware", "history", "prohibited", "allowed", "inactive"]
        features = [feature(key, active=key != "inactive") for key in keys]
        rules = [rule(key) for key in keys] + [rule("prohibited", "incompatible")]
        before = deepcopy((self.car, features, rules, self.models))

        result = select_candidates(
            self.car, features, rules, self.models, installed_feature_keys={"history"},
        )

        self.assertEqual([row["feature_key"] for row in result.eligible], ["allowed"])
        self.assertEqual(result.unknown, [])
        self.assertEqual(result.conflict_keys, ["prohibited"])
        self.assertEqual(set(result.ml_candidates()[0]), set(ML_FIELDS))
        self.assertEqual((self.car, features, rules, self.models), before)

    def test_unknown_stays_separate_without_budget(self):
        result = select_candidates(
            self.car, [feature("audio", price_min=None, price_max=None)],
            [rule("audio", equipment=["amp"])], self.models, budget_only=True, budget_rub=0,
        )
        self.assertEqual(result.ml_candidates(), [])
        self.assertEqual(result.unknown[0]["compatibility_status"], "unknown")
        self.assertTrue(result.unknown[0]["conditions"])
        self.assertEqual(result.budget_excluded, 0)

    def test_retrofit_requires_consent_for_both_kind_and_status(self):
        features = [feature("new_unit"), feature("trim", implementation_type="retrofit")]
        rules = [dict(rule("new_unit", "retrofit_required"), retrofit_note="Установить блок"),
                 rule("trim")]
        rejected = select_candidates(self.car, features, rules, self.models)
        allowed = select_candidates(self.car, features, rules, self.models, retrofit_allowed=True)
        self.assertEqual(rejected.eligible, [])
        self.assertEqual([row["feature_key"] for row in allowed.eligible], ["new_unit", "trim"])
        self.assertEqual(allowed.eligible[0]["conditions"], "Установить блок")

    def test_strict_filter_needs_full_range_and_preserves_zero_budget(self):
        features = [
            feature("free"), feature("paid", price_max=10),
            feature("unknown_price", price_min=None, price_max=0),
        ]
        rules = [rule(row["feature_key"]) for row in features]
        with self.assertRaisesRegex(ValueError, "бюджет"):
            select_candidates(self.car, features, rules, self.models, budget_only=True)

        result = select_candidates(
            self.car, features, rules, self.models, budget_only=True, budget_rub=0,
        )
        self.assertEqual([row["feature_key"] for row in result.eligible], ["free"])
        self.assertEqual(result.budget_excluded, 2)

    def test_outside_release_returns_no_ml_candidates_or_unknown_cards(self):
        result = select_candidates(
            dict(self.car, year=2022), [feature("light")], [rule("light")], self.models,
        )
        self.assertTrue(result.outside_catalog)
        self.assertEqual(result.ml_candidates(), [])
        self.assertEqual(result.unknown, [])

    def test_smoke_against_verified_release(self):
        raw = ROOT / "ml/data/raw"
        smoke = json.loads((Path(__file__).with_name("smoke_candidates.json")).read_text())
        manifest = json.loads((raw / "data_manifest.json").read_text())
        self.assertEqual(smoke["catalog_version"], manifest["catalog_version"])

        def table(name):
            with (raw / (name + ".csv")).open(encoding="utf-8") as file:
                return list(csv.DictReader(file))

        models = {row["car_key"]: row for row in table("car_models")}
        rules = table("compatibility")
        for row in [*models.values(), *rules]:
            for key in ("year_from", "year_to"):
                row[key] = int(row[key]) if row[key] else None
        for row in rules:
            row["requirements"] = json.loads(row.pop("requirements_json"))
        features = table("features")
        for row in features:
            row["active"] = True
            for key in ("price_min", "price_max"):
                row[key] = int(row[key]) if row[key] else None

        for key, profile in smoke["profiles"].items():
            with self.subTest(car_key=key):
                for car, expected in (
                    (profile["car"], profile["candidates"]),
                    (dict(profile["car"], equipment={}), profile["candidates_with_unknown_equipment"]),
                ):
                    result = select_candidates(car, features, rules, models)
                    self.assertEqual(
                        sorted(row["feature_key"] for row in result.ml_candidates()), expected,
                    )
