# 2단계 PASS 신뢰성 — 피클 단독 구현·검증 보고서

- 작성: 피클 (배경 작업 ① `handoffs/🛠️-2단계-피클-단독-구현-테스트-및-50종목-전후-실실행` ② `handoffs/🔧-2단계-dot-지적-2건-수정-oe-공시-검증-현금-출처-및-재현-자` ③ `handoffs/🔒-oe-회사-cik-일치-검증-dot용-재현-번들-링크-생성`)
- 작성 시각: 2026-12-17 22:40 KST · **2차 갱신(§10): 2026-12-18 00:10 KST** · **3차 갱신(§11): 2026-12-18 01:30 KST**
- 브랜치: `stage2/pass-reliability-oe-na`
- 기준 SHA: `70dc28cc37862671cefd87295d48f88284a56081` (뮤즈, 2026-12-17 17:29 KST) → 2차 기준 `de7dfcf` → **3차 기준 `34a166ddc77a378a2fcd850233eedea0a211f6dd`**
- 구현 커밋: `8b05acb`(1차) → `9bfca51`·`34cb3c5`·`11497ef`(2차 Dot 지적 2건) → `f890c10`(3차 회사 일치 검증) → 이 문서 커밋(최종 SHA).
- 성격: **고정 입력 재현**이다. 실시간 시세·실시간 SEC 조회가 아니며 재현 실행의 네트워크 요청은 0건이다.
- 표기 규칙: **원문확인**(파일·명령 출력을 직접 읽음) · **계산**(내가 실행해 산출) · **해석** · **미확인**

## 0. 결론

| 항목 | 결과 | 검증 상태 |
|---|---|---|
| 전체 테스트(수정 전 `70dc28cc`) | **1 failed, 293 passed** (실패 1건은 뮤즈 커밋 자체의 규약 불일치) | 원문확인(실행 출력) |
| 전체 테스트(수정 후 `8b05acb`) | **313 passed, 실패 0** (신규 23건) | 원문확인(실행 출력) |
| 50종목 라벨(수정 전) | `HOLD 37 · FAIL 13` (PASS 0 · WATCH 0) | 계산(실제 엔진 실행) |
| 50종목 라벨(수정 후) | `HOLD 37 · FAIL 13` — **라벨 변화 0종목** | 계산(실제 엔진 실행) |
| 라벨이 바뀌지 않은 이유 | 뮤즈 커밋이 이미 `OE=N/A`를 만들고 있었다(`data.py`가 유지투자 입력을 한 번도 채우지 않음). 이번 작업은 그 상태를 **공시 근거 기반 규칙으로 고정**하고, 잘못된 민감도·교차검증 판정을 고쳤다 | 원문확인(코드·실행) |
| HOLD 세부 분류(수정 후) | **근거 부족 37 / 가정 민감도 0** — 고정 입력에는 유지투자 공시 근거가 전무해 가정 민감도 단계까지 가지 못한다(§5) | 계산 |
| 유지투자 공시 근거 발견 수 | 50종목 × 10년 Company Facts 스캔에서 **custom 개념 후보 0건**, 근거 파일 없음 → 전 종목 `OE=N/A` | 계산 |
| 1986 OE 계산 경로 검증 | 가상 근거 1종목(HD 실공시 캐시 + 가상 유지투자 근거)에서 OE 5년 평균·A/B 교차검증·스트레스 5종이 실제로 계산됨(§6) | 계산(입력은 가상) |
| **2차 — OE 공시 근거 4중 검증**(Dot 지적 1) | 유지 CapEx·유지 운전자본 각각에 제출일·대상 회계연도·USD 단위·필수 출처 검증 구현. 두 경로(근거 파일·Company Facts custom) 모두. 거부 시 `OE=N/A`·HOLD, 확인된 FAIL 은 FAIL 유지(§10-1) | 원문확인(코드) · 계산(회귀 52건) |
| **2차 — 현금 값-출처 일치**(Dot 지적 2) | 값·기간·`filed`·`form`·`accn` 을 항상 같은 사실 행에서 고른다. 같은 값이면 10-K 계보, 값이 다르면(재작성) 최신 값 + 그 공시 계보. 다른 분기 공시의 접수번호가 연간 값에 붙지 않음(§10-2) | 원문확인(코드) · 계산(회귀 8건·50종목 감사) |
| 전체 테스트(2차 후 `11497ef`) | **373 passed, 실패 0** (1차 313 + 신규 60) | 원문확인(실행 출력) |
| 50종목 재실행(2차 후) | 수정 전 `de7dfcf` 와 **행 50개 필드 전부 동일**(라벨 `HOLD 37 · FAIL 13`, 총점·질점수·안전마진·시총 포함 변화 0). 바뀐 것은 `rule_version` 뿐(§10-3) | 계산(실제 엔진 실행) |
| **3차 — OE 근거 회사 일치 검증**(Dot 지적 3) | 회사 키·CIK·티커 매칭 없는 최상위 목록은 **전면 거부**, 레코드 `cik`(10자리 0패딩)·`ticker` 가 분석 회사와 다르면 그 레코드 거부, 엔진 재검증도 같은 대조(§11) | 원문확인(코드) · 계산(회귀 23건) |
| **3차 — 실제 캐시 감사**(HD 근거를 LOW 에 넣기) | HD 근거 파일은 HD 분석에만 적용(OE `complete`, 10레코드), LOW 분석에는 0레코드로 OE=N/A. 최상위 `list`·`records` 단독 거부, CIK·티커 불일치 각 10건 거부(§11-4) | 계산(실제 캐시 + **가상** 근거) |
| 전체 테스트(3차 후) | **396 passed, 실패 0** (2차 373 + 신규 23) | 원문확인(실행 출력) |
| 50종목 재실행(3차 후) | `de7dfcf` 대비 **행 50개 필드 전부 동일**, 바뀐 것은 `rule_version`(`1.2.0` → `1.4.0`) 뿐(§11-6) | 계산(실제 엔진 실행) |
| **3차 — Dot용 재현 번들** | 고정 입력 50종목 + 전후 결과 + 체크섬을 14.8MB zip(`repro/stage2-frozen-inputs` 브랜치 raw URL, HTTP 200)과 저장소 `docs/reviews/repro_stage2/` 로 공유. zip 만으로 재실행해 결과 완전 일치·121 체크섬 일치(§11-5·§11-6) | 원문확인(HTTP 200·SHA256 재계산·재실행) |

## 1. 먼저 확인한 것 — `70dc28cc` 현황

`git show 70dc28cc` 와 `git log -n 10`으로 확인한 내용(**원문확인**):

| # | 뮤즈가 넣은 것 | 상태 |
|---|---|---|
| 1 | `DCF_STAGE1_YEARS=5`, `DCF_TERMINAL_GROWTH=0.015`, bear 할인율 `+1.0%p` | 반영됨(유지) |
| 2 | `derive_years()` 에 `proxy_a_fcf`·`proxy_b_ocf_minus_da`·`oe_1986`·`working_capital_reference` 필드 | 반영됨(유지·보완) |
| 3 | `oe_1986 = 순이익 + D&A − 유지 CapEx − 유지 운전자본` | 반영됨(유지) |
| 4 | DCF 입력을 `oe_5y` 로 교체, 없으면 `OE_UNVERIFIED` | 반영됨(유지) |
| 5 | `gate FAIL` 우선(FAIL 을 HOLD 로 덮지 않음) | 반영됨(유지) |
| 6 | `base < 20%` → `THIN_SAFETY_MARGIN` HOLD | 반영됨(유지, 문구·분류 보완) |
| 7 | `A`·`B` 한쪽 누락·20% 문턱 걸침 → HOLD | **형식만 있고 판정이 틀림**(아래 결함 2·3) |

확인한 결함(**원문확인**, 코드·실행):

1. **유지투자 입력이 실제 데이터 경로에 없다.** `config.FLOW_TAGS` 에 `maintenance_capex` 가 없고
   `data.py` 도 채우지 않는다. 값이 들어오는 곳은 `tests/v3_factories.py` 뿐이었다(가상 값 `capex`, `0.0`).
   즉 `OE=N/A` 가 "규칙"이 아니라 "우연"이었다.
2. **민감도 판정이 모든 키를 뒤진다.** `sens_fail = any(v is None or v<0 for v in sens.values())` —
   병기용 `period_10y`, sentinel `proxy_ab_split_20`(0/−1), `terminal_growth_2_5` 까지 PASS 차단 조건에 들어갔다.
