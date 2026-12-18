"""버핏 철학 수학 엔진 — 하드 필터 · 해자(사업의 질) 점수 · 안전마진 · 종합 판정.

설계 원칙
---------
1. **단일연도 보고서가 아니라 다년 시계열**로 계산한다(5~10 회계연도).
2. 모든 계산은 순수 함수다. 입력에 없는 값은 ``None`` → JSON ``null`` 이고, 그 비율도 ``None``.
   (0으로 나누거나 0을 채워 넣지 않는다. 숫자 자리에 문자열 "N/A"를 쓰지 않는다.)
3. 점수는 `raw_value`(원값) · `score`(부분점수) · `max_score`(만점) · `weight`(가중치)를 함께 남긴다.
4. 데이터가 없는 항목은 **분모에서 뺀다**(가중치 재정규화). 없는 항목을 0점으로 깎지 않는다.
5. 사유는 자유 텍스트가 아니라 `config.REASON_CODES` 의 고정 코드로만 표기한다.

단위 계약: 금액은 USD 원값, **비율·수익률은 소수**(0.15 = 15%), 주식수는 주 단위 정수.
"""
from __future__ import annotations

import datetime as dt
from typing import Any, Iterable

from . import config, freshness, maintenance

FORMULA_VERSION = config.FORMULA_VERSION
RULE_VERSION = config.RULE_VERSION

UNITS = {"money": "USD", "ratio": "decimal", "shares": "count", "dates": "ISO-8601"}


