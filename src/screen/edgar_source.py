"""SEC EDGAR acquisition layer.

Two responsibilities:

1. Discover 10-K filings for a company (metadata: accession, filing date,
   acceptance instant, primary document URL) with *edgartools*.
2. Extract the undimensioned US-GAAP facts we need from the filing's own XBRL
   instance and write them into a normalized bundle file.

The bundle is the only input the calculation layer ever sees, which keeps the
calculation reproducible offline and testable with synthetic input.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from . import config


class EdgarIdentityMissing(RuntimeError):
    """Raised instead of inventing a contact address for the SEC User-Agent."""


class FilingFetchError(RuntimeError):
    pass


def identity() -> str:
    """SEC-required User-Agent identifying the requester.

    The value comes from the environment only.  No example address is ever
    substituted, because SEC treats a made-up contact as an invalid request.
    """
    value = os.environ.get(config.USER_AGENT_ENV, "").strip()
    if not value:
        raise EdgarIdentityMissing(
            f"{config.USER_AGENT_ENV} is not set. "
            f'Example: export {config.USER_AGENT_ENV}="Junseo Team <mailto>"'
        )
    return value


# ---------------------------------------------------------------------------
# unit normalization
# ---------------------------------------------------------------------------
_UNIT_MAP = {
    "usd": "USD",
    "usdollar": "USD",
    "USD": "USD",
    "usdthousands": "USD_thousands",
    "usdmillions": "USD_millions",
    "shares": "shares",
    "share": "shares",
    "sharesmillions": "shares_millions",
    "usdpershare": "USD/shares",
    "usdshare": "USD/shares",
    "pure": "pure",
}


def normalize_unit(unit_ref: str | None, currency: str | None = None) -> str:
    if unit_ref is None or not isinstance(unit_ref, str) or unit_ref != unit_ref:
        return "USD" if str(currency).upper() == "USD" else "UNKNOWN"
    key = unit_ref.replace("_", "").replace("-", "").replace("/", "").lower()
    if key in _UNIT_MAP:
        return _UNIT_MAP[key]
    # e.g. "usd/shares" -> usdshares
    if "pershare" in key or "shares" in key and "usd" in key:
        return "USD/shares"
    if currency is not None and str(currency).upper() == "USD":
        return "USD"
    return unit_ref


@dataclass
class FilingMeta:
    ticker: str
    cik: int
    accession: str
    form: str
    filed_date: str
    accepted_at: str
    period_of_report: str
    filing_url: str
    primary_document: str
    primary_document_url: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "ticker": self.ticker,
            "cik": self.cik,
            "accession": self.accession,
            "form": self.form,
            "filed_date": self.filed_date,
            "accepted_at": self.accepted_at,
            "period_of_report": self.period_of_report,
            "filing_url": self.filing_url,
            "primary_document": self.primary_document,
            "primary_document_url": self.primary_document_url,
            "source": "SEC EDGAR (edgartools metadata)",
        }


# ---------------------------------------------------------------------------
# discovery
# ---------------------------------------------------------------------------
def _client_company(ticker_or_cik: str | int):
    from edgar import Company, set_identity  # imported lazily: offline mode needs no network lib

    set_identity(identity())
    return Company(str(ticker_or_cik))


def list_ten_k(ticker: str, cik: int, since: str, attempts: int = 3) -> list[FilingMeta]:
    """10-K / 10-K/A filings with period-of-report on or after ``since``."""
    last: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            company = _client_company(cik)
            filings = company.get_filings(form=list(config.ACCEPTED_FORMS))
            out: list[FilingMeta] = []
            for f in filings:
                period = str(getattr(f, "period_of_report", "") or "")
                if period and period < since:
                    continue
                acc = f.accession_no
                base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/"
                doc = getattr(f, "primary_document", "") or ""
                accepted = f.accepted_at
                out.append(
                    FilingMeta(
                        ticker=ticker,
                        cik=cik,
                        accession=acc,
                        form=f.form,
                        filed_date=str(f.filing_date),
                        accepted_at=accepted.isoformat() if hasattr(accepted, "isoformat") else str(accepted),
                        period_of_report=period,
                        filing_url=f.homepage_url,
                        primary_document=doc,
                        primary_document_url=base + doc if doc else f.homepage_url,
                    )
                )
            out.sort(key=lambda m: (m.period_of_report, m.accepted_at))
            return out
        except Exception as exc:  # network, rate-limit, or SEC outage
            last = exc
            time.sleep(min(2 ** attempt, 10))
    raise FilingFetchError(f"{ticker}: filing list failed after {attempts} attempts: {last}")


# ---------------------------------------------------------------------------
# fact extraction from one filing
# ---------------------------------------------------------------------------
def _fact_rows(df, tag: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen: set[tuple] = set()
    for rec in df.to_dict("records"):
        if rec.get("is_dimensioned"):
            continue  # consolidated (company-wide) facts only
        if rec.get("is_nil"):
            continue
        numeric = rec.get("numeric_value")
        if numeric is None:
            numeric = rec.get("value")
        try:
            numeric = float(numeric)
        except (TypeError, ValueError):
            continue
        dedupe_key = (tag, rec.get("period_start"), rec.get("period_end"),
                      rec.get("period_instant"), numeric, rec.get("fact_id"))
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        rows.append(
            {
                "tag": tag,
                "start": str(rec.get("period_start")) if rec.get("period_start") else None,
                "end": str(rec.get("period_end")) if rec.get("period_end") else None,
                "instant": str(rec.get("period_instant")) if rec.get("period_instant") else None,
                "value": numeric,
                "unit": normalize_unit(rec.get("unit_ref"), rec.get("currency")),
                "unit_ref_raw": rec.get("unit_ref"),
                "decimals": rec.get("decimals"),
                "context_ref": rec.get("context_ref"),
                "fact_id": rec.get("fact_id"),
                "statement": rec.get("statement_name"),
                "label": rec.get("label"),
            }
        )
    return rows


_STATEMENTS = (
    ("balance_sheet", "balance_sheet"),
    ("income_statement", "income_statement"),
    ("cash_flow_statement", "cash_flow_statement"),
)


def _extract_statements(xb) -> dict[str, Any]:
    """Values as the filing presents them (subtotal lines, no breakdowns).

    The same US-GAAP concept can be tagged on several balance-sheet lines
    (e.g. current vs non-current long-term debt), so line-level statements are
    the reliable source for balance-sheet levels used by the supplementary ROIC.
    """
    import re
    out: dict[str, Any] = {}
    for key, accessor in _STATEMENTS:
        try:
            stmt = getattr(xb.statements, accessor)()
            df = stmt.to_dataframe()
        except Exception:
            continue
        period_cols = [str(c) for c in df.columns if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(c))]
        rows = []
        for rec in df.to_dict("records"):
            if rec.get("abstract") is True:
                continue
            if rec.get("is_breakdown") is True:
                continue
            if rec.get("dimension") is True:
                continue
            values = {}
            for col in period_cols:
                v = rec.get(col)
                if isinstance(v, (int, float)) and v == v:
                    values[col] = float(v)
            if not values:
                continue
            rows.append({
                "concept": str(rec.get("concept", "")).replace("us-gaap_", "").replace("us-gaap:", ""),
                "label": rec.get("label"),
                "level": rec.get("level"),
                "values": values,
            })
        out[key] = {"period_columns": period_cols, "rows": rows}
    return out


def extract_filing(ticker: str, meta: FilingMeta, cache_dir: Path | None = None) -> dict[str, Any]:
    """Parse one filing's XBRL and return the raw fact set for our concepts."""
    if cache_dir is not None:
        cached = cache_dir / f"{meta.accession}.v3.json"
        if cached.exists():
            return json.loads(cached.read_text(encoding="utf-8"))

    from edgar import Company, set_identity

    set_identity(identity())
    company = Company(str(meta.cik))
    filing = company.get_filings(form=meta.form, accession_number=meta.accession).latest()
    if filing is None:
        raise FilingFetchError(f"{ticker}: accession {meta.accession} not found")
    xb = filing.xbrl()
    if xb is None:
        raise FilingFetchError(f"{ticker}: no XBRL for {meta.accession}")

    facts: dict[str, list[dict[str, Any]]] = {}
    for logical, tags in config.CONCEPTS.items():
        for tag in tags:
            try:
                df = xb.facts.get_facts_by_concept(f"us-gaap:{tag}")
            except Exception:
                continue
            if df is None or len(df) == 0:
                continue
            rows = _fact_rows(df, tag)
            if rows:
                facts[tag] = rows
    payload = {
        "filing": meta.as_dict(),
        "facts": facts,
        "statements": _extract_statements(xb),
        "extraction": {
            "library": "edgartools",
            "api": "Filing.xbrl().facts.get_facts_by_concept",
            "dimensioned_facts_excluded": True,
        },
    }
    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        (cache_dir / f"{meta.accession}.v3.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
        )
    return payload


