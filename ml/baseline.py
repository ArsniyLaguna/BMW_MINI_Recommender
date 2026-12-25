"""Popularity scoring from explicit training labels."""

from collections import Counter
from collections.abc import Iterable


def build_baseline(train_labels: Iterable[dict]) -> dict[str, float]:
    """Build baseline.json scores from already split and collapsed train rows.

    Each row contains feature_key and target (0 for dislike, 1 for an explicit
    positive reaction, or None for an unlabelled observation such as a view).
    """
    observations = Counter()
    positives = Counter()
    for row in train_labels:
        target = row["target"]
        if target is None:
            continue
        if target not in (0, 1):
            raise ValueError(f"Expected a binary training target, got {target!r}")
        feature_key = row["feature_key"]
        observations[feature_key] += 1
        positives[feature_key] += target

    return {
        feature_key: (positives[feature_key] + 1) / (count + 2)
        for feature_key, count in observations.items()
    }


def score_baseline(request: dict, baseline: dict) -> dict[str, float | None]:
    """Look up only the requested candidates in the popularity artifact."""
    return {
        candidate["feature_key"]: baseline.get(candidate["feature_key"])
        for candidate in request["candidates"]
    }
