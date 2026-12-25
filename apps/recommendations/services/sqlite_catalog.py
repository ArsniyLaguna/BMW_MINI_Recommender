"""Read catalogue snapshots from SQLite using the A05 column names."""

from contextlib import closing, contextmanager
import os
from pathlib import Path
import sqlite3

from .catalog_release import CatalogReleaseError, _feature, _model, _rule


class SQLiteCatalog:
    def __init__(self, cursor, placeholder):
        self.cursor = cursor
        self.placeholder = placeholder

    def _rows(self, sql, params=()):
        self.cursor.execute(sql, params)
        columns = [column[0] for column in self.cursor.description]
        return [dict(zip(columns, values)) for values in self.cursor.fetchall()]

    def models(self):
        rows = self._rows("SELECT car_key, brand, chassis, name, year_from, year_to FROM car_models")
        return {row["car_key"]: _model(row) for row in rows}

    def for_body(self, car_key, year):
        rules = [
            _rule(row) for row in self._rows(
                f"""
                SELECT rule_key, car_key, feature_key, year_from, year_to,
                       requirements_json, outcome, source_url, verification_status
                FROM compatibility
                WHERE car_key = {self.placeholder}
                  AND (year_from IS NULL OR year_from <= {self.placeholder})
                  AND (year_to IS NULL OR year_to >= {self.placeholder})
                ORDER BY rule_key
                """,
                (car_key, year, year),
            )
        ]
        features = [
            dict(_feature(row), category=row["category"], active=True)
            for row in self._rows(
                f"""
                SELECT f.feature_key, f.category_key, f.name, f.description,
                       f.implementation_type, f.price_min, f.price_max, f.complexity,
                       f.source_url, c.name AS category
                FROM features AS f
                JOIN categories AS c ON c.category_key = f.category_key
                WHERE EXISTS (
                    SELECT 1 FROM compatibility AS r
                    WHERE r.car_key = {self.placeholder} AND r.feature_key = f.feature_key
                      AND (r.year_from IS NULL OR r.year_from <= {self.placeholder})
                      AND (r.year_to IS NULL OR r.year_to >= {self.placeholder})
                )
                ORDER BY f.feature_key
                """,
                (car_key, year, year),
            )
        ]
        if {row["feature_key"] for row in rules} != {row["feature_key"] for row in features}:
            raise CatalogReleaseError("В SQLite отсутствуют функции или категории из правил.")
        return features, rules


@contextmanager
def open_catalog():
    path = os.environ.get("BMW_MINI_CATALOG_DB")
    if path:
        uri = Path(path).resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as connection, connection:
            connection.execute("BEGIN")
            yield SQLiteCatalog(connection.cursor(), "?")
        return

    try:
        from django.core.exceptions import ImproperlyConfigured
        from django.db import DatabaseError, connection, transaction
    except ImportError as error:
        raise CatalogReleaseError("Укажите SQLite через BMW_MINI_CATALOG_DB или Django.") from error

    try:
        if connection.vendor != "sqlite":
            raise CatalogReleaseError("Для каталога требуется SQLite.")
        with transaction.atomic(), connection.cursor() as cursor:
            yield SQLiteCatalog(cursor, "%s")
    except (DatabaseError, ImproperlyConfigured) as error:
        raise CatalogReleaseError("Каталог SQLite недоступен.") from error
