# 투자 철학 → 검증 가능한 지표 (2단계: 가격·사후평가 추가)

이 문서는 **누가 무엇을 주장했고, 우리가 그것을 어떤 대리지표로 바꿨으며, 실제 기업에서 무엇이
관측됐는지**를 분리해 적는다. 세 층을 섞으면 "좋은 회사"와 "좋은 투자"가 구분되지 않고,
원문에 없는 수식을 논문의 재현이라고 부르는 오류가 생긴다.

| 층 | 이 문서에서의 표기 | 뜻 |
|---|---|---|
| ① 투자자 원문 주장 | **[원문]** | 인용한 문장 그대로. 출처 링크 포함 |
| ② 연구팀 대리지표 | **[대리]** | 우리가 그 주장을 재보려고 만든 계산·규칙. 검증된 전략이 아니라 **팀 1차 가설** |
| ③ 실제 기업 증거 | **[증거]** | HD·LOW 원공시에서 관측된 값. 공시 accession으로 추적 가능 |
| ④ 범위 밖 | **[보류]** | 이번 표본으로 답할 수 없어 비워 둔 것 |

> 표본은 미국 주택개량 소매 2개 기업(HD, LOW), 관측일 A(2023-04-28 마감)·B(2024-04-30 마감)뿐이다.
> 사후 성과로 고른 표본이 아니며, 이 결과로 초과수익이나 예측력을 입증하지 않는다.
> 현재 시점의 사실을 알고 수행한 **역사적 재현**이라는 한계를 그대로 안고 있다.

---

## 1. 워런 버핏 — "가격 인상과 경쟁 이후에도 남는 해자"

### [원문] 2007 주주서한
- "A truly great business must have an enduring ‘moat’ that protects excellent returns on invested capital."
- "The dynamics of capitalism guarantee that competitors will repeatedly assault any business ‘castle’ that is earning high returns."
- 해자의 예로 **low-cost producer(GEICO, Costco)** 또는 **powerful world-wide brand(Coca-Cola, Gillette, American Express)** 를 든다.
- "A moat that must be continuously rebuilt will eventually be no moat at all."
- "Long-term competitive advantage in a stable industry is what we seek in a business."
- 같은 서한에서 버크셔는 보유 기업을 "실적 개선"과 "해자가 넓어졌는가"의 **두 가지 시험**으로 평가한다고 적는다.
- 출처: <https://www.berkshirehathaway.com/letters/2007ltr.pdf> (2026-12-15 내려받아 해당 문장 확인)

### [대리] 팀 지표
- 영업이익률(`OperatingIncomeLoss / 매출`)과 그 **전년 대비 변화(pp)** — "높은 투자자본수익을 지키는가"의
  가장 거친 대용.
- 3년 누적 FCF > 0 — 해자가 유지되면 현금이 남는다는 가정의 최소 조건.
- 판정 규칙 `screen-rules-v1.0.0`: 최근 연도 영업이익률 **and** 희석주당 FCF가 모두 개선 + 3년 누적
  FCF > 0 → `정량 검토 후보`. 한 지표만 개선 → `혼재`, 둘 다 아님 → `관찰`, 입력 결측 → `보류`.

### [증거] 이 표본에서 관측된 것
| 회사 | 시점 | 최신 FY | 영업이익률 | Δ | 해자 해석에 유의할 점 |
|---|---|---|---|---|---|
| HD | A | FY2022 | 15.27% | +0.03pp | 개선 폭이 표시 반올림 오차(±0.01pp) 수준 — "개선"으로 세지 않음 |
| HD | B | FY2023 | 14.21% | −1.07pp | 매출 −3.0%와 동반 하락 |
| LOW | A | FY2022 | 10.47% | −2.10pp | 53주(370일) 회계연도 |
| LOW | B | FY2023 | 13.38% | +2.91pp | 마진은 개선, 주당 현금은 감소 |

