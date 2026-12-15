"""Synthetic filing bundles for the unit tests.

Every number here is invented.  Tests must never be confused with the
empirical replay of the real filings, which lives in
``tests/test_empirical_replay.py`` and the shipped bundle.
"""
from __future__ import annotations

SYMBOL = "SYN"
CIK = 999999

PERIODS = {
    "FY1": ("2020-02-01", "2021-01-31"),
    "FY2": ("2021-02-01", "2022-01-30"),
    "FY3": ("2022-01-31", "2023-01-29"),
    "FY4": ("2023-01-30", "2024-01-28"),
    # 53-week year (370 days): lets the tests exercise the 53-week flag.
    "FY5": ("2024-01-29", "2025-02-02"),
}

REVENUE = "RevenueFromContractWithCustomerExcludingAssessedTax"
OP_INCOME = "OperatingIncomeLoss"
OCF = "NetCashProvidedByUsedInOperatingActivities"
CAPEX = "PaymentsToAcquirePropertyPlantAndEquipment"
SHARES = "WeightedAverageNumberOfDilutedSharesOutstanding"
NET_INCOME = "NetIncomeLoss"

BASE = {
    REVENUE: {"FY1": 100e9, "FY2": 110e9, "FY3": 120e9, "FY4": 130e9},
    OP_INCOME: {"FY1": 10e9, "FY2": 12e9, "FY3": 14e9, "FY4": 16e9},
    OCF: {"FY1": 12e9, "FY2": 15e9, "FY3": 18e9, "FY4": 21e9},
    CAPEX: {"FY1": 2e9, "FY2": 2e9, "FY3": 2e9, "FY4": 2e9},
    SHARES: {"FY1": 100e6, "FY2": 100e6, "FY3": 100e6, "FY4": 100e6},
    NET_INCOME: {"FY1": 8e9, "FY2": 9e9, "FY3": 10e9, "FY4": 11e9},
}


def _fact(tag, start, end, value, unit):
    return {
        "tag": tag,
        "start": start,
        "end": end,
        "instant": None,
        "value": float(value),
        "unit": unit,
        "unit_ref_raw": "usd" if unit == "USD" else unit,
        "decimals": "-6",
        "context_ref": f"ctx_{start}_{end}",
        "fact_id": f"f_{tag}_{end}",
        "statement": "Synthetic",
        "label": tag,
    }


def fiscal_years(data: dict) -> list[str]:
    years = set()
    for per_year in data.values():
        years.update(per_year)
    return sorted(years)


def filing(accession: str, accepted_at: str, period_of_report: str, data: dict,
           symbol: str = SYMBOL, cik: int = CIK, form: str = "10-K") -> dict:
    facts: dict[str, list[dict]] = {}
    for tag, per_year in data.items():
        for label, value in per_year.items():
            start, end = PERIODS[label]
            unit = "shares" if tag == SHARES else "USD"
            if isinstance(value, tuple):        # (value, unit) override
                value, unit = value
            facts.setdefault(tag, []).append(_fact(tag, start, end, value, unit))
    meta = {
        "ticker": symbol,
        "cik": cik,
        "accession": accession,
        "form": form,
        "filed_date": accepted_at[:10],
        "accepted_at": accepted_at,
        "period_of_report": period_of_report,
        "filing_url": f"https://example.invalid/{accession}",
        "primary_document": "doc.htm",
        "primary_document_url": f"https://example.invalid/{accession}/doc.htm",
        "source": "synthetic",
    }
    return {"filing": meta, "facts": facts}


def a_filing(data: dict | None = None, **kwargs) -> dict:
    """10-K filed 2023-03-15 covering FY1..FY3 (usable at A)."""
    data = BASE if data is None else data
    return filing("SYN-23-000001", "2023-03-15T16:00:00-04:00", PERIODS["FY3"][1],
                  {k: {y: v for y, v in d.items() if y in ("FY1", "FY2", "FY3")}
                   for k, d in data.items()}, **kwargs)


def b_filing(data: dict | None = None, **kwargs) -> dict:
    """10-K filed 2024-03-13 covering FY2..FY4 (usable at B)."""
    data = BASE if data is None else data
    return filing("SYN-24-000002", "2024-03-13T16:00:00-04:00", PERIODS["FY4"][1],
                  {k: {y: v for y, v in d.items() if y in ("FY2", "FY3", "FY4")}
                   for k, d in data.items()}, **kwargs)


def bundle(*filings: dict, symbol: str = SYMBOL) -> dict:
    return {
        "bundle_version": "1.0.0",
        "companies": {
            symbol: {
                "ticker": symbol,
                "cik": filings[0]["filing"]["cik"] if filings else CIK,
                "name": "Synthetic Corp.",
                "fiscal_year_end_note": "synthetic",
                "filings": list(filings),
            }
        },
    }


def with_value(data: dict, tag: str, year: str, value) -> dict:
    out = {k: dict(v) for k, v in data.items()}
    out[tag][year] = value
    return out


def drop(data: dict, tag: str) -> dict:
    return {k: dict(v) for k, v in data.items() if k != tag}
