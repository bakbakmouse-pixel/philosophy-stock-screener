# 4단계 최신화 구현·재현·화면 증거 (피클 단독)

| 항목 | 값 |
|---|---|
| 단계 | 4단계 최신화 — 4-2 구현 + 4-3 재현·화면 증거 |
| 담당 | 피클 단독 구현 (설계 4-1 은 뮤즈, 최종 독립 검수는 Dot, 승인은 준서) |
| 기준 SHA | `d83f3b566c7d65fda1ae6f03a0452bbf59a8c92c` (승인된 2단계 엔진) |
| 설계 SHA | `daff7554fe860057e46b1674fa8e29e82108f066` (`docs/reviews/stage4_freshness_design.md`) |
| 작업 브랜치 | `stage4/freshness-timestamps` (기준 SHA 에서 생성) |
| 최종 SHA | 4-4 수정(코드·문서·증거) `a85a53631aaa80f33c4513d7163682aa014ca23d` · 회귀 테스트 보강 `0b685ae8f06bb5a19c7584c3f79f916cdebbe989` · 이 문서는 그 뒤 SHA 표기만 갱신(브랜치 최신) · 브랜치 [stage4/freshness-timestamps](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/tree/stage4/freshness-timestamps) |
| 직전 단계 | 4-1~4-3 (`b74c943`, 문서 링크 `a6e86c4`) — Dot 지적 4건은 §8 에서 수정 |
| 스키마 | `3.6.0 → 3.7.0` (`freshness` 블록 추가, 수식·규칙·데이터 버전 불변) |
| 금지 준수 | `main` 병합·배포·5단계 착수·`review/*` 브랜치 수정·`--amend`·`--force` 없음. 점수·PASS/HOLD/FAIL/WATCH·DCF 계산·화면 메뉴 구조 변경 없음 |

## 0. 한 줄 요약

가격 거래 시각(`price_as_of`)·공시 기간/제출일(`period_end`/`filed`)·계산 시각(`generated_at`)을 서로 대체하지 않고 표시하고, 오래됨(stale)은 **기존 TTL 상수와 거래일 비교만으로 항목별**로, 시각 누락은 **미확인**으로 구분해 PC(1280×800)·모바일(390×844) 화면에 렌더했다. 고정 입력 25종목 + 가상 고정 입력 5종으로 **수정 전후 점수·판정·DCF 645개 값이 100% 동일**함을 재실행으로 확인했다.

## 1. 구현 (4-2)

### 1-1. 세 시각 (백엔드 응답 `freshness`)

| 시각 | 원천(기준 SHA 코드) | 표시 | stale 기준 |
|---|---|---|---|
| 가격 거래 시각 `price_as_of` | `market.py` `regularMarketTime`/마지막 종가 timestamp | `가격 2026-12-16 16:00 ET (지연/종가)`, 일별 종가 입력이면 `가격 2026-12-16 종가 ET (지연)` | `trade_date < 가장 최근 완료 거래일(평일 16:00 ET)` 일 때만. 기존 휴장 문구(`휴장`/`직전 거래일`)가 있으면 stale 아님 |
| 가격 조회 시각 `observed_at` | 조회 시점 | `조회 12-18 00:25 KST · 신규/캐시/캐시(오래됨)` | `TTL_PRICE`(10분) 넘긴 **캐시** 응답만 `캐시(오래됨)` |
| 공시 대상 기간 `period_end` | SEC XBRL 각 수치의 `period_end` | `기간 2026-09-30` (제출일과 합치지 않음) | 기간 자체는 stale 판정 대상 아님(기존 `snapshot_status=stale` 규칙 유지) |
| 공시 제출일 `filed` | SEC `filed` | `제출 2026-11-20 (시각 미제공) · 10-Q · accn …` | `TTL_COMPANY_FACTS`(7일)·`TTL_SUBMISSIONS`(6시간) 경과 후 **재조회 실패(`stale_cache`)** 시에만 `공시 캐시 오래됨` |
| 계산 시각 `generated_at` | 분석 생성 시점 | `계산 12-18 00:25 KST` + `신규/캐시` | 캐시 응답은 원래 시각 유지. `TTL_ANALYZE`(6시간)·`TTL_SCREEN`(30분) 경과 + **재계산 실패** 시 `계산 결과 오래됨` |
| 금리 고시일(보조) | 재무부 CSV 고시일/`^TNX` | `10년물 2026-12-16 고시` | `TTL_TREASURY`(6시간) 경과 캐시만. 주말 고시일은 정상 |

### 1-2. 지킨 규칙

- **새로 조회해도 원본 날짜를 갱신하지 않는다.** 캐시 적중 응답은 `generated_at`·`price_as_of`·`filed` 를 그대로 두고 `cached: true` + `cache{...}` + `freshness.compute.cache_label` 만 다르게 표시한다.
- **임의의 일수 문턱 없음.** 오래됨 판단은 위 표의 기존 상수와 거래일 비교뿐이다(`freshness.py` 는 `config.TTL_*` 를 인자로 받아 쓰고 새 상수를 만들지 않는다).
- **항목별 배지.** 가격만 오래되면 가격 칸에만 `가격 오래됨`, 공시 캐시만 오래되면 공시에만 `공시 캐시 오래됨`. 화면 전체를 stale 로 칠하지 않는다.
- **미확인 ≠ 오래됨.** `price_as_of` 가 없으면 `가격 시각 미확인`(회색 점선 배지)이고 조회 시각을 그 자리에 넣지 않는다. `generated_at` 이 없으면 `계산 시각 미확인`.
- **`00:00` 을 지어내지 않는다.** SEC `filed` 는 날짜만 주므로 `제출 YYYY-MM-DD (시각 미제공)`.
- **`is_delayed` 계약 점검.** `meta.is_delayed`(기존 계약 필드, 금리만 반영)는 그대로 두고, 시세·금리를 모두 반영한 `freshness.is_delayed.combined_is_delayed` 와 `contract_match` 를 따로 노출한다(불일치 표시만, 판정 불변).
- **7일 캐시가 '방금 조회'처럼 보이지 않게.** `companyfacts.fetched_at`(원본 수신)과 `observed_at`(이번 조회)을 분리해 `원본 수신 12-15 18:34 KST` / `조회 12-18 00:25 KST · 캐시` 로 함께 보여 준다.

### 1-3. 변경 파일