### 경계 (이 지표가 답하지 못하는 것)
- 영업이익률은 **가격 결정력의 증거가 아니다.** 원가 하락·인플레이션 전가·비용 이연·믹스 변화가
  같은 방향으로 움직인다. 마진 상승을 가격 결정력으로 읽는 것이 이 프로젝트가 경계하는 첫 번째 오류다.
- 기존점(comp) 매출, 거래 건수, 객단가는 **원문 서술**이라 이 파이프라인은 수치화하지 않는다.
  (B 시점 뮤즈 정성 검토의 "기존점 매출 −3.2%"는 뮤즈 제시 값이며 피클 파이프라인 **미검증**이다.)
- 해자의 "넓어짐"은 2개 시점·2개 기업으로 판정할 수 없다. **[보류]**

---

## 2. 테리 스미스 — "영업이익이 현금으로 이어지고, 재투자 후 주당 현금이 개선되는가"

### [원문] Fundsmith Owner's Manual
- "In our view, a high quality business is one which can sustain a high return on operating capital employed. **In cash.**"
- "They start talking about growth in earnings per share and other gibberish. **Earnings per share is not the same as cash**, but more importantly it takes no account of the capital employed to generate those earnings or the return which is earned on it."
- 종목 발굴 방식: "a screening process of their financial results to identify **high return, cash generative, consistently performing** businesses."
- 성장의 정의: "reinvest at least a portion of their excess cash flow back into the business to grow while generating a high return on the cash thus reinvested. Over time, this should compound shareholders’ wealth by generating more than a pound of stock market value for each pound reinvested."
- 출처: <https://www.fundsmith.co.uk/media/mv3abv1h/owner-s-manual.pdf> (2026-12-15 내려받아 확인)

### [대리] 팀 지표 — 수식 (버전 `metric-formulas-v1.0.0`)
| 지표 | 수식 | 이 구현이 막는 오류 |
|---|---|---|
| FCF | `영업활동현금흐름 − abs(설비투자)` | 투자활동현금흐름 **전체**를 빼는 오류, 설비투자 음수 부호 반전, 매각대금 상계. 원부호는 `sign_normalized_from`에 보존 |
| 희석주당 FCF | `FCF / 희석 가중평균주식수` | 기말 발행주식수 혼용, 천·백만 단위 오독, 분할 미반영 |
| **현금전환(3년)** | `ΣFCF(최근 3개 회계연도) / Σ순이익(같은 3개 연도)` | 분모가 0 이하면 `null` + 사유(비양수). EPS 주석의 "Net earnings allocable to common shares" 대신 **손익계산서 본문 `Net earnings`** 를 고르는 문장 우선순위 적용 |
| **ROIC(보조)** | `NOPAT / 평균 투자자본`, NOPAT = `영업이익 × (1 − 유효세율)`, 투자자본 = `자기자본 + 장기부채(유동+비유동) + 단기차입 + 운용리스부채 + 금융리스부채 − 현금성자산`, **기초·기말 평균** | 리스부채 누락, 현금 미공제, 자기자본 음수(자사주 매입)로 인한 분모 왜곡, ±150% 초과 왜곡 |

**현금전환 3년**은 "영업이익이 현금으로 이어졌는가"를 한 숫자로 보는 팀의 대리지표다. 100%를 넘으면
순이익보다 현금이 많았다는 뜻이지만, **재고 유동화·일회성 현금 유입**이 섞이면 같은 숫자가 나오므로
반드시 정성 검토와 함께 읽는다(이번 표본의 HD B가 정확히 그 경우다).

**ROIC가 `N/A`인 사유 (LOW A·B, HD A)** — 계산을 게을리한 것이 아니라 **규칙상 보류**다.
- LOW A: 자기자본 −$14.254B (기말) → 투자자본이 불안정.
- LOW B: 자기자본 −$15.050B → 동일 사유.
- HD A: 기초(FY2021) 자기자본 −$1.696B → 평균 투자자본이 왜곡.
- HD B만 계산됨: NOPAT $16.484B ÷ 평균 투자자본 $49.348B = **33.40%**.
- 원인은 두 회사 모두 대규모 자사주 매입으로 자기자본이 마이너스가 된 회계 구조다. 이 경우
  `자기자본 + 부채 − 현금`은 자본의 크기를 나타내지 못하므로 숫자를 만들어 내지 않는다.

