import os
"""Benchmark cognee graph DB with SEC 10-Q 2025 data."""

import asyncio
import json
import time

from cognee_community_hybrid_adapter_falkor.register import *  # noqa: F401, F403

import cognee
from cognee import SearchType

RESULTS_DIR = os.path.join(os.path.dirname(__file__), "..", "results")

QUESTIONS = [
    # A. 단일 기업 팩트 조회
    {"id": "A1", "category": "Single Fact", "q": "What was Apple's total net sales in Q1 FY2025?", "expected": "$124,300M"},
    {"id": "A2", "category": "Single Fact", "q": "What was NVIDIA's revenue for the quarter ended April 27, 2025?", "expected": "$44,062M"},
    {"id": "A3", "category": "Single Fact", "q": "What was Tesla's net income attributable to common stockholders in Q1 2025?", "expected": "$409M"},
    {"id": "A4", "category": "Single Fact", "q": "What was Micron's gross margin for the quarter ended February 27, 2025?", "expected": "$2,963M"},
    {"id": "A5", "category": "Single Fact", "q": "How many shares of Apple common stock were outstanding as of January 17, 2025?", "expected": "15,022,073,000"},
    {"id": "A6", "category": "Single Fact", "q": "What was Meta's total assets as of March 31, 2025?", "expected": "$280,213M"},

    # B. 기업 간 비교
    {"id": "B1", "category": "Cross-Company", "q": "Which company had the highest revenue in their most recent quarter: Apple, NVIDIA, or Tesla?", "expected": "Apple ($124,300M)"},
    {"id": "B2", "category": "Cross-Company", "q": "Compare the gross margin percentage of Apple and NVIDIA. Which is higher?", "expected": "NVIDIA (~60.5%) > Apple (~46.9%)"},
    {"id": "B3", "category": "Cross-Company", "q": "Which company holds the most cash and cash equivalents: Apple, Tesla, or Meta?", "expected": "Apple ($30,299M)"},
    {"id": "B4", "category": "Cross-Company", "q": "Which company had the highest R&D spending: Apple, NVIDIA, or Meta?", "expected": "Apple ($8,268M)"},
    {"id": "B5", "category": "Cross-Company", "q": "Compare the net income of NVIDIA and Apple. Which was more profitable?", "expected": "Apple ($36,330M) > NVIDIA ($18,775M)"},

    # C. 관계 추론
    {"id": "C1", "category": "Relationship", "q": "What are Tesla's revenue segments and how much did each contribute in Q1 2025?", "expected": "Automotive $13,967M, Energy $2,730M, Services $2,638M"},
    {"id": "C2", "category": "Relationship", "q": "How does Apple's product revenue compare to its services revenue in Q1 FY2025?", "expected": "Products $97,960M vs Services $26,340M"},
    {"id": "C3", "category": "Relationship", "q": "What are Meta's main categories of liabilities as of March 31, 2025?", "expected": "Current $33,890M, Long-term debt $28,829M, Operating leases $18,714M, etc."},

    # D. 전년 대비 변화
    {"id": "D1", "category": "YoY Change", "q": "How did NVIDIA's revenue change year-over-year from Q1 FY2025 to Q1 FY2026?", "expected": "$26,044M -> $44,062M, +69% growth"},
    {"id": "D2", "category": "YoY Change", "q": "Did Tesla's total revenue increase or decrease compared to Q1 2024?", "expected": "Decreased from $21,301M to $19,335M"},
    {"id": "D3", "category": "YoY Change", "q": "How did Apple's services revenue grow compared to the prior year quarter?", "expected": "$23,117M -> $26,340M, +14% growth"},
    {"id": "D4", "category": "YoY Change", "q": "Did Micron's revenue improve compared to the same quarter last year?", "expected": "$5,824M -> $8,053M, +38% growth"},

    # E. 리스크 및 정성적 정보
    {"id": "E1", "category": "Qualitative", "q": "What does Tesla mention about restructuring charges in Q1 2025?", "expected": "$94M restructuring and other charges"},
    {"id": "E2", "category": "Qualitative", "q": "What is Alphabet's stance on AI investment and capital expenditures?", "expected": "Expects capex to increase for AI infrastructure"},

    # F. 복합 질문
    {"id": "F1", "category": "Multi-hop", "q": "Among Apple, NVIDIA, Tesla, Micron, Google, and Meta, which companies have long-term debt exceeding $10 billion?", "expected": "Apple ($83,956M), Meta ($28,829M), NVIDIA ($8,464M - under $10B)"},
    {"id": "F2", "category": "Multi-hop", "q": "Which company had the best operating margin in their latest quarter: Apple, NVIDIA, Tesla, or Micron?", "expected": "NVIDIA (49.1%), Apple (34.5%), Micron (22.0%), Tesla (2.1%)"},
]


