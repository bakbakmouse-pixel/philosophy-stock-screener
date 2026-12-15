"""Cross-check the numbers that actually drive a verdict against SEC bulk data.

The bundle is parsed from each filing's own XBRL instance (edgartools).  SEC's
companyfacts endpoint republishes the same facts by accession, so an exact match
on (tag, period, accession, value) corroborates the number independently of the
parser.  We check the inputs that a metric record actually used — not every raw
fact in the filing, which includes note-level variants with different meanings.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _index_companyfacts(payload: dict[str, Any]) -> dict[tuple, float]:
    idx: dict[tuple, float] = {}
    for tag, body in payload.get("facts", {}).get("us-gaap", {}).items():
        for _unit, rows in body.get("units", {}).items():
            for row in rows:
                key = (tag, row.get("start"), row.get("end"), row.get("accn"))
                try:
                    idx[key] = float(row.get("val"))
                except (TypeError, ValueError):
                    continue
    return idx


def cross_check(bundle: dict[str, Any], raw_dir: Path, result: dict[str, Any]) -> dict[str, Any]:
    indices: dict[str, dict[tuple, float]] = {}
    for ticker, company in bundle.get("companies", {}).items():
        path = Path(raw_dir) / f"cf_{int(company['cik']):010d}.json"
        if path.exists():
            indices[ticker] = _index_companyfacts(json.loads(path.read_text(encoding="utf-8")))

    rows: list[dict[str, Any]] = []
    seen: set[tuple] = set()
    for doc in result["documents"]:
        ticker = doc["symbol"]
        idx = indices.get(ticker)
        if idx is None:
            rows.append({"ticker": ticker, "status": "companyfacts_missing"})
            continue
        accn = doc["accession"]
        for metric in doc["metrics"]:
            for item in metric["inputs"]:
                tag = item.get("tag")
                if not tag or item.get("value_as_reported") is None:
                    continue
                start = item.get("period_start")
                end = item.get("period_end") or item.get("instant")
                key_id = (ticker, doc["as_of_label"], tag, start, end)
                if key_id in seen:
                    continue
                seen.add(key_id)
                lookup = (tag, start, end, accn)
                record = {
                    "ticker": ticker,
                    "as_of_label": doc["as_of_label"],
                    "accession": accn,
                    "tag": tag,
                    "period_start": start,
                    "period_end": end,
                    "value_used": item["value_as_reported"],
                }
                if lookup not in idx:
                    record["status"] = "not_found_in_companyfacts"
                    rows.append(record)
                elif abs(idx[lookup] - float(item["value_as_reported"])) <= 1e-6:
                    record["status"] = "matched"
                    rows.append(record)
                else:
                    record["status"] = "mismatched"
                    record["value_companyfacts"] = idx[lookup]
                    rows.append(record)

    matched = sum(1 for r in rows if r.get("status") == "matched")
    mismatched = [r for r in rows if r.get("status") == "mismatched"]
    not_found = [r for r in rows if r.get("status") == "not_found_in_companyfacts"]
    by_tag: dict[str, int] = {}
    for r in rows:
        if r.get("status") == "matched":
            by_tag[r["tag"]] = by_tag.get(r["tag"], 0) + 1
    annual = [r for r in rows if r.get("period_start")]      # duration (income/cash flow) items
    return {
        "checked_unique_inputs": matched + len(mismatched) + len(not_found),
        "matched": matched,
        "mismatched": len(mismatched),
        "not_found": len(not_found),
        "annual_duration_inputs_checked": len(annual),
        "annual_duration_inputs_matched": sum(1 for r in annual if r.get("status") == "matched"),
        "matched_by_tag": dict(sorted(by_tag.items())),
        "mismatch_detail": mismatched,
        "not_found_detail": not_found,
        "rows": rows,
    }
