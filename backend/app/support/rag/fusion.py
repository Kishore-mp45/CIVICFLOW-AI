"""Reciprocal Rank Fusion (RRF) for combining ranked retrieval lists."""

from __future__ import annotations

from collections.abc import Sequence


def reciprocal_rank_fusion(
    ranked_lists: Sequence[Sequence[int]],
    *,
    k: int = 60,
) -> list[tuple[int, float]]:
    """Combine multiple ranked ``chunk_id`` lists using Reciprocal Rank Fusion.

    Each list contributes ``1 / (k + rank)`` with 1-based ``rank``. Duplicate chunk IDs
    within the same list only count at their highest (earliest) rank. Ties are broken
    deterministically by ``(-score, best_rank, first_list_index, chunk_id)``.
    """
    if k < 0:
        raise ValueError("k must be non-negative")

    scores: dict[int, float] = {}
    best_rank: dict[int, int] = {}
    first_list_index: dict[int, int] = {}

    for list_idx, ranked_list in enumerate(ranked_lists):
        seen_in_list: set[int] = set()
        for zero_based_rank, raw_chunk_id in enumerate(ranked_list):
            chunk_id = int(raw_chunk_id)
            if chunk_id in seen_in_list:
                continue
            seen_in_list.add(chunk_id)

            rank = zero_based_rank + 1
            scores[chunk_id] = scores.get(chunk_id, 0.0) + (1.0 / (k + rank))
            if chunk_id not in best_rank or rank < best_rank[chunk_id]:
                best_rank[chunk_id] = rank
            if chunk_id not in first_list_index:
                first_list_index[chunk_id] = list_idx

    ordered = sorted(
        scores.items(),
        key=lambda item: (
            -item[1],
            best_rank[item[0]],
            first_list_index[item[0]],
            item[0],
        ),
    )
    return ordered
