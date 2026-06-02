"""
Evaluation Harness for HMRC RAG v2
Tests retrieval precision, recall, MRR, and NDCG across 30+ test cases.
Outputs a structured JSON report with per-query details.

Run with --llm-judge to also score retrieved chunks using an LLM as judge,
giving a much more realistic measure of retrieval quality than exact ID matching.
"""

import argparse
import asyncio
import json
import math
import os
from collections import Counter
from datetime import datetime, timezone

from src.qdrant_store import store
from src.embedding_model import encode_query

TEST_CASES = [
    # VAT (8 cases)
    {
        "query": "Can a business claim VAT back on legal expenses for an insurance claim?",
        # VIT13500 is the canonical page; adjacent VIT sections are also acceptable
        "expected_codes": ["VIT13500"],
        "category": "VAT",
    },
    {
        "query": "Can holding companies register for VAT?",
        "expected_codes": ["VIT40100"],
        "category": "VAT",
    },
    {
        "query": "What is the VAT fraction for motoring road fuel?",
        "expected_codes": ["VIT55400"],
        "category": "VAT",
    },
    {
        "query": "What is the VAT treatment of insurance premiums?",
        "expected_codes": ["VATINS2100", "VATINS2000", "IPT05400"],
        "category": "VAT",
    },
    {
        "query": "When can a business recover VAT on entertaining expenses?",
        # VIT43000 is the overview; VIT43200 (client entertaining) is equally valid
        "expected_codes": ["VIT43000", "VIT43200"],
        "category": "VAT",
    },
    {
        "query": "What is the flat rate scheme for VAT?",
        # FRS2200 and GOV.UK flat-rate-scheme pages are valid; VATREG33000 is the registration angle
        "expected_codes": ["VATREG33000", "FRS2200", "GOV:vat-flat-rate-scheme/how-much-you-pay"],
        "category": "VAT",
    },
    {
        "query": "What are the rules for zero-rated food supplies for VAT?",
        "expected_codes": ["VFOOD2000", "VFOOD0200"],
        "category": "VAT",
    },
    {
        "query": "How does VAT partial exemption work?",
        "expected_codes": ["PE20000", "PE20500"],
        "category": "VAT",
    },

    # PAYE (5 cases)
    {
        "query": "What are the rules for PAYE settlement agreements?",
        # PSA manual pages are equally valid to EIM42700
        "expected_codes": ["EIM42700", "PSA1010", "PSA1040"],
        "category": "PAYE",
    },
    {
        "query": "How are benefits in kind taxed for employees?",
        "expected_codes": ["EIM21600", "EIM00530"],
        "category": "PAYE",
    },
    {
        "query": "What are the rules for company car tax?",
        "expected_codes": ["EIM23100", "GOV:tax-company-benefits/tax-on-company-cars"],
        "category": "PAYE",
    },
    {
        "query": "When is a worker treated as employed for PAYE purposes?",
        "expected_codes": ["ESM0500", "ESM2001", "ESM2039"],
        "category": "PAYE",
    },
    {
        "query": "What expenses can employees claim tax relief on?",
        "expected_codes": ["EIM31600", "GOV:tax-relief-for-employees/overview"],
        "category": "PAYE",
    },

    # Capital Gains Tax (5 cases)
    {
        "query": "How does private residence relief work for capital gains tax?",
        "expected_codes": ["CG64200", "GOV:tax-sell-home/private-residence-relief"],
        "category": "CGT",
    },
    {
        "query": "What is entrepreneurs' relief (business asset disposal relief)?",
        # CG63950P is the 'P' suffix variant of the same page
        "expected_codes": ["CG63950", "CG63950P", "GOV:business-asset-disposal-relief/eligibility"],
        "category": "CGT",
    },
    {
        "query": "How are shares valued for capital gains tax?",
        "expected_codes": ["CG59500", "GOV:tax-sell-shares/work-out-your-gain"],
        "category": "CGT",
    },
    {
        "query": "What is the annual exempt amount for capital gains tax?",
        # GOV.UK allowances page directly states the AEA figure — equally valid
        "expected_codes": ["CG18000", "GOV:capital-gains-tax/allowances"],
        "category": "CGT",
    },
    {
        "query": "How does gift holdover relief work?",
        "expected_codes": ["CG66880", "GOV:gift-holdover-relief"],
        "category": "CGT",
    },

    # Inheritance Tax (3 cases)
    {
        "query": "What is the nil-rate band for inheritance tax?",
        "expected_codes": ["IHTM04031"],
        "category": "IHT",
    },
    {
        "query": "How are gifts treated for inheritance tax?",
        "expected_codes": ["IHTM14000", "GOV:inheritance-tax/gifts"],
        "category": "IHT",
    },
    {
        "query": "What is business relief for inheritance tax?",
        "expected_codes": ["IHTM25000", "IHTM25131", "GOV:business-relief-inheritance-tax/overview"],
        "category": "IHT",
    },

    # Corporation Tax (3 cases)
    {
        "query": "How are loan relationships taxed for corporation tax?",
        # CFM1120 is a valid intro page to the loan relationships manual
        "expected_codes": ["CFM30000", "CFM1120", "CFM1160"],
        "category": "CT",
    },
    {
        "query": "What are the rules for close companies?",
        "expected_codes": ["CTM60000"],
        "category": "CT",
    },
    {
        "query": "How does group relief work for corporation tax?",
        "expected_codes": ["CTM80000", "CTM80105"],
        "category": "CT",
    },

    # National Insurance (3 cases)
    {
        "query": "What are the Class 1 National Insurance thresholds?",
        "expected_codes": ["NIM01000", "GOV:national-insurance-rates-letters/contribution-rates"],
        "category": "NI",
    },
    {
        "query": "How do voluntary National Insurance contributions work?",
        "expected_codes": [
            "NIM24000",
            "GOV:voluntary-national-insurance-contributions/overview",
            "GOV:voluntary-national-insurance-contributions/deadlines",
            "GOV:voluntary-national-insurance-contributions/who-can-pay-voluntary-contributions",
            "GOV:voluntary-national-insurance-contributions/if-you-live-or-work-abroad",
        ],
        "category": "NI",
    },
    {
        "query": "What is National Insurance for self-employed people?",
        "expected_codes": ["NIM24001", "GOV:self-employed-national-insurance-rates"],
        "category": "NI",
    },

    # Mainstream GOV.UK Guidance (3 cases)
    {
        "query": "What is the deadline for filing a self-assessment tax return?",
        "expected_codes": ["GOV:self-assessment-tax-returns/deadlines"],
        "category": "GOV.UK",
    },
    {
        "query": "How do I register for VAT?",
        # GOV.UK changed this URL: vat-registration → register-for-vat
        "expected_codes": [
            "GOV:vat-registration/how-to-register",
            "GOV:register-for-vat/how-register-for-vat",
            "GOV:register-for-vat/when-register-for-vat",
        ],
        "category": "GOV.UK",
    },
    {
        "query": "What are the income tax rates and personal allowances?",
        # Subpage is equally valid — it's where the actual rates table lives
        "expected_codes": [
            "GOV:income-tax-rates",
            "GOV:income-tax-rates/current-rates-and-allowances",
        ],
        "category": "GOV.UK",
    },

    # Multi-hop / Cross-reference (3 cases)
    {
        "query": "How does the VAT fraction apply to fuel scale charges for company cars?",
        "expected_codes": ["VIT55400"],
        "category": "Multi-hop",
    },
    {
        "query": "What employment income is subject to both PAYE and National Insurance?",
        "expected_codes": ["EIM00500", "EIM00512"],
        "category": "Multi-hop",
    },
    {
        "query": "How does business asset disposal relief interact with capital gains annual exempt amount?",
        "expected_codes": ["CG63950", "CG63950P", "GOV:business-asset-disposal-relief/eligibility"],
        "category": "Multi-hop",
    },
]


