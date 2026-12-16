#!/usr/bin/env python3
"""Recalculate saved screen prices with local SEC facts; never performs network I/O.

Run once per checkout, using each checkout's PYTHONPATH=src and identical files.
Split data are explicitly unavailable; this is not a live scan.
"""
import argparse
from collections import Counter
import datetime as dt
import json
from pathlib import Path

from screener_v3 import config, data, math_engine, service


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("screen", "rate-analysis", "ticker-index", "facts-dir", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--cutoff", required=True, type=dt.date.fromisoformat)
    args = parser.parse_args()
    cutoff = args.cutoff.isoformat()
    saved = read(args.screen)
    market_rows = {r["ticker"]: r for r in saved["rows"]}
    reference = read(args.rate_analysis)
    risk_free = reference["valuation"]["risk_free_10y"]
    if risk_free is None:
        raise ValueError("Missing rate in the frozen analysis")
    roster = {item["ticker"]: item for item in read(args.ticker_index).values()}
    def facts(ticker, **kwargs):
        cik = int(roster[ticker]["cik_str"])
        status = {"api_status": "cached", "source": "local SEC Company Facts"}
        raw = read(args.facts_dir / f"CIK{cik:010d}.json")
        payload, _ = data.edgar.filter_companyfacts_by_filed(raw, cutoff)
        return data.edgar.CompanyFacts(ticker, cik, raw["entityName"],
                                       payload["facts"]["us-gaap"], payload, status), status
    data.edgar.load_company_facts = facts
    data.market.fetch_price = lambda symbol, **kw: {
        "price": market_rows[symbol]["price"], "quote_date": cutoff,
        "api_status": "cached", "source": "frozen scan", "currency": "USD",
    }
    data.market.fetch_risk_free = lambda **kw: {
        "value": risk_free, "date": cutoff, "api_status": "cached", "source": "frozen analysis",
    }
    data.market.fetch_splits = lambda *a, **kw: {
        "splits": [], "api_status": "unavailable", "error": "No frozen split data",
    }
    rows, failed = [], {}
    for symbol in saved["universe"]:
        try:
            analysis = math_engine.analyze(data.build_company_data(symbol, as_of=cutoff))
            row = service._row_from_analysis(analysis)
            valuation = analysis["valuation"]
            rows.append({key: row.get(key) for key in (
                "ticker", "label", "total_score", "quality_score", "valuation_score",
                "market_cap", "reason_codes",
            )} | {"previous_saved_label": market_rows[symbol]["label"],
                  "total_debt": valuation["balance_sheet_basis"]["total_debt"],
                  "market_cap_basis": valuation.get("market_cap_basis")})
        except (KeyError, OSError, TypeError, ValueError) as e:
            failed[symbol] = f"{type(e).__name__}: {e}"
    report = {"formula_version": config.FORMULA_VERSION, "cutoff": cutoff, "risk_free": risk_free,
              "split_input": "unavailable", "failed": failed,
              "label_counts": dict(Counter(row["label"] for row in rows)), "rows": rows}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f'{len(rows)} rows; {report["label_counts"]}; {len(failed)} failures')
    return bool(failed)


if __name__ == "__main__":
    raise SystemExit(main())
