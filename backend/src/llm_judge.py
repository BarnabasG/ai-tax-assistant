"""
LLM-as-a-Judge: Evaluates RAG retrieval quality by scoring chunk relevance.

Instead of exact section ID matching, asks an LLM to rate each retrieved chunk
on a 0-3 scale for how well it answers the query. This gives a much more
realistic picture of retrieval quality.

Scores:
    3 = Directly and fully answers the query
    2 = Partially answers or provides essential context
    1 = Tangentially related — might help but doesn't directly answer
    0 = Irrelevant
"""

import asyncio
import re
from dataclasses import dataclass

from src.llm import router

DEFAULT_JUDGE_MODEL = "gemma3:12b-cloud"

# Max concurrency for LLM judge calls (avoids overwhelming the model endpoint)
_JUDGE_SEMAPHORE = asyncio.Semaphore(10)

JUDGE_PROMPT = """You are evaluating whether a retrieved document chunk is relevant to a UK tax question.

Question: {query}

Retrieved chunk (source: {source_id}):
---
{chunk_text}
---

Rate how well this chunk answers the question on a scale of 0-3:
3 = Directly and fully answers the question with the specific information needed
2 = Partially answers or provides essential context (useful, but not the complete answer)
1 = Tangentially related — might provide some background but doesn't directly answer
0 = Irrelevant to the question

Respond with ONLY a single digit and a one-sentence reason, separated by a pipe character.
Format: SCORE|REASON

Example: 2|This chunk explains the partial exemption method but does not cover the de minimis calculation."""


@dataclass
class JudgeResult:
    chunk_id: str
    score: int  # 0-3, or -1 if judgment failed
    reason: str
    chunk_text_preview: str  # first 100 chars for reporting


def parse_judge_response(response: str) -> tuple[int, str]:
    """Parse LLM judge response in format 'SCORE|REASON'.
    
    Returns (score, reason). Score is -1 if parsing fails.
    """
    if not response:
        return -1, "No response from LLM judge"

    # Strip any <think>...</think> blocks (some models emit these)
    response = re.sub(r"<think>.*?</think>", "", response, flags=re.DOTALL).strip()

    # Try strict pipe-separated format first
    if "|" in response:
        parts = response.split("|", 1)
        score_str = parts[0].strip()
        reason = parts[1].strip() if len(parts) > 1 else ""
        try:
            score = int(score_str)
            if 0 <= score <= 3:
                return score, reason
        except ValueError:
            pass

    # Fallback: look for a leading digit
    match = re.match(r"^\s*([0-3])", response)
    if match:
        score = int(match.group(1))
        reason = response[match.end():].strip(" |:-")
        return score, reason

    return -1, f"Could not parse judge response: {response[:80]}"


async def judge_chunk(
    query: str,
    chunk_id: str,
    chunk_text: str,
    model: str = DEFAULT_JUDGE_MODEL,
) -> JudgeResult:
    """Ask the LLM to score a single chunk for relevance to the query.
    
    Returns a JudgeResult with score (0-3) and reason.
    Score is -1 if the LLM call fails.
    """
    prompt = JUDGE_PROMPT.format(
        query=query,
        source_id=chunk_id,
        chunk_text=chunk_text[:1500],  # cap to avoid very large prompts
    )

    messages = [{"role": "user", "content": prompt}]

    async with _JUDGE_SEMAPHORE:
        try:
            response = await router.generate_single(messages, model, timeout_secs=20)
        except Exception as e:
            return JudgeResult(
                chunk_id=chunk_id,
                score=-1,
                reason=f"LLM call failed: {e}",
                chunk_text_preview=chunk_text[:100],
            )

    score, reason = parse_judge_response(response)

    return JudgeResult(
        chunk_id=chunk_id,
        score=score,
        reason=reason,
        chunk_text_preview=chunk_text[:100],
    )


async def judge_results(
    query: str,
    hits: list,  # list of Qdrant ScoredPoint
    model: str = DEFAULT_JUDGE_MODEL,
) -> list[JudgeResult]:
    """Score all retrieved chunks for a query concurrently.
    
    Args:
        query: The search question
        hits: List of Qdrant ScoredPoints with .payload dict
        model: LLM model to use as judge
    
    Returns:
        List of JudgeResult in the same order as hits
    """
    tasks = []
    for hit in hits:
        chunk_id = hit.payload.get("chunk_id") or hit.payload.get("section_id", "unknown")
        chunk_text = hit.payload.get("text", "")
        title = hit.payload.get("title", "")
        # Prepend title so the judge has context even for short chunks
        full_text = f"{title}\n\n{chunk_text}" if title else chunk_text
        tasks.append(judge_chunk(query, chunk_id, full_text, model))

    results = await asyncio.gather(*tasks)
    return list(results)


def compute_judge_metrics(judge_results_list: list[list[JudgeResult]]) -> dict:
    """Compute aggregate LLM-judge metrics across all queries.
    
    Args:
        judge_results_list: One list of JudgeResults per query

    Returns:
        Dict with relevance_at_1, max_relevance_at_5, avg_relevance_at_5,
        answered_at_5_pct, answered_at_1_pct
    """
    n = len(judge_results_list)
    if n == 0:
        return {}

    relevance_at_1_sum = 0.0
    max_relevance_at_5_sum = 0.0
    avg_relevance_at_5_sum = 0.0
    answered_at_5_count = 0  # ≥2 in top-5
    answered_at_1_count = 0  # ≥2 at rank-1

    for results in judge_results_list:
        valid_scores = [r.score for r in results if r.score >= 0]

        if not valid_scores:
            continue

        top1_score = valid_scores[0] if valid_scores else 0
        max_score = max(valid_scores)
        avg_score = sum(valid_scores) / len(valid_scores)

        relevance_at_1_sum += top1_score
        max_relevance_at_5_sum += max_score
        avg_relevance_at_5_sum += avg_score

        if max_score >= 2:
            answered_at_5_count += 1
        if top1_score >= 2:
            answered_at_1_count += 1

    return {
        "relevance_at_1": round(relevance_at_1_sum / n, 4),
        "max_relevance_at_5": round(max_relevance_at_5_sum / n, 4),
        "avg_relevance_at_5": round(avg_relevance_at_5_sum / n, 4),
        "answered_at_1_pct": round(answered_at_1_count / n * 100, 1),
        "answered_at_5_pct": round(answered_at_5_count / n * 100, 1),
    }
