# 5단계 PC·모바일 화면 개편 — 구현·검증 보고서 (피클 단독)

| 항목 | 값 |
|---|---|
| 단계 | 5단계 'PC·모바일 화면 개편' 구현 및 검증 |
| 담당 | 피클 (구현·Playwright 검증·25종목 불변·문서) |
| 시작 기준 SHA | `aaa935f250e68f32e622fc5a23a43d6c764dd2e0` (승인된 4단계) |
| 설계 문서 | `5e01927940bff92288931d92d547792afb404c63:docs/reviews/stage5_screen_design.md` |
| 0단계 인벤토리 | `0f28bb5a346834c2a7e554197d386fc90f2a27b3:docs/reviews/stage0_inventory_revised.md` |
| 작업 브랜치 | `stage5/screen-reorg` (기준 SHA 에서 생성, 설계 브랜치에서 분기 안 함) |
| 구현·검증 상태 | **통과** — pytest(신규 18건 포함) 440 passed / 기존 환경 실패 2건(기준 SHA 와 동일) · Playwright 3 뷰포트 전 항목 통과 · 25종목 645개 값 차이 0건 · 인벤토리 122행 + AM-21 전부 배치·도달 기록 |
| 금지 준수 | `main` 병합·서버 배포 없음 · 엔진(`src/screener_v3/*`) 변경 0줄 · 새 의존성 추가 없음(History API + 메모리 상태 저장 + 시맨틱 HTML/포커스/키보드) · `--amend`/force-push 없음 |

> 표기: **실조작(Playwright)** = 실제 브라우저 3 뷰포트 자동 검증(`scripts/stage5_verify_ui.py`), **원문확인** = 파일·응답 필드 직접 읽음, **미검증** = 사유를 §7 에 적음.

---

## 0. 한 줄 요약

선택한 화면만 표시하는 **PC 좌측 고정 메뉴 + 모바일 접는 드로어(이름·순서 완전 동일, 4그룹 15항목 = 14개 세부 화면 + 별도 항목 2026 Q3 스냅샷)** 로 화면을 분리하고, **상단 선택 기업 바 + 선택한 세부 화면 1개**만 렌더하도록 `src/api_v3/static/index.html` 을 단일 파일로 개편했다. History API(pushState/popstate)로 티커·필터·정렬·스크롤 복원과 `수치 클릭 → 원공시·검산` 직접 강조 이동을 구현했고, 4단계 세 시각·항목별 stale/미확인 표기와 4단계 검증 배지를 유지했다. Playwright 실제 브라우저로 PC 1280×800 · 좁은 PC 1024×768 · 모바일 390×844 세 뷰포트 전 항목을 통과했고(콘솔 에러 0 · 실패 요청 0 · 가로 넘침 0 · 수치 잘림 0), 고정 입력 25종목 **645개 값이 aaa935f 와 완전 동일**했다(차이 0건).

---

## 1. 구현 내용

### 1-1. 변경 파일

| 구분 | 파일 | 내용 |
|---|---|---|
| 수정 | `src/api_v3/static/index.html` | 단일 파일 UI 전면 개편(3,350여 줄): 메뉴·라우터·14+1 화면·운영 진단·선택 기업 바·세 시각/검증 배지·접근성·모바일 CSS |
| 수정 | `src/api_v3/app.py` | 읽기 전용 `GET /api/case-cards` 추가(단일 원본 `out/case_cards.json` 원문 반환, 없으면 404 `CASE_CARDS_NOT_FOUND`) · `/api` endpoints 목록에 추가. 점수·판정·DCF·데이터 로직 무변경 |
| 수정 | `tests/test_v3_3_deploy_ui.py` | 기존 UI 계약 단언 1건 갱신: `#fixed-banner` 제거(0단계 AM-01) 후 `#nav-group-discover`·`#menu-toggle`·`position: sticky`·`#fixed-banner` 부재 확인. BANNER 문구 보존 확인은 그대로 |
| 신규 | `tests/test_stage5_screen_reorg.py` | 정적 UI 계약·History 라우팅·정직성·보안 노출 금지·`/api/case-cards` 테스트 **18건** |
| 신규 | `scripts/stage5_verify_ui.py` | Playwright 3 뷰포트 실조작 검증 + fixture stale/미확인 검증 · 넘침/잘림/민감정보/콘솔/실패요청 자동 점검 · 스크린샷·report JSON 생성 |
| 신규 | `docs/reviews/stage5_ui_verification.md` | 이 보고서 |
| 신규 | `docs/reviews/stage5_inventory_mapping.md` | 0단계 인벤토리 122행 + AM-01~21 새 화면 배치·도달 가능 여부 대조표 |
| 신규 | `docs/reviews/stage5_before_after.md` | 25종목 고정 입력 불변 검증 결과 |
| 신규 | `docs/reviews/stage5_screenshots/*.png` | 커밋 증거 스크린샷 34장(PC·좁은 PC·모바일 핵심 화면 + fixture 상태) |
| 산출 | `out/stage5_before_scores.json`, `out/stage5_after_scores.json` | 25종목 불변 비교 덤프(기준 aaa935f ↔ stage5) |

**엔진 무변경 증거**: `git diff --name-only aaa935f -- src/screener_v3` → 출력 0줄. `src/screener_v3/*`(math_engine·data·edgar·market·freshness·service·watch·journal·config) 모두 기준 SHA 와 바이트 동일. 새 오픈소스·의존성 0개. `main` 병합·배포 없음.

### 1-2. 메뉴 및 화면 분리 (PC 좌측 고정 / 모바일 접는 드로어 — 이름·순서 동일)

| 구분 | 메뉴 | 세부 화면(정확한 이름) | 라우트 |
|---|---|---|---|
| 업무 | 기업 발굴 | **새 후보 찾기**(첫 화면·가장 prominent) | `#/discover/new` |
| 업무 | 기업 발굴 | 스캔 결과 | `#/discover/results` |
| 업무 | 기업 발굴 | 관심목록 | `#/discover/watchlist` |
| 업무 | 기업 분석 | 한눈에 보기 | `#/analysis/overview` |
| 업무 | 기업 분석 | 핵심 재무·연도별 추세 | `#/analysis/financials` |
| 업무 | 기업 분석 | 가격·차트 | `#/analysis/price` |
| 업무 | 기업 분석 | 원공시·검산 | `#/analysis/evidence` |
| 업무 | 기업 분석 | 반대 근거·다음 확인 | `#/analysis/counter` |
| 업무 | 판단 기록 | 저장한 투자 논지 | `#/journal/saved` |
| 업무 | 판단 기록 | 새 공시 이후 달라진 점 | `#/journal/changes` |
| 업무 | 판단 기록 | 과거 사례 2024 HD·LOW | `#/journal/case2024` |
| 업무 | 판단 기록(별도 항목·AM-19) | 2026 Q3 스냅샷 | `#/journal/q3-2026` |
| 보조 | 도움말 | 검증 등급 | `#/help/verification` |
| 보조 | 도움말 | 계산 규칙 | `#/help/calculations` |
| 보조 | 도움말 | 라이선스 | `#/help/license` |
| 비메뉴(운영자) | — | 운영 진단(14개 메뉴 밖·푸터 별도 진입·게이트) | `#/ops` |