### [증거] 이 표본에서 관측된 것
| 회사 | 시점 | 3년 FCF 합 | 3년 순이익 합 | 현금전환 | 희석주당 FCF | Δ |
|---|---|---|---|---|---|---|
| HD | A | $41.877B | $46.404B | 90.2% | $11.22 | −2.02 |
| HD | B | $43.447B | $48.681B | 89.2% | $17.91 | +6.69 |
| LOW | A | $24.278B | $20.714B | 117.2% | $10.71 | −1.10 |
| LOW | B | $21.196B | $22.605B | 93.8% | $10.58 | −0.14 |

- HD B의 주당 현금 급증(+$6.69)은 **매출 −3.0%·마진 −1.07pp**와 같은 해에 나왔다. 현금이 영업
  개선이 아니라 운전자본(재고)에서 나왔을 가능성이 커서, `혼재`로 두고 정성 검토에서 `관찰`로 보정했다.
- LOW A의 117%는 3년 중 FY2020~FY2022 순이익 대비 현금이 컸다는 뜻이지, 사업이 좋아졌다는 뜻이 아니다.

### 경계
- 재투자 **후** 주당 현금 개선을 진짜로 보려면 주식수 변화·자사주 매입·배당을 분리해야 한다.
  이 파이프라인은 희석주식수만 반영하며, **자사주 매입 효과를 별도로 분해하지 않는다. [보류]**
- 회계기간 차이(52주 vs 53주)는 `is_53_week`로 표시만 하고 52주로 환산해 판정하지 않는다(판정은 공시값).

---

## 3. 하워드 막스 — "가격을 고려해도 의미가 있는 판단인가"

### [원문] I Beg to Differ (2022-07-26)
- "The **consensus opinion of market participants is baked into market prices.** Thus, if investors lack
  insight that is superior to the average of the people who make up the consensus, they should expect
  average risk-adjusted performance."
- "market prices are the result of everyone’s collective thinking and … it’s hard for any individual to
  consistently figure out when the consensus is wrong and an asset is priced too high or too low."
- "If you seek superior investment results, you have to invest in things that others haven’t flocked to
  and caused to be fully valued."
- 앤드루 막스의 문장을 그대로 인용: "**Readily available quantitative information with regard to the
  present cannot be the source of superior performance.**"
- 출처: <https://www.oaktreecapital.com/insights/memo/i-beg-to-differ> (2026-12-15 확인)

> 마지막 인용은 이 프로젝트에 대한 가장 정직한 경고다. 우리가 쓰는 XBRL 숫자와 종가는 **누구나
  접근 가능한 현재의 양적 정보**다. 그러므로 이 스크리너는 그 자체로 초과성과의 원천이 될 수 없고,
  "무엇을 볼지 좁히는 도구" 이상으로 주장하지 않는다.

### [대리] 팀 지표 — 가격 컨텍스트
- 관측일 **정규장 종가**(배당 미조정 close, 조정 종가는 참고 필드) × 그 시점에 알려진 **희석주당 FCF**.
- `fcf_yield_latest = 희석주당 FCF(최신 FY) / 관측일 종가`
- `fcf_yield_3y_avg = 평균(각 FY의 희석주당 FCF / 그 FY 말 종가)` — 자기 이력 대비 현재 가격 수준
- `peer.diff_pp = 이 회사 수익률 − 같은 날 동종 회사 수익률` — 동종 대비 기대 차이
- `fcf_yield_vs_3y_avg_pp` — 시장이 역사적 평균보다 더/덜 요구하는가
- **역산(DCF)·내재 성장률·민감도는 하지 않았다.** 지시서상 확장 목표이고, 하려면 할인율·기간·
  영구성장률·주식수 가정을 공개해야 하므로 이번 범위에서 **[보류]** 로 남겼다.

