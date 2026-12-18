# 5단계 — 0단계 인벤토리 122행 + AM-01~21 새 화면 배치·도달 가능 여부 대조표

- 단계: 5단계 PC·모바일 화면 개편 (구현·검증: 피클)
- 기준 문서: 0단계 승인 인벤토리 `0f28bb5a346834c2a7e554197d386fc90f2a27b3:docs/reviews/stage0_inventory_revised.md` (122개 문서 행 = G 9 · S 24 · A 67 · J 22, 2026-12-16 원본 `/workspace/downloads/mobile_ia_content_mapping_20261216.md` 표를 ID·항목명 그대로 파싱)
- 대상: `src/api_v3/static/index.html` (5단계 화면 개편본) · `src/api_v3/app.py`(읽기 전용 `/api/case-cards` 추가)
- 도달 확인 표기:
  - **Playwright 실조작 + 코드확인** — 3 뷰포트(1280x800·1024x768·390x844) 실제 브라우저에서 그 화면에 도달하고 요소·문구가 렌더됨을 확인(`scripts/stage5_verify_ui.py`, `downloads/stage5_ui_screenshots/stage5_ui_report.json`) + HTML/JS 원문 확인
  - **코드·응답 원문확인** — HTML/JS 렌더 경로와 응답 필드는 원문으로 확인했으나 실브라우저 실조작 항목은 아님
  - **미연결(N/A) 표시 확인** — 서버 기능이 없어 화면이 N/A·미연결을 정직하게 표시함을 확인
  - **코드확인(클릭 경로 미검증)** / **코드확인(실행 UI 수동 확인)** — 아래 「미검증·한계」에 사유 기록

## 1. 122개 문서 행 대조 (G 9 · S 24 · A 67 · J 22 = 122)