- 메뉴 항목 = **14개 세부 화면 + 0단계 AM-19 확정 별도 항목(2026 Q3 스냅샷) = 15항목**. 도움말 3개는 `.nav-help` 로 시각 구분(상단 구분선·"보조 메뉴" 배지).
- **선택한 화면만 표시**: 단일 `#view` 컨테이너에 현재 라우트의 화면 1개만 렌더(긴 페이지 점프 목차·탭 패널 전환 없음). PC는 좌측 `#side-nav`(sticky, 236px) + 상단 선택 기업 바(`#company-bar`) + 우측 선택 화면. 모바일(≤900px)은 `#menu-toggle` ☰ 드로어(오프캔버스, `aria-expanded`·`aria-controls`, Esc/배경 클릭으로 닫힘, 메뉴 선택 시 자동 닫힘).
- **운영 진단**: 메뉴에 없고 푸터의 `운영 진단(운영자)` 링크로만 진입하는 게이트 화면(`운영 진단 열기` 버튼 후 표시). 표시 항목: `write_protection`·`edgar_identity.status`·`edgar_identity.warning`(연락처 원문 **비표시**)·보안 경고·schema·formula·Journal schema·Journal 경로(파일명만 마스킹, 전체 경로 비표시)·워치 `targets` JSON. 공개 화면에는 `EDGAR_IDENTITY` 연락처·서버 파일 경로를 전혀 출력하지 않는다(자동 검사: 이메일 패턴 0건, `/workspace`·`/home/` 0건).

### 1-3. 화면 규칙과 정직성

- **한눈에 보기 = ① 무슨 회사 ② 왜 후보/관찰 ③ 가격 판단 가능 여부 ④ 가장 큰 반론·다음 확인** 4개 블록만(`#overview-company`·`#overview-why`·`#overview-price`·`#overview-counter`). ③ 안에 세 시각 카드(`#three-clocks`, 가격·공시·계산·금리 보조)가 들어간다.
- **수치 클릭 → 원공시·검산 직접 이동 + 해당 항목 강조/포커스**: 총점·질/밸류 점수·안전마진·현재가·시총·OE 수익률·10년물 금리·가설 지표·TTM 수치·연도별 재무 수치가 `.metric-btn[data-metric-key]` 로 렌더되고, 클릭 시 `#/analysis/evidence?ticker=…&metric=…` 로 이동해 해당 `[data-evidence-metric]` 카드를 `.highlighted` 로 표시하고 포커스(`tabindex="-1"`·`focus()`·`scrollIntoView({block:"center"})`)한다. 연간 표 수치는 `annual_revenue` 등 연도별 공시 근거 카드로 연결한다.
- **연간 현금·TTM·현재가 연결 규칙(0단계 §4-6)**:
  - 연간/단일 공시: `financials.years` 각 연도의 `period_end`·`__filed` 표시. **`accn` 은 응답에 없으므로 N/A** 로 정직하게 표시(최신 분기 공시로 대체하지 않음).
  - TTM: `financials.ttm` 의 `basis_type`·`period_end`·`ttm_quarters`·`per_metric`(method·accn/form/filed)와 Owner Earnings(OCF TTM − CapEx TTM, evidence `source_lineage`)를 표시. 구성 분기 부족 시 `N/A(TTM 미완성)`.
  - 현재가·시총·10년물 금리: SEC 링크가 아니라 제공처 + `price_as_of`·`risk_free_as_of`·`risk_free_basis`·`risk_free_cross_check`(date·diff_bp·agrees) 표시.
  - DCF: 외부 입력 2(Owner Earnings TTM·10년물 금리) / 계산값 2(과거 OE CAGR·1단계 성장률) / 모델 설정 5 / `model`·`formula_version` 분리 + `미검증 가설 (백테스트 전)` 태그.
- **시각 분리·stale·미확인(4단계 설계 유지)**: `threeClocksCard`·`renderScreenClocks`·`freshBadges`·`stateBadge` 를 그대로 사용. 가격 거래/조회 시각, 공시 companyfacts/submissions, 계산(분석 6시간·스캔 30분), 금리 고시일을 서로 대체하지 않고, `freshness.badges[].text`(예: `가격 오래됨`·`공시 캐시 오래됨`·`계산 결과 오래됨`)를 서버가 준 항목에만 렌더한다. 시각 누락은 `가격 시각 미확인`·`계산 시각 미확인`(미확인 ≠ 오래됨), 날짜만 있는 `filed` 는 `제출 YYYY-MM-DD (시각 미제공)`.
- **티커 유지·뒤로 가기 복원**: 분석 헤더의 세부 탭(`.subtabs`)·좌측 메뉴 이동 시 `ticker`·`as_of` 를 유지. 스캔 결과에서 행을 열기 직전 필터·정렬·표시종목·스크롤·마지막 티커를 `history.replaceState`(resultsView)와 메모리에 저장하고, `popstate` 복원 시 같은 필터·정렬·스크롤·`.last-viewed` 행으로 되돌아온다. 행은 마우스 클릭 + 키보드 Enter/Space 로 열고(기존 마우스 전용 지적 반영), 「상세」 버튼으로 S-24 미표시 필드를 펼친다.
- **엄격 분리**: `2026 Q3 스냅샷`은 승인된 `docs/fy2026_q3_snapshot_2026-12-15.md` 의 10-Q XBRL 실측값(접수번호·기간·제출일·Q3 매출/영업이익/영업이익률·9M OCF/CapEx/FCF/희석주식수/주당 FCF·한계·ROIC 보류 사유)만 표시하고, 비교매출·거래건수/티켓·조정 EPS·연간 가이던스·종가·배수는 표시하지 않는다고 명시한다. `과거 사례 2024 HD·LOW`는 `out/case_cards.json`(단일 원본, `/api/case-cards` 로 그대로 제공)만 소비하며 A(2023-04-28)→B(2024-04-30) 동결·현재 판정 아님·2026 Q3/현재 판정과 분리 배너를 표시한다. 현재 판정(일반 종목 분석) 화면과 섞지 않는다.
- **미연결·미확인·N/A 정직 표시**: 관심목록(서버 API 없음 — 미연결 N/A, Journal 저장 종목은 "관심목록이 아니라 참고"로 별도 표시), 임의 종목 발굴(API 없음 — 미연결), 가격 이력·캔들 차트(이력 데이터·엔드포인트 없음, 차트 라이브러리 미도입 — 미연결 N/A), 일반 종목의 `strongest_counterargument`·`next_quarter_checks`(API 응답에 없음 — N/A, HD·LOW 2024 사례 카드에만 있음), 연도별 `accn`(응답에 없음 — N/A), 현재 대조 수치의 출처·검증(응답에 없음 — N/A), 자체 라이선스(LICENSE 파일 없음 — 미정(확인 불가)).

