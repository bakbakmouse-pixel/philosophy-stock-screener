# 사례 카드 스키마 `case-cards-2.0.1` — v2.0.1 보완(#70·#78·#83 합의)

자비스 팀의 '기업 발굴 노트'가 소비하는 `out/case_cards.json`의 스키마 문서다.
이 파일은 **허용값(enum)**, **값이 없는 필드의 표기 규칙**, **공시 근거 추적 형식**,
**중복 필드 정합성**, **버핏 책 체크리스트 결정 표기**를 고정한다.

> 기준 커밋: v2.0.1 패치. `out/decisions.json`(B 시점 1차 정량 판정)은 이 패치 전후로 **바이트 동일**이다.
> 카드·문서에 추가된 것은 모두 보조·설명 필드이며, 1차 게이트 판정과 후보 수를 바꾸지 않는다.

---

## 1. 허용값(enum) 고정 — `enums`

`out/case_cards.json`의 최상위 `enums`가 허용값의 단일 출처다. 코드는
`src/screen/case_cards.py::ENUMS`이고, 카드 생성 시점에 `validate_case_card()`가 검사한다.

| 경로 | 허용값 | 의미 |
|---|---|---|
| `verdict.quant_status_a` | `정량 검토 후보` · `혼재` · `관찰` · `보류` | v1 동결 규칙의 A 시점 정량 라벨 |
| `verdict.quant_status_b` | 같음 | v1 동결 규칙의 B 시점 정량 라벨(카드의 초점) |
| `two_questions.q1_business.quant_label` | 같음 | ① 질문의 정량 라벨 — `verdict.quant_status_b`와 **항상 같은 값** |
| `v2_review.status` | `확정` · `미확정` | 해자 방향 + 반증 3종이 모두 채워졌는지 |
| `buffett_book_checklist.status` | `pending_user_verification` · `book_verified` | 책 실물 대조 상태. 이 파이프라인은 **확인 전이므로 첫 값만 생성**한다. `book_verified`는 사용자가 책을 직접 확인한 뒤에만 쓸 수 있는 예약값 |
| `null_fields[].status` | `누락` · `결측` · `보류` | 값이 없는 필드의 사유 구분(§2) |

- 라벨을 늘리려면 `config.QUANT_STATUS_VALUES`·`case_cards.ENUMS`·이 문서를 함께 고친다.
- 검증: `card_enum_violations(card)`가 위반 사유 목록을 돌려주고, `validate_case_card(card)`가
  `AssertionError`로 생성을 멈춘다.

---

## 2. 값이 없는 필드 — `null_fields` (누락 / 결측 / 보류)

v2.0.0까지는 어떤 필드는 `null`, 어떤 필드는 키 없음, 어떤 필드는 `"N/A"` 문자열로 섞여 있었다.
v2.0.1부터 **값이 없는 모든 필드는 `null`로 두고**, 카드마다 `null_fields` 배열에
`{path, status, reason}`을 남긴다.

| status | 뜻 | 예 |
|---|---|---|
| `누락` | 정의상 값이 없는 항목(범위 밖·보조 지표라 판정 없음·주석 항목) | `two_questions.q2_price.margin_of_safety.number`, `evidence_sections.filing_basis[*].passed`(보조 지표) |
| `결측` | 원천 자료·추적 정보가 없어 값이 없음 | `v2_supplementary.gp_to_assets.series[0].value`(FY2021 총자산이 10-K 재무상태표에 없음) |
| `보류` | 산출 예정이나 확정 조건이 미충족 | `v2_supplementary.shareholder_return.shareholder_yield_on_market_cap.value`(B 시점 주식수 미확정) |

- `path`는 카드 안의 위치를 그대로 적는다(`배열[0].필드` 형식).
- `null`과 **키 없음**은 같은 결측으로 취급한다. `validate_case_card()`가 카드 전체를 훑어
  사유가 등록되지 않은 `null`이 하나라도 있으면 생성을 멈춘다.
