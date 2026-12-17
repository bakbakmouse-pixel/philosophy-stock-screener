#!/usr/bin/env python3
"""2단계 — OE 근거 '회사 일치' 검증 감사 (읽기 전용 · 네트워크 0).

실제 캐시(공개 SEC EDGAR companyfacts)로 **홈디포(HD, CIK 0000354950)** 와
**로우스(LOW, CIK 0000060667)** 를 분석하면서, 가상 유지투자 근거 파일을 여러 형태로 바꿔
`data.build_company_data` → `maintenance.attach_evidence` → `math_engine.analyze` 전 구간이
어떻게 판정하는지 남긴다.

근거 값·접수번호·문구는 **전부 가상**이다(실제 공시 값이 아니다). 회사 식별자(CIK·티커)만 실존 값이다.

실행 예
  cd <체크아웃> && PYTHONPATH=src python3 scripts/audit_stage2_company_identity.py \
    --screen out/v3_3_screen.json --rate-analysis out/v3_3_analyze_HD.json \
    --ticker-index data/v3/cache/company_tickers.json \
    --facts-dir data/v3/cache/companyfacts --cutoff 2026-12-15 \
    --evidence-dir .audit/stage2_company_identity --out .audit/stage2_company_identity.json
"""
import argparse
import datetime as dt
import json
import os
from pathlib import Path

from screener_v3 import config, data, maintenance, math_engine

HD = {"ticker": "HD", "cik": 354950}
LOW = {"ticker": "LOW", "cik": 60667}


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def component(value: float, period: str) -> dict:
    filed = (dt.date.fromisoformat(period) + dt.timedelta(days=60)).isoformat()
    return {
        "value": value,
        "source": "AUDIT_FIXTURE — 가상 유지투자 근거(실제 공시 아님)",
        "form": "10-K",
        "accn": "0000354950-25-999999",
        "filed": filed,
        "unit": "USD",
        "period_end": period,
    }