| ID | 기존 항목(요약) | 새 화면 배치 | 처리 | 도달 가능 여부·확인 방법 |
|---|---|---|---|---|
| G-01 | "가설 통과 목록 · DCF 내재가치는 백테스트 전 미검증 가설" | 도움말 > 계산 규칙(면책 원문) / 가격·차트 DCF 옆 태그 / 전역 푸터 1줄 | 통합(전역 배너 제거·AM-01) | Playwright 실조작 + 코드확인 |
| G-02 | `investment-screen` + `/api/health`의 `schema_version · formula_version` | 전역 헤더 `#version-label`(/api/health schema·formula) + 가격·차트 DCF 모델·버전 + 계산 규칙 | 유지(헤더) + 설명 통합 | Playwright 실조작 + 코드확인 |
| G-03 | API 상태, 유니버스 50종목, Journal 건수, 쓰기 모드, 서버시각/관측시각 (`/api/health`, 60초 갱신 1468) | 전역 헤더 `#server-status`(API·유니버스·Journal 건수·쓰기 모드·서버시각 1개) + 운영 진단(비메뉴: 보안 경고·write_protection·edgar_identity.status/warning만) | 이동(AM-03) | Playwright 실조작 + 코드확인 |
| G-04 | ① 실시간 스크리닝 / ② 종목 실시간 분석 / ③ Journal & 워치 | PC 좌측 고정 메뉴 / 모바일 접는 드로어 — 4그룹 15항목(발굴3·분석5·기록4·도움말3), PC·모바일 이름·순서 동일 | 이동(메뉴 교체) | Playwright 실조작 + 코드확인 |
| G-05 | 원천(SEC XBRL·Yahoo·미 재무부), 비율 소수 표기, null→N/A, DCF 미검증 가설, 단독 근거 아님 | 전역 푸터 1줄 + 도움말 > 계산 규칙(면책 전문) 링크 | 통합 | Playwright 실조작 + 코드확인 |
| G-06 | 로딩 스피너, 에러 코드·메시지, 401/403/500/400/0 원인별 저장 오류 안내 | 각 화면 상태·에러 헬퍼 `setStatus`·`loading`·`errorText`·`writeErrorText` | 유지(동작) | 코드·응답 원문확인 |
| G-07 | 4단계 라벨: 검증됨(verified)·값 있음·미검증(value_present)·불일치(mismatch)·평가 불가(NOT_EVALUABLE) | 도움말 > 검증 등급(정의 4단계·checks 상태) + 각 수치 옆 `verificationBadge` 유지 | 통합(정의) + 유지(배지) | Playwright 실조작 + 코드확인 |
| G-08 | `tag · accn · period · form · filed`(+source) 텍스트, 배열이면 `<details>` 펼침 | 원공시·검산 「수치별 출처」 계보 — accn을 SEC 공시 목록 링크로 변환, 배열 펼침 | 이동(공통 컴포넌트·링크 보완) | Playwright 실조작 + 코드확인 |
| G-09 | `activateTab("screen")`, `loadHealth()`, `loadUniverse()`, `loadScreen()` | 첫 진입 시 `#/discover/new`(새 후보 찾기) 렌더 + loadHealth/loadUniverse | 유지(동작)·기본 화면 변경 | Playwright 실조작 + 코드확인 |
| S-01 | "실시간 스크리닝 · GET /api/screen — SEC EDGAR XBRL + Yahoo 시세 실시간 조회" | 기업 발굴 > 스캔 결과 상단 제목·API 메타 | 이동 | Playwright 실조작 + 코드확인 |
| S-02 | 총점/질 점수/안전마진/ROIC/ROE/OE 수익률/티커 | 스캔 결과 툴바 정렬 `#screen-sort`(7종) — 변경 시 재조회 | 유지 | Playwright 실조작 + 코드확인 |
| S-03 | 50(프리셋 전체)/20/100 | 스캔 결과 툴바 표시 종목 `#screen-limit`(50/20/100) | 유지 | Playwright 실조작 + 코드확인 |
| S-04 | 캐시 무시(refresh) 체크박스 | 새 후보 찾기 「고급 옵션」 `#screen-refresh`(스캔 캐시 무시) | 이동(AM-06·AM-13) | Playwright 실조작 + 코드확인 |
| S-05 | 스캔 / 새로고침 버튼 → `/api/screen` | 새 후보 찾기 기본 버튼 `#screen-load`(새 후보 스캔 시작 → /api/screen) | 이동(AM-13) | Playwright 실조작 + 코드확인 |
| S-06 | 생성 시각·스캔 종목 수·실패 수·캐시 응답/신규 스캔 | 스캔 결과 `#screen-meta`(생성 시각·스캔 수·실패 수·캐시 여부) | 유지 | Playwright 실조작 + 코드확인 |
| S-07 | 전체/PASS/WATCH/FAIL + 건수, 클릭 필터 | 스캔 결과 필터 `#screen-filters`(전체/PASS/WATCH/판정보류/FAIL + 건수) — 뒤로 가기 시 필터 복원 | 유지(복원 검증) | Playwright 실조작 + 코드확인 |
| S-08 | 면책문(`body.disclaimer`) + `as_of_note`(기준 설명) | 스캔 결과 `#screen-note`(서버 disclaimer·as_of_note) + 전문은 도움말 > 계산 규칙 | 중복 제거 | Playwright 실조작 + 코드확인 |
| S-09 | 로딩("프리셋 50종목 실시간 스캔 중…")·에러 | 새 후보 찾기·스캔 결과 `#screen-status` 로딩/에러 | 유지(동작) | Playwright 실조작 + 코드확인 |
| S-10 | 티커 클릭 → 분석 탭 이동, `as_of` 비움, 같은 티커로 분석 실행 | 스캔 결과 순위표 행 클릭 → 기업 분석 > 한눈에 보기(같은 티커·as_of 비움). 키보드 Enter/Space 추가(`tabindex=0`, `role=link`) — 뒤로 가기 시 마지막 티커 복원 | 이동(연결 유지·키보드 보완) | Playwright 실조작 + 코드확인 |
| S-11 | `company_name` | 스캔 결과 표 › 회사 | 유지 | Playwright 실조작 + 코드확인 |
| S-12 | `label` 배지(PASS/WATCH/FAIL) | 스캔 결과 표 › 판정 배지 | 유지 | Playwright 실조작 + 코드확인 |
| S-13 | `total_score` + `lineageCompact(total_score)` | 스캔 결과 표 › 총점 + 계보(원문확인은 행 상세·원공시·검산에서 링크 포함) | 유지(계보 보완) | Playwright 실조작 + 코드확인 |
| S-14 | `quality_score` + lineage | 스캔 결과 표 › 질 점수 + 계보 | 유지 | Playwright 실조작 + 코드확인 |
| S-15 | `valuation_score` + lineage | 스캔 결과 표 › 밸류에이션 점수 + 계보 | 유지 | Playwright 실조작 + 코드확인 |
| S-16 | `safety_margin` + lineage | 스캔 결과 표 › 안전마진 + 계보 | 유지 | Playwright 실조작 + 코드확인 |
| S-17 | `roic_mean` + lineage | 스캔 결과 표 › ROIC + 계보 | 유지 | Playwright 실조작 + 코드확인 |
| S-18 | `owner_earnings_yield` + lineage | 스캔 결과 표 › OE 수익률 + 계보 | 유지 | Playwright 실조작 + 코드확인 |
| S-19 | `price` + lineage | 스캔 결과 표 › 가격 + 가격 시각·조회 시각·상태 배지 | 유지(시각 표시 보완) | Playwright 실조작 + 코드확인 |
| S-20 | `row.as_of` | 스캔 결과 표 › 기준일(손익 기간·공시 기간·제출일·계산 시각) | 유지 | Playwright 실조작 + 코드확인 |
| S-21 | `row.api_status` | 스캔 결과 표 › 상태(api_status) | 유지 | Playwright 실조작 + 코드확인 |
| S-22 | "표시할 종목이 없습니다 (필터: …)" | 스캔 결과 표 › 필터 결과 없음 빈 상태 | 유지 | 코드·응답 원문확인(조건부 빈 상태 — 필터 결과 0일 때) |
| S-23 | 제목 "스캔 실패 종목(n)" + 안내 + 표(티커/코드/메시지) | 스캔 결과 — 실패 건수는 상단 메타, 상세 표는 `<details>` 접힘(`#screen-failed`) | 유지(접힘 배치·AM-12) | 코드·응답 원문확인(조건부 — 실패 종목 상세는 실패>0일 때만; frozen 스캔 실패 0) |
| S-24 | `roe_mean`, `opm_mean`, `gpa_mean`, `ev_over_ebit`, `market_cap`, `market_cap_reason`, `missing_core_inputs`, `core_input_coverage`, `balance_sheet_as_of`, `balance_sheet_form`, `reason_codes`, `warnings` | 스캔 결과 행 「상세」 확장 — ROE/OPM/GP/A/EV·EBIT·시총 N/A 사유·핵심 입력 결측·충족률·재무상태표 기준·사유·경고 코드 표시 | 신규 표시(미표시 데이터 보완) | Playwright 실조작 + 코드확인(행 「상세」 확장 클릭 확인) |
| A-01 | "종목 실시간 분석 · GET /api/analyze/{ticker}?as_of= — 판정·가설·evidence·DCF·SEC 원문" | 기업 분석 화면 공통 헤더 카드 + 화면 h1 | 이동 | Playwright 실조작 + 코드확인 |
| A-02 | 티커 입력 + 자동완성(`/api/universe` = 프리셋 50종목) | 전역 선택 기업 바 `#analyze-ticker` + `#universe-list` — 모든 기업 분석 화면에서 티커 유지 | 유지(공통 바) | Playwright 실조작 + 코드확인 |
| A-03 | 날짜 선택 + "filed ≤ as_of 로 판정 재현" 설명 | 전역 선택 기업 바 `#analyze-asof` + 분석 헤더 「as_of 모드」 표시(라우트 `as_of` 유지) | 이동(공통 상단·AM-05) | Playwright 실조작 + 코드확인 |
| A-04 | 캐시 무시(refresh) | 전역 선택 기업 바 「고급」 `#analyze-refresh`(분석 캐시 무시) | 이동(AM-06) | Playwright 실조작 + 코드확인 |
| A-05 | 분석 실행 | 전역 선택 기업 바 `#analyze-run` + Enter → /api/analyze | 유지(동작) | Playwright 실조작 + 코드확인 |
| A-06 | 티커 · 생성시각 · 캐시 여부 | 전역 선택 기업 바 `#analyze-meta`(티커·생성 시각·캐시) | 유지 | Playwright 실조작 + 코드확인 |
| A-07 | 로딩·티커 입력 오류·API 오류 | 전역 선택 기업 바 `#analyze-status` + 분석 로딩/오류 뷰 | 유지(동작) | Playwright 실조작 + 코드확인 |
| A-08 | `ticker · company_name`, 판정 배지, `CIK · schema · formula_version` | 기업 분석 헤더 카드 — 티커·회사명·판정 배지·CIK·schema·formula·계산 시각 | 이동 | Playwright 실조작 + 코드확인 |
| A-09 | `total_score / 100` | 한눈에 보기 ② 총점(수치 클릭→원공시·검산 강조) / 원공시·검산 계보 카드 | 이동 + 중복 제거 | Playwright 실조작 + 코드확인 |
| A-10 | `quality_score` | 한눈에 보기 ② 질 점수(클릭 링크) / 계보 카드 | 이동 + 중복 제거 | Playwright 실조작 + 코드확인 |
| A-11 | `valuation_score` | 한눈에 보기 ② 밸류에이션 점수(클릭 링크) / 계보 카드 | 이동 + 중복 제거 | Playwright 실조작 + 코드확인 |
| A-12 | `verdict.safety_margin` | 한눈에 보기 ②③ 대표값(클릭) / 가격·차트 DCF 안전마진 / 계보 카드 | 이동 + 중복 제거 | Playwright 실조작 + 코드확인 |
| A-13 | 가격 + 통화 | 한눈에 보기 ③ 현재가(가격 시각·배지, 클릭) / 가격·차트 현재가·DCF 입력 / 계보 카드 | 이동 + 중복 제거 | Playwright 실조작 + 코드확인 |
| A-14 | `market_cap` | 한눈에 보기 ②③ 시가총액(클릭) / 가격·차트 시총·basis·주식수 기준일 / 계보 카드 | 이동 | Playwright 실조작 + 코드확인 |
| A-15 | `ev_over_ebit` | 가격·차트 밸류 지표 EV/EBIT(클릭) / 원공시·검산 계보 카드 | 이동 | Playwright 실조작 + 코드확인 |
| A-16 | `owner_earnings_yield` | 가격·차트 OE 수익률(클릭) / 원공시·검산 계보 카드 | 이동 | Playwright 실조작 + 코드확인 |
| A-17 | `risk_free_10y` | 가격·차트 「10년물 금리 (보조 · DCF 입력)」 한 곳 — basis·risk_free_as_of·교차검증·금리 시각 배지 + 계보 카드(3중 중복 제거) | 이동 + 중복 제거(AM-17) | Playwright 실조작 + 코드확인 |
| A-18 | `meta.as_of` | 한눈에 보기 ① 기준(손익 기준일) + 분석 헤더 as_of 모드 | 이동 | Playwright 실조작 + 코드확인 |
| A-19 | `balance_sheet_as_of (balance_sheet_form)` | 한눈에 보기 ① 기준(재무상태표 as_of/form) + 핵심 재무 「재무상태표 기준」 카드 | 이동 | Playwright 실조작 + 코드확인 |
| A-20 | `balance_sheet_basis` | 한눈에 보기 ① 기준 / 핵심 재무 재무상태표 기준(as_of_basis) / 도움말 > 계산 규칙 | 분리 이동 | Playwright 실조작 + 코드확인 |
| A-21 | "재현 YYYY-MM-DD (filed ≤ …)" 또는 "현재" | 기업 분석 헤더 카드 「as_of 모드」(재현/현재) + 한눈에 보기 ① | 이동 | Playwright 실조작 + 코드확인 |
| A-22 | `meta.observed_at` KST | 세 시각 카드(조회 시각)·가격 줄 observed_display·한눈에 보기 ① 관측 시각 | 이동 | Playwright 실조작 + 코드확인 |
| A-23 | `is_delayed` → 지연/종가·실시간·N/A | 한눈에 보기 ③ 지연 여부 / 가격·차트 / 세 시각 카드 지연 여부(시세·금리 분리, 계약 불일치 표시) | 이동 | Playwright 실조작 + 코드확인 |
| A-24 | `meta.api_status` | 한눈에 보기 ① 데이터 상태(api_status)·관측 시각 / 원공시·검산 Source 카드 api_status | 이동 | Playwright 실조작 + 코드확인 |
| A-25 | `priceSource.source` | 한눈에 보기 ①③ 시세 원천 / 가격·차트 시세 원천 / 도움말 계산 규칙 | 분리 이동 | Playwright 실조작 + 코드확인 |
| A-26 | `meta.sources.financials.source` | 한눈에 보기 ① 재무 원천 / 도움말 계산 규칙 | 분리 이동 | Playwright 실조작 + 코드확인 |
| A-27 | "수치별 출처(source_lineage) — tag·accn·period_end·form·filed. null은 N/A" | 원공시·검산 「해석 규칙」 카드(수치별 출처 안내 1곳) | 통합 | 코드·응답 원문확인 |
| A-28 | 총점·질 점수·밸류 점수·안전마진·현재가·시가총액·EV/EBIT·OE 수익률·10년물 금리 각 `lineageDetails` | 원공시·검산 「수치별 출처(source_lineage)」 카드 그리드(총점·점수·안전마진·현재가·시총·EV/EBIT·OE수익률·금리 등 + SEC 링크) | 이동 + 중복 제거 | Playwright 실조작 + 코드확인 |
| A-29 | `null_fields` 목록 | 원공시·검산 「결측(null) 항목」 카드 | 이동 | Playwright 실조작 + 코드확인 |
| A-30 | 결측 항목·충족률(n/m), "0이나 평균으로 메우지 않습니다" | 한눈에 보기 ② 핵심 입력 결측 1줄 + 반대 근거·다음 확인 상세 | 중복 제거(AM-16) | Playwright 실조작 + 코드확인 |
| A-31 | 사유 코드, 주식수 기준일 vs 가격 기준일, 경과일/허용일, "안전마진 N/A" | 한눈에 보기 ② 시총 N/A 1줄 + 가격·차트 + 반대 근거·다음 확인 상세 | 중복 제거(AM-16) | Playwright 실조작 + 코드확인 |
| A-32 | "3대 가설 점수 · breakdown", "계약 §7·§10 — 75%↑ met / 40%↑ partial" | 한눈에 보기 ② 가설 카드(제목 분리) / 핵심 재무·연도별 추세 「점수 분해」 표 제목 | 분리 이동(AM-14) | Playwright 실조작 + 코드확인 |
| A-33 | 가설 1/2/3 문장, 주 항목 점수/만점·상태 배지, 점수 막대 `.bar`(880), measures(지표명·값·계보 872-874), others 점수(866-871) | 한눈에 보기 ② 3대 가설 카드(점수·막대·measures(수치 클릭)·others) — 요약 전용 | 이동(요약 전용) + 중복 제거 | Playwright 실조작 + 코드확인 |
| A-33a | 가설 1·2·3 문장과 지표 키 9개(roic_mean, gpa_mean, opm_mean, opm_trend_per_year, roe_mean, owner_earnings_ttm, fcf_conversion_mean, payout_ratio_mean, share_cagr) | 도움말 > 계산 규칙 「3대 가설과 지표」 표(HYPOTHESES) | 통합 | 코드·응답 원문확인 |
| A-33b | ROIC·ROE·GP/A·영업이익률·Owner Earnings·주주환원·재무건전성 | 도움말 > 계산 규칙 「구성요소 라벨」 표 + 점수 분해 표 라벨 | 통합 | 코드·응답 원문확인 |
| A-33c | 만점 대비 75%↑ met / 40%↑ partial / 그 외 not_met | 도움말 > 계산 규칙 「구성요소 상태 기준」(75%↑met·40%↑partial) | 통합 | 코드·응답 원문확인 |
| A-33d | money/pct/pct3/ratio 표기 | `measureValue` 포맷 헬퍼 유지 | 유지(동작) | 코드·응답 원문확인 |
| A-34 | 재정규화 커버리지, 잠정 하한 미만 시 PASS 제한·LOW_COVERAGE, "하한은 확정 기준 아님" | 핵심 재무·연도별 추세 「점수 분해」 하단 — 재정규화 커버리지·잠정 하한(0.60) 안내 | 이동 | Playwright 실조작 + 코드확인 |
| A-35 | 항목(라벨+key)·점수·만점·달성률·가중치·상태·출처(tag·accn·기간)·산식 | 핵심 재무·연도별 추세 「점수 분해」 표(점수·만점·달성률·가중치·상태·출처 링크·산식) | 이동(상세 전용) + 중복 제거 | Playwright 실조작 + 코드확인 |
| A-35a | `formula`, `thresholds`, `raw_value` JSON | 점수 분해 표 셀 `<details> 산식·기준`(formula·thresholds·raw) + 도움말 계산 규칙 | 유지 + 통합 | Playwright 실조작 + 코드확인 |
| A-36 | `moat.method` + `moat.notes[]` | 핵심 재무 점수 분해 하단 moat.method·notes + 도움말 계산 규칙 | 통합 | Playwright 실조작 + 코드확인 |
| A-37 | "하드 필터 (Exclusion Gate)", 게이트 배지, 사용 회계연도 n년 | 기업 분석 > 반대 근거·다음 확인 — 하드 필터 카드 제목·게이트 상태·사용 회계연도 | 이동(AM-15) | Playwright 실조작 + 코드확인 |
| A-38 | 코드 배지+라벨, 상태, 값, 임계, detail, formula, `lineageDetails(source_lineage)` | 반대 근거·다음 확인 — 게이트 검사 표(값·임계·detail·formula·출처 링크) | 이동 | Playwright 실조작 + 코드확인 |
| A-39 | `reason_codes`(툴팁에 `reasons[i]`) | 한눈에 보기 ② 판정 사유 코드 칩(요약) + 반대 근거·다음 확인 전체 | 중복 제거(요약+상세) | Playwright 실조작 + 코드확인 |
| A-40 | `reasons.join(" · ")` | 한눈에 보기 ② 사유 1줄 + 반대 근거·다음 확인 사유 전문 | 이동 | Playwright 실조작 + 코드확인 |
| A-41 | `verdict.warnings` | 한눈에 보기 ② 경고 코드 요약 + 반대 근거·다음 확인 경고 코드 칩 | 이동 | Playwright 실조작 + 코드확인 |
| A-42 | "evidence — 지표 9개 원공시 근거", verified/value_present/mismatch/NOT_EVALUABLE 건수, `filed ≤ cutoff` | 원공시·검산 evidence 섹션 제목·요약(9지표 수·4단계 건수·filed cutoff) | 이동 | Playwright 실조작 + 코드확인 |
| A-43 | 4단계 색·의미 설명 | 도움말 > 검증 등급(4단계 정의 단일 출처) + 원공시·검산 짧은 배지 범례 | 이동(AM-18) | Playwright 실조작 + 코드확인 |
| A-44 | 라벨+`verificationBadge`, 값·단위, form·period·filed, tag, accn, (배열>1) source_lineage 펼침, reason, `산식·검산` 접힘(formula+checks) | 원공시·검산 evidence 9지표 카드(값·form·period·filed·tag·accn SEC 링크·source_lineage·reason·checks) | 이동(+ accn 링크 보완) | Playwright 실조작 + 코드확인 |
| A-45 | "DCF 내재가치 · 안전마진", 태그 "미검증 가설 (백테스트 전)", status·model | 가격·차트 DCF 카드 제목·「미검증 가설 (백테스트 전)」 태그·status·model | 이동 | Playwright 실조작(fixture DCF ok 가격·차트) + 코드확인 |
| A-46 | 내재가치 bear/base/bull, 안전마진 base/conservative, 현재가 | 가격·차트 DCF 출력(내재가치 bear/base/bull·안전마진 base/conservative·현재가, 수치 클릭 링크) | 이동 + 중복 제거 | Playwright 실조작(fixture DCF ok 가격·차트) + 코드확인 |
| A-47 | OE TTM(+계보 1038), 과거 OE CAGR, 성장 반영 비율, 1단계 성장률(base), 1단계 기간, 영구성장률, 주식위험프리미엄, 할인율 하한, 10년물 금리(+계보 1046) | 가격·차트 DCF — 외부 입력 2(Owner Earnings TTM·10년물 금리) / 계산값 2(OE CAGR·1단계 성장률) / 모델 설정 5 구분 표기 | 이동(§4-6 규약) | Playwright 실조작(fixture DCF ok 가격·차트) + 코드확인 |
| A-48 | 시나리오, 1단계 성장률, 할인율, 주당 내재가치 | 가격·차트 DCF 시나리오 표(성장률·할인율·기업가치 equity_value·주당 내재가치) | 이동(+ equity_value 표시) | Playwright 실조작(fixture DCF ok 가격·차트) + 코드확인 |
| A-49 | 내재가치·안전마진·현재가 `lineageDetails` | 가격·차트 DCF 계보 그리드 3항목(내재가치·안전마진·현재가) | 이동 + 중복 제거 | Playwright 실조작(fixture DCF ok 가격·차트) + 코드확인 |
| A-50 | `status`·`reason` 코드, "내재가치·안전마진은 N/A" | 가격·차트 DCF 계산 불가 상태(status·reason 코드, N/A 안내) | 이동 | 코드·응답 원문확인 + frozen ADM 가격·차트 스크린샷(DCF unavailable 렌더) |
| A-51 | `dcf.note`, `dcf.disclaimer`(경고) | 가격·차트 DCF note·면책 + 도움말 > 계산 규칙(면책 원문) | 중복 제거 + 통합 | Playwright 실조작 + 코드확인 |
| A-52 | "Source — SEC 공시 원문 인용", "웹 요약이 아니라 원문 발췌(verbatim)" | 원공시·검산 「Source — SEC 공시 원문 인용」 카드 제목·API 메타 | 이동 | Playwright 실조작 + 코드확인 |
| A-53 | 접수번호, 제출일, 기준일, `SEC 원문 열기` 링크(`sec_url`) | 원공시·검산 Source 최신 10-K(접수번호·제출일·대상 기간·SEC 원문 링크) | 이동 | 코드·응답 원문확인(원문 인용/공시 목록 데이터가 있을 때 표시 — frozen 번들엔 submissions 없음) |
| A-54 | 접수번호, 제출일, 기준일, `SEC 원문 열기` 링크 | 원공시·검산 Source 최신 10-Q(접수번호·제출일·대상 기간·SEC 원문 링크) | 이동 | 코드·응답 원문확인(원문 인용/공시 목록 데이터가 있을 때 표시 — frozen 번들엔 submissions 없음) |
| A-55 | 인용 건수, verified, NOT_EVALUABLE, note | 원공시·검산 Source 인용 요약(건수·verified·NOT_EVALUABLE·note) | 이동 | 코드·응답 원문확인(원문 인용/공시 목록 데이터가 있을 때 표시 — frozen 번들엔 submissions 없음) |
| A-56 | `#sources-load`, `#sources-meta`, `#sources-status`, `#sources-body` (`/api/sources/{ticker}`) | 원공시·검산 `#sources-load` · `#sources-meta` · `#sources-status` · `#sources-body` (GET /api/sources/{ticker}) | 유지(동작) — 실네트워크 호출은 미검증(아래 §미검증) | 코드확인(클릭 경로 미검증) |
| A-57 | 상태 배지, form, section_label, 제출일, 기준일, 접수번호, 발췌 자수·offset, 인용문 또는 excerpt null+reason, `SEC 원문`·`공시 목록` 링크, verbatim 검산 일치/불일치+sha256 앞 12자 | 원공시·검산 인용 카드(상태·form·section·제출일·기준일·접수번호·발췌·인용문·SEC 링크·verbatim 검산) | 이동 | 코드확인(클릭 경로 미검증) |
| A-58 | `policy.not_used`, `excerpt_chars` | 원공시·검산 인용 정책 문구(policy.not_used·excerpt_chars) + 도움말 계산 규칙 | 분리 이동 | 코드·응답 원문확인(원문 인용 로드 시 표시) |
| A-59 | "Journal 저장 · POST /api/journal — 판정 스냅샷·반증 조건 고정" | 판단 기록 > 저장한 투자 논지 저장 카드 제목·API 메타(POST /api/journal) | 이동(AM-08) | Playwright 실조작 + 코드확인 |
| A-60 | 쓰기 토큰 필요/읽기 전용, env 이름, Bearer 안내, 서버 보안 경고 | 저장한 투자 논지 `#journal-write-mode`(토큰 필요/읽기 전용 1곳) — 보안 경고 상세는 운영 진단 | 이동(AM-03·AM-07) | Playwright 실조작 + 코드확인 |
| A-61 | 메모 `#journal-note`, 쓰기 토큰 `#journal-token`, `이 판정을 Journal 에 저장` `#journal-save`, `#journal-save-meta`, 반증 조건 `#journal-custom`, `#journal-save-status` | 저장한 투자 논지 저장 폼 — 메모 `#journal-note`·쓰기 토큰 `#journal-token`(고급 details, 토큰 모드 자동 열림)·`#journal-custom`·`#journal-save`·`#journal-save-meta`·`#journal-save-status` | 이동(AM-07) | Playwright 실조작 + 코드확인 |
| A-62 | payload(ticker/note/as_of/custom_disproof), Bearer 헤더, 성공 시 entry_id·판정·총점·drift_check 배지 + disproved 경고, 실패 시 원인별 안내 | `saveJournal()` — payload·Bearer·성공(entry_id·판정·총점·drift 배지)·오류 원인별 안내(writeErrorText). 상세 drift는 새 공시 이후 달라진 점 | 분리 이동 | Playwright 실조작 + 코드확인 |
| J-01 | "투자 Journal · GET /api/journal — 저장된 판정 + 현재 분석 대조(drift_check)" | 판단 기록 > 저장한 투자 논지 목록 카드 제목·API 메타 | 이동 | Playwright 실조작 + 코드확인 |
| J-02 | 티커 필터 `#journal-ticker`, 대조 시 캐시 무시 `#journal-refresh`, 새로고침 `#journal-load`, 메타 `#journal-meta`(생성·경로·schema, 1285-1286) | 저장한 투자 논지 툴바(티커 필터 `#journal-ticker`·`#journal-load`·`#journal-meta`). 대조 캐시 무시 `#journal-refresh`는 새 공시 이후 달라진 점 「고급 옵션」으로 이동 | 유지(예외 1개 이동·AM-06·AM-20) | Playwright 실조작 + 코드확인 |
| J-03 | 로딩·에러 | 저장한 투자 논지 `#journal-status` 로딩/에러 | 유지(동작) | Playwright 실조작 + 코드확인 |
| J-04 | 저장 총건수, drift 상태별 칩(intact/warning/disproved/unknown)+건수 | 저장한 투자 논지 `#journal-summary`(저장 건수·drift 상태별 칩) | 유지(요약) | Playwright 실조작 + 코드확인 |
| J-05 | 저장 시각, 티커+회사, 판정 배지, 총점, 안전마진, drift_check 배지, 메모+entry_id | 저장한 투자 논지 목록 표 `#journal-body` — 행 클릭·키보드 Enter로 상세 열기(키보드 보완) | 유지(+키보드) | Playwright 실조작 + 코드확인 |
| J-06 | "Journal 이 비어 있습니다 — [② 종목 실시간 분석] 에서 판정을 저장하면…" | 빈 상태 문구 — 「기업 분석」에서 저장하도록 새 메뉴명으로 수정 | 유지(문구 수정) | 코드·응답 원문확인(조건부 빈 상태) |
| J-07 | 티커 · entry_id, 판정 배지, drift 상태 배지, 저장 시각·대조 시각 | 저장 상세 헤더(티커·entry_id·판정·drift 배지·저장/대조 시각) + 새 공시 이후 달라진 점 배지 | 분리 이동 | Playwright 실조작 + 코드확인 |
| J-08 | 총점, 질 점수, 밸류 점수, 안전마진, 가격(+price_as_of), 손익 기준일, 최근 공시 | 저장한 투자 논지 상세 「저장 시점 판정」(총점·질·밸류·안전마진·가격+price_as_of·as_of·latest_filed·latest_accession·재무상태표·TTM·검증 요약) | 이동(+C-12 보강) | Playwright 실조작 + 코드확인 |
| J-09 | 현재 판정, 현재 총점, 현재 안전마진, 현재 기준일, 현재 최근 공시, 새 공시(JSON), 악화 신호, evidence 경고 건수 | 새 공시 이후 달라진 점 「현재 분석 대조(live)」 — 현재 판정·총점·안전마진·기준일·최근 공시·새 공시·악화 신호·evidence 경고 + 출처 없음 N/A 표기 | 분리 이동(C-14 정직 표기) | Playwright 실조작 + 코드확인 |
| J-10 | `drift.notes` 경고 | 새 공시 이후 달라진 점 — drift.notes 경고 | 분리 이동 | Playwright 실조작 + 코드확인 |
| J-11 | triggered_conditions: 코드·라벨·현재값·조건식·NEW 배지 | 새 공시 이후 달라진 점 — 성립한 반증 조건(triggered_conditions, NEW 배지) | 분리 이동 | Playwright 실조작 + 코드확인 |
| J-12 | `drift.deltas` 키·값 | 새 공시 이후 달라진 점 — 변화량(drift.deltas) 표 | 분리 이동 | Playwright 실조작 + 코드확인 |
| J-13 | 저장 시 상태, 조건(id 배지+라벨+가설), 저장 값, 조건식(operator+threshold) | 저장한 투자 논지 상세 — 저장된 반증 조건 표(상태·id·라벨·가설·값·조건식) | 이동 | Playwright 실조작 + 코드확인 |
| J-14 | Journal 경로, journal_schema | 운영 진단 — journal_schema·경로(파일명만 마스킹, 전체 경로 비표시) | 이동(AM-20) | Playwright 실조작 + 코드확인 |
| J-15 | `evidence_summary`(9지표 4단계 상태), `hypotheses`, `key_metrics`, `custom_disproof`, `financial_basis.latest_accession`, `price`의 market_cap·owner_earnings_yield·ev_over_ebit·risk_free_10y | 저장 상세에 미표시 저장 필드 표시 — evidence_summary(9지표 4단계)·hypotheses 요약·key_metrics·custom_disproof·latest_accession·ttm_quarters | 신규 표시(보강) | Playwright 실조작 + 코드확인 |
| J-16 | "조건 발화 워치 · GET /api/watch/check — NEW_FILING · PRICE_MOVE · DRIFT_STATUS_CHANGE" | 새 공시 이후 달라진 점 「조건 발화 워치」 카드 제목·API 메타 | 이동 | Playwright 실조작 + 코드확인 |
| J-17 | 티커(선택, 비우면 Journal 전체) `#watch-tickers`, 가격 임계치 `#watch-threshold`(0.05=±5%), 새 공시·가격 변동 없어도 drift 대조 `#watch-force-drift`, `워치 실행` `#watch-run`, 메타 `#watch-meta` | 워치 툴바 `#watch-tickers`·`#watch-threshold`·`#watch-force-drift`·`#watch-run`·`#watch-meta` | 유지 | 코드확인 + 수동 스모크(fixture 서버 워치 실행 200 확인) |
| J-18 | 로딩·에러, `renderWatch` | 워치 상태·본문 `#watch-status`·`#watch-body` / `runWatch()` | 유지(동작) | 코드확인 + 수동 스모크(fixture 서버 워치 실행 200 확인) |
| J-19 | 생성시각·임계치±·drift 모드, 확인/발화/미발화/오류 건수, 발화 코드별 건수 칩 | 워치 요약 칩(확인·발화·미발화·오류)·발화 코드별 건수 | 이동 | 코드·응답 원문확인(워치 실행 후 렌더; 자동 검증에선 워치 실행 미포함) |
| J-20 | 티커+baseline_source, 권고 배지, 발화 코드 배지, 기준선(저장 판정: 라벨·총점·가격), 현재(라벨·가격·drift), 사유 | 워치 결과 표 — baseline_source 구분(저장 시점 journal / 현재 분석 live_analysis 표기)·기준선 가격 시각 price_as_of·최신 공시일 latest_filed·접수번호 accession·현재 최신 공시·drift 상태 병기 | 이동(C-15·§4-6 보강) | 코드·응답 원문확인(워치 실행 후 렌더; 자동 검증에선 워치 실행 미포함) |
| J-21 | "워치 대상이 없습니다 — 먼저 [② 종목 실시간 분석] 에서 판정을 Journal 에 저장하거나…" | 워치 빈 상태 문구 — 새 메뉴명으로 수정 | 유지(문구 수정) | 코드·응답 원문확인(조건부 빈 상태) |
| J-22 | `targets` JSON 나열 | 운영 진단 — 워치 targets JSON 표시 | 이동(AM-20) | Playwright(운영 진단 게이트) + 코드확인(targets JSON 렌더 경로; 워치 실행 전엔 N/A) |