# ---------------------------------------------------------------------------
# 작은 수학 도구
# ---------------------------------------------------------------------------
def _num(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    if out != out or out in (float("inf"), float("-inf")):
        return None
    return out


def _div(numerator: Any, denominator: Any) -> float | None:
    a, b = _num(numerator), _num(denominator)
    if a is None or b is None or b == 0:
        return None
    return a / b


def _mean(values: Iterable[Any]) -> float | None:
    xs = [x for x in (_num(v) for v in values) if x is not None]
    return sum(xs) / len(xs) if xs else None


def _stdev(values: Iterable[Any]) -> float | None:
    xs = [x for x in (_num(v) for v in values) if x is not None]
    if len(xs) < 2:
        return None
    m = sum(xs) / len(xs)
    return (sum((x - m) ** 2 for x in xs) / (len(xs) - 1)) ** 0.5


def _min(values: Iterable[Any]) -> float | None:
    xs = [x for x in (_num(v) for v in values) if x is not None]
    return min(xs) if xs else None


def _slope(values: Iterable[Any]) -> float | None:
    """연도 인덱스에 대한 최소제곱 기울기 (단위: 값/년)."""
    pairs = [(i, v) for i, v in enumerate((_num(x) for x in values)) if v is not None]
    if len(pairs) < 3:
        return None
    n = len(pairs)
    mean_x = sum(p[0] for p in pairs) / n
    mean_y = sum(p[1] for p in pairs) / n
    denom = sum((p[0] - mean_x) ** 2 for p in pairs)
    if denom == 0:
        return None
    return sum((p[0] - mean_x) * (p[1] - mean_y) for p in pairs) / denom


def _cagr(first: Any, last: Any, periods: int) -> float | None:
    a, b = _num(first), _num(last)
    if a is None or b is None or a <= 0 or b <= 0 or periods <= 0:
        return None
    return (b / a) ** (1.0 / periods) - 1.0


def _interp(value: Any, curve: tuple[tuple[float, float], ...]) -> float | None:
    v = _num(value)
    if v is None:
        return None
    pts = sorted(curve)
    if v <= pts[0][0]:
        return pts[0][1]
    if v >= pts[-1][0]:
        return pts[-1][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 <= v <= x1:
            span = x1 - x0
            return y0 if span == 0 else y0 + (y1 - y0) * (v - x0) / span
    return None


def _clamp(value: float | None, low: float, high: float) -> float | None:
    if value is None:
        return None
    return max(low, min(high, value))


def _r(value: float | None, digits: int = 6) -> float | None:
    return None if value is None else round(value, digits)


# ---------------------------------------------------------------------------
# 재무상태표 스냅샷 — 최신 분기(10-Q) 우선, 다년 손익 시계열은 회계연도 말 유지
# ---------------------------------------------------------------------------
def balance_sheet_snapshot(derived: list[dict[str, Any]],
                           latest_bs: dict[str, Any] | None = None) -> dict[str, Any]:
    """EV·부채상환연수·자기자본 판정에 쓰는 잔액. 쓴 기준과 시점을 그대로 돌려준다.

    ``latest_bs``(data.build_latest_balance_sheet 결과)가 있으면 최신 10-Q(또는 최신 10-K)
    잔액을 쓰고, 없으면 마지막 회계연도 말 값으로 물러난다. 다년 비율(ROIC·ROE)은
    ``derived`` 의 회계연도 말 값만 쓰므로 이 스냅샷과 섞이지 않는다.
    """
    latest = derived[-1] if derived else {}
    snapshot: dict[str, Any] = {
        "as_of": latest.get("period_end"),
        "form": "10-K" if latest else None,
        "basis": "latest_fiscal_year_end",
        "basis_note": "최근 회계연도 말 잔액(10-K 시계열 마지막 연도)",
        "equity": _num(latest.get("equity")),
        "debt": _num(latest.get("total_debt")),
        "cash": _num(latest.get("cash")),
        "total_assets": _num(latest.get("total_assets")),
        # 값마다 어느 공시에서 왔는지(최신 잔액 / 회계연도 말 대체)를 남긴다.
        "value_sources": {key: "latest_fiscal_year"
                          for key in ("equity", "debt", "cash", "total_assets")},
    }
    block = latest_bs or {}
    if block.get("status") == "ok":
        values = {key: _num(block.get(key)) for key in ("equity", "total_debt", "cash",
                                                        "total_assets")}
        if any(v is not None for v in values.values()):
            for key, value in values.items():
                name = "debt" if key == "total_debt" else key
                if value is not None:
                    snapshot[name] = value
                    snapshot["value_sources"][name] = "latest_balance_sheet_snapshot"
            snapshot.update({
                "as_of": block.get("as_of") or snapshot["as_of"],
                "form": block.get("form") or snapshot["form"],
                "basis": "latest_balance_sheet_snapshot",
                "basis_note": "최신 공시 분기(10-Q) 잔액 — 최신 10-K 가 더 최신이면 그것",
                "period_mix": block.get("period_mix"),
            })
    return snapshot


def _bs_label(bs: dict[str, Any]) -> str:
    form = bs.get("form") or "공시서식 미확인"
    return f"{bs.get('as_of') or '기준일 미확인'} {form}"


# ---------------------------------------------------------------------------
# 수치별 출처 계보(source_lineage) — tag·accn·form·filed·period_end
# ---------------------------------------------------------------------------
LINEAGE_FIELDS: tuple[str, ...] = ("tag", "accn", "form", "filed", "period_end")


def lineage_entry(*, tag: Any = None, accn: Any = None, form: Any = None,
                  filed: Any = None, period_end: Any = None,
                  source: Any = None) -> dict[str, Any]:
    """출처 한 건. 없는 값은 None 으로 남긴다(0·추정치를 넣지 않는다)."""
    entry: dict[str, Any] = {"tag": tag, "accn": accn, "form": form,
                             "filed": filed, "period_end": period_end}
    if source is not None:
        entry["source"] = source
    return entry


def _lineage_key(entry: dict[str, Any]) -> tuple[Any, ...]:
    return tuple(entry.get(k) for k in LINEAGE_FIELDS) + (entry.get("source"),)


def dedupe_lineage(entries: Iterable[Any]) -> list[dict[str, Any]]:
    """중복·전부-빈 항목을 제거하고 최신 기간(period_end) 순으로 정렬한다."""
    out: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    for raw in entries:
        if not isinstance(raw, dict):
            continue
        entry = {k: raw.get(k) for k in LINEAGE_FIELDS}
        if raw.get("source") is not None:
            entry["source"] = raw["source"]
        if all(entry.get(k) is None for k in LINEAGE_FIELDS):
            continue
        key = _lineage_key(entry)
        if key in seen:
            continue
        seen.add(key)
        out.append(entry)
    out.sort(key=lambda e: (str(e.get("period_end") or ""), str(e.get("filed") or "")), reverse=True)
    return out


def _same_period(a: Any, b: Any, tolerance_days: int = 6) -> bool:
    if not a or not b:
        return False
    if str(a) == str(b):
        return True
    try:
        return abs((dt.date.fromisoformat(str(a)) - dt.date.fromisoformat(str(b))).days) <= tolerance_days
    except ValueError:
        return False


def _flow_block_row(financials: dict[str, Any], name: str, period_end: str) -> dict[str, Any] | None:
    block = (financials.get("flows") or {}).get(name) or {}
    tag = block.get("tag")
    for row in block.get("annual") or []:
        if row.get("period_end") == period_end:
            return lineage_entry(tag=row.get("tag") or tag, accn=row.get("accn"), form=row.get("form"),
                                 filed=row.get("filed"), period_end=row.get("period_end"))
    # 추출 원본이 없는 테스트 fixture 등에서는 years 레코드의 값·제출일로 물러난다.
    year = next((y for y in (financials.get("years") or [])
                 if y.get("period_end") == period_end), None)
    if year is not None and year.get(name) is not None:
        fallback_tag = tag or ((financials.get("ttm") or {}).get(name) or {}).get("tag")
        return lineage_entry(tag=fallback_tag, filed=year.get(f"{name}__filed"), period_end=period_end)
    return None


def _instant_block_row(financials: dict[str, Any], name: str, period_end: str,
                       latest_bs: dict[str, Any] | None = None) -> dict[str, Any] | None:
    block = (financials.get("instants") or {}).get(name) or {}
    tag = block.get("tag")
    if period_end in (financials.get("registrant_succession") or {}).get("annual_periods", []):
        year = next((row for row in financials["years"] if row["period_end"] == period_end), {})
        if year.get(name) is None:
            return None
        return lineage_entry(tag=year.get(name + "__tag"), accn=year.get(name + "__accn"),
                             form=year.get(name + "__form"), filed=year.get(name + "__filed"),
                             period_end=year.get(name + "__period_end"))
    best: dict[str, Any] | None = None
    best_gap: int | None = None
    for row in block.get("annual") or []:
        row_end = row.get("period_end")
        if not row_end:
            continue
        if row_end == period_end:
            best = row
            break
        try:
            gap = abs((dt.date.fromisoformat(period_end) - dt.date.fromisoformat(row_end)).days)
        except ValueError:
            continue
        if gap <= 6 and (best_gap is None or gap < best_gap):
            best, best_gap = row, gap
    if best is not None:
        return lineage_entry(tag=tag, accn=best.get("accn"), form=best.get("form"),
                             filed=best.get("filed"), period_end=best.get("period_end"))
    field = ((latest_bs or {}).get("fields") or {}).get(name) or {}
    if field.get("status") == "ok" and _same_period(field.get("period_end"), period_end):
        return lineage_entry(tag=field.get("tag") or tag, accn=field.get("accn"),
                             form=field.get("form"), filed=field.get("filed"),
                             period_end=field.get("period_end"))
    year = next((y for y in (financials.get("years") or [])
                 if y.get("period_end") == period_end), None)
    if year is not None and year.get(name) is not None:
        return lineage_entry(tag=tag or field.get("tag"), filed=year.get(f"{name}__filed"),
                             period_end=year.get(f"{name}__period_end") or period_end)
    return None


def _ttm_entry(financials: dict[str, Any], name: str) -> dict[str, Any] | None:
    block = (financials.get("ttm") or {}).get(name) or {}
    if not block:
        block = ((financials.get("flows") or {}).get(name) or {}).get("ttm") or {}
    if block.get("status") not in (None, "ok") or block.get("value") is None:
        return None
    return lineage_entry(tag=block.get("tag"), accn=block.get("accn"), form=block.get("form"),
                         filed=block.get("filed"), period_end=block.get("period_end"))


def _bs_field_entry(latest_bs: dict[str, Any] | None, name: str) -> dict[str, Any] | None:
    field = ((latest_bs or {}).get("fields") or {}).get(name) or {}
    if field.get("status") == "ok" and field.get("snapshot_status") != "stale":
        return lineage_entry(tag=field.get("tag"), accn=field.get("accn"), form=field.get("form"),
                             filed=field.get("filed"), period_end=field.get("period_end"))
    return None


def _date_only(value: Any) -> Any:
    return str(value)[:10] if value else None


def _market_lineage(company: dict[str, Any]) -> dict[str, Any]:
    market = company.get("market") or {}
    status = company.get("status") or {}
    price_period = _date_only(market.get("price_as_of"))
    price_source = market.get("price_source") or (status.get("market_price") or {}).get("source")
    price = (lineage_entry(period_end=price_period, source=price_source)
             if (market.get("price") is not None or price_source) else None)
    rf_status = status.get("risk_free_10y") or {}
    rf_period = _date_only(market.get("risk_free_as_of") or rf_status.get("as_of"))
    rf_source = rf_status.get("source") or market.get("risk_free_basis")
    risk_free = (lineage_entry(period_end=rf_period, source=rf_source)
                 if (market.get("risk_free_10y") is not None or rf_source) else None)
    shares_basis = market.get("shares_basis") or {}
    diagnostics = (company.get("financials") or {}).get("shares") or {}
    chosen = diagnostics.get("cover_outstanding" if shares_basis.get("basis") == "cover_shares_outstanding"
                             else "diluted_latest") or {}
    shares = (lineage_entry(tag=shares_basis.get("tag") or chosen.get("tag"),
                            accn=shares_basis.get("accn") or chosen.get("accn"),
                            form=shares_basis.get("form") or chosen.get("form"),
                            filed=shares_basis.get("filed") or chosen.get("filed"),
                            period_end=(shares_basis.get("as_of") or chosen.get("period_end")
                                        or market.get("shares_period_end")))
              if market.get("shares_used") is not None else None)
    return {"price": price, "risk_free": risk_free, "shares": shares}


def build_source_lineage(company: dict[str, Any], derived: list[dict[str, Any]],
                         latest_bs: dict[str, Any] | None) -> dict[str, Any]:
    """analyze 결과의 각 수치에 붙일 출처 계보(tag·accn·form·filed·period_end)를 만든다."""
    financials = company.get("financials") or {}
    window = derived[-config.MAX_YEARS:] if derived else []

    def annual(flow_names: Iterable[str] = (), instant_names: Iterable[str] = ()) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = []
        for row in window:
            period = row["period_end"]
            for name in flow_names:
                entries.append(_flow_block_row(financials, name, period))
            for name in instant_names:
                entries.append(_instant_block_row(financials, name, period, latest_bs))
        return dedupe_lineage(entries)

    def ttm_entries(*names: str) -> list[dict[str, Any]]:
        return dedupe_lineage(_ttm_entry(financials, name) for name in names)

    def bs_entries(*names: str) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = []
        for name in names:
            used_debt = (latest_bs or {}).get("debt_components_used")
            if used_debt is not None and name in ("long_term_debt_noncurrent", "long_term_debt_current", "short_term_debt") and name not in used_debt:
                continue
            entry = _bs_field_entry(latest_bs, name)
            if entry is None and window:
                entry = _instant_block_row(financials, name, window[-1]["period_end"], latest_bs)
            entries.append(entry)
        return dedupe_lineage(entries)

    debt_cash = bs_entries("long_term_debt_noncurrent", "long_term_debt_current",
                           "short_term_debt", "cash")
    components = {
        "roic": annual(("operating_income", "pretax_income", "tax_expense"),
                       ("equity", "long_term_debt_noncurrent", "long_term_debt_current",
                        "short_term_debt", "cash")),
        "roe": annual(("net_income",), ("equity",)),
        "gp_over_assets": annual(("gross_profit",), ("total_assets",)),
        "margins": annual(("gross_profit", "operating_income", "revenue")),
        "owner_earnings": dedupe_lineage(annual(("ocf", "capex")) + ttm_entries("ocf", "capex")),
        "shareholder_returns": annual(("dividends", "buybacks", "ocf", "capex", "diluted_shares")),
        "balance_sheet": dedupe_lineage(debt_cash + ttm_entries("net_income")),
    }

    market = _market_lineage(company)
    price = dedupe_lineage([market.get("price")])
    risk_free = dedupe_lineage([market.get("risk_free")])
    shares = dedupe_lineage([market.get("shares")])
    oe_ttm = ttm_entries("ocf", "capex")
    valuation = {
        "price": price,
        "risk_free_10y": risk_free,
        "market_cap": dedupe_lineage(shares + price),
        "owner_earnings_ttm": oe_ttm,
        "owner_earnings_yield": dedupe_lineage(oe_ttm + price),
        "owner_earnings_spread": dedupe_lineage(oe_ttm + price + risk_free),
        "enterprise_value": dedupe_lineage(shares + price + debt_cash),
        "ev_over_ebit": dedupe_lineage(shares + price + debt_cash + ttm_entries("operating_income")),
        "intrinsic_value_per_share": dedupe_lineage(oe_ttm + risk_free + price),
        "safety_margin": dedupe_lineage(oe_ttm + risk_free + price),
    }

    metrics: dict[str, list[dict[str, Any]]] = {
        "roic_mean": components["roic"],
        "roe_mean": components["roe"],
        "gpa_mean": components["gp_over_assets"],
        "gpm_mean": components["margins"],
        "opm_mean": components["margins"],
        "opm_trend_per_year": components["margins"],
        "fcf_conversion_mean": annual(("ocf", "capex", "net_income")),
        "capex_intensity_mean": annual(("capex", "net_income")),
        "payout_ratio_mean": annual(("dividends", "buybacks", "ocf", "capex")),
        "share_cagr": annual(("diluted_shares",)),
        "price": price,
        "market_cap": valuation["market_cap"],
        "owner_earnings_ttm": oe_ttm,
        "owner_earnings_yield": valuation["owner_earnings_yield"],
        "owner_earnings_spread": valuation["owner_earnings_spread"],
        "ev_over_ebit": valuation["ev_over_ebit"],
        "safety_margin": valuation["safety_margin"],
    }
    all_components = dedupe_lineage(e for entries in components.values() for e in entries)
    valuation_score_lineage = dedupe_lineage(
        valuation["owner_earnings_yield"] + valuation["owner_earnings_spread"]
        + valuation["safety_margin"])
    metrics["quality_score"] = all_components
    metrics["valuation_score"] = valuation_score_lineage
    metrics["total_score"] = dedupe_lineage(all_components + valuation_score_lineage)

    gate = {
        "FREQUENT_LOSSES": annual(("net_income",)),
        "NET_DEBT_OVER_5X_NI": dedupe_lineage(
            bs_entries("long_term_debt_noncurrent", "long_term_debt_current", "short_term_debt")
            + annual(("net_income",)) + ttm_entries("net_income")),
        "SHARE_DILUTION": annual(("diluted_shares",)),
        "NEGATIVE_EQUITY": bs_entries("equity") or annual((), ("equity",)),
        "EQUITY_SHRED_BY_BUYBACKS": annual(("buybacks", "net_income"), ("equity",)),
    }
    return {"components": components, "valuation": valuation, "metrics": metrics, "gate": gate}


# ---------------------------------------------------------------------------
# 연차 파생 지표
# ---------------------------------------------------------------------------
def derive_years(years: list[dict[str, Any]], flows: dict[str, Any], *,
                 company_cik: Any = None,
                 company_ticker: str | None = None) -> list[dict[str, Any]]:
    """회계연도별 파생 지표. 모든 비율은 원값과 함께 남긴다.

    ``company_cik``·``company_ticker`` 는 분석 중인 회사의 식별자다. 주어지면 OE 근거
    구성요소가 밝힌 회사(`cik`/`ticker`)와 대조해 다를 때 그 값을 버린다.
    """
    dividends_missing_concept = (flows.get("dividends") or {}).get("status") == "unavailable"
    buybacks_missing_concept = (flows.get("buybacks") or {}).get("status") == "unavailable"

    derived: list[dict[str, Any]] = []
    for idx, year in enumerate(years):
        prev = years[idx - 1] if idx > 0 else None
        equity = _num(year.get("equity"))
        equity_prev = _num(prev.get("equity")) if prev else None
        avg_equity = ((equity + equity_prev) / 2.0
                      if equity is not None and equity_prev is not None else equity)

        revenue = _num(year.get("revenue"))
        gross_profit = _num(year.get("gross_profit"))
        operating_income = _num(year.get("operating_income"))
        net_income = _num(year.get("net_income"))
        ocf = _num(year.get("ocf"))
        capex = _num(year.get("capex"))
        pretax = _num(year.get("pretax_income"))
        tax = _num(year.get("tax_expense"))
        debt = _num(year.get("long_term_debt"))
        short_debt = _num(year.get("short_term_debt"))
        cash = _num(year.get("cash"))
        assets = _num(year.get("total_assets"))

        tax_rate = _div(tax, pretax)
        tax_rate_source = "effective"
        if tax_rate is None or not (0.0 < tax_rate < 0.60):
            tax_rate = config.STATUTORY_TAX_RATE
            tax_rate_source = "statutory_assumption"

        nopat = None if operating_income is None else operating_income * (1.0 - tax_rate)
        total_debt = None if debt is None else debt + (short_debt or 0.0)
        invested_capital = (None if (total_debt is None or equity is None)
                            else total_debt + equity - (cash or 0.0))

        dividends = _num(year.get("dividends"))
        buybacks = _num(year.get("buybacks"))
        dividends_used = dividends
        buybacks_used = buybacks
        assumptions: list[str] = []
        if dividends is None and dividends_missing_concept:
            dividends_used = 0.0
            assumptions.append("배당 XBRL 태그 미공시 → 0으로 간주")
        if buybacks is None and buybacks_missing_concept:
            buybacks_used = 0.0
            assumptions.append("자사주매입 XBRL 태그 미공시 → 0으로 간주")

        # A = OCF − CapEx (FCF 대리지표, 교차검증용) — 1986 OE 가 아니다.
        owner_earnings = None if (ocf is None or capex is None) else ocf - capex
        depreciation = _num(year.get("depreciation"))
        # B = OCF − D&A (D&A 를 유지투자로 본 근사, 교차검증용)
        proxy_b = None if (ocf is None or depreciation is None) else ocf - depreciation
        # 1986 OE — 유지 CapEx·유지 운전자본은 출처·기간이 있는 근거만 쓴다(없으면 N/A).
        oe_evidence = year.get("maintenance_evidence") or {}
        components = oe_evidence.get("components") or {}

        def _evidenced(name: str) -> tuple[float | None, dict[str, Any]]:
            """공시 근거 구성요소 — 값·출처·접수번호·서식·제출일·USD 단위·대상 기간을 다시 확인한다.

            maintenance 모듈이 이미 검증하지만, 다른 경로(테스트 팩토리·저장된 번들)로 들어온
            값도 같은 규칙을 통과해야 OE 에 들어간다(방어적 재검증).
            """
            item = components.get(name) or {}
            if item.get("status") != "ok":
                return None, {"status": "missing", "reason": item.get("reason") or "no_disclosure_evidence"}
            reasons: list[str] = []
            value = _num(item.get("value"))
            if value is None:
                reasons.append("value_missing")
            for key in ("source", "accn", "form", "filed"):
                if not str(item.get(key) or "").strip():
                    reasons.append(f"{key}_missing")
            if str(item.get("unit") or "").strip().upper() != "USD":
                reasons.append("unit_not_usd")
            evidence_period = str(item.get("period_end") or "")[:10]
            if not evidence_period or evidence_period != str(year.get("period_end") or "")[:10]:
                reasons.append("period_mismatch")
            fiscal_year = item.get("fiscal_year")
            if fiscal_year not in (None, ""):
                fiscal_ok, fiscal_reason = maintenance.fiscal_year_consistent(fiscal_year, evidence_period)
                if not fiscal_ok and fiscal_reason:
                    reasons.append(fiscal_reason)
            # 회사 일치 — 근거가 밝힌 CIK·티커가 분석 회사와 다르면 OE 입력에서 뺀다.
            reasons.extend(maintenance.company_identity_reasons(
                item, cik=company_cik, ticker=company_ticker))
            if reasons:
                return None, {"status": "rejected", "reason": reasons[0], "reasons": reasons}
            return value, {
                "status": "ok", "value": value, "source": item.get("source"),
                "form": item.get("form"), "accn": item.get("accn"),
                "filed": item.get("filed"), "period_end": evidence_period,
                "unit": "USD",
            }

        maint_capex, maint_capex_provenance = _evidenced("maintenance_capex")
        maint_wc, maint_wc_provenance = _evidenced("maintenance_working_capital")
        oe_inputs = {"net_income": net_income, "depreciation": depreciation,
                     "maintenance_capex": maint_capex, "maintenance_working_capital": maint_wc}
        oe_missing = [name for name, value in oe_inputs.items() if value is None]
        oe_1986 = (net_income + depreciation - maint_capex - maint_wc
                   if not oe_missing else None)
        wc_ref = None
        if None not in (_num(year.get("accounts_receivable")), _num(year.get("inventory")), _num(year.get("accounts_payable"))):
            wc_ref = _num(year.get("accounts_receivable")) + _num(year.get("inventory")) - _num(year.get("accounts_payable"))
        conversion = _div(owner_earnings, net_income) if (net_income or 0) > 0 else None
        capex_intensity = _div(capex, net_income) if (net_income or 0) > 0 else None
        shareholder_payout = None
        if owner_earnings is not None and owner_earnings > 0 and (
                dividends_used is not None or buybacks_used is not None):
            shareholder_payout = ((dividends_used or 0.0) + (buybacks_used or 0.0)) / owner_earnings

        derived.append({
            "period_end": year["period_end"],
            "revenue": revenue,
            "gross_profit": gross_profit,
            "operating_income": operating_income,
            "net_income": net_income,
            "ocf": ocf,
            "capex": capex,
            "total_assets": assets,
            "equity": equity,
            "avg_equity": avg_equity,
            "cash": cash,
            "total_debt": total_debt,
            "invested_capital": invested_capital,
            "diluted_shares": _num(year.get("diluted_shares")),
            "dividends_paid": dividends,
            "buybacks": buybacks,
            "dividends_used": dividends_used,
            "buybacks_used": buybacks_used,
            "tax_rate": tax_rate,
            "tax_rate_source": tax_rate_source,
            "nopat": nopat,
            "roic": _div(nopat, invested_capital) if (invested_capital or 0) > 0 else None,
            "roe": _div(net_income, avg_equity) if (avg_equity or 0) > 0 else None,
            "gpa": _div(gross_profit, assets),
            "gpm": _div(gross_profit, revenue),
            "opm": _div(operating_income, revenue),
            "owner_earnings": owner_earnings,          # A = OCF − CapEx (FCF 대리지표)
            "proxy_a_fcf": owner_earnings,
            "proxy_b_ocf_minus_da": proxy_b,
            "depreciation": depreciation,
            "maintenance_capex": maint_capex,
            "maintenance_working_capital": maint_wc,
            # 현금(연간 대체 포함)의 값-출처 짝 — 연차 레코드에서 그대로 물려받는다.
            "cash_period_end": year.get("cash__period_end"),
            "cash_accn": year.get("cash__accn"),
            **({"cash_tag": year["cash__tag"]} if year.get("cash__tag") else {}),
            "cash_form": year.get("cash__form"),
            "cash_filed": year.get("cash__filed"),
            "oe_1986": oe_1986,
            "oe_evidence": {
                "status": ("complete" if oe_1986 is not None else
                           "partial" if any(v is not None for v in oe_inputs.values()) else "missing"),
                "missing": oe_missing,
                "period_end": year["period_end"],
                "components": {"maintenance_capex": maint_capex_provenance,
                               "maintenance_working_capital": maint_wc_provenance},
                "basis": "1986 shareholder letter",
            },
            "working_capital_reference": wc_ref,
            "fcf_conversion": conversion,
            "capex_intensity": capex_intensity,
            "shareholder_payout": shareholder_payout,
            "assumptions": assumptions,
        })

    # ④ 운전자본 정규화 — 1986 원문식과 별도 병기(판정 미사용).
    #   최근 5년 (매출채권 + 재고 − 매입채무) / 매출 비율의 중앙값 × 당해 매출 증분.
    ratios = [(_div(y["working_capital_reference"], y["revenue"]) if y.get("revenue") else None)
              for y in derived]
    for idx, row in enumerate(derived):
        window = ratios[max(0, idx - config.OE_BASE_YEARS + 1): idx + 1]
        usable = [v for v in window if v is not None]
        prev_revenue = _num(derived[idx - 1].get("revenue")) if idx > 0 else None
        revenue = _num(row.get("revenue"))
        if len(usable) < config.OE_BASE_YEARS or prev_revenue is None or revenue is None:
            row["working_capital_normalized"] = None
            continue
        med = sorted(usable)[len(usable) // 2] if len(usable) % 2 else (
            (sorted(usable)[len(usable) // 2 - 1] + sorted(usable)[len(usable) // 2]) / 2.0)
        row["working_capital_normalized"] = med * (revenue - prev_revenue)
    return derived


# ---------------------------------------------------------------------------
# 하드 필터
# ---------------------------------------------------------------------------
def _check(code: str, status: str, value: Any, threshold: Any,
           formula: str, detail: str = "") -> dict[str, Any]:
    return {
        "code": code,
        "label": config.GATE_CHECK_LABELS.get(code, code),
        "status": status,              # PASS | FAIL | UNAVAILABLE
        "value": value,                # 숫자 또는 null
        "threshold": threshold,
        "formula": formula,
        "detail": detail,
    }


def hard_gate(derived: list[dict[str, Any]], ttm_net_income: float | None,
              shares_split_adjusted: bool = True,
              latest_bs: dict[str, Any] | None = None) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    fail_codes: list[str] = []
    warnings: list[str] = []
    bs = balance_sheet_snapshot(derived, latest_bs)

    window = derived[-config.MAX_YEARS:]
    net_incomes = [_num(y["net_income"]) for y in window]
    available_ni = [v for v in net_incomes if v is not None]

    # 1) 다년 적자 비율
    if len(available_ni) >= config.GATE_MIN_YEARS:
        loss_years = sum(1 for v in available_ni if v < 0)
        loss_ratio = loss_years / len(available_ni)
        status = "FAIL" if loss_ratio > config.GATE_LOSS_RATIO_MAX else "PASS"
        checks.append(_check(
            "FREQUENT_LOSSES", status, _r(loss_ratio), config.GATE_LOSS_RATIO_MAX,
            "적자 회계연도 수 / 전체 회계연도 수",
            f"{loss_years}개 적자 / {len(available_ni)}개 연도",
        ))
        if status == "FAIL":
            fail_codes.append("FREQUENT_LOSSES")
    else:
        checks.append(_check(
            "FREQUENT_LOSSES", "UNAVAILABLE", None, config.GATE_LOSS_RATIO_MAX,
            "적자 회계연도 수 / 전체 회계연도 수",
            f"회계연도 {len(available_ni)}개 — 최소 {config.GATE_MIN_YEARS}개 필요",
        ))
        warnings.append("INSUFFICIENT_DATA")

    # 2) 장기부채 상환연수
    latest = derived[-1] if derived else None
    debt = bs["debt"]
    # 일회성 손실(구조조정·상각)로 상환연수가 왜곡되지 않도록 최근 3개 회계연도 평균을 쓴다.
    recent_ni = [v for v in (_num(y["net_income"]) for y in derived[-3:]) if v is not None]
    ni_for_debt = _mean(recent_ni)
    ni_basis = "3y_average"
    if ni_for_debt is None:
        ni_for_debt = _num(ttm_net_income) if ttm_net_income is not None else (
            _num(latest.get("net_income")) if latest else None)
        ni_basis = "ttm_or_latest_fy"
    if debt is None or ni_for_debt is None:
        checks.append(_check(
            "NET_DEBT_OVER_5X_NI", "UNAVAILABLE", None, config.GATE_DEBT_PAYBACK_MAX,
            "장기부채 / 최근 3개 회계연도 평균 순이익", "장기부채 또는 순이익 데이터 없음"))
    elif ni_for_debt <= 0:
        checks.append(_check(
            "NET_DEBT_OVER_5X_NI", "FAIL", None, config.GATE_DEBT_PAYBACK_MAX,
            "장기부채 / 최근 3개 회계연도 평균 순이익", "순이익이 0 이하 — 부채를 이익으로 갚을 수 없음"))
        fail_codes.append("NET_DEBT_OVER_5X_NI")
    else:
        payback = debt / ni_for_debt
        status = "FAIL" if payback > config.GATE_DEBT_PAYBACK_MAX else "PASS"
        checks.append(_check(
            "NET_DEBT_OVER_5X_NI", status, _r(payback), config.GATE_DEBT_PAYBACK_MAX,
            "장기부채(최신 10-Q 잔액) / 최근 3개 회계연도 평균 순이익 (없으면 TTM)",
            f"장기부채 {debt / 1e9:,.1f}B ({_bs_label(bs)}) / 순이익 {ni_for_debt / 1e9:,.1f}B ({ni_basis})"))
        if status == "FAIL":
            fail_codes.append("NET_DEBT_OVER_5X_NI")

    # 3) 지속적 주식 희석
    share_pairs = [(y["period_end"], _num(y["diluted_shares"])) for y in window]
    share_pairs = [(d, s) for d, s in share_pairs if s is not None]
    share_cagr = None
    suspicious = False
    if not shares_split_adjusted and len(share_pairs) >= 2:
        for (_, prev_s), (_, cur_s) in zip(share_pairs, share_pairs[1:]):
            if prev_s and abs(cur_s / prev_s - 1.0) >= 0.5:
                suspicious = True
                break
    if suspicious:
        checks.append(_check(
            "SHARE_DILUTION", "UNAVAILABLE", None, config.GATE_SHARE_CAGR_MAX,
            "(최근 희석주식수/최초 희석주식수)^(1/연수) − 1",
            "연간 50% 이상 급변 — 주식분할 의심. 분할 이벤트를 확인하지 못해 CAGR 계산 보류"))
    elif len(share_pairs) >= 3:
        periods = len(share_pairs) - 1
        share_cagr = _cagr(share_pairs[0][1], share_pairs[-1][1], periods)
        status = "FAIL" if (share_cagr is not None and share_cagr > config.GATE_SHARE_CAGR_MAX) else "PASS"
        checks.append(_check(
            "SHARE_DILUTION", status, _r(share_cagr), config.GATE_SHARE_CAGR_MAX,
            "(최근 희석주식수/최초 희석주식수)^(1/연수) − 1",
            f"{share_pairs[0][1] / 1e6:,.1f}M → {share_pairs[-1][1] / 1e6:,.1f}M ({periods}년)"))
        if status == "FAIL":
            fail_codes.append("SHARE_DILUTION")
        elif share_cagr is not None and share_cagr > 0.005:
            warnings.append("SLOW_DILUTION")
    else:
        checks.append(_check(
            "SHARE_DILUTION", "UNAVAILABLE", None, config.GATE_SHARE_CAGR_MAX,
            "(최근 희석주식수/최초 희석주식수)^(1/연수) − 1", "희석주식수 시계열 부족"))

    # 4) 음수 자기자본 — 최신 공시(10-Q) 잔액 기준
    equity = bs["equity"]
    if equity is None:
        checks.append(_check("NEGATIVE_EQUITY", "UNAVAILABLE", None, 0.0,
                             "최신 분기(10-Q, 없으면 10-K) 말 자기자본", "자기자본 데이터 없음"))
    else:
        status = "FAIL" if equity < 0 else "PASS"
        checks.append(_check("NEGATIVE_EQUITY", status, _r(equity), 0.0,
                             "최신 분기(10-Q, 없으면 10-K) 말 자기자본 < 0",
                             f"자기자본 {equity / 1e9:,.1f}B ({_bs_label(bs)}, {bs['basis']})"))
        if status == "FAIL":
            fail_codes.append("NEGATIVE_EQUITY")

    # 4-b) 자사주 소각으로 인한 자본 감소 플래그 (탈락 아님)
    if len(window) >= 3 and equity is not None:
        first_equity = _num(window[0].get("equity"))
        buyback_sum = sum(v for v in (_num(y["buybacks_used"]) for y in window) if v is not None)
        ni_sum = sum(v for v in (_num(y["net_income"]) for y in window) if v is not None)
        if (first_equity and first_equity > 0
                and equity < first_equity * (1 - config.EQUITY_SHRINK_FLAG_RATIO)
                and buyback_sum > abs(ni_sum) * 0.5):
            warnings.append("EQUITY_SHRED_BY_BUYBACKS")
            checks.append(_check(
                "EQUITY_SHRED_BY_BUYBACKS", "WARN", _r(equity / first_equity),
                1 - config.EQUITY_SHRINK_FLAG_RATIO,
                "기간 중 자기자본 감소율 + 누적 자사주매입 vs 누적 순이익",
                f"자기자본 {first_equity / 1e9:,.1f}B ({window[0]['period_end']}) → "
                f"{equity / 1e9:,.1f}B ({_bs_label(bs)}), "
                f"누적 자사주매입 {buyback_sum / 1e9:,.1f}B, 누적 순이익 {ni_sum / 1e9:,.1f}B"))

    status = "FAIL" if fail_codes else "PASS"
    return {
        "status": status,
        "checks": checks,
        "fail_codes": fail_codes,
        "warnings": sorted(set(warnings)),
        "years_used": len(window),
        "share_cagr": _r(share_cagr),
        "balance_sheet_basis": {k: bs.get(k) for k in ("as_of", "form", "basis", "basis_note")},
    }


# ---------------------------------------------------------------------------
# 해자(사업의 질) 점수
# ---------------------------------------------------------------------------
def moat_score(derived: list[dict[str, Any]], ttm: dict[str, Any], gate: dict[str, Any],
               latest_bs: dict[str, Any] | None = None) -> dict[str, Any]:
    window = derived[-config.MAX_YEARS:]
    weights = config.MOAT_WEIGHTS
    components: dict[str, Any] = {}
    notes: list[str] = []
    bs = balance_sheet_snapshot(derived, latest_bs)

    def component(key: str, score: float | None, raw: dict[str, Any],
                  formula: str, thresholds: str) -> None:
        max_score = weights[key]
        components[key] = {
            "score": _r(score, 3),
            "max_score": max_score,
            "weight": _r(max_score / 100.0, 3),
            "raw_value": {k: _r(v) if isinstance(v, (int, float)) or v is None else v
                          for k, v in raw.items()},
            "formula": formula,
            "thresholds": thresholds,
        }

    # --- ROIC (25) --------------------------------------------------------
    roic_values = [y["roic"] for y in window]
    roic_mean, roic_stdev, roic_min = _mean(roic_values), _stdev(roic_values), _min(roic_values)
    roic_pts = None
    if roic_mean is not None:
        base = _interp(roic_mean, config.ROIC_CURVE) * weights["roic"]
        penalty_sd = 0.0
        if roic_stdev is not None:
            penalty_sd = min(config.ROIC_STDEV_MAX_PENALTY,
                             (roic_stdev / config.ROIC_STDEV_PENALTY_PP) * config.ROIC_STDEV_MAX_PENALTY)
        penalty_min = 0.0
        if roic_min is not None and roic_min < config.ROIC_MIN_FLOOR:
            penalty_min = config.ROIC_MIN_FLOOR_PENALTY
            notes.append("LOW_ROIC")
        roic_pts = max(0.0, base - penalty_sd - penalty_min)
    component(
        "roic", roic_pts,
        {"mean": roic_mean, "stdev": roic_stdev, "min": roic_min,
         "years": len([v for v in roic_values if v is not None])},
        "ROIC = 세후영업이익(NOPAT) / 투하자본(장기부채+자기자본−현금); 다년 평균·표준편차·최저",
        "평균 0.25↑ 만점, 0.12 0.55; 표준편차 0.08↑ 최대 5점 감점, 최저 0.05 미만 3점 감점")

    # --- ROE (15) ---------------------------------------------------------
    roe_values = [y["roe"] for y in window]
    roe_valid = [v for v in roe_values if v is not None]
    roe_mean = _mean(roe_values)
    consistency = (sum(1 for v in roe_valid if v > 0) / len(roe_valid)) if roe_valid else None
    roe_pts = None
    if roe_mean is not None:
        roe_pts = _interp(roe_mean, config.ROE_CURVE) * 10.0 + (consistency or 0.0) * 5.0
    component(
        "roe", roe_pts,
        {"mean": roe_mean, "consistency": consistency,
         "positive_years": sum(1 for v in roe_valid if v > 0), "years": len(roe_valid)},
        "ROE = 순이익 / 평균자기자본; 점수 = 10×수준 + 5×흑자연수비율",
        "평균 0.25↑ 수준 만점, 0.20 0.85")

    # --- GP/A (10) --------------------------------------------------------
    gpa_values = [y["gpa"] for y in window]
    gpa_mean = _mean(gpa_values)
    gpa_pts = None if gpa_mean is None else _interp(gpa_mean, config.GPA_CURVE) * weights["gp_over_assets"]
    component(
        "gp_over_assets", gpa_pts,
        {"mean": gpa_mean, "years": len([v for v in gpa_values if v is not None])},
        "GP/A = 매출총이익 / 총자산 (수익성·자산효율 지표 — 팀 설계, 외부 원전 귀속 없음)",
        "0.80↑ 만점, 0.30 0.70, 0.10 0.20")

    # --- 마진 수준·추세·안정성 (15) ---------------------------------------
    gpm_values = [y["gpm"] for y in window]
    opm_values = [y["opm"] for y in window]
    gpm_mean, opm_mean = _mean(gpm_values), _mean(opm_values)
    gpm_slope, opm_slope = _slope(gpm_values), _slope(opm_values)
    opm_stdev = _stdev(opm_values)
    margin_pts = None
    if opm_mean is not None:
        level_pts = _interp(opm_mean, config.OPM_CURVE) * 8.0
        trend_raw = opm_slope if opm_slope is not None else gpm_slope
        trend_pts = 0.0
        if trend_raw is not None:
            factor = _clamp(trend_raw / config.MARGIN_TREND_FULL_SLOPE, -1.0, 1.0)
            trend_pts = (factor + 1.0) * (config.MARGIN_TREND_POINTS / 2.0)
            if trend_raw < 0:
                notes.append("DECLINING_MARGIN")
        stab_pts = 0.0
        if opm_stdev is not None:
            if opm_stdev <= config.MARGIN_STDEV_STABLE:
                stab_pts = config.MARGIN_STABILITY_POINTS
            elif opm_stdev >= config.MARGIN_STDEV_WIDE:
                stab_pts = 0.0
                notes.append("VOLATILE_MARGINS")
            else:
                ratio = (opm_stdev - config.MARGIN_STDEV_STABLE) / (
                    config.MARGIN_STDEV_WIDE - config.MARGIN_STDEV_STABLE)
                stab_pts = config.MARGIN_STABILITY_POINTS * (1 - ratio)
                notes.append("VOLATILE_MARGINS")
        margin_pts = level_pts + trend_pts + stab_pts
    component(
        "margins", margin_pts,
        {"gpm_mean": gpm_mean, "opm_mean": opm_mean, "gpm_slope_per_year": gpm_slope,
         "opm_slope_per_year": opm_slope, "opm_stdev": opm_stdev},
        "GPM=매출총이익/매출, OPM=영업이익/매출; 점수 = 8×OPM수준 + 4×선형회귀 기울기 + 3×안정성",
        "OPM 0.30↑ 만점; 기울기 +0.005/년 만점·−0.005/년 0점; 표준편차 0.02 이하 안정")

    # --- Owner Earnings & 전환율 (15) ------------------------------------
    oe_values = [y["owner_earnings"] for y in window]
    oe_valid = [v for v in oe_values if v is not None]
    conversion_mean = _mean([y["fcf_conversion"] for y in window])
    capex_intensity_mean = _mean([y["capex_intensity"] for y in window])
    oe_ttm = ttm.get("owner_earnings")
    oe_pts = None
    if oe_valid:
        positive_ratio = sum(1 for v in oe_valid if v > 0) / len(oe_valid)
        positive_pts = positive_ratio * config.OE_POSITIVE_ALL_POINTS
        conv_pts = 0.0
        if conversion_mean is not None:
            conv_pts = _clamp(conversion_mean / config.OE_CONVERSION_FULL, 0.0, 1.0) * config.OE_CONVERSION_POINTS
            if conversion_mean < 0.6:
                notes.append("LOW_FCF_CONVERSION")
        capex_pts = 1.0 * config.OE_CAPEX_INTENSITY_POINTS
        if capex_intensity_mean is not None:
            capex_pts = _clamp((1.5 - capex_intensity_mean) / 1.0, 0.0, 1.0) * config.OE_CAPEX_INTENSITY_POINTS
        oe_pts = positive_pts + conv_pts + capex_pts
    component(
        "owner_earnings", oe_pts,
        {"owner_earnings_ttm": oe_ttm, "owner_earnings_mean": _mean(oe_valid),
         "fcf_conversion_mean": conversion_mean, "capex_intensity_mean": capex_intensity_mean,
         "positive_years": sum(1 for v in oe_valid if v > 0), "years": len(oe_valid)},
        "Owner Earnings = OCF − CapEx; 점수 = 5×양(+)연수비율 + 5×min(전환율/0.9,1) + 5×CapEx부담",
        "FCF/순이익 0.9↑ 만점, CapEx/순이익 0.5 이하 만점")

    # --- 주주환원 (10) ----------------------------------------------------
    payout_mean = _mean([y["shareholder_payout"] for y in window])
    share_cagr = gate.get("share_cagr")
    sh_pts = None
    if payout_mean is not None:
        payout_pts = _clamp(payout_mean / config.SH_RETURN_FULL, 0.0, 1.0) * config.SH_RETURN_POINTS
        retire_factor = _clamp((0.01 - (share_cagr or 0.0)) / 0.02, 0.0, 1.0) if share_cagr is not None else 0.0
        sh_pts = payout_pts + retire_factor * config.SH_BUYBACK_RETIRE_POINTS
    component(
        "shareholder_returns", sh_pts,
        {"payout_ratio_mean": payout_mean, "share_cagr": share_cagr,
         "dividends_mean": _mean([y["dividends_used"] for y in window]),
         "buybacks_mean": _mean([y["buybacks_used"] for y in window])},
        "주주환원율 = (배당+자사주매입)/Owner Earnings; 점수 = 6×min(환원율/0.5,1) + 4×주식수 감소",
        "환원율 0.5↑ 만점; 주식수 CAGR −0.01 이하 소각 보너스 만점")

    # --- 재무 건전성 (10) — 최신 공시 잔액(10-Q 우선) ---------------------
    debt = bs["debt"]
    ni_ttm = _num(ttm.get("net_income"))
    cash = bs["cash"]
    debt_ratio = _div(debt, ni_ttm) if (ni_ttm or 0) > 0 else None
    bs_pts = None
    if debt is not None:
        if debt_ratio is not None:
            debt_factor = _interp(debt_ratio, ((0.0, 1.0), (1.0, 1.0), (2.0, 0.85),
                                               (3.5, 0.6), (5.0, 0.25), (6.0, 0.0)))
        elif debt == 0:
            debt_factor = 1.0
        else:
            debt_factor = 0.0
        cash_factor = 0.0
        if cash is not None:
            if debt <= 0 or cash >= debt:
                cash_factor = 1.0
            elif cash >= debt * 0.5:
                cash_factor = 0.6
            elif cash >= debt * 0.2:
                cash_factor = 0.4
            else:
                cash_factor = 0.2
        bs_pts = debt_factor * config.BS_DEBT_POINTS + cash_factor * config.BS_CASH_POINTS
    component(
        "balance_sheet", bs_pts,
        {"total_debt": debt, "cash": cash, "debt_over_net_income": debt_ratio,
         "as_of": bs.get("as_of"), "form": bs.get("form"), "basis": bs.get("basis")},
        "장기부채/순이익 구간점수(6) + 현금/장기부채 비율(4); 부채·현금은 최신 10-Q 잔액",
        "부채/이익 1배 이하 만점, 5배 0.25; 현금이 부채 이상이면 만점")

    # --- 가중 평균(데이터 없는 항목은 분모에서 제외) ----------------------
    available = {k: v for k, v in components.items() if v["score"] is not None}
    total_max = sum(v["max_score"] for v in available.values())
    total_pts = sum(v["score"] for v in available.values())
    score = (total_pts / total_max * 100.0) if total_max > 0 else None
    coverage = _r(total_max / 100.0, 3)
    coverage_ok = coverage is not None and coverage >= config.MIN_MOAT_COVERAGE
    return {
        "total_score": _r(score, 2),
        "max_score": 100,
        "coverage": coverage,
        "min_coverage": config.MIN_MOAT_COVERAGE,
        "coverage_ok": coverage_ok,
        "components": components,
        "notes": sorted(set(notes)),
        "method": "가중 평균 — 산출 가능한 항목의 배점 합으로 재정규화(없는 항목을 0점 처리하지 않음)",
    }


# ---------------------------------------------------------------------------
# 밸류에이션 (안전마진)
# ---------------------------------------------------------------------------
def dcf_value(owner_earnings: float, growth: float, discount: float,
              terminal_growth: float, years: int) -> float | None:
    """2단계 Owner Earnings DCF (1단계 성장 N년 + 영구성장)."""
    if owner_earnings is None or owner_earnings <= 0:
        return None
    if discount <= terminal_growth:
        return None
    pv = 0.0
    oe = owner_earnings
    for t in range(1, years + 1):
        oe = oe * (1.0 + growth)
        pv += oe / ((1.0 + discount) ** t)
    terminal = oe * (1.0 + terminal_growth) / (discount - terminal_growth)
    pv += terminal / ((1.0 + discount) ** years)
    return pv


def valuation(derived: list[dict[str, Any]], ttm: dict[str, Any],
              market_block: dict[str, Any],
              latest_bs: dict[str, Any] | None = None) -> dict[str, Any]:
    price = _num(market_block.get("price"))
    cap = _num(market_block.get("market_cap"))
    shares = _num(market_block.get("shares_used"))
    rf = _num(market_block.get("risk_free_10y"))

    # 1986 OE 는 연차 레코드의 oe_1986(공시 근거가 있는 해만 값이 있다)에서 온다.
    # oe_ttm 은 A(OCF−CapEx) TTM 이며, OE 수익률·스프레드 참고값으로만 쓴다(판정 기준값 아님).
    oe_ttm = _num(ttm.get("owner_earnings"))

    def _recent(key: str, n: int) -> tuple[float | None, list[dict[str, Any]]]:
        window = derived[-n:]
        vals = [_num(y.get(key)) for y in window]
        if len(window) < n or any(v is None for v in vals):
            return None, window
        return sum(vals) / n, window

    def _median(values: list[float]) -> float | None:
        xs = sorted(v for v in values if v is not None)
        if not xs:
            return None
        mid = len(xs) // 2
        return xs[mid] if len(xs) % 2 else (xs[mid - 1] + xs[mid]) / 2.0

    oe_5y, oe_window = _recent("oe_1986", config.OE_BASE_YEARS)
    oe_3y, _ = _recent("oe_1986", config.OE_COMPARE_YEARS)
    oe_median_5y = _median([_num(y.get("oe_1986")) for y in oe_window]) if oe_window else None
    proxy_a_5y, _ = _recent("proxy_a_fcf", config.OE_BASE_YEARS)
    proxy_b_5y, _ = _recent("proxy_b_ocf_minus_da", config.OE_BASE_YEARS)
    oe_negative_years = sum(1 for v in (_num(y.get("oe_1986")) for y in oe_window)
                            if v is not None and v < 0)

    def _oe_gap(year: dict[str, Any]) -> list[str]:
        evidence = year.get("oe_evidence") or {}
        return list(evidence.get("missing") or ["oe_1986"])

    oe_missing = [{"period_end": y["period_end"], "missing": _oe_gap(y)}
                  for y in oe_window if _num(y.get("oe_1986")) is None]
    oe_status = ("complete" if oe_5y is not None
                 else "partial" if any(_num(y.get("oe_1986")) is not None for y in oe_window)
                 else "missing")
    oe_block = {
        "basis": ("1986 서한 Owner Earnings = 보고이익 + D&A(SBC 가산 제외) "
                  "− 유지 CapEx − 유지 운전자본"),
        "status": oe_status,
        "periods_used": [y["period_end"] for y in oe_window],
        "periods_missing": oe_missing,
        "sources": [{
            "period_end": y["period_end"],
            "oe_1986": _r(_num(y.get("oe_1986")), 0),
            "components": (y.get("oe_evidence") or {}).get("components", {}),
            "status": (y.get("oe_evidence") or {}).get("status"),
        } for y in oe_window],
        "average_5y": _r(oe_5y, 0),
        "average_3y": _r(oe_3y, 0),
        "median_5y": _r(oe_median_5y, 0),
        "negative_years_in_window": oe_negative_years,
        "note": ("유지 CapEx·유지 운전자본은 공시 근거가 있는 연도만 넣는다. "
                 "근거가 없으면 0·추정치로 메우지 않고 OE=N/A(판정 HOLD). "
                 "A=OCF−CapEx·B=OCF−D&A 는 교차검증용이며 OE 대체가 아니다."),
    }
    ebit_ttm = _num(ttm.get("operating_income"))
    bs = balance_sheet_snapshot(derived, latest_bs)
    debt = bs["debt"]
    cash = bs["cash"]

    oe_yield = _div(oe_ttm, cap) if cap and cap > 0 else None
    spread = (oe_yield - rf) if (oe_yield is not None and rf is not None) else None
    ev = (cap + (debt or 0.0) - (cash or 0.0)) if cap is not None and debt is not None else None
    ev_ebit = _div(ev, ebit_ttm) if (ebit_ttm or 0) > 0 else None

    # 성장률은 판정 기준값(1986 OE)의 과거 CAGR 에서 낸다. 값이 있는 해만 이어 붙인다.
    oe_pairs = [(y["period_end"], _num(y.get("oe_1986"))) for y in derived[-config.MAX_YEARS:]]
    oe_pairs = [(d, v) for d, v in oe_pairs if v is not None and v > 0]
    oe_cagr = _cagr(oe_pairs[0][1], oe_pairs[-1][1], len(oe_pairs) - 1) if len(oe_pairs) >= 4 else None
    growth_base = (_clamp(oe_cagr * config.DCF_GROWTH_HAIRCUT, 0.0, config.DCF_MAX_STAGE1_GROWTH)
                   if oe_cagr is not None else 0.0)

    scenarios: dict[str, Any] = {}
    intrinsic: dict[str, Any] = {"low": None, "base": None, "high": None}
    margins: dict[str, Any] = {"base": None, "conservative": None}
    dcf_status, dcf_reason = "ok", None
    if oe_5y is None:
        dcf_status, dcf_reason = "unavailable", "OE_UNVERIFIED"
    elif oe_5y <= 0:
        dcf_status, dcf_reason = "unavailable", "NEGATIVE_OWNER_EARNINGS"
    elif rf is None:
        dcf_status, dcf_reason = "unavailable", "MISSING_RISK_FREE"
    elif not shares:
        dcf_status, dcf_reason = "unavailable", "MISSING_SHARES"

    if dcf_status == "ok":
        for name, (g_mult, r_delta) in config.DCF_SCENARIOS.items():
            g = min(growth_base * g_mult, config.DCF_BULL_GROWTH_CAP)
            r = max(rf + config.DCF_ERP + r_delta, config.DCF_MIN_DISCOUNT)
            total = dcf_value(oe_5y, g, r, config.DCF_TERMINAL_GROWTH, config.DCF_STAGE1_YEARS)
            per_share = total / shares if (total is not None and shares) else None
            scenarios[name] = {
                "growth_stage1": _r(g),
                "discount_rate": _r(r),
                "equity_value": _r(total, 0),
                "value_per_share": _r(per_share, 2),
            }
        intrinsic = {
            "low": scenarios["bear"]["value_per_share"],
            "base": scenarios["base"]["value_per_share"],
            "high": scenarios["bull"]["value_per_share"],
        }
        if price is not None:
            for key, scen in (("base", "base"), ("conservative", "bear")):
                v = scenarios[scen]["value_per_share"]
                if v:
                    margins[key] = _r((v - price) / v, 4)

    # 민감도 — 판정 규약(1단계 §3.4.2)의 스트레스 5종 + 병기용 비교값
    sensitivities: dict[str, Any] = {}
    stress: dict[str, Any] = {}
    cross_check: dict[str, Any] = {}
    period_checks: dict[str, Any] = {}
    assumption_sensitive = False
    if dcf_status == "ok" and price is not None:
        r0 = max((rf or 0) + config.DCF_ERP, config.DCF_MIN_DISCOUNT)

        def _margin(cf: Any, g: float = growth_base, r: float = r0,
                    tg: float = config.DCF_TERMINAL_GROWTH,
                    years: int = config.DCF_STAGE1_YEARS) -> float | None:
            if cf is None or not shares:
                return None
            total = dcf_value(cf, g, r, tg, years)
            v = total / shares if total is not None and shares else None
            return _r((v - price) / v, 4) if v else None

        a_margin, b_margin = _margin(proxy_a_5y), _margin(proxy_b_5y)
        ab_present = a_margin is not None and b_margin is not None
        low_side = min(a_margin, b_margin) if ab_present else None
        straddle = bool(ab_present and low_side < config.SAFETY_MARGIN_TARGET <= max(a_margin, b_margin))
        sensitivities = {
            "bear": margins.get("conservative"),
            "terminal_growth_0": _margin(oe_5y, tg=0.0),
            "terminal_growth_2_5": _margin(oe_5y, tg=0.025),
            "discount_plus_1pp": _margin(oe_5y, r=r0 + 0.01),
            "discount_minus_1pp": _margin(oe_5y, r=max(r0 - 0.01, config.DCF_MIN_DISCOUNT)),
            "proxy_ab_a": a_margin,
            "proxy_ab_b": b_margin,
            "proxy_ab_low": low_side,
            "oe_3y_average": _margin(oe_3y),
            "oe_5y_median": _margin(oe_median_5y),
            "period_10y": _margin(oe_5y, years=10),
        }
        for name in ("bear", "terminal_growth_0", "discount_plus_1pp", "proxy_ab_low", "oe_3y_average"):
            value = sensitivities.get(name)
            stress[name] = {
                "margin": value,
                "floor": config.OE_STRESS_FLOOR,
                "status": "missing" if value is None else ("pass" if value >= config.OE_STRESS_FLOOR else "fail"),
            }
        cross_check = {
            "a_ocf_minus_capex_5y": _r(proxy_a_5y, 0),
            "b_ocf_minus_da_5y": _r(proxy_b_5y, 0),
            "a_margin": a_margin,
            "b_margin": b_margin,
            "both_present": ab_present,
            "low_side_margin": low_side,
            "straddles_safety_margin": straddle,
            "status": ("missing" if not ab_present else
                       "straddle" if straddle else "ok"),
        }
        m3, m10 = sensitivities.get("oe_3y_average"), sensitivities.get("period_10y")
        base_m = margins.get("base")
        split_3y_5y = bool(
            base_m is not None and m3 is not None and (
                (base_m >= config.SAFETY_MARGIN_TARGET) != (m3 >= config.SAFETY_MARGIN_TARGET)
                or (base_m >= config.OE_STRESS_FLOOR) != (m3 >= config.OE_STRESS_FLOOR)))
        period_checks = {
            "base_5y": base_m,
            "base_3y": m3,
            "base_10y": m10,
            "split_3y_5y": split_3y_5y,
            "pass_only_at_10y": bool(
                base_m is not None and m10 is not None
                and base_m < config.SAFETY_MARGIN_TARGET <= m10),
        }
        assumption_sensitive = bool(
            straddle or split_3y_5y
            or any(item["status"] == "fail" for item in stress.values()))
    return {
        "price": _r(price, 2),
        "price_as_of": market_block.get("price_as_of"),
        "price_is_delayed": market_block.get("price_is_delayed"),
        "market_cap": _r(cap, 0),
        "market_cap_basis": market_block.get("market_cap_basis"),
        # v3.3.3 P0-1: 시총 N/A 사유(오래된 주식수·다중 클래스 환산 불가·시세/주식수 결측)
        "market_cap_status": market_block.get("market_cap_status"),
        "market_cap_reason": market_block.get("market_cap_reason"),
        "market_cap_reason_detail": {
            "reason": market_block.get("market_cap_reason"),
            "price_date": market_block.get("market_cap_price_date"),
            "shares_age_days": market_block.get("market_cap_shares_age_days"),
            "max_shares_age_days": market_block.get("market_cap_max_shares_age_days"),
            "rejections": market_block.get("market_cap_rejections") or [],
        },
        "shares_basis": market_block.get("shares_basis"),
        "owner_earnings_ttm": _r(oe_ttm, 0),
        "owner_earnings_yield": _r(oe_yield, 6),
        "risk_free_10y": _r(rf, 6),
        "owner_earnings_spread": _r(spread, 6),
        "enterprise_value": _r(ev, 0),
        "ebit_ttm": _r(ebit_ttm, 0),
        "ev_over_ebit": _r(ev_ebit, 2),
        "balance_sheet_basis": {
            "basis": bs.get("basis"), "as_of": bs.get("as_of"), "form": bs.get("form"),
            "total_debt": _r(debt, 0), "cash": _r(cash, 0),
            "note": (f"EV = 시총 + 장기부채 − 현금 (부채·현금 = {bs.get('basis_note')} "
                     f"· {_bs_label(bs)})"),
        },
        "dcf": {
            "status": dcf_status,
            "reason": dcf_reason,
            "model": ("1986 Owner Earnings DCF: 1단계 "
                      f"{config.DCF_STAGE1_YEARS}년 성장 후 영구성장 {config.DCF_TERMINAL_GROWTH}"),
            "oe": oe_block,
            "assumptions": {
                "judgment_input": "1986 OE 5년 평균(공시 근거 있는 연도만)",
                "owner_earnings_ttm_proxy_a": _r(oe_ttm, 0),
                "historical_oe_cagr": _r(oe_cagr, 6),
                "growth_haircut": config.DCF_GROWTH_HAIRCUT,
                "stage1_growth_base": _r(growth_base, 6),
                "stage1_years": config.DCF_STAGE1_YEARS,
                "stage1_years_sensitivity": 10,
                "terminal_growth": config.DCF_TERMINAL_GROWTH,
                "terminal_growth_sensitivity": [0.0, 0.025],
                "equity_risk_premium": config.DCF_ERP,
                "min_discount_rate": config.DCF_MIN_DISCOUNT,
                "rate_formula": "r0 = max(8%, 10년 국채 + 4.5%), 민감도 r0 ± 1%p",
                "risk_free_10y": _r(rf, 6),
                "sbc_treatment": "SBC 는 실제 경제적 비용이므로 D&A 가산에 포함하지 않는다(팀 설계 선택)",
            },
            "scenarios": scenarios,
            "intrinsic_value_per_share": intrinsic,
            "safety_margin": margins,
            "sensitivities": sensitivities,
            "stress_checks": stress,
            "cross_check": cross_check,
            "period_checks": period_checks,
            "assumption_sensitive": assumption_sensitive,
            "cash_flow_inputs": {
                "oe_1986_5y_average": _r(oe_5y, 0),
                "oe_1986_3y_average": _r(oe_3y, 0),
                "oe_1986_5y_median": _r(oe_median_5y, 0),
                "proxy_a_fcf_5y_average": _r(proxy_a_5y, 0),
                "proxy_b_ocf_minus_da_5y_average": _r(proxy_b_5y, 0),
            },
            "note": ("판정용 현금흐름은 1986 OE(공시 근거 있는 연도) 5년 평균이다. "
                     "과거 OE CAGR의 60%만 반영하고 1단계 성장 상한 0.08을 둔다. "
                     "A·B 는 교차검증용 대리지표이며 OE 대체가 아니다. "
                     "ERP·영구성장·할인율 하한은 config.py 고정 가정. 시세·금리가 null이면 계산하지 않음."),
            "disclaimer": config.DCF_DISCLAIMER,
        },
    }


# ---------------------------------------------------------------------------
# 종합 판정
# ---------------------------------------------------------------------------
def _margin_score(margin: float | None) -> float | None:
    return None if margin is None else _clamp((margin + 0.10) / 0.60, 0.0, 1.0) * 100.0


def _spread_score(spread: float | None) -> float | None:
    return None if spread is None else _clamp((spread + 0.02) / 0.07, 0.0, 1.0) * 100.0


def verdict(gate: dict[str, Any], moat: dict[str, Any], val: dict[str, Any],
            *, missing_core_inputs: list[str] | None = None,
            evidence_mismatch: bool = False) -> dict[str, Any]:
    quality = moat.get("total_score")
    dcf = val.get("dcf", {})
    margin = _num((dcf.get("safety_margin") or {}).get("base"))
    bear_margin = _num((dcf.get("safety_margin") or {}).get("conservative"))
    spread = val.get("owner_earnings_spread")

    # Do not reweight a partial valuation (or substitute quality for the total).
    m_score, s_score = _margin_score(margin), _spread_score(spread)
    cap_missing = "market_cap" in val and _num(val.get("market_cap")) is None
    val_score = (m_score * 2 + s_score) / 3 if (
        not cap_missing and m_score is not None and s_score is not None
        and dcf.get("status") == "ok"
    ) else None
    val["valuation_score"] = _r(val_score, 2)
    coverage = moat.get("coverage")
    low_coverage = coverage is not None and coverage < config.MIN_MOAT_COVERAGE
    core_missing = [str(f) for f in (missing_core_inputs or [])]
    missing_gate_checks = [check["code"] for check in gate.get("checks", [])
                           if check.get("status") == "UNAVAILABLE" and check.get("code")]
    blocked = bool(core_missing or low_coverage or quality is None or val_score is None
                   or evidence_mismatch or missing_gate_checks or gate.get("status") == "UNAVAILABLE")
    total_score = quality * 0.70 + val_score * 0.30 if not blocked else None

    codes: list[str] = []
    warnings: list[str] = list(gate.get("warnings", [])) + list(moat.get("notes", []))

    # 1단계 확정 판정 규약(§3.4.2) — PASS 는 base ≥ 20% 그리고 스트레스 5종 각각 ≥ 0%.
    stress = dcf.get("stress_checks") or {}
    cross_check = dcf.get("cross_check") or {}
    period_checks = dcf.get("period_checks") or {}
    stress_fail = [name for name, item in stress.items() if item.get("status") == "fail"]
    stress_missing = [name for name, item in stress.items() if item.get("status") == "missing"]
    # dcf 블록에 cross_check 가 아예 없는 옛 호출은 '모름'으로 두고, 명시적 누락만 막는다.
    ab_missing = cross_check.get("both_present") is False
    ab_straddle = bool(cross_check.get("straddles_safety_margin"))
    period_split = bool(period_checks.get("split_3y_5y"))
    thin_margin = margin is not None and margin < config.SAFETY_MARGIN_TARGET

    if gate["status"] == "FAIL":
        # 확인된 FAIL 은 근거가 비어 있어도 FAIL 로 유지한다(HOLD 로 덮지 않음).
        label = "FAIL"
        codes.extend(gate.get("fail_codes", []))
        codes.append("QUALITY_BELOW_THRESHOLD")
    elif blocked:
        label = "HOLD"
        codes.append("INSUFFICIENT_DATA")
        # 근거가 비어 있어도, 함께 확인된 가정 민감 사유는 집계에 남긴다(중복 사유 표기).
        if thin_margin:
            codes.append("THIN_SAFETY_MARGIN")
        if ab_straddle:
            codes.append("PROXY_AB_STRADDLE")
        if period_split:
            codes.append("OE_PERIOD_SPLIT")
        if stress_fail:
            codes.append("STRESS_FLOOR_NEGATIVE")
        if gate["status"] == "FAIL":
            codes.extend(gate.get("fail_codes", []))
    elif ab_missing or stress_missing:
        # A·B 한쪽 누락(또는 스트레스 입력 누락) — PASS·WATCH 판정 근거가 부족하다(근거 부족 HOLD).
        label = "HOLD"
        codes.append("AB_INPUT_MISSING")
    elif (total_score is not None and total_score >= config.VERDICT_SCORE_PASS
          and margin is not None and margin >= config.SAFETY_MARGIN_TARGET
          and not stress_fail and not ab_straddle and not period_split):
        label = "PASS"
        codes.append("UNDERVALUED_QUALITY")
    elif thin_margin or stress_fail or ab_straddle or period_split:
        # 가정 민감도 HOLD — base 20% 미만, 스트레스 하한 < 0%, A·B 문턱 걸침, 3년/5년 판정 갈림.
        # 발굴 후보는 유지하고 판정만 HOLD 로 둔다(가정이 바뀌면 판정이 바뀐다).
        label = "HOLD"
        if thin_margin:
            codes.append("THIN_SAFETY_MARGIN")
        if stress_fail:
            codes.append("STRESS_FLOOR_NEGATIVE")
            codes.append("ASSUMPTION_SENSITIVE")
        if ab_straddle:
            codes.append("PROXY_AB_STRADDLE")
        if period_split:
            codes.append("OE_PERIOD_SPLIT")
    elif total_score >= config.VERDICT_SCORE_WATCH:
        label = "WATCH"
        codes.append("GATE_PASSED")
        if total_score < config.VERDICT_SCORE_PASS:
            codes.append("SCORE_BELOW_PASS")
    else:
        label = "FAIL"
        codes.append("QUALITY_BELOW_THRESHOLD")

    if dcf.get("status") != "ok":
        codes.append(dcf.get("reason") or "INSUFFICIENT_DATA")
    elif margin is None:
        codes.append("MISSING_MARKET_PRICE")
    if val_score is None:
        codes.append("VALUATION_INCOMPLETE")
    if low_coverage:
        codes.append("LOW_COVERAGE")
    if cap_missing:
        if val.get("market_cap_reason") == "stale_shares":
            codes.append("STALE_SHARES")
        codes.append("MARKET_CAP_NA")
    if core_missing:
        codes.append("MISSING_CORE_INPUT")
    if evidence_mismatch:
        codes.append("EVIDENCE_MISMATCH")
    if missing_gate_checks:
        codes.append("GATE_INPUT_MISSING")
    required_core = list(config.CORE_INPUT_FIELDS)
    core_present = [f for f in required_core if f not in core_missing]
    core_inputs = {
        "required": required_core,
        "present": core_present,
        "missing": core_missing,
        "coverage": (_r(len(core_present) / len(required_core), 3) if required_core else None),
    }

    unique_codes = list(dict.fromkeys(codes))
    reasons = [config.REASON_CODES[c]["label"] for c in unique_codes if c in config.REASON_CODES]
    # HOLD 사유를 근거 부족 / 가정 민감도로 나눈다(중복 사유는 양쪽에 모두 남기고,
    # 대표 범주는 근거 부족 우선 — 데이터가 없으면 가정을 논할 수 없기 때문).
    hold_breakdown = {"evidence": [], "assumption": []}
    for code in unique_codes:
        if label != "HOLD":
            break
        category = config.HOLD_REASON_CATEGORY.get(code)
        if category:
            hold_breakdown[category].append(code)
    hold_category = ("evidence" if hold_breakdown["evidence"] else
                     "assumption" if hold_breakdown["assumption"] else None)
    if label == "HOLD" and hold_category is None:
        hold_category = "evidence"
        hold_breakdown["evidence"].append("INSUFFICIENT_DATA")
    return {
        "label": label,
        "hold_category": hold_category if label == "HOLD" else None,
        "hold_category_label": (config.HOLD_CATEGORY_LABELS.get(hold_category)
                                if label == "HOLD" and hold_category else None),
        "hold_reasons": {k: [{"code": c, "label": config.REASON_CODES.get(c, {}).get("label", c)}
                             for c in v] for k, v in hold_breakdown.items()},
        "stress_checks": stress,
        "assumption_sensitive": bool(dcf.get("assumption_sensitive")),
        "total_score": _r(total_score, 2),
        "quality_score": _r(quality, 2),
        "valuation_score": _r(val.get("valuation_score"), 2),
        "safety_margin": margin,
        "coverage": coverage,
        "min_coverage": config.MIN_MOAT_COVERAGE,
        "low_coverage": low_coverage,
        "missing_core_inputs": core_missing,
        "missing_gate_checks": missing_gate_checks,
        "core_inputs": core_inputs,
        "market_cap_na": ("market_cap" in val and _num(val.get("market_cap")) is None),
        "market_cap_reason": val.get("market_cap_reason"),
        "reason_codes": unique_codes,
        "reasons": reasons,
        "warnings": sorted(set(warnings)),
        "thresholds": {
            "pass_score": config.VERDICT_SCORE_PASS,
            "watch_score": config.VERDICT_SCORE_WATCH,
            "safety_margin_target": config.SAFETY_MARGIN_TARGET,
            "coverage": coverage,
            "min_coverage": config.MIN_MOAT_COVERAGE,
            "max_shares_age_days": config.MAX_SHARES_AGE_DAYS,
        },
    }


# ---------------------------------------------------------------------------
# evidence — 수치 하나하나의 출처(tag)·기간·제출일·산식·검증상태
# ---------------------------------------------------------------------------
EVIDENCE_LABELS: dict[str, str] = {
    "revenue": "매출",
    "operating_income": "영업이익",
    "net_income": "순이익",
    "ocf": "영업활동현금흐름(OCF)",
    "capex": "자본적지출(CapEx)",
    "owner_earnings": "Owner Earnings",
    "equity": "자기자본",
    "long_term_debt": "장기부채(총부채 기준)",
    "cash": "현금성자산",
}

def _sums(a: Any, b: Any, *, tolerance_abs: float = 1.0) -> bool | None:
    """두 금액이 같은 값인지(반올림 오차 1 USD 허용). 하나라도 없으면 None."""
    x, y = _num(a), _num(b)
    if x is None or y is None:
        return None
    return abs(x - y) <= tolerance_abs + 1e-9 * max(abs(x), abs(y))


def _check_row(name: str, passed: bool | None, *, expected: Any = None,
               actual: Any = None, note: str | None = None) -> dict[str, Any]:
    return {
        "check": name,
        "status": "skipped" if passed is None else ("pass" if passed else "fail"),
        "expected": _r(_num(expected), 0) if expected is not None else None,
        "actual": _r(_num(actual), 0) if actual is not None else None,
        "note": note,
    }


def _status_from_checks(value: Any, checks: list[dict[str, Any]]) -> str:
    """verified / value_present / mismatch / NOT_EVALUABLE.

    v3.3.3 P0-2: `verified` 는 checks 가 비어 있지 않고 실제 통과(pass)한 검사가 1개 이상 있을
    때만 부여한다. checks 가 없거나 전부 skipped 이면 '값 있음·미검증(value_present)' 이다.
    결측은 추정하지 않고 '평가 불가(NOT_EVALUABLE)' 로 남긴다.
    """
    if value is None:
        return "NOT_EVALUABLE"
    if any(c.get("status") == "fail" for c in checks):
        return "mismatch"
    if any(c.get("status") == "pass" for c in checks):
        return "verified"
    return "value_present"


def build_evidence(financials: dict[str, Any], ttm: dict[str, Any],
                   latest_bs: dict[str, Any] | None,
                   derived: list[dict[str, Any]] | None = None,
                   *, filed_cutoff: str | None = None) -> dict[str, Any]:
    """핵심 지표 9개의 `evidence` 블록을 만든다.

    각 항목은 ``tag``(원공시 XBRL 태그) · ``period``(기간 종료일) · ``filed``(제출일) ·
    ``formula``(산식) · ``raw_inputs``(산식에 넣은 원값) · ``verification_status``
    (``verified`` / ``mismatch`` / ``NOT_EVALUABLE``) 를 갖는다. 내부 일관성 검사가
    어긋나면 ``checks`` 에 ``fail`` 이 남고 상태가 ``mismatch`` 가 된다.

    결측은 ``NOT_EVALUABLE`` 이며 0·추정치를 넣지 않는다(계약 §1-2).
    """
    flows = financials.get("flows") or {}
    instants = financials.get("instants") or {}
    per_metric = ttm.get("per_metric") or {}
    bs = latest_bs or {}
    bs_status = bs.get("status")
    # 판정에 실제로 쓴 잔액(최신 10-Q 우선, 없으면 회계연도 말) — evidence 도 같은 값을 보여 준다.
    snap = balance_sheet_snapshot(derived or [], latest_bs)
    metrics: dict[str, Any] = {}

    def flow_item(name: str, formula: str, extra_checks: list[dict[str, Any]] | None = None,
                  raw_extra: dict[str, Any] | None = None, value_override: Any = None) -> None:
        block = per_metric.get(name) or {}
        ttm_block = (flows.get(name) or {}).get("ttm") or {}
        value = _num(block.get("value")) if value_override is None else _num(value_override)
        components = ttm_block.get("components") or {}
        checks: list[dict[str, Any]] = []
        if ttm_block.get("method") == "fy_plus_ytd_minus_prior_ytd" and components:
            expected = (_num(components.get("fiscal_year_value")) or 0.0) \
                + (_num(components.get("ytd_value")) or 0.0) \
                - (_num(components.get("prior_ytd_value")) or 0.0)
            checks.append(_check_row("ttm_components_sum", _sums(expected, value),
                                     expected=expected, actual=value,
                                     note="TTM = 직전 회계연도 + YTD − 전년 동기 YTD"))
        checks.extend(extra_checks or [])
        raw_inputs = {
            "tag": block.get("tag"),
            "method": ttm_block.get("method"),
            "basis_type": ttm_block.get("basis_type") or block.get("basis_type"),
            "accn": ttm_block.get("accn"),
            "frame": ttm_block.get("frame"),
            "components": components or None,
            "ttm_quarters": block.get("ttm_quarters") or ttm_block.get("ttm_quarters") or [],
        }
        if raw_extra:
            raw_inputs.update(raw_extra)
        status = _status_from_checks(value, checks)
        reason = None
        if status == "NOT_EVALUABLE":
            reason = (ttm_block.get("reason")
                      or ("no_tag" if not block.get("tag") else "no_ttm_value"))
        source_entry = lineage_entry(
            tag=block.get("tag") or ttm_block.get("tag"),
            accn=ttm_block.get("accn"),
            form=ttm_block.get("form"),
            filed=ttm_block.get("filed"),
            period_end=block.get("period_end") or ttm_block.get("period_end"),
        )
        metrics[name] = {
            "label": EVIDENCE_LABELS[name],
            "value": value,
            "unit": "USD",
            "tag": block.get("tag"),
            "period": block.get("period_end") or ttm_block.get("period_end"),
            "form": ttm_block.get("form"),
            "filed": ttm_block.get("filed"),
            "accn": ttm_block.get("accn"),
            "source_lineage": dedupe_lineage([source_entry]),
            "formula": formula,
            "raw_inputs": raw_inputs,
            "checks": checks,
            "verification_status": status,
            "reason": reason,
        }

    def instant_item(name: str, formula: str, value: Any, tag: Any, period: Any,
                     filed: Any, form: Any, raw_inputs: dict[str, Any],
                     checks: list[dict[str, Any]] | None = None, reason: str | None = None,
                     accn: str | None = None,
                     source_lineage: list[dict[str, Any]] | None = None) -> None:
        checks = checks or []
        status = _status_from_checks(_num(value), checks)
        entries = dedupe_lineage(source_lineage or [lineage_entry(
            tag=tag, accn=accn, form=form, filed=filed, period_end=period)])
        metrics[name] = {
            "label": EVIDENCE_LABELS[name],
            "value": _num(value),
            "unit": "USD",
            "tag": tag,
            "period": period,
            "form": form,
            "filed": filed,
            "accn": accn if accn is not None else (entries[0].get("accn") if entries else None),
            "source_lineage": entries,
            "formula": formula,
            "raw_inputs": raw_inputs,
            "checks": checks,
            "verification_status": status,
            "reason": reason if status == "NOT_EVALUABLE" else None,
        }

    def _inst_accn(field_block: dict[str, Any], inst_block: dict[str, Any],
                   period: Any) -> str | None:
        if field_block.get("accn"):
            return field_block.get("accn")
        for row in inst_block.get("annual") or []:
            if row.get("period_end") == period:
                return row.get("accn")
        return None

    # --- 손익·현금흐름(TTM) -------------------------------------------------
    flow_item("revenue", "TTM 매출 (10-K 확정치 + 최신 10-Q YTD − 전년 동기 YTD)")
    flow_item("operating_income", "TTM 영업이익 — OperatingIncomeLoss 우선, 끊기면 세전이익으로 폴백")
    flow_item("net_income", "TTM 순이익 — NetIncomeLoss 우선, 없으면 보통주 귀속 순이익")
    flow_item("ocf", "TTM 영업활동현금흐름 — NetCashProvidedByUsedInOperatingActivities")
    flow_item("capex", "TTM 자본적지출 — PaymentsToAcquirePropertyPlantAndEquipment 계열")

    ocf_value = _num((per_metric.get("ocf") or {}).get("value"))
    capex_value = _num((per_metric.get("capex") or {}).get("value"))
    oe_value = _num(ttm.get("owner_earnings"))
    oe_expected = (None if ocf_value is None or capex_value is None else ocf_value - capex_value)
    flow_item("owner_earnings", "Owner Earnings = OCF − CapEx (TTM)",
              extra_checks=[_check_row("ocf_minus_capex", _sums(oe_expected, oe_value),
                                       expected=oe_expected, actual=oe_value,
                                       note="OCF − CapEx 가 owner_earnings_ttm 과 같아야 함")],
              raw_extra={"ocf": ocf_value, "capex": capex_value,
                         "ocf_tag": (per_metric.get("ocf") or {}).get("tag"),
                         "capex_tag": (per_metric.get("capex") or {}).get("tag")},
              value_override=oe_value)
    oe_ocf = (flows.get("ocf") or {}).get("ttm") or per_metric.get("ocf") or {}
    oe_capex = (flows.get("capex") or {}).get("ttm") or per_metric.get("capex") or {}
    metrics["owner_earnings"]["tag"] = (
        f"{per_metric.get('ocf', {}).get('tag')} − {per_metric.get('capex', {}).get('tag')}"
        if per_metric.get("ocf", {}).get("tag") and per_metric.get("capex", {}).get("tag") else None)
    metrics["owner_earnings"]["period"] = oe_ocf.get("period_end")
    metrics["owner_earnings"]["form"] = oe_ocf.get("form")
    metrics["owner_earnings"]["filed"] = oe_ocf.get("filed")
    metrics["owner_earnings"]["accn"] = oe_ocf.get("accn")
    metrics["owner_earnings"]["source_lineage"] = dedupe_lineage([
        lineage_entry(tag=oe_ocf.get("tag") or per_metric.get("ocf", {}).get("tag"),
                      accn=oe_ocf.get("accn"), form=oe_ocf.get("form"),
                      filed=oe_ocf.get("filed"), period_end=oe_ocf.get("period_end")),
        lineage_entry(tag=oe_capex.get("tag") or per_metric.get("capex", {}).get("tag"),
                      accn=oe_capex.get("accn"), form=oe_capex.get("form"),
                      filed=oe_capex.get("filed"), period_end=oe_capex.get("period_end")),
    ])

    revenue_value = _num((per_metric.get("revenue") or {}).get("value"))
    gp_value = _num((per_metric.get("gross_profit") or {}).get("value"))
    gp_check = None if (revenue_value is None or gp_value is None) else gp_value <= revenue_value
    metrics["revenue"]["checks"].append(_check_row(
        "gross_profit_le_revenue", gp_check, expected=revenue_value, actual=gp_value,
        note="매출총이익 ≤ 매출 (총이익 태그가 매출보다 크면 단위·태그 오류)"))
    metrics["revenue"]["raw_inputs"]["gross_profit"] = gp_value
    metrics["revenue"]["raw_inputs"]["gross_profit_tag"] = (per_metric.get("gross_profit") or {}).get("tag")
    metrics["revenue"]["verification_status"] = _status_from_checks(revenue_value, metrics["revenue"]["checks"])

    # --- 재무상태표(최신 분기 잔액) -----------------------------------------
    def field(name: str) -> dict[str, Any]:
        return (bs.get("fields") or {}).get(name) or {}

    eq = field("equity")
    equity_value = _num(snap.get("equity"))
    instants_equity = instants.get("equity") or {}
    equity_period = eq.get("period_end") or snap.get("as_of") or (
        derived[-1]["period_end"] if derived else None)
    equity_filed = eq.get("filed")
    equity_form = eq.get("form") or snap.get("form")
    if equity_filed is None and derived:
        equity_filed = derived[-1].get("equity__filed")
    equity_accn = _inst_accn(eq, instants_equity, equity_period)
    equity_tag = eq.get("tag") or instants_equity.get("tag")
    instant_item(
        "equity", "자기자본 — StockholdersEquity (최신 공시 잔액, 10-Q 우선)", equity_value,
        equity_tag, equity_period, equity_filed, equity_form,
        {"basis": snap.get("basis") or "latest_balance_sheet_snapshot",
         "snapshot_status": bs_status,
         "field_status": eq.get("status"),
         "snapshot_status_of_field": eq.get("snapshot_status"),
         "period_mix": snap.get("period_mix") or bs.get("period_mix")},
        reason=("balance_sheet_unavailable" if bs_status != "ok" else "no_equity_field"),
        accn=equity_accn,
        source_lineage=[lineage_entry(tag=equity_tag, accn=equity_accn, form=equity_form,
                                      filed=equity_filed, period_end=equity_period)],
    )

    ltd_nc, ltd_c = field("long_term_debt_noncurrent"), field("long_term_debt_current")
    short = field("short_term_debt")
    used_fields = bs.get("debt_components_used")
    if used_fields is not None:
        ltd_nc = ltd_nc if "long_term_debt_noncurrent" in used_fields else {}
        ltd_c = ltd_c if "long_term_debt_current" in used_fields else {}
        short = short if "short_term_debt" in used_fields else {}
    debt_value = _num(snap.get("debt"))
    long_term = (None if _num(ltd_nc.get("value")) is None and _num(ltd_c.get("value")) is None
                 else (_num(ltd_nc.get("value")) or 0.0) + (_num(ltd_c.get("value")) or 0.0))
    debt_expected = (None if long_term is None and _num(short.get("value")) is None
                     else (long_term or 0.0) + (_num(short.get("value")) or 0.0))
    if snap.get("basis") != "latest_balance_sheet_snapshot":
        debt_expected = None  # historical fallback does not use the latest snapshot components
    debt_tags = [t for t in (ltd_nc.get("tag"), ltd_c.get("tag"), short.get("tag")) if t]
    debt_entries = [
        lineage_entry(tag=fld.get("tag"), accn=fld.get("accn"),
                      form=fld.get("form") or snap.get("form"), filed=fld.get("filed"),
                      period_end=fld.get("period_end") or snap.get("as_of"))
        for fld in (ltd_nc, ltd_c, short)
        if fld.get("status") == "ok" and fld.get("value") is not None
    ]
    if not debt_entries:
        debt_entries = [lineage_entry(tag=" + ".join(debt_tags) if debt_tags else None,
                                      form=snap.get("form"), filed=bs.get("filed"),
                                      period_end=snap.get("as_of"))]
    debt_accn = next((e.get("accn") for e in debt_entries if e.get("accn")), None)
    instant_item(
        "long_term_debt",
        "총부채 = 장기부채(비유동+유동) + 단기차입 — 부채상환연수·EV 분자",
        debt_value, " + ".join(debt_tags) if debt_tags else None,
        ltd_nc.get("period_end") or ltd_c.get("period_end") or snap.get("as_of"),
        ltd_nc.get("filed"), ltd_nc.get("form") or snap.get("form"),
        {"long_term_debt": long_term,
         "long_term_debt_noncurrent": (_num(ltd_nc.get("value")) if not bs.get("debt_base_is_total") else None),
         "long_term_debt_aggregate": (_num(ltd_nc.get("value")) if bs.get("debt_base_is_total") else None),
         "long_term_debt_current": _num(ltd_c.get("value")),
         "short_term_debt": _num(short.get("value")),
         "long_term_debt_noncurrent_tag": ltd_nc.get("tag"),
         "long_term_debt_current_tag": ltd_c.get("tag"),
         "short_term_debt_tag": short.get("tag"),
         "basis": snap.get("basis") or "latest_balance_sheet_snapshot",
         "excluded_stale_fields": bs.get("excluded_stale_fields") or []},
        checks=[_check_row("debt_components_sum", _sums(debt_expected, debt_value),
                           expected=debt_expected, actual=debt_value,
                           note="장기부채 + 단기차입 = total_debt")],
        reason=("balance_sheet_unavailable" if bs_status != "ok" else "no_debt_field"),
        accn=debt_accn,
        source_lineage=debt_entries,
    )

    # --- 현금: 값과 출처(기간·접수번호·서식·제출일)를 **같은 공시**에서만 고른다 ---------
    #  분기 현금이 없어 연간(10-K) 현금으로 대체되는 경우에도, 그 300 이 들어 있는 연간 공시의
    #  기간·accn·form·filed 만 붙인다. 다른 분기 공시(10-Q)의 accn 을 값에 덮어쓰지 않는다.
    cash_field = field("cash")
    instants_cash = instants.get("cash") or {}
    cash_value = _num(snap.get("cash"))
    cash_tag = cash_field.get("tag") or instants_cash.get("tag")
    last_year = derived[-1] if derived else {}
    annual_cash = _num(last_year.get("cash"))

    def _cash_row(period: Any, value: Any) -> dict[str, Any]:
        """연차 시계열에서 그 기간·그 값을 가진 사실 한 행(계보 전부 포함)을 찾는다."""
        for row in instants_cash.get("annual") or []:
            if (str(row.get("period_end") or "")[:10] == str(period or "")[:10]
                    and _num(row.get("value")) == value):
                return row
        return {}

    provenance: dict[str, Any] = {}
    cash_basis: str | None = None
    if cash_value is not None:
        if _num(cash_field.get("value")) == cash_value and cash_field.get("period_end"):
            provenance = {"value": cash_value, "tag": cash_field.get("tag") or cash_tag,
                          "period_end": str(cash_field.get("period_end"))[:10],
                          "filed": cash_field.get("filed"), "form": cash_field.get("form"),
                          "accn": cash_field.get("accn"),
                          "source_basis": "latest_balance_sheet_snapshot"}
        elif annual_cash == cash_value:
            period = (str(last_year.get("cash_period_end") or last_year.get("period_end") or "")[:10])
            row = _cash_row(period, cash_value) if instants_cash and not last_year.get("cash_tag") else {}
            provenance = {
                "value": cash_value, "tag": last_year.get("cash_tag") or cash_tag, "period_end": period,
                "filed": row.get("filed") or last_year.get("cash_filed"),
                "form": row.get("form") or last_year.get("cash_form"),
                "accn": row.get("accn") or last_year.get("cash_accn"),
                "source_basis": ("annual_fiscal_year_end_fallback"
                                   if snap.get("basis") == "latest_balance_sheet_snapshot"
                                   else "latest_fiscal_year_end"),
            }
        else:
            provenance = {"value": cash_value, "tag": cash_tag, "period_end": None,
                          "filed": None, "form": None, "accn": None,
                          "source_basis": "unidentified"}
    cash_period = provenance.get("period_end")
    cash_form = provenance.get("form")
    cash_accn = provenance.get("accn")
    cash_filed = provenance.get("filed")
    cash_basis = provenance.get("source_basis")
    lineage_missing = [key for key in ("period_end", "accn", "form", "filed")
                       if provenance.get(key) in (None, "")] if provenance else []
    cash_lineage = ({
        "status": "same_filing" if not lineage_missing else "incomplete",
        "basis": cash_basis,
        "missing": lineage_missing,
        "snapshot_as_of": snap.get("as_of"),
        "snapshot_form": snap.get("form"),
        "note": ("값·기간·접수번호·서식·제출일을 같은 공시에서 고른다"
                 if provenance else "현금 값 없음"),
    } if provenance else None)
    instant_item(
        "cash", "현금성자산 — CashAndCashEquivalentsAtCarryingValue (최신 공시 잔액, 없으면 연간 공시)",
        cash_value, provenance.get("tag") if provenance else cash_tag,
        cash_period, cash_filed, cash_form,
        {"basis": cash_basis or snap.get("basis") or "latest_balance_sheet_snapshot",
         "cash_as_of": cash_period,
         "snapshot_as_of": snap.get("as_of"),
         "snapshot_form": snap.get("form"),
         "lineage": cash_lineage,
         "field_status": cash_field.get("status"),
         "note": "EV(기업가치) = 시총 + 총부채 − 현금"},
        reason=("balance_sheet_unavailable" if bs_status != "ok"
                else "cash_source_unidentified"),
        accn=cash_accn,
        source_lineage=([lineage_entry(tag=provenance.get("tag"), accn=cash_accn, form=cash_form,
                                       filed=cash_filed, period_end=cash_period)]
                        if provenance else []),
    )
    metrics["cash"]["lineage_status"] = (cash_lineage or {}).get("status")
    metrics["cash"]["source_basis"] = cash_basis

    mismatches = [{"code": "EVIDENCE_MISMATCH", "metric": name,
                   "detail": "; ".join(c["check"] for c in item["checks"] if c["status"] == "fail")}
                  for name, item in metrics.items()
                  if item["verification_status"] == "mismatch"]
    counts = {
        "total": len(metrics),
        "verified": sum(1 for m in metrics.values() if m["verification_status"] == "verified"),
        "value_present": sum(1 for m in metrics.values()
                             if m["verification_status"] == "value_present"),
        "mismatch": len(mismatches),
        "not_evaluable": sum(1 for m in metrics.values()
                             if m["verification_status"] == "NOT_EVALUABLE"),
    }
    return {
        "basis": "각 수치의 원공시 XBRL 태그·기간·제출일(filed)·산식·검증상태",
        "filed_cutoff": filed_cutoff,
        "verification_status_enum": ["verified", "value_present", "mismatch", "NOT_EVALUABLE"],
        "summary": {**counts, "warnings": mismatches},
        "metrics": metrics,
    }


# ---------------------------------------------------------------------------
# 메타데이터 (뮤즈 #107-3: 종목별 as_of·source·observed_at·is_delayed·api_status)
# ---------------------------------------------------------------------------
def build_meta(company: dict[str, Any], years: list[dict[str, Any]],
               latest_bs: dict[str, Any] | None = None) -> dict[str, Any]:
    status = company.get("status") or {}
    sec = status.get("sec_companyfacts") or {}
    price = status.get("market_price") or {}
    rf = status.get("risk_free_10y") or {}
    bs = latest_bs or (company.get("financials") or {}).get("latest_bs") or {}

    api_statuses = [sec.get("api_status"), price.get("api_status"), rf.get("api_status")]
    if any(s in ("error", None) for s in api_statuses[1:]) and sec.get("api_status") != "ok":
        overall = "error"
    elif any(s in ("error", "stale_cache") for s in api_statuses):
        overall = "partial"
    elif any(s not in ("ok", "cached", "skipped") for s in api_statuses):
        overall = "partial"
    else:
        overall = "ok"

    as_of = years[-1]["period_end"] if years else None
    block = {
        "as_of": as_of,
        "as_of_basis": "손익·현금흐름·다년 비율의 기준 = 최근 회계연도 말(10-K 시계열 마지막 연도)",
        "balance_sheet_as_of": bs.get("as_of"),
        "balance_sheet_form": bs.get("form"),
        "balance_sheet_basis": bs.get("as_of_basis") if bs.get("status") == "ok" else None,
        "source": "SEC EDGAR XBRL companyfacts (data.sec.gov) + Yahoo Finance + US Treasury",
        "observed_at": sec.get("observed_at"),
        "is_delayed": bool(rf.get("is_delayed")) if rf.get("is_delayed") is not None else None,
        "api_status": overall,
        "sources": {
            "financials": {
                "source": "SEC EDGAR XBRL companyfacts (10-K/10-Q)",
                "source_url": sec.get("source_url"),
                "as_of": as_of,
                "balance_sheet_as_of": bs.get("as_of"),
                "balance_sheet_form": bs.get("form"),
                "observed_at": sec.get("observed_at"),
                # 4단계: 원본을 받은 시각(fetched_at)과 TTL — 7일 캐시가 방금 조회된 것처럼
                # 보이지 않도록 observed_at 과 분리해 노출한다.
                "fetched_at": sec.get("fetched_at"),
                "ttl_seconds": config.TTL_COMPANY_FACTS,
                "is_delayed": False,
                "api_status": sec.get("api_status"),
                "error": sec.get("error"),
            },
            "price": {
                "source": price.get("source"),
                "source_url": price.get("source_url"),
                "as_of": price.get("as_of"),
                "observed_at": price.get("observed_at"),
                "is_delayed": price.get("is_delayed"),
                "api_status": price.get("api_status"),
                "note": price.get("note"),
                "error": price.get("error"),
            },
            "risk_free": {
                "source": rf.get("source"),
                "source_url": rf.get("source_url"),
                "as_of": rf.get("as_of"),
                "quote_date": rf.get("quote_date"),
                "observed_at": rf.get("observed_at"),
                "is_delayed": rf.get("is_delayed"),
                "api_status": rf.get("api_status"),
                "cross_check": rf.get("cross_check"),
                "warnings": rf.get("warnings", []),
                "error": rf.get("error"),
            },
        },
    }
    requested = company.get("as_of_requested")
    if requested:
        block.update({
            "filed_cutoff": requested,
            "as_of_mode": {
                "requested": requested,
                "filed_cutoff": requested,
                "basis": ("SEC companyfacts 의 filed(제출일) <= as_of 인 사실만 사용 — "
                          "as_of 이후 제출된 공시는 시계열·TTM·게이트·점수에 들어가지 않는다"),
                "price_basis": price.get("basis"),
                "price_quote_date": price.get("quote_date"),
                "risk_free_basis": rf.get("source"),
                "risk_free_quote_date": rf.get("quote_date") or rf.get("as_of"),
                "note": ("시세·금리는 as_of 시점(휴장일이면 직전 거래일) 종가·고시값이다. "
                         "as_of 이후 시점의 데이터는 섞지 않는다."),
            },
        })
    return block


# ---------------------------------------------------------------------------
# 전체 분석
# ---------------------------------------------------------------------------
def _filing_entries(ttm: dict[str, Any], latest_bs: dict[str, Any] | None) -> list[dict[str, Any]]:
    """화면에 제출일·기간을 함께 보여 줄 공시 목록(값의 출처가 되는 공시만).

    새로 조회한 값이 아니라 **이번 계산이 실제로 쓴 공시**를 그대로 옮긴다.
    """
    entries: list[dict[str, Any]] = []
    seen: set[tuple] = set()
    bs = latest_bs or {}
    candidates = [
        {"form": bs.get("form"), "filed": bs.get("filed"), "period_end": bs.get("as_of"),
         "accession": ((bs.get("cash_source") or {}).get("accn"))},
    ]
    per_metric = (ttm or {}).get("per_metric") or {}
    for name in ("ocf", "net_income", "revenue"):
        block = per_metric.get(name) or {}
        candidates.append({"form": block.get("form"), "filed": block.get("filed"),
                           "period_end": block.get("period_end"),
                           "accession": block.get("accn")})
    for entry in candidates:
        key = (entry.get("form"), entry.get("filed"), entry.get("period_end"))
        if not entry.get("period_end") or key in seen:
            continue
        seen.add(key)
        entries.append(entry)
    return entries


def analyze(company: dict[str, Any]) -> dict[str, Any]:
    """data.build_company_data() 결과 → 판정까지 포함한 완전한 분석 JSON."""
    generated_at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    financials = company.get("financials") or {}
    years = financials.get("years") or []
    ttm_raw = financials.get("ttm") or {}
    flows = financials.get("flows") or {}

    base = {
        "schema_version": config.SCHEMA_VERSION,
        "formula_version": FORMULA_VERSION,
        "rule_version": RULE_VERSION,
        "data_version": config.DATA_VERSION,
        "units": UNITS,
        "ticker": company.get("ticker"),
        "company_name": company.get("company_name"),
        "cik": company.get("cik"),
        "generated_at": generated_at,
    }
    requested_as_of = company.get("as_of_requested")

    if not years:
        empty_latest_bs = financials.get("latest_bs") or {}
        empty_meta = build_meta(company, [], empty_latest_bs)
        return {
            **base,
            "meta": empty_meta,
            # 4단계: 세 시각(가격/공시/계산) — 표시 전용, 판정·점수 불변.
            "freshness": freshness.build_freshness(
                company, generated_at, as_of=requested_as_of,
                meta_is_delayed=empty_meta.get("is_delayed")),
            "periods": {"annual_years": 0, "first": None, "last": None,
                        "covers_5y": False, "covers_10y": False},
            "gate": {"status": "FAIL", "checks": [], "fail_codes": ["INSUFFICIENT_DATA"],
                     "warnings": [], "years_used": 0, "share_cagr": None},
            "moat": None,
            "valuation": None,
            "scores": {"total_score": None, "quality_score": None, "valuation_score": None,
                       "weights": {"quality": 0.70, "valuation": 0.30}},
            "verdict": {"label": "HOLD", "total_score": None, "quality_score": None,
                        "valuation_score": None, "safety_margin": None,
                        "reason_codes": ["INSUFFICIENT_DATA"],
                        "reasons": [config.REASON_CODES["INSUFFICIENT_DATA"]["label"]],
                        "warnings": [], "thresholds": {}},
            "null_fields": sorted(set(company.get("null_fields") or ["financials.years"])),
            "evidence": build_evidence(financials, {}, empty_latest_bs, [],
                                       filed_cutoff=requested_as_of),
            "error": company.get("error") or "no financial data",
        }

    derived = derive_years(years, flows, company_cik=company.get("cik"),
                           company_ticker=company.get("ticker"))
    latest_bs = financials.get("latest_bs") or {}
    bs_snapshot = balance_sheet_snapshot(derived, latest_bs)

    def ttm_value(name: str) -> float | None:
        return _num((ttm_raw.get(name) or {}).get("value"))

    per_metric_ttm = {
        name: {
            "value": ttm_value(name),
            "period_end": (ttm_raw.get(name) or {}).get("period_end"),
            "method": (ttm_raw.get(name) or {}).get("method"),
            "basis_type": (ttm_raw.get(name) or {}).get("basis_type"),
            "ttm_quarters": (ttm_raw.get(name) or {}).get("ttm_quarters") or [],
            "tag": (ttm_raw.get(name) or {}).get("tag"),
            "accn": (ttm_raw.get(name) or {}).get("accn"),
            "form": (ttm_raw.get(name) or {}).get("form"),
            "filed": (ttm_raw.get(name) or {}).get("filed"),
        }
        for name in ("revenue", "gross_profit", "operating_income", "net_income",
                     "ocf", "capex", "dividends", "buybacks")
    }
    ocf_block = per_metric_ttm["ocf"]
    capex_block = per_metric_ttm["capex"]
    oe_block = ocf_block if ocf_block["basis_type"] == "TTM_PLUS_10K" else (capex_block or ocf_block)
    ttm = {
        "basis_type": oe_block.get("basis_type"),
        "period_end": ocf_block.get("period_end") or per_metric_ttm["net_income"].get("period_end"),
        "ttm_quarters": ocf_block.get("ttm_quarters") or per_metric_ttm["net_income"].get("ttm_quarters") or [],
        "revenue": per_metric_ttm["revenue"]["value"],
        "gross_profit": per_metric_ttm["gross_profit"]["value"],
        "operating_income": per_metric_ttm["operating_income"]["value"],
        "net_income": per_metric_ttm["net_income"]["value"],
        "ocf": ocf_block["value"],
        "capex": capex_block["value"],
        "dividends": per_metric_ttm["dividends"]["value"],
        "buybacks": per_metric_ttm["buybacks"]["value"],
        "owner_earnings": (None if ocf_block["value"] is None or capex_block["value"] is None
                           else ocf_block["value"] - capex_block["value"]),
        "per_metric": per_metric_ttm,
    }

    gate = hard_gate(derived, ttm["net_income"],
                     shares_split_adjusted=bool((financials.get("shares") or {}).get("split_adjusted", True)),
                     latest_bs=latest_bs)
    moat = moat_score(derived, ttm, gate, latest_bs=latest_bs)
    val = valuation(derived, ttm, company.get("market") or {}, latest_bs=latest_bs)
    missing_core_inputs = [
        field for field in config.CORE_INPUT_FIELDS if _num(derived[-1].get(field)) is None
    ]
    evidence = build_evidence(financials, ttm, latest_bs, derived, filed_cutoff=requested_as_of)
    verd = verdict(gate, moat, val, missing_core_inputs=missing_core_inputs,
                   evidence_mismatch=any(item["verification_status"] == "mismatch"
                                         for item in evidence["metrics"].values()))
    succession = financials.get("registrant_succession")
    if succession:
        # Cross-registrant annual history is available for research, not an automatic
        # decision until TTM and current valuation inputs are independently verified.
        name = "REGISTRANT_TRANSITION"
        explanation = "등록 법인 승계: 이전 연차와 현재 분기 근거를 별도로 검산해야 합니다."
        verd.update(label="HOLD", total_score=None, hold_category="evidence",
                    hold_category_label=config.HOLD_CATEGORY_LABELS["evidence"])
        verd["reason_codes"] = [name]
        verd["reasons"] = [explanation]
        verd["hold_reasons"] = {"evidence": [{"code": name, "label": explanation}], "assumption": []}
        base["registrant_succession"] = succession
    lineage = build_source_lineage(company, derived, latest_bs)
    for key, block in (moat.get("components") or {}).items():
        block["source_lineage"] = lineage["components"].get(key, [])
    for check in gate.get("checks") or []:
        check["source_lineage"] = lineage["gate"].get(check.get("code"), [])
    val["source_lineage"] = lineage["valuation"]

    null_fields = list(company.get("null_fields") or [])
    if val.get("price") is None:
        null_fields.append("valuation.price")
    if val.get("owner_earnings_yield") is None:
        null_fields.append("valuation.owner_earnings_yield")
    if val.get("owner_earnings_spread") is None:
        null_fields.append("valuation.owner_earnings_spread")
    if val.get("ev_over_ebit") is None:
        null_fields.append("valuation.ev_over_ebit")
    if (val.get("dcf") or {}).get("status") != "ok":
        null_fields.append("valuation.dcf.intrinsic_value_per_share")
    if verd.get("safety_margin") is None:
        null_fields.append("valuation.dcf.safety_margin.base")
    for comp, block in (moat.get("components") or {}).items():
        if block.get("score") is None:
            null_fields.append(f"moat.components.{comp}.score")

    years_summary = {
        "annual_years": len(derived),
        "first": derived[0]["period_end"],
        "last": derived[-1]["period_end"],
        "covers_5y": len(derived) >= 5,
        "covers_10y": len(derived) >= 10,
    }

    metrics = {
        "roic_mean": _mean([y["roic"] for y in derived]),
        "roe_mean": _mean([y["roe"] for y in derived]),
        "gpa_mean": _mean([y["gpa"] for y in derived]),
        "gpm_mean": _mean([y["gpm"] for y in derived]),
        "opm_mean": _mean([y["opm"] for y in derived]),
        "opm_trend_per_year": _slope([y["opm"] for y in derived]),
        "fcf_conversion_mean": _mean([y["fcf_conversion"] for y in derived]),
        "capex_intensity_mean": _mean([y["capex_intensity"] for y in derived]),
        "payout_ratio_mean": _mean([y["shareholder_payout"] for y in derived]),
        "share_cagr": gate.get("share_cagr"),
        "price": val.get("price"),
        "market_cap": val.get("market_cap"),
        "owner_earnings_ttm": val.get("owner_earnings_ttm"),
        "owner_earnings_1986_5y_average": ((val.get("dcf") or {}).get("cash_flow_inputs") or {}).get("oe_1986_5y_average"),
        "owner_earnings_yield": val.get("owner_earnings_yield"),
        "owner_earnings_spread": val.get("owner_earnings_spread"),
        "ev_over_ebit": val.get("ev_over_ebit"),
        "safety_margin": verd.get("safety_margin"),
    }

    meta_block = build_meta(company, years, latest_bs)
    # 4단계: 세 시각 블록. 원본 날짜·계산 시각은 그대로 두고 표시·상태만 계산한다.
    freshness_block = freshness.build_freshness(
        company, generated_at, as_of=requested_as_of,
        meta_is_delayed=meta_block.get("is_delayed"),
        filings=_filing_entries(ttm, latest_bs))

    return {
        **base,
        "meta": meta_block,
        "freshness": freshness_block,
        "periods": years_summary,
        "financials": {
            "years": years,
            "derived": derived,
            "ttm": ttm,
            "latest_bs": latest_bs,
            "balance_sheet": {
                "as_of": bs_snapshot.get("as_of"),
                "form": bs_snapshot.get("form"),
                "basis": bs_snapshot.get("basis"),
                "basis_note": bs_snapshot.get("basis_note"),
                "equity": _r(bs_snapshot.get("equity"), 0),
                "total_debt": _r(bs_snapshot.get("debt"), 0),
                "cash": _r(bs_snapshot.get("cash"), 0),
                "total_assets": _r(bs_snapshot.get("total_assets"), 0),
                "used_for": ["gate.NEGATIVE_EQUITY", "gate.NET_DEBT_OVER_5X_NI",
                             "moat.balance_sheet", "valuation.enterprise_value"],
            },
            "shares_basis": (company.get("market") or {}).get("shares_basis"),
            "oe_evidence": financials.get("maintenance_evidence"),
            "shares_diagnostics": financials.get("shares"),
            "tag_usage": {name: {"tag": block.get("tag"), "attempts": block.get("tag_attempts")}
                          for name, block in flows.items()},
        },
        "market": company.get("market"),
        "gate": gate,
        "moat": moat,
        "valuation": val,
        "scores": {
            "total_score": verd.get("total_score"),
            "quality_score": verd.get("quality_score"),
            "valuation_score": verd.get("valuation_score"),
            "weights": {"quality": 0.70, "valuation": 0.30},
            "valuation_weight_split": {"safety_margin": 0.20 / 0.30, "oe_spread": 0.10 / 0.30},
        },
        "metrics": {k: _r(v, 6) for k, v in metrics.items()},
        "verdict": verd,
        "evidence": evidence,
        "source_lineage": lineage["metrics"],
        "null_fields": sorted(set(null_fields)),
        "error": None,
    }
