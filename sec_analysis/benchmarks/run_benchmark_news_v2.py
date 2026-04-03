"""Benchmark v2: Extended natural language queries across news and SEC datasets."""

import asyncio
import json
import os
import time

from cognee_community_hybrid_adapter_falkor.register import *  # noqa: F401, F403

import cognee
from cognee import SearchType

RESULTS_DIR = os.path.join(os.path.dirname(__file__), "..", "results")

QUESTIONS = [
    # ─── A. 뉴스 단독: 구체적 사건/트렌드 질의 (tech_news) ───
    {"id": "N01", "category": "뉴스-사건", "datasets": ["tech_news"],
     "q": "최근 화웨이가 엔비디아를 위협하는 신형 AI 칩을 개발했다는 뉴스가 있던데, 구체적으로 어떤 내용인지 알려줘."},
    {"id": "N02", "category": "뉴스-사건", "datasets": ["tech_news"],
     "q": "메타와 구글이 청소년 소셜 미디어 중독과 관련된 소송에서 패소했다고 하는데, 어떤 사건이고 배상금은 얼마인가?"},
    {"id": "N03", "category": "뉴스-사건", "datasets": ["tech_news"],
     "q": "테슬라의 모델 S와 모델 X 생산 종료 논란이 있다고 들었는데, 관련 뉴스를 정리해줘."},
    {"id": "N04", "category": "뉴스-사건", "datasets": ["tech_news"],
     "q": "리비안과 루시드가 테슬라처럼 직접 판매할 수 있게 되었다는 뉴스를 자세히 설명해줘."},
    {"id": "N05", "category": "뉴스-사건", "datasets": ["tech_news"],
     "q": "애플이 창립 50주년을 맞았다는 뉴스가 있었는데, 스티브 잡스의 리더십과 관련하여 어떤 내용이 다뤄졌는지 알려줘."},

    # ─── B. 뉴스 단독: 투자/시장 분석 질의 (tech_news) ───
    {"id": "N06", "category": "뉴스-투자분석", "datasets": ["tech_news"],
     "q": "엔비디아 주가가 19% 하락했다는 분석이 있던데, 지금이 매수 적기인지에 대한 시장의 의견은 어떤가?"},
    {"id": "N07", "category": "뉴스-투자분석", "datasets": ["tech_news"],
     "q": "마크 저커버그의 자산이 2026년에 크게 줄었다고 하는데, 그 원인과 메타 주가 하락 폭은 어느 정도인가?"},
    {"id": "N08", "category": "뉴스-투자분석", "datasets": ["tech_news"],
     "q": "미국 자율주행 시스템의 안전성에 대해 NTSB가 조사한다는 뉴스가 있었는데, 테슬라에 어떤 영향을 줄 수 있을지 분석해줘."},

    # ─── C. 공시 단독: 상세 재무 질의 (sec_filings) ───
    {"id": "S01", "category": "공시-재무", "datasets": ["sec_filings"],
     "q": "애플의 2025 회계연도 1분기에 제품 매출과 서비스 매출의 비중은 각각 얼마이고, 서비스 매출이 전년 대비 얼마나 성장했는지 알려줘."},
    {"id": "S02", "category": "공시-재무", "datasets": ["sec_filings"],
     "q": "엔비디아가 H20 칩 관련으로 발생한 비용이 있다고 들었는데, 재무제표에서 해당 내용이 어떻게 반영되었는지 설명해줘."},
    {"id": "S03", "category": "공시-재무", "datasets": ["sec_filings"],
     "q": "테슬라의 에너지 사업 부문은 2025년 1분기에 얼마의 매출을 올렸고, 자동차 부문과 비교하면 어떤 비중을 차지하는지 알려줘."},

    # ─── D. 크로스 데이터셋: 공시+뉴스 종합 분석 (sec_filings + tech_news) ───
    {"id": "X01", "category": "크로스-종합분석", "datasets": ["sec_filings", "tech_news"],
     "q": "엔비디아의 최근 분기 실적 수치와 화웨이 AI 칩 경쟁 뉴스를 종합했을 때, 엔비디아의 중국 시장 전망은 어떻게 볼 수 있는가?"},
    {"id": "X02", "category": "크로스-종합분석", "datasets": ["sec_filings", "tech_news"],
     "q": "메타의 재무제표에서 AI 투자 관련 지출을 확인하고, 최근 뉴스에서 나온 일자리 감축과 AI 성장 전략을 종합해서 메타의 현재 방향성을 분석해줘."},
    {"id": "X03", "category": "크로스-종합분석", "datasets": ["sec_filings", "tech_news"],
     "q": "테슬라의 1분기 실적이 감소했다고 하는데, 재무제표 상의 구체적 수치와 최근 뉴스에서 언급된 자율주행 및 로봇택시 전략을 함께 고려하면 테슬라의 미래 성장 가능성은 어떻게 평가할 수 있는가?"},
    {"id": "X04", "category": "크로스-종합분석", "datasets": ["sec_filings", "tech_news"],
     "q": "애플의 서비스 매출 성장 추세를 재무제표에서 확인하고, 최근 뉴스에서 나온 아이폰 슈퍼사이클 전망과 연결지어 설명해줘."},
    {"id": "X05", "category": "크로스-종합분석", "datasets": ["sec_filings", "tech_news"],
     "q": "트럼프 행정부의 세금 개편이 기업들에게 유리하다는 뉴스가 있었는데, 실제로 우리가 분석 중인 빅테크 기업들의 실효 세율은 최근 재무제표에서 어떻게 나타나고 있는지 알려줘."},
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
        datasets = item["datasets"]
        print(f"\n{'='*80}")
        print(f"[{qid}] ({item['category']}) {question[:60]}...")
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
                "category": item["category"],
                "question": question,
                "datasets": datasets,
                "answer": "",
                "elapsed_sec": round(elapsed, 2),
                "error": str(e),
            })
            print(f"  ERROR: {e}")

    return results


