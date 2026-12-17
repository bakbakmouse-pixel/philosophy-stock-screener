# 3단계 발굴 성능 검증 — 25종목 선정·비교 실행·공시 평가(참고, 블라인드 준수 `미검증`)

- 브랜치: `review/stage3-discovery-benchmark`
- 기준 SHA(승인된 2단계): `d83f3b566c7d65fda1ae6f03a0452bbf59a8c92c`
- 설계 SHA(뮤즈 비교 설계): `00d63b135bb9ee0e3115f769b59b2205c3ca5703` — `docs/reviews/stage3_discovery_design.md`
- 1차 푸시(25종목 고정, 결과 산출 전): `28fdceeea9d8879bc156c2a231dbb9a91d76e9f0`
- 2차 푸시(방식 A/B 실행·블라인드 공시 평가): `238ca5dfe78b915c06368d95f7a2025b1677a0b3` ← **이 실행의 고정 SHA**
- 3차 커밋(고정 입력 번들·오프라인 재현 명령·HSY 채점 보완): 재현 자료·표기 보완만, 결과 다시 만들지 않음.
- **4차 커밋(`2406235`, 2026-12-17)**: **방식 B 차입금 처리 수정** — '태그 못 찾으면 0' 경로 제거.
  방식 B 결과(`method_b.json`)만 다시 계산했고, 25종목 명단·방식 A 결과·고정 입력 번들은 그대로다. 상세 §8.
- 최종 SHA는 푸시 직후 보고에 `git rev-parse HEAD` 값으로 기재한다(고정 링크는 §7, 브랜치 기준).
- 담당: 피클(실행·기록) / 설계: 뮤즈 / 독립 검수: Dot / 최종 승인: 준서
- 작업 시각: 2026-12-17 22:44~ (KST)
- 고정 기준일: **2026-12-16 미국장 마감**(직전 완료 거래일). 2026-12-17 종가는 쓰지 않았다.
- 금지 준수: `src/screener_v3/` 무수정(0줄 변경), `--amend`·force push·`main` 병합·배포·4단계 착수 없음, 결과 확인 후 종목·업종·규칙 변경 없음

---

## 0. 진행표

| 번호 | 담당 | 완료 기준 | 실제 결과 | 증거 | 상태 |
|---|---|---|---|---|---|
| 1-0 | 피클 | `d83f3b5`에서 검수 브랜치 생성, `src/screener_v3/` 0줄 변경 | 브랜치 `review/stage3-discovery-benchmark` 생성, `git diff d83f3b5 -- src tests` **변경 0줄** | `git diff --stat`, `pytest` 396 passed | 통과 |
| 1-1 | 피클 | SIC 2000~2099 미국 상장사 전수 추출 | SEC EDGAR bulk submissions 전수(1,002,974건) 스캔 → SIC 2000~2099 제출사 **931개**, 미국 거래소 상장 티커 보유 **95개** | §1.2 · `repro_stage3/selection/sic20xx_all.json` | 통과 |
| 1-2 | 피클 | 제외 규칙 4종 기계 적용 | 95 → 95 → 73 → 65 → 64 (사유별 전수 기록) | §1.3 · `universe_steps.json` | 통과 |
| 1-3 | 피클 | 2026-12-16 시총 내림차순 상위 25 고정(동률 시 티커 알파벳순) | **25종목 고정**(순위·점수 산출 전 커밋 `28fdcee`) | `frozen_25.json` | 통과 |
| 1-4 | 피클 | 기존 50종목 밖 기업 최소 15개 | **20개**(50 안은 KO·PEP·MDLZ·HSY·GIS) → 교체 규칙 미발동 | §1.5 | 통과 |
| 2 | 피클 | 방식 A(승인 엔진 `d83f3b5`) 25종목 실행 | 25/25 실행 완료(첫 실행 2.8초, 캐시 재실행 0.1초). **FAIL 17 · HOLD 8 · PASS 0 · WATCH 0**, 총점 산출 **0개** → top 5 **0개(부족분 5)** | §2 · `repro_stage3/results/method_a.json` | 통과 |
| 3 | 피클 | 방식 B(ROIC·FCF 필터) 25종목 계산 | 25종목 중 **16개 계산·9개 결측**, top 5 = **MNST·HSY·PPC·DAR·GIS** | §3 · `repro_stage3/results/method_b.json` | 통과 |
| 4 | 피클 | 공시 평가(top 5 합집합, 8항목 16점) — **참고 평가** | 합집합 **5종목**(A 기여 0) 중 평가 완료 3(MNST 11·HSY 9·PPC 9), **평가 보류 2**(DAR·GIS — 항목 7 미확인). 블라인드(10-K·10-Q만) 준수는 **별도 기록 없음 → `미검증`** | §5 · `disclosure_scores.json` | 통과(단 블라인드 준수는 미검증) |
| 9 | 피클 | 고정 입력 번들·오프라인 재현 명령·HSY 채점 보완 | zip 9.2MB(78개 URL 응답·25종목 공시 캐시·채점 원문·체크섬) · 네트워크 0 재실행에서 A/B stable 다이제스트 **100% 일치** | §7.4 | 통과 |
| 5 | 피클 | 성공 조건 4개 판정·문서화·재현 번들·고정 링크(HTTP 200) | 조건 ①·② **판정 안 함(보류)**, ③ 대상 없음, ④ 통과 → **우위 결론 보류** | §6 · §7 | 통과 |
| 6 | 피클 | 최종 SHA에서 `pytest`·재현 스크립트 재실행 일치 | `pytest` 396 passed, 방법 A·B 재실행 결과 체크섬 동일 | §7.3 | 통과 |
| 10 | 피클 | 방식 B 차입금 처리 수정(0 대입 경로 제거)·6종목 회귀·25종목 원공시 대조 | 100시점 대조 완료(수정 전 불일치 39 → 수정 후 1, 그 1건은 원공시 주석으로 설명), 회귀 테스트 37 passed, 오프라인 재실행 A 불변·B `13d2f97…`, 네트워크 차단 0건 | §8 · `DEBT_AUDIT_25.md` · `tests/test_method_b_debt.py` | 통과(단 우위 판정은 보류 유지) |
| 7 | Dot | 독립 검수·필요 시 재실행 | 미실시(피클 작업 범위 밖) | — | 미검증 |
| 8 | 준서 | 최종 승인 | 미실시 | — | 미검증 |

---

## 1. 25종목 기계적 선정·고정 (`00d63b1` §1.2)

### 1.1 입력 원천(관측 시각·수집 방법)

| 원천 | 용도 | 관측 | 체크섬·비고 |
|---|---|---|---|
| `https://www.sec.gov/Archives/edgar/daily-index/bulkdata/submissions.zip` | SIC 2000~2099 **전수** 열거, 회사명·티커·거래소·10-K/10-Q/20-F 이력 | 2026-12-17 22:45 KST 수집, `content-length` 1,586,190,968, `last-modified` 2026-12-17 06:10:35 GMT | 4조각(400MB×3+386MB)으로 내려받아 seekable 결합, 엔트리 **1,002,974건** 전수 스캔(38초) · 조각 sha256 `selection/selection_checksums.txt` |
| `https://www.sec.gov/files/company_tickers_exchange.json` | 미국 거래소 교차 확인 | 2026-12-17 22:48 KST, 10,344행 | sha256 `732696f6…` |
| SEC `data.sec.gov/api/xbrl/companyfacts` | 주식수(dei 표지·us-gaap·희석주식수) | 2026-12-17 22:49~23:0x KST, 후보 65 CIK | `repro_stage3/tools/fetch_facts.py`로 재수집(캐시 353MB는 저장소에 넣지 않음) |
| SEC `data.sec.gov/submissions/CIK*.json` + `Archives` 원문 | 최신 10-K·최근 10-Q 원문(공시 평가) | 2026-12-17 23:1x KST | `results/filings_index.json`(accession·URL·글자수) |
| Yahoo Finance chart v8 `period1/period2` (일별 종가) | `as_of=2026-12-16` 종가 | 2026-12-17 22:49~23:0x KST | 엔진과 같은 엔드포인트. 조회 구간만 10일→400일 재시도(§1.6-3). `as_of` 이후 날짜는 버림 |
| 저장소 `out/v3_3_screen.json`(@`d83f3b5`) | 기존 50종목 대조 | 고정 파일 | 50종목 |

