"""데이터 수집 모듈 — SEC companyfacts(재무 시계열·TTM) + Yahoo/재무부(시세·금리) 결합.

이 모듈이 만드는 dict 는 `math_engine` 의 유일한 입력이다. 모든 수치에는
``source`` · ``observed_at`` · ``is_delayed`` · ``api_status`` 가 따라붙고,
없는 값은 ``None`` 이다(0도 추정치도 넣지 않는다).
"""
from __future__ import annotations

import datetime as dt
import math
from typing import Any

from . import config, edgar, maintenance, market

STATUS_UNAVAILABLE = "unavailable"


def _align_instant_map(series: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {row["period_end"]: row for row in series}


def _instant_at(mapping: dict[str, dict[str, Any]], period_end: str,
                tolerance_days: int = 6) -> dict[str, Any] | None:
    """회계연도 말과 같은 날(±tolerance) 잔액을 찾는다."""
    if period_end in mapping:
        return mapping[period_end]
    target = dt.date.fromisoformat(period_end)
    best = None
    best_gap = None
    for date_str, row in mapping.items():
        gap = abs((dt.date.fromisoformat(date_str) - target).days)
        if gap <= tolerance_days and (best_gap is None or gap < best_gap):
            best, best_gap = row, gap
    return best


def _flow_block(gaap: dict[str, Any], name: str, unit: str = "USD") -> dict[str, Any]:
    sel = edgar.select_series(gaap, config.FLOW_TAGS[name], unit, "flow")
    ttm = edgar.compute_ttm(gaap, sel["tag"], unit, sel["annual"])
    return {
        "tag": sel["tag"],
        "unit": unit,
        "status": sel["status"],
        "annual": sel["annual"],
        "ttm": ttm,
        "tag_attempts": sel["tag_attempts"],
        "source": "SEC EDGAR XBRL companyfacts (us-gaap)",
    }


def _instant_block(gaap: dict[str, Any], name: str, unit: str = "USD") -> dict[str, Any]:
    # 잔액은 분기 말 값도 함께 보관한 뒤 회계연도 말에 정렬해 쓴다(자르면 과거 연도가 비어 버린다).
    sel = edgar.select_series(gaap, config.INSTANT_TAGS[name], unit, "instant", limit=None)
    return {
        "tag": sel["tag"],
        "unit": unit,
        "status": sel["status"],
        "annual": sel["annual"],
        "tag_attempts": sel["tag_attempts"],
        "source": "SEC EDGAR XBRL companyfacts (us-gaap)",
    }


# 재무상태표(시점 잔액) 항목 — 최신 분기 스냅샷을 구성하는 대상
INSTANT_FIELDS: tuple[str, ...] = (
    "total_assets", "equity", "cash",
    "long_term_debt_noncurrent", "long_term_debt_current", "short_term_debt",
)

BS_FORM_PRIORITY = {"10-Q": 3, "10-Q/A": 3, "10-K": 2, "10-K/A": 2}


def _debt_totals(noncurrent: float | None, current: float | None,
                 short_term: float | None) -> tuple[float | None, float | None]:
    """(장기부채 = 비유동 + 유동, 총부채 = 장기부채 + 단기차입)."""
    long_term = (None if noncurrent is None and current is None
                 else (noncurrent or 0.0) + (current or 0.0))
    total = (None if long_term is None and short_term is None
             else (long_term or 0.0) + (short_term or 0.0))
    return long_term, total


def build_latest_balance_sheet(gaap: dict[str, Any]) -> dict[str, Any]:
    """최신 공시 시점의 재무상태표 스냅샷(10-Q 우선, 최신 10-K 가 더 최신이면 그것).

    다년 시계열(``years``)은 회계연도 말 값으로 일관성을 유지하지만, EV·부채상환연수·
    자기자본 음수 판정은 **가장 최근 분기 잔액**을 써야 한다. 항목마다 기간이 다를 수 있으므로
    필드별 ``period_end``·``form``·``filed`` 를 그대로 남긴다.

    최산 기준일보다 ``BS_COMPONENT_MAX_AGE_DAYS`` 보다 오래된 항목은 스냅샷에서 **제외**한다
    (예: TMO 단기차입은 2018년, ORCL 장기부채는 2022년에만 공시됨). 오래된 값을 섞어 부채를
    만들면 "부채 0" 처럼 사실과 다른 숫자가 나오므로, 그런 항목은 N/A 로 두고 사유를 남긴다.
    """
    fields: dict[str, dict[str, Any]] = {}
    for name in INSTANT_FIELDS:
        fields[name] = edgar.latest_instant_series(gaap, config.INSTANT_TAGS[name], "USD")

    # Prefer the balance-sheet noncurrent tag when an aggregate and its
    # noncurrent piece are both available for the same period (e.g. Intuit).
    base = fields["long_term_debt_noncurrent"]
    explicit = edgar.latest_instant_series(gaap, ("LongTermDebtNoncurrent",
                                                   "LongTermDebtAndCapitalLeaseObligations"), "USD")
    if (explicit.get("status") == "ok" and explicit.get("period_end")
            and explicit["period_end"] >= (base.get("period_end") or "")):
        fields["long_term_debt_noncurrent"] = base = explicit
    # DebtCurrent is the consolidated current debt, so it supersedes an
    # older component or an alternative covering only a subset of current debt.
    current = fields["long_term_debt_current"]
    current_total = edgar.latest_instant_series(gaap, ("DebtCurrent",), "USD")
    if (current_total.get("status") == "ok" and current_total.get("period_end")
            and current_total["period_end"] >= (current.get("period_end") or "")):
        fields["long_term_debt_current"] = current_total

    anchor_fields = ("total_assets", "equity", "cash", "long_term_debt_noncurrent",
                     "long_term_debt_current", "short_term_debt")
    dated = [(fields[name].get("period_end"), name) for name in anchor_fields
             if (fields.get(name) or {}).get("period_end")]
    as_of = max(d for d, _ in dated) if dated else None
    as_of_date = dt.date.fromisoformat(as_of) if as_of else None

    excluded: list[dict[str, Any]] = []
    for name, block in fields.items():
        if block.get("status") != "ok" or not block.get("period_end") or as_of_date is None:
            continue
        age_days = (as_of_date - dt.date.fromisoformat(block["period_end"])).days
        if age_days > config.BS_COMPONENT_MAX_AGE_DAYS:
            block["snapshot_status"] = "stale"
            block["snapshot_note"] = (f"{block['period_end']} 잔액이 최신 기준일 {as_of}보다 "
                                      f"{age_days}일 이전 — 오래된 값을 섞지 않도록 제외")
            excluded.append({"field": name, "tag": block.get("tag"),
                             "period_end": block.get("period_end"), "form": block.get("form"),
                             "value": block.get("value"), "age_days": age_days})

    def value(name: str) -> float | None:
        block = fields.get(name) or {}
        if block.get("status") != "ok" or block.get("snapshot_status") == "stale":
            return None
        return block.get("value")

    # Fallback tag LongTermDebt is the aggregate, not its noncurrent portion.
    # Keep raw facts for audit, but exclude the current portion from the sum.
    current = fields["long_term_debt_current"]
    separate_current = (
        current.get("tag") == "DebtCurrent" and current.get("period_end") == base.get("period_end")
        and bool(current.get("accn")) and current["accn"] == base.get("accn")
    )
    debt_base_is_total = base.get("tag") == "LongTermDebt" and not separate_current
    if value("long_term_debt_noncurrent") is not None and debt_base_is_total:
        current["included_in_long_term_total"] = True
    # When the consolidated current-debt line is used, do not add shorter
    # maturity components again. This also excludes an older short-term fact.
    if value("long_term_debt_current") is not None and current.get("tag") == "DebtCurrent":
        fields["short_term_debt"]["included_in_current_total"] = True
    debt_components = [
        name for name in ("long_term_debt_noncurrent", "long_term_debt_current", "short_term_debt")
        if value(name) is not None and not fields[name].get("included_in_long_term_total")
        and not fields[name].get("included_in_current_total")
    ]
    long_term, total_debt = _debt_totals(
        value("long_term_debt_noncurrent"),
        value("long_term_debt_current") if "long_term_debt_current" in debt_components else None,
        value("short_term_debt") if "short_term_debt" in debt_components else None,
    )

    fresh_dated = [(fields[name].get("period_end"), name) for name in anchor_fields
                   if value(name) is not None]
    anchor_period = max((d for d, _ in fresh_dated), default=None)
    anchor_name = next((name for period, name in fresh_dated if period == anchor_period), None)
    anchor = fields.get(anchor_name or "", {}) or {}

    snapshot = {
        "status": "ok" if anchor_period or as_of else "unavailable",
        "as_of": as_of,
        "as_of_basis": (f"최신 공시 잔액 ({anchor.get('form') or 'unknown'}, "
                        f"{anchor_name})" if as_of else "잔액 공시 없음"),
        "form": anchor.get("form"),
        "filed": anchor.get("filed"),
        "source": "SEC EDGAR XBRL companyfacts (us-gaap) — 최신 분기(10-Q)/연도(10-K) 잔액",
        "total_assets": value("total_assets"),
        "equity": value("equity"),
        "cash": value("cash"),
        "long_term_debt": long_term,
        "short_term_debt": value("short_term_debt"),
        "total_debt": total_debt,
        "fields": {name: block for name, block in fields.items()},
        "excluded_stale_fields": excluded,
        "debt_components_used": debt_components,
        "debt_base_is_total": debt_base_is_total,
    }
    mixed = {block.get("period_end") for block in fields.values()
             if block.get("status") == "ok" and block.get("snapshot_status") != "stale"}
    snapshot["period_mix"] = sorted(p for p in mixed if p)
    # 현금만 따로: 어느 공시(기간·서식·접수번호)의 값인지 소비자가 바로 확인하게 한다.
    cash_field = fields.get("cash") or {}
    cash_form = cash_field.get("form")
    snapshot["cash_source"] = {
        "period_end": cash_field.get("period_end"),
        "form": cash_form,
        "accn": cash_field.get("accn"),
        "filed": cash_field.get("filed"),
        "value": cash_field.get("value"),
        "basis": ("annual" if cash_form in edgar.ANNUAL_FORMS
                  else "quarterly" if cash_form else None),
        "snapshot_status": cash_field.get("snapshot_status"),
    }
    return snapshot


def extract_financials(payload: dict[str, Any]) -> dict[str, Any]:
    """companyfacts 원본(dict)에서 연차 시계열·TTM·최신 잔액을 뽑는다 (순수 함수)."""
    gaap = (payload.get("facts") or {}).get("us-gaap") or {}

    flows = {name: _flow_block(gaap, name,
                               "shares" if name in config.SHARE_UNIT_CONCEPTS else "USD")
             for name in config.FLOW_TAGS}
    instants = {
        "total_assets": _instant_block(gaap, "total_assets"),
        "equity": _instant_block(gaap, "equity"),
        "cash": _instant_block(gaap, "cash"),
        "long_term_debt_noncurrent": _instant_block(gaap, "long_term_debt_noncurrent"),
        "long_term_debt_current": _instant_block(gaap, "long_term_debt_current"),
        "short_term_debt": _instant_block(gaap, "short_term_debt"),
        # 운전자본 구성(매출채권·재고·매입채무) — 1986 OE 의 '유지 운전자본' 정규화 참고치에만 쓴다.
        "accounts_receivable": _instant_block(gaap, "accounts_receivable"),
        "inventory": _instant_block(gaap, "inventory"),
        "accounts_payable": _instant_block(gaap, "accounts_payable"),
    }
    latest_bs = build_latest_balance_sheet(gaap)

    # 회계연도 달력: 순이익 연차 시계열을 기준으로 삼는다(모든 기업이 공시).
    calendar_block = flows["net_income"] if flows["net_income"]["annual"] else flows["revenue"]
    calendar = [row["period_end"] for row in calendar_block["annual"]][-config.MAX_YEARS:]

    inst_map = {k: _align_instant_map(v["annual"]) for k, v in instants.items()}

    years: list[dict[str, Any]] = []
    flow_by_end = {name: {r["period_end"]: r for r in block["annual"]}
                   for name, block in flows.items()}
    for period_end in calendar:
        record: dict[str, Any] = {"period_end": period_end, "source": "SEC EDGAR XBRL"}
        for name in config.FLOW_TAGS:
            row = flow_by_end[name].get(period_end)
            record[name] = row["value"] if row else None
            if row:
                record[f"{name}__filed"] = row.get("filed")
        for name in ("total_assets", "equity", "cash",
                     "long_term_debt_noncurrent", "long_term_debt_current", "short_term_debt",
                     "accounts_receivable", "inventory", "accounts_payable"):
            row = _instant_at(inst_map[name], period_end)
            if row:
                record[name] = row["value"]
                # 값·기간·제출일·접수번호·서식은 같은 사실 행에서만 가져온다(다른 공시 혼합 금지).
                record[f"{name}__period_end"] = row["period_end"]
                record[f"{name}__filed"] = row.get("filed")
                record[f"{name}__accn"] = row.get("accn")
                record[f"{name}__form"] = row.get("form")
            else:
                record[name] = None
        shares_value, shares_scale = normalize_share_scale(record.get("diluted_shares"))
        record["diluted_shares"] = shares_value
        if shares_scale != 1.0:
            record["diluted_shares_unit_scale"] = shares_scale
        # 장기부채 합계: 비유동 + 유동(둘 중 하나만 있으면 그것)
        noncurrent = record.get("long_term_debt_noncurrent")
        current = record.get("long_term_debt_current")
        if noncurrent is None and current is None:
            record["long_term_debt"] = None
        else:
            first_is_total = noncurrent is not None and instants["long_term_debt_noncurrent"]["tag"] == "LongTermDebt"
            record["long_term_debt"] = (noncurrent or 0.0) + (0.0 if first_is_total else (current or 0.0))
            record["long_term_debt_base_is_total"] = first_is_total
        years.append(record)

    latest_shares = edgar.latest_reported_shares(
        gaap, config.FLOW_TAGS["diluted_shares"], "shares")
    cover = edgar.cover_shares_outstanding(payload)

    # 회사 공통 분기 달력(순이익의 90일 구간 사실 기준) — 지표별 분기 공시 여부가 달라서 보정한다.
    quarter_calendar: list[str] = []
    ni_tag = flows["net_income"]["tag"]
    if ni_tag:
        ni_entries = edgar._unit_entries(gaap, ni_tag, "USD") or []  # noqa: SLF001
        quarter_calendar = edgar.quarter_end_dates(ni_entries)

    ttm = {name: flows[name]["ttm"] for name in config.FLOW_TAGS}
    for name, block in ttm.items():
        if block.get("status") != "ok":
            continue
        end = block.get("period_end")
        if not end:
            continue
        end_date = dt.date.fromisoformat(end)
        calendar_window = [
            q for q in quarter_calendar
            if 0 <= (end_date - dt.date.fromisoformat(q)).days <= 380
        ][-4:]
        merged = set(block.get("ttm_quarters") or []) | set(calendar_window)
        if block.get("basis_type") == "10K_ONLY":
            # 10-K 확정치를 쓴 경우 회계연도 말 자체가 마지막 기간 종료일이다.
            merged.add(end)
        block["ttm_quarters"] = sorted(merged)[-4:]
    return {
        "years": years,
        "flows": flows,
        "instants": instants,
        "latest_bs": latest_bs,
        "ttm": ttm,
        "shares": {
            "diluted_latest": latest_shares,
            "cover_outstanding": cover,
        },
    }




SHARE_MILLIONS_THRESHOLD = 1e5   # 이보다 작은 주식수는 '백만 주' 단위로 보고된 것으로 본다


def normalize_share_scale(value: float | None) -> tuple[float | None, float]:
    """XBRL 주식수 단위 이상(일부 기업은 백만 주 단위로 보고)을 바로잡는다.

    값 자체는 건드리지 않고 단위만 환산하며, 환산했다는 사실을 플래그로 남긴다.
    """
    if value is None or value <= 0:
        return value, 1.0
    if value < SHARE_MILLIONS_THRESHOLD:
        return value * 1e6, 1e6
    return value, 1.0


def normalize_share_units(fin: dict[str, Any]) -> list[str]:
    """주식수 단위(주/백만 주) 정규화 — 분할 보정과 무관하게 항상 적용한다."""
    scaled: list[str] = []
    for block_key in ("diluted_latest", "cover_outstanding"):
        block = (fin.get("shares") or {}).get(block_key) or {}
        normalized, scale = normalize_share_scale(block.get("value"))
        if scale != 1.0:
            block["value"] = normalized
            block["unit_scale_applied"] = scale
            scaled.append(block_key)
    return scaled


def apply_split_adjustment(fin: dict[str, Any], splits: list[dict[str, Any]]) -> int:
    """주식분할 이후 시점의 주식수를 '현재 주식수 기준'으로 환산한다.

    XBRL 의 가중평균 희석주식수는 각 공시 시점 기준으로 적히므로, 분할 전 연도의
    값을 그대로 쓰면 주식수 CAGR 이 왜곡된다(예: 4:1 분할 → +300% 희석으로 오판).
    Yahoo 분할 이벤트(실제 원천)로 곱셈 보정한다. 보정한 연도 수를 돌려준다.
    """
    if not splits:
        return 0
    adjusted = 0

    def factor_after(anchor: str | None) -> float:
        """값이 '적힌 시점(제출일)' 이후의 분할만 곱한다.

        비교연도로 함께 실린 값(예: FY2020 10-K 의 FY2018 주식수)은 이미 분할 조정된
        기준이므로 제출일 기준으로 계산해야 이중 보정을 피할 수 있다.
        """
        if not anchor:
            return 1.0
        factor = 1.0
        for split in splits:
            if split["date"] > anchor:
                factor *= float(split.get("ratio") or 1.0)
        return factor

    for year in fin.get("years") or []:
        value = year.get("diluted_shares")
        if value is None:
            continue
        factor = factor_after(year.get("diluted_shares__filed") or year["period_end"])
        if factor != 1.0:
            year["diluted_shares"] = value * factor
            year["diluted_shares_split_factor"] = factor
            adjusted += 1

    shares = fin.get("shares") or {}
    for key in ("diluted_latest", "cover_outstanding"):
        block = shares.get(key) or {}
        if block.get("value") is not None:
            factor = factor_after(block.get("filed") or block.get("period_end"))
            if factor != 1.0:
                block["value"] = float(block["value"]) * factor
                block["split_factor"] = factor
                block["split_adjusted"] = True
    return adjusted


def _price_reference_date(price: dict[str, Any] | None) -> str | None:
    """가격 기준일(YYYY-MM-DD) — as_of 재현이면 실제 종가 날짜(quote_date), 실시간이면 as_of 날짜."""
    block = price or {}
    quote_date = block.get("quote_date")
    if quote_date:
        return str(quote_date)[:10]
    as_of = block.get("as_of")
    if as_of:
        return str(as_of)[:10]
    return None


def _market_cap_choice(shares: dict[str, Any], price: float | None,
                       *, price_date: str | None = None,
                       max_age_days: int | None = None) -> dict[str, Any]:
    """시총은 확인된 발행주식수를 우선하고, 희석 평균은 대체 추정치로 명시한다.

    v3.3.3 P0-1: 주식수 기준일(end)이 가격 기준일보다 ``MAX_SHARES_AGE_DAYS``(잠정 540일)
    보다 오래됐거나, 같은 기준일 값이 갈리는 등 일부 클래스만 커버하는 것으로 보이면(다중
    클래스 환산 불가) 그 주식수로 시총을 계산하지 않고 ``None``(N/A)을 돌려준다.
    """
    limit = config.MAX_SHARES_AGE_DAYS if max_age_days is None else max_age_days
    if price is None or not math.isfinite(price) or price <= 0:
        return {"value": None, "basis": None, "shares": None, "status": "unavailable",
                "reason": "no_price", "price_date": price_date,
                "max_shares_age_days": limit, "rejections": []}
    diluted = shares.get("diluted_latest") or {}
    cover = shares.get("cover_outstanding") or {}
    candidates = (
        ("cover_shares_outstanding", cover,
         "주가 × 공시 표지 발행주식수"),
        ("latest_reported_diluted_shares", diluted,
         "추정: 주가 × 공시 가중평균 희석주식수(발행주식수 미확인)"),
    )
    rejections: list[dict[str, Any]] = []
    for basis, block, basis_note in candidates:
        count = block.get("value")
        if block.get("status") != "ok" or not isinstance(count, (int, float)) or not math.isfinite(count) or count <= 0:
            continue
        age_info = edgar.evaluate_shares_age(block, price_date, limit)
        if age_info["age_days"] is None or age_info["age_days"] < 0:
            rejections.append({"basis": basis, "reason": "invalid_shares_date", "tag": block.get("tag"),
                               "period_end": block.get("period_end"), "price_date": price_date,
                               "age_days": age_info["age_days"]})
            continue
        filed = block.get("filed")
        if filed and str(filed)[:10] > age_info["price_date"]:
            rejections.append({"basis": basis, "reason": "shares_filed_after_price", "tag": block.get("tag"),
                               "period_end": block.get("period_end"), "price_date": price_date,
                               "filed": filed})
            continue
        if age_info.get("stale"):
            rejections.append({
                "basis": basis, "reason": "stale_shares", "tag": block.get("tag"),
                "period_end": block.get("period_end"), "price_date": age_info.get("price_date"),
                "age_days": age_info.get("age_days"), "max_shares_age_days": limit,
                "note": f"주식수 기준일 {block.get('period_end')} 이 가격 기준일 "
                        f"{age_info.get('price_date')} 보다 {age_info.get('age_days')}일 오래됨 "
                        f"(허용 {limit}일 초과) → 시총 N/A",
            })
            continue
        if block.get("multi_class_ambiguous") or (
            basis == "latest_reported_diluted_shares"
            and any(row["reason"] == "multi_class_unresolved" for row in rejections)
        ):
            rejections.append({
                "basis": basis, "reason": "multi_class_unresolved", "tag": block.get("tag"),
                "period_end": block.get("period_end"),
                "multi_class_ambiguous": bool(block.get("multi_class_ambiguous")),
                "evidence": block.get("multi_class_evidence"),
                "note": "집계 희석주식수가 없고 표지 주식수가 일부 클래스만 커버(또는 클래스 값 혼재) "
                        "→ 환산 근거 없음, 시총 N/A",
            })
            continue
        return {
            "value": price * float(block["value"]),
            "basis": basis,
            "basis_note": basis_note,
            "shares": float(block["value"]),
            "shares_period_end": block.get("period_end"),
            "shares_tag": block.get("tag"),
            "shares_form": block.get("form"),
            "shares_accn": block.get("accn"),
            "shares_filed": block.get("filed"),
            "status": "ok",
            "price_date": age_info.get("price_date"),
            "shares_age_days": age_info.get("age_days"),
            "max_shares_age_days": limit,
            "rejections": rejections,
        }
    if rejections:
        reasons = [r["reason"] for r in rejections]
        reason = next(name for name in ("multi_class_unresolved", "invalid_shares_date",
                                       "shares_filed_after_price", "stale_shares") if name in reasons)
        primary = next((r for r in rejections if r["reason"] == reason), rejections[0])
        stale = next((r for r in rejections if r["reason"] == "stale_shares"), None)
        return {"value": None, "basis": None, "shares": None, "status": "unavailable",
                "reason": reason, "price_date": price_date, "max_shares_age_days": limit,
                "shares_period_end": primary.get("period_end"),
                "shares_age_days": (stale or {}).get("age_days"),
                "rejections": rejections}
    return {"value": None, "basis": None, "shares": None, "status": "unavailable",
            "reason": "no_shares", "price_date": price_date,
            "max_shares_age_days": limit, "rejections": []}


def attach_xom_predecessor(fin, facts, *, refresh=False, force_cache_only=False):
    """Bridge annual history only. Keep successor TTM, shares and latest balance separate."""
    rule = edgar.XOM_SUCCESSION
    if facts.ticker != "XOM" or facts.cik != rule["successor"]:
        return
    cutoff = (dt.date.fromisoformat(rule["effective"]) - dt.timedelta(days=1)).isoformat()
    try:
        previous, _ = edgar._load_facts_for_cik(
            facts.ticker, rule["predecessor"], refresh=refresh,
            force_cache_only=force_cache_only, as_of=cutoff)
    except edgar.SecError:
        return
    if previous is None:
        return
    old = extract_financials(previous.companyfacts)
    current_periods = {row["period_end"] for row in fin["years"]}
    added = {row["period_end"]: row for row in old["years"]
             if row["period_end"] <= cutoff and row["period_end"] not in current_periods}
    if not added:
        return
    selected = sorted([*fin["years"], *added.values()], key=lambda row: row["period_end"])[-config.MAX_YEARS:]
    periods = {row["period_end"] for row in selected} & added.keys()
    if not periods:
        return
    fin["years"] = selected
    filing_ciks = {}
    def record(row):
        accn = row.get("accn")
        if accn and row.get("filed") and row["filed"] <= cutoff:
            filing_ciks[accn] = previous.cik
    for row in selected:
        if row["period_end"] in periods:
            for name in old["instants"]:
                row[name + "__tag"] = old["instants"][name].get("tag")
                record({"accn": row.get(name + "__accn"), "filed": row.get(name + "__filed")})
    for name, block in fin["flows"].items():
        old_block = old["flows"][name]
        if block.get("tag") and block["tag"] != old_block.get("tag") and block["annual"]:
            # The existing single-tag lineage cannot represent two different concepts.
            # Fail closed for this metric's pre-transition annual values.
            for period in periods:
                added[period][name] = None
                added[period].pop(name + "__filed", None)
            continue
        rows = [row for row in old_block["annual"] if row["period_end"] in periods]
        for row in rows:
            record(row)
        rows = [{**row, "tag": old_block["tag"]} for row in rows]
        if rows:
            block["annual"] = sorted([*block["annual"], *rows], key=lambda row: row["period_end"])
            if not block.get("tag"):
                block["tag"] = old_block["tag"]
    for name, block in fin["instants"].items():
        for row in old["instants"][name]["annual"]:
            if row["period_end"] in periods:
                record(row)
    fin["registrant_succession"] = {**rule, "annual_periods": sorted(periods),
                                   "filing_ciks": filing_ciks}


def build_company_data(
    ticker: str,
    *,
    refresh: bool = False,
    force_cache_only: bool = False,
    include_market: bool = True,
    as_of: str | None = None,
) -> dict[str, Any]:
    """티커 하나의 재무+시세 번들. 어떤 실패도 예외 대신 status/None 으로 남는다.

    ``as_of``(YYYY-MM-DD)를 주면 **그 날짜에 실제로 공시돼 있던 재무 데이터**(`filed <= as_of`)와
    **그 날짜의 시세·금리**만 쓴다. 미래 공시·미래 시세가 섞이지 않는다(look-ahead 차단).
    """
    observed_at = edgar.now_iso()
    facts, sec_status = edgar.load_company_facts(
        ticker, refresh=refresh, force_cache_only=force_cache_only, as_of=as_of)
    null_fields: list[str] = []

    if facts is None:
        return {
            "ticker": ticker.upper(),
            "cik": None,
            "company_name": None,
            "status": {
                "sec_companyfacts": sec_status,
                "market_price": {"api_status": "skipped", "observed_at": observed_at},
                "risk_free_10y": {"api_status": "skipped", "observed_at": observed_at},
            },
            "financials": {"years": [], "flows": {}, "instants": {}, "ttm": {}, "shares": {},
                           "latest_bs": {"status": "unavailable", "as_of": None}},
            "market": {},
            "null_fields": ["financials.years", "financials.latest_bs", "market.price",
                            "market.risk_free_10y"],
            "error": sec_status.get("error") or "companyfacts unavailable",
        }

    fin = extract_financials(facts.companyfacts)
    attach_xom_predecessor(fin, facts, refresh=refresh, force_cache_only=force_cache_only)

    price = {"price": None, "api_status": "skipped", "is_delayed": False,
             "source": None, "observed_at": observed_at}
    risk_free = {"value": None, "api_status": "skipped", "source": None,
                 "observed_at": observed_at, "is_delayed": True}
    splits_info = {"splits": [], "api_status": "skipped", "source": None,
                   "observed_at": observed_at, "error": None}
    if include_market:
        price = market.fetch_price(ticker, refresh=refresh, as_of=as_of)
        risk_free = market.fetch_risk_free(refresh=refresh, as_of=as_of)
        splits_info = market.fetch_splits(ticker, refresh=refresh)
    if as_of:
        # as_of 이후의 주식분할은 그 시점에 알려져 있지 않았으므로 보정에 쓰지 않는다.
        splits_info = {**splits_info,
                       "splits": [s for s in (splits_info.get("splits") or [])
                                  if (s.get("date") or "") <= as_of]}
        splits_info["filtered_by_as_of"] = as_of

    # 1986 OE 입력 — 유지 CapEx·유지 운전자본은 공시 근거(Company Facts custom 개념 또는
    # 사람이 원문에서 확인한 근거 파일)가 있는 연도만 붙인다. 없으면 OE = N/A.
    fin["maintenance_evidence"] = maintenance.attach_evidence(
        fin.get("years") or [], payload=facts.companyfacts, cik=facts.cik,
        ticker=facts.ticker, as_of=as_of)

    normalize_share_units(fin)
    adjusted_years = apply_split_adjustment(fin, splits_info.get("splits") or [])
    fin["shares"]["split_adjusted"] = splits_info.get("api_status") == "ok"
    fin["shares"]["adjusted_year_count"] = adjusted_years
    fin["shares"]["split_events"] = splits_info.get("splits") or []

    price_date = _price_reference_date(price)
    # edgar.py 주식수 블록에도 기준일 경과(age·stale) 판정을 붙여 응답에서 그대로 보이게 한다.
    for block_key in ("diluted_latest", "cover_outstanding"):
        block = (fin.get("shares") or {}).get(block_key)
        if isinstance(block, dict) and block.get("status") == "ok":
            block.update(edgar.evaluate_shares_age(block, price_date))
    cap = _market_cap_choice(fin["shares"], price.get("price"), price_date=price_date)

    if not fin["years"]:
        null_fields.append("financials.years")
    for name in ("revenue", "gross_profit", "operating_income", "net_income", "ocf", "capex",
                 "dividends", "buybacks", "total_assets", "equity", "cash", "long_term_debt",
                 "diluted_shares"):
        if not any(y.get(name) is not None for y in fin["years"]):
            null_fields.append(f"financials.{name}")
    if (fin.get("latest_bs") or {}).get("status") != "ok":
        null_fields.append("financials.latest_bs")
    if (fin.get("maintenance_evidence") or {}).get("status") != "complete":
        # OE 미검증은 판정(HOLD)에 반영되지만, 데이터 결측 목록에도 남겨 화면에서 바로 보이게 한다.
        null_fields.append("financials.oe.maintenance_evidence")
    if price.get("price") is None:
        null_fields.append("market.price")
    if cap.get("value") is None:
        null_fields.append("market.market_cap")
    if risk_free.get("value") is None:
        null_fields.append("market.risk_free_10y")

    return {
        "ticker": facts.ticker,
        "cik": facts.cik,
        "company_name": facts.entity_name,
        "as_of_requested": as_of,
        "status": {
            "sec_companyfacts": facts.status,
            "market_price": {
                "api_status": price.get("api_status"),
                "source": price.get("source"),
                "source_url": price.get("source_url"),
                "observed_at": price.get("observed_at"),
                "as_of": price.get("as_of"),
                "quote_date": price.get("quote_date"),
                "requested_as_of": price.get("requested_as_of"),
                "basis": price.get("basis") or "latest_quote",
                # 일별 봉(종가)인지 실제 체결 시세인지 — 시각(%)을 보고 추측하지 않는다.
                "is_daily_close": price.get("is_daily_close"),
                "bar_interval": price.get("bar_interval"),
                "exchange": price.get("exchange"),
                "is_delayed": price.get("is_delayed"),
                "note": price.get("delay_note"),
                "error": price.get("error"),
            },
            "risk_free_10y": {
                "api_status": risk_free.get("api_status"),
                "source": risk_free.get("source"),
                "source_url": risk_free.get("source_url"),
                "observed_at": risk_free.get("observed_at"),
                "as_of": risk_free.get("as_of"),
                "quote_date": risk_free.get("quote_date"),
                "requested_as_of": risk_free.get("requested_as_of"),
                "is_delayed": risk_free.get("is_delayed"),
                "is_historical": risk_free.get("is_historical"),
                "cross_check": risk_free.get("cross_check"),
                "warnings": risk_free.get("warnings", []),
                "error": risk_free.get("error"),
            },
        },
        "financials": fin,
        "market": {
            "price": price.get("price"),
            "price_currency": price.get("currency"),
            "price_as_of": price.get("as_of"),
            "price_quote_date": price.get("quote_date"),
            "price_basis": price.get("basis") or "latest_quote",
            "price_is_daily_close": price.get("is_daily_close"),
            "price_bar_interval": price.get("bar_interval"),
            "price_exchange": price.get("exchange"),
            "price_is_historical": bool(price.get("requested_as_of")),
            "price_is_delayed": price.get("is_delayed"),
            "price_source": price.get("source"),
            "market_cap": cap.get("value"),
            "market_cap_basis": cap.get("basis"),
            "market_cap_basis_note": cap.get("basis_note"),
            # v3.3.3 P0-1: 시총 산출 상태·거부 사유(오래된 주식수·다중 클래스 환산 불가 등)
            "market_cap_status": cap.get("status"),
            "market_cap_reason": cap.get("reason"),
            "market_cap_price_date": cap.get("price_date"),
            "market_cap_shares_age_days": cap.get("shares_age_days"),
            "market_cap_max_shares_age_days": cap.get("max_shares_age_days"),
            "market_cap_rejections": cap.get("rejections") or [],
            "shares_used": cap.get("shares"),
            "shares_period_end": cap.get("shares_period_end"),
            "shares_basis": {
                "tag": cap.get("shares_tag"),
                "source": "SEC EDGAR XBRL companyfacts (us-gaap / dei)",
                "as_of": cap.get("shares_period_end"),
                "value": cap.get("shares"),
                "basis": cap.get("basis"),
                "form": cap.get("shares_form"),
                "accn": cap.get("shares_accn"),
                "filed": cap.get("shares_filed"),
                "used_for": "market_cap" if cap.get("value") is not None else None,
                "status": cap.get("status"),
                "rejected_reason": cap.get("reason"),
                "rejections": cap.get("rejections") or [],
                "alternative": {
                    "tag": (fin["shares"].get("diluted_latest" if cap.get("basis") == "cover_shares_outstanding" else "cover_outstanding") or {}).get("tag"),
                    "value": (fin["shares"].get("diluted_latest" if cap.get("basis") == "cover_shares_outstanding" else "cover_outstanding") or {}).get("value"),
                    "as_of": (fin["shares"].get("diluted_latest" if cap.get("basis") == "cover_shares_outstanding" else "cover_outstanding") or {}).get("period_end"),
                },
            },
            "risk_free_10y": risk_free.get("value"),
            "risk_free_basis": risk_free.get("value_basis"),
            "risk_free_as_of": risk_free.get("as_of"),
            "risk_free_cross_check": risk_free.get("cross_check"),
        },
        "null_fields": null_fields,
        "error": None,
    }
