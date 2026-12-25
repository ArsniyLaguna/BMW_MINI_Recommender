"""Преобразование объектов каталога и гаража для чистой проверки A07."""

from apps.catalog.compatibility import evaluate_compatibility, prepare_rules


def car_to_dto(car) -> dict:
    return {
        "car_key": car.car_model.key,
        "year": car.year,
        "region": car.region,
        "head_unit": car.head_unit,
        "equipment": car.equipment,
        "sa_codes": car.sa_codes,
    }


def rule_to_dto(rule) -> dict:
    return {
        "rule_key": rule.key,
        "car_key": rule.car_model.key,
        "feature_key": rule.feature.key,
        "year_from": rule.year_from,
        "year_to": rule.year_to,
        "requirements": rule.requirements,
        "outcome": rule.outcome,
        "source_url": rule.source_url,
        "verification_status": rule.verification_status,
        "retrofit_note": rule.retrofit_note,
    }


def evaluate_projected_compatibility(car, feature, *, release_rules, models_by_key) -> dict:
    """Оценить проекцию машины по уже проверенным правилам выпуска A05."""
    dto = car_to_dto(car)
    rules = prepare_rules(dto, release_rules, models_by_key)
    if rules is None:
        return {
            "status": "unknown",
            "reason": "Автомобиль вне охвата каталога",
            "conditions": "Уточните кузов и год автомобиля",
            "conflict": False,
        }
    return evaluate_compatibility(dto, feature.key, rules)
