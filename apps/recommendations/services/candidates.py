"""Технический и пользовательский отбор кандидатов A19."""

from collections import defaultdict
from collections.abc import Iterable, Set
from dataclasses import dataclass, field

from apps.catalog.compatibility import evaluate_compatibility, prepare_rules


ML_FIELDS = (
    "feature_key", "category_key", "implementation_type", "complexity",
    "price_min", "price_max",
)


@dataclass
class CandidateSelection:
    """Карточки с техническим статусом и пояснениями для интерфейса."""

    eligible: list[dict] = field(default_factory=list)
    unknown: list[dict] = field(default_factory=list)
    outside_catalog: bool = False
    budget_excluded: int = 0
    conflict_keys: list[str] = field(default_factory=list)

    def ml_candidates(self) -> list[dict]:
        """Передать ML только согласованные поля допущенных кандидатов."""
        return [{key: row[key] for key in ML_FIELDS} for row in self.eligible]


def select_candidates(
    car: dict,
    features: Iterable[dict],
    rules: list[dict],
    models_by_key: dict,
    *,
    installed_feature_keys: Set[str] = frozenset(),
    retrofit_allowed: bool = False,
    budget_only: bool = False,
    budget_rub: int | None = None,
) -> CandidateSelection:
    """Отобрать функции в пределах проверенного выпуска.

    Вызывающий код проверяет владельца машины и сверяет поля функций, правила
    и выпуск с A05. Передаёт уникальные карточки функций с полями ML_FIELDS,
    признаком active, ценами int или None и любыми полями интерфейса.
    car, rules и models_by_key имеют типизированный формат A07.
    installed_feature_keys содержит ключи из истории выбранной машины.

    У результата outside_catalog нет карточек и ML-кандидатов. Поле unknown
    предназначено для отдельного блока сайта и не ограничивается бюджетом.
    При строгом фильтре без бюджета вызывающий код показывает ValueError
    как ошибку формы.
    """
    if budget_only and (budget_rub is None or budget_rub < 0):
        raise ValueError("Укажите бюджет для строгого фильтра.")

    prepared = prepare_rules(car, rules, models_by_key)
    if prepared is None:
        return CandidateSelection(outside_catalog=True)

    rules_by_feature = defaultdict(list)
    for rule in prepared:
        rules_by_feature[rule["feature_key"]].append(rule)

    result = CandidateSelection()
    equipment = car.get("equipment") or {}
    for feature in features:
        key = feature["feature_key"]
        if not feature["active"] or key in installed_feature_keys:
            continue
        if equipment.get(f"installed:{key}") is True:
            continue

        details = evaluate_compatibility(car, key, rules_by_feature[key])
        status = details["status"]
        if details["conflict"]:
            result.conflict_keys.append(key)
        if status == "incompatible":
            continue
        if not retrofit_allowed and (
            status == "retrofit_required" or feature["implementation_type"] == "retrofit"
        ):
            continue

        card = {
            **feature,
            "compatibility_status": status,
            "compatibility_reason": details["reason"],
            "conditions": details["conditions"],
        }
        if status == "unknown":
            result.unknown.append(card)
            continue

        if budget_only and (
            feature["price_min"] is None or feature["price_max"] is None
            or feature["price_max"] > budget_rub
        ):
            result.budget_excluded += 1
            continue
        result.eligible.append(card)

    return result
