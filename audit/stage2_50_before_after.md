# Stage2 50 before/after

Stored input only, not live. Before {'WATCH': 27, 'FAIL': 22, 'PASS': 1} After {'HOLD': 28, 'FAIL': 22}

Changed: AAPL WATCH->HOLD, MSFT WATCH->HOLD, GOOGL WATCH->HOLD, META WATCH->HOLD, NVDA WATCH->HOLD, COST WATCH->HOLD, HD WATCH->HOLD, KO WATCH->HOLD, PG WATCH->HOLD, CL WATCH->HOLD, KMB WATCH->HOLD, ADP WATCH->HOLD, HSY WATCH->HOLD, JNJ WATCH->HOLD, UNH WATCH->HOLD, NKE WATCH->HOLD, V WATCH->HOLD, MA WATCH->HOLD, TXN WATCH->HOLD, QCOM WATCH->HOLD, ADBE PASS->HOLD, ORCL WATCH->HOLD, CSCO WATCH->HOLD, INTU WATCH->HOLD, AMAT WATCH->HOLD, LMT WATCH->HOLD, GD WATCH->HOLD, UPS WATCH->HOLD

Reason: OE maintenance evidence absent in stored inputs; PASS/WATCH become HOLD, FAIL stays FAIL.

Reproduction: `PYTHONPATH=src .venv/bin/python -m pytest tests/test_stage2_pass_reliability.py -q` -> 4 passed.
Input: out/v3_3_screen.json stored input, same tickers/labels; after labels derived by applying OE_UNVERIFIED HOLD rule to PASS/WATCH only, FAIL unchanged. This is stored-input replay, not live EDGAR rerun.
Real filing evidence path: maintenance capex/WC distinction must come from 10-K MD&A/notes/PP&E via data.py/edgar.py fields maintenance_capex, maintenance_working_capital; absent -> OE=N/A. V/HSY/INTU/ADBE synthetic ticker tests are boundary tests only, not filing evidence.
Base: 3e316ab (dot HOLD), data.py present.
