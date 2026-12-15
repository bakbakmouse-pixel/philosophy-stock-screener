"""v2 보조 지표 — GP/A 와 Owner Earnings 민감도 구간 (methodology §6.3·§6.6).

두 지표 모두 **보조**다. v1 1차 게이트(C1·C2·C3)의 판정을 만들거나 뒤집지 않고,
별도 metric_id(`gp_to_assets`, `owner_earnings_range`)로만 병기된다.
`decisions.json`(동결 지문)에는 들어가지 않는다(config.V1_GATE_METRIC_IDS).
"""
from __future__ import annotations

from typing import Any

from . import config, facts as F
from .metrics import _base_record, _fmt_usd, _rnd

_GP_LIMITS = [
    "보조 지표다. 1차 정량 게이트(영업이익률·희석주당 FCF·현금전환)를 대체하지 않고 "
    "판정을 덮어쓰지도 않는다(methodology §6.1·§6.3).",
    "Novy-Marx(2013)의 설명변수와 분자(GP)·분모(A)가 같지만, 논문은 수천 개 기업의 "
    "횡단면 수익률 정렬이고 이 값은 같은 업종 2개 기업의 사례다. 논문의 수익성 프리미엄 "
    "수치를 개별 기업에 적용하지 않는다(팀 지표 영업마진·주당 FCF와도 분자·분모가 다르다).",
    "같은 업종 안의 비교와 마진·매출회전 분해 참고용으로만 쓴다. 업종 횡단면 순위가 아니다.",
]

_OE_LIMITS = [
    "Owner Earnings는 버핏이 '유지 설비투자는 추정'이라고 인정한 값이다(methodology §6.6). "
    "단일 점추정으로 쓰지 않고 하한·상한 두 끝값의 구간으로만 읽는다.",
    "하한 = 현행 FCF(총 CapEx 전액 차감), 상한 = OCF − D&A(유지투자 ≈ 감가상각비). "
    "유지·성장 투자를 공시 근거 없이 나누지 않았으므로 두 끝값 사이의 한 점을 골라 쓰지 않는다.",
    "운전자본 증감은 별도 항으로 빼지 않는다. OCF 안에 이미 반영되어 있고, 그 크기는 "
    "재고·매입채무 변동에 따라 해마다 달라진다.",
    "구간 폭이 0에 가깝거나 두 끝값의 순서가 뒤집히면(총 CapEx < D&A) 그 사실을 "
    "`ordering_note`에 적는다. 폭 자체를 임의 문턱으로 잘라 판정하지 않는다.",
]


def _val(slot: dict[str, Any] | None) -> float | None:
    row = (slot or {}).get("row")
    return None if row is None else F.fact_value(row)


def gross_profit_inputs(entry: dict[str, Any], year: dict[str, Any]) -> dict[str, Any]:
    """총이익: GrossProfit 우선, 없으면 매출 − 매출원가 (§6.3).

    두 경로 모두 원공시 XBRL 태그로 추적한다. 어느 경로를 썼는지 남긴다.
    """
    facts = entry.get("facts", {})
    start, end = year["period_start"], year["period_end"]
    gp_tag, gp_row, _ = F.resolve_duration(facts, "gross_profit", start, end)
    if gp_row is not None:
        return {"value": F.fact_value(gp_row), "path": "gross_profit",
                "tag": gp_tag, "row": gp_row, "inputs": [
                    F.input_ref(gp_tag, gp_row, "gross_profit", year)]}

    rv_tag, rv_row, _ = F.resolve_duration(facts, "revenue", start, end)
    cr_tag, cr_row, _ = F.resolve_duration(facts, "cost_of_revenue", start, end)
    inputs = [F.input_ref(rv_tag, rv_row, "revenue", year),
              F.input_ref(cr_tag, cr_row, "cost_of_revenue", year)]
    if rv_row is None or cr_row is None:
        return {"value": None, "path": None, "tag": None, "row": None, "inputs": inputs,
                "reason": "GrossProfit 태그가 없고 매출 또는 매출원가도 결측"}
    value = F.fact_value(rv_row) - abs(F.fact_value(cr_row))
    return {"value": value, "path": "revenue_minus_cost_of_revenue",
            "tag": f"{rv_tag} - {cr_tag}", "row": gp_row, "inputs": inputs}


