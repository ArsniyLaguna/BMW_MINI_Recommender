"""Оценка технической совместимости по типизированным строкам каталога."""

from copy import deepcopy


def prepare_rules(car: dict, rules: list[dict], models_by_key: dict) -> list[dict] | None:
    """Отобрать правила кузова и уточнить их границы по проверенному выпуску."""
    car_key = car.get("car_key")
    year = car.get("year")
    model = models_by_key.get(car_key)
    if model is None or year is None:
        return None

    model_start = model["year_from"]
    model_end = model["year_to"]
    if not model_start <= year <= model_end:
        return None

    prepared = []
    for rule in rules:
        if rule["car_key"] != car_key:
            continue
        start = rule.get("year_from")
        end = rule.get("year_to")
        start = model_start if start is None else max(start, model_start)
        end = model_end if end is None else min(end, model_end)
        if start <= year <= end:
            prepared.append(dict(deepcopy(rule), year_from=start, year_to=end))
    return prepared


def _condition_checks(car: dict, requirements: dict):
    """Вернуть значения условий вместе с ключами, пригодными для формы."""
    for group, car_field in (("head_units_any", "head_unit"), ("regions_any", "region")):
        allowed = requirements[group]
        if allowed:
            value = car.get(car_field)
            yield group, allowed, None if value is None else value in allowed

    equipment = car.get("equipment") or {}
    for key in requirements["equipment_all"]:
        yield "equipment_all", [key], equipment.get(key)

    required_codes = requirements["sa_codes_all"]
    if required_codes:
        codes = car.get("sa_codes")
        yield "sa_codes_all", required_codes, None if codes is None else set(required_codes).issubset(codes)


def _matches_conditions(car: dict, requirements: dict) -> bool | None:
    """Вернуть None, если часть условий нельзя подтвердить или опровергнуть."""
    checks = [value for _, _, value in _condition_checks(car, requirements)]

    if False in checks:
        return False
    if None in checks:
        return None
    return True


def unconfirmed_conditions(car: dict, rules: list[dict]) -> list[dict]:
    """Показать недостающие данные по альтернативным подтверждённым правилам."""
    result = []
    for rule in rules:
        if rule["verification_status"] != "verified":
            continue
        checks = list(_condition_checks(car, rule["requirements"]))
        if any(value is False for _, _, value in checks):
            continue
        missing = {}
        for group, values, value in checks:
            if value is None:
                missing.setdefault(group, []).extend(values)
        if missing:
            result.append({"outcome": rule["outcome"], "missing": missing})
    return result


def _result(status: str, reason: str, conditions: str, conflict: bool = False) -> dict:
    return {"status": status, "reason": reason, "conditions": conditions, "conflict": conflict}


def _retrofit_conditions(rules: list[dict]) -> str:
    notes = {(rule.get("retrofit_note") or "").strip() for rule in rules}
    if len(notes) == 1 and "" not in notes:
        return notes.pop()
    return "Состав дооснащения нужно уточнить"


def evaluate_compatibility(car: dict, feature_key: str, rules: list[dict]) -> dict:
    """Оценить функцию по правилам, подготовленным через prepare_rules."""
    year = car.get("year")
    if year is None:
        return _result("unknown", "Год автомобиля неизвестен", "Уточните год автомобиля")

    applicable = []
    possible_prohibition = False
    declared_conflict = False
    for rule in rules:
        if rule["car_key"] != car.get("car_key") or rule["feature_key"] != feature_key:
            continue
        if not rule["year_from"] <= year <= rule["year_to"]:
            continue
        match = _matches_conditions(car, rule["requirements"])
        verification = rule["verification_status"]
        if verification == "conflict" and match is True:
            declared_conflict = True
        if verification != "verified":
            continue
        if match is True:
            applicable.append(rule)
        elif match is None and rule["outcome"] == "incompatible":
            possible_prohibition = True

    outcomes = {rule["outcome"] for rule in applicable}
    conflict = declared_conflict or len(outcomes) > 1

    if "incompatible" in outcomes:
        return _result("incompatible", "Действует подтверждённый запрет",
                       "Функция исключена для этой конфигурации", conflict)
    if conflict:
        return _result("unknown", "Источники или правила противоречат друг другу",
                       "Уточните конфигурацию и применимые правила", True)
    if possible_prohibition:
        return _result("unknown", "Недостаточно данных, чтобы исключить запрет",
                       "Уточните комплектацию автомобиля")
    if outcomes == {"compatible"}:
        return _result("compatible", "Условия подтверждённого правила выполнены",
                       "Совместимость подтверждена для указанной конфигурации")
    if outcomes == {"retrofit_required"}:
        return _result("retrofit_required", "Исходные условия дооснащения выполнены",
                       _retrofit_conditions(applicable))
    return _result("unknown", "Подтверждённое применимое правило отсутствует",
                   "Уточните комплектацию и покрытие каталога")