SEC 요청에는 `EDGAR_IDENTITY` 환경변수(이름·연락 이메일)를 쓴다. 이 문서·스크립트에는 **개인 이메일을 적지 않고** `"<YOUR_NAME> <YOUR_EMAIL>"` 자리표시자로 둔다. 유료 API·결제 없음.

### 1.2 전수 열거(1단계)

bulk submissions 1,002,974개 회사 JSON을 **전수** 훑어 `sic` 이 2000~2099 인 제출사 **931개**를 뽑았다(회사 단위, 티커 유무 무관).
이 중 티커가 있고 거래소가 NYSE·Nasdaq·Cboe·NYSE American·NYSEArca·AMEX 인 기업 **95개**를 "미국 상장"으로 확정했다(OTC 전용 28개, 무티커 808개 제외).
교차 확인: 95개 중 94개는 `company_tickers_exchange.json` 과 거래소가 일치했고, **UTZ 1개만 SEC 티커 인덱스에 없었다**(§1.6-2).

### 1.3 제외 단계(2~5단계, 기계 적용)

| 단계 | 규칙 | 통과 | 제외 | 제외 사유(전수는 `universe_steps.json`) |
|---|---|---|---|---|
| 1 | SIC 2000~2099 & 미국 거래소 상장 티커 보유 | 95 | 836 | OTC 전용·무티커 |
| 2 | 우선주·워런트·유닛·ETF·SPAC 제외 | 95 | 0 | 해당 없음 |
| 3 | 외국 상장 ADR(20-F 제출) 제외 | 73 | 22 | ABEV·BUD·CCEP·CCU·DEO·FMX·JBS·KOF·MICC·NOMD·OTLY·AKO-A·AFRI·CHSN·COOT·DDC·FAMI·IBG·STKH·TWG·WATR·WYHG |
| 4 | 최근 3개 회계연도 10-K 보유(10-K 3건 이상, 최신 10-K 제출이 기준일 18개월 내, 최근 3건 제출 간격 8~16개월) | 65 | 8 | SFD(간격 3,283일)·PRMB(2건)·IPST(2건)·OFRM(1건)·BUDA(1건)·CZZL·SUJA·AMSS(0건) |
| 5 | 2026-12-16 종가 확보 | 64 | 1 | **UTZ** — 엔진 경로(10일 창) 빈 응답 + SEC 티커 인덱스 미등재(§1.6-2). 400일 창 종가 $14.29가 있으나 시총 약 $1.25B로 25위 문턱($5.25B)의 1/4 → 25위 진입 불가, 결과에 영향 없음 |

### 1.4 고정 명단(2026-12-16 마감 시가총액 내림차순)

시가총액 = 2026-12-16 종가 × 발행주식수(SEC XBRL). 주식수 기준은 §1.6-1. 동률 없음.

| 순위 | 티커 | 회사 | CIK | SIC | 2026-12-16 종가 | 주식수(기준·기준시점) | 시가총액 | 기존 50 |
|---|---|---|---|---|---|---|---|---|
| 1 | `KO` | COCA COLA CO | 21344 | 2080 | $93.14 | 4,301,902,335 (dei 표지, 2026-10-26) | $400.68B | 포함 |
| 2 | `PEP` | PEPSICO INC | 77476 | 2080 | $136.10 | 1,362,741,092 (dei 표지, 2026-10-01) | $185.47B | 포함 |
| 3 | `MNST` | Monster Beverage Corp | 865752 | 2086 | $43.94 | 1,957,511,922 (dei 표지, 2026-10-30) | $86.01B | — |
| 4 | `MDLZ` | Mondelez International, Inc. | 1103982 | 2000 | $62.59 | 1,265,838,379 (dei 표지, 2026-10-26) | $79.23B | 포함 |
| 5 | `KDP` | Keurig Dr Pepper Inc. | 1418135 | 2080 | $32.33 | 1,360,948,350 (dei 표지, 2026-11-05) | $44.00B | — |
| 6 | `HSY` | HERSHEY CO | 47111 | 2060 | $167.28 | 202,839,656 (us-gaap 보통주, 2025-12-31 10-K) | $33.93B | 포함 |
| 7 | `ADM` | Archer-Daniels-Midland Co | 7084 | 2070 | $60.83 | 475,919,192 (dei 표지, 2026-10-30) | $28.95B | — |
| 8 | `KHC` | Kraft Heinz Co | 1637459 | 2030 | $23.31 | 1,183,828,946 (dei 표지, 2026-10-31) | $27.60B | — |
| 9 | `STZ` | CONSTELLATION BRANDS, INC. | 16918 | 2080 | $137.92 | 169,224,220 (10-Q 표지 직접 확인, 2026-09-30) | $23.34B | — |
| 10 | `TSN` | TYSON FOODS, INC. | 100493 | 2015 | $63.33 | 354,000,000 (최근 회계연도 희석, 2026-10-03) | $22.42B | — |
| 11 | `COKE` | Coca-Cola Consolidated, Inc. | 317540 | 2086 | $211.89 | 94,170,000 (FY2019 희석 9,417,000 × 2025-05-27 10:1 분할) | $19.95B | — |
| 12 | `BG` | Bunge Global SA | 1996862 | 2070 | $86.35 | 192,143,784 (dei 표지, 2026-10-27) | $16.59B | — |
| 13 | `GIS` | GENERAL MILLS INC | 40704 | 2040 | $30.29 | 534,687,144 (dei 표지, 2026-09-16) | $16.20B | 포함 |
| 14 | `BF-A` | BROWN FORMAN CORP | 14693 | 2080 | $28.59 | 466,733,000 (최근 회계연도 희석, 2026-04-30) | $13.34B | — |
| 15 | `SJM` | J M SMUCKER Co | 91419 | 2033 | $124.34 | 106,951,351 (dei 표지, 2026-11-17) | $13.30B | — |
| 16 | `MKC` | MCCORMICK & CO INC | 63754 | 2090 | $46.91 | 269,400,000 (최근 회계연도 희석, 2025-11-30) | $12.64B | — |
| 17 | `HRL` | HORMEL FOODS CORP /DE/ | 48465 | 2011 | $18.20 | 550,963,000 (최근 회계연도 희석, 2026-10-25) | $10.03B | — |
| 18 | `CELH` | Celsius Holdings, Inc. | 1341766 | 2086 | $34.13 | 250,556,309 (dei 표지, 2026-10-31) | $8.55B | — |
| 19 | `TAP` | MOLSON COORS BEVERAGE CO | 24545 | 2082 | $36.53 | 199,100,000 (최근 회계연도 희석, 2025-12-31) | $7.27B | — |
| 20 | `DAR` | DARLING INGREDIENTS INC. | 916540 | 2070 | $46.29 | 154,935,065 (dei 표지, 2026-11-05) | $7.17B | — |
| 21 | `PPC` | PILGRIMS PRIDE CORP | 802481 | 2015 | $29.85 | 238,112,010 (dei 표지, 2026-09-27) | $7.11B | — |
| 22 | `LW` | Lamb Weston Holdings, Inc. | 1679273 | 2030 | $51.13 | 137,780,447 (dei 표지, 2026-09-29) | $7.04B | — |
| 23 | `CAG` | CONAGRA BRANDS INC. | 23217 | 2000 | $13.00 | 477,411,517 (dei 표지, 2026-08-30) | $6.21B | — |
| 24 | `CPB` | CAMPBELL'S Co | 16732 | 2000 | $20.16 | 298,971,614 (dei 표지, 2026-12-03) | $6.03B | — |
| 25 | `INGR` | Ingredion Inc | 1046257 | 2040 | $84.21 | 62,287,538 (dei 표지, 2026-11-04) | $5.25B | — |

