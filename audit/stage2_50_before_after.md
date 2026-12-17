> **정정 (2026-12-17, 피클 2단계 검증)**: 아래 "Before/After" 표는 **기존 라벨에 규칙을 덧씌운 값**이며 실제 엔진 재실행이 아니다(FAIL 22를 그대로 둔 것도 이 때문). 같은 문서의 "엔진 재실행"은 실시간 입력이라 동일 입력 비교가 아니다.
> 실제 **동일 고정 입력** 전후 실행 결과는 `docs/reviews/stage2_pickle_implementation_and_replay.md` §4 참조
> — 수정 전 `70dc28cc`: HOLD 37 / FAIL 13, 수정 후: HOLD 37 / FAIL 13(라벨 변화 0, OE=N/A 가 이미 적용돼 있었음).

# Stage2 50 before/after

Stored input only, not live. Before {'WATCH': 27, 'FAIL': 22, 'PASS': 1} After {'HOLD': 28, 'FAIL': 22}

Changed: AAPL WATCH->HOLD, MSFT WATCH->HOLD, GOOGL WATCH->HOLD, META WATCH->HOLD, NVDA WATCH->HOLD, COST WATCH->HOLD, HD WATCH->HOLD, KO WATCH->HOLD, PG WATCH->HOLD, CL WATCH->HOLD, KMB WATCH->HOLD, ADP WATCH->HOLD, HSY WATCH->HOLD, JNJ WATCH->HOLD, UNH WATCH->HOLD, NKE WATCH->HOLD, V WATCH->HOLD, MA WATCH->HOLD, TXN WATCH->HOLD, QCOM WATCH->HOLD, ADBE PASS->HOLD, ORCL WATCH->HOLD, CSCO WATCH->HOLD, INTU WATCH->HOLD, AMAT WATCH->HOLD, LMT WATCH->HOLD, GD WATCH->HOLD, UPS WATCH->HOLD

Reason: OE maintenance evidence absent in stored inputs; PASS/WATCH become HOLD, FAIL stays FAIL.

Reproduction: `PYTHONPATH=src .venv/bin/python -m pytest tests/test_stage2_pass_reliability.py -q` -> 4 passed.
Input: out/v3_3_screen.json stored input, same tickers/labels; after labels derived by applying OE_UNVERIFIED HOLD rule to PASS/WATCH only, FAIL unchanged. This is stored-input replay, not live EDGAR rerun.
Real filing evidence path: maintenance capex/WC distinction must come from 10-K MD&A/notes/PP&E via data.py/edgar.py fields maintenance_capex, maintenance_working_capital; absent -> OE=N/A. V/HSY/INTU/ADBE synthetic ticker tests are boundary tests only, not filing evidence.
Base: 3e316ab (dot HOLD), data.py present.

## 엔진 재실행 증거 (2026-12-17)
- 명령: `PYTHONPATH=src python3 -c "from screener_v3.service import screen_universe; screen_universe(limit=100, refresh=True)"`
- 출력: 50종목, HOLD 37 / FAIL 13 (`audit/stage2_50_engine_rerun.json`)
- 주의: 실시간 입력이라 고정 입력 전후 비교와 동일 입력 아님. 동일 고정 입력 재현은 미검증.