집계: 122행 전부 새 화면 배치와 도달 경로를 기록했다. 0단계 5분류(실제 화면 112 · 내부 동작 8 · API엔 있으나 미표시 2 · 별도 0 · 신규 0) 중 **미표시 2행(S-24·J-15)은 이번 단계에서 화면에 표시하도록 보강**했고, 내부 동작 8행(G-06~G-09·A-33a~d)은 동작·도움말 정의로 유지·통합했다.

## 2. AM-01~21 최종 처리 대조

| AM | 원 항목 | 새 화면 배치 | 처리 | 상태·검증 |
|---|---|---|---|---|
| AM-01 | 상단 고정 배너 #fixed-banner | 도움말 > 계산 규칙(면책 원문) + 가격·차트 DCF 옆 「미검증 가설 (백테스트 전)」 태그 + 전역 푸터 1줄 | 통합 · 전역 배너 제거 | 통과 · Playwright(도움말 계산 규칙·가격 DCF·푸터 확인, `#fixed-banner` 부재 단위테스트) |
| AM-02 | 헤더 브랜드·버전 #version-label | 전역 헤더 #version-label(/api/health schema·formula) + 가격·차트 DCF 모델·버전 + 계산 규칙 | 유지(헤더) + 설명 통합 | 통과 · Playwright(헤더·가격·도움말) |
| AM-03 | 헤더 #server-status + security.warnings·edgar_identity | 헤더: API 상태·유니버스·Journal 건수·쓰기 모드·서버시각 1개. 운영 진단(비메뉴): write_protection·warnings·edgar_identity.status/warning만(연락처 원문 비표시) | 이동 | 통과 · Playwright(헤더·운영 진단, 이메일/경로 미노출 검사) |
| AM-04 | 탭 내비게이션 nav.tabs 3탭 | PC 좌측 고정 메뉴 / 모바일 접는 드로어 — 4그룹 15항목(발굴3·분석5·기록4·도움말3), PC·모바일 동일 이름·순서 | 이동(교체) | 통과 · Playwright(3 뷰포트 메뉴 이름·순서 동일 검증) |
| AM-05 | as_of 날짜 #analyze-asof + 설명 + as_of 모드 | 전역 선택 기업 바 #analyze-asof(공통 상단) + 모든 기업 분석 헤더 as_of 모드 + 저장 시점 기록 | 이동 | 통과 · Playwright(선택 기업 바·헤더) |
| AM-06 | 캐시 무시 체크박스 3개 | 새 후보 찾기 「고급 옵션」 #screen-refresh / 선택 기업 바 「고급」 #analyze-refresh / 새 공시 이후 달라진 점 「고급 옵션」 #journal-refresh | 이동 | 통과 · 코드확인(3개 위치), Playwright(새 후보 찾기·선택 기업 바) |
| AM-07 | 쓰기 토큰 입력란 + 쓰기 모드 안내 | 판단 기록 > 저장한 투자 논지 저장 폼 — 토큰 details(토큰 모드일 때 자동 열림)·메모리에만 보관 | 이동 | 통과 · Playwright(토큰 모드 저장) + 코드확인(localStorage/sessionStorage 0건) |
| AM-08 | Journal 저장 카드(기업 분석 탭 끝) | 판단 기록 > 저장한 투자 논지 저장 폼 + 한눈에 보기에서 「이 판정을 판단 기록에 저장 →」 링크(티커·as_of 유지) | 이동 | 통과 · Playwright(저장·재열람, 티커 유지) |
| AM-09 | 전역 푸터 | 전역 푸터 1줄 + 면책 전문은 도움말 > 계산 규칙 링크 | 통합 | 통과 · Playwright |
| AM-10 | 스크린 안내 #screen-note | 스캔 결과 #screen-note(서버 disclaimer·as_of_note) + 전문은 도움말 > 계산 규칙 | 중복 제거 | 통과 · Playwright |
| AM-11 | 화면 메타 6개 | 분석 헤더(계산 시각)·스캔 결과 #screen-meta·저장한 투자 논지 #journal-meta(경로 제외)·changes·sources-meta·journal-save-meta | 유지(경로는 운영 진단) | 통과 · Playwright + 코드확인 |
| AM-12 | 스캔 실패 종목 #screen-failed | 실패 건수는 상단 #screen-meta, 상세 표는 스캔 결과 하단 `<details>` 접힘 | 유지(배치 정리) | 통과 · 코드확인 |
| AM-13 | 「새 후보 찾기」 vs 「스캔 결과」 경계 | 새 후보 찾기 = 스캔 대상 선택·실행 버튼·고급 refresh / 스캔 결과 = 정렬·표시 종목·필터·표·실패 상세 | 이동(경계 분리) | 통과 · Playwright(새 후보 찾기→스캔→스캔 결과) |
| AM-14 | 3대 가설 카드 vs breakdown 표 | 한눈에 보기 = 가설 카드(점수·막대) / 핵심 재무·연도별 추세 = 「점수 분해」 표(제목 분리) | 중복 제거(요약/상세) | 통과 · Playwright |
| AM-15 | 하드 필터 Exclusion Gate 카드 | 기업 분석 > 반대 근거·다음 확인(검사 표·계보 링크). 한눈에 보기 ④는 FAIL 검사 요약만 | 이동 | 통과 · Playwright |
| AM-16 | 판정 사유·경고 코드 + 핵심 입력 결측 + 시총 N/A | 한눈에 보기 ② 요약 1줄·배지 / 반대 근거·다음 확인 전체 상세 | 중복 제거(요약+상세) | 통과 · Playwright |
| AM-17 | 10년물 금리 3중 표시 | 가격·차트 「10년물 금리 (보조 · DCF 입력)」 한 곳 — basis·risk_free_as_of·교차검증(date·diff·agrees)·금리 시각 배지 + 계보 카드. 요약·계보 3중 중복 제거 | 이동 + 중복 제거 | 통과 · Playwright(가격·차트) |
| AM-18 | evidence 배지 범례 | 도움말 > 검증 등급(정의 4단계·checks 상태 단일 출처) + evidence 카드는 배지+짧은 범례·도움말 링크 | 이동 | 통과 · Playwright(도움말 검증 등급·원공시·검산) |
| AM-19 | 2026 Q3 비교표(company-note.html) | 판단 기록 > 2026 Q3 스냅샷(기준일 2026-12-15 별도 항목). 승인된 10-Q XBRL 실측값·접수번호·보고기간·제출일·한계만 표시하고 비교매출·거래건수/티켓·조정 EPS·연간 가이던스·종가·배수는 제외 | 이동(별도 항목·분리) | 통과 · Playwright(화면·분리 문구) + 단위테스트(수치·제외 문구) |
| AM-20 | Journal 경로·schema + 워치 targets JSON | 운영 진단(비메뉴·운영자 전용 보조 영역) — journal_schema·경로(파일명만 마스킹, 전체 경로 미표시)·targets JSON. 공개 화면에는 미표시 | 이동 | 통과 · Playwright(운영 진단 게이트·저널 경로 마스킹·이메일/경로 미노출) + 코드확인(targets JSON 렌더 경로) |
| AM-21 | 도움말 > 라이선스 자체 라이선스 문구 | 도움말 > 라이선스 — 의존성 라이선스(edgartools MIT·pandas BSD-3-Clause·pytest MIT·urllib PSF·SciPy 미채택)·데이터 출처·Loupist 클린룸(AGPL-3.0-only, 코드 미복사). 자체 라이선스는 「미정(확인 불가)」(LICENSE 파일 없음) | 통합 | 통과 · Playwright(도움말 라이선스) |

