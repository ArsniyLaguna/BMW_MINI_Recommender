"""Public recommendation service for the anonymous BMW/MINI workflow."""

import sqlite3

from apps.catalog.compatibility import unconfirmed_conditions
from apps.vehicles.services.catalog_vin import match_decoded_vehicle
from apps.vehicles.services.vin import decode_vin

from .candidates import select_candidates
from .catalog_release import CatalogReleaseError, _CATEGORIES
from .ranking import _valid_score
from .sqlite_catalog import open_catalog


ALGORITHMS = ("baseline", "content", "knn", "catboost")
_CAR_FIELDS = ("region", "head_unit", "equipment", "sa_codes")


def _configuration(data):
    car = {key: data.get(key) for key in _CAR_FIELDS}
    for key in ("region", "head_unit"):
        if car[key] is not None and not isinstance(car[key], str):
            raise ValueError(f"Недопустимое значение {key}.")
    equipment = car["equipment"]
    if equipment is not None and (
        not isinstance(equipment, dict)
        or any(not isinstance(key, str) or (value is not None and type(value) is not bool)
               for key, value in equipment.items())
    ):
        raise ValueError("Укажите подтверждённое и отсутствующее оборудование.")
    codes = car["sa_codes"]
    if codes is not None and (
        not isinstance(codes, (list, tuple)) or any(not isinstance(code, str) for code in codes)
    ):
        raise ValueError("Укажите список SA-кодов.")
    return car


def _card(feature, score, reason):
    fields = ("feature_key", "name", "description", "category",
              "compatibility_status", "price_min", "price_max")
    return {key: feature[key] for key in fields} | {"score": score, "reason": reason}


def _ranked_cards(rows, eligible, algorithm, limit):
    if not isinstance(rows, list) or len(rows) > limit:
        raise ValueError("Некорректный список результатов.")
    seen = set()
    cards = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Некорректный результат ранжирования.")
        key, score, reason = row.get("feature_key"), row.get("score"), row.get("reason")
        if (row.get("fallback") or row.get("algorithm", algorithm) != algorithm
                or row.get("model_version") == "fallback"
                or (isinstance(reason, str) and reason.startswith("Резервный режим"))):
            raise FileNotFoundError("Выбранный алгоритм недоступен.")
        if (not isinstance(key, str) or key not in eligible or key in seen
                or not _valid_score(score) or not isinstance(reason, str) or not reason.strip()):
            raise ValueError("Некорректная рекомендация.")
        seen.add(key)
        cards.append(_card(eligible[key], float(score), reason))
    return cards


def get_recommendations(car, preferences, algorithm, history=None, limit=10):
    """Return ranked cards and a separate list of unconfirmed functions."""
    result = {
        "status": "ok", "message": "", "car": {},
        "algorithm": algorithm if isinstance(algorithm, str) else "",
        "recommendations": [], "unknown": [],
    }

    if algorithm not in ALGORITHMS:
        return dict(result, status="invalid_algorithm", message="Выберите алгоритм из списка.")
    if type(limit) is not int or limit < 1:
        return dict(result, status="invalid_input", message="Лимит должен быть положительным целым.")
    if (not isinstance(car, dict) or not isinstance(preferences, dict)
            or not preferences.keys() <= _CATEGORIES
            or any(not _valid_score(value) for value in preferences.values())
            or (history is not None and not isinstance(history, dict))):
        return dict(result, status="invalid_input", message="Проверьте автомобиль, анкету и историю.")
    try:
        config = _configuration(car)
    except ValueError as error:
        return dict(result, status="invalid_input", message=str(error))

    car_key, year = car.get("car_key"), car.get("year")
    decoded = None
    if car_key is None and "vin" in car:
        decoded = decode_vin(car["vin"], car.get("model_year", year), include_body=True)
        if decoded["status"] != "ok":
            return dict(result, status=f'vin_{decoded["status"]}', message=decoded["message"], car=decoded)
    elif not isinstance(car_key, str) or type(year) is not int:
        return dict(result, status="invalid_input", message="Укажите VIN либо кузов и модельный год.")

    try:
        with open_catalog() as catalog:
            models = catalog.models()
            if not models:
                raise CatalogReleaseError("Каталог SQLite пуст.")
            if decoded is not None:
                match = match_decoded_vehicle(decoded, models)
                if match["status"] != "ok":
                    return dict(result, status="vin_partial", message=match["message"], car=match)
                car_key, year = match["car_key"], match["model_year"]
            model = models.get(car_key)
            if model is None or not model["year_from"] <= year <= model["year_to"]:
                return dict(result, status="outside_catalog",
                            message="В каталоге нет указанного кузова и года.")
            features, rules = catalog.for_body(car_key, year)
    except (sqlite3.Error, CatalogReleaseError, ValueError, TypeError, KeyError):
        return dict(result, status="catalog_unavailable", message="Проверьте импорт каталога SQLite.")

    vehicle = dict(model, year=year, **config)
    if decoded is not None:
        vehicle.update({key: decoded[key] for key in ("model", "engine_model", "fuel_type", "displacement_l")})
    result["car"] = vehicle
    selection = select_candidates(vehicle, features, rules, models, retrofit_allowed=True)
    rules_by_feature = {}
    for rule in rules:
        rules_by_feature.setdefault(rule["feature_key"], []).append(rule)
    for feature in selection.unknown:
        card = _card(feature, None, feature["compatibility_reason"])
        card["conditions"] = feature["conditions"]
        card["requirements"] = unconfirmed_conditions(vehicle, rules_by_feature[feature["feature_key"]])
        result["unknown"].append(card)

    candidates = selection.ml_candidates()
    if not candidates:
        result["message"] = "Для указанной комплектации нет подтверждённых кандидатов."
        return result

    try:
        from ml.inference import recommend

        rows = recommend(vehicle, preferences, candidates, algorithm, history=history, limit=limit)
        eligible = {feature["feature_key"]: feature for feature in selection.eligible}
        result["recommendations"] = _ranked_cards(rows, eligible, algorithm, limit)
    except (ImportError, OSError):
        return dict(result, status="algorithm_unavailable",
                    message=f"Алгоритм {algorithm} или его модель сейчас недоступны.")
    except (ValueError, KeyError, TypeError, RuntimeError):
        return dict(result, status="ranking_error", message=f"Ошибка расчёта алгоритма {algorithm}.")

    if not result["recommendations"]:
        result["message"] = f"У алгоритма {algorithm} недостаточно данных для ранжирования."
    return result