### [증거] 관측된 가격과 기대
| 회사 | 시점 | 종가 | 기준 희석주당 FCF | FCF 수익률 | 3년 평균 | 평균 대비 | 동종 대비 |
|---|---|---|---|---|---|---|---|
| HD | A | $300.54 | $11.22 (FY2022) | 3.73% | 3.58% (2년*) | +0.16pp | LOW 대비 −1.42pp |
| HD | B | $334.22 | $17.91 (FY2023) | 5.36% | 4.06% (3년) | +1.29pp | LOW 대비 +0.72pp |
| LOW | A | $207.83 | $10.71 (FY2022) | 5.15% | 4.99% (2년*) | +0.16pp | HD 대비 +1.42pp |
| LOW | B | $227.99 | $10.58 (FY2023) | 4.64% | 4.94% (3년) | −0.30pp | HD 대비 −0.72pp |

\* A 시점의 3년 평균은 FY2020 말 종가가 **단일 출처**여서 검증 통과 2개 연도만 사용했다(아래 §6).

읽는 법(막스 관점):
- **HD B**: 가격이 오르는 동안 주당 현금이 더 크게 늘어 수익률이 자기 3년 평균보다 +1.29pp 높다.
  → "시장이 HD의 현금흐름을 역사적으로보다 낮게 값 매기고 있다"는 관측. 단, 그 현금이 일회성(재고)일
  수 있으므로 이 수익률은 **지속 가능한 FCF 기준이 아니다.**
- **LOW B**: 수익률이 3년 평균보다 −0.30pp 낮고 동종(HD)보다 −0.72pp 낮다. → 시장이 LOW의 현금흐름을
  상대적으로 높게 값 매기고 있다(또는 HD 현금이 일회성으로 부풀려졌다).
- 대안 해석은 `price_context.alternative_explanation`에 **미검증 팀 1차 가설**로 적었다. 이것을
  "시장 컨센서스"라고 부르지 않는다. 우리는 컨센서스를 관측한 것이 아니라 **가격과 배수만** 봤다.

### 경계
- 단일 시점 종가 ÷ 단일 연도 FCF는 밸류에이션이 아니다. 할인율·성장률을 넣지 않았고, 두 시점만 봤다.
- A→B 가격 변화(HD +14.16%, LOW +11.96%, 배당 조정)는 **서술용 사실**이며 성과 검증이 아니다.

---

## 4. Novy-Marx(2010)와 이 프로젝트의 차이

Novy-Marx, "The Other Side of Value: Good Growth and the Gross Profitability Premium"(NBER WP 15940,
2010; JFE 2013)는 **총이익/총자산(gross profits-to-assets)** 이라는 수익성 변수로 미국 주식
**횡단면(cross-section)** 을 정렬해, 수익성과 평균수익률의 관계가 book-to-market과 비슷한 설명력을
가진다는 것을 보인다(1963~2010 표본, 포트폴리오 정렬·회귀, 월별 평균수익률). 이 프로젝트는 그 논문의
**재현이 아니다.** 변수도 다르고(우리는 총이익이 아니라 영업이익률·FCF·주당 FCF·3년 현금전환·ROIC),
대상도 다르며(미국 전체 횡단면이 아니라 같은 업종 2개 기업), 방법도 다르다(포트폴리오 정렬·회귀·수익률
검정이 아니라 공시 숫자 대조와 사례 판정). 논문이 말하는 것은 "수익성 지표가 횡단면 수익률을 설명한다"는
통계적 주장이고, 우리가 하는 것은 "이 두 회사의 그해 사업이 좋아졌는가"라는 사례 판정이다. 따라서 이
저장소의 어떤 숫자도 논문의 결과를 재현하거나 반박하는 증거로 인용될 수 없다.

---

## 5. 사전 판정과 사후 평가의 분리 (프로토콜)

