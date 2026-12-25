"""Расчёт A19 на типизированных данных владельца, каталога и истории."""

from collections import defaultdict
from typing import NamedTuple

from .candidates import CandidateSelection, select_candidates
from .history import build_car_history
from .ranking import RankingResult, rank_recommendations


class RecommendationCalculation(NamedTuple):
    selection: CandidateSelection
    ranking: RankingResult


def current_release_features(features, rules, release):
    rules_by_feature = defaultdict(list)
    for rule in rules:
        rules_by_feature[rule["feature_key"]].append(rule)
    return [
        feature for feature in features
        if release.matches_feature(feature, rules_by_feature[feature["feature_key"]])
    ]


def calculate_recommendations(
    *,
    user_id,
    owner_id,
    car,
    features,
    rules,
    release,
    preferences,
    runtime,
    budget_rub=None,
    retrofit_allowed=False,
    budget_only=False,
    installed_feature_keys=frozenset(),
    history=None,
    events=None,
    cutoff=None,
    limit=10,
):
    """Вернуть расчёт перед сохранением. ORM задаёт owner_id и DTO, включая feature_id."""
    if type(user_id) is not int or user_id <= 0 or user_id != owner_id:
        raise PermissionError("Автомобиль недоступен.")
    if preferences.keys() != release.categories_by_key.keys() or any(
        type(value) not in (int, float) or not 0 <= value <= 1
        for value in preferences.values()
    ):
        raise ValueError("Заполните все категории анкеты.")

    if events is not None:
        if cutoff is None or type(car.get("car_id")) is not int:
            raise ValueError("Для расчёта истории нужны ID машины и время расчёта.")
        car_history = build_car_history(events, car_id=car["car_id"], cutoff=cutoff)
        installed_feature_keys = installed_feature_keys | car_history.installed_feature_keys
        history = car_history.scores

    current_features = current_release_features(features, rules, release)
    selection = select_candidates(
        car, current_features, list(release.rules_by_key.values()), release.models_by_key,
        installed_feature_keys=installed_feature_keys, retrofit_allowed=retrofit_allowed,
        budget_only=budget_only, budget_rub=budget_rub,
    )
    candidates = selection.ml_candidates()
    if not candidates or limit <= 0:
        return RecommendationCalculation(selection, RankingResult([], False))

    keys = {feature["feature_key"] for feature in current_features}
    request = {
        "user_key": None,
        "car": {key: value for key, value in car.items() if key != "car_id"},
        "preferences": preferences,
        "budget_rub": budget_rub,
        "retrofit_allowed": retrofit_allowed,
        "history": {key: value for key, value in (history or {}).items() if key in keys},
        "candidates": candidates,
    }
    ids = {feature["feature_key"]: feature["feature_id"] for feature in selection.eligible}
    loaded = runtime.get()
    ranking = rank_recommendations(request, ids, limit, ranker=loaded.ranker, artifacts=loaded.artifacts)
    return RecommendationCalculation(selection, ranking)