종목별 `accession`·원문 URL·소스 관측시각은 `repro_stage3/selection/frozen_25.json` 에 있다.

### 1.5 25위 경계와 교체 규칙

- 25위 `INGR` **$5.25B** ↔ 26위 `COCO` **$3.32B** — 25위 문턱 대비 58% 차이로 경계가 넓어, 주식수 기준의 소폭 오차로 명단이 뒤집히지 않는다.
- 26~29위: COCO $3.32B · FIZZ $3.22B · POST $3.20B · MZTI $2.93B
- 기존 50종목 밖 기업: **20개** (KO·PEP·MDLZ·HSY·GIS 5개만 50 안) → 규칙 4의 최소 15개 충족, **교체 없음**(교체 내역 빈 배열로 기록).

### 1.6 선정 시 처리한 데이터 특이사항(전부 기록, 종목 교체 아님)

1. **주식수 기준 규칙(사전 고정)**: ⓐ dei 표지 발행주식수(같은 접수번호의 클래스 값은 합산)가 기준일 400일 이내·양수이면 그 값 → ⓑ 없거나 오래되면 us-gaap 보통주 주식수(400일 이내) → ⓒ 그래도 없으면 최근 회계연도 희석 가중평균(연말 이후 분할은 배율 보정) → ⓓ 마지막으로 오래된 표지 값. 0으로 채우지 않음.
   - HSY는 2014년 표지값(223.8M) 대신 us-gaap 202,839,656주 사용(순위 6위 유지).
   - COKE는 2016년 표지(7.14M)가 낡아 FY 희석 9.417M × 10:1 분할(2025-05-27) = 94.17M. MNST는 2026-08-11 2:1 분할 후 표지 1.96B를 그대로 썼다.
2. **UTZ**: SEC `company_tickers.json`(2026-12-17 수집본)에 없어 엔진이 티커를 해석하지 못했고, 엔진 경로의 10일 창 종가 조회도 빈 응답이었다. 400일 창에서는 $14.29(2026-12-16)가 확인되나 CIK 1739566 facts의 최근 회계연도 희석주식수 87,773,614주로 계산한 시총이 약 $1.25B로 25위 문턱의 1/4 → 25개 명단에 영향 없음.
3. **가격 조회 재시도**: 엔진 `market.fetch_price_on()` 과 같은 Yahoo chart v8 엔드포인트를 쓰되, 10일 창이 빈 응답을 주는 종목이 있어 **조회 구간만 10일 → 400일**로 넓혀 재시도했다. `as_of` 이후 날짜 절단 규칙은 동일. **이전 날짜 종가로 대체하지 않았다.**
4. **STZ**: companyfacts에 `dei:EntityCommonStockSharesOutstanding` 이 아예 없어(HTTP 404) 최신 10-Q 표지에서 직접 확인 — Class A 169,198,487주 + Class 1 25,733주 = **169,224,220주**(2026-09-30, accession `0000016918-26-000040`).

---

## 2. 방식 A — 승인 엔진(`d83f3b5`) 실행

- 실행: `python3 tools/run_method_a.py` → `service.analyze_ticker(ticker, as_of="2026-12-16")` 25회(엔진·문턱 무수정, FORMULA_VERSION `v3-math-1.5.0`). 소요 2.8초.
- 입력 동일성: 25종목 전부 `filed_cutoff=2026-12-16`, `price_quote_date=2026-12-16`, `risk_free_quote_date=2026-12-16` (`as_of_mode` 필드로 확인). 가격 조회 실패 행 **0건**.

| 라벨 | 종목 수 | 종목 |
|---|---|---|
| FAIL | 17 | PEP·MDLZ·KDP·KHC·STZ·TSN·COKE·BG·GIS·SJM·MKC·CELH·TAP·DAR·LW·CAG·CPB |
| HOLD(근거 부족) | 8 | KO·MNST·HSY·ADM·BF-A·HRL·PPC·INGR |
| HOLD(가정 민감도) | 0 | — |
| WATCH | 0 | — |
| PASS | 0 | — |

- **FAIL 사유 집계**(복수 사유 포함): `NET_DEBT_OVER_5X_NI` 15 · `FREQUENT_LOSSES` 4 · `SHARE_DILUTION` 3 · `NEGATIVE_EQUITY` 1(COKE) · `GATE_INPUT_MISSING` 1.
- **HOLD 사유**: 8종목 전부 `OE_UNVERIFIED`(유지 CapEx·유지 운전자본 공시 근거 없음 → OE=N/A) + `VALUATION_INCOMPLETE`(DCF 미완 → 종합점수 N/A). 추가로 MNST는 `MISSING_CORE_INPUT`·`GATE_INPUT_MISSING`, HSY는 `STALE_SHARES`·`MARKET_CAP_NA`·`GATE_INPUT_MISSING`.
- **발굴 후보 vs 최종 PASS**: 발굴 후보(FAIL 제외) **8개**(전부 HOLD), 최종 PASS **0개**.
- **총점이 있는 후보 0개** → top 5 구성 불가, **부족분 5개**로 기록. 문턱을 낮추지 않았다.
  (2단계 승인 엔진은 OE 공시 근거가 없으면 종합점수를 내지 않는다. 2단계 50종목 실행에서도 동일하게 `HOLD 37 · FAIL 13`·PASS 0이었다 — 이는 엔진의 정상 동작이며 유지투자 근거 파일이 25종목 어디에도 없기 때문이다.)

---

## 3. 방식 B — 단순 ROIC·FCF 필터

> **⚠ 차입금 처리 수정(2026-12-17, 4차)**: 이 절의 표는 **수정 전(`fb73b61`)** 결과다.
> 그 시점 방식 B는 차입금 태그를 사다리에서 못 찾으면 **차입금을 0으로 넣는 경로**가 있었고,
> 그 때문에 `KO`(2024·2025), `MDLZ`(4개년), `KHC`(4개년), `GIS`(2개년), `DAR`(4개년), `PPC`(2개년) 등에서
> 차입금이 0 또는 부분 합산으로 들어갔다. 수정 후 결과·전후 비교·25종목 원공시 대조는 **§8**에 있다.
> **Top 5가 바뀌었다**: 수정 전 `MNST·HSY·PPC·DAR·GIS` → 수정 후 `MNST·HSY·STZ·PPC·INGR`(§8.4).

- 실행: `python3 tools/run_method_b.py`. 계산식은 설계 §2.2 그대로(§7.2에 구현 규칙 명시, 차입금은 §8.1).
- 결과(수정 전): **16개 계산 · 9개 결측**, top 5 = **MNST·HSY·PPC·DAR·GIS**.

