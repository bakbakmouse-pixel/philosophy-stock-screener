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

- 최상위 키는 **티커(대문자)** 또는 **CIK**(`354950`, `0000354950`) 이다.
- `maintenance_capex`·`maintenance_working_capital` **둘 다** 있어야 그 해 OE를 계산한다.
- 각 구성요소는 `value`(USD)와 `source`(원문 위치·문구)가 필수다. `form`·`accn`·`filed`는 계보 표시용이며,
  `filed` 가 판정 기준일(`as_of`) 이후면 그 레코드는 쓰지 않는다(미래 공시 차단).
- 숫자만 적은 레코드(`"maintenance_capex": 1200000000`)는 **근거로 인정하지 않는다**(`source_missing`).
- 한 해라도 근거가 비면 5년 평균 OE가 `N/A`가 되어 PASS는 보류된다(3년 비교값은 별도 표시).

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
