# 4-3 수정 전후 점수·판정 동일성 (고정 입력 재실행)

- 수정 전 엔진: `/workspace/work/stage2_pickle_impl/wt-before/src` (기준 SHA `d83f3b566c7d65fda1ae6f03a0452bbf59a8c92c`)
- 수정 후 엔진: `/workspace/work/stage2_pickle_impl/wt-stage4/src`
- 대상: 3단계 고정 입력 번들의 25종목 (2026-12-16 종가 스냅샷 · 네트워크 0)
- 비교 필드: 645개 값(라벨·총점·질/밸류 점수·안전마진·게이트·해자 구성점수·DCF 내재가치·DCF 안전마진·시총·가격·EV/EBIT·OE 수익률·ROIC·ROE·사유/경고 코드)
- 결과: **완전 동일** (analyze 차이 0건 · 스캔 순위 차이 0건 · 가상 고정 입력 차이 0건)

| 티커 | 라벨 | 총점 | 안전마진 | DCF 상태 |
|---|---|---|---|---|
| KO | HOLD | None | None | unavailable |
| PEP | FAIL | None | None | unavailable |
| MNST | HOLD | None | None | unavailable |
| MDLZ | FAIL | None | None | unavailable |
| KDP | FAIL | None | None | unavailable |
| HSY | HOLD | None | None | unavailable |
| ADM | HOLD | None | None | unavailable |
| KHC | FAIL | None | None | unavailable |
| STZ | FAIL | None | None | unavailable |
| TSN | FAIL | None | None | unavailable |
| COKE | FAIL | None | None | unavailable |
| BG | FAIL | None | None | unavailable |
| GIS | FAIL | None | None | unavailable |
| BF-A | HOLD | None | None | unavailable |
| SJM | FAIL | None | None | unavailable |
| MKC | FAIL | None | None | unavailable |
| HRL | HOLD | None | None | unavailable |
| CELH | FAIL | None | None | unavailable |
| TAP | FAIL | None | None | unavailable |
| DAR | FAIL | None | None | unavailable |
| PPC | HOLD | None | None | unavailable |
| LW | FAIL | None | None | unavailable |
| CAG | FAIL | None | None | unavailable |
| CPB | FAIL | None | None | unavailable |
| INGR | HOLD | None | None | unavailable |

## 가상 고정 입력(TEST_FIXTURE) — 점수·DCF 가 끝까지 채워지는 경우

| 변형 | 라벨 | 총점 | 안전마진 | DCF 상태 |
|---|---|---|---|---|
| default_10y | PASS | 91.65 | 0.6724 | ok |
| short_5y | PASS | 91.47 | 0.5819 | ok |
| no_price | HOLD | None | None | ok |
| no_market_cap | HOLD | None | None | unavailable |
| risk_free_missing | HOLD | None | None | unavailable |