3. **`proxy_ab_split_20` 은 마진이 아니라 0/−1 플래그**인데 `sensitivities`(마진 사전)에 섞여 있었다.
4. **`margin` 이 `None` 일 때 `margin < 0.2` 비교가 TypeError 위험**이 있었다(현재 경로에서는 도달하지 않지만 계약이 아님).
5. **`config.INSTANT_TAGS` 에만 있고 `extract_financials` 는 읽지 않는 태그**(`accounts_receivable`·`inventory`·`accounts_payable`)가 죽은 설정으로 남아 있었다 → `working_capital_reference` 는 항상 `None`.
6. **`math_engine.py:743` GP/A 설명에 외부 원전 귀속 문구 잔존**: `"GP/A = 매출총이익 / 총자산 (버핏: …)"` (1단계 NM-02 미반영).
7. **`audit/stage2_50_before_after.md` 의 전후 표는 실제 엔진 실행이 아니다.** 기존 라벨에 규칙을 덧씌운 값(`HOLD 28 / FAIL 22`)이었고, 같은 문서에 적힌 엔진 재실행은 **실시간 입력**(`HOLD 37 / FAIL 13`)이라 동일 입력 비교가 아니었다. 이번 보고서의 §5가 실제 동일 입력 전후 비교다.
8. **테스트 1건 실패 상태로 커밋**됐다: `tests/test_v3_4_hold.py::test_hsy_quality_does_not_replace_total_when_valuation_disappears` 가 `WATCH` 를 기대하지만 `base 8.98% < 20% → HOLD` 규칙과 충돌.

## 2. 구현 내용

### 2-1. 1986 Owner Earnings — 근거가 있을 때만

| 항목 | 구현 |
|---|---|
| 정의 | `OE = 보고이익 + D&A(SBC 가산 제외) − 유지 CapEx − 유지 운전자본` (`math_engine.derive_years`) |
| 근거 경로 ① | Company Facts **custom 개념**: `config.MAINTENANCE_CONCEPT_PATTERNS`(예 `MaintenanceCapitalExpenditures`)와 이름이 맞고 해당 회계연도 말·기간(340~385일)이 맞는 사실. `taxonomy:concept`·`accn`·`form`·`filed`·기간을 계보로 남긴다 (`maintenance.concept_index`/`_candidates_from_index`) |
| 근거 경로 ② | **사람이 원문에서 확인한 근거 파일**: `SCREENER_MAINTENANCE_EVIDENCE`(기본 `data/v3/maintenance_evidence.json`). 티커 또는 CIK 키, 구성요소마다 `value`+`source` 필수. 형식은 `docs/maintenance_evidence.md` |
| 둘 다 없을 때 | `0`·추정치를 넣지 않고 **`OE=N/A`** (`dcf.status="unavailable"`, `dcf.reason="OE_UNVERIFIED"`, `dcf.oe.status="missing"`, `oe.periods_missing` 에 결측 연도·구성요소) |
| 미래 공시 차단 | 근거 레코드의 `filed > as_of` 는 사용하지 않음(테스트로 고정) |
| 출처 없는 숫자 | `"maintenance_capex": 123` 처럼 숫자만 있으면 `source_missing` 으로 거부(테스트로 고정) |
| 노출 | 연도별 `financials.years[].maintenance_evidence`(구성요소 값·출처·서식·접수번호·제출일·기간·거부 사유), 회사 요약 `financials.oe_evidence`, 판정용 창 `valuation.dcf.oe`(`periods_used`·`periods_missing`·`sources`·`average_5y`·`average_3y`·`median_5y`·`negative_years_in_window`) |

### 2-2. 판정 규약 (`math_engine.verdict`)

판정 순서(앞이 우선):

1. **하드 게이트 FAIL → FAIL.** 근거가 비어 있어도 HOLD 로 덮지 않는다.
2. **근거 부족 → HOLD**: 핵심 입력 결측, 커버리지 미달, 질 점수 없음, 밸류에이션 없음(`OE=N/A` 포함),
   evidence mismatch, 게이트 평가 불가, 시총 N/A, `A`·`B` 한쪽 누락.
3. **PASS**: 총점 ≥ 75 **그리고** `base` 안전마진 ≥ 20% **그리고** 스트레스 5종 각각 ≥ 0%
   (① bear ② 영구성장 0% ③ 할인율 `r0+1%p` ④ `A`/`B` 낮은 쪽 ⑤ 1986 OE 3년 평균)
   **그리고** `A`·`B` 교차검증 존재.
4. **가정 민감도 HOLD**: `base < 20%`, 스트레스 하한 < 0%, `A`·`B` 가 20% 문턱을 사이에 둠,
   3년/5년 평균 판정이 갈림.
5. 총점 ≥ 55 → WATCH, 미만 → FAIL.
6. HOLD 는 `hold_category`(`evidence`=근거 부족 / `assumption`=가정 민감도)와
   `hold_reasons.{evidence,assumption}` 로 사유를 나눈다. **중복 사유는 양쪽 목록에 모두 남기고,
   대표 범주는 '근거 부족'을 우선**한다(데이터가 없으면 가정을 논할 수 없다).

부수 정리:
- `sensitivities` 는 **표시용**으로만 쓴다(영구성장 2.5%, 할인율 `r0−1%p`, 10년, OE 중앙값, A/B 각각).
  PASS 차단은 `stress_checks` 5종만 한다.
- 10년에서만 PASS 인 경우(`base_5y < 20% ≤ base_10y`)는 `period_checks.pass_only_at_10y=true` 로 남기고,
  `base_5y < 20%` 규칙에 따라 HOLD 다.
- 운전자본 정규화(`(매출채권+재고−매입채무)/매출` 최근 5년 중앙값 × 당해 매출 증분)를
  `derived[].working_capital_normalized` 로 **별도 병기**한다. 1986 OE 계산에는 넣지 않는다(원문식과 다른 값이므로).
- GP/A 설명에서 외부 원전 귀속 문구를 제거: `"GP/A = 매출총이익 / 총자산 (수익성·자산효율 지표 — 팀 설계, 외부 원전 귀속 없음)"`.
- 버전: schema `3.5.0`, formula `v3-math-1.5.0`, rule `v3-rules-1.2.0`, data `v3-data-1.6.0`. `docs/api_v3_contract.md` 갱신.

### 2-3. 손대지 않은 것(사용자 유지 지시 항목)

- FAIL 우선순위: 게이트 FAIL 은 어떤 경우에도 FAIL (§2-2 1번, 테스트 `test_confirmed_gate_fail_stays_fail_even_when_oe_unverified`).
- `base` 안전마진 20% 미만 HOLD: 유지, 사유 문구만 HOLD 로 정정.
- `A`/`B` 한쪽 누락 또는 20% 문턱 걸침 HOLD: 유지, 판정을 `cross_check`·`stress_checks` 로 명시화.
- 판정 기준값·산식의 임의 변경 없음: 1단계 확정안(§3.4~3.5) 값만 사용. 새 상수는 `OE_BASE_YEARS=5`,
  `OE_COMPARE_YEARS=3`, `OE_STRESS_FLOOR=0.0`(확정안 값)과 근거 파일 경로뿐이다.

## 3. 테스트

| 체크아웃 | 명령 | 결과 |
|---|---|---|
| `70dc28cc` (1차 수정 전) | `PYTHONPATH=src python3 -m pytest -q` | **1 failed, 293 passed in 2.15s** |
| `8b05acb` (1차 수정 후) | 같은 명령 | **313 passed** (실패 0) |
| `de7dfcf` (2차 수정 전) | 같은 명령 | **313 passed** |
| `11497ef` (2차 수정 후) | 같은 명령 | **373 passed in 3.08s** (신규 60건: `test_stage2_oe_evidence_strict.py` 52 · `test_stage2_cash_provenance.py` 8) |

수정 전 실패 1건은 뮤즈 커밋에 이미 있던 `tests/test_v3_4_hold.py::test_hsy_quality_does_not_replace_total_when_valuation_disappears`
(`base 8.98%` 인데 `WATCH` 기대 → 새 규칙상 `HOLD`). 뮤즈의 `tests/test_stage2_pass_reliability.py`(4건)는
가상 근거를 전제로 한 얕은 테스트라 삭제하고 `tests/test_stage2_oe_evidence.py`(23건)로 대체했다.

신규 테스트가 고정하는 것:

