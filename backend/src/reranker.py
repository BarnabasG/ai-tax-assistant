"""
Reranker: Cross-encoder reranking for hybrid search results.

Uses Qdrant/bge-reranker-v2-m3 via fastembed (ONNX Runtime, CPU).
Lazy-initializes the model on first use.
"""

from fastembed.rerank.cross_encoder import TextCrossEncoder

_reranker: TextCrossEncoder | None = None


def _get_reranker() -> TextCrossEncoder:
    """Lazy-initialize the cross-encoder reranker."""
    global _reranker
    if _reranker is None:
        _reranker = TextCrossEncoder(model_name="jinaai/jina-reranker-v1-tiny-en")
    return _reranker


def rerank(query: str, results: list, top_k: int = 8) -> list:
    """
    Rerank hybrid search results using a cross-encoder.

    Args:
        query: The user's search query.
        results: List of Qdrant ScoredPoint objects from hybrid_search.
        top_k: Number of results to return after reranking.

    Returns:
        List of ScoredPoint objects reranked by cross-encoder relevance.
    """
    if not results:
        return []

    if len(results) <= top_k:
        # Not enough results to warrant reranking, but still score them
        if len(results) <= 1:
            return results

    encoder = _get_reranker()

    # Build query-document pairs for the cross-encoder
    pairs = [(query, r.payload.get("text", "")) for r in results]

    # Score all pairs
    scores = list(encoder.rerank(query, [p[1] for p in pairs]))

    # Attach cross-encoder scores and sort descending
    scored_results = list(zip(results, scores))
    scored_results.sort(key=lambda x: x[1], reverse=True)

    # Return top_k results (keeping original ScoredPoint objects)
    return [r for r, _ in scored_results[:top_k]]
