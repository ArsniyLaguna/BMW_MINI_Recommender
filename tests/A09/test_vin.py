from http.client import RemoteDisconnected
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from apps.vehicles.services import vin


FIXTURES = Path(__file__).resolve().parent
CASES = json.loads((FIXTURES / "cases.json").read_text(encoding="utf-8"))
MOCKS = json.loads((FIXTURES / "vpic_mocks.json").read_text(encoding="utf-8"))
DECODE_CASES = {case["id"]: case for case in CASES["decode_cases"]}


class VinTest(unittest.TestCase):
    def setUp(self):
        vin._cache.clear()
        vin._request_times.clear()
        transport = patch.object(vin, "HTTPSConnection", autospec=True)
        self.connect = transport.start()
        self.addCleanup(transport.stop)
        self.connection = self.connect.return_value

    def setup_response(self, name):
        self.connect.reset_mock(return_value=False)
        self.connection.getresponse.side_effect = None
        if name is None:
            return
        answer = MOCKS[name]
        if answer["kind"] == "timeout":
            self.connection.getresponse.side_effect = TimeoutError
            return
        if answer["kind"] == "connection_error":
            self.connection.getresponse.side_effect = RemoteDisconnected
            return
        response = self.connection.getresponse.return_value
        response.status = answer["status_code"]
        payload = answer["body_text"] if "body_text" in answer else json.dumps(answer["body"])
        response.read.return_value = payload.encode("utf-8")

    def check_result(self, result, case):
        self.assertEqual(set(result), set(CASES["result_keys"]))
        for key, value in case["expected_result"].items():
            self.assertEqual(result[key], value, key)
        self.assertTrue(result["message"])

    def test_decode_cases(self):
        for case in DECODE_CASES.values():
            with self.subTest(case=case["id"]):
                vin._cache.clear()
                vin._request_times.clear()
                self.setup_response(case["mock"])
                result = vin.decode_vin(**case["input"])
                self.check_result(result, case)

                request = case["expected_request"]
                if request is None:
                    self.connect.assert_not_called()
                    continue
                endpoint = urlsplit(request["url"])
                self.connect.assert_called_once_with(endpoint.hostname, timeout=request["timeout_seconds"])
                self.connection.request.assert_called_once()
                method, endpoint_with_query = self.connection.request.call_args.args
                received = urlsplit(endpoint_with_query)
                self.assertEqual(method, request["method"])
                self.assertEqual(received.path, endpoint.path)
                self.assertEqual(parse_qs(received.query), {
                    key: [str(value)] for key, value in request["query"].items()
                })
                self.connection.close.assert_called_once()

    def test_partial_engine_data_without_make_or_model(self):
        row = {"EngineModel": "FixtureEngine", "FuelTypePrimary": "Gasoline",
               "DisplacementL": "2.0", "ErrorCode": "7"}
        with patch.object(vin, "_request_values", return_value=row):
            result = vin.decode_vin("000TESTV0N0000001")
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["engine_model"], "FixtureEngine")
        self.assertEqual(result["displacement_l"], 2.0)
        self.assertIsNone(result["brand"])

    def test_cache_cases(self):
        for sequence in CASES["cache_cases"]:
            with self.subTest(sequence=sequence["id"]):
                vin._cache.clear()
                vin._request_times.clear()
                for step in sequence["steps"]:
                    case = DECODE_CASES[step["decode_case"]]
                    self.setup_response(case["mock"])
                    result = vin.decode_vin(**case["input"])
                    self.check_result(result, case)
                    self.assertEqual(self.connect.call_count, step["expected_mock_calls"])

    def test_rate_limit_and_expiry(self):
        case = DECODE_CASES["bmw_with_model_year"]
        self.setup_response(case["mock"])
        with patch.object(vin, "monotonic", return_value=100) as clock:
            for year in range(2020, 2025):
                self.assertEqual(vin.decode_vin(case["input"]["vin"], year)["status"], "ok")
            self.assertEqual(vin.decode_vin(case["input"]["vin"], 2025)["status"], "unavailable")
            self.assertEqual(vin.decode_vin(case["input"]["vin"], 2024)["status"], "ok")
            self.assertEqual(self.connect.call_count, 5)
            clock.return_value += vin._CACHE_SECONDS
            self.assertEqual(vin.decode_vin(case["input"]["vin"], 2024)["status"], "ok")
            self.assertEqual(self.connect.call_count, 6)

    def test_reject_invalid_year_and_unicode_uppercase(self):
        case = DECODE_CASES["bmw_with_model_year"]
        self.assertEqual(vin.decode_vin(case["input"]["vin"], True)["status"], "invalid")
        self.assertEqual(vin.decode_vin(case["input"]["vin"], 99)["status"], "invalid")
        self.assertEqual(vin.decode_vin(case["input"]["vin"].replace("S", "ſ"))["status"], "invalid")
        self.connect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
