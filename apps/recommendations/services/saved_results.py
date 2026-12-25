"""Контекст сохранённой выдачи A19 с актуальным допуском."""

from .candidates import select_candidates
from .recommendation_flow import current_release_features


def saved_recommendations_context(
    *, user_id, owner_id, car, features, rules, release, saved_rows,
    retrofit_allowed=False, installed_feature_keys=frozenset(),
    favorite_feature_ids=frozenset(),
):
    """Сохранённые строки передаются в исходном порядке выдачи для этой машины."""
    if type(user_id) is not int or user_id <= 0 or user_id != owner_id:
        raise PermissionError("Автомобиль недоступен.")

    selection = select_candidates(
        car, current_release_features(features, rules, release),
        list(release.rules_by_key.values()), release.models_by_key,
        retrofit_allowed=retrofit_allowed, installed_feature_keys=installed_feature_keys,
    )

    def card(feature):
        feature_id = feature["feature_id"]
        return {
            "feature_id": feature_id,
            "name": feature["name"],
            "category": release.categories_by_key[feature["category_key"]]["name"],
            "description": feature["description"],
            "price_min": feature["price_min"],
            "price_max": feature["price_max"],
            "implementation_type": feature["implementation_type"],
            "compatibility_status": feature["compatibility_status"],
            "conditions": feature["conditions"],
            "is_favorite": feature_id in favorite_feature_ids,
        }

    eligible = {f["feature_id"]: f for f in selection.eligible}
    recommendations = []
    fallback = False
    for row in saved_rows:
        feature = eligible.pop(row["feature_id"], None)
        if feature is None:
            continue
        score, reason = row["score"], row["reason"]
        fallback |= row["model_version"] == "fallback" or reason.startswith("Резервный режим")
        recommendations.append(dict(card(feature), score=score, score_100=round(score * 100), reason=reason))

    if selection.outside_catalog:
        message = "Автомобиль вне охвата каталога."
    elif not recommendations:
        message = "Проверьте анкету и данные автомобиля и запустите расчёт."
    elif fallback:
        message = "Последний расчёт выполнен в резервном режиме."
    else:
        message = "Последний расчёт."
    return {
        "car": car,
        "recommendations": recommendations,
        "unknown": [card(feature) for feature in selection.unknown],
        "fallback": fallback,
        "message": message,
    }