| 구분 | 파일 | 내용 |
|---|---|---|
| 신규 | `src/screener_v3/freshness.py` | 세 시각 표시·stale·미확인 계산(순수 함수, 표시 전용) |
| 수정 | `src/screener_v3/math_engine.py` | `analyze()` 응답에 `freshness` 추가, `meta.sources.financials.fetched_at`·`ttl_seconds` 노출, `_filing_entries()` |
| 수정 | `src/screener_v3/service.py` | 캐시 응답 표시(`cached`·`cache`·`freshness.compute`), `재계산 실패 → 계산 결과 오래됨`, 스캔 행 `freshness`, submissions 신선도 병합 |
| 수정 | `src/screener_v3/cache.py` | `DiskCache.get_any()` — TTL 무시 조회(재계산 실패 시 예전 결과를 오래됨으로 표시할 때만) |
| 수정 | `src/screener_v3/sources.py` | `_filing_block` 에 `filed_display`·`period_display`, `summary_for` 에 submissions 캐시 시각 |
| 수정 | `src/screener_v3/config.py` | `SCHEMA_VERSION 3.7.0` + 버전 주석 |
| 수정 | `src/api_v3/static/index.html` | 세 시각 카드·항목별 배지·헤더 중복 제거·PC/모바일 CSS |
| 수정 | `scripts/run_v3_3_ui_render_check.js` | 기간 표기 변경(`period: N/A` → `기간 미확인`/`기간 YYYY-MM-DD`)에 맞춘 검사 |
| 수정 | `.gitignore` | `out/stage4_demo_cache/` |
| 신규 | `tests/test_stage4_freshness.py` | 6+1 시나리오 고정 입력 재현(10 tests) |
| 신규 | `tests/test_stage4_dot_fixes.py` | Dot 지적 4건 회귀(15 tests) — §8 |
| 신규 | `scripts/stage4_calendar_audit.py` | 공식 NYSE 일정 ↔ exchange_calendars 대조표 생성(§8-2) |
| 신규 | `docs/reviews/stage4_calendar_audit.md` | 대조 결과 표(2024~2026 휴장 31일·조기폐장 8일) |
| 신규 | `scripts/stage4_frozen.py` | 3단계 고정 입력 번들 오프라인 재생(네트워크 0) |
| 신규 | `scripts/stage4_replay_compare.py` | 수정 전↔후 점수·판정·DCF 비교 |
| 신규 | `scripts/stage4_demo_server.py` | 화면 증거용 서버(fixture 상태 / frozen 25종목) |
| 신규 | `scripts/stage4_capture_screens.py` | Playwright 캡처 + 넘침·잘림·민감정보·기대문구 자동 점검 |
| 산출 | `docs/reviews/stage4_before_after.md`, `docs/reviews/stage4_screenshots/*`, `out/stage4_after_scores.json` | 증거 |

## 2. 기록표

| 번호 | 담당 | 완료 기준 | 실제 결과 | 증거 | 상태 |
|---|---|---|---|---|---|
| 4-1 | 뮤즈 | 세 시각 원천·표시·stale 기준 표, 상황별 기대 동작 고정, 코드 수정 없음 | `stage4_freshness_design.md` §1~§3 (기준 SHA 코드 줄 인용) | 설계 SHA `daff755` | 통과(설계) |
| 4-2 | 피클 | 표 고정 후 단독 구현, PC·모바일 세 시각 구분, 항목별 stale, 누락 미확인 | `freshness.py` + analyze/screen 응답 + `index.html` 카드·행 표기 구현. 판정·점수 코드 무변경 | §1, `tests/test_stage4_freshness.py` 11 passed, 화면 18장 | 통과 |
| 4-2-1 | 피클 | 가격: `price_as_of` 거래 시각 + `observed_at` 조회 시각 + `api_status`/`is_delayed`/`delay_note` 분리, `TTL_PRICE` 초과 캐시 표시 | `freshness.price` — `trade_display`·`observed_display`·`cache.label`·`expected_trade_date`. 일별 봉(09:30 ET timestamp)은 `종가`로 표기해 시각을 꾸며내지 않음 | `test_scenario_01`, `03`, `05`, `06` / `pc_1280_analyze_oldpx.png` | 통과 |
| 4-2-2 | 피클 | 공시: `기간`·`제출 … (시각 미제공)`·`10-Q`·`accn` 분리, companyfacts(7일)/submissions(6시간) 시각 노출, `stale_cache` 시 그 항목만 `공시 캐시 오래됨` | `freshness.filings` + `sources._filing_block`, `summary_for`. 실데이터 KO 10-Q 에서 `기간 2026-10-02 · 제출 2026-10-28 (시각 미제공) · 10-Q · accn 0001628280-26-067844` 렌더 | `test_scenario_04`, `05` / `pc_1280_evidence_filing.png` | 통과 |
| 4-2-3 | 피클 | 계산: `계산 MM-DD HH:MM KST`, 캐시 응답은 원래 `generated_at` 유지 + `캐시`, TTL 경과+재계산 실패 시 `계산 결과 오래됨`, 헤더 `서버시각`·`관측` 중복 정리 | `compute_freshness` + `_with_compute_state` + `DiskCache.get_any`. 헤더는 `서버시각` 한 번만 표기 | `test_scenario_03`, `05b` / `pc_1280_analyze_stalec.png` | 통과 |
| 4-2-4 | 피클 | 금리 보조 표기 + 항목별 배지 + 미확인 구분, 새 일수 문턱 0개 | `treasury.quote_display`, `badges[].kind=stale|unverified|error`, `config.TTL_*` 만 사용 | `test_scenario_05`, `06`, `05b` | 통과 |
| 4-2-5 | 피클 | PC(1280×800)·모바일(390×844) 모두 세 시각·배지가 겹치거나 잘리지 않음 | 자동 점검: 가로 넘침 0, 잘린 요소 0 (17장 전부). 모바일은 세 시각 카드 1열 스택, 표는 기존 가로 스크롤 + 표 안 긴 출처 문장 숨김 | `docs/reviews/stage4_screenshots/capture_report_*.json` | 통과 |
| 4-3-1 | 피클 | 고정 입력 6 시나리오(정상·주말·캐시·날짜만·하나만 오래됨·시각 누락) 재현 테스트 실제 실행 | `tests/test_stage4_freshness.py` **11 passed** (6 시나리오 + 캐시 시각 분리 + is_delayed 계약 + 점수 불변 + 스캔 재계산 실패) | §3 실행 출력 | 통과 |
| 4-3-2 | 피클 | 수정 전(`d83f3b5`) vs 수정 후 점수·판정·DCF 100% 동일 | 3단계 고정 입력 **25종목** + 가상 고정 입력 5종, 비교 **645개 값**, 차이 **0건** | `docs/reviews/stage4_before_after.md`, `out/stage4_after_scores.json` | 통과 |
| 4-3-3 | 피클 | PC·모바일 스크린샷을 저장소에 커밋하고 raw/blob 링크 HTTP 200 | 18장 커밋(`docs/reviews/stage4_screenshots/`), 링크 확인 결과 §5 | §5 표·`capture_report_*.json` | 통과 |
| 4-3-4 | 피클 | 스크린샷에 개인 이메일 등 민감정보 없음 | 캡처 스크립트가 렌더된 화면 텍스트에서 이메일 패턴(`[\w.+-]+@[\w-]+\.[\w.]+`)을 검사 → **검출 0건** | `capture_report_*.json` 의 `sensitive_emails: []` | 통과 |

## 3. 재현 절차와 실제 출력

```bash
# 저장소 루트(= 이 브랜치)에서
python3 -m pytest -q
```

```
........................................ss.............................. [ 88%]
..............................................                           [100%]
405 passed, 2 skipped in 3.01s
```

