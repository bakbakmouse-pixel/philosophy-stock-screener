# 3단계 발굴 성능 검증 — 25종목 선정·비교 실행·블라인드 공시 평가

- 브랜치: `review/stage3-discovery-benchmark`
- 기준 SHA(승인된 2단계): `d83f3b566c7d65fda1ae6f03a0452bbf59a8c92c`
- 설계 SHA(뮤즈 비교 설계): `00d63b135bb9ee0e3115f769b59b2205c3ca5703` — `docs/reviews/stage3_discovery_design.md`
- 최종 SHA: **§2 이하 실행 완료 후 갱신(2차 푸시)** — 이 문서는 같은 브랜치에서 이어서 갱신한다
- 담당: 피클(실행·기록) / 설계: 뮤즈 / 독립 검수: Dot / 최종 승인: 준서
- 작업 시각: 2026-12-17 22:44~ (KST)
- 고정 기준일: **2026-12-16 미국장 마감**(직전 완료 거래일). 2026-12-17 종가는 쓰지 않았다.
- 금지 준수: `src/screener_v3/` 무수정(0줄 변경), `--amend`·force push·`main` 병합·배포·4단계 착수 없음, 결과 확인 후 종목·업종·규칙 변경 없음

---

## 0. 진행표

| 번호 | 담당 | 완료 기준 | 실제 결과 | 증거 | 상태 |
|---|---|---|---|---|---|
| 1-0 | 피클 | `d83f3b5`에서 검수 브랜치 생성, `src/screener_v3/` 0줄 변경 | 브랜치 `review/stage3-discovery-benchmark` 생성(HEAD `d83f3b5`), 엔진 디렉터리 변경 0 | `git log`, `git diff --stat d83f3b5 -- src/screener_v3` | 통과 |
| 1-1 | 피클 | SIC 2000~2099 미국 상장사 전수 추출 | SEC EDGAR bulk submissions 전수(1,002,974건) 스캔 → SIC 2000~2099 제출사 **931개**, 그중 미국 거래소 상장 티커 보유 **95개** | §1.2 · `repro_stage3/selection/sic20xx_all.json` | 통과 |
| 1-2 | 피클 | 제외 규칙 4종(우선주·ETF·SPAC / 20-F ADR / 최근 3개 회계연도 10-K 없음 / 기준일 종가 없음) 기계 적용 | 95 → 95 → 73 → 65 → 64 (제외 사유별 전수 기록) | §1.3 · `universe_steps.json` | 통과 |
| 1-3 | 피클 | 2026-12-16 시총 내림차순 상위 25 고정(동률 시 티커 알파벳순) | **25종목 고정 완료**(§1.4) | `frozen_25.json` | 통과 |
| 1-4 | 피클 | 기존 50종목 밖 기업 최소 15개 | **20개**(50 포함 5개: KO·PEP·MDLZ·HSY·GIS) → 교체 규칙 미발동 | §1.5 | 통과 |
| 2 | 피클 | 방식 A(승인 엔진 `d83f3b5`) 25종목 실행 | 1차 푸시 시점 미착수 | — | 미검증 |
| 3 | 피클 | 방식 B(ROIC·FCF 필터) 25종목 계산 | 1차 푸시 시점 미착수 | — | 미검증 |
| 4 | 피클 | 블라인드 공시 평가(top5 합집합, 8항목 16점) | 1차 푸시 시점 미착수 | — | 미검증 |
| 5 | 피클 | 성공 조건 4개 판정·문서화·재현 번들·고정 링크(HTTP 200) | 1차 푸시 시점 미착수 | — | 미검증 |

> 1차 푸시 시점 선언: 이 커밋은 **순위·점수·후보 결과를 하나도 산출하기 전**에 25종목만 고정한다. 방식 A·B 실행은 이 커밋 이후에 시작하며, 실행 결과를 보고 25종목을 바꾸지 않는다(설계 §1.2-5).

---

## 1. 25종목 기계적 선정·고정 (`00d63b1` §1.2)

### 1.1 입력 원천(관측 시각·수집 방법)

| 원천 | 용도 | 관측 | 체크섬·비고 |
|---|---|---|---|
| `https://www.sec.gov/Archives/edgar/daily-index/bulkdata/submissions.zip` | SIC 2000~2099 **전수** 열거, 회사명·티커·거래소·10-K/10-Q/20-F 이력 | 2026-12-17 22:45 KST 수집, `content-length` 1,586,190,968, `last-modified` 2026-12-17 06:10:35 GMT | 4조각(400MB×3+386MB)으로 내려받아 seekable 결합, 엔트리 **1,002,974건** 전수 스캔(38초) · 조각 sha256 `selection_checksums.txt` |
| `https://www.sec.gov/files/company_tickers_exchange.json` | 미국 거래소 교차 확인 | 2026-12-17 22:48 KST, 10,344행 | sha256 `732696f6…` |
| SEC `data.sec.gov/api/xbrl/companyfacts` | 주식수(dei 표지·us-gaap·희석주식수) | 2026-12-17 22:49~23:0x KST, 후보 65 CIK | `repro_stage3/tools/fetch_facts.py`로 재수집 가능(캐시 353MB는 저장소에 넣지 않음) |
| Yahoo Finance chart v8 `period1/period2` (일별 종가) | `as_of=2026-12-16` 종가 | 2026-12-17 22:49~23:0x KST | 엔진과 같은 엔드포인트. 조회 구간만 10일→400일 재시도(§1.6-3). `as_of` 이후 날짜는 버림 |
| 저장소 `out/v3_3_screen.json`(@`d83f3b5`) | 기존 50종목 대조 | 고정 파일 | 50종목 |

