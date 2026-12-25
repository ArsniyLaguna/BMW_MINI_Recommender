"""Проверка чистого модуля A07 на JSON-сценариях."""

import json
import unittest
from copy import deepcopy
from pathlib import Path

from apps.catalog.compatibility import evaluate_compatibility, prepare_rules


FIXTURES = Path(__file__).resolve().parent


def read_json(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class CompatibilityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = read_json("catalog.json")
        cls.cases = read_json("cases.json")
        cls.rules_by_key = {rule["rule_key"]: rule for rule in cls.catalog["rules"]}

    def inputs(self, case):
        car = deepcopy(self.catalog["cars"][case["car"]])
        rules = [deepcopy(self.rules_by_key[key]) for key in case["rules"]]
        return car, rules

    def test_prepare_rules(self):
        for case in self.cases["prepare_rules"]:
            with self.subTest(case=case["id"]):
                car, rules = self.inputs(case)
                models = deepcopy(self.catalog["model_sets"][case["models"]])
                before = deepcopy((car, rules, models))
                result = prepare_rules(car, rules, models)
                self.assertEqual((car, rules, models), before)
                expected = case["expected_rules"]
                if expected is None:
                    self.assertIsNone(result)
                    continue
                actual = {rule["rule_key"]: [rule["year_from"], rule["year_to"]] for rule in result}
                self.assertEqual(actual, expected)
                self.assertEqual(len(result), len(expected))
                for rule in result:
                    start, end = expected[rule["rule_key"]]
                    self.assertEqual(rule, dict(self.rules_by_key[rule["rule_key"]],
                                                year_from=start, year_to=end))

    def test_evaluate_compatibility(self):
        for case in self.cases["evaluate_compatibility"]:
            with self.subTest(case=case["id"]):
                car, rules = self.inputs(case)
                for rule in rules:
                    rule.update(year_from=2021, year_to=2021)
                before = deepcopy((car, rules))
                result = evaluate_compatibility(car, case["feature_key"], rules)
                self.assertEqual((car, rules), before)
                self.assertEqual(set(result), {"status", "reason", "conditions", "conflict"})
                self.assertTrue(result["reason"])
                for key, value in case["expected"].items():
                    self.assertEqual(result[key], value)

    def test_failed_condition_excludes_possible_prohibition(self):
        car = deepcopy(self.catalog["cars"]["base_2021"])
        rules = [deepcopy(self.rules_by_key[key]) for key in ("demo_01", "demo_prohibition")]
        rules[1]["requirements"]["head_units_any"] = ["known_unit"]
        car["head_unit"] = "different_unit"
        prepared = prepare_rules(car, rules, self.catalog["model_sets"]["mini_catalog"])

        result = evaluate_compatibility(car, "demo_light", prepared)

        self.assertEqual(result["status"], "compatible")
        self.assertFalse(result["conflict"])

    def test_prepared_rules_do_not_share_requirements_with_source(self):
        car = self.catalog["cars"]["base_2021"]
        source = [deepcopy(self.rules_by_key["demo_02"])]
        before = deepcopy(source)
        prepared = prepare_rules(car, source, self.catalog["model_sets"]["mini_catalog"])

        prepared[0]["requirements"]["equipment_all"].append("another_part")

        self.assertEqual(source, before)


if __name__ == "__main__":
    unittest.main()
