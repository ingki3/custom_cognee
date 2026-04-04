"""Benchmark v2: Single dataset, GRAPH_COMPLETION, Korean output."""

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

QUESTIONS = [
    # A. 단일 기업 팩트 조회
    {"id": "A1", "category": "단일 팩트", "q": "애플의 2025 회계연도 1분기 총 매출은 얼마인가?", "expected": "$124,300M"},
    {"id": "A2", "category": "단일 팩트", "q": "엔비디아의 2025년 4월 27일 마감 분기 매출은 얼마인가?", "expected": "$44,062M"},
    {"id": "A3", "category": "단일 팩트", "q": "테슬라의 2025년 1분기 보통주주 귀속 순이익은 얼마인가?", "expected": "$409M"},
    {"id": "A4", "category": "단일 팩트", "q": "마이크론의 2025년 2월 27일 마감 분기 매출총이익은 얼마인가?", "expected": "$2,963M"},
    {"id": "A5", "category": "단일 팩트", "q": "2025년 1월 17일 기준 애플의 보통주 발행주식수는 얼마인가?", "expected": "15,022,073,000주"},
    {"id": "A6", "category": "단일 팩트", "q": "2025년 3월 31일 기준 메타의 총자산은 얼마인가?", "expected": "$280,213M"},

    # B. 기업 간 비교
    {"id": "B1", "category": "기업 비교", "q": "애플, 엔비디아, 테슬라 중 최근 분기 매출이 가장 높은 기업은?", "expected": "애플 ($124,300M)"},
    {"id": "B2", "category": "기업 비교", "q": "애플과 엔비디아의 매출총이익률을 비교하면 어느 쪽이 더 높은가?", "expected": "엔비디아 (~60.5%) > 애플 (~46.9%)"},
    {"id": "B3", "category": "기업 비교", "q": "애플, 테슬라, 메타 중 현금 및 현금성 자산이 가장 많은 기업은?", "expected": "애플 ($30,299M)"},
    {"id": "B4", "category": "기업 비교", "q": "애플, 엔비디아, 메타 중 R&D 지출이 가장 큰 기업은?", "expected": "메타 ($12,150M)"},
    {"id": "B5", "category": "기업 비교", "q": "엔비디아와 애플의 순이익을 비교하면 어느 쪽이 더 수익성이 높은가?", "expected": "애플 ($36,330M) > 엔비디아 ($18,775M)"},

    # C. 관계 추론
    {"id": "C1", "category": "관계 추론", "q": "테슬라의 매출 세그먼트별 2025년 1분기 기여액은 각각 얼마인가?", "expected": "자동차 $13,967M, 에너지 $2,730M, 서비스 $2,638M"},
    {"id": "C2", "category": "관계 추론", "q": "애플의 2025 회계연도 1분기 제품 매출과 서비스 매출은 각각 얼마인가?", "expected": "제품 $97,960M, 서비스 $26,340M"},
    {"id": "C3", "category": "관계 추론", "q": "2025년 3월 31일 기준 메타의 주요 부채 항목은 무엇인가?", "expected": "유동부채 $33,890M, 장기채무 $28,829M, 운영리스 $18,714M 등"},

    # D. 전년 대비 변화
    {"id": "D1", "category": "전년 비교", "q": "엔비디아의 매출은 전년 동기 대비 어떻게 변했는가?", "expected": "$26,044M → $44,062M, +69% 성장"},
    {"id": "D2", "category": "전년 비교", "q": "테슬라의 총매출은 2024년 1분기 대비 증가했는가 감소했는가?", "expected": "$21,301M → $19,335M, 감소"},
    {"id": "D3", "category": "전년 비교", "q": "애플의 서비스 매출은 전년 동기 대비 얼마나 성장했는가?", "expected": "$23,117M → $26,340M, +14% 성장"},
    {"id": "D4", "category": "전년 비교", "q": "마이크론의 매출은 전년 동기 대비 개선되었는가?", "expected": "$5,824M → $8,053M, +38% 성장"},

    # E. 정성적 정보
    {"id": "E1", "category": "정성적", "q": "테슬라가 2025년 1분기에 보고한 구조조정 비용은 얼마인가?", "expected": "$94M"},
    {"id": "E2", "category": "정성적", "q": "알파벳(구글)의 AI 투자 및 자본지출 계획은 무엇인가?", "expected": "AI 인프라를 위한 자본지출 증가 예상"},

    # F. 복합 질문
    {"id": "F1", "category": "복합", "q": "애플, 엔비디아, 테슬라, 마이크론, 구글, 메타 중 장기부채가 100억 달러를 초과하는 기업은?", "expected": "애플 ($83,956M), 메타 ($28,829M), 마이크론 ($13,851M)"},
    {"id": "F2", "category": "복합", "q": "애플, 엔비디아, 테슬라, 마이크론 중 영업이익률이 가장 높은 기업은?", "expected": "엔비디아 (49.1%), 애플 (34.5%), 마이크론 (22.0%), 테슬라 (2.1%)"},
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
                datasets=["sec_filings"],
            )
            elapsed = time.time() - start

            answer = ""
            if search_results and search_results[0].get("search_result"):
                sr = search_results[0]["search_result"]
                answer = sr[0] if isinstance(sr, list) else str(sr)

            results.append({
                "id": qid,
                "category": item["category"],
                "question": question,
                "expected": item["expected"],
                "answer": answer,
                "elapsed_sec": round(elapsed, 2),
                "error": None,
            })
            print(f"  → {elapsed:.1f}s | {answer[:100]}...")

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
            print(f"  → ERROR: {e}")

    return results


