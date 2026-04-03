# FalkorDB + Cognee 벤치마크 결과 (v3 - NATURAL_LANGUAGE (Cypher))

## 테스트 환경
- **Graph + Vector DB**: FalkorDB (Docker, port 16379)
- **LLM**: Gemini gemini-3.1-flash-lite-preview
- **Embedding**: Gemini gemini-embedding-001
- **데이터**: 6개 기업 × 2025 Q1 10-Q → **단일 데이터셋** (sec_filings)
- **검색 방식**: NATURAL_LANGUAGE

## 요약
- **총 질문 수**: 22
- **총 소요 시간**: 88.6초
- **평균 응답 시간**: 4.03초/질문
- **에러**: 0건

## 카테고리별 응답 시간

| 카테고리 | 문항 수 | 평균 | 최소 | 최대 |
|----------|---------|------|------|------|
| 단일 팩트 | 6 | 3.76초 | 2.91초 | 5.03초 |
| 기업 비교 | 5 | 3.81초 | 3.30초 | 5.26초 |
| 관계 추론 | 3 | 3.51초 | 3.38초 | 3.62초 |
| 전년 비교 | 4 | 4.80초 | 3.18초 | 7.61초 |
| 정성적 | 2 | 4.30초 | 3.41초 | 5.19초 |
| 복합 | 2 | 4.35초 | 3.25초 | 5.45초 |

## 상세 결과

### 단일 팩트

**[A1] 애플의 2025 회계연도 1분기 총 매출은 얼마인가?**
- 기대값: $124,300M
- 응답 시간: 2.91초
- Cypher (1차): `MATCH (c:DocumentChunk) WHERE c.text CONTAINS 'Apple' AND c.text CONTAINS '2025' AND c.text CONTAINS 'first quarter' AND c.text CONTAINS 'revenue' RETURN c.text LIMIT 5`
- 결과: 1차에서 결과 반환되었으나 메타 데이터가 매칭됨
- 답변: 제공된 문서에는 메타(Meta)의 재무 결과가 포함되어 있으며, 애플(Apple)의 2025 회계연도 1분기 매출 정보는 포함되어 있지 않습니다.

**[A2] 엔비디아의 2025년 4월 27일 마감 분기 매출은 얼마인가?**
- 기대값: $44,062M
- 응답 시간: 3.23초
- Cypher (1차 ✅): `MATCH (c:DocumentChunk) WHERE c.text CONTAINS 'NVIDIA' AND c.text CONTAINS 'revenue' AND c.text CONTAINS 'April 27, 2025' RETURN c.text LIMIT 5`
- 답변: 엔비디아의 2025년 4월 27일 마감 분기 매출은 440억 6,200만 달러($44,062 million)입니다.

**[A3] 테슬라의 2025년 1분기 보통주주 귀속 순이익은 얼마인가?**
- 기대값: $409M
- 응답 시간: 3.02초
- Cypher (1차 ✅): `MATCH (c:DocumentChunk) WHERE c.text CONTAINS 'Tesla' AND c.text CONTAINS '2025' AND c.text CONTAINS 'net income' AND c.text CONTAINS 'common stockholders' RETURN c.text LIMIT 5`
- 답변: 테슬라의 2025년 1분기 보통주주 귀속 순이익은 4억 900만 달러입니다.

**[A4] 마이크론의 2025년 2월 27일 마감 분기 매출총이익은 얼마인가?**
- 기대값: $2,963M
- 응답 시간: 5.02초
- Cypher (1차 ❌): `MATCH (c:DocumentChunk) WHERE c.text CONTAINS 'Micron' AND c.text CONTAINS 'February 27, 2025' AND c.text CONTAINS 'gross profit' RETURN c.text LIMIT 5`
- Cypher (2차 ❌): `MATCH (c:DocumentChunk) WHERE c.text CONTAINS 'Micron' AND c.text CONTAINS 'February 27, 2025' AND (c.text CONTAINS 'gross profit' OR c.text CONTAINS 'Gross profit') RETURN c.text LIMIT 5`
- Cypher (3차 ❌): `MATCH (c:DocumentChunk) WHERE c.text CONTAINS 'Micron' AND (c.text CONTAINS 'gross profit' OR c.text CONTAINS 'Gross profit') AND (c.text CONTAINS 'February 27, 2025' OR c.text CONTAINS 'Feb. 27, 2025') RETURN c.text LIMIT 10`
- 답변: No results found from the knowledge graph query.

