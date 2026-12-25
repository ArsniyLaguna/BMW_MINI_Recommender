import numpy as np
import pandas as pd

from .content_based import CATEGORY_ORDER

COLUMNS = ("brand chassis year head_unit category_key feature_key implementation_type "
           "complexity price_mid budget_rub interest_level retrofit_allowed "
           "content_score price_to_budget").split()
CATEGORICAL = [c for c in COLUMNS if c not in (
    "year", "price_mid", "budget_rub", "interest_level", "retrofit_allowed",
    "content_score", "price_to_budget")]
SCHEMA = dict(columns=COLUMNS, categorical=CATEGORICAL, categories=list(CATEGORY_ORDER))
RATINGS = {"view": 0.2, "like": 0.6, "favorite": 0.8, "installed": 1.0, "dislike": 0.0}


def build_features(frame):
    """Same vectorized transformation for online candidates and labelled pairs."""
    x = frame.copy()
    x[["brand", "chassis"]] = x.car_key.str.split(":", n=1, expand=True)
    for col in CATEGORICAL:
        x[col] = x[col].fillna("UNKNOWN").astype(str)
    for col in ["price_min", "price_max", "budget_rub"]:
        x[col] = pd.to_numeric(x[col], errors="raise").astype(float)
    x["price_mid"] = (x.price_min + x.price_max) / 2
    x["price_to_budget"] = x.price_mid / x.budget_rub.where(x.budget_rub > 0)
    x["content_score"] = x.interest_level / x.norm.where(x.norm > 0)
    x["retrofit_allowed"] = x.retrofit_allowed.astype(int)
    return x[COLUMNS]


def online(car, preferences, candidates):
    norm = np.linalg.norm(list(preferences.values()))
    return build_features(pd.DataFrame([
        dict(f, car_key=car["car_key"], year=car["year"], head_unit=car.get("head_unit"),
             budget_rub=car.get("budget_rub"), retrofit_allowed=car.get("retrofit_allowed", True),
             price_min=f.get("price_min"), price_max=f.get("price_max"),
             interest_level=preferences[f["category_key"]], norm=norm)
        for f in candidates]))


def load_data(raw, data):
    events = pd.read_csv(data / "interactions.csv")
    if not events.event_type.isin(RATINGS).all() or events.event_key.duplicated().any():
        raise ValueError("Invalid events")
    keys = ["user_key", "feature_key"]
    # Generator emits view and optional response together in chronological order.
    pairs = events.drop_duplicates(keys, keep="last").copy()
    if len(pairs) != (events.event_type == "view").sum():
        raise ValueError("Expected one exposure per pair")
    pairs["rating"] = pairs.event_type.map(RATINGS)
    pairs["target"] = pairs.event_type.map({"like": 1, "installed": 1, "favorite": 1, "dislike": 0})
    cars = pd.read_csv(data / "user_cars.csv")
    users = pd.read_csv(data / "users.csv")
    pref = pd.read_csv(data / "preferences.csv")
    pref["norm"] = np.sqrt(pref.interest_level.pow(2).groupby(pref.user_key).transform("sum"))
    features = pd.read_csv(raw / "features.csv")
    for table, by in [(cars, ["user_key", "user_car_key"]), (users, ["user_key"]),
                      (features, ["feature_key"]), (pref, ["user_key", "category_key"])]:
        pairs = pairs.merge(table.drop(columns="source", errors="ignore"), on=by,
                            how="left", validate="many_to_one")
    if pairs[["interest_level", "year", "category_key"]].isna().any().any():
        raise ValueError("Broken reference")
    return pairs


WINDOWS = dict(train_before="2025-01-13", validation_before="2025-01-17",
               warm_before="2025-02-01", cold_from="2025-03-01")


def split(frame, windows=WINDOWS):
    t = frame.timestamp
    a, b, c, d = (windows[key] for key in WINDOWS)
    if not a < b < c <= d:
        raise ValueError("Invalid time windows")
    train = frame[t < a]
    val = frame[(t >= a) & (t < b)]
    cold = frame[t >= d]
    warm = frame[(t >= b) & (t < c) &
                 frame.user_key.isin(train.user_key)]
    if (set(train.user_key) & set(cold.user_key) or set(val.user_key) &
            set(cold.user_key)):
        raise ValueError("User overlap")
    return train, val, cold, warm
