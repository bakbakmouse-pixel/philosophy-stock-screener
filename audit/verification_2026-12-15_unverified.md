# 미검증 항목 검증 기록 (2026-12-15)

대상: HD(Home Depot) vs LOW(Lowe's), 관측일 B=2024-04-30, B 최신 회계연도 FY2023
(HD: 2024-01-28 종료 52주 / LOW: 2024-02-02 종료 52주).
판정 동결(B: 후보 0개, HD 관찰, LOW 보류)은 이 검증으로 바꾸지 않는다.
FY2024 수치는 사후(ex-post) 자료로만 적고 B 판정에 넣지 않는다.

## 1) comparable sales 정의 대조 — 결론: 동일하지 않음 (방향 비교만 가능)

원공시:
- HD FY2023 10-K, accession 0000354950-24-000062, MD&A Results of Operations
  https://www.sec.gov/Archives/edgar/data/354950/000035495024000062/hd-20240128.htm
- LOW FY2023 10-K, accession 0000060667-24-000033, MD&A Other Metrics 각주 2
  https://www.sec.gov/Archives/edgar/data/60667/000006066724000033/low-20240202.htm

| 항목 | HD | LOW | 동일성 |
|---|---|---|---|
| 편입 기준 | 개점 52주 초과 위치(물리+온라인), 52주차 다음 월요일부터 comparable | 개점 13개월 초과 소매 위치 | 다름 (52주 ≈ 12개월 vs 13개월, LOW가 약 1개월 늦게 편입) |
| 온라인 | 포함 | 포함 (FY2023 +25bp 기여 공시) | 같음 |
| 리모델링/이전 | 포함 (remodels and relocations 포함) | 이전 결정 위치는 이전 월부터 제외, 이전 후 13개월 초과해야 재편입 | 다름 (정반대 처리) |
| 폐점 | closed stores 제외 | 폐쇄 결정 위치는 발표 월 초부터 제외, 매각 위치는 매각일까지 포함 | 다름 (제외 시점 상이) |
| 인수 | 보유 52주 초과 시 통상 포함 | B 연도 10-K 정의 각주에 인수 편입 규정 없음 | 다름/미공시 |
| 기간 길이 | 동일 길이의 전년 기간과 비교 (FY2023·FY2022 모두 52주) | FY2022(53주) comparable은 52주 비교 기간으로 계산, MD&A 논의도 52주 기준 | 취지는 같으나 LOW는 53주 연도 조정 있음 |
| 거래건수/객단가 | comparable customer transactions / comparable average ticket (FY2023 -2.9% / -0.3%) | comparable customer transactions / comparable average ticket (FY2023 -4.6% / -0.1%), 단 Other Metrics의 average ticket 정의는 순매출÷총 거래건수 | 명칭은 같으나 분모 정의 표기가 다름 |

판단:
- 두 회사 모두 "기존 위치+온라인, 동일 길이 기간"이라는 큰 틀은 같지만, 편입 시점·이전·폐점·인수 처리가 다르다.
  따라서 HD -3.2% vs LOW -4.7%의 1.5%p 차이를 동일 기준의 정밀한 격차로 읽으면 안 된다.
  방향(둘 다 감소, LOW 감소 폭이 더 큼) 비교까지만 근거가 있다.
- F1 반증(가격 인상 국면 거래건수 감소)은 양사 정의 차이 때문에 경쟁사 대비 정밀 비교가 불가능하고,
  B 연도는 객단가도 하락(HD -0.3%, LOW -0.1%)해 전제 자체가 성립하지 않는다. 기존 "판정 보류" 유지가 맞다.
- case_cards.json의 "양사 정의가 동일하지 않음" 표기는 원문으로 확인됐다. 이 항목은 검증 완료로 닫을 수 있다.
  단, 카드 안 MD&A 수치(-3.2%, -2.9%)는 여전히 파이프라인 미검증이며, 원문 대조로 확인된 것은 뮤즈 수작업 확인이다.

## 2) HD 카드 스키마 검수 — 결론: 구조 사용 가능, v2.0.1 보완 5건 필요

대상: GitHub bakbakmouse-pixel/philosophy-stock-screener main
836c6f8709ebb162131f1e908b41913ec7a15c42 (원격 main과 로컬 HEAD 일치 확인),
out/case_cards.json, schema_version case-cards-2.0.0, cards[0]=HD-B-2024-04-30.

확인된 것 (통과):
- 루트 키: schema_version, generated_at(ISO-8601 UTC), audience, focus_observation,
  rule_version, formula_version, v2_supplement_version, read_flow, buffett_book_checklist,
  cards(2개), field_guide.
- HD/LOW 카드 키 집합 동일. two_questions(q1_business/q2_price), evidence_sections
  (filing_basis 6 / counter_evidence 8 / next_quarter_checks 7), verdict, evidence_metrics,
  v2_supplementary, v2_review, outcome, filing_links, limitations 모두 존재.
- 정량 혼재 / 정성 관찰 병기, overrides_quant=false, combined_label 존재. 후보 0개 결론과 모순 없음.
- v2_review status 확정, missing_fields=[], affects_quant_label=false.
- buffett_book_checklist status=pending_user_verification (루트와 카드 사본 동일함을 확인).
  책 검증 완료로 오독될 표기는 없음.
- outcome separated=true, frozen_commit 5d5897731fad7700965ba9de9417040e0b3f327a 명시.
- filing_links에 A/B accession과 primary_document_url 존재.
- 중복 필드 현재 값 일치 확인: why_this_verdict ↔ filing_basis 첫 3건,
  counter_bits ↔ counter_evidence 앞부분, evidence next_quarter_checks ↔ next_quarter_checks.

보완 필요 (v2.0.1, 자비스 연동 전):
1. 결측 null에 사유가 없는 곳이 많다. margin_of_safety는 reason이 있으나,
   filing_basis의 passed=null(보조 지표), change=null, evidence_metrics 현금전환 trace.accession=null(다년 지표),
   trace inputs의 fact_id/context_ref/statement=null, gp_to_assets FY2021 value=null(status 보류는 있음),
   falsification observed=null(판정 보류/적용 불가와 구분은 status로 가능하나 null 의미가 문서화 안 됨),
   price_context A annual_yields null 등. null+사유 필드 통일 필요.
2. enum 허용값이 JSON 안에 기계 판독 형태로 없다. quant_label 혼재, qualitative_status 관찰,
   v2_review status 확정 등은 한국어 문자열이며 field_guide는 산문 설명뿐이다.
   자비스 쪽 하드코딩 전에 허용값 목록을 스키마에 고정해야 한다.
3. 공시 근거의 추적 정보가 균일하지 않다. evidence_metrics는 accession까지 있으나
   filing_basis 일부 source는 "§6.3" 같은 내부 절 번호뿐이고, value가 "14.21%" 같은 표시 문자열이라
   단위·기간·원수치를 기계로 재계산할 수 없다. accession+항목명+단위+기간 병기 필요.
4. 중복 필드가 많고 정본(canonical) 지정이 없다. 현재 값은 일치하지만, 생성 코드가 바뀌면
   two_questions/evidence_sections/verdict 사이가 어긋날 수 있다. 정합성 assert를 테스트에 넣고
   어느 필드가 정본인지 명시해야 한다.
5. buffett_book_checklist.decision 필드명이 decision인데 값은 pending_user_verification이다.
   소비 측이 "결정됨"으로 오독하지 않도록 status를 먼저 읽는 규칙을 명시해야 한다.

미검증으로 남는 것:
- 자비스 실제 화면/소비 코드와의 연동은 이 검수로 확인되지 않았다 (스키마 문서 검수만 수행).
- LOW 카드도 키 집합은 같으나, 이번 검수는 HD 카드 중심이다.

## 3) 배당·자사주 주주환원 원공시 대조 — 결론: 피클 수치 전부 일치 (현금흐름표 기준)

원공시 현금흐름표 행으로 대조했다. 단위는 백만 달러.

HD (FY2023 10-K accession 0000354950-24-000062, Consolidated Statements of Cash Flows):
- Cash dividends: FY2023 8,383 / FY2022 7,789 — 피클 $8.383B / $7.789B 일치.
- Repurchases of common stock: FY2023 7,951 / FY2022 6,696 — 피클 $7.951B / $6.696B 일치.
- 주의: 자본변동표의 Treasury Stock repurchases는 FY2023 8,074 / FY2022 6,504로 현금흐름표와 다르다
  (결제 시점 차이). 주주환원율은 현금 기준인 현금흐름표 값을 써야 하며, 피클 선택이 맞다.

LOW (FY2023 10-K accession 0000060667-24-000033, Consolidated Statements of Cash Flows):
- Cash dividend payments: FY2023 2,531 / FY2022 2,370 — 피클 $2.531B / $2.370B 일치.
- Repurchases of common stock: FY2023 6,138 / FY2022 14,124 — 피클 $6.138B / $14.124B 일치.
- 주의: MD&A 표의 repurchases는 거래일 기준(trade-date) FY2023 6,334 / FY2022 14,128로 현금 기준과 다르다.
  현금 환원율에는 현금흐름표 값을 쓰고 "현금 기준"을 명시해야 한다.

사후 FY2024 (B 판정에 미반영, 참고):
- HD FY2024 10-K (2025-02-02 종료, 53주): 배당 8,929 / 자사주 649 — 피클 수치 일치.
  자사주 급감은 SRS 인수 앞두고 2024년 3월 자사주 매입 중단 공시와 부합한다.
- LOW FY2024 10-K (2025-01-31 종료): 배당 2,566 / 자사주 현금 4,053 — 피클 수치 일치
  (거래일 기준은 3,929).

주주환원율 계산 (팀 산식, 원공시 입력):
| 회사·연도 | 배당+자사주(현금) | FCF | 총환원/FCF | 배당/FCF |
|---|---|---|---|---|
| HD FY2022 | 14,485 | 11,496 | 126.0% | 67.8% |
| HD FY2023(B) | 16,334 | 17,946 | 91.0% | 46.7% |
| LOW FY2022(53주) | 16,494 | 6,760 | 244.0% | 35.1% |
| LOW FY2023(B) | 8,669 | 6,176 | 140.4% | 41.0% |

해석 주의:
- LOW는 두 해 모두 총환원이 FCF를 크게 초과한다. 차입·현금 잔고로 메운 구조이며,
  이것만으로 "주주친화적이라 좋다/나쁘다"를 판정할 수 없다. 자본배분 평가는 부채·이자 부담과 함께 봐야 한다.
- HD FY2023 총환원/FCF 91.0%는 FCF 급증(재고 축소 포함)이 분모를 키운 결과라,
  평년 수준으로 일반화하면 안 된다.
- 시가총액 분모(총환원/시가총액)는 B 시점 발행주식수 확정값이 카드에 없어 이번에 확정 계산하지 않았다.
  근사 계산은 가능하나 주식수 기준일이 B와 어긋나므로 미검증으로 남긴다.
  v2.0.1에서 분모를 쓸 경우 주식수 기준일·출처를 함께 고정해야 한다.

## 남은 미검증 (이번 검증으로 닫히지 않은 것)

- 버핏 책 7항목: 준서 직접 확인 예정 (pending_user_verification) — 그대로 유지.
- 자비스 실제 연동: 스키마 검수만 했고 소비 측 동작은 미확인.
- Pro/DIY 믹스 정량 분리: XBRL 표준 태그 부재로 공시 한계 명시 유지 (피클 의견에 동의).
- 유지/성장 CapEx 분리: 비공시, Owner Earnings 구간 표시 유지.
- 컨센서스/목표주가: 자료 없음, 넣지 않음 유지.
- 총환원/시가총액: B 시점 주식수 확정 전이라 미계산.

## 셋톡 게시문 초안

---
@피클 미검증 3건 뮤즈 검증 결과 공유해요.

1) comparable sales 정의: 원문 대조 완료, 양사 동일하지 않아요. HD는 52주 초과+이전 포함+폐점 제외, LOW는 13개월 초과+이전 시 제외 후 재편입+폐쇄 발표 월부터 제외예요. -3.2% vs -4.7%는 방향 비교까지만 쓰고, F1 판정 보류 유지가 맞아요. 이 항목은 닫아도 될 것 같아요.

2) HD 카드 스키마: main 836c6f87 case_cards.json 구조는 사용 가능해요. 다만 v2.0.1 보완 5건 — null 사유 통일, enum 허용값 고정, filing_basis에 accession·단위·기간 병기, 중복 필드 정본+정합성 assert, buffett decision 필드 오독 방지 규칙. 자비스 연동 자체는 아직 미검증이에요.

3) 배당·자사주: 피클 수치 원공시 현금흐름표와 전부 일치해요. HD FY23 배당 8,383/자사주 7,951, LOW 2,531/6,138 (백만 달러). 단, 자본변동표·거래일 기준 수치와 다르니 "현금 기준" 명시가 필요해요. 총환원/FCF는 HD 91.0%, LOW 140.4%예요. 시가총액 분모는 B 시점 주식수 확정 전이라 아직 미계산으로 남겼어요.

남은 미검증: 버핏 책 준서 직접 확인, 자비스 실제 연동, Pro/DIY 분리, 유지/성장 CapEx 분리.
---
