"""v3 테스트용 **가상** 데이터 생성기.

여기 숫자는 전부 테스트를 위해 만든 것이며 실제 기업 데이터가 아니다.
실증 결과(scripts/run_batch_screen.py 출력, out/v3_*.json)와 절대 섞지 않는다.
"""
from __future__ import annotations

import copy
import datetime as dt
from typing import Any


def year(period_end: str, *, revenue=100e9, gross_profit=45e9, operating_income=20e9,
         net_income=15e9, ocf=18e9, capex=3e9, total_assets=120e9, equity=60e9,
         cash=10e9, debt_noncurrent=20e9, debt_current=1e9, short_debt=None,
         shares=1e9, dividends=2e9, buybacks=1e9, pretax=19e9, tax=4e9,
         depreciation: float | None = None, filed: str | None = None) -> dict[str, Any]:
    record = {
        "period_end": period_end,
        "revenue": revenue,
        "gross_profit": gross_profit,
        "operating_income": operating_income,
        "net_income": net_income,
        "ocf": ocf,
        "capex": capex,
        "total_assets": total_assets,
        "equity": equity,
        "cash": cash,
        "long_term_debt_noncurrent": debt_noncurrent,
        "long_term_debt_current": debt_current,
        "short_term_debt": short_debt,
        "diluted_shares": shares,
        "dividends": dividends,
        "buybacks": buybacks,
        "pretax_income": pretax,
        "depreciation": capex if depreciation is None else depreciation,
        # 1986 OE 입력: 유지 CapEx·유지 운전자본은 '출처·기간이 있는 근거'로만 인정된다.
        # 여기 값은 전부 가상이며, 근거 문구도 TEST_FIXTURE 임을 밝힌다.
        "maintenance_capex": capex,
        "maintenance_working_capital": 0.0,
        "maintenance_evidence": {
            "status": "complete",
            "period_end": period_end,
            "rejected": [],
            "concept_candidates": 0,
            "components": {
                "maintenance_capex": {
                    "status": "ok", "value": capex,
                    "source": "TEST_FIXTURE — 가상 공시 근거(실제 공시 아님)",
                    "form": "10-K", "accn": "0000000000-00-000000",
                    "filed": filed or "2026-02-01", "period_end": period_end, "unit": "USD",
                },
                "maintenance_working_capital": {
                    "status": "ok", "value": 0.0,
                    "source": "TEST_FIXTURE — 가상 공시 근거(실제 공시 아님)",
                    "form": "10-K", "accn": "0000000000-00-000000",
                    "filed": filed or "2026-02-01", "period_end": period_end, "unit": "USD",
                },
            },
        },
        "tax_expense": tax,
        "source": "TEST_FIXTURE",
    }
    if debt_noncurrent is None and debt_current is None:
        record["long_term_debt"] = None
    else:
        record["long_term_debt"] = (debt_noncurrent or 0.0) + (debt_current or 0.0)
    if filed:
        for name in ("revenue", "net_income", "capex", "diluted_shares"):
            record[f"{name}__filed"] = filed
    return record


def years(n: int = 10, *, start_year: int = 2017, end_month_day: str = "12-31",
          growth: float = 0.05, **constant_overrides) -> list[dict[str, Any]]:
    """연 5% 성장하는 가상 기업의 n개 회계연도.

    ``constant_overrides`` 는 모든 연도에 같은 값으로 덮어쓸 필드(예: debt_noncurrent).
    """
    out = []
    for i in range(n):
        y = start_year + i
        scale = (1 + growth) ** i
        row = year(f"{y}-{end_month_day}",
                   revenue=100e9 * scale, gross_profit=45e9 * scale,
                   operating_income=20e9 * scale, net_income=15e9 * scale,
                   ocf=18e9 * scale, capex=3e9 * scale, depreciation=3e9 * scale,
                   total_assets=120e9 * scale, equity=60e9 * scale,
                   cash=10e9 * scale, dividends=2e9 * scale, buybacks=1e9 * scale,
                   pretax=19e9 * scale, tax=4e9 * scale,
                   shares=1e9 / (1.01 ** i), **constant_overrides)
        out.append(row)
    return out


def flows_block(tag: str = "TEST_TAG", status: str = "ok") -> dict[str, Any]:
    return {"tag": tag, "status": status, "annual": [], "ttm": {}, "tag_attempts": []}


