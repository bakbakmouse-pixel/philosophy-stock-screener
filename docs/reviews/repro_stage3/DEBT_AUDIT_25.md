# 25종목 차입금 원공시 대조표 (방식 B · 4개 연말 시점)

- 기준: `filed ≤ 2026-12-16`, 대차대조표는 해당 회계연도 10-K 연결 재무상태표(SEC R-file 렌더링, `bs_url`).
- `수정 전` = `fb73b61` 방식 B 사다리, `수정 후` = 현재 해석기(장기비유동+유동분+단기 합산).
- `원공시 항목명` = 10-K 대차대조표 줄 이름과 태그. 값은 달러로 환산.
- **차입금 정의**: 이자부 차입(사채·회사어음(CP)·단기차입·지급어음·장기차입금 유동분). 금융리스부채는 별도 항목이라 제외한다(회사가 차입금 줄에 포함해 공시한 경우는 그대로 반영).
- **판정**: `확인` = 사용 태그와 accession 을 남기고 대차대조표 줄 합과 대조, `무차입` = 차입금 태그가 전무해 0, `결측` = 태그는 있으나 확정 불가(이 경우 ROIC 결측).

**집계**: 25종목 × 4시점 = **100시점**. 수정 전 차입금이 대차대조표와 불일치한 시점 **39**, 수정 후 불일치 **1**, 차입금 0(무차입) 시점 **6**.

- 주석 — CELH 2025-12-31: 대차대조표에 유동분 줄이 따로 없어 $7,000,000 유동분이 다른 줄에 포함돼 있다. `LongTermDebt`(676,926,000) = `LongTermDebtNoncurrent`(669,926,000) + `LongTermDebtCurrent`(7,000,000) 로 확인되므로 676,926,000 을 쓴다(대차대조표 차입금 줄 합 669,926,000 과 1.0% 차이).

## KO — COCA COLA CO

| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |
|---|---|---|---:|---:|---|
| 2022-12-31 | 0000021344-23-000011 | Loans and notes payable(ShortTermBorrowings) 2,373,000,000; Current maturities of long-term debt(LongTermDebtCurrent) 399,000,000; Long-term debt(LongTermDebtNoncurrent) 36,377,000,000 | 38,922,000,000 | 39,149,000,000 | 확인, 수정(Δ+227,000,000) |
| 2023-12-31 | 0000021344-24-000009 | Loans and notes payable(NotesAndLoansPayable) 4,557,000,000; Current maturities of long-term debt(LongTermDebtCurrent) 1,960,000,000; Long-term debt(LongTermDebtNoncurrent) 35,547,000,000 | 41,716,000,000 | 42,064,000,000 | 확인, 수정(Δ+348,000,000) |
| 2024-12-31 | 0000021344-25-000011 | Loans and notes payable(NotesAndLoansPayable) 1,499,000,000; Current maturities of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 648,000,000; Long-term debt(LongTermDebtAndCapitalLeaseObligations) 42,375,000,000 | 0 | 44,522,000,000 | 확인, 수정(Δ+44,522,000,000) |
| 2025-12-31 | 0001628280-26-010047 | Loans and notes payable(NotesAndLoansPayable) 1,551,000,000; Current maturities of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 1,822,000,000; Long-term debt(LongTermDebtAndCapitalLeaseObligations) 42,119,000,000 | 0 | 45,492,000,000 | 확인, 수정(Δ+45,492,000,000) |

## PEP — PEPSICO INC

| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |
|---|---|---|---:|---:|---|
| 2022-12-31 | 0000077476-23-000007 | Short-term debt obligations(DebtCurrent) 3,414,000,000; Long-Term Debt Obligations(LongTermDebtNoncurrent) 35,657,000,000 | 42,167,000,000 | 39,071,000,000 | 확인, 수정(Δ-3,096,000,000) |
| 2023-12-30 | 0000077476-24-000008 | Short-term debt obligations(DebtCurrent) 6,510,000,000; Long-Term Debt Obligations(LongTermDebtNoncurrent) 37,595,000,000 | 48,029,000,000 | 44,105,000,000 | 확인, 수정(Δ-3,924,000,000) |
| 2024-12-28 | 0000077476-25-000007 | Short-term debt obligations(DebtCurrent) 7,082,000,000; Long-Term Debt Obligations(LongTermDebtNoncurrent) 37,224,000,000 | 48,310,000,000 | 44,306,000,000 | 확인, 수정(Δ-4,004,000,000) |
| 2025-12-27 | 0000077476-26-000007 | Short-term debt obligations(DebtCurrent) 6,861,000,000; Long-Term Debt Obligations(LongTermDebtNoncurrent) 42,321,000,000 | 53,212,000,000 | 49,182,000,000 | 확인, 수정(Δ-4,030,000,000) |