1. A·B 판정을 **파일과 커밋으로 먼저 고정**한다. 이 저장소에서는 커밋
   `5d5897731fad7700965ba9de9417040e0b3f327a`가 그 기준점이다.
2. 그 다음에 후속 공시(FY2024 10-K)를 연다. 여는 코드는 `src/screen/outcome.py` **한 곳**뿐이다.
3. 후속 공시를 계산할 때도 규칙은 **동결본**(`screen-rules-v1.0.0`)을 그대로 쓴다. 데이터만 새것이다.
4. outcome 레코드는 `out/outcomes.json`·`data/outcomes/<SYMBOL>.json`에 분리 저장하고,
   `A/B` 판정·사례 선택·임계치에 되먹이지 않는다.
5. 검증: `out/decisions.json`(판정 지문)이 1단계 커밋과 **바이트 단위로 동일**하고,
   테스트 ⑥(후속 실적 파일 제거 시 판정 불변)이 통과한다.

후속 평가 2건의 결과는 `out/comparison.md`의 "사후 평가" 절에 있다. 요약하면 HD는 `혼재 → 관찰`
(B 카드의 "현금은 일회성" 반론이 지지됨), LOW는 `혼재 → 혼재`(마진 반등은 되돌려졌고 주당 현금은 개선).
이 2건으로 규칙의 예측력을 입증하지 않는다.

---

## 6. 가격 데이터의 출처·검증·재배포

- **두 출처 교차 검증**: Yahoo Finance chart API(v8)와 stockanalysis.com history API에서 같은 거래일
  종가를 받아 차이가 **$0.01 이내**일 때만 값을 쓴다(`price-data-1.0.0`, `PRICE_MATCH_TOLERANCE`).
  - 불일치 → `null` + 사유 (평균으로 덮지 않는다)
  - 한 곳만 응답 → `단일 출처`로 표시하고 **FCF 수익률 계산에서 제외**
  - 거래일이 서로 다르게 잡히면 → `날짜 불일치`로 보류
- **요청일이 휴장일이면** 직전 거래일 종가를 쓰고 `price_date`에 실제 사용일을 남긴다
  (예: HD FY2024 말 2025-02-02 → 2025-01-31 종가).
- **재배포**: 원 일별 시계열은 저장소에 넣지 않는다(`data/prices/raw/`는 `.gitignore`). 저장소에는
  보고서가 인용한 종가만 `data/prices/prices_used.json`에 출처 URL·조회 시각·두 출처 값·SHA-256과
  함께 남긴다. 다시 받는 방법은 `python -m screen.cli prices` 한 줄이다.
- 2026-12-15 조회 시점에 **2021-01 두 건(HD 2021-01-29, LOW 2021-01-29)** 은 두 번째 출처가 5년치만
  제공해 단일 출처로 남았다. 이 두 값은 `verified: false`이며 A 시점 평균에서 빠진다. 지어내지 않는다.

---

## 7. 자비스 팀용 JSON 실행법

```bash
git clone https://github.com/bakbakmouse-pixel/philosophy-stock-screener.git
cd philosophy-stock-screener
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export PYTHONPATH=src

# 1) A·B 재생 + 가격 + 정성 + 사후 평가 (인터넷 불필요)
python -m screen.cli replay --with-outcomes

# 2) 산출물
#    out/case_cards.json   ← 자비스 팀이 읽는 사례 카드 (기업·A/B·판단·근거 4+ROIC·반론·가격·다음 조건·outcome)
#    out/outcomes.json     ← B 고정 이후 사후 평가 (분리 레코드)
#    out/screen_result.json, out/{HD,LOW}_{A,B}.json, out/comparison.md/html, out/decisions.json
```

카드 필드 요약: `verdict.quant_status_b`(동결 규칙) / `verdict.qualitative_review`(뮤즈 별도 필드) /
`evidence_metrics`(영업이익률·FCF·희석주당 FCF·3년 현금전환 + ROIC, 각각 태그·fact_id 추적) /
`strongest_counterargument` / `price_context` / `next_quarter_checks` / `outcome`(분리).