async def run_benchmark():
    results = []

    for item in QUESTIONS:
        qid = item["id"]
        question = item["q"]
        print(f"\n[{qid}] {question}")

        start = time.time()
        try:
            search_results = await cognee.search(
                query_type=SearchType.GRAPH_COMPLETION,
                query_text=question,
            )
            elapsed = time.time() - start

            # Collect answers from all datasets
            answers = []
            for r in search_results:
                ds = r.get("dataset_name", "")
                sr = r.get("search_result", [])
                if sr:
                    answers.append({"dataset": ds, "answer": sr[0] if isinstance(sr, list) else str(sr)})

            results.append({
                "id": qid,
                "category": item["category"],
                "question": question,
                "expected": item["expected"],
                "answers": answers,
                "elapsed_sec": round(elapsed, 2),
                "num_datasets": len(search_results),
                "error": None,
            })
            print(f"  -> {elapsed:.2f}s, {len(search_results)} datasets responded")

        except Exception as e:
            elapsed = time.time() - start
            results.append({
                "id": qid,
                "category": item["category"],
                "question": question,
                "expected": item["expected"],
                "answers": [],
                "elapsed_sec": round(elapsed, 2),
                "num_datasets": 0,
                "error": str(e),
            })
            print(f"  -> ERROR: {e}")

    return results


def generate_markdown(results):
    lines = []
    lines.append("# FalkorDB + Cognee Benchmark Results")
    lines.append("")
    lines.append("## Test Environment")
    lines.append("- **Graph + Vector DB**: FalkorDB (Docker, port 16379)")
    lines.append("- **LLM**: Gemini gemini-3.1-flash-lite-preview")
    lines.append("- **Embedding**: Gemini gemini-embedding-001")
    lines.append("- **Data**: 6 companies x 2025 Q1 10-Q (SEC filings)")
    lines.append("- **Search Type**: GRAPH_COMPLETION")
    lines.append("")

    # Summary stats
    total_time = sum(r["elapsed_sec"] for r in results)
    avg_time = total_time / len(results) if results else 0
    errors = sum(1 for r in results if r["error"])
    lines.append("## Summary")
    lines.append(f"- **Total questions**: {len(results)}")
    lines.append(f"- **Total time**: {total_time:.1f}s")
    lines.append(f"- **Average latency**: {avg_time:.2f}s per question")
    lines.append(f"- **Errors**: {errors}")
    lines.append("")

    # Category breakdown
    categories = {}
    for r in results:
        cat = r["category"]
        if cat not in categories:
            categories[cat] = {"times": [], "count": 0}
        categories[cat]["times"].append(r["elapsed_sec"])
        categories[cat]["count"] += 1

    lines.append("## Latency by Category")
    lines.append("")
    lines.append("| Category | Count | Avg Latency | Min | Max |")
    lines.append("|----------|-------|-------------|-----|-----|")
    for cat, data in categories.items():
        avg = sum(data["times"]) / len(data["times"])
        mn = min(data["times"])
        mx = max(data["times"])
        lines.append(f"| {cat} | {data['count']} | {avg:.2f}s | {mn:.2f}s | {mx:.2f}s |")
    lines.append("")

    # Detailed results
    lines.append("## Detailed Results")
    lines.append("")

    current_cat = None
    for r in results:
        if r["category"] != current_cat:
            current_cat = r["category"]
            lines.append(f"### {current_cat}")
            lines.append("")

        lines.append(f"#### [{r['id']}] {r['question']}")
        lines.append(f"- **Expected**: {r['expected']}")
        lines.append(f"- **Latency**: {r['elapsed_sec']}s | **Datasets**: {r['num_datasets']}")

        if r["error"]:
            lines.append(f"- **Error**: {r['error']}")
        elif r["answers"]:
            for ans in r["answers"]:
                ds = ans["dataset"]
                answer_text = ans["answer"]
                # Truncate long answers
                if len(answer_text) > 500:
                    answer_text = answer_text[:500] + "..."
                lines.append(f"- **[{ds}]**: {answer_text}")
        else:
            lines.append("- **No results**")

        lines.append("")

    return "\n".join(lines)


async def main():
    print("Starting benchmark...")
    results = await run_benchmark()

    # Save JSON
    with open(os.path.join(RESULTS_DIR, "benchmark_results.json"), "w") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    # Save Markdown
    md = generate_markdown(results)
    with open(os.path.join(RESULTS_DIR, "result.md"), "w") as f:
        f.write(md)

    print(f"\nBenchmark complete! Results saved to result.md")


asyncio.run(main())