def build_bundle(
    companies: Iterable[config.Company],
    since: str,
    bundle_path: Path,
    cache_dir: Path | None = None,
    max_filings: int | None = None,
    log=print,
) -> dict[str, Any]:
    """Discover filings and extract facts, writing one bundle JSON."""
    bundle: dict[str, Any] = {
        "bundle_version": "1.0.0",
        "generated_from": "SEC EDGAR filing XBRL via edgartools",
        "user_agent_env": config.USER_AGENT_ENV,
        "access_notes": {
            "rate_limit": "SEC: 최대 10 req/s, 요청마다 식별 가능한 User-Agent",
            "retry": "filings 목록·파일 파싱 실패 시 지수 백오프 최대 3회",
            "redistribution": "SEC 공시 원문과 XBRL 사실값은 미국 정부 공개 기록이다.",
        },
        "companies": {},
    }
    for company in companies:
        log(f"[bundle] {company.ticker}: 10-K 목록 조회 (period >= {since})")
        metas = list_ten_k(company.ticker, company.cik, since=since)
        if max_filings:
            metas = metas[:max_filings]
        log(f"[bundle] {company.ticker}: {len(metas)} filings -> {[m.accession for m in metas]}")
        entries = []
        for meta in metas:
            log(f"[bundle] {company.ticker} {meta.accession} ({meta.period_of_report}) 파싱")
            entries.append(extract_filing(company.ticker, meta, cache_dir=cache_dir))
        bundle["companies"][company.ticker] = {
            "ticker": company.ticker,
            "cik": company.cik,
            "name": company.name,
            "fiscal_year_end_note": company.fiscal_year_end_note,
            "filings": entries,
        }
    bundle_path.parent.mkdir(parents=True, exist_ok=True)
    bundle_path.write_text(json.dumps(bundle, ensure_ascii=False, indent=1), encoding="utf-8")
    return bundle
