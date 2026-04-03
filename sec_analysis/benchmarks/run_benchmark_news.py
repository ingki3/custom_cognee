"""Benchmark: News dataset queries — standalone, cross-dataset, and regression."""

import asyncio
import json
import os
import time

from cognee_community_hybrid_adapter_falkor.register import *  # noqa: F401, F403

import cognee
from cognee import SearchType

RESULTS_DIR = os.path.join(os.path.dirname(__file__), "..", "results")

QUESTIONS = [
    # A. 뉴스 단독 검색 (tech_news)
    {"id": "N1", "category": "뉴스 단독", "datasets": ["tech_news"],
     "q": "최근 NVIDIA 관련 주요 뉴스는?"},
    {"id": "N2", "category": "뉴스 단독", "datasets": ["tech_news"],
     "q": "테슬라에 대한 최근 뉴스 트렌드는?"},
    {"id": "N3", "category": "뉴스 단독", "datasets": ["tech_news"],
     "q": "메타와 관련된 최근 이슈는?"},
    {"id": "N4", "category": "뉴스 단독", "datasets": ["tech_news"],
     "q": "애플 관련 최근 뉴스를 요약해줘."},
    {"id": "N5", "category": "뉴스 단독", "datasets": ["tech_news"],
     "q": "구글(알파벳)에 대한 최근 뉴스는?"},

    # B. 공시 단독 검색 (sec_filings) — 리그레션 확인
    {"id": "R1", "category": "공시 리그레션", "datasets": ["sec_filings"],
     "q": "애플의 2025 회계연도 1분기 총 매출은 얼마인가?",
     "expected": "$124,300M"},
    {"id": "R2", "category": "공시 리그레션", "datasets": ["sec_filings"],
     "q": "엔비디아의 2025년 4월 27일 마감 분기 매출은 얼마인가?",
     "expected": "$44,062M"},

    # C. 크로스 데이터셋 검색 (sec_filings + tech_news)
    {"id": "X1", "category": "크로스 데이터셋", "datasets": ["sec_filings", "tech_news"],
     "q": "엔비디아의 최근 실적과 뉴스를 종합하면 어떤 상황인가?"},
    {"id": "X2", "category": "크로스 데이터셋", "datasets": ["sec_filings", "tech_news"],
     "q": "애플의 재무 상태와 최근 뉴스 동향을 종합해줘."},
    {"id": "X3", "category": "크로스 데이터셋", "datasets": ["sec_filings", "tech_news"],
     "q": "테슬라의 실적과 최근 뉴스를 바탕으로 현재 상황을 분석해줘."},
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
        datasets = item["datasets"]
        print(f"\n{'='*80}")
        print(f"[{qid}] ({item['category']}) {question}")
        print(f"  datasets: {datasets}")

        start = time.time()
        try:
            search_results = await cognee.search(
                query_type=SearchType.GRAPH_COMPLETION,
                query_text=question,
                datasets=datasets,
            )
            elapsed = time.time() - start
            answer = extract_answer(search_results)

            results.append({
                "id": qid,
                "category": item["category"],
                "question": question,
                "datasets": datasets,
                "expected": item.get("expected"),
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
                "datasets": datasets,
                "expected": item.get("expected"),
                "answer": "",
                "elapsed_sec": round(elapsed, 2),
                "error": str(e),
            })
            print(f"  ERROR: {e}")

    return results


def generate_report(results):
    lines = []
    lines.append("# 뉴스 데이터셋 벤치마크 결과")
    lines.append("")
    lines.append("## 환경")
    lines.append("- **Graph + Vector DB**: FalkorDB")
    lines.append("- **LLM**: Gemini gemini-3.1-flash-lite-preview")
    lines.append("- **데이터셋**: tech_news (yfinance 뉴스) + sec_filings (SEC 공시)")
    lines.append("- **검색 방식**: GRAPH_COMPLETION (통합 질의 분석)")
    lines.append("")

    # Category summary
    categories = {}
    for r in results:
        cat = r["category"]
        if cat not in categories:
            categories[cat] = {"times": [], "errors": 0}
        categories[cat]["times"].append(r["elapsed_sec"])
        if r["error"]:
            categories[cat]["errors"] += 1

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
        lines.append(f"- 데이터셋: {r['datasets']}")
        if r.get("expected"):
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
    print("뉴스 데이터셋 벤치마크")
    print("=" * 80)

    os.makedirs(RESULTS_DIR, exist_ok=True)
    results = await run_benchmark()

    with open(os.path.join(RESULTS_DIR, "benchmark_news.json"), "w") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    report = generate_report(results)
    with open(os.path.join(RESULTS_DIR, "result_news.md"), "w") as f:
        f.write(report)

    print("\n" + "=" * 80)
    print("벤치마크 완료! sec_analysis/results/result_news.md에 저장됨")


asyncio.run(main())
