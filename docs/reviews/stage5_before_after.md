# 5단계 고정 입력 25종목 불변 검증 (aaa935f vs stage5/screen-reorg)

- 단계: 5단계 PC·모바일 화면 개편 — 점수·판정·DCF 불변 확인
- 기준 SHA(승인된 4단계): `aaa935f250e68f32e622fc5a23a43d6c764dd2e0`
- 대상 브랜치: `stage5/screen-reorg` (기준 SHA 에서 생성)
- 고정 입력: `stage3-frozen-inputs-238ca5d.zip` (3단계 고정 입력 25종목 · 2026-12-16 종가 스냅샷 · 네트워크 0)
- 도구: `scripts/stage4_replay_compare.py` (4단계에서 만든 비교 스크립트 재사용 · 점수·판정·DCF만 비교, 생성 시각·freshness 제외)
- 상태: **통과** — analyze 차이 0건 · screen 차이 0건 · 가상 고정 fixture 차이 0건 (25종목 · 645개 값 완전 동일)

## 실행 명령과 출력

```bash
# 기준 aaa935f (별도 worktree)
python3 scripts/stage4_replay_compare.py \
    --bundle /workspace/downloads/stage3-frozen-inputs-238ca5d.zip \
    --src /workspace/work/stage5_ui_reorg/base_aaa935f/src \
    --out out/stage5_before_scores.json --workdir /workspace/tmp/stage5_replay_before
# stage5/screen-reorg (이 브랜치)
python3 scripts/stage4_replay_compare.py \
    --bundle /workspace/downloads/stage3-frozen-inputs-238ca5d.zip \
    --src src --out out/stage5_after_scores.json \
    --baseline out/stage5_before_scores.json --workdir /workspace/tmp/stage5_replay_after
```

```
analyze: 25종목 · 예: [('KO', 'HOLD', None), ('PEP', 'FAIL', None), ('MNST', 'HOLD', None)]
{"tickers": 25, "fields_checked": 645, "identical": true}
analyze 차이 0건 · screen 차이 0건
```

## 엔진 파일 무변경 확인

`git diff --name-only aaa935f -- src/screener_v3` 결과 **0개 파일**. `math_engine.py`·`data.py`·`edgar.py`·`market.py`·`freshness.py` 와 `service.py`·`watch.py`·`journal.py`·`config.py` 등 엔진 코드는 기준 SHA 와 바이트 동일합니다.

5단계에서 바뀐 파일은 UI·라우트·테스트·문서뿐입니다: `src/api_v3/static/index.html`(화면 개편), `src/api_v3/app.py`(읽기 전용 `/api/case-cards` 추가), `tests/test_v3_3_deploy_ui.py`(고정 배너 단언 1건을 5단계 메뉴 계약으로 갱신), 신규 테스트·검증 스크립트·문서.

## 25종목 결과 (aaa935f = stage5/screen-reorg, 645개 값 동일)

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

25종목의 `total_score`·`safety_margin`·DCF 가 `None`/`unavailable` 인 것은 **기준 SHA 와 동일한 기존 동작**입니다(1986 OE 공시 근거가 없어 `OE_UNVERIFIED` → HOLD, DCF unavailable). 이번 단계에서 값이 바뀌지 않았음이 확인 대상입니다.

## 가상 고정 입력(TEST_FIXTURE) — 점수·DCF 가 끝까지 채워지는 경우

| 변형 | 라벨 | 총점 | 안전마진 | DCF 상태 |
|---|---|---|---|---|
| default_10y | PASS | 91.65 | 0.6724 | ok |
| short_5y | PASS | 91.47 | 0.5819 | ok |
| no_price | HOLD | None | None | ok |
| no_market_cap | HOLD | None | None | unavailable |
| risk_free_missing | HOLD | None | None | unavailable |

두 실행 모두 같은 스크립트·같은 번들·같은 가상 입력이며, `fields_checked: 645`, `identical: true` 로 차이 0건입니다.
