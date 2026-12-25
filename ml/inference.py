"""Anonymous ranking. Call only after filtering by the technical catalog."""
import math
import os
from functools import lru_cache

from .baseline import score_baseline
from .content_based import CATEGORY_ORDER, score_content
from .storage import ROOT, read

REASONS = {
    "baseline": "Оценка по доле положительных реакций в синтетической выборке.",
    "content": "Сходство ваших интересов с категорией функции.",
    "knn": "Оценка по реакциям похожих синтетических пользователей.",
    "catboost": "Прогноз интереса по автомобилю, анкете и характеристикам функции.",
}


@lru_cache(maxsize=8)
def load(path, algorithm):
    if algorithm == "baseline":
        return read(path / "baseline.json")
    if algorithm == "knn":
        from .collaborative import Neighbors
        return Neighbors.load(path)
    from catboost import CatBoostClassifier
    from .preprocessing import SCHEMA
    if read(path / "schema.json") != SCHEMA:
        raise ValueError("Incompatible model schema")
    model = CatBoostClassifier()
    model.load_model(str(path / "catboost.cbm"))
    if model.feature_names_ != SCHEMA["columns"]:
        raise ValueError("Unexpected feature order")
    return model


def recommend(car, preferences, candidates, algorithm, history=None, limit=10):
    if algorithm not in REASONS:
        raise ValueError("Unknown algorithm")
    if limit <= 0 or not candidates:
        return []
    version = os.getenv("ML_MODEL_VERSION", "v1")
    if not version.isalnum():
        raise ValueError("Invalid version")
    path = ROOT / "artifacts" / version
    unique = {f["feature_key"]: f for f in candidates}
    prefs = {k: preferences.get(k, 0) for k in CATEGORY_ORDER}
    for values in (prefs, history or {}):
        if any(not math.isfinite(v) or not 0 <= v <= 1 for v in values.values()):
            raise ValueError("Expected ratings in [0,1]")
    request = dict(preferences=prefs, candidates=list(unique.values()))
    if algorithm == "content":
        scores = score_content(request)
    elif algorithm == "baseline":
        scores = score_baseline(request, load(path, algorithm))
    elif algorithm == "knn":
        if not history or not any(history.values()):
            return []
        scores = load(path, algorithm).predict([history], [None])[0]
    else:
        from .preprocessing import online
        frame = online(car, prefs, request["candidates"])
        scores = dict(zip(unique, load(path, algorithm).predict_proba(frame)[:, 1]))
    ranked = [(k, float(scores[k])) for k in unique if scores.get(k) is not None]
    ranked.sort(key=lambda pair: (-pair[1], pair[0]))
    return [dict(feature_key=k, score=s, reason=REASONS[algorithm])
            for k, s in ranked[:limit]]