| 묶음 | 테스트 |
|---|---|
| OE=N/A | 근거 없음 → `OE_UNVERIFIED`·HOLD(근거 부족), 출처 없는 숫자는 근거 아님, 5년 미만이면 5년 평균 N/A(3년 비교는 계산), 구성요소 한쪽 누락 시 N/A |
| 근거 계보 | 출처·기간이 있는 값만 채택, `filed > as_of` 무시, Company Facts custom 개념 채택(계보 포함), 수리·유지비(`CostMaintenance`)는 오인하지 않음 |
| 우선순위 | 게이트 FAIL + OE=N/A → **FAIL 유지**, `A`·`B` 누락 → 근거 부족 HOLD, A·B 문턱 걸침 → 가정 민감도 HOLD |
| 판정 규약 | `base<20%` HOLD, 스트레스 하한 < 0 HOLD, 3년/5년 갈림 HOLD, PASS 는 5종 전부 ≥ 0 일 때만 |
| 분류 | HOLD 는 항상 범주를 갖고, 중복 사유는 양쪽 목록에 남으며 대표 범주는 근거 부족 |
| 정리 | GP/A 설명에 외부 원전 귀속 문구 없음, 정규화 운전자본은 별도 참고치(OE 불변) |
| 2-2 문서 실공시 값 회귀 | V 2010-01-27 표지주식수 → `stale_shares`·`age_days=6166`, INTU 총차입금 `6,922,000,000`, ADBE 총차입금 `6,363,000,000` |

## 4. 50종목 전후 실제 엔진 실행 (동일 입력)

### 4-1. 입력 고정 (2-1과 동일)

| 입력 | 값 |
|---|---|
| SEC 재무 사실 | `data/v3/cache/companyfacts/CIK*.json`, `filed <= 2026-12-15` |
| 가격 | `out/v3_3_screen.json` 의 50종목 `price`(저장 스캔 시점) |
| 무위험수익률 | `out/v3_3_analyze_HD.json` → `valuation.risk_free_10y = 0.04839` |
| 분할 | `splits=[]`, `api_status=unavailable`(두 실행 동일) |
| `as_of` | `2026-12-15` |
| 네트워크 | 0건(조회 함수 monkeypatch) |

### 4-2. 실행 명령

```bash
# 수정 전 70dc28cc (worktree ../repo_before) / 수정 후 8b05acb — 같은 러너, PYTHONPATH만 교체
cd <체크아웃>
PYTHONPATH=src python3 scripts/replay_frozen_inputs_stage2.py \
  --screen out/v3_3_screen.json --rate-analysis out/v3_3_analyze_HD.json \
  --ticker-index data/v3/cache/company_tickers.json \
  --facts-dir data/v3/cache/companyfacts --cutoff 2026-12-15 --out <출력경로>
```

`scripts/replay_frozen_inputs_stage2.py` 는 2-1 러너(`work/stage2_2/replay_50_saved_inputs.py`)와 같은 절차이며,
`math_engine.analyze(data.build_company_data(...))` 로 **실제 엔진 함수**를 호출한다(라벨 덧씌우기 아님).

### 4-3. 실제 출력 원문

```
# 70dc28cc (수정 전)
50 rows; {'HOLD': 37, 'FAIL': 13}; 0 failures
hold_category: {'NONE': 50} / dcf_reason: {'OE_UNVERIFIED': 50}
oe_status: {'NONE': 50} / cross_check: {'NONE': 50}

# 8b05acb (수정 후)
50 rows; {'HOLD': 37, 'FAIL': 13}; 0 failures
hold_category: {'evidence': 37, 'NONE': 13} / dcf_reason: {'OE_UNVERIFIED': 50}
oe_status: {'missing': 50} / cross_check: {'NONE': 50}
```

### 4-4. 라벨 분포

| 구분 | PASS | WATCH | FAIL | HOLD | 처리/실패 |
|---|---:|---:|---:|---:|---:|
| 저장 스캔(`8da0fc6`, 12-16 16:43) | 1 | 27 | 22 | 0 | 50 / 0 |
| `8da0fc6` 재실행(참고, 같은 고정 입력) | 1 | 27 | 22 | 0 | 50 / 0 |
| `70dc28cc` (수정 전) | 0 | 0 | 13 | 37 | 50 / 0 |
| `8b05acb` (수정 후) | 0 | 0 | 13 | 37 | 50 / 0 |

### 4-5. 바뀐 종목 — 수정 전 → 수정 후: **0종목**

라벨이 바뀐 종목은 없다. 이유는 **원문확인 + 계산**:

- `70dc28cc` 는 `oe_5y = _avg("oe_1986", 5)` 를 쓰고, `oe_1986` 은 `maintenance_capex`·`maintenance_working_capital` 이
  모두 있어야 계산된다. 그런데 `70dc28cc` 의 `data.py` 는 이 두 값을 **한 번도 채우지 않는다**(테스트 팩토리에만 있었다).
- 따라서 수정 전에도 50종목 전부 `dcf.reason = OE_UNVERIFIED` → `blocked` → HOLD(또는 게이트 FAIL 은 FAIL)였다.
- 이번 작업은 이 우연을 **공시 근거 기반 규칙으로 고정**하고, 판정·민감도·교차검증 계산의 결함을 고친 것이다.
  라벨이 움직이는 조건(유지투자 근거가 있는 종목)은 고정 입력에 없다(§5).

### 4-6. 저장 스캔 대비 전이(참고)

| 전이 | 종목 수 | 종목 |
|---|---:|---|
| WATCH → HOLD | 27 | AAPL·MSFT·GOOGL·META·NVDA·COST·HD·KO·PG·CL·KMB·ADP·HSY·JNJ·UNH·NKE·V·MA·TXN·QCOM·ORCL·CSCO·INTU·AMAT·LMT·GD·UPS |
| PASS → HOLD | 1 | ADBE |
| FAIL → HOLD | 9 | AMZN·WMT·TGT·ABT·MRK·DIS·CAT·DE·ITW |
| FAIL → FAIL | 13 | 아래 §4-8 |

`FAIL → HOLD` 9종목은 저장 스캔에서 **총점 미달(41.0~54.8)** 로 FAIL 이었지만, 현재 규칙에서는
하드 게이트 탈락이 아니고 밸류에이션 근거가 없어(`OE=N/A`) 총점을 계산하지 않는다 → HOLD.
즉 "확인된 FAIL(하드 게이트 탈락)"이 아니라 "불완전한 밸류에이션으로 계산된 총점"이었으므로
재가중 금지 규칙에 따라 HOLD 가 맞다(해석).

### 4-7. HOLD 세부 분류 (수정 후)

| 범주 | 종목 수 | 사유 코드 구성 |
|---|---:|---|
| **근거 부족(evidence)** | **37** | 전부 `INSUFFICIENT_DATA`+`OE_UNVERIFIED`+`VALUATION_INCOMPLETE`. 겸해서 `MISSING_CORE_INPUT` 22(대부분 `gpa`), `GATE_INPUT_MISSING` 7(분할 미제공·ITW 순이익 태그 없음), `STALE_SHARES`+`MARKET_CAP_NA` 2(V·HSY) |
| **가정 민감도(assumption)** | **0** | 이 입력에서는 A/B·스트레스 계산 전에 OE가 N/A라 도달하지 않음 |

집계 기준: 한 종목에 사유가 여러 개면 `hold_reasons.evidence`·`hold_reasons.assumption` **양쪽에 모두** 기록하고,
대표 범주는 근거 부족 우선. 위 표는 대표 범주 기준 건수다(합 37). 가정 민감도 규칙 자체는
§3의 단위 테스트로 고정했다.

### 4-8. FAIL 13종목과 사유

| 티커 | 하드 게이트 사유 |
|---|---|
| LOW | `NET_DEBT_OVER_5X_NI`, `NEGATIVE_EQUITY` |
| PEP | `NET_DEBT_OVER_5X_NI` |
| MDLZ | `NET_DEBT_OVER_5X_NI` |
| GIS | `NET_DEBT_OVER_5X_NI` |
| TMO | `NET_DEBT_OVER_5X_NI` |
| MCD | `NEGATIVE_EQUITY` |
| SBUX | `NEGATIVE_EQUITY` |
| AXP | `NET_DEBT_OVER_5X_NI` |
| CRM | `NET_DEBT_OVER_5X_NI`, `SHARE_DILUTION` |
| MMM | `NET_DEBT_OVER_5X_NI` |
| FDX | `NET_DEBT_OVER_5X_NI` |
| CSX | `NET_DEBT_OVER_5X_NI` (+`GATE_INPUT_MISSING`: 분할 미제공) |
| VZ | `NET_DEBT_OVER_5X_NI` |