def generate_markdown(results):
    lines = []
    lines.append("# FalkorDB + Cognee 벤치마크 결과 (v2 - 단일 데이터셋)")
    lines.append("")
    lines.append("## 테스트 환경")
    lines.append("- **Graph + Vector DB**: FalkorDB (Docker, port 16379)")
    lines.append("- **LLM**: Gemini gemini-3.1-flash-lite-preview")
    lines.append("- **Embedding**: Gemini gemini-embedding-001")
    lines.append("- **데이터**: 6개 기업 × 2025 Q1 10-Q → **단일 데이터셋** (sec_filings)")
    lines.append("- **검색 방식**: GRAPH_COMPLETION")
    lines.append("")

    # Summary
    total_time = sum(r["elapsed_sec"] for r in results)
    avg_time = total_time / len(results) if results else 0
    errors = sum(1 for r in results if r["error"])
    lines.append("## 요약")
    lines.append(f"- **총 질문 수**: {len(results)}")
    lines.append(f"- **총 소요 시간**: {total_time:.1f}초")
    lines.append(f"- **평균 응답 시간**: {avg_time:.2f}초/질문")
    lines.append(f"- **에러**: {errors}건")
    lines.append("")

    # Category latency
    categories = {}
    for r in results:
        cat = r["category"]
        if cat not in categories:
            categories[cat] = []
        categories[cat].append(r["elapsed_sec"])

    lines.append("## 카테고리별 응답 시간")
    lines.append("")
    lines.append("| 카테고리 | 문항 수 | 평균 | 최소 | 최대 |")
    lines.append("|----------|---------|------|------|------|")
    for cat, times in categories.items():
        avg = sum(times) / len(times)
        lines.append(f"| {cat} | {len(times)} | {avg:.2f}초 | {min(times):.2f}초 | {max(times):.2f}초 |")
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
            lines.append(f"- ❌ 에러: {r['error']}")
        elif r["answer"]:
            answer = r["answer"]
            if len(answer) > 800:
                answer = answer[:800] + "..."
            lines.append(f"- 답변: {answer}")
        else:
            lines.append("- ❌ 결과 없음")

        lines.append("")

    return "\n".join(lines)


async def main():
    print("벤치마크 시작...")
    results = await run_benchmark()

    with open(os.path.join(RESULTS_DIR, "benchmark_v2.json"), "w") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    md = generate_markdown(results)
    with open(os.path.join(RESULTS_DIR, "result.md"), "w") as f:
        f.write(md)

    print(f"\n벤치마크 완료! result.md에 저장됨")


asyncio.run(main())
