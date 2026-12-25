"""Резервная сортировка A19 для уже отфильтрованных кандидатов."""

from math import hypot


def rank_fallback(request: dict, limit: int = 10) -> list[dict]:
    """Использовать оценки анкеты, когда ML-артефакты недоступны."""
    if limit <= 0:
        return []
    preferences = request["preferences"]
    norm = hypot(*preferences.values())
    if not norm:
        return []

    results = {}
    for candidate in request["candidates"]:
        key = candidate["feature_key"]
        interest = preferences[candidate["category_key"]]
        score = interest / norm
        results[key] = {
            "feature_key": key,
            "score": score,
            "content_score": score,
            "knn_score": None,
            "catboost_score": None,
            "model_version": "fallback",
            "reason": "Резервный режим. Оценка по интересу к категории из анкеты.",
        }

    return sorted(results.values(), key=lambda row: (-row["score"], row["feature_key"]))[:limit]
