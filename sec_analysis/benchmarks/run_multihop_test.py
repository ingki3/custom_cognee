import os
"""Multi-hop query test: GRAPH_COMPLETION vs NATURAL_LANGUAGE."""

import asyncio
import time
import json

from cognee_community_hybrid_adapter_falkor.register import *  # noqa: F401, F403

import cognee
from cognee import SearchType

RESULTS_DIR = os.path.join(os.path.dirname(__file__), "..", "results")

MULTIHOP_QUESTIONS = [
    # 1. 규제 연쇄
    {
        "id": "M1",
        "category": "규제 연쇄",
        "q": "CHIPS Act의 규제를 받는 기업은 어디이며, 어떤 프로그램이 영향을 받는가?",
        "hops": "Company → Program → CHIPS Act",
    },
    {
        "id": "M2",
        "category": "규제 연쇄",
        "q": "애플이 준수하는 Digital Markets Act가 메타의 어떤 사업에 영향을 미치는가?",
        "hops": "Apple → DMA → Meta → segments",
    },
    {
        "id": "M3",
        "category": "규제 연쇄",
        "q": "CHIPS Act를 관장하는 정부 기관은 어디이며, 이 법의 적용을 받는 기업의 자사주 매입 프로그램은?",
        "hops": "Govt Agency ← CHIPS Act ← Program ← Company",
    },

    # 2. 기업 간 사업 관계
    {
        "id": "M4",
        "category": "기업 관계",
        "q": "애플과 구글 사이의 라이선스 계약은 어떤 반독점 이슈와 연결되어 있는가?",
        "hops": "Apple → licensing → Google → antitrust",
    },
    {
        "id": "M5",
        "category": "기업 관계",
        "q": "알파벳이 인수하려는 Wiz는 어떤 사업 부문에 합류하며, 해당 부문의 실적은 어떤가?",
        "hops": "Alphabet → acquire → Wiz → Google Cloud → income",
    },
    {
        "id": "M6",
        "category": "기업 관계",
        "q": "구글과 메타 사이의 경쟁 관계는 무엇이며, 메타가 투자하고 있는 분야는?",
        "hops": "Google ← competes → Meta → invests_in → AI",
    },

    # 3. 세그먼트-재무 연결
    {
        "id": "M7",
        "category": "세그먼트-재무",
        "q": "알파벳의 사업 세그먼트별 2025년 1분기 실적 보고 내역은?",
        "hops": "Alphabet → segments → reported_income → Q1 2025",
    },
    {
        "id": "M8",
        "category": "세그먼트-재무",
        "q": "테슬라의 에너지 부문에서 발생한 이연매출과 그 보고 시점은?",
        "hops": "Tesla → energy segment → deferred revenue → date",
    },

    # 4. 소송/규제 네트워크
    {
        "id": "M9",
        "category": "소송 네트워크",
        "q": "FTC의 조사를 받는 기업은 어디이며, 해당 기업이 동시에 적용받는 다른 규제법은?",
        "hops": "FTC → investigates → Meta → subject_to → GDPR/FCPA",
    },
    {
        "id": "M10",
        "category": "소송 네트워크",
        "q": "여러 기업이 공통으로 등록되어 있는 증권거래소는 어디이며, 어떤 기업들인가?",
        "hops": "Company1 → listed_on → Exchange ← listed_on ← Company2",
    },
]


async def run_test():
    results = []

    for search_type_name, search_type in [("GRAPH_COMPLETION", SearchType.GRAPH_COMPLETION), ("NATURAL_LANGUAGE", SearchType.NATURAL_LANGUAGE)]:
        print(f"\n{'='*60}")
        print(f"  {search_type_name}")
        print(f"{'='*60}")

        for item in MULTIHOP_QUESTIONS:
            qid = item["id"]
            question = item["q"]
            print(f"\n[{qid}] {question}")
            print(f"     경로: {item['hops']}")

            start = time.time()
            try:
                r = await cognee.search(
                    query_type=search_type,
                    query_text=question,
                    datasets=["sec_filings"],
                )
                elapsed = time.time() - start

                answer = ""
                if r and r[0].get("search_result"):
                    sr = r[0]["search_result"]
                    answer = sr[0] if isinstance(sr, list) else str(sr)

                results.append({
                    "id": qid,
                    "search_type": search_type_name,
                    "category": item["category"],
                    "question": question,
                    "hops": item["hops"],
                    "answer": answer,
                    "elapsed_sec": round(elapsed, 2),
                })
                print(f"  → {elapsed:.1f}s | {answer[:150]}...")

            except Exception as e:
                elapsed = time.time() - start
                results.append({
                    "id": qid,
                    "search_type": search_type_name,
                    "category": item["category"],
                    "question": question,
                    "hops": item["hops"],
                    "answer": f"ERROR: {e}",
                    "elapsed_sec": round(elapsed, 2),
                })
                print(f"  → ERROR: {e}")

    return results


def generate_markdown(results):
    lines = []
    lines.append("# 멀티홉 쿼리 테스트 결과")
    lines.append("")
    lines.append("## 테스트 환경")
    lines.append("- **데이터**: 6개 기업 × 2025 Q1 10-Q (단일 데이터셋)")
    lines.append("- **비교**: GRAPH_COMPLETION vs NATURAL_LANGUAGE")
    lines.append("- **질문**: 10개 멀티홉 질문 × 2가지 검색 방식 = 20회 실행")
    lines.append("")

    # Group by question
    questions = {}
    for r in results:
        qid = r["id"]
        if qid not in questions:
            questions[qid] = {"category": r["category"], "question": r["question"], "hops": r["hops"], "results": {}}
        questions[qid]["results"][r["search_type"]] = {
            "answer": r["answer"],
            "elapsed": r["elapsed_sec"],
        }

    current_cat = None
    for qid, data in questions.items():
        if data["category"] != current_cat:
            current_cat = data["category"]
            lines.append(f"## {current_cat}")
            lines.append("")

        lines.append(f"### [{qid}] {data['question']}")
        lines.append(f"- **경로**: `{data['hops']}`")
        lines.append("")

        for st in ["GRAPH_COMPLETION", "NATURAL_LANGUAGE"]:
            if st in data["results"]:
                r = data["results"][st]
                answer = r["answer"]
                if len(answer) > 500:
                    answer = answer[:500] + "..."
                lines.append(f"**{st}** ({r['elapsed']}초)")
                lines.append(f"> {answer}")
                lines.append("")

        lines.append("---")
        lines.append("")

    return "\n".join(lines)


async def main():
    print("멀티홉 테스트 시작...")
    results = await run_test()

    with open(os.path.join(RESULTS_DIR, "multihop_results.json"), "w") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    md = generate_markdown(results)
    with open(os.path.join(RESULTS_DIR, "result_multihop.md"), "w") as f:
        f.write(md)

    print(f"\n완료! result_multihop.md에 저장됨")


asyncio.run(main())