전원 `OE_UNVERIFIED` 도 함께 남지만 **라벨은 FAIL** 이다(FAIL 우선순위 유지, 계산).

## 5. 유지투자 공시 근거 — 50종목 실측

| 확인 | 결과 | 검증 상태 |
|---|---|---|
| Company Facts 전체 namespace 에서 유지투자 개념(custom 포함) 검색 | 50종목 × 10년 창, **후보 0건** | 계산(`maintenance.concept_candidates` 로 50 CIK 스캔) |
| `data/v3/maintenance_evidence.json` | 저장소에 없음(파일 없음 = "근거 없음" 처리) | 원문확인 |
| 결과 | 50종목 전부 `dcf.oe.status="missing"`, `OE=N/A` | 계산 |
| 명명 주의 | `CostMaintenance`(수리·유지비), `MaintenanceRevenue` 같은 개념 9개가 캐시에 있으나 유지 CapEx가 아니다 → 패턴에서 제외 | 원문확인 |

**해석**: 표준 XBRL에 '유지'와 '성장'을 구분한 설비투자 태그가 없으므로, 50종목은 10-K MD&A·주석을 사람이 읽어
근거를 넣기 전까지 PASS가 나오지 않는다. 이것이 이번 단계의 의도된 결과다(가짜 0·추정치 금지).

## 6. 1986 OE 계산 경로 동작 확인 (HD 1종목 · 입력은 **가상**)

실공시 캐시(HD)에 **가상의** 유지투자 근거를 넣어 판정 사슬이 실제로 계산되는지 확인했다.
**이 근거 값은 실제 공시가 아니라 규칙 확인용 가상 입력이다**(파일: `work/stage2_pickle_impl/hd_synthetic_evidence.json`, 저장소에 커밋하지 않음).

| 항목 | 값 |
|---|---|
| OE 5년 평균 / 3년 평균 / 중앙값 | 17,036,300,000 / 16,275,333,333 / 16,588,000,000 |
| A(OCF−CapEx) 5년 / B(OCF−D&A) 5년 | 14,483,600,000 / 14,584,800,000 |
| DCF 상태 | `ok` (OE 근거 5년 완비) |
| base 안전마진 | **−59.36%** (가격 대비 크게 고평가) |
| 스트레스 5종 | 전부 `fail`(bear −79.5%, g=0% −80.7%, r0+1%p −79.5%, A/B 낮은쪽 −87.5%, OE 3년 −66.8%) |
| 판정 | **HOLD · 가정 민감도**, 총점 60.82(질 83.33) |
| 정규화 운전자본(최신) | 531,955,214 (별도 참고치, OE 미반영) |

즉 근거가 있으면 ①OE 5년 평균 → ②DCF → ③A/B 교차검증 → ④스트레스 5종 → ⑤HOLD/PASS 판정이 모두 계산된다.
이 종목이 PASS가 아닌 것은 가격이 내재가치보다 높아서다(가정 민감도 HOLD).

## 7. 미검증 · 한계 (반드시 `미검증`으로 남김)

| 항목 | 상태 |
|---|---|
| 50종목 실제 유지 CapEx·유지 운전자본 공시 근거 | **미검증** — 근거가 없어 OE는 전부 N/A다. 10-K MD&A·주석 자동 추출은 구현하지 않았다(사람 검토 입력 또는 custom 태그 경로만) |
| OE가 음수인 종목의 `NEGATIVE_OWNER_EARNINGS` 경로 | **미검증**(고정 입력에서는 OE=N/A가 먼저 걸려 도달하지 않음). 합성 테스트로는 확인(음수 → DCF 생략) |
| 판정 스프레드(OE yield)의 입력 | 여전히 `A = OCF − CapEx` TTM 이다. 1986 OE TTM 은 연차 근거만 있어 만들 수 없다 — **미구현**(문서화만) |
| 분할 조정 주식수 | 저장 입력에 분할이 없어 AAPL·NVDA·WMT·CSX 의 주주환원 점수 일부가 빠진다(2-1 §4와 동일 한계) |
| 뮤즈 환경 독립 재현 | **미검증**(내 실행만) |
| Docker 빌드·실브라우저/모바일 화면 | **미검증**(이번 범위 아님). `hold_category` 를 화면에 표시하는 UI 배선도 하지 않았다(응답 필드만 추가) |
| 10년 비교·영구성장 2.5%·`r0−1%p` | 계산·표시만 하고 PASS 근거로 쓰지 않음(설계대로) |

## 8. 재현 명령 (최종 SHA 기준)

```bash
git clone https://github.com/bakbakmouse-pixel/philosophy-stock-screener.git
cd philosophy-stock-screener && git checkout stage2/pass-reliability-oe-na

# 캐시(저장소에 커밋하지 않음) 준비: data/v3/cache/companyfacts/CIK*.json, data/v3/cache/company_tickers.json
PYTHONPATH=src python3 -m pytest -q
PYTHONPATH=src python3 scripts/replay_frozen_inputs_stage2.py \
  --screen out/v3_3_screen.json --rate-analysis out/v3_3_analyze_HD.json \
  --ticker-index data/v3/cache/company_tickers.json \
  --facts-dir data/v3/cache/companyfacts --cutoff 2026-12-15 --out /tmp/stage2_replay.json
```

기대 출력: `396 passed` / `50 rows; {'HOLD': 37, 'FAIL': 13}; 0 failures` /
`hold_category: {'evidence': 37, 'NONE': 13} / dcf_reason: {'OE_UNVERIFIED': 50}` /
`oe_status: {'missing': 50} / cross_check: {'NONE': 50}`.

## 9. 산출물 경로

- 재현 결과(수정 전/후/기준선): `work/stage2_pickle_impl/out/screen_before_stage2.json`, `screen_after_stage2.json`, `screen_baseline_8da0fc6.json`
- 테스트 출력: `work/stage2_pickle_impl/out/pytest_before_70dc28cc.txt`, `pytest_after_8b05acb.txt`
- HD 가상 근거 확인: `work/stage2_pickle_impl/out/hd_synthetic_evidence_result.json` (근거 파일 `hd_synthetic_evidence.json` — 가상)
- 코드: `src/screener_v3/maintenance.py`(신규), `data.py`·`math_engine.py`·`config.py`·`service.py`(수정)
- 재현 러너: `scripts/replay_frozen_inputs_stage2.py`(신규), 테스트 `tests/test_stage2_oe_evidence.py`(신규 23건)
- 2차(Dot 지적 2건) 산출물: `downloads/stage2_dot_fixes/` — 아래 §10-3 표(입력·결과 파일 SHA256 포함)
- 2차 테스트: `tests/test_stage2_oe_evidence_strict.py`(52건) · `tests/test_stage2_cash_provenance.py`(8건)
- 3차(회사 일치·재현 번들) 산출물: `docs/reviews/repro_stage2/`(결과·체크섬·감사·검사기·README, 커밋됨) ·
  `downloads/stage2-repro-34a166d.zip`(공개 URL 에서 내려받은 바이트 그대로) · `downloads/stage2_dot_fixes/`
- 3차 코드: `src/screener_v3/maintenance.py`(`normalize_cik`·`company_identity_reasons`·`load_evidence_file`·`attach_evidence`),
  `src/screener_v3/math_engine.py`(`derive_years`·`_evidenced`), `src/screener_v3/config.py`(RULE_VERSION), `docs/maintenance_evidence.md`
- 3차 스크립트: `scripts/build_stage2_repro_bundle.py`, `scripts/audit_stage2_company_identity.py`, 테스트 `tests/test_stage2_oe_company_identity.py`(23건)

## 10. 2차 — Dot 지적 2건 수정 (기준 `de7dfcf` → 코드 `11497ef`)

Dot 검수가 지적한 **두 건만** 새 커밋으로 고쳤다. 이미 통과한 부분(판정 규약·HOLD 분류·스트레스 5종·FAIL 우선순위)은 건드리지 않았다.
`git commit --amend`·`git push --force`·`main` 병합·배포·3단계 착수는 하지 않았다(원문확인: `git log`).

| 커밋 | 내용 |
|---|---|
| `9bfca51` | (1) OE 공시 근거 4중 검증 + (2) 현금 값-출처 일치(당시 잔액은 '10-K 무조건 우선') + 회귀·문서 |
| `34cb3c5` | 잔액 계보 선택을 **값 불변**으로 좁힘(같은 값이면 10-K 계보, 값이 다르면 최신 값+그 공시 계보) — 50종목 수치 변화 0 |
| `11497ef` | `rejection_counts` 는 **제시된 근거의 거부 사유만** 집계(`not_reported` 제외) |
| (이 문서 커밋) | 이 보고서 갱신. 브랜치 최종 SHA |

