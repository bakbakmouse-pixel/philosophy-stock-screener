# v3 실시간 버핏 스크리너 — API 계약 (뮤즈 연동용)

| 항목 | 값 |
|---|---|
| 스키마 버전 | `3.7.0` (`schema_version`) — 4단계 `freshness`(세 시각·항목별 stale·누락 미확인) 추가 |
| 수식 버전 | `v3-math-1.5.0` (`formula_version`) — DCF 입력을 1986 OE 5년 평균(공시 근거 있는 해만)으로 |
| 규칙 버전 | `v3-rules-1.3.0` (`rule_version`) — OE 근거 4중 검증(제출일·회계연도·USD 단위·필수 출처) 통과분만 사용 |
| 데이터 버전 | `v3-data-1.7.0` (`data_version`) — 잔액 값-출처 짝(연간 공시 우선)·`{field}__accn/__form`·`cash_source` |
| Journal 스키마 | `journal-1.0.0` (`journal_schema`) |
| 인용 추출기 버전 | `sources-extract-1.3.0` (`extract_version`) — 섹션 탐색·발췌 규칙. 바뀌면 인용 캐시 무효화 |
| 기준 저장소 | `bakbakmouse-pixel/philosophy-stock-screener` 브랜치 `v3-realtime-engine` |
| 합의 근거 | 셋톡 #107 (뮤즈 요구 8항목) · #119 검산 지적 3건 · #131 뮤즈 보완 6건 · Loupist 클린룸 ADR §2 (3·5번) · #153 배포 문서 요구 · #155·#156 CORS·환경변수·UI 검증 요구 · #163·#164 뮤즈 독립검토(공개 배포 전 4대 보안 보강) |

이 문서는 화면·분석 로직을 붙이는 쪽이 **숫자의 단위, 결측 표기, 사유 코드, 에러 규격, 어느 시점의 재무제표인지**를 다시 해석하지 않아도 되게 고정한 계약이다. 계약을 바꾸면 위 버전 중 하나를 올린다.

### 0-10. v3.7.0 변경 요약 (4단계 최신화 — 세 시각)

| # | 변경 | 내용 |
|---|---|---|
| 1 | `freshness` 블록 | `GET /api/analyze` 최상위·`GET /api/screen` 행마다 `freshness` 추가 — 가격 거래 시각 · 공시 기간/제출일 · 계산 시각을 서로 대체하지 않고 따로 표시(§19) |
| 2 | 항목별 stale | 하나만 오래되면 **그 항목에만** 배지. 기존 상수(`TTL_PRICE`·`TTL_TREASURY`·`TTL_ANALYZE`·`TTL_SCREEN`·`TTL_COMPANY_FACTS`·`TTL_SUBMISSIONS`)와 거래일 비교만 쓰고 새 일수 문턱을 만들지 않는다 |
| 3 | 누락 미확인 | 시각이 없으면 `가격 시각 미확인`·`계산 시각 미확인` 등 **미확인** 배지(오래됨과 다른 배지). 다른 시각으로 대체 금지. 날짜만 있는 제출일은 `제출 YYYY-MM-DD (시각 미제공)` |
| 4 | 캐시 구분 | `cached: true` + `cache{...}` + `freshness.compute.cache_label`. TTL 경과 후 재계산 실패는 `계산 결과 오래됨`. companyfacts `fetched_at`(7일)과 `observed_at`(이번 조회)을 분리 노출 |
| 5 | 판정 불변 | 점수·PASS/HOLD/FAIL/WATCH·DCF 계산·화면 메뉴 구조는 바꾸지 않는다(고정 25종목 재실행으로 확인 — [stage4_before_after.md](reviews/stage4_before_after.md)) |

### 0-9. v3.6.0 변경 요약 (2단계 Dot 검수 지적 2건)

| # | 변경 | 내용 |
|---|---|---|
| 1 | OE 공시 근거 4중 검증 | 유지 CapEx·유지 운전자본 **각각**에 대해 ① `filed <= as_of`(누락·형식 오류도 거부) ② 대상 회계연도(`period_end`·`fiscal_year`/`fy`·연차 기간) ③ `unit == "USD"`(EUR·KRW·shares·USD/shares·누락 거부) ④ 필수 출처(`source`·`accn`·`form`·`filed`)를 검사한다. 두 경로(Company Facts custom 개념·근거 파일) 모두 같다 |
| 2 | 거부는 계산 제외 | 검증을 통과한 근거가 없으면 `0`·추정치로 채우지 않고 `dcf.reason = "OE_UNVERIFIED"`, `dcf.oe.status = "missing"` → 발굴 후보는 `HOLD`(근거 부족). 하드 게이트 **확인된 FAIL 은 FAIL 유지** |
| 3 | 거부 사유 노출 | `financials.years[].maintenance_evidence.rejected[]`(구성요소·경로·`reason`·`reasons`·`labels`) · `candidate_rejections[]`(Company Facts 후보 단위) · `financials.oe_evidence.records_rejected[]`·`rejection_counts{}`(제시됐지만 거부된 사유만 집계, 근거 없음=`not_reported` 제외). 사유 코드: `filed_after_as_of`·`filed_missing`·`filed_invalid`·`fiscal_year_mismatch`·`fiscal_year_invalid`·`unit_not_usd`·`unit_missing`·`accn_missing`·`form_missing`·`source_missing`·`period_mismatch`·`period_invalid`·`period_not_annual`·`value_missing`·`not_reported`·`invalid_record` |
| 4 | 근거 필드 필수화 | 근거 파일 구성요소는 `value`·`source`·`accn`·`form`·`filed`·`unit` 이 모두 필요하다(`accn`·`form`·`filed` 는 같은 레코드 값 상속 가능, `unit` 은 필수). `period_end` 는 대상 회계연도 말과 같아야 하고, `fiscal_year`/`fy` 는 그 기간의 회계연도와 맞아야 한다(1~6월 결산은 전년도 라벨 허용) |
| 5 | 현금 값-출처 일치 | 분기 현금이 없어 연간(10-K) 현금으로 대체할 때도 값·`period`·`filed`·`form`·`accn` 을 **같은 한 행**에서 고른다. 같은 기간 말 잔액이 나중 10-Q 비교 열에 같은 값으로 다시 실리면 계보는 연간 공시(10-K·10-K/A) 행을 쓴다(값 불변). 10-Q 비교 열이 값을 바꿔 실었으면(재작성·재분류) 그 값과 그 공시의 계보를 함께 쓴다 — 어느 경우에도 180 이 든 다른 공시의 접수번호를 300 에 붙이지 않는다 |
| 6 | 현금 계보 노출 | `evidence.metrics.cash.lineage_status`(`same_filing`/`incomplete`)·`source_basis`(`latest_balance_sheet_snapshot`/`annual_fiscal_year_end_fallback`/`latest_fiscal_year_end`/`unidentified`)·`raw_inputs.lineage{status,basis,missing,snapshot_as_of,snapshot_form}`·`raw_inputs.cash_as_of`, `financials.latest_bs.cash_source{period_end,form,accn,filed,value,basis,snapshot_status}`, 연차 레코드 `{field}__period_end/__filed/__accn/__form` |

> 값이 어느 공시에서 왔는지 특정할 수 없으면 `accn`·`period`·`form` 을 다른 공시에서 빌려오지 않고 비워 둔다(`lineage_status = "incomplete"`).

### 0-8. v3.5.0 변경 요약 (2단계 PASS 신뢰성 — 1986 Owner Earnings)

| # | 변경 | 내용 |
|---|---|---|
| 1 | 판정용 현금흐름 | `valuation.dcf` 는 **1986 OE**(보고이익 + D&A(SBC 제외) − 유지 CapEx − 유지 운전자본)의 **5년 평균**을 입력으로 쓴다. `A = OCF − CapEx`·`B = OCF − D&A` 는 판정값이 아니라 교차검증용 대리지표다 |
| 2 | OE = N/A | 유지 CapEx·유지 운전자본은 ① Company Facts custom 개념 또는 ② 사람이 원문에서 확인한 근거 파일(`SCREENER_MAINTENANCE_EVIDENCE`, 기본 `data/v3/maintenance_evidence.json`)이 있을 때만 쓴다. 출처·기간이 없으면 `0`·추정치로 채우지 않고 `dcf.status = "unavailable"`, `dcf.reason = "OE_UNVERIFIED"`, `dcf.oe.status = "missing"` |
| 3 | HOLD 우선순위 | `OE = N/A` 이면 발굴 후보는 남기고 **PASS 만 보류(HOLD)** 한다. 하드 게이트 **확인된 FAIL 은 근거가 비어 있어도 FAIL 유지**(HOLD 로 덮지 않음) |
| 4 | 판정 규약 | `PASS` = base 안전마진 ≥ 20% **그리고** 스트레스 5종(bear · 영구성장 0% · 할인율 r0+1%p · A/B 낮은 쪽 · 1986 OE 3년 평균) 각각 ≥ 0% **그리고** A·B 교차검증 존재. `HOLD` = 위 조건 중 하나라도 어긋남(base 20% 미만 · 스트레스 < 0% · A·B 20% 문턱 걸침 · 3년/5년 판정 갈림 · OE 미검증 · A 또는 B 누락) |
| 5 | HOLD 범주 | `verdict.hold_category`(`evidence`=근거 부족 / `assumption`=가정 민감도), `hold_category_label`, `hold_reasons.{evidence,assumption}`(중복 사유는 양쪽에 모두 기록, 대표 범주는 근거 부족 우선) |
| 6 | 노출 필드 | `valuation.dcf.oe{status,periods_used,periods_missing,sources,average_5y,average_3y,median_5y,negative_years_in_window}` · `stress_checks` · `cross_check` · `period_checks` · `assumption_sensitive` · `sensitivities`(병기용: 영구성장 2.5%·할인율 r0−1%p·10년·OE 중앙값) · `financials.oe_evidence` · `metrics.owner_earnings_1986_5y_average` |
| 7 | 정리 | GP/A 구성요소 설명에서 외부 원전 귀속 문구 제거(`버핏:` → 팀 설계 지표 표기). 운전자본 정규화(`(매출채권+재고−매입채무)/매출` 5년 중앙값 × 매출 증분)를 **별도 참고치**로 병기(판정 미사용) |
| 8 | 사유 코드 | 신규 `OE_UNVERIFIED`·`AB_INPUT_MISSING`(근거 부족), `THIN_SAFETY_MARGIN`·`ASSUMPTION_SENSITIVE`·`STRESS_FLOOR_NEGATIVE`·`PROXY_AB_STRADDLE`·`OE_PERIOD_SPLIT`(가정 민감도) |

### 0-7. v3.3.3 변경 요약 (P0 2건 — 셋톡 #194)

| # | 변경 | 내용 |
|---|---|---|
| 1 | 주식수 age 검사 | `config.MAX_SHARES_AGE_DAYS = 540`(잠정값, 확정 기준 아님). `age_days = 가격 기준일(quote_date 또는 as_of 날짜) − 주식수 기준일(period_end)` 이 540을 초과하면 그 주식수로 시총을 계산하지 않는다. `edgar.evaluate_shares_age`·`cover_shares_outstanding`·`latest_reported_shares` 와 `data._market_cap_choice` 에 적용 |
| 2 | 다중 클래스 환산 불가 | 집계 희석주식수(`WeightedAverageNumberOfDilutedSharesOutstanding`/`WeightedAverageNumberOfSharesOutstandingBasic`) 없이 표지(`dei:EntityCommonStockSharesOutstanding`)만 쓸 때, 같은 기준일 값이 갈리거나(`conflicting_values_same_period`) 클래스·차원 표시가 있으면(`class_markers`) 합계를 추정하지 않고 시총 `null`(`market_cap_reason: multi_class_unresolved`) |
| 3 | 시총 N/A 노출·PASS 차단 | `market.market_cap_status`·`market_cap_reason`·`market_cap_price_date`·`market_cap_shares_age_days`·`market_cap_max_shares_age_days`·`market_cap_rejections` 추가. `valuation.market_cap_status`·`market_cap_reason`·`market_cap_reason_detail` 추가. 시총·안전마진이 `null` 이면 `verdict.label` 을 WATCH 상한으로 제한하고 `MARKET_CAP_NA`(+ `market_cap_reason == "stale_shares"` 면 `STALE_SHARES`)를 부여 |
| 4 | verification_status 4단계 | `evidence.metrics.*.verification_status` 는 `verified`(통과한 `checks` 가 1개 이상) / `value_present`(값은 있으나 checks 없음·전부 `skipped`) / `mismatch`(fail 있음) / `NOT_EVALUABLE`(값 없음). `evidence.verification_status_enum`·`evidence.summary.value_present` 추가 |
| 5 | 핵심 입력 결측 | `config.CORE_INPUT_FIELDS`(roic·gpa·opm·roe·owner_earnings·fcf_conversion)·`CORE_INPUT_LABELS` 노출. 최근 창에서 값이 한 번도 없는 필드가 있으면 WATCH 상한 + `MISSING_CORE_INPUT` + `verdict.missing_core_inputs`·`verdict.core_inputs{required,present,missing,coverage}` 노출. 결측을 0·평균으로 메우지 않음 |
| 6 | 화면 | `GET /` UI 가 배지 4단계(`검증됨(verified)` 초록 / `값 있음·미검증(value_present)` 파랑 / `불일치(mismatch)` 빨강 / `평가 불가(NOT_EVALUABLE)` 회색), 시총 N/A 사유(주식수 기준일·가격 기준일·경과일), 핵심 입력 결측 목록·충족률을 표시 |

### 0-6. v3.3.2 변경 요약 (결함 2건 수정 · 수치별 `source_lineage`)

| # | 변경 | 내용 |
|---|---|---|
| 1 | ROIC 표준편차 페널티 스케일 | `ROIC_STDEV_PENALTY_PP` 를 소수 단위 `0.08` 로 통일(`roic_stdev` 는 소수, 0.08 = 8%p). 표준편차 0.08 이상은 최대 5점 감점 |
| 2 | 커버리지 하한(잠정 0.60) | `moat.coverage < MIN_MOAT_COVERAGE`(잠정값 `0.60`, 확정 기준 아님)이면 점수는 그대로 두되 `verdict.label` 을 WATCH 이하로 제한(PASS 차단)하고 사유 코드 `LOW_COVERAGE` 를 붙인다. `verdict.label` 은 계속 `PASS`/`WATCH`/`FAIL` 세 값뿐이며 `NOT_EVALUABLE` 은 쓰지 않는다. `verdict.thresholds` 에 `coverage`·`min_coverage` 노출 |
| 3 | `accn` 누락 수정 | `edgar.latest_instant_series` 의 정상·`unavailable` 반환에 `accn` 추가(최신 잔액 태그의 접수번호). shares 반환에도 `accn` 추가 |
| 4 | `source_lineage` | 각 수치에 `tag`·`accn`·`form`·`filed`·`period_end` 계보를 붙인다. 다년 평균(ROIC 등)은 단일 accession 으로 대표하지 않고 **연도별 배열**로 병기한다. `moat.components.*`, `gate.checks.*`, `valuation.source_lineage`, `evidence.metrics.*`, 최상위 `source_lineage`(지표 키별 배열)에 포함 |
| 5 | 화면 | `src/api_v3/static/index.html` 이 각 수치/지표마다 `tag · accn · period · form · filed` 를 출력한다(`null` → `N/A`, 수익 보장 표현 없음) |

> `verdict` 총점의 `score_parts` 재정규화(0.70/0.30)는 이번 변경에서 건드리지 않았다.

### 0-5. v3.3.1 변경 요약 (보안 보강 — 공개 배포 전)

| # | 보강 | 계약에 미치는 영향 |
|---|---|---|
| 1 | 기본 바인딩 `127.0.0.1` | `HOST` 미설정 시 외부에서 접속할 수 없다(의도). 응답 스키마 변경 없음 |
| 2 | CORS 기본값 변경 | `SCREENER_CORS_ORIGINS` 미설정 시 `allow_origins` 가 **로컬 개발 주소**다. 외부 origin 은 명시 지정(§18) |
| 3 | 쓰기 API 인증 | `POST /api/journal` 이 토큰을 요구한다. `SCREENER_WRITE_TOKEN` 미설정 → **403 `WRITE_READ_ONLY`**, 불일치·누락 → **401 `WRITE_AUTH_REQUIRED`**(+`WWW-Authenticate: Bearer`), 일치 → 기존과 같은 **201**(§14-1) |
| 4 | EDGAR_IDENTITY 상태 | `GET /api/health`·`GET /api` 에 `security` 불록 추가(`bind`·`cors_allow_origins`·`write_protection`·`edgar_identity`·`warnings`). 기존 필드 유지 |
| 5 | Journal 오류 UI | `GET /` 가 저장 실패 원인을 표시하고 선택 쓰기 토큰 입력란을 제공(API 계약 아닌 UI 동작) |

