"""Pure, offline functions over a filing bundle.

Nothing in this module touches the network.  Everything the engine decides is
derived from (bundle, as_of).  That is what makes the no-look-ahead property
testable: adding a filing to the bundle can never change an earlier as_of.
"""
from __future__ import annotations

import datetime as dt
from typing import Any

from . import config


# ---------------------------------------------------------------------------
# time helpers
# ---------------------------------------------------------------------------
def parse_instant(value: str) -> dt.datetime:
    """Parse an ISO 8601 timestamp that must carry a timezone."""
    text = value.replace("Z", "+00:00")
    parsed = dt.datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        raise ValueError(f"as_of must carry a timezone: {value!r}")
    return parsed


def parse_accepted(value: str) -> dt.datetime:
    text = (value or "").replace("Z", "+00:00")
    parsed = dt.datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        # A filing date without a clock time: treat the whole day as unknown and
        # push availability to the next day (conservative rule from the brief).
        parsed = parsed.replace(tzinfo=dt.timezone.utc) + dt.timedelta(days=1)
    return parsed


def _date(text: str) -> dt.date:
    return dt.date.fromisoformat(text)


# ---------------------------------------------------------------------------
# bundle access
# ---------------------------------------------------------------------------
def company_entry(bundle: dict[str, Any], ticker: str) -> dict[str, Any]:
    try:
        return bundle["companies"][ticker]
    except KeyError as exc:
        raise KeyError(f"{ticker} not in bundle") from exc


def filing_key(filing: dict[str, Any]) -> str:
    return f"{filing.get('accession')}|{filing.get('accepted_at')}|{filing.get('period_of_report')}"


