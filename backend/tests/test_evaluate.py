import pytest
import json
from unittest.mock import AsyncMock, patch, MagicMock, mock_open
from src.evaluate import run_evaluation
from src.llm_judge import parse_judge_response, compute_judge_metrics, JudgeResult


# ─── evaluate.py tests ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_run_evaluation_exact_match():
    """Basic evaluation without LLM judge uses exact section ID matching."""
    with patch("src.evaluate.encode_query", new_callable=AsyncMock) as mock_encode, \
         patch("src.evaluate.store.hybrid_search") as mock_search, \
         patch("src.evaluate.store.count", new_callable=AsyncMock) as mock_count, \
         patch("os.makedirs"), \
         patch("builtins.open", mock_open(read_data=json.dumps([{"query": "test", "expected_codes": ["VIT13500"]}]))):
        
        mock_encode.return_value = ([0.1], MagicMock(indices=[1], values=[0.5]))
        mock_count.return_value = 10
        
        mock_hit = MagicMock()
        # VIT13500 is in the first expected_codes list in TEST_CASES
        mock_hit.payload = {"section_id": "VIT13500"}
        mock_hit.score = 0.9
        mock_search.return_value = [mock_hit]
        
        await run_evaluation(use_llm_judge=False)
        
        mock_search.assert_called()


@pytest.mark.asyncio
async def test_run_evaluation_with_llm_judge():
    """Evaluation with LLM judge calls judge_results and includes llm_scores in output."""
    with patch("src.evaluate.encode_query", new_callable=AsyncMock) as mock_encode, \
         patch("src.evaluate.store.hybrid_search") as mock_search, \
         patch("src.evaluate.store.count", new_callable=AsyncMock) as mock_count, \
         patch("src.llm_judge.router.generate_single", new_callable=AsyncMock) as mock_llm, \
         patch("os.makedirs"), \
         patch("builtins.open", mock_open()):
        
        mock_encode.return_value = ([0.1] * 1024, MagicMock(indices=[1], values=[0.5]))
        mock_count.return_value = 10
        
        mock_hit = MagicMock()
        mock_hit.payload = {
            "section_id": "VIT13500",
            "chunk_id": "VIT13500",
            "text": "VAT on legal expenses for insurance claims...",
            "title": "Legal Expenses",
        }
        mock_hit.score = 0.9
        mock_search.return_value = [mock_hit]

        # LLM judge returns a valid score
        mock_llm.return_value = "3|Directly answers the question about VAT on legal expenses"
        
        await run_evaluation(use_llm_judge=True, judge_model="test-model")
        
        mock_llm.assert_called()


# ─── llm_judge.py tests ───────────────────────────────────────────────────────

class TestParseJudgeResponse:
    """Tests for parse_judge_response()."""

    def test_valid_pipe_format(self):
        score, reason = parse_judge_response("2|Partially answers the question")
        assert score == 2
        assert reason == "Partially answers the question"

    def test_score_zero(self):
        score, reason = parse_judge_response("0|Completely irrelevant content")
        assert score == 0
        assert reason == "Completely irrelevant content"

    def test_score_three(self):
        score, reason = parse_judge_response("3|Directly and fully answers the query")
        assert score == 3

    def test_whitespace_tolerance(self):
        score, reason = parse_judge_response("  1 | Some tangential content ")
        assert score == 1

    def test_fallback_leading_digit(self):
        # No pipe separator — should still extract leading digit
        score, reason = parse_judge_response("2 - This is relevant to VAT registration")
        assert score == 2

    def test_empty_response_returns_minus_one(self):
        score, reason = parse_judge_response("")
        assert score == -1

    def test_none_returns_minus_one(self):
        score, reason = parse_judge_response(None)
        assert score == -1

    def test_unparseable_returns_minus_one(self):
        score, reason = parse_judge_response("The chunk is very relevant and helpful")
        assert score == -1

    def test_out_of_range_digit_falls_back(self):
        # "5" is not in 0-3 range — should fall through to -1
        score, reason = parse_judge_response("5|Some reason")
        assert score == -1

    def test_strips_think_blocks(self):
        response = "<think>Let me consider this carefully...</think>2|Good answer"
        score, reason = parse_judge_response(response)
        assert score == 2
        assert reason == "Good answer"


class TestComputeJudgeMetrics:
    """Tests for compute_judge_metrics()."""

    def _make_results(self, scores: list[int]) -> list[JudgeResult]:
        return [
            JudgeResult(chunk_id=f"chunk-{i}", score=s, reason="test", chunk_text_preview="...")
            for i, s in enumerate(scores)
        ]

    def test_all_perfect_scores(self):
        all_results = [self._make_results([3, 3, 3, 3, 3])] * 4
        metrics = compute_judge_metrics(all_results)
        assert metrics["relevance_at_1"] == 3.0
        assert metrics["max_relevance_at_5"] == 3.0
        assert metrics["answered_at_5_pct"] == 100.0
        assert metrics["answered_at_1_pct"] == 100.0

    def test_all_zero_scores(self):
        all_results = [self._make_results([0, 0, 0, 0, 0])] * 4
        metrics = compute_judge_metrics(all_results)
        assert metrics["relevance_at_1"] == 0.0
        assert metrics["answered_at_5_pct"] == 0.0
        assert metrics["answered_at_1_pct"] == 0.0

    def test_mixed_scores(self):
        # Top-1 is irrelevant (0), but rank-3 is a good answer (3)
        all_results = [self._make_results([0, 1, 3, 1, 0])]
        metrics = compute_judge_metrics(all_results)
        assert metrics["relevance_at_1"] == 0.0
        assert metrics["max_relevance_at_5"] == 3.0
        assert metrics["answered_at_5_pct"] == 100.0  # max >= 2
        assert metrics["answered_at_1_pct"] == 0.0    # top-1 is 0

    def test_skips_failed_judgments(self):
        # -1 scores (judge failures) should not drag down the average
        all_results = [self._make_results([-1, 2, 3, -1, 1])]
        metrics = compute_judge_metrics(all_results)
        # Only valid scores (2, 3, 1) should count
        assert metrics["avg_relevance_at_5"] == pytest.approx(2.0, rel=0.01)

    def test_empty_input(self):
        metrics = compute_judge_metrics([])
        assert metrics == {}
