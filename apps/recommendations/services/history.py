"""Подготовить историю машины для чистого ранжирования A19."""

from typing import NamedTuple


EVENT_SCORES = {"view": 1, "dislike": 0, "like": 3, "favorite": 4, "installed": 5}


class CarHistory(NamedTuple):
    scores: dict[str, int]
    installed_feature_keys: frozenset[str]


def build_car_history(events, *, car_id, cutoff) -> CarHistory:
    """Свернуть историю выбранной машины на заданный момент.

    Строки содержат car_id, feature_key, event_type, created_at и pk.
    created_at и cutoff должны использовать одинаковый тип и часовой пояс.
    Допуск функции к действующему выпуску проверяет сервис расчёта.
    """
    latest = {}
    installed = set()
    for event in events:
        if event["car_id"] != car_id or event["created_at"] > cutoff:
            continue
        key = event["feature_key"]
        event_type = event["event_type"]
        score = EVENT_SCORES[event_type]
        if event_type == "installed":
            installed.add(key)
        priority = (event_type != "view", event["created_at"], event["pk"])
        if key not in latest or priority > latest[key][0]:
            latest[key] = (priority, score)
    return CarHistory({key: score for key, (_, score) in latest.items()}, frozenset(installed))
