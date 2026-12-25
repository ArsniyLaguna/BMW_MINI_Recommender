"""Generate one chronological exposure per selected user/function pair."""
import argparse
import csv
import json
import math
import random
import sys
from collections import Counter, defaultdict
from contextlib import ExitStack
from pathlib import Path
from statistics import mean

from .content_based import CATEGORY_ORDER
from .storage import ROOT, SYN, digest, read, save, verify


def rows(raw, name):
    with (raw / name).open(encoding="utf8", newline="") as stream:
        for row in csv.DictReader(stream):
            for field in ("year_from", "year_to", "price_min", "price_max"):
                if field in row:
                    row[field] = int(row[field]) if row[field] else None
            yield row


def generate(source, data, users, seed):
    raw = source / "ml/data/raw"
    manifest = read(raw / "data_manifest.json")
    verify(raw, manifest)
    sys.path.insert(0, str(source.resolve()))
    from apps.recommendations.services.candidates import select_candidates

    models = {m["car_key"]: m for m in rows(raw, "car_models.csv")}
    features = {f["feature_key"]: dict(f, active=True) for f in rows(raw, "features.csv")}
    rules = defaultdict(list)
    for r in rows(raw, "compatibility.csv"):
        r["requirements"] = json.loads(r.pop("requirements_json"))
        rules[r["car_key"]].append(r)
    rng = random.Random(seed)
    popularity = {k: rng.uniform(-0.9, 0.9) for k in features}
    # A small inventory of possible configurations per model year.
    fleet = defaultdict(list)
    for key, model in models.items():
        req = [r["requirements"] for r in rules[key]]
        heads = sorted({v for r in req for v in r["head_units_any"]}) or [None]
        codes = sorted({v for r in req for v in r["equipment_all"]})
        for year in range(model["year_from"], model["year_to"] + 1):
            for j in range(6):
                equipment = {k: rng.random() < 0.84 for k in codes}
                for prefix in ("ecu_ihka", "ecu_bdc", "ecu_fzd", "ecu_kombi", "ecu_dkombi"):
                    group = [k for k in codes if k.startswith(prefix)]
                    if group:
                        chosen = rng.choice(group)
                        equipment.update({k: k == chosen for k in group})
                for k, body in (("model_ix3", "BMW:G08"), ("model_i4", "BMW:G26")):
                    if k in equipment:
                        equipment[k] = key == body
                car = dict(car_key=key, year=year, head_unit=heads[j % len(heads)],
                           equipment=equipment, region=None, sa_codes=[])
                result = select_candidates(car, features.values(), rules[key], models,
                                           retrofit_allowed=True)
                fleet[key].append((car, result.eligible))

    data.mkdir(parents=True, exist_ok=True)
    headers = ("user_key,budget_rub,retrofit_allowed,source",
               "user_car_key,user_key,car_key,year,region,head_unit,equipment_json,sa_codes_json,source",
               "user_key,category_key,interest_level,source",
               "event_key,user_key,user_car_key,feature_key,event_type,timestamp,source")
    counts, available, events = [], [], Counter()
    keys = list(models)
    months = [1] * (users * 8 // 10) + [2] * (users // 10)
    months += [3] * (users - len(months))
    random.Random(seed).shuffle(months)
    with ExitStack() as stack:
        writers = []
        for name, header in zip(SYN, headers):
            stream = stack.enter_context((data / name).open("w", newline="", encoding="utf8"))
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(header.split(","))
            writers.append(writer.writerow)
        user, vehicle, preference, event = writers
        for i in range(users):
            uid, cid = f"syn_u{i:05}", f"syn_c{i:05}"
            car, pool = rng.choice(fleet[rng.choice(keys)])
            budget = rng.choice([5000, 10000, 20000, 40000, 80000])
            retrofit = rng.random() < 0.7
            user([uid, budget, int(retrofit), "synthetic"])
            vehicle([cid, uid, car["car_key"], car["year"], "", car["head_unit"],
                     json.dumps(car["equipment"]), "[]", "synthetic"])
            interests = {k: round(rng.betavariate(2, 2), 3) for k in CATEGORY_ORDER}
            for k, value in interests.items():
                preference([uid, k, value, "synthetic"])
            allowed = [f for f in pool if retrofit or (
                f["implementation_type"] != "retrofit" and f["compatibility_status"] == "compatible")]
            available.append(len(allowed))
            chosen = rng.sample(allowed, min(len(allowed), rng.randint(10, 20)))
            counts.append(len(chosen))
            bias = rng.gauss(0, 0.4)
            for j, f in enumerate(chosen):
                key = f["feature_key"]
                logit = 3.6 * (interests[f["category_key"]] - 0.5) + popularity[key] + bias
                logit -= {"low": 0, "medium": 0.2, "high": 0.5}[f["complexity"]]
                if f["price_min"] is not None:
                    logit -= min(2, f["price_min"] / budget)
                day = 1 + j * 28 // len(chosen)
                actions = ["view"]
                if rng.random() < 0.86:
                    positive = rng.random() < 1 / (1 + math.exp(-logit))
                    actions.append(rng.choices(["like", "favorite", "installed"], [6, 3, 1])[0]
                                   if positive else "dislike")
                for a, action in enumerate(actions):
                    events[action] += 1
                    event([f"syn_e{i:05}_{j:02}_{a}", uid, cid, key, action,
                           f"2025-{months[i]:02}-{day:02}T12:0{a}:00Z", "synthetic"])
    stats = dict(users=users, events=sum(events.values()), actions=dict(events),
                 pairs=sum(counts), mean_pairs=mean(counts), min_pairs=min(counts),
                 max_pairs=max(counts), no_candidates=available.count(0),
                 mean_available=mean(available), below_10=sum(n < 10 for n in available),
                 pair_histogram=dict(Counter(counts)))
    for name, n in zip(SYN, [users, users, users * 7, stats["events"]]):
        manifest["files"][name] = dict(rows=n, sha256=digest(data / name))
    manifest.update(stats=stats, seed=seed, dataset_version=digest(data / SYN[-1])[:16])
    save(data / "data_manifest.json", manifest)
    print(stats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=ROOT.parent)
    parser.add_argument("--data", type=Path, default=ROOT / "data/processed")
    parser.add_argument("--users", type=int, default=50000)
    parser.add_argument("--seed", type=int, default=42)
    generate(**vars(parser.parse_args()))
