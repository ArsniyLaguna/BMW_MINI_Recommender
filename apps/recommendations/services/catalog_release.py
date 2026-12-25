"""Read the A05 release before relying on imported catalogue data."""

import csv
import hashlib
import io
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit


_COLUMNS = {
    "car_models": "car_key,brand,chassis,name,year_from,year_to",
    "categories": "category_key,name",
    "features": (
        "feature_key,category_key,name,description,implementation_type,"
        "price_min,price_max,complexity,source_url"
    ),
    "compatibility": (
        "rule_key,car_key,feature_key,year_from,year_to,requirements_json,"
        "outcome,source_url,verification_status"
    ),
}
_REQUIREMENTS = ("head_units_any", "equipment_all", "sa_codes_all", "regions_any")
_CATEGORIES = {
    "comfort", "multimedia", "lighting", "instruments", "driver_assistance", "climate", "exterior"
}


class CatalogReleaseError(ValueError):
    """The release is unusable, so its recommendations must be suppressed."""


def _unique_json(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _decode_json(value):
    return json.loads(value, object_pairs_hook=_unique_json)


def _require(condition, message):
    if not condition:
        raise CatalogReleaseError(message)


def _text(value):
    return isinstance(value, str) and bool(value.strip()) and "\x00" not in value


def _integer(value):
    if value is None or value == "":
        return None
    if isinstance(value, str) and re.fullmatch(r"[0-9]+", value):
        return int(value)
    _require(type(value) is int and value >= 0, "expected a nonnegative integer")
    return value


def _year(value):
    year = _integer(value)
    _require(year is None or 1000 <= year <= 9999, "expected a four-digit year")
    return year


def _source(value):
    _require(_text(value), "missing source URL")
    url = urlsplit(value)
    _require(url.scheme in ("https", "http") and bool(url.hostname), "invalid source URL")
    return value


def _model(row):
    model = {field: row[field] for field in _COLUMNS["car_models"].split(",")}
    start, end = _year(model["year_from"]), _year(model["year_to"])
    _require(start is not None and end is not None and start <= end, "invalid car model range")
    brand, chassis = model["brand"], model["chassis"]
    _require(
        brand in ("BMW", "MINI") and re.fullmatch(r"[A-Z0-9]+", chassis)
        and model["car_key"] == f"{brand}:{chassis}" and _text(model["name"]),
        "invalid car model",
    )
    return dict(model, year_from=start, year_to=end)


def _feature(row):
    result = {field: row[field] for field in _COLUMNS["features"].split(",")}
    _require(re.fullmatch(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*", result["feature_key"]),
             "invalid feature key")
    _require(result["category_key"] in _CATEGORIES, "invalid feature category")
    _require(_text(result["name"]) and _text(result["description"]), "missing feature text")
    _require(result["implementation_type"] in ("coding", "activation", "retrofit"),
             "invalid implementation type")
    _require(result["complexity"] in ("low", "medium", "high"), "invalid feature complexity")
    low, high = _integer(result["price_min"]), _integer(result["price_max"])
    _require(low is None or high is None or low <= high, "reversed price bounds")
    return dict(result, price_min=low, price_max=high, source_url=_source(result["source_url"]))


def _rule(row):
    result = {field: row[field] for field in _COLUMNS["compatibility"].split(",")
              if field != "requirements_json"}
    _require(all(_text(result[field]) for field in ("rule_key", "feature_key", "car_key")),
             "missing rule key or reference")
    _require(result["outcome"] in ("compatible", "retrofit_required", "incompatible"),
             "invalid rule outcome")
    _require(result["verification_status"] in ("verified", "unverified", "conflict"),
             "invalid rule verification status")
    start, end = _year(result["year_from"]), _year(result["year_to"])
    _require(start is None or end is None or start <= end, "reversed rule years")
    conditions = row.get("requirements")
    if conditions is None:
        conditions = _decode_json(row["requirements_json"])
    _require(isinstance(conditions, dict) and conditions.keys() == set(_REQUIREMENTS),
             "invalid requirements groups")
    normalized = {}
    for group in _REQUIREMENTS:
        values = conditions[group]
        _require(isinstance(values, list) and all(_text(v) for v in values),
                 f"invalid requirements group {group}")
        # Groups use set semantics. Their order does not affect the rule's outcome.
        normalized[group] = sorted(set(values))

    note = row.get("retrofit_note")
    return dict(result, year_from=start, year_to=end, requirements=normalized,
                source_url=_source(result["source_url"]),
                retrofit_note=note if _text(note) else None)


def _read_csv(directory, table, entry):
    name = f"{table}.csv"
    payload = (directory / name).read_bytes()
    _require(hashlib.sha256(payload).hexdigest() == entry["sha256"], f"{name}: SHA-256 mismatch")
    columns = _COLUMNS[table].split(",")
    reader = csv.DictReader(io.StringIO(payload.decode("utf-8"), newline=""), strict=True)
    _require(reader.fieldnames == columns, f"{name}: invalid header")
    rows = {}
    for row in reader:
        _require(None not in row and None not in row.values(), f"{name}: invalid column count")
        _require(all("\x00" not in value for value in row.values()), f"{name}: invalid character")
        key = row[columns[0]]
        _require(_text(key) and key not in rows, f"{name}: invalid or duplicate key")
        rows[key] = row
    _require(type(entry["rows"]) is int and len(rows) == entry["rows"], f"{name}: row count mismatch")
    return rows


def _notes(directory, version):
    """Ignore missing or unbound notes; the four CSV files define compatibility."""
    try:
        notes = _decode_json((directory / "source_notes.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if isinstance(notes, dict) and notes.get("catalog_version") == version:
        rules = notes.get("rules")
        if isinstance(rules, dict):
            return rules
    return {}


@dataclass
class CatalogRelease:
    """Typed catalogue from one manifest. Callers treat the mappings as read-only."""

    version: str
    models_by_key: dict
    categories_by_key: dict
    features_by_key: dict
    rules_by_key: dict
    _rules_by_feature: dict = field(init=False, repr=False)

    def __post_init__(self):
        self._rules_by_feature = {}
        for rule_key, rule in self.rules_by_key.items():
            feature_rules = self._rules_by_feature.setdefault(rule["feature_key"], {})
            feature_rules[rule_key] = rule

    def matches_feature(self, feature, rules):
        """Compare a projected ORM DTO and the full set of rules across all bodies.

        The DTO uses the CSV keys for references and integer or nullable prices.
        Rules may contain a parsed requirements dict and an optional retrofit note.
        A malformed, missing, duplicate or extra rule disqualifies the feature.
        """
        try:
            if "active" in feature and feature["active"] is not True:
                return False
            normalized_feature = _feature(feature)
            key = normalized_feature["feature_key"]
            if self.features_by_key.get(key) != normalized_feature:
                return False
            normalized_rules = {}
            for row in rules:
                rule = _rule(row)
                rule_key = rule["rule_key"]
                if rule["feature_key"] != key or rule_key in normalized_rules:
                    return False
                normalized_rules[rule_key] = rule
        except (ValueError, KeyError, TypeError, RecursionError):
            return False
        return normalized_rules == self._rules_by_feature.get(key, {})


def load_catalog_release(directory):
    """Read and validate the four datasets from one A05 manifest or fail closed."""
    directory = Path(directory)
    try:
        manifest = _decode_json((directory / "data_manifest.json").read_text(encoding="utf-8"))
        version = manifest["catalog_version"]
        _require(manifest["schema_version"] == "1" and _text(version), "invalid manifest version")
        gaps = manifest["gaps"]
        _require(isinstance(gaps, list) and all(_text(gap) for gap in gaps), "invalid catalogue gaps")
        files = manifest["files"]
        raw = {table: _read_csv(directory, table, files[f"{table}.csv"]) for table in _COLUMNS}
        models = {key: _model(row) for key, row in raw["car_models"].items()}
        categories = raw["categories"]
        _require(categories.keys() == _CATEGORIES and all(_text(r["name"]) for r in categories.values()),
                 "invalid catalogue categories")
        features = {key: _feature(row) for key, row in raw["features"].items()}
        rules = {key: _rule(row) for key, row in raw["compatibility"].items()}
        notes = _notes(directory, version)
        for key, rule in rules.items():
            _require(rule["feature_key"] in features and rule["car_key"] in models, "orphaned rule")
            model = models[rule["car_key"]]
            start = rule["year_from"] or model["year_from"]
            end = rule["year_to"] or model["year_to"]
            _require(max(start, model["year_from"]) <= min(end, model["year_to"]),
                     "rule range does not overlap its car model")
            note = notes.get(key)
            if (rule["outcome"] == "retrofit_required" and isinstance(note, dict)
                    and note.get("source_url") == rule["source_url"]
                    and note.get("verification_status") == rule["verification_status"]
                    and _text(note.get("retrofit_note"))):
                rule["retrofit_note"] = note["retrofit_note"]
        return CatalogRelease(version, models, categories, features, rules)
    except CatalogReleaseError:
        raise
    except (OSError, ValueError, TypeError, KeyError, csv.Error, RecursionError) as error:
        raise CatalogReleaseError(f"Cannot load A05 catalogue from {directory}: {error}") from error
