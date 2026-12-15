"""Replay A and B from a bundle and assemble the JSON documents."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

from . import config, facts as F, metrics as M, rules
from .outcome import load_outcomes


def _company_doc(
    bundle: dict[str, Any],
    ticker: str,
    obs: config.ObservationDate,
    outcomes: dict[str, Any] | None,
) -> dict[str, Any]:
    company = F.company_entry(bundle, ticker)
    as_of = F.parse_instant(obs.as_of)
    entry = F.select_filing(company, as_of)
    filing = entry.get("filing", entry)
    years = F.latest_years(F.fiscal_years(entry), config.MIN_HISTORY_YEARS)
    if not years:
        raise LookupError(f"{ticker}: no fiscal year found in {filing.get('accession')}")

    records = M.compute_company_metrics(company, entry, years, obs.as_of, obs.label)
    verdict = rules.judge(records)
    for rec in records:
        rec["screen_status"] = verdict["screen_status"]

    # Private helper keys must not leak into the JSON output.
    clean_records = [{k: v for k, v in r.items() if not k.startswith("_")} for r in records]

    latest = years[0]
    excluded = [
        {
            "accession": m.get("accession"),
            "form": m.get("form"),
            "accepted_at": m.get("accepted_at"),
            "reason": "as_of 이후 접수되어 사용하지 않음",
        }
        for m in _future_filings(company, as_of)
    ]

    doc = {
        "schema_version": config.SCHEMA_VERSION,
        "symbol": company["ticker"],
        "company_name": company.get("name"),
        "cik": company.get("cik"),
        "as_of": obs.as_of,
        "as_of_label": obs.label,
        "trading_date": obs.trading_date,
        "as_of_note": obs.note,
        "fiscal_period": {
            "latest_label": latest["label"],
            "latest_period_start": latest["period_start"],
            "latest_period_end": latest["period_end"],
            "latest_days": latest["days"],
            "latest_is_53_week": latest["is_53_week"],
            "history": [
                {
                    "label": y["label"],
                    "period_start": y["period_start"],
                    "period_end": y["period_end"],
                    "days": y["days"],
                }
                for y in reversed(years)
            ],
            "fiscal_year_end_note": company.get("fiscal_year_end_note"),
        },
        "accession": filing.get("accession"),
        "filing_url": filing.get("filing_url"),
        "primary_document_url": filing.get("primary_document_url"),
        "accepted_at": filing.get("accepted_at"),
        "filed_date": filing.get("filed_date"),
        "form": filing.get("form"),
        "screen_status": verdict["screen_status"],
        "screen": verdict,
        "reasons": verdict["reasons"],
        "evidence_refs": [
            {
                "type": "sec_filing",
                "accession": filing.get("accession"),
                "url": filing.get("filing_url"),
                "primary_document_url": filing.get("primary_document_url"),
                "form": filing.get("form"),
                "accepted_at": filing.get("accepted_at"),
                "period_of_report": filing.get("period_of_report"),
            },
            {
                "type": "metric_inputs",
                "note": "각 지표 레코드의 inputs/evidence_refs에 태그·기간·fact_id·context_ref가 있다",
                "metric_ids": [r["metric_id"] for r in clean_records],
            },
        ],
        "limitations": list(config.LIMITATION_STANDING)
        + [
            f"{obs.label} 시점 사용 공시: {filing.get('form')} {filing.get('accession')} "
            f"(accepted {filing.get('accepted_at')}, period {filing.get('period_of_report')})",
            "기업 연결(consolidated) 수치만 사용했고 사업부 수치와 섞지 않았다.",
        ],
        "metrics": clean_records,
        "excluded_filings": excluded,
        "outcome": None,
    }
    if outcomes and company["ticker"] in outcomes:
        doc["outcome"] = outcomes[company["ticker"]]
        doc["limitations"].append(
            "outcome 레코드는 B 판정 고정 이후 별도 파일에서 읽은 것으로 판정 계산에 쓰이지 않는다."
        )
    return doc


def _future_filings(company: dict[str, Any], as_of: dt.datetime) -> list[dict[str, Any]]:
    out = []
    for entry in F.dedupe_filings(company.get("filings", [])):
        meta = entry.get("filing", entry)
        if meta.get("form") not in config.ACCEPTED_FORMS:
            continue
        if F.parse_accepted(meta.get("accepted_at") or meta.get("filed_date")) > as_of:
            out.append(meta)
    return out


def _key_metrics(doc: dict[str, Any]) -> dict[str, Any]:
    def last(metric_id):
        rows = [r for r in doc["metrics"] if r["metric_id"] == metric_id]
        return rows[-1] if rows else None

    margin, fcf, dcf = last("operating_margin"), last("free_cash_flow"), last("diluted_fcf_per_share")
    conv, roic = last("cash_conversion_3y"), last("roic")
    return {
        "fiscal_label": doc["fiscal_period"]["latest_label"],
        "operating_margin": margin["value"] if margin else None,
        "operating_margin_change_pp": (margin or {}).get("change_detail", {}).get("delta_pp")
        if margin and margin.get("change_detail") else None,
        "free_cash_flow": fcf["value"] if fcf else None,
        "diluted_fcf_per_share": dcf["value"] if dcf else None,
        "diluted_fcf_change_usd": (dcf or {}).get("change_detail", {}).get("delta_usd")
        if dcf and dcf.get("change_detail") else None,
        "cash_conversion_3y": conv["value"] if conv else None,
        "roic": roic["value"] if roic else None,
        "roic_status": roic["metric_status"] if roic else None,
    }


def _targets(bundle: dict[str, Any]) -> list[str]:
    """Companies to replay: the frozen sample first, then anything else present."""
    present = list(bundle.get("companies", {}).keys())
    ordered = [c.ticker for c in config.COMPANIES if c.ticker in present]
    return ordered + [t for t in present if t not in ordered]


def build(bundle: dict[str, Any], with_outcomes: bool = False,
          outcome_dir: Path | None = None, log=print) -> dict[str, Any]:
    outcomes = load_outcomes(outcome_dir) if with_outcomes else {}
    docs: list[dict[str, Any]] = []
    for obs in config.OBSERVATION_DATES:
        for ticker in _targets(bundle):
            log(f"[replay] {ticker} @ {obs.label} ({obs.as_of})")
            docs.append(_company_doc(bundle, ticker, obs, outcomes))

    comparison = []
    for ticker in _targets(bundle):
        company = bundle["companies"][ticker]
        by_label = {d["as_of_label"]: d for d in docs if d["symbol"] == ticker}
        a, b = by_label.get("A"), by_label.get("B")
        status_a = a["screen_status"] if a else None
        status_b = b["screen_status"] if b else None
        comparison.append(
            {
                "symbol": ticker,
                "company_name": company.get("name"),
                "status_a": status_a,
                "status_b": status_b,
                **rules.transition(status_a, status_b),
                "a": _key_metrics(a) if a else None,
                "b": _key_metrics(b) if b else None,
            }
        )

    return {
        "schema_version": config.SCHEMA_VERSION,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "scope": {
            "universe": _targets(bundle),
            "industry": "미국 주택개량 소매 (Home Improvement Retail)",
            "observation_dates": [
                {"label": o.label, "trading_date": o.trading_date, "as_of": o.as_of, "note": o.note}
                for o in config.OBSERVATION_DATES
            ],
            "rule_version": config.RULE_VERSION,
            "formula_version": config.FORMULA_VERSION,
            "schema_version": config.SCHEMA_VERSION,
        },
        "documents": docs,
        "comparison": comparison,
        "limitations": list(config.LIMITATION_STANDING),
    }


def write_outputs(result: dict[str, Any], out_dir: Path) -> dict[str, str]:
    from .report import render_markdown, render_html

    out_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, str] = {}

    combined = out_dir / "screen_result.json"
    combined.write_text(json.dumps(_strip_internal(result), ensure_ascii=False, indent=2), encoding="utf-8")
    paths["combined_json"] = str(combined)

    for doc in result["documents"]:
        p = out_dir / f"{doc['symbol']}_{doc['as_of_label']}.json"
        p.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
        paths[f"{doc['symbol']}_{doc['as_of_label']}"] = str(p)

    md = out_dir / "comparison.md"
    md.write_text(render_markdown(result), encoding="utf-8")
    paths["markdown"] = str(md)

    html = out_dir / "comparison.html"
    html.write_text(render_html(result), encoding="utf-8")
    paths["html"] = str(html)

    decisions = _decision_fingerprint(result)
    p = out_dir / "decisions.json"
    p.write_text(json.dumps(decisions, ensure_ascii=False, indent=2), encoding="utf-8")
    paths["decisions"] = str(p)
    return paths


def _strip_internal(obj):
    if isinstance(obj, dict):
        return {k: _strip_internal(v) for k, v in obj.items() if not k.startswith("_")}
    if isinstance(obj, list):
        return [_strip_internal(v) for v in obj]
    return obj


def _decision_fingerprint(result: dict[str, Any]) -> dict[str, Any]:
    """Only the judgement-relevant fields, for equality checks across runs."""
    out = {}
    for doc in result["documents"]:
        key = f"{doc['symbol']}@{doc['as_of_label']}"
        out[key] = {
            "accession": doc["accession"],
            "accepted_at": doc["accepted_at"],
            "fiscal_period": doc["fiscal_period"]["latest_label"],
            "screen_status": doc["screen_status"],
            "metrics": {
                f"{r['metric_id']}@{r['fiscal_period']['label']}": r["value"]
                for r in doc["metrics"]
            },
            "checks": {c["check_id"]: c["passed"] for c in doc["screen"]["checks"]},
        }
    out["_transitions"] = {c["symbol"]: c["transition"] for c in result["comparison"]}
    return out
