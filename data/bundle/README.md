# hd_low_bundle.json — 공시 원자료 번들 (+ v2 보조 사실)

- 만든 시각: 2026-12-15 (KST)
- 만든 방법: `python -m screen.cli bundle` → edgartools로 SEC EDGAR에서
  HD(CIK 354950)·LOW(CIK 60667)의 10-K 3개씩을 받아, 각 공시의 XBRL
  인스턴스에서 필요한 US-GAAP 사실(undimensioned)과 재무제표 표시값을 추출.
- 담긴 공시(6건):
  | 기업 | accession | form | fiscal period | accepted_at |
  |---|---|---|---|---|
  | HD | 0000354950-23-000059 | 10-K | 2023-01-29 (FY2022) | 2023-03-15T16:22:15-04:00 |
  | HD | 0000354950-24-000062 | 10-K | 2024-01-28 (FY2023) | 2024-03-13T16:31:59-04:00 |
  | HD | 0000354950-25-000085 | 10-K | 2025-02-02 (FY2024) | 2025-03-20T18:36:42-04:00 |
  | LOW | 0000060667-23-000034 | 10-K | 2023-02-03 (FY2022) | 2023-03-27T16:46:36-04:00 |
  | LOW | 0000060667-24-000033 | 10-K | 2024-02-02 (FY2023) | 2024-03-25T16:18:34-04:00 |
  | LOW | 0000060667-25-000049 | 10-K | 2025-01-31 (FY2024) | 2025-03-24T16:33:13-04:00 |
  - FY2024 10-K 두 건은 **B(2024-04-30) 이후 접수**되어 판정에 쓰이지 않는다.
  번들에 남겨 둔 이유는 "미래 공시가 과거 판정을 바꾸지 않는다"를 실제 자료로
  증명하기 위해서다(테스트 ①, 재생 결과의 `excluded_filings`).
- 재배포: SEC 공시와 XBRL 사실값은 미국 정부 공개 기록이다. 가격·시세 자료는
  이 번들에 없다.
- 파일 크기: 약 300KB. 이 파일만 있으면 인터넷 없이 재생이 된다.

## v2 보조 사실 (2026-12-15 추가)

`python -m screen.cli v2-facts`로 각 공시에서 아래 태그만 **추가**로 떼어 냈다.

| 태그 | 쓰는 곳 | 비고 |
|---|---|---|
| `GrossProfit` | GP/A 분자 | 없으면 매출 − 매출원가로 대체(경로를 레코드에 남김) |
| `CostOfRevenue`(HD) / `CostOfGoodsAndServicesSold`(LOW) | GP/A 대체 분자 | |
| `Assets` | GP/A 분모 | 기말 총자산. FY2021은 원공시 재무상태표가 2개년만 제시해 **N/A** |
| `DepreciationDepletionAndAmortization` | Owner Earnings 상한 | 유지 설비투자 근사치 |

- **기존 태그·값은 바꾸지 않았다.** 추가만 했으므로 v1 판정과 `out/decisions.json` 지문이 그대로다
  (`tests/test_v2_philosophy.py` ⑤).
- 각 공시 항목에 `v2_supplement`(추출 시각·API·추가 태그)가 남는다.
- 추출 캐시: `raw_filings/<accession>.v2.json` (재추출 없이 번들을 다시 만들 수 있다).
- 출처: SEC EDGAR 원공시 XBRL 인스턴스(edgartools 6.6.0, dimensioned 사실 제외).