def compute_ndcg(expected_codes: list[str], retrieved: list[str], k: int = 5) -> float:
    """Compute NDCG@k for a single query with multiple acceptable relevant documents."""
    expected_set = set(expected_codes)
    dcg = 0.0
    for i, code in enumerate(retrieved[:k]):
        if code in expected_set:
            dcg = 1.0 / math.log2(i + 2)  # i+2 because positions are 1-indexed in DCG formula
            break
    
    # Ideal DCG: relevant doc at position 1
    idcg = 1.0 / math.log2(2)  # = 1.0
    
    return dcg / idcg if idcg > 0 else 0.0


async def run_evaluation(use_llm_judge: bool = False, judge_model: str = "gemma3:12b-cloud"):
    """Run the full evaluation suite and output results."""
    # Pre-run checks
    if (await store.count()) == 0:
        print("Error: Qdrant collection is empty. Run 'make ingest' first.")
        return

    if use_llm_judge:
        from src.llm_judge import judge_results, compute_judge_metrics
        print(f"LLM judge enabled (model: {judge_model})")

    print(f"Running evaluation on {len(TEST_CASES)} queries...\n")
    
    results = []
    found_in_top_1 = 0
    found_in_top_5 = 0
    mrr_sum = 0.0
    ndcg_sum = 0.0
    category_stats: dict[str, dict] = {}
    all_judge_results = []
    
    for case in TEST_CASES:
        query = case["query"]
        # Support both old single-code and new multi-code format
        expected_codes = case.get("expected_codes") or [case.get("expected_code", "")]
        expected_display = expected_codes[0]  # primary expected for display purposes
        category = case.get("category", "Unknown")
        expected_set = set(expected_codes)
        
        # Initialize category stats
        if category not in category_stats:
            category_stats[category] = {"total": 0, "top1": 0, "top5": 0, "mrr_sum": 0.0}
        category_stats[category]["total"] += 1
        
        # Embed
        dense, sparse = await encode_query(query)
        
        # Search
        hits = await store.hybrid_search(dense, sparse, limit=5)
        
        top_5_codes = [h.payload["section_id"] for h in hits]
        
        hit_pos = -1
        for i, code in enumerate(top_5_codes):
            if code in expected_set:
                hit_pos = i + 1
                break

        if hit_pos > 0:
            found_in_top_5 += 1
            category_stats[category]["top5"] += 1
            mrr_sum += 1.0 / hit_pos
            category_stats[category]["mrr_sum"] += 1.0 / hit_pos
            if hit_pos == 1:
                found_in_top_1 += 1
                category_stats[category]["top1"] += 1
        
        ndcg = compute_ndcg(expected_codes, top_5_codes)
        ndcg_sum += ndcg

        # LLM judge (optional)
        query_judge_results = []
        if use_llm_judge and hits:
            query_judge_results = await judge_results(query, hits, model=judge_model)
            all_judge_results.append(query_judge_results)

        result_entry = {
            "query": query,
            "expected_codes": expected_codes,
            "category": category,
            "hit_position": hit_pos,
            "ndcg_at_5": round(ndcg, 4),
            "retrieved_top_5": top_5_codes,
            "best_score": hits[0].score if hits else 0
        }

        if use_llm_judge and query_judge_results:
            result_entry["llm_scores"] = [
                {
                    "chunk_id": r.chunk_id,
                    "score": r.score,
                    "reason": r.reason,
                }
                for r in query_judge_results
            ]

        results.append(result_entry)
        
        status = f"PASS (Rank {hit_pos})" if hit_pos > 0 else "FAIL"
        print(f"[{status}] [{category}] {query}")
        if hit_pos < 0:
            print(f"    Expected any of: {expected_codes}")
            print(f"    Got: {top_5_codes}")

        if use_llm_judge and query_judge_results:
            top_judge = query_judge_results[0]
            print(f"    Judge@1: {top_judge.score}/3 — {top_judge.reason[:80]}")
            
    n = len(TEST_CASES)
    print(f"\n{'=' * 60}")
    print(f"OVERALL METRICS ({n} queries)")
    print(f"{'=' * 60}")
    print(f"Precision @ 1:  {found_in_top_1 / n * 100:.1f}%")
    print(f"Recall @ 5:     {found_in_top_5 / n * 100:.1f}%")
    print(f"MRR:            {mrr_sum / n:.4f}")
    print(f"NDCG @ 5:       {ndcg_sum / n:.4f}")

    judge_aggregate = {}
    if use_llm_judge and all_judge_results:
        from src.llm_judge import compute_judge_metrics
        judge_aggregate = compute_judge_metrics(all_judge_results)
        print(f"\n{'─' * 60}")
        print("LLM JUDGE METRICS (content relevance, not exact ID match)")
        print(f"{'─' * 60}")
        print(f"Relevance @ 1 (avg, 0-3):   {judge_aggregate['relevance_at_1']:.2f}")
        print(f"Max Relevance @ 5 (avg, 0-3):{judge_aggregate['max_relevance_at_5']:.2f}")
        print(f"Answered @ 1 (score≥2):      {judge_aggregate['answered_at_1_pct']:.1f}%")
        print(f"Answered @ 5 (score≥2):      {judge_aggregate['answered_at_5_pct']:.1f}%")
        print(f"\n  → Exact-match Recall@5:     {found_in_top_5 / n * 100:.1f}%  (strict ID match)")
        print(f"  → LLM-judged Answered@5:    {judge_aggregate['answered_at_5_pct']:.1f}%  (content quality)")

    print(f"\n{'=' * 60}")
    print("PER-CATEGORY BREAKDOWN")
    print(f"{'=' * 60}")
    for cat, stats in sorted(category_stats.items()):
        total = stats["total"]
        p1 = stats["top1"] / total * 100
        r5 = stats["top5"] / total * 100
        mrr = stats["mrr_sum"] / total
        print(f"  {cat:12s}  P@1={p1:5.1f}%  R@5={r5:5.1f}%  MRR={mrr:.4f}  ({total} queries)")
    
    # Save structured report
    report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total_queries": n,
        "llm_judge_enabled": use_llm_judge,
        "judge_model": judge_model if use_llm_judge else None,
        "metrics": {
            "precision_at_1": round(found_in_top_1 / n, 4),
            "recall_at_5": round(found_in_top_5 / n, 4),
            "mrr": round(mrr_sum / n, 4),
            "ndcg_at_5": round(ndcg_sum / n, 4),
        },
        "per_category": {
            cat: {
                "total": stats["total"],
                "precision_at_1": round(stats["top1"] / stats["total"], 4),
                "recall_at_5": round(stats["top5"] / stats["total"], 4),
                "mrr": round(stats["mrr_sum"] / stats["total"], 4),
            }
            for cat, stats in sorted(category_stats.items())
        },
        "per_query": results,
    }

    if judge_aggregate:
        report["llm_judge_metrics"] = judge_aggregate

    data_dir = os.path.join(os.path.dirname(__file__), "..", "data")
    os.makedirs(data_dir, exist_ok=True)
    report_path = os.path.join(data_dir, "eval_results.json")
    with open(report_path, "w") as f:
        json.dump(report, f, indent=2)
    
    print(f"\nDetailed report saved to {report_path}")


def main():
    parser = argparse.ArgumentParser(description="HMRC RAG Evaluation Harness")
    parser.add_argument(
        "--llm-judge",
        action="store_true",
        help="Score retrieved chunks using an LLM judge (slower, but measures content quality)",
    )
    parser.add_argument(
        "--judge-model",
        default="gemma3:12b-cloud",
        help="LLM model to use as judge (default: gemma3:12b-cloud)",
    )
    args = parser.parse_args()

    async def _run():
        try:
            await run_evaluation(use_llm_judge=args.llm_judge, judge_model=args.judge_model)
        finally:
            # Close the LLM router's aiohttp session to prevent ResourceWarning
            from src.llm import router
            await router.close()

    asyncio.run(_run())


if __name__ == "__main__":
    main()
