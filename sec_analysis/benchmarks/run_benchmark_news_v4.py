"""Benchmark v4: News-only queries with minimal guidance (no hints in questions).

All queries target only the tech_news dataset. Questions are phrased naturally
without specific hints about what the answer should contain.
"""

import asyncio
import json
import os
import time

# Use lighter model for benchmark queries (graph is already built with heavier model)
os.environ["LLM_MODEL"] = os.environ.get("BENCHMARK_LLM_MODEL", "gemini/gemini-3.1-flash-lite-preview")

from cognee_community_hybrid_adapter_falkor.register import *  # noqa: F401, F403

import cognee
from cognee import SearchType

RESULTS_DIR = os.path.join(os.path.dirname(__file__), "..", "results")
DATASET = ["tech_news"]

QUESTIONS = [
    # ─── 구체적 사실 확인 ───
    {"id": "F01", "q": "Whoop이라는 회사가 최근 투자를 유치했다고 들었는데, 자세히 알려줘."},
    {"id": "F02", "q": "메타와 구글이 최근 소송에서 패소했다고 하는데 무슨 일인가?"},
    {"id": "F03", "q": "화웨이가 새로운 AI 칩을 개발했다는 뉴스가 있던데, 어떤 내용인지 알려줘."},
    {"id": "F04", "q": "폭스바겐과 리비안의 협력 관련 최근 뉴스를 알려줘."},
    {"id": "F05", "q": "일라이 릴리의 AI 관련 최근 딜에 대해 알려줘."},

    # ─── 기업별 최근 동향 ───
    {"id": "T01", "q": "테슬라 관련 최근 뉴스를 종합해서 정리해줘."},
    {"id": "T02", "q": "메타가 최근 겪고 있는 문제들을 정리해줘."},
    {"id": "T03", "q": "엔비디아 주가 하락 관련 최근 상황을 알려줘."},
    {"id": "T04", "q": "애플의 최근 뉴스를 종합하면 어떤 상황인지 알려줘."},

    # ─── 산업/테마별 ───
    {"id": "I01", "q": "빅테크 기업들의 AI 인프라 투자 관련 최근 뉴스를 알려줘."},
    {"id": "I02", "q": "호주의 소셜 미디어 규제 관련 최근 소식을 알려줘."},
    {"id": "I03", "q": "전기차 직접 판매 관련 최근 법적 변화가 있었나?"},
    {"id": "I04", "q": "스마트 글래스 시장 전망은 어떤가?"},

    # ─── 시장 전반 ───
    {"id": "M01", "q": "매그니피센트 세븐 주식 중 최근 가장 많이 하락한 종목은?"},
    {"id": "M02", "q": "나스닥이 최근 하락한 이유와 타격을 받은 종목을 알려줘."},
    {"id": "M03", "q": "중동 지정학적 긴장이 반도체 업종에 미친 영향은?"},

    # ─── 자율주행/규제 ───
    {"id": "A01", "q": "NTSB의 자율주행 관련 최근 조사 내용을 알려줘."},
    {"id": "A02", "q": "Anthropic이 미국 국방부와 갈등을 빚었다고 하는데 무슨 일인가?"},
]


def extract_answer(search_results):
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
        print(f"[{qid}] {question}")

        start = time.time()
        try:
            search_results = await cognee.search(
                query_type=SearchType.GRAPH_COMPLETION,
                query_text=question,
                datasets=DATASET,
            )
            elapsed = time.time() - start
            answer = extract_answer(search_results)

            results.append({
                "id": qid,
                "question": question,
                "answer": answer,
                "elapsed_sec": round(elapsed, 2),
                "error": None,
            })
            preview = answer[:120] if answer else "(빈 결과)"
            print(f"  {elapsed:.1f}s | {preview}...")

        except Exception as e:
            elapsed = time.time() - start
            results.append({
                "id": qid,
                "question": question,
                "answer": "",
                "elapsed_sec": round(elapsed, 2),
                "error": str(e),
            })
            print(f"  ERROR: {e}")

    return results


def generate_report(results):
    lines = []
    lines.append("# 뉴스 전용 벤치마크 v4 (힌트 없는 자연어 질의)")
    lines.append("")
    lines.append("질문에 구체적인 답변 가이드를 제거하고, 자연스러운 발화 형태로만 질의합니다.")
    lines.append("")
    lines.append("## 환경")
    lines.append("- **Graph + Vector DB**: FalkorDB")
    lines.append("- **LLM**: Gemini gemini-3.1-flash-lite-preview")
    lines.append("- **데이터셋**: tech_news (yfinance 뉴스 50건, 5개 기업)")
    lines.append("- **검색 방식**: GRAPH_COMPLETION (통합 질의 분석)")
    lines.append("")

    total_time = sum(r["elapsed_sec"] for r in results)
    avg_time = total_time / len(results) if results else 0
    errors = sum(1 for r in results if r["error"])
    answered = sum(1 for r in results if r["answer"] and not r["error"])

    lines.append("## 요약")
    lines.append(f"- **총 질문 수**: {len(results)}")
    lines.append(f"- **응답 성공**: {answered}/{len(results)}")
    lines.append(f"- **평균 응답 시간**: {avg_time:.2f}초")
    lines.append(f"- **에러**: {errors}건")
    lines.append("")

    lines.append("## 상세 결과")
    lines.append("")
    for r in results:
        lines.append(f"### [{r['id']}] {r['question']}")
        lines.append(f"- 응답 시간: {r['elapsed_sec']}초")

        if r["error"]:
            lines.append(f"- ERROR: {r['error']}")
        elif r["answer"]:
            answer = r["answer"]
            if len(answer) > 1000:
                answer = answer[:1000] + "..."
            lines.append(f"- 답변:")
            lines.append(f"> {answer}")
        else:
            lines.append("- (빈 결과)")
        lines.append("")

    return "\n".join(lines)


async def main():
    print("=" * 80)
    print("뉴스 전용 벤치마크 v4 (힌트 없는 자연어 질의, 18개)")
    print("=" * 80)

    os.makedirs(RESULTS_DIR, exist_ok=True)
    results = await run_benchmark()

    with open(os.path.join(RESULTS_DIR, "benchmark_news_v4.json"), "w") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    report = generate_report(results)
    with open(os.path.join(RESULTS_DIR, "result_news_v4.md"), "w") as f:
        f.write(report)

    print("\n" + "=" * 80)
    print("벤치마크 완료! sec_analysis/results/result_news_v4.md에 저장됨")


asyncio.run(main())