---

## 2. pytest 실행 결과 (기존 + 신규 전체)

```text
$ python3 -m pytest -q
...
2 failed, 440 passed, 4 warnings in 5.37s
```

- **신규** `tests/test_stage5_screen_reorg.py`: `18 passed in 0.23s`
- 실패 2건은 **기준 SHA(aaa935f)에서도 그대로 실패하던 환경 의존 실데이터 테스트**다:
  - `tests/test_v3_as_of.py::test_real_data_as_of_2024_04_30_excludes_later_filings[HD]`
  - `tests/test_v3_as_of.py::test_real_data_as_of_2024_04_30_excludes_later_filings[LOW]`
  - 사유: 이 샌드박스는 `data.sec.gov` 직접 호출이 막혀 `edgar.resolve_ticker()` 가 `None` 을 돌려줌(네트워크 0 회귀 아님).
  - 기준선 확인: `base_aaa935f` worktree 에서 같은 실행 → **2 failed, 422 passed** (동일 두 테스트). 5단계 후는 422+18=440 passed, 같은 2 failed.
- 기존 UI 계약 테스트 중 1건(`test_v3_3_deploy_ui.py::test_root_serves_dashboard_html`)만 5단계 승인 설계에 맞춰 단언을 갱신했다(전역 `#fixed-banner` 제거 → 메뉴 셸·sticky·배너 부재 확인, BANNER 문구 존재는 유지). 나머지 기존 UI·보안·P0 테스트(`journal-token`·`journal-write-mode`·`WRITE_READ_ONLY`·`WRITE_AUTH_REQUIRED`·`값 있음·미검증`·`verificationBadge`·`localStorage`/`sessionStorage` 0건·`<script src=`/`cdn.` 0건 등)는 **수정 없이 통과**했다.

---

## 3. Playwright 실제 브라우저 검증 (3 뷰포트)

실행(피클 · 2026-12-18 KST):

```bash
LD_LIBRARY_PATH=/workspace/tooling/chrome-deps/usr/lib/x86_64-linux-gnu TMPDIR=/workspace/tmp \
python3 scripts/stage5_verify_ui.py \
    --out-dir /workspace/downloads/stage5_ui_screenshots \
    --docs-dir docs/reviews/stage5_screenshots
```

- 서버: `scripts/stage4_demo_server.py` (둘 다 실제 엔진 경로)
  - **frozen**: 3단계 고정 입력 25종목 오프라인 재생(`stage3-frozen-inputs-238ca5d.zip`, 2026-12-16 종가, 네트워크 0) — 쓰기 토큰 `stage5-verify-token`, 임시 Journal 경로
  - **fixture**: 상태별 가상 고정 입력(TEST_FIXTURE, 실제 시세·공시 아님) — stale/미확인 확인 전용
- 브라우저: headless Chromium(Playwright), 뷰포트 **PC 1280×800 · 좁은 PC 1024×768 · 모바일 390×844**
- 원본 결과: `/workspace/downloads/stage5_ui_screenshots/stage5_ui_report.json` (`"ok": true`, 65개 파일 = 스크린샷 64장 + `stage5_ui_report.json` 1개), 커밋 증거 스크린샷 34장은 `docs/reviews/stage5_screenshots/`

### 3-1. 항목별 결과 (3 뷰포트 모두) — **전부 통과**