> 4-4(Dot 지적 4건 수정) 이후 전체 테스트는 **420 passed, 2 skipped** 다(§8-5). 위 블록은 4-2·4-3 시점의 기록이다.

- `tests/test_stage4_freshness.py` 만:

```
$ python3 -m pytest tests/test_stage4_freshness.py -v
tests/test_stage4_freshness.py::test_scenario_01_normal_three_clocks_are_separate PASSED
tests/test_stage4_freshness.py::test_scenario_02_weekend_price_is_friday_close_without_stale_badge PASSED
tests/test_stage4_freshness.py::test_scenario_03_cache_hit_keeps_three_clocks PASSED
tests/test_stage4_freshness.py::test_scenario_03b_companyfacts_cache_time_is_not_observed_time PASSED
tests/test_stage4_freshness.py::test_scenario_04_date_only_filing_has_no_invented_time PASSED
tests/test_stage4_freshness.py::test_scenario_05_only_price_is_stale PASSED
tests/test_stage4_freshness.py::test_scenario_05b_compute_stale_only_when_recompute_failed PASSED
tests/test_stage4_freshness.py::test_scenario_06_missing_price_time_is_unverified_not_substituted PASSED
tests/test_stage4_freshness.py::test_delay_contract_reports_mismatch_without_changing_scores PASSED
tests/test_stage4_freshness.py::test_screen_stale_fallback_keeps_previous_rows_only_when_rescan_fails PASSED
tests/test_stage4_freshness.py::test_freshness_block_does_not_change_scores PASSED
============================== 11 passed in 0.39s ==============================
```

- `2 skipped` 는 **기준 SHA 에서도 실패하던** 실데이터 테스트 2건이다(`test_v3_as_of.py::test_real_data_as_of_2024_04_30_excludes_later_filings[HD/LOW]`). 이 샌드박스는 `data.sec.gov` 직접 호출이 HTTP 403 이라 HD·LOW companyfacts 캐시가 없어 skip 된다(회귀 아님, §7 참고).
- UI 렌더 검사(v3.3 도구, 표기 변경 반영):

```
$ .../node scripts/run_v3_3_ui_render_check.js
ui render check ok True errors []
```

### 배경: 왜 실데이터 화면 증거가 '고정 입력 재생'인가

이 작업 환경에서 `https://www.sec.gov/...`·`https://data.sec.gov/...` 를 직접 호출하면 **HTTP 403**(2026-12-18 확인)이 온다. 그래서 화면 증거와 전후 비교는 3단계에서 실제로 받아 둔 **고정 입력 번들**(`repro/stage3-frozen-inputs` 브랜치의 `stage3-frozen-inputs-238ca5d.zip`, 25종목 SEC companyfacts + 엔진이 요청한 78개 HTTP 응답 기록)을 **네트워크 0**으로 재생해 만들었다. 값은 2026-12-16 종가 스냅샷이며 새로 조회한 값으로 대체하지 않았다.

## 4. 수정 전후 동일성 (4-3-2)

전체 표는 [stage4_before_after.md](stage4_before_after.md).

```
$ python3 scripts/stage4_replay_compare.py --bundle <frozen-bundle> \
    --src <d83f3b5 체크아웃>/src --out /tmp/before.json
analyze: 25종목 · 예: [('KO', 'HOLD', None), ('PEP', 'FAIL', None), ('MNST', 'HOLD', None)]

$ python3 scripts/stage4_replay_compare.py --bundle <frozen-bundle> \
    --src src --out out/stage4_after_scores.json --baseline /tmp/before.json \
    --md docs/reviews/stage4_before_after.md
{"tickers": 25, "fields_checked": 645, "identical": true}
analyze 차이 0건 · screen 차이 0건
```

- 비교 필드: 라벨(PASS/HOLD/FAIL/WATCH) · 총점 · 질/밸류에이션 점수 · 안전마진 · 사유/경고 코드 · HOLD 범주 · 게이트 상태 · 해자 구성 점수 · DCF 상태/내재가치/안전마진 · 시총 · 가격 · EV/EBIT · OE 수익률 · ROIC · ROE + 스캔 25행 순위.
- 가상 고정 입력 5종(점수가 끝까지 계산되는 경우): `default_10y` PASS 91.65 / 안전마진 0.6724 / DCF ok — 수정 전후 동일.
- 25종목의 `total_score`·`DCF` 가 `null`/`unavailable` 인 것은 **기준 SHA 와 동일한 기존 동작**이다(1986 OE 공시 근거가 없는 종목은 `OE_UNVERIFIED` → HOLD, v3.5.0 규칙). 이 단계에서 바뀌지 않았다는 것이 확인 대상이다.

## 5. 화면 증거 (4-3-3)

모두 headless Chromium(Playwright, Chrome for Testing 160) · 실제 FastAPI 서버 렌더 · 워터마크로 입력 종류를 표시했다.
`capture_report_fixture.json`(11장)·`capture_report_frozen.json`(7장) 에 샷별 `expected_text_missing`(기대 문구 누락) · `horizontal_overflow` · `clipped_elements` · `sensitive_emails` 가 남아 있고, 18장 전부 `ok: true`.

### 5-1. 상태별(가상 고정 입력, TEST_FIXTURE)

| 파일 | 뷰포트 | 보여 주는 것 |
|---|---|---|
| [pc_1280_screen_states.png](stage4_screenshots/pc_1280_screen_states.png) | 1280×800 (full page 1478px) | 탭① 한 화면에 `가격 오래됨`·`가격 시각 미확인`·`공시 캐시 오래됨`·`계산 결과 오래됨` 이 **각각 해당 칸에만** |
| [mobile_390_screen_states.png](stage4_screenshots/mobile_390_screen_states.png) | 390×844 (full page 1964px) | 같은 화면 모바일 — 세 시각 카드 1열 스택, 배지 잘림 없음 |
| [mobile_390_screen_states_rows.png](stage4_screenshots/mobile_390_screen_states_rows.png) | 390×844 | 모바일에서 가격·기준일 열을 스크롤해 보여 줌: 네 배지(`가격 오래됨` / `가격 시각 미확인` / `공시 캐시 오래됨` / `계산 결과 오래됨`)가 각 칸에만 |
| [pc_1280_analyze_oldpx.png](stage4_screenshots/pc_1280_analyze_oldpx.png) · [mobile_390_analyze_oldpx.png](stage4_screenshots/mobile_390_analyze_oldpx.png) | 1280×800 · 390×844 | ⑤ 가격만 오래됨: 가격 카드에만 `가격 오래됨`, 공시·계산 카드는 `확인` |
| [pc_1280_analyze_nopx.png](stage4_screenshots/pc_1280_analyze_nopx.png) · [mobile_390_analyze_nopx.png](stage4_screenshots/mobile_390_analyze_nopx.png) | 〃 | ⑥ 시각 누락: `가격 시각 미확인`(회색 점선) + `조회 12-18 … KST` 는 보조 줄에만 |
| [pc_1280_analyze_oldfl.png](stage4_screenshots/pc_1280_analyze_oldfl.png) · [mobile_390_analyze_oldfl.png](stage4_screenshots/mobile_390_analyze_oldfl.png) | 〃 | 추가 공시 캐시만 오래됨: `공시 캐시 오래됨` 이 공시 카드에만 |
| [pc_1280_analyze_stalec.png](stage4_screenshots/pc_1280_analyze_stalec.png) · [mobile_390_analyze_stalec.png](stage4_screenshots/mobile_390_analyze_stalec.png) | 〃 | 추가 `계산 결과 오래됨` + `캐시(재계산 실패)` (2일 전 계산 결과) |

