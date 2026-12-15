"""Metric computation with full provenance.

Every number in the output carries: the US-GAAP tag it came from, the period,
the raw reported value, the formula and its version, the filing it lives in,
and — when it is missing — a stated reason instead of a number.
"""
from __future__ import annotations

from typing import Any

from . import config, facts as F


def _rnd(x: float | None, digits: int = 10) -> float | None:
    return None if x is None else round(float(x), digits)


def _pct(ratio: float | None) -> str:
    return "N/A" if ratio is None else f"{ratio * 100:.2f}%"


def _fmt_usd(v: float | None) -> str:
    if v is None:
        return "N/A"
    sign = "-" if v < 0 else ""
    return f"{sign}${abs(v) / 1e9:,.3f}B"


def _year_inputs(entry: dict[str, Any], year: dict[str, Any]) -> dict[str, Any]:
    facts = entry.get("facts", {})
    start, end = year["period_start"], year["period_end"]
    out: dict[str, Any] = {}
    notes: list[str] = []
    for logical in ("revenue", "operating_income", "operating_cash_flow", "capex",
                    "diluted_shares", "net_income", "pretax_income", "income_tax"):
        if logical not in config.CONCEPTS:
            continue
        tag, row, warns = F.resolve_duration(facts, logical, start, end)
        out[logical] = {"tag": tag, "row": row}
        notes.extend(warns)
    out["_notes"] = notes
    return out


def _instant_inputs(entry: dict[str, Any], instant: str) -> dict[str, Any]:
    facts = entry.get("facts", {})
    out: dict[str, Any] = {}
    for logical in ("equity", "cash", "debt_total", "debt_noncurrent", "debt_current",
                    "lease_liability_operating", "lease_liability_operating_current",
                    "lease_liability_operating_noncurrent", "lease_liability_finance",
                    "lease_liability_finance_current", "lease_liability_finance_noncurrent"):
        tag, row, _ = F.resolve_instant(facts, logical, instant)
        out[logical] = {"tag": tag, "row": row}
    return out


def _base_record(
    *,
    company: dict[str, Any],
    filing: dict[str, Any],
    as_of: str,
    as_of_label: str,
    fiscal: dict[str, Any],
    metric_id: str,
    metric_label: str,
    value: float | None,
    unit: str,
    formula: str,
    reasons: list[str],
    evidence_refs: list[dict[str, Any]],
    limitations: list[str],
    inputs: list[dict[str, Any]],
    metric_status: str = "완료",
) -> dict[str, Any]:
    return {
        "schema_version": config.SCHEMA_VERSION,
        "symbol": company["ticker"],
        "company_name": company.get("name"),
        "as_of": as_of,
        "as_of_label": as_of_label,
        "fiscal_period": {
            "label": fiscal.get("label"),
            "period_start": fiscal.get("period_start"),
            "period_end": fiscal.get("period_end"),
            "days": fiscal.get("days"),
            "is_53_week": fiscal.get("is_53_week"),
        },
        "filing_url": filing.get("filing_url"),
        "accession": filing.get("accession"),
        "accepted_at": filing.get("accepted_at"),
        "metric_id": metric_id,
        "metric_label": metric_label,
        "value": _rnd(value),
        "unit": unit,
        "formula": formula,
        "formula_version": config.FORMULA_VERSION,
        "metric_status": metric_status,
        "change_vs_prior": None,
        "change_detail": None,
        "boundary_note": None,
        "screen_status": None,          # filled in after the company-level rule runs
        "reasons": reasons,
        "evidence_refs": evidence_refs,
        "limitations": limitations,
        "inputs": inputs,
    }