| B순위 | 티커 | ROIC(3년 합산) | ROIC순위 | FCF 전환율 | FCF순위 | 순위합 | 기존 50 |
|---|---|---|---|---|---|---|---|
| 1 | `MNST` | 29.2% | 1 | 1.016 | 10 | 11 | — |
| 2 | `HSY` | 22.5% | 3 | 1.067 | 9 | 12 | 포함 |
| 3 | `PPC` | 19.7% | 4 | 1.112 | 8 | 12 | — |
| 4 | `DAR` | 13.3% | 9 | 1.546 | 3 | 12 | — |
| 5 | `GIS` | 11.2% | 10 | 1.357 | 4 | 14 | 포함 |
| 6 | `STZ` | 8.2% | 12 | 1.573 | 2 | 14 | — |
| 7 | `INGR` | 14.0% | 8 | 1.186 | 7 | 15 | — |
| 8 | `KO` | 26.2% | 2 | 0.574 | 15 | 17 | 포함 |
| 9 | `PEP` | 16.8% | 5 | 0.847 | 12 | 17 | 포함 |
| 10 | `TSN` | 4.8% | 16 | 2.385 | 1 | 17 | — |
| 11 | `MDLZ` | 15.1% | 7 | 0.862 | 11 | 18 | 포함 |
| 12 | `CPB` | 7.3% | 13 | 1.303 | 6 | 19 | — |
| 13 | `BF-A` | 15.2% | 6 | 0.668 | 14 | 20 | — |
| 14 | `HRL` | 6.3% | 15 | 1.317 | 5 | 20 | — |
| 15 | `LW` | 10.1% | 11 | 0.465 | 16 | 27 | — |
| 16 | `KDP` | 6.5% | 14 | 0.713 | 13 | 27 | — |

동률 처리(순위합 12·14·17·20·27): ROIC 높은 순 → 티커 알파벳순.

**결측 9종목과 사유**(0으로 채우지 않음):

| 티커 | 구분 | 사유 |
|---|---|---|
| `COKE` | ROIC | 자본 음수 연도 존재(2025-12-31, $2.4B 자사주 매입 후 결손) → 투하자본 결측(설계 §2.2) |
| `ADM` | ROIC | `us-gaap:OperatingIncomeLoss` 태그 없음(세전이익으로 대체하지 않음) |
| `BG` | ROIC | `us-gaap:OperatingIncomeLoss` 태그 없음 |
| `CELH` | ROIC | Σ평균투하자본 ≤ 0 (−$539백만, 3년 전 자본이 음수) |
| `KHC` | FCF | Σ순이익 ≤ 0 (−$247백만) |
| `SJM` | FCF | Σ순이익 ≤ 0 (−$626백만) |
| `TAP` | FCF | Σ순이익 ≤ 0 (−$68백만) |
| `CAG` | FCF | Σ순이익 ≤ 0 (−$416백만) |
| `MKC` | FCF | 2023-11-30 회계연도 OCF·CapEx·순이익 중 결측 |

---

## 4. 두 방식 비교

| 항목 | 방식 A(승인 엔진) | 방식 B(ROIC·FCF) |
|---|---|---|
| 비교 가능 후보 | 0 | 16 |
| top 5 | 없음(부족분 5) | MNST·HSY·PPC·DAR·GIS |
| 겹침 | — | A가 비어 겹침 0 |
| A만 찾은 기업 | 없음 | — |
| B만 찾은 기업 | — | 5개 전부 |
| top 5 중 기존 50 밖 | — | **4개**(MNST·PPC·DAR·GIS), HSY는 50 안 |

> 위 표는 **수정 전(`fb73b61`)** 방식 B 기준이다. 차입금 처리 수정(§8) 후 방식 B의 top 5는
> `MNST·HSY·STZ·PPC·INGR` 로 바뀌었고, 방식 A(비교 가능 후보 0)와의 관계·우위 결론 보류는 그대로다(§8.5).

---

## 5. 공시 평가(8항목 × 5종목, 16점) — 참고 평가

> **이 절의 위치(3차 보완)**
> - 이 채점은 **방식 B 후보 5개에 대한 참고 평가**이며, A·B **우위 판정에는 쓰지 않았다**(§6의 ①·② 판정 보류는 A top 5가 없다는 사실만으로 결정됐다. 채점표는 그 판정의 근거가 아니다).
> - 채점은 **10-K·10-Q 원문만** 보고 하도록 설계했으나, 블라인드(주가·엔진 점수·필터 순위를 보지 않음)를 **확인할 별도 기록이 없다 → 블라인드 준수는 `미검증`**이다. 채점자 1인·기록 미비라는 한계를 인정한다.
> - 채점 근거에서 **시장 주가 언급을 제거**했다(HSY 항목 6에 병기돼 있던 시장 주가 표기를 빼고 10-K Item 5·Item 7 원문 근거만 남김). 점수·종목·총점은 바꾸지 않았다(MNST 11 · HSY 9 · PPC 9 · DAR/GIS 보류).

- 대상: 양쪽 top 5 **합집합(중복 제거)** = `MNST·HSY·PPC·DAR·GIS` (A가 후보를 내지 못해 5개 전부 B 기여).
- 방법: 각 기업 **최신 10-K와 최근 10-Q 원문만** 보고 채점하도록 했다(주가·엔진 점수·필터 순위는 채점 기준에서 제외). 점수마다 `accession`과 항목 위치를 붙였다. 근거를 못 찾은 항목은 `미확인`(0점과 구분), 하나라도 있으면 **평가 보류**로 총점에서 제외(0점·비례 환산 없음). **블라인드 준수의 증빙 기록은 없다(`미검증`).**
- 원문: `repro_stage3/results/filings_index.json`(accession·URL·글자수), 채점 원문 텍스트는 `filings/`(저장소에는 넣지 않고 accession·URL만 고정).

| 항목 | MNST | HSY | PPC | DAR | GIS |
|---|---|---|---|---|---|
| 1 매출 지속성 | 2 | 1 | 1 | 1 | 1 |
| 2 가격 결정력 | 2 | 1 | **0** | 1 | 1 |
| 3 고객·채널 집중 | 1 | 1 | 2 | 1 | 1 |
| 4 부채 만기 구조 | 2 | 2 | 2 | 2 | 2 |
| 5 회계 신뢰성 | 1 | 1 | 1 | 1 | 1 |
| 6 자본 배분 | 1 | 1 | 2 | 1 | **0** |
| 7 경영진·지배구조 | 1 | 1 | **0** | 미확인 | 미확인 |
| 8 반대 근거의 강도 | 1 | 1 | 1 | 1 | 1 |
| **총점(16)** | **11** | **9** | **9** | 보류 | 보류 |
| 치명적 결격 | 없음 | 없음 | 없음 | 없음 | 없음 |

핵심 근거(전문 인용은 `repro_stage3/results/disclosure_scores.json`):

- **MNST 11점** — 10-K `0001104659-26-020831`: Item 1 "Distribution Agreements"(병입사와 최대 20년 계약), Item 7 "Pricing Actions"(가격 인상 후 케이스 물량 +13.3%·매출총이익률 55.8%), Coca-Cola Consolidated가 순매출 약 10%(집중), 차입금 0·리볼버 $500M(2029-05), 비GAAP gross billings·Alcohol Brands 손상 $53.7M, TCCC 20% 초과 지분 관련 변경지배 조항.
- **HSY 9점** — 10-K `0001628280-26-008586`: Item 7 가격실현 +6%·물량 −1%(탄력성), Item 1 McLane 27%(도매 유통), 노트 2028/2030/2032/2035 분산, 상품파생 평가손실 $491.0M, 2023년 Hershey Trust로부터 100만주를 $239.91에 매입한 관련자 거래(10-K Item 5·Item 7 원문 근거), Class B 54.6백만주(Trust).
- **PPC 9점** — 10-K `0000802481-26-000011`: 미국 부문 파운드당 가격 +0.1%p로 가격 인상 효과 없음 + 고객이 "opposing price increases"(2=0점), 최대 2개 고객 16.8%(집중 낮음, 3=2점), 노트 2031/2034·리볼버 2027/2028, 특별배당 $1.5B(6=2점), **JBS 82.28% 지배 + 최종 지배주주 leniency agreement(2009~2015 불법 지급, 벌금 R$3.5B)**(7=0점).
- **DAR 보류** — 10-K `0000916540-26-000008`: 미국 원료 91% 다년 formula 계약, 상위 10개 고객 40%, 총차입금 $3.9B·노트 2027/2030/2032, Adjusted EBITDA 조정, 1989년 이후 배당 없음. **항목 7은 Part III(Item 10~12)가 위임장 참조로 편입돼 10-K·10-Q에 보유·보상 공시가 없어 `미확인`** → 총점 제외.
- **GIS 보류** — 10-K `0001628280-26-046466`: 유기적 순매출 −2%·가격실현 긍정적(2=1점), 상위 5개 고객 54~66%·Walmart 10% 이상, 노트 2027~2032 분산, **North America Pet 영업권 $1,500M + 브랜드 $303M 손상(6=0점)**, 항목 7 `미확인` → 총점 제외.

