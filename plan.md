# FalkorDB 백엔드 연동 계획

Cognee의 기본 그래프 DB(Kuzu)와 벡터 DB(LanceDB)를 **FalkorDB 하나로 통합**(하이브리드 모드)하는 구현 계획.

## 전제 조건 (확인 완료)

- ✅ 기존 데이터 없음 → 새로 시작
- ✅ Python 3.12 → FalkorDB 어댑터 호환 (3.11+ 필요)
- ✅ 관계형 DB → SQLite 유지
- ✅ FalkorDB → docker-compose에 서비스 추가
- ⚠️ 기존 FalkorDB(mirofish-falkordb)가 포트 `6379`/`3001`을 사용 중 → cognee용은 `16379`/`13000`으로 분리

## 아키텍처 변경

```
기존:  Kuzu (그래프) + LanceDB (벡터) → 파일 기반, 분리 운영
변경:  FalkorDB (그래프 + 벡터) → Docker 컨테이너, 하이브리드 운영
```

---

## Phase 1: docker-compose.yml에 FalkorDB 서비스 추가

`docker-compose.yml`에 다음 서비스를 추가:

```yaml
  cognee-falkordb:
    image: falkordb/falkordb:edge
    container_name: cognee-falkordb
    restart: always
    profiles:
      - falkordb
    ports:
      - "16379:6379"   # 기존 FalkorDB(6379)와 충돌 방지
      - "13000:3000"   # FalkorDB 웹 UI
    networks:
      - cognee-network
    volumes:
      - cognee_falkordb_data:/data
```

`volumes:` 섹션에 추가:

```yaml
  cognee_falkordb_data:
```

### 실행 방법

```bash
docker compose --profile falkordb up -d
```

### 포트 매핑

| 포트 | 용도 | 비고 |
|------|------|------|
| `16379` (호스트) → `6379` (컨테이너) | Redis 프로토콜 (데이터 I/O) | 기존 mirofish-falkordb의 6379와 충돌 방지 |
| `13000` (호스트) → `3000` (컨테이너) | FalkorDB 웹 UI | http://localhost:13000 에서 접근 |

---

## Phase 2: 커뮤니티 어댑터 설치

```bash
uv pip install cognee-community-hybrid-adapter-falkor
```

- 패키지: `cognee-community-hybrid-adapter-falkor==0.2.4`
- 의존성: `falkordb >= 1.0.9, < 2.0.0` (자동 설치)

---

## Phase 3: `.env` 파일 생성

`.env.example`을 기반으로 `.env` 파일 생성:

```bash
# ============================================
# 🧠 LLM 설정 (필수)
# ============================================
LLM_API_KEY="sk-your-openai-api-key"
LLM_MODEL="openai/gpt-4o-mini"
LLM_PROVIDER="openai"

# ============================================
# 🕸️ 그래프 DB → FalkorDB (Docker)
# ============================================
GRAPH_DATABASE_PROVIDER="falkor"
GRAPH_DATABASE_URL="localhost"
GRAPH_DATABASE_PORT="16379"
GRAPH_DATASET_DATABASE_HANDLER="falkor_graph_local"

# ============================================
# 📐 벡터 DB → FalkorDB (하이브리드)
# ============================================
VECTOR_DB_PROVIDER="falkor"
VECTOR_DB_URL="localhost"
VECTOR_DB_PORT="16379"
VECTOR_DB_KEY=""
VECTOR_DATASET_DATABASE_HANDLER="falkor_vector_local"

# ============================================
# 🗄️ 관계형 DB (기본 SQLite 유지)
# ============================================
DB_PROVIDER="sqlite"
DB_NAME=cognee_db
```

---

## Phase 4: 어댑터 등록 코드

cognee를 사용하는 Python 코드의 **최상단**에 어댑터 등록 import 추가:

```python
# ⚠️ 반드시 cognee import/사용 전에 실행
from cognee_community_hybrid_adapter_falkor import register
```

이 import만으로 FalkorDB 어댑터가 cognee의 내부 레지스트리에 자동 등록됨:
- `supported_databases` → FalkorDB 그래프 어댑터
- `supported_dataset_database_handlers` → `falkor_graph_local`, `falkor_vector_local`

### CLI 사용 시

CLI에서 바로 쓸 때는 `.env` 설정만으로 동작하되, 어댑터 등록을 위해 별도 스크립트나 cognee 초기화 커스터마이징이 필요할 수 있음.

---

## Phase 5: 검증 테스트

### 5-1. 인프라 확인

```bash
# FalkorDB Docker 컨테이너 상태
docker ps | grep cognee-falkordb

# 연결 확인
redis-cli -p 16379 PING
# 응답: PONG

# 웹 UI 접근
# 브라우저: http://localhost:13000
```

### 5-2. E2E 파이프라인 테스트

```python
import asyncio
from cognee_community_hybrid_adapter_falkor import register
from cognee import add, cognify, search, SearchType

async def test():
    await add("FalkorDB is a high-performance hybrid graph database.")
    await cognify()
    results = await search(
        query_type=SearchType.GRAPH_COMPLETION,
        query_text="What is FalkorDB?"
    )
    print(f"Search returned {len(results)} results")
    for r in results:
        print(r)

asyncio.run(test())
```

### 5-3. 기존 단위 테스트

```bash
uv run pytest cognee/tests/unit/ -v
```

---

## 파일 변경 요약

| 파일 | 작업 | 내용 |
|------|------|------|
| `docker-compose.yml` | 수정 | `cognee-falkordb` 서비스 + 볼륨 추가 |
| `.env` | 신규 생성 | LLM + FalkorDB + SQLite 설정 |
| (테스트 스크립트) | 신규 | E2E 검증 코드 |

## 주의사항

1. **기존 mirofish-falkordb 건드리지 않음** — 별도 컨테이너(`cognee-falkordb`)로 포트 `16379`/`13000` 사용
2. **어댑터 등록 필수** — `from cognee_community_hybrid_adapter_falkor import register`가 cognee 사용 전에 실행되어야 함
3. **임베딩 차원 주의** — FalkorDB 전환 후 `EMBEDDING_DIMENSIONS` 값이 사용 중인 임베딩 모델과 일치해야 함 (OpenAI text-embedding-3-large = 3072)