| # | 검증 항목 | PC 1280×800 | 좁은 PC 1024×768 | 모바일 390×844 | 증거 |
|---|---|---|---|---|---|
| ① | `새 후보 찾기` → `#screen-load` 스캔(25행) → 후보 선택 → `기업 분석 > 한눈에 보기` 진입(4블록·티커 유지) | 통과 · ADM · blocks [1,1,1,1] | 통과 · 동일 | 통과 · 동일(드로어 닫힘) | `pc_1280_analysis_overview.png` · `mobile_390_analysis_overview.png` · `stage5_ui_report.json` |
| ② | 뒤로 가기(브라우저 `go_back` ×3) 시 **필터·정렬·스크롤·마지막 티커 복원** | 통과 · 필터 `HOLD` · 정렬 `ticker` · 스크롤 132→132 · last-viewed `ADM` | 통과 · 스크롤 327→327 · 동일 | 통과 · 스크롤 797→797 · 동일 | `stage5_ui_report.json` `flow2_back_restore` |
| ③ | 수치 클릭 → `원공시·검산` 직접 이동(해당 항목 강조+포커스) — ㉠ 한눈에 보기 총점 → `total_score` 계보 카드, ㉡ 핵심 재무 TTM 매출 → `revenue` evidence 카드 | 통과 · highlight 1 · focused 일치 · 해시 `metric=` · 화면 안 스크롤 | 통과 · 동일 | 통과 · 동일 | `pc_1280_analysis_evidence.png` · `stage5_ui_report.json` `flow3_*` |
| ③b | 기업 분석 내 탭 이동 시 티커 유지 | 통과(`ticker=ADM` 유지) | 통과 | 통과 | `stage5_ui_report.json` `ticker_preserved_across_tabs` |
| ④ | 판단 기록 저장(POST /api/journal, 토큰 모드) → 목록 행 클릭 → 상세 재열람(entry_id·메모·티커) | 통과 · 저장됨 · `jrn_…_ADM_1848e2` | 통과 · `…_fdb09f` | 통과 · `…_366b70` | `pc_1280_journal_saved.png` · `mobile_390_journal_saved.png` · `stage5_ui_report.json` `flow4_*` |
| ⑤ | 가격·공시·계산 시각 분리 및 `stale`/`미확인` 표시 유지(fixture) | 통과 | — (대표 2뷰포트) | 통과 | `pc_1280_fixture_results_states.png` · `pc_1280_fixture_overview_oldpx.png` · `…_nopx.png` · `…_stalec.png` · `pc_1280_fixture_price_dcf.png` |
| ⑥ | 가로 넘침(`scrollWidth-innerWidth > 1`) **0건** · 잘림(badge·clock·ts·kv·metric-btn·h1·h2·footer·td.num 등) **0건** — 15개 메뉴 화면 + 운영 진단 = 16화면×3뷰포트 | **0 / 0** | **0 / 0** | **0 / 0** | `stage5_ui_report.json` `menu_sweep`(16행씩) |
| ⑦ | 콘솔 에러·pageerror·실패 요청·HTTP≥400 **0건** (3 뷰포트 + fixture) | **0** | **0** | **0** | `stage5_ui_report.json` `console_errors: []` |
| — | 공개 화면 민감정보(이메일 패턴·`/workspace`·`/home/`) 0건 · 운영 진단에도 이메일 원문/전체 경로 없음 | 0건 | 0건 | 0건 | `stage5_ui_report.json` `sensitive: []` |
| — | PC 좌측 고정 메뉴 보임·토글 숨김 / 모바일 토글 보임·드로어 열림·Esc 닫힘·메뉴 링크 잘림 0 | PC 통과 | PC 통과 | 드로어 통과 | `mobile_390_menu_open.png` · `stage5_ui_report.json` |
| — | 메뉴 이름·순서: 3 뷰포트 모두 `[새 후보 찾기, 스캔 결과, 관심목록, 한눈에 보기, 핵심 재무·연도별 추세, 가격·차트, 원공시·검산, 반대 근거·다음 확인, 저장한 투자 논지, 새 공시 이후 달라진 점, 과거 사례 2024 HD·LOW, 2026 Q3 스냅샷, 검증 등급, 계산 규칙, 라이선스]` | 일치 | 일치 | 일치 | `stage5_ui_report.json` `menu_labels_order` |
| — | 스캔 결과 행 「상세」 확장(S-24 미표시 필드 — ROE·OPM·GP/A·핵심 입력 결측·판정 사유 코드) | 통과 | 통과 | 통과 | `stage5_ui_report.json` `s24_row_detail_expand` |
| — | 운영 진단 게이트(`운영 진단 열기`) → `edgar_identity.status`·파일명 마스킹 경로 표시, 이메일/전체경로 없음 | 통과 | 통과 | 통과 | `pc_1280_ops.png` |
| — | fixture DCF ok(FRESH) 가격·차트: DCF 내재가치·외부 입력 2개·계산값 2개·모델 설정 5개·시나리오·`미검증 가설` 태그·`가격 이력·캔들 차트 — 미연결(N/A)` | 통과 | — | — | `pc_1280_fixture_price_dcf.png` |

### 3-2. 메뉴 화면별 넘침·잘림 0건 요약 (3 뷰포트 공통)

15개 메뉴 화면(`discover/new`, `discover/results`, `discover/watchlist`, `analysis/overview`, `analysis/financials`, `analysis/price`, `analysis/evidence`, `analysis/counter`, `journal/saved`, `journal/changes`, `journal/case2024`, `journal/q3-2026`, `help/verification`, `help/calculations`, `help/license`) + `ops` — 각 화면마다 실제 메뉴 클릭(모바일은 드로어 열어 클릭)으로 이동해 `scrollWidth - innerWidth ≤ 1`, 잘린 요소 0, `td.num`/`th.num` 셀 잘림 0, 페이지 이메일·경로 0, 제목(h1) 일치를 검사했다. 표는 `.table-wrap` 가로 스크롤을 유지하되(4단계와 동일 설계) 셀 자체에서 수치가 잘리지 않는다.

### 3-3. fixture 상태별 `stale`/`미확인` 결과 (PC·모바일 동일)

| 티커(TEST_FIXTURE) | 세 시각 카드에 붙은 배지 | 가격 카드 main | 다른 카드 오염 |
|---|---|---|---|
| FRESH | 없음 | `가격 2026-12-17 16:00 ET (지연/종가)` | — |
| OLDPX | `가격 오래됨` (1번 가격 카드에만) | `가격 2026-12-07 16:00 ET (지연/종가)` | 없음 |
| NOPX | `가격 시각 미확인` (1번 카드에만) | `가격 시각 미확인` | 없음 |
| OLDFL | `공시 캐시 오래됨` (2번 공시 카드에만) | 정상 시각 | 없음 |
| STALEC | `계산 결과 오래됨` (3번 계산 카드에만) | 정상 시각 | 없음 |

스캔 결과 표·요약 카드에서도 `가격 오래됨`·`가격 시각 미확인`·`공시 캐시 오래됨`·`계산 결과 오래됨` 이 해당 칸에만 렌더됨을 확인했다(`pc_1280_fixture_results_states.png`, `mobile_390_fixture_results_states.png`).

---

## 4. 고정 입력 25종목 불변 검증

전체 표는 [stage5_before_after.md](stage5_before_after.md), 덤프는 `out/stage5_before_scores.json`·`out/stage5_after_scores.json`.

```text
(기준 aaa935f)  python3 scripts/stage4_replay_compare.py --bundle .../stage3-frozen-inputs-238ca5d.zip \
                    --src /workspace/work/stage5_ui_reorg/base_aaa935f/src --out out/stage5_before_scores.json
(브랜치)        python3 scripts/stage4_replay_compare.py --bundle .../stage3-frozen-inputs-238ca5d.zip \
                    --src src --out out/stage5_after_scores.json --baseline out/stage5_before_scores.json
```

```text
analyze: 25종목 · 예: [('KO', 'HOLD', None), ('PEP', 'FAIL', None), ('MNST', 'HOLD', None)]
{"tickers": 25, "fields_checked": 645, "identical": true}
analyze 차이 0건 · screen 차이 0건
```

