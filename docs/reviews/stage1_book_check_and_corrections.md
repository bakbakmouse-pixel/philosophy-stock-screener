# 1단계 남은 정리 — BOOK-01~07 책 대조표 · 검수 지적 3건 반영

> **이 문서의 성격**: **피클 자체 보고**다. 뮤즈의 독립 검수와 준서 님의 책 실물 대조는 **아직 받지 않았다**. 이 문서의 `통과`는 "피클이 자기 기준으로 확인했다"는 뜻이며, 단계 완료 선언이 아니다.

- **단계**: 1단계 남은 정리 (셋톡 #293 지시 ①·②)
- **담당**: 피클 (작성) · 뮤즈 (검수 예정) · 준서 (책 실물 대조)
- **기준(검수 대상) 커밋 SHA**: `8da0fc68d9b1efef5e6bc74f64b1ec6e402c96c0` (`origin/v3-realtime-engine` HEAD)
- **작업 브랜치**: `review/stage1-buffett-source-map` (직전 HEAD `4a27e1a`)
- **기준 규칙 버전**: `SCHEMA_VERSION 3.3.3` · `RULE_VERSION v3-rules-1.0.2` · `FORMULA_VERSION v3-math-1.3.0`
- **코드 확인 시각**: 2026-12-17 15:45~15:52 KST (UTC 06:45~06:52). 기준 SHA와 `src/`가 동일한 워크트리(HEAD `4a27e1a`, `git diff --stat 8da0fc6..HEAD -- src/` = 0줄)에서 `grep -n`·`awk NR`·`sed -n`으로 직접 읽었다.
- **서한 원문 확인**: 2026-12-17 13:28~13:32 KST에 공식 아카이브에서 내려받아 둔 사본(`corpus/`, 저장소 밖)을 같은 날 15:47~15:50 KST에 다시 grep해 문장을 재확인했다. URL·크기·SHA-256은 [../buffett_criteria_source_map.md](../buffett_criteria_source_map.md) §1 원문 출처 대장과 같다.
- **이 문서 자신의 커밋 SHA**: 자기참조가 되어 넣을 수 없으므로 최종 보고에 기재한다.

---

## 1. 완료 기준 · 실제 결과 · 증거 · 상태

| 번호 | 담당 | 완료 기준 | 실제 결과 | 증거 | 상태 |
|---|---|---|---|---|---|
| 1 | 피클 | BOOK-01~07을 **한 표**로 모으고 서한 원문 근거와 책 전용 주장을 분리해 선택 기입 칸(`판본`·`쪽수`·`대조 결과`)을 둔다 (#293-① · #7431) | §2에 7행 단일 표. 선택 기입 3칸은 전부 `선택 확인`으로 비움 | §2.2 | 통과 |
| 2 | 피클 | 확인하지 않은 책 문구·쪽수를 짐작하지 않는다 (#293-①) | 책 인용문 0건, 쪽수 0건, 판본 0건. 책 제목도 특정하지 않음 | §2.4 · §7 | 통과 |
| 3 | 피클 | `FAIL 40점`을 실제 적용 기준처럼 쓰지 않고, `8da0fc6`에서 `55`·`40`의 쓰임을 정확한 행 번호로 인용 (#293-②-1) | 일반 점수 분기는 **`55` 미만 = FAIL**임을 분기 5개로 확인. `VERDICT_SCORE_FAIL = 40`은 **정의 1줄뿐, 참조 0건**. 기존 3개 문서의 해당 행 정정 | §3.1 · §4 | 통과 |
| 4 | 피클 | `OCF−CapEx`를 FCF 대리지표로, 1986 OE 정의와 구분 (#293-②-2) | 항목별 대조표(출발점·가산·차감·운전자본) 작성. 1986 원문의 운전자본 단서 문장 재확인. 기존 "보수적 하한" 단정 정정 | §3.2 · §4 | 통과 |
| 5 | 피클 | DCF는 `bear/base/bull`이 있으므로 "범위가 없다"가 아니라 **가정 민감도 미확인** 문제로 정리 (#293-②-3) | 범위 산출 경로(`low/base/high`, 안전마진 2종)와 판정이 `base`만 쓰는 경로를 행 번호로 분리. 기존 3개 문서의 해당 행 정정 | §3.3 · §4 | 통과 |
| 6 | 피클 | 정정을 **새 커밋 하나**로만 올리고 `docs/` 밖 변경 0줄 | 아래 §5 검증 결과 참조 | §5 | 통과 |
| 7 | 뮤즈 | 이 문서·정정 행 검수 및 DCF 설계 결정 (#313 · #318 확정) | `7b023d8` §1·§2 통과, `#318`로 DCF 현금흐름·가정·판정 설계 최종 확정(`#313` 하한/상한 표기 교체) | 셋톡 `#318` | 통과 |
| 8 | 준서 | 책 실물 7항목 대조(§2.2 표) — **1단계 완료 조건에서 제외(선택·참고 확인)** | 서한 원문 대조와 분리해 선택 확인 항목으로 전환 | §2.2 · §2.3 | 선택 확인(완료 조건 제외) |

---

## 2. BOOK-01~07 서한 근거 / 책 전용 주장 분리표

### 2.1 읽는 법

- **1단계 완료 조건에서 제외**: 준서 님의 책 실물 대조는 **선택·참고 확인**이며, 1단계 완료 조건에 포함하지 않는다.
- **행별 분리**: 각 행에서 **확인된 주주서한 근거(원문확인)**와 **책에서만 확인할 수 있는 주장(미확인·자동 판정 제외)**을 분리해 적었다. 근거 없는 문장은 버핏 기준이나 자동 판정 근거로 쓰지 않는다.
- **정성 기준·반대 근거 유지**: 해자·경영진 같은 정성 기준과 반대 근거는 삭제하지 않고 그대로 남긴다(`docs/buffett_criteria_source_map.md §2.1` 정성 체크리스트 12건과 연결).
- **오른쪽 3칸(판본·쪽수·대조 결과)** 은 준서 님이 책을 보실 경우 선택적으로 채우는 칸이며, 피클은 책 문구·판본·쪽수를 한 칸도 추정해 넣지 않았다.

### 2.2 표 (7행 — 서한 원문 근거 vs 책 전용 미확인 주장 분리)

| # | 항목 | 확인된 주주서한 근거 (버핏 기준 · `원문확인`) | 책에서만 확인할 수 있는 주장 (`미확인` · 자동 판정 근거 제외) | 판본(선택 기입) | 쪽수(선택 기입) | 대조 결과(선택 기입) |
|---|---|---|---|---|---|---|
| BOOK-01 | 해자 정의·예시·번역 용어 (정성 기준·반대 근거 유지) | **2007 서한 p.5** — "A truly great business must have an enduring “moat” that protects excellent returns on invested capital." · "such as a company’s being the low-cost producer (GEICO, Costco) or possessing a powerful world-wide brand (Coca-Cola, Gillette, American Express)" (정성 증거/반대 근거: `§2.1` `BUF-01·07·08`) | 번역서에서 `moat`→`해자`, `enduring` 등 용어 번역 차이 및 책 고유의 추가 예시·해설 문구 | 선택 확인 | 선택 확인 | 선택 확인 |
| BOOK-02 | 자본을 늘리지 않고 이익이 크는 사업 / 자본비용 | **2007 서한 p.6** See's Candy 절 — "Let’s look at the prototype of a dream business, our own See’s Candy." (투하자본 $8M → $40M, 사전이익 $5M 미만 → $82M) + **1992 서한** "the best business to own is one that over an extended period can employ large amounts of incremental capital at very high rates of return" (**단, See's Candy p.6 사례로 "자본비용 문턱"까지 입증되지 않는다**) | **"자본비용조차 벌지 못하는 사업은 피한다"**는 판정 문구 (확인한 11개 서한에 판정 근거 없음 → **버핏 기준·자동 판정 근거 제외**) | 선택 확인 | 선택 확인 | 선택 확인 |
| BOOK-03 | 가격 결정력 판정 · 프랜차이즈 3조건 (정성 기준·반대 근거 유지) | **1991 서한** — "An economic franchise arises from a product or service that: (1) is needed or desired; (2) is thought by its customers to have no close substitute and; (3) is not subject to price regulation." (정성 증거/반대 근거: `§2.1` `BUF-09`) | 책에서 가격 인상 후 고객·판매량 유지 여부를 어떤 실무 사례·세부 기준으로 설명하는지 | 선택 확인 | 선택 확인 | 선택 확인 |
| BOOK-04 | 내재가치 = owner earnings 할인값 · 범위 추정 · 안전마진 | **1994 서한** — "We define intrinsic value as the discounted value of the cash that can be taken out of a business during its remaining life." · "a number that is impossible to pinpoint but essential to estimate" · **1992 서한** — "we insist on a margin of safety in our purchase price" | 책에서 내재가치 범위·안전마진 적용을 별도 수치 예시로 다루는 대목 | 선택 확인 | 선택 확인 | 선택 확인 |
| BOOK-05 | owner earnings 공식 · 유지 투자 추정 단서 | **1986 서한** — "(a) reported earnings + (b) D&A/non-cash − (c) 유지 설비투자(추정) − (유지에 필요한 추가 운전자본)" · "(c) must be a guess" · "I would rather be vaguely right than precisely wrong." | 책이 운전자본 단서를 빠뜨리거나 다른 공식으로 변형해 적었는지 여부 | 선택 확인 | 선택 확인 | 선택 확인 |
| BOOK-06 | 경영진 평가 = 이익 개선 + 해자 확대 (정성 기준·반대 근거 유지) | **2007 서한 p.14** — "The first test is improvement in earnings … The second test … is whether their “moats” … have widened during the year." (정성 증거/반대 근거: `§2.1` `BUF-03·06`) | 경영진 인물 평가(정직·유능)와 사업의 두 시험을 책이 어떻게 구분·혼합해 서술하는지 | 선택 확인 | 선택 확인 | 선택 확인 |
| BOOK-07 | 장기 보유·집중, 단타 지양 / 인용 출처 | **1988 서한** — "our favorite holding period is forever" · **1996 서한** — "If you aren’t willing to own a stock for ten years, don’t even think about owning it for ten minutes." | 책이 인용하는 회전율·보유기간 발언의 원출처(서한 vs 주총 vs 2차 해설자 문구) 구분 | 선택 확인 | 선택 확인 | 선택 확인 |

### 2.3 대조 절차 (선택 확인 시)

1. 책 실물 대조는 **1단계 완료 조건이 아니므로** 생략해도 1단계 종료를 막지 않는다.
2. 추후 책과 대조할 경우에만 책 제목·판본·쪽수를 적고, 불일치가 있으면 **서한 원문을 우선**하며 책에만 있는 주장은 `원문확인` 근거로 승격하지 않는다.

### 2.4 이 표에서 하지 않은 것 (짐작 금지 확인)

| 항목 | 실제 |
|---|---|
| 책 제목·저자 특정 | **하지 않음.** 준서 님이 지정하기 전에는 어떤 책도 '그 책'으로 단정하지 않는다 |
| 책 인용문 작성 | **0건.** `확인할 문장이나 핵심 주장`은 우리 기준을 우리말로 적은 것이고, 인용부호 안의 문장은 전부 서한 원문이다 |
| 판본·쪽수 추정 | **0건.** 3칸 전부 `선택 확인` |
| 책에 없다는 단정 | **하지 않음.** 책을 열지 않았으므로 `대목 없음`도 준서 님이 확인한 뒤에만 쓴다 |

---

## 3. 검수 지적 3건 반영 (#293-②)

### 3.1 지적 1 — 종합 점수 분기는 `55` 미만이 FAIL이다 (`FAIL 40점`은 적용 기준이 아니다)

**결론**: `8da0fc6`의 일반 점수 분기는 **PASS ≥ 75 · WATCH 55~74.99 · FAIL < 55**다. `40`은 `config.py`에 상수로 **정의만 되어 있고 어디서도 읽히지 않는다**. 따라서 보고서·표에서 `FAIL 40점`을 실제 적용 기준처럼 쓰면 틀린 서술이다.

**일반 점수 분기 (실제 코드, `src/screener_v3/math_engine.py`)**

| 분기 | 조건 (코드 그대로) | label | 근거 행 |
|---|---|---|---|
| 1 | `if gate["status"] == "FAIL"` | FAIL | `math_engine.py:1037-1040` |
| 2 | `elif total_score is None` | FAIL | `math_engine.py:1041-1043` |
| 3 | `elif total_score >= config.VERDICT_SCORE_PASS and (margin is None or margin >= config.SAFETY_MARGIN_TARGET)` | PASS (단, `margin is None`이면 WATCH) | `math_engine.py:1044-1050` |
| 4 | `elif total_score >= config.VERDICT_SCORE_WATCH` | WATCH | `math_engine.py:1051-1059` |
| 5 | `else:` | **FAIL** | `math_engine.py:1060-1062` |

- 분기 5는 분기 4의 여집합이므로 **`total_score < 55`이면 FAIL**이다. `40`과 비교하는 코드는 없다.
- 사유 코드 문구도 같다: `config.py:625-626` `"QUALITY_BELOW_THRESHOLD"` → `"total_score < 55"`. `config.py:623-624` `"SCORE_BELOW_PASS"` → `"55 ≤ total_score < 75"`.
- 응답에 노출되는 임계값은 `pass_score`·`watch_score` 두 개뿐이다(`math_engine.py:1122-1129`). `fail_score` 키는 없다(`grep -rn "fail_score" .` → 0건).

**`src/screener_v3/`의 `55`·`40` 전수 확인 (7건, 빠짐 없이 용도까지)**

| 파일:줄 | 값 | 용도 | 점수 분기인가 |
|---|---|---|---|
| `config.py:327` | `0.55` | `ROIC_CURVE` 절점 — ROIC 12%일 때 만점 대비 0.55 | 아님(해자 점수 곡선) |
| `config.py:380` | `VERDICT_SCORE_WATCH = 55` | WATCH 하한 | **예** (분기 4) |
| `config.py:381` | `VERDICT_SCORE_FAIL = 40` | **상수 정의만. 참조 0건** (`grep -rn "VERDICT_SCORE_FAIL" .` → 정의 1건) | **아니오 (미사용)** |
| `config.py:624` | `"55 ≤ total_score < 75"` | `SCORE_BELOW_PASS` 사유 문구 | **예** |
| `config.py:626` | `"total_score < 55"` | `QUALITY_BELOW_THRESHOLD` 사유 문구 | **예** |
| `math_engine.py:701` | `"0.12 0.55"` | `roic` 구성요소 설명 문자열(곡선 설명) | 아님 |
| `journal.py:170` | `ratio >= 0.40` | 가설 구성요소 상태 경계(`met` ≥ 0.75 / `partial` ≥ 0.40 / `not_met`) | 아님(총점 아님) |

**정정 문구**: `PASS 75 / WATCH 55 / FAIL 55 미만`. `VERDICT_SCORE_FAIL = 40`은 **미사용 상수**로만 적고, 2단계에서 지울지 살릴지는 뮤즈·준서 판단으로 남긴다(코드 수정은 이 단계 금지).

### 3.2 지적 2 — `OCF − CapEx`는 FCF 대리지표다 (1986 Owner Earnings와 구분)

**결론**: v3의 `owner_earnings`(`math_engine.py:460-462`)는 **`OCF − CapEx`, 즉 레버리지드 잉여현금흐름(FCF) 대리지표**다. 버핏의 Owner Earnings와 같은 이름으로 부르면 안 되고, "OE의 보수적 하한"이라는 단정도 성립하지 않는다.

**1986 서한 원문 (재확인, 운전자본 단서 포함)**

> "These represent (a) reported earnings plus (b) depreciation, depletion, amortization, and certain other non-cash charges such as Company N's items (1) and (4) less (c) the average annual amount of capitalized expenditures for plant and equipment, etc. that the business requires to fully maintain its long-term competitive position and its unit volume. **(If the business requires additional working capital to maintain its competitive position and unit volume, the increment also should be included in (c).** However, businesses following the LIFO inventory method usually do not require additional working capital if unit volume does not change.)"
> — 1986 서한, https://www.berkshirehathaway.com/letters/1986.html (2026-12-17 15:48 KST 사본 재확인)

**항목별 대조**

| 구성 | 1986 Owner Earnings (원문) | v3 `owner_earnings` = `OCF − CapEx` |
|---|---|---|
| 출발점 | (a) 보고이익(reported earnings) | 영업활동현금흐름(OCF) — 순이익에 비현금 조정을 더한 뒤의 값 |
| 가산 | (b) 감가상각·고갈·상각 + 기타 비현금비용 | OCF 안에 **이미 포함**되어 있다 |
| 설비투자 차감 | (c) **유지에 필요한** 평균 연간 설비투자 (**추정값**) | **총 CapEx 전액**(유지·성장 미분리) |
| 운전자본 | (c)에 **유지에 필요한 추가 운전자본 증가분**을 포함 | OCF 안에 **실제 운전자본 증감 전액**(증가·감소 양방향) 포함 |
| 성격 | 추정해야 하는 값, 하나로 못 박을 수 없음("(c) must be a guess") | 공시 숫자로 계산되는 **FCF 대리지표** |

**이 차이가 실제로 문제가 되는 지점**

1. **순서가 뒤집힐 수 있다.** 성장 CapEx가 큰 해에는 `OCF−CapEx`가 OE보다 작지만, 운전자본이 크게 풀린 해에는 OE보다 **커진다**. 그래서 "OE의 보수적 하한"이라고 부를 수 없다. v2 코드도 같은 이유로 `ordering_inverted`를 별도로 표시한다(`src/screen/v2_metrics.py:263`).
2. **v2 코드 자신이 이 값을 FCF라고 부른다.** `v2_metrics.py:156-157` "하한(보수적) = OCF − |CapEx| … 현행 FCF", `v2_metrics.py:250` "총 CapEx 전액을 유지투자로 보는 보수적 끝값(=현행 FCF)".
3. **주식보상비용(SBC).** OCF는 SBC를 비현금으로 되돌리므로 `OCF−CapEx`가 OE보다 커질 수 있다. v3 `DCF_DISCLAIMER`(`config.py:634-638`)가 이미 이 차이를 문장으로 밝히고 있다 — 즉 **코드의 면책 문구는 맞게 적혀 있고, 문서 쪽 서술이 틀렸던 것**이다.

**정정 문구**: 필드 설명·문서에서 `owner_earnings`를 **"Owner Earnings 대리(FCF 기준: OCF − CapEx)"** 또는 **"FCF(OCF − CapEx) 대리지표"** 로 적는다. 1986 정의를 구현한 값이 아니며, 유지투자 추정·운전자본 범위가 빠져 있다는 단서를 함께 적는다. **산식 변경은 하지 않는다**(이 단계 코드 금지). 2단계에서 v2 구간(하한 `OCF−CapEx` / 상한 `OCF−D&A`)을 되살릴 때도 두 끝값은 **OE의 근사**이며 각각 "FCF"와 "D&A를 유지투자로 본 근사"로 표기해야 한다.

### 3.3 지적 3 — DCF는 `bear/base/bull` 범위가 이미 있다. 문제는 **가정에 따라 판정이 바뀌는지(민감도) 확인하지 않는 것**이다

**결론**: v3 DCF는 **범위를 이미 산출한다**. "범위가 없다"는 서술은 틀렸다. 실제 결함은 ① **판정(PASS/WATCH/FAIL)과 가치 점수가 `base` 시나리오 하나만 쓴다**, ② **`bear`에서 판정이 뒤집히는지 확인하거나 표시하지 않는다**(`assumption_sensitive` 없음), ③ **OE 입력이 시나리오 간 단일값**이라 OE 정의 불확실성은 범위에 반영되지 않는다 — 이 세 가지다.

**범위가 산출되는 경로 (코드 근거)**

| 단계 | 코드 | 내용 |
|---|---|---|
| 가정 | `config.py:369-373` | `DCF_SCENARIOS = {"bear": (0.50, 0.020), "base": (1.00, 0.000), "bull": (1.25, -0.010)}` — (성장 배율, 할인율 조정) |
| 3시나리오 계산 | `math_engine.py:917-927` | 시나리오마다 `growth_stage1`·`discount_rate`·`value_per_share` 산출 |
| 범위 | `math_engine.py:904`, `928-932` | `intrinsic = {"low": bear, "base": base, "high": bull}` |
| 안전마진 2종 | `math_engine.py:905`, `933-937` | `margins = {"base": (base값−주가)/base값, "conservative": (bear값−주가)/bear값}` |
| 응답 노출 | `math_engine.py:985-987` | `scenarios` · `intrinsic_value_per_share{low,base,high}` · `safety_margin{base,conservative}` |

**문제가 되는 경로 (판정은 범위를 쓰지 않는다)**

| 지점 | 코드 | 내용 |
|---|---|---|
| 판정 입력 | `math_engine.py:1010` | `margin = (dcf.get("safety_margin") or {}).get("base")` — **base 하나만** |
| 가치 점수 | `math_engine.py:998-1000`, `1016-1020` | `_margin_score(margin)`도 **base** 사용 |
| PASS 조건 | `math_engine.py:1044` | `margin >= config.SAFETY_MARGIN_TARGET`(0.20) — **base가 20%를 넘으면 PASS** |
| 민감도 표기 | `grep -rn "assumption_sensitive" src/screener_v3/` → **0건**, `grep -rn "sensitivity" src/screener_v3/` → **0건** | 판정 뒤집힘 표기 없음. v2에만 있다(`v2_metrics.py:223`, `266-268`) |

**실측 예 (이미 저장소에 있는 산출물을 읽은 값, 새로 계산하지 않음)**

| 산출물 | bear | base | bull | 안전마진 base / conservative | 의미 |
|---|---|---|---|---|---|
| `audit/v3_3_2_hd_analyze_20261216.json` | $164.11 | $235.76 | $292.92 | −40.12% / −101.29% | 시나리오에 따라 주당가치가 1.78배 차이 |
| `out/v3_2_analyze_LOW.json` | — | — | — | **+3.61% / −42.48%** | **base는 흑자, bear는 −42%** — 46.1%p 차이로, 안전마진 임계 20%p보다 크다 |

두 예는 "어느 시나리오를 판정에 쓰느냐로 label이 달라질 수 있다"는 것을 보여 준다. LOW는 총점 미달로 FAIL이지만, **base +3.61%를 근거로 PASS 문턱을 판단하는 구조 자체**가 문제다(임계 20% 미만이라 이 종목은 WATCH/FAIL 쪽이지만, base가 20%를 살짝 넘고 bear가 크게 마이너스인 종목은 **경고 없이 PASS**가 된다).

**정리 문구**: BUF-17의 문제는 "OE 구간이 없다"가 아니라 —
1. **가정 민감도(시나리오 간 판정 뒤집힘)를 확인·표기하지 않는다** (`assumption_sensitive` 부재),
2. **bear 시나리오가 판정·점수에 반영되지 않는다**(표시만 됨),
3. **OE 정의 불확실성은 범위에 들어가지 않는다**(3시나리오 모두 같은 단일 `oe_ttm` 사용, `math_engine.py:920`)
— 이 세 가지다.

**폐기 표시**: 아래 2단계 실행안은 §3.4~3.5 확정안으로 대체되어 폐기한다. 구현 기준으로 사용하지 않는다.

**2단계 실행안(제안, 코드 변경은 뮤즈 범위 지정 + 준서 승인 후)**: `bear`·`base`·`bull` 세 안전마진을 `verdict`에 노출하고, `label`이 시나리오 간에 달라지면 `assumption_sensitive = true` 사유 코드를 붙인다(방법론 §6.6의 "구간 폭이 판정을 뒤집으면 '가정에 민감'" 규칙을 DCF 범위에 그대로 적용). OE 구간(BUF-16)을 도입하면 **OE 하한·상한 × 3시나리오**로 확장한다. 시나리오 값 자체(0.50/1.00/1.25, 2.0%p/0/1.0%p)는 원문 근거가 없는 `설계 선택`이다.

### 3.4 DCF 가정 · 판정 확정안 (현재 코드 값 / 새 기본값 / 민감도 비교값 — 뮤즈 #318 확정, #7525 반영)

> **#313 표기 교체 알림**: 종전 `#313`의 "구간 병기(하한/상한)" 표기와 기존 `하한/상한` 표현은 뮤즈 `#318` 확정안으로 **전부 교체**했다. 이번 커밋은 설계 문서만 확정하며, 승인 전 2단계 착수·코드 수정·실제 민감도 실행·`main` 병합·배포는 하지 않는다.

#### 3.4.1 가정 비교표 (현재 코드 값 vs 새 기본값 vs 민감도 비교값)

**새 기본값·기준 할인율 채택 이유 & 잠정 가정 원칙**:
- **1단계 5년 기본 / 10년 비교**: 5년 너머의 성장 지속을 기본값으로 단정하지 않기 위함이다. 단, 기간을 줄이면 영구가치(TV) 비중이 커지므로 **10년 비교와 영구가치 비중을 함께 표시**하고, 10년에서만 PASS면 `HOLD`로 둔다.
- **영구성장률 1.5% 기본 / 0%·2.5% 비교**: 장기 명목성장보다 낮게 두어 영구가치 과대폭발을 막는 보수적 선택이다(버핏 원문 고정값 아님 → **잠정 가정**).
- **기준 할인율 `r0 = max(8%, 10년 국채금리 + 4.5%)`**: 저금리 환경에서 할인율이 과도하게 낮아지는 것을 막고, 국채금리 위에 주식위험프리미엄(ERP 4.5%)을 더하는 설계다. ERP 4.5%와 하한 8%는 실증·원문 근거가 부족한 **잠정 가정**으로 남긴다. ERP 민감도(3.5%/5.5%)와 할인율 ±1%p는 같은 축이므로 이중 중복 적용하지 않으며, 하한 8%가 걸릴 때는 `r0−1%p` 민감도가 실제로는 덜 움직인다는 점을 표기한다.
- **유지 항목**: 성장 반영 비율 60%, 1단계 성장 상한 8%, bull 상한 10%, 안전마진 문턱 20%는 바꿀 실증 근거가 현재 없으므로 현행 값을 새 기본값으로 유지하되 전부 **잠정 가정(팀 설계 선택)**으로 표기한다(검증됐다는 뜻이 아님).

| 가정 항목 (코드 상수) | 현재 코드 값 (`8da0fc6`) | 새 기본값 (확정안) | 민감도 비교값 (셋톡 기준 통합) | 채택 이유 · 근거 구분 (`잠정 가정` 여부) |
|---|---|---|---|---|
| **1단계 기간** (`DCF_STAGE1_YEARS`, `config.py:363`) | `10년` | **`5년`** (영구가치 비중 병기) | `10년` (10년에서만 PASS면 `HOLD`) | 5년 너머 성장 지속 단정 방지 — **잠정 가정(팀 설계 선택, 미검증)** |
| **영구 성장률** (`DCF_TERMINAL_GROWTH`, `config.py:364`) | `2.5%` | **`1.5%`** | `0%` / `2.5%` | 장기 명목성장 하회·영구가치 과대 방지 — **잠정 가정(팀 설계 선택, 미검증)** |
| **기준 할인율 · ERP · 하한** (`DCF_ERP`, `DCF_MIN_DISCOUNT`, `config.py:365-366`) | `rf + 4.5%`, 하한 `8.0%` | **`r0 = max(8%, 10년 국채금리 + 4.5%)`** | `r0 − 1%p` / `r0` / `r0 + 1%p` (ERP 별도 중복 금지, 하한 8% 제한 표기) | 저금리 왜곡 방지·기회비용 반영 — ERP 4.5%·하한 8% 모두 **잠정 가정(미검증)** |
| **시나리오 배수·조정** (`DCF_SCENARIOS`, `config.py:369-373`) | `bear(0.50,+2.0%p)` / `base(1.00,0)` / `bull(1.25,-1.0%p)` | `bear(0.50, r0+1%p)` / `base(1.00, r0)` / `bull(1.25, r0−1%p)` | 3시나리오 병기 (`bull`은 범위 표시용, PASS 단독 근거 금지) | `r0` 축과 일치시킨 스트레스·상방 범위 — **잠정 가정(팀 설계 선택)** |
| **성장 반영 비율** (`DCF_GROWTH_HAIRCUT`, `config.py:367`) | `0.60` (60%) | **`0.60`** (유지) | `0.40` / `0.80` | 보수적 평균회귀(변경 실증 근거 부재로 유지) — **잠정 가정(미검증)** |
| **1단계 성장 상한** (`DCF_MAX_STAGE1_GROWTH`, `config.py:368`) | `0.08` (8%) | **`0.08`** (유지) | `0.06` / `0.10` | `base` 성장 과대 추정 차단 — **잠정 가정(미검증)** |
| **Bull 성장 상한** (`DCF_BULL_GROWTH_CAP`, `config.py:374`) | `0.10` (10%) | **`0.10`** (유지) | 범위 폭 확인용 (판정 미사용) | `bull` 성장 상한 제한 — **잠정 가정(팀 설계 선택)** |
| **안전마진 PASS 문턱** (`SAFETY_MARGIN_TARGET`, `config.py:376`) | `0.20` (20%, `base`만) | **`base >= 20%` + 개별 스트레스 하한 `>= 0%`** | 아래 §3.4.2 판정 규약 참조 | 안전마진 원칙(1992 서한) + 숫자 20%는 **잠정 가정(팀 설계 선택)** |

#### 3.4.2 판정 규약 (`PASS` / `HOLD` 문턱 · 예시 확정)

안전마진은 `(내재가치 − 주가) / 내재가치`로 정의한다.

1. **`PASS` 조건 (모두 충족 시)**:
   - 기본값(`5년 · 영구성장률 1.5% · r0 · 1986 OE 5년 평균`) 기준 **`base` 안전마진 `>= 20%`**
   - 아래 **개별 스트레스 하한 5종 각각 `>= 0%`** (동시 결합 아님): ① `bear`, ② `영구성장률 0%`, ③ `할인율 r0 + 1%p`, ④ `A(OCF−CapEx)·B(OCF−D&A) 중 낮은 쪽`, ⑤ `1986 OE 3년 평균`
   - 필수 근거(`1986 OE` 산출 + `A·B` 교차검증) 모두 충족
2. **`HOLD` 조건 (발굴 후보는 유지, 판정만 `HOLD` + 사유 표기)**:
   - 위 스트레스 하한 5종 중 **하나라도 `0%` 미만**일 때
   - `base` 안전마진이 `20%` 미만일 때
   - `A·B`가 `20%` 문턱을 사이에 두고 갈리거나 `3년`·`5년` 평균 판정이 갈릴 때, 또는 `10년`에서만 PASS일 때
   - 필수 근거 누락(`1986 OE = N/A`, `A` 또는 `B` 누락 등 — `"OE 미검증"` 표기)
3. **예시 확정 (준서 #7525)**:
   - **`base +25%, bear +10%`이면 `PASS`** (필수 근거와 나머지 스트레스 하한 충족 전제). `bear`에는 이미 성장 절반(0.50배)과 할인율 `+1%p` 스트레스가 들어가 있으므로 `bear`에 다시 20%를 요구하면 안전마진을 이중으로 거는 셈이다. **20% 문턱은 `base`에만, `bear`에는 0% 하한을 적용**한다.
   - **`bear`가 `0%` 미만이면 `HOLD`** (예: `base +25%, bear −5%` → 발굴 후보 유지, 판정 `HOLD`).
   - `bull` · 영구성장률 `2.5%` · `r0−1%p` · `10년` 같은 상방 가정은 범위 표시용일 뿐 `PASS` 근거로 단독 사용하지 않는다.

**최종 라벨 우선순위**: FAIL > HOLD > WATCH > PASS. 기존 PASS/WATCH에 DCF HOLD가 겹치면 HOLD, 기존 FAIL이면 FAIL 유지. DCF로 WATCH·FAIL을 PASS로 승격하지 않는다. HOLD여도 발굴 후보는 유지한다.

### 3.5 현금흐름 입력 명세 — 별도 대리지표 `A·B` vs `1986 OE` · 운전자본 정규화 · 평균 기간 (뮤즈 #318 확정)

> **고정 하한/상한 표기 폐기 (`#313` 교체)**: `OCF−CapEx`와 `OCF−D&A`를 고정 하한·상한으로 부르지 않는다. 예컨대 `OCF 100, CapEx 20, D&A 30`이면 `OCF−CapEx = 80`, `OCF−D&A = 70`으로 **순서가 역전**되므로, 둘은 고정 상·하한이 아니라 **별도 대리지표 `A`·`B`**로만 부른다. DCF 입력에서는 `A`와 `B`를 같은 가정으로 각각 따로 계산해 병기하며, 범위는 **계산 결과의 최소~최대**로만 표시한다(입력 단계에서 하한/상한 선지정 금지). 판정용 기준값은 **`1986 OE`**이고, `A·B`는 교차검증용이다.

| 현금흐름 항목 | 산식 · 정의 | 필요 공시 · 자료 | 평균 기간 · 자료 누락 시 처리 |
|---|---|---|---|
| **① `A = OCF − CapEx`** (`v3` 현행, 교차검증용) | 영업현금흐름 − 총 설비투자(**FCF 대리지표**, 1986 OE 아님) | `NetCashProvidedByUsedInOperatingActivities`, `PaymentsToAcquirePropertyPlantAndEquipment` | 구성요소 누락 시 `N/A`(0 채우기 금지). `A·B` 중 낮은 쪽 안전마진 `< 0%`이거나 `A·B`가 20% 문턱을 두고 갈리면 **`HOLD`** |
| **② `B = OCF − D&A`** (`v2` 근사, 교차검증용) | 영업현금흐름 − 감가상각비(D&A를 유지투자로 본 근사; OCF 내 운전자본·주식보상 영향 받아 OE 승격 금지) | `NetCashProvidedByUsedInOperatingActivities`, `DepreciationDepletionAndAmortization` | 구성요소 누락 시 `N/A`(0 채우기 금지). `A·B`만으로 `1986 OE` 대체·`PASS` 부여 금지 |
| **③ `1986 서한 Owner Earnings` (판정용 기준값)** | `(a) 보고이익`(지배주주 귀속 순이익, 주당 환산과 일치) `+ (b) D&A·기타 비현금비용`**(단, 주식보상비용 SBC는 실제 경제적 비용이므로 가산 제외 — 팀 설계 선택 명시)** `− (c) 유지에 필요한 평균 연간 설비투자(추정) − 유지에 필요한 추가 운전자본` | 지배주주 순이익, D&A 내역, 주식보상비용(SBC), 유지/성장 CapEx 구분 근거(MD&A·주석·PP&E 변동), 매출채권·재고·매입채무 | **기본 5년 평균 · 비교 3년 평균** (연도별 OE 산출 후 평균, **중앙값 병기**, 음수 연도 제외 안 함). 유지 CapEx 근거 없거나 구성요소 누락 시 **`OE = N/A`**(`A·B`로 대체 금지, 발굴 후보 유지 + **`HOLD`** + `"OE 미검증"`). 5년 자료 부재·3년/5년 판정 갈림 시 **`HOLD`** |
| **④ 운전자본 정규화** (`1986 원문식과 별도 병기`) | `최근 5년 (매출채권 + 재고 − 매입채무) / 매출` 비율의 **중앙값 × 당해 매출 증분** (인수·환율·일회성 영향은 조정 사유 기록) | 최근 5개년 매출액·매출채권·재고자산·매입채무 및 인수/환율/일회성 주석 | 성장분까지 포함할 수 있어 1986 원문식("유지에 필요한 추가분")과 같은 값이 아니므로 **두 값을 섞지 않고 별도 병기**. 자료 누락 시 정규화값도 **`N/A`** |

---

## 4. 이번 커밋에서 바뀐 행 목록 (기존 3문서)

| 파일 | 위치 | 종전 | 정정 |
|---|---|---|---|
| `docs/buffett_criteria_source_map.md` | §2 본표 `V3-D01` 행 | `종합 점수 임계치 PASS 75 / WATCH 55 / FAIL 40` · 코드 `config.py:379-381 ; math_engine.py:1035-1060` | `PASS 75 / WATCH 55 / FAIL 55 미만` + `VERDICT_SCORE_FAIL=40`은 정의만·참조 0건 · 코드 `config.py:379-381 ; math_engine.py:1037-1062, 1122-1129` |
| 〃 | §2 본표 `BUF-16` 행 | `owner_earnings = OCF − CapEx 단일 값` | `owner_earnings = OCF − CapEx 단일 값 (FCF 대리지표 — 1986 OE 정의 아님)` |
| 〃 | §2 본표 `BUF-17` 행 | `DCF에 OE 단일 값 사용, OE 구간 없음` | `DCF는 bear/base/bull 범위를 산출하지만 판정은 base만 사용 · 가정 민감도(판정 뒤집힘) 미확인 · OE는 시나리오 간 단일값` |
| 〃 | §3 `F-02` | "v3는 1986년 정의의 보수적 하한만 쓰면서…" | FCF 대리지표와 1986 OE 정의를 항목별로 구분, "보수적 하한" 단정 철회, 새 문서 §3.2 연결 |
| 〃 | §3 `F-07` | DCF 3시나리오를 "문서-코드 불일치"로만 서술 | 범위는 있음·판정은 base만·민감도 미확인으로 서술 보강, 새 문서 §3.3 연결 |
| 〃 | §6.3 표 `종합 점수` 행 | `:1006-1060` | 분기 행 `:1037-1062`와 40 미사용 주석 추가 |
| 〃 | §9-9 (신설) · §11 (신설) | — | #293 정정 3건 기록 |
| `docs/reviews/stage1_buffett_criteria_source_map.md` | §1 상태표 22~24행 (신설) | — | #293 3건 반영·뮤즈 확인 대기 행 추가 |
| 〃 | §3 불일치 목록 `BUF-16`·`BUF-17` 행 | `OCF−CapEx 단일값` / `단일값 사용` | FCF 대리지표 / 범위는 있으나 민감도 미확인으로 보강 |
| 〃 | §5 책 대기 | 7행 표 | **새 문서 §2 단일 표로 위치 이전**(중복 표 제거, 개수 7 유지) |
| 〃 | §9 정정 기록 (신설) | — | #293 3건 + 링크 |
| `docs/reviews/stage1_follow_up_hypotheses.md` | §3 `BUF-16`·`BUF-17` 행 | "P0 — 표기 먼저, 산식은 구간 병기" / "가치 범위·민감도 표기 추가" | 표기를 **FCF 대리지표**로 정정 / **이미 있는 범위의 민감도 확인**으로 정정 |
| 〃 | §4 `BUF-16`·`BUF-17` 상세 | "보수적 하한" · "v2 민감도 구간 코드 이식" | 항목별 대조·철회 사유 추가 / 범위 산출 경로와 미확인 지점 분리 |
| 〃 | §5 표 `PASS 75 / WATCH 55 / FAIL 40` 행 | `FAIL 40` | `FAIL 55 미만`, 40은 미사용 상수 |
| 〃 | §6 `V3-D01` 행 제목 | `PASS 75 / WATCH 55 / FAIL 40` | `PASS 75 / WATCH 55 / FAIL 55 미만` |
| 〃 | §6.2 P0 표 1·2행 | "Owner Earnings(보수적 하한: OCF − CapEx)" / "단일값 DCF를 정밀한 값처럼 표시" | "FCF 대리지표(OCF − CapEx)" / "가정 민감도 미확인" |
| 〃 | §11 정정 기록 | 3행 | #293 정정 4~6행 추가 |
| `docs/reviews/stage1_book_check_and_corrections.md` | 신설 | — | 이 문서 (BOOK 표 §2 + 지적 3건 §3) |
| `docs/buffett_criteria_source_map.md` §4 · `docs/reviews/stage1_buffett_criteria_source_map.md` §5 | BOOK-02 연결 근거 | `2007 서한 p.5 (See's Candy 절)` | **`2007 서한 p.6`** — PDF 5쪽(0-index 4)에 See's가 없고 6쪽(0-index 5)에 `Let’s look at the prototype of a dream business, our own See’s Candy.`가 있다(2026-12-17 15:50 KST `pymupdf` 페이지별 검색). 문구·내용 변경 없음 |

---

## 5. 검증 · 재현

```bash
# 1) 이 커밋이 docs/ 밖을 건드리지 않았는지
git -C /workspace/work/stage1_buffett_map/repo diff --stat 4a27e1a..HEAD
git -C /workspace/work/stage1_buffett_map/repo diff --stat 4a27e1a..HEAD -- src/ tests/ scripts/ out/ audit/   # 0줄이어야 함

# 2) 55/40 확인 재현 (기준 SHA 8da0fc6)
grep -rn "\b55\b\|\b40\b" src/screener_v3/
grep -rn "VERDICT_SCORE_FAIL" .            # 정의 1건만
sed -n '1037,1062p' src/screener_v3/math_engine.py   # 판정 분기 5개
sed -n '1122,1129p' src/screener_v3/math_engine.py   # 노출 임계값(pass/watch만)

# 3) DCF 범위·민감도 경로
sed -n '917,937p' src/screener_v3/math_engine.py     # 3시나리오·범위·안전마진 2종
sed -n '1006,1012p' src/screener_v3/math_engine.py   # 판정은 base만
grep -rn "assumption_sensitive" src/screener_v3/     # 0건 (v2에만 있음)

# 4) OCF−CapEx 정의
sed -n '460,462p' src/screener_v3/math_engine.py
sed -n '154,158p;244,268p' src/screen/v2_metrics.py  # v2가 이 값을 '현행 FCF'로 적음
```

**결과**: 위 명령의 출력은 이 문서 §3.1~3.3 표에 그대로 옮겼다. 커밋 후 `git diff --stat`·`gh api` 확인 결과는 최종 보고에 적는다.

---

## 6. 남은 검증 · 다음 단계

| # | 남은 것 | 담당 | 상태 |
|---|---|---|---|
| 1 | 뮤즈 `7b023d8` 검수·DCF 확정(`#318`) 반영 및 재검수 | 뮤즈(#318 확정·재검수 대기)·Dot(대기) | `#318` 반영 완료 / 뮤즈 재검수 대기 |
| 2 | §2.2 표 책 실물 대조(선택 확인 — **1단계 완료 조건 제외**) | 준서(선택) | 선택 확인(완료 조건 제외) |
| 3 | 0단계 애매 21건 분류 확정 | 뮤즈·준서 | 완료(0단계 승인 `0f28bb5`+`8b84bc7`) |
| 4 | 2단계 P0 3건(BUF-16 표기·BUF-17 민감도·NM-02 GP/A 귀속) 착수 | 준서 승인 후 | 미착수 |
| 5 | `VERDICT_SCORE_FAIL = 40` 미사용 상수를 지울지 | 뮤즈·준서 | 판단 대기 |

---

## 7. 이번 작업에서 하지 않은 것

| 금지 항목 | 실제 |
|---|---|
| 코드·PASS 기준·산식 변경 | 없음. `src/` 0줄 |
| `main` 병합·배포 | 없음 |
| 커밋 amend·rebase·force push | 없음. 새 커밋 1개만 추가 |
| 책 제목·인용문·판본·쪽수 추정 | 없음. 3칸 전부 `선택 확인` |
| 셋톡 전송·사용자 직접 응답 | 없음(보고만 반환) |
| 2단계 착수 | 없음 |
| 미확인 항목의 `원문확인` 승격 | 없음. NM-02·V3-D01~D03·V3-G04는 `미확인` 유지 |


### §3.4~3.5 확정 보완 (뮤즈)
- A·B 모두 최근 5개 완료 회계연도 평균 기본, 중앙값 병기, 음수 연도 제외 안 함. 3년 평균은 병기용이며 별도 HOLD 조건 아님. 구성요소 누락 시 N/A.
- 운전자본 정규화는 별도 판정 항목이 아니라 OE 내부 입력이다. 근거: 최근 5년 매출채권·재고·매입채무·매출 공시와 인수/환율/일회성 주석이 있을 때 OE의 추가 운전자본 추정으로 넣는다. 근거 없으면 임의로 0을 넣지 않고 OE=N/A, 후보 유지·PASS 보류.
- 최종 라벨 우선순위 FAIL > HOLD > WATCH > PASS.
- §3.3 옛 실행안 폐기, 현행 기준은 §3.4~3.5.