def _ref(inputs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [i for i in inputs if i.get("tag")]


def compute_company_metrics(
    company: dict[str, Any],
    filing: dict[str, Any],
    years: list[dict[str, Any]],
    as_of: str,
    as_of_label: str,
) -> list[dict[str, Any]]:
    """All metric records for one company at one as_of, oldest fiscal year first."""
    records: list[dict[str, Any]] = []
    meta = filing.get("filing", filing)     # filing entry may wrap facts + metadata
    chron = list(reversed(years))           # oldest -> newest
    per_year = {y["period_end"]: _year_inputs(filing, y) for y in chron}

    # ---- operating margin ---------------------------------------------------
    margin_by_year: dict[str, float | None] = {}
    fcf_by_year: dict[str, float | None] = {}
    dcf_by_year: dict[str, float | None] = {}

    for year in chron:
        inputs = per_year[year["period_end"]]
        rev = inputs["revenue"]["row"]
        op = inputs["operating_income"]["row"]
        reasons: list[str] = []
        ev = [
            F.input_ref(inputs["operating_income"]["tag"], op, "operating_income", year),
            F.input_ref(inputs["revenue"]["tag"], rev, "revenue", year),
        ]
        if rev is None or op is None:
            missing = [n for n, r in (("영업이익", op), ("매출", rev)) if r is None]
            reasons.append(f"필수 입력 결측: {', '.join(missing)}")
            margin = None
            status = "보류"
        else:
            rv, ov = F.fact_value(rev), F.fact_value(op)
            if rv <= 0:
                margin = None
                status = "보류"
                reasons.append("매출이 0 이하라 영업이익률을 계산할 수 없음")
            elif abs(ov / rv) > 10:
                margin = None
                status = "보류"
                reasons.append(
                    f"단위 불일치 의심: 영업이익/매출 = {ov / rv:,.2f} (통화·단위 확인 필요)"
                )
            else:
                margin = ov / rv
                status = "완료"
                reasons.append(f"영업이익 {_fmt_usd(ov)} ÷ 매출 {_fmt_usd(rv)} = {_pct(margin)}")
        margin_by_year[year["period_end"]] = margin
        rec = _base_record(
            company=company, filing=meta, as_of=as_of, as_of_label=as_of_label,
            fiscal=year, metric_id="operating_margin", metric_label="영업이익률",
            value=margin, unit="ratio", formula="operating_income / revenue",
            reasons=reasons, evidence_refs=_ref(ev), limitations=[], inputs=ev,
            metric_status=status,
        )
        if year["is_53_week"]:
            rec["limitations"].append(
                f"{year['days']}일 회계연도(53주)로 52주 연도와 기간 길이가 다름"
            )
        rec["_margin"] = margin
        records.append(rec)

    # ---- free cash flow -----------------------------------------------------
    for year in chron:
        inputs = per_year[year["period_end"]]
        ocf = inputs["operating_cash_flow"]["row"]
        capex = inputs["capex"]["row"]
        reasons, limits, status = [], [], "완료"
        fcf = None
        ev = [
            F.input_ref(inputs["operating_cash_flow"]["tag"], ocf, "operating_cash_flow", year),
            F.input_ref(inputs["capex"]["tag"], capex, "capex", year),
        ]
        if ocf is None or capex is None:
            missing = [n for n, r in (("영업활동현금흐름", ocf), ("설비투자", capex)) if r is None]
            reasons.append(f"필수 입력 결측: {', '.join(missing)}")
            status = "보류"
        else:
            ocf_v = F.fact_value(ocf)
            capex_raw = F.fact_value(capex)
            capex_v = abs(capex_raw)           # cash outflow normalized to positive
            fcf = ocf_v - capex_v
            reasons.append(
                f"영업활동현금흐름 {_fmt_usd(ocf_v)} − 설비투자 {_fmt_usd(capex_v)} = {_fmt_usd(fcf)}"
            )
            if capex_raw < 0:
                limits.append(
                    "설비투자가 음수 부호로 보고되어 절대값으로 정규화함 "
                    f"(원값 {capex_raw:,.0f})"
                )
            ev[1]["sign_normalized_from"] = capex_raw
            if capex_v == 0:
                limits.append("설비투자 0으로 태깅됨 — 자본화 지출이 다른 태그에 있을 수 있음")
            elif capex_v > 0.25 * abs(F.fact_value(ocf) or 1):
                limits.append("설비투자가 영업현금흐름의 25%를 넘음 — 리스 취득(capital lease) 포함 여부 확인 필요")
            if any(k in str(capex.get("tag")) for k in ("ProductiveAssets", "CapitalImprovements")):
                limits.append(
                    f"설비투자 태그가 {capex.get('tag')} — 현금 유형자산 취득액과 동일 개념인지 원문 대조함(부록 README)"
                )
        fcf_by_year[year["period_end"]] = fcf
        rec = _base_record(
            company=company, filing=meta, as_of=as_of, as_of_label=as_of_label,
            fiscal=year, metric_id="free_cash_flow", metric_label="잉여현금흐름(FCF)",
            value=fcf, unit="USD",
            formula="operating_cash_flow - abs(capex); 투자활동현금흐름 전체는 차감하지 않음",
            reasons=reasons, evidence_refs=_ref(ev), limitations=limits, inputs=ev,
            metric_status=status,
        )
        rec["_fcf"] = fcf
        records.append(rec)

    # ---- diluted FCF per share ---------------------------------------------
    for year in chron:
        inputs = per_year[year["period_end"]]
        shares = inputs["diluted_shares"]["row"]
        fcf = fcf_by_year.get(year["period_end"])
        ev = [
            F.input_ref(inputs["diluted_shares"]["tag"], shares, "diluted_shares", year),
        ]
        reasons, limits, status = [], [], "완료"
        value = None
        if fcf is None:
            reasons.append("FCF가 보류라 주당 FCF를 계산할 수 없음")
            status = "보류"
        elif shares is None:
            reasons.append("필수 입력 결측: 희석 가중평균주식수")
            status = "보류"
        else:
            sh = F.fact_value(shares)
            if sh <= 0:
                reasons.append("희석 가중평균주식수가 0 이하")
                status = "보류"
            else:
                value = fcf / sh
                if sh < 1e6:
                    limits.append(
                        f"주식수가 {sh:,.0f}로 보고됨 — 천·백만 단위 표시 여부를 원문에서 확인"
                    )
                reasons.append(
                    f"FCF {_fmt_usd(fcf)} ÷ 희석주식수 {sh / 1e6:,.1f}백만주 = ${value:,.2f}/주"
                )
        rec = _base_record(
            company=company, filing=meta, as_of=as_of, as_of_label=as_of_label,
            fiscal=year, metric_id="diluted_fcf_per_share", metric_label="희석주당 FCF",
            value=value, unit="USD/shares",
            formula="free_cash_flow / weighted_average_diluted_shares_outstanding",
            reasons=reasons, evidence_refs=_ref(ev), limitations=limits, inputs=ev,
            metric_status=status,
        )
        rec["_dcf"] = value
        dcf_by_year[year["period_end"]] = value
        records.append(rec)

    # ---- cash conversion over the 3-year window -----------------------------
    window = chron[-config.MIN_HISTORY_YEARS:]
    fcf_vals = [fcf_by_year.get(y["period_end"]) for y in window]
    ni_vals, ni_inputs = [], []
    for y in window:
        inp = per_year[y["period_end"]]
        ni = inp["net_income"]["row"]
        ni_vals.append(F.fact_value(ni) if ni is not None else None)
        ni_inputs.append(F.input_ref(inp["net_income"]["tag"], ni, "net_income", y))
    reasons, status = [], "완료"
    conversion = None
    if any(v is None for v in fcf_vals):
        reasons.append("3년 중 FCF가 보류인 연도가 있어 현금전환을 계산할 수 없음")
        status = "보류"
    elif any(v is None for v in ni_vals):
        reasons.append("3년 중 순이익 결측")
        status = "보류"
    else:
        fcf_sum, ni_sum = sum(fcf_vals), sum(ni_vals)
        if ni_sum <= 0:
            reasons.append(f"분모(3년 순이익 합)가 {_fmt_usd(ni_sum)}로 비양수 — 보류")
            status = "보류"
        else:
            conversion = fcf_sum / ni_sum
            reasons.append(
                f"3년 FCF 합 {_fmt_usd(fcf_sum)} ÷ 3년 순이익 합 {_fmt_usd(ni_sum)} = {conversion * 100:.1f}%"
            )
    span = {
        "label": f"{window[0]['label']}~{window[-1]['label']}",
        "period_start": window[0]["period_start"],
        "period_end": window[-1]["period_end"],
        "days": None,
        "is_53_week": any(y["is_53_week"] for y in window),
    }
    rec = _base_record(
        company=company, filing=filing, as_of=as_of, as_of_label=as_of_label,
        fiscal=span, metric_id="cash_conversion_3y", metric_label="현금전환(3년)",
        value=conversion, unit="ratio",
        formula="sum(free_cash_flow, 3 fiscal years) / sum(net_income, same 3 fiscal years)",
        reasons=reasons,
        evidence_refs=_ref(ni_inputs),
        limitations=["재고 유동화·일회성 현금 유입 여부는 별도 정성 검토 대상"],
        inputs=ni_inputs, metric_status=status,
    )
    rec["_fcf_sum"] = None if any(v is None for v in fcf_vals) else sum(fcf_vals)
    rec["_conversion"] = conversion
    records.append(rec)

    # ---- supplementary ROIC -------------------------------------------------
    records.append(_roic_record(company, filing, chron, as_of, as_of_label))

    # ---- change vs prior year ----------------------------------------------
    for rec in records:
        if rec["metric_id"] in ("operating_margin", "diluted_fcf_per_share"):
            rec["change_vs_prior"], rec["change_detail"], rec["boundary_note"] = _change(rec, records)
        elif rec["metric_id"] == "free_cash_flow":
            prev = _previous(records, rec)
            if prev is not None and rec["value"] is not None and prev["value"] is not None:
                rec["change_detail"] = {"delta_usd": _rnd(rec["value"] - prev["value"])}
    return records


def _previous(records: list[dict[str, Any]], rec: dict[str, Any]) -> dict[str, Any] | None:
    same = [r for r in records if r["metric_id"] == rec["metric_id"]]
    for idx, candidate in enumerate(same):
        if candidate is rec:
            return same[idx - 1] if idx > 0 else None
    return None


def _change(rec: dict[str, Any], records: list[dict[str, Any]]):
    """Improvement/deterioration of the latest year vs the year before it."""
    prev = _previous(records, rec)
    if prev is None:
        return None, None, None
    if rec["value"] is None or prev["value"] is None:
        return None, None, "직전 연도 또는 당해 값이 보류라 변화를 판정하지 않음"
    if rec["metric_id"] == "operating_margin":
        delta_pp = (rec["value"] - prev["value"]) * 100.0
        tol = config.TOLERANCE_OP_MARGIN_PP
        detail = {"delta_pp": _rnd(delta_pp, 6), "prior_value": _rnd(prev["value"]),
                  "this_value": _rnd(rec["value"]), "tolerance_pp": tol}
        label = "영업이익률"
        unit = "pp"
    else:
        delta_pp = rec["value"] - prev["value"]
        tol = config.TOLERANCE_DILUTED_FCF_USD
        detail = {"delta_usd": _rnd(delta_pp, 6), "prior_value": _rnd(prev["value"]),
                  "this_value": _rnd(rec["value"]), "tolerance_usd": tol}
        label = "희석주당 FCF"
        unit = "$"
    boundary = None
    if delta_pp > tol:
        change = config.CHANGE_IMPROVED
    elif delta_pp < -tol:
        change = config.CHANGE_WORSENED
    else:
        change = config.CHANGE_FLAT
        if abs(delta_pp) > 0:
            boundary = (
                f"경계: {label} 변화 {delta_pp:+.4f}{unit}는 표시 반올림 오차(±{tol}{unit}) "
                "안이므로 개선으로 세지 않음"
            )
        else:
            boundary = f"동률: {label} 변화가 정확히 0"
    detail["change"] = change
    return change, detail, boundary


# ---------------------------------------------------------------------------
# ROIC (supplementary)
# ---------------------------------------------------------------------------
_BS = {
    "equity": ("StockholdersEquity",
               "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"),
    "cash": ("CashAndCashEquivalentsAtCarryingValue",),
    "debt_noncurrent": ("LongTermDebtAndCapitalLeaseObligations", "LongTermDebtNoncurrent",
                        "LongTermDebt"),
    "debt_current": ("LongTermDebtAndCapitalLeaseObligationsCurrent", "LongTermDebtCurrent"),
    "short_term": ("CommercialPaper", "ShortTermBorrowings"),
    "lease_op": ("OperatingLeaseLiability",),
    "lease_op_current": ("OperatingLeaseLiabilityCurrent",),
    "lease_op_noncurrent": ("OperatingLeaseLiabilityNoncurrent",),
    "lease_fin": ("FinanceLeaseLiability",),
    "lease_fin_current": ("FinanceLeaseLiabilityCurrent",),
    "lease_fin_noncurrent": ("FinanceLeaseLiabilityNoncurrent",),
}


def _balance_values(entry: dict[str, Any], period_end: str) -> tuple[dict[str, Any], str]:
    """Balance-sheet levels for one date, as the filing's own statement shows them."""
    stmt = entry.get("statements", {}).get("balance_sheet")
    if stmt and period_end in stmt.get("period_columns", []):
        values: dict[str, Any] = {}
        for row in stmt.get("rows", []):
            if period_end in row.get("values", {}):
                values.setdefault((row["concept"], row.get("label")),
                                  row["values"][period_end])
        return values, "statement:balance_sheet"
    inst = _instant_inputs(entry, period_end)
    values = {}
    for _logical, slot in inst.items():
        if slot["row"] is not None:
            values.setdefault((slot["tag"], None), F.fact_value(slot["row"]))
    return values, "facts:instant"


def _lookup(values: dict[str, Any], concepts: tuple[str, ...]):
    for concept in concepts:
        for (tag, label), value in values.items():
            if tag == concept:
                return concept, value, label
    return None, None, None


def _roic_record(company, filing, chron, as_of, as_of_label) -> dict[str, Any]:
    meta = filing.get("filing", filing)
    latest = chron[-1]
    prior = chron[-2] if len(chron) >= 2 else None

    reasons: list[str] = []
    limits: list[str] = [
        "보조 지표. NOPAT = 영업이익 × (1 − 유효세율), 투자자본 = 자기자본 + 부채(유동·비유동·단기차입) "
        "+ 운용리스부채 + 금융리스부채 − 현금성자산, 기초·기말 평균. 재무상태표 표시 금액을 그대로 사용.",
    ]
    status = "완료"
    roic = None

    end_values, end_source = _balance_values(filing, latest["period_end"])
    begin_values, begin_source = (_balance_values(filing, prior["period_end"])
                                  if prior else ({}, "none"))
    if end_source != "statement:balance_sheet":
        limits.append("재무상태표 표시값을 얻지 못해 XBRL 사실값으로 대체(중복 태그 주의)")

    inner = _year_inputs(filing, latest)
    op = inner["operating_income"]["row"]
    pre = inner["pretax_income"]["row"]
    tax = inner["income_tax"]["row"]

    ev = [
        F.input_ref(inner["operating_income"]["tag"], op, "operating_income", latest),
        F.input_ref(inner["pretax_income"]["tag"], pre, "pretax_income", latest),
        F.input_ref(inner["income_tax"]["tag"], tax, "income_tax", latest),
    ]

    def components(values: dict[str, Any], tag_key: str, instant: str):
        picked = {k: _lookup(values, v) for k, v in _BS.items()}
        parts = []
        for key in ("equity", "cash", "debt_noncurrent", "debt_current", "short_term",
                    "lease_op", "lease_op_current", "lease_op_noncurrent",
                    "lease_fin", "lease_fin_current", "lease_fin_noncurrent"):
            concept, value, label = picked[key]
            if concept is not None:
                parts.append({"input_id": f"{tag_key}.{key}", "tag": concept,
                              "value": value, "value_as_reported": value,
                              "unit": "USD", "label": label, "instant": instant})
        return picked, parts

    end_pick, end_parts = components(end_values, "end", latest["period_end"])
    begin_pick, begin_parts = (components(begin_values, "begin", prior["period_end"])
                               if prior else ({}, []))
    ev.extend([dict(p) for p in end_parts])
    ev = [e for e in ev if e.get("tag")]

    if prior is None:
        status = "보류"
        reasons.append("직전 회계연도 말 잔액이 없어 평균 투자자본을 만들 수 없음")
    else:
        eq = end_pick["equity"][1]
        cash = end_pick["cash"][1]
        debt_nc = end_pick["debt_noncurrent"][1]
        debt_c = end_pick["debt_current"][1]
        st_debt = end_pick["short_term"][1]
        lease_fin = end_pick["lease_fin"][1]
        lease_op = end_pick["lease_op"][1]
        lease_op_parts = (end_pick["lease_op_current"][1] or 0.0, end_pick["lease_op_noncurrent"][1] or 0.0)

        def invested(eq_v, cash_v, d_nc, d_c, st, l_fin, l_op, l_op_parts):
            if eq_v is None or cash_v is None:
                return None
            debt = (d_nc or 0.0) + (d_c or 0.0) + (st or 0.0) + (l_fin or 0.0)
            leases = l_op if l_op is not None else sum(x or 0.0 for x in l_op_parts)
            return eq_v + debt + leases - cash_v

        ic_end = invested(eq, cash, debt_nc, debt_c, st_debt, lease_fin,
                          lease_op, lease_op_parts)
        b_eq = begin_pick["equity"][1]
        b_cash = begin_pick["cash"][1]
        b_parts = (begin_pick["lease_op_current"][1] or 0.0,
                   begin_pick["lease_op_noncurrent"][1] or 0.0)
        ic_begin = invested(b_eq, b_cash, begin_pick["debt_noncurrent"][1],
                            begin_pick["debt_current"][1], begin_pick["short_term"][1],
                            begin_pick["lease_fin"][1], begin_pick["lease_op"][1], b_parts)

        if eq is None or cash is None:
            status = "보류"
            reasons.append("자기자본 또는 현금성자산 결측")
        elif eq <= 0:
            status = "보류"
            reasons.append(f"자기자본이 {_fmt_usd(eq)}로 음수 — 투자자본이 불안정해 ROIC 보류")
        elif b_eq is not None and b_eq <= 0:
            status = "보류"
            reasons.append(
                f"기초({prior['label']}) 자기자본이 {_fmt_usd(b_eq)}로 음수 — "
                "평균 투자자본이 왜곡되어 ROIC 보류"
            )
        elif ic_end is None or ic_begin is None:
            status = "보류"
            reasons.append("기초 또는 기말 투자자본을 구성하는 항목 결측")
        else:
            avg_ic = (ic_end + ic_begin) / 2.0
            if avg_ic <= 0:
                status = "보류"
                reasons.append("평균 투자자본이 0 이하라 ROIC 보류")
            elif op is None:
                status = "보류"
                reasons.append("영업이익 결측")
            else:
                rate = None
                if pre is not None and tax is not None:
                    pre_v, tax_v = F.fact_value(pre), F.fact_value(tax)
                    if pre_v > 0:
                        rate = tax_v / pre_v
                if rate is None or not (-0.2 <= rate <= 0.8):
                    rate = config.STATUTORY_TAX_RATE
                    limits.append("유효세율을 신뢰할 수 없어 법정세율 21% 적용")
                else:
                    limits.append(f"유효세율 {rate * 100:.1f}% (세전이익 대비 법인세비용)")
                nopat = F.fact_value(op) * (1.0 - rate)
                roic = nopat / avg_ic
                reasons.append(
                    f"NOPAT {_fmt_usd(nopat)} ÷ 평균 투자자본 {_fmt_usd(avg_ic)} = {roic * 100:.2f}% "
                    f"(기말 IC {_fmt_usd(ic_end)}, 기초 IC {_fmt_usd(ic_begin)})"
                )
                if abs(roic) > 1.5:
                    roic = None
                    status = "보류"
                    reasons.append("ROIC가 ±150%를 넘어 투자자본 왜곡 의심 — 보류")

    rec = _base_record(
        company=company, filing=meta, as_of=as_of, as_of_label=as_of_label,
        fiscal=latest, metric_id="roic", metric_label="ROIC(보조)",
        value=roic, unit="ratio",
        formula=("operating_income*(1-effective_tax_rate) / average(equity + debt_incl_short_term "
                 "+ operating_lease_liability + finance_lease_liability - cash)"),
        reasons=reasons, evidence_refs=[e for e in ev if e.get("tag")],
        limitations=limits, inputs=ev, metric_status=status,
    )
    return rec
