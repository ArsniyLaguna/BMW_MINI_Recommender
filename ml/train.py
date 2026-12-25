import argparse
import sys
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

import pandas as pd
from catboost import CatBoostClassifier

from .baseline import build_baseline
from .collaborative import Neighbors
from .preprocessing import CATEGORICAL, SCHEMA, WINDOWS, build_features, load_data, split
from .storage import ROOT, read, save, verify


def options():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=ROOT.parent)
    parser.add_argument("--data", type=Path, default=ROOT / "data/processed")
    parser.add_argument("--version", default="v1")
    args = parser.parse_args()
    if not args.version.isalnum():
        parser.error("Use an alphanumeric version")
    return args.source / "ml/data/raw", args.data, ROOT / "artifacts" / args.version


def train(raw, data, path):
    if path.exists():
        raise FileExistsError("Use a new --version")
    manifest = read(data / "data_manifest.json")
    verify(raw, manifest, data)
    train_pairs, validation, cold, warm = split(load_data(raw, data))
    labels = train_pairs.dropna(subset=["target"])
    val = validation.dropna(subset=["target"])
    baseline = build_baseline(labels[["feature_key", "target"]].to_dict("records"))
    keys = sorted(pd.read_csv(raw / "features.csv").feature_key)
    knn = Neighbors.fit(train_pairs, keys)
    params = dict(iterations=300, depth=6, learning_rate=0.08, loss_function="Logloss",
                  random_seed=manifest["seed"], thread_count=4, allow_writing_files=False)
    model = CatBoostClassifier(**params)
    model.fit(build_features(labels), labels.target.astype(int), cat_features=CATEGORICAL,
              eval_set=(build_features(val), val.target.astype(int)), early_stopping_rounds=30,
              verbose=50)
    path.mkdir(parents=True)
    save(path / "baseline.json", baseline)
    knn.save(path)
    model.save_model(str(path / "catboost.cbm"))
    save(path / "schema.json", SCHEMA)
    save(path / "data_manifest.json", manifest)
    sizes = {k: len(v) for k, v in zip(["train", "validation", "cold", "warm"],
                                      [labels, val, cold.dropna(subset=["target"]),
                                       warm.dropna(subset=["target"])])}
    save(path / "split_manifest.json", dict(labels=sizes, **WINDOWS))
    save(path / "metadata.json", dict(model_version=path.name, trained_at=datetime.now(timezone.utc).isoformat(),
         dataset_version=manifest["dataset_version"], catalog_version=manifest["catalog_version"],
         seed=manifest["seed"], catboost_params=params, trees=model.tree_count_, k=10,
         python=sys.version, dependencies={p: version(p) for p in
         ["numpy", "scipy", "scikit-learn", "pandas", "catboost", "matplotlib"]}))
    print(sizes)


if __name__ == "__main__":
    train(*options())