## MNST — Monster Beverage Corp

| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |
|---|---|---|---:|---:|---|
| 2022-12-31 | 0001104659-23-027245 | 대차대조표 차입금 줄 없음 | 0 | 0 | 무차입(차입금 태그 전무) |
| 2023-12-31 | 0001104659-24-029425 | 대차대조표 차입금 줄 없음 | 0 | 0 | 확인(0 보고) |
| 2024-12-31 | 0001410578-25-000248 | LONG-TERM DEBT(OtherLongTermDebtNoncurrent) 373,951,000 | 373,951,000 | 373,951,000 | 확인 |
| 2025-12-31 | 0001104659-26-020831 | 대차대조표 차입금 줄 없음 | 0 | 0 | 무차입(차입금 태그 전무) |

## MDLZ — Mondelez International, Inc.

| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |
|---|---|---|---:|---:|---|
| 2022-12-31 | 0001103982-23-000006 | Short-term borrowings(ShortTermBorrowings) 2,299,000,000; Current portion of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 383,000,000; Long-term debt(LongTermDebtAndCapitalLeaseObligations) 20,251,000,000 | 0 | 22,933,000,000 | 확인, 수정(Δ+22,933,000,000) |
| 2023-12-31 | 0001103982-24-000019 | Short-term borrowings(ShortTermBorrowings) 420,000,000; Current portion of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 2,101,000,000; Long-term debt(LongTermDebtAndCapitalLeaseObligations) 16,887,000,000 | 0 | 19,408,000,000 | 확인, 수정(Δ+19,408,000,000) |
| 2024-12-31 | 0001103982-25-000030 | Short-term borrowings(ShortTermBorrowings) 71,000,000; Current portion of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 2,014,000,000; Long-term debt(LongTermDebtAndCapitalLeaseObligations) 15,664,000,000 | 0 | 17,749,000,000 | 확인, 수정(Δ+17,749,000,000) |
| 2025-12-31 | 0001628280-26-005345 | Short-term borrowings(ShortTermBorrowings) 2,688,000,000; Current portion of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 1,295,000,000; Long-term debt(LongTermDebtAndCapitalLeaseObligations) 17,222,000,000 | 0 | 21,205,000,000 | 확인, 수정(Δ+21,205,000,000) |

## KDP — Keurig Dr Pepper Inc.

| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |
|---|---|---|---:|---:|---|
| 2022-12-31 | 0001418135-23-000003 | Short-term borrowings and current portion of long-term obligations(DebtCurrent) 895,000,000; Long-term obligations(LongTermDebtNoncurrent) 11,072,000,000 | 11,568,000,000 | 11,967,000,000 | 확인, 수정(Δ+399,000,000) |
| 2023-12-31 | 0001418135-24-000007 | Short-term borrowings and current portion of long-term obligations(DebtCurrent) 3,246,000,000; Long-term obligations(LongTermDebtNoncurrent) 9,945,000,000 | 11,095,000,000 | 13,191,000,000 | 확인, 수정(Δ+2,096,000,000) |
| 2024-12-31 | 0001418135-25-000013 | Short-term borrowings and current portion of long-term obligations(DebtCurrent) 2,642,000,000; Long-term obligations(LongTermDebtNoncurrent) 12,912,000,000 | 13,938,000,000 | 15,554,000,000 | 확인, 수정(Δ+1,616,000,000) |
| 2025-12-31 | 0001418135-26-000016 | Short-term borrowings and current portion of long-term obligations(DebtCurrent) 3,105,000,000; Long-term obligations(LongTermDebtNoncurrent) 13,036,000,000 | 13,931,000,000 | 16,141,000,000 | 확인, 수정(Δ+2,210,000,000) |

## HSY — HERSHEY CO

| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |
|---|---|---|---:|---:|---|
| 2022-12-31 | 0000047111-23-000012 | Short-term debt(ShortTermBorrowings) 693,790,000; Current portion of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 753,578,000; Long-term debt(LongTermDebtAndCapitalLeaseObligations) 3,343,977,000 | 4,791,345,000 | 4,791,345,000 | 확인 |
| 2023-12-31 | 0000047111-24-000009 | Short-term debt(ShortTermBorrowings) 719,839,000; Current portion of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 305,058,000; Long-term debt(LongTermDebtAndCapitalLeaseObligations) 3,789,132,000 | 4,814,029,000 | 4,814,029,000 | 확인 |
| 2024-12-31 | 0000047111-25-000014 | Short-term debt(ShortTermBorrowings) 1,306,976,000; Current portion of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 604,965,000; Long-term debt(LongTermDebtAndCapitalLeaseObligations) 3,190,210,000 | 5,102,151,000 | 5,102,151,000 | 확인 |
| 2025-12-31 | 0001628280-26-008586 | Short-term debt(ShortTermBorrowings) 218,546,000; Current portion of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 503,327,000; Long-term debt(LongTermDebtAndCapitalLeaseObligations) 4,681,194,000 | 5,403,067,000 | 5,403,067,000 | 확인 |

## ADM — Archer-Daniels-Midland Co

| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |
|---|---|---|---:|---:|---|
| 2022-12-31 | 0000007084-23-000010 | Short-term debt(ShortTermBorrowings) 503,000,000; Current maturities of long-term debt(LongTermDebtCurrent) 942,000,000; Long-term debt(LongTermDebtNoncurrent) 7,735,000,000 | 9,180,000,000 | 9,180,000,000 | 확인 |
| 2023-12-31 | 0000007084-24-000009 | Short-term debt(ShortTermBorrowings) 105,000,000; Current maturities of long-term debt(LongTermDebtCurrent) 1,000,000; Long-term debt(LongTermDebtNoncurrent) 8,259,000,000 | 8,365,000,000 | 8,365,000,000 | 확인 |
| 2024-12-31 | 0000007084-25-000011 | Short-term debt(ShortTermBorrowings) 1,903,000,000; Current maturities of long-term debt(LongTermDebtCurrent) 674,000,000; Long-term debt(LongTermDebtNoncurrent) 7,580,000,000 | 10,157,000,000 | 10,157,000,000 | 확인 |
| 2025-12-31 | 0000007084-26-000011 | Short-term debt(ShortTermBorrowings) 798,000,000; Current maturities of long-term debt(LongTermDebtCurrent) 1,006,000,000; Long-term debt(LongTermDebtNoncurrent) 6,606,000,000 | 8,410,000,000 | 8,410,000,000 | 확인 |

## KHC — Kraft Heinz Co

| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |
|---|---|---|---:|---:|---|
| 2022-12-31 | 0001637459-23-000009 | Commercial paper and other short-term debt(ShortTermBorrowings) 6,000,000; Current portion of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 831,000,000; Long-term debt(LongTermDebtAndCapitalLeaseObligations) 19,233,000,000 | 0 | 20,070,000,000 | 확인, 수정(Δ+20,070,000,000) |
| 2023-12-30 | 0001637459-24-000018 | Commercial paper and other short-term debt(ShortTermBorrowings) 0; Current portion of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 638,000,000; Long-term debt(LongTermDebtAndCapitalLeaseObligations) 19,394,000,000 | 0 | 20,032,000,000 | 확인, 수정(Δ+20,032,000,000) |
| 2024-12-28 | 0001637459-25-000011 | Current portion of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 654,000,000; Long-term debt(LongTermDebtAndCapitalLeaseObligations) 19,215,000,000 | 0 | 19,869,000,000 | 확인, 수정(Δ+19,869,000,000) |
| 2025-12-27 | 0001637459-26-000009 | Current portion of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 1,908,000,000; Long-term debt(LongTermDebtAndCapitalLeaseObligations) 19,311,000,000 | 0 | 21,219,000,000 | 확인, 수정(Δ+21,219,000,000) |

## STZ — CONSTELLATION BRANDS, INC.

| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |
|---|---|---|---:|---:|---|
| 2023-02-28 | 0000016918-23-000045 | Short-term borrowings(ShortTermBorrowings) 1,165,300,000; Current maturities of long-term debt(LongTermDebtCurrent) 9,500,000; Long-term debt, less current maturities(LongTermDebtNoncurrent) 11,286,500,000 | 12,461,300,000 | 12,461,300,000 | 확인 |
| 2024-02-29 | 0000016918-24-000054 | Short-term borrowings(ShortTermBorrowings) 241,400,000; Current maturities of long-term debt(LongTermDebtCurrent) 956,800,000; Long-term debt, less current maturities(LongTermDebtNoncurrent) 10,681,100,000 | 11,879,300,000 | 11,879,300,000 | 확인 |
| 2025-02-28 | 0000016918-25-000022 | Short-term borrowings(ShortTermBorrowings) 806,700,000; Current maturities of long-term debt(LongTermDebtCurrent) 1,402,000,000; Long-term debt, less current maturities(LongTermDebtNoncurrent) 9,289,000,000 | 11,497,700,000 | 11,497,700,000 | 확인 |
| 2026-02-28 | 0000016918-26-000011 | Short-term borrowings(ShortTermBorrowings) 272,000,000; Current maturities of long-term debt(LongTermDebtCurrent) 603,600,000; Long-term debt, less current maturities(LongTermDebtNoncurrent) 9,692,900,000 | 10,568,500,000 | 10,568,500,000 | 확인 |

