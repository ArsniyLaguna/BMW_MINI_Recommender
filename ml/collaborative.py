from functools import cached_property

import numpy as np
from scipy.sparse import csr_matrix, load_npz, save_npz
from sklearn.neighbors import NearestNeighbors

from .storage import read, save


class Neighbors:
    def __init__(self, ratings, mask, mapping):
        self.ratings, self.mask, self.mapping = ratings, mask, mapping
        self.columns = {k: i for i, k in enumerate(mapping["feature_keys"])}
        self.rows = {k: i for i, k in enumerate(mapping["user_keys"])}

    @classmethod
    def fit(cls, frame, keys):
        users = sorted(frame.user_key.unique())
        idx = (frame.user_key.map(dict(zip(users, range(len(users))))),
               frame.feature_key.map(dict(zip(keys, range(len(keys))))))
        shape = (len(users), len(keys))
        return cls(csr_matrix((frame.rating.to_numpy(), idx), shape),
                   csr_matrix((np.ones(len(frame), dtype=bool), idx), shape),
                   dict(user_keys=users, feature_keys=keys))

    @cached_property
    def index(self):
        return NearestNeighbors(metric="cosine", algorithm="brute").fit(self.ratings)

    def save(self, path):
        save_npz(path / "knn_matrix.npz", self.ratings)
        save_npz(path / "knn_mask.npz", self.mask)
        save(path / "mappings.json", self.mapping)

    @classmethod
    def load(cls, path):
        return cls(load_npz(path / "knn_matrix.npz"), load_npz(path / "knn_mask.npz"),
                   read(path / "mappings.json"))

    def predict(self, histories, users):
        """Batches of sparse queries; never allocate a user-by-user matrix."""
        result = []
        for start in range(0, len(histories), 64):
            batch = histories[start:start + 64]
            query = csr_matrix([[h.get(k, 0) for k in self.columns] for h in batch])
            distances, indices = self.index.kneighbors(query, min(11, len(self.rows)))
            for i, (ds, ids) in enumerate(zip(distances, indices)):
                valid = (ids != self.rows.get(users[start + i], -1)) & (ds < 1)
                ids, weights = ids[valid][:10], 1 - ds[valid][:10]
                numerator = self.ratings[ids].T @ weights
                denominator = self.mask[ids].T @ weights
                result.append({k: float(np.clip(numerator[j] / denominator[j], 0, 1))
                               for k, j in self.columns.items() if denominator[j] > 0})
        return result