- 25종목 · 비교 필드 **645개**(라벨·총점·질/밸류 점수·안전마진·사유/경고 코드·게이트·해자 구성 점수·DCF 상태/내재가치/안전마진·시총·가격·EV/EBIT·OE 수익률·ROIC·ROE + 스캔 25행 순위) + 가상 고정 fixture 5종 — **차이 0건**.
- 25종목의 `total_score`·DCF 가 `None`/`unavailable` 인 것은 aaa935f 와 동일한 기존 동작(1986 OE 공시 근거 없음 → `OE_UNVERIFIED`, HOLD)이며 바뀌지 않았다.
- 엔진 소스 무변경: `git diff --name-only aaa935f -- src/screener_v3` → 0파일.

---

## 5. 0단계 인벤토리 122행 + AM-01~21 대조

전체 표: [stage5_inventory_mapping.md](stage5_inventory_mapping.md)

- **122개 문서 행**(G 9 · S 24 · A 67 · J 22 = 122) 전부에 새 화면 배치·처리·도달 확인 방법을 기록했다. 0단계 5분류 중 **미표시 2행(S-24 스캔 미표시 필드, J-15 Journal 저장·미표시 필드)은 화면에 표시하도록 보강**했고(Playwright 실조작 확인), 내부 동작 8행(G-06~G-09, A-33a~d)은 동작·도움말 정의로 유지·통합했다.
- **AM-01~21: 통과 21 · 실패 0.** 전 항목이 0단계 최종 위치대로 배치됐다(AM-01 전역 배너 제거→도움말>계산 규칙+가격·차트 DCF 태그+푸터 1줄, AM-03 헤더 최소+운영 진단, AM-19 판단 기록>2026 Q3 스냅샷 분리, AM-20 운영 진단, AM-21 라이선스 자체 "미정(확인 불가)").
- 대조표 범례대로 101행은 3 뷰포트 화면 도달 + 코드확인, 15행은 코드·응답 원문확인, 조건부/원문 인용/워치 관련 8행은 확인 범위를 낮춰 표기하고 사유를 §7 에 적었다.

---

## 6. 화면 증거 경로

- **전체 스크린샷·report**: `/workspace/downloads/stage5_ui_screenshots/` (65개 파일, `stage5_ui_report.json` 포함) — 보고 시 메인 에이전트가 경로 전달
- **커밋 증거(34장)**: `docs/reviews/stage5_screenshots/`
  - PC 1280: `pc_1280_discover_new.png` · `pc_1280_discover_results.png` · `pc_1280_analysis_overview.png` · `pc_1280_analysis_financials.png` · `pc_1280_analysis_price.png` · `pc_1280_analysis_evidence.png` · `pc_1280_analysis_counter.png` · `pc_1280_journal_saved.png` · `pc_1280_journal_changes.png` · `pc_1280_journal_case2024.png` · `pc_1280_journal_q3-2026.png` · `pc_1280_help_verification.png` · `pc_1280_help_calculations.png` · `pc_1280_help_license.png` · `pc_1280_ops.png`
  - 좁은 PC 1024: `narrow_1024_discover_results.png` · `narrow_1024_analysis_overview.png` · `narrow_1024_analysis_evidence.png` · `narrow_1024_journal_case2024.png`
  - 모바일 390: `mobile_390_discover_new.png` · `mobile_390_menu_open.png` · `mobile_390_discover_results.png` · `mobile_390_analysis_overview.png` · `mobile_390_analysis_financials.png` · `mobile_390_analysis_evidence.png` · `mobile_390_journal_saved.png` · `mobile_390_journal_case2024.png` · `mobile_390_journal_q3-2026.png`
  - fixture 상태: `pc_1280_fixture_results_states.png` · `mobile_390_fixture_results_states.png` · `pc_1280_fixture_overview_oldpx.png` · `pc_1280_fixture_overview_nopx.png` · `pc_1280_fixture_overview_stalec.png` · `pc_1280_fixture_price_dcf.png`

---

## 7. 미검증·한계 (사유·영향)

1. **`/api/sources/{ticker}` 원문 인용 실제 호출(A-56~A-58)** — 사유: 이 샌드박스는 SEC 직접 호출이 403이고 frozen 번들에도 submissions/원문 HTML 응답이 없어 frozen 서버에서 호출하면 `UPSTREAM_FAILED`(502)다. 영향: 버튼·상태·인용 카드 렌더 경로는 코드 원문으로만 확인했고 실제 인용문이 붙은 화면은 미검증(4단계부터 동일한 환경 제약). 다음 확인 지점: SEC 접근 가능 환경에서 `원문 인용 보기` 1회 클릭.
2. **조건 발화 워치 실행 UI(J-17~J-20)** — 사유: 자동 검증은 워치를 실행하지 않았다(frozen 번들의 `market.fetch_price` URL 이 기록에 없어 `OfflineURLError`→500, fixture 서버에서 `GET /api/watch/check` 수동 스모크는 200·summary 확인). 영향: 워치 결과 표·칩의 실제 데이터 렌더는 코드 원문확인, 결과 표의 `baseline_source` 구분·`price_as_of`·`latest_filed`·`accession` 표시 코드는 구현돼 있으나 실브라우저 렌더 미검증. 다음 확인 지점: 실네트워크 서버에서 Journal 저장 후 워치 실행.
3. **실패 종목 상세(S-23)·빈 상태(S-22·J-06·J-21)** — 사유: frozen 25종목 스캔 실패 0·Journal 저장 있음 상태로만 실조작. 영향: 조건부 상태의 렌더 경로는 코드 원문확인.
4. **SEC 공시 링크(`secFilingUrl(cik, accn)`) 실제 HTTP 200** — 사유: SEC 403 으로 링크 대상을 열지 못함. 영향: 표준 SEC filing-index URL 규칙으로 조립하며 코드 원문확인. 다음 확인 지점: SEC 접근 가능 환경에서 접수번호 링크 클릭.
5. **실기기·다른 브라우저** — 사유: Playwright Chromium 3 뷰포트만 실행. 영향: 실제 iOS/Android 기기·Safari/Firefox 미검증.
6. **레거시 `scripts/run_v3_3_ui_render_check.js`** — 구 탭 DOM(`nav.tabs`·`#panel-*`)을 대상으로 하는 v3.3 검사 스크립트로, 5단계 화면 개편으로 대상 DOM 이 바뀌어 갱신하지 않았고 이 환경엔 node 도 없다(4단계 문서와 동일). 영향: pytest·새 Playwright 검증이 대체한다. 다음 확인 지점: node 있는 환경에서 정리 여부 결정.
7. **운영 진단 접근 제한** — 사유: `#/ops` 게이트는 UI 확인 버튼일 뿐 실제 인증은 없다(서버에 운영자 인증 없음). 영향: 공개 배포 시 리버스 프록시 등 접근 제한 필요(화면에도 "미구현·N/A"로 표기). 연락처 원문·전체 경로는 이 화면에서도 표시하지 않는다.
8. **뮤즈 설계·Dot 독립 검수·준서 승인** — 이 문서의 통과는 피클 자체 점검 기준이며, Dot 독립 검수와 최종 승인은 아직이다.

