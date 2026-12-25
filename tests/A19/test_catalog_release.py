import csv
import hashlib
import json
import shutil
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from apps.recommendations.services.catalog_release import CatalogReleaseError, load_catalog_release


RAW = Path(__file__).resolve().parents[2] / "ml" / "data" / "raw"


class CatalogReleaseTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name) / "raw"
        shutil.copytree(RAW, self.directory)

    def test_incomplete_manifest_is_rejected(self):
        path = self.directory / "data_manifest.json"
        manifest = json.loads(path.read_text())
        del manifest["gaps"]
        path.write_text(json.dumps(manifest))
        with self.assertRaises(CatalogReleaseError):
            load_catalog_release(self.directory)

    def test_release_and_exact_feature_snapshot(self):
        release = load_catalog_release(self.directory)
        feature = deepcopy(release.features_by_key["climate_ac_auto"])
        rules = [deepcopy(r) for r in release.rules_by_key.values()
                 if r["feature_key"] == feature["feature_key"]]
        self.assertIn("BMW:F30", release.models_by_key)
        self.assertEqual(len(release.categories_by_key), 7)
        self.assertGreater(len({row["car_key"] for row in rules}), 1)
        self.assertTrue(release.matches_feature(dict(feature, active=True), reversed(rules)))
        self.assertFalse(release.matches_feature(dict(feature, active=False), rules))
        self.assertFalse(release.matches_feature(dict(feature, feature_key="demo_unsafe"), rules))
        self.assertFalse(release.matches_feature(dict(feature, description="Outdated"), rules))
        self.assertFalse(release.matches_feature(feature, rules[1:]))
        self.assertFalse(release.matches_feature(feature, rules + [rules[0]]))
        self.assertFalse(release.matches_feature(feature, rules + [dict(rules[0], rule_key="extra")]))
        changed = [dict(rules[0], outcome="incompatible"), *rules[1:]]
        self.assertFalse(release.matches_feature(feature, changed))

    def test_bytes_are_verified_for_every_csv(self):
        for path in sorted(self.directory.glob("*.csv")):
            with self.subTest(path=path.name):
                original = path.read_bytes()
                path.write_bytes(original + b"\n")
                with self.assertRaisesRegex(CatalogReleaseError, r"SHA-256 mismatch"):
                    load_catalog_release(self.directory)
                path.write_bytes(original)

    def test_row_count_mismatch_fails_closed(self):
        path = self.directory / "data_manifest.json"
        manifest = json.loads(path.read_text())
        manifest["files"]["features.csv"]["rows"] += 1
        path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(CatalogReleaseError, "row count mismatch"):
            load_catalog_release(self.directory)

    def test_retrofit_note_requires_matching_release_and_rule(self):
        path = self.directory / "compatibility.csv"
        with path.open(newline="") as file:
            reader = csv.DictReader(file)
            fields, rules = reader.fieldnames, list(reader)
        first = rules[0]
        first["outcome"] = "retrofit_required"
        with path.open("w", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rules)
        path_manifest = self.directory / "data_manifest.json"
        manifest = json.loads(path_manifest.read_text())
        manifest["files"][path.name]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        path_manifest.write_text(json.dumps(manifest))

        rule_key = first["rule_key"]
        notes_path = self.directory / "source_notes.json"
        note = {"source_url": first["source_url"],
                "verification_status": first["verification_status"],
                "retrofit_note": "Установить дополнительный модуль."}
        for version, key, record, expected in (
            (manifest["catalog_version"], rule_key, note, note["retrofit_note"]),
            ("outdated", rule_key, note, None),
            (manifest["catalog_version"], "another", note, None),
            (manifest["catalog_version"], rule_key, dict(note, source_url="https://example.test"), None),
            (manifest["catalog_version"], rule_key, dict(note, verification_status="unverified"), None),
        ):
            with self.subTest(version=version, key=key, record=record):
                notes_path.write_text(json.dumps({"catalog_version": version, "rules": {key: record}}))
                release = load_catalog_release(self.directory)
                self.assertEqual(release.rules_by_key[rule_key]["retrofit_note"], expected)