### 5-2. 실데이터(3단계 고정 입력 25종목 · 2026-12-16 종가)

| 파일 | 뷰포트 | 보여 주는 것 |
|---|---|---|
| [pc_1280_screen_frozen25.png](stage4_screenshots/pc_1280_screen_frozen25.png) | 1280×800 (full page 8121px) | 25종목 순위표: `가격 2026-12-16 종가 ET (지연)`, `손익 기간 2025-12-31`, `공시 기간 2026-10-02`, `제출 2026-10-28 (시각 미제공)`, `계산 … KST · 신규`. 상태 요약 — 가격 확인 25 · 오래됨 0 · 미확인 0 |
| [mobile_390_screen_frozen25.png](stage4_screenshots/mobile_390_screen_frozen25.png) · [mobile_390_screen_rows_frozen25.png](stage4_screenshots/mobile_390_screen_rows_frozen25.png) | 390×844 | 모바일 상단(세 시각 카드)과 가격·기준일 열: 시각·배지가 칸 안에서 읽힘 |
| [pc_1280_analyze_ko.png](stage4_screenshots/pc_1280_analyze_ko.png) · [mobile_390_analyze_ko.png](stage4_screenshots/mobile_390_analyze_ko.png) | 1280×800 · 390×844 | KO 실제 분석: 가격 거래 시각 / `companyfacts 수신 12-15 18:34 KST · 캐시` / `submissions … 실패` / `계산 … KST` / `10년물 2026-12-16 고시` 분리 |
| [pc_1280_evidence_filing.png](stage4_screenshots/pc_1280_evidence_filing.png) · [mobile_390_evidence_filing.png](stage4_screenshots/mobile_390_evidence_filing.png) | 〃 | ④ 실데이터 수치 카드: `USD · 10-Q 기간 2026-10-02` / `제출 2026-10-28 (시각 미제공)` — `00:00` 없음 |

### 5-3. 재현 명령

```bash
# 상태별(가상 고정 입력)
python3 scripts/stage4_capture_screens.py --mode fixture --out-dir docs/reviews/stage4_screenshots
# 실데이터(3단계 고정 입력 번들, 네트워크 0)
python3 scripts/stage4_capture_screens.py --mode frozen \
    --bundle /path/to/stage3-frozen-inputs-238ca5d --out-dir docs/reviews/stage4_screenshots
```

이 샌드박스에서는 Chromium 시스템 라이브러리를 임시로 붙여 실행했다: `LD_LIBRARY_PATH=/workspace/tooling/chrome-deps/usr/lib/x86_64-linux-gnu TMPDIR=/workspace/tmp`.
번들 내려받기(공개 저장소 raw):

```bash
git show origin/repro/stage3-frozen-inputs:stage3-frozen-inputs-238ca5d.zip > /tmp/stage3.zip
```


### 5-4. 커밋 고정 링크 (raw HTTP 200 확인)

커밋 `b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018`(코드·증거 최종) 기준 고정 링크다. 2026-12-18 KST 에 `curl -L -o /dev/null -w '%{http_code}'` 로 **전부 HTTP 200** 을 확인했다.

| 파일 | raw | blob |
|---|---|---|
| `mobile_390_analyze_ko.png` | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/mobile_390_analyze_ko.png) | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/mobile_390_analyze_ko.png) |
| `mobile_390_analyze_nopx.png` | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/mobile_390_analyze_nopx.png) | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/mobile_390_analyze_nopx.png) |
| `mobile_390_analyze_oldfl.png` | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/mobile_390_analyze_oldfl.png) | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/mobile_390_analyze_oldfl.png) |
| `mobile_390_analyze_oldpx.png` | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/mobile_390_analyze_oldpx.png) | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/mobile_390_analyze_oldpx.png) |
| `mobile_390_analyze_stalec.png` | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/mobile_390_analyze_stalec.png) | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/mobile_390_analyze_stalec.png) |
| `mobile_390_evidence_filing.png` | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/mobile_390_evidence_filing.png) | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/mobile_390_evidence_filing.png) |
| `mobile_390_screen_frozen25.png` | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/mobile_390_screen_frozen25.png) | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/mobile_390_screen_frozen25.png) |
| `mobile_390_screen_rows_frozen25.png` | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/mobile_390_screen_rows_frozen25.png) | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/mobile_390_screen_rows_frozen25.png) |
| `mobile_390_screen_states.png` | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/mobile_390_screen_states.png) | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/mobile_390_screen_states.png) |
| `mobile_390_screen_states_rows.png` | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/mobile_390_screen_states_rows.png) | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/mobile_390_screen_states_rows.png) |
| `pc_1280_analyze_ko.png` | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/pc_1280_analyze_ko.png) | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/pc_1280_analyze_ko.png) |
| `pc_1280_analyze_nopx.png` | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/pc_1280_analyze_nopx.png) | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/pc_1280_analyze_nopx.png) |
| `pc_1280_analyze_oldfl.png` | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/pc_1280_analyze_oldfl.png) | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/pc_1280_analyze_oldfl.png) |
| `pc_1280_analyze_oldpx.png` | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/pc_1280_analyze_oldpx.png) | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/pc_1280_analyze_oldpx.png) |
| `pc_1280_analyze_stalec.png` | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/pc_1280_analyze_stalec.png) | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/pc_1280_analyze_stalec.png) |
| `pc_1280_evidence_filing.png` | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/pc_1280_evidence_filing.png) | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/pc_1280_evidence_filing.png) |
| `pc_1280_screen_frozen25.png` | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/pc_1280_screen_frozen25.png) | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/pc_1280_screen_frozen25.png) |
| `pc_1280_screen_states.png` | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/pc_1280_screen_states.png) | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/pc_1280_screen_states.png) |
| `capture_report_fixture.json` | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/capture_report_fixture.json) | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/capture_report_fixture.json) |
| `capture_report_frozen.json` | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/capture_report_frozen.json) | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_screenshots/capture_report_frozen.json) |

| 문서 | 링크 |
|---|---|
| 이 문서 | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_freshness_implementation.md) |
| 전후 동일성 | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_before_after.md) · [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/reviews/stage4_before_after.md) |
| 뮤즈 설계 표 | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/daff7554fe860057e46b1674fa8e29e82108f066/docs/reviews/stage4_freshness_design.md) · [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/daff7554fe860057e46b1674fa8e29e82108f066/docs/reviews/stage4_freshness_design.md) |
| API 계약 §19 | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/docs/api_v3_contract.md) |
| 수정 후 점수 덤프 | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018/out/stage4_after_scores.json) |