---

## 8. 재현

```bash
# 저장소 루트(브랜치 stage5/screen-reorg)
python3 -m pytest -q
python3 -m pytest tests/test_stage5_screen_reorg.py -q

# 25종목 불변(기준 aaa935f worktree 가 있는 경우)
python3 scripts/stage4_replay_compare.py --bundle /workspace/downloads/stage3-frozen-inputs-238ca5d.zip \
    --src /workspace/work/stage5_ui_reorg/base_aaa935f/src --out out/stage5_before_scores.json
python3 scripts/stage4_replay_compare.py --bundle /workspace/downloads/stage3-frozen-inputs-238ca5d.zip \
    --src src --out out/stage5_after_scores.json --baseline out/stage5_before_scores.json

# Playwright 3 뷰포트 + fixture
LD_LIBRARY_PATH=/workspace/tooling/chrome-deps/usr/lib/x86_64-linux-gnu TMPDIR=/workspace/tmp \
python3 scripts/stage5_verify_ui.py \
    --bundle /workspace/downloads/stage3-frozen-inputs-238ca5d.zip \
    --out-dir /workspace/downloads/stage5_ui_screenshots \
    --docs-dir docs/reviews/stage5_screenshots
```

---

## 9. 커밋·고정 링크 (확인 시각 2026-12-18 KST)

| 항목 | 값 |
|---|---|
| 기준 SHA(승인된 4단계) | `aaa935f250e68f32e622fc5a23a43d6c764dd2e0` |
| 브랜치 | `stage5/screen-reorg` (기준 SHA 에서 생성) |
| 구현·검증 증거 커밋 | `6f06a757df002ec37f2f5c7a05d7d96c43492f15` (부모 = `aaa935f` 확인) |
| 이 문서의 최종 갱신 | 위 커밋 뒤의 문서 전용 커밋(브랜치 최신, 보고 본문에 최종 SHA 기재) |

아래는 구현·검증 증거 커밋 `6f06a757df002ec37f2f5c7a05d7d96c43492f15` 기준 고정 링크이며 `curl -L` 로 raw·blob 모두 **HTTP 200** 을 확인했다(최종 문서 커밋에서도 내용 동일).