버전: schema `3.5.0 → 3.6.0`, rule `v3-rules-1.2.0 → v3-rules-1.3.0`, data `v3-data-1.6.0 → v3-data-1.7.0`.
formula(`v3-math-1.5.0`)는 **바꾸지 않았다**(산식·판정 기준 변경 없음).

### 10-1. (1) OE 공시 검증 — 유지 CapEx·유지 운전자본 각각 4중 검사

`src/screener_v3/maintenance.py` 가 두 경로(**사람이 확인한 근거 파일** · **Company Facts custom 개념**)를 같은 규칙으로 검사한다.

| 검사 | 규칙 | 거부 코드 |
|---|---|---|
| ① 제출일 | `filed` 가 ISO 날짜여야 하고 `filed <= as_of`. 누락·형식 오류도 거부(이전 코드는 `filed` 없는 값을 통과시켰다) | `filed_missing` · `filed_invalid` · `filed_after_as_of` |
| ② 대상 회계연도 | `period_end` 가 그 해 회계연도 말과 같아야 하고, 선언된 `fiscal_year`/`fy` 가 그 기간의 회계연도와 맞아야 한다(1~6월 결산은 전년도 라벨 허용). Company Facts 는 `fy`(제출 회계연도)가 대상 연도보다 이전일 수 없고, `start`~`end` 가 연차(340~385일)여야 한다 | `period_mismatch` · `period_invalid` · `period_not_annual` · `fiscal_year_mismatch` · `fiscal_year_invalid` |
| ③ 단위 | `unit` 이 **`"USD"` 여야** 한다. `EUR`·`KRW`·`shares`·`USD/shares`·누락 거부(이전 코드는 `unit` 없으면 `USD` 로 간주했다) | `unit_not_usd` · `unit_missing` |
| ④ 필수 출처 | `source`(또는 concept)·`accn`·`form`·`filed`. 구성요소에 없으면 **같은 레코드(같은 공시)** 값을 상속하되, 상속 후에도 비면 거부 | `source_missing` · `accn_missing` · `form_missing` |

- 거부는 그 구성요소만 계산에서 빼고(`0`·추정치 대체 없음), 두 구성요소가 모두 통과해야 그 해 OE 입력이 된다.
  통과 근거가 없으면 `dcf.reason = "OE_UNVERIFIED"`, `dcf.oe.status = "missing"` → 후보는 `HOLD`(근거 부족).
  하드 게이트로 **확인된 FAIL 은 FAIL 유지**(`test_confirmed_gate_fail_stays_fail_with_rejected_evidence`).
- 거부 사유는 `financials.years[].maintenance_evidence.rejected[]`(근거 파일)·`candidate_rejections[]`(Company Facts 후보)에
  `component`·`path`·`reason`·`reasons`·`labels` 로 남고, 요약 `financials.oe_evidence.rejection_counts` 에 코드별 건수가 집계된다.
- 엔진(`math_engine.derive_years._evidenced`)이 같은 규칙을 **한 번 더** 검증한다(테스트 팩토리·저장 번들처럼
  `maintenance` 를 거치지 않고 들어온 값도 통과해야 OE 에 들어간다).
- 회귀 `tests/test_stage2_oe_evidence_strict.py` **52건**: 정상 2 + 구성요소별 거부 15×2 + 레코드 상속 2 +
  Company Facts 거부 5×2 + 비-USD 개념 2 + 다른 기간 1 + `OE=N/A`·HOLD 1 + FAIL 유지 1 + 엔진 재검증 2 + 1월 결산 라벨 1.

### 10-2. (2) 현금 출처 일치 — 값·기간·제출일·접수번호·서식은 같은 행에서만

**(a) 확인한 결함(원문확인·계산).** 10-Q 는 재무상태표 비교 열에 **직전 회계연도 말 잔액**을 다시 싣는다.
이전 `edgar._annual_instant` 는 같은 `end` 에서 **최근 제출본**을 골랐기 때문에, FY2024-12-31 현금 300(10-K, filed 2025-02-14)의
출처가 그 값을 비교 열로 담은 10-Q(filed 2025-05-01)의 접수번호·서식으로 바뀌었다. 실제 재현(가상 payload, 회귀 테스트):

```
OLD  value=12155062500.000002 period=2024-12-31 form=10-Q accn=0000000000-25-000002 filed=2025-05-01
     (그 10-Q 의 자기 분기 열은 180, 비교 열만 300 — 값과 출처가 다른 열/공시에서 오는 경로)
NEW  value=12155062500.000002 period=2024-12-31 form=10-K accn=0000000000-26-000002 filed=2025-02-14
     lineage_status=same_filing
```

**(b) 수정.**
1. `edgar._pick_instant_row` — 같은 `end` 의 여러 행 중 ① **값은 최근 제출본**(재작성·재분류 반영) ② 그 값과 **같은 값**을
   연간 공시(`10-K`·`10-K/A`)가 싣고 있으면 **그 행의 계보**(`accn`·`form`·`filed`)를 쓴다(값 불변) ③ 값이 다르면 최근 값 + 그 행의 계보.
   어느 경우에도 값과 출처는 **한 행**에서만 온다.
2. `data.extract_financials` — 연차 레코드에 `{field}__period_end/__filed/__accn/__form` 을 함께 남긴다(이전엔 `__filed` 까지만).
   `build_latest_balance_sheet` 는 `cash_source{period_end,form,accn,filed,value,basis,snapshot_status}` 를 노출한다.
3. `math_engine.build_evidence` — 현금 값의 출처를 **값 일치로** 고른다(기간만 같은 다른 행의 접수번호를 빌리지 않는다).
   스냅샷 기준일(`snap.as_of`)·서식을 기본값으로 붙이지 않으며, 특정 불가 시 `accn`·`period`·`form` 을 비우고
   `lineage_status="incomplete"` 로 남긴다. `source_basis` 는 `latest_balance_sheet_snapshot` /
   `annual_fiscal_year_end_fallback` / `latest_fiscal_year_end` / `unidentified`.
4. 회귀 `tests/test_stage2_cash_provenance.py` **8건**: Dot 예시 그대로(연간 300 vs 분기 180) · 비교 열이 같은 값을 다시 싣는 경로 ·
   재작성으로 값이 갈리는 경우 · 분기 현금이 있을 때 10-Q 를 그대로 쓰는 대조군 · 엔진 내부 연간 대체 경로 ·
   계보 없을 때 10-Q 식별자 미대여 · `latest_bs.cash_source` · 연차 레코드 `{field}__accn/__form`.

**(c) 판단한 것(해석).** 10-K 와 10-Q 비교 열의 값이 **다를 때**(예: FDX FY2026-05-31 현금 10-K 13,311백만 vs 10-Q 13,060백만)는
최신 값(13,060백만)과 그 10-Q 의 계보를 쓴다. 50종목 수치를 바꾸지 않기 위한 선택이기도 하고, as_of 시점에 최신 공시가
재작성을 반영한다는 기존 관례(`_newer`·"최근 제출본 우선")와도 맞는다. 다만 **어느 쪽이 그 회사에 옳은 값인지는 확인하지 않았다**(§10-6).

### 10-3. 50종목 전후 실실행 (동일 고정 입력)

```bash
# 수정 전: de7dfcf 체크아웃 / 수정 후: 11497ef — 같은 러너·같은 입력
PYTHONPATH=src python3 scripts/replay_frozen_inputs_stage2.py \
  --screen out/v3_3_screen.json --rate-analysis out/v3_3_analyze_HD.json \
  --ticker-index data/v3/cache/company_tickers.json \
  --facts-dir data/v3/cache/companyfacts --cutoff 2026-12-15 --out <출력경로>
```