## 6. PC/모바일 점검 결과 (자동)

| 항목 | PC 1280×800 | 모바일 390×844 |
|---|---|---|
| 가로 넘침(`scrollWidth > innerWidth`) | 0건 | 0건 |
| 잘린 요소(.clock/.badge/.ts/.kv dd/.section-title) | 0건 | 0건 |
| 세 시각 카드 배치 | 4열(auto-fit ≥215px) | 1열 스택 |
| 기대 문구 누락 | 0건 | 0건 |
| 민감정보(이메일 패턴) | 0건 | 0건 |

표(`.table-wrap`)는 **기존 설계대로 가로 스크롤**이다(이번 단계에서 표 구조를 바꾸지 않았다). 모바일에서 시각·배지가 표 칸 안에서 읽히도록 표 안의 긴 출처 문장만 숨겼고, 수치별 출처는 탭②에 그대로 남아 있다.

## 7. 미검증·한계 (그대로 남김)

1. ~~**거래일 달력 원천 미확인**~~ — **4-4 에서 해결**(§8-1). `exchange_calendars==4.11.1` XNYS 로 휴장·조기폐장(13:00 ET)을 판정하고 공식 NYSE 2024~2026 일정과 대조했다(§8-2). 달력 범위 밖·미지원 거래소는 `미확인` 으로 남긴다.
2. **`observed_at` 전 경로 채움 여부 미확인** — 누락 경로는 `미확인` 표시로 처리했다(설계 §3).
3. **실서비스(SEC·Yahoo 직접 조회) 화면 미검증** — 이 샌드박스는 SEC 403 으로 실시간 조회가 불가능하다. 화면 증거는 고정 입력 재생(2026-12-16 스냅샷)과 가상 입력이다. 실 네트워크에서의 `api_status=cached/ok` 조합·`stale_cache` 실사례는 미확인.
4. **`/api/screen` 의 `submissions` 신선도** — 스캔 경로는 계약 §16-3 대로 submissions 를 건드리지 않으므로 `freshness.filings.submissions` 가 `null` 이다(분석 응답에서만 채워진다).
5. **모바일 표의 가로 스크롤** — 표 구조를 바꾸지 않기로 했으므로 390px 에서는 열 일부를 보려면 가로 스크롤이 필요하다. 세 시각 요약 카드와 탭②는 스크롤 없이 보인다.
6. **뮤즈 검수·Dot 최종 확인 전** — 이 문서의 통과는 피클 자체 점검 기준이다. Dot 이 `a6e86c4` 에서 지적한 4건은 §8 에서 수정했고, 재검수·승인은 아직이다.
7. **UI 렌더 검사(`run_v3_3_ui_render_check.js`)·스크린샷 재생성은 이번에 돌리지 않았다** — 이 환경에 node 가 없고(2026-12-18 확인), `index.html`·CSS·메뉴는 이번 커밋에서 **한 줄도 바꾸지 않았다**(`git diff --name-only` 에 없음). 화면 표기 문자열도 바뀌지 않아 §5 의 18장을 그대로 쓴다.

## 8. Dot 지적 4건 수정 (4-4, `a85a53631aaa80f33c4513d7163682aa014ca23d`)

Dot 이 `a6e86c4` 에서 지적한 **4건만** 고쳤다. 점수·PASS/HOLD/FAIL/WATCH 로직, DCF, 화면·메뉴, API 계약 필드는 그대로다(§8-5 재확인).

| 지적 | 수정 내용 | 증거 |
|---|---|---|
| 1. 거래소 휴장·조기폐장 미반영, 09:30 시세를 종가로 오인 | 실제 NYSE/Nasdaq 휴장·조기폐장(13:00 ET)을 고정 버전 달력으로 판정, `is_daily_close`/`bar_interval` 로 일별 봉과 체결 시세 구분, 달력이 답하지 못하면 `미확인` | §8-1, §8-2, `tests/test_stage4_dot_fixes.py` 6 tests |
| 2. 캐시 응답이 옛 stale 판정을 그대로 씀 | 원본 세 시각은 보존하고 freshness(stale/TTL)만 요청 시점(`now`)으로 재계산 | §8-3, `test_cache_keeps_source_times_and_rejudges_freshness_after_close`, `test_screen_rows_are_rejudged_at_request_time` |
| 3. 스캔 폴백이 다른 종목군 캐시를 반환 | 캐시 키를 정규화 종목군 단위로 분리하고, `get_any` 폴백은 종목군·파라미터·수식·스키마 호환 검증을 통과한 캐시만 | §8-3, `test_scan_fallback_never_returns_other_universe_cache` |
| 4. ZIP + 기본 옵션 재현 시 풀어 둔 입력 삭제 | 실행 디렉터리 기본값을 `tmp/work` 로 분리하고 번들 경로를 지우려 하면 중단, 실행 끝에 입력 보존 확인 | §8-4, `test_replay_default_workdir_is_separate_from_extracted_bundle`, `test_prepare_workdir_refuses_to_delete_the_bundle` |

### 8-1. 거래소 달력 (지적 1)

| 항목 | 값 |
|---|---|
| 라이브러리 | `exchange_calendars==4.11.1` (고정) |
| 라이선스 | **Apache-2.0** (`exchange_calendars-4.11.1.dist-info/licenses/LICENSE` 확인) |
| 적용 거래소 | `XNYS` — NYSE·NYSE American·NYSE Arca·Nasdaq 계열 미국 주식 거래소 |
| 일정 범위 | `2009-01-01` ~ `2030-12-31` (= `config.AS_OF_MIN_DATE` 이후 전 구간) |
| 전이 의존성 | `pyluach==2.3.0`(MIT) · `toolz==1.2.0`(BSD-3-Clause) · `tzdata==2026.6`(Apache-2.0) · `korean_lunar_calendar==0.4.0`(MIT) — `requirements.txt` 에 함께 고정 |
| 판정 함수 | `freshness.session_info(day)` → `session`(마감 시각 ET·조기폐장 여부) / `holiday` / `unknown` |
| 응답 표시 | `freshness.price.calendar_key`·`calendar_basis`·`calendar_source`·`expected_session_close_et`·`expected_early_close` |

바꾼 규칙 세 가지:

1. **'직전 종가' 문구로 휴장 처리하지 않는다.** 이전에는 `status.market_price.note` 에 `휴장`/`직전 거래일` 이 들어 있으면 stale 을 면제했다. 그 로직을 지우고, 기대 거래일은 달력의 **마지막 완료 거래일**로만 정한다. 평일 정상 거래일에 최신 종가가 빠진 입력은 이제 `stale`(사유에 `데이터 누락`)이다.
2. **조기폐장은 13:00 ET 로 완료 판정.** 세션 마감 시각을 달력에서 받아 쓰므로 12/24 13:00 ET 이후에는 그날 종가가 정상, 13:00 이전에는 12/23 종가가 정상이다. 16:00 ET 고정값을 쓰지 않는다.
3. **09:30 은 시각이 아니라 입력이 말하게 한다.** `market.py` 가 일별 봉이면 `is_daily_close=true`·`bar_interval="1d"`, 체결 시세면 `is_daily_close=false`·`bar_interval=null` 을 붙이고(`data.py` 가 `status.market_price`·`market` 블록에 전달), `freshness` 는 `09:30` 이라는 시각을 보고 종가로 단정하지 않는다. 표시도 `가격 2024-12-20 종가 ET (지연)` / `가격 2024-12-20 09:30 ET (지연/종가)` 로 갈린다.