평균: 설계 §4의 규칙상 **양쪽 top 5 중 평가 보류가 하나라도 있으면 평균을 계산하지 않는다** → B 5개 중 2개가 보류여서 **평균 산출 불가**(A는 top 5 자체가 없음).

---

## 6. 성공 조건 판정(사전 고정 §5)

| 조건 | 판정 | 근거 |
|---|---|---|
| ① A top 5 평균 ≥ B 평균 + 2 | **판정 안 함(보류)** | A top 5 0개 → 평균 없음. 설계 §3 "한쪽이라도 5개 미만이면 우위 결론 보류, 성공 조건 1·2 판정 안 함" |
| ② A top 5 중 50 밖 ≥2개 & 최소 1개 10점 이상 | **판정 안 함(보류)** | A top 5 없음 |
| ③ A top 5 치명적 결격 0 | **대상 없음** | A top 5가 비어 판정 대상이 없다(치명적 결격은 평가 5종목 모두 없음) |
| ④ HOLD·자료 부족 건수·사유 전부 기록 | **충족** | §2(HOLD 8·FAIL 17 및 사유), §3(결측 9 및 사유) |

**결론: "발굴 성능이 단순 필터보다 낫다"고 말할 수 없다 — 판정 보류.** 이유는 방식 A가 이 유니버스에서 **비교 가능한 후보를 하나도 내지 못했기 때문**이다(승인 엔진은 유지투자 공시 근거가 없으면 OE=N/A → HOLD·종합점수 N/A). 방식 A의 성능이 나쁘다는 뜻도, 방식 B가 우월하다는 뜻도 아니며, **A로 순위를 매길 수 있는 입력이 없었다**는 사실만 확정된다.

해석 한계: 한 업종(SIC 2000~2099)·한 기준일(2026-12-16) 스냅샷이다. 수익률 백테스트가 아니며 전체 시장에서의 우월성을 주장하지 않는다. 공시 평가는 10-K·10-Q 원문만 사용했고 위임장·8-K는 보지 않았다(다만 **블라인드 준수를 확인할 별도 기록이 없어 `미검증`**이며, 이 채점은 우위 판정에 쓰지 않은 **참고 평가**다).

---

## 7. 재현·고정 링크

### 7.1 파일

| 경로 | 내용 |
|---|---|
| `docs/reviews/stage3_frozen_25.json` | 고정 25종목·선정 단계·근거(1차 푸시 커밋에 포함) |
| `docs/reviews/repro_stage3/selection/` | 선정 입력·출력 JSON + `selection_checksums.txt`(sha256) |
| `docs/reviews/repro_stage3/tools/` | 선정·실행·채점 스크립트(collect_sic20xx·select_step1·fetch_facts·compute_mcap·freeze_25·run_method_a·run_method_b·fetch_filings·multifile) |
| `docs/reviews/repro_stage3/results/method_a.json` | 25종목 엔진 결과(라벨·사유·가격·기준일 메타) |
| `docs/reviews/repro_stage3/results/method_b.json` | 25종목 ROIC/FCF 계산·결측 사유·순위 (**차입금 수정 후**, §8) |
| `docs/reviews/repro_stage3/results/method_b_fb73b61.json` | **수정 전**(`fb73b61`) 방식 B 결과 사본 — 전후 비교 기준 |
| `docs/reviews/repro_stage3/results/debt_audit_25.json` | 25종목 × 4시점 차입금 원공시 대조(대차대조표 줄·accession·수정 전/후·판정) |
| `docs/reviews/repro_stage3/DEBT_AUDIT_25.md` | 위 대조표의 표본(100시점, 종목별) — §8.3 |
| `docs/reviews/repro_stage3/tests/test_method_b_debt.py` | 방식 B 차입금 회귀 테스트(6종목 24시점 + 합계·결측 경로) |
| `docs/reviews/repro_stage3/tools/audit_debt_25.py` | 위 대조표 생성기(10-K R-file 대차대조표 ↔ 해석기) |
| `docs/reviews/repro_stage3/results/disclosure_scores.json` | 8항목 채점표(점수·근거·accession·위치·미확인) — **참고 평가·블라인드 `미검증` 표기 포함** |
| `docs/reviews/repro_stage3/results/filings_index.json` | 채점에 쓴 10-K/10-Q accession·URL·글자수 |
| `docs/reviews/repro_stage3/results/results_checksums.txt` | 결과·입력 sha256 |
| `docs/reviews/repro_stage3/tools/replay_offline.py` | **고정 입력 번들만으로 네트워크 0 재실행 + A/B 다이제스트 대조** |
| `docs/reviews/repro_stage3/input_checksums.txt` | 번들 입력별 SHA256(바이트 크기 포함, 144행) |

### 7.2 방식 B 구현 규칙(설계 §2.2 대응)

- 연차 값: `filed ≤ 2026-12-16` 인 XBRL 사실만, 340~380일 구간, `period_end` 별 최신 `filed`.
- 영업이익: `us-gaap:OperatingIncomeLoss` **만**(세전이익 대체 없음). 세전이익: `IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest` → `…MinorityInterestAndIncomeLossFromEquityMethodInvestments`. 법인세: `IncomeTaxExpenseBenefit`. 순이익: `NetIncomeLoss` → `NetIncomeLossAvailableToCommonStockholdersBasic` → `ProfitLoss`. CapEx: `PaymentsToAcquirePropertyPlantAndEquipment` → `PaymentsToAcquireProductiveAssets` → `PaymentsToAcquireOtherPropertyPlantAndEquipment` → `PaymentsForCapitalImprovements`.
- 투하자본 = **총차입금 + 총자본 − 현금및현금성자산**(연평균 (기초+기말)/2).
- **총차입금(2026-12-17 수정)**: 대차대조표 차입금 **줄 단위 합산** — 장기차입금(비유동) + 장기차입금 유동분(current portion) + 단기차입금(상업어음·지급어음·단기차입). `us-gaap` 표준 태그와 회사 고유 네임스페이스 태그를 이름 규칙으로 전수 검색한다.
  - 합계 태그(`DebtLongtermAndShorttermCombinedAmount`, `LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities`, `LongTermDebt` 등)와 구성항목이 같은 값이면 **합계만** 쓴다(이중계상 금지). 값이 같은 중복 태그도 하나만 센다.
  - 차입금 태그가 **전무**할 때만 0(무차입). 태그는 있는데 장기/유동분/단기 구분이나 합계 여부를 확정할 수 없으면 **차입금 미확인 → ROIC 결측**(0으로 채우지 않는다).
  - 차입금 정의에서 **금융리스부채는 제외**한다(회사가 차입금 줄에 포함해 공시한 경우는 그대로 반영). 근거·원공시 대조는 §8.3.
- 재무상태표 시점 4개(3년 전 연말 포함) 필수, Σ평균투하자본 > 0, 자본 음수 연도 없음. 연속 3개 회계연도(간격 340~400일) 필수. 하나라도 어긋나면 ROIC 결측.

### 7.3 최종 SHA 검증