## TSN — TYSON FOODS, INC.

| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |
|---|---|---|---:|---:|---|
| 2023-09-30 | 0000100493-23-000105 | Current debt(DebtCurrent) 1,895,000,000; Total long-term debt(LongTermDebtAndCapitalLeaseObligations) 7,611,000,000 | 1,895,000,000 | 9,506,000,000 | 확인, 수정(Δ+7,611,000,000) |
| 2024-09-28 | 0000100493-24-000119 | Current debt(DebtCurrent) 74,000,000; Total long-term debt(LongTermDebtAndCapitalLeaseObligations) 9,713,000,000 | 74,000,000 | 9,787,000,000 | 확인, 수정(Δ+9,713,000,000) |
| 2025-09-27 | 0000100493-25-000095 | Current debt(DebtCurrent) 909,000,000; Total long-term debt(LongTermDebtAndCapitalLeaseObligations) 7,921,000,000 | 909,000,000 | 8,830,000,000 | 확인, 수정(Δ+7,921,000,000) |
| 2026-10-03 | 0000100493-26-000079 | Current debt(DebtCurrent) 848,000,000; Total long-term debt(LongTermDebtAndCapitalLeaseObligations) 6,902,000,000 | 848,000,000 | 7,750,000,000 | 확인, 수정(Δ+6,902,000,000) |

## COKE — Coca-Cola Consolidated, Inc.

| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |
|---|---|---|---:|---:|---|
| 2022-12-31 | 0000317540-23-000009 | Long-term debt(LongTermDebtNoncurrent) 598,817,000 | 598,817,000 | 598,817,000 | 확인 |
| 2023-12-31 | 0000317540-24-000009 | Long-term debt(LongTermDebtNoncurrent) 599,159,000 | 599,159,000 | 599,159,000 | 확인 |
| 2024-12-31 | 0000317540-25-000025 | Current portion of debt(LongTermDebtCurrent) 349,699,000; Long-term debt(LongTermDebtNoncurrent) 1,436,649,000 | 1,786,348,000 | 1,786,348,000 | 확인 |
| 2025-12-31 | 0001628280-26-009057 | Current portion of debt(LongTermDebtCurrent) 100,000,000; Long-term debt(LongTermDebtNoncurrent) 2,686,009,000 | 2,786,009,000 | 2,786,009,000 | 확인 |

## BG — Bunge Global SA

| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |
|---|---|---|---:|---:|---|
| 2022-12-31 | 0001996862-24-000007 | Short-term debt (Note 17)(ShortTermBorrowings) 546,000,000; Current portion of long-term debt (Note 18)(LongTermDebtCurrent) 846,000,000; Long-term debt (Note 18)(LongTermDebtNoncurrent) 3,259,000,000 | 4,651,000,000 | 4,651,000,000 | 확인 |
| 2023-12-31 | 0001996862-24-000007 | Short-term debt (Note 17)(ShortTermBorrowings) 797,000,000; Current portion of long-term debt (Note 18)(LongTermDebtCurrent) 5,000,000; Long-term debt (Note 18)(LongTermDebtNoncurrent) 4,080,000,000 | 4,882,000,000 | 4,882,000,000 | 확인 |
| 2024-12-31 | 0001996862-25-000008 | Short-term debt (Note 17)(ShortTermBorrowings) 875,000,000; Current portion of long-term debt (Note 17)(LongTermDebtCurrent) 669,000,000; Long-term debt (Note 17)(LongTermDebtNoncurrent) 4,694,000,000 | 6,238,000,000 | 6,238,000,000 | 확인 |
| 2025-12-31 | 0001628280-26-009842 | Short-term debt (Note 17)(ShortTermBorrowings) 3,883,000,000; Current portion of long-term debt (Note 17)(LongTermDebtCurrent) 1,337,000,000; Long-term debt (Note 17)(LongTermDebtNoncurrent) 8,831,000,000 | 14,051,000,000 | 14,051,000,000 | 확인 |

## GIS — GENERAL MILLS INC

| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |
|---|---|---|---:|---:|---|
| 2023-05-28 | 0001193125-23-177500 | Current portion of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 1,709,100,000; Notes payable(ShortTermBorrowings) 31,700,000; Long-term debt(LongTermDebtAndCapitalLeaseObligations) 9,965,100,000 | 0 | 11,705,900,000 | 확인, 수정(Δ+11,705,900,000) |
| 2024-05-26 | 0001193125-24-168943 | Current portion of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 1,614,100,000; Notes payable(ShortTermBorrowings) 11,800,000; Long-term debt(LongTermDebtAndCapitalLeaseObligations) 11,304,200,000 | 0 | 12,930,100,000 | 확인, 수정(Δ+12,930,100,000) |
| 2025-05-25 | 0001193125-25-147079 | Current portion of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 1,528,400,000; Notes payable(ShortTermBorrowings) 677,000,000; Long-term debt(LongTermDebtAndCapitalLeaseObligations) 12,673,200,000 | 14,878,600,000 | 14,878,600,000 | 확인 |
| 2026-05-31 | 0001628280-26-046466 | Current portion of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 1,053,600,000; Notes payable(ShortTermBorrowings) 68,400,000; Long-term debt(LongTermDebtAndCapitalLeaseObligations) 12,416,000,000 | 13,538,000,000 | 13,538,000,000 | 확인 |

## BF-A — BROWN FORMAN CORP

| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |
|---|---|---|---:|---:|---|
| 2023-04-30 | 0000014693-23-000074 | Short-term borrowings(ShortTermBorrowings) 235,000,000; Current portion of long-term debt(LongTermDebtCurrent) 0; Long-term debt(LongTermDebtNoncurrent) 2,678,000,000 | 2,913,000,000 | 2,913,000,000 | 확인 |
| 2024-04-30 | 0000014693-24-000086 | Short-term borrowings(ShortTermBorrowings) 428,000,000; Current portion of long-term debt(LongTermDebtCurrent) 300,000,000; Long-term debt(LongTermDebtNoncurrent) 2,372,000,000 | 3,101,000,000 | 3,101,000,000 | 확인, 대차대조표 합 3,100,000,000 와 차이 |
| 2025-04-30 | 0000014693-25-000062 | Short-term borrowings(ShortTermBorrowings) 312,000,000; Current portion of long-term debt(LongTermDebtCurrent) 0; Long-term debt(LongTermDebtNoncurrent) 2,421,000,000 | 2,734,000,000 | 2,734,000,000 | 확인, 대차대조표 합 2,733,000,000 와 차이 |
| 2026-04-30 | 0000014693-26-000024 | Short-term borrowings(ShortTermBorrowings) 68,000,000; Current portion of long-term debt(LongTermDebtCurrent) 351,000,000; Long-term debt(LongTermDebtNoncurrent) 2,083,000,000 | 2,502,000,000 | 2,502,000,000 | 확인 |

## SJM — J M SMUCKER Co

| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |
|---|---|---|---:|---:|---|
| 2023-04-30 | 0000091419-23-000072 | Short-term borrowings(ShortTermBorrowings) 0; Long-term debt(LongTermDebt) 4,314,200,000 | 4,314,200,000 | 4,314,200,000 | 확인 |
| 2024-04-30 | 0000091419-24-000054 | Current portion of long-term debt(LongTermDebtCurrent) 999,300,000; Short-term borrowings(ShortTermBorrowings) 591,000,000; Long-term debt, less current portion(LongTermDebtNoncurrent) 6,773,700,000 | 8,364,000,000 | 8,364,000,000 | 확인 |
| 2025-04-30 | 0000091419-25-000056 | Current portion of long-term debt(LongTermDebtCurrent) 0; Short-term borrowings(ShortTermBorrowings) 640,800,000; Long-term debt, less current portion(LongTermDebtNoncurrent) 7,036,800,000 | 7,677,600,000 | 7,677,600,000 | 확인 |
| 2026-04-30 | 0000091419-26-000050 | Current portion of long-term debt(LongTermDebtCurrent) 150,000,000; Short-term borrowings(ShortTermBorrowings) 420,900,000; Long-term debt, less current portion(LongTermDebtNoncurrent) 6,392,800,000 | 6,963,700,000 | 6,963,700,000 | 확인 |

## MKC — MCCORMICK & CO INC

| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |
|---|---|---|---:|---:|---|
| 2022-11-30 | 0000063754-23-000005 | Short-term borrowings(ShortTermBorrowings) 1,236,700,000; Current portion of long-term debt(LongTermDebtCurrent) 270,600,000; Long-term debt(LongTermDebtNoncurrent) 3,642,300,000 | 5,137,500,000 | 5,149,600,000 | 확인, 수정(Δ+12,100,000) |
| 2023-11-30 | 0000063754-24-000027 | Short-term borrowings(ShortTermBorrowings) 272,200,000; Current portion of long-term debt(LongTermDebtCurrent) 799,300,000; Long-term debt(LongTermDebtNoncurrent) 3,339,900,000 | 4,408,600,000 | 4,411,400,000 | 확인, 수정(Δ+2,800,000) |
| 2024-11-30 | 0000063754-25-000005 | Short-term borrowings(ShortTermBorrowings) 483,100,000; Current portion of long-term debt(LongTermDebtCurrent) 265,200,000; Long-term debt(LongTermDebtNoncurrent) 3,593,600,000 | 4,290,100,000 | 4,341,900,000 | 확인, 수정(Δ+51,800,000) |
| 2025-11-30 | 0000063754-26-000037 | Short-term borrowings(ShortTermBorrowings) 381,400,000; Current portion of long-term debt(LongTermDebtCurrent) 509,100,000; Long-term debt(LongTermDebtNoncurrent) 3,105,800,000 | 3,966,700,000 | 3,996,300,000 | 확인, 수정(Δ+29,600,000) |

## HRL — HORMEL FOODS CORP /DE/

| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |
|---|---|---|---:|---:|---|
| 2023-10-29 | 0000048465-23-000083 | Current Maturities of Long-term Debt(LongTermDebtCurrent) 950,529,000; Long-term Debt Less Current Maturities(LongTermDebtNoncurrent) 2,358,719,000 | 3,309,248,000 | 3,309,248,000 | 확인 |
| 2024-10-27 | 0000048465-24-000051 | Current Maturities of Long-term Debt(LongTermDebtCurrent) 7,813,000; Long-term Debt Less Current Maturities(LongTermDebtNoncurrent) 2,850,944,000 | 2,858,757,000 | 2,858,757,000 | 확인 |
| 2025-10-26 | 0000048465-25-000059 | Current Maturities of Long-term Debt(LongTermDebtCurrent) 6,646,000; Long-term Debt Less Current Maturities(LongTermDebtNoncurrent) 2,850,778,000 | 2,857,424,000 | 2,857,424,000 | 확인 |
| 2026-10-25 | 0000048465-26-000071 | Current Maturities of Long-term Debt(LongTermDebtCurrent) 506,093,000; Long-term Debt Less Current Maturities(LongTermDebtNoncurrent) 2,349,570,000 | 2,855,663,000 | 2,855,663,000 | 확인 |

## CELH — Celsius Holdings, Inc.

| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |
|---|---|---|---:|---:|---|
| 2022-12-31 | 0000950170-23-005612 | 대차대조표 차입금 줄 없음 | 0 | 0 | 무차입(차입금 태그 전무) |
| 2023-12-31 | 0001341766-24-000015 | 대차대조표 차입금 줄 없음 | 0 | 0 | 무차입(차입금 태그 전무) |
| 2024-12-31 | 0001341766-25-000024 | 대차대조표 차입금 줄 없음 | 0 | 0 | 확인(0 보고) |
| 2025-12-31 | 0001341766-26-000024 | Long-term debt(LongTermDebtNoncurrent) 669,926,000 | 676,926,000 | 676,926,000 | 확인, 대차대조표 합 669,926,000 와 차이 |

## TAP — MOLSON COORS BEVERAGE CO

| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |
|---|---|---|---:|---:|---|
| 2022-12-31 | 0000024545-23-000006 | Current portion of long-term debt and short-term borrowings(DebtCurrent) 397,100,000; Long-term debt(LongTermDebtNoncurrent) 6,165,200,000 | 6,515,100,000 | 6,562,300,000 | 확인, 수정(Δ+47,200,000) |
| 2023-12-31 | 0000024545-24-000005 | Current portion of long-term debt and short-term borrowings(DebtCurrent) 911,800,000; Long-term debt(LongTermDebtNoncurrent) 5,312,100,000 | 6,182,200,000 | 6,223,900,000 | 확인, 수정(Δ+41,700,000) |
| 2024-12-31 | 0000024545-25-000007 | Current portion of long-term debt and short-term borrowings(DebtCurrent) 32,200,000; Long-term debt(LongTermDebtNoncurrent) 6,113,900,000 | 6,117,500,000 | 6,146,100,000 | 확인, 수정(Δ+28,600,000) |
| 2025-12-31 | 0000024545-26-000006 | Current portion of long-term debt and short-term borrowings(DebtCurrent) 2,434,100,000; Long-term debt(LongTermDebtNoncurrent) 3,865,400,000 | 6,269,500,000 | 6,299,500,000 | 확인, 수정(Δ+30,000,000) |