def dedupe_filings(filings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collapse repeated ingestion of the same accession (test ④)."""
    seen: dict[str, dict[str, Any]] = {}
    for entry in sorted(filings, key=filing_key):
        meta = entry.get("filing", entry)
        acc = meta.get("accession")
        if acc in seen:
            continue
        seen[acc] = entry
    return [seen[k] for k in sorted(seen)]


def select_filing(company: dict[str, Any], as_of: dt.datetime) -> dict[str, Any]:
    """Latest annual filing ACCEPTED at or before ``as_of`` (no look-ahead)."""
    candidates = []
    for entry in dedupe_filings(company.get("filings", [])):
        meta = entry.get("filing", entry)
        form = meta.get("form", "")
        if form not in config.ACCEPTED_FORMS:
            continue
        accepted = parse_accepted(meta.get("accepted_at") or meta.get("filed_date"))
        if accepted <= as_of:
            candidates.append((accepted, meta.get("period_of_report", ""), meta.get("accession"), entry))
    if not candidates:
        raise LookupError("no annual filing accepted on or before as_of")
    candidates.sort(key=lambda c: (c[0], c[1], c[2] or ""))
    return candidates[-1][3]


# ---------------------------------------------------------------------------
# periods
# ---------------------------------------------------------------------------
def fiscal_label(end: dt.date) -> str:
    """Company-style fiscal label for a January/February fiscal year end.

    Both companies end their fiscal year in late January / early February and
    name the year after the calendar year that it started, i.e. the year ending
    2023-01-29 is "fiscal 2022".  Anything else falls back to the end year.
    """
    return f"FY{end.year - 1}" if end.month <= 2 else f"FY{end.year}"


def fiscal_years(entry: dict[str, Any]) -> list[dict[str, Any]]:
    """Fiscal years present in one filing, newest first."""
    facts = entry.get("facts", {})
    periods: dict[tuple[str, str], int] = {}
    for logical in ("revenue", "operating_income", "operating_cash_flow", "net_income"):
        for tag in config.CONCEPTS[logical]:
            for row in facts.get(tag, []):
                start, end = row.get("start"), row.get("end")
                if not start or not end:
                    continue
                days = (_date(end) - _date(start)).days
                if config.FY_MIN_DAYS <= days <= config.FY_MAX_DAYS:
                    periods[(start, end)] = days
    out = []
    for (start, end), days in sorted(periods.items(), key=lambda kv: kv[0][1], reverse=True):
        out.append(
            {
                "period_start": start,
                "period_end": end,
                "days": days,
                "label": fiscal_label(_date(end)),
                "weeks": 53 if days > 364 else 52,
                "is_53_week": days > 364,
            }
        )
    return out


def latest_years(years: list[dict[str, Any]], count: int = config.MIN_HISTORY_YEARS) -> list[dict[str, Any]]:
    return years[:count]


# ---------------------------------------------------------------------------
# fact resolution
# ---------------------------------------------------------------------------
def _scale(unit: str) -> float:
    return config.UNIT_SCALE.get(unit, 1.0)


_INCOME_STATEMENT_HINTS = ("earnings", "income", "operations")
_CASH_FLOW_HINTS = ("cashflow", "cash flow")


def _statement_score(row: dict[str, Any], logical: str) -> int:
    """Prefer the line the consolidated statement reports (not an EPS note)."""
    stmt = str(row.get("statement") or "").lower().replace(" ", "")
    label = str(row.get("label") or "").lower()
    score = 0
    if logical in ("revenue", "operating_income", "net_income", "pretax_income",
                   "income_tax", "diluted_shares"):
        if any(h.replace(" ", "") in stmt for h in _INCOME_STATEMENT_HINTS):
            score += 5
    if logical in ("operating_cash_flow", "capex"):
        if any(h.replace(" ", "") in stmt for h in _CASH_FLOW_HINTS):
            score += 5
    if logical == "net_income":
        if "allocable" in label:
            score -= 3
    return score


def _decimals(row: dict[str, Any]) -> float:
    value = row.get("decimals")
    try:
        return float(value)
    except (TypeError, ValueError):
        return -99.0


def _pick(rows: list[dict[str, Any]], logical: str = "") -> tuple[dict[str, Any] | None, list[str]]:
    """Choose one fact when duplicates/conflicts exist; report conflicts."""
    notes: list[str] = []
    if not rows:
        return None, notes
    uniq = {(r["value"], r.get("context_ref"), r.get("unit")) for r in rows}
    if len(uniq) > 1:
        notes.append(
            "같은 기간에 값이 다른 사실이 중복 태깅됨: "
            + ", ".join(sorted({f"{r['value']:,.0f}" for r in rows}))
            + " → 재무제표 본문 표시값을 우선 채택"
        )
    rows = sorted(
        rows,
        key=lambda r: (-_statement_score(r, logical), -_decimals(r), str(r.get("fact_id"))),
    )
    return rows[0], notes


def resolve_duration(facts: dict[str, list[dict[str, Any]]], logical: str, start: str, end: str):
    """First concept in the fallback list that has an annual fact for the period."""
    for tag in config.CONCEPTS[logical]:
        rows = [r for r in facts.get(tag, []) if r.get("start") == start and r.get("end") == end]
        if rows:
            row, notes = _pick(rows, logical)
            return tag, row, notes
    return None, None, []


def resolve_instant(facts: dict[str, list[dict[str, Any]]], logical: str, instant: str):
    for tag in config.CONCEPTS[logical]:
        rows = [r for r in facts.get(tag, []) if r.get("instant") == instant or r.get("end") == instant]
        if rows:
            row, notes = _pick(rows, logical)
            return tag, row, notes
    return None, None, []


def fact_value(row: dict[str, Any]) -> float:
    return float(row["value"]) * _scale(row.get("unit", "USD"))


def input_ref(tag: str, row: dict[str, Any] | None, logical: str, period: dict[str, Any] | None = None) -> dict[str, Any]:
    """Traceable evidence for one input: tag, period, value, and where it lives."""
    if row is None:
        return {"input_id": logical, "tag": None, "value": None, "reason": "해당 기간의 사실을 찾지 못함"}
    out = {
        "input_id": logical,
        "tag": tag,
        "value": fact_value(row),
        "value_as_reported": float(row["value"]),
        "unit": row.get("unit"),
        "unit_ref_raw": row.get("unit_ref_raw"),
        "context_ref": row.get("context_ref"),
        "fact_id": row.get("fact_id"),
        "statement": row.get("statement"),
        "label": row.get("label"),
        "decimals": row.get("decimals"),
    }
    if period is not None:
        out["period_start"] = period.get("period_start")
        out["period_end"] = period.get("period_end")
    elif row.get("instant") or row.get("end"):
        out["instant"] = row.get("instant") or row.get("end")
    return out