`EDGAR_IDENTITY="Junseo Screener v3 hanjo2952@gmail.com"` 사용. 유료 API·결제 없음.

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

시가총액 = 2026-12-16 종가 × 발행주식수(SEC XBRL). 주식수 기준은 §1.6-1 참고. 동률 없음(티커 알파벳순 규칙 미발동).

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
- 26~29위: COCO $3.32B · FIZZ $3.22B · POST $3.20B · MZTI $2.93B (`frozen_25.json.near_cutoff`)
- 기존 50종목 밖 기업: **20개** (KO·PEP·MDLZ·HSY·GIS 5개만 50 안) → 규칙 4의 **최소 15개를 충족**하므로 **교체 없음**(교체 내역 빈 배열로 기록).

### 1.6 선정 시 처리한 데이터 특이사항(전부 기록, 종목 교체 아님)

1. **주식수 기준 규칙(사전 고정)**: ⓐ dei 표지 발행주식수(같은 접수번호의 클래스 값은 합산)가 기준일 400일 이내·양수이면 그 값 → ⓑ 없거나 오래되면 us-gaap 보통주 주식수(400일 이내) → ⓒ 그래도 없으면 최근 회계연도 희석 가중평균(연말 이후 분할은 배율 보정) → ⓓ 마지막으로 오래된 표지 값. 0으로 채우지 않음.
   - 이 규칙으로 HSY는 2014년 표지값(223.8M) 대신 us-gaap 202,839,656주를 썼다(차이 $3.5B, 순위 6위 유지).
   - COKE는 2016년 표지(7.14M)가 낡아 FY 희석 9.417M × 10:1 분할(2025-05-27) = 94.17M. MNST는 2026-08-11 2:1 분할 후 표지 1.96B를 그대로 썼다(비율 검사 1.99는 분할 때문).
2. **UTZ**: SEC `company_tickers.json`(2026-12-17 수집본)에 없어 엔진이 티커를 해석하지 못했고(§2 방식 A 실행 불가), 엔진 경로의 10일 창 종가 조회도 빈 응답이었다. 400일 창에서는 $14.29(2026-12-16)가 확인되지만, CIK 1739566 facts의 최근 회계연도 희석주식수 87,773,614주로 계산한 시총은 약 $1.25B로 25위 문턱의 1/4이다. → 25개 명단에 영향 없음. 근거는 `frozen_25.json.excluded_for_price`.
3. **가격 조회 재시도**: 엔진 `market.fetch_price_on()` 과 같은 Yahoo chart v8 엔드포인트를 쓰되, 10일 창이 빈 응답을 주는 종목(UTZ에서 확인)이 있어 **조회 구간만 10일 → 400일**로 넓혀 재시도했다. `as_of` 이후 날짜 절단 규칙은 동일. 방식 A 실행은 엔진 경로를 그대로 쓰며, 엔진 경로가 실패하면 그 실패를 그대로 기록한다(엔진 수정 금지).
4. **STZ**: companyfacts에 `dei:EntityCommonStockSharesOutstanding` 이 아예 없어(HTTP 404) 최신 10-Q 표지에서 직접 확인했다 — Class A 169,198,487주 + Class 1 25,733주 = **169,224,220주**(2026-09-30 기준, accession `0000016918-26-000040`).

### 1.7 재현 방법

```bash
# 0) 작업 디렉터리 (예: /workspace/work/stage3_run)
export SCREENER_REPO=/path/to/repo            # 승인 엔진 저장소(d83f3b5 체크아웃)
export STAGE3_RUN=/path/to/stage3_run
export EDGAR_IDENTITY="Junseo Screener v3 hanjo2952@gmail.com"

# 1) SEC bulk submissions(1,586,190,968B)를 조각으로 받아 cache/part_0..3.bin 으로 저장
#    파일 크기 한도 때문에 400MB×3 + 나머지로 나눠 받고, tools/multifile.py 로 이어 읽는다.
# 2) SIC 2000~2099 전수 스캔
python3 docs/reviews/repro_stage3/tools/collect_sic20xx.py                  # -> out/sic20xx_all.json
# 3) 제외 규칙 4단계 + 기준일 종가
python3 docs/reviews/repro_stage3/tools/select_step1.py                     # -> out/universe_steps.json
# 4) 후보 companyfacts 수집(주식수 계산용)
python3 docs/reviews/repro_stage3/tools/fetch_facts.py $(cat out/pool_tickers.txt)
# 5) 시가총액·주식수
python3 docs/reviews/repro_stage3/tools/compute_mcap.py $(cat out/pool_tickers.txt)   # -> out/mcap.json
# 6) 25종목 고정
python3 docs/reviews/repro_stage3/tools/freeze_25.py                        # -> out/frozen_25.json
```

선정 입력·출력 체크섬: `repro_stage3/selection/selection_checksums.txt`
(`sic20xx_all.json` `5442bc4c…`, `universe_steps.json` `1256a0f5…`, `mcap.json` `44cb2b24…`, `frozen_25.json` `48a418e4…`)

### 1.8 고정 선언

- 고정 시각: **2026-12-17 23:0x KST**(이 커밋). 이 커밋 이후 방식 A·B·공시 평가를 실행한다.
- 고정 후에는 데이터 결측·HOLD·나쁜 결과를 이유로 종목을 바꾸지 않는다. 상장폐지·합병으로 실행이 불가능한 경우만 사유를 기록하고 제외하며 대체 종목을 넣지 않는다(설계 §1.2-5).