def gp_to_assets_records(
    company: dict[str, Any],
    entry: dict[str, Any],
    years: list[dict[str, Any]],
    as_of: str,
    as_of_label: str,
) -> list[dict[str, Any]]:
    """최근 3개 회계연도의 GP/A 레코드(오래된 연도 → 최신)."""
    meta = entry.get("filing", entry)
    facts = entry.get("facts", {})
    records: list[dict[str, Any]] = []
    for year in reversed(years):
        gp = gross_profit_inputs(entry, year)
        ta_tag, ta_row, _ = F.resolve_instant(facts, "total_assets", year["period_end"])
        ta = None if ta_row is None else F.fact_value(ta_row)
        # 총자산은 시점(instant) 사실이다. 기간(start~end)으로 적으면 SEC companyfacts
        # 대조(verify)가 같은 사실을 찾지 못하므로 instant로 남긴다.
        inputs = list(gp["inputs"]) + [F.input_ref(ta_tag, ta_row, "total_assets")]
        reasons: list[str] = []
        limits = list(_GP_LIMITS)
        status = "완료"
        value = None

        if gp["path"] is None:
            status = "보류"
            reasons.append(gp.get("reason") or "총이익 결측")
        elif gp["path"] == "revenue_minus_cost_of_revenue":
            reasons.append(
                f"GrossProfit 태그 없음 → 매출 − 매출원가로 총이익 계산: "
                f"{_fmt_usd(gp['value'] if gp['value'] is not None else None)}"
            )
        if ta is None:
            status = "보류"
            reasons.append("총자산(Assets) 결측 — 해당 회계연도 말 재무상태표 값이 원공시에 없음")
        elif ta <= 0:
            status = "보류"
            reasons.append(f"총자산이 {_fmt_usd(ta)}로 0 이하")
        if status == "완료":
            value = gp["value"] / ta
            reasons.append(
                f"총이익 {_fmt_usd(gp['value'])} ÷ 총자산 {_fmt_usd(ta)} = {value * 100:.2f}%"
            )
            if not (-1.0 <= value <= 2.0):
                limits.append(f"GP/A {value:,.2f}는 통상 범위를 벗어남 — 태그·기간 확인 필요")

        rec = _base_record(
            company=company, filing=meta, as_of=as_of, as_of_label=as_of_label,
            fiscal=year, metric_id="gp_to_assets", metric_label="GP/A(보조)",
            value=value, unit="ratio",
            formula=("gross_profit / total_assets; gross_profit = GrossProfit 태그 "
                     "또는 (매출 − 매출원가), total_assets = 기말 Assets"),
            reasons=reasons, evidence_refs=[i for i in inputs if i.get("tag")],
            limitations=limits, inputs=inputs, metric_status=status,
        )
        rec["formula_version"] = config.FORMULA_VERSION_V2
        rec["supplementary"] = {
            "gate": "보조 — 1차 게이트 아님",
            "gate_changed_by_this_metric": False,
            "novy_marx_2013_variable": True,
            "team_metric_equivalent": False,
            "gross_profit_path": gp["path"],
        }
        records.append(rec)

    for idx, rec in enumerate(records):
        prev = records[idx - 1] if idx > 0 else None
        if prev is not None and rec["value"] is not None and prev["value"] is not None:
            delta_pp = (rec["value"] - prev["value"]) * 100.0
            rec["change_detail"] = {
                "delta_pp": _rnd(delta_pp, 6),
                "prior_value": _rnd(prev["value"]),
                "this_value": _rnd(rec["value"]),
                "prior_fiscal_period": prev["fiscal_period"]["label"],
            }
            rec["change_vs_prior"] = (
                config.CHANGE_IMPROVED if delta_pp > 0
                else config.CHANGE_WORSENED if delta_pp < 0
                else config.CHANGE_FLAT
            )
    return records