## DAR — DARLING INGREDIENTS INC.

| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |
|---|---|---|---:|---:|---|
| 2022-12-31 | 0000916540-23-000007 | Current portion of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 69,846,000; Long-term debt, net of current portion(LongTermDebtAndCapitalLeaseObligations) 3,314,969,000 | 0 | 3,384,815,000 | 확인, 수정(Δ+3,384,815,000) |
| 2023-12-30 | 0000916540-24-000009 | Current portion of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 60,703,000; Long-term debt, net of current portion(LongTermDebtAndCapitalLeaseObligations) 4,366,370,000 | 0 | 4,427,073,000 | 확인, 수정(Δ+4,427,073,000) |
| 2024-12-28 | 0000916540-25-000008 | Current portion of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 133,020,000; Long-term debt, net of current portion(LongTermDebtAndCapitalLeaseObligations) 3,908,978,000 | 0 | 4,041,998,000 | 확인, 수정(Δ+4,041,998,000) |
| 2026-01-03 | 0000916540-26-000008 | Current portion of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 75,217,000; Long-term debt, net of current portion(LongTermDebtAndCapitalLeaseObligations) 3,862,243,000 | 0 | 3,937,460,000 | 확인, 수정(Δ+3,937,460,000) |

## PPC — PILGRIMS PRIDE CORP

| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |
|---|---|---|---:|---:|---|
| 2022-12-25 | 0000802481-23-000013 | Current maturities of long-term debt(LongTermDebtCurrent) 26,279,000; Long-term debt, less current maturities(ppc_LongtermDebtExcludingCurrentMaturitiesNet) 3,166,432,000 | 0 | 3,192,711,000 | 확인, 수정(Δ+3,192,711,000) |
| 2023-12-31 | 0000802481-24-000015 | Current maturities of long-term debt(LongTermDebtCurrent) 674,000; Long-term debt, less current maturities(ppc_LongtermDebtExcludingCurrentMaturitiesNet) 3,340,841,000 | 3,341,515,000 | 3,341,515,000 | 확인 |
| 2024-12-29 | 0000802481-25-000011 | Current maturities of long-term debt(LongTermDebtCurrent) 858,000; Long-term debt, less current maturities(LongTermDebtNoncurrent) 3,206,113,000 | 3,206,971,000 | 3,206,971,000 | 확인 |
| 2025-12-28 | 0000802481-26-000011 | Current maturities of long-term debt(LongTermDebtCurrent) 924,000; Long-term debt, less current maturities(ppc_LongTermDebtExcludingCurrentMaturitiesNet) 3,093,113,000 | 0 | 3,094,037,000 | 확인, 수정(Δ+3,094,037,000) |

## LW — Lamb Weston Holdings, Inc.

| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |
|---|---|---|---:|---:|---|
| 2023-05-28 | 0001558370-23-012203 | Short-term borrowings(lw_ShortTermBorrowingsNetOfDebtDiscounts) 158,500,000; Current portion of long-term debt and financing obligations(LongTermDebtAndCapitalLeaseObligationsCurrent) 55,300,000; Long-term debt and financing obligations, excluding current portion(LongTermDebtAndCapitalLeaseObligations) 3,248,400,000 | 3,479,800,000 | 3,464,300,000 | 확인, 수정(Δ-15,500,000), 대차대조표 합 3,462,200,000 와 차이 |
| 2024-05-26 | 0001679273-24-000036 | Short-term borrowings(lw_ShortTermBorrowingsNetOfDebtDiscounts) 326,300,000; Current portion of long-term debt and financing obligations(LongTermDebtAndCapitalLeaseObligationsCurrent) 56,400,000; Long-term debt and financing obligations, excluding current portion(LongTermDebtAndCapitalLeaseObligations) 3,440,700,000 | 4,163,000,000 | 3,823,400,000 | 확인, 수정(Δ-339,600,000) |
| 2025-05-25 | 0001679273-25-000049 | Short-term borrowings(lw_ShortTermBorrowingsNetOfDebtDiscounts) 370,800,000; Current portion of long-term debt and financing obligations(LongTermDebtAndCapitalLeaseObligationsCurrent) 77,800,000; Long-term debt and financing obligations, excluding current portion(LongTermDebtAndCapitalLeaseObligations) 3,682,800,000 | 4,143,000,000 | 4,131,400,000 | 확인, 수정(Δ-11,600,000) |
| 2026-05-31 | 0001679273-26-000026 | Short-term borrowings(lw_ShortTermBorrowingsNetOfDebtDiscounts) 249,400,000; Current portion of long-term debt and financing obligations(LongTermDebtAndCapitalLeaseObligationsCurrent) 70,600,000; Long-term debt and financing obligations, excluding current portion(LongTermDebtAndCapitalLeaseObligations) 3,595,200,000 | 3,924,700,000 | 3,915,200,000 | 확인, 수정(Δ-9,500,000) |