**[A5] 2025년 1월 17일 기준 애플의 보통주 발행주식수는 얼마인가?**
- 기대값: 15,022,073,000주
- 응답 시간: 3.33초
- Cypher (1차 ✅): `MATCH (c:DocumentChunk) WHERE c.text CONTAINS 'Apple' AND c.text CONTAINS 'common stock' AND c.text CONTAINS 'outstanding' RETURN c.text LIMIT 5`
- 답변: 2025년 1월 17일 기준 애플의 보통주 발행주식수는 15,022,073,000주입니다.

**[A6] 2025년 3월 31일 기준 메타의 총자산은 얼마인가?**
- 기대값: $280,213M
- 응답 시간: 5.03초
- Cypher (1차 ❌): `MATCH (n:Entity)-[r:has_total_assets]->(m:Entity) WHERE n.name = 'meta platforms, inc.' AND m.name CONTAINS '2025' RETURN n.name, m.name AS total_assets LIMIT 10`
- Cypher (2차 ❌): `MATCH (c:DocumentChunk) WHERE c.text CONTAINS 'Meta' AND c.text CONTAINS 'total assets' AND c.text CONTAINS '2025' RETURN c.text LIMIT 5`
- Cypher (3차 ❌): `MATCH (c:DocumentChunk) WHERE c.text CONTAINS 'Meta' AND c.text CONTAINS 'total assets' AND c.text CONTAINS 'March 31, 2025' RETURN c.text LIMIT 5`
- 답변: No results found from the knowledge graph query.

### 기업 비교

**[B1] 애플, 엔비디아, 테슬라 중 최근 분기 매출이 가장 높은 기업은?**
- 기대값: 애플 ($124,300M)
- 응답 시간: 3.3초
- Cypher (1차 ✅): `MATCH (n:Entity)-[r:generated_total_revenue|reported_financials_for]->(m:Entity) WHERE n.name IN ['apple inc.', 'nvidia corporation', 'tesla, inc.'] RETURN n.name, m.name ORDER BY m.name DESC LIMIT 10`
- 답변: 애플(Apple Inc.)

**[B2] 애플과 엔비디아의 매출총이익률을 비교하면 어느 쪽이 더 높은가?**
- 기대값: 엔비디아 (~60.5%) > 애플 (~46.9%)
- 응답 시간: 3.33초
- Cypher (1차 ✅): `MATCH (c:DocumentChunk) WHERE (c.text CONTAINS 'Apple' OR c.text CONTAINS 'NVIDIA') AND c.text CONTAINS 'gross margin' RETURN c.text LIMIT 10`
- 답변: 제공된 문서에 따르면 엔비디아의 매출총이익률은 2026 회계연도 1분기 기준 60.5%이며, 애플은 2025 회계연도 1분기(Q1 2025) 기준 46.9%입니다. 따라서 엔비디아의 매출총이익률이 더 높습니다.

**[B3] 애플, 테슬라, 메타 중 현금 및 현금성 자산이 가장 많은 기업은?**
- 기대값: 애플 ($30,299M)
- 응답 시간: 3.73초
- Cypher (1차 ✅ 부분): `MATCH (n:Entity)-[r]->(m:Entity) WHERE n.name IN ['apple inc.', 'tesla, inc.', 'meta platforms, inc.'] AND (m.name CONTAINS 'cash' OR m.name CONTAINS 'cash and cash equivalents') RETURN n.name, m.name, m.description LIMIT 10`
- 답변: 제공된 문맥에는 애플과 테슬라의 정보가 없으며, 메타의 정보만 포함되어 있어 비교가 불가능합니다.

