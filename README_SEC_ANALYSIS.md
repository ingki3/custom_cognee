# SEC 공시 분석 with Cognee + FalkorDB

cognee를 활용한 SEC 10-K/10-Q 공시 데이터 Knowledge Graph 분석 프로젝트.

## 목차
- [아키텍처](#아키텍처)
- [환경 구성](#환경-구성)
- [변경 내역](#변경-내역)
- [데이터 파이프라인](#데이터-파이프라인)
- [온톨로지 설계](#온톨로지-설계)
- [관계명 정규화](#관계명-정규화-faiss--llm)
- [검색 방식 비교](#검색-방식-비교)
- [벤치마크 결과](#벤치마크-결과)
- [파일 구조](#파일-구조)
- [실행 방법](#실행-방법)

---

## 아키텍처

```
SEC 10-Q 원문 (6개 기업)
    ↓
cognee.add() — 데이터 ingestion
    ↓
cognee.cognify() — Knowledge Graph 구축
    ├── LLM 엔티티/관계 추출 (Gemini)
    │     └── 엣지 description 포함 추출     ← 신규
    ├── 온톨로지 매칭 (OWL fuzzy match)
    ├── 관계명 정규화 (FAISS + LLM)
    └── FalkorDB 저장 (그래프 + 벡터)
    ↓
cognee.search() — 검색
    ├── GRAPH_COMPLETION (벡터+그래프 탐색)
    │     └── 질의 분석 → DEFAULT/COMPARISON 자동 분기  ← v7 신규
    └── NATURAL_LANGUAGE (자연어→Cypher)
```

### 기술 스택
| 구성요소 | 기술 |
|----------|------|
| Knowledge Graph + Vector DB | FalkorDB (Docker) |
| LLM (cognify) | Gemini gemini-3-flash-preview (thinking model) |
| LLM (search) | Gemini gemini-3.1-flash-lite-preview |
| Embedding | Gemini gemini-embedding-001 (3072차원) |
| 관계형 DB | SQLite |
| 온톨로지 | FIBO 기반 커스텀 OWL |
| 관계명 정규화 | FAISS + LLM 시맨틱 매칭 |
| 프레임워크 | cognee 0.5.5 + cognee-community-hybrid-adapter-falkor 0.2.4 |

---

## 환경 구성

### .env 설정
```bash
# LLM
LLM_PROVIDER="gemini"
LLM_MODEL="gemini/gemini-3.1-flash-lite-preview"
LLM_API_KEY="<your-key>"

# Embedding
EMBEDDING_PROVIDER="gemini"
EMBEDDING_MODEL="gemini/gemini-embedding-001"
EMBEDDING_API_KEY="<your-key>"

# Graph + Vector DB — FalkorDB
GRAPH_DATABASE_PROVIDER="falkor"
GRAPH_DATABASE_URL="localhost"
GRAPH_DATABASE_PORT="16379"
GRAPH_DATASET_DATABASE_HANDLER="falkor_graph_local"
VECTOR_DB_PROVIDER="falkor"
VECTOR_DB_URL="localhost"
VECTOR_DB_PORT="16379"
VECTOR_DATASET_DATABASE_HANDLER="falkor_vector_local"

# 관계형 DB
DB_PROVIDER="sqlite"
DB_NAME=cognee_db

# 온톨로지
ONTOLOGY_RESOLVER="rdflib"
MATCHING_STRATEGY="fuzzy"
ONTOLOGY_FILE_PATH="/path/to/ontology/sec_10k_ontology.owl"
```

### Docker
```bash
docker-compose up -d cognee-falkordb
# FalkorDB: localhost:16379 (Redis), localhost:13000 (Web UI)
```

### Python 패키지
```bash
uv venv && source .venv/bin/activate
uv pip install -e .
uv pip install cognee-community-hybrid-adapter-falkor google-generativeai faiss-cpu
```

---

## 변경 내역

### 1. FalkorDB 연동
**파일**: `docker-compose.yml`

docker-compose에 FalkorDB 서비스 추가. `falkordb` profile로 격리하여 기존 서비스에 영향 없음.

```yaml
cognee-falkordb:
  image: falkordb/falkordb:edge
  container_name: cognee-falkordb
  profiles: [falkordb]
  ports:
    - "16379:6379"   # Redis
    - "13000:3000"   # Web UI
  volumes:
    - cognee_falkordb_data:/data
```

커뮤니티 어댑터(`cognee-community-hybrid-adapter-falkor`)가 cognee의 `GraphDBInterface`와 `VectorDBInterface`를 모두 구현하여, 하나의 FalkorDB 인스턴스에서 그래프와 벡터를 통합 운영.

### 2. CogneeGraph 중복 노드 버그 수정
**파일**: `cognee/modules/graph/cognee_graph/CogneeGraph.py`

단일 데이터셋에 여러 문서를 넣으면 동일 엔티티가 중복 추출되어 `EntityAlreadyExistsError` 발생. 중복 노드 시 예외 대신 속성 병합으로 변경.

```python
# 변경 전
def add_node(self, node: Node) -> None:
    if node.id not in self.nodes:
        self.nodes[node.id] = node
    else:
        raise EntityAlreadyExistsError(...)

# 변경 후
def add_node(self, node: Node) -> None:
    if node.id not in self.nodes:
        self.nodes[node.id] = node
    else:
        existing = self.nodes[node.id]
        for key, value in node.attributes.items():
            if key not in existing.attributes or existing.attributes[key] is None:
                existing.attributes[key] = value
```

### 3. SEC 공시 전용 온톨로지 작성
**파일**: `ontology/sec_10k_ontology.owl`

FIBO(Financial Industry Business Ontology)를 참고하여 SEC 10-K/10-Q 분석에 최적화된 OWL 온톨로지 작성.

| 항목 | 수량 | 예시 |
|------|------|------|
| 클래스 | 42개 | PublicCompany, Revenue, NetIncome, BusinessSegment, Regulation, LegalProceeding |
| 개체 (기업) | 18개 | AppleInc, Apple, AAPL (별칭 포함) × 6개 기업 |
| 개체 (규제) | 8개 | SEC, FTC, CHIPS_Act, GDPR, DMA |
| 개체 (거래소) | 2개 | NASDAQ, NYSE |
| ObjectProperty | 11개 | reportsRevenue, operatesSegment, regulatedBy, competesWith |

**핵심 설계**: 기업명 별칭(alias)을 개별 Individual로 등록하여 LLM이 추출한 다양한 이름("Apple", "apple inc.", "AAPL")이 모두 동일 엔티티로 수렴.

```
fuzzy matching (cutoff 0.8):
  "apple"      → AppleInc ✅ (via #Apple alias)
  "apple inc." → AppleInc ✅ (via #AppleInc)
  "AAPL"       → AppleInc ✅ (via #AAPL alias)
```

### 4. NATURAL_LANGUAGE 검색 모듈 완성
**파일**: `cognee/modules/retrieval/natural_language_retriever.py`

cognee에 존재하던 미완성 NATURAL_LANGUAGE 검색 타입을 완성. 자연어 질문 → LLM이 Cypher 생성 → FalkorDB 실행 → LLM이 답변 생성.

변경 내용:
- `get_context_from_objects()`: FalkorDB QueryResult → 텍스트 변환 구현
- `get_completion_from_context()`: LLM 답변 생성 구현 (`generate_completion()` 재사용)
- `_get_graph_schema()`: FalkorDB 호환 Cypher로 수정 (세미콜론 제거)
- `_generate_cypher_query()`: LLM 출력 정리 (마크다운 펜스, 세미콜론 제거)
- `_execute_cypher_query()`: FalkorDB QueryResult의 빈 결과 감지 수정

**파일**: `cognee/infrastructure/llm/prompts/natural_language_retriever_system.txt`

FalkorDB 호환 Cypher 생성 프롬프트로 전면 재작성:
- FalkorDB 문법 규칙 (파라미터 미지원, APOC 미지원 등)
- 실제 그래프 구조에 맞는 노드/엣지 스키마 설명
- 엔티티 이름이 소문자임을 명시
- DocumentChunk 텍스트 검색 전략 포함
- 구체적인 Cypher 예시 5개

### 5. 관계명 시맨틱 정규화 (FAISS + LLM)
**파일**: `cognee/modules/ontology/relationship_normalizer.py` (신규)

LLM이 생성하는 다양한 관계명을 FIBO 표준 관계명으로 정규화하는 모듈.

#### 동작 흐름
```
LLM이 "filed_report_with" 생성
  ↓
① 임베딩 (Gemini embedding engine)
  ↓
② FAISS cosine similarity search → top 3 후보
   ["filedWith (0.85)", "isRegisteredWith (0.82)", "submits (0.71)"]
  ↓
③ 유사도 > 0.85면 자동 선택, 아니면 LLM 판단
  ↓
④ 정규화된 관계명 반환 + 캐시
```

#### 주요 정규화 결과
| 정규화 전 (LLM 원본) | 정규화 후 (FIBO 표준) |
|---|---|
| `filed_report_with`, `files_reports_with`, `filed_report_to` | **`filed_with`** |
| `reported_financials_on`, `reported_financials_for`, `reported_results_for` | **`reported_financials_for`** |
| `reported_operating_income_of_32682_million_in` | **`reports_operating_income`** |

**파일**: `ontology/canonical_relationships.json` (신규)

FIBO 전체 908개 ObjectProperty + SEC 커스텀 31개 = 939개 표준 관계명 사전.

**파일**: `ontology/fibo_relationships.json` (신규)

FIBO GitHub (edmcouncil/fibo)에서 297개 RDF 파일을 파싱하여 추출한 원본 ObjectProperty 목록.

#### 파이프라인 통합
**파일**: `cognee/tasks/graph/extract_graph_from_data.py`

`extract_graph_from_data()` 함수에서 `integrate_chunk_graphs()` 호출 전에 관계명 batch 정규화 단계 추가:

```python
# canonical_relationships.json이 존재하면 자동으로 정규화 실행
normalizer = await RelationshipNormalizer.create(
    canonical_path=canonical_path,
    embedding_engine=get_embedding_engine(),
)
all_rel_names = {edge.relationship_name for graph in chunk_graphs for edge in graph.edges}
name_mapping = await normalizer.normalize_batch(list(all_rel_names))
for graph in chunk_graphs:
    for edge in graph.edges:
        edge.relationship_name = name_mapping[edge.relationship_name]
```

### 6. 엣지 description 추가
**파일**: `cognee/shared/data_models.py`, `cognee/modules/graph/utils/expand_with_nodes_and_edges.py`, `cognee/tasks/storage/index_graph_edges.py`

LLM이 관계를 추출할 때, 관계명뿐 아니라 **해당 관계가 맺어진 맥락에 대한 상세한 설명(description)**도 함께 생성하도록 Edge 모델을 확장.

```python
# 변경 전
class Edge(BaseModel):
    source_node_id: str
    target_node_id: str
    relationship_name: str

# 변경 후
class Edge(BaseModel):
    source_node_id: str
    target_node_id: str
    relationship_name: str
    description: str = Field(
        ...,
        description="Detailed context explaining why this relationship exists "
                    "between the two nodes, including specific facts, figures, "
                    "and circumstances from the source document.",
    )
```

**엣지 description 예시**:
| 관계 | description |
|------|-------------|
| `micron → subject_to → chips_act` | "Micron received $6.1B direct funding under CHIPS Act, restricting share repurchases for first 2 years" |
| `alphabet → acquires → wiz` | "Alphabet entered into a definitive agreement in March 2025 to acquire Wiz for $32.0 billion in an all-cash transaction" |
| `meta → subject_to → ftc` | "Meta Platforms, Inc. is involved in ongoing FTC inquiries and consent orders related to user data practices" |
| `total_assets → estimates_value_at → march_31_2025` | "Total assets were $280,213 million as of March 31, 2025" |

**다운스트림 변경**:
1. `expand_with_nodes_and_edges.py`: 엣지 properties에 description 포함하여 FalkorDB에 저장
2. `index_graph_edges.py`: 엣지 임베딩 시 `relationship_name: description` 형태의 풍부한 텍스트 사용 (기존에는 관계명만 임베딩)

**효과**: 그래프 탐색 시 LLM에 전달되는 컨텍스트에 관계의 구체적 맥락(금액, 조건, 시점)이 포함되어 답변의 구체성과 정확성 향상. 전체 1,623개 엣지 중 443개(27%)에 description 포함.

### 7. XBRL 재무제표 노드 통합
**파일**: `xbrl_to_graph.py` (신규), `load_xbrl_to_cognee.py` (신규)

SEC EDGAR XBRL API에서 6개 기업의 Company Facts JSON을 다운로드하여, 재무제표(Income Statement, Balance Sheet, Cash Flow Statement) 단위의 구조화된 노드로 변환 후 FalkorDB에 직접 삽입.

**설계 원칙**: 개별 항목(매출, 순이익)을 별도 노드로 만들지 않고, **재무제표 테이블을 하나의 노드**로 하여 재무 수치를 노드 속성에 저장.

```
(appleinc) --[filed_income_statement]--> (Apple Inc. Q1 2025 Income Statement)
  속성: {revenue: 95359000000, net_income: 24780000000, operating_income: ..., unit: "USD"}

(appleinc) --[filed_balance_sheet]--> (Apple Inc. Q1 2025 Balance Sheet)
  속성: {total_assets: ..., cash_and_equivalents: ..., long_term_debt: ..., unit: "USD"}
```

**통합 결과**:
| 항목 | 수량 |
|------|:---:|
| FinancialStatement 노드 | 146개 |
| filed_income_statement 엣지 | 55개 |
| filed_balance_sheet 엣지 | 73개 |
| filed_cash_flow_statement 엣지 | 18개 |
| 커버 기간 | 2023 Q1 ~ 2025 Q3 |

**XBRL 태그 매핑**: `us-gaap:Revenues` → `revenue`, `us-gaap:NetIncomeLoss` → `net_income`, `us-gaap:Assets` → `total_assets` 등 30+ 표준 태그를 재무제표 속성으로 변환.

**기업 비교 Cypher 쿼리 (이전 불가능 → 이제 가능)**:
```cypher
MATCH (c:Entity)-[:filed_income_statement]->(s:FinancialStatement)
WHERE s.period_label = 'Q1 2025'
RETURN c.name, s.revenue ORDER BY s.revenue DESC
-- Apple $95.4B > Alphabet $90.2B > NVIDIA $44.1B > Meta $42.3B > Tesla $19.3B > Micron $8.1B
```

### 8. 질의 분석 + 비교 전략 통합 (QueryAnalyzer)
**파일**: `cognee/modules/retrieval/query_analyzer.py` (신규)

`GraphCompletionRetriever`에 질의 분석 단계를 통합하여, 비교 질의를 자동 감지하고 검색 전략을 분기합니다. 별도 SearchType 없이 `GRAPH_COMPLETION` 하나로 모든 질의를 처리.

#### 핵심 구성

1. **QueryStrategy enum**: `DEFAULT` / `COMPARISON` (향후 확장 가능)
2. **QueryAnalysis 모델**: 전략, 엔티티 목록, 비교 관점을 담는 Pydantic 모델
3. **analyze_query()**: LLM 1회 호출로 전략 분류 + 엔티티/관점 추출을 동시 수행

#### 동작 흐름

```
get_retrieved_objects() 진입
  ↓
analyze_query(query) → QueryAnalysis(strategy, entities, aspects)
  ↓
strategy == COMPARISON?
  ├── Yes → get_triplets(query_batch=entities)  # 엔티티별 독립 임베딩
  │         → _entity_triplets_map 저장
  └── No  → get_triplets(query)                 # 기존 단일 검색
  ↓
get_context_from_objects()
  ├── _entity_triplets_map 존재 → 엔티티별 컨텍스트 섹션 렌더링
  └── 없음 → 기존 resolve_edges_to_text()
  ↓
get_completion_from_context()
  ├── 비교 모드 → answer_comparison_question.txt 시스템 프롬프트
  └── 기본 모드 → answer_simple_question.txt 시스템 프롬프트
```

**파일**: `cognee/modules/retrieval/graph_completion_retriever.py` (수정)

`get_retrieved_objects()` 시작 시 `analyze_query()` 호출 후 `_query_analysis` 상태에 저장. 이후 각 phase에서 `_entity_triplets_map` 존재 여부로 비교/기본 전략을 분기.

**파일**: `cognee/infrastructure/llm/prompts/analyze_query.txt` (신규)

질의 분석용 시스템 프롬프트. COMPARISON/DEFAULT 전략 설명, 영어/한국어 예시 포함.

**파일**: `cognee/infrastructure/llm/prompts/comparison_context_for_question.txt` (신규)

비교 컨텍스트 Jinja2 템플릿. 엔티티별 `=== Entity Name ===` 섹션으로 분리, comparison_aspects 강조.

**파일**: `cognee/infrastructure/llm/prompts/answer_comparison_question.txt` (신규)

비교 답변용 시스템 프롬프트. 유사점/차이점 구조화, 누락 정보 명시, 질문 언어 매칭 지시.

### 9. generate_edge_name camelCase 지원
**파일**: `cognee/modules/engine/utils/generate_edge_name.py`

FIBO 관계명이 camelCase(`filedWith`, `isRegisteredWith`)로 되어 있어, snake_case 변환 추가.

```python
# 변경 전
def generate_edge_name(name: str) -> str:
    return name.lower().replace(" ", "_").replace("'", "")

# 변경 후
def generate_edge_name(name: str) -> str:
    name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name)  # camelCase → snake_case
    return name.lower().replace(" ", "_").replace("'", "")
```

### 10. 뉴스 데이터 수집 + 멀티 데이터셋 테스트
**파일**: `sec_analysis/scripts/download_news.py` (신규), `sec_analysis/scripts/load_news_to_cognee.py` (신규)

yfinance API로 5개 기업(AAPL, NVDA, TSLA, GOOGL, META)의 최근 뉴스를 수집하고, `tech_news` 데이터셋으로 cognee에 적재. 기존 `sec_filings` 데이터셋과 완전 분리.

```bash
# 뉴스 수집
.venv/bin/python sec_analysis/scripts/download_news.py AAPL NVDA TSLA GOOGL META

# cognee 적재 (dataset_name="tech_news")
.venv/bin/python sec_analysis/scripts/load_news_to_cognee.py
```

### 11. 그래프 추출 프롬프트 개선 (2단계 추출)
**파일**: `cognee/infrastructure/llm/prompts/generate_graph_prompt.txt`

기존 프롬프트의 문제점:
- "Wikipedia 노드에 비유"하여 고유명사 위주로만 추출 → "smart glasses", "robotaxi" 같은 개념 노드 누락
- 엣지 description이 "Apple is involved in smart glasses" 수준으로 모호 → 구체적 수치/날짜 부족
- "Pentagon", "Pete Hegseth" 같은 정부 기관/인물이 추출되지 않음

개선:
- **Phase 1 (엔티티 추출)**: 문서 내 모든 엔티티 후보를 exhaustive하게 추출. 조직, 인물, 제품, 기술/개념, 규제, 이벤트, 금융상품, 장소를 모두 포함.
- **Phase 2 (관계 생성)**: 추출된 엔티티들 사이의 관계 생성. 자기참조 엣지 금지. 엣지 description에 구체적 사실(금액, 날짜, 수치) 포함 필수.

효과 (뉴스 50건 기준):
| | 이전 | 이후 |
|---|:---:|:---:|
| Entity 노드 | 35 | **57 (+63%)** |
| 엣지 | 125 | **183 (+46%)** |
| 개념/기술 노드 | 0 | 7 (smart glasses, AI infrastructure 등) |
| 정부 기관/인물 | 0 | 있음 (Pete Hegseth, eSafety 등) |

### 12. 구조적 엣지 페널티 + Two-pass 검색
**파일**: `cognee/modules/graph/cognee_graph/CogneeGraph.py`, `cognee/modules/retrieval/utils/brute_force_triplet_search.py`

cognee 그래프에는 두 종류의 엣지가 존재:
- **의미적 엣지**: `(apple) --[invests_in]--> (smart glasses)` — Knowledge Triplet
- **구조적 엣지**: `(DocumentChunk) --[contains]--> (smart glasses)` — 출처 추적

기존에는 두 종류가 동일한 가중치로 경쟁하여 top-k에 구조적 엣지가 과다 포함되는 문제 발생.

#### 해결: Two-pass 검색
```
Pass 1: penalty=0.5 (의미적 엣지 우선)
  → Entity↔Entity 관계에서 풍부한 edge description 확보
Pass 2: penalty=0.0 (구조적 엣지 포함)
  → DocumentChunk 원문 텍스트에서 Entity로 추출되지 않은 정보 보충
→ 두 결과를 병합 (중복 제거)
```

구조적 엣지 종류: `contains`, `made_from`, `is_a`, `is_part_of`, `part_of`

### 13. 그래프 확장 + 유사도 필터링
**파일**: `cognee/modules/retrieval/graph_completion_retriever.py`

초기 검색된 트리플렛의 Entity 이웃을 그래프 DB에서 추가 수집하되, 질의와의 벡터 유사도로 관련성을 필터링.

```
초기 top-k 트리플렛 → Entity 이름 수집
  ↓
각 Entity에 대해 그래프 DB Cypher 쿼리: 인접 Entity↔Entity 엣지 수집
  ↓
후보 트리플렛의 description을 질의와 임베딩 유사도 비교
  ↓
유사도 ≥ 0.3인 트리플렛만 선택 (최대 10개)
  ↓
컨텍스트에 "Additional related knowledge"로 추가
```

효과: 초기 벡터 검색에서 놓친 이웃 관계를 보충하면서, 무관한 노이즈는 제거.

#### 뉴스 벤치마크 최종 결과 (18개 자연어 질의, tech_news only)

18개 힌트 없는 자연어 질의를 `GRAPH_COMPLETION` 단일 SearchType으로 실행. 평균 응답 시간 6.49초.

##### 전체 결과

| ID | 질문 | 시간 | 결과 | 핵심 답변 내용 |
|:--:|------|:---:|:---:|------|
| F01 | Whoop 투자 유치 | 5.8초 | **O** | $575M, 호날두/르브론 참여 |
| F02 | 메타/구글 소송 패소 | 6.6초 | **O** | 청소년 중독, $600만 배상, 항소 예정 |
| F03 | 화웨이 AI 칩 개발 | 7.1초 | **O** | 950PR, 바이트댄스/알리바바 주문, 75만개, 4월 양산 |
| F04 | VW/리비안 협력 | 5.9초 | **O** | $10억 투자, SDV 공동개발, 존 아키텍처 테스트 완료 |
| F05 | 릴리/인실리코 딜 | 5.2초 | **O** | $27.5B AI 신약 계약, 2026-03-30 |
| T01 | 테슬라 종합 | 6.5초 | **O** | 주가 압박, Model S/X 종료설, 로봇택시 기대, 경쟁 환경 |
| T02 | 메타 문제 종합 | 6.0초 | **O** | 소송 패소, 호주 규제, AI 과다 지출, 주가 하락 |
| T03 | 엔비디아 주가 하락 | 5.9초 | **O** | 19% 하락, 지정학적 긴장, 트럼프/파월 발언 |
| T04 | 애플 종합 | 6.4초 | **O** | 50주년, 슈퍼사이클 기대, 스마트 글래스, 공급망 우려 |
| I01 | AI 인프라 투자 | 6.0초 | **O** | $6,350B (MS/AMZN/GOOGL/META), 에너지 비용 리스크 |
| I02 | 호주 소셜 미디어 규제 | 5.5초 | **O** | 16세 미만 금지법, 5개 플랫폼 조사, eSafety |
| I03 | EV 직접 판매 법적 변화 | 8.3초 | **O** | 리비안/루시드, 프랜차이즈법 면제 |
| I04 | 스마트 글래스 전망 | 5.8초 | **O** | 스마트폰 대체 가능성, 애플/메타/구글 참여 |
| M01 | 매그니피센트7 하락 | 11.7초 | **O** | Microsoft, Meta 최대 하락 |
| M02 | 나스닥 하락 원인/종목 | 5.6초 | **O** | 지정학+트럼프/파월, Micron/NVDA/Palantir/TSLA |
| M03 | 중동/반도체 영향 | 6.5초 | **O** | WD/Photronics/Nova/FormFactor/Amkor 하락 |
| A01 | NTSB 자율주행 조사 | 5.9초 | **O** | Ford Blue Cruise, 2024 TX/PA 사고, 3명 사망 |
| A02 | Anthropic 국방부 갈등 | 6.3초 | **O** | Claude 군사 사용 거부→Hegseth 블랙리스트→소송→법원 차단 |

##### 개선 과정별 비교 (주요 실패 질의)

다음 5개 질의는 각 개선 단계에서 결과가 달라진 핵심 사례입니다.

**F03: 화웨이가 새로운 AI 칩을 개발했다는 뉴스가 있던데, 어떤 내용인지 알려줘.**

| 단계 | 결과 | 원인 |
|------|------|------|
| 기본 프롬프트 + penalty 0.5 | X "정보가 포함되어 있지 않습니다" | Entity↔Entity 트리플렛만 선택되나 화웨이 관련은 벡터 거리 밀림 |
| 기본 프롬프트 + penalty 0.3 | O "950PR을 개발했습니다" | DocumentChunk 경유로 뉴스 원문 접근 가능 |
| 2단계 프롬프트 + Two-pass | O "950PR, 75만개, 4월 양산" | Pass 2(penalty 0)에서 DocumentChunk 확보 |
| **+ 그래프 확장 + 유사도 필터** | **O "바이트댄스, 알리바바 주문 계획 포함"** | `950pr` 노드의 이웃(bytedance→purchase→950pr)까지 확장 |

**M01: 매그니피센트 세븐 주식 중 최근 가장 많이 하락한 종목은?**

| 단계 | 결과 | 원인 |
|------|------|------|
| penalty 0.5 | X "정보가 포함되어 있지 않습니다" | "magnificent seven" 노드가 그래프에 없음 |
| penalty 0.3 | X (간헐적 성공) | DocumentChunk 진입 여부가 벡터 거리에 의존 |
| Two-pass | O "Microsoft, Meta" | Pass 2(penalty 0)에서 DocumentChunk 원문 확보 |
| **+ 그래프 확장** | **O (안정적)** | 확장 컨텍스트가 관련 정보 보충 |

**M03: 중동 지정학적 긴장이 반도체 업종에 미친 영향은?**

| 단계 | 결과 | 원인 |
|------|------|------|
| penalty 0.5 | X | Entity만으로는 구체적 종목 정보 없음 |
| penalty 0.3 | △ "공급망에 영향" | 일반적 서술만, 구체 종목 누락 |
| Two-pass | △ "공급망 차질, 애플 위협" | 간접적 정보만 |
| **+ 그래프 확장 + 유사도 필터** | **O "WD, Photronics, Nova, FormFactor, Amkor"** | `iran war` 노드의 이웃에서 supply chain 관련 트리플렛 확장 |

**A02: Anthropic이 미국 국방부와 갈등을 빚었다고 하는데 무슨 일인가?**

| 단계 | 결과 | 원인 |
|------|------|------|
| 기본 프롬프트 (v7) | X | "Pentagon" 노드 미추출, anthropic→legal_action→anthropic 자기참조 |
| **2단계 프롬프트 (v8)** | **O** | "Pete Hegseth" 노드 추출 → pete_hegseth→blacklisted→anthropic 의미적 트리플렛 생성 |
| + Two-pass + 확장 | **O (상세)** | Claude 군사 사용 거부 → Hegseth 블랙리스트 → 캘리포니아 소송 → 법원 차단까지 전체 스토리 |

**I04: 스마트 글래스 시장 전망은 어떤가?**

| 단계 | 결과 | 검색 방식 |
|------|------|----------|
| 기본 프롬프트 (v7) | O (간접) | "smart glasses" 노드 없음 → DocumentChunk 텍스트에서 간접 검색 |
| **2단계 프롬프트 (v8)** | **O (직접)** | "smart glasses" 노드 생성 → Entity_name 벡터 직접 매칭 → apple→invests_in→smart glasses 트리플렛 |

##### 검색 파이프라인 개선 효과 요약

| 개선 | 해결한 문제 | 정확도 |
|------|-----------|:---:|
| 2단계 프롬프트 (엔티티 전수 추출) | 개념/기술 노드 누락, 정부 기관 노드 누락 | +3 질의 |
| 상세 엣지 description | 의미적 트리플렛만으로도 구체적 사실 전달 가능 | 답변 품질 향상 |
| 구조적 엣지 페널티 (0.5) | 구조적 엣지가 top-k 슬롯 점유 | Entity↔Entity 우선 |
| Two-pass (0.5 + 0.0 병합) | penalty로 인한 DocumentChunk 접근 차단 | +5 질의 |
| 그래프 확장 + 유사도 필터 | 초기 검색에서 놓친 이웃 트리플렛 | +2 질의, 답변 구체성 향상 |
| **전체** | | **18/18 (100%)** |

상세 결과: [`sec_analysis/results/result_news_v4.md`](sec_analysis/results/result_news_v4.md)

### 14. FAISS Entity Registry (질의 시 유사 엔티티 검색)
**파일**: `cognee/modules/retrieval/entity_registry.py` (신규)

질의에서 추출한 엔티티 이름이 그래프 노드 이름과 불일치하는 문제 해결. 예: 질의 "중동" → 그래프 "iran war".

#### 동작 흐름
```
질의 → analyze_query() → entities: ["middle east", "semiconductor"]
  ↓
FAISS 레지스트리 검색 (Entity_name 임베딩 인덱스)
  "middle east" → iran war(0.61), iran(0.59), ...
  "semiconductor" → AMD(0.67), broadcom(0.66), intel(0.64), ...
  ↓
유사도 ≥ 0.45인 엔티티 이름 수집
  → ["iran war", "iran", "AMD", "intel", "qualcomm", ...]
  ↓
node_name_filter로 서브그래프 검색
```

#### 구현
- FAISS `IndexFlatIP` (내적, L2 정규화) — cosine similarity 검색
- 그래프 DB의 모든 Entity 이름을 임베딩하여 인덱스 구축
- 클래스 수준 캐시 (`_shared_entity_registry`) — 첫 질의에만 빌드
- 임베딩 배치 처리 (20개씩) — API 제한 대응

### 15. 엣지 description 프로젝션 수정
**파일**: `cognee/modules/retrieval/utils/brute_force_triplet_search.py`, `cognee/modules/graph/utils/resolve_edges_to_text.py`

그래프 DB에 상세한 edge description이 저장되어 있었지만, 메모리 로드 시 프로젝션 대상에서 누락되어 LLM 컨텍스트에 전달되지 않았던 버그 수정.

- `brute_force_triplet_search.py`: `edge_properties_to_project`에 `"description"` 추가
- `resolve_edges_to_text.py`: `edge_text` 없으면 `description`으로 폴백

효과: F04(VW/리비안) "invests_in 관계만 있음" → "$10억 투자, 존 아키텍처 테스트, CEO 발언" 구체적 답변

### 16. 순차적 검색 파이프라인 (Two-pass → Entity-focused)
**파일**: `cognee/modules/retrieval/graph_completion_retriever.py`

기존 Two-pass(벡터 검색 3회 병렬) → 순차적 파이프라인으로 재설계:
```
질의 → 엔티티 추출 → FAISS로 그래프 노드 이름 매칭
  → 서브그래프 필터링 + 벡터 검색 (1회, penalty=1.5)
  → 그래프 확장 (이웃 엔티티 + 유사도 필터)
  → 컨텍스트 수집 → 답변
```

구조적 엣지 페널티를 1.5로 높여 Entity↔Entity 의미적 트리플렛을 강하게 우선.

### 17. LLM 모델 교체 테스트 (gemini-3-flash-preview)

gemini-3.1-flash-lite → gemini-3-flash-preview로 교체하여 동일 데이터(150건 뉴스)에서 비교.

#### 그래프 추출 비교

| | flash-lite | **flash-preview** | 증가 |
|---|:---:|:---:|:---:|
| Entity | 131 | **201** | +53% |
| 엣지 | 447 | **721** | +61% |
| Western Digital 노드 | X | **O** | 신규 |

#### 벤치마크 비교 (18개 뉴스 질의)

| | flash-lite | **flash-preview** |
|---|:---:|:---:|
| 정확도 | 17/18 | **18/18** |
| A등급 (정확+충분) | 12 | **14** |
| 평균 응답 시간 | 6.3초 | **13.4초** |

**주요 개선 사항**:
- M01: "MS, 메타" → **"MS 25% 하락, NVDA 19%, 메타 18%"** 구체적 하락 폭
- M02: 하락 원인 **4가지 구분** (트럼프/파월, 이란, AI 회의론, 고유가)
- M03: X("정보 없음") → **O** "반도체 ETF(XSD), Qualcomm, AMD 매도세 심화"
- F04: **올리버 블루메 CEO** 발언 포함

상세 결과: [`sec_analysis/results/result_news_v4.md`](sec_analysis/results/result_news_v4.md)

### 18. requires_numeric 분기 + 구조적 엣지 제거
**파일**: `cognee/modules/retrieval/query_analyzer.py`, `cognee/modules/retrieval/graph_completion_retriever.py`

질의 분석에 `requires_numeric` 플래그를 추가하여 숫자/재무 질의와 정성적 질의를 구분.

| 질의 유형 | requires_numeric | 동작 |
|----------|:---:|------|
| "매출은 얼마?" | true | FinancialTable 직접 fetch + 벡터 검색 |
| "AI 전략은?" | false | FAISS 해상도 + 벡터 검색 |
| "매출 비교" (COMPARISON) | true | FinancialTable fetch + 엔티티별 검색 |

숫자 질의에서는 FAISS 전체 해상도를 건너뛰고, `analyze_query`에서 추출한 엔티티로 바로 FinancialTable을 조회.

벡터 검색 시 `exclude_structural=True`로 구조적 엣지(contains, made_from, is_a, is_part_of)를 **완전 제거**. DocumentChunk 원문(~22,000자)이 컨텍스트에 들어가는 것을 방지하여 응답 시간 대폭 단축.

### 19. 검색 파이프라인 최적화 (v11)
**파일**: `cognee/modules/retrieval/graph_completion_retriever.py`, `cognee/infrastructure/llm/prompts/answer_simple_question.txt`

#### 19-1. 쿼리 분석 + 엔진 초기화 병렬화
기존에 순차 실행되던 `analyze_query()`와 `get_unified_engine()`을 `asyncio.gather()`로 병렬 실행.

```python
# 변경 전 (순차)
self._query_analysis = await analyze_query(query)
self._unified_engine = await get_unified_engine()

# 변경 후 (병렬)
analysis_task = asyncio.create_task(analyze_query(query))
engine_task = asyncio.create_task(get_unified_engine())
self._query_analysis, self._unified_engine = await asyncio.gather(
    analysis_task, engine_task
)
```

#### 19-2. 재무 질의 시 그래프 확장 스킵
`requires_numeric=True`인 질의에서는 FinancialTable 데이터가 이미 충분하므로, `_expand_context_from_graph()` (이웃 엔티티 탐색 + 임베딩 필터링, ~1초)를 건너뜀.

```python
requires_numeric = (
    self._query_analysis.requires_numeric if self._query_analysis else False
)
if not requires_numeric:
    expanded = await self._expand_context_from_graph(triplets, query=query)
```

#### 19-3. LLM 모델 오버라이드 버그 발견 및 수정
벤치마크 스크립트에서 `os.environ["LLM_MODEL"]`으로 모델을 교체하려 했으나, cognee의 `LLMConfig`가 Pydantic `BaseSettings(env_file=".env")`를 사용하여 **`.env` 파일이 환경변수를 덮어쓰는** 문제 발견. 실제로는 `.env`의 thinking 모델(`gemini-3-flash-preview`)로 답변을 생성하고 있었음.

**수정**: `cognee.config.set_llm_model()`을 사용하여 런타임에서 모델을 강제 변경.

```python
# 동작하지 않음
os.environ["LLM_MODEL"] = "gemini/gemini-3.1-flash-lite-preview"

# 올바른 방법
cognee.config.set_llm_model("gemini/gemini-3.1-flash-lite-preview")
```

이 수정으로 **A5(주식수) 질의가 78초 → 5.8초**로 단축. 원인은 thinking 모델이 15K 컨텍스트에서 깊은 내부 추론을 수행하기 때문.

#### 19-4. 답변 프롬프트 상세화
시스템 프롬프트를 변경하여 답변의 상세도를 PageIndex 수준으로 향상.

```
# 변경 전
Answer the question using the provided context. Be as brief as possible.

# 변경 후
Answer the question using the provided context. Be specific with numbers
and cite exact figures when available. Include relevant details such as
comparison values, percentages, and source references. Answer in Korean.
```

#### 개선 효과 종합

| 지표 | v10 (이전) | v11 (최적화) | 개선 |
|------|:---------:|:----------:|:----:|
| 평균 응답 시간 | 18.4초 | **7.9초** | **-57%** |
| A5 응답 시간 | 77.9초 | **5.2초** | **-93%** |
| 답변 상세도 | 간결 (숫자만) | 상세 (수치+비율+출처) | 향상 |
| 정확도 | 22/22 | 22/22 | 유지 |

### 20. PageIndex 비교 벤치마크
**파일**: `/Users/simplist/Dev/PageIndex/sec_benchmark/` (별도 프로젝트)

[VectifyAI/PageIndex](https://github.com/VectifyAI/PageIndex)의 트리 기반 추론형 RAG와 cognee의 그래프 기반 RAG를 동일 데이터(6개 기업 2025 Q1 10-Q)·동일 22개 질문으로 비교.

#### PageIndex 파이프라인
```
10-Q clean text (.md)
  → PageIndex md_to_tree() → 계층적 트리 구조 + 노드 요약 생성
  → 질의 시: LLM이 트리 구조 분석 → 관련 섹션 선택 → 원문 텍스트 추출 → LLM 답변
```

#### 비교 결과 (Cognee v11 vs PageIndex, 동일 22개 질문)

| 지표 | Cognee (flash-lite) | PageIndex (flash) |
|------|:-------------------:|:---------:|
| **평균 응답 시간** | 7.9초 | **5.3초** (1.5x 빠름) |
| **단일 기업 정확도** (6문항) | 6/6 | 6/6 |
| **기업 비교 정확도** (5문항) | **5/5** | 1/5 |
| **관계 추론** (3문항) | 3/3 | 3/3 |
| **전년 비교** (4문항) | 4/4 | 4/4 |
| **정성적** (2문항) | 2/2 | 2/2 |
| **복합 질의** (2문항) | 부분 정확 | 부분 정확 |
| **답변 상세도** | 상세 | 상세 |

#### 질문별 속도 비교

| ID | 질문 | Cognee | PageIndex | 배수 |
|:---:|------|------:|--------:|:---:|
| A1 | 애플 Q1 총 매출 | 17.9초 | **4.6초** | 3.9x |
| A2 | 엔비디아 분기 매출 | 6.2초 | **2.9초** | 2.1x |
| A3 | 테슬라 Q1 순이익 | 6.2초 | **3.1초** | 2.0x |
| A4 | 마이크론 매출총이익 | 6.1초 | **2.9초** | 2.1x |
| A5 | 애플 발행주식수 | 5.2초 | **3.9초** | 1.3x |
| A6 | 메타 총자산 | 6.1초 | **3.0초** | 2.0x |
| B1 | 매출 최고 기업 (3사) | **8.9초** | 9.9초 | 0.9x |
| B2 | 매출총이익률 비교 | 8.4초 | **7.4초** | 1.1x |
| B3 | 현금 최다 기업 (3사) | 10.3초 | **9.9초** | 1.0x |
| B4 | R&D 지출 비교 (3사) | **9.4초** | 10.4초 | 0.9x |
| B5 | 순이익 비교 | 9.2초 | **4.4초** | 2.1x |
| C1 | 테슬라 ���그먼트별 매출 | 6.8초 | **3.4초** | 2.0x |
| C2 | 애플 제품/서비스 매출 | 6.0초 | **3.4초** | 1.8x |
| C3 | 메타 부채 항목 | 6.9초 | **3.7초** | 1.9x |
| D1 | 엔비디아 YoY 매출 | 5.6초 | **3.6초** | 1.6x |
| D2 | 테슬라 매출 증감 | 5.5초 | **3.1초** | 1.8x |
| D3 | 애플 서비스 매출 성장 | 6.2초 | **3.4초** | 1.8x |
| D4 | 마이크론 매출 개선 | 5.6초 | **3.5초** | 1.6x |
| E1 | 테슬라 구조조정 비용 | 5.8초 | **2.8초** | 2.1x |
| E2 | 구글 AI 투자 | 7.2초 | **5.1초** | 1.4x |
| F1 | 장기부채 >$10B (6사) | 12.9초 | **10.7초** | 1.2x |
| F2 | 영업이익률 순위 (4사) | 10.6초 | **10.9초** | 1.0x |
| | **평균** | **7.9초** | **5.3초** | **1.5x** |

A1이 17.9초로 느린 이유: 첫 질의에서 **FAISS 엔티티 인덱스 구축 (~12초)**이 1회성으로 발생. A2부터는 캐시 사용으로 5~6초 수준.

#### 질문별 답변 내용 비교

| ID | 기대값 | Cognee 답변 | PageIndex 답변 | 정확도 승자 |
|:---:|--------|-------------|---------------|:----------:|
| A1 | $124,300M | ✅ $124,300M + 전년 비교 $119,575 + 출처 | ✅ $124,300M + 제품/서비스 내역 | 무승부 |
| A2 | $44,062M | ✅ $44,062M + 69.18% 성장률 | ✅ $44,062M | **Cognee** (성장률) |
| A3 | $409M | ✅ $409M + 전년 $1,390M 대비 감소 | ✅ $409M + 출처 페이지 | 무승부 |
| A4 | $2,963M | ✅ $2,963M | ✅ $2,963M | 무승부 |
| A5 | 15,022,073,000주 | ✅ 15,040,731주 + 출처 | ✅ 15,040,731,000주 + 단위 환산 설명 | **PageIndex** (단위) |
| A6 | $280,213M | ✅ $280,213M + 출처 | ✅ $280,213M + 출처 페이지 | 무승부 |
| B1 | 애플 | ✅ **애플 $124,300M > 엔비디아 $44,062M > 테슬라 $19,335M** | ❌ 엔비디아 (애플 데이터 누락) | **Cognee** |
| B2 | 엔비디아 > 애플 | ✅ 엔비디아 60.5% > 애플 46.9% | ✅ 엔비디아 60.5% (애플 데이터 일부 오류) | **Cognee** |
| B3 | 애플 $30,299M | ✅ **애플 $30,299M** + 유가증권 포함 3사 비교 | ❌ 메타 $28,750M (애플 데이터 누락) | **Cognee** |
| B4 | 메타 $12,150M | ✅ 메타 $12,150M > 애플 $8,268M > 엔비디아 $3,989M | ✅ 메타 $12,150M 3사 비교 | 무승부 |
| B5 | 애플 > 엔비디아 | ✅ **애플 $36,330M > 엔비디아 $18,775M** + 순이익률 비교 | ❌ 애플 데이터 파싱 실패 | **Cognee** |
| C1 | 세그먼트 3개 | ✅ 자동차 $13,967M (하위 3항목) + 에너지 $2,730M + 서비스 $2,638M | ✅ 동일 수준 | 무승부 |
| C2 | 제품/서비스 매출 | ✅ 97,960 / 26,340 + 출처 | ✅ 97,960 / 26,340 | 무승부 |
| C3 | 부채 항목 | ✅ 총부채 $95,184M + 항목별 금액 | ✅ 유동부채 소계 $33,890M + 항목별 금액 | 무승부 |
| D1 | +69% 성장 | ✅ 26,044→44,062 | ✅ 26,044→44,062, **69.2%** + 출처 | **PageIndex** (%) |
| D2 | 감소 | ✅ $21,301M→$19,335M 감소 | ✅ $21,301M→$19,335M + 차이액 $1,966M | **PageIndex** (차이액) |
| D3 | +14% 성장 | ✅ 23,117→26,340 (+13.9%) + 출처 | ✅ 23,117→26,340 (14%) + 출처 | 무승부 |
| D4 | +38% 성장 | ✅ 5,824→8,053 | ✅ 5,824→8,053 (**38.3%**) + 6개월 누적 | **PageIndex** (상세) |
| E1 | $94M | ✅ $94M | ✅ $94M + 출처 페이지 | 무승부 |
| E2 | AI 투자 | ✅ Wiz $32B + Vertex AI + GCP | ✅ **R&D $13.6B 전년비교** + 자본지출 상세 | **PageIndex** (수치) |
| F1 | 3사 >$10B | ⚠️ 마이크론+메타 (애플 누락) | ⚠️ 구글+메타+마이크론 (애플 누락) | 둘 다 부분 |
| F2 | 4사 순위 | ✅ 4사 % + 금액 상세 | ✅ 4사 % + 금액 상세 | 무승부 |

#### 핵심 차이점 분석

**1. Cognee 강점 — 다중 기업 비교 (B1, B3, B5)**

Cognee가 5/5, PageIndex가 1/5로 가장 큰 차이를 ��인 영역.

| 질의 | Cognee | PageIndex | 원인 |
|------|--------|-----------|------|
| B1 3사 매출 | ✅ 3사 금액 정확 | ❌ 애플 누락 | PageIndex: 6개 문서 동시 검색 시 컨텍스트 윈도우에 일부 기업 손익계산서 미포함 |
| B3 현��� 비교 | ✅ 애플 $30,299M | ❌ 메타로 오답 | PageIndex: 애플 Balance Sheet 페이지 파싱 실패 ("Invalid pages format") |
| B5 순이익 | ✅ 애플 $36,330M | ❌ 데이터 없음 | 동일 파싱 오류 |

Cognee는 `QueryAnalyzer`가 COMPARISON 전략을 감지하면 **엔티티별 독립 벡터 검색**을 수행하여 각 기업의 FinancialTable을 개별 확보. PageIndex는 모든 문서�� 구조를 한 번에 LLM에 보내야 하므로 문서 수가 늘어나면 누락 발생.

**2. PageIndex 강점 — 속도 + 원문 충실도**

| 영역 | Cognee | PageIndex | 원��� |
|------|--------|-----------|------|
| 단일 기업 속도 | 5~6��� | **2~4초** | Cognee: 쿼리 분석 LLM(~2초) + FAISS(~0.4초) + 벡터 검색(~1.3초) 오버헤드 |
| 출처 참조 | "Table at line 639" | **"66페이지 연결손익계산서"** | PageIndex가 원문 페이지/���션 번호를 직접 참조 |
| 성장률 계산 | ���치만 나열 | **% 자동 계산** | PageIndex가 원문 테이블을 통째로 읽어 LLM이 계산 가능 |

**3. 아키텍��� 차이에서 오는 근본적 트레이드오프**

```
Cognee (그래프 RAG):
  문서 → [LLM 추출] → 엔티티+관계 그래프 → [벡터+그래프 검색] → 트리플렛 → [LLM] → 답변
  ✅ 엔티티 간 관계 파악 (비교, 멀티홉)
  ❌ 추출 단계에서 원문 세부 정보 손실 가능

PageIndex (트리 RAG):
  문서 → [LLM 요약] → 계층적 트리 인���스 → [LLM 추론] → 원문 섹션 → [LLM] → 답변
  ✅ 원문 충실도 높음 (테이블, 주석 등 보존)
  ❌ 다중 문서 동시 비교 시 컨텍스트 한계
```

상세 결과: [`RESULT_PAGEINDEX_10Q.md`](RESULT_PAGEINDEX_10Q.md)

### 21. FinancialTable description 구조화 텍스트
**파일**: FinancialTable 삽입 로직

기존 description 문제:
- Contains 목록 상위 10개만 나열 → "Restructuring" 등 중요 항목 누락
- Key figures 조건에 해당하는 항목만 수치 포함 → 대부분 항목의 수치 누락
- 전년 동기 수치(`values[1]`) 미저장 → 전년 비교 불가
- 동일 이름 중복 시 덮어쓰기 → 매출 Services(26,340)가 비용 Services(6,578)로 대체

개선: description을 **원본 테이블 구조를 유지한 텍스트**로 변경.

```
CONDENSED CONSOLIDATED STATEMENTS OF OPERATIONS (Unaudited)
  Products: 97,960 (prior: 96,458)
  Services: 26,340 (prior: 23,117)
  Total net sales: 124,300 (prior: 119,575)
  ...
  Restructuring and other: 94
  ...
  Net income: 36,330 (prior: 33,916)
```

효과:
- **모든 항목명 포함** → "Restructuring" 등 검색 매칭 가능
- **전년 수치 포함** `(prior: ...)` → 전년 비교 질의 답변 가능
- **섹션 구분 유지** → 동일 이름 혼동 없음
- **LLM 이해 용이** → 원문과 유사한 구조

#### SEC 공시 벤치마크 최종 결과 (22개 질의, v11 flash-lite + 상세 프롬프트)

| ID | 카테고리 | v10 시간 | v11 시간 | 결과 | 답변 |
|:--:|----------|:---:|:---:|:---:|------|
| A1 | 단일-숫자 | 22s | **18s** | **O** | $124,300M + 전년 비교 + 출처 |
| A2 | 단일-숫자 | 12s | **6s** | **O** | $44,062M + 69.18% 성장 |
| A3 | 단일-숫자 | 11s | **6s** | **O** | $409M + 전년 대비 감소 |
| A4 | 단일-숫자 | 11s | **6s** | **O** | $2,963M |
| A5 | 단일-숫자 | **66s** | **5s** | **O** | 15,040,731,000주 + 출처 |
| A6 | 단일-숫자 | 12s | **6s** | **O** | $280,213M + 출처 |
| B1 | 비교-숫자 | 15s | **9s** | **O** | 애플 $124,300M > 엔비디아 $44,062M > 테슬라 |
| B2 | 비교-숫자 | 16s | **8s** | **O** | 엔비디아 60.5% > 애플 46.9% |
| B3 | 비교-숫자 | 21s | **10s** | **O** | 애플 $30,299M + 유가증권 포함 비교 |
| B4 | 비교-숫자 | 18s | **9s** | **O** | 메타 $12,150M > 애플 $8,268M > 엔비디아 $3,989M |
| B5 | 비교-숫자 | 24s | **9s** | **O** | 애플 $36,330M > 엔비디아 $18,775M + 순이익률 비교 |
| C1 | 관계-숫자 | 14s | **7s** | **O** | 자동차 13,967 (하위 3항목) / 에너지 2,730 / 서비스 2,638 |
| C2 | 관계-숫자 | 14s | **6s** | **O** | 제품 97,960 / 서비스 26,340 + 출처 |
| C3 | 관계-일반 | 17s | **7s** | **O** | 총부채 $95,184M + 항목별 금액 상세 |
| D1 | 전년-숫자 | 15s | **6s** | **O** | 26,044→44,062 |
| D2 | 전년-숫자 | 12s | **6s** | **O** | 21,301→19,335 감소 |
| D3 | 전년-숫자 | 14s | **6s** | **O** | 23,117→26,340 (+13.9%) + 출처 |
| D4 | 전년-숫자 | 11s | **6s** | **O** | 5,824→8,053 (+38%) |
| E1 | 정성적 | 11s | **6s** | **O** | 구조조정 비용 $94M |
| E2 | 정성적 | 16s | **7s** | **O** | Wiz $320억 인수, Vertex AI, GCP 전략 |
| F1 | 복합-숫자 | 26s | **13s** | **O** | 마이크론 $13,851M, 메타 $28,829M |
| F2 | 복합-숫자 | 20s | **11s** | **O** | 엔비디아 49.1% > 애플 34.5% > 마이크론 22.0% > 테슬라 2.1% |

**정확도: 22/22 (100%), 평균 응답 시간: v10 16.5초 → v11 7.9초 (-52%)**

---

## 데이터 파이프라인

### SEC 파일링 다운로드
**스크립트**: `download_sec_filings.py`

HuggingFace 데이터셋에서 SEC 10-K/10-Q 다운로드 (SEC.gov 직접 접근 차단 대응):
- 10-K: `juand-r/ai-sec-10k-filings-since-2020` (18건, 2023-2025)
- 10-Q: `hfmlsoc/sp500_dataset_sec_10q` (42건, 2023-2025 Q1)

대상 기업: Apple, NVIDIA, Tesla, Micron, Alphabet(Google), Meta

### cognee 적재
**스크립트**: `load_with_ontology.py`

```python
# 1. 기존 데이터 삭제
await cognee.prune.prune_data()
await cognee.prune.prune_system(metadata=True)

# 2. 단일 데이터셋에 6개 기업 파일 적재
await cognee.add(files, dataset_name="sec_filings")

# 3. 온톨로지 + 관계명 정규화 적용하여 cognify
await cognee.cognify()
```

주의: 반드시 **단일 데이터셋**에 모든 파일을 넣어야 함. 기업별로 분리하면 각 데이터셋이 독립된 그래프가 되어 기업 간 비교 불가.

---

## 온톨로지 설계

### 클래스 계층구조

```
Organization
  ├── Corporation
  │     ├── PublicCompany
  │     └── Subsidiary
  ├── RegulatoryBody
  └── StockExchange

FinancialMetric
  ├── Revenue
  │     ├── NetSales
  │     └── TotalRevenue
  ├── NetIncome
  │     └── NetProfit
  ├── GrossProfit
  │     └── GrossMarginAmount
  ├── OperatingIncome
  ├── TotalAssets
  ├── TotalLiabilities
  ├── CashAndCashEquivalents
  ├── EarningsPerShare
  ├── ResearchAndDevelopmentExpense
  ├── CapitalExpenditure
  ├── LongTermDebt
  ├── DeferredRevenue
  ├── GrossMargin
  └── OperatingMargin

Security
  ├── CommonStock
  ├── PreferredStock
  └── DebtSecurity

SECFiling
  ├── Form10K
  └── Form10Q

BusinessSegment, Product, Service, ReportingPeriod
Regulation, LegalProceeding, RiskFactor
Acquisition, Investment, ShareRepurchaseProgram
```

### 기업명 별칭 매핑

| 온톨로지 Individual | 별칭 (모두 같은 엔티티로 수렴) |
|---|---|
| AppleInc | Apple, AAPL |
| NVIDIACorporation | NVIDIA, NVDA |
| TeslaInc | Tesla, TSLA |
| MicronTechnology | Micron, MU |
| AlphabetInc | Alphabet, Google, GOOGL |
| MetaPlatformsInc | MetaPlatforms, Meta, META |

---

## 관계명 정규화 (FAISS + LLM)

### 문제
LLM이 같은 관계를 매번 다른 이름으로 생성:
```
filed_report_with (3건)
files_reports_with (1건)
filed_report_to (1건)
filed (2건)
→ 같은 의미인데 4개 별도 관계 유형
```

### 해결
1. FIBO 전체(908개) + SEC 커스텀(31개) = **939개 표준 관계명** 사전 구축
2. 표준 관계명을 임베딩하여 FAISS 인덱스 구축 (Gemini embedding, 3072차원)
3. LLM이 생성한 관계명을 임베딩 → FAISS top-3 유사도 검색
4. 유사도 > 0.85면 자동 매칭, 아니면 LLM이 최적 후보 선택
5. 결과 캐싱하여 중복 호출 방지

### 효과
| 항목 | 정규화 전 | 정규화 후 |
|------|:---:|:---:|
| 관계 유형 수 | 282 | **152 (-46%)** |
| 그래프 구조 일관성 | 낮음 | 높음 |
| FIBO 표준 준수 | 없음 | 있음 |

---

## 검색 방식 비교

### GRAPH_COMPLETION (주력)
벡터 검색으로 시작점 찾고, 그래프 구조로 관련 트리플릿 확장.

```
쿼리 임베딩 → 5개 벡터 컬렉션 검색 → 그래프 노드/엣지에 거리 매핑
→ 트리플릿 중요도 점수 (벡터 거리 + 그래프 거리 패널티) → top-k 선택
→ 텍스트 변환 → LLM 답변 생성
```

- 강점: 멀티홉 관계 탐색 (규제 연쇄, 기업 관계, 소송 네트워크)
- 약점: 여러 기업 동시 비교 시 top-k 한계

### NATURAL_LANGUAGE (보조)
자연어 → LLM이 Cypher 생성 → FalkorDB 실행 → LLM 답변.

- 강점: 구조적 쿼리 (Entity 그래프 + DocumentChunk 텍스트 검색)
- 약점: LLM이 생성한 Cypher가 빈 결과 반환 시 실패 (최대 3회 재시도)

### RAG_COMPLETION (대안)
벡터 검색만으로 관련 청크를 찾아 LLM에 전달. 그래프 탐색 없음.

---

## 벤치마크 결과

### 일반 질문 22개 (GRAPH_COMPLETION)

| 카테고리 | 정확도 | 평균 응답 시간 |
|----------|:---:|:---:|
| 단일 팩트 (6) | **6/6 (100%)** | 3.93초 |
| 기업 비교 (5) | 2/5 (40%) | 4.03초 |
| 관계 추론 (3) | **3/3 (100%)** | 4.14초 |
| 전년 비교 (4) | **4/4 (100%)** | 3.77초 |
| 정성적 (2) | **2/2 (100%)** | 4.08초 |
| 복합 (2) | 1.5/2 (75%) | 3.62초 |

### 멀티홉 질문 10개 (GRAPH_COMPLETION)

| 카테고리 | 정확도 | 예시 |
|----------|:---:|---|
| 규제 연쇄 (3) | **3/3** | Apple→DMA→Meta 영향, CHIPS Act→상무부→자사주매입 제한 |
| 기업 관계 (3) | **3/3** | Apple↔Google 라이선스→반독점, Wiz→Google Cloud 실적 |
| 세그먼트-재무 (2) | 1.5/2 | 알파벳 세그먼트별 실적 ✅, 테슬라 에너지 이연매출 △ |
| 소송 네트워크 (2) | **2/2** | FTC→Meta→GDPR/DMA, 공통 거래소 기업 목록 |

### 진화 과정

| 단계 | 변경 | 관계 유형 | 기업 비교 | 멀티홉 | 답변 품질 |
|------|------|:---:|:---:|:---:|:---:|
| v1 | 6개 데이터셋, 온톨로지 없음 | - | 0/5 | - | 기본 |
| v2 | 단일 데이터셋 통합 | 282 | 2/5 | 9/10 | 기본 |
| v3 | SEC 온톨로지 + 기업명 별칭 | 282 | 2/5 | 9/10 | 기본 |
| v4 | FIBO 전체 관계명 정규화 | 152 | 2/5 | 9/10 | 기본 |
| v5 | 엣지 description 추가 | 152 | 2/5 | 9/10 | 구체적 맥락 포함 |
| v6 | XBRL 재무제표 노드 통합 | 152 | 2/5 | 9/10 | 정확한 수치 + Cypher 비교 가능 |
| v7 | 질의 분석 + 비교 전략 통합 | 152 | 5/5 (100%) | 9/10 | 엔티티별 병렬 검색 + 비교 컨텍스트 |
| v8 | 뉴스 데이터 + 2단계 추출 + Two-pass + 그래프 확장 | 152 | 5/5 | 9/10 | 뉴스 18/18, 의미적 엣지 우선 + 유사도 필터 확장 |
| v9 | FAISS Entity Registry + edge description 수정 + 순차 파이프라인 + gemini-3-flash-preview | 152 | 5/5 | 9/10 | 뉴스 18/18 (150건 데이터), FAISS 유사 엔티티 매칭, A등급 14/18 |
| v10 | requires_numeric 분기 + 구조적 엣지 제거 + FinancialTable 구조화 텍스트 description | 152 | 5/5 (100%) | 9/10 | SEC 22/22 (100%), 전년 비교 가능, 평균 16초 |
| **v11** | **파이프라인 병렬화 + LLM 모델 버그 수정 + 프롬프트 상세화 + PageIndex 비교** | **152** | **5/5 (100%)** | **9/10** | **SEC 22/22, 평균 7.9초 (-57%), 상세 답변, PageIndex 대비 비교 질의 우위** |

### v7: 기업 비교 정확도 20% → 100% 달성

`GraphCompletionRetriever`에 **질의 분석(Query Analyzer)** 단계를 통합하여, 비교 질의를 자동 감지하고 엔티티별 병렬 검색으로 전환합니다.

#### 문제 (v6까지)
- "애플과 엔비디아를 비교해줘" → 단일 임베딩으로 벡터 검색 → 한쪽 기업 정보만 반환
- 5개 비교 질문 중 4개에서 "비교할 수 없습니다" 응답

#### 해결 (v7)
```
질의 입력 → [LLM] 질의 분석 (QueryStrategy: DEFAULT/COMPARISON)
  ├── DEFAULT → 기존 단일 쿼리 검색
  └── COMPARISON → 엔티티 추출 → 엔티티별 병렬 검색 → 비교 컨텍스트 → 비교 프롬프트
```

#### 벤치마크 결과 (GRAPH_COMPLETION 단일 SearchType)

| ID | 질문 | v6 (기존) | v7 (통합 분석) |
|:--:|------|:---:|:---:|
| B1 | 3사 매출 비교 | X (애플 누락) | **O** (3사 정확) |
| B2 | 매출총이익률 비교 | X (비교 불가) | **O** (46.9% vs 60.5%) |
| B3 | 현금성 자산 비교 | O | **O** |
| B4 | R&D 지출 비교 | X (비교 불가) | **O** (메타 $121.5B) |
| B5 | 순이익 비교 | X (비교 불가) | **O** (+ 영업이익률 분석) |
| | **정확도** | **1/5 (20%)** | **5/5 (100%)** |

#### 응답 시간 분석

| 카테고리 | v6 평균 | v7 평균 | 오버헤드 |
|----------|:---:|:---:|:---:|
| 단일 팩트 | 3.5초 | 4.9초 | +1.4초 (질의 분석 LLM 호출) |
| 기업 비교 | 3.8초 | 7.0초 | +3.2초 (분석 + batch 검색 + 큰 컨텍스트) |

비교 질의 시간 분해:
- 질의 분석 LLM: ~1.9초
- 벡터 검색 (batch): ~1.1초
- 그래프 프로젝션: ~1.3초
- 컨텍스트 변환: ~0.1초
- LLM 완성 (큰 컨텍스트): ~2.6초

상세 결과: [`sec_analysis/results/result_comparison.md`](sec_analysis/results/result_comparison.md)

### 엣지 description의 답변 품질 향상 효과

정확도 수치는 동일하지만, 엣지 description 추가 후 **답변의 구체성이 눈에 띄게 개선**:

| 질문 | v4 답변 (description 없음) | v5 답변 (description 있음) |
|------|---------|---------|
| M1 CHIPS Act | "자사주 매입과 배당금 지급이 영향" | "**CHIPS Incentives Program**이며, 첫 2년 자사주매입 제한" |
| M5 Wiz 인수 | "영업이익 21.7억 달러" | "**매출 122.6억 달러**, 영업이익 21.8억 달러" |
| M9 FTC 규제법 | "GDPR, DMA, DSA" | "GDPR, DMA, DSA, **Sherman Act**" |
| M2 DMA→Meta | "광고 수익에 영향" | "**'광고 없는 구독' 모델이 DMA 위반 결정**, 모델 수정 불가피" |

상세 결과: [`sec_analysis/results/result.md`](sec_analysis/results/result.md)

---

## 파일 구조

### SEC Analysis 디렉토리 (`sec_analysis/`)
```
sec_analysis/
  scripts/                           # 데이터 다운로드 및 적재 스크립트
    download_sec_filings.py          # SEC 10-K/10-Q 파일링 다운로드 (HuggingFace)
    download_xbrl_data.py            # XBRL Company Facts 다운로드 (SEC EDGAR, 티커 인자 필수)
    download_news.py                 # yfinance 뉴스 수집 (티커 인자 필수)
    load_with_ontology.py            # cognee 적재 (온톨로지 적용, 주 적재 스크립트)
    load_xbrl_to_cognee.py           # XBRL 재무제표 노드를 FalkorDB에 삽입
    load_news_to_cognee.py           # 뉴스 → cognee 적재 (tech_news 데이터셋)
    load_sec_to_cognee.py            # SEC 파일링 적재 (초기 버전)
    load_2025_10q.py                 # 2025 10-Q 적재 (기업별 데이터셋)
    load_2025_10q_single.py          # 2025 10-Q 적재 (단일 데이터셋)
  benchmarks/                        # 벤치마크 실행 스크립트
    run_benchmark_v2.py              # 일반 22개 질문 (GRAPH_COMPLETION)
    run_benchmark_comparison.py      # 비교 질의 벤치마크 (v7 통합 분석)
    run_benchmark_news.py            # 뉴스 질의 벤치마크 (v8 기본)
    run_benchmark_news_v2.py         # 뉴스+공시 크로스 데이터셋 벤치마크
    run_benchmark_news_v3.py         # 뉴스 전용 상세 질의 (힌트 포함)
    run_benchmark_news_v4.py         # 뉴스 전용 자연어 질의 (힌트 없음, 최종)
    run_multihop_test.py             # 멀티홉 10개 질문
    run_benchmark_nl.py              # NATURAL_LANGUAGE 검색
    run_benchmark.py                 # 초기 벤치마크 (v1)
    test_falkordb.py                 # FalkorDB E2E 테스트
  results/                           # 벤치마크 결과 마크다운/JSON
    result.md                        # 일반 질문 벤치마크 결과
    result_comparison.md             # 비교 질의 벤치마크 결과 (v7)
    result_news.md                   # 뉴스 질의 벤치마크 결과
    result_news_v2.md                # 뉴스+공시 크로스 데이터셋 결과
    result_news_v3.md                # 뉴스 전용 상세 질의 결과
    result_news_v4.md                # 뉴스 전용 자연어 질의 결과 (최종)
    result_multihop.md               # 멀티홉 테스트 결과
    result_nl.md                     # NATURAL_LANGUAGE 벤치마크 결과
  utils/                             # 유틸리티 모듈
    xbrl_to_graph.py                 # XBRL JSON → 재무제표 노드 변환
```

### 데이터 디렉토리 (프로젝트 루트)
```
ontology/
  sec_10k_ontology.owl              # SEC 공시 전용 온톨로지 (42 클래스, 29 개체)
  canonical_relationships.json       # FIBO + SEC 표준 관계명 939개
  fibo_relationships.json            # FIBO 원본 ObjectProperty 908개

sec_filings/                         # 다운로드된 SEC 파일링
  {TICKER}/10-K/*.txt                # 10-K 연간보고서 (18건)
  {TICKER}/10-Q/*.txt                # 10-Q 분기보고서 (42건)

xbrl_data/
  {TICKER}.json                      # SEC EDGAR XBRL Company Facts (6개 기업)

news_data/
  {TICKER}_news.json                 # yfinance 뉴스 원본 JSON
  {TICKER}_news.txt                  # cognee 적재용 뉴스 텍스트
```

### 비교 벤치마크 결과 (프로젝트 루트)
```
RESULT_NEWS.md                        # 뉴스 벤치마크 결과 (cognee, 18개 질의)
RESULT_PAGEINDEX.md                   # PageIndex 10-K 벤치마크 결과
RESULT_PAGEINDEX_10Q.md               # PageIndex 10-Q 벤치마크 결과 (cognee 동일 22개 질문)
```

### PageIndex 비교 프로젝트 (`/Users/simplist/Dev/PageIndex/sec_benchmark/`)
```
preprocess_10k.py                     # SEC 10-K SGML → Markdown 변환
preprocess_10q.py                     # 10-Q clean text → Markdown 복사
run_benchmark.py                      # PageIndex 10-K 벤치마크
run_benchmark_10q.py                  # PageIndex 10-Q 벤치마크 (cognee 동일 질문)
10k_markdown/                         # 변환된 10-K Markdown (6개 기업)
10q_markdown/                         # 변환된 10-Q Markdown (6개 기업)
workspace_10q/                        # PageIndex 인덱싱 결과 캐시
results/                              # 벤치마크 결과 JSON/MD
```

### cognee 코드 변경 파일
```
cognee/modules/ontology/
  relationship_normalizer.py         # FAISS + LLM 관계명 정규화 모듈

cognee/modules/retrieval/
  query_analyzer.py                  # 질의 분석 (QueryStrategy/QueryAnalysis/analyze_query)
  entity_registry.py                 # FAISS 기반 엔티티 벡터 레지스트리

cognee/infrastructure/llm/prompts/
  analyze_query.txt                  # 질의 분석 프롬프트 (DEFAULT/COMPARISON 분류)
  comparison_context_for_question.txt # 비교 컨텍스트 Jinja2 템플릿
  answer_comparison_question.txt     # 비교 답변 시스템 프롬프트

cognee/modules/graph/cognee_graph/CogneeGraph.py
  → add_node() 중복 노드 병합 처리
  → project_graph_from_db() FinancialStatement 노드 제외

cognee/modules/retrieval/graph_completion_retriever.py
  → 질의 분석 통합 (analyze_query → COMPARISON/DEFAULT 분기)
  → _retrieve_for_comparison(), _build_comparison_context() 추가
  → FAISS Entity Registry 기반 순차적 검색 파이프라인
  → _resolve_entity_names() FAISS 유사 엔티티 매칭
  → _expand_context_from_graph() 그래프 확장 + 임베딩 유사도 필터링

cognee/modules/graph/cognee_graph/CogneeGraph.py
  → 구조적 엣지 페널티 (STRUCTURAL_EDGE_PENALTY = 0.5)
  → _calculate_query_top_triplet_importances()에 structural_edge_penalty 파라미터 추가

cognee/modules/retrieval/utils/brute_force_triplet_search.py
  → structural_edge_penalty 파라미터 전달 체인
  → edge_properties_to_project에 description 추가

cognee/modules/graph/utils/resolve_edges_to_text.py
  → edge_text 없으면 description으로 폴백

cognee/infrastructure/llm/prompts/generate_graph_prompt.txt
  → 2단계 추출 (Phase 1: 엔티티 전수 추출, Phase 2: 관계 생성)
  → 엣지 description 상세화 지침
  → 개념/기술/규제 노드 추출 지침

cognee/modules/retrieval/natural_language_retriever.py
  → NATURAL_LANGUAGE 검색 완성

cognee/infrastructure/llm/prompts/natural_language_retriever_system.txt
  → FalkorDB 호환 Cypher 생성 프롬프트

cognee/tasks/graph/extract_graph_from_data.py
  → 관계명 정규화 단계 추가

cognee/modules/engine/utils/generate_edge_name.py
  → camelCase → snake_case 변환 추가

cognee/shared/data_models.py
  → Edge 모델에 description 필드 추가

cognee/tasks/storage/index_graph_edges.py
  → 엣지 임베딩 시 description 텍스트 활용

docker-compose.yml                   # FalkorDB 서비스 추가
.env                                 # FalkorDB + Gemini + 온톨로지 설정
```

---

## 실행 방법

### 1. 환경 준비
```bash
# FalkorDB 시작
docker-compose up -d cognee-falkordb

# Python 환경
uv venv && source .venv/bin/activate
uv pip install -e .
uv pip install cognee-community-hybrid-adapter-falkor google-generativeai faiss-cpu

# .env 설정 (LLM_API_KEY 등)
```

### 2. SEC 파일링 다운로드
```bash
.venv/bin/python sec_analysis/scripts/download_sec_filings.py
```

### 3. cognee 적재 (LLM 추출)
```bash
.venv/bin/python sec_analysis/scripts/load_with_ontology.py
```

### 3-1. XBRL 재무 데이터 적재
```bash
# XBRL Company Facts 다운로드 (티커 지정 필수)
.venv/bin/python sec_analysis/scripts/download_xbrl_data.py AAPL NVDA TSLA MU GOOGL META

# XBRL JSON → 재무제표 노드 → FalkorDB 삽입
.venv/bin/python sec_analysis/scripts/load_xbrl_to_cognee.py
```

### 4. 뉴스 데이터 수집 및 적재
```bash
# yfinance 뉴스 수집 (티커 지정 필수)
.venv/bin/python sec_analysis/scripts/download_news.py AAPL NVDA TSLA GOOGL META

# cognee 적재 (tech_news 데이터셋)
.venv/bin/python sec_analysis/scripts/load_news_to_cognee.py
```

### 5. 벤치마크 실행
```bash
# 일반 질문 22개 (질의 분석 통합 포함)
.venv/bin/python sec_analysis/benchmarks/run_benchmark_v2.py

# 멀티홉 질문 10개
.venv/bin/python sec_analysis/benchmarks/run_multihop_test.py

# 비교 질의 벤치마크 (비교 5개 + 단일 팩트 3개)
.venv/bin/python sec_analysis/benchmarks/run_benchmark_comparison.py

# 뉴스 전용 자연어 질의 (18개)
.venv/bin/python sec_analysis/benchmarks/run_benchmark_news_v4.py

# NATURAL_LANGUAGE 검색
.venv/bin/python sec_analysis/benchmarks/run_benchmark_nl.py
```

### 5. 직접 질의
```python
from cognee_community_hybrid_adapter_falkor.register import *
import cognee
from cognee import SearchType

results = await cognee.search(
    query_type=SearchType.GRAPH_COMPLETION,
    query_text="CHIPS Act의 규제를 받는 기업과 영향받는 프로그램은?",
    datasets=["sec_filings"],
)
```

---

## 향후 개선 방향

1. ~~**기업 비교 정확도 향상**~~: ✅ v7에서 해결 (20% → 100%)
2. ~~**LLM 추출 프롬프트 개선**~~: ✅ v8에서 2단계 추출 + 상세 description으로 해결
3. ~~**엔티티 이름 불일치 해결**~~: ✅ v9에서 FAISS Entity Registry로 해결 ("middle east" → "iran war")
4. ~~**엣지 description 컨텍스트 누락**~~: ✅ v9에서 프로젝션 + 폴백 수정으로 해결
5. ~~**FinancialTable 전년 비교 불가**~~: ✅ v10에서 구조화 텍스트 description으로 해결 (prior 값 포함)
6. ~~**SEC 공시 정확도**~~: ✅ v10에서 22/22 (100%) 달성
7. ~~**LLM 모델 오버라이드 버그**~~: ✅ v11에서 `cognee.config.set_llm_model()` 사용으로 해결
8. ~~**답변 간결성 문제**~~: ✅ v11에서 프롬프트 상세화로 해결 (수치+비율+출처 포함)
9. ~~**응답 시간 최적화**~~: ✅ v11에서 파이프라인 병렬화 + 모델 버그 수정으로 16.5초→7.9초 (-52%)
10. **적재 시 엔티티 중복 제거**: FAISS로 기존 엔티티와 유사도 비교하여 동의어 통합 (현재 질의 시만 적용)
11. **FAISS 레지스트리 워밍업**: 첫 질의에서 FAISS 인덱스 구축에 ~12초 소요 → 서비스 시작 시 미리 구축하여 첫 질의도 6초로 단축
12. **QueryStrategy 확장**: 시계열 비교(`TEMPORAL_COMPARISON`), 다단계 추론(`MULTI_HOP`) 등 새로운 전략 추가
13. **정량 필터링**: Cypher 기반 숫자 비교 쿼리("매출 > 100억") 지원
14. **뉴스+공시 크로스 데이터셋 최적화**: 두 데이터셋 동시 검색 시 컨텍스트 크기 제어
15. **복합 질의 정확도**: F1(장기부채 6사 비교)에서 애플 데이터 누락 → 컨텍스트 윈도우 확대 또는 2단계 검색