> 계산식·판정·기존 응답 필드는 그대로다(`formula_version` = `v3-math-1.1.0`, `rule_version` = `v3-rules-1.0.0`, `data_version` = `v3-data-1.3.0`).

### 0-4. v3.3.0 변경 요약 (배포 패키징 · CORS 환경변수 · 통합 UI)

| # | 변경 | 내용 |
|---|---|---|
| 1 | `GET /` 통합 웹 UI | 응답이 **JSON → HTML 대시보드**로 바뀌었다(단일 파일 `src/api_v3/static/index.html`). 3탭(스크리닝·분석·Journal/워치)이 같은 서버의 `/api/*` 만 호출한다. 이전의 서비스 정보 JSON 은 **`GET /api`** 로 옮겼다 |
| 2 | CORS 환경변수 | `SCREENER_CORS_ORIGINS`(쉼표 구분)로 허용 origin 을 제어한다. **v3.3.0 기본값은 `*`** 이었고 **v3.3.1 에서 로컬 주소로 바뀌였다**(§0-5·§18). `allow_credentials=False` 고정, 목록 지정 시 그 origin 만 허용. 허용 메서드는 `GET`·`POST`·`OPTIONS`, 허용 헤더는 고정 목록(§18) |
| 3 | 환경변수 명세 | `EDGAR_IDENTITY`·`SCREENER_JOURNAL_PATH`·`SCREENER_CACHE_DIR`·`SCREENER_CORS_ORIGINS`·`PORT`(·`PYTHONPATH`)의 기본값·미설정 시 동작을 `docs/deploy_v3.md` §3 에 고정 |
| 4 | 배포 파일 | `Dockerfile`(python:3.12-slim, 비루트, `/api/health` 헬스체크)·`.dockerignore`·`scripts/start_server.sh` |

> 계산식·판정 로직은 바뀌지 않았다(`formula_version` = `v3-math-1.1.0`, `data_version` = `v3-data-1.3.0`). `/api/analyze`·`/api/screen`·`/api/journal`·`/api/sources`·`/api/watch/check` 의 응답 스키마도 그대로다.

### 0-3. v3.2.0 변경 요약 (`Source` 원문 보존 · 조건 발화 워치)

| # | 추가 | 내용 |
|---|---|---|
| 1 | `Source` 원문 인용 | SEC EDGAR `submissions` API + **공시 원문 HTML**(10-K/10-Q)에서 잘라낸 발췌(verbatim, 300~600자)를 `GET /api/sources/{ticker}` 로 제공한다. 각 인용은 `accession`·`form`·`filing_date`·`report_date`·`section`·`excerpt`·`char_offset`·`sec_url`·`status`(`verified`/`NOT_EVALUABLE`)를 갖는다(§16) |
| 2 | `sources_summary` | `GET /api/analyze/{ticker}` 응답에 최신 10-K/10-Q 접수번호·SEC URL·인용 건수·`sources_endpoint` 링크를 **경량**으로 붙인다(원문 HTML 은 분석 요청에서 받지 않는다, §16-5) |
| 3 | 조건 발화 워치 | `GET /api/watch/check`·`scripts/check_watch_triggers.py` — Journal 저장 종목(또는 요청 티커)에서 `NEW_FILING`·`PRICE_MOVE`·`DRIFT_STATUS_CHANGE` 가 발화한 종목만 `recommended_action: "REANALYZE"` 로 모은다(§17) |

> 계산식은 바뀌지 않았다(`formula_version` = `v3-math-1.1.0`). `Source` 는 **출력·인용**을 더한 것이고, 워치는 **재분석 트리거 판정**만 한다(점수·판정을 새로 만들지 않는다).

### 0-2. v3.1.0 변경 요약 (evidence · Journal · as_of)

| # | 추가 | 내용 |
|---|---|---|
| 1 | `evidence` 블록 | 핵심 지표 9개(매출·영업이익·순이익·OCF·CapEx·Owner Earnings·자기자본·장기부채·현금)마다 `tag`·`period`·`filed`·`formula`·`raw_inputs`·`verification_status`(`verified` / `mismatch` / `NOT_EVALUABLE`)를 붙인다(§13) |
| 2 | 투자 `Journal` | 판정 스냅샷·3대 가설·자동 반증 조건을 `POST /api/journal` 로 고정 저장하고 `GET /api/journal` 이 최신 분석과 대조해 `drift_check`(`intact` / `warning` / `disproved`)를 돌려준다(§14) |
| 3 | `?as_of=YYYY-MM-DD` | `filed <= as_of` 인 공시만으로 시계열·TTM·게이트·점수를 다시 계산하고, 시세·금리도 그 날짜 기준으로 고정한다(§15) |

> 계산식은 바뀌지 않았으므로 `formula_version` 은 `v3-math-1.1.0` 그대로다. `as_of` 는 **입력 데이터를 자르는** 기능이고 `evidence` 는 **출력 표기**를 더한 것이다.

### 0-1. v1.1.0 변경 요약 (검산 지적 3건)

| # | 지적 | 수정 |
|---|---|---|
| 1 | LOW 영업이익이 세전이익 태그로 폴백되어 TTM $8,850M | 태그 선택에 **신선도 → 개념 우선순위**를 적용. `OperatingIncomeLoss` 가 최신 연도/분기까지 있으면 세전이익으로 내려가지 않는다 → TTM **$10,386M** |
| 2 | 재무상태표가 회계연도 말(10-K) 값에 머물러 자기자본·부채·현금이 낡음 | `financials.latest_bs` 추가 — **최신 분기(10-Q) 잔액**을 EV·부채상환연수·자기자본 판정에 사용. 다년 손익 시계열은 10-K 그대로 |
| 3 | 스캔 JSON 에 상위 20개만 저장 | `limit=50` 으로 50종목 전체(`rows` = `items` = 50) |

---

## 1. 공통 규칙

### 1-1. 단위와 형식 (뮤즈 #107-1)

응답 최상위에 항상 `units` 블록이 있다. **비율은 예외 없이 소수**다.

```json
"units": {"money": "USD", "ratio": "decimal", "shares": "count", "dates": "ISO-8601"}
```

| 종류 | 표기 | 예 | 해당 필드 |
|---|---|---|---|
| 금액 | USD 원값 (정수·실수, 통화 단위는 `units.money`) | `136056000000.0` = 1,360억 5,600만 달러 | `owner_earnings_ttm`, `market_cap`, `enterprise_value`, `ebit_ttm`, `financials.years[].*` |
| 비율·수익률·성장률 | **소수** (`0.15` = 15%) | `owner_earnings_yield: 0.027784` = 2.78% | `roic`, `roe`, `opm`, `safety_margin`, `share_cagr`, `risk_free_10y`, `*_score`(0~100점) 제외 |
| 주식수 | 주 단위 | `14720306000.0` | `shares_basis.value`, `diluted_shares` |
| 날짜 | ISO-8601 | `"2026-09-26"` (회계 기준일), `"2026-12-15T09:31:45+00:00"` (관측시각) | `as_of`, `observed_at`, `fiscal_end` |
| 점수 | 0~100 실수 (비율 아님) | `66.44` | `total_score`, `quality_score`, `moat.total_score` |

> 화면에서 `%` 로 보여주려면 **×100 해서 표시**한다. 서버는 퍼센트 값을 보내지 않는다.
> 예외적으로 `cross_check.diff_bp` 만 베이시스포인트(bp) 단위다.

### 1-2. 결측 처리 (뮤즈 #107-2)

* 값이 없으면 **숫자·객체 필드는 JSON `null`** 이다. `"N/A"`, `"-"`, `0`, 추정치를 넣지 않는다.
* 상태를 나타내는 문자열 필드는 `null` 이 아니라 **고정 enum** 을 쓴다.
  * `api_status`: `"ok"` · `"cached"` · `"stale_cache"` · `"partial"` · `"error"` · `"skipped"`
  * 게이트 검사 `status`: `"PASS"` · `"FAIL"` · `"UNAVAILABLE"` · `"WARN"`
  * 시계열 블록 `status`: `"ok"` · `"unavailable"`
  * DCF `status`: `"ok"` · `"unavailable"` (사유는 `dcf.reason` 코드)
* 화면에 `"N/A"` 로 보여주는 것은 **프론트엔드 책임**이다. 서버 응답에는 문자열 `"N/A"` 가 존재하지 않는다(테스트로 강제: `tests/test_v3_math_engine.py::test_contract_fields_present`).
* 어떤 항목이 왜 비었는지는 `null_fields`(경로 배열)와 `verdict.reason_codes` 로 알 수 있다.

```json
"null_fields": ["valuation.price", "valuation.dcf.safety_margin.base"]
```

### 1-3. 캐시와 강제 갱신

| 엔드포인트 | 기본 TTL | 강제 갱신 |
|---|---|---|
| `/api/analyze/{ticker}` | 6시간 (`TTL_ANALYZE`) | `?refresh=true` |
| `/api/screen` | 30분 (`TTL_SCREEN`) | `?refresh=true` |
| SEC companyfacts 원본 | 7일 | analyze의 `refresh=true` 가 전파 |
| 시세·금리 | 10분 | 위와 동일 |

캐시로 응답하면 최상위에 `"cached": true` 가 붙는다. `formula_version` 이 바뀌면 캐시는 자동으로 무효화된다.

---

## 2. 엔드포인트

| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | `/` | **실시간 웹 대시보드(HTML)** — 단일 파일 UI. 같은 서버의 `/api/*` 만 호출한다 |
| GET | `/api` | 서비스 정보(버전·엔드포인트·적용된 CORS 범위). v3.2 까지 `GET /` 가 주던 JSON |
| GET | `/api/health` | 서버 상태, 캐시된 유니버스 수, 마지막 배치 스캔 시각, Journal 항목 수 |
| GET | `/api/analyze/{ticker}` | 임의 티커 실시간 조회·계산 (프리셋 밖 티커도 가능, `?as_of=YYYY-MM-DD` 재현) |
| GET | `/api/screen?limit=20&sort=score` | 프리셋 유니버스(50종목) 스캔 후 Top N |
| GET | `/api/universe` | 프리셋 티커 목록 |
| POST | `/api/journal` | 판정 스냅샷·반증 조건 고정 저장 (§14) |
| GET | `/api/journal` | 저장 목록 + 현재 분석 대조 결과 `drift_check` (§14) |
| GET | `/api/journal/{entry_id}` | 항목 하나 + 대조 결과 (§14) |
| GET | `/api/sources/{ticker}?as_of=&refresh=` | SEC 공시 원문(10-K/10-Q) 발췌 인용 (§16) |
| GET | `/api/watch/check?tickers=&price_threshold=&force_drift=` | 조건 발화 워치 — 재분석 필요 종목만 (§17) |
| GET | `/docs` | OpenAPI(Swagger) 문서 |

실행: `export PYTHONPATH=src && uvicorn api_v3.app:app --host 0.0.0.0 --port 8000` (또는 `bash scripts/start_server.sh`, Docker — [docs/deploy_v3.md](deploy_v3.md) §2)
CORS 는 `SCREENER_CORS_ORIGINS` 로 제어한다(기본 `*` → 모든 origin 허용, `allow_credentials=False`). 목록을 지정하면 그 origin 만 허용한다(§18).

### 2-1. `GET /api/health`

```json
{
  "status": "ok",
  "server_time": "2026-12-15T09:32:02+00:00",
  "schema_version": "3.0.0",
  "formula_version": "v3-math-1.1.0",
  "rule_version": "v3-rules-1.0.0",
  "universe_preset_size": 50,
  "universe_index_size": 10348,
  "universe_source": "SEC EDGAR company_tickers.json",
  "universe_api_status": "cached",
  "last_batch_scan_at": "2026-12-15T09:32:02+00:00",
  "last_batch": {"last_batch_scan_at": "2026-12-15T09:32:02+00:00", "scanned": 50,
                 "failed": 0, "sort": "score", "universe_size": 50},
  "screen_cache_age_seconds": 12.4,
  "analyze_cache_entries": 50,
  "companyfacts_cache_entries": 50,
  "data_sources": {
    "financials": "SEC EDGAR XBRL companyfacts (무료 공개 API)",
    "price": "Yahoo Finance chart API v8 (공개 엔드포인트)",
    "risk_free": "Yahoo ^TNX + US Treasury daily yield CSV (교차 확인)"
  },
  "limits": {"sec_requests_per_second": 8, "analyze_ttl_seconds": 21600, "screen_ttl_seconds": 1800}
}
```

`universe_index_size` 는 SEC 티커↔CIK 매핑 전체(약 1만 건), `universe_preset_size` 는 스캔 프리셋(50)이다.

### 2-2. `GET /api/analyze/{ticker}`

쿼리: `refresh` (bool, 기본 false). 경로 티커는 대문자·`.`→`-` 정규화 후 SEC 목록에서 찾는다.

성공 `200` 응답 전체 구조(축약 예: `AAPL`, 실제 실행 결과 `out/v3_analyze_AAPL.json`):