AM 21건: **통과 21 · 실패 0**. 0단계 최종 위치와 어긋난 항목 없음. AM-01 의 전역 고정 배너 제거는 기존 단위테스트 `tests/test_v3_3_deploy_ui.py::test_root_serves_dashboard_html` 의 `id="fixed-banner"` 단언 1건을 5단계 메뉴 계약(`#nav-group-discover`·`#menu-toggle`·sticky·`#fixed-banner` 부재)으로 갱신하고 BANNER 문구 자체는 도움말 > 계산 규칙에 보존했습니다(§변경 파일).

## 3. 14개 세부 화면 + 2026 Q3 스냅샷 + 운영 진단

| 구분 | 메뉴 | 세부 화면 | 라우트 |
|---|---|---|---|
| 업무 | 기업 발굴 | 새 후보 찾기 | discover/new |
| 업무 | 기업 발굴 | 스캔 결과 | discover/results |
| 업무 | 기업 발굴 | 관심목록 | discover/watchlist |
| 업무 | 기업 분석 | 한눈에 보기 | analysis/overview |
| 업무 | 기업 분석 | 핵심 재무·연도별 추세 | analysis/financials |
| 업무 | 기업 분석 | 가격·차트 | analysis/price |
| 업무 | 기업 분석 | 원공시·검산 | analysis/evidence |
| 업무 | 기업 분석 | 반대 근거·다음 확인 | analysis/counter |
| 업무 | 판단 기록 | 저장한 투자 논지 | journal/saved |
| 업무 | 판단 기록 | 새 공시 이후 달라진 점 | journal/changes |
| 업무 | 판단 기록 | 과거 사례 2024 HD·LOW | journal/case2024 |
| 업무 | 판단 기록(별도 항목) | 2026 Q3 스냅샷 | journal/q3-2026 |
| 보조 | 도움말 | 검증 등급 | help/verification |
| 보조 | 도움말 | 계산 규칙 | help/calculations |
| 보조 | 도움말 | 라이선스 | help/license |
| 비메뉴(운영자) | 운영 진단 | 운영 진단(14개 메뉴 밖·게이트) | ops |