def generate_report(results):
    lines = []
    lines.append("# 뉴스 + 공시 자연어 질의 벤치마크 v2")
    lines.append("")
    lines.append("자연어 발화 형태의 상세 질의 16개를 4개 카테고리로 나누어 테스트합니다.")
    lines.append("")
    lines.append("## 환경")
    lines.append("- **Graph + Vector DB**: FalkorDB")
    lines.append("- **LLM**: Gemini gemini-3.1-flash-lite-preview")
    lines.append("- **데이터셋**: tech_news (yfinance 뉴스 50건) + sec_filings (SEC 10-Q 공시)")
    lines.append("- **검색 방식**: GRAPH_COMPLETION (통합 질의 분석)")
    lines.append("")

    # Category summary
    categories = {}
    for r in results:
        cat = r["category"]
        if cat not in categories:
            categories[cat] = {"times": [], "errors": 0, "count": 0}
        categories[cat]["times"].append(r["elapsed_sec"])
        categories[cat]["count"] += 1
        if r["error"]:
            categories[cat]["errors"] += 1

    lines.append("## 카테고리별 요약")
    lines.append("")
    lines.append("| 카테고리 | 문항 수 | 평균 응답 시간 | 에러 |")
    lines.append("|----------|:---:|:---:|:---:|")
    total_time = 0
    for cat, data in categories.items():
        avg = sum(data["times"]) / len(data["times"])
        total_time += sum(data["times"])
        lines.append(f"| {cat} | {data['count']} | {avg:.2f}초 | {data['errors']} |")
    lines.append(f"| **전체** | **{len(results)}** | **{total_time/len(results):.2f}초** | "
                 f"**{sum(d['errors'] for d in categories.values())}** |")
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
        lines.append(f"- 데이터셋: `{r['datasets']}`")
        lines.append(f"- 응답 시간: {r['elapsed_sec']}초")

        if r["error"]:
            lines.append(f"- ERROR: {r['error']}")
        elif r["answer"]:
            answer = r["answer"]
            if len(answer) > 800:
                answer = answer[:800] + "..."
            lines.append(f"- 답변:")
            lines.append(f"> {answer}")
        else:
            lines.append("- (빈 결과)")
        lines.append("")

    return "\n".join(lines)


async def main():
    print("=" * 80)
    print("뉴스 + 공시 자연어 질의 벤치마크 v2 (16개 질의)")
    print("=" * 80)

    os.makedirs(RESULTS_DIR, exist_ok=True)
    results = await run_benchmark()

    with open(os.path.join(RESULTS_DIR, "benchmark_news_v2.json"), "w") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    report = generate_report(results)
    with open(os.path.join(RESULTS_DIR, "result_news_v2.md"), "w") as f:
        f.write(report)

    print("\n" + "=" * 80)
    print("벤치마크 완료! sec_analysis/results/result_news_v2.md에 저장됨")


asyncio.run(main())