def record(period: str, **identity) -> dict:
    return {
        "period_end": period,
        "form": "10-K",
        "filed": (dt.date.fromisoformat(period) + dt.timedelta(days=60)).isoformat(),
        "accn": "0000354950-25-999999",
        **identity,
        "maintenance_capex": component(1.2e9, period),
        "maintenance_working_capital": component(0.0, period),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("screen", "rate-analysis", "ticker-index", "facts-dir"):
        ap.add_argument("--" + name, required=True, type=Path)
    ap.add_argument("--cutoff", required=True, type=dt.date.fromisoformat)
    ap.add_argument("--evidence-dir", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()
    cutoff = args.cutoff.isoformat()

    saved = read(args.screen)
    market_rows = {row["ticker"]: row for row in saved["rows"]}
    reference = read(args.rate_analysis)
    risk_free = reference["valuation"]["risk_free_10y"]
    roster = {item["ticker"]: item for item in read(args.ticker_index).values()}

    def facts(ticker, **kwargs):
        target = ticker.upper()
        cik = int(roster[target]["cik_str"])
        status = {"api_status": "cached", "source": "local SEC Company Facts"}
        raw = read(args.facts_dir / f"CIK{cik:010d}.json")
        payload, _ = data.edgar.filter_companyfacts_by_filed(raw, cutoff)
        from screener_v3.edgar import CompanyFacts
        return CompanyFacts(target, cik, raw["entityName"], payload["facts"]["us-gaap"], payload,
                            status), status

    data.edgar.load_company_facts = facts
    data.market.fetch_price = lambda symbol, **kw: {
        "price": market_rows[symbol.upper()]["price"], "quote_date": cutoff,
        "api_status": "cached", "source": "frozen scan", "currency": "USD",
    }
    data.market.fetch_risk_free = lambda **kw: {
        "value": risk_free, "date": cutoff, "api_status": "cached", "source": "frozen analysis",
    }
    data.market.fetch_splits = lambda *a, **kw: {
        "splits": [], "api_status": "unavailable", "error": "No frozen split data",
    }

    args.evidence_dir.mkdir(parents=True, exist_ok=True)

    def run(company: dict, evidence_path: str | None):
        os.environ[config.MAINTENANCE_EVIDENCE_ENV] = evidence_path or str(
            args.evidence_dir / "__none__.json")
        bundle = data.build_company_data(company["ticker"], as_of=cutoff, include_market=True)
        analysis = math_engine.analyze(bundle)
        dcf = analysis["valuation"]["dcf"]
        oe_summary = (analysis["financials"].get("oe_evidence") or {})
        years = analysis["financials"]["derived"]
        return {
            "ticker": company["ticker"],
            "cik": analysis.get("cik"),
            "evidence_file": oe_summary.get("evidence_file"),
            "evidence_company": oe_summary.get("company"),
            "rejection_counts": oe_summary.get("rejection_counts"),
            "records_used": oe_summary.get("records_used"),
            "records_rejected": oe_summary.get("records_rejected"),
            "oe_evidence_status": oe_summary.get("status"),
            "years_with_maintenance_capex": sum(1 for row in years
                                                if row.get("maintenance_capex") is not None),
            "dcf_status": dcf.get("status"),
            "dcf_reason": dcf.get("reason"),
            "oe_status": (dcf.get("oe") or {}).get("status"),
            "oe_5y_average": (dcf.get("cash_flow_inputs") or {}).get("oe_1986_5y_average"),
            "label": (analysis.get("verdict") or {}).get("label"),
            "hold_category": (analysis.get("verdict") or {}).get("hold_category"),
        }

    # 근거 없는 기준선 — HD 의 회계연도 말을 얻고, OE 가 N/A 인지 확인한다.
    base = data.build_company_data(HD["ticker"], as_of=cutoff, include_market=True)
    periods = [row["period_end"] for row in math_engine.analyze(base)["financials"]["derived"]]
    result = {"cutoff": cutoff, "rule_version": config.RULE_VERSION,
              "periods": periods, "note": "근거 값은 가상, 회사 식별자(CIK·티커)만 실존",
              "variants": {}}

    def write_evidence(name: str, payload) -> str:
        path = args.evidence_dir / f"{name}.json"
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return str(path)

    result["variants"]["no_evidence_hd"] = run(HD, None)

    with_identity = {period: {"cik": f"{HD['cik']:010d}", "ticker": "HD"} for period in periods}
    good = {"HD": [record(period, **with_identity[period]) for period in periods]}
    good_path = write_evidence("hd_keyed_with_cik", good)
    result["variants"]["hd_file_hd_analysis"] = run(HD, good_path)
    result["variants"]["hd_file_low_analysis"] = run(LOW, good_path)

    flat = [record(period, **with_identity[period]) for period in periods]
    flat_path = write_evidence("top_level_list", flat)
    result["variants"]["top_level_list_hd_analysis"] = run(HD, flat_path)

    records_only = {"records": [record(period, **with_identity[period]) for period in periods]}
    records_path = write_evidence("records_only", records_only)
    result["variants"]["records_only_hd_analysis"] = run(HD, records_path)

    wrong_cik = {"HD": [record(period, cik=f"{LOW['cik']:010d}", ticker="HD")
                        for period in periods]}
    wrong_cik_path = write_evidence("hd_key_record_low_cik", wrong_cik)
    result["variants"]["hd_key_record_low_cik"] = run(HD, wrong_cik_path)

    wrong_ticker = {f"{HD['cik']:010d}": [record(period, ticker="LOW") for period in periods]}
    wrong_ticker_path = write_evidence("cik_key_record_low_ticker", wrong_ticker)
    result["variants"]["cik_key_record_low_ticker"] = run(HD, wrong_ticker_path)

    os.environ.pop(config.MAINTENANCE_EVIDENCE_ENV, None)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    for name, block in result["variants"].items():
        print(f'{name:32s} evidence={block["oe_evidence_status"]!s:8s} '
              f'matched={(block["evidence_file"] or {}).get("matched_key")!s:18s} '
              f'records_used={block["records_used"]!s:4s} '
              f'oe={block["oe_status"]!s:10s} dcf={block["dcf_reason"]!s:14s} '
              f'label={block["label"]} rejections={block["rejection_counts"]}')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
