from pathlib import Path
from shutil import copytree

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.catalog.models import CarModel, Category, CompatibilityRule, Feature
from apps.recommendations.services.catalog_release import load_catalog_release
from apps.recommendations.services.sqlite_catalog import open_catalog


CATALOG = Path(__file__).resolve().parents[2] / "ml" / "data" / "raw"


@pytest.mark.django_db
def test_reimport_and_invalid_release_preserve_the_sqlite_catalog(monkeypatch, tmp_path):
    monkeypatch.delenv("BMW_MINI_CATALOG_DB", raising=False)
    for _ in range(2):
        call_command("import_catalog", path=CATALOG)

    copy = tmp_path / "catalog"
    copytree(CATALOG, copy)
    (copy / "features.csv").write_text("invalid", encoding="utf-8")
    with pytest.raises(CommandError, match="SHA-256 mismatch"):
        call_command("import_catalog", path=copy)

    release = load_catalog_release(CATALOG)
    assert CarModel.objects.count() == len(release.models_by_key)
    assert Category.objects.count() == len(release.categories_by_key)
    assert Feature.objects.count() == len(release.features_by_key)
    assert CompatibilityRule.objects.count() == len(release.rules_by_key)
    with open_catalog() as catalog:
        assert catalog.models() == release.models_by_key
        features, rules = catalog.for_body("BMW:G20", 2021)
    assert features
    assert rules
    assert {rule["feature_key"] for rule in rules} == {feature["feature_key"] for feature in features}
