# 멀티홉 쿼리 테스트 결과

## 테스트 환경
- **데이터**: 6개 기업 × 2025 Q1 10-Q (단일 데이터셋)
- **비교**: GRAPH_COMPLETION vs NATURAL_LANGUAGE
- **질문**: 10개 멀티홉 질문 × 2가지 검색 방식 = 20회 실행

## 규제 연쇄

### [M1] CHIPS Act의 규제를 받는 기업은 어디이며, 어떤 프로그램이 영향을 받는가?
- **경로**: `Company → Program → CHIPS Act`

**GRAPH_COMPLETION** (4.46초)
> CHIPS Act의 규제를 받는 기업은 마이크론(Micron Technology, Inc.)이며, 영향을 받는 주요 프로그램은 자사주 매입(share repurchase program)과 배당금 지급 등의 재무 활동입니다.

**NATURAL_LANGUAGE** (4.48초)
> CHIPS Act의 규제를 받는 기업은 싱가포르에 소재한 기업이며, CHIPS Act 프로그램이 영향을 받습니다.

---

### [M2] 애플이 준수하는 Digital Markets Act가 메타의 어떤 사업에 영향을 미치는가?
- **경로**: `Apple → DMA → Meta → segments`

**GRAPH_COMPLETION** (4.23초)
> 애플이 준수하는 Digital Markets Act(DMA)는 메타의 '광고 없는 구독(subscription for no ads)' 모델의 규정 준수 여부에 영향을 미쳤습니다. 유럽연합 집행위원회는 메타의 모델이 DMA 요건을 충족하지 않는다고 판단했으며, 이로 인해 메타는 모델을 수정해야 하는 상황입니다. 이는 메타의 유럽 내 사업 및 매출에 부정적인 영향을 미칠 것으로 예상됩니다.

**NATURAL_LANGUAGE** (4.49초)
> No results found from the knowledge graph query.

---

### [M3] CHIPS Act를 관장하는 정부 기관은 어디이며, 이 법의 적용을 받는 기업의 자사주 매입 프로그램은?
- **경로**: `Govt Agency ← CHIPS Act ← Program ← Company`

**GRAPH_COMPLETION** (4.16초)
> CHIPS Act는 미국 상무부(U.S. Department of Commerce)가 관장하며, 이 법의 적용을 받는 기업의 자사주 매입은 법에 따른 직접 지원 계약에 의해 제한됩니다. 구체적으로, 지원 협정 후 첫 5년 동안은 특별 배당금 지급이 제한되며, 첫 2년 동안은 직원 주식 보상으로 인한 희석 효과를 상쇄하거나 상무부의 허가를 받은 경우에 한해 자사주 매입이 가능하고, 마지막 3년 동안은 특정 재무 조건이 충족되면 제한 없이 가능합니다.

**NATURAL_LANGUAGE** (5.59초)
> No results found from the knowledge graph query.

---

## 기업 관계

### [M4] 애플과 구글 사이의 라이선스 계약은 어떤 반독점 이슈와 연결되어 있는가?
- **경로**: `Apple → licensing → Google → antitrust`

**GRAPH_COMPLETION** (4.79초)
> 애플과 구글 간의 라이선스 계약은 구글의 검색 서비스를 애플 플랫폼 및 애플리케이션에 제공하는 것과 관련되어 있습니다. 이 계약들은 현재 정부 조사 및 법적 절차의 대상이 되고 있으며, 특히 구글이 미국 반독점법을 위반했다는 판결에 따라 법무부(DOJ)는 구글의 라이선스 계약에 상당한 제한을 부과하거나 구글이 애플에 검색 배포를 위한 상업적 조건을 제공하는 것을 금지하는 등의 remedies(구제책)를 제안하고 있습니다. 이러한 조치가 시행될 경우 애플의 해당 라이선스 계약을 통한 수익 창출 능력이 중대한 악영향을 받을 수 있습니다.

**NATURAL_LANGUAGE** (4.49초)
> 애플과 구글의 검색 서비스 라이선스 계약은 구글이 미국 반독점법을 위반했다는 법원의 판결과 관련하여 조사를 받고 있습니다. 이에 따라 미 법무부는 구글의 라이선스 계약에 대한 중대한 제한을 가하거나, 구글이 애플에 검색 배포를 위한 상업적 조건을 제공하는 것을 최대 10년간 금지하는 등의 구제책을 제안한 상태이며, 이러한 조치가 시행될 경우 애플의 관련 수익에 부정적인 영향을 미칠 수 있습니다.

---

