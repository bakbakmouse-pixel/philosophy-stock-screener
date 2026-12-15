# v3 실시간 버핏 스크리너 — API 계약 (뮤즈 연동용)

| 항목 | 값 |
|---|---|
| 스키마 버전 | `3.0.0` (`schema_version`) |
| 수식 버전 | `v3-math-1.1.0` (`formula_version`) |
| 규칙 버전 | `v3-rules-1.0.0` (`rule_version`) |
| 기준 저장소 | `bakbakmouse-pixel/philosophy-stock-screener` 브랜치 `v3-realtime-engine` |
| 합의 근거 | 셋톡 #107 (뮤즈 요구 8항목) · #119 검산 지적 3건 반영 |

이 문서는 화면·분석 로직을 붙이는 쪽이 **숫자의 단위, 결측 표기, 사유 코드, 에러 규격, 어느 시점의 재무제표인지**를 다시 해석하지 않아도 되게 고정한 계약이다. 계약을 바꾸면 위 세 버전 중 하나를 올린다.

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
| GET | `/api/health` | 서버 상태, 캐시된 유니버스 수, 마지막 배치 스캔 시각 |
| GET | `/api/analyze/{ticker}` | 임의 티커 실시간 조회·계산 (프리셋 밖 티커도 가능) |
| GET | `/api/screen?limit=20&sort=score` | 프리셋 유니버스(50종목) 스캔 후 Top N |
| GET | `/api/universe` | 프리셋 티커 목록 |
| GET | `/docs` | OpenAPI(Swagger) 문서 |

실행: `export PYTHONPATH=src && uvicorn api_v3.app:app --host 0.0.0.0 --port 8000`
CORS 는 GET 전체 허용(`allow_origins=["*"]`)이다.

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
| `EQUITY_SHRED_BY_BUYBACKS` | 자기자본 50%↑ 감소 + 누적 자사주매입 > 누적 순이익×0.5 (자본잠식 아님, 참고 플래그) |
| `LOW_ROIC` | 다년 ROIC 최저 < 0.05 |
| `VOLATILE_MARGINS` | 영업이익률 표준편차 ≥ 0.02 |
| `DECLINING_MARGIN` | 영업이익률 회귀 기울기 < 0 |
| `SLOW_DILUTION` | 희석주식수 CAGR 0.5%~2% |
| `LOW_FCF_CONVERSION` | FCF/순이익 평균 < 0.6 |

### 6-3. 판정 설명 (`severity: info`)

| 드 | 의미 |
|---|---|
| `GATE_PASSED` | 하드 필터 통과(탈락 조건 없음) |
| `UNDERVALUED_QUALITY` | `total_score ≥ 75` 이고 안전마진 ≥ 0.20 → **PASS** |
| `THIN_SAFETY_MARGIN` | 질 점수는 좋지만 안전마진 < 0.20 → WATCH |
| `QUALITY_ONLY_MARGIN_UNKNOWN` | 질 점수만 확인, 안전마진 미확인 → WATCH |
| `SCORE_BELOW_PASS` | `55 ≤ total_score < 75` → WATCH |
| `QUALITY_BELOW_THRESHOLD` | `total_score < 55` 또는 하드 필터 탈락 → FAIL |

`verdict.label` 은 `PASS` / `WATCH` / `FAIL` 세 값뿐이다. 판정 우선순위:
1. `gate.status == "FAIL"` → **FAIL**
2. `total_score ≥ 75` **그리고** (`안전마진 ≥ 0.20` 또는 안전마진 계산 불가) → PASS(불가면 WATCH)
3. `total_score ≥ 55` → **WATCH**
4. 그 외 → **FAIL**

---

## 7. 점수 breakdown (뮤즈 #107-7)

`moat.components.{항목}` 은 항상 `raw_value` · `score` · `max_score` · `weight` · `formula` · `thresholds` 를 갖는다. `weight = max_score / 100`.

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

`moat.total_score` = 0~100. `scores.total_score` = 질 점수 ×0.70 + 밸류에이션 점수 ×0.30 (밸류에이션을 못 구하면 질 점수만으로 계산하고 그 사실이 `reason_codes` 에 남는다).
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
| 404 | `TICKER_NOT_FOUND` | SEC `company_tickers.json` 에 없는 티커 | `{"ticker": "ZZZZ"}` |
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

1. **DCF 내재가치와 안전마진은 백테스트 전까지 '미검증 가설'이다.** 할인율·성장률 가정(ERP 0.045, 영구성장 0.025, 성장 haircut 0.6, 할인율 하한 0.08)에 민감하므로, 이 값을 매수 근거로 단정하지 않는다. 응답에서는 `valuation.dcf.assumptions` 로 가정을 전부 노출하고, 화면에서도 "내재가치 추정(미검증)" 으로 표기한다.
2. **전 종목 스크리닝 결과는 '발굴 후보'가 아니라 '가설 통과 목록'이다.** `/api/screen` 응답의 `disclaimer` 필드에 같은 문장을 담아 두었으니 화면 상단에 그대로 노출한다.
3. 이 규칙은 카피에만 그치지 않는다 — 각 종목의 `verdict.reason_codes` 와 `gate.checks[].formula` 가 어떤 조건으로 통과했는지 그대로 보여주므로, 사용자가 가설을 직접 반증할 수 있어야 한다.
4. **DCF 입력(Owner Earnings = OCF − CapEx)과 순이익 차이**: 감가상각·주식보상 등 비현금 비용 가산과 운전자본·CapEx 현금유출 차감 구조로 인해, DCF 입력인 `owner_earnings_ttm` 은 회계상 순이익(`net_income_ttm`)보다 크거나 작을 수 있다(과대평가 오해 방지를 위해 `DCF_DISCLAIMER` 에도 병기).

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
