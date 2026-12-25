import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
DATA = Path("ml/data")
SCRIPT = Path("ml/normalize_catalog.py")
APPROVED = DATA / "approved_features.txt"
STAGING = DATA / "staging"
OUTPUTS = (DATA / "raw", DATA / "fixtures/catalog")

HEADERS = {
    "car_models.csv": "car_key,brand,chassis,name,year_from,year_to",
    "categories.csv": "category_key,name",
    "features.csv": (
        "feature_key,category_key,name,description,implementation_type,"
        "price_min,price_max,complexity,source_url"
    ),
    "compatibility.csv": (
        "rule_key,car_key,feature_key,year_from,year_to,requirements_json,"
        "outcome,source_url,verification_status"
    ),
}
CATEGORIES = {
    "comfort", "multimedia", "lighting", "instruments", "driver_assistance",
    "climate", "exterior",
}
REQUIREMENTS = {
    "head_units_any": [],
    "equipment_all": [],
    "sa_codes_all": [],
    "regions_any": [],
}


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        return reader.fieldnames, list(reader)


def write_csv(path, headers, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, headers)
        writer.writeheader()
        writer.writerows(rows)


class CatalogTest(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        (self.root / DATA).mkdir(parents=True)
        shutil.copy2(ROOT / SCRIPT, self.root / SCRIPT)
        shutil.copy2(ROOT / APPROVED, self.root / APPROVED)
        shutil.copytree(ROOT / STAGING, self.root / STAGING)

    def invoke(self):
        return subprocess.run(
            [sys.executable, str(SCRIPT)],
            cwd=self.root,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def build(self):
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def snapshot(self):
        return {
            path.relative_to(self.root): path.read_bytes()
            for directory in OUTPUTS
            for path in (self.root / directory).rglob("*")
            if path.is_file()
        }

    def check_output(self, directory):
        root = self.root / directory
        manifest = json.loads((root / "data_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["schema_version"], "1")
        self.assertIsInstance(manifest["catalog_version"], str)
        self.assertTrue(manifest["catalog_version"])
        self.assertIsInstance(manifest["gaps"], list)
        self.assertTrue(all(isinstance(gap, str) for gap in manifest["gaps"]))
        self.assertEqual(set(manifest["files"]), set(HEADERS))
        self.assertEqual({path.name for path in root.glob("*.csv")}, set(HEADERS))

        tables = {}
        for filename, header in HEADERS.items():
            path = root / filename
            columns, rows = read_csv(path)
            self.assertEqual(columns, header.split(","), filename)
            record = manifest["files"][filename]
            self.assertEqual(record["rows"], len(rows), filename)
            self.assertEqual(record["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertTrue(rows, filename)
            key = columns[0]
            table = {row[key]: row for row in rows}
            self.assertEqual(len(table), len(rows), filename)
            self.assertFalse(any(row_key.startswith("syn_") for row_key in table), filename)
            tables[filename] = table

        features = tables["features.csv"]
        cars = tables["car_models.csv"]
        rules = tables["compatibility.csv"]
        self.assertEqual(tables["categories.csv"].keys(), CATEGORIES)
        for feature in features.values():
            self.assertIn(feature["category_key"], tables["categories.csv"])
        for rule in rules.values():
            self.assertIn(rule["car_key"], cars)
            self.assertIn(rule["feature_key"], features)
            car = cars[rule["car_key"]]
            year_from = int(rule["year_from"] or car["year_from"])
            year_to = int(rule["year_to"] or car["year_to"])
            self.assertLessEqual(
                max(year_from, int(car["year_from"])),
                min(year_to, int(car["year_to"])),
                rule["rule_key"],
            )
            requirements = json.loads(rule["requirements_json"])
            self.assertIsInstance(requirements, dict)
            self.assertEqual(set(requirements), set(REQUIREMENTS))
            for values in requirements.values():
                self.assertIsInstance(values, list)
                self.assertTrue(all(isinstance(value, str) and value for value in values))

        notes_path = root / "source_notes.json"
        if notes_path.exists():
            notes = json.loads(notes_path.read_text(encoding="utf-8"))
            self.assertEqual(notes["catalog_version"], manifest["catalog_version"])
            for section, table in (("cars", cars), ("features", features), ("rules", rules)):
                self.assertLessEqual(notes[section].keys(), table.keys())
            for key, note in notes["rules"].items():
                for field in ("source_url", "verification_status"):
                    self.assertEqual(note[field], rules[key][field], key)
        return tables

    def test_build_is_reproducible_and_outputs_match_contract(self):
        self.build()
        first = self.snapshot()
        raw, fixture = (self.check_output(directory) for directory in OUTPUTS)
        self.assertEqual(
            {row["brand"] for row in raw["car_models.csv"].values()},
            {"BMW", "MINI"},
        )
        approved = set((self.root / APPROVED).read_text(encoding="utf-8").split())
        for tables in (raw, fixture):
            self.assertLessEqual(tables["features.csv"].keys(), approved)
        for filename in HEADERS:
            for key, row in fixture[filename].items():
                self.assertEqual(row, raw[filename][key], filename)
        self.assertLess(len(fixture["compatibility.csv"]), len(raw["compatibility.csv"]))

        for directory in OUTPUTS:
            shutil.rmtree(self.root / directory)
        self.build()
        self.assertEqual(self.snapshot(), first)

    def test_compatible_feature_outside_allowlist_is_excluded(self):
        self.build()
        safe_output = self.snapshot()
        directory = self.root / STAGING / "bmw"
        feature_path = directory / "features.csv"
        rule_path = directory / "compatibility.csv"
        columns, features = read_csv(feature_path)
        feature = dict(features[0], feature_key="demo_unsafe", name="Тест исключения")
        write_csv(feature_path, columns, [*features, feature])
        columns, rules = read_csv(rule_path)
        rule = dict(
            rules[0],
            rule_key="demo_unsafe_01",
            feature_key=feature["feature_key"],
            requirements_json=json.dumps(REQUIREMENTS),
            outcome="compatible",
            verification_status="verified",
        )
        write_csv(rule_path, columns, [*rules, rule])

        notes_path = directory / "source_notes.json"
        notes = json.loads(notes_path.read_text(encoding="utf-8"))
        for section, key, row in (
            ("features", feature["feature_key"], feature),
            ("rules", rule["rule_key"], rule),
        ):
            notes[section][key] = {
                "source_url": row["source_url"],
                "verified_at": None,
                "verification_status": "verified",
                "note": "Сценарий проверки допуска.",
            }
        notes_path.write_text(json.dumps(notes, ensure_ascii=False), encoding="utf-8")

        self.build()
        for directory in OUTPUTS:
            tables = self.check_output(directory)
            self.assertNotIn("demo_unsafe", tables["features.csv"])
            self.assertNotIn("demo_unsafe_01", tables["compatibility.csv"])
            for filename in HEADERS:
                relative_path = directory / filename
                self.assertEqual((self.root / relative_path).read_bytes(), safe_output[relative_path])

    def test_invalid_staging_preserves_previous_release(self):
        self.build()
        first = self.snapshot()
        directory = self.root / STAGING / "bmw"
        invalid_requirements = dict(REQUIREMENTS, equipment_all=[True])
        nul_requirements = dict(REQUIREMENTS, equipment_all=["abc\x00def"])
        for filename, field, value in (
            ("compatibility.csv", "requirements_json", "{"),
            ("compatibility.csv", "requirements_json", "[]"),
            ("compatibility.csv", "requirements_json", json.dumps(invalid_requirements)),
            ("compatibility.csv", "requirements_json", json.dumps(nul_requirements)),
            ("features.csv", "description", "abc\x00def"),
            ("compatibility.csv", "car_key", "BMW:G999"),
            ("car_models.csv", "year_from", "9999"),
            ("compatibility.csv", None, None),
        ):
            with self.subTest(filename=filename, field=field, value=value):
                path = directory / filename
                original = path.read_bytes()
                columns, rows = read_csv(path)
                if field is None:
                    rows.append(rows[0].copy())
                else:
                    rows[0][field] = value
                try:
                    write_csv(path, columns, rows)
                    result = self.invoke()
                    self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual(self.snapshot(), first)
                finally:
                    path.write_bytes(original)

    def test_unverified_car_and_its_rules_stay_in_staging(self):
        self.build()
        car_key = "BMW:F30"
        baseline = self.check_output(OUTPUTS[0])
        self.assertIn(car_key, baseline["car_models.csv"])
        self.assertTrue(any(
            rule["car_key"] == car_key for rule in baseline["compatibility.csv"].values()
        ))

        path = self.root / STAGING / "bmw/source_notes.json"
        notes = json.loads(path.read_text(encoding="utf-8"))
        notes["cars"][car_key].update(verification_status="unverified", verified_at=None)
        path.write_text(json.dumps(notes, ensure_ascii=False), encoding="utf-8")
        self.build()

        for directory in OUTPUTS:
            tables = self.check_output(directory)
            self.assertNotIn(car_key, tables["car_models.csv"])
            self.assertFalse(any(
                rule["car_key"] == car_key for rule in tables["compatibility.csv"].values()
            ))

    def test_fixture_write_failure_preserves_raw_release(self):
        self.build()
        blocked_path = self.root / OUTPUTS[1] / "compatibility.csv"
        blocked_path.unlink()
        blocked_path.mkdir()
        marker = blocked_path / "marker.txt"
        marker.write_text("test", encoding="utf-8")
        first = self.snapshot()

        feature_path = self.root / STAGING / "bmw/features.csv"
        columns, features = read_csv(feature_path)
        features[0]["description"] += " Уточнение формулировки."
        write_csv(feature_path, columns, features)

        result = self.invoke()
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(blocked_path.is_dir())
        self.assertEqual(self.snapshot(), first)


if __name__ == "__main__":
    unittest.main()
