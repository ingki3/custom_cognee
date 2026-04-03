# Custom Cognee — SEC 공시 + 뉴스 Knowledge Graph 분석

[cognee](https://github.com/topoteretes/cognee) 기반으로 SEC 공시 및 뉴스 데이터를 Knowledge Graph로 구축하고, 검색 파이프라인을 개선한 프로젝트입니다.

## 주요 개선 사항

### 검색 파이프라인
- **질의 분석**: LLM으로 질의를 분석하여 비교/일반 전략 자동 분기
- **FAISS Entity Registry**: 질의의 엔티티를 그래프 노드 이름과 벡터 유사도로 매칭 (예: "중동" → "iran war")
- **구조적 엣지 페널티**: Entity↔Entity 의미적 트리플렛을 구조적 엣지(contains, made_from)보다 우선 선택
- **그래프 확장 + 유사도 필터**: 초기 검색 결과의 이웃 엔티티를 탐색하되, 질의 관련 엣지만 선택
- **엣지 description 컨텍스트 포함**: 그래프 DB에 저장된 상세 엣지 설명을 LLM 컨텍스트에 전달

### 데이터 적재
- **2단계 엔티티 추출 프롬프트**: Phase 1(엔티티 전수 추출) + Phase 2(관계 생성) — 개념/기술/규제 노드 포함
- **상세 엣지 description**: 금액, 날짜, 수치 등 구체적 사실을 엣지에 저장
- **XBRL 재무제표 노드**: SEC EDGAR에서 구조화된 재무 데이터를 그래프에 통합
- **FIBO 관계명 정규화**: FAISS + LLM으로 282개 → 152개 관계 유형으로 통일

### 벤치마크 결과

| 데이터 | 질의 수 | 정확도 | 비고 |
|--------|:---:|:---:|------|
| SEC 공시 (단일 팩트) | 6 | **100%** | 재무 수치 정확 매칭 |
| SEC 공시 (기업 비교) | 5 | **100%** | v7에서 20%→100% 개선 |
| SEC 공시 (멀티홉) | 10 | **90%** | 규제 연쇄, 기업 관계 |
| 뉴스 (자연어 질의) | 18 | **100%** | 150건, gemini-3-flash-preview |

## 기술 스택

| 구성요소 | 기술 |
|----------|------|
| Knowledge Graph + Vector DB | FalkorDB (Docker) |
| LLM | Gemini gemini-3-flash-preview |
| Embedding | Gemini gemini-embedding-001 (3072차원) |
| 엔티티 벡터 검색 | FAISS (IndexFlatIP, cosine similarity) |
| 관계형 DB | SQLite |
| 온톨로지 | FIBO 기반 커스텀 OWL |
| 프레임워크 | cognee 0.5.5 |

## 검색 파이프라인 흐름

```
질의 입력
  ↓
[1] analyze_query (LLM) → 엔티티 추출 + 전략 분류 (DEFAULT/COMPARISON)
  ↓
[2] FAISS Entity Registry → 질의 엔티티를 그래프 노드 이름으로 매칭
    "middle east" → ["iran war", "iran", ...]
  ↓
[3] 서브그래프 필터링 + 벡터 검색 (penalty=1.5로 의미적 엣지 우선)
    → top-k 트리플렛 (엣지 description 포함)
  ↓
[4] 그래프 확장 → 이웃 엔티티 Cypher 조회 → 유사도 필터링
    → 관련 트리플렛만 컨텍스트에 추가
  ↓
[5] LLM 답변 생성
```

## 빠른 시작

### 환경 준비

```bash
# FalkorDB 시작
docker-compose up -d cognee-falkordb

# Python 환경
uv venv && source .venv/bin/activate
uv pip install -e .
uv pip install cognee-community-hybrid-adapter-falkor google-generativeai faiss-cpu yfinance

# .env 설정
cp .env.template .env
# LLM_API_KEY, LLM_MODEL 등 설정
```

### 뉴스 데이터 테스트

```bash
# 1. 뉴스 수집 (yfinance)
.venv/bin/python sec_analysis/scripts/download_news.py AAPL NVDA TSLA GOOGL META

# 2. cognee 적재
.venv/bin/python sec_analysis/scripts/load_news_to_cognee.py

# 3. 벤치마크
.venv/bin/python sec_analysis/benchmarks/run_benchmark_news_v4.py
```

### SEC 공시 데이터 테스트

```bash
# 1. SEC 파일링 다운로드
.venv/bin/python sec_analysis/scripts/download_sec_filings.py

# 2. XBRL 다운로드
.venv/bin/python sec_analysis/scripts/download_xbrl_data.py AAPL NVDA TSLA MU GOOGL META

# 3. cognee 적재
.venv/bin/python sec_analysis/scripts/load_with_ontology.py
.venv/bin/python sec_analysis/scripts/load_xbrl_to_cognee.py

# 4. 벤치마크
.venv/bin/python sec_analysis/benchmarks/run_benchmark_v2.py
```

### 직접 질의

```python
from cognee_community_hybrid_adapter_falkor.register import *
import cognee
from cognee import SearchType

results = await cognee.search(
    query_type=SearchType.GRAPH_COMPLETION,
    query_text="화웨이가 새로운 AI 칩을 개발했다는 뉴스가 있던데, 어떤 내용인지 알려줘.",
    datasets=["tech_news"],
)
```

## 프로젝트 구조

```
sec_analysis/
  scripts/                           # 데이터 다운로드 및 적재
    download_sec_filings.py          # SEC 10-K/10-Q (HuggingFace)
    download_xbrl_data.py            # XBRL Company Facts (SEC EDGAR)
    download_news.py                 # yfinance 뉴스 수집
    load_with_ontology.py            # SEC 공시 → cognee 적재
    load_xbrl_to_cognee.py           # XBRL 재무제표 → FalkorDB
    load_news_to_cognee.py           # 뉴스 → cognee 적재
  benchmarks/                        # 벤치마크 스크립트
    run_benchmark_v2.py              # SEC 공시 22개 질문
    run_benchmark_news_v4.py         # 뉴스 18개 질문 (최종)
    run_benchmark_comparison.py      # 기업 비교 질의
    run_multihop_test.py             # 멀티홉 10개 질문
  results/                           # 벤치마크 결과
  utils/                             # 유틸리티

cognee/                              # cognee 코드 변경
  modules/retrieval/
    query_analyzer.py                # 질의 분석 (QueryStrategy)
    entity_registry.py               # FAISS 엔티티 벡터 레지스트리
    graph_completion_retriever.py     # 검색 파이프라인 (수정)
  modules/graph/
    cognee_graph/CogneeGraph.py      # 구조적 엣지 페널티
  infrastructure/llm/prompts/
    generate_graph_prompt.txt        # 2단계 엔티티 추출 프롬프트
    analyze_query.txt                # 질의 분석 프롬프트

ontology/                            # FIBO 기반 SEC 온톨로지
```

## 상세 문서

- [README_SEC_ANALYSIS.md](README_SEC_ANALYSIS.md) — 전체 변경 내역, 벤치마크 상세 결과, 진화 과정 (v1~v9)
- [CLAUDE.md](CLAUDE.md) — cognee 개발 가이드 + SEC Analysis 디렉토리 구조

## 원본 프로젝트

이 프로젝트는 [cognee](https://github.com/topoteretes/cognee) (v0.5.5)를 기반으로 합니다.