```json
{
  "schema_version": "3.0.0",
  "formula_version": "v3-math-1.1.0",
  "rule_version": "v3-rules-1.0.0",
  "units": {"money": "USD", "ratio": "decimal", "shares": "count", "dates": "ISO-8601"},
  "ticker": "AAPL",
  "company_name": "Apple Inc.",
  "cik": 320193,
  "generated_at": "2026-12-15T09:31:45+00:00",
  "cached": false,

  "meta": {
    "as_of": "2026-09-26",
    "as_of_basis": "손익·현금흐름·다년 비율의 기준 = 최근 회계연도 말(10-K 시계열 마지막 연도)",
    "balance_sheet_as_of": "2026-09-26",
    "balance_sheet_form": "10-K",
    "balance_sheet_basis": "최신 공시 잔액 (10-K, total_assets)",
    "source": "SEC EDGAR XBRL companyfacts (data.sec.gov) + Yahoo Finance + US Treasury",
    "observed_at": "2026-12-15T09:31:45+00:00",
    "is_delayed": true,
    "api_status": "ok",
    "sources": {
      "financials": {"source": "SEC EDGAR XBRL companyfacts (10-K/10-Q)",
                     "source_url": "https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json",
                     "as_of": "2026-09-26", "observed_at": "2026-12-15T09:31:45+00:00",
                     "is_delayed": false, "api_status": "ok", "error": null},
      "price": {"source": "Yahoo Finance chart API v8 (query1.finance.yahoo.com)",
                "source_url": "https://query1.finance.yahoo.com/v8/finance/chart/AAPL?...",
                "as_of": "2026-12-14T21:00:01+00:00", "observed_at": "2026-12-15T09:31:45+00:00",
                "is_delayed": true, "api_status": "ok",
                "note": "마지막 체결 12.5시간 전 — 실시간 호가 아님", "error": null},
      "risk_free": {"source": "Yahoo Finance chart API v8 (^TNX) + US Treasury CSV",
                    "source_url": "...", "as_of": "2026-12-14T19:59:52+00:00",
                    "observed_at": "2026-12-15T09:31:45+00:00", "is_delayed": true,
                    "api_status": "ok",
                    "cross_check": {"source": "US Treasury daily treasury yield curve rates (CSV)",
                                    "value": 0.0486, "date": "2026-12-14",
                                    "agrees": true, "diff_bp": 0.1},
                    "warnings": [], "error": null}
    }
  },

  "periods": {"annual_years": 10, "first": "2017-09-30", "last": "2026-09-26",
              "covers_5y": true, "covers_10y": true},

  "financials": {
    "years": [ { "period_end": "2026-09-26", "revenue": 478834000000.0, "...": "..." } ],
    "derived": [ { "period_end": "2026-09-26", "roic": 0.55, "roe": 1.31, "opm": 0.32,
                   "owner_earnings": 136056000000.0, "invested_capital": 197000000000.0,
                   "tax_rate": 0.16, "tax_rate_source": "effective", "...": "..." } ],
    "ttm": { "basis_type": "10K_ONLY", "period_end": "2026-09-26",
             "ttm_quarters": ["2025-12-27", "2026-03-28", "2026-06-27", "2026-09-26"],
             "revenue": 478834000000.0, "operating_income": 158063000000.0,
             "net_income": 123300000000.0, "ocf": 145097000000.0, "capex": 9041000000.0,
             "owner_earnings": 136056000000.0,
             "per_metric": {"revenue": {"value": 478834000000.0, "basis_type": "10K_ONLY",
                                        "method": "latest_fiscal_year", "tag": "...",
                                        "ttm_quarters": ["..."]}} },
    "shares_basis": {"tag": "WeightedAverageNumberOfDilutedSharesOutstanding",
                     "source": "SEC EDGAR XBRL companyfacts (us-gaap / dei)",
                     "as_of": "2026-09-26", "value": 14720306000.0,
                     "basis": "latest_reported_diluted_shares", "form": "10-K",
                     "used_for": "market_cap",
                     "alternative": {"tag": "dei:EntityCommonStockSharesOutstanding",
                                     "value": 14532182000.0, "as_of": "2026-10-23"}},
    "shares_diagnostics": {"split_adjusted": true, "adjusted_year_count": 4,
                           "split_events": [{"date": "2020-08-31", "ratio": 4.0}]},
    "tag_usage": {"revenue": {"tag": "RevenueFromContractWithCustomerExcludingAssessedTax",
                              "attempts": ["..."]}}
  },

  "market": {
    "price": 332.67, "price_currency": "USD", "price_as_of": "2026-12-14T21:00:01+00:00",
    "price_is_delayed": true, "price_source": "Yahoo Finance chart API v8 (...)",
    "market_cap": 4897004197020.0, "market_cap_basis": "latest_reported_diluted_shares",
    "market_cap_basis_note": "주가 × 최근 공시 가중평균 희석주식수",
    "shares_used": 14720306000.0, "shares_period_end": "2026-09-26",
    "shares_basis": {"...": "..."},
    "risk_free_10y": 0.04859,
    "risk_free_basis": "Yahoo ^TNX (Cboe 10년물 금리 지수, 원천 단위 %→소수 변환)",
    "risk_free_as_of": "2026-12-14T19:59:52+00:00",
    "risk_free_cross_check": {"...": "..."}
  },

  "gate": {
    "status": "PASS",
    "checks": [
      {"code": "FREQUENT_LOSSES", "label": "다년 적자 비율", "status": "PASS",
       "value": 0.0, "threshold": 0.2,
       "formula": "적자 회계연도 수 / 전체 회계연도 수", "detail": "0개 적자 / 10개 연도"},
      {"code": "NET_DEBT_OVER_5X_NI", "status": "PASS", "value": 0.711211, "threshold": 5.0,
       "formula": "장기부채 / 최근 3개 회계연도 평균 순이익 (없으면 TTM)",
       "detail": "장기부채 80.1B / 순이익 112.6B (3y_average)"},
      {"code": "SHARE_DILUTION", "status": "PASS", "value": -0.038743, "threshold": 0.02,
       "formula": "(최근 희석주식수/최초 희석주식수)^(1/연수) − 1",
       "detail": "21,006.8M → 14,720.3M (9년)"},
      {"code": "NEGATIVE_EQUITY", "status": "PASS", "value": 112093000000.0, "threshold": 0.0,
       "formula": "최근 회계연도 말 자기자본 < 0", "detail": "자기자본 112.1B"}
    ],
    "fail_codes": [], "warnings": [], "years_used": 10, "share_cagr": -0.038743
  },

  "moat": {
    "total_score": 94.91, "max_score": 100, "coverage": 1.0,
    "components": {
      "roic": {"score": 24.858, "max_score": 25, "weight": 0.25,
               "raw_value": {"mean": 0.560534, "stdev": 0.226717, "min": 0.201711, "years": 10},
               "formula": "ROIC = 세후영업이익(NOPAT) / 투하자본(장기부채+자기자본−현금)",
               "thresholds": "평균 0.25↑ 만점, 0.12 0.55; 표준편차 0.08↑ 최대 5점 감점"},
      "roe": {"...": "..."}, "gp_over_assets": {"...": "..."}, "margins": {"...": "..."},
      "owner_earnings": {"...": "..."}, "shareholder_returns": {"...": "..."},
      "balance_sheet": {"...": "..."}
    },
    "notes": ["VOLATILE_MARGINS"],
    "method": "가중 평균 — 산출 가능한 항목의 배점 합으로 재정규화(없는 항목을 0점 처리하지 않음)"
  },

  "valuation": {
    "price": 332.67, "price_as_of": "2026-12-14T21:00:01+00:00", "price_is_delayed": true,
    "market_cap": 4897004197020.0, "market_cap_basis": "latest_reported_diluted_shares",
    "shares_basis": {"...": "..."},
    "owner_earnings_ttm": 136056000000.0,
    "owner_earnings_yield": 0.027784,
    "risk_free_10y": 0.04859,
    "owner_earnings_spread": -0.020806,
    "enterprise_value": 4940810197020.0, "ebit_ttm": 158063000000.0, "ev_over_ebit": 31.26,
    "dcf": {
      "status": "ok", "reason": null,
      "model": "2단계 Owner Earnings DCF: 1단계 10년 성장 후 영구성장 0.025",
      "assumptions": {"owner_earnings_ttm": 136056000000.0, "historical_oe_cagr": 0.113327,
                      "growth_haircut": 0.6, "stage1_growth_base": 0.067996, "stage1_years": 10,
                      "terminal_growth": 0.025, "equity_risk_premium": 0.045,
                      "min_discount_rate": 0.08, "risk_free_10y": 0.04859},
      "scenarios": {"bear": {"growth_stage1": 0.034, "discount_rate": 0.11359,
                             "equity_value": 1.675e12, "value_per_share": 113.82},
                    "base": {"growth_stage1": 0.068, "discount_rate": 0.094, "...": "..."},
                    "bull": {"...": "..."}},
      "intrinsic_value_per_share": {"low": 113.82, "base": 190.33, "high": 256.90},
      "safety_margin": {"base": -0.7479, "conservative": -1.9228}
    }
  },

  "scores": {"total_score": 66.44, "quality_score": 94.91, "valuation_score": 0.0,
             "weights": {"quality": 0.70, "valuation": 0.30},
             "valuation_weight_split": {"safety_margin": 0.6667, "oe_spread": 0.3333}},

  "metrics": {"roic_mean": 0.560534, "roe_mean": 1.18098, "gpa_mean": 0.414329,
              "gpm_mean": 0.423982, "opm_mean": 0.288557, "opm_trend_per_year": 0.008812,
              "fcf_conversion_mean": 1.068866, "capex_intensity_mean": 0.141844,
              "payout_ratio_mean": 1.056736, "share_cagr": -0.038743,
              "price": 332.67, "market_cap": 4897004197020.0,
              "owner_earnings_ttm": 136056000000.0, "owner_earnings_yield": 0.027784,
              "owner_earnings_spread": -0.020806, "ev_over_ebit": 31.26, "safety_margin": -0.7479},

  "verdict": {
    "label": "WATCH",
    "total_score": 66.44, "quality_score": 94.91, "valuation_score": 0.0,
    "safety_margin": -0.7479,
    "reason_codes": ["GATE_PASSED", "THIN_SAFETY_MARGIN", "SCORE_BELOW_PASS"],
    "reasons": ["하드 필터 통과", "안전마진 20% 미만 (WATCH)", "총점이 PASS 기준 미만 (WATCH)"],
    "warnings": ["VOLATILE_MARGINS"],
    "thresholds": {"pass_score": 75, "watch_score": 55, "safety_margin_target": 0.2}
  },

  "null_fields": [],
  "error": null
}
```

### 2-3. `GET /api/screen`

쿼리: `limit`(1~100, 기본 20), `sort`(기본 `score`), `refresh`(bool).
`sort` 허용값: `score` · `total_score` · `quality` · `safety_margin` · `roic` · `roe` · `owner_earnings_yield` · `ticker`.
**`null` 은 정렬에서 항상 뒤로 간다**(값이 없다고 0으로 취급하지 않는다).

```json
{
  "generated_at": "2026-12-15T09:32:02+00:00",
  "formula_version": "v3-math-1.1.0",
  "universe": ["AAPL", "MSFT", "..."],
  "scanned": 50,
  "failed": [{"ticker": "ZZZ", "code": "TICKER_NOT_FOUND", "message": "...", "detail": {}}],
  "as_of_note": "손익·현금흐름·다년 비율은 각 기업 최근 회계연도 말(10-K) 기준, 재무상태표(EV·부채·자기자본)는 최신 분기(10-Q) 잔액 기준, 가격은 조회 시점의 마지막 체결가 · 모든 비율은 소수(0.15 = 15%)",
  "disclaimer": "이 목록은 발굴 후보가 아니라 버핏 철학 3개 가설을 통과한 종목 목록입니다. DCF 내재가치·안전마진은 백테스트 전 미검증 가설입니다. 투자 판단의 근거로 단독 사용하지 마세요.",
  "cached": false,
  "rows": [{"ticker": "ADBE", "company_name": "ADOBE INC.", "label": "PASS",
            "total_score": 97.63, "quality_score": 96.61, "valuation_score": 100.0,
            "safety_margin": 0.654, "roic_mean": 0.329, "roe_mean": 0.61,
            "opm_mean": 0.322, "gpa_mean": 0.52, "owner_earnings_yield": 0.1283,
            "ev_over_ebit": 9.04, "price": 204.93, "market_cap": 8.2566e10,
            "as_of": "2025-11-28", "balance_sheet_as_of": "2026-08-28",
            "balance_sheet_form": "10-Q", "api_status": "ok",
            "reason_codes": ["UNDERVALUED_QUALITY"], "warnings": []}],
  "items": [{"...": "rows 정렬 후 상위 limit 개"}]
}
```

`rows` 는 전체 스캔 결과(캐시 원본), `items` 는 요청한 정렬·개수를 적용한 결과다. 스캔 중 실패한 종목은 `failed` 로 분리되고 나머지 결과는 그대로 유효하다.

> 배치 파일(`out/v3_screen_YYYYMMDD.json`)은 **50종목 전수**를 남긴다(`scripts/run_batch_screen.py --limit 50`). 이때 `rows` 와 `items` 가 모두 50건이므로 `WATCH`/`FAIL` 전체를 파일로 대조할 수 있다.
> 각 행의 `balance_sheet_as_of`·`balance_sheet_form` 이 그 종목 잔액의 기준일·서식이다(예: 2026-12-15 스캔에서 43종목 `10-Q`, 7종목 `10-K`).

### 2-4. `GET /api/universe`

```json
{"count": 50, "tickers": ["AAPL", "MSFT", "..."],
 "note": "기본 프리셋(미국 대형 우량주). /api/analyze/{ticker} 는 프리셋 밖 티커도 조회한다."}
```

---

## 3. 메타데이터 병기 규칙 (뮤즈 #107-3)

모든 종목 응답은 `meta` 에 다음 5개를 **항상** 담는다(값을 못 구하면 `null`, 상태는 enum).

| 필드 | 의미 | 결측 시 |
|---|---|---|
| `meta.as_of` | **손익·현금흐름·다년 비율**의 기준일 = 최근 회계연도 말(`10-K` 시계열 마지막 연도) | 재무가 없으면 `null` |
| `meta.as_of_basis` | 위 기준일이 무엇인지 문장으로 밝힌 설명 | — |
| `meta.balance_sheet_as_of` | **재무상태표** 기준일 = 최신 공시 잔액의 기간 종료일(대개 최신 10-Q 분기 말) | 잔액이 없으면 `null` |
| `meta.balance_sheet_form` | 그 잔액의 공시서식 (`10-Q` / `10-K`) | `null` |
| `meta.balance_sheet_basis` | 어떤 항목을 기준일로 잡았는지(예: 최신 공시 잔액 (10-Q, total_assets)) | `null` |
| `meta.source` | 사용한 원천 요약 | `null` |
| `meta.observed_at` | 이 응답을 만들며 원천을 조회한 시각(UTC) | `null` |
| `meta.is_delayed` | 시세·금리가 지연/종가인지 | `null` |
| `meta.api_status` | 전체 상태 `ok`/`partial`/`error` | — |

> 두 기준일을 **구분한다**. 예: HD 는 `meta.as_of = 2026-02-01` (FY2025 손익 기준), `meta.balance_sheet_as_of = 2026-11-01` (`10-Q` Q3 잔액). 화면에 “재무 기준일” 하나만 쓸 때는 두 날짜를 같이 보여 주거나, 잔액(자기자본·부채·현금)을 보여주는 자리에 `balance_sheet_as_of` 를 쓴다.

원천별 상세는 `meta.sources.{financials,price,risk_free}` 에 같은 5개 + `source_url`·`error` 로 들어간다. 시세는 `meta.sources.price`, 금리는 `meta.sources.risk_free` 를 보면 되고, 화면의 "기준일/조회시각/지연" 배지는 이 값을 그대로 쓰면 된다.

`api_status` 판정:
* `ok` — 재무·시세·금리 모두 정상(또는 캐시)
* `partial` — 하나라도 `error`/`stale_cache`
* `error` — 재무 원천 자체가 실패(이 경우 API는 502)

---

## 4. TTM 구성 명시 (뮤즈 #107-4)

`financials.ttm` 은 합산 근거를 숨기지 않는다.

| 필드 | 값 |
|---|---|
| `basis_type` | `"TTM_PLUS_10K"` — 최신 10-Q 누적치로 TTM 구성(FY + YTD − 전년 YTD)<br>`"10K_ONLY"` — 최근 10-K 확정 연차가 최신 10-Q 이후이거나 10-Q 누적치가 없음 |
| `ttm_quarters` | 합산 구간 안에서 확인된 기간 종료일 목록(오름차순, 최대 4개). `10K_ONLY` 이면 마지막 항목이 회계연도 말 |
| `period_end` | TTM 이 끝나는 날 |
| `per_metric` | 지표별 `{value, basis_type, method, tag, ttm_quarters}` — 지표마다 기준이 다를 수 있음 |

`method` enum: `"fy_plus_ytd_minus_prior_ytd"` · `"ytd_annual"` · `"latest_fiscal_year"`.
전년 동기 누적치가 없으면 **TTM 을 만들지 않고** `status: "unavailable"`, `reason: "no_prior_year_ytd"` 로 남긴다(추정 금지).

**개념(태그) 선택 규칙 (v1.1.0)**: 후보 태그는 ① 최신 시점이 가장 앞선 태그군(±45일)만 남기고 ② 그 안에서 중간에 두 해 이상 빠진 시계열을 뺀 뒤 ③ **선언된 개념 순서**를 우선한다. 그래서 `OperatingIncomeLoss`(영업이익)가 최신 연도·분기까지 있으면 세전이익 태그로 폴백하지 않는다(이전에는 세전이익의 연차 점수가 많다는 이유로 뒤집혔다). 폴백은 영업이익 태그가 실제로 끊겼을 때만 일어나며, 실제 쓴 태그는 `financials.tag_usage.{지표}.tag` 에 남는다.

예(LOW, `out/v3_analyze_LOW.json`): `operating_income` 태그 = `OperatingIncomeLoss`, TTM = **$10,386M**(FY2025 $10,153M + 9개월 YTD $8,678M − 전년 동기 $8,445M). 이전 구현은 세전이익 TTM $8,850M 를 썼다.

실제 예(`AAPL`, 10-K FY2026 이 최신):
```json
"ttm": {"basis_type": "10K_ONLY", "period_end": "2026-09-26",
        "ttm_quarters": ["2025-12-27", "2026-03-28", "2026-06-27", "2026-09-26"],
        "owner_earnings": 136056000000.0}
```

---

## 5. 주식수 기준 명시 (뮤즈 #107-5)

`financials.shares_basis` (그리고 `valuation.shares_basis`) 에 시총·주당가치 계산에 쓴 주식수를 그대로 적는다.

