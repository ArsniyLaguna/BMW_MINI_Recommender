"""Content scoring from the seven profile interests."""

from sklearn.metrics.pairwise import cosine_similarity


CATEGORY_ORDER = (
    "comfort",
    "multimedia",
    "lighting",
    "instruments",
    "driver_assistance",
    "climate",
    "exterior",
)
_CATEGORY_VECTORS = tuple(
    tuple(int(category == coordinate) for coordinate in CATEGORY_ORDER)
    for category in CATEGORY_ORDER
)


def score_content(request: dict) -> dict[str, float | None]:
    """Score only the candidates using cosine similarity to their category."""
    candidates = request["candidates"]
    if not candidates:
        return {}

    preferences = request["preferences"]
    profile = [preferences[category] for category in CATEGORY_ORDER]
    max_interest = max(profile)
    if max_interest == 0:
        return {candidate["feature_key"]: None for candidate in candidates}

    # Cosine is scale invariant. Rescale to avoid the near-zero norm guard in sklearn.
    scaled_profile = [interest / max_interest for interest in profile]
    similarities = cosine_similarity([scaled_profile], _CATEGORY_VECTORS)[0]
    scores = {
        category: float(similarity)
        for category, similarity in zip(CATEGORY_ORDER, similarities)
    }
    return {
        candidate["feature_key"]: scores[candidate["category_key"]]
        for candidate in candidates
    }
