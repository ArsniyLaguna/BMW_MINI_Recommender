from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, transaction

from apps.catalog.models import CarModel, Category, CompatibilityRule, Feature
from apps.recommendations.services.catalog_release import CatalogReleaseError, load_catalog_release


class Command(BaseCommand):
    help = "Загрузить проверенный снимок A05 в каталог SQLite."

    def add_arguments(self, parser):
        parser.add_argument("--path", required=True, help="Каталог с CSV и data_manifest.json")

    def handle(self, *args, **options):
        try:
            release = load_catalog_release(options["path"])
        except CatalogReleaseError as error:
            raise CommandError(str(error)) from error

        cars = [CarModel(**row) for row in release.models_by_key.values()]
        categories = [Category(**row) for row in release.categories_by_key.values()]
        features = []
        for feature in release.features_by_key.values():
            row = feature.copy()
            features.append(Feature(category_id=row.pop("category_key"), **row))
        rules = []
        for rule in release.rules_by_key.values():
            row = rule.copy()
            rules.append(CompatibilityRule(
                car_id=row.pop("car_key"),
                feature_id=row.pop("feature_key"),
                requirements_json=row.pop("requirements"),
                **row,
            ))

        try:
            with transaction.atomic():
                CompatibilityRule.objects.all().delete()
                Feature.objects.all().delete()
                Category.objects.all().delete()
                CarModel.objects.all().delete()

                CarModel.objects.bulk_create(cars)
                Category.objects.bulk_create(categories)
                Feature.objects.bulk_create(features)
                CompatibilityRule.objects.bulk_create(rules)
        except DatabaseError as error:
            raise CommandError(f"Импорт каталога отменён: {error}") from error

        self.stdout.write(self.style.SUCCESS(
            f"A05: {len(cars)} кузовов, {len(categories)} категорий, "
            f"{len(features)} функций, {len(rules)} правил."
        ))
