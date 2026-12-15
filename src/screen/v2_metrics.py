"""v2 보조 지표 — GP/A · Owner Earnings 구간 · 현금 기준 주주환원율 (methodology §6.3·§6.6·§6.10).

세 지표 모두 **보조**다. v1 1차 게이트(C1·C2·C3)의 판정을 만들거나 뒤집지 않고,
별도 metric_id(`gp_to_assets`, `owner_earnings_range`, `shareholder_return`)로만 병기된다.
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
    """v2 보조 지표 레코드 전부(GP/A 연도별 + Owner Earnings 구간 + 주주환원율)."""
    records = gp_to_assets_records(company, entry, years, as_of, as_of_label)
    records.append(owner_earnings_record(company, entry, years, as_of, as_of_label))
    records.append(shareholder_return_record(company, entry, years, as_of, as_of_label))
    for rec in records:
        rec["v2_supplement_version"] = config.V2_SUPPLEMENT_VERSION
    return records


# ---------------------------------------------------------------------------
# v2.0.1 현금 기준 배당·자사주 주주환원율 (#70·#78·#83)
#
# 현금흐름표의 실제 현금 유출 행(PaymentsOfDividendsCommonStock,
# PaymentsForRepurchaseOfCommonStock)만 쓴다. 발생주의 배당 선언액이나
# 이익잉여금 처분이 아니므로 문구에 항상 '현금흐름표 기준(Cash basis)'을 붙인다.
# 보조 지표다. 1차 게이트·decisions.json 지문을 건드리지 않는다.
# ---------------------------------------------------------------------------
_SR_LIMITS = [
    "보조 지표다. 1차 게이트(C1·C2·C3)와 `decisions.json` 지문을 바꾸지 않는다.",
    "현금 기준(Cash basis)이다. 배당 선언액(발생주의)·주당 배당액×주식수와 다를 수 있고, "
    "자사주 매입은 실제 현금 지급액이며 취득 주식수와는 다르다.",
    "분모 FCF는 영업활동현금흐름 − |설비투자|다. 운전자본 변동이 섞인 해에는 FCF가 평소보다 "
    "커지거나 작아져 비율이 왜곡될 수 있다.",
    "배당·자사주와 분모 FCF는 같은 회계연도 값으로 맞췄다. 관측일(종가일)과는 다른 기간이며, "
    "관측일 이후에 지급된 배당·매입은 이 수치에 없다.",
    "단일 회계연도 비율만으로 두 회사의 자본배분 우열을 단정하지 않는다. 100% 초과는 그 해 "
    "현금 창출을 넘는 환원이 있었다는 뜻이고, 반복 가능성은 여러 해 추이로만 본다.",
]


def _observation_trading_date(label: str, as_of: str) -> str | None:
    for obs in (*config.OBSERVATION_DATES, config.FOLLOW_UP_OBSERVATION):
        if obs.label == label or obs.as_of == as_of:
            return obs.trading_date
    return None


def _shareholder_return_year(entry: dict[str, Any], year: dict[str, Any]) -> dict[str, Any]:
    """한 회계연도의 현금 기준 배당·자사주·FCF와 그 비율."""
    facts = entry.get("facts", {})
    start, end = year["period_start"], year["period_end"]
    div_tag, div_row, _ = F.resolve_duration(facts, "dividends_paid", start, end)
    buy_tag, buy_row, _ = F.resolve_duration(facts, "share_repurchase", start, end)
    ocf_tag, ocf_row, _ = F.resolve_duration(facts, "operating_cash_flow", start, end)
    cap_tag, cap_row, _ = F.resolve_duration(facts, "capex", start, end)

    dividends = None if div_row is None else abs(F.fact_value(div_row))
    buyback = None if buy_row is None else abs(F.fact_value(buy_row))
    ocf = None if ocf_row is None else F.fact_value(ocf_row)
    capex = None if cap_row is None else abs(F.fact_value(cap_row))
    fcf = None if (ocf is None or capex is None) else ocf - capex
    total = None if (dividends is None or buyback is None) else dividends + buyback

    reasons: list[str] = []
    status = "완료"
    ratio = None
    missing = [n for n, v in (("배당금 지급액", dividends), ("자사주 매입액", buyback),
                              ("잉여현금흐름(FCF)", fcf)) if v is None]
    if missing:
        status = "보류"
        reasons.append("필수 입력 결측: " + ", ".join(missing)
                       + " — 주주환원율을 만들 수 없음")
    elif fcf <= 0:
        status = "보류"
        reasons.append(f"분모 FCF가 {_fmt_usd(fcf)}로 0 이하 — 비율을 해석하지 않음")
    else:
        ratio = total / fcf
        reasons.append(
            f"배당 {_fmt_usd(dividends)} + 자사주 {_fmt_usd(buyback)} = 총환원 {_fmt_usd(total)}"
        )
        reasons.append(f"FCF {_fmt_usd(fcf)} 대비 {ratio * 100:.2f}%")

    return {
        "fiscal_period": year["label"],
        "period_start": start,
        "period_end": end,
        "days": year["days"],
        "is_53_week": year["is_53_week"],
        "status": status,
        "dividends_paid": None if dividends is None else _rnd(dividends),
        "share_repurchase": None if buyback is None else _rnd(buyback),
        "total_return": None if total is None else _rnd(total),
        "fcf": None if fcf is None else _rnd(fcf),
        "ratio": _rnd(ratio),
        "ratio_pct": None if ratio is None else _rnd(ratio * 100, 4),
        "tags": {"dividends_paid": div_tag, "share_repurchase": buy_tag,
                 "operating_cash_flow": ocf_tag, "capex": cap_tag},
        "reasons": reasons,
    }


def shareholder_return_record(
    company: dict[str, Any],
    entry: dict[str, Any],
    years: list[dict[str, Any]],
    as_of: str,
    as_of_label: str,
) -> dict[str, Any]:
    """최신 회계연도 주주환원율(현금 기준)과 3개년 추이."""
    meta = entry.get("filing", entry)
    latest = years[0]
    by_year = {y["period_end"]: _shareholder_return_year(entry, y) for y in years}
    series = [by_year[y["period_end"]] for y in reversed(years)]   # 오래된 연도 → 최신
    current = by_year[latest["period_end"]]

    inputs: list[dict[str, Any]] = []
    facts = entry.get("facts", {})
    for logical in ("dividends_paid", "share_repurchase", "operating_cash_flow", "capex"):
        tag, row, _ = F.resolve_duration(facts, logical, latest["period_start"], latest["period_end"])
        inputs.append(F.input_ref(tag, row, logical, latest))

    status = current["status"]
    reasons = list(current["reasons"])
    limits = list(_SR_LIMITS)
    if latest["is_53_week"]:
        limits.append(f"{latest['days']}일 회계연도(53주)다 — 52주 연도와 단순 비교하지 않는다.")
    if current["ratio"] is not None and current["ratio"] > 1.0:
        limits.append(
            "이 해 총환원이 FCF를 넘었다(100% 초과). 적자·운전자본 회수·차입·현금 잔액 사용이 "
            "섞였는지는 재무상태표·주석 대조가 필요하다."
        )

    observation_date = _observation_trading_date(as_of_label, as_of)
    period_note = (
        f"배당·자사주는 {latest['label']} 현금흐름표({latest['period_start']}~{latest['period_end']})의 "
        f"현금 유출액이고, 관측시점은 {as_of_label}={as_of}"
        + (f" (정규장 마감 {observation_date})" if observation_date else "")
        + f"이다. 회계연도 종료({latest['period_end']})와 관측일은 같은 기간이 아니며, "
        "관측일 이후 집행된 배당·자사주 매입은 이 수치에 포함되지 않는다."
    )

    rec = _base_record(
        company=company, filing=meta, as_of=as_of, as_of_label=as_of_label,
        fiscal=latest, metric_id="shareholder_return",
        metric_label="주주환원율(현금 기준, 보조)",
        value=current["ratio"], unit="ratio",
        formula=("(dividends_paid + share_repurchase) / fcf; "
                 "fcf = operating_cash_flow - abs(capex), 같은 회계연도"),
        reasons=reasons, evidence_refs=[i for i in inputs if i.get("tag")],
        limitations=limits, inputs=inputs, metric_status=status,
    )
    rec["formula_version"] = config.FORMULA_VERSION_V2
    rec["supplementary"] = {
        "gate": "보조 — 1차 게이트 아님",
        "gate_changed_by_this_metric": False,
        "cash_basis": True,
    }
    rec["shareholder_return"] = {
        "basis": config.SHAREHOLDER_RETURN_BASIS,
        "fcf_definition": config.SHAREHOLDER_RETURN_FCF_DEFINITION,
        "fiscal_period": latest["label"],
        "period_alignment": {
            "cash_flow_fiscal_period": latest["label"],
            "cash_flow_period_start": latest["period_start"],
            "cash_flow_period_end": latest["period_end"],
            "cash_flow_days": latest["days"],
            "observation_label": as_of_label,
            "observation_instant": as_of,
            "observation_trading_date": observation_date,
            "same_period": False,
            "note": period_note,
        },
        "dividends_paid": {"value": current["dividends_paid"], "unit": "USD",
                           "tag": current["tags"]["dividends_paid"],
                           "fiscal_period": latest["label"],
                           "period_start": latest["period_start"],
                           "period_end": latest["period_end"]},
        "share_repurchase": {"value": current["share_repurchase"], "unit": "USD",
                             "tag": current["tags"]["share_repurchase"],
                             "fiscal_period": latest["label"],
                             "period_start": latest["period_start"],
                             "period_end": latest["period_end"]},
        "total_return": {"value": current["total_return"], "unit": "USD",
                         "formula": "dividends_paid + share_repurchase"},
        "fcf": {"value": current["fcf"], "unit": "USD",
                "formula": "operating_cash_flow - abs(capex)",
                "tags": {"operating_cash_flow": current["tags"]["operating_cash_flow"],
                         "capex": current["tags"]["capex"]}},
        "ratio": _rnd(current["ratio"]),
        "ratio_pct": current["ratio_pct"],
        "series": [
            {"fiscal_period": row["fiscal_period"], "period_end": row["period_end"],
             "status": row["status"], "dividends_paid": row["dividends_paid"],
             "share_repurchase": row["share_repurchase"], "total_return": row["total_return"],
             "fcf": row["fcf"], "ratio": row["ratio"], "ratio_pct": row["ratio_pct"]}
            for row in series
        ],
        "source_tags": {
            "dividends_paid": list(config.CONCEPTS["dividends_paid"]),
            "share_repurchase": list(config.CONCEPTS["share_repurchase"]),
            "statement": "현금흐름표(Consolidated Statements of Cash Flows) — undimensioned",
            "filing": {"form": meta.get("form"), "accession": meta.get("accession"),
                       "accepted_at": meta.get("accepted_at"),
                       "filing_url": meta.get("filing_url")},
        },
        "shareholder_yield_on_market_cap": {
            "value": None,
            "unit": "ratio",
            "status": "보류",
            "reason": (
                "시가총액(관측일 종가 × 그 시점 발행주식수) 분모의 주주환원 수익률은 B 시점 "
                "주식수가 확정되기 전이라 만들지 않는다. 10-K의 가중평균 희석주식수는 연간 평균이라 "
                "관측일 시점 주식수가 아니므로 분모로 쓰지 않는다."
            ),
            "needs": "관측일 기준 발행주식수(자사주 차감 전)와 종가를 같은 날짜로 확정",
        },
        "single_year_caution": (
            "단일 회계연도 비율만으로 두 회사의 자본배분 우열을 단정하지 않는다. "
            "100% 초과는 그 해 현금 창출을 넘는 환원이 있었다는 뜻이고, 반복 가능성과 지속성은 "
            "3개년 추이(series)와 다음 연차공시로만 판단한다. 이 값은 후보/탈락 판정에 쓰이지 않는다."
        ),
        "supplementary_only": True,
        "affects_primary_gate": False,
    }
    return rec
