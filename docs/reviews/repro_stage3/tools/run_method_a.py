#!/usr/bin/env python3
"""방식 A — 승인된 엔진(d83f3b5) 그대로 25종목 실행(as_of=2026-12-16).

엔진의 service.analyze_ticker / math_engine.analyze 를 수정 없이 호출한다.
출력: out/method_a.json
"""
from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

REPO = os.environ.get("SCREENER_REPO", "/workspace/work/stage2_pickle_impl/repo")
RUN = os.environ.get("STAGE3_RUN", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, f"{REPO}/src")
os.environ.setdefault("SCREENER_CACHE_DIR", f"{RUN}/cache/screener")
os.environ.setdefault("EDGAR_IDENTITY", "<YOUR_NAME> <YOUR_EMAIL>")

from screener_v3 import service  # noqa: E402

AS_OF = "2026-12-16"


def work(ticker: str) -> dict:
    t0 = time.time()
    try:
        a = service.analyze_ticker(ticker, as_of=AS_OF)
    except service.ServiceError as exc:
        return {"ticker": ticker, "status": "ERROR", "code": exc.code, "message": exc.message,
                "detail": exc.detail, "secs": round(time.time() - t0, 1)}
    v = a.get("verdict") or {}
    m = a.get("metrics") or {}
    meta = a.get("meta") or {}
    return {
        "ticker": ticker, "status": "OK",
        "label": v.get("label"), "total_score": v.get("total_score"),
        "quality_score": v.get("quality_score"), "valuation_score": v.get("valuation_score"),
        "safety_margin": v.get("safety_margin"),
        "reason_codes": v.get("reason_codes", []),
        "hold_category": v.get("hold_category"), "hold_reasons": v.get("hold_reasons"),
        "missing_core_inputs": v.get("missing_core_inputs", []),
        "core_input_coverage": (v.get("core_inputs") or {}).get("coverage"),
        "gate_status": (v.get("gate") or {}).get("status"),
        "gate_checks": [{k: c.get(k) for k in ("code", "status", "value", "limit", "label")}
                        for c in ((v.get("gate") or {}).get("checks") or [])],
        "warnings": v.get("warnings", []),
        "roic_mean": m.get("roic_mean"), "roe_mean": m.get("roe_mean"), "opm_mean": m.get("opm_mean"),
        "gpa_mean": m.get("gpa_mean"), "owner_earnings_yield": m.get("owner_earnings_yield"),
        "ev_over_ebit": m.get("ev_over_ebit"), "market_cap": m.get("market_cap"),
        "price": m.get("price"),
        "as_of": meta.get("as_of"), "balance_sheet_as_of": meta.get("balance_sheet_as_of"),
        "balance_sheet_form": meta.get("balance_sheet_form"),
        "as_of_mode": meta.get("as_of_mode"),
        "price_api": ((a.get("meta") or {}).get("api_status")),
        "diagnostics": ((a.get("verdict") or {}).get("diagnostics")),
        "secs": round(time.time() - t0, 1),
    }


def main() -> int:
    frozen = json.load(open(f"{RUN}/out/frozen_25.json", encoding="utf-8"))
    tickers = [r["ticker"] for r in frozen["top25"]]
    t0 = time.time()
    rows = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for r in pool.map(work, tickers):
            rows.append(r)
            print(f"{r['ticker']:7} {r.get('label', r.get('code')):6} score={r.get('total_score')} "
                  f"q={r.get('quality_score')} v={r.get('valuation_score')} "
                  f"cov={r.get('core_input_coverage')} {r.get('secs')}s", flush=True)
    out = {
        "method": "A — 승인 엔진 d83f3b5 그대로(service.analyze_ticker)",
        "as_of": AS_OF,
        "base_sha": "d83f3b566c7d65fda1ae6f03a0452bbf59a8c92c",
        "command": "python3 tools/run_method_a.py    # service.analyze_ticker(ticker, as_of='2026-12-16')",
        "formula_version": __import__("screener_v3.config", fromlist=["config"]).FORMULA_VERSION,
        "elapsed_s": round(time.time() - t0, 1),
        "rows": rows,
    }
    json.dump(out, open(f"{RUN}/out/method_a.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("elapsed", out["elapsed_s"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
