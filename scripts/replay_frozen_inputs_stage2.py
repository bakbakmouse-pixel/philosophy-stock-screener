#!/usr/bin/env python3
"""2단계 PASS 신뢰성 — 50종목 고정 입력 재현 러너 (읽기 전용 · 네트워크 0).

2-1 재현(`work/stage2_2/replay_50_saved_inputs.py`)과 **같은 입력·같은 절차**를 쓰되,
2단계에서 추가된 판정 세부(HOLD 범주·1986 OE 근거 상태·교차검증·스트레스)를 함께 남긴다.

입력
  --screen        out/v3_3_screen.json (저장된 50종목 스캔: 가격·기존 라벨)
  --rate-analysis out/v3_3_analyze_HD.json (같은 스냅샷 HD 분석: risk_free_10y)
  --ticker-index  data/v3/cache/company_tickers.json
  --facts-dir     data/v3/cache/companyfacts (filed <= cutoff 만 사용)
  --cutoff        2026-12-15

실행 예
  cd <체크아웃> && PYTHONPATH=src python3 scripts/replay_frozen_inputs_stage2.py \
    --screen out/v3_3_screen.json --rate-analysis out/v3_3_analyze_HD.json \
    --ticker-index data/v3/cache/company_tickers.json \
    --facts-dir data/v3/cache/companyfacts --cutoff 2026-12-15 --out out/stage2_replay.json

수정 전 코드(70dc28cc 등)에서는 새 필드가 없어 null 로 남는다(그 자체가 비교 대상이다).
"""
import argparse
import datetime as dt
import json
from collections import Counter
from pathlib import Path

from screener_v3 import config, data, math_engine, service

ROW_KEYS = (
    "ticker", "label", "total_score", "quality_score", "valuation_score", "safety_margin",
    "market_cap", "missing_core_inputs", "core_input_coverage", "reason_codes",
    "balance_sheet_as_of", "balance_sheet_form",
    # 2단계에서 추가된 판정 세부
    "hold_category", "hold_category_label", "hold_reasons", "stress_checks",
    "assumption_sensitive",
)


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("screen", "rate-analysis", "ticker-index", "facts-dir", "out"):
        ap.add_argument("--" + name, required=True, type=Path)
    ap.add_argument("--cutoff", required=True, type=dt.date.fromisoformat)
    args = ap.parse_args()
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
        return data.edgar.CompanyFacts(
            ticker, cik, raw["entityName"], payload["facts"]["us-gaap"], payload, status
        ), status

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
            valuation = analysis.get("valuation") or {}
            basis = valuation.get("balance_sheet_basis") or {}
            dcf = valuation.get("dcf") or {}
            verdict = analysis.get("verdict") or {}
            oe = dcf.get("oe") or {}
            cross = dcf.get("cross_check") or {}
            rows.append(
                {key: row.get(key) for key in ROW_KEYS}
                | {
                    "previous_saved_label": market_rows[symbol]["label"],
                    "previous_saved_total_score": market_rows[symbol]["total_score"],
                    "total_debt": basis.get("total_debt"),
                    "market_cap_basis": valuation.get("market_cap_basis"),
                    "market_cap_reason": valuation.get("market_cap_reason"),
                    "dcf_status": dcf.get("status"),
                    "dcf_reason": dcf.get("reason"),
                    "oe_status": oe.get("status"),
                    "oe_5y_average": (dcf.get("cash_flow_inputs") or {}).get("oe_1986_5y_average"),
                    "oe_missing_periods": [p.get("period_end") for p in (oe.get("periods_missing") or [])],
                    "cross_check_status": cross.get("status"),
                    "hold_category_fallback": verdict.get("hold_category"),
                }
            )
        except (KeyError, OSError, TypeError, ValueError) as e:  # pragma: no cover
            failed[symbol] = f"{type(e).__name__}: {e}"

    def count(key):
        return dict(Counter((row.get(key) or "NONE") for row in rows))

    report = {
        "formula_version": config.FORMULA_VERSION,
        "rule_version": getattr(config, "RULE_VERSION", None),
        "cutoff": cutoff,
        "risk_free": risk_free,
        "split_input": "unavailable",
        "inputs": "data/v3/cache/companyfacts (filed<=cutoff) + out/v3_3_screen.json 가격",
        "failed": failed,
        "label_counts": count("label"),
        "previous_label_counts": count("previous_saved_label"),
        "label_changes": dict(Counter(
            f"{row['previous_saved_label']}->{row['label']}"
            for row in rows if row["previous_saved_label"] != row["label"]
        )),
        "hold_category_counts": count("hold_category"),
        "hold_category_fallback_counts": count("hold_category_fallback"),
        "dcf_reason_counts": count("dcf_reason"),
        "oe_status_counts": count("oe_status"),
        "cross_check_counts": count("cross_check_status"),
        "rows": rows,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f'{len(rows)} rows; {report["label_counts"]}; {len(failed)} failures')
    print(f'hold_category: {report["hold_category_counts"]} / dcf_reason: {report["dcf_reason_counts"]}')
    print(f'oe_status: {report["oe_status_counts"]} / cross_check: {report["cross_check_counts"]}')
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
