from contextlib import closing
import csv
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from types import ModuleType
import unittest
from unittest.mock import Mock, patch

from apps.recommendations.services.service import ALGORITHMS, get_recommendations


ROOT = Path(__file__).resolve().parents[2]


def load_catalog(path):
    """Fixture only. Model D3's imported SQLite using the published DTO columns."""
    integer_columns = {"year_from", "year_to", "price_min", "price_max"}
    with closing(sqlite3.connect(path)) as db, db:
        for table in ("car_models", "categories", "features", "compatibility"):
            with (ROOT / f"ml/data/raw/{table}.csv").open(encoding="utf-8", newline="") as stream:
                reader = csv.reader(stream)
                columns = next(reader)
                definitions = [column + (" INTEGER" if column in integer_columns else " TEXT")
                               for column in columns]
                db.execute(f"CREATE TABLE {table} ({', '.join(definitions)})")
                placeholders = ", ".join("?" for _ in columns)
                db.executemany(f"INSERT INTO {table} VALUES ({placeholders})",
                               ([value or None for value in row] for row in reader))


class PublicRecommendationsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.database = Path(directory.name) / "catalog.sqlite3"
        load_catalog(cls.database)

    def setUp(self):
        env = patch.dict("os.environ", {"BMW_MINI_CATALOG_DB": str(self.database)})
        env.start()
        self.addCleanup(env.stop)
        module = ModuleType("ml.inference")
        self.recommend = module.recommend = Mock(side_effect=self.rank)
        inference = patch.dict(sys.modules, {"ml.inference": module})
        inference.start()
        self.addCleanup(inference.stop)
        self.car = {"car_key": "MINI:F56", "year": 2020, "equipment": {"ecu_ihka_va02": True}}

    @staticmethod
    def rank(car, preferences, candidates, algorithm, history=None, limit=10):
        return [
            {"feature_key": candidate["feature_key"], "score": 0.85, "reason": "Тест ранжирования"}
            for candidate in candidates[:limit]
        ]

    def test_four_algorithms_receive_only_eligible_candidates(self):
        for algorithm in ALGORITHMS:
            with self.subTest(algorithm=algorithm):
                result = get_recommendations(self.car, {"climate": 1.0}, algorithm,
                                             history={"climate_ac_auto": 3}, limit=1)
                self.assertEqual(result["status"], "ok")
                args, kwargs = self.recommend.call_args
                self.assertEqual(args[3], algorithm)
                self.assertEqual(kwargs, {"history": {"climate_ac_auto": 3}, "limit": 1})
                candidate_keys = {row["feature_key"] for row in args[2]}
                self.assertIn("climate_ac_auto", candidate_keys)
                self.assertTrue(candidate_keys.isdisjoint(row["feature_key"] for row in result["unknown"]))
                self.assertEqual(len(result["recommendations"]), 1)
                card = result["recommendations"][0]
                self.assertEqual(card["category"], "Климат")
                self.assertEqual(card["compatibility_status"], "compatible")
                self.assertIsNone(card["price_min"])
                unknown = next(row for row in result["unknown"] if row["requirements"])
                self.assertTrue(unknown["requirements"][0]["missing"])

    def test_unknown_only_skips_inference(self):
        result = get_recommendations({"car_key": "MINI:F56", "year": 2020}, {}, "content")
        self.assertEqual(result["status"], "ok")
        self.assertTrue(result["unknown"])
        self.assertFalse(result["recommendations"])
        self.recommend.assert_not_called()

    def test_explicit_prohibition_wins(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "prohibition.sqlite3"
            with closing(sqlite3.connect(self.database)) as original:
                with closing(sqlite3.connect(path)) as copy, copy:
                    original.backup(copy)
                    copy.execute("""
                        UPDATE compatibility SET outcome = 'incompatible'
                        WHERE car_key = 'MINI:F56' AND feature_key = 'climate_ac_auto'
                        """)
            with patch.dict("os.environ", {"BMW_MINI_CATALOG_DB": str(path)}):
                result = get_recommendations(self.car, {}, "baseline")
        self.assertEqual(result["status"], "ok")
        self.assertNotIn("climate_ac_auto", {row["feature_key"] for row in result["unknown"]})
        self.assertNotIn("climate_ac_auto", {row["feature_key"] for row in result["recommendations"]})

    def test_model_unavailable_and_invalid_output(self):
        self.recommend.side_effect = FileNotFoundError
        result = get_recommendations(self.car, {}, "catboost")
        self.assertEqual(result["status"], "algorithm_unavailable")
        self.assertTrue(result["unknown"])
        self.assertEqual(self.recommend.call_count, 1)
        self.recommend.side_effect = None
        self.recommend.return_value = [{"feature_key": "unrequested", "score": 0.9, "reason": "test"}]
        result = get_recommendations(self.car, {}, "baseline")
        self.assertEqual(result["status"], "ranking_error")
        self.assertEqual(result["recommendations"], [])

    def test_explicit_fallback_is_rejected(self):
        self.recommend.side_effect = None
        self.recommend.return_value = [{
            "feature_key": "climate_ac_auto", "score": 0.9,
            "reason": "Резервный режим", "algorithm": "baseline",
        }]
        result = get_recommendations(self.car, {}, "catboost")
        self.assertEqual(result["status"], "algorithm_unavailable")
        self.assertEqual(result["recommendations"], [])

    def test_select_vehicle_using_vin(self):
        row = {"Make": "MINI", "Model": "Cooper", "ModelYear": "2019",
               "BodyClass": "Hatchback", "Doors": "2", "ErrorCode": "0"}
        sample = "000TESTV0N0000001"
        with patch("apps.vehicles.services.vin._request_values", return_value=row) as transport:
            result = get_recommendations({"vin": sample, "equipment": self.car["equipment"]}, {}, "knn")
        transport.assert_called_once()
        self.assertEqual(result["car"]["car_key"], "MINI:F56")
        self.assertEqual(result["car"]["year"], 2019)
        self.assertTrue(result["recommendations"])
        self.assertNotIn(sample, repr(result))
        self.assertNotIn(sample, repr(self.recommend.call_args))

    def test_invalid_input_and_absent_catalog(self):
        self.assertEqual(get_recommendations(self.car, {}, "hybrid")["status"], "invalid_algorithm")
        self.assertEqual(get_recommendations(dict(self.car, year=2025), {}, "knn")["status"],
                         "outside_catalog")
        self.assertEqual(get_recommendations(dict(self.car, equipment={"option": "false"}), {}, "knn")["status"],
                         "invalid_input")
        with patch.dict("os.environ", {"BMW_MINI_CATALOG_DB": str(self.database) + ".missing"}):
            self.assertEqual(get_recommendations(self.car, {}, "knn")["status"], "catalog_unavailable")
        self.recommend.assert_not_called()