**[B4] 애플, 엔비디아, 메타 중 R&D 지출이 가장 큰 기업은?**
- 기대값: 메타 ($12,150M)
- 응답 시간: 5.26초
- Cypher (1차 ❌): `MATCH (n:Entity)-[r]->(m:Entity) WHERE n.name IN ['apple inc.', 'nvidia corporation', 'meta platforms, inc.'] AND (toLower(m.name) CONTAINS 'r&d' OR toLower(m.name) CONTAINS 'research and development') RETURN n.name, m.name, m.description LIMIT 10`
- Cypher (2차 ✅): `MATCH (c:DocumentChunk) WHERE (c.text CONTAINS 'Apple' OR c.text CONTAINS 'NVIDIA' OR c.text CONTAINS 'Meta') AND (c.text CONTAINS 'research and development' OR c.text CONTAINS 'R&D') RETURN c.text LIMIT 20`
- 답변: 제공된 문서에는 애플(Apple)과 엔비디아(NVIDIA)의 연구개발(R&D) 지출액만 명시되어 있습니다. 해당 기간 애플의 R&D 비용은 82억 6,800만 달러, 엔비디아는 39억 8,900만 달러이며, 메타(Meta)의 R&D 지출액은 제공된 문맥에서 확인할 수 없습니다.

**[B5] 엔비디아와 애플의 순이익을 비교하면 어느 쪽이 더 수익성이 높은가?**
- 기대값: 애플 ($36,330M) > 엔비디아 ($18,775M)
- 응답 시간: 3.44초
- Cypher (1차 ❌): `MATCH (n:Entity)-[r:reported_net_income]->(m:Entity) WHERE n.name IN ['nvidia corporation', 'apple inc.'] RETURN n.name, m.name AS net_income_value LIMIT 10`
- 결과: Entity 그래프에 net_income 관계가 없어서 빈 결과. DocumentChunk 폴백 없이 3회 소진
- 답변: 제공된 정보에는 엔비디아와 애플의 순이익 수치가 포함되어 있지 않아 두 기업의 수익성을 직접 비교할 수 없습니다.

### 관계 추론

**[C1] 테슬라의 매출 세그먼트별 2025년 1분기 기여액은 각각 얼마인가?**
- 기대값: 자동차 $13,967M, 에너지 $2,730M, 서비스 $2,638M
- 응답 시간: 3.38초
- Cypher (1차 ✅): `MATCH (c:DocumentChunk) WHERE c.text CONTAINS 'Tesla' AND c.text CONTAINS '2025' AND c.text CONTAINS 'revenue' AND c.text CONTAINS 'segment' RETURN c.text LIMIT 10`
- 답변: 2025년 1분기 테슬라의 매출 세그먼트별 기여액은 다음과 같습니다: 자동차(Automotive) 부문 166억 500만 달러, 에너지 생성 및 저장(Energy generation and storage) 부문 27억 3,000만 달러입니다.

**[C2] 애플의 2025 회계연도 1분기 제품 매출과 서비스 매출은 각각 얼마인가?**
- 기대값: 제품 $97,960M, 서비스 $26,340M
- 응답 시간: 3.62초
- Cypher (1차 ✅): `MATCH (c:DocumentChunk) WHERE c.text CONTAINS '2025' AND c.text CONTAINS 'Apple' AND (c.text CONTAINS 'Products' OR c.text CONTAINS 'Services') AND c.text CONTAINS 'net sales' RETURN c.text LIMIT 10`
- 답변: 애플의 2025 회계연도 1분기(2024년 12월 28일 마감) 제품 매출은 979억 6,000만 달러, 서비스 매출은 263억 4,000만 달러입니다.

**[C3] 2025년 3월 31일 기준 메타의 주요 부채 항목은 무엇인가?**
- 기대값: 유동부채 $33,890M, 장기채무 $28,829M, 운영리스 $18,714M 등
- 응답 시간: 3.52초
- Cypher (1차 ✅): `MATCH (c:DocumentChunk) WHERE c.text CONTAINS 'Meta' AND c.text CONTAINS 'liabilities' AND c.text CONTAINS 'March 31, 2025' RETURN c.text LIMIT 10`
- 답변: 2025년 3월 31일 기준 메타의 주요 부채 항목으로는 장기 부채(Long-term debt) 288.3억 달러, 미지급 임대료 및 계약 약정(Lease and contractual commitments), 그리고 불확실한 세금 포지션과 관련된 장기 소득세 부채(Long-term income taxes) 109.2억 달러 등이 있습니다.

### 전년 비교