- `python3 -m pytest -q` → **396 passed**(`src/`·`tests/` 변경 0줄).
- 재현: `run_method_a.py` → `method_a.json`, `run_method_b.py` → `method_b.json` 재실행 시 체크섬 동일(§7.1 `results_checksums.txt`).
- **오프라인 재현(3차 추가, 4차 갱신)**: 고정 입력 번들만으로 네트워크를 코드로 차단한 재실행에서
  A `74f7905289a487644e77a4df47004dd6a79c23975ef3d940b381b2e4abdb9cde`(**수정 전후 동일**, 승인 엔진 무변경),
  B `13d2f97ef34f96dea8517414d43ec5867d25954dfa263b512817bf96e88141f7`(4차 차입금 수정 반영 — 수정 전 값은 `e556bf5c…`) — §7.4·§8.6.
- 채점표 `disclosure_scores.json` stable 다이제스트는 2차 `21a1eb45…` → 3차 `3a1bcb6f…` 로 바뀌었다.
  원인은 **HSY 항목 6 근거의 시장 주가 언급 제거**와 **참고 평가·블라인드 `미검증` 필드 추가**뿐이며, 점수·총점·종목은 그대로다.
  방식 A·B 결과 파일은 2차와 **바이트 동일**하다(`2fec6cb5…`, `9e1c86d1…`).

### 7.4 고정 입력 번들·오프라인 실행(네트워크 0)

**번들**(`238ca5d` 실행에 실제로 쓰인 바이트):

- zip: `https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/repro/stage3-frozen-inputs/stage3-frozen-inputs-238ca5d.zip`
- 체크섬: `…/repro/stage3-frozen-inputs/input_checksums.txt`(입력별 SHA256, 144행) · `…/stage3-frozen-inputs-238ca5d.zip.sha256`(zip 전체)
- zip 크기·SHA256: **9,174,647B** · `94d90098230908dc8249f44b02f941291fe35e462a9dee39c17e71b7c6dd1364`
- 내용: `cache/screener/companyfacts/CIK*.json`(25종목 공시 캐시 + `.meta.json`), `cache/screener/company_tickers.json`,
  `out/frozen_25.json`·`out/mcap.json`(2026-12-16 종가·시총 스냅샷)·`out/sic20xx_all.json`·`out/universe_steps.json`,
  `selection/company_tickers_exchange.json`, `inputs/price_snapshot_2026-12-16.json`, `inputs/risk_free_2026-12-16.json`,
  `http/`(엔진이 요청한 **78개 URL** 응답 기록 — SEC 26 + Yahoo 시세 25·분할 25·^TNX 1 + 미 재무부 CSV 1),
  `filings/`(공시 채점에 쓴 10-K·10-Q 평문 6종목), `tools/`
- 포함하지 않은 것: SEC bulk submissions 원본(1,586,190,968B, 4조각). 선정 재실행에만 필요하고 A/B 재현에는 쓰이지 않는다.
  조각 sha256 은 `out/selection_checksums.txt` 에 있다.

**실행 명령**(저장소 clone 뒤 그대로):

```bash
# 1) 기준 SHA 체크아웃
git clone https://github.com/bakbakmouse-pixel/philosophy-stock-screener.git && cd philosophy-stock-screener
git checkout 238ca5dfe78b915c06368d95f7a2025b1677a0b3
# 2) 번들 내려받기(주소는 위 raw)
curl -fL -o stage3-frozen-inputs-238ca5d.zip \
  https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/repro/stage3-frozen-inputs/stage3-frozen-inputs-238ca5d.zip
# 3) 오프라인 재실행(A·B) — socket·urlopen 차단, 기대 stable 다이제스트와 일치하면 exit 0
python3 docs/reviews/repro_stage3/tools/replay_offline.py --bundle stage3-frozen-inputs-238ca5d.zip
#    (입력은 번들 그대로. 실행 코드는 기본이 저장소 최신본이며 `--tools bundle` 로 238ca5d 당시 코드를 돌릴 수 있다)
```

**내가 실제로 돌린 출력(원문확인, 2026-12-17 KST)**:

```
method_a.json   74f7905289a487644e77a4df47004dd6a79c23975ef3d940b381b2e4abdb9cde
                기대 74f7905289a487644e77a4df47004dd6a79c23975ef3d940b381b2e4abdb9cde  → 일치
method_b.json   13d2f97ef34f96dea8517414d43ec5867d25954dfa263b512817bf96e88141f7
                기대 13d2f97ef34f96dea8517414d43ec5867d25954dfa263b512817bf96e88141f7  → 일치
기록 응답 사용: 52~58건 / 서로 다른 URL 52개  ← 호출 건수는 스레드 메모리 캐시 경합으로 달라진다(URL 52개는 고정)
차단된 네트워크 시도: 0건
판정: 재현 성공 — 238ca5d 결과와 100% 동일(stable)
```

- 캐시 유효기간(TTL 7일)이 지난 뒤에도 같은 결과가 나오는지 확인하려고, 공시 캐시의 `fetched_at` 을 2026-01-01 로 되돌린
  변형 실행을 따로 돌렸다 → 기록 응답 **78개 URL 전부** 사용, 차단된 네트워크 시도 0건, A/B 다이제스트 **동일**.
- 음성 대조: 번들 기록에서 분할 응답 1개를 빼고 돌리면 `OFFLINE: 번들에 없는 URL 요청 — …MNST…events=split` 로
  **중단(exit 2)** — 기록에 없는 응답을 임의로 대체하지 않는다는 것을 확인했다.
- 기록된 Yahoo 종가 25개는 `inputs/price_snapshot_2026-12-16.json` 의 값과 25/25 일치(±1e-6).
- 개인 이메일: 보고서·스크립트·번들 안 어떤 파일에도 넣지 않았다(`"<YOUR_NAME> <YOUR_EMAIL>"` 자리표시자 유지).

### 7.5 고정 링크(브랜치 기준, 최종 SHA에서 HTTP 200 확인)

- 25종목: `https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/review/stage3-discovery-benchmark/docs/reviews/stage3_frozen_25.json`
- 방식 A 결과: `https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/review/stage3-discovery-benchmark/docs/reviews/repro_stage3/results/method_a.json`
- 방식 B 결과: `…/blob/review/stage3-discovery-benchmark/docs/reviews/repro_stage3/results/method_b.json`
- 공시 채점표: `…/blob/review/stage3-discovery-benchmark/docs/reviews/repro_stage3/results/disclosure_scores.json`
- 차입금 원공시 대조표: `…/blob/review/stage3-discovery-benchmark/docs/reviews/repro_stage3/DEBT_AUDIT_25.md` · 원자료 `…/results/debt_audit_25.json`
- 수정 전 방식 B 결과 사본: `…/blob/review/stage3-discovery-benchmark/docs/reviews/repro_stage3/results/method_b_fb73b61.json`
- raw(내려받기): `https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/review/stage3-discovery-benchmark/docs/reviews/repro_stage3/results/method_b.json`
- 고정 입력 번들(zip·raw, HTTP 200 확인): `https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/repro/stage3-frozen-inputs/stage3-frozen-inputs-238ca5d.zip`
- 입력 체크섬: `https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/repro/stage3-frozen-inputs/input_checksums.txt`

---

## 8. 차입금 처리 수정(2026-12-17) — 방식 B 재계산

### 8.1 무엇을 고쳤나

**문제**: `fb73b61` 방식 B의 투하자본 차입금 사다리는 정해진 태그 순서(`DebtLongtermAndShorttermCombinedAmount` → `LongTermDebt` → `LongTermDebtNoncurrent` …)로만 찾고,
**어느 단계에서도 태그를 못 찾으면 차입금을 `0`(무차입)으로 넣는 경로**(`else: debt = 0.0; used = {"none": True}`)가 있었다.
그래서 실제로는 대차대조표에 장기차입금이 있는데도 태그 이름이 사다리 밖이면(예: `LongTermDebtAndCapitalLeaseObligations` 만 쓰는 회사) 차입금 0 → **투하자본 과소 → ROIC 과대**가 됐다.

