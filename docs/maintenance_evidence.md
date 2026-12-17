# 유지투자 근거 파일 (1986 Owner Earnings 입력)

## 왜 필요한가

1986년 서한의 Owner Earnings(OE)는 다음과 같다.

> OE = (a) 보고이익 + (b) 감가상각·상각 등 비현금비용 − (c) **경쟁 위치와 판매량을 유지하는 데 필요한**
> 평균 연간 설비투자 − (c) 유지에 필요한 추가 운전자본

(a)·(b)는 XBRL 태그(`NetIncomeLoss`, `DepreciationDepletionAndAmortization` 등)로 확인된다.
문제는 (c)다. **XBRL 표준 태그에 '유지(maintenance)'와 '성장(growth)'을 구분한 설비투자 개념이 없다.**
그래서 `OCF − CapEx`(A)·`OCF − D&A`(B)를 OE로 쓰면 1986 OE가 아니다(순서가 뒤집힐 수도 있다).

엔진은 두 경로로만 (c)를 채운다.

1. **Company Facts custom 개념**: 개념 이름이 `config.MAINTENANCE_CONCEPT_PATTERNS`(예:
   `MaintenanceCapitalExpenditures`)와 맞고 해당 회계연도 말과 기간이 맞는 사실.
2. **이 근거 파일**: 10-K MD&A·주석·PP&E 변동표에서 '유지'와 '성장'을 구분해 **사람이 읽어 확인한 값**.

둘 다 없으면 그 해 OE는 **`N/A`**다. `0`이나 추정치로 채우지 않고, PASS를 보류(`HOLD`, 근거 부족)한다.
발굴 후보 자체는 유지한다.

## 파일 위치·형식

기본 경로는 `data/v3/maintenance_evidence.json`, 환경변수 `SCREENER_MAINTENANCE_EVIDENCE` 로 바꿀 수 있다.
파일이 없으면 "근거 없음"으로 처리한다(오류 아님).

```json
{
  "HD": [
    {
      "period_end": "2026-02-01",
      "maintenance_capex": {
        "value": 1200000000,
        "source": "10-K FY2025 MD&A, 'capital expenditures required to maintain existing stores' p.42",
        "form": "10-K",
        "accn": "0000354950-26-000012",
        "filed": "2026-03-12",
        "unit": "USD"
      },
      "maintenance_working_capital": {
        "value": 0,
        "source": "10-K 주석 12 (재고·매출채권 증가는 매장 수 증가분에 한정된다고 서술)",
        "form": "10-K",
        "accn": "0000354950-26-000012",
        "filed": "2026-03-12",
        "unit": "USD"
      }
    }
  ]
}
```

- 최상위 키는 **티커(대문자)** 또는 **CIK**(`354950`, `0000354950`, `CIK0000354950`) 이다.
  회사 키 없이 모든 종목에 일괄 적용되는 형태(최상위 `list`, `records` 목록 단독 등)는 **전면 거부**한다
  (`company_key_missing`). 다른 종목의 근거가 이 종목의 OE 에 들어가지 않게 하기 위해서다.
- 레코드에 `cik`·`ticker` 를 적었다면(권장) 분석 회사의 값과 **모두** 일치해야 한다.
  CIK 는 10자리 0패딩 정규화 비교(`354950` == `0000354950`)하고, 다르면 `cik_mismatch`·`ticker_mismatch` 로
  그 레코드를 거부한다. 분석 회사 식별자가 없어 대조할 수 없으면 `company_unverified` 다.
- 최상위 `cik`/`ticker` 식별 블록 + `records` 형태도 받는다. 단 식별이 분석 회사와 어긋나면 파일 전체를 읽지 않는다.
- `maintenance_capex`·`maintenance_working_capital` **둘 다** 검증을 통과해야 그 해 OE를 계산한다.
- 각 구성요소는 아래를 모두 갖춰야 한다(하나라도 없거나 어긋나면 그 값은 계산에서 빠진다).

| 항목 | 규칙 |
|---|---|
| `value` | 금액(USD 원값). 없으면 `value_missing` |
| `source` | 원문 위치·문구. 숫자만 적은 레코드(`"maintenance_capex": 1200000000`)는 근거가 아니다(`source_missing`) |
| `accn` | 원공시 접수번호. 구성요소에 없으면 같은 레코드(같은 공시)의 `accn` 을 상속한다. 없으면 `accn_missing` |
| `form` | 공시서식(10-K 등). 없으면 `form_missing`(레코드 값 상속 가능) |
| `filed` | 제출일 `YYYY-MM-DD`. 누락 `filed_missing`, 형식 오류 `filed_invalid`, 판정 기준일 이후 `filed_after_as_of` |
| `unit` | **`"USD"` 필수**(상속 없음). `EUR`·`KRW`·`shares`·`USD/shares` 는 `unit_not_usd`, 없으면 `unit_missing` |
| `period_end` | 그 해 회계연도 말과 같아야 한다(`period_mismatch`). 생략하면 레코드의 `period_end` |
| `cik`/`ticker` | (선택·권장) 이 레코드가 어느 회사 공시인지. 분석 회사와 다르면 `cik_mismatch`/`ticker_mismatch`, 대조 불가면 `company_unverified` |
| `fiscal_year`/`fy` | (선택) 그 기간의 회계연도. 12월 결산은 `period_end` 연도와 같아야 하고, 1~6월 결산(소매 52/53주)은 전년도 라벨(FY2024 = 2025-02-02 종료)도 허용한다. 어긋나면 `fiscal_year_mismatch` |

- 레코드 수준 `form`·`filed`·`accn` 은 같은 공시라는 전제로 구성요소에 상속된다. 다만 레코드의 `filed` 가
  `as_of` 이후면 그 레코드는 통째로 쓰지 않는다(`records_rejected`).
- 거부 사유는 `financials.years[].maintenance_evidence.rejected[]`(또는 custom 개념이면
  `candidate_rejections[]`)에 `reason`·`reasons`·`labels` 로 남고, 회사 요약
  `financials.oe_evidence.rejection_counts` 에 코드별 건수가 집계된다(근거 자체가 없는 `not_reported` 는 제외).
- 한 해라도 근거가 비면 5년 평균 OE가 `N/A`가 되어 PASS는 보류된다(3년 비교값은 별도 표시).
  하드 게이트로 **확인된 FAIL 은 근거가 비어 있어도 FAIL** 이다.

## 결과에서 확인하는 곳

| 필드 | 내용 |
|---|---|
| `financials.years[].maintenance_evidence` | 연도별 구성요소의 `value`·`source`·`form`·`accn`·`filed`·`period_end`, 거부 사유(`rejected`) |
| `financials.oe_evidence` | 회사 단위 요약(`status`, `years`, `missing`) |
| `valuation.dcf.oe` | 판정에 쓴 5년 창의 `periods_used`·`periods_missing`·`sources`·`average_5y`·`average_3y`·`median_5y` |
| `valuation.dcf.status`/`reason` | 근거가 없으면 `unavailable` / `OE_UNVERIFIED` |

## 하지 않는 것

- 감가상각비를 유지 CapEx로 자동 대입하지 않는다(B는 교차검증용 근사일 뿐이다).
- 업종 평균·비율로 유지 CapEx를 추정하지 않는다.
- 근거가 없다고 `0`으로 채우지 않는다.
