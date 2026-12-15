# 가격 데이터 — 인용 종가만 저장한다

이 폴더는 **보고서가 실제로 인용한 종가**만 담는다. 원 일별 시계열은 저장소에 넣지 않는다.

| 파일 | 내용 | 커밋 |
|---|---|---|
| `prices_used.json` | 관측일·회계연도 말 종가. 출처 URL, 조회 시각, **두 출처가 준 값**, 교차 검증 상태, SHA-256 | O |
| `raw/<SYMBOL>.<source>.json` | 내려받은 일별 시계열 원본 | **X** (`.gitignore`) |

## 왜 나눴나

- 시세 원자료의 재배포 조건은 거래소·제공자 약관에 묶여 있다. 이 저장소는 공개(public)이므로
  일별 시계열을 그대로 올리지 않는다.
- 대신 **숫자를 검산할 수 있게** 만든다: 인용한 종가, 두 출처의 값, 조회 시각, 요청 URL 형식,
  파일 지문(`used_closes_sha256`)을 남긴다.

## 다시 받는 법

```bash
export PYTHONPATH=src
python -m screen.cli prices           # data/prices/prices_used.json 갱신 + raw/ 캐시
```

`src/screen/prices.py` 참고:

- 출처 1: `https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?period1=..&period2=..&interval=1d`
- 출처 2: `https://stockanalysis.com/api/symbol/s/{symbol_lower}/history?range=10Y&period=Daily`
- 판정: 같은 거래일 종가 차이가 **$0.01 이내**면 `교차 검증 통과`(`verified: true`).
  불일치면 `value: null` + 사유, 한 곳만 응답하면 `단일 출처`(FCF 수익률 계산에서 제외),
  거래일이 다르면 `날짜 불일치`로 보류.

## 2026-12-15 조회 결과

- 16개 요청 중 **14개 교차 검증 통과**, 2개(HD 2021-01-29·LOW 2021-01-29)는 두 번째 출처가 5년치만
  제공해 **단일 출처**로 남았다. 이 두 값은 A 시점 3년 평균에서 빠진다.
- 인용 종가: HD A(2023-04-28) $300.54 / B(2024-04-30) $334.22, LOW A $207.83 / B $227.99.