**[D1] 엔비디아의 매출은 전년 동기 대비 어떻게 변했는가?**
- 기대값: $26,044M → $44,062M, +69% 성장
- 응답 시간: 7.61초
- Cypher (1차 ❌): `MATCH (n:Entity {name: 'nvidia corporation'})-[r:revenue_increased|revenue_decreased]->(m:Entity) RETURN n.name, type(r), m.name LIMIT 10`
- Cypher (2차 ❌): `MATCH (c:DocumentChunk) WHERE c.text CONTAINS 'NVIDIA' AND c.text CONTAINS 'revenue' AND c.text CONTAINS 'year-over-year' RETURN c.text LIMIT 5`
- Cypher (3차 ✅): `MATCH (c:DocumentChunk) WHERE c.text CONTAINS 'NVIDIA' AND c.text CONTAINS 'revenue' AND c.text CONTAINS 'increase' RETURN c.text LIMIT 5`
- 답변: 엔비디아의 매출은 전년 동기 대비 69% 증가했습니다.

**[D2] 테슬라의 총매출은 2024년 1분기 대비 증가했는가 감소했는가?**
- 기대값: $21,301M → $19,335M, 감소
- 응답 시간: 3.49초
- Cypher (1차 ✅): `MATCH (c:DocumentChunk) WHERE c.text CONTAINS 'Tesla' AND (c.text CONTAINS 'revenue' OR c.text CONTAINS 'total net sales') AND c.text CONTAINS '2024' RETURN c.text LIMIT 10`
- 답변: 감소했습니다.

**[D3] 애플의 서비스 매출은 전년 동기 대비 얼마나 성장했는가?**
- 기대값: $23,117M → $26,340M, +14% 성장
- 응답 시간: 3.18초
- Cypher (1차 ❌): `MATCH (c:DocumentChunk) WHERE c.text CONTAINS 'Services' AND c.text CONTAINS 'revenue' AND c.text CONTAINS 'year-over-year' RETURN c.text LIMIT 5`
- 결과: 3회 모두 적절한 텍스트 미검색
- 답변: 제공된 문서에는 애플의 서비스 매출 성장률에 대한 정보가 없습니다.

**[D4] 마이크론의 매출은 전년 동기 대비 개선되었는가?**
- 기대값: $5,824M → $8,053M, +38% 성장
- 응답 시간: 4.91초
- Cypher (1차 ❌): `MATCH (n:Entity)-[r:revenue_increased|revenue_decreased]->(m:Entity) WHERE n.name = 'micron technology, inc.' RETURN n.name, type(r), m.name LIMIT 10`
- Cypher (2차 ❌): `MATCH (c:DocumentChunk) WHERE c.text CONTAINS 'Micron' AND (c.text CONTAINS 'revenue' OR c.text CONTAINS 'net sales') AND (c.text CONTAINS 'increased' OR c.text CONTAINS 'improved' OR c.text CONTAINS 'higher') RETURN c.text LIMIT 5`
- 결과: Entity 그래프에서 revenue 관계 없음, DocumentChunk 키워드 매칭 실패
- 답변: 제공된 문서에는 마이크론(Micron)의 매출이 전년 동기 대비 개선되었는지에 대한 명확한 수치나 비교 정보가 포함되어 있지 않습니다.

### 정성적

**[E1] 테슬라가 2025년 1분기에 보고한 구조조정 비용은 얼마인가?**
- 기대값: $94M
- 응답 시간: 5.19초
- Cypher (1차 ❌): `MATCH (c:DocumentChunk) WHERE c.text CONTAINS 'Tesla' AND c.text CONTAINS '2025' AND c.text CONTAINS 'first quarter' AND (c.text CONTAINS 'restructuring' OR c.text CONTAINS 'restructuring charges') RETURN c.text LIMIT 5`
- Cypher (2차 ❌): `MATCH (c:DocumentChunk) WHERE c.text CONTAINS 'Tesla' AND c.text CONTAINS '2025' AND c.text CONTAINS 'first quarter' AND c.text CONTAINS 'restructuring' RETURN c.text LIMIT 5`
- Cypher (3차 ❌): `MATCH (c:DocumentChunk) WHERE c.text CONTAINS 'Tesla' AND c.text CONTAINS '2025' AND c.text CONTAINS 'restructuring' RETURN c.text LIMIT 10`
- 답변: No results found from the knowledge graph query.

