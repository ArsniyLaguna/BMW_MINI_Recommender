from pathlib import Path
import unittest
from unittest.mock import patch

from apps.recommendations.services.catalog_release import load_catalog_release
from apps.vehicles.services.catalog_vin import decode_catalog_vin
from apps.vehicles.services import vin


ROOT = Path(__file__).resolve().parents[2]
MODELS = load_catalog_release(ROOT / "ml/data/raw").models_by_key
EXAMPLE = "000TESTV0N0000001"


class CatalogVinTest(unittest.TestCase):
    def setUp(self):
        vin._cache.clear()
        vin._request_times.clear()

    def test_match_from_reported_fields(self):
        cases = [
            ({"Model": "Cooper", "BodyClass": "Hatchback", "Doors": "2"}, "MINI:F56"),
            ({"Model": "Cooper", "BodyClass": "Hatchback", "Doors": "4"}, "MINI:F55"),
            ({"Model": "Cooper Hardtop 2 Door"}, "MINI:F56"),
            ({"Model": "Cooper", "Series": "F56"}, "MINI:F56"),
            ({"Model": "Cooper Convertible"}, "MINI:F57"),
            ({"Model": "Cooper"}, None),
            ({"Model": "Cooper Hardtop 2 Door", "Doors": "4"}, None),
            ({"Model": "Cooper Hardtop 2 Door", "ModelYear": "2024"}, None),
            ({"Model": "Cooper Hardtop 2 Door", "ModelYear": "2025"}, "MINI:F66"),
            ({"Model": "Cooper", "Series": "F56", "ErrorCode": "7"}, None),
            ({"Make": "BMW", "Model": "330i", "BodyClass": "Sedan/Saloon"}, "BMW:G20"),
            ({"Make": "BMW", "Model": "230i", "BodyClass": "Coupe", "ModelYear": "2023"}, "BMW:G42"),
        ]
        for fields, key in cases:
            with self.subTest(fields=fields):
                vin._cache.clear()
                vin._request_times.clear()
                response = {"Make": "MINI", "ModelYear": "2020", "ErrorCode": "0"} | fields
                with patch.object(vin, "_request_values", return_value=response):
                    result = decode_catalog_vin(EXAMPLE, MODELS)
                self.assertEqual(result["car_key"], key)
                self.assertEqual(result["status"], "ok" if key else "partial")
                self.assertNotIn(EXAMPLE, repr(result))
                self.assertIsNone(result["equipment"])