달력이 답하지 못하는 경우(일정 범위 밖 날짜, `unsupported_exchange`)는 `expected_trade_date: null` + 배지 **`거래일 미확인`** + `state: unverified` 로 두고 정상/오래됨을 단정하지 않는다. 시세 응답이 거래소를 주지 않는 경우(고정 입력·구 캐시)만 미국 상장으로 가정하고 `calendar_basis: exchange_missing_assume_us` 로 그 사실을 남긴다.

### 8-2. 공식 NYSE 일정 대조 (지적 1)

- 대조표: [`stage4_calendar_audit.md`](stage4_calendar_audit.md) (재생성: `python3 scripts/stage4_calendar_audit.py --out docs/reviews/stage4_calendar_audit.md --check`)
- 공식 자료: NYSE Group 「2024, 2025 and 2026 Holiday and Early Closings Calendar」 보도자료(2023-11-10, `ir.theice.com`) 와 NYSE 「Holidays & Trading Hours」(2026~2028), 2025-01-09 임시 휴장 보도자료(2024-12-30).

```
$ python3 scripts/stage4_calendar_audit.py --check
저장: docs/reviews/stage4_calendar_audit.md
일치: True
```

| 구분 | 공식 | 달력 | 결과 |
|---|---|---|---|
| 휴장일 2024 | 10일 | 10일 | 일치 |
| 휴장일 2025 | 10일 + 임시 1일(01-09) | 11일 | 일치(임시 휴장 포함) |
| 휴장일 2026 | 10일 (07-03 Independence Day observed) | 10일 | 일치 |
| 조기폐장 2024~2026 | 8일 (07-03·11-29·12-24 / 07-03·11-28·12-24 / 11-27·12-24) | 8일, 전부 13:00 ET | 일치 |
| 공식 일정에 없는 추가 휴장 | — | 2025-01-09 (카터 전 대통령 국가추도일) | 실제 휴장(별도 보도자료) |

`test_calendar_matches_official_nyse_schedule_2024_2026` 이 위 대조를 테스트로 고정한다(공식 휴장 누락 0, 추가 휴장은 2025-01-09 뿐, 조기폐장 8일 전부 13:00 ET).

### 8-3. 캐시 재판정 (지적 2)·스캔 폴백 (지적 3)

**캐시 재판정.** `freshness.extract_inputs()` 가 원본 시각·상태만 뽑아 두고, `freshness.build_from_inputs(inputs, now)` 가 그 시각들을 그대로 쓴 채 stale/TTL 만 다시 계산한다. `service._with_compute_state()` 가 캐시 응답(적중·재계산 실패 폴백)마다 이를 호출하므로, 같은 캐시 객체를 장 마감 전과 후에 읽으면:

- `price_as_of`·`filed`·`period_end`·`generated_at` 은 동일(원본 유지)
- `expected_trade_date`·`state`·`badges`·`cache.label`·`expired` 만 요청 시점 기준으로 달라짐
- 저장된 캐시 파일은 옛 판정 그대로(응답에서만 재판정)

스캔 행도 같다. `_row_from_analysis()` 가 행마다 `freshness_inputs`(원본 시각·상태)를 남기고, 캐시 적중·폴백 때 `freshness.row_freshness(row, now)` 로 축약 블록을 다시 만든다.

**스캔 폴백.** 캐시 키를 종목군 단위로 분리했다.

| 경우 | 키 |
|---|---|
| 기본 프리셋(`config.UNIVERSE_PRESET` 정규화 결과) | `screen_latest` (기존 키 유지) |
| 그 밖의 종목군 | `screen_<SHA1(정규화 티커 순서) 앞 16자>` (+ `__as_of_YYYY-MM-DD` 는 파라미터가 생기면) |

정규화는 `대문자·공백 제거·중복 제거·입력 순서 유지` 다. 저장 payload 에 `universe`·`cache_key`·`as_of`·`schema_version` 을 남기고, `get_any` 폴백은 `_screen_cache_compatible()` (종목군 일치 + `formula_version` + `schema_version` + `cache_key` + `as_of`) 를 통과한 캐시만 돌려준다. `KO` 캐시만 있는 상태에서 `AAPL` 재스캔이 전부 실패하면 **빈 결과 + 실패 목록**을 돌려주고 `KO` 행은 절대 나오지 않는다.

### 8-4. 재현 스크립트 (지적 4)

`stage4_replay_compare.py` 는 ZIP 을 풀어 둔 임시 폴더를 실행 디렉터리로도 쓰고 있었다(`work = args.workdir or Path(tmp)` → `prepare_workdir` 의 `rmtree`). 그래서 ZIP + 기본 옵션이면 **방금 푼 입력이 지워진 뒤** 복사를 시도해 실패했다.

- `stage4_frozen.resolve_workdir(tmp, workdir)` — 기본값은 `tmp/work`(번들 푼 폴더와 분리)
- `stage4_frozen.prepare_workdir()` — `work` 가 번들 경로와 같거나 번들을 품고 있으면 `SystemExit` 로 중단(입력 삭제 방지)
- 실행 끝에 `고정 입력 보존: True (<bundle>)` 를 출력해 실제 보존을 확인

```
$ python3 scripts/stage4_replay_compare.py \
    --bundle /workspace/work/final_check/stage3-frozen-inputs-238ca5d.zip \
    --src src --out out/stage4_after_scores.json \
    --baseline /workspace/tmp/stage4_before_dot.json \
    --md docs/reviews/stage4_before_after.md
analyze: 25종목 · 예: [('KO', 'HOLD', None), ('PEP', 'FAIL', None), ('MNST', 'HOLD', None)]
고정 입력 보존: True (/workspace/work/stage2_pickle_impl/wt-stage4/stage4_replay_c9s3wjp7/.stage4_bundle_im2i5dli/stage3-frozen-inputs-238ca5d)
저장: out/stage4_after_scores.json
{"tickers": 25, "fields_checked": 645, "identical": true}
analyze 차이 0건 · screen 차이 0건
보고서: docs/reviews/stage4_before_after.md
```

`tests/test_stage4_dot_fixes.py::test_gap_check_replay_script_end_to_end_is_documented` 는 같은 경로를 합성 번들 ZIP + 기본 옵션으로 서브프로세스 실행해 종료코드 0 과 `고정 입력 보존: True` 를 확인한다.

### 8-5. 테스트·불변 확인

```
$ python3 -m pytest -q
420 passed, 2 skipped, 4 warnings in 4.82s
```

