import os
"""Benchmark: GRAPH_COMPLETION with integrated query analysis.

Tests that GRAPH_COMPLETION now automatically detects comparison queries
and uses per-entity parallel retrieval, without needing a separate SearchType.
Also includes single-entity queries to verify no regression.
"""

import asyncio
import json
import time

from cognee_community_hybrid_adapter_falkor.register import *  # noqa: F401, F403

import cognee
from cognee import SearchType

RESULTS_DIR = os.path.join(os.path.dirname(__file__), "..", "results")

QUESTIONS = [
    # 기업 비교 질문 (B1~B5) — should auto-detect as COMPARISON
    {"id": "B1", "category": "기업 비교", "q": "애플, 엔비디아, 테슬라 중 최근 분기 매출이 가장 높은 기업은?",
     "expected": "애플 ($124,300M)"},
    {"id": "B2", "category": "기업 비교", "q": "애플과 엔비디아의 매출총이익률을 비교하면 어느 쪽이 더 높은가?",
     "expected": "엔비디아 (~60.5%) > 애플 (~46.9%)"},
    {"id": "B3", "category": "기업 비교", "q": "애플, 테슬라, 메타 중 현금 및 현금성 자산이 가장 많은 기업은?",
     "expected": "애플 ($30,299M)"},
    {"id": "B4", "category": "기업 비교", "q": "애플, 엔비디아, 메타 중 R&D 지출이 가장 큰 기업은?",
     "expected": "메타 ($12,150M)"},
    {"id": "B5", "category": "기업 비교", "q": "엔비디아와 애플의 순이익을 비교하면 어느 쪽이 더 수익성이 높은가?",
     "expected": "애플 ($36,330M) > 엔비디아 ($18,775M)"},

    # 단일 팩트 질문 — should auto-detect as DEFAULT (regression check)
    {"id": "A1", "category": "단일 팩트", "q": "애플의 2025 회계연도 1분기 총 매출은 얼마인가?",
     "expected": "$124,300M"},
    {"id": "A2", "category": "단일 팩트", "q": "엔비디아의 2025년 4월 27일 마감 분기 매출은 얼마인가?",
     "expected": "$44,062M"},
    {"id": "A3", "category": "단일 팩트", "q": "2025년 3월 31일 기준 메타의 총자산은 얼마인가?",
     "expected": "$280,213M"},
]


def extract_answer(search_results):
    """Extract answer text from cognee search results."""
    if not search_results:
        return ""
    first = search_results[0]
    if isinstance(first, dict) and first.get("search_result"):
        sr = first["search_result"]
        return sr[0] if isinstance(sr, list) else str(sr)
    if isinstance(first, str):
        return first
    return str(first)


async def run_benchmark():
    results = []

    for item in QUESTIONS:
        qid = item["id"]
        question = item["q"]
        print(f"\n{'='*80}")
        print(f"[{qid}] ({item['category']}) {question}")
        print(f"  기대값: {item['expected']}")

        start = time.time()
        try:
            search_results = await cognee.search(
                query_type=SearchType.GRAPH_COMPLETION,
                query_text=question,
                datasets=["sec_filings"],
            )
            elapsed = time.time() - start
            answer = extract_answer(search_results)

            results.append({
                "id": qid,
                "category": item["category"],
                "question": question,
                "expected": item["expected"],
                "answer": answer,
                "elapsed_sec": round(elapsed, 2),
                "error": None,
            })
            preview = answer[:150] if answer else "(빈 결과)"
            print(f"  {elapsed:.1f}s | {preview}...")

        except Exception as e:
            elapsed = time.time() - start
            results.append({
                "id": qid,
                "category": item["category"],
                "question": question,
                "expected": item["expected"],
                "answer": "",
                "elapsed_sec": round(elapsed, 2),
                "error": str(e),
            })
            print(f"  ERROR: {e}")

    return results


def generate_report(results):
    lines = []
    lines.append("# GRAPH_COMPLETION 통합 질의 분석 벤치마크")
    lines.append("")
    lines.append("GRAPH_COMPLETION이 질의를 자동 분석하여 비교 질의는 엔티티별 병렬 검색,")
    lines.append("일반 질의는 기존 방식으로 처리합니다.")
    lines.append("")
    lines.append("## 환경")
    lines.append("- **Graph + Vector DB**: FalkorDB")
    lines.append("- **LLM**: Gemini gemini-3.1-flash-lite-preview")
    lines.append("- **데이터**: 6개 기업 SEC 10-Q (sec_filings 데이터셋)")
    lines.append("- **검색 방식**: GRAPH_COMPLETION (통합 질의 분석)")
    lines.append("")

    # Category summary
    categories = {}
    for r in results:
        cat = r["category"]
        if cat not in categories:
            categories[cat] = {"times": [], "errors": 0, "results": []}
        categories[cat]["times"].append(r["elapsed_sec"])
        if r["error"]:
            categories[cat]["errors"] += 1
        categories[cat]["results"].append(r)

    lines.append("## 카테고리별 요약")
    lines.append("")
    lines.append("| 카테고리 | 문항 수 | 평균 응답 시간 | 에러 |")
    lines.append("|----------|:---:|:---:|:---:|")
    for cat, data in categories.items():
        avg = sum(data["times"]) / len(data["times"])
        lines.append(f"| {cat} | {len(data['times'])} | {avg:.2f}초 | {data['errors']} |")
    lines.append("")

    # Detailed results
    lines.append("## 상세 결과")
    lines.append("")
    current_cat = None
    for r in results:
        if r["category"] != current_cat:
            current_cat = r["category"]
            lines.append(f"### {current_cat}")
            lines.append("")

        lines.append(f"**[{r['id']}] {r['question']}**")
        lines.append(f"- 기대값: {r['expected']}")
        lines.append(f"- 응답 시간: {r['elapsed_sec']}초")

        if r["error"]:
            lines.append(f"- ERROR: {r['error']}")
        elif r["answer"]:
            answer = r["answer"]
            if len(answer) > 600:
                answer = answer[:600] + "..."
            lines.append(f"- 답변: {answer}")
        else:
            lines.append("- (빈 결과)")
        lines.append("")

    return "\n".join(lines)


async def main():
    print("=" * 80)
    print("GRAPH_COMPLETION 통합 질의 분석 벤치마크")
    print("=" * 80)

    results = await run_benchmark()

    with open(os.path.join(RESULTS_DIR, "benchmark_comparison.json"), "w") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    report = generate_report(results)
    with open(os.path.join(RESULTS_DIR, "result_comparison.md"), "w") as f:
        f.write(report)

    print("\n" + "=" * 80)
    print("벤치마크 완료! result_comparison.md에 저장됨")


asyncio.run(main())