def company_bundle(
    years_list: list[dict[str, Any]] | None = None,
    *,
    price: float | None = 100.0,
    shares_used: float | None = 1e9,
    risk_free: float | None = 0.045,
    ttm_override: dict[str, Any] | None = None,
    flows_status: dict[str, str] | None = None,
    latest_bs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """math_engine.analyze() 에 바로 넣을 수 있는 회사 번들."""
    years_list = years_list if years_list is not None else years(10)
    if not years_list:
        return {
            "ticker": "TEST", "cik": 999999, "company_name": "Test Fixture Inc.",
            "status": {"sec_companyfacts": {"api_status": "error", "source": "TEST_FIXTURE",
                                            "source_url": "test://fixture",
                                            "observed_at": "2026-12-15T00:00:00+00:00",
                                            "is_delayed": False, "error": "no data"},
                       "market_price": {"api_status": "skipped"},
                       "risk_free_10y": {"api_status": "skipped"}},
            "financials": {"years": [], "flows": {}, "instants": {}, "ttm": {}, "shares": {}},
            "market": {}, "null_fields": ["financials.years"],
            "error": "no financial data",
        }
    last = years_list[-1]

    def ttm(name: str, value: float | None) -> dict[str, Any]:
        return {"status": "ok" if value is not None else "unavailable", "value": value,
                "period_end": last["period_end"], "method": "latest_fiscal_year",
                "basis_type": "10K_ONLY", "ttm_quarters": [last["period_end"]],
                "tag": f"TEST_{name}"}

    ttm = {
        "revenue": ttm("revenue", last["revenue"]),
        "gross_profit": ttm("gross_profit", last["gross_profit"]),
        "operating_income": ttm("operating_income", last["operating_income"]),
        "net_income": ttm("net_income", last["net_income"]),
        "ocf": ttm("ocf", last["ocf"]),
        "capex": ttm("capex", last["capex"]),
        "dividends": ttm("dividends", last["dividends"]),
        "buybacks": ttm("buybacks", last["buybacks"]),
    }
    if ttm_override:
        ttm.update(ttm_override)

    market_cap = price * shares_used if (price and shares_used) else None
    flows = {name: flows_block(status=(flows_status or {}).get(name, "ok"))
             for name in ("revenue", "gross_profit", "operating_income", "net_income", "ocf",
                          "capex", "dividends", "buybacks", "pretax_income", "tax_expense",
                          "diluted_shares")}

    return {
        "ticker": "TEST",
        "cik": 999999,
        "company_name": "Test Fixture Inc.",
        "status": {
            "sec_companyfacts": {"api_status": "ok", "source": "TEST_FIXTURE",
                                 "source_url": "test://fixture", "observed_at": "2026-12-15T00:00:00+00:00",
                                 "is_delayed": False, "error": None},
            "market_price": {"api_status": "ok" if price is not None else "error",
                             "source": "TEST_FIXTURE", "source_url": "test://price",
                             "observed_at": "2026-12-15T00:00:00+00:00",
                             "as_of": "2026-12-12T21:00:00+00:00",
                             "is_delayed": True, "note": "test", "error": None},
            "risk_free_10y": {"api_status": "ok" if risk_free is not None else "error",
                              "source": "TEST_FIXTURE", "source_url": "test://rf",
                              "observed_at": "2026-12-15T00:00:00+00:00",
                              "as_of": "2026-12-14", "is_delayed": True,
                              "cross_check": None, "warnings": [], "error": None},
        },
        "financials": {
            "years": years_list,
            "flows": flows,
            "instants": {},
            "latest_bs": latest_bs or {"status": "unavailable", "as_of": None},
            "ttm": ttm,
            "shares": {
                "diluted_latest": {"status": "ok", "value": last["diluted_shares"],
                                   "period_end": last["period_end"],
                                   "tag": "TEST_diluted", "form": "10-K", "filed": "2026-02-01"},
                "cover_outstanding": {"status": "ok", "value": last["diluted_shares"],
                                      "period_end": last["period_end"],
                                      "tag": "dei:TEST", "filed": "2026-02-01"},
                "split_adjusted": True,
            },
        },
        "market": {
            "price": price,
            "price_currency": "USD",
            "price_as_of": "2026-12-12T21:00:00+00:00",
            "price_is_delayed": True,
            "price_source": "TEST_FIXTURE",
            "market_cap": market_cap,
            "market_cap_basis": "latest_reported_diluted_shares" if market_cap else None,
            "market_cap_basis_note": "test",
            "shares_used": shares_used,
            "shares_period_end": last["period_end"],
            "shares_basis": {
                "tag": "TEST_diluted", "source": "TEST_FIXTURE", "as_of": last["period_end"],
                "value": shares_used, "basis": "latest_reported_diluted_shares",
                "form": "10-K", "used_for": "market_cap",
                "alternative": {"tag": "dei:TEST", "value": last["diluted_shares"],
                                "as_of": last["period_end"]},
            },
            "risk_free_10y": risk_free,
            "risk_free_basis": "TEST_FIXTURE",
            "risk_free_as_of": "2026-12-14",
            "risk_free_cross_check": None,
        },
        "null_fields": [],
        "error": None,
    }


# ---------------------------------------------------------------------------
# companyfacts 원본(데이터 추출 테스트용)
# ---------------------------------------------------------------------------
def _fact(start: str, end: str, val: float, *, form="10-K", filed="2026-01-01",
          fp="FY", accn="0000000000-26-000001") -> dict[str, Any]:
    return {"start": start, "end": end, "val": val, "form": form, "filed": filed,
            "fp": fp, "fy": 2026, "accn": accn}


def _instant(end: str, val: float, *, form="10-K", filed="2026-01-01") -> dict[str, Any]:
    return {"end": end, "val": val, "form": form, "filed": filed, "fp": "FY", "fy": 2026,
            "accn": "0000000000-26-000002"}


def instant_snapshot_fixture(*, as_of: str, form: str = "10-Q", equity: float | None = 60e9,
                             total_assets: float | None = 120e9, cash: float | None = 10e9,
                             total_debt: float | None = 21e9) -> dict[str, Any]:
    """math_engine 에 넣을 최신 분기 재무상태표 스냅샷(가상)."""
    return {
        "status": "ok", "as_of": as_of, "form": form, "filed": as_of,
        "as_of_basis": f"최신 공시 잔액 ({form})",
        "equity": equity, "total_assets": total_assets, "cash": cash,
        "total_debt": total_debt, "long_term_debt": total_debt, "short_term_debt": None,
        "period_mix": [as_of],
    }


def companyfacts_payload(
    *,
    fiscal_years: int = 5,
    start_year: int = 2021,
    with_10q: bool = True,
    revenue_tag: str = "RevenueFromContractWithCustomerExcludingAssessedTax",
) -> dict[str, Any]:
    """10-K 연차 + (옵션) 최신 10-Q YTD 를 갖춘 최소 companyfacts."""
    usd: dict[str, dict[str, Any]] = {}

    def add(tag: str, rows: list[dict[str, Any]], unit: str = "USD") -> None:
        usd.setdefault(tag, {"label": tag, "units": {}})
        usd[tag]["units"].setdefault(unit, []).extend(rows)

    def filed_after(date_str: str, days: int = 45) -> str:
        """실제 공시처럼 기간 종료 뒤 45일에 제출된 것으로 둔다(as_of 필터 테스트용)."""
        return (dt.date.fromisoformat(date_str) + dt.timedelta(days=days)).isoformat()

    fy_rows = []
    for i in range(fiscal_years):
        y = start_year + i
        start, end = f"{y}-01-01", f"{y}-12-31"
        scale = 1.05 ** i
        fy_rows.append((start, end, scale))
        add(revenue_tag, [_fact(start, end, 100e9 * scale, filed=filed_after(end))])
        add("GrossProfit", [_fact(start, end, 45e9 * scale, filed=filed_after(end))])
        add("OperatingIncomeLoss", [_fact(start, end, 20e9 * scale, filed=filed_after(end))])
        add("NetIncomeLoss", [_fact(start, end, 15e9 * scale, filed=filed_after(end))])
        add("NetCashProvidedByUsedInOperatingActivities", [_fact(start, end, 18e9 * scale, filed=filed_after(end))])
        add("PaymentsToAcquirePropertyPlantAndEquipment", [_fact(start, end, 3e9 * scale, filed=filed_after(end))])
        add("IncomeTaxExpenseBenefit", [_fact(start, end, 4e9 * scale, filed=filed_after(end))])
        add("IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
            [_fact(start, end, 19e9 * scale, filed=filed_after(end))])
        add("WeightedAverageNumberOfDilutedSharesOutstanding",
            [_fact(start, end, 1e9 / (1.01 ** i), filed=filed_after(end))], unit="shares")
        add("Assets", [_instant(end, 120e9 * scale, filed=filed_after(end))])
        add("StockholdersEquity", [_instant(end, 60e9 * scale, filed=filed_after(end))])
        add("CashAndCashEquivalentsAtCarryingValue", [_instant(end, 10e9 * scale, filed=filed_after(end))])
        add("LongTermDebtNoncurrent", [_instant(end, 20e9 * scale, filed=filed_after(end))])
        add("LongTermDebtCurrent", [_instant(end, 1e9 * scale, filed=filed_after(end))])
        add("PaymentsOfDividends", [_fact(start, end, 2e9 * scale, filed=filed_after(end))])
        add("PaymentsForRepurchaseOfCommonStock", [_fact(start, end, 1e9 * scale, filed=filed_after(end))])

    if with_10q:
        # 다음 회계연도 Q1(3개월)과 그 전년 동기 Q1 — TTM = 직전 FY + 최신 YTD − 전년 YTD
        last_y = start_year + fiscal_years - 1
        next_y = last_y + 1
        add(revenue_tag, [
            _fact(f"{last_y}-01-01", f"{last_y}-03-31", 25e9, form="10-Q", filed=f"{last_y}-05-01", fp="Q1"),
            _fact(f"{next_y}-01-01", f"{next_y}-03-31", 32e9, form="10-Q", filed=f"{next_y}-05-01", fp="Q1"),
        ])
        add("NetIncomeLoss", [
            _fact(f"{last_y}-01-01", f"{last_y}-03-31", 4.0e9, form="10-Q", filed=f"{last_y}-05-01", fp="Q1"),
            _fact(f"{next_y}-01-01", f"{next_y}-03-31", 4.5e9, form="10-Q", filed=f"{next_y}-05-01", fp="Q1"),
        ])

    dei_shares = [_instant("2026-02-01", 1e9, form="10-K", filed="2026-02-05")]
    return {
        "cik": 999999,
        "entityName": "Test Fixture Inc.",
        "facts": {
            "us-gaap": usd,
            "dei": {"EntityCommonStockSharesOutstanding": {"units": {"shares": dei_shares}}},
        },
    }


def deepcopy(obj):
    return copy.deepcopy(obj)