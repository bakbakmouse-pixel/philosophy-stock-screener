# 2단계 PASS 신뢰성 — 피클 단독 구현·검증 보고서

- 작성: 피클 (배경 작업 `handoffs/🛠️-2단계-피클-단독-구현-테스트-및-50종목-전후-실실행`)
- 작성 시각: 2026-12-17 22:40 KST
- 브랜치: `stage2/pass-reliability-oe-na`
- 기준 SHA: `70dc28cc37862671cefd87295d48f88284a56081` (뮤즈, 2026-12-17 17:29 KST)
- 구현 커밋: `8b05acb`. 이 문서 커밋과 그 뒤 정정 커밋을 합쳐 브랜치 HEAD가 된다(최종 SHA는 작업 보고에 적는다).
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
| `70dc28cc` (수정 전) | `PYTHONPATH=src python3 -m pytest -q` | **1 failed, 293 passed in 2.15s** |
| `8b05acb` (수정 후) | 같은 명령 | **313 passed** (실패 0, 실행 시간은 환경에 따라 2.2~2.6초) |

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

기대 출력: `313 passed` / `50 rows; {'HOLD': 37, 'FAIL': 13}; 0 failures` /
`hold_category: {'evidence': 37, 'NONE': 13} / dcf_reason: {'OE_UNVERIFIED': 50}`.

## 9. 산출물 경로

- 재현 결과(수정 전/후/기준선): `work/stage2_pickle_impl/out/screen_before_stage2.json`, `screen_after_stage2.json`, `screen_baseline_8da0fc6.json`
- 테스트 출력: `work/stage2_pickle_impl/out/pytest_before_70dc28cc.txt`, `pytest_after_8b05acb.txt`
- HD 가상 근거 확인: `work/stage2_pickle_impl/out/hd_synthetic_evidence_result.json` (근거 파일 `hd_synthetic_evidence.json` — 가상)
- 코드: `src/screener_v3/maintenance.py`(신규), `data.py`·`math_engine.py`·`config.py`·`service.py`(수정)
- 재현 러너: `scripts/replay_frozen_inputs_stage2.py`(신규), 테스트 `tests/test_stage2_oe_evidence.py`(신규 23건)
