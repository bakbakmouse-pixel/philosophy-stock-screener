# 4단계 최신화 구현·재현·화면 증거 (피클 단독)

| 항목 | 값 |
|---|---|
| 단계 | 4단계 최신화 — 4-2 구현 + 4-3 재현·화면 증거 |
| 담당 | 피클 단독 구현 (설계 4-1 은 뮤즈, 최종 독립 검수는 Dot, 승인은 준서) |
| 기준 SHA | `d83f3b566c7d65fda1ae6f03a0452bbf59a8c92c` (승인된 2단계 엔진) |
| 설계 SHA | `daff7554fe860057e46b1674fa8e29e82108f066` (`docs/reviews/stage4_freshness_design.md`) |
| 작업 브랜치 | `stage4/freshness-timestamps` (기준 SHA 에서 생성) |
| 최종 SHA | 코드·증거 `b74c9435d00b7d1c3bd8484fb5b308fc0b9bd018` · 브랜치 [stage4/freshness-timestamps](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/tree/stage4/freshness-timestamps) |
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

1. **거래일 달력 원천 미확인** — 휴장일 목록을 어디서 받을지 기준 SHA 코드에 없다(설계 §3). 지금은 평일 규칙(16:00 ET)만 쓰므로 **휴장일에는 '가격 오래됨'이 오탐**일 수 있다. 휴장 문구가 있는 입력은 stale 로 치지 않게 했지만, 문구가 없는 휴장일은 구분하지 못한다. 응답에 `calendar_source: weekday_rule_no_holiday_calendar` 로 표시.
2. **`observed_at` 전 경로 채움 여부 미확인** — 누락 경로는 `미확인` 표시로 처리했다(설계 §3).
3. **실서비스(SEC·Yahoo 직접 조회) 화면 미검증** — 이 샌드박스는 SEC 403 으로 실시간 조회가 불가능하다. 화면 증거는 고정 입력 재생(2026-12-16 스냅샷)과 가상 입력이다. 실 네트워크에서의 `api_status=cached/ok` 조합·`stale_cache` 실사례는 미확인.
4. **`/api/screen` 의 `submissions` 신선도** — 스캔 경로는 계약 §16-3 대로 submissions 를 건드리지 않으므로 `freshness.filings.submissions` 가 `null` 이다(분석 응답에서만 채워진다).
5. **모바일 표의 가로 스크롤** — 표 구조를 바꾸지 않기로 했으므로 390px 에서는 열 일부를 보려면 가로 스크롤이 필요하다. 세 시각 요약 카드와 탭②는 스크롤 없이 보인다.
6. **뮤즈 검수·Dot 최종 확인 전** — 이 문서의 통과는 피클 자체 점검 기준이며, 뮤즈 검수와 Dot 독립 확인(승인 전)은 아직이다.