```json
"shares_basis": {
  "tag": "WeightedAverageNumberOfDilutedSharesOutstanding",
  "source": "SEC EDGAR XBRL companyfacts (us-gaap / dei)",
  "as_of": "2026-09-26",
  "value": 14720306000.0,
  "basis": "latest_reported_diluted_shares",
  "form": "10-K",
  "used_for": "market_cap",
  "alternative": {"tag": "dei:EntityCommonStockSharesOutstanding",
                  "value": 14532182000.0, "as_of": "2026-10-23"}
}
```

| `basis` | 의미 |
|---|---|
| `latest_reported_diluted_shares` | 최근 공시 가중평균 희석주식수(우선) |
| `cover_shares_outstanding_fallback` | 희석주식수 미확인 → 표지 발행주식수로 폴백 |

`shares_diagnostics` 에 분할 보정(`split_adjusted`, `split_events`)과 단위 정규화 흔적이 남는다.
* XBRL 주식수는 공시 시점 기준이므로, **제출일(`filed`) 이후의 주식분할**만 곱해 현재 기준으로 환산한다(이중 보정 방지).
* 일부 기업이 백만 주 단위로 보고한 값(`< 100,000`)은 ×1,000,000 으로 환산하고 `unit_scale_applied` 에 남긴다.

---

## 5-1. 재무상태표 최신 분기 반영 (`financials.latest_bs`, 검산 #119-2)

다년 시계열(`financials.years`)은 **회계연도 말(10-K) 값**을 유지한다(ROIC·ROE·GP/A·마진의 다년 일관성). 반면 단일 시점을 쓰는 판정은 **최신 공시 잔액**으로 계산한다.

```json
"latest_bs": {
  "status": "ok",
  "as_of": "2026-11-01",
  "as_of_basis": "최신 공시 잔액 (10-Q, total_assets)",
  "form": "10-Q", "filed": "2026-11-20",
  "source": "SEC EDGAR XBRL companyfacts (us-gaap) — 최신 분기(10-Q)/연도(10-K) 잔액",
  "total_assets": 110102000000.0, "equity": 18134000000.0, "cash": 1968000000.0,
  "long_term_debt": 46874000000.0, "short_term_debt": 5609000000.0, "total_debt": 52483000000.0,
  "fields": {"equity": {"status": "ok", "value": 18134000000.0, "tag": "StockholdersEquity",
                       "period_end": "2026-11-01", "form": "10-Q", "filed": "2026-11-20"},
             "...": "..."},
  "excluded_stale_fields": [],
  "period_mix": ["2026-11-01"]
}
```

| 규칙 | 내용 |
|---|---|
| 우선순위 | 항목별로 가장 최근 잔액. 최신 `10-K` 가 `10-Q` 보다 최신이면 그 `10-K` 를 쓴다 |
| 오래된 값 배제 | 최신 기준일보다 `BS_COMPONENT_MAX_AGE_DAYS`(400일) 넘게 오래된 항목은 스냅샷에서 빼고 `excluded_stale_fields` 에 기록한다(예: 2018년 단기차입, 2022년 장기부채를 2026년 부채에 더하지 않음) |
| 부채 합계 | `long_term_debt` = 비유동 + 유동, `total_debt` = `long_term_debt` + 단기차입. 구성 항목이 N/A 면 해당 항목을 뺀 값 |
| 쓰는 곳 | `gate.NEGATIVE_EQUITY`(자기자본), `gate.NET_DEBT_OVER_5X_NI`(분자 부채), `moat.components.balance_sheet`(부채·현금), `valuation.enterprise_value`(EV = 시총 + 부채 − 현금). 각 블록에 `balance_sheet_basis`/`as_of` 로 근거가 같이 나온다 |
| 스냅샷이 없을 때 | 가장 마지막 회계연도 말 값으로 물러나고 `basis: "latest_fiscal_year_end"` 로 표시한다(숨기지 않음) |

예: HD 자기자본은 FY2025 말 $12,813M 이 아니라 **`2026-11-01` 10-Q $18,134M** 로 판정되고, LOW 는 FY2025 −$9,917M → **`2026-10-30` −$6,408M** 로 갱신된다(둘 다 부호는 그대로, 금액만 최신).

---

## 6. 판정·사유 코드 Enum (뮤즈 #107-6)

`verdict.reason_codes`·`gate.fail_codes`·`gate.warnings`·`moat.notes` 는 **아래 표의 코드만** 쓴다(자유 텍스트 금지). 사람이 읽는 문장은 `verdict.reasons` 에 코드 순서대로 함께 온다.

### 6-1. 하드 필터 탈락 (`severity: fail`)

| 코드 | 조건 | 임계치 |
|---|---|---|
| `FREQUENT_LOSSES` | 적자 회계연도 수 / 전체 회계연도 수 > 0.20 (최소 5개 연도 필요) | `GATE_LOSS_RATIO_MAX = 0.20` |
| `NET_DEBT_OVER_5X_NI` | 장기부채 / 최근 3개년 평균 순이익 > 5 (평균이 0 이하면 즉시 탈락) | `GATE_DEBT_PAYBACK_MAX = 5.0` |
| `SHARE_DILUTION` | 희석주식수 CAGR > +0.02 | `GATE_SHARE_CAGR_MAX = 0.02` |
| `NEGATIVE_EQUITY` | 최신 분기(10-Q, 없으면 10-K) 말 자기자본 < 0 | 0 |

### 6-2. 데이터 부족·경고 (`severity: warning` / `error`)

| 코드 | 의미 |
|---|---|
| `INSUFFICIENT_DATA` | 회계연도 5개 미만 등으로 판정 불가 |
| `MISSING_MARKET_PRICE` | 시세 없음 → 안전마진 계산 불가 |
| `MISSING_RISK_FREE` | 10년물 금리 없음 → 스프레드·DCF 계산 불가 |
| `MISSING_SHARES` | 주식수 없음 → 시총·주당가치 계산 불가 |
| `MISSING_OWNER_EARNINGS` | OCF/CapEx 결측 |
| `NEGATIVE_OWNER_EARNINGS` | TTM Owner Earnings ≤ 0 → DCF 생략 |
| `OE_UNVERIFIED` | **1986 OE = N/A** — 유지 CapEx·유지 운전자본의 공시 근거(출처·기간)가 없음 → DCF 생략, PASS 보류(HOLD, 근거 부족) |
| `AB_INPUT_MISSING` | `A = OCF − CapEx`·`B = OCF − D&A` 중 한쪽이 N/A → PASS·WATCH 근거 부족(HOLD, 근거 부족) |
| `EQUITY_SHRED_BY_BUYBACKS` | 자기자본 50%↑ 감소 + 누적 자사주매입 > 누적 순이익×0.5 (자본잠식 아님, 참고 플래그) |
| `LOW_ROIC` | 다년 ROIC 최저 < 0.05 |
| `VOLATILE_MARGINS` | 영업이익률 표준편차 ≥ 0.02 |
| `DECLINING_MARGIN` | 영업이익률 회귀 기울기 < 0 |
| `SLOW_DILUTION` | 희석주식수 CAGR 0.5%~2% |
| `LOW_FCF_CONVERSION` | FCF/순이익 평균 < 0.6 |
| `LOW_COVERAGE` | `moat.coverage < MIN_MOAT_COVERAGE`(잠정 0.60) → 점수는 표시하되 PASS 차단(WATCH 이하) |

### 6-3. 판정 설명 (`severity: info`)

| 드 | 의미 |
|---|---|
| `GATE_PASSED` | 하드 필터 통과(탈락 조건 없음) |
| `UNDERVALUED_QUALITY` | `total_score ≥ 75` 이고 안전마진 ≥ 0.20 → **PASS** |
| `THIN_SAFETY_MARGIN` | base 안전마진 < 0.20 → **HOLD**(가정 민감도). 2단계에서 WATCH → HOLD 로 변경 |
| `ASSUMPTION_SENSITIVE` | base ≥ 20% 이지만 스트레스에서 판정이 뒤집힘 → HOLD |
| `STRESS_FLOOR_NEGATIVE` | 스트레스 5종 중 하나라도 안전마진 < 0% → HOLD |
| `PROXY_AB_STRADDLE` | A·B 안전마진이 20% 문턱을 사이에 둠 → HOLD |
| `OE_PERIOD_SPLIT` | 1986 OE 3년 평균과 5년 평균의 판정이 갈림 → HOLD |
| `VALUATION_INCOMPLETE` | 가격 근거 부족 → HOLD, 종합점수 N/A |
| `SCORE_BELOW_PASS` | `55 ≤ total_score < 75` → WATCH |
| `QUALITY_BELOW_THRESHOLD` | `total_score < 55` 또는 하드 필터 탈락 → FAIL |

`HOLD`(판정 보류)는 `WATCH`(근거가 갖춰진 관찰)와 구분한다. 판정 순서는 다음과 같다(앞이 우선).
1. **하드 게이트 탈락은 항상 FAIL.** 근거가 비어 있어도 HOLD 로 덮지 않는다.
2. 근거 부족(`INSUFFICIENT_DATA`·`OE_UNVERIFIED`·`AB_INPUT_MISSING`·`MISSING_CORE_INPUT`·`LOW_COVERAGE`·`EVIDENCE_MISMATCH`·`GATE_INPUT_MISSING`·시총 N/A) → **HOLD**. 종합점수는 `null`, 질 점수는 별도 표시. 확인된 게이트 탈락 사유는 함께 남긴다.
3. **PASS** = 종합점수 ≥ 75 **그리고** base 안전마진 ≥ 20% **그리고** 스트레스 5종 각각 ≥ 0% **그리고** A·B 교차검증 존재.
4. 가정 민감도(base < 20% · 스트레스 < 0% · A·B 문턱 걸침 · 3년/5년 판정 갈림) → **HOLD**.
5. 나머지 종합점수 ≥ 55 → **WATCH**, 미만 → **FAIL**.
6. `HOLD` 는 `hold_category`(evidence=근거 부족 / assumption=가정 민감도)와 `hold_reasons` 로 사유를 나눠 표기한다. 중복 사유는 양쪽 목록에 모두 남기고 대표 범주는 근거 부족을 우선한다.

시총은 유효한 공시 표지 발행주식수를 우선한다. 희석 평균을 쓰면 추정 경로를 명시한다. 가격/주식수 기준일이 없거나 미래·미공개 주식수이면 거부한다. 540일은 실증으로 확정된 기준이 아닌 기존 상한이다. 스캔에서는 HOLD가 종합점수 정렬 하단에 남으며 별도로 필터링할 수 있다.

---

## 7. 점수 breakdown (뮤즈 #107-7)

`moat.components.{항목}` 은 항상 `raw_value` · `score` · `max_score` · `weight` · `formula` · `thresholds` 를 갖는다. `weight = max_score / 100`. v3.3.2 부터 `source_lineage`(연도별 `tag`·`accn`·`form`·`filed`·`period_end` 배열)도 함께 갖는다.

| 항목 키 | 만점 | 내용 |
|---|---|---|
| `roic` | 25 | ROIC 평균·표준편차·최저 (표준편차 페널티 포함) |
| `roe` | 15 | ROE 수준(10) + 흑자연수 비율(5) |
| `gp_over_assets` | 10 | 매출총이익 / 총자산 |
| `margins` | 15 | OPM 수준(8) + 회귀 기울기(4) + 안정성(3) |
| `owner_earnings` | 15 | OE 양(+) 연수(5) + FCF 전환율(5) + CapEx 부담(5) |
| `shareholder_returns` | 10 | (배당+자사주매입)/OE(6) + 주식수 감소(4) |
| `balance_sheet` | 10 | 부채/이익(6) + 현금/부채(4) |

가중 평균은 **산출 가능한 항목만**으로 재정규화한다. 예: GP/A 결측이면 분모가 90이 되고 `coverage = 0.9`. 결측을 0점으로 깎지 않는다.

`moat.total_score` = 0~100. `scores.total_score` = 질 점수 ×0.70 + 밸류에이션 점수 ×0.30 (필수 근거가 부족하면 `null`, 가중치 재정규화 없음).
밸류에이션 점수는 `안전마진`(0.20/0.30 비중) 과 `Owner Earnings 스프레드`(0.10/0.30 비중) 로 구성된다.

---

## 8. 에러 응답 규격 (뮤즈 #107-8)

모든 오류는 아래 형태 하나로 통일한다.

```json
{"error": {"code": "TICKER_NOT_FOUND", "message": "SEC 티커 목록에 없는 티커입니다: ZZZZ",
           "detail": {"ticker": "ZZZZ", "source": "SEC EDGAR company_tickers.json"}}}
```

| HTTP | `error.code` | 발생 조건 | `detail` 예 |
|---|---|---|---|
| 400 | `INVALID_PARAMETER` | 쿼리·경로 파라미터 형식/범위 오류 (`limit=0`, 지원하지 않는 `sort`) | `{"errors": [...], "allowed": [...]}` |
| 401 | `WRITE_AUTH_REQUIRED` | 쓰기 API 에 토큰이 필요한데 `Authorization: Bearer`/`X-Screener-Write-Token` 헤더가 없거나 불일치 (v3.3.1, `WWW-Authenticate: Bearer`) | `{"env": "SCREENER_WRITE_TOKEN", "accepted_headers": [...], "method": "POST", "path": "/api/journal"}` |
| 403 | `WRITE_READ_ONLY` | 서버에 `SCREENER_WRITE_TOKEN` 이 없어 쓰기 API 를 거부(기본 모드, v3.3.1) | `{"env": "SCREENER_WRITE_TOKEN", "mode": "read_only", "protected_endpoints": ["POST /api/journal"], "how_to_enable": "..."}` |
| 404 | `TICKER_NOT_FOUND` | SEC `company_tickers.json` 에 없는 티커 | `{"ticker": "ZZZZ"}` |
| 404 | `JOURNAL_ENTRY_NOT_FOUND` | `GET /api/journal/{entry_id}` 에 없는 `entry_id` | `{"entry_id": "jrn_...", "journal_path": "..."}` |
| 422 | `INSUFFICIENT_DATA` | 티커는 존재하나 10-K 시계열이 3개년 미만이거나 핵심 항목 결측 | `{"ticker": "X", "annual_years": 2, "null_fields": [...]}` |
| 502 | `UPSTREAM_FAILED` | SEC companyfacts 조회 실패(캐시도 없음) | `{"ticker": "X", "api_status": "error", "error": "HTTP 503"}` |
| 500 | `INTERNAL_ERROR` | 위에 속하지 않는 서버 예외 | `{}` |

`/api/screen` 은 개별 종목 실패로 전체 요청을 실패시키지 않는다. 실패 종목은 `failed[]` 에 `{ticker, code, message, detail}` 로 담기고 응답은 200 이다.

---

## 9. 데이터 원천과 정책

| 데이터 | 원천 | 무료 여부 | 캐시 |
|---|---|---|---|
| 재무 시계열·TTM | SEC EDGAR XBRL `companyfacts` (`data.sec.gov`) + `company_tickers.json` | 무료 공개 API | 7일 |
| 현재가 | Yahoo Finance 공개 chart v8 (`query1.finance.yahoo.com`) | 무료 공개 | 10분 |
| 미 10년물 금리 | Yahoo `^TNX` + 미 재무부 일별 국채금리 CSV(교차 확인) | 무료 공개 | 10분 / 6시간 |
| 주식분할 | Yahoo chart `events=splits` (10년) | 무료 공개 | 30일 |

* SEC 정책: 요청마다 식별 가능한 `User-Agent`(환경변수 `EDGAR_IDENTITY`, 없으면 저장소 기본값)와 **초당 8요청 이하** 스로틀(`SEC_MIN_INTERVAL_SEC = 0.125`)을 지킨다. 429/5xx 는 지수 백오프 재시도.
* 결제·유료 API 키를 쓰지 않는다.
* 원본 시계열은 재배포하지 않는다(`data/v3/cache/` 는 git 제외). 인용한 값만 `out/v3_*.json` 에 남는다.

---

## 10. 세 가지 핵심 가설 — 수식·결측 처리·가중치 근거 (뮤즈 #114-2)

이 스크리너는 "좋은 주식을 찾는다"고 주장하지 않는다. **버핏 철학을 세 개의 반증 가능한 가설로 옮겨 계산하고, 가설을 통과한 목록을 돌려준다.** 각 가설은 아래 지표 묶음으로 측정되고, 모든 원값은 `moat.components.*.raw_value` 에 남는다.