**수정 내용**(`docs/reviews/repro_stage3/tools/run_method_b.py`):

1. **0 으로 채우는 경로 제거.** 차입금 태그가 **전무**한 경우에만 0(무차입). 태그는 있는데 장기/유동분/단기 구분이나 합계 여부를 확정할 수 없으면 **차입금 미확인 → ROIC 결측**.
2. **대차대조표 줄 단위 합산**: 장기차입금(비유동) + 장기차입금 유동분(current portion) + 단기차입금(상업어음·지급어음·단기차입). `us-gaap` 표준 태그뿐 아니라 **회사 고유 네임스페이스 태그**까지 이름 규칙으로 전수 검색하고, 자산·공정가치·만기표·발행비용 등 차입금이 아닌 태그는 제외.
3. **이중계상 금지**: 값이 같은 중복 태그는 하나만, 어떤 태그 값이 다른 항목들의 합과 같으면 그 태그가 **합계**이므로 구성항목을 빼고 합계만 사용. `DebtCurrent`(단기+유동분 총액)가 구성합보다 크면 총액만 사용.
4. **교차검증**: `...IncludingCurrentMaturities`(유동분 포함 총액)와 `DebtLongtermAndShorttermCombinedAmount`(장단기 합계)가 구성합과 1% 넘게 어긋나면 **결측**.
5. 근거 보존: 시점별로 사용한 태그·accession·검증 메모를 `method_b.json` 의 `detail.roic_detail.ic_points[].debt_*` 에 남긴다.

### 8.2 6종목 집중 회귀 검증 (원공시 대조)

10-K 연결 재무상태표(SEC R-file)의 차입금 줄과 대조한 값이다. `수정 전` 이 0 또는 부분 합산이던 시점이 모두 바로잡혔다.

| 티커 | 회계연도 말 | 공시 accession | 원공시 차입금 줄(태그) | 수정 전 | 수정 후 |
|---|---|---|---:|---:|---:|
| `DAR` | 2022-12-31 | 0000916540-23-000007 | Current portion of long-term debt(`LongTermDebtAndCapitalLeaseObligationsCurrent`); Long-term debt, net of current portion(`LongTermDebtAndCapitalLeaseObligations`) | 0 | 3,384,815,000 |
| `DAR` | 2023-12-30 | 0000916540-24-000009 | 〃 | 0 | 4,427,073,000 |
| `DAR` | 2024-12-28 | 0000916540-25-000008 | 〃 | 0 | 4,041,998,000 |
| `DAR` | 2026-01-03 | 0000916540-26-000008 | 〃 | 0 | 3,937,460,000 |
| `KO` | 2022-12-31 | 0000021344-23-000011 | Loans and notes payable(`ShortTermBorrowings`); Current maturities of long-term debt(`LongTermDebtCurrent`); Long-term debt(`LongTermDebtNoncurrent`) | 38,922,000,000 | 39,149,000,000 |
| `KO` | 2023-12-31 | 0000021344-24-000009 | Loans and notes payable(`NotesAndLoansPayable`); Current maturities(`LongTermDebtCurrent`); Long-term debt(`LongTermDebtNoncurrent`) | 41,716,000,000 | 42,064,000,000 |
| `KO` | 2024-12-31 | 0000021344-25-000011 | Loans and notes payable(`NotesAndLoansPayable`); Current maturities(`LongTermDebtAndCapitalLeaseObligationsCurrent`); Long-term debt(`LongTermDebtAndCapitalLeaseObligations`) | **0** | 44,522,000,000 |
| `KO` | 2025-12-31 | 0001628280-26-010047 | 〃 | **0** | 45,492,000,000 |
| `MDLZ` | 2022-12-31 | 0001103982-23-000006 | Short-term borrowings(`ShortTermBorrowings`); Current portion(`LongTermDebtAndCapitalLeaseObligationsCurrent`); Long-term debt(`LongTermDebtAndCapitalLeaseObligations`) | **0** | 22,933,000,000 |
| `MDLZ` | 2023-12-31 | 0001103982-24-000019 | 〃 | **0** | 19,408,000,000 |
| `MDLZ` | 2024-12-31 | 0001103982-25-000030 | 〃 | **0** | 17,749,000,000 |
| `MDLZ` | 2025-12-31 | 0001628280-26-005345 | 〃 | **0** | 21,205,000,000 |
| `KHC` | 2022-12-31 | 0001637459-23-000009 | Commercial paper and other short-term debt(`ShortTermBorrowings`); Current portion(`LongTermDebtAndCapitalLeaseObligationsCurrent`); Long-term debt(`LongTermDebtAndCapitalLeaseObligations`) | **0** | 20,070,000,000 |
| `KHC` | 2023-12-30 | 0001637459-24-000018 | 〃 | **0** | 20,032,000,000 |
| `KHC` | 2024-12-28 | 0001637459-25-000011 | Current portion(`LongTermDebtAndCapitalLeaseObligationsCurrent`); Long-term debt(`LongTermDebtAndCapitalLeaseObligations`) | **0** | 19,869,000,000 |
| `KHC` | 2025-12-27 | 0001637459-26-000009 | 〃 | **0** | 21,219,000,000 |
| `GIS` | 2023-05-28 | 0001193125-23-177500 | Current portion(`LongTermDebtAndCapitalLeaseObligationsCurrent`); Notes payable(`ShortTermBorrowings`); Long-term debt(`LongTermDebtAndCapitalLeaseObligations`) | **0** | 11,705,900,000 |
| `GIS` | 2024-05-26 | 0001193125-24-168943 | 〃 | **0** | 12,930,100,000 |
| `GIS` | 2025-05-25 | 0001193125-25-147079 | 〃 | 14,878,600,000 | 14,878,600,000 |
| `GIS` | 2026-05-31 | 0001628280-26-046466 | 〃 | 13,538,000,000 | 13,538,000,000 |
| `PPC` | 2022-12-25 | 0000802481-23-000013 | Current maturities(`LongTermDebtCurrent`); Long-term debt, less current maturities(`ppc_LongtermDebtExcludingCurrentMaturitiesNet`) | **0** | 3,192,711,000 |
| `PPC` | 2023-12-31 | 0000802481-24-000015 | 〃 | 3,341,515,000 | 3,341,515,000 |
| `PPC` | 2024-12-29 | 0000802481-25-000011 | Current maturities(`LongTermDebtCurrent`); Long-term debt, less current maturities(`LongTermDebtNoncurrent`) | 3,206,971,000 | 3,206,971,000 |
| `PPC` | 2025-12-28 | 0000802481-26-000011 | Current maturities(`LongTermDebtCurrent`); Long-term debt, less current maturities(`ppc_LongTermDebtExcludingCurrentMaturitiesNet`) | **0** | 3,094,037,000 |

- `PPC`는 장기차입금 줄을 회사 고유 태그(`ppc_…`)로 공시한다 — 사다리가 찾지 못해 0이 되던 대표 사례다.
- 회귀 테스트로 고정: `docs/reviews/repro_stage3/tests/test_method_b_debt.py`(6종목 24시점 + 합계·결측 경로).

### 8.3 25종목 전수 대조 (100시점)