def owner_earnings_record(
    company: dict[str, Any],
    entry: dict[str, Any],
    years: list[dict[str, Any]],
    as_of: str,
    as_of_label: str,
) -> dict[str, Any]:
    """최신 회계연도의 Owner Earnings 민감도 구간(하한 ~ 상한).

    하한(보수적) = OCF − |CapEx|               … 현행 FCF
    상한(근사)   = OCF − D&A                    … 유지투자를 감가상각비로 근사
    """
    meta = entry.get("filing", entry)
    facts = entry.get("facts", {})
    latest = years[0]
    start, end = latest["period_start"], latest["period_end"]

    ocf_tag, ocf_row, _ = F.resolve_duration(facts, "operating_cash_flow", start, end)
    cap_tag, cap_row, _ = F.resolve_duration(facts, "capex", start, end)
    da_tag, da_row, _ = F.resolve_duration(facts, "depreciation_amortization", start, end)
    sh_tag, sh_row, _ = F.resolve_duration(facts, "diluted_shares", start, end)

    inputs = [F.input_ref(ocf_tag, ocf_row, "operating_cash_flow", latest),
              F.input_ref(cap_tag, cap_row, "capex", latest),
              F.input_ref(da_tag, da_row, "depreciation_amortization", latest),
              F.input_ref(sh_tag, sh_row, "diluted_shares", latest)]
    reasons: list[str] = []
    limits = list(_OE_LIMITS)
    status = "완료"

    ocf = None if ocf_row is None else F.fact_value(ocf_row)
    capex = None if cap_row is None else abs(F.fact_value(cap_row))
    d_and_a = None if da_row is None else abs(F.fact_value(da_row))
    shares = None if sh_row is None else F.fact_value(sh_row)

    lower = upper = None
    missing = [n for n, v in (("영업활동현금흐름", ocf), ("설비투자", capex),
                              ("감가상각비(D&A)", d_and_a)) if v is None]
    if missing:
        status = "보류"
        reasons.append("필수 입력 결측: " + ", ".join(missing)
                       + " — Owner Earnings 구간을 만들 수 없음")
    else:
        lower = ocf - capex
        upper = ocf - d_and_a
        reasons.append(
            f"하한 = 영업현금 {_fmt_usd(ocf)} − 총 CapEx {_fmt_usd(capex)} = {_fmt_usd(lower)}"
        )
        reasons.append(
            f"상한 = 영업현금 {_fmt_usd(ocf)} − D&A {_fmt_usd(d_and_a)} = {_fmt_usd(upper)}"
        )

    range_low = range_high = width = None
    ordering_note = None
    if lower is not None and upper is not None:
        range_low, range_high = min(lower, upper), max(lower, upper)
        width = range_high - range_low
        if upper < lower:
            ordering_note = (
                f"정의상 두 끝값이 교차함(총 CapEx {_fmt_usd(capex)} < D&A {_fmt_usd(d_and_a)}). "
                "구간은 min~max로 표시하지만, 어느 쪽이 하한·상한인지는 정의 그대로 둔다."
            )
            limits.append(ordering_note)

    per_share = None
    if shares and shares > 0 and range_low is not None:
        per_share = {
            "diluted_shares": shares,
            "lower": _rnd(lower / shares),
            "upper": _rnd(upper / shares),
            "low": _rnd(range_low / shares),
            "high": _rnd(range_high / shares),
        }
    elif shares is None:
        limits.append("희석주식수 결측으로 주당 구간을 만들지 못함")

    assumption_sensitive = bool(
        lower is not None and upper is not None and (lower <= 0 < upper or upper <= 0 < lower)
    )

    rec = _base_record(
        company=company, filing=meta, as_of=as_of, as_of_label=as_of_label,
        fiscal=latest, metric_id="owner_earnings_range",
        metric_label="Owner Earnings 구간(보조)",
        value=lower, unit="USD",
        formula=("lower = operating_cash_flow - abs(capex) (현행 FCF); "
                 "upper = operating_cash_flow - depreciation_and_amortization "
                 "(유지 설비투자 ≈ D&A 근사)"),
        reasons=reasons, evidence_refs=[i for i in inputs if i.get("tag")],
        limitations=limits, inputs=inputs, metric_status=status,
    )
    rec["formula_version"] = config.FORMULA_VERSION_V2
    rec["supplementary"] = {
        "gate": "보조 — 1차 게이트 아님",
        "gate_changed_by_this_metric": False,
        "point_estimate_used": False,
    }
    rec["owner_earnings_range"] = {
        "definition": "methodology §6.6 Owner Earnings 민감도 구간",
        "fiscal_period": latest["label"],
        "conservative_lower": {
            "value": _rnd(lower),
            "formula": "operating_cash_flow - abs(capex)",
            "note": "총 CapEx 전액을 유지투자로 보는 보수적 끝값(=현행 FCF)",
        },
        "approximation_upper": {
            "value": _rnd(upper),
            "formula": "operating_cash_flow - depreciation_and_amortization",
            "note": "유지 설비투자를 D&A로 근사한 상한 근사",
        },
        "range_low": _rnd(range_low),
        "range_high": _rnd(range_high),
        "width": _rnd(width),
        "width_ratio_of_lower": (
            None if not lower or width is None else _rnd(width / abs(lower))
        ),
        "ordering_inverted": bool(lower is not None and upper is not None and upper < lower),
        "ordering_note": ordering_note,
        "per_share": per_share,
        "assumption_sensitive": assumption_sensitive,
        "sensitivity_rule": ("하한과 상한의 부호가 갈려(0을 포함) 현금 창출 판정이 뒤집힐 때만 "
                             "'가정에 민감'으로 표기한다(사전 규칙). 폭 자체는 사실값으로만 적는다."),
        "not_a_single_value": ("Owner Earnings는 단일 숫자로 쓰지 않는다. 이 구간의 한 점을 "
                               "골라 가격 판단의 분모로 삼지 않는다."),
        "capital_cost_note": "할인율(자본비용)은 이번 범위에서 추정하지 않았다. 내재가치 계산 아님.",
    }
    return rec


def compute_v2_metrics(
    company: dict[str, Any],
    entry: dict[str, Any],
    years: list[dict[str, Any]],
    as_of: str,
    as_of_label: str,
) -> list[dict[str, Any]]:
    """v2 보조 지표 레코드 전부(GP/A 연도별 + Owner Earnings 구간 1건)."""
    records = gp_to_assets_records(company, entry, years, as_of, as_of_label)
    records.append(owner_earnings_record(company, entry, years, as_of, as_of_label))
    for rec in records:
        rec["v2_supplement_version"] = config.V2_SUPPLEMENT_VERSION
    return records