### 가설 1 — 경쟁우위(해자)가 있고 장기적으로 일관된다

| 측정 지표 | 수식 | 결측 처리 |
|---|---|---|
| GP/A | 매출총이익 ÷ 총자산 (다년 평균) | `gross_profit` 태그 미공시 → 항목 `null`, 분모에서 제외 |
| ROIC | NOPAT ÷ (장기부채 + 자기자본 − 현금), NOPAT = EBIT × (1 − 실효세율) | 실효세율을 못 구하면 법정세율 0.21 사용 + `tax_rate_source: "statutory_assumption"`. 부채·자기자본 결측 → 그 해 ROIC `null` |
| ROE 일관성 | 순이익 ÷ 평균자기자본, 흑자연수 ÷ 전체연수 | 자기자본 ≤ 0 인 해는 제외(0으로 나누지 않음) |
| 마진 수준·추세·안정성 | OPM = 영업이익 ÷ 매출, 연도 인덱스 선형회귀 기울기, 표준편차 | 3개년 미만이면 기울기 `null`(0점 아님, 항목 재정규화) |

배점 근거: 해자의 핵심 증거는 **자본을 태운 양 대비 남는 이익**(ROIC·GP/A)이고 추세는 부수 증거라는 순서로 25 + 10 + 마진 15점을 배분했다. 표준편차 페널티(최대 5점)는 "좋다가 나빠지는" 기업을 평균만 좋은 기업과 구분하기 위한 것이다.

### 가설 2 — 높은 자기자본이익률이 유지된다

| 측정 지표 | 수식 | 결측 처리 |
|---|---|---|
| ROE 수준 | 순이익 ÷ 평균자기자본(기말·기초 평균, 기초가 없으면 기말) | 자기자본 결측·음수 → 그 해 `null` |
| ROE 지속성 | ROE > 0 인 연도 수 ÷ ROE 산출 가능 연도 수 | 산출 가능 연도 0 → 항목 전체 `null` |

배점 근거: 수준 10점 + 지속성 5점. 버핏이 본 것은 한 해의 높은 ROE 가 아니라 **10년간 유지되는 ROE** 이므로 지속성을 별도 5점으로 떼어 두었다. 자사주매입으로 자기자본이 줄어 ROE 가 기계적으로 높아지는 경우는 `EQUITY_SHRED_BY_BUYBACKS` 로 경고한다.

### 가설 3 — 이익이 현금으로 남고 주주에게 돌아간다

| 측정 지표 | 수식 | 결측 처리 |
|---|---|---|
| Owner Earnings | OCF − CapEx (연차·TTM) | OCF 또는 CapEx 결측 → `null` (DCF 는 `MISSING_OWNER_EARNINGS`) |
| FCF 전환율 | (OCF − CapEx) ÷ 순이익 | 순이익 ≤ 0 인 해는 제외 |
| CapEx 부담 | CapEx ÷ 순이익 | 순이익 ≤ 0 이면 `null` |
| 주주환원율 | (배당 + 자사주매입) ÷ Owner Earnings | 태그 자체가 없으면 0으로 간주하고 `assumptions` 에 기록, 값이 있는데 그 해만 결측이면 `null` |
| 주식수 감소 | 희석주식수 CAGR, 분할 보정 후 | 분할 이벤트 미확인 + 연 50% 급변 → CAGR `null`(`UNAVAILABLE`) |

배점 근거: OE 양(+) 5점 · 전환율 5점 · CapEx 부담 5점으로 "현금이 남는가"를 15점, 환원 10점으로 "남은 현금이 주주에게 오는가"를 따로 평가한다. 회계 이익만 좋고 현금이 없는 기업(전환율 < 0.6)은 `LOW_FCF_CONVERSION` 으로 경고한다.

### 가중치와 재정규화 규칙

항목 배점 합은 100점(ROIC 25 · ROE 15 · 마진 15 · GP/A 10 · Owner Earnings 15 · 주주환원 10 · 재무건전성 10)이다. **결측 항목은 0점이 아니라 분모에서 빠지고**, `moat.coverage` 에 산출 가능 배점 비율이 남는다. 데이터가 부족한 기업이 데이터가 많은 기업보다 불리해지지 않게 하기 위한 규칙이며, 대신 `coverage < 0.7` 인 결과는 화면에서 신뢰도가 낮은 것으로 표시하는 것을 권장한다.

---

## 11. 표기 규칙 — '미검증 가설'과 '가설 통과 목록' (뮤즈 #114-1)

1. **DCF 내재가치와 안전마진은 백테스트 전까지 '미검증 가설'이다.** 할인율·성장률 가정(ERP 0.045, 1단계 5년·비교 10년, 영구성장 0.015·비교 0%/2.5%, 성장 haircut 0.6, 할인율 하한 0.08·민감도 ±1%p)에 민감하므로, 이 값을 매수 근거로 단정하지 않는다. 응답에서는 `valuation.dcf.assumptions` 로 가정을 전부 노출하고, 화면에서도 "내재가치 추정(미검증)" 으로 표기한다.
2. **전 종목 스크리닝 결과는 '발굴 후보'가 아니라 '가설 통과 목록'이다.** `/api/screen` 응답의 `disclaimer` 필드에 같은 문장을 담아 두었으니 화면 상단에 그대로 노출한다.
3. 이 규칙은 카피에만 그치지 않는다 — 각 종목의 `verdict.reason_codes` 와 `gate.checks[].formula` 가 어떤 조건으로 통과했는지 그대로 보여주므로, 사용자가 가설을 직접 반증할 수 있어야 한다.
4. **DCF 입력과 순이익 차이**: v3.5.0 부터 판정용 DCF 입력은 **1986 OE**(보고이익 + D&A(SBC 제외) − 유지 CapEx − 유지 운전자본)의 5년 평균이다. `owner_earnings_ttm`(=`OCF − CapEx`)과 `B`(=`OCF − D&A`)는 순서가 뒤집힐 수 있는 **대리지표**이며 교차검증에만 쓴다. 유지 투자의 성장분 구분 근거가 없으면 OE 는 `null` 이고 PASS 는 보류된다(과대평가 오해 방지를 위해 `DCF_DISCLAIMER` 에도 병기).

---

## 12. 한계와 주의

1. **XBRL 품질 문제는 코드가 보정하고 흔적을 남긴다** — 태그 교체, 백만 주 단위 보고, 주식분할. 보정 근거는 `tag_usage` · `shares_diagnostics` · `shares_basis` 에 있다.
2. **금융업(은행·보험)** 은 매출총이익 태그가 없어 `gp_over_assets` 가 결측이고, 예금성 부채가 장기부채로 잡혀 `NET_DEBT_OVER_5X_NI` 에 걸릴 수 있다(프리셋의 `AXP`). 금융업 전용 규칙은 v3 범위 밖이다.
3. **음수 자기자본**(`LOW`, `MCD`, `SBUX` 등 자사주매입 누적 기업)은 규칙대로 FAIL 이며, 자사주매입에 의한 것인지는 `EQUITY_SHRED_BY_BUYBACKS` 로 분리 표시한다.
4. **DCF 는 모델 가정을 포함한다** — ERP 0.045, 영구성장 0.025, 할인율 하한 0.08, 성장 haircut 0.6. 가정은 `valuation.dcf.assumptions` 에 전부 노출된다. 가정을 바꾸면 `formula_version` 을 올린다.
5. **시세는 실시간 호가가 아니다** — 장 마감 후에는 마지막 체결가이며 `is_delayed: true`, `note` 에 경과 시간이 적힌다.
6. 화면에서 `null` 을 `"N/A"` 로 바꾸는 것은 프론트 몫이며, 그때도 "값 없음"과 "0"을 구분해야 한다.
7. **재무상태표와 손익의 기준일이 다르다** — 손익은 최근 회계연도 말, 잔액은 최신 분기다. 기간이 다른 손익과 잔액을 산술로 섞는 새 지표를 만들 때는 양쪽 기준일을 응답에 함께 남겨야 한다(예: ROIC·ROE 는 다년 시계열만 사용해 이 문제를 피한다).
8. **부채 태그가 없거나 오래 정지된 기업은 부채가 `null` 이다** — 예로 2026-12-15 스캔에서 `ORCL`(장기부채 태그가 2022 년 이후 미공시)·`DE`·`GIS` 는 `latest_bs.total_debt` 가 `null` 이므로 `EV/EBIT` 가 N/A 이고 부채상환연수·재무건전성 항목은 분모에서 빠진다(부채 0 으로 간주하지 않는다). XBRL 태그 매핑을 늘리면 해소된다.

---

## 13. `evidence` — 수치별 출처·기간·제출일·산식·검증상태 (v3.1.0)

`/api/analyze/{ticker}` 응답 최상위에 `evidence` 가 있다. **모든 핵심 숫자가 어느 XBRL 태그·어느 기간·언제 제출된 공시에서 나왔고, 어떤 산식으로 계산됐고, 내부 검산을 통과했는지**를 한 객체로 묶는다.

```json
"evidence": {
  "basis": "각 수치의 원공시 XBRL 태그·기간·제출일(filed)·산식·검증상태",
  "filed_cutoff": null,
  "verification_status_enum": ["verified", "mismatch", "NOT_EVALUABLE"],
  "summary": {"total": 9, "verified": 9, "mismatch": 0, "not_evaluable": 0, "warnings": []},
  "metrics": {
    "revenue": {
      "label": "매출", "value": 171222000000.0, "unit": "USD",
      "tag": "RevenueFromContractWithCustomerExcludingAssessedTax",
      "period": "2026-11-01", "form": "10-Q", "filed": "2026-11-20",
      "accn": "0001628280-26-075287",
      "source_lineage": [{"tag": "RevenueFromContractWithCustomerExcludingAssessedTax",
                           "accn": "0001628280-26-075287", "form": "10-Q",
                           "filed": "2026-11-20", "period_end": "2026-11-01"}],
      "formula": "TTM 매출 (10-K 확정치 + 최신 10-Q YTD − 전년 동기 YTD)",
      "raw_inputs": {"tag": "...", "method": "fy_plus_ytd_minus_prior_ytd",
                     "basis_type": "TTM_PLUS_10K", "accn": "0000354950-26-000xxx",
                     "frame": "CY2026Q3", "components": {"fiscal_year_value": 159514000000.0,
                     "ytd_value": 40551000000.0, "prior_ytd_value": 28843000000.0, "...": "..."},
                     "ttm_quarters": ["2025-11-02", "2026-05-03", "2026-08-02", "2026-11-01"],
                     "gross_profit": 56582000000.0, "gross_profit_tag": "GrossProfit"},
      "checks": [{"check": "gross_profit_le_revenue", "status": "pass",
                  "expected": 171222000000.0, "actual": 56582000000.0, "note": "..."}],
      "verification_status": "verified", "reason": null
    },
    "owner_earnings": {"...": "...", "checks": [{"check": "ocf_minus_capex", "status": "pass"}]},
    "equity": {"...": "...", "period": "2026-11-01", "form": "10-Q", "filed": "2026-11-20"},
    "long_term_debt": {"...": "...", "raw_inputs": {"long_term_debt": 46874000000.0,
                       "short_term_debt": 5609000000.0, "long_term_debt_noncurrent_tag": "..."}}
  }
}
```

### 13-1. 대상 지표 9개 (`evidence.metrics` 키)

| 키 | 의미 | 기준 |
|---|---|---|
| `revenue` | 매출 | TTM |
| `operating_income` | 영업이익 | TTM |
| `net_income` | 순이익 | TTM |
| `ocf` | 영업활동현금흐름 | TTM |
| `capex` | 자본적지출 | TTM |
| `owner_earnings` | Owner Earnings = OCF − CapEx | TTM |
| `equity` | 자기자본 | 최신 공시 잔액(10-Q 우선) |
| `long_term_debt` | 총부채(장기부채 비유동+유동 + 단기차입) | 최신 공시 잔액 |
| `cash` | 현금성자산 | 최신 공시 잔액 |

* `value` 는 **판정에 실제로 쓰인 값과 같다**(`financials.ttm.*`, `financials.balance_sheet.*` 와 일치).
* `tag` 는 접두사 없는 XBRL 태그명(`us-gaap:`)이고, 파생 지표(Owner Earnings·총부채)는 더한 태그를 ` + `/` − ` 로 이어 쓴다.
* `period`·`filed`·`form` 은 그 값이 실린 기간 종료일·제출일·서식이다. `as_of` 모드에서는 **모두 `filed <= as_of`** 다.
* `accn`·`frame` 은 companyfacts 가 준 공시 접수번호·기간 프레임(있을 때만, 없으면 `null`).

### 13-2. `verification_status` (고정 enum)

| 값 | 의미 |
|---|---|
| `verified` | 값이 있고 내부 일관성 검사를 모두 통과(또는 해당 검사 없음) |
| `mismatch` | 값은 있으나 검사가 어긋남 → `checks[].status = "fail"` + `summary.warnings` 에 `EVIDENCE_MISMATCH` |
| `NOT_EVALUABLE` | 값이 없어 검증할 수 없음(`value: null`, `reason` 코드) — **0 이 아니라 "평가 불가"** |

> 결측은 문자열 `"null"` 이 아니라 `"NOT_EVALUABLE"` 이다. 화면에서는 `"N/A"` + `reason`(`no_ttm_value`·`balance_sheet_unavailable`·`no_debt_field`·`no_prior_year_ytd` 등)으로 보여 준다.

`checks[].status` 는 `pass` / `fail` / `skipped` 세 값이다. 대표 검사:

| 검사 | 규칙 | 대상 |
|---|---|---|
| `ttm_components_sum` | 직전 회계연도 + YTD − 전년 동기 YTD = TTM 값 | TTM 지표 |
| `ocf_minus_capex` | OCF − CapEx = `owner_earnings_ttm` | `owner_earnings` |
| `gross_profit_le_revenue` | 매출총이익 ≤ 매출 | `revenue` |
| `debt_components_sum` | 장기부채 + 단기차입 = `total_debt` | `long_term_debt` |

`summary.warnings` 는 `[{"code": "EVIDENCE_MISMATCH", "metric": "owner_earnings", "detail": "ocf_minus_capex"}]` 형태다.

### 13-3. `source_lineage` — 수치별 출처 계보 (v3.3.2)

각 수치/지표에 출처 한 건 이상을 배열로 붙인다. 한 건의 형태는 항상:

```json
{"tag": "StockholdersEquity", "accn": "0001628280-26-075287", "form": "10-Q",
 "filed": "2026-11-20", "period_end": "2026-02-01"}
```

* 값이 없는 칸은 `null`(화면은 `N/A`) — 0·추정치로 채우지 않는다.
* `moat.components.*`·`gate.checks[]`·`valuation.source_lineage.*`·`evidence.metrics.*`·최상위 `source_lineage`(지표 키별 배열: `roic_mean`, `owner_earnings_ttm`, `safety_margin`, `total_score` 등)에 포함된다.
* 다년 평균 지표(ROIC·ROE·GP/A·마진 등)는 한 accession 으로 대표하지 않고 **연도별 배열**로 병기한다(기간마다 접수번호가 다를 수 있다).
* 시세·금리처럼 SEC XBRL 이 아닌 원천은 `tag`·`accn` 등이 `null` 이고 `source` 에 원천 설명을 둔다.

---

## 14. 투자 `Journal` — 판정 고정 저장과 자동 대조 (v3.1.0)

판정은 그날의 가격과 그날 공시된 재무제표에 대한 주장이다. Journal 은 **판정 시점의 입력·가설·반증 조건을 그대로 고정 저장**하고, 나중에 최신 분석과 자동 대조해 `intact` / `warning` / `disproved` 를 돌려준다.

* 저장 위치: `data/v3/journal.json` (기본, `.gitignore` — 재배포 대상 아님). 테스트·재현은 환경변수 `SCREENER_JOURNAL_PATH`.
* 손상된 파일은 빈 Journal 로 취급하고 원본을 덮어쓰지 않는다(항목 추가 시에만 원자적으로 다시 쓴다).

### 14-1. `POST /api/journal`

본문 (`Content-Type: application/json`):