`2 skipped` 는 기준 SHA 에서도 실패하던 실데이터 테스트 2건(`test_v3_as_of.py` HD/LOW, 이 샌드박스 SEC 403)이다.

```
$ python3 -m pytest tests/test_stage4_dot_fixes.py -v
test_calendar_matches_official_nyse_schedule_2024_2026 PASSED
test_1224_early_close_is_complete_at_1300_et PASSED
test_1225_holiday_keeps_1224_close_as_normal PASSED
test_missing_price_on_normal_weekday_is_stale_not_holiday PASSED
test_0930_quote_and_daily_close_are_distinguished PASSED
test_unknown_trading_day_is_unverified_not_guessed PASSED
test_cache_keeps_source_times_and_rejudges_freshness_after_close PASSED
test_retime_keeps_price_filed_and_generated_times_unchanged PASSED
test_screen_rows_are_rejudged_at_request_time PASSED
test_scan_fallback_never_returns_other_universe_cache PASSED
test_scan_fallback_returns_only_same_universe_cache PASSED
test_replay_default_workdir_is_separate_from_extracted_bundle PASSED
test_prepare_workdir_refuses_to_delete_the_bundle PASSED
test_gap_check_replay_script_end_to_end_is_documented PASSED
test_dot_fixes_do_not_change_scores PASSED
======================== 15 passed in 2.70s ========================
```

- **645개 값 불변**: 수정 전(`d83f3b5` 트리) 기준선을 새로 만들어 비교 → `fields_checked 645`, `identical true`, analyze 차이 0 · screen 차이 0 (§8-4 실행 출력).
- 가상 고정 입력 5종도 동일(`default_10y` PASS 91.65 / 안전마진 0.6724 / DCF ok).

### 8-6. 변경 파일 (4-4)

| 구분 | 파일 | 내용 |
|---|---|---|
| 수정 | `src/screener_v3/freshness.py` | XNYS 달력 판정(`session_info`·`most_recent_completed_trading_day`·`expected_trade_date`), `holiday_note` 제거, `is_daily_close`/`bar_interval` 사용, `extract_inputs`·`build_from_inputs`·`retime`·`row_freshness` |
| 수정 | `src/screener_v3/service.py` | 캐시 응답 freshness 재판정(`_with_compute_state`), 스캔 행 `freshness_inputs` + 재판정, 종목군별 캐시 키·호환 검증(`_screen_cache_key`·`_screen_cache_compatible`) |
| 수정 | `src/screener_v3/market.py` | `is_daily_close`·`bar_interval` 를 결과에 명시(일별 봉 vs 체결 시세) |
| 수정 | `src/screener_v3/data.py` | `status.market_price`·`market` 에 `exchange`·`is_daily_close`·`bar_interval` 전달 |
| 수정 | `src/screener_v3/config.py` | `YAHOO_HISTORY_INTERVAL = "1d"` |
| 수정 | `scripts/stage4_frozen.py` | `resolve_workdir`·`inputs_preserved`, `prepare_workdir` 입력 삭제 방지 |
| 수정 | `scripts/stage4_replay_compare.py` | 기본 실행 디렉터리 분리 + 입력 보존 출력 |
| 수정 | `requirements.txt` | `exchange-calendars==4.11.1`(Apache-2.0) + 전이 의존성 고정 |
| 수정 | `tests/test_stage4_freshness.py` | 시나리오 ②를 수정된 규칙(직전 종가 문구로 면제 금지)에 맞춤 |
| 신규 | `tests/test_stage4_dot_fixes.py` | 지적 4건 회귀 15 tests |
| 신규 | `scripts/stage4_calendar_audit.py` | 공식 일정 대조표 생성·검사 |
| 신규 | `docs/reviews/stage4_calendar_audit.md` | 대조 결과(휴장 31일·조기폐장 8일, 전부 일치) |
| 갱신 | `docs/reviews/stage4_freshness_implementation.md`, `docs/reviews/stage4_before_after.md`, `out/stage4_after_scores.json` | 이번 수정 기록·재실행 결과 |
| 불변 | `src/api_v3/static/index.html`, `src/screener_v3/math_engine.py`, `rules.py`, `journal.py` | 손대지 않음(화면·점수·판정·DCF) |

### 8-7. 고정 링크 (최종 SHA)

코드·문서·증거는 커밋 `a85a53631aaa80f33c4513d7163682aa014ca23d`, 회귀 테스트는 `a85a53631aaa80f33c4513d7163682aa014ca23d`+`0b685ae8f06bb5a19c7584c3f79f916cdebbe989`(보강) 기준. `0b685ae8f06bb5a19c7584c3f79f916cdebbe989` 는 테스트 한 건만 더한 커밋이다. 2026-12-18 KST 에 `curl -L -o /dev/null -w '%{http_code}'` 로 HTTP 200 을 확인했다.

| 파일 | 링크 |
|---|---|
| 이 문서 | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/stage4/freshness-timestamps/docs/reviews/stage4_freshness_implementation.md) |
| 달력 대조표 | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/a85a53631aaa80f33c4513d7163682aa014ca23d/docs/reviews/stage4_calendar_audit.md) · [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/a85a53631aaa80f33c4513d7163682aa014ca23d/docs/reviews/stage4_calendar_audit.md) |
| 달력 대조 스크립트 | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/a85a53631aaa80f33c4513d7163682aa014ca23d/scripts/stage4_calendar_audit.py) |
| 회귀 테스트 | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/0b685ae8f06bb5a19c7584c3f79f916cdebbe989/tests/test_stage4_dot_fixes.py) · [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/0b685ae8f06bb5a19c7584c3f79f916cdebbe989/tests/test_stage4_dot_fixes.py) |
| freshness 모듈 | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/a85a53631aaa80f33c4513d7163682aa014ca23d/src/screener_v3/freshness.py) |
| service (캐시·스캔 키) | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/a85a53631aaa80f33c4513d7163682aa014ca23d/src/screener_v3/service.py) |
| 전후 동일성 | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/a85a53631aaa80f33c4513d7163682aa014ca23d/docs/reviews/stage4_before_after.md) |
| 수정 후 점수 덤프 | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/a85a53631aaa80f33c4513d7163682aa014ca23d/out/stage4_after_scores.json) |

## 9. Yahoo 가격·시각 짝짓기 수정 (4-5, `63e90a94aea4a144346c678fc8796c9e385b56ab`)

지시: `e2f0b14` 기준으로 **`market.py` 의 Yahoo 가격·시각 짝짓기만** 고친다. 달력·캐시·ZIP·화면·점수·판정·DCF 는 손대지 않는다(이 절의 변경 파일은 `market.py`·`tests/test_stage4_dot_fixes.py`·점수 덤프뿐).

### 9-1. 고친 규칙 (`_parse_yahoo_chart`)

