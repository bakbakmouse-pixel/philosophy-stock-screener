# HD·LOW 공시 재생 스크리너 — 1단계

미국 주택개량 소매업 두 기업(Home Depot `HD`, Lowe's `LOW`)의 **연차 공시(10-K)만**으로
영업이익률·잉여현금흐름(FCF)·희석주당 FCF·현금전환(3년)을 계산하고, 동결한 규칙으로
두 과거 관측일 **A(2023-04-28 미국 정규장 마감)**·**B(2024-04-30 미국 정규장 마감)**를
다시 판정하는 재생(replay) 엔진이다. 인터넷 없이 같은 결과를 다시 만들 수 있다.

> 이 문서의 숫자는 모두 실제 SEC 공시에서 나온 값이다. 테스트용 합성 숫자는
> `tests/factories.py` 안에만 있고 실증 결과와 섞이지 않는다.

---

## 1. 지금 바로 실행하기 (인터넷 불필요)

```bash
cd investment-screen
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export PYTHONPATH=src

# A·B 재생 → 비교표(MD/HTML) + 상세 JSON
python -m screen.cli replay --bundle data/bundle/hd_low_bundle.json --out out

# (선택) 후속 실적 outcome 레코드까지 함께 읽기 — 판정에는 영향 없음
python -m screen.cli replay --with-outcomes --outcome-dir data/outcomes --out out
```

결과 파일:

| 파일 | 내용 |
|---|---|
| `out/comparison.md` | 마크다운 비교표 + 사례 카드 |
| `out/comparison.html` | 같은 내용의 정적 HTML (한 줄 결론 → A→B → 주요 수치 → 원문 링크 → 반론 → 다음 조건) |
| `out/screen_result.json` | A·B 전체 결과(비교·문서·한계) |
| `out/HD_A.json`, `HD_B.json`, `LOW_A.json`, `LOW_B.json` | 기업·시점별 상세 레코드 |
| `out/decisions.json` | 판정에 해당하는 필드만 뽑은 지문(fingerprint). 재실행 비교용 |
| `out/cross_check.json` | `verify` 실행 시 SEC companyfacts 대조 결과 |

### 원자료를 다시 받으려면 (인터넷 필요)

```bash
export EDGAR_IDENTITY="<이름 또는 팀> <실제 이메일>"   # SEC가 요구하는 식별 정보
python -m screen.cli bundle --since 2022-06-01 --max-filings 3
```

`EDGAR_IDENTITY`가 비어 있으면 클라이언트가 **요청을 보내지 않고 즉시 실패**한다.
예시 이메일을 대신 넣지 않는다(`src/screen/edgar_source.py: identity()`).

---

## 2. 범위·표본·시점 (동결)

| 항목 | 값 | 근거 |
|---|---|---|
| 비교 기업 | HD (CIK 354950), LOW (CIK 60667) | 같은 업종(미국 주택개량 소매). 사후 성과로 고르지 않았다 |
| A | `2023-04-28T16:00:00-04:00` (미국 정규장 마감) | 그 시각까지 **접수(accepted)** 된 공시만 사용 |
| B | `2024-04-30T16:00:00-04:00` (미국 정규장 마감) | 〃 |
| 연차 공시 | 10-K, 10-K/A | A·B 각각 그 시점의 최신 10-K **한 건**에서 3개년을 모두 읽는다 |
| A에 쓴 공시 | HD `0000354950-23-000059`(FY2022), LOW `0000060667-23-000034`(FY2022) | accepted 2023-03-15 / 2023-03-27 |
| B에 쓴 공시 | HD `0000354950-24-000062`(FY2023), LOW `0000060667-24-000033`(FY2023) | accepted 2024-03-13 / 2024-03-25 |
| 회계연도 | HD 1월 말 최근접 일요일, LOW 1월 말 최근접 금요일 (52/53주) | 2020~2023 모두 363일(52주) |

**미래 정보 차단 방식**: 판정에 쓰는 숫자는 *그 시점 최신 10-K 한 건* 안의 XBRL 사실에서만
가져온다(그 공시가 제시한 3개년 비교치 포함). 따라서 이후 정정·재작성 수치가 과거에 섞일
경로가 구조적으로 없다. 선택 자체도 `accepted_at <= as_of`로 자른다
(`src/screen/facts.py: select_filing`). 번들에는 B 이후 공시(FY2024 10-K)도 들어 있고,
결과 JSON의 `excluded_filings`에 "쓰지 않음"으로 남는다.

---

## 3. 사용한 오픈소스 (이름만 적은 것이 아니라 실제 호출 경로)

| 패키지 | 버전 | 라이선스 | 실제로 쓰는 기능 | 우리 코드의 호출 위치 |
|---|---|---|---|---|
| [edgartools](https://github.com/dgunning/edgartools) | 6.6.0 | MIT (`.../edgartools-6.6.0.dist-info`, `LICENSE.txt`) | `Company().get_filings(form="10-K")` → accession·filing_date·**accepted_at**·period_of_report·homepage_url / `Filing.xbrl()` → `.facts.get_facts_by_concept("us-gaap:...")`(태그별 사실) / `.statements.balance_sheet()`·`income_statement()`·`cash_flow_statement()` → `.to_dataframe()`(재무제표 표시값) | `src/screen/edgar_source.py: list_ten_k()`, `extract_filing()`, `_extract_statements()` |
| [pandas](https://github.com/pandas-dev/pandas) | 3.1.2 | BSD-3-Clause | edgartools가 돌려준 사실/표 DataFrame을 레코드로 변환(`to_dict("records")`), 재무제표 표 열 정렬 | `src/screen/edgar_source.py: _fact_rows()`, `_extract_statements()` |
| [pytest](https://github.com/pytest-dev/pytest) | 9.2.0 | MIT | 아래 §7의 테스트 19건 | `tests/` |
| (SciPy) | 미채택 | — | 가격·역산 단계가 이번 범위 밖이라 근 찾기 함수를 쓰지 않았다 | — |

전이 의존성: `lxml==6.1.3`, `numpy==2.5.4`, `pydantic==2.14.4` (`pip freeze` 기준).
재배포: SEC 공시·XBRL 사실값은 미국 정부 공개 기록이라 번들에 담아 배포해도 된다.
가격·시세 원자료는 이 저장소에 **없다**(재배포 조건 검토 대상이 아니라 애초에 수집하지 않음).

### SEC EDGAR 접근 규칙

- User-Agent: 환경변수 `EDGAR_IDENTITY` (필수, 실제 연락처). 값이 없으면 요청하지 않는다.
- 요청은 공시 목록 1회 + 공시별 XBRL 1회로 회사당 3건 수준이며, 초당 10건 제한 안에 있다.
- 실패 시 지수 백오프로 최대 3회 재시도(`list_ten_k`). 받은 공시는
  `data/bundle/raw_filings/*.v3.json`에 캐시해 재파싱을 피한다.
- EDGAR이 막히면 발행사 IR 공식 보고서로 대체할 수 있지만, **이번 1단계는 EDGAR에서
  전부 받았고 IR 대체 경로를 실제로 쓰지 않았다**(미검증).

---

## 4. 지표 정의 (버전 `metric-formulas-v1.0.0`)

| 지표 | 계산 | 이 구현이 특별히 막는 오류 |
|---|---|---|
| 영업이익률 | `OperatingIncomeLoss / 매출` (매출은 `RevenueFromContractWithCustomerExcludingAssessedTax` → `Revenues` → `SalesRevenueNet` 순) | 태그 부재 시 대체 순서를 결과에 기록 |
| FCF | `영업활동현금흐름 − abs(설비투자)` | ① 설비투자를 음수로 보고해도 **절대값 정규화**(원부호는 `sign_normalized_from`에 보존) ② 투자활동현금흐름 전체를 빼지 않음 ③ 회사별로 다른 태그(HD `PaymentsToAcquireProductiveAssets`, LOW `PaymentsToAcquirePropertyPlantAndEquipment`)를 대체 목록으로 해결 |
| 희석주당 FCF | `FCF / WeightedAverageNumberOfDilutedSharesOutstanding` | 주식수 단위(`shares`, `shares_millions`, `shares_thousands`) 환산. 기말 발행주식수와 혼용하지 않음(태그 고정) |
| 현금전환(3년) | `ΣFCF / Σ순이익` (같은 3개 회계연도) | 분모가 0 이하면 `null` + 이유. LOW의 `Net earnings allocable to common shares`(EPS 주석, 6,416) 대신 **손익계산서 `Net earnings`(6,437)** 를 고르도록 문장 우선순위를 둔다 |
| ROIC(보조) | `NOPAT / 평균 투자자본`, NOPAT=`영업이익×(1−유효세율)`, 투자자본=`자기자본 + 장기부채(유동+비유동) + 단기차입 + 운용리스부채 + 금융리스부채 − 현금성자산`, 기초·기말 평균 | 자기자본이 음수인 해(자사주 매입)가 있으면 **보류** + 이유. ±150% 초과 시 왜곡으로 보고 보류 |

모든 값은 **반올림 전 원값**으로 판정한다. 표시는 2자리 반올림이며, 반올림 오차 범위
(영업이익률 0.01pp, 주당 FCF $0.01) 안의 변화는 `동률`로 처리하고 `경계` 주석을 붙인다.

결측은 `null` + `reasons`(한국어 사유)로 반환한다. 0으로 채우지 않는다.

---

## 5. 판정 규칙 (버전 `screen-rules-v1.0.0` — **팀 1차 연구 가설**)

1. 최근 회계연도 영업이익률 **AND** 희석주당 FCF가 직전 연도보다 모두 개선, **AND**
   최근 3년 누적 FCF > 0 → `정량 검토 후보`
2. 한 지표만 개선(다른 지표 악화/동률) → `혼재`
3. 둘 다 개선되지 않음 → `관찰`
4. 필수 입력 결측 → `보류`
5. 두 지표는 개선인데 3년 누적 FCF ≤ 0 → `혼재`(사유 명시)

A→B 전이는 `비후보→후보` / `유지` / `탈락` / `보류`로 남기고, 두 관측일만 비교했다는
`비교한 두 관측일 중 처음` 표기를 함께 쓴다. 전이 라벨 규칙: 후보→후보와 비후보→비후보는
둘 다 `유지`이고, 실제 상태 쌍은 `transition_detail`(예: `관찰 → 혼재`)에 남긴다. 후보가
0개여도 유효한 결과다.

**이 규칙은 검증된 전략이 아니다.** 회사 순위·매수 확률로 쓰지 않는다.

---

## 6. JSON 구조 (스키마 `1.0.0`)

기업·시점 문서(`out/HD_B.json`) 하나에 최소 필드가 모두 들어 있고, 각 지표 레코드에도
같은 필드가 반복된다.

```jsonc
{
  "schema_version": "1.0.0",
  "symbol": "HD",
  "company_name": "The Home Depot, Inc.",
  "as_of": "2024-04-30T16:00:00-04:00",     // 시간대 포함
  "as_of_label": "B",
  "fiscal_period": {"latest_label": "FY2023", "latest_period_end": "2024-01-28", "history": [...]},
  "accession": "0000354950-24-000062",
  "filing_url": "https://www.sec.gov/Archives/edgar/data/354950/...-index.html",
  "primary_document_url": ".../hd-20240128.htm",
  "accepted_at": "2024-03-13T16:31:59-04:00",
  "screen_status": "혼재",
  "screen": {"rule_version": "...", "checks": [{"check_id": "C1_...", "passed": true, ...}], "reasons": [...]},
  "reasons": [...],
  "evidence_refs": [{"type": "sec_filing", "accession": "...", "url": "..."}],
  "limitations": [...],
  "metrics": [
    {
      "schema_version": "1.0.0", "symbol": "HD", "as_of": "...", "as_of_label": "B",
      "fiscal_period": {"label": "FY2023", "period_start": "2023-01-30", "period_end": "2024-01-28"},
      "filing_url": "...", "accession": "...", "accepted_at": "...",
      "metric_id": "diluted_fcf_per_share", "metric_label": "희석주당 FCF",
      "value": 17.9101796407, "unit": "USD/shares",
      "formula": "free_cash_flow / weighted_average_diluted_shares_outstanding",
      "formula_version": "metric-formulas-v1.0.0",
      "metric_status": "완료", "change_vs_prior": "개선",
      "change_detail": {"delta_usd": 6.6945, "tolerance_usd": 0.01},
      "boundary_note": null, "screen_status": "혼재",
      "reasons": ["FCF $17.946B ÷ 희석주식수 1,002.0백만주 = $17.91/주"],
      "evidence_refs": [{"input_id": "diluted_shares", "tag": "...", "value": 1002000000,
                         "context_ref": "...", "fact_id": "f-...", "statement": "...", "label": "..."}],
      "limitations": [], "inputs": [...]
    }
  ],
  "excluded_filings": [{"accession": "0000354950-25-000085", "reason": "as_of 이후 접수되어 사용하지 않음"}],
  "outcome": null          // 후속 실적은 별도 레코드. 판정 계산에 절대 쓰이지 않는다
}
```

`outcome`은 `data/outcomes/<SYMBOL>.json`에 따로 두고(`src/screen/outcome.py: outcome_template`),
`--with-outcomes`로 읽을 때만 문서에 붙는다. 파일을 지워도 A·B 판정은 같다(테스트 ⑥).

---

## 7. 테스트

```bash
PYTHONPATH=src:tests python -m pytest tests -q     # 19 passed
```

| 구분 | 파일 | 건수 | 내용 |
|---|---|---|---|
| **합성 입력** | `tests/test_screen_rules.py` | 11 | ① 미래 공시 무영향 ② 백만 단위 주식수 ③ 설비투자 부호 ④ 중복 공시 멱등 ⑤ 핵심 결측 → 보류 ⑥ outcome 파일 제거 무영향 + 동률·경계·음수 분모·3년 FCF 음수 + 최소 JSON 필드 계약 |
| **실제 공시 대조** | `tests/test_empirical_replay.py` | 8 | A·B에 쓴 accession 고정, FY2022/FY2023 값(매출 157,403 / 152,669백만 등) 고정, LOW 설비투자 태그, 판정 4건, 음의 자기자본 ROIC 보류, 재실행 결정론 |

**실증 교차 대조** (`python -m screen.cli verify`):

- 판정에 실제로 쓰인 입력 **107개 전부**가 SEC `companyfacts`(accession 단위)와
  정확히 일치, 불일치 0, 미발견 0.
- 이 중 기간(duration) 항목 80개가 손익·현금흐름 항목, 나머지 27개가 재무상태표 잔액.

---

## 8. 1단계 결과 요약

| 회사 | 시점 | 최신 FY | 영업이익률 | Δ | FCF | 희석주당 FCF | Δ | 3년 FCF | 현금전환 | 판정 |
|---|---|---|---|---|---|---|---|---|---|---|
| HD | A | FY2022 | 15.27% | +0.03pp | $11.50B | $11.22 | −2.02 | $41.88B | 90% | 혼재 |
| LOW | A | FY2022 | 10.47% | −2.10pp | $6.76B | $10.71 | −1.10 | $24.28B | 117% | 관찰 |
| HD | B | FY2023 | 14.21% | −1.07pp | $17.95B | $17.91 | +6.69 | $43.45B | 89% | 혼재 |
| LOW | B | FY2023 | 13.38% | +2.91pp | $6.18B | $10.58 | −0.14 | $21.20B | 94% | 혼재 |

- **B 시점 정량 검토 후보 0개.** HD `혼재→혼재`, LOW `관찰→혼재`(둘 다 비후보 유지).
- ROIC는 HD A(기초 자기자본 −$1.70B), LOW A·B(자기자본 −$14.3B / −$15.1B)에서 보류.
  HD B만 33.40%.
- 결과는 최신 투자 판단이 아니라 **역사적 재현**이며, 가격·가치 평가 열은 이번 범위 밖이다.

---

## 9. 한계·미검증

- **현재 관점의 지식으로 수행한 역사적 재현**이다. 표본 선택·규칙·임계치를 결과를 알고
  정했다는 비판에서 자유롭지 않다. 이 표본으로 초과수익·예측력을 입증하지 않는다.
- 가격·시가총액·FCF 수익률·역산 시나리오는 **계산하지 않았다**(가격 자료 미수집).
  막스 관점의 "가격이 요구하는 기대"는 이 단계에서 **보류**다.
- `기존점 매출`, 거래 건수, 객단가 등 사업 질 지표는 원문 서술이라 숫자화하지 않았다.
  사례 카드의 반론 문장은 팀 1차 분석이며 뮤즈 원문 대조 대상이다.
- EDGAR 장애 시 발행사 IR 대체 경로는 구현했지만 실제로 사용해 보지 않았다.
- 53주 회계연도는 이 표본(2020~2023)에 없었다. 로직은 `days > 364`로 표시만 한다.
- GitHub 푸시는 저장소·기본 브랜치를 지정받은 뒤 `pickle/filing-screen` 브랜치로 진행한다
  (현재 로컬 작업만 완료).

---

## 10. 폴더 구조

```
investment-screen/
├─ src/screen/
│  ├─ config.py        # 표본·시점·태그 대체 목록·공식 버전 동결
│  ├─ edgar_source.py  # edgartools로 공시 메타데이터·XBRL·재무제표 추출 → 번들
│  ├─ facts.py         # as_of 필터, 회계연도, 사실 선택(중복·문장 우선순위)
│  ├─ metrics.py       # 4개 지표 + ROIC 계산·증거·결측 사유
│  ├─ rules.py         # 판정 규칙과 A→B 전이
│  ├─ replay.py        # A·B 재생 → JSON·비교표 생성
│  ├─ report.py        # Markdown / HTML
│  ├─ outcome.py       # 후속 실적 레코드(분리)
│  ├─ verify.py        # SEC companyfacts 교차 대조
│  └─ cli.py           # bundle / replay / verify
├─ tests/              # 합성 10 + 실증 8 = 18
├─ data/bundle/        # hd_low_bundle.json (공시 원자료, 재배포 가능)
├─ data/raw/           # SEC companyfacts 원본(대조용)
└─ out/                # 실행 산출물
```
