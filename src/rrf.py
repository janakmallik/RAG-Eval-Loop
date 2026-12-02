"""Reciprocal Rank Fusion.

Pure function — no I/O, no model. RRF combines multiple ranked lists into
one by summing 1/(k + rank) for each document across all lists.

k=60 is the canonical constant from Cormack et al. (2009). Higher k makes
the fusion less sensitive to top ranks; lower k emphasizes them.
"""


def reciprocal_rank_fusion(
    ranked_lists: list[list[str]],
    k: int = 60,
) -> list[tuple[str, float]]:
    """Fuse N ranked lists of chunk_ids into one ranked list.

    Args:
        ranked_lists: each element is a list of chunk_ids, best first.
        k: RRF constant (default 60).

    Returns:
        List of (chunk_id, fused_score) sorted by fused_score desc.
    """
    scores: dict[str, float] = {}
    for ranked in ranked_lists:
        for rank, chunk_id in enumerate(ranked, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda x: x[1], reverse=True)