```json
{"ticker": "HD", "note": "금리 하락 시 재확인",
 "custom_disproof": ["주택 거래량 두 분기 연속 감소", "매출총이익률 33% 미만"],
 "as_of": null, "refresh": false}
```

| 필드 | 필수 | 의미 |
|---|---|---|
| `ticker` | ✔ | 고정할 티커 |
| `note` | | 판정 사유·메모 |
| `custom_disproof` | | 사용자가 직접 적는 반증 조건 — 문자열 또는 문자열 배열 |
| `as_of` | | 과거 시점 스냅샷을 고정하려면 `YYYY-MM-DD` (§15 규칙 동일) |
| `refresh` | | `true` 면 TTL 캐시를 무시하고 원천 재조회 |

응답 `201` — 저장된 항목 전체(§14-3 구조) + `drift_check`. `as_of 없이` 저장하면 방금 쓴 분석과 대조하므로 대개 `intact` 이고, **`as_of` 로 과거 스냅샷을 고정하면 최신 분석과 대조한 결과**가 온다(그때 이후 새 공시·지표 변화가 바로 보인다). 오류는 §8 규격(`404 TICKER_NOT_FOUND`, `422 INSUFFICIENT_DATA`, `400 INVALID_PARAMETER`).

**쓰기 인증 (v3.3.1)** — 이 엔드포인트만 토큰을 요구한다.

| 서버 | 요청 헤더 | 결과 |
|---|---|---|
| `SCREENER_WRITE_TOKEN` 미설정 | — | `403 WRITE_READ_ONLY` (읽기 API 는 정상) |
| 설정 | `Authorization: Bearer <토큰>` 또는 `X-Screener-Write-Token: <토큰>` 일치 | `201` (기존 응답 그대로) |
| 설정 | 헤더 없음 / 불일치 | `401 WRITE_AUTH_REQUIRED` + `WWW-Authenticate: Bearer` |

인증을 통과해도 본문 규격 검사(`400 INVALID_PARAMETER`·`422 INSUFFICIENT_DATA`)는 그대로다.

### 14-2. `GET /api/journal` · `GET /api/journal/{entry_id}`

쿼리: `ticker`(그 티커만), `refresh`(대조용 현재 분석을 캐시 없이 재계산).

```json
{
  "generated_at": "2026-12-15T10:03:19+00:00",
  "journal_path": "data/v3/journal.json",
  "journal_schema": "journal-1.0.0",
  "count": 2,
  "filter": {"ticker": null},
  "drift_summary": {"intact": 1, "warning": 1, "disproved": 0, "unknown": 0},
  "drift_status_enum": ["intact", "warning", "disproved", "unknown"],
  "entries": [{"...": "§14-3", "drift_check": {"...": "§14-4"}}]
}
```

목록은 `created_at` 내림차순(최신 먼저)이다. `GET /api/journal/{entry_id}` 는 항목 하나 + 같은 `drift_check` 를 주고, 없으면 `404 JOURNAL_ENTRY_NOT_FOUND`.

### 14-3. 저장 항목 구조

```json
{
  "entry_id": "jrn_20261215T100319_HD_2b8fc3",
  "schema_version": "journal-1.0.0",
  "created_at": "2026-12-15T10:03:19+00:00",
  "ticker": "HD", "company_name": "HOME DEPOT, INC.", "cik": 354950,
  "verdict": {"label": "WATCH", "total_score": 64.08, "quality_score": 88.2,
              "valuation_score": 7.8, "safety_margin": -0.31,
              "reason_codes": ["GATE_PASSED", "THIN_SAFETY_MARGIN"], "warnings": []},
  "price": {"price": 339.63, "price_as_of": "2026-12-14T21:00:01+00:00",
            "price_is_delayed": true, "market_cap": 3.38e11,
            "market_cap_basis": "latest_reported_diluted_shares",
            "owner_earnings_yield": 0.0447, "owner_earnings_spread": -0.004,
            "risk_free_10y": 0.0486, "ev_over_ebit": 19.1},
  "key_metrics": {"revenue_ttm": 171222000000.0, "operating_income_ttm": 21148000000.0,
                  "net_income_ttm": 14343000000.0, "ocf_ttm": 18843000000.0,
                  "capex_ttm": 3737000000.0, "owner_earnings_ttm": 15106000000.0,
                  "equity": 18134000000.0, "long_term_debt": 52483000000.0,
                  "cash": 1968000000.0, "opm_ttm": 0.1235, "roic_mean": 0.28,
                  "roe_mean": 0.9, "opm_mean": 0.1525, "fcf_conversion_mean": 1.1,
                  "gpa_mean": 0.5, "share_cagr": -0.01},
  "financial_basis": {"as_of": "2026-02-01", "balance_sheet_as_of": "2026-11-01",
                      "balance_sheet_form": "10-Q", "ttm_basis_type": "TTM_PLUS_10K",
                      "ttm_period_end": "2026-11-01", "ttm_quarters": ["..."],
                      "latest_filed": "2026-11-20", "filed_cutoff": null,
                      "schema_version": "3.1.0", "formula_version": "v3-math-1.1.0",
                      "data_version": "v3-data-1.2.0"},
  "hypotheses": [
    {"id": 1, "statement": "경쟁우위(해자)가 있고 장기적으로 일관된다",
     "measures": ["ROIC 평균·최저", "GP/A", "영업이익률 수준·추세·안정성"],
     "values": {"roic_mean": 0.28, "gpa_mean": 0.5, "...": "..."},
     "score": 22.1, "max_score": 25, "state": "met"},
    {"id": 2, "...": "...", "state": "partial"},
    {"id": 3, "...": "...", "state": "met"}
  ],
  "disproof_conditions": [
    {"id": "OPM_DECLINE", "hypothesis": 1, "order": 1,
     "label": "영업이익률이 10년 평균 아래로 내려간다", "metric": "opm_ttm",
     "value": 0.1235, "operator": "<", "threshold": 0.1525, "unit": "ratio",
     "state": "triggered", "source": "auto", "description": "...",
     "context": {"opm_mean_10y": 0.1525, "opm_trend_per_year": -0.004}},
    {"id": "DEBT_PAYBACK_OVER_5", "value": 0.71, "operator": ">", "threshold": 5.0,
     "state": "clear"}
  ],
  "note": "금리 하락 시 재확인",
  "custom_disproof": [{"id": "CUSTOM_1", "label": "주택 거래량 두 분기 연속 감소",
                       "state": "manual", "source": "custom"}],
  "evidence_summary": {"summary": {"total": 9, "verified": 9, "mismatch": 0,
                                   "not_evaluable": 0, "warnings": []},
                       "statuses": {"revenue": "verified", "...": "..."}}
}
```

`state`(자동 조건) enum: `triggered`(판정 시점에 이미 조건이 성립) · `clear`(성립 안 함) · `unknown`(값 없음) · `manual`(사용자 직접 조건). `hypothesis` 는 1·2·3 또는 `null`(게이트·밸류에이션 조건).

자동 생성 반증 조건 10종:

| id | 가설 | 조건 |
|---|---|---|
| `OPM_DECLINE` | 1 | TTM 영업이익률 < 10년 평균 |
| `ROIC_BELOW_12PCT` | 1 | ROIC 평균 < 0.12 |
| `ROE_BELOW_15PCT` | 2 | ROE 평균 < 0.15 |
| `NEGATIVE_EQUITY` | 2 | 자기자본 < 0 |
| `FCF_CONVERSION_BELOW_0_6` | 3 | FCF 전환율 평균 < 0.6 |
| `NEGATIVE_OWNER_EARNINGS` | 3 | TTM Owner Earnings ≤ 0 |
| `DEBT_PAYBACK_OVER_5` | — | 장기부채 상환연수 > 5 |
| `SHARE_DILUTION_OVER_2PCT` | 3 | 희석주식수 CAGR > 0.02 |
| `SAFETY_MARGIN_BELOW_ZERO` | — | 안전마진(base) < 0 |
| `OE_YIELD_BELOW_RISK_FREE` | — | Owner Earnings 스프레드 < 0 |

> 비율 비교에는 임계값 크기에 비례한 여유(1e-6)를 둔다 — OPM 이 10년 평균과 **정확히 같을 때** 부동소수 오차로 '하락'이 켜지지 않게 하기 위해서다.

### 14-4. `drift_check` — 판정 이후 무엇이 달라졌나

```json
"drift_check": {
  "status": "warning",
  "checked_at": "2026-12-15T10:20:00+00:00",
  "current_label": "WATCH", "current_total_score": 61.2, "current_safety_margin": -0.38,
  "current_as_of": "2026-02-01", "current_latest_filed": "2027-03-15",
  "triggered_conditions": [{"id": "OPM_DECLINE", "label": "...", "metric": "opm_ttm",
                            "threshold": 0.1525, "current_value": 0.1198,
                            "operator": "<", "new": false}],
  "newly_triggered": [], "already_triggered_at_booking": ["OPM_DECLINE"],
  "manual_conditions": [{"id": "CUSTOM_1", "label": "주택 거래량 두 분기 연속 감소"}],
  "new_filings": [{"stored_latest_filed": "2026-11-20", "current_latest_filed": "2027-03-15"},
                  {"stored_ttm_period_end": "2026-11-01", "current_ttm_period_end": "2027-01-31"}],
  "deltas": {"total_score": -2.9, "quality_score": -1.2, "safety_margin": -0.07,
             "owner_earnings_ttm_relative": -0.03, "roic_mean_relative": -0.05,
             "opm_ttm_relative": -0.03, "price_relative": 0.12},
  "deterioration": [], "evidence_warnings": [], "notes": ["판정 이후 새 공시(또는 새 기간)가 반영됐다 — 조건 재확인 필요"],
  "conditions": [{"...": "저장 조건 + current_value·current_state·changed"}]
}
```

| `status` | 판정 규칙 |
|---|---|
| `disproved` | 저장된 반증 조건 중 **판정 이후 새로 성립한 것**이 하나 이상 (`newly_triggered`) |
| `warning` | 새 공시·새 기간이 반영됐거나, `total_score` −5점 이하·안전마진 −10%p 이하·Owner Earnings −10%↓·ROIC −20%↓·OPM −10%↓ 중 하나, 또는 현재 분석의 `evidence` 불일치 |
| `intact` | 위 어느 것도 아니고 숫자가 그대로 |
| `unknown` | 현재 분석을 구할 수 없음(`reason` 에 `UPSTREAM_FAILED: ...` 등). **저장된 판정은 그대로 유효** |

* 판정 시점에 이미 성립해 있던 조건은 `already_triggered_at_booking` 으로 분리한다 — 그것 때문에 영원히 `disproved` 가 되지 않는다(대조는 "그때와 지금의 차이"를 본다).
* 사용자가 적은 조건(`source: "custom"`)은 `manual_conditions` 로 나가고 자동 판정하지 않는다.
* `threshold` 는 **저장 시점 값**을 유지하고, 현재 값만 새로 계산한다(임계치가 움직여 판정이 바뀌는 것을 막는다).
* `GET /api/journal`·`POST /api/journal`(as_of 저장) 의 대조는 **오늘(최신) 분석**을 기준으로 한다. 예로 2024-04-30 `as_of` 로 고정한 HD 판정은 이후 공시(2026-11-20)와 지표 변화로 `disproved` 가 된다(실측: `out/v3_1_journal_post_as_of.json`).

---

## 15. `as_of` 시간축 — 그 시점에 알 수 있던 데이터만으로 재현 (v3.1.0)

`GET /api/analyze/{ticker}?as_of=YYYY-MM-DD` 는 **그 날짜에 실제로 제출돼 있던 공시**(`filed <= as_of`)와 **그 날짜의 시세·금리**만으로 시계열·TTM·게이트·점수를 다시 계산한다. 미래 공시를 미리 아는 누수(look-ahead bias)를 막기 위한 것이다.

### 15-1. 규칙

| 대상 | 규칙 |
|---|---|
| 재무 사실 | SEC companyfacts 의 각 사실에 붙은 `filed`(제출일)로 자른다. `filed > as_of` 는 **삭제**, `filed` 가 없는 사실도 **삭제**(그때 공시됐음을 증명할 수 없음) |
| 정정공시 | 같은 기간에 원본과 정정(10-K/A·10-Q/A)이 모두 `filed <= as_of` 안에 있으면 **제출일이 가장 늦은 것**을 쓴다(그 시점 투자자가 실제로 본 값). 정정이 `as_of` 이후면 원본을 쓴다 |
| TTM·잔액 | 자른 사실로만 구성하므로 `ttm.period_end`·`meta.balance_sheet_as_of` 도 `as_of` 이전이다. 그 시점 최신 10-Q 가 없으면 `basis_type = "10K_ONLY"` |
| 시세 | Yahoo chart 의 `period1/period2` 로 **as_of 당일(휴장이면 직전 거래일) 종가**를 쓴다. `market.price_basis = "historical_close_on_or_before_as_of"`, `meta.as_of_mode.price_quote_date` 에 실제 종가 날짜 |
| 금리 | 미 재무부 CSV 에서 as_of 이전(당일 포함) 마지막 고시 10년물, `^TNX` 는 그날 종가(교차 확인 동일) |
| 주식분할 | `as_of` 이후 분할은 그때 알 수 없으므로 주식수 보정에서 제외 |
| 캐시 | `?as_of=` 응답은 현재 시점 분석과 **다른 캐시 키**를 쓴다(서로 덮어쓰지 않음) |

`as_of` 검증: `YYYY-MM-DD`(10자) 형식이어야 하고, **오늘 이후는 400**(미래 재현 금지), `2009-01-01` 이전도 400, 그 시점 10-K 시계열이 3개년 미만이면 422 다.

### 15-2. 응답에 붙는 표시

```json
"meta": {
  "as_of": "2024-01-28", "balance_sheet_as_of": "2024-01-28", "balance_sheet_form": "10-K",
  "filed_cutoff": "2024-04-30",
  "as_of_mode": {
    "requested": "2024-04-30",
    "filed_cutoff": "2024-04-30",
    "basis": "SEC companyfacts 의 filed(제출일) <= as_of 인 사실만 사용 — as_of 이후 제출된 공시는 시계열·TTM·게이트·점수에 들어가지 않는다",
    "price_basis": "historical_close_on_or_before_as_of",
    "price_quote_date": "2024-04-30",
    "risk_free_basis": "Yahoo Finance chart API v8 (^TNX) + US Treasury CSV",
    "risk_free_quote_date": "2024-04-30",
    "note": "시세·금리는 as_of 시점(휴장일이면 직전 거래일) 종가·고시값이다. as_of 이후 시점의 데이터는 섞지 않는다."
  },
  "sources": {"price": {"quote_date": "2024-04-30", "requested_as_of": "2024-04-30",
                        "basis": "historical_close_on_or_before_as_of"}, "...": "..."}
}
```

`evidence.filed_cutoff` 도 같은 값이고, `evidence.metrics.*.filed`·`period` 는 모두 `as_of` 이전이다.

### 15-3. 실데이터 검증 (`tests/test_v3_as_of.py`)

`HD`·`LOW` 를 `as_of=2024-04-30` 으로 재현하면(2026-12-15 실행):

| 항목 | HD | LOW |
|---|---|---|
| 연차 시계열 마지막 | `2024-01-28` (10-K, filed `2024-03-13`) | `2024-02-02` (10-K, filed `2024-03-25`) |
| TTM | `2024-01-28`, `10K_ONLY` | `2024-02-02`, `10K_ONLY` |
| 재무상태표 | `2024-01-28` 10-K | `2024-02-02` 10-K |
| 종가(2024-04-30) | `334.22` | `227.99` |
| 10년물 | `4.686%` (’24-04-30) | 같음 |
| evidence | 9/9 `verified` | 9/9 `verified` |

같은 티커를 `as_of` 없이 계산하면 두 회사 모두 `2026-02-01`·`2026-01-30` 까지의 공시가 들어온다 — 필터가 실제로 미래 공시를 막고 있다는 대조 증거다(`test_real_data_as_of_2024_04_30_excludes_later_filings`).

> `as_of` 모드에서도 **가격은 그 시점 종가**다. 시세를 구하지 못하면 오늘 가격으로 대체하지 않고 `null` 로 두며 `market.price` 가 `null_fields` 에 들어간다(시간축 혼합 금지).

---

## 16. `Source` 원문 인용 보존 — `GET /api/sources/{ticker}` (v3.2.0)

