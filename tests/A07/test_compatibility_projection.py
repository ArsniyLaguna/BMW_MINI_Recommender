from types import SimpleNamespace
import unittest

from apps.catalog.services.compatibility_projection import (
    car_to_dto,
    evaluate_projected_compatibility,
    rule_to_dto,
)


class CompatibilityProjectionTest(unittest.TestCase):
    def setUp(self):
        self.body = SimpleNamespace(key="BMW:G20", year_to=2022)
        self.car = SimpleNamespace(car_model=self.body, year=2021, region=None,
                                   head_unit=None, equipment={}, sa_codes=None)
        self.feature = SimpleNamespace(key="demo_light")
        self.rule = SimpleNamespace(
            key="demo_01", car_model=self.body, feature=self.feature,
            year_from=None, year_to=None,
            requirements=dict(head_units_any=[], regions_any=[], equipment_all=[], sa_codes_all=[]),
            outcome="compatible", source_url="https://example.invalid", verification_status="verified",
            retrofit_note=None,
        )

    def test_projection_preserves_unknown_fields_and_stable_keys(self):
        self.assertEqual(car_to_dto(self.car), dict(
            car_key="BMW:G20", year=2021, region=None, head_unit=None, equipment={}, sa_codes=None,
        ))
        projection = rule_to_dto(self.rule)
        self.assertEqual((projection["rule_key"], projection["feature_key"]), ("demo_01", "demo_light"))
        self.assertIsNone(projection["year_to"])

    def test_release_outweighs_stale_orm_year_range(self):
        models = {"BMW:G20": {"year_from": 2021, "year_to": 2021}}
        rules = [rule_to_dto(self.rule)]
        def status():
            return evaluate_projected_compatibility(
                self.car, self.feature, release_rules=rules, models_by_key=models,
            )["status"]
        self.assertEqual(status(), "compatible")
        self.car.year = 2022
        self.assertEqual(status(), "unknown")