| 입력(경로) | 저장소 포함 | SHA256 |
|---|---|---|
| `out/v3_3_screen.json` (50종목 가격·저장 라벨) | 커밋됨 | `c47700e5504622ae79b522d0297a69d1b6f2f89c47a6218d7246d9c58412efde` |
| `out/v3_3_analyze_HD.json` (`risk_free_10y=0.04839`) | 커밋됨 | `ce0260022679c5b0d9c7b03760ed74bfff012384a3dc65867acf94983eaf1324` |
| `data/v3/cache/company_tickers.json` | **미포함(ignored)** | `093c775fbbc1ba7c4004b80b1f85f76557334b11286a4fa30fc7023b8dfcd3de` |
| `data/v3/cache/companyfacts/CIK*.json` 50개 | **미포함(ignored)** | 파일별 SHA256 50줄: `downloads/stage2_dot_fixes/companyfacts_checksums.txt` (이 목록 파일 자체의 SHA256 `7f4aaed03141e671abd098656bdd84b5567596b131f45fa5d002274ed1c7a893`, 50개 접수번호 순 해시 결합 `45b6c17faeac009c1dbd60c8d32eced3af7dea5ec46d429c90c8a79390689f0d`) |
| `scripts/replay_frozen_inputs_stage2.py` | 커밋됨(`11497ef`) | 러너 변경 없음(2-1 러너와 같은 절차) |

| 결과 파일 | SHA256 | 내용 |
|---|---|---|
| `downloads/stage2_dot_fixes/replay_50_before_de7dfcf.json` | `90f870390b5e2d226aa339729b1dbcd78d0bf144fd38beb1dd62e12f6384cb2c` | 수정 전 실행(50행 전부) |
| `downloads/stage2_dot_fixes/replay_50_after_11497ef.json` | `c0f1f2da0293366eef803694a5e4b4c090ae5899c6b8a3544cb074731ba3876f` | 수정 후 실행(50행 전부) |
| `downloads/stage2_dot_fixes/replay_50_before_after_rowdiff.json` | `e53dc3fa048dcb51f89dcd9b47411122b9a66017a4d5221c8b735c3442ef7e05` | 행 단위 비교(변경 필드 0) |
| `downloads/stage2_dot_fixes/replay_50_after_11497ef.txt` | `29181e7a442d45917f4cf8ae925ced7007c0162d707fade04a8b1531832c2d55` | 실행 표준출력 |
| `downloads/stage2_dot_fixes/pytest_final_11497ef.txt` | `71dacf9e16ba20fa04d344f392350a659a60c6ab327e1ee648b4f666e17e9424` | 전체 테스트 출력(`373 passed in 3.08s`) |
| `downloads/stage2_dot_fixes/cash_lineage_audit_11497ef.json` | `5711f9fdcfeb3f486f9512529db0c5a6cf63430e6cb900c6b0d65940b220bfb3` | 50종목 현금 값-출처 감사 원자료 |
| `downloads/stage2_dot_fixes/oe_and_cash_audit_11497ef.json` | `8f0bf3b7431e8afa8813b4b6bbfa4e4085c46453979f1a0d9bb3080a79fa5780` | 50종목 OE 거부 집계·현금 계보 집계 |
| `downloads/stage2_dot_fixes/hd_synthetic_evidence_result_11497ef.json` | `6edf46258d0fcb876634852e984d38b516504a67c325e365d8a64525ac3160a5` | HD 가상 근거 판정 사슬(가상 입력) |
| `downloads/stage2_dot_fixes/hd_synthetic_11497ef.txt` | `70bdebcb392ede87e4269a870a3af6eafac5d6f9faeb115bd585280acbd3360a` | 위 실행 표준출력 |
| `downloads/stage2_dot_fixes/input_checksums.txt`·`companyfacts_checksums.txt` | `17c91cdc…e2f6` · `7f4aaed0…a893` | 입력 체크섬 목록 |

실제 출력(양쪽 동일):

```
50 rows; {'HOLD': 37, 'FAIL': 13}; 0 failures
hold_category: {'evidence': 37, 'NONE': 13} / dcf_reason: {'OE_UNVERIFIED': 50}
oe_status: {'missing': 50} / cross_check: {'NONE': 50}
```

- **행 50개 필드 전부 동일**(`identical_rows: true`, 변경 필드 0). 라벨·총점·질점수·안전마진·시총·`reason_codes`·
  `hold_category`·`oe_status` 모두 그대로다. 실행 파일 해시가 다른 이유는 `rule_version`(`v3-rules-1.2.0` → `v3-rules-1.3.0`) 한 필드뿐이다.
- 행 배열의 정규화 해시(양쪽 동일): `0436970dd978a2a5022caedca2ffc5a7927dcd548cc7025a250527c5dca40ade`.
- 참고: 중간 커밋 `9bfca51` 은 잔액을 '10-K 무조건 우선'으로 골라 KMB·ITW·FDX 3종목의 **연간 잔액 값**을 바꿨고
  (질점수 KMB 84.17→84.06, ITW 75.65→75.64, FDX 50.48→50.50, 라벨 불변), `34cb3c5` 에서 값 불변 규칙으로 좁혀 되돌렸다.
  최종 SHA 에서 50종목 수치 변화는 0이다.

### 10-4. 50종목 실측 감사 (수정 후)

| 확인 | 결과 | 검증 상태 |
|---|---|---|
| 현금 값-출처 일치(값·기간·`accn`·`filed`·`form` 이 원사실 한 행과 일치) | **50/50 `same_filing`, 불일치 0** (`cash_lineage_audit_11497ef.json`) | 계산 |
| 현금 계보 기준 | 50/50 `latest_balance_sheet_snapshot`(이 입력에서는 모든 종목의 최신 잔액이 2026년 10-Q/10-K라 연간 대체 경로 미발동) | 계산 |
| OE 근거 거부 | `rejection_counts = {}` — 제시된 근거가 없어 거부된 값도 없다 | 계산 |
| OE 근거 후보 | Company Facts custom 개념 후보 **0건**(50종목×10년) | 계산 |
| OE 상태 | 50/50 `missing` → `OE=N/A`·HOLD(근거 부족), FAIL 13 은 FAIL 유지 | 계산 |
| HD 가상 근거 판정 사슬 | OE 5년 평균 `17,036,300,000` · 3년 `16,275,333,333` · 중앙값 `16,588,000,000`, base `−59.36%`, 스트레스 5종 전부 fail, `HOLD · 가정 민감도`, 총점 60.82 — **입력은 가상**(`hd_synthetic_evidence_full.json`, 커밋 안 함) | 계산(입력 가상) |

> 2차에서 HD 가상 근거 파일을 `unit`·`accn`·`form`·`fiscal_year` 까지 채운 판으로 교체했다(이전 파일의 4개 연도 레코드는
> `accn`·`form`·`unit` 이 없어 새 규칙에서는 거부된다 — 그 거부가 곧 (1)의 의도된 동작이다). 값 자체는 이전과 같은 가상 값이다.

### 10-5. 최종 SHA 자체 검증

- 새 커밋 푸시 후 `git status` 깨끗함, `git rev-parse HEAD` == `git ls-remote origin stage2/pass-reliability-oe-na` 확인.
- 최종 SHA 워킹트리에서 전체 테스트와 50종목 재실행을 **다시** 실행해 위 체크섬과 같은지 확인.
- 실행 기록(명령·표준출력·해시)은 `downloads/stage2_dot_fixes/final_verification.txt` 에 남겼다.
- 문서 수정은 코드·데이터를 바꾸지 않으므로 재실행 결과 해시가 동일하다. 커밋 순서: 코드(3커밋) → 이 문서 커밋(최종 SHA).

### 10-6. 미검증 · 한계 (2차 추가)

| 항목 | 상태 |
|---|---|
| 10-K MD&A·주석에서 유지 CapEx 를 자동 추출 | **미구현**. 근거 파일(사람 검토) 또는 Company Facts custom 태그만 |
| 10-Q 비교 열이 10-K 와 다른 값일 때 어느 쪽이 옳은가 | **미검증**. 현재는 최신 값 + 그 공시 계보를 쓴다(FDX FY2026-05-31 현금 13,311 vs 13,060백만). 재작성·재분류 여부를 회사별로 확인하지 않았다 |
| 근거 파일 형식의 소급 호환 | `unit`·`accn`·`form` 이 없던 기존 근거 레코드는 이제 거부된다(의도). 저장소에 커밋된 근거 파일은 없다 |
| 뮤즈·Dot 환경 독립 재현 | **미검증**(내 실행만) |
| 화면 배선 | `evidence.metrics.cash.lineage_status`·`maintenance_evidence.rejected` 를 UI 에 표시하지 않았다(응답 필드만) |
| 50종목 외 종목 확대 | **미검증**(고정 입력 50종목만) |
| 응답 크기 | 10년×2 구성요소의 `rejected`/`candidate_rejections` 로 응답이 커진다(50종목 실행 정상, 크기 측정은 하지 않음) |