| 파일 | blob | raw |
|---|---|---|
| `docs/reviews/stage5_ui_verification.md` | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/6f06a757df002ec37f2f5c7a05d7d96c43492f15/docs/reviews/stage5_ui_verification.md) | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/6f06a757df002ec37f2f5c7a05d7d96c43492f15/docs/reviews/stage5_ui_verification.md) |
| `docs/reviews/stage5_inventory_mapping.md` | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/6f06a757df002ec37f2f5c7a05d7d96c43492f15/docs/reviews/stage5_inventory_mapping.md) | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/6f06a757df002ec37f2f5c7a05d7d96c43492f15/docs/reviews/stage5_inventory_mapping.md) |
| `docs/reviews/stage5_before_after.md` | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/6f06a757df002ec37f2f5c7a05d7d96c43492f15/docs/reviews/stage5_before_after.md) | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/6f06a757df002ec37f2f5c7a05d7d96c43492f15/docs/reviews/stage5_before_after.md) |
| `src/api_v3/static/index.html` | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/6f06a757df002ec37f2f5c7a05d7d96c43492f15/src/api_v3/static/index.html) | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/6f06a757df002ec37f2f5c7a05d7d96c43492f15/src/api_v3/static/index.html) |
| `src/api_v3/app.py` | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/6f06a757df002ec37f2f5c7a05d7d96c43492f15/src/api_v3/app.py) | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/6f06a757df002ec37f2f5c7a05d7d96c43492f15/src/api_v3/app.py) |
| `tests/test_stage5_screen_reorg.py` | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/6f06a757df002ec37f2f5c7a05d7d96c43492f15/tests/test_stage5_screen_reorg.py) | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/6f06a757df002ec37f2f5c7a05d7d96c43492f15/tests/test_stage5_screen_reorg.py) |
| `scripts/stage5_verify_ui.py` | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/6f06a757df002ec37f2f5c7a05d7d96c43492f15/scripts/stage5_verify_ui.py) | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/6f06a757df002ec37f2f5c7a05d7d96c43492f15/scripts/stage5_verify_ui.py) |
| `docs/reviews/stage5_screenshots/pc_1280_analysis_overview.png` | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/6f06a757df002ec37f2f5c7a05d7d96c43492f15/docs/reviews/stage5_screenshots/pc_1280_analysis_overview.png) | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/6f06a757df002ec37f2f5c7a05d7d96c43492f15/docs/reviews/stage5_screenshots/pc_1280_analysis_overview.png) |
| `docs/reviews/stage5_screenshots/mobile_390_menu_open.png` | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/6f06a757df002ec37f2f5c7a05d7d96c43492f15/docs/reviews/stage5_screenshots/mobile_390_menu_open.png) | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/6f06a757df002ec37f2f5c7a05d7d96c43492f15/docs/reviews/stage5_screenshots/mobile_390_menu_open.png) |
| `docs/reviews/stage5_screenshots/pc_1280_ops.png` | [blob](https://github.com/bakbakmouse-pixel/philosophy-stock-screener/blob/6f06a757df002ec37f2f5c7a05d7d96c43492f15/docs/reviews/stage5_screenshots/pc_1280_ops.png) | [raw](https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/6f06a757df002ec37f2f5c7a05d7d96c43492f15/docs/reviews/stage5_screenshots/pc_1280_ops.png) |


---

## 10. Dot 지적 3건 수정과 회귀 검증 (기준 SHA `00dc31ae11dd4adda7a3fee0a558e88bb72f05f2`)

5단계 승인본 위에서 Dot 지적 3가지만 수정했다. **메뉴·뒤로가기·판단 기록·엔진(`src/screener_v3/*`)·`app.py`·`main`은 건드리지 않았다**(`git diff --name-only 00dc31a -- src/screener_v3` → 0파일, `src/api_v3/app.py` 0줄).

### 10-1. 수정 내용

| # | 지적 | 수정 | 위치 |
|---|---|---|---|
| ① | 연간 수치 클릭이 지표만 넘겨 연도 행을 못 짚음 | 연간 셀에 `data-metric-year`(회계연도)를 함께 싣고 `#/analysis/evidence?…&metric=…&fy=YYYY-MM-DD` 로 이동 → `highlightMetric(metric, fy)` 가 `[data-evidence-row="<metric>\|<fy>"]` **행 하나만** `.highlighted` + `scrollIntoView({block:"center"})` + 포커스. 연도 행이 없으면 다른 행으로 대신 가지 않고 "해당 연도 행 없음(N/A)"만 남긴다 | `index.html` `annualMetricBtn`·`annualCellHtml`·`highlightMetric`·`openEvidenceMetric`, CSS `tr.annual-row`/`tr.highlighted` |
| ① | 연간 값의 `accn` 이 없는데 최신 분기·TTM 공시를 대신 붙임 | 연간 공시 칸은 응답의 **값-출처 쌍**(`{field}__accn`·`{field}__form`·`{field}__period_end`)만 본다(`annualAccnState`). 접수번호 없음 / 기간 불일치 / 서식이 연간 공시(10-K·10-K/A) 아님 → `원공시 미확인 · 내렸음` 배지 + 사유, 링크 없음. **최신 분기·TTM·일반 SEC 목록 URL 로 대체하는 경로 자체가 없다** | 〃 |
| ① | 연간 현금과 제외된 분기 현금 값이 같은 엔진 사례 | 연간 현금은 위 같은 규칙(연간 공시·기간 일치 필요)으로 판정하고, evidence `cash` 카드는 응답 `lineage_status=incomplete` 또는 `source_basis=unidentified` 이면 `cashDowngrade` 로 accn 링크·검증 배지를 내린다 | `index.html` `annualAccnState`·`evidenceCardHtml` |
| ② | 미인증 `#/ops` 진입 | 공개 화면(메뉴·푸터)에서 진입 링크·`.footer-ops` CSS 삭제, `state.opsUnlocked`·`#ops-unlock` 게이트 해제 버튼·`#ops-refresh` 핸들러 삭제. `#/ops` 는 주소로 직접 들어와도 **차단 안내(`#ops-gate`)만** 렌더(상태 카드·서버 정보·Journal 경로·워치 JSON·identity 렌더 코드 0). 승인 범위 밖 인증 시스템은 구현하지 않았다 | 〃 `renderOps`·`attachScreenHandlers` |
| ③ | `OCF−CapEx` 를 `FCF`/`Owner Earnings` 로 표기 | 연간 표·TTM·DCF 입력·증거·가설·스캔 열·Q3 스냅샷·도움말에서 `OCF−CapEx` 를 **`FCF 대리지표`** 로 표기. **공시 근거를 갖춘 `Owner Earnings`**(응답 `financials.derived[].oe_1986`, 유지 CapEx·유지 운전자본 근거 필요, 없으면 N/A)를 별도 행으로 분리하고, **`DCF 입력`**(`owner_earnings_ttm` = OCF TTM − CapEx TTM)을 화면 문구에서 명시적으로 구분. 저장 데이터·수식·판정 변경 0줄 | 〃 (라벨·문구만) |

### 10-2. pytest (전체)

```text
$ python3 -m pytest tests/test_stage5_screen_reorg.py -q
22 passed in 0.51s          # 기존 18 + 이번 회귀 4

$ python3 -m pytest -q
2 failed, 444 passed, 4 warnings in 4.37s
```

- 실패 2건은 기준 SHA(00dc31a)와 같은 **환경 의존 실데이터 테스트**다(`tests/test_v3_as_of.py::…[HD]`·`[LOW]`, 사유: 샌드박스에서 `data.sec.gov` 차단 → `edgar.resolve_ticker()` None). 440 → 444 passed(신규 4건).
- 신규 회귀: `test_annual_value_click_carries_metric_and_fiscal_year_to_evidence_row`, `test_annual_accn_link_only_from_response_annual_filing_or_dropped`, `test_ops_route_shows_only_block_notice_without_operator_auth`, `test_fcf_proxy_owner_earnings_and_dcf_input_are_distinguished`. 기존 계약 중 운영 진단 게이트·푸터 링크를 고정하던 단언 3건은 이번 지적에 맞게 갱신했다.

### 10-3. Playwright 실조작 회귀 (`scripts/stage5_verify_ui.py` 갱신, 2026-12-18 실행)

```bash
LD_LIBRARY_PATH=/workspace/tooling/chrome-deps/usr/lib/x86_64-linux-gnu TMPDIR=/workspace/tmp \
python3 scripts/stage5_verify_ui.py \
    --out-dir /workspace/downloads/stage5_ui_screenshots_v2 --docs-dir docs/reviews/stage5_screenshots
# 결과: {"ok": true} · 파일 70개(스크린샷 69 + report 1) · 커밋 증거 39장 복사
```

| 검증 | 결과(실측) | 증거 |
|---|---|---|
| ① 서로 다른 연도 2개 클릭 | ADM · 연간 OCF `2016-12-31`/`2025-12-31` 클릭 → 각각 해시 `metric=annual_ocf&fy=…`, `.highlighted` 1개, 포커스 `annual_ocf\|2016-12-31` / `annual_ocf\|2025-12-31`, 두 해시안 다른 행, 두 행 모두 `원공시 미확인 · 내렸음` + **행 내 `<a>` 0개** | `dotfix_annual_ocf_2016-12-31.png` · report `dot_fixes.checks.annual_click_year_rows` |
| ①b 연간·제외된 분기 현금 동일값 사례(KDP) | **내림**: FY2017-09-30 현금 66,000,000 — 그 날짜 잔액의 유일한 사실 행이 10-Q(`0001418135-17-000047`, filed 2017-10-25) → `원공시 미확인 · 내렸음`(사유 `출처 서식 10-Q — 연간 공시(10-K) 아님`), 링크 0. **유지**: FY2017-12-31 현금 90,000,000 — 같은 값이 10-Q(`0001418135-18-000035`)에도 있으나 응답이 채택한 쌍이 10-K(`0001418135-19-000007`, filed 2019-02-28) → 링크 + `공시 연결`. 연간 현금 카드 링크 수 9 = 연간(10-K) 출처 연도 수 | `dotfix_annual_cash_kdp_2017-09-30.png` · report `dot_fixes.checks.annual_cash_source_case` |
| ② 공개 화면 `#/ops` 링크 0건 & 직접 진입 | 3 뷰포트 메뉴 스윕 + 새 후보 찾기·한눈에 보기·계산 규칙에서 `href` 에 ops 0건, `#/ops` 직접 진입 시 `#ops-gate` 차단 안내만(`운영자 인증 필요`·`접근 차단`), `edgar_identity`·`write_protection`·`schema_version`·`server_time`·`ops-unlock`·`ops-refresh` **렌더 0** | `pc_1280_ops.png` · `dotfix_ops_gate.png` · report `ops_no_public_link`/`ops_direct_entry_blocked`/`ops_unauthenticated` |
| ③ FCF 대리지표·OE·DCF 입력 구분 | 핵심 재무: `FCF 대리지표 (OCF − CapEx)`, `Owner Earnings (공시 근거)`, `DCF 입력`, `OCF TTM − CapEx TTM(1986 Owner Earnings 아님)` 표시, `Owner Earnings(TTM)`·`Owner Earnings (OCF−CapEx)` **0건**. 가격·차트: `FCF 대리지표 수익률`/`스프레드`(OE 약어 0건). DCF 계산 fixture(FRESH): `DCF 입력 — FCF 대리지표 TTM(OCF TTM − CapEx TTM)` | `dotfix_fcf_proxy_labels.png` · `dotfix_dcf_input_label.png` · report `fcf_proxy_vs_owner_earnings` |
| 회귀 없음(3 뷰포트) | PC 1280 / 좁은 PC 1024 / 모바일 390 모두 `ok: true` · 콘솔 에러 0 · 실패 요청 0 · 가로 넘침 0 · 잘림 0 · 민감정보 0, 메뉴 스윕 16화면×3뷰포트 `overflow_x` 최대 0 | report `viewports.*` |
| 메뉴·뒤로가기·판단 기록·stale/미확인 유지 | `flow1`·`flow2`(필터 HOLD·정렬 ticker·스크롤 복원·last-viewed)·`flow4`(저장→재열람)·fixture 상태 배지 전부 통과(기존 항목 그대로) | report `viewports.*.checks`, `fixture` |
| 25종목 불변 | `scripts/stage4_replay_compare.py --baseline out/stage5_after_scores.json` → `{"tickers": 25, "fields_checked": 645, "identical": true}`, analyze/screen 차이 0건 | `out/stage5_dotfix_after_scores.json` |

### 10-4. 엔진 한계·버그로 별도 기록한 것 (이번에 엔진은 고치지 않음)

1. **연간 손익·현금흐름의 공시 접수번호가 응답에 없다** — `src/screener_v3/data.py` 연차 레코드는 흐름(flow) 필드에 `{name}__filed` 만 남기고(241–245행), `{name}__accn`·`{name}__form` 은 잔액(instant) 필드에만 남긴다(246–256행). 그래서 매출·영업이익·순이익·OCF·CapEx 의 연간 값은 원공시를 특정할 수 없다 → 화면은 `원공시 미확인` 으로 두고 TTM·최신 분기로 대체하지 않는다.
2. **회계연도 변경 구간에서 연간 값의 출처가 분기 공시가 된다** — `data.py:_instant_at`(22–34행)은 기간 말 **날짜만** 맞춘다. KDP 는 회계연도가 9월→12월로 바뀌어 FY2017-09-30 잔액의 사실 행이 10-Q 하나뿐이고, 연간 시계열의 그 해 현금 값(66,000,000)의 출처가 10-Q(`0001418135-17-000047`)가 된다. 2단계 §10-2 의 "같은 날 10-K 행 우선" 규칙은 10-K 행이 있을 때만 작동한다. 값·점수는 바뀌지 않지만 **연간 값에 분기 접수번호가 붙는 계보 한계**이므로 화면에서 링크·배지를 내렸다.
3. **같은 기간 값 재작성** — KDP FY2017-12-31 현금은 2018-02-14 10-K `61,000,000` → 2019-02-28 10-K `90,000,000` 로 재작성됐고, 같은 90,000,000 이 10-Q(`0001418135-18-000035`, 2018-11-08)에도 실려 있다. 엔진은 2단계 §10-2 규칙대로 **최신 값 + 그 공시(10-K `19-000007`)** 쌍을 채택하며, 화면은 그 쌍을 그대로 표시한다(임의 판단 없음).
4. **evidence `cash` 의 연간 대체 경로는 이번 번들에서 관측되지 않았다** — 25종목 중 24종목이 `source_basis=latest_balance_sheet_snapshot`(10-Q), TSN·HRL 만 10-K(`annual`)이며 전부 `lineage_status=same_filing` 이다. `annual_fiscal_year_end_fallback`·`unidentified`·`incomplete` 경로의 내림 표시는 코드 원문확인만 했고 실브라우저 관측은 **미검증**(다음 확인 지점: 분기 현금이 없고 연간 현금으로 대체되는 입력에서 `#/analysis/evidence` 확인).

이 절은 앞선 §1-3(연간 `accn` 은 N/A 고정)과 §7-7(운영 진단 게이트는 UI 확인 버튼) 설명을 대체한다.

### 10-5. 미검증

1. **SEC 공시 링크 실제 HTTP 200** — 이 샌드박스는 `www.sec.gov` 접근이 차단(403)이라 링크 대상 문서를 열지 못했다. 링크는 표준 filing-index URL 규칙(`secFilingUrl(cik, accn)`)으로 조립하며 코드·DOM 확인까지다.
2. **실기기·다른 브라우저** — Playwright Chromium 3 뷰포트만 실행(iOS/Android 실기기, Safari·Firefox 미검증).
3. 위 10-4-4 의 `annual_fiscal_year_end_fallback`/`unidentified` 내림 경로(코드 원문확인).

### 10-6. 수정 커밋·고정 링크

| 항목 | 값 |
|---|---|
| 기준 SHA | `00dc31ae11dd4adda7a3fee0a558e88bb72f05f2` |
| 수정·검증 커밋 | `d4a2f21` (부모 = `00dc31a`) — 코드·테스트·검증 스크립트·이 보고서·스크린샷·불변 덤프 |
| 이 문서의 최종 갱신 | 위 커밋 뒤 문서 전용 커밋(브랜치 최신, 보고 본문에 최종 SHA 기재) |
| 브랜치 | `stage5/screen-reorg` (`main` 병합·배포 없음) |