**[E2] 알파벳(구글)의 AI 투자 및 자본지출 계획은 무엇인가?**
- 기대값: AI 인프라를 위한 자본지출 증가 예상
- 응답 시간: 3.41초
- Cypher (1차 ✅): `MATCH (c:DocumentChunk) WHERE (c.text CONTAINS 'alphabet' OR c.text CONTAINS 'Google') AND (c.text CONTAINS 'AI' OR c.text CONTAINS 'artificial intelligence') AND (c.text CONTAINS 'capital expenditure' OR c.text CONTAINS 'investment' OR c.text CONTAINS 'Capex') RETURN c.text LIMIT 10`
- 답변: 알파벳은 사업 성장과 장기적 이니셔티브, 특히 인공지능(AI) 제품 및 서비스를 지원하기 위해 기술 인프라 투자를 늘릴 계획입니다. 2025년 1분기 중 자본지출은 172억 달러를 기록했으며, 향후 기술 인프라(서버, 네트워크 장비, 데이터 센터)에 대한 투자를 2024년 대비 확대할 예정입니다.

### 복합

**[F1] 애플, 엔비디아, 테슬라, 마이크론, 구글, 메타 중 장기부채가 100억 달러를 초과하는 기업은?**
- 기대값: 애플 ($83,956M), 메타 ($28,829M), 마이크론 ($13,851M)
- 응답 시간: 5.45초
- Cypher (1차 ❌): `MATCH (c:DocumentChunk) WHERE (c.text CONTAINS 'long-term debt' OR c.text CONTAINS 'Long-term debt') AND (c.text CONTAINS '10,000' OR c.text CONTAINS '10 billion') AND (c.text CONTAINS 'Apple' OR c.text CONTAINS 'NVIDIA' OR c.text CONTAINS 'Tesla' OR c.text CONTAINS 'Micron' OR c.text CONTAINS 'Google' OR c.text CONTAINS 'Meta') RETURN c.text LIMIT 20`
- Cypher (2차 ❌): 유사한 패턴 + 'Alphabet' 추가
- Cypher (3차 ❌): `$10,000` / `10,000 million` / `10 billion` 변형 시도
- 실패 원인: "100억 달러 초과" 조건을 텍스트 CONTAINS로 필터링 불가 (숫자 비교 필요)
- 답변: No results found from the knowledge graph query.

**[F2] 애플, 엔비디아, 테슬라, 마이크론 중 영업이익률이 가장 높은 기업은?**
- 기대값: 엔비디아 (49.1%), 애플 (34.5%), 마이크론 (22.0%), 테슬라 (2.1%)
- 응답 시간: 3.25초
- Cypher (1차 ✅ 부분): `MATCH (c:DocumentChunk) WHERE c.text CONTAINS 'operating income' AND (c.text CONTAINS 'Apple' OR c.text CONTAINS 'NVIDIA' OR c.text CONTAINS 'Tesla' OR c.text CONTAINS 'Micron') RETURN c.text LIMIT 20`
- 답변: 제공된 컨텍스트에는 마이크론(Micron)의 재무 정보만 포함되어 있으며, 애플, 엔비디아, 테슬라의 최신 영업이익률 정보는 포함되어 있지 않아 비교가 불가능합니다.

---

## Cypher 생성 패턴 분석

### LLM이 사용한 두 가지 전략

| 전략 | 패턴 | 성공률 | 특징 |
|------|------|--------|------|
| **Entity 그래프** | `MATCH (n:Entity)-[r]->(m:Entity) WHERE n.name = '...'` | 낮음 | KG 구조에 의존, 관계가 없으면 실패 |
| **DocumentChunk 텍스트** | `MATCH (c:DocumentChunk) WHERE c.text CONTAINS '...'` | 높음 | 원문 텍스트 직접 검색, 사실상 키워드 검색 |

### 실패 원인 분석

1. **Entity 그래프 불완전**: cognify가 추출한 엔티티/관계가 재무 수치를 충분히 포함하지 않음 (매출, 순이익 등의 관계가 부재)
2. **CONTAINS 한계**: 숫자 비교 (`> 100억`) 불가, 대소문자 불일치, 키워드 조합 실패
3. **DocumentChunk 폴백**: LLM이 Entity 쿼리 실패 후 DocumentChunk로 전환하는 패턴이 대부분 성공