| 입력 | 가격 | `price_as_of` | `is_daily_close` / `bar_interval` |
|---|---|---|---|
| `regularMarketPrice` + `regularMarketTime` 둘 다 | `regularMarketPrice` | `regularMarketTime` | `False` / `None` (체결 시세) |
| `regularMarketPrice` 만 (`regularMarketTime` 없음) | `regularMarketPrice` **보존** | **`None` (미확인)** — 일봉 `timestamp` 차용 금지 | `False` / `None` |
| `regularMarketPrice` 없음 → 일봉 종가 | 마지막 일봉 `close` | **그 일봉의 `timestamp`** — `regularMarketTime` 차용 금지 | `True` / `"1d"` |

- 이전 코드는 `market_time = regularMarketTime or last_close_ts` 로 **한쪽이 없을 때 다른 쪽 시각을 빌려** 짝을 맞췄고, `regularMarketPrice` 가 없어 일봉 종가를 쓰는 경우에도 `is_daily_close=False` 로 남겨 종가를 체결 시세처럼 보이게 했다. 두 경우를 모두 위 표대로 분리했다(`_finite_float`·`_unix_stamp` 로 값 검증, 숫자 아닌 값은 '없음'으로 처리).
- `fetch_price` 의 지연 문구: 시각이 없을 때 `장 마감 후 종가 또는 지연 시세` 로 단정하지 않고 `원천이 체결 시각(regularMarketTime)을 주지 않음 — 가격만 확인, 가격 시각 미확인(조회 시각으로 대체하지 않음)` 으로 남긴다.
- **다른 Yahoo 경로 점검**: `fetch_price_on`(period1/period2 일별 종가)은 그 일봉의 `timestamp`·`close` 만 쓰고 `regularMarketTime` 을 보지 않아 위반 없음. `fetch_splits` 는 가격을 만들지 않고, `fetch_risk_free` 는 `fetch_price` 결과를 그대로 전달하므로 수정이 함께 적용된다.
- **하류 확인(코드)**: `data.py` 는 `price["as_of"]` 를 `status.market_price.as_of`·`market.price_as_of` 에 **그대로** 넘기고 조회 시각으로 대체하지 않는다(`data.py` 의 `_price_reference_date`·market 블록). `freshness.price_freshness` 는 `as_of` 가 없으면 `trade_display="가격 시각 미확인"`, `state="unverified"`, 배지 `가격 시각 미확인` 을 낸다 — 회귀 테스트가 이 경로를 끝까지 확인한다.

### 9-2. 회귀 테스트 2건 (`tests/test_stage4_dot_fixes.py`, 15 → 17)

Yahoo chart 응답 모양의 **가상 고정 입력**(TEST_FIXTURE — 실제 시세 아님)을 `_http_get` 만 대체해 `market.fetch_price` → `data.build_company_data`(공시는 고정 입력) → `freshness.build_freshness` 로 통과시킨다.

| 테스트 | 고정하는 것 |
|---|---|
| `test_yahoo_current_price_without_quote_time_keeps_price_and_marks_time_unknown` | 가격 123.45 보존, `as_of=None`(일봉 2024-12-20 09:30 ET 차용 금지), `is_daily_close=False`, `bar_interval=None`, `market.price_as_of=None`, freshness `state=unverified`·`trade_display=가격 시각 미확인`·배지 `[가격 시각 미확인]` |
| `test_yahoo_daily_close_fallback_uses_only_its_own_bar_time` | 가격 = 일봉 종가 118.0, `as_of=2024-12-20T14:30:00+00:00`(일봉 자기 시각) ≠ `regularMarketTime`(2024-12-23T15:00Z), `is_daily_close=True`, `bar_interval="1d"`, freshness `state=ok`·`time_basis=daily_bar_close`·`가격 2024-12-20 종가 ET (지연)` |

수정 전 코드(`e2f0b14` 의 `market.py`)로 두 테스트를 돌리면 **둘 다 실패**한다(각각 `as_of` 가 일봉 시각으로 메워지고, 일봉 종가에 `regularMarketTime` 이 붙는 것을 잡음). 수정 후 통과.

### 9-3. 실행 출력

```
$ python3 -m pytest -q
422 passed, 2 skipped, 4 warnings in 6.16s          # 기준 420 passed → +2 (신규 회귀 2건)
$ python3 -m pytest tests/test_stage4_dot_fixes.py -q
17 passed, 4 warnings in 2.02s
```

`2 skipped` 는 이전과 같은 실데이터 테스트 2건(`test_v3_as_of.py` HD/LOW, 샌드박스 SEC 403)이다.

```
$ git worktree add ../wt-head-baseline HEAD --detach          # 수정 직전 트리(e2f0b14)
$ BUNDLE=/workspace/tmp/frozen/stage3-frozen-inputs-238ca5d
$ python3 scripts/stage4_replay_compare.py --bundle $BUNDLE \
      --src ../wt-head-baseline/src --out /workspace/work/stage2_pickle_impl/before_market_fix.json
$ python3 scripts/stage4_replay_compare.py --bundle $BUNDLE \
      --src src --out out/stage4_after_scores.json \
      --baseline /workspace/work/stage2_pickle_impl/before_market_fix.json
고정 입력 보존: True (/workspace/tmp/frozen/stage3-frozen-inputs-238ca5d)
{"tickers": 25, "fields_checked": 645, "identical": true}
analyze 차이 0건 · screen 차이 0건
```

- **645개 값 불변**: 수정 직전 트리(`e2f0b14`)로 기준선을 새로 만들어 비교 → `fields_checked 645`, `identical true`, analyze 차이 0 · screen 차이 0. `out/stage4_after_scores.json` 는 계산 시각(`compute_display`)만 갱신됐다.
- 왜 값이 그대로인지: 고정 입력 번들의 Yahoo chart 기록 51건이 **모두 `regularMarketPrice`+`regularMarketTime` 을 함께** 갖고 있어(1번 규칙) 파서 결과가 수정 전과 동일하다.

### 9-4. 남긴 한계 (이번 범위 아님)

- 원천이 체결 시각을 주지 않으면 가격 기준일(`price_date`)도 `None` 이 되어 주식수 기준일 경과 검사(`edgar.evaluate_shares_age`)가 계산되지 않는다(예외 없이 `age_days=None`·`stale=False`). 시총 값 자체는 가격·주식수로 계산된다. 이 상태는 화면에서 `가격 시각 미확인` 으로 드러난다.
- 이번 수정은 실 네트워크로 확인하지 않았다(샌드박스에서 Yahoo chart 응답을 고정 입력으로 대체). 실 응답에서 두 경우가 실제로 오는지는 미확인이다.

### 9-5. 커밋·링크 (`stage4/freshness-timestamps`)

| 구분 | 커밋 | 파일 |
|---|---|---|
| 수정·테스트 | `63e90a94aea4a144346c678fc8796c9e385b56ab` | [market.py](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/63e90a94aea4a144346c678fc8796c9e385b56ab/src/screener_v3/market.py) · [회귀 테스트](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/63e90a94aea4a144346c678fc8796c9e385b56ab/tests/test_stage4_dot_fixes.py) |
| 문서 | 이 절을 담은 커밋(자기 SHA 는 담을 수 없어 브랜치 HEAD 로 확인) | [이 문서](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/stage4/freshness-timestamps/docs/reviews/stage4_freshness_implementation.md) |