- 최상위 `null_policy`에 같은 규칙이 문장으로 들어 있다.

---

## 3. `evidence_sections.filing_basis[]` — 추적성 강화

각 항목은 다음 형태다.

```jsonc
{
  "area": "공시 근거",
  "item": "C1 영업이익률 개선",
  "passed": false,
  "value": "14.21%",            // 값에 단위를 함께 표기
  "unit": "%",                   // %, $/주, B$, M$ 등
  "change": "-1.07pp",
  "change_unit": "pp",
  "text": "영업이익률 14.21% (-1.07pp)",
  "evidence_kind": "XBRL 검증 가능",
  "source": "screen-rules-v1.0.0 C1 · 10-K 0000354950-24-000062 · FY2023 (2023-01-30~2024-01-28)",
  "filing": {
    "form": "10-K", "accession": "0000354950-24-000062",
    "accepted_at": "2024-03-13T16:31:59-04:00",
    "fiscal_period": "FY2023", "period_start": "2023-01-30", "period_end": "2024-01-28",
    "filing_url": "https://www.sec.gov/Archives/edgar/data/354950/..."
  }
}
```

- `source`에는 **규칙/절 + 공시 종류 + 접수번호(accession) + 회계기간(기간)** 을 모두 병기한다.
- 3년 누적 항목(C3)은 `fiscal_period`에 `FY2021~FY2023`, `period_start`에 가장 이른 시작일을 적는다.
- `value`는 단위를 포함한 문자열이다. 단위만 따로 보려면 `unit`을 쓴다.
- 보조 지표(GP/A·Owner Earnings·주주환원율)는 `supplementary_only: true`이고 `passed`는 `null`이다
  (1차 게이트 판정 대상이 아님 — `null_fields`에 사유가 등록된다).

---

## 4. 중복 필드 정합성 — 생성 시점 `assert`

같은 값을 두 곳에 쓰는 필드는 `assert_card_consistency(card)`가 생성 시점에 검사한다.
어긋나면 카드가 만들어지지 않고 `AssertionError`로 멈춘다.

| 필드 A | 필드 B | 검사 |
|---|---|---|
| `two_questions.q1_business.quant_label` | `verdict.quant_status_b` | 같아야 함 |
| `two_questions.q1_business.quant_label` | `observation_dates.B.screen_status` | 같아야 함 |
| `evidence_sections.next_quarter_checks` | `next_quarter_checks`(최상위) | 완전히 같아야 함 |
| `two_questions.q1_business.why_this_verdict[*].{passed,value}` | `evidence_sections.filing_basis[같은 item].{passed,value}` | 같아야 함 |
| `two_questions.q2_price.close` | `price_context.B.price.value` | 같아야 함 |
| `v2_supplementary.shareholder_return.ratio` | `total_return.value ÷ fcf.value` | 오차 1e-9 이내 |
| `v2_supplementary.shareholder_return.fiscal_period` | `period_alignment.cash_flow_fiscal_period` | 같아야 함 |
| `buffett_book_checklist.status == pending_user_verification` | `buffett_book_checklist.decision` | `"미정"` 또는 `null`이어야 함 |

---

## 5. 버핏 책 체크리스트 — 오독 방지

`buffett_book_checklist.status`가 `pending_user_verification`인 동안에는 결정이 확정처럼 읽히면 안 된다.

```jsonc
"buffett_book_checklist": {
  "status": "pending_user_verification",
  "status_label": "직접 확인 예정",
  "decision": "미정",                       // 확정처럼 읽히지 않는 최상위 요약
  "decision_status": "미정",
  "decision_note": "책 실물 대조는 사용자가 직접 확인할 예정이라 결정을 확정하지 않는다. …",
  "decision_source": { /* 원본 체크리스트의 decision 블록을 그대로 보존 */ },
  "items": [ /* 7개 주장, 모두 pending_user_verification */ ]
}
```