## 11. 3차 — OE 근거 회사/CIK 일치 검증 + Dot용 재현 번들 (기준 `34a166d` → 코드 `f890c10`)

사용자 지시: `34a166d` 기준으로 **① OE 회사/CIK 일치 검증 ② Dot이 열 수 있는 재현 번들** 두 가지만.
이미 통과한 날짜·기간·단위 검증, 현금 출처 수정은 다시 손대지 않았다. `--amend`·`force push`·`main` 병합·배포·3단계 착수 없음.

### 11-1. 확인한 결함 (원문확인 — 이전 `load_evidence_file` 코드)

| 결함 | 내용 |
|---|---|
| ① 최상위 `list` 무조건 적용 | `elif isinstance(payload, list): rows = payload` — 근거 파일이 최상위 배열이면 **모든 종목**의 OE 입력이 됐다 |
| ② `records` 목록 단독 | 티커·CIK 키가 없어 매칭 실패 → 조용히 0건(거부 기록 없음). 의도가 불명확한 구조가 오류 없이 지나갔다 |
| ③ 레코드 내부 회사 미확인 | 키가 `HD` 여도 레코드가 `cik: LOW` 를 달고 있으면 그대로 썼다 |
| ④ 엔진 재검증에 회사 개념 없음 | `_evidenced` 는 값·출처·기간만 보고, 이 값이 어느 회사의 공시인지는 보지 않았다 |

### 11-2. 수정 (코드) — 회사가 확인되지 않은 근거는 OE 에 들어가지 않는다

| 규칙 | 구현 | 사유 코드 |
|---|---|---|
| ① 회사 확인 없는 일괄 구조 전면 거부 | `maintenance.load_evidence_file`: 최상위 `list`, 또는 키 없이 `records`/`record`/`data`/`years`/`items`/`rows` 목록만 있는 dict → 거부 | `company_key_missing` |
| ② 티커·CIK 키로 매칭 | 키 후보 `HD`·`354950`·`0000354950`·`CIK0000354950`, 매칭한 키를 `evidence_file.matched_key` 에 남김 | — |
| ③ 최상위 식별 블록 | `{"cik": "354950", "ticker": "HD", "records": [...]}` 형태도 받되, 식별이 분석 회사와 어긋나면 파일 전체를 읽지 않는다 | `cik_mismatch`·`ticker_mismatch`·`company_unverified` |
| ④ 레코드 내부 대조 | `company_identity_reasons`: 레코드(또는 계보)의 `cik` 를 **10자리 0패딩 정규화**해 비교, `ticker` 는 대문자·공백제거 비교. 키가 티커여도 내부 `cik` 가 다르면 거부, 키가 CIK여도 내부 `ticker` 가 다르면 거부 | `cik_mismatch`·`ticker_mismatch`·`cik_invalid`·`ticker_invalid`·`company_unverified` |
| ⑤ 엔진 재검증 | `math_engine.derive_years(..., company_cik=, company_ticker=)` → `_evidenced` 가 계보의 `company_cik`/`company_ticker`(또는 주입된 `cik`/`ticker`)를 다시 대조, 불일치면 그 값을 OE 입력에서 뺀다 | 같은 코드 |
| ⑥ 거부 집계 | 파일 단위 거부도 `financials.oe_evidence.rejection_counts` 에 포함, `evidence_file.status/reasons/labels` 로 노출 | — |

- 계보(구성요소)에 `company_cik`·`company_ticker` 를 남겼다. 그래서 저장된 번들을 **다른 회사로 분석**해도 그 근거는 재사용되지 않는다(§11-4 마지막 두 줄).
- 분석 회사 식별자가 없는데 레코드가 회사를 밝히면 대조할 수 없으므로 `company_unverified` 로 거부한다(모르는 채로 통과시키지 않는다).
- `RULE_VERSION` `v3-rules-1.3.0` → **`v3-rules-1.4.0`**. `FORMULA_VERSION`(`v3-math-1.5.0`)·`DATA_VERSION` 은 바꾸지 않았다(산식·데이터 추출 변경 없음).
- 형식 문서 `docs/maintenance_evidence.md` 에 회사 일치 규칙·`cik`/`ticker` 선택 항목을 추가했다.

### 11-3. 회귀 테스트 23건 — `tests/test_stage2_oe_company_identity.py`

| 묶음 | 건수 | 고정하는 것 |
|---|---|---|
| 파일·회사 매칭 | 8 | `HD` 키 근거가 HD 분석에 적용(OE `complete`) · 같은 파일이 LOW 분석에는 0건(OE=`OE_UNVERIFIED`·HOLD) · CIK 키 3형태(`354950`·`0000354950`·`CIK0000354950`) · 레코드 CIK 0패딩 동등 · 최상위 식별 블록 불일치/일치 |
| 회사 확인 없는 구조 | 7 | 최상위 `list` 1건 · `records`/`record`/`data`/`years`/`items`/`rows` 단독 6건 → 전부 `company_key_missing` |
| 레코드 내부 불일치 | 4 | 티커 키 + 레코드 CIK=LOW → `cik_mismatch` · CIK 키 + 레코드 티커=LOW → `ticker_mismatch` · 식별자 없이 레코드만 회사를 밝힘 → `company_unverified` · 같은 파일에서 충돌 레코드만 빠지고 나머지는 사용(부분 적용) |
| 엔진 재검증 | 4 | 같은 회사 번들은 OE `complete` / 다른 회사로 분석하면 `OE_UNVERIFIED` · 주입된 `company_ticker` 불일치 거부 · 주입된 `cik` 필드 불일치 거부 · 식별자 없는 기존 테스트 경로는 그대로 통과 |

실행 결과: `396 passed, 실패 0`(2차 373 + 신규 23). 2차까지의 회귀 60건도 모두 통과한다.

### 11-4. 실제 캐시 감사 — HD 근거를 LOW 에 넣어 본 결과

`scripts/audit_stage2_company_identity.py` — 실제 캐시(공개 SEC EDGAR companyfacts)로 **HD(CIK 0000354950)**·**LOW(CIK 0000060667)** 를
`data.build_company_data` → `maintenance.attach_evidence` → `math_engine.analyze` 전 구간으로 분석하면서 가상 근거 파일만 바꿨다(네트워크 0).
**근거 값·접수번호는 가상**이고 회사 식별자만 실존 값이다. 원자료: `docs/reviews/repro_stage2/hd_low_company_identity_audit.json`.

| 변형 | `evidence_file` | records_used | OE 상태 | 판정 |
|---|---|---|---|---|
| 근거 없음 (HD) | missing | 0 | `missing` / `OE_UNVERIFIED` | HOLD(근거 부족) |
| `HD` 키 + HD CIK 근거 · **HD 분석** | complete (`matched_key=HD`) | 10 | **`complete`**, 5년 평균 17,443,800,000 | HOLD(가정 민감도) |
| 같은 파일 · **LOW 분석** | missing (기록 0) | 0 | `missing` / `OE_UNVERIFIED` | FAIL(하드 게이트) |
| 최상위 `list` 근거 | **rejected** `company_key_missing` | 0 | `missing` | HOLD(근거 부족) |
| `records` 단독 근거 | **rejected** `company_key_missing` | 0 | `missing` | HOLD(근거 부족) |
| `HD` 키 · 레코드 CIK=LOW | `cik_mismatch` **10건** | 0 | `missing` | HOLD(근거 부족) |
| `0000354950` 키 · 레코드 티커=LOW | `ticker_mismatch` **10건** | 0 | `missing` | HOLD(근거 부족) |

- HD 근거는 HD 에서만 OE 계산에 쓰였다(10년 전부 `maintenance_capex` 채움). LOW 는 같은 파일에서 **기록 0건**을 받아 OE=N/A — 회사 간 누출이 없다.
- 저장 번들을 다른 회사로 다시 분석하는 경우도 엔진이 막는다: HD 계보를 가진 번들을 `cik=60667, ticker=LOW` 로 분석하면 `maintenance_capex`·`maintenance_working_capital` 이 모두 `None` 이 되고 `OE_UNVERIFIED` 로 떨어진다(회귀 2건).
- LOW 의 FAIL 은 하드 게이트 탈락 때문이며 근거 부족과 무관하다(OE=N/A 여도 확인된 FAIL 은 FAIL 유지 — 2차 §10-1 규칙 그대로).

### 11-5. Dot용 재현 번들 — 링크 하나로 받는 고정 입력·전후 결과