### [M5] 알파벳이 인수하려는 Wiz는 어떤 사업 부문에 합류하며, 해당 부문의 실적은 어떤가?
- **경로**: `Alphabet → acquire → Wiz → Google Cloud → income`

**GRAPH_COMPLETION** (4.11초)
> 알파벳이 인수할 Wiz는 Google Cloud 사업 부문에 합류하게 됩니다. 해당 부문의 2025년 3월 31일 기준 영업이익은 21억 7,700만 달러로, 전년 동기(9억 달러) 대비 증가했습니다.

**NATURAL_LANGUAGE** (4.92초)
> No results found from the knowledge graph query.

---

### [M6] 구글과 메타 사이의 경쟁 관계는 무엇이며, 메타가 투자하고 있는 분야는?
- **경로**: `Google ← competes → Meta → invests_in → AI`

**GRAPH_COMPLETION** (4.33초)
> 구글과 메타는 광고주가 광고의 효과를 측정하고 타겟팅하는 데 사용하는 데이터 신호를 제한하는 기술적, 정책적 변화를 구현하거나 예고하며 경쟁하고 있습니다. 메타는 이러한 경쟁과 규제 환경에 대응하기 위해 인공지능(AI) 기술(생성형 AI 포함), 메타버스 및 웨어러블 기기 개발에 상당한 투자를 진행하고 있습니다.

**NATURAL_LANGUAGE** (5.14초)
> No results found from the knowledge graph query.

---

## 세그먼트-재무

### [M7] 알파벳의 사업 세그먼트별 2025년 1분기 실적 보고 내역은?
- **경로**: `Alphabet → segments → reported_income → Q1 2025`

**GRAPH_COMPLETION** (4.06초)
> 알파벳의 2025년 1분기 사업 세그먼트별 실적은 다음과 같습니다. (단위: 백만 달러)

1. Google Services: 매출 77,264 / 영업이익 32,682
2. Google Cloud: 매출 12,260 / 영업이익 2,177
3. Other Bets: 매출 450 / 영업손실 1,226

**NATURAL_LANGUAGE** (3.36초)
> 알파벳의 2025년 1분기 사업 세그먼트별 영업이익은 다음과 같습니다: Google Services $326.82억, Google Cloud $21.77억, Other Bets -$12.26억(손실)입니다. 또한, Alphabet-level activities로 인한 비용은 -$30.27억입니다.

---

### [M8] 테슬라의 에너지 부문에서 발생한 이연매출과 그 보고 시점은?
- **경로**: `Tesla → energy segment → deferred revenue → date`

**GRAPH_COMPLETION** (3.98초)
> 제공된 문서에는 테슬라의 에너지 부문에서 발생하는 특정 이연매출 금액이나 그 보고 시점에 대한 별도의 언급이 없습니다. 문서 내 이연매출 관련 내용은 주로 자동차 부문의 FSD(Supervised) 기능 및 소프트웨어 업데이트 등에 관한 것입니다.

**NATURAL_LANGUAGE** (5.13초)
> 테슬라의 에너지 부문 이연매출은 2025년 3월 31일 기준 20.9억 달러, 2024년 12월 31일 기준 17.7억 달러이며, 수행 의무가 충족됨에 따라 매출로 인식됩니다.

---

## 소송 네트워크

### [M9] FTC의 조사를 받는 기업은 어디이며, 해당 기업이 동시에 적용받는 다른 규제법은?
- **경로**: `FTC → investigates → Meta → subject_to → GDPR/FCPA`

**GRAPH_COMPLETION** (4.15초)
> FTC의 조사를 받는 기업은 Meta(Meta Platforms, Inc.)입니다. 해당 기업은 FTC의 조사 외에도 GDPR(일반 데이터 보호 규정), UK GDPR, ePrivacy Directive, DMA(디지털 시장법), DSA(디지털 서비스법), 그리고 다양한 연방 및 주 수준의 소비자 보호법, 증권법, 반독점법 등 여러 규제법의 적용을 동시에 받고 있습니다.

**NATURAL_LANGUAGE** (5.14초)
> No results found from the knowledge graph query.

---

### [M10] 여러 기업이 공통으로 등록되어 있는 증권거래소는 어디이며, 어떤 기업들인가?
- **경로**: `Company1 → listed_on → Exchange ← listed_on ← Company2`

**GRAPH_COMPLETION** (3.45초)
> 여러 기업이 공통으로 등록되어 있는 증권거래소는 'Nasdaq Global Select Market'이며, 해당 거래소에 등록된 기업으로는 NVIDIA Corporation, Tesla, Inc., Micron Technology, Inc. 등이 있습니다.

**NATURAL_LANGUAGE** (4.51초)
> No results found from the knowledge graph query.

---