- **25종목 × 4개 연말 = 100시점 전부**를 10-K 연결 재무상태표와 대조했다(표본: `DEBT_AUDIT_25.md`, 원자료: `results/debt_audit_25.json`).
- **수정 전 차입금이 대차대조표와 불일치한 시점 39개** → **수정 후 1개**(`CELH` 2025-12-31, 아래 주석).
- 차입금 0(무차입) 시점 6개 — `MNST` 2022·2023·2025, `CELH` 2022·2023·2024. 모두 대차대조표에 차입금 줄이 없는 것을 확인했다(금융리스부채는 차입금 정의에서 제외 → `CELH` 2022~2024 는 금융리스만 있고 이자부 차입 없음).
- **차입금 미확인으로 결측이 된 시점은 0개** — 25종목 모두 대차대조표 줄과 합계 태그로 확정됐다(결측 경로 자체는 회귀 테스트로 고정).
- 주석 — `CELH` 2025-12-31: 대차대조표에 유동분 줄을 따로 두지 않고 $7,000,000 유동분이 다른 줄에 포함돼 있다. `LongTermDebt`(676,926,000) = `LongTermDebtNoncurrent`(669,926,000) + `LongTermDebtCurrent`(7,000,000) 로 확인되므로 676,926,000 을 쓴다(대차대조표 차입금 줄 합 669,926,000 과 1.0% 차이).

### 8.4 수정 전(`fb73b61`) vs 수정 후 — ROIC·순위·Top 5

| 티커 | 수정 전 ROIC | 수정 후 ROIC | B순위 전→후 | 비고 |
|---|---:|---:|---|---|
| `KO` | 26.2% | **16.2%** | 8→11 | 2024·2025 차입금 0 → 44.5B·45.5B |
| `PEP` | 16.8% | **18.0%** | 9→6 | 장기차입금 유동분 3.1~4.0B 이중계상 제거 |
| `MNST` | 29.2% | 29.2% | 1→1 | 변동 없음(무차입 확인) |
| `MDLZ` | 15.1% | **8.5%** | 11→14 | 4개년 차입금 0 → 17.7~22.9B |
| `KDP` | 6.5% | 6.2% | 16→16 | 단기차입+유동분 총액 반영 |
| `HSY` | 22.5% | 22.5% | 2→2 | 변동 없음(기존 계산이 원공시와 일치) |
| `ADM` | 결측 | 결측 | — | 사유 동일(`OperatingIncomeLoss` 없음) |
| `KHC` | 3.1% | **2.2%** | — | 4개년 차입금 0 → 약 20B. FCF 결측이라 순위 없음 |
| `STZ` | 8.2% | 8.2% | 6→**3** | 값 동일, 다른 종목 하락으로 순위 상승 |
| `TSN` | 4.8% | **3.3%** | 10→9 | 장기차입금 7.6~9.7B 누락 보정 |
| `COKE` | 결측 | 결측 | — | 사유 동일(자본 음수) |
| `BG` | 결측 | 결측 | — | 사유 동일(`OperatingIncomeLoss` 없음) |
| `GIS` | 11.2% | **8.1%** | 5→7 | 2023·2024 차입금 0 → 11.7B·12.9B |
| `BF-A` | 15.2% | 15.2% | 13→13 | 변동 없음 |
| `SJM` | 1.6% | 1.6% | — | FCF 결측 |
| `MKC` | 8.6% | 8.6% | — | FCF 결측 |
| `HRL` | 6.3% | 6.3% | 14→12 | 값 동일 |
| `CELH` | 결측 | 결측 | — | ROIC 결측(Σ평균투하자본 ≤ 0) 유지 |
| `TAP` | 0.2% | 0.2% | — | FCF 결측 |
| `DAR` | 13.3% | **6.9%** | 4→8 | 4개년 차입금 0 → 3.4~4.4B |
| `PPC` | 19.7% | **16.1%** | 3→4 | 2022·2025 차입금 0 → 3.2B·3.1B |
| `LW` | 10.1% | 10.3% | 15→15 | 중복 합산 제거(4.16B→3.82B 등) |
| `CAG` | 0.4% | 0.4% | — | FCF 결측 |
| `CPB` | 7.3% | 7.3% | 12→10 | 값 동일 |
| `INGR` | 14.0% | 14.0% | 7→**5** | 값 동일, 다른 종목 하락으로 순위 상승 |

- 계산·결측 종목 수는 **16 · 9** 로 그대로다(결측 9종목과 사유도 수정 전과 동일 — 차입금 때문에 새로 결측된 종목은 없다).
- **Top 5**: 수정 전 `MNST·HSY·PPC·DAR·GIS` → 수정 후 **`MNST·HSY·STZ·PPC·INGR`**.
  빠진 종목 `DAR`(4→8위)·`GIS`(5→7위), 새로 든 종목 `STZ`(6→3위)·`INGR`(7→5위).
- FCF 전환율·Σ순이익·CapEx 등 차입금 외 입력은 수정하지 않았다.

### 8.5 Top 5 가 바뀐 경우의 처리 (기존 채점과의 구분)

- §5의 공시 채점(`MNST` 11 · `HSY` 9 · `PPC` 9 · `DAR`/`GIS` 보류)은 **수정 전(`fb73b61`) Top 5 목록에 대한 참고 평가**다. 새 Top 5에 그대로 전용하지 않는다.
  - 유지되는 종목: `MNST`·`HSY`·`PPC` — 수정 전과 같은 종목·같은 채점을 참고값으로만 둔다.
  - 빠진 종목: `DAR`·`GIS` — 수정 전 Top 5 기준 채점이며, 새 Top 5 순위 판단에는 쓰지 않는다.
- **새로 든 `STZ`·`INGR` 은 미채점(`미검증`)** — 공시 채점을 하지 않았고, 억지 채점도 하지 않는다.
- 따라서 새 Top 5 전체에 대한 공시 관점 근거는 **부분(3/5) 미검증** 상태다.
- **A·B 우위 결론 보류는 그대로 유지된다**(§6): 방식 A의 비교 가능 후보가 여전히 0이므로 순위 비교 자체가 성립하지 않는다. 이번 수정은 방식 B의 계산 오류를 고친 것이지 A·B 우위 판정을 바꾼 것이 아니다.

### 8.6 재현·검증(실제 출력)

```
# 입력은 238ca5d 고정 번들 그대로, 실행 코드만 최신(차입금 수정 반영)
$ python3 docs/reviews/repro_stage3/tools/replay_offline.py --bundle stage3-frozen-inputs-238ca5d.zip
  run_method_a.py    sha256 fc3d8a797af9f70e
  run_method_b.py    sha256 e6cc39079ab674dc
method_a.json   74f7905289a487644e77a4df47004dd6a79c23975ef3d940b381b2e4abdb9cde
                기대 74f7905289a487644e77a4df47004dd6a79c23975ef3d940b381b2e4abdb9cde  → 일치
method_b.json   13d2f97ef34f96dea8517414d43ec5867d25954dfa263b512817bf96e88141f7
                기대 13d2f97ef34f96dea8517414d43ec5867d25954dfa263b512817bf96e88141f7  → 일치
차단된 네트워크 시도: 0건
판정: 재현 성공 — 238ca5d 결과와 100% 동일(stable)

# 수정 전 코드로 같은 번들을 돌리면(대조) 여전히 수정 전 결과가 나온다
$ python3 docs/reviews/repro_stage3/tools/replay_offline.py --bundle stage3-frozen-inputs-238ca5d.zip --tools bundle
method_b.json   e556bf5c6d5ba0a935c352c079d244891af3e88d6b41035755362cdb193ef96b  → 일치

# 승인 엔진 무변경 확인
$ python3 -m pytest tests -q            → 396 passed
$ python3 -m pytest docs/reviews/repro_stage3/tests -q → 37 passed
$ git diff fb73b61 -- docs/reviews/stage3_frozen_25.json src/screener_v3/ tests/   → 0줄
```

- 새 결과 체크섬: `results/method_b.json` stable `13d2f97ef34f96dea8517414d43ec5867d25954dfa263b512817bf96e88141f7`
  (수정 전 stable `e556bf5c…`, 사본 `results/method_b_fb73b61.json`). `method_a.json`·`disclosure_scores.json` stable 값은 변동 없음.
- 원공시 대조 재생성: `python3 docs/reviews/repro_stage3/tools/audit_debt_25.py --run <번들 실행 디렉터리>` (SEC 응답은 `--cache` 로 재사용).
