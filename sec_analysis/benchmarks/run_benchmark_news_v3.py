"""Benchmark v3: News-only queries extracted from actual news content.

All queries target only the tech_news dataset with natural language questions
derived from the actual news articles collected via yfinance.
"""

import asyncio
import json
import os
import time

from cognee_community_hybrid_adapter_falkor.register import *  # noqa: F401, F403

import cognee
from cognee import SearchType

RESULTS_DIR = os.path.join(os.path.dirname(__file__), "..", "results")
DATASET = ["tech_news"]

QUESTIONS = [
    # ─── 구체적 사실 확인 (뉴스에 명시된 수치/이름/사건) ───
    {"id": "F01",
     "q": "Whoop이라는 회사가 최근 대규모 투자를 유치했다고 들었는데, 투자 금액은 얼마이고 어떤 유명인이 투자자로 참여했는지 알려줘."},
    {"id": "F02",
     "q": "메타와 구글이 청소년 소셜 미디어 중독 소송에서 패소했는데, 이 사건의 핵심 쟁점은 무엇이었고 배상금 총액은 얼마인가?"},
    {"id": "F03",
     "q": "화웨이가 엔비디아를 겨냥해서 개발한 AI 칩의 이름이 뭐고, 올해 출하 계획은 어떻게 되는지 구체적으로 알려줘."},
    {"id": "F04",
     "q": "폭스바겐이 리비안에 대규모 투자를 했다는 뉴스가 있었는데, 투자 금액은 얼마이고 어떤 기술 협력을 하고 있는지 설명해줘."},
    {"id": "F05",
     "q": "일라이 릴리가 AI 신약 관련 대규모 딜을 체결했다고 하는데, 상대 회사와 딜 금액을 알려줘."},

    # ─── 기업별 최근 동향 (뉴스 종합) ───
    {"id": "T01",
     "q": "테슬라 관련 최근 뉴스를 보면 모델 S와 모델 X 생산 종료, EV 가격 압박, 자율주행 기대감 등이 나오는데 이 내용들을 종합해서 정리해줘."},
    {"id": "T02",
     "q": "메타가 최근 겪고 있는 문제들을 뉴스 기반으로 정리해줘. 소송, 주가 하락, 저커버그 자산 감소, AI 투자와 인력 감축 등을 포함해서 설명해줘."},
    {"id": "T03",
     "q": "엔비디아 주가가 최근 19% 하락했다고 하는데, 하락 원인과 현재 시가총액, 그리고 매수 적기인지에 대한 시장 의견을 정리해줘."},
    {"id": "T04",
     "q": "애플의 최근 뉴스를 종합하면 어떤 상황인지 알려줘. 50주년, 아이폰 슈퍼사이클 전망, 스마트 글래스 시장 등을 포함해서."},

    # ─── 산업/테마별 질의 (여러 기업에 걸친 뉴스) ───
    {"id": "I01",
     "q": "빅테크 기업들의 AI 인프라 투자 규모가 2026년에 6350억 달러에 달한다는 뉴스가 있었는데, 어떤 기업들이 포함되고 에너지 비용 리스크는 어떤 것인지 설명해줘."},
    {"id": "I02",
     "q": "호주에서 16세 미만 소셜 미디어 사용을 금지하는 법을 시행했다고 하는데, 어떤 플랫폼이 영향을 받고 현재 준수 상황은 어떤가?"},
    {"id": "I03",
     "q": "리비안과 루시드가 테슬라처럼 직접 판매할 수 있는 법적 권한을 얻었다는 뉴스가 있었는데, 기존에는 왜 못했고 이번에 어떤 변화가 있었는지 자세히 알려줘."},
    {"id": "I04",
     "q": "스마트 글래스가 언젠가 스마트폰을 대체할 수 있다는 전망이 나왔는데, 이 시장에서 어떤 기업들이 유리한 위치에 있는지 알려줘."},

    # ─── 매그니피센트 세븐 / 시장 전반 ───
    {"id": "M01",
     "q": "매그니피센트 세븐 주식 중에서 최근 가장 큰 폭으로 하락한 종목이 뭔지, 그리고 하락 원인은 무엇인지 알려줘."},
    {"id": "M02",
     "q": "트럼프 대통령과 파월 연준 의장의 발언 이후 나스닥이 하락했다는 뉴스가 있었는데, 어떤 종목들이 특히 큰 타격을 받았는지 알려줘."},
    {"id": "M03",
     "q": "이란 전쟁으로 인한 지정학적 긴장이 반도체 공급망에 영향을 줄 수 있다는 뉴스가 있었는데, 어떤 기업들의 주가가 하락했는지 알려줘."},

    # ─── 자율주행/규제 ───
    {"id": "A01",
     "q": "NTSB가 자율주행 보조 시스템의 안전성을 조사한다는 뉴스가 있었는데, 어떤 사고를 계기로 조사가 시작되었고 어떤 차량이 관련되었는지 설명해줘."},
    {"id": "A02",
     "q": "미국 국방부가 AI 회사 Anthropic을 블랙리스트에 올리려 했다가 법원에 의해 차단되었다는 뉴스가 있었는데, 왜 이런 일이 발생했는지 자세히 설명해줘."},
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
        print(f"[{qid}] {question[:70]}...")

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
    lines.append("# 뉴스 전용 자연어 질의 벤치마크 v3")
    lines.append("")
    lines.append("yfinance로 수집한 뉴스(tech_news 데이터셋)만을 대상으로,")
    lines.append("실제 뉴스 내용에서 추출한 자연어 발화 질의 18개를 테스트합니다.")
    lines.append("")
    lines.append("## 환경")
    lines.append("- **Graph + Vector DB**: FalkorDB")
    lines.append("- **LLM**: Gemini gemini-3.1-flash-lite-preview")
    lines.append("- **데이터셋**: tech_news (yfinance 뉴스 50건, 5개 기업)")
    lines.append("- **검색 방식**: GRAPH_COMPLETION (통합 질의 분석)")
    lines.append("")

    # Summary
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

    # Detailed results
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
    print("뉴스 전용 자연어 질의 벤치마크 v3 (18개 질의, tech_news only)")
    print("=" * 80)

    os.makedirs(RESULTS_DIR, exist_ok=True)
    results = await run_benchmark()

    with open(os.path.join(RESULTS_DIR, "benchmark_news_v3.json"), "w") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    report = generate_report(results)
    with open(os.path.join(RESULTS_DIR, "result_news_v3.md"), "w") as f:
        f.write(report)

    print("\n" + "=" * 80)
    print("벤치마크 완료! sec_analysis/results/result_news_v3.md에 저장됨")


asyncio.run(main())