- 확인이 끝나 `status`가 바뀌면 `decision`에 그 결정을 적는다.
- `decision_source`는 원본(`data/v2/buffett_book_checklist.json`)의 결정 블록이다. 정보를 지우지 않는다.

---

## 6. v2 보조 지표 블록 — `v2_supplementary`

`out/HD_B.json`·`out/LOW_B.json`의 `v2`와 같은 내용이 카드에도 실린다(보조, `affects_primary_gate: false`).

- `gp_to_assets` — 총이익 ÷ 기말 총자산(§6.3)
- `owner_earnings_range` — [영업현금 − 총 CapEx, 영업현금 − D&A] 구간(§6.6)
- `shareholder_return` — **현금 기준 배당·자사주 주주환원율**(v2.0.1)

### 6.1 `v2_supplementary.shareholder_return`

```jsonc
{
  "basis": "현금흐름표 기준(Cash basis)",
  "fcf_definition": "FCF = 영업활동현금흐름 − |설비투자 현금지출(CapEx)| …",
  "fiscal_period": "FY2023",
  "period_alignment": {
    "cash_flow_fiscal_period": "FY2023",
    "cash_flow_period_start": "2023-01-30", "cash_flow_period_end": "2024-01-28",
    "observation_label": "B", "observation_instant": "2024-04-30T16:00:00-04:00",
    "observation_trading_date": "2024-04-30", "same_period": false,
    "note": "배당·자사주는 FY2023 현금흐름표의 현금 유출액이고, 관측시점은 B=2024-04-30 종가다. …"
  },
  "dividends_paid":    {"value": 8383000000.0, "unit": "USD", "tag": "PaymentsOfDividendsCommonStock", …},
  "share_repurchase":  {"value": 7951000000.0, "unit": "USD", "tag": "PaymentsForRepurchaseOfCommonStock", …},
  "total_return":      {"value": 16334000000.0, "formula": "dividends_paid + share_repurchase"},
  "fcf":               {"value": 17946000000.0, "formula": "operating_cash_flow - abs(capex)"},
  "ratio": 0.9101749694, "ratio_pct": 91.0175,
  "series": [ {"fiscal_period": "FY2021", "ratio_pct": 155.6159}, … ],
  "source_tags": {"dividends_paid": ["PaymentsOfDividendsCommonStock", …], "statement": "현금흐름표 …"},
  "shareholder_yield_on_market_cap": {"value": null, "unit": "ratio", "status": "보류", "reason": "…", "needs": "…"},
  "single_year_caution": "단일 회계연도 비율만으로 두 회사의 자본배분 우열을 단정하지 않는다. …",
  "supplementary_only": true, "affects_primary_gate": false
}
```

필수 조건 4가지가 모두 필드로 남는다.

1. `basis`에 **현금흐름표 기준(Cash basis)** 명시
2. `fcf_definition`에 FCF 정의 명시
3. `period_alignment`에 회계연도와 관측시점(B `2024-04-30`)의 기간 구분 표기(`same_period: false`)
4. `single_year_caution`(단일 연도로 우열 단정 금지) + `source_tags`(원천 태그명 병기)

시가총액 분모 주주환원 수익률은 B 시점 발행주식수가 확정되기 전이라 `null` + `status: "보류"` + 사유로 둔다.

---

## 7. comparable sales 정의 차이

`out/comparison.md`·`out/case_cards.json`·`data/v2/mda_observations.json`이 같은 블록을 공유한다.

- HD: 52주 초과 점포 포함 · 이전(relocation) 포함 · 폐점 제외
- LOW: 13개월 초과 · 이전 시 제외 후 재편입 · 폐쇄 발표 월부터 제외
- `identical: false`, `allowed_use: "방향 비교만 허용…"`, `f1_status: "F1 판정 보류 유지"`
- F1 반증 트리거의 `comparison_limit`에도 같은 내용이 실린다.
