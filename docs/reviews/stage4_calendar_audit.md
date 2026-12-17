# 거래소 달력 대조표 (공식 NYSE Group 일정 ↔ exchange_calendars 4.11.1 XNYS)

| 항목 | 값 |
|---|---|
| 달력 원천 | `exchange_calendars==4.11.1 XNYS (Apache-2.0, 일정 범위 2009-01-01~2030-12-31)` |
| 라이선스 | Apache-2.0 (배포본 LICENSE 파일 기준) |
| 적용 거래소 | XNYS — NYSE·NYSE American·NYSE Arca·Nasdaq 계열 미국 주식 거래소 |
| 대조 공식 자료 | NYSE Group 「2024, 2025 and 2026 Holiday and Early Closings Calendar」 (2023-11-10, ir.theice.com) · 2025-01-09 임시 휴장 보도자료(2024-12-30) |
| 대조 일자 | 2026-12-18 00:57 KST |
| 결과 | **일치** (공식 휴장 누락 0 · 조기폐장 누락 0 · 추가 휴장 1) |

## 1. 휴장일 (2024~2026, 평일만)

| 날짜 | 요일 | 공식 명칭 | 달력 판정 |
|---|---|---|---|
| 2024-01-01 | Mon | New Year's Day | 휴장 |
| 2024-01-15 | Mon | Martin Luther King, Jr. Day | 휴장 |
| 2024-02-19 | Mon | Washington's Birthday | 휴장 |
| 2024-03-29 | Fri | Good Friday | 휴장 |
| 2024-05-27 | Mon | Memorial Day | 휴장 |
| 2024-06-19 | Wed | Juneteenth National Independence Day | 휴장 |
| 2024-07-04 | Thu | Independence Day | 휴장 |
| 2024-09-02 | Mon | Labor Day | 휴장 |
| 2024-11-28 | Thu | Thanksgiving Day | 휴장 |
| 2024-12-25 | Wed | Christmas Day | 휴장 |
| 2025-01-01 | Wed | New Year's Day | 휴장 |
| 2025-01-20 | Mon | Martin Luther King, Jr. Day | 휴장 |
| 2025-02-17 | Mon | Washington's Birthday | 휴장 |
| 2025-04-18 | Fri | Good Friday | 휴장 |
| 2025-05-26 | Mon | Memorial Day | 휴장 |
| 2025-06-19 | Thu | Juneteenth National Independence Day | 휴장 |
| 2025-07-04 | Fri | Independence Day | 휴장 |
| 2025-09-01 | Mon | Labor Day | 휴장 |
| 2025-11-27 | Thu | Thanksgiving Day | 휴장 |
| 2025-12-25 | Thu | Christmas Day | 휴장 |
| 2026-01-01 | Thu | New Year's Day | 휴장 |
| 2026-01-19 | Mon | Martin Luther King, Jr. Day | 휴장 |
| 2026-02-16 | Mon | Washington's Birthday | 휴장 |
| 2026-04-03 | Fri | Good Friday | 휴장 |
| 2026-05-25 | Mon | Memorial Day | 휴장 |
| 2026-06-19 | Fri | Juneteenth National Independence Day | 휴장 |
| 2026-07-03 | Fri | Independence Day observed | 휴장 |
| 2026-09-07 | Mon | Labor Day | 휴장 |
| 2026-11-26 | Thu | Thanksgiving Day | 휴장 |
| 2026-12-25 | Fri | Christmas Day | 휴장 |

## 2. 조기폐장일 (13:00 ET 마감)

| 날짜 | 요일 | 사유 | 공식 | 달력 판정 | 마감 시각 |
|---|---|---|---|---|---|
| 2024-07-03 | Wed | Independence Day 전날 | 13:00 | 조기폐장 | 13:00 ET |
| 2024-11-29 | Fri | 추수감사절 다음날 | 13:00 | 조기폐장 | 13:00 ET |
| 2024-12-24 | Tue | 크리스마스 이브 | 13:00 | 조기폐장 | 13:00 ET |
| 2025-07-03 | Thu | Independence Day 전날 | 13:00 | 조기폐장 | 13:00 ET |
| 2025-11-28 | Fri | 추수감사절 다음날 | 13:00 | 조기폐장 | 13:00 ET |
| 2025-12-24 | Wed | 크리스마스 이브 | 13:00 | 조기폐장 | 13:00 ET |
| 2026-11-27 | Fri | 추수감사절 다음날 | 13:00 | 조기폐장 | 13:00 ET |
| 2026-12-24 | Thu | 크리스마스 이브 | 13:00 | 조기폐장 | 13:00 ET |

## 3. 공식 연간 일정에 없는 추가 휴장

| 날짜 | 사유 | 달력 판정 |
|---|---|---|
| 2025-01-09 | 카터 전 대통령 국가추도일(2024-12-30 별도 보도자료) | 휴장 |

## 5. 한계

- 달력은 **규칙 기반 예측**을 포함한다. 먼 미래(2028년 이후 등)의 임시 휴장·조기폐장은
  공지 시점에 달력 버전을 올려야 반영된다(고정 버전 `4.11.1` 사용).
- 2025-01-09 같은 임시 휴장은 연간 일정표에 없으므로 위 §3 에 따로 적었다.
- 달력 일정 범위(2009-01-01~2030-12-31) 밖 날짜와
  지원하지 않는 거래소는 앱이 **미확인**으로 남긴다(정상/오래됨을 단정하지 않는다).
- Nasdaq 은 자체 공지 문구를 따로 내지만, NYSE·Nasdaq 의 휴장·조기폐장 일정은 위 공식
  일정과 동일하게 운영된다(미국 주식 거래소 공통).