판정의 근거가 **웹 검색 요약이나 2차 기사**가 아니라 **SEC 공시 원문 그 자체**가 되도록, EDGAR `submissions` API 로 10-K/10-Q 목록을 받고 그 공시의 **원문 HTML**(primary document)에서 핵심 섹션을 잘라 인용한다. Loupist 클린룸 ADR §2 의 3번 개념(`Source` 원문 인용 보존)을 이 저장소 구조로 직접 구현한 것이다(코드·스키마 복사 없음).

### 16-1. 원천·정책

| 항목 | 내용 |
|---|---|
| 공시 목록 | `https://data.sec.gov/submissions/CIK##########.json` (SEC 공식 API, 6시간 캐시) |
| 공시 원문 | `https://www.sec.gov/Archives/edgar/data/{cik}/{accession_nodash}/{primaryDocument}` (10-K/10-Q 원문 HTML) |
| 인용 대상 | 10-K: `Item 7` MD&A · `Item 1A` Risk Factors · `Item 8` 재무제표 (최대 3섹션) / 10-Q: `Item 2` MD&A · `Item 1A` Risk Factors · `Item 1` 재무제표 (최대 3섹션) |
| 쓰지 않는 것 | 웹 검색 요약·2차 기사·LLM 생성 요약. `excerpt` 는 **원문에서 그대로 잘라낸 부분 문자열**뿐이다 |
| 접근 정책 | 요청마다 `User-Agent`(SEC 요구, `EDGAR_IDENTITY`) + **초당 8요청 이하** 스로틀(`edgar.http_get_bytes` 단일 창구) |
| 캐시 | `data/v3/cache/sources/` (submissions 6시간 · 공시 HTML/정제 텍스트·인용 영구, 재배포 제외) |
| `as_of` | `?as_of=YYYY-MM-DD` 면 `filingDate <= as_of` 인 공시만 후보. 그 이후 제출 공시는 **아예 열지 않는다** |

### 16-2. 텍스트 정제와 섹션 탐색

1. HTML 을 블록(`</p>`·`</div>`·`</td>`…) 단위로 나누고, 블록 안의 줄바꿈도 별도 줄로 쪼갠 뒤 태그·스크립트·엔티티를 제거한다. 유니코드 공백은 보통 공백으로, 연속 공백은 1개로 줄인다(단어·숫자·문장은 바꾸지 않는다).
2. 정제된 줄들을 `\n` 으로 이은 문자열이 **문서 텍스트**이고, `char_offset` 은 이 문자열 안의 위치다.
3. 항목 제목 후보 = `Item 7.`/`Item 7 -` 처럼 **줄이 항목 번호로 시작하고 제목 키워드가 맞는 줄**(`Item`/`Note` + 번호 + `.`·`:`·`-`). 목차 행(제목+페이지 번호만 있는 줄)과 본문 중 상호참조("… see Part II, Item 7.")를 걸러내기 위해, **뒤에 본문이 150자 이상 이어지는 후보 중 가장 긴 본문이 뒤따르는 것**을 그 섹션의 본문 제목으로 쓴다.
4. 발췌는 제목 문장 뒤 본문 첫 부분에서 시작해 **문장 경계**에서 자른다(없으면 단어 경계). 상한은 600자이면서 **다음 항목 제목 전까지**로 제한한다 — 다른 섹션 문장을 끌어오지 않는다.

| 길이 규칙 | 값 |
|---|---|
| 목표 발췌 길이 | 300 ~ 600자 (`SOURCE_EXCERPT_MIN_CHARS` / `SOURCE_EXCERPT_MAX_CHARS`) |
| 섹션 본문이 그보다 짧을 때 | 확보 가능한 만큼만 인용하고 `short_section: true` + `excerpt_chars` 로 밝힌다(최소 150자) |
| 150자도 안 되면 | 인용하지 않는다 → `status: "NOT_EVALUABLE"`, `reason: "section_body_too_short"` |

### 16-3. 응답 구조 (실제 `out/v3_2_sources_HD.json`)

```jsonc
{
  "schema_version": "3.2.0", "extract_version": "sources-extract-1.3.0",
  "ticker": "HD", "company_name": "HOME DEPOT, INC.", "cik": 354950,
  "as_of": null, "generated_at": "2026-12-15T10:24:12+00:00",
  "sources_endpoint": "/api/sources/HD",
  "policy": {
    "primary_source": "SEC EDGAR submissions API (data.sec.gov) + 공시 원문 HTML(primary document)",
    "not_used": "웹 검색 요약·2차 기사·생성 요약 — 인용은 원문에서 그대로 잘라낸 문자열만 쓴다",
    "excerpt_chars": {"min": 300, "target_max": 600, "accept_min": 150},
    "status_enum": ["verified", "NOT_EVALUABLE"],
    "no_fabrication": "공시·섹션을 확보하지 못하면 excerpt=null, status=NOT_EVALUABLE (요약·추정 금지)",
    "char_offset_basis": "정제된 문서 텍스트(줄바꿈으로 이은 문단 블록) 안의 위치",
    "text_normalization": "HTML 태그·스크립트 제거, HTML 엔티티 해제, …",
    "sec_policy": {"user_agent_required": true, "max_requests_per_second": 8}
  },
  "filings": {
    "latest_10k": {"accession": "0001628280-26-019436", "form": "10-K",
                   "filing_date": "2026-03-18", "report_date": "2026-02-01",
                   "primary_document": "hd-20260201.htm",
                   "sec_url": "https://www.sec.gov/Archives/edgar/data/354950/000162828026019436/hd-20260201.htm",
                   "filing_index_url": "https://www.sec.gov/Archives/edgar/data/354950/000162828026019436/0001628280-26-019436-index.htm",
                   "api_status": "ok", "error": null},
    "latest_10q": {"accession": "0001628280-26-075287", "form": "10-Q", "filing_date": "2026-11-20", "...": "..."},
    "as_of_filter": {"as_of": null, "basis": "필터 없음(가장 최근 제출 공시)", "major_filing_count": 35}
  },
  "citations": [
    {
      "citation_id": "SRC_HD_10-K_0001628280-26-019436_ITEM_7_MDA",
      "ticker": "HD", "form": "10-K", "accession": "0001628280-26-019436",
      "filing_date": "2026-03-18", "report_date": "2026-02-01",
      "section": "ITEM_7_MDA", "section_label": "Item 7. 경영진 논의 및 분석(MD&A)",
      "section_heading": "Item 7. Management’s Discussion and Analysis of Financial Condition and Results of Operations.",
      "excerpt": "The following discussion provides an analysis of the Company’s financial condition and results of operations from management's perspective and should be read in conjunction with the consolidated financial statements and related notes included in this report. The discussion in this Form 10-K generally focuses on fiscal 2025 compared to fiscal 2024.",
      "excerpt_chars": 349, "char_offset": 183075, "boundary": "sentence", "short_section": false,
      "sec_url": "https://www.sec.gov/Archives/edgar/data/354950/000162828026019436/hd-20260201.htm",
      "filing_index_url": "...-index.htm",
      "status": "verified", "reason": null,
      "detail": {"block_index": 827, "body_run_chars": 31366, "section_chars": 31271,
                 "truncated": false, "short_section": false},
      "verification": {"method": "verbatim_slice_check", "checked": true, "offset_matches": true,
                       "text_sha256": "b796cdad…", "document_sha256": "db5e5736…",
                       "document_chars": 363345, "text_normalization": "…"},
      "error": null
    }
  ],
  "summary": {"total": 6, "verified": 6, "not_evaluable": 0,
              "verified_by_form": {"10-K": 3, "10-Q": 3},
              "sections": ["ITEM_7_MDA", "ITEM_1A_RISK_FACTORS", "ITEM_8_FINANCIAL_STATEMENTS",
                           "ITEM_2_MDA", "ITEM_1A_RISK_FACTORS", "ITEM_1_FINANCIAL_STATEMENTS"],
              "forms": ["10-K", "10-Q"]},
  "documents": {"latest_10k": {"api_status": "ok"}, "latest_10q": {"api_status": "ok"}},
  "submissions": {"api_status": "ok", "source_url": "https://data.sec.gov/submissions/CIK0000354950.json",
                  "fetched_at": "…", "observed_at": "…", "error": null},
  "api_status": "ok", "null_fields": [], "errors": []
}
```

### 16-4. 인용 객체 필드

| 필드 | 의미 |
|---|---|
| `citation_id` | `SRC_{ticker}_{form}_{accession}_{section}` — 인용 고유 식별자 |
| `accession` / `form` / `filing_date` / `report_date` | 그 인용이 실린 공시의 접수번호·서식·제출일·보고 기준일 |
| `section` / `section_label` | 섹션 코드(`ITEM_7_MDA` …)와 사람이 읽는 이름 |
| `section_heading` | 원문에서 찾은 제목 줄 **그대로** |
| `excerpt` | 원문에서 그대로 잘라낸 발췌(요약·번역·의역 없음). 없으면 `null` |
| `char_offset` / `excerpt_chars` / `boundary` | 정제 텍스트 안의 시작 위치·길이·절단 기준(`sentence`/`word`/`max_chars`) |
| `short_section` | 섹션 본문 자체가 300자 미만이라 짧게 인용했는지 |
| `sec_url` / `filing_index_url` | 인용한 원문 문서 URL·공시 목록(index) URL |
| `status` | `verified` (오프셋 검사 통과) / `NOT_EVALUABLE` (인용 불가) |
| `reason` | `NOT_EVALUABLE` 사유 코드 (§16-4 아래) |
| `verification` | `text[char_offset:char_offset+excerpt_chars] == excerpt` 를 실제로 검사한 결과(`offset_matches`), 발췌·문서 SHA-256, 문서 길이, 정제 규칙 문장 |
| `detail` | 제목 블록 인덱스·뒤속 본문 길이·섹션 길이·`truncated` |

`status`/`reason` enum:

| status | reason | 의미 |
|---|---|---|
| `verified` | `null` | 섹션·발췌를 확보했고 오프셋 검사를 통과 |
| `NOT_EVALUABLE` | `document_unavailable` | 원문 HTML 을 받지 못함(404·네트워크) — **가짜 인용을 만들지 않는다** |
| `NOT_EVALUABLE` | `section_not_found` | 문서에 그 섹션 제목이 없음 |
| `NOT_EVALUABLE` | `section_body_too_short` | 섹션은 찾았으나 본문이 150자 미만 |
| `NOT_EVALUABLE` | `offset_check_failed` | 잘라낸 문자열이 오프셋과 어긋남(내부 오류) |

`api_status`: `ok`(두 서식 모두 최소 1건 `verified`) / `partial`(한 서식이라도 `verified` 0건 또는 원문 실패) / `error`(공시 목록 자체 실패). `error` 이면서 인용이 하나도 없으면 HTTP **502 `UPSTREAM_FAILED`**(§8 규격)다.

### 16-5. `GET /api/analyze/{ticker}` 의 경량 `sources_summary`

분석 응답에는 **원문 HTML 을 받지 않고** 다음만 붙는다(스캔 50종목이 공시 원문을 50번 받지 않도록).

```jsonc
"sources_summary": {
  "sources_endpoint": "/api/sources/HD", "as_of": null,
  "latest_10k": {"accession": "0001628280-26-019436", "form": "10-K", "filing_date": "2026-03-18",
                 "report_date": "2026-02-01", "primary_document": "hd-20260201.htm",
                 "sec_url": "https://www.sec.gov/Archives/edgar/data/354950/000162828026019436/hd-20260201.htm",
                 "filing_index_url": "…-index.htm", "api_status": "ok", "error": null},
  "latest_10q": {"accession": "0001628280-26-075287", "form": "10-Q", "filing_date": "2026-11-20", "...": "..."},
  "citation_count": 6, "verified_count": 6, "not_evaluable_count": 0,
  "citations_status": "ready",            // ready | not_generated | no_filing | error
  "primary_source": "SEC EDGAR submissions API + 공시 원문 HTML",
  "submissions_api_status": "ok",
  "note": "인용 건수는 /api/sources 로 원문 발췌를 만들어 둔 경우에만 채운다…"
}
```

* `citation_count` 는 `/api/sources/{ticker}` 로 발췌를 **이미 만들어 둔 경우에만** 정수다. 아직 만들지 않았으면 `null` + `citations_status: "not_generated"` — **0 으로 채우지 않는다**(0건과 미생성을 구분한다). 발췌 원문은 `sources_endpoint` 로 받는다.
* `as_of` 모드에서는 `filingDate <= as_of` 인 공시만 `latest_10k`/`latest_10q` 에 들어간다(`as_of=2024-04-30` → HD 10-K `0000354950-24-000062`, 10-Q `0000354950-23-000240`).
* `/api/screen` 행에는 `sources_summary` 를 붙이지 않는다(경량 유지).

### 16-6. 캐시·버전

| 대상 | 위치 | 무효화 |
|---|---|---|
| submissions JSON | `data/v3/cache/sources/submissions_CIK##########.json` | 6시간(`TTL_SUBMISSIONS`) 또는 `refresh=true` |
| 공시 원문 HTML | `data/v3/cache/sources/filings/{accession}.htm` | 없음(공시는 불변) |
| 정제 텍스트 | `…/{accession}.txt` + `.txt.meta.json` | `extract_version` 불일치 시 재추출 |
| 인용 결과 | `…/{accession}.citations.json` | `extract_version` 불일치 또는 `refresh=true` |

---

## 17. 조건 발화 워치 — `GET /api/watch/check` · `scripts/check_watch_triggers.py` (v3.2.0)

매 주기 전 종목을 다시 분석하지 않는다. **Journal 에 고정 저장한 판정**(또는 요청 티커 목록)에 대해서만 세 조건을 싸게 확인하고, **하나라도 발화한 종목만** `REANALYZE` 로 모은다.

### 17-1. 발화 조건 3종

| 코드 | 조건 | 데이터 | 판정 |
|---|---|---|---|
| `NEW_FILING` | 저장된 판정 시점 이후 **새 10-K/10-Q** 가 SEC submissions 에 올라옴 | submissions(6시간 캐시) | `latest.filing_date > stored.latest_filed`, 또는 같은 날 **다른 접수번호**. 저장된 제출일이 없으면 `status: "unknown"`(발화 아님) |
| `PRICE_MOVE` | 판정 시점 가격 대비 **변동률 절대값**이 임계치 초과 | Yahoo chart(TTL 10분) | `abs((현재가 − 저장가) / 저장가) >= price_threshold` (기본 `0.05` = ±5%). 가격이 없으면 `status: "unknown"` |
| `DRIFT_STATUS_CHANGE` | Journal `drift_check.status` 가 `warning` 또는 `disproved` 로 **악화** | 최신 분석(§14 대조) | `drift_check.status ∈ {warning, disproved}` → 발화. `intact` → 미발화 |

경량 원칙: `drift_check` 대조는 **새 공시나 가격 변동이 감지된 종목에만** 수행한다(그 둘이 바뀌지 않으면 재무·가격 입력이 그대로라 대조 결과도 같다). 그러면 `DRIFT_STATUS_CHANGE` 는 `status: "skipped"` + 사유로 남는다. `force_drift=true` 면 전 종목에 수행한다. Journal 에 없는 요청 티커는 현재 분석을 기준선으로만 쓰고(`baseline_source: "live_analysis"`) `drift_check` 는 `not_applicable` 이다 — 고정 판정이 없기 때문이다.

### 17-2. 엔드포인트

| 쿼리 | 기본 | 의미 |
|---|---|---|
| `tickers` | 없음(Journal 전체) | 쉼표 구분 티커. Journal 에 없으면 현재 분석 기준선 |
| `price_threshold` | `0.05` | 0 초과 1 이하의 **소수 비율**(`0.05` = ±5%). 범위 밖은 `400 INVALID_PARAMETER` |
| `force_drift` | `false` | 새 공시·가격 변동이 없어도 전 종목 `drift_check` 대조 |

### 17-3. 응답 구조 (실제 `out/v3_2_watch_journal.json`)

