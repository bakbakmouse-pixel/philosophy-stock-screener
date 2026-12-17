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
| 7 | 뮤즈 | 이 문서·정정 행 검수 및 DCF 설계 결정 (#313) | `7b023d8` §1 행8·§2·§3.4·§3.5 통과, DCF 설계 결정 3건 완료(`#313`) | 셋톡 `#313` | 통과 |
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

**2단계 실행안(제안, 코드 변경은 뮤즈 범위 지정 + 준서 승인 후)**: `bear`·`base`·`bull` 세 안전마진을 `verdict`에 노출하고, `label`이 시나리오 간에 달라지면 `assumption_sensitive = true` 사유 코드를 붙인다(방법론 §6.6의 "구간 폭이 판정을 뒤집으면 '가정에 민감'" 규칙을 DCF 범위에 그대로 적용). OE 구간(BUF-16)을 도입하면 **OE 하한·상한 × 3시나리오**로 확장한다. 시나리오 값 자체(0.50/1.00/1.25, 2.0%p/0/1.0%p)는 원문 근거가 없는 `설계 선택`이다.

### 3.4 DCF 가정별 현재 값 · 사용 이유 · 근거 자료 · 민감도 검증 계획 (준서 #301 · #7431 · 뮤즈 #313 결정)

**원칙 & 뮤즈 설계 결정 (`#313` 반영)**:
1. 코드(`config.py:363-376`)에 숫자가 적혀 있는 것은 근거가 아니다. 아래 가정들은 버핏 원문·실증 근거가 부족한 **잠정 가정(팀 설계 선택)**이므로 **`PASS` 근거로 단정하지 않는다**.
2. **잠정 가정 값 유지 · 임의 변경 금지 (`#313-2`)**: `10년`·`영구성장률 2.5%`·`ERP 4.5%` 등 아래 상수 값은 현재 바꿀 실증 근거가 없으므로 **값은 유지하되 임의 변경은 금지**한다. 대신 아래 표의 **민감도 비교값으로 판정이 뒤집히는지 반드시 확인**한다.
3. **`HOLD` 판정 조건 (`#313-3`)**: 아래 4가지 중 하나라도 해당하면 **발굴 후보는 유지하되 판정은 `HOLD`**로 두고 가정 민감 사유를 표기한다 — ① `bear` 시나리오나 민감도 가정에서 `PASS`가 유지되지 않을 때, ② OE 구간 하한 기준 안전마진이 기준(20%) 미만인데 `base`·상한만으로 `PASS`일 때, ③ 필수 입력 누락으로 `N/A`일 때, ④ `1986 OE` 산출 불가인데 OE가 검증된 것처럼 표시해야 할 때.
4. 이번엔 문서만 수정하며, 계산 실행·구현은 2단계 승인 뒤에 한다.

| 가정 항목 (코드 상수) | 현재 값 (`8da0fc6`) | 왜 이 값을 쓰는지 (경제적 논리 · 설계 의도) | 근거 자료 · 구분 | 다른 값을 넣으면 판정이 바뀌는지 (검증 계획 · `HOLD` 기준) |
|---|---|---|---|---|
| **1단계 기간** (`DCF_STAGE1_YEARS`, `config.py:363`) | `10` (10년) | 경쟁우위(해자) 기업의 초과성장 지속 구간을 10년으로 보고 이후 정상상태(영구가치)로 전환 | **잠정 가정(팀 설계 선택)** — 버핏 원문 고정 연수·실증 근거 부족 | **미검증(2단계 계획)**: `5년` vs `10년` 비교 시 `PASS`가 뒤집히면 발굴 후보는 유지하되 판정은 **`HOLD`** |
| **영구 성장률** (`DCF_TERMINAL_GROWTH`, `config.py:364`) | `0.025` (2.5%) | 장기 물가·명목 GDP 성장률 수준으로 상한을 두어 영구가치 과대폭발 방지(`config.py:364` 주석) | **잠정 가정(팀 설계 선택)** — 버핏 원문 고정 수치·실증 근거 부족 | **미검증(2단계 계획)**: `1.5%` / `2.5%` / `3.0%` 비교 시 종가가치 비중·판정이 뒤집히면 판정은 **`HOLD`** |
| **주식위험프리미엄** (`DCF_ERP`, `config.py:365`) | `0.045` (4.5%) | 무위험수익률(`risk_free_10y`) 위에 주식 투자 위험 보상을 더해 요구수익률 산출 | **잠정 가정(팀 설계 선택)** — 버핏은 고정 ERP 대신 국채금리·기회비용 비교(원문 고정 4.5% 없음) | **미검증(2단계 계획)**: `3.5%` / `4.5%` / `5.5%` 비교 시 할인율 1%p 차이에 판정이 뒤집히면 판정은 **`HOLD`** |
| **할인율 하한** (`DCF_MIN_DISCOUNT`, `config.py:366`) | `0.08` (8.0%) | 저금리 환경에서 할인율이 지나치게 낮아져 내재가치가 비현실적으로 부풀려지는 것 방지 | **잠정 가정(팀 설계 선택)** — 원문 고정 하한 없음 | **미검증(2단계 계획)**: `7.0%` / `8.0%` / `10.0%` 비교로 고평가/PASS 전환 시 **`HOLD`** |
| **성장 반영 비율** (`DCF_GROWTH_HAIRCUT`, `config.py:367`) | `0.60` (과거 OE CAGR의 60%) | 과거 성장률이 미래에 100% 지속되지 않는다는 보수적 평균회귀 반영(`config.py:367`) | **잠정 가정(팀 설계 선택)** — 원문 고정 비율 없음 | **미검증(2단계 계획)**: `0.40` / `0.60` / `0.80` 비교로 성장주 판정 민감 시 **`HOLD`** |
| **1단계 성장률 상한** (`DCF_MAX_STAGE1_GROWTH`, `config.py:368`) | `0.08` (8.0%) | `base` 시나리오의 1단계 성장률 과대 추정 차단 | **잠정 가정(팀 설계 선택)** — 원문 고정 상한 없음 | **미검증(2단계 계획)**: `0.06` / `0.08` / `0.10` 비교로 판정 변동 시 **`HOLD`** |
| **Bull 성장률 상한** (`DCF_BULL_GROWTH_CAP`, `config.py:374`) | `0.10` (10.0%) | `bull` 시나리오(`growth_base × 1.25`) 상한 제한(`math_engine.py:921`) | **잠정 가정(팀 설계 선택)** — 원문 고정 상한 없음 | **미검증(2단계 계획)**: `0.08` / `0.10` / `0.12` 비교로 범위 폭 확인 |
| **시나리오 배수·조정** (`DCF_SCENARIOS`, `config.py:369-373`) | `bear(0.50,+2.0%p)` / `base(1.00,0)` / `bull(1.25,-1.0%p)` | 불리·기본·유리 3가지 가정을 나란히 계산해 가치 범위 제시 | **잠정 가정(팀 설계 선택)** — 원문 고정 배율 없음 | **미검증(2단계 계획)**: `bear`에서 판정이 뒤집히면 발굴 후보는 유지하되 판정은 **`HOLD`** |
| **안전마진 PASS 기준** (`SAFETY_MARGIN_TARGET`, `config.py:376`) | `0.20` (20%) | 내재가치 대비 20% 이상 할인 시 PASS(`math_engine.py:1044`) | **잠정 가정(팀 설계 선택)** — 1992 서한 안전마진 원칙은 있으나 고정 20%는 설계 선택 | **미검증(2단계 계획)**: `15%` / `20%` / `30%` 비교로 경계선 종목 판정 변동 시 **`HOLD`** |

### 3.5 `OCF−CapEx`와 비교할 현금흐름 입력 명세 (뮤즈 #313 결정: 구간 병기)

**뮤즈 설계 결정 (`#313-1`)**: 단일 채택이 아니라 **구간 병기**로 결정한다. **하한은 `OCF−CapEx`(FCF 대리지표), 상한은 `OCF−D&A`**로 두고, **`1986 OE`는 유지 CapEx 추정 근거가 있을 때만 별도 산출하며 없으면 `N/A`**로 둔다. **DCF는 구간 양끝(하한·상한)으로 각각 계산**하며, 하한 기준 안전마진이 기준(20%) 미만인데 `base`·상한만으로 `PASS`인 경우는 발굴 후보는 유지하되 **`HOLD`**로 둔다(`#313-3` ②).

| 현금흐름 입력 | 정의 | 필요 자료 (10-K/10-Q · 주석) | 자료가 없을 때 처리 (2단계 구현 기준, 지금은 문서만) |
|---|---|---|---|
| **① `OCF − CapEx`** (`v3` 현행, `math_engine.py:460-462`) | 영업현금흐름 − 총 설비투자(**FCF 대리지표**, 1986 OE 아님) | SEC XBRL `NetCashProvidedByUsedInOperatingActivities` + `PaymentsToAcquirePropertyPlantAndEquipment`(또는 `ProductiveAssets`) | 둘 중 하나라도 누락 시 `N/A(MISSING_OWNER_EARNINGS)`로 두고 DCF·PASS 보류(**`HOLD`**). 값이 있어도 "FCF 대리"로만 표시 |
| **② `1986 서한 Owner Earnings`** | `(a) 보고이익 + (b) D&A·비현금비용 − (c) 유지 설비투자(추정) − (유지에 필요한 추가 운전자본)` | `NetIncomeLoss`, `DepreciationDepletionAndAmortization`(또는 현금흐름표 비현금조정), 유지/성장 CapEx 구분(10-K MD&A/주석 또는 추정), 운전자본 증감 | 유지 CapEx 또는 운전자본 항목을 확보/추정할 수 없으면 임의로 `OCF−CapEx`를 1986 OE로 부르지 않고 **"1986 OE 산출 불가(`N/A`)"** 처리, 발굴 후보는 유지하되 **`PASS` 단정 금지(`HOLD`)** |
| **③ `OCF − D&A`** (`v2` 상한 근사, `v2_metrics.py:147-200`) | 감가상각비(D&A)를 유지 설비투자의 대리값으로 본 근사치 | `NetCashProvidedByUsedInOperatingActivities` + `DepreciationDepletionAndAmortization` | D&A 누락 시 구간 상한 `N/A`, 단일 `OCF−CapEx`만으로 OE 구간 검증 완료라고 표시하지 않음(**`HOLD`** 후보) |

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
| 1 | 뮤즈 `7b023d8` 검수·DCF 결정(`#313`) 반영 및 Dot 독립 확인 | 뮤즈(완료)·Dot(대기) | 반영 완료 / Dot 확인 대기 |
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
