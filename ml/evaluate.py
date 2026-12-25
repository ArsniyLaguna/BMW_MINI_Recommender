"""Evaluate the frozen models using only held-out explicit reactions."""
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from .inference import load
from .preprocessing import build_features, load_data, split
from .storage import ROOT, read, verify
from .train import options


def metrics(pool, column):
    # Keep unanswered profiles in the denominator, even when no neighbor voted.
    users = pool.groupby("user_key").target.sum()
    users = users[users > 0]
    eligible = pool[pool.user_key.isin(users.index)]
    ranked = eligible.dropna(subset=[column]).sort_values(
        ["user_key", column, "feature_key"], ascending=[True, False, True]).copy()
    ranked["rank"] = ranked.groupby("user_key").cumcount() + 1
    ranked["gain"] = ranked.target / np.log2(1 + ranked["rank"])
    result = dict(users=len(users), labels=len(pool), scored=len(ranked),
                  candidates=len(eligible), catalog=eligible.feature_key.nunique())
    for k in (5, 10):
        top = ranked[ranked["rank"] <= k]
        group = top.groupby("user_key")
        hits = group.target.sum().reindex(users.index, fill_value=0)
        ideal = np.cumsum(1 / np.log2(np.arange(k) + 2))
        dcg = group.gain.sum().reindex(users.index, fill_value=0)
        result[f"precision@{k}"] = (hits / group.size().reindex(users.index, fill_value=1)).mean()
        result[f"recall@{k}"] = (hits / users).mean()
        result[f"ndcg@{k}"] = (dcg / ideal[users.clip(upper=k).astype(int) - 1]).mean()
        result[f"coverage@{k}"] = top.feature_key.nunique() / result["catalog"]
    if column == "catboost" and pool.target.nunique() == 2:
        result["roc_auc"] = roc_auc_score(pool.target, pool.catboost)
    return result


def plot(table, folder):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    for k in (5, 10):
        fig, axes = plt.subplots(1, 2, figsize=(12, 4.8), sharey=True)
        for ax, scenario, label in zip(axes, ["cold", "warm"], ["Без истории", "С историей"]):
            frame = table[table.scenario == scenario].set_index("algorithm")
            cols = [f"{m}@{k}" for m in ("precision", "recall", "ndcg", "coverage")]
            frame[cols].T.plot.bar(ax=ax, rot=0, color=["#60758d", "#028778", "#eb9139", "#2850bb"])
            ax.set_title(label + (" · KNN недоступен" if scenario == "cold" else ""))
            ax.set_ylim(0, 1.05)
            ax.grid(axis="y", alpha=0.2)
            ax.set_axisbelow(True)
            ax.legend(loc="lower center", ncol=2)
        fig.suptitle(f"BMW / MINI     •     Синтетическая выборка     •     Топ-{k}")
        fig.tight_layout()
        fig.savefig(folder / f"top{k}.png", dpi=150)
        plt.close(fig)


def evaluate(raw, data, path):
    manifest = read(path / "data_manifest.json")
    verify(raw, manifest, data)
    meta = read(path / "metadata.json")
    if meta["model_version"] != path.name or meta["dataset_version"] != manifest["dataset_version"]:
        raise ValueError("Version mismatch")
    windows = read(path / "split_manifest.json")
    train, validation, cold, warm = split(load_data(raw, data), windows)
    groups = dict(train=train, validation=validation, cold=cold, warm=warm)
    if windows["labels"] != {k: v.target.count() for k, v in groups.items()}:
        raise ValueError("Split mismatch")
    histories = {u: dict(zip(g.feature_key, g.rating)) for u, g in train.groupby("user_key")}
    results = []
    for scenario, test in [("cold", cold), ("warm", warm)]:
        pool = test.dropna(subset=["target"]).copy()
        x = build_features(pool)
        pool["baseline"] = pool.feature_key.map(load(path, "baseline"))
        pool["content"] = x.content_score
        pool["catboost"] = load(path, "catboost").predict_proba(x)[:, 1]
        algorithms = ["baseline", "content", "catboost"]
        if scenario == "warm":
            users = list(pool.user_key.unique())
            scores = load(path, "knn").predict([histories[u] for u in users], users)
            lookup = dict(zip(users, scores))
            pool["knn"] = [lookup[u].get(k) for u, k in zip(pool.user_key, pool.feature_key)]
            algorithms.insert(2, "knn")
        for alg in algorithms:
            results.append(dict(version=path.name, source="synthetic", scenario=scenario,
                                algorithm=alg, **metrics(pool, alg)))
    table = pd.DataFrame(results)
    folder = ROOT / "reports" / path.name
    folder.mkdir(parents=True, exist_ok=True)
    table.to_csv(folder / "metrics.csv", index=False, float_format="%.8f")
    plot(table, folder)
    print(table.to_string(index=False))


if __name__ == "__main__":
    evaluate(*options())
