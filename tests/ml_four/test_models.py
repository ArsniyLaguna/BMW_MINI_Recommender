import tempfile
import unittest
from pathlib import Path

import pandas as pd

from ml.collaborative import Neighbors
from ml.evaluate import metrics
from ml.inference import recommend
from ml.preprocessing import online, split
from ml.storage import ROOT, read, verify


class Models(unittest.TestCase):
    def setUp(self):
        self.demo = read(ROOT / "demo.json")

    def test_missing_history(self):
        for history in (None, {}, {"a": 0}):
            self.demo["history"] = history
            self.assertEqual(recommend(**self.demo, algorithm="knn"), [])

    def test_empty(self):
        for alg in ("baseline", "content", "knn", "catboost"):
            self.assertEqual(recommend({}, {}, [], alg), [])
            self.assertEqual(recommend(**self.demo, algorithm=alg, limit=0), [])

    def test_validation(self):
        with self.assertRaises(ValueError):
            recommend(**self.demo, algorithm="hybrid")
        self.demo["history"] = {"f": 5}
        with self.assertRaises(ValueError):
            recommend(**self.demo, algorithm="knn")

    def test_mask_and_self_exclusion(self):
        rows = [("u", "a", 1), ("v", "a", 1), ("v", "b", 0), ("u", "c", 1)]
        model = Neighbors.fit(pd.DataFrame(rows, columns=["user_key", "feature_key", "rating"]),
                              ["a", "b", "c"])
        with tempfile.TemporaryDirectory() as d:
            model.save(Path(d))
            result = Neighbors.load(Path(d)).predict([{"a": 1}], ["u"])[0]
        self.assertEqual(result, {"a": 1, "b": 0})

    def test_split(self):
        frame = pd.DataFrame(dict(user_key=["a","a","a","b","c"],
                                  timestamp=["2025-01-12","2025-01-13","2025-01-17",
                                             "2025-02-01","2025-03-01"]))
        self.assertEqual([list(v.index) for v in split(frame)], [[0], [1], [4], [2]])
        frame.loc[4, "user_key"] = "a"
        with self.assertRaises(ValueError):
            split(frame)

    def test_features(self):
        d = self.demo
        frame = online(dict(d["car"], budget_rub=0), d["preferences"], d["candidates"])
        content = recommend(**d, algorithm="content", limit=100)
        by_key = {r["feature_key"]: r["score"] for r in content}
        for row in frame.itertuples():
            self.assertAlmostEqual(row.content_score, by_key[row.feature_key])
            self.assertTrue(pd.isna(row.price_to_budget))

    def test_metrics_keep_unanswered(self):
        pool = pd.DataFrame(dict(user_key=["a", "a", "b"], feature_key=["x", "y", "x"],
                                 target=[1, 0, 1], knn=[0.8, 0.1, None]))
        m = metrics(pool, "knn")
        self.assertEqual(m["precision@5"], 0.25)
        self.assertEqual(m["recall@5"], 0.5)
        self.assertEqual(m["ndcg@5"], 0.5)

    def test_changed_csv(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "car_models.csv").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                verify(Path(d), {"files": {"car_models.csv": {"sha256": "0"*64}}})

    @unittest.skipUnless((ROOT / "artifacts/v1/catboost.cbm").exists(), "Generate v1 first")
    def test_live_models(self):
        allowed = {f["feature_key"] for f in self.demo["candidates"]}
        for alg in ("baseline", "content", "knn", "catboost"):
            self.demo["candidates"] *= 2
            result = recommend(**self.demo, algorithm=alg, limit=3)
            self.assertEqual(len(result), 3)
            self.assertEqual(len({r["feature_key"] for r in result}), 3)
            self.assertEqual(result, sorted(result, key=lambda r: (-r["score"], r["feature_key"])))
            for r in result:
                self.assertIn(r["feature_key"], allowed)
                self.assertTrue(0 <= r["score"] <= 1 and r["reason"])
            if alg != "knn":
                self.assertEqual(recommend(**dict(self.demo, history=None), algorithm=alg, limit=3),
                                 result)