메뉴 항목 수: 업무 12 + 보조 3 = **15개 메뉴 항목(14개 세부 화면 + 0단계 AM-19 확정 별도 항목 2026 Q3 스냅샷)**. 운영 진단은 메뉴에 넣지 않고 푸터의 별도 진입(`#/ops`, 운영자 게이트)으로 두었다.

## 4. 미검증·한계 (검증 보고서 §7 과 같은 목록)

1. **`/api/sources/{ticker}` 원문 인용 실제 호출(A-56~A-58)** — 이 샌드박스는 SEC 직접 호출이 403이고, 3단계 고정 입력 번들에도 submissions/원문 HTML 응답이 없어 frozen 모드에서 호출하면 `UPSTREAM_FAILED`(502)다. 자동 검증에서 호출하지 않았고, 버튼·상태·카드 렌더 경로는 코드 원문으로 확인했다.
2. **조건 발화 워치 실행 UI(J-17~J-20)** — 자동 검증 스크립트는 워치를 실행하지 않았다(화면 렌더·고급 옵션 위치만 확인). fixture 서버에서 `GET /api/watch/check` 를 수동 호출해 200·summary(checked 1, not_triggered 1)을 확인했다. frozen 번들에서는 watch 의 `market.fetch_price` URL 이 번들에 없어 `OfflineURLError` → 500(엔진 무관, 4단계부터 있던 오프라인 재생 한계)이라 자동 검증에 넣지 않았다.
3. **실패 종목 상세(S-23)·빈 상태(S-22·J-06·J-21)** — frozen 25종목 스캔 실패 0, 저장 기록 있음 상태로만 실조작했고, 빈/실패 상태는 코드 원문으로 확인했다.
4. **`accn` 링크 대상** — `secFilingUrl(cik, accn)` 은 SEC 공시 목록 표준 URL(`/Archives/edgar/data/{cik}/{accn}/{accn}-index.htm`)로 조립한다. 샌드박스에서 SEC 403 이라 링크 HTTP 200 은 미확인이며, 링크 생성 규칙은 코드 원문확인이다.
5. **실기기·실브라우저 종류** — 검증은 Playwright Chromium(PC 1280x800·좁은 PC 1024x768·모바일 390x844)만 수행했다. 실제 iOS/Android 기기·다른 브라우저는 미검증이다.