```jsonc
{
  "schema_version": "3.2.0", "generated_at": "2026-12-15T10:24:20+00:00",
  "price_threshold": 0.05, "drift_check_mode": "on_trigger",       // on_trigger | forced
  "trigger_codes": ["NEW_FILING", "PRICE_MOVE", "DRIFT_STATUS_CHANGE"],
  "trigger_code_labels": {"NEW_FILING": "저장된 판정 이후 새 10-K/10-Q …", "...": "..."},
  "recommended_action_enum": ["REANALYZE", "NONE"],
  "targets": {"requested_tickers": null, "count": 1, "journal_entries": 1,
              "live_analysis_baselines": 0, "note": "…"},
  "summary": {"checked": 1, "triggered": 1, "not_triggered": 0,
              "by_code": {"NEW_FILING": 1, "PRICE_MOVE": 0, "DRIFT_STATUS_CHANGE": 1},
              "errors": 0},
  "triggered_tickers": ["HD"],
  "reanalyze": {"HD": ["NEW_FILING", "DRIFT_STATUS_CHANGE"]},
  "items": [
    {
      "ticker": "HD", "entry_id": "jrn_20261215T100649_HD_4cdbd0", "baseline_source": "journal",
      "baseline": {"price": 334.22, "price_as_of": "2024-04-30T13:30:00+00:00",
                   "latest_filed": "2024-03-13", "accession": null,
                   "booked_at": "2026-12-15T10:06:49+00:00",
                   "verdict_label": "WATCH", "total_score": 74.18, "as_of": "2024-01-28"},
      "current": {"price": 339.63, "price_as_of": "2026-12-14T21:00:03+00:00", "price_is_delayed": true,
                  "latest_filing": {"form": "10-Q", "accession": "0001628280-26-075287",
                                    "filing_date": "2026-11-20", "report_date": "2026-11-01"},
                  "drift_status": "disproved", "verdict_label": "WATCH"},
      "triggered": true,
      "trigger_codes": ["NEW_FILING", "DRIFT_STATUS_CHANGE"],
      "reasons": ["NEW_FILING: 새 공시 10-Q 2026-11-20 접수 (저장 시점 최신 2024-03-13) — 재분석 필요",
                  "DRIFT_STATUS_CHANGE: drift_check=disproved — 판정 이후 반증 조건이 새로 성립"],
      "recommended_action": "REANALYZE",                            // REANALYZE | NONE
      "checks": {
        "NEW_FILING": {"code": "NEW_FILING", "triggered": true, "status": "ok",
                       "reason": "새 공시 10-Q 2026-11-20 접수 (저장 시점 최신 2024-03-13) — 재분석 필요",
                       "detail": {"stored": {"filing_date": "2024-03-13", "accession": null},
                                  "latest": {"form": "10-Q", "filing_date": "2026-11-20",
                                             "accession": "0001628280-26-075287",
                                             "report_date": "2026-11-01"}}},
        "PRICE_MOVE": {"triggered": false, "status": "ok",
                       "reason": "가격 334.22 → 339.63 (+1.62%, 상승) < 임계치 ±5.00%",
                       "detail": {"stored_price": 334.22, "current_price": 339.63,
                                  "change": 0.016187, "threshold": 0.05, "direction": "상승"}},
        "DRIFT_STATUS_CHANGE": {"triggered": true, "status": "ok",
                                "reason": "drift_check=disproved — 판정 이후 반증 조건이 새로 성립",
                                "detail": {"drift_status": "disproved", "newly_triggered": ["…"],
                                           "deterioration": [], "new_filings": [], "deltas": {}}}
      },
      "errors": []
    }
  ]
}
```

`checks[].status` enum: `ok` · `unknown`(데이터 없음 → **발화 아님**) · `skipped`(경량 원칙으로 생략) · `not_applicable`(고정 판정 없음). 모르는 것은 '조용함'이 아니라 `unknown` 으로 남는다. `errors[]` 는 조회 실패 메시지다(발화와 무관).

### 17-4. CLI `scripts/check_watch_triggers.py`

```bash
export PYTHONPATH=src
python scripts/check_watch_triggers.py                       # Journal 저장 종목
python scripts/check_watch_triggers.py --tickers HD,LOW --price-threshold 0.03 --force-drift
python scripts/check_watch_triggers.py --json out/v3_2_watch.json
```

| 옵션 | 의미 |
|---|---|
| `--tickers HD,LOW` | 요청 티커(없으면 Journal 전체). Journal 에 없는 티커는 현재 분석 기준선 |
| `--price-threshold 0.05` | 가격 변동 임계치(소수 비율) |
| `--force-drift` | 전 종목 `drift_check` 대조 |
| `--json PATH` | 결과 JSON 저장 |
| `--always-zero` | 결과와 무관하게 종료 코드 0 |

종료 코드(스케줄러 연결용): **0 = 발화 있음(재분석 필요)** · **3 = 발화 없음** · **2 = 실행 오류**. 화면 표는 `TICKER · ACTION · TRIGGERS · REASON` 이고, 생략·미확인 검사는 아래 줄에 `status` 와 사유를 함께 찍는다.

### 17-5. 실측 스모크 (`scripts/run_v3_2_smoke.py` → `out/v3_2_smoke.json`)

2026-12-15 실행. Journal 의 `as_of=2024-04-30` 고정 HD 항목(저장 최신 공시 `2024-03-13`)을 기준선으로 돌리면:

| 항목 | 결과 |
|---|---|
| `NEW_FILING` | **발화** — 10-Q `0001628280-26-075287` 가 `2026-11-20` 접수(저장 시점 최신 `2024-03-13`) |
| `PRICE_MOVE` | 미발화 — `334.22 → 339.63` (+1.62%, 임계치 ±5.00% 미만) |
| `DRIFT_STATUS_CHANGE` | **발화** — `drift_check = disproved`(판정 이후 반증 조건 신규 성립) |
| `recommended_action` | `REANALYZE` |

`GET /api/watch/check?tickers=HD,LOW&force_drift=true` 는 2종목 확인·1종목 발화(HD), `LOW` 는 `NONE` 이었다.

---

## 18. CORS·배포 환경 (v3.3.1)

허용 범위는 `SCREENER_CORS_ORIGINS` 하나로 정한다(쉼표 구분, 앞뒤 공백 무시, 빈 항목 무시).

| `SCREENER_CORS_ORIGINS` | `Access-Control-Allow-Origin` | `allow_credentials` | 비고 |
|---|---|---|---|
| 미설정 / 공백 (v3.3.1 기본) | `http://127.0.0.1:<PORT>`, `http://localhost:<PORT>` 중 요청 origin | `false` | 로컬 개발 주소만. 외부 origin 은 프리플라이트 **400** |
| `*` (명시했을 때만) | `*` | `false` | 와일드카드와 자격증명은 함께 쓸 수 없다(브라우저 표준). 공개 배포 비권장 |
| `https://muse.example` | `https://muse.example` (+ `Vary: Origin`) | `false` | 목록 밖 origin 은 응답에 헤더를 붙이지 않고, 프리플라이트는 **400** |
| `https://a.example,https://b.example` | 요청 origin 이 목록에 있으면 그 값 | `false` | 복수 허용 |

고정값: `allow_methods = GET, POST, OPTIONS`, `allow_headers = Accept, Accept-Language, Authorization, Content-Type, Origin, User-Agent, X-Requested-With`(Starlette 기본 `Content-Language` 추가), `expose_headers` 없음. 이 API 는 쿠키·세션 인증을 쓰지 않으므로 `allow_credentials` 는 항상 `false` 다.

`POST /api/journal` 은 Journal 파일을 쓰는 엔드포인트다. v3.3.1 부터 **`SCREENER_WRITE_TOKEN` 토큰이 없으면 읽기 전용**(403 `WRITE_READ_ONLY`)이고, 토큰을 설정하면 일치할 때만 저장된다(401/201, §14-1). 바인딩 기본값도 `127.0.0.1` 이다 — 외부 노출은 `HOST` 명시 + `SCREENER_CORS_ORIGINS` 목록으로만. 적용된 CORS·바인딩·쓰기 모드는 `GET /api`·`GET /api/health` 의 `security` 에서 확인한다. 절차는 [docs/deploy_v3.md](deploy_v3.md) §4-2·§4-3.

### 18-1. 실측 (2026-12-15, `scripts/run_v3_3_live_check.sh` → `out/v3_3_live_check.json`)

> 아래 표는 **v3.3.0 기본값(`*`) 시점의 기록**이다. v3.3.1 의 기본값(로컬 주소)·쓰기 토큰 실측은
> `scripts/run_v3_3_1_sec_check.sh` → `out/v3_3_1_sec_check.json` 및 [docs/deploy_v3.md](deploy_v3.md) §8-2.

| 확인 | 요청 | 결과 |
|---|---|---|
| 기본 `*` 프리플라이트 | `OPTIONS /api/analyze/HD` + `Origin: https://muse.example` | `200`, `access-control-allow-origin: *`, `allow-methods: GET, POST, OPTIONS`, `allow-credentials` 헤더 없음 |
| 목록 허용 | `SCREENER_CORS_ORIGINS="https://muse.example,https://app.example"` 에서 `GET /api/universe` + `Origin: https://app.example` | `200`, `access-control-allow-origin: https://app.example` |
| 목록 차단(단순 요청) | 같은 서버 `GET /api/universe` + `Origin: https://evil.example` | `200` 이지만 `access-control-*` 헤더 없음 → 브라우저가 본문을 읽지 못한다 |
| 목록 차단(프리플라이트) | 같은 서버 `OPTIONS /api/analyze/HD` + `Origin: https://evil.example` | `400 Bad Request` |

## 19. `freshness` — 세 시각(가격 거래 시각 · 공시 기간/제출일 · 계산 시각) 구분 (v3.7.0 · 4단계)

가격 거래 시각과 조회 시각, 공시 대상 기간과 제출일, 실제 계산 시각은 **서로 대체하지 않는다**. 새로 조회했다고 원본 날짜(`price_as_of`·`filed`)나 계산 시각(`generated_at`)을 갱신하지 않으며, 표시도 판정도 하지 않는다. 판정·점수·DCF 계산은 이 블록 때문에 바뀌지 않는다.

`GET /api/analyze/{ticker}` 응답 최상위에 `freshness` 가 붙고, `GET /api/screen` 은 응답 최상위(`freshness.compute`)와 **행마다**(`items[].freshness`, 축약형) 붙는다. 설계 근거는 [stage4_freshness_design.md](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/daff7554fe860057e46b1674fa8e29e82108f066/docs/reviews/stage4_freshness_design.md) §1~§3, 구현·증거는 [stage4_freshness_implementation.md](reviews/stage4_freshness_implementation.md).

### 19-1. `freshness` 구조

| 키 | 내용 |
|---|---|
| `schema` | `stage4.1` |
| `as_of_mode` | 재현 요청이면 `YYYY-MM-DD`, 아니면 `null` |
| `now` | 이 응답을 만들 때의 서버 시각(UTC ISO) |
| `price` | 가격 항목(아래 19-2) |
| `filings` | `companyfacts`(7일 TTL) · `submissions`(6시간 TTL) · `items[]`(화면용 기간·제출일 문자열) |
| `compute` | 계산 시각과 캐시 응답 구분(아래 19-3) |
| `treasury` | 10년물 고시일(보조, 6시간 TTL) |
| `is_delayed` | `price_is_delayed` · `risk_free_is_delayed` · `combined_is_delayed` · `meta_is_delayed` · `contract_match` |
| `calendar_source` | `weekday_rule_no_holiday_calendar` — **휴장일 달력 원천 미확인**(설계 §3). 휴장일에는 거래일 비교가 오탐일 수 있다 |
| `principles` | 이 블록의 규칙 4줄(대체 금지·갱신 금지·임의 문턱 금지·항목별 배지) |

### 19-2. `freshness.price`

| 필드 | 내용 |
|---|---|
| `price_as_of` | **거래 시각**(Yahoo `regularMarketTime`/마지막 종가 timestamp) — 원본 값 그대로 |
| `trade_date` · `trade_time_et` | 거래일(ET) · 거래 시각(ET) |
| `trade_display` | `가격 2026-12-16 16:00 ET (지연/종가)` 또는 일별 종가 입력이면 `가격 2026-12-16 종가 ET (지연)`. **시각이 없으면 `가격 시각 미확인`**(조회 시각으로 대체하지 않는다) |
| `observed_at` · `observed_display` | **조회 시각**과 보조 표기 `조회 12-18 00:25 KST · 신규/캐시/캐시(오래됨)` |
| `cache` | `api_status` · `fetched_at` · `age_seconds` · `ttl_seconds`(=`TTL_PRICE` 600) · `expired` · `label` |
| `expected_trade_date` | 가장 최근 **완료** 거래일(평일 16:00 ET). `stale` 은 `trade_date < expected_trade_date` 일 때만 참이고, 기존 휴장 문구(`휴장`/`직전 거래일`)가 있으면 거짓이다 |
| `stale` · `stale_reason` | 오래됨 여부·사유 |
| `unverified` · `unverified_reason` | 시각 누락 여부·사유 |
| `badges[]` | `{kind: stale|unverified|error, text}` — **오래됨과 미확인은 다른 배지** |

### 19-3. `freshness.compute`

| 필드 | 내용 |
|---|---|
| `generated_at` | 계산 시각(원본). 캐시 응답이면 **원래 값 유지** |
| `display` | `계산 12-18 00:25 KST` — 없으면 `계산 시각 미확인` |
| `cache_label` | `신규` / `캐시` / `캐시(재계산 실패)` |
| `ttl_seconds` | `TTL_ANALYZE`(21600) 또는 `TTL_SCREEN`(1800) |
| `expired` · `recompute_failed` · `stale` | TTL 경과 여부 · 재계산 실패 여부 · `계산 결과 오래됨` |

`cached: true` 응답은 `cache{kind,hit,age_seconds,ttl_seconds,expired,recompute_failed}` 도 함께 온다. 분석 캐시 TTL(6시간)·스캔 캐시 TTL(30분)이 지난 뒤 **재계산이 실패**하면 예전 결과를 200 으로 돌려주되 `freshness.compute.stale = true`(배지 `계산 결과 오래됨`)로 표시한다(새 결과처럼 보이지 않게).

### 19-4. `freshness.filings`

| 필드 | 내용 |
|---|---|
| `companyfacts` / `submissions` | `api_status` · `fetched_at`(원본 수신 시각) · `observed_at`(이번 조회 시각) · `fetched_display` · `observed_display` · `cache.expired` · `stale` · `badges[]` |
| `items[]` | `form` · `accn` · `period_end` · `filed` · `period_display`(`기간 2026-09-30`) · `filed_display`(`제출 2026-11-20 (시각 미제공)`) · `source_display` |

- 오래됨(`공시 캐시 오래됨`)은 **TTL(7일/6시간) 경과 후 재조회 실패(`stale_cache`)** 에만 붙는다. 제출일이 오래된 것만으로는 stale 이 아니다.
- `filed` 가 날짜만 있으면 `제출 YYYY-MM-DD (시각 미제공)` 로 표기하고 **`00:00` 같은 시각을 지어내지 않는다**(SEC companyfacts 의 `filed` 는 날짜만 준다).
- 대상 기간(`period_end`)과 제출일(`filed`)은 한 날짜로 합치지 않는다. 잔액 스냅샷의 기존 `snapshot_status = stale` 규칙은 그대로 둔다.

### 19-5. 화면 표기 (PC 1280×800 · 모바일 390×844)

- 헤더의 `서버시각`·`관측` 중복 표기를 없애고, `계산 MM-DD HH:MM KST` + 캐시 라벨을 판정 옆에 둔다.
- 탭① 순위표: 행에 `가격 … ET (지연/종가)` · `조회 … KST · 신규/캐시`, `손익 기간` · `공시 기간` · `제출 … (시각 미제공)` · `계산 …` 을 나눠 싣고, 배지는 **그 항목 칸에만** 붙인다. 표 위에 세 시각 요약 카드 4개(계산·가격·공시·금리)를 둔다.
- 탭②: 요약 헤더 아래 `세 시각 — 가격 / 공시 / 계산` 카드(모바일에서는 1열로 쌓임), 수치별 출처는 `기간 … · 제출 … (시각 미제공) · form · accn` 로 분리 표기.
- 표(.table-wrap)는 기존 설계대로 가로 스크롤이며, 모바일에서는 표 안의 긴 출처 문장을 숨겨 시각·배지가 한 칸에서 읽히게 한다(수치별 출처는 탭②에 그대로).