입력을 **다시 모으거나 실시간 조회하지 않고** 그때 쓴 바이트 그대로 공유한다.
저장소가 공개(`gh repo view --json visibility` → `PUBLIC`, 원문확인)임을 확인하고 두 곳에 같은 파일을 두었다.

**(a) 저장소 안 고정 링크** — `docs/reviews/repro_stage2/` (브랜치에 커밋, raw/blob URL 로 바로 열린다)

| 파일 | SHA256 | 내용 |
|---|---|---|
| `replay_50_before_de7dfcf.json` | `90f870390b5e2d226aa339729b1dbcd78d0bf144fd38beb1dd62e12f6384cb2c` | 수정 전 50종목 결과(50행) |
| `replay_50_after_final.json` | `aee26842793747183804c1872b1f3f504bcaa85ec304563d89d6155e28fae158` | 최종 코드 50종목 결과(50행) |
| `replay_rowdiff_de7dfcf_vs_final.json` | `116000fe1bb1371d761aef62fe2d30d2f887dbcf88f36614faf6bdceb14882e1` | 행 단위 비교(`identical_rows: true`, 변경 필드 0) |
| `hd_low_company_identity_audit.json` | `08c417c3e04ec3855dfcd43a3d62793888940fe513f171f31692dc9bc55bdbd4` | §11-4 감사 원자료 |
| `input_checksums.txt` | `17c91cdc43907f6a568c4d88ff8813940de663dc33ab8d8d711fa214b600e2f6` | 가격·금리·티커 색인 SHA256(3줄) |
| `companyfacts_checksums.txt` | `7f4aaed03141e671abd098656bdd84b5567596b131f45fa5d002274ed1c7a893` | Company Facts 50개 SHA256+크기(50줄) |
| `evidence/*.json` (5개) | README 참조 | §11-4 가상 근거 입력 |
| `README.md` | `7e68258e8a82733ab9a4cff88d1d3254ad7a8dd14f1e07d435a2ff37932eab8a` | 구성·검증 절차·기대 출력 |
| `verify_checksums.py` | `cffbef2fe9f14c02fd36e689d3d3e77b86db285922736c1a31892aaf30f648e0` | 체크섬 대조기(네트워크 0, 불일치 시 exit 1) |

**(b) 받아서 바로 풀 수 있는 zip** — 입력 50종목(208.9MB 원본)까지 담았다. 배포 위치는 **`repro/stage2-frozen-inputs` 브랜치**(파일 배포 전용, 코드 없음)

| 항목 | 값 |
|---|---|
| 다운로드 URL(raw) | `https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/repro/stage2-frozen-inputs/stage2-repro-34a166d.zip` |
| HTTP | **200**, `content-type: application/zip`, `content-length` 14,760,316 (§11-6 에서 `curl -I`·내려받기 둘 다 확인) |
| zip 크기 / SHA256 | **14,760,316 바이트** / `e5b6228c149d302440757eabbb2571f12121991e97028f2cdd6fb021e8e36caa` |
| 수록 파일 | 69개(+`ZIP_CONTENTS.json`) — `data/v3/cache/company_tickers.json`, `data/v3/cache/companyfacts/CIK*.json` 50개, `out/v3_3_screen.json`, `out/v3_3_analyze_HD.json`, 위 (a) 문서·결과·체크섬·검사기, 러너 2개, `SHA256SUMS.txt` |
| 로컬 사본 | `downloads/stage2-repro-34a166d.zip` (내려받은 바이트 그대로, 채팅 첨부용) |
| 생성 스크립트 | `scripts/build_stage2_repro_bundle.py` — 묶은 뒤 **다시 계산한 SHA256** 으로 `SHA256SUMS.txt` 를 만들고, `input_checksums.txt`·`companyfacts_checksums.txt` 의 53줄을 실제 바이트와 대조해 하나라도 다르면 실패한다(3 + 50 = 53 일치) |

- 릴리스 자산을 쓰지 않은 이유: 이 실행 환경에서 GitHub Release 자산 업로드 호스트(`uploads.github.com`)가 막혀 있었다
  (릴리스 생성 API 는 성공했으나 자산 업로드가 403 → 만든 빈 릴리스는 삭제). 같은 바이트를 브랜치에 올려 raw URL 로 받게 했다.
- zip 을 풀면 저장소와 같은 경로 구조라, 클론 위에 덮고 §8 의 재현 명령을 그대로 돌리면 된다(절차·기대 출력은 `repro_stage2/README.md`).
- zip 바이트에는 생성 시각이 들어간다. 로컬에서 다시 만들면 zip SHA256 이 달라지므로, 내용 동일성은 `SHA256SUMS.txt` 로 본다(§11-6).

### 11-6. 링크·자체 검증 기록 (원문확인 — 실행 출력)

| 확인 | 결과 |
|---|---|
| 브랜치 푸시 | `repro/stage2-frozen-inputs` → `726fa93` / 코드 브랜치 `stage2/pass-reliability-oe-na` → 이 문서 커밋 |
| zip raw URL `curl -I` | **HTTP/2 200**, `content-type: application/zip`, `etag: 84ec49d4…` |
| zip 내려받아 SHA256 재계산 | `e5b6228c149d302440757eabbb2571f12121991e97028f2cdd6fb021e8e36caa` — 공개한 값과 일치, 로컬 사본과 `cmp` 동일 |
| 텍스트 파일 raw URL | `README.md`·`SHA256SUMS.txt`·`verify_checksums.py`·`input_checksums.txt`·`docs/reviews/repro_stage2/*` 전부 **200** |
| 받은 zip 풀어서 `verify_checksums.py` | `input 3 + companyfacts 50 + SHA256SUMS 68 = 121 checksums verified, 0 problems` |
| zip **만으로** 50종목 재실행 | `50 rows; {'HOLD': 37, 'FAIL': 13}; 0 failures` — 결과 JSON 이 공개된 `replay_50_after_final.json` 과 **완전 일치**(`a == b`, 행 50개) |
| 코드 브랜치에서 같은 입력으로 재실행 | SHA256 `aee26842…fae158` (공개 파일과 동일 바이트) |
| 수정 전 대비 | `replay_rowdiff_de7dfcf_vs_final.json`: `identical_rows: true`, `changed_rows: 0`, 바뀐 것은 `rule_version`(`v3-rules-1.2.0` → `v3-rules-1.4.0`) |
| 전체 테스트(이 커밋) | **396 passed, 실패 0** (`PYTHONPATH=src python3 -m pytest -q`) |
| 워킹트리/원격 | `git status` 깨끗, `git rev-parse HEAD` == `git ls-remote origin stage2/pass-reliability-oe-na` |

실제 표준출력(테스트·재실행)은 최종 보고와 `downloads/stage2_dot_fixes/verify_final.txt` 에 그대로 남겼다.

### 11-7. 미검증 · 한계 (3차 추가)

| 항목 | 상태 |
|---|---|
| 실제 공시 유지투자 근거 | 여전히 **미검증** — 50종목 전부 `OE=N/A`. HD 감사의 근거 값은 가상이다(회사 식별자만 실존) |
| 티커 변경·상장폐지 종목의 근거 키 | **미검증** — 근거 파일 키는 현재 티커·CIK 기준이다. 티커가 바뀌면 키가 안 맞아 "근거 없음"이 되지만(다른 종목에 잘못 쓰이지는 않는다) 자동 마이그레이션은 없다 |
| `cik` 없는 레코드 | 파일 단계의 키 매칭을 회사 확인으로 본다(문서화된 형식). 레코드에 `cik`·`ticker` 를 적는 것이 권장이며, 안 적은 레코드는 키가 틀리면 막지 못한다 |
| Dot 환경에서의 독립 실행 | **미검증**(내 실행·내 내려받기만). 다만 Dot 은 위 URL 만 열면 같은 바이트를 받는다 |
| zip 재현성(바이트 단위) | **부분** — 내용은 결정적이나 ZIP 메타데이터(생성 시각)로 zip 해시는 달라질 수 있다. 내용 동일성은 `SHA256SUMS.txt`(121 checksums)로 본다 |
| GitHub Release 자산 | **미사용** — 이 환경에서 자산 업로드 호스트가 막혀 브랜치 배포로 대체했다. 릴리스가 필요한 경우 사용자가 웹에서 직접 올리면 된다(zip 은 `downloads/` 에 있음) |
| 화면 배선 | `company_key_missing`·`cik_mismatch` 등 새 거부 코드를 UI 에 표시하지 않았다(응답 필드만) |