## CAG — CONAGRA BRANDS INC.

| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |
|---|---|---|---:|---:|---|
| 2023-05-28 | 0001437749-23-019879 | Notes payable(ShortTermBorrowings) 641,400,000; Current installments of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 1,516,000,000; Senior long-term debt, excluding current installments(SeniorLongTermNotes) 7,081,300,000 | 9,236,300,000 | 9,233,600,000 | 확인, 수정(Δ-2,700,000), 대차대조표 합 9,238,700,000 와 차이 |
| 2024-05-26 | 0001558370-24-009764 | Notes payable(ShortTermBorrowings) 928,400,000; Current installments of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 20,300,000; Senior long-term debt, excluding current installments(SeniorLongTermNotes) 7,492,600,000 | 8,438,400,000 | 8,441,300,000 | 확인, 수정(Δ+2,900,000) |
| 2025-05-25 | 0001558370-25-009180 | Notes payable(ShortTermBorrowings) 804,700,000; Current installments of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 1,028,800,000; Senior long-term debt, excluding current installments(SeniorLongTermNotes) 6,234,100,000 | 8,064,700,000 | 8,067,600,000 | 확인, 수정(Δ+2,900,000) |
| 2026-05-31 | 0001104659-26-083905 | Notes payable(ShortTermBorrowings) 34,200,000; Current installments of long-term debt(LongTermDebtAndCapitalLeaseObligationsCurrent) 778,200,000; Senior long-term debt, excluding current installments(SeniorLongTermNotes) 6,456,000,000 | 7,264,200,000 | 7,268,400,000 | 확인, 수정(Δ+4,200,000) |

## CPB — CAMPBELL'S Co

| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |
|---|---|---|---:|---:|---|
| 2023-07-30 | 0000016732-23-000109 | Short-term borrowings(DebtCurrent) 191,000,000; Long-term debt(LongTermDebtAndCapitalLeaseObligations) 4,498,000,000 | 4,689,000,000 | 4,689,000,000 | 확인 |
| 2024-07-28 | 0000016732-24-000130 | Short-term borrowings(DebtCurrent) 1,423,000,000; Long-term debt(LongTermDebtAndCapitalLeaseObligations) 5,761,000,000 | 7,184,000,000 | 7,184,000,000 | 확인 |
| 2025-08-03 | 0000016732-25-000112 | Short-term borrowings(DebtCurrent) 762,000,000; Long-term debt(LongTermDebtAndCapitalLeaseObligations) 6,095,000,000 | 6,857,000,000 | 6,857,000,000 | 확인 |
| 2026-08-02 | 0000016732-26-000026 | Short-term borrowings(DebtCurrent) 977,000,000; Long-term debt(LongTermDebtAndCapitalLeaseObligations) 6,160,000,000 | 7,137,000,000 | 7,137,000,000 | 확인 |

## INGR — Ingredion Inc

| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |
|---|---|---|---:|---:|---|
| 2022-12-31 | 0001046257-23-000006 | Short-term borrowings(DebtCurrent) 543,000,000; Long-term debt(LongTermDebtNoncurrent) 1,940,000,000 | 2,483,000,000 | 2,483,000,000 | 확인 |
| 2023-12-31 | 0001046257-24-000005 | Short-term borrowings(DebtCurrent) 448,000,000; Long-term debt(LongTermDebtNoncurrent) 1,740,000,000 | 2,188,000,000 | 2,188,000,000 | 확인 |
| 2024-12-31 | 0001046257-25-000018 | Short-term borrowings(DebtCurrent) 44,000,000; Long-term debt(LongTermDebtNoncurrent) 1,787,000,000 | 1,831,000,000 | 1,831,000,000 | 확인 |
| 2025-12-31 | 0001628280-26-008603 | Short-term borrowings(DebtCurrent) 48,000,000; Long-term debt(LongTermDebtNoncurrent) 1,742,000,000 | 1,790,000,000 | 1,790,000,000 | 확인 |

