"""Граница между подготовленным пулом A19 и чистым ранжированием."""

from collections.abc import Callable, Mapping
from typing import NamedTuple

from .fallback import rank_fallback


COMPONENT_SCORES = ("content_score", "knn_score", "catboost_score")
Ranker = Callable[[dict, dict, int], list[dict]]


class RankingContractError(ValueError):
    """Некорректный результат ранжирования. Выдачу сохранять нельзя."""


class RankingResult(NamedTuple):
    rows: list[dict]
    fallback: bool


def _valid_score(value: object) -> bool:
    # Сравнение границ исключает NaN и оба бесконечных значения.
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 1


def rank_recommendations(
    request: dict,
    feature_ids: Mapping[str, int],
    limit: int = 10,
    *,
    ranker: Ranker | None = None,
    artifacts: dict | None = None,
) -> RankingResult:
    """Ранжировать только переданные допустимые кандидаты и вернуть локальные PK.

    Владение, актуальность каталога и технический допуск проверяет вызывающий код.
    Отсутствие модели допускает резервный расчёт. Ошибка ranker или нарушение
    формата ответа прерывает вызов до сохранения любой строки.
    """
    use_local_fallback = ranker is None or artifacts is None
    fallback = use_local_fallback or any(
        artifacts.get(component) is None for component in ("knn", "catboost")
    )
    limit = min(limit, 10)
    if limit <= 0 or not request["candidates"]:
        return RankingResult([], fallback)

    candidates = {}
    candidate_ids = {}
    used_ids = set()
    for candidate in request["candidates"]:
        key = candidate["feature_key"]
        if key in candidates:
            continue
        pk = feature_ids.get(key)
        if type(pk) is not int or pk <= 0 or pk in used_ids:
            raise RankingContractError(f"Некорректный или повторный PK кандидата {key!r}")
        candidates[key] = candidate
        candidate_ids[key] = pk
        used_ids.add(pk)

    clean_request = dict(request, candidates=list(candidates.values()))
    if use_local_fallback:
        rows = rank_fallback(clean_request, limit)
    else:
        rows = ranker(clean_request, artifacts, limit)

    if not isinstance(rows, list) or len(rows) > limit:
        raise RankingContractError("Ожидается список рекомендаций в пределах лимита")

    expected_version = None if use_local_fallback else artifacts.get("model_version")
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise RankingContractError("Строка рекомендации должна быть словарём")
        key = row.get("feature_key")
        if not isinstance(key, str) or key not in candidate_ids or key in seen:
            raise RankingContractError("Ранжирование вернуло лишний или повторный ключ")
        if "feature_id" in row:
            raise RankingContractError("Ранжирование должно возвращать feature_key без локального PK")
        seen.add(key)
        if not _valid_score(row.get("score")):
            raise RankingContractError(f"Некорректный score для {key!r}")
        for field in COMPONENT_SCORES:
            if field not in row or (row[field] is not None and not _valid_score(row[field])):
                raise RankingContractError(f"Некорректный {field} для {key!r}")
        if not use_local_fallback:
            for component in ("knn", "catboost"):
                if artifacts.get(component) is None and row[f"{component}_score"] is not None:
                    raise RankingContractError(f"Оценка {component} без артефакта для {key!r}")
        for field in ("reason", "model_version"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise RankingContractError(f"Отсутствует {field} для {key!r}")
        if expected_version is not None and row["model_version"] != expected_version:
            raise RankingContractError(f"Не совпадает версия модели для {key!r}")
        if row["model_version"] == "fallback" or row["reason"].startswith("Резервный режим"):
            fallback = True

    sorted_rows = sorted(rows, key=lambda row: (-row["score"], row["feature_key"]))
    output = []
    for row in sorted_rows:
        item = row.copy()
        item["feature_id"] = candidate_ids[item.pop("feature_key")]
        if fallback and not item["reason"].startswith("Резервный режим"):
            item["reason"] = "Резервный режим. " + item["reason"]
        output.append(item)
    return RankingResult(output, fallback)
