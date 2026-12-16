# HD·LOW 공시·가격 기반 스크리너 — 2단계

미국 주택개량 소매업 두 기업(Home Depot `HD`, Lowe's `LOW`)의 **연차 공시(10-K)만**으로
영업이익률·잉여현금흐름(FCF)·희석주당 FCF·현금전환(3년)·ROIC(보조)를 계산하고, 동결한 규칙으로
두 과거 관측일 **A(2023-04-28 미국 정규장 마감)**·**B(2024-04-30 미국 정규장 마감)**를 다시 판정하는
재생(replay) 엔진이다. 2단계에서 다음을 더했다.

| 2단계 추가 | 내용 | 산출물 |
|---|---|---|
| **B 판단 동결** | 1단계 커밋 `5d58977`이 기준점. 판정 로직·임계치는 이후 한 줄도 바꾸지 않았다 | `out/decisions.json`(1단계와 바이트 동일) |
| **사후 평가** | B 고정 **뒤에** 연 FY2024 10-K로 사업 가설 검증 (분리 레코드) | `out/outcomes.json`, `data/outcomes/*.json`, `out/*_C_FY2024.json` |
| **가격 지표** | 관측일 종가를 **두 출처로 교차 검증**하고 FCF 수익률·3년 평균·동종 비교 기록 | `data/prices/prices_used.json`, `price_context` |
| **정성 검토 병기** | 뮤즈 정성 보정을 `qualitative_review`로 별도 연결(정량 판정 덮어쓰지 않음) | `out/*.json`, `out/comparison.md` |
| **사례 카드 JSON** | 자비스 팀·민준 2분 리뷰용 카드 | `out/case_cards.json` |

> 이 문서의 숫자는 모두 실제 SEC 공시와 실제 시세에서 나온 값이다. 테스트용 합성 숫자는
> `tests/factories.py` 안에만 있고 실증 결과와 섞이지 않는다.
> 투자 철학 → 지표 변환의 근거와 한계는 **[docs/philosophy_framework.md](docs/philosophy_framework.md)** 에 있다.

---

## 1. 지금 바로 실행하기 (인터넷 불필요)

```bash
cd philosophy-stock-screener
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export PYTHONPATH=src

# A·B 재생 → 비교표(MD/HTML) + 상세 JSON + 사례 카드 + 사후 평가 (+ v2 보조 지표)
python -m screen.cli replay --with-outcomes
```

결과 파일:

| 파일 | 내용 |
|---|---|
| `out/case_cards.json` | **자비스 팀·민준용 사례 카드** — `two_questions`(① 사업이 좋아졌나? ② 주가에 이미 반영됐나?) + `evidence_sections`([공시 근거] [반대 근거] [다음 분기 확인]) + `v2_supplementary`(GP/A·Owner Earnings 구간·주주환원율·comparable sales 정의·해자 방향·반증 3종) + `null_fields` + 분리된 outcome |
| `out/comparison.md` | 비교표 + **2분 리뷰 두 질문** + 사례 카드 + **가격 지표** + **v2 보조 지표** + **버핏 책 상태** + 뮤즈 정성 검토 + 사후 평가 |
| `out/comparison.html` | 같은 내용의 정적 HTML (두 질문 타일 → 근거 세 영역 → v2 표) |
| `out/outcomes.json` | B 판정 고정 이후 사후 평가 레코드 (판정과 분리) |
| `out/screen_result.json` | A·B 전체 결과(비교·문서·가격 컨텍스트·사후 평가·한계) |
| `out/HD_A.json` … `out/LOW_B.json` | 기업·시점별 상세 레코드 (`price_context`, `qualitative_review`, `outcome` 포함) |
| `out/HD_C_FY2024.json`, `out/LOW_C_FY2024.json` | 사후 평가 시점(FY2024 10-K) 재생 문서 |
| `out/decisions.json` | 판정 지문(fingerprint). 재실행·단계 간 비교용 — **1단계 커밋과 동일해야 한다** |
| `out/cross_check.json` | `verify` 실행 시 SEC companyfacts 대조 결과 |

### 데이터를 다시 받으려면 (인터넷 필요)

```bash
export EDGAR_IDENTITY="<이름 또는 팀> <실제 이메일>"   # SEC가 요구하는 식별 정보
python -m screen.cli bundle --since 2022-06-01 --max-filings 3   # 공시 번들
python -m screen.cli v2-facts                                    # v2 보조 사실(총이익·총자산·D&A)만 추가 추출
python -m screen.cli v2-facts --logicals dividends_paid,share_repurchase   # v2.0.1 현금 기준 배당·자사주 태그만 추가
python -m screen.cli prices                                      # 종가(두 출처 교차 검증)
python -m screen.cli outcomes                                    # 사후 평가 레코드(인터넷 불필요)
```

`EDGAR_IDENTITY`가 비어 있으면 클라이언트가 **요청을 보내지 않고 즉시 실패**한다(`src/screen/edgar_source.py: identity()`).

---

## 2. 범위·표본·시점 (동결)

| 항목 | 값 | 근거 |
|---|---|---|
| 비교 기업 | HD (CIK 354950), LOW (CIK 60667) | 같은 업종(미국 주택개량 소매). 사후 성과로 고르지 않았다 |
| A | `2023-04-28T16:00:00-04:00` (미국 정규장 마감) | 그 시각까지 **접수(accepted)** 된 공시만 사용 |
| B | `2024-04-30T16:00:00-04:00` (미국 정규장 마감) | 〃 |
| 사후 평가 시점 | `2025-04-01T16:00:00-04:00` | FY2024 10-K가 모두 접수된 뒤. **규칙은 동결본 그대로** |
| 연차 공시 | 10-K, 10-K/A | A·B 각각 그 시점의 최신 10-K **한 건**에서 3개년을 모두 읽는다 |
| A에 쓴 공시 | HD `0000354950-23-000059`(FY2022), LOW `0000060667-23-000034`(FY2022) | accepted 2023-03-15 / 2023-03-27 |
| B에 쓴 공시 | HD `0000354950-24-000062`(FY2023), LOW `0000060667-24-000033`(FY2023) | accepted 2024-03-13 / 2024-03-25 |
| 사후 평가에 쓴 공시 | HD `0000354950-25-000085`(FY2024), LOW `0000060667-25-000049`(FY2024) | accepted 2025-03-20 / 2025-03-24 |
| 회계연도 | HD 1월 말 최근접 일요일, LOW 1월 말 최근접 금요일 (52/53주) | LOW FY2022·HD FY2024는 370일(53주) |

**미래 정보 차단 방식**: 판정에 쓰는 숫자는 *그 시점 최신 10-K 한 건* 안의 XBRL 사실에서만 가져온다
(그 공시가 제시한 3개년 비교치 포함). 선택 자체도 `accepted_at <= as_of`로 자른다
(`src/screen/facts.py: select_filing`). 번들에는 B 이후 공시(FY2024 10-K)도 들어 있고, 결과 JSON의
`excluded_filings`에 "쓰지 않음"으로 남는다. 후속 공시를 읽는 코드는 `src/screen/outcome.py` 한 곳뿐이다.

---

## 3. 사용한 오픈소스 (이름만 적은 것이 아니라 실제 호출 경로)

| 패키지 | 버전 | 라이선스 | 실제로 쓰는 기능 | 우리 코드의 호출 위치 |
|---|---|---|---|---|
| [edgartools](https://github.com/dgunning/edgartools) | 6.6.0 | MIT | `Company().get_filings(form="10-K")` → accession·filing_date·**accepted_at**·period_of_report·homepage_url / `Filing.xbrl()` → `.facts.get_facts_by_concept("us-gaap:...")` / `.statements.balance_sheet()`·`income_statement()`·`cash_flow_statement()` → `.to_dataframe()` | `src/screen/edgar_source.py: list_ten_k()`, `extract_filing()`, `_extract_statements()` |
| [pandas](https://github.com/pandas-dev/pandas) | 3.1.2 | BSD-3-Clause | edgartools가 돌려준 사실/표 DataFrame을 레코드로 변환, 재무제표 표 열 정렬 | `src/screen/edgar_source.py: _fact_rows()`, `_extract_statements()` |
| [pytest](https://github.com/pytest-dev/pytest) | 9.2.0 | MIT | 아래 §8의 테스트 35건 | `tests/` |
| 표준 라이브러리 `urllib` | 3.12 | PSF | 가격 두 출처 조회(2단계) | `src/screen/prices.py: _fetch_yahoo()`, `_fetch_stockanalysis()` |
| (SciPy) | 미채택 | — | 가격·역산 단계에서 근 찾기 함수를 쓰지 않았다(역산 DCF는 범위 밖) | — |

전이 의존성: `lxml==6.1.3`, `numpy==2.5.4`, `pydantic==2.14.4` (`pip freeze` 기준).
재배포: SEC 공시·XBRL 사실값은 미국 정부 공개 기록이라 번들에 담아 배포해도 된다.
**가격 원자료(일별 시계열)는 재배포하지 않는다** — §6 참고.

### SEC EDGAR 접근 규칙

- User-Agent: 환경변수 `EDGAR_IDENTITY` (필수, 실제 연락처). 값이 없으면 요청하지 않는다.
- 요청은 공시 목록 1회 + 공시별 XBRL 1회로 회사당 3건 수준이며, 초당 10건 제한 안에 있다.
- 실패 시 지수 백오프로 최대 3회 재시도(`list_ten_k`). 받은 공시는 `data/bundle/raw_filings/*.v3.json`에 캐시.
- EDGAR이 막히면 발행사 IR 공식 보고서로 대체할 수 있지만, **이번 작업도 EDGAR에서 전부 받았고
  IR 대체 경로를 실제로 쓰지 않았다**(미검증).

---

## 4. 지표 정의 (버전 `metric-formulas-v1.0.0`)

| 지표 | 계산 | 이 구현이 특별히 막는 오류 |
|---|---|---|
| 영업이익률 | `OperatingIncomeLoss / 매출` | 태그 부재 시 대체 순서를 결과에 기록 |
| FCF | `영업활동현금흐름 − abs(설비투자)` | ① 설비투자 음수 보고 시 절대값 정규화(원부호는 `sign_normalized_from`에 보존) ② 투자활동현금흐름 전체를 빼지 않음 ③ 회사별로 다른 태그(HD `PaymentsToAcquireProductiveAssets`, LOW `PaymentsToAcquirePropertyPlantAndEquipment`)를 대체 목록으로 해결 |
| 희석주당 FCF | `FCF / WeightedAverageNumberOfDilutedSharesOutstanding` | 주식수 단위(`shares`, `shares_millions`, `shares_thousands`) 환산. 기말 발행주식수와 혼용하지 않음 |
| 현금전환(3년) | `ΣFCF / Σ순이익` (같은 3개 회계연도) | 분모가 0 이하면 `null` + 이유. LOW의 EPS 주석 값 대신 **손익계산서 본문 `Net earnings`** 를 고르도록 문장 우선순위를 둔다 |
| ROIC(보조) | `NOPAT / 평균 투자자본`, NOPAT=`영업이익×(1−유효세율)`, 투자자본=`자기자본 + 장기부채(유동+비유동) + 단기차입 + 운용리스부채 + 금융리스부채 − 현금성자산`, 기초·기말 평균 | 자기자본이 음수인 해(자사주 매입)가 있으면 **보류** + 이유. ±150% 초과 시 왜곡으로 보고 보류 |

**LOW A·B, HD A의 ROIC가 `N/A`인 사유**: LOW A 자기자본 −$14.254B, LOW B −$15.050B, HD A 기초 자기자본
−$1.696B로 **분모(평균 투자자본)가 왜곡**되어 규칙상 보류했다. 계산 실패가 아니라 의도된 결측이다.
HD B만 33.40% (`NOPAT $16.484B ÷ 평균 투자자본 $49.348B`).

모든 값은 **반올림 전 원값**으로 판정한다. 표시는 2자리 반올림이며, 반올림 오차 범위
(영업이익률 0.01pp, 주당 FCF $0.01) 안의 변화는 `동률`로 처리하고 `경계` 주석을 붙인다.
결측은 `null` + `reasons`(한국어 사유)로 반환한다. 0으로 채우지 않는다.

---

## 5. 판정 규칙 (버전 `screen-rules-v1.0.0` — **팀 1차 연구 가설, 동결**)

1. 최근 회계연도 영업이익률 **AND** 희석주당 FCF가 직전 연도보다 모두 개선, **AND** 최근 3년 누적 FCF > 0
   → `정량 검토 후보`
2. 한 지표만 개선 → `혼재`
3. 둘 다 개선되지 않음 → `관찰`
4. 필수 입력 결측 → `보류`
5. 두 지표는 개선인데 3년 누적 FCF ≤ 0 → `혼재`

A→B 전이는 `비후보→후보` / `유지` / `탈락` / `보류`로 남기고 `비교한 두 관측일 중 처음` 표기를 함께 쓴다.
후보가 0개여도 유효한 결과다. **이 규칙은 검증된 전략이 아니다.**

---

## 6. 가격 데이터 (2단계)

- 출처: **Yahoo Finance chart API(v8)** + **stockanalysis.com history API**. 같은 거래일 종가가
  **$0.01 이내**로 일치할 때만 값을 쓴다(`price-data-1.0.0`).
- 불일치 → `null` + 사유 / 단일 출처 → 값은 참고로만 남기고 **FCF 수익률 계산에서 제외** /
  거래일이 다르면 `날짜 불일치`로 보류. **임의 가격 생성 금지.**
- 요청일이 휴장일이면 직전 거래일 종가를 쓰고 `price_date`에 실제 사용일을 남긴다.
- 재배포: 원 일별 시계열은 저장소에 넣지 않는다(`data/prices/raw/`는 `.gitignore`). 저장소에는 보고서가
  인용한 종가만 `data/prices/prices_used.json`에 출처 URL·조회 시각·두 출처 값·SHA-256과 함께 남긴다.
  다시 받는 방법: `python -m screen.cli prices`.
- 2026-12-15 조회 시 **2021-01 두 건은 두 번째 출처가 5년치만 제공**해 단일 출처로 남았다 → A 시점
  3년 평균은 검증 통과 2개 연도만 사용(문서·JSON에 표시).

---

## 7. JSON 구조

### 7.1 기업·시점 문서 (`out/HD_B.json`)

```jsonc
{
  "schema_version": "1.0.0",
  "symbol": "HD", "company_name": "The Home Depot, Inc.", "cik": 354950,
  "as_of": "2024-04-30T16:00:00-04:00", "as_of_label": "B", "trading_date": "2024-04-30",
  "fiscal_period": {"latest_label": "FY2023", "latest_period_end": "2024-01-28", "history": [...]},
  "accession": "0000354950-24-000062",
  "filing_url": "https://www.sec.gov/Archives/edgar/data/354950/...-index.html",
  "primary_document_url": ".../hd-20240128.htm",
  "accepted_at": "2024-03-13T16:31:59-04:00",
  "screen_status": "혼재",           // 동결 규칙의 정량 판정
  "quant_status": "혼재",            // 같은 값의 별칭(정성 검토와 구분하기 위해)
  "qualitative_review": {            // 뮤즈 정성 보정 — 판정을 덮어쓰지 않는다
    "status": "관찰", "quant_status": "혼재", "overrides_quant": false,
    "basis": ["FY2023 잉여현금흐름 증가의 상당 부분이 재고 축소에서 나와 반복되기 어렵다", "..."],
    "unverified_by_pickle": ["기존점 매출 -3.2%는 뮤즈 제시 값, 이 파이프라인 미검증"],
    "combined_label": "혼재(정량) / 관찰(정성)"
  },
  "price_context": {                 // 하워드 막스 관점
    "price": {"value": 334.22, "kind": "종가(정규장 마감, 배당 미조정)", "price_date": "2024-04-30",
              "verified": true, "sources": [{"name": "Yahoo Finance chart API (v8)", "value": 334.22}, {...}]},
    "valuation_basis": {"metric_id": "diluted_fcf_per_share", "value": 17.9101796407, "fiscal_period": "FY2023"},
    "fcf_yield_latest": 0.05359, "fcf_yield_3y_avg": 0.04060, "fcf_yield_vs_3y_avg_pp": 1.29,
    "peer": {"symbol": "LOW", "fcf_yield_latest": 0.04639, "diff_pp": 0.72},
    "alternative_explanation": "…(팀 1차, 미검증)…", "limitations": [...]
  },
  "screen": {...}, "reasons": [...], "evidence_refs": [...], "limitations": [...],
  "metrics": [ /* 지표별 레코드: 태그·fact_id·context_ref 추적 */ ],
  "excluded_filings": [{"accession": "0000354950-25-000085", "reason": "as_of 이후 접수되어 사용하지 않음"}],
  "outcome": { /* --with-outcomes/사후평가 시에만. 별도 레코드, 판정 계산에 쓰이지 않음 */ }
}
```

### 7.2 사례 카드 (`out/case_cards.json`) — 스키마 `case-cards-2.0.1`

화면 구조(자비스 '기업 발굴 노트')를 그대로 따른다. 리뷰어는 ①·② 두 질문만 읽고, 근거가 필요하면
세 영역을 펼쳐 본다. 허용값·결측 표기·추적 형식은 **[docs/case_card_schema_v2.0.1.md](docs/case_card_schema_v2.0.1.md)** 가 단일 출처다.

```jsonc
{
  "schema_version": "case-cards-2.0.1",
  "v2_supplement_version": "v2-philosophy-supplement-1.1.0",
  "null_policy": "값이 없는 필드는 모두 null_fields에 {path,status,reason}을 남긴다…",
  "enums": {"verdict.quant_status_b": ["정량 검토 후보","혼재","관찰","보류"],
            "v2_review.status": ["확정","미확정"],
            "buffett_book_checklist.status": ["pending_user_verification","book_verified"],
            "null_fields[].status": ["누락","결측","보류"]},
  "comparable_sales_definition": {"identical": false, "hd": {"key_terms": ["52주 초과","이전(relocation) 포함","폐점 제외"]},
                                  "low": {"key_terms": ["13개월 초과","이전 시 제외 후 재편입","폐쇄 발표 월부터 제외"]},
                                  "allowed_use": "방향 비교만 허용…", "f1_status": "F1 판정 보류 유지"},
  "read_flow": {"seconds": 120, "steps": ["① 사업이 좋아졌나?", "② 주가에 이미 반영됐나?", "근거 세 영역"]},
  "buffett_book_checklist": {"status": "pending_user_verification", "status_label": "직접 확인 예정",
                             "decision": "미정", "decision_source": {…}},
  "cards": [{
    "card_id": "HD-B-2024-04-30", "symbol": "HD", "company_name": "The Home Depot, Inc.",
    "two_questions": {
      "q1_business": {"question": "사업이 좋아졌나?", "answer": "엇갈린다 — 두 지표 중 하나만 개선",
                      "quant_label": "혼재", "why_this_verdict": [{"check": "C1 영업이익률 개선", "passed": false, ...}],
                      "counter_view": "..."},
      "q2_price": {"question": "주가에 이미 반영됐나?", "answer": "...", "close": 334.22,
                   "fcf_yield": 0.0536, "fcf_multiple": 18.66, "eps_multiple": 22.12,
                   "owner_earnings": {"owner_earnings_yield_low": 0.0535, "price_to_owner_earnings_low": 18.66, ...},
                   "margin_of_safety": {"number": null, "reason": "할인율 미추정"}}
    },
    "evidence_sections": {"filing_basis": [{"item": "C1 영업이익률 개선", "value": "14.21%", "unit": "%",
                                            "source": "screen-rules-v1.0.0 C1 · 10-K 0000354950-24-000062 · FY2023 (2023-01-30~2024-01-28)",
                                            "filing": {"form": "10-K", "accession": "0000354950-24-000062", "fiscal_period": "FY2023"}}],
                          "counter_evidence": [...], "next_quarter_checks": [...]},
    "verdict": {"quant_status_a": "혼재", "quant_status_b": "혼재", "qualitative_review": {...}},
    "v2_supplementary": {"gp_to_assets": {...}, "owner_earnings_range": {...},
                         "shareholder_return": {"basis": "현금흐름표 기준(Cash basis)", "ratio_pct": 91.0175,
                                                "period_alignment": {"same_period": false, …}, "series": [...]},
                         "comparable_sales_definition": {...},
                         "moat_direction": {"direction": "유지~축소", "signals": [...]},
                         "falsification_triggers": [{"trigger_id": "F1_...", "status": "판정 보류", "comparison_limit": {...}}]},
    "v2_review": {"status": "확정", "missing_fields": [], "affects_quant_label": false},
    "null_fields": [{"path": "two_questions.q2_price.margin_of_safety.number", "status": "누락", "reason": "할인율 미추정…"}],
    "buffett_book_checklist": {...}, "outcome": {...}, "limitations": [...]
  }]
}
```

v2.0.1에서 더한 규칙(자세한 표는 [docs/case_card_schema_v2.0.1.md](docs/case_card_schema_v2.0.1.md)):

| 항목 | 규칙 |
|---|---|
| `null_fields[]` | 값이 없는 모든 필드에 `{path, status, reason}`. status는 `누락`(정의상 없음)·`결측`(원천에 없음)·`보류`(확정 조건 미충족) |
| `enums` | `verdict.quant_status_*`·`quant_label`·`v2_review.status`·`buffett_book_checklist.status`의 허용값 고정. 생성 시 검증 |
| `filing_basis[].source` | 규칙·절 + 공시 종류 + 접수번호 + 회계기간 병기, `value`에 단위(`%`, `$/주`, `B$`, `M$`) 포함 |
| 중복 필드 assert | `q1.quant_label == verdict.quant_status_b`, `evidence_sections.next_quarter_checks == next_quarter_checks` 등이 어긋나면 생성 중단 |
| `buffett_book_checklist.decision` | `pending_user_verification`인 동안 `"미정"`. 원본은 `decision_source`에 보존 |

기존 필드(`verdict`, `evidence_metrics`, `strongest_counterargument`, `price_context`, `next_quarter_checks`,
`outcome`)는 그대로 남아 있어 자비스 쪽 소비 코드가 깨지지 않는다.

### 7.3 v2 보조 지표 필드 (기업·시점 문서의 `v2`)

```jsonc
"v2": {
  "rule_sections": {"gp_to_assets": "§6.3", "owner_earnings_range": "§6.6",
                    "moat_direction": "§6.4", "falsification_triggers": "§6.7",
                    "shareholder_return": "§6.10 (v2.0.1 보조)"},
  "gp_to_assets": {"value": 0.6658, "change_pp": -2.45, "peer": {"symbol": "LOW", "gap_pp": -2.42},
                   "supplementary_only": true, "affects_primary_gate": false},
  "owner_earnings_range": {"conservative_lower": {"value": 17946000000},
                            "approximation_upper": {"value": 17925000000},
                            "range_low": 17925000000, "range_high": 17946000000, "width": 21000000,
                            "ordering_inverted": true, "assumption_sensitive": false,
                            "per_share": {"lower": 17.91, "upper": 17.89}},
  "moat_direction": {"direction": "유지~축소", "rule_trace": "...", "signals": [ /* XBRL / MD&A 구분 */ ]},
  "falsification_triggers": [ /* F1·F2·F3 */ ],
  "shareholder_return": {
    "basis": "현금흐름표 기준(Cash basis)",
    "fcf_definition": "FCF = 영업활동현금흐름 − |설비투자 현금지출(CapEx)| …",
    "fiscal_period": "FY2023",
    "period_alignment": {"cash_flow_fiscal_period": "FY2023", "cash_flow_period_start": "2023-01-30",
                         "cash_flow_period_end": "2024-01-28", "observation_label": "B",
                         "observation_instant": "2024-04-30T16:00:00-04:00", "same_period": false, "note": "…"},
    "dividends_paid": {"value": 8383000000.0, "tag": "PaymentsOfDividendsCommonStock"},
    "share_repurchase": {"value": 7951000000.0, "tag": "PaymentsForRepurchaseOfCommonStock"},
    "total_return": {"value": 16334000000.0}, "fcf": {"value": 17946000000.0},
    "ratio": 0.9101749694, "ratio_pct": 91.0175,
    "series": [{"fiscal_period": "FY2021", "ratio_pct": 155.6159}, …],
    "shareholder_yield_on_market_cap": {"value": null, "status": "보류", "reason": "B 시점 주식수 미확정…"},
    "single_year_caution": "단일 회계연도 비율만으로 두 회사의 우열을 단정하지 않는다…",
    "source_tags": {"dividends_paid": ["PaymentsOfDividendsCommonStock", …], "statement": "현금흐름표 …"},
    "supplementary_only": true, "affects_primary_gate": false
  },
  "review": {"status": "확정", "missing_fields": []}
}
```

- **GP/A** = 총이익(GrossProfit 또는 매출−매출원가) ÷ 기말 총자산. **보조**다. 1차 게이트(C1~C3)를
  바꾸지 않고 `decisions.json`에도 들어가지 않는다.
- **Owner Earnings 구간** = [`영업현금 − 총 CapEx`, `영업현금 − D&A`]. 하한은 현행 FCF와 같고 상한은
  유지투자를 D&A로 근사한 값이다. 단일 점추정으로 쓰지 않는다. 두 끝값이 교차하면(CapEx<D&A)
  `ordering_inverted`로 표시한다.
- **해자 방향**은 신호(마진·GP/A·기존점/거래건수·경쟁사 대비)를 모아 확대/유지/축소로 적는다. 53주·사업매각으로
  왜곡된 마진은 신호에서 빼고 `unresolved`에 남긴다.
- **반증 3종**은 `관측됨 / 관측 안 됨 / 판정 보류 / 적용 불가`로 채점하고, 근거가 XBRL인지 MD&A인지 구분한다.
  비어 있으면 `v2_review.status`가 **미확정**이 된다. F1(경쟁사 대비 거래건수)은 두 회사 comparable sales
  정의가 동일하지 않아 **방향 비교만** 허용하고 `판정 보류`로 둔다(`comparison_limit`).
- **주주환원율(현금 기준, v2.0.1)** = (배당 지급액 + 자사주 매입액) ÷ 같은 회계연도 FCF.
  배당·자사주는 10-K 현금흐름표의 현금 유출 태그(`PaymentsOfDividendsCommonStock`,
  `PaymentsForRepurchaseOfCommonStock`)만 쓴다. `basis`에 "현금흐름표 기준(Cash basis)", `fcf_definition`에
  FCF 정의, `period_alignment`에 회계연도와 관측시점(B `2024-04-30`)의 기간 구분, `single_year_caution`에
  단일 연도로 우열 단정 금지 주석을 남긴다. 시가총액 분모 주주환원 수익률은 B 시점 발행주식수가
  확정되기 전이라 `null` + `status: "보류"` + 사유다. **보조**이므로 1차 게이트와 `decisions.json`은 그대로다.

### 7.4 사후 평가 (`out/outcomes.json`)

```jsonc
{
  "schema_version": "outcome-1.0.0",
  "frozen_commit": "5d5897731fad7700965ba9de9417040e0b3f327a",
  "frozen_rule_version": "screen-rules-v1.0.0",
  "records": {
    "HD": {
      "record_type": "outcome", "candidate_label": "B", "candidate_accession": "0000354950-24-000062",
      "frozen_at": "2026-12-15T15:07:18+09:00",
      "follow_up": {"fiscal_period": "FY2024", "accession": "0000354950-25-000085",
                    "accepted_at": "2025-03-20T18:36:42-04:00", "is_53_week": true, "filing_url": "..."},
      "observations": [{"kind": "annual", "metrics": {...}, "screen_status_applying_frozen_rule": "관찰",
                        "hypothesis_result": "supported", "notes": ["..."]}],
      "hypothesis": {"statement": "...", "falsifier": "...", "result": "...", "result_code": "supported"},
      "verdict": {"quant_status_b": "혼재", "quant_status_follow_up": "관찰", "changed": true},
      "limitations": ["분기(10-Q) 자료는 번들에 없어 다음 연차공시로 대체 평가했다", "..."]
    }
  }
}
```

`outcome`은 candidate/screen 판정과 **분리된 레코드**다. `data/outcomes/` 폴더를 지우거나 비워도 A·B 판정과
`decisions.json`은 같다(테스트 ⑥).

---

## 8. 테스트

```bash
PYTHONPATH=src:tests python -m pytest tests -q     # 94 passed
```

| 구분 | 파일 | 건수 | 내용 |
|---|---|---|---|
| **합성 입력** | `tests/test_screen_rules.py` | 11 | ① 미래 공시 무영향 ② 백만 단위 주식수 ③ 설비투자 부호 ④ 중복 공시 멱등 ⑤ 핵심 결측 → 보류 ⑥ outcome 파일 제거 무영향 + 동률·경계·음수 분모·3년 FCF 음수 + 최소 JSON 필드 계약 |
| **실제 공시 대조** | `tests/test_empirical_replay.py` | 8 | A·B에 쓴 accession 고정, FY2022/FY2023 값 고정, LOW 설비투자 태그, 판정 4건, 음의 자기자본 ROIC 보류, 재실행 결정론 |
| **2단계** | `tests/test_stage2_prices_outcomes_cards.py` | 16 | 가격 두 출처 일치/불일치/단일 출처/날짜 불일치/null 사유, FCF 수익률 계산, 사후 평가 분리·가설 판정·53주 표시, 사례 카드 필수 필드·정성 미덮어쓰기·결정론, 실제 번들·가격 파일 고정값(HD $300.54/$334.22, LOW $207.83/$227.99), A·B 지문 불변 |
| **v2 철학 가설 검산** | `tests/test_v2_philosophy.py` | 29 | 뮤즈 검산 6항목(①GP/A 보조 ②Owner Earnings 구간 ③v2 리뷰 결측 검증 ④음수 자본 ROIC 보류 ⑤B 판정 지문 불변 ⑥버핏 책 pending_user_verification) + 두 질문/근거 세 영역 구조 + 결정론 + 실증 GP/A·OE 값 고정 |
| **v2.0.1 보완 패치** | `tests/test_v2_0_1_patch.py` | 30 | comparable sales 정의 차이·F1 판정 보류, `null_fields` 전수 사유(누락/결측/보류), enum 고정·위반 시 생성 중단, `filing_basis` source(공시종류·회계기간·접수번호)·value 단위, 중복 필드 assert 6종, 책 `decision` '미정', 주주환원율 4조건·실증 값(HD 91.0%·LOW 140.4%)·시총 기준 보류·3개년 시계열, `decisions.json` 바이트 동일 |

**실증 교차 대조** (`python -m screen.cli verify`): 판정과 v2 보조 지표에 실제로 쓰인 입력 **139개 전부**가
SEC `companyfacts`(accession 단위)와 정확히 일치, 불일치 0, 미발견 0. v2 태그 중 `GrossProfit` 12건,
`DepreciationDepletionAndAmortization` 4건, `Assets`(instant) 8건, 그리고 v2.0.1 현금 기준 태그
`PaymentsOfDividendsCommonStock`·`PaymentsForRepurchaseOfCommonStock` 각 4건이 포함된다.

---

## 9. 2단계 결과 요약

| 회사 | 시점 | 최신 FY | 영업이익률 | Δ | FCF | 희석주당 FCF | Δ | 3년 FCF | 현금전환 | ROIC | 정량 | 정성(뮤즈) | 종가 | FCF 수익률 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| HD | A | FY2022 | 15.27% | +0.03pp | $11.50B | $11.22 | −2.02 | $41.88B | 90% | N/A | 혼재 | — | $300.54 | 3.73% |
| LOW | A | FY2022 | 10.47% | −2.10pp | $6.76B | $10.71 | −1.10 | $24.28B | 117% | N/A | 관찰 | — | $207.83 | 5.15% |
| HD | B | FY2023 | 14.21% | −1.07pp | $17.95B | $17.91 | +6.69 | $43.45B | 89% | 33.40% | 혼재 | 관찰 | $334.22 | 5.36% |
| LOW | B | FY2023 | 13.38% | +2.91pp | $6.18B | $10.58 | −0.14 | $21.20B | 94% | N/A | 혼재 | 보류 | $227.99 | 4.64% |

- **B 시점 정량 검토 후보 0개.** HD `혼재→혼재`, LOW `관찰→혼재`(둘 다 비후보 유지).
- 정성 보정(뮤즈): HD `관찰`(재고 축소 일회성·기존점 매출 −3.2%), LOW `보류`(총·주당 FCF 감소, 캐나다
  매각·53주 왜곡 보정). **정량 판정은 덮어쓰지 않았다.**
- 가격(막스): HD B 5.36%(자기 3년 평균 +1.29pp, LOW 대비 +0.72pp), LOW B 4.64%(평균 −0.30pp, HD 대비 −0.72pp).
- 사후 평가(FY2024): HD `혼재 → 관찰`(마진·주당 현금 모두 악화, "현금은 일회성" 반론 지지),
  LOW `혼재 → 혼재`(마진 반등 되돌려짐, 주당 현금은 +2.98 개선). **B 판정은 그대로 유지**.
- 결과는 최신 투자 판단이 아니라 **역사적 재현**이다.

---

## 10. 한계·미검증

- **현재 관점의 지식으로 수행한 역사적 재현**이다. 표본 선택·규칙·임계치를 결과를 알고 정했다는 비판에서
  자유롭지 않다. 이 표본으로 초과수익·예측력을 입증하지 않는다.
- **역산 DCF·내재 성장률·민감도·시장 컨센서스 비교는 하지 않았다**(확장 목표, 보류). 가격은 관측일
  종가와 그 시점 FCF의 단순 비율뿐이다.
- **분기(10-Q) 자료는 번들에 없다.** 사후 평가는 후속 4개 분기를 포함하는 다음 연차공시(FY2024 10-K)로
  대체했고, 어느 분기에 뒤집혔는지는 확인하지 않았다.
- **자사주 매입 효과를 FCF/share에서 분해하지 않는다.** LOW의 주당 현금 개선(+$2.98)에는 주식수 감소가
  섞여 있다.
- 53주 회계연도(LOW FY2022 370일, HD FY2024 370일)는 `is_53_week`로 표시만 하고 52주로 환산해 판정하지
  않는다. 사후 평가에는 52주 단순 환산 **근사치**(공시값 아님)를 참고로 남겼다.
- 가격 두 출처 중 **2021-01 두 건은 단일 출처**로 남아 A 시점 3년 평균에서 빠졌다.
- 뮤즈 정성 검토의 "기존점 매출 −3.2%"와 캐나다 매각 영향은 **피클 파이프라인 미검증**이며, 원공시 본문
  (MD&A) 대조가 남은 항목이다.
- EDGAR 장애 시 발행사 IR 대체 경로는 구현했지만 실제로 사용해 보지 않았다.
- 뮤즈 산출물(`research/`, `audit/`)은 아직 이 저장소 원격에 없다(뮤즈는 로컬 ZIP 상태). 통합 시
  `muse/independent-review` 브랜치를 받아 `research/`·`audit/`만 합치면 된다.

---

## 11. 폴더 구조

```
.
├─ src/screen/
│  ├─ config.py        # 표본·시점·태그 대체 목록·공식 버전 동결 (+ 사후 평가 시점)
│  ├─ edgar_source.py  # edgartools로 공시 메타데이터·XBRL·재무제표 추출 → 번들
│  ├─ facts.py         # as_of 필터, 회계연도, 사실 선택(중복·문장 우선순위)
│  ├─ metrics.py       # 4개 지표 + ROIC 계산·증거·결측 사유
│  ├─ rules.py         # 판정 규칙과 A→B 전이
│  ├─ v2_metrics.py    # v2 보조 지표: GP/A·Owner Earnings 구간·현금 기준 주주환원율 (§6.3·§6.6·§6.10)
│  ├─ moat.py          # 해자 방향·반증 3종·v2 리뷰 검증 (§6.4·§6.7)
│  ├─ v2_facts.py      # v2 보조 사실만 원공시 XBRL에서 추가 추출(번들에 덧붙임)
│  ├─ replay.py        # A·B 재생 → JSON·비교표, 가격/정성/사후평가/v2 연결
│  ├─ report.py        # Markdown / HTML
│  ├─ prices.py        # 종가 두 출처 교차 검증 + price_context (막스 관점)
│  ├─ qualitative.py   # 뮤즈 정성 검토(별도 필드, 판정 미개입)
│  ├─ outcome.py       # 사후 평가 레코드(분리)
│  ├─ case_cards.py    # 자비스 팀·민준용 사례 카드 JSON
│  ├─ verify.py        # SEC companyfacts 교차 대조
│  └─ cli.py           # bundle / prices / outcomes / replay / verify
├─ tests/              # 합성 11 + 실증 8 + 2단계 16 = 35
├─ data/bundle/        # hd_low_bundle.json (공시 원자료 + v2 보조 사실, 재배포 가능)
├─ data/v2/            # mda_observations.json (MD&A 대조 기록) · buffett_book_checklist.json
├─ data/prices/        # prices_used.json (인용 종가만) · raw/는 .gitignore
├─ data/outcomes/      # <SYMBOL>.json 사후 평가 레코드
├─ data/raw/           # SEC companyfacts 원본(대조용)
├─ docs/               # philosophy_framework.md (철학→지표 근거·한계) · case_card_schema_v2.0.1.md (카드 스키마·enum·결측 규칙)
└─ out/                # 실행 산출물
```

---

## 12. v2 철학 가설 규칙 — 구현과 검산 매핑

`research/methodology.md` §6(2026-12-15 피클·뮤즈 합의)을 코드로 옮긴 결과와, 뮤즈 검산 6항목이
어디에 반영됐는지의 표다. **v1 1차 게이트 판정과 `out/decisions.json`은 v2 도입 전후로 동일하다.**

| § | 규칙 | 코드 | 산출물 필드 |
|---|---|---|---|
| 6.1 | 지표 위계(1차 게이트 / 보조) | `config.V1_GATE_METRIC_IDS`, `config.V2_METRIC_IDS`, `replay._decision_fingerprint` | `v2_supplementary.affects_primary_gate=false` |
| 6.2 | ROIC 정의 통일(음수 자본은 N/A) | `metrics._roic_record` | `metrics[].roic` (보류 사유) |
| 6.3 | GP/A 보조 지표 | `v2_metrics.gp_to_assets_records`, `v2_facts` | `v2.gp_to_assets`, `metrics[].gp_to_assets` |
| 6.4 | 해자 방향 라벨 | `moat.moat_direction` | `v2.moat_direction` |
| 6.6 | Owner Earnings 민감도 구간 | `v2_metrics.owner_earnings_record` | `v2.owner_earnings_range` |
| 6.7 | 반증 기준 3종 | `moat.falsification_triggers`, `moat.validate_v2_review` | `v2.falsification_triggers`, `v2.review` |
| 6.9 | CapEx 태그 규칙 | `config.CONCEPTS["capex"]` | `metrics[].limitations` |
| 6.11 | 장기 포트폴리오 관점(가격=범위) | `case_cards._price_question` | `two_questions.q2_price.margin_of_safety` |
| 6.12 | 버핏 책 대조 | `data/v2/buffett_book_checklist.json`, `case_cards._book_checklist` | `buffett_book_checklist` |
| 6.10 (v2.0.1) | 현금 기준 배당·자사주 주주환원율 | `v2_metrics.shareholder_return_record`, `config.SHAREHOLDER_RETURN_*` | `v2.shareholder_return`, `v2_supplementary.shareholder_return` |
| #70 | comparable sales 정의 차이(방향 비교만·F1 판정 보류) | `data/v2/mda_observations.json`, `moat._comparison_limit` | `v2.comparable_sales_definition`, `falsification_triggers[F1].comparison_limit` |

### 뮤즈 검산 6항목 → 코드 / 테스트

| # | 검산 기준 | 코드 | 테스트 |
|---|---|---|---|
| ① | GP/A는 보조 지표로만 들어가고 1차 게이트 판정을 바꾸지 않음 | `v2_metrics.gp_to_assets_records`(supplementary 플래그), `replay._decision_fingerprint`(V1 목록 필터) | `test_v2_philosophy.py::test_01a~01f` |
| ② | Owner Earnings가 [총 CapEx 하한, D&A 상한] 구간으로 표시되고 단일값처럼 쓰이지 않음 | `v2_metrics.owner_earnings_record` | `test_02a~02e` |
| ③ | 해자 방향·반증 3종이 비면 v2 리뷰 판정이 확정되지 않음 | `moat.validate_v2_review` | `test_03a~03f` |
| ④ | 음수 자본 기업의 ROIC가 N/A(보류) | `metrics._roic_record`(음수 자기자본 분기) | `test_04a~04b`, `test_empirical_replay.py::test_roic_is_held_for_negative_equity_company` |
| ⑤ | 기존 B 판정(`decisions.json`)이 소급 변경되지 않음 | `replay._decision_fingerprint` | `test_05a~05b`, `test_stage2_...::test_real_ab_verdict_is_identical_with_and_without_stage2_layers` |
| ⑥ | §6.12 버핏 책 검증은 `pending_user_verification`(직접 확인 예정) | `data/v2/buffett_book_checklist.json`, `case_cards._book_checklist` | `test_06a~06c` |

### v2 보조 사실 추출 (인터넷 1회)

```bash
export EDGAR_IDENTITY="<이름> <이메일>"
python -m screen.cli v2-facts      # 6건 공시에서 GrossProfit·CostOfRevenue·Assets·D&A만 추가 추출
python -m screen.cli v2-facts --logicals dividends_paid,share_repurchase   # v2.0.1 현금흐름표 태그 추가 추출
```

- `--logicals`는 캐시에 이미 있는 사실을 지우지 않고 지정한 logical의 태그만 덧붙인다
  (`v2_supplement.additions`에 언제 무엇을 추가했는지 남는다).

- 기존 번들 태그·값은 건드리지 않고 **추가만** 한다(그래서 v1 판정과 `decisions.json`이 그대로다).
- 추출 결과는 `data/bundle/raw_filings/<accession>.v2.json`에 캐시되므로, 그 뒤 재생은 번들만으로 된다.
- 한계: FY2021 총자산은 원공시 재무상태표가 2개년만 제시해 **N/A(보류)**로 남는다. GP/A 시계열은
  FY2022~FY2023 두 해만 값이 있다.

---

# v3 실시간 버핏 스크리너 (다년 시계열 엔진 + FastAPI)

브랜치 `v3-realtime-engine`. v2가 `HD`·`LOW` 두 회사의 공시를 사람이 검토하는 재생(replay) 도구였다면,
v3는 **미국 상장사 아무 티커나 받아 SEC 10-K/10-Q 다년 시계열을 계산하고, HTTP로 결과를 돌려주는 서버**다.
뮤즈 서버/화면이 호출하는 계약은 **[docs/api_v3_contract.md](docs/api_v3_contract.md)** 에 고정되어 있다.

## 실행

```bash
pip install -r requirements.txt          # fastapi·uvicorn·httpx 추가됨
export PYTHONPATH=src
export EDGAR_IDENTITY="<이름> <실제 이메일>"   # SEC 정책: 요청자 식별용 (없으면 저장소 기본값)

# ① API 서버 (+ 통합 웹 UI: http://127.0.0.1:8000/ ) — 기본은 이 기기에서만
uvicorn api_v3.app:app --host 127.0.0.1 --port 8000     # 외부 노출은 --host 0.0.0.0 을 명시
#    또는 환경변수 기본값·디렉터리 준비까지:  bash scripts/start_server.sh   (PORT=8766 으로 포트 변경)
#    Journal 저장까지 쓰려면:  SCREENER_WRITE_TOKEN=<토큰> bash scripts/start_server.sh
#    또는 컨테이너:  docker build -t investment-screen:v3.3.1 . && docker run -p 127.0.0.1:8000:8000 investment-screen:v3.3.1
# ② 유니버스 배치 스캔 (캐시 생성 + CLI 표 + JSON) — 배포 파일은 50종목 전수로 남긴다
python scripts/run_batch_screen.py --limit 50 --out out/v3_screen.json
# ③ 테스트
python -m pytest tests -q
```

| 엔드포인트 | 내용 |
|---|---|
| `GET /` | **실시간 웹 대시보드(단일 파일 UI)** — 3탭(스크리닝·분석·Journal/워치), 실제 `/api/*` 만 호출 |
| `GET /api` | 서비스 정보(버전·엔드포인트 목록·적용된 CORS 범위) |
| `GET /api/health` | 서버 상태, 유니버스 50종목 프리셋, 마지막 배치 스캔 시각, 캐시·Journal 통계 |
| `GET /api/analyze/{ticker}?refresh=&as_of=` | 임의 티커 실시간 분석 (TTL 6시간 캐시). `as_of=YYYY-MM-DD` 면 그 시점 공시·종가로 재현 |
| `GET /api/screen?limit=20&sort=score&refresh=` | 프리셋 스캔 → Top N (`score`·`safety_margin`·`roic`·`ticker` 등 정렬) |
| `GET /api/universe` | 프리셋 티커 목록 |
| `POST /api/journal` | 판정 스냅샷·3대 가설·자동 반증 조건 고정 저장 |
| `GET /api/journal` | 저장 목록 + 현재 분석 대조(`drift_check`: `intact`/`warning`/`disproved`) |
| `GET /api/journal/{entry_id}` | 항목 하나 + 대조 결과 |
| `GET /api/sources/{ticker}?as_of=&refresh=` | **SEC 공시 원문(10-K/10-Q) 발췌 인용** — 웹 요약 아님 (§16) |
| `GET /api/watch/check?tickers=&price_threshold=&force_drift=` | **조건 발화 워치** — 새 공시·가격 변동·판정 악화가 잡힌 종목만 `REANALYZE` (§17) |

### v3.1.0 추가 (evidence · Journal · as_of)

| 기능 | 내용 | 계약 |
|---|---|---|
| `evidence` | 핵심 지표 9개에 `tag`·`period`·`filed`·`formula`·`raw_inputs`·`verification_status`(`verified`/`mismatch`/`NOT_EVALUABLE`) + 내부 검산(OCF−CapEx, 매출총이익≤매출, TTM 구성합, 부채구성합) | §13 |
| `Journal` | `POST /api/journal` 로 판정 시점 스냅샷·반증 조건 10종을 `data/v3/journal.json` 에 고정, `GET /api/journal` 이 최신 분석과 대조해 `drift_check` 반환 | §14 |
| `as_of` | `filed <= as_of` 인 공시만 + 그날 종가·금리로 재현(미래 공시 누수 차단). 정정공시는 범위 안 최신 `filed` 우선 | §15 |

```bash
# 실동작 검증(실제 데이터): HD·LOW as_of 재현 + Journal 저장/조회 → out/v3_1_*.json
python scripts/run_v3_1_smoke.py
```

### v3.2.0 추가 (`Source` 원문 보존 · 조건 발화 워치)

| 기능 | 내용 | 계약 |
|---|---|---|
| `Source` 원문 인용 | SEC `submissions` API + **공시 원문 HTML**(10-K/10-Q)에서 핵심 섹션(`Item 7` MD&A · `Item 1A` 위험요인 · `Item 2` 10-Q MD&A · `Item 8`/`Item 1` 재무제표 · 재무 주석)을 잘라 **verbatim 발췌(300~600자)** 로 남긴다. 각 인용에 `accession`·`form`·`filing_date`·`report_date`·`section`·`excerpt`·`char_offset`·`sec_url`·`status`(`verified`/`NOT_EVALUABLE`) | §16 |
| `sources_summary` | `/api/analyze` 응답에 최신 10-K/10-Q 접수번호·SEC URL·인용 건수·`sources_endpoint` (원문 HTML 은 분석 요청에서 받지 않는다) | §16-5 |
| 조건 발화 워치 | Journal 저장 종목(또는 요청 티커)에서 `NEW_FILING`·`PRICE_MOVE`(기본 ±5%)·`DRIFT_STATUS_CHANGE` 만 확인해 재분석 필요 종목만 모은다 | §17 |

```bash
# 실동작 검증(실제 SEC 원문 + 시세): 원문 발췌 2종목 · 분석 sources_summary · 워치 3종 → out/v3_2_*.json
python scripts/run_v3_2_smoke.py

# 워치만 (스케줄러용: 종료 코드 0=발화 있음, 3=없음, 2=오류)
python scripts/check_watch_triggers.py --json out/v3_2_watch.json
```

**2026-12-15 실측**: `HD`·`LOW` 각 10-K/10-Q 원문에서 6건씩 **전부 `verified`**
(예: HD 10-K `Item 7` MD&A — accession `0001628280-26-019436`, 349자, `char_offset` 183075,
`text[183075:183424] == excerpt` 검사 통과). Journal 의 `as_of=2024-04-30` HD 항목을 기준선으로 한 워치는
`NEW_FILING`(10-Q `0001628280-26-075287`, `2026-11-20` 접수)과 `DRIFT_STATUS_CHANGE`(`disproved`)가 발화해
`recommended_action = "REANALYZE"`, 가격은 `334.22 → 339.63`(+1.62%)으로 ±5% 미만이었다.

### v3.3.0 추가 (배포 패키징 · CORS 환경변수 · 통합 웹 UI)

| 기능 | 내용 | 문서 |
|---|---|---|
| 통합 웹 UI `GET /` | `src/api_v3/static/index.html` **단일 파일** 대시보드. ① 실시간 스크리닝(50종목 `PASS`/`WATCH`/`FAIL` 필터) ② 종목 분석(3대 가설·점수 breakdown·evidence 9배지·DCF·SEC 원문 인용·Journal 저장) ③ Journal(drift 배지)·조건 발화 워치. 외부 CDN·빌드 없음, 모든 값은 `/api/*` 실응답 | [docs/deploy_v3.md](docs/deploy_v3.md) §5 |
| CORS 환경변수 | `SCREENER_CORS_ORIGINS`(쉼표 구분) — v3.3.1 에서 기본값이 **로컬 개발 주소**로 바뀌었다(외부 origin 은 명시 지정). `allow_credentials=False` 고정, 메서드 `GET`·`POST`·`OPTIONS` | §4 |
| 배포 파일 | `Dockerfile`(python:3.12-slim, 비루트, `/api/health` 헬스체크)·`.dockerignore`·`scripts/start_server.sh` | §2 |
| 환경변수 명세 | `EDGAR_IDENTITY`(선택·권장) · `SCREENER_JOURNAL_PATH`(선택) · `SCREENER_CACHE_DIR`(선택) · `SCREENER_CORS_ORIGINS`(선택) · `PORT`(선택) — 각각의 기본값과 **미설정 시 동작** | §3 |
| `GET /api` | v3.2 까지 `GET /` 가 주던 서비스 정보 JSON 을 이 경로로 옮겼다(버전·엔드포인트·적용된 CORS 범위) | §5 |

### v3.3.1 추가 (공개 배포 전 보안 보강 — 뮤즈 #163·#164)

| # | 보강 | 기본 동작 |
|---|---|---|
| 1 | 로컬 바인딩 | `HOST` 기본값 **`127.0.0.1`**(이 기기에서만). 외부 노출은 `HOST=0.0.0.0` 을 명시할 때만, 기동 로그·`/api/health` 에 경고 |
| 2 | CORS 기본값 | `*` → **로컬 개발 주소**(`http://127.0.0.1:<PORT>`, `http://localhost:<PORT>`). 외부 origin 은 `SCREENER_CORS_ORIGINS` 로 명시, `*` 는 직접 적을 때만 |
| 3 | 쓰기 API 인증 | `POST /api/journal` 이 `SCREENER_WRITE_TOKEN` 필요. 미설정이면 **읽기 전용**(`403 WRITE_READ_ONLY`), 헤더 없음·불일치 `401 WRITE_AUTH_REQUIRED`, `Authorization: Bearer <토큰>`/`X-Screener-Write-Token` 일치 때만 `201` |
| 4 | `EDGAR_IDENTITY` 상태 | 미설정·예시값이면 기동 로그 경고 + `GET /api/health` 의 `security.edgar_identity.status`(`default`/`dummy`)·`security.warnings` 표기 |
| 5 | Journal 오류 UI | `GET /` 에서 저장 실패(401/403/500/400)를 원인별 문구로 표시하고, 선택 쓰기 토큰 입력란(`Authorization: Bearer`)을 제공 — 토큰은 브라우저 저장소에 남기지 않는다 |

계산·판정·기존 응답 필드는 그대로다(`formula_version` `v3-math-1.1.0`, `rule_version` `v3-rules-1.0.0`). 상세·실측: [docs/deploy_v3.md](docs/deploy_v3.md) §4-3·§8-2, 계약: [docs/api_v3_contract.md](docs/api_v3_contract.md) §0-5.

```bash
# 쓰기 토큰 만들기 → 서버 기동
python -c "import secrets; print(secrets.token_urlsafe(32))"   # 16자 이상 난수 권장
SCREENER_WRITE_TOKEN="<토큰>" bash scripts/start_server.sh        # 127.0.0.1:8000, 읽기가 기본

# 실동작 검증 ①-2: 보안 전용 (읽기 전용 403 · 토큰 401/201 · 로컬 CORS · health security)
bash scripts/run_v3_3_1_sec_check.sh        # → out/v3_3_1_sec_check.json
```

**2026-12-16 실측**: 기본 바인딩 `127.0.0.1` · 무인증 `POST /api/journal` **403 `WRITE_READ_ONLY`** ·
토큰 서버에서 헤더 없음/오타 **401 `WRITE_AUTH_REQUIRED`**, `Authorization: Bearer` **201**(`jrn_...HD`,
`WATCH`, 반증 조건 10건, `drift_check: intact`) · 기본 CORS 로컬 origin 프리플라이트 200, 외부 origin 400
· `GET /` 200 HTML(66,607 bytes) · `GET /api/health` 200(`schema_version: 3.3.1`, `security.warnings` 2건).
기존 API 회귀: `GET /api/screen?limit=50` 50종목·실패 0(**PASS 3 / WATCH 28 / FAIL 19**), `/api/analyze/HD`
WATCH·evidence 9/9 `verified`·DCF `ok`, `/api/sources/HD` 6건 전부 `verified`, Journal 저장 2건·`intact 2`,
`/api/watch/check` 2종목/발화 0 — `out/v3_3_1_live_check.json`·`out/v3_3_1_sec_check.json`.
`pytest` **254건 전부 통과**(기존 237 + 보안 17). **검증하지 못한 것**: Docker 이미지 빌드·실제 브라우저
클릭은 이 환경에 docker/Chromium 이 없어 `N/A`.

### v3.3.2 추가 (결함 2건 수정 · 수치별 `source_lineage`)

| # | 변경 | 내용 |
|---|---|---|
| 1 | ROIC 표준편차 페널티 | `ROIC_STDEV_PENALTY_PP` 를 소수 단위 `0.08` 로 통일(0.04→2.5점, 0.08→5점, 0.16→5점 상한) |
| 2 | 커버리지 하한(잠정 0.60) | `moat.coverage < MIN_MOAT_COVERAGE`(잠정값, 확정 기준 아님)이면 점수는 그대로 두고 `verdict.label` 을 WATCH 이하로 제한(PASS 차단) + `LOW_COVERAGE`. `thresholds.coverage`·`thresholds.min_coverage` 노출 |
| 3 | `accn` 누락 수정 | `edgar.latest_instant_series` 정상·`unavailable` 반환과 shares 반환에 `accn` 추가 |
| 4 | `source_lineage` | `moat.components.*`·`gate.checks[]`·`valuation.source_lineage`·`evidence.metrics.*`·최상위 `source_lineage` 에 연도별 `tag·accn·form·filed·period_end` 배열 |
| 5 | 화면 | `GET /` UI 가 각 수치 아래에 출처를 표시(`null`→`N/A`, 수익 보장 표현 없음) |

`formula_version` `v3-math-1.2.0`, `rule_version` `v3-rules-1.0.1`, `data_version` `v3-data-1.4.0`, `schema_version` `3.3.2`.
상세: [docs/api_v3_contract.md](docs/api_v3_contract.md) §0-6·§13-3.

### v3.3.3 추가 (P0 2건 — 시총·PASS 입력 검증 · `verified` vs `value_present` 분리)

셋톡 #194 뮤즈 P0 지시 반영분. `main` 병합·서버 배포는 보류 상태다.

| # | 변경 | 내용 |
|---|---|---|
| 1 | 주식수 age 검사 | `MAX_SHARES_AGE_DAYS = 540`(잠정값, `config.py` 분리 노출). 주식수 기준일(`end`)이 가격 기준일보다 540일 초과 오래되면 그 주식수로 시총을 계산하지 않고 시총·안전마진 `null`(N/A). `edgar.evaluate_shares_age`·`cover_shares_outstanding`·`latest_reported_shares`·`data._market_cap_choice` 경로에 적용 |
| 2 | 다중 클래스 환산 불가 | 집계 희석주식수 없이 표지 주식수만 쓸 때, 같은 기준일 값이 클래스별로 갈리거나 클래스·차원 표시가 있으면 합계를 추정하지 않고 시총 `null` (`multi_class_unresolved`) |
| 3 | PASS 차단 사유 코드 | 시총·안전마진 N/A 종목은 `verdict.label` 을 WATCH 상한으로 제한하고 `MARKET_CAP_NA`(+ 오래된 주식수면 `STALE_SHARES`) 부여. `valuation.market_cap_status`·`market_cap_reason`·`market_cap_reason_detail` 노출 |
| 4 | `verified` 배지 분리 | `evidence.metrics.*.verification_status` 를 `verified` / `value_present` / `mismatch` / `NOT_EVALUABLE` 4단계로 분리. `verified` 는 `checks` 에 실제 통과(`pass`) 검사가 1개 이상 있을 때만(체크 없음·전부 `skipped` → `value_present`). API `evidence.summary.value_present`·`verification_status_enum` 및 UI 배지 문구·색 구분 |
| 5 | 핵심 입력 결측 PASS 보류 | `config.CORE_INPUT_FIELDS`(roic·gpa·opm·roe·owner_earnings·fcf_conversion, `CORE_INPUT_LABELS` 동반) 중 최근 창에서 값이 없는 필드가 있으면 WATCH 상한 + `MISSING_CORE_INPUT` + `verdict.missing_core_inputs`·`verdict.core_inputs`(충족률) 노출. 결측을 0·평균으로 메우지 않음 |

`formula_version` `v3-math-1.3.0`, `rule_version` `v3-rules-1.0.2`, `data_version` `v3-data-1.4.0`, `schema_version` `3.3.3`.
상세: [docs/api_v3_contract.md](docs/api_v3_contract.md) §0-7.

**2026-12-16 실측(피클 실행)**: `pytest` **277 passed**(기존 266 + `tests/test_v3_3_3_p0.py` 11),
`run_v3_3_live_check.sh` 성공(PASS 1 / WATCH 27 / FAIL 22, 실패 0), `run_v3_3_ui_render_check.js` ok(수익 보장 문구 0건).
50종목 전후 diff(`d45b280`→`36119f9`): 라벨 변동 V·INTU(PASS→WATCH), 시총·안전마진 변동 V·HSY —
[audit/v3_3_3_p0_diff.md](audit/v3_3_3_p0_diff.md).

```bash
# 실동작 검증 ①: HTTP — 기본/목록 CORS 두 서버를 띄워 GET / · CORS · 전 엔드포인트 · 오류 envelope
bash scripts/run_v3_3_live_check.sh          # → out/v3_3_live_check.json, out/v3_3_*.json

# 실동작 검증 ②: UI 렌더 로직 — index.html 스크립트를 실제 응답 JSON 으로 실행(DOM 스텁)
node scripts/run_v3_3_ui_render_check.js     # → out/v3_3_ui_render_check.json
```

**2026-12-15 실측**: `GET /` → `200 text/html`(62,831 bytes, 배너·3탭·5 endpoint 문자열 확인),
`OPTIONS` 프리플라이트 `200` + `allow-origin: *`(목록 지정 시 해당 origin 만, 목록 밖은 헤더 없음/프리플라이트 400),
`/api/screen?limit=50` → 50종목 스캔·실패 0(PASS 3 / WATCH 28 / FAIL 19),
`/api/analyze/HD` → WATCH·총점 64.08·evidence 9/9 `verified`·DCF `ok`,
`/api/sources/HD` → 인용 6건 전부 `verified`(offset 검산 6/6),
`POST/GET /api/journal`(임시 경로) → 201·`count: 2`·`intact 2`,
`/api/watch/check` → 2종목 확인·발화 0.
pytest **237건 전부 통과**(기존 220 + v3.3 17건).
**검증하지 못한 것**: 이 환경에 Chromium·docker 가 없어 실제 브라우저 클릭·스크린샷과 이미지 빌드는 `N/A`(docs/deploy_v3.md §8).

## 구성

| 파일 | 역할 |
|---|---|
| `src/screener_v3/config.py` | 동결된 규칙·임계치·가중치·DCF 가정, 유니버스 프리셋, 사유 코드 Enum |
| `src/screener_v3/edgar.py` | SEC companyfacts 조회(초당 8요청 스로틀·캐시), 태그 선택, 연차 시계열·TTM 추출 |
| `src/screener_v3/market.py` | Yahoo 시세·주식분할, `^TNX` + 미 재무부 CSV 교차 확인 10년물 금리 |
| `src/screener_v3/data.py` | 재무+시세 결합, 분할 보정, 주식수 단위 정규화, 시총 기준 |
| `src/screener_v3/math_engine.py` | 하드 필터 · 해자 점수 · DCF 안전마진 · 종합 판정 (순수 함수) |
| `src/screener_v3/service.py` | analyze/screen/health/journal + 404·422·502 에러 규격 |
| `src/screener_v3/journal.py` | 투자 Journal — 판정 스냅샷·반증 조건 고정 저장, `drift_check` 자동 대조 |
| `src/screener_v3/sources.py` | SEC 공시 원문 인용 — submissions 목록·원문 HTML 정제·섹션 탐색·verbatim 발췌·캐시 |
| `src/screener_v3/watch.py` | 조건 발화 워치 — `NEW_FILING`·`PRICE_MOVE`·`DRIFT_STATUS_CHANGE` 경량 판정 |
| `src/api_v3/app.py` | FastAPI 앱 (CORS 환경변수, 오류 envelope, Journal·sources·watch 엔드포인트, `GET /` 대시보드) |
| `src/api_v3/static/index.html` | v3.3 통합 웹 UI — 단일 파일, 실제 `/api/*` 만 호출 |
| `Dockerfile` · `.dockerignore` | v3.3 배포 이미지(python:3.12-slim, 비루트, 헬스체크) |
| `scripts/start_server.sh` | 환경변수 기본값·캐시/Journal 디렉터리 준비 후 기동 |
| `scripts/run_v3_3_live_check.sh` | v3.3 HTTP 실호출 검증(2개 서버: 기본/목록 CORS) — v3.3.1 기본값으로 갱신 |
| `scripts/run_v3_3_1_sec_check.sh` | v3.3.1 보안 검증(읽기 전용 403 · 토큰 401/201 · 로컬 CORS · health security) |
| `scripts/run_v3_3_ui_render_check.js` | v3.3 UI 렌더 검증(실제 응답 JSON + DOM 스텁) |
| `scripts/run_batch_screen.py` | 배치 스캔 CLI |
| `scripts/run_v3_1_smoke.py` | v3.1 실동작 검증 (as_of 재현 → Journal 저장 → 목록/대조) |
| `scripts/run_v3_2_smoke.py` | v3.2 실동작 검증 (원문 발췌 → sources_summary → 워치 3종 → CLI) |
| `scripts/check_watch_triggers.py` | 워치 CLI (종료 코드 0 발화 / 3 없음 / 2 오류) |

## 데이터 원칙

* 재무: SEC EDGAR XBRL `companyfacts`(무료). 요청마다 `User-Agent`(연락처)와 **초당 8요청 이하** 스로틀.
* 시세: Yahoo Finance 공개 chart v8. 10년물: `^TNX` 와 미 재무부 일별 CSV를 **교차 확인**(5bp 넘게 벌어지면 `cross_check.agrees=false`).
* **가짜 값 금지**: 조회 실패는 `null`, 상태는 `api_status`/`status` enum. 숫자 자리에 `"N/A"` 문자열을 쓰지 않는다.
* 공시 원문: SEC `submissions` API + Archives 원문 HTML(무료 공개). 인용은 원문에서 그대로 잘라낸 부분 문자열만 쓰고, 못 얻으면 `excerpt=null`·`status="NOT_EVALUABLE"`(요약·추정 금지). 캐시 `data/v3/cache/sources/` 는 재배포하지 않는다.
* XBRL 품질 보정은 숨기지 않는다 — 태그 교체(`tag_usage`), 주식분할(`shares_diagnostics`, 제출일 기준 보정), 백만 주 단위 보고(`unit_scale_applied`).

## v3 규칙 요약

| 단계 | 내용 |
|---|---|
| 하드 필터 | 다년 적자 비율 > 0.20 · 장기부채(최신 10-Q 잔액)/3년 평균 순이익 > 5 · 희석주식수 CAGR > +0.02 · 자기자본(최신 10-Q 잔액) < 0 → **FAIL** |
| 해자 점수(0~100) | ROIC 25 · ROE 15 · 마진 15 · GP/A 10 · Owner Earnings 15 · 주주환원 10 · 재무건전성 10 (결측 항목은 분모에서 제외) |
| 안전마진 | Owner Earnings 수익률−10년물 스프레드, EV/EBIT, 보수적 2단계 DCF(10년 성장 + 영구성장 2.5%, 할인율 = 무위험 + ERP 4.5%, 하한 8%) |
| 종합 | `total_score = 질 0.70 + 밸류에이션 0.30`, PASS ≥ 75 & 안전마진 ≥ 20% |

**기준일 구분 (v3-math-1.1.0)**: 손익·현금흐름·ROIC·ROE 같은 다년 비율은 **최근 회계연도 말(10-K)** 시계열로 일관되게 계산하고, 한 시점의 잔액을 쓰는 판정(자기자본 음수, 부채상환연수, 재무건전성 부채·현금, EV)은 **최신 분기(10-Q) 잔액**으로 계산한다. 두 기준일은 응답의 `meta.as_of`(손익) / `meta.balance_sheet_as_of`(잔액) 로 구분되고, 종목별 잔액 상세는 `financials.latest_bs` 에 있다. 최신 기준일보다 400일 넘게 오래된 잔액 항목은 부채·현금에 섞지 않고 N/A 로 남긴다.

**표현 규칙(뮤즈 #114)**: DCF 내재가치·안전마진은 백테스트 전 **미검증 가설**이고, 스크리닝 결과는 추천 후보가 아니라 **가설 통과 목록**이다. `/api/screen` 의 `disclaimer` 에 같은 문장이 들어 있다.

## 실제 실행 결과 (2026-12-15)

50종목 프리셋 스캔: **50/50 성공, 실패 0**. 결과는 `out/v3_screen_20261215.json`,
개별 분석은 `out/v3_analyze_{AAPL,MSFT,COST,HD,LOW}.json`.

| 순위 | 티커 | 판정 | 총점 | 안전마진 | ROIC 평균 | OE 수익률 |
|---|---|---|---|---|---|---|
| 1 | ADBE | PASS | 97.63 | 65.4% | 32.9% | 12.83% |
| 2 | V | PASS | 92.44 | 55.1% | 33.6% | 10.96% |
| 3 | INTU | PASS | 92.26 | 63.7% | 56.9% | 12.23% |
| 4 | NVDA | WATCH | 75.11 | 10.4% | 46.1% | 4.95% |
| … | | | | | | |
| 8 | LOW | FAIL | 69.92 | 3.6% | 31.1% | 6.34% |
| 14 | AAPL | WATCH | 66.44 | −74.8% | 56.1% | 2.78% |

분포는 **PASS 3 · WATCH 28 · FAIL 19** 이고, 파일에는 50종목 전수(`rows`)가 들어 있다.
`LOW`는 최신 10-Q 자기자본 −$6,408M 과 장기부채 $37,928M(3년 평균 순이익의 5배 초과)으로 하드 필터 탈락하고, 영업이익은 `OperatingIncomeLoss` 기준 TTM $10,386M 로 계산된다. `VZ`는 장기부채/이익 10배로 탈락한다(자사주매입·레버리지 구조는 `reason_codes` 참조).

## 한계

* 금융업(은행·보험)은 매출총이익 태그가 없고 예금성 부채가 장기부채로 잡혀 v3 규칙이 불리하게 작동한다(프리셋 `AXP`가 사례).
* DCF 가정(ERP·영구성장·haircut)은 고정값이며 백테스트 전 미검증 가설이다.
* 시세는 실시간 호가가 아니다(장 마감 후 마지막 체결, `is_delayed` 표시).
* 장기부채 XBRL 태그가 최근 공시에 없는 기업(`ORCL`·`DE`·`GIS` 등)은 부채가 `null` 이라 `EV/EBIT` 가 N/A 이고 부채 관련 항목이 분모에서 빠진다(부채 0 으로 보지 않는다).
* 프리셋 50종목은 미국 대형 우량주 수동 선정이며, 유니버스 확장은 `config.UNIVERSE_PRESET` 수정으로 가능하다(요청 수는 SEC 8rps 안에서).
