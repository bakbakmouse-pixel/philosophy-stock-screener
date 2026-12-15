"""Markdown and static HTML rendering of the replay result."""
from __future__ import annotations

import html
from typing import Any

from . import config


def _usd(v: float | None, digits: int = 3) -> str:
    if v is None:
        return "N/A"
    sign = "-" if v < 0 else ""
    return f"{sign}${abs(v) / 1e9:,.{digits}f}B"


def _pct(v: float | None, digits: int = 2) -> str:
    return "N/A" if v is None else f"{v * 100:,.{digits}f}%"


def _pp(v: float | None) -> str:
    return "N/A" if v is None else f"{v:+,.2f}pp"


def _usd_share(v: float | None) -> str:
    return "N/A" if v is None else f"${v:,.2f}"


def _usd_share_delta(v: float | None) -> str:
    return "N/A" if v is None else f"{v:+,.2f}"


def _headline(result: dict[str, Any]) -> str:
    candidates = [c for c in result["comparison"] if c["status_b"] == config.STATUS_CANDIDATE]
    parts = []
    if candidates:
        parts.append(f"B 시점 정량 검토 후보 {len(candidates)}개: " + ", ".join(c["symbol"] for c in candidates))
    else:
        parts.append("B 시점 정량 검토 후보 0개")
    for c in result["comparison"]:
        parts.append(f"{c['symbol']} {c['status_a']}→{c['status_b']}")
    return " · ".join(parts)


def _metric_rows(doc: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for metric_id in ("operating_margin", "free_cash_flow", "diluted_fcf_per_share",
                      "cash_conversion_3y", "roic"):
        for rec in doc["metrics"]:
            if rec["metric_id"] == metric_id:
                rows.append(rec)
    return rows


def _show_value(rec: dict[str, Any]) -> str:
    v = rec["value"]
    if rec["metric_id"] == "operating_margin" or rec["metric_id"] == "roic":
        return _pct(v)
    if rec["metric_id"] == "cash_conversion_3y":
        return "N/A" if v is None else f"{v * 100:,.0f}%"
    if rec["metric_id"] == "free_cash_flow":
        return _usd(v)
    if rec["metric_id"] == "diluted_fcf_per_share":
        return _usd_share(v)
    return "N/A" if v is None else f"{v:,.4f}"


def _case_card(doc: dict[str, Any]) -> dict[str, Any]:
    k = doc["screen"]["checks"]
    c1 = next(x for x in k if x["check_id"] == "C1_operating_margin_improved")
    c2 = next(x for x in k if x["check_id"] == "C2_diluted_fcf_per_share_improved")
    c3 = next(x for x in k if x["check_id"] == "C3_three_year_cumulative_fcf_positive")
    margin = [r for r in doc["metrics"] if r["metric_id"] == "operating_margin"][-1]
    dcf = [r for r in doc["metrics"] if r["metric_id"] == "diluted_fcf_per_share"][-1]
    fcf_rows = [r for r in doc["metrics"] if r["metric_id"] == "free_cash_flow"]
    conv = [r for r in doc["metrics"] if r["metric_id"] == "cash_conversion_3y"][0]
    rev_rows = [r for r in doc["metrics"] if r["metric_id"] == "operating_margin"]
    return {
        "c1": c1, "c2": c2, "c3": c3, "margin": margin, "dcf": dcf,
        "fcf_rows": fcf_rows, "conv": conv, "rev_rows": rev_rows,
    }


def _revenue_change(doc: dict[str, Any]) -> float | None:
    """Revenue growth of the latest fiscal year, from the margin records' inputs."""
    rows = [r for r in doc["metrics"] if r["metric_id"] == "operating_margin"]
    if len(rows) < 2:
        return None
    def rev(rec):
        for i in rec["inputs"]:
            if i.get("input_id") == "revenue" and i.get("value"):
                return i["value"]
        return None
    cur, prev = rev(rows[-1]), rev(rows[-2])
    if not cur or not prev:
        return None
    return cur / prev - 1.0


def counterargument_branch(doc: dict[str, Any]) -> str:
    """Which direction the two headline metrics moved (drives the counterargument)."""
    card = _case_card(doc)
    margin, dcf = card["margin"], card["dcf"]
    if margin["value"] is None or dcf["value"] is None:
        return "missing_inputs"
    d1 = margin["change_detail"]["delta_pp"] if margin.get("change_detail") else 0.0
    d2 = dcf["change_detail"]["delta_usd"] if dcf.get("change_detail") else 0.0
    if d1 > 0 and d2 <= 0:
        return "margin_up_cash_down"
    if d1 <= 0 and d2 > 0:
        return "margin_down_cash_up"
    if d1 <= 0 and d2 <= 0:
        return "both_down"
    return "both_up"


def counterargument(doc: dict[str, Any]) -> str:
    card = _case_card(doc)
    margin, dcf = card["margin"], card["dcf"]
    rev_chg = _revenue_change(doc)
    fcf_rows = card["fcf_rows"]
    fcf_chg = None
    if len(fcf_rows) >= 2 and fcf_rows[-1]["value"] and fcf_rows[-2]["value"]:
        fcf_chg = fcf_rows[-1]["value"] / fcf_rows[-2]["value"] - 1.0
    bits = [
        f"매출 {('%+.1f%%' % (rev_chg * 100)) if rev_chg is not None else 'N/A'}",
        f"영업이익률 {_pp(margin.get('change_detail', {}).get('delta_pp') if margin.get('change_detail') else None)}",
        f"FCF {('%+.1f%%' % (fcf_chg * 100)) if fcf_chg is not None else 'N/A'}",
        f"희석주당 FCF {_usd_share_delta(dcf.get('change_detail', {}).get('delta_usd') if dcf.get('change_detail') else None)}",
    ]
    facts = ", ".join(bits)
    if margin["value"] is None or dcf["value"] is None:
        return f"핵심 입력이 결측이라 반론을 세울 수 없다({facts}). 원공시 대조가 먼저다."
    branch = counterargument_branch(doc)
    if branch == "margin_up_cash_down":
        core = ("마진은 올랐지만 주당 현금은 줄었다. 마진 개선이 가격 결정력이 아니라 "
                "원가·인플레이션 효과나 비용 이연에서 온 것이라면 다음 연도에 되돌려질 수 있다.")
    elif branch == "margin_down_cash_up":
        core = ("주당 현금은 늘었지만 마진은 내렸다. 현금 증가가 재고 축소·운전자본 방출·"
                "투자 축소에서 온 일회성이라면 반복되지 않는다.")
    elif branch == "both_down":
        core = "수익성과 주당 현금이 같은 방향으로 나빠졌다. 규모 확대가 실적을 키운 것이 아니라 사업의 질이 흔들린 신호일 수 있다."
    else:
        core = "두 지표가 함께 개선됐다. 다만 이 표본만으로 가격 결정력이나 재투자 성과가 증명되지는 않는다."
    return f"{core} 사실: {facts}. (팀 1차 분석 · 뮤즈 원문 대조 대상)"


def next_check(doc: dict[str, Any]) -> str:
    card = _case_card(doc)
    margin, dcf = card["margin"], card["dcf"]
    if margin["value"] is None or dcf["value"] is None:
        return "결측 입력이 채워지는 첫 공시에서 지표를 재계산한다."
    m_thr = margin["value"] * 100 + config.TOLERANCE_OP_MARGIN_PP
    d_thr = dcf["value"] + config.TOLERANCE_DILUTED_FCF_USD
    return (
        f"다음 연차 공시에서 영업이익률이 {m_thr:,.2f}%를 넘고 희석주당 FCF가 "
        f"${d_thr:,.2f}를 넘으면 두 조건이 동시에 개선으로 뒤집힌다. "
        f"3년 누적 FCF가 양수를 유지하는지, 매출·기존점 매출·재고 회전이 함께 움직이는지 확인한다."
    )


def next_check_thresholds(doc: dict[str, Any]) -> dict[str, Any]:
    card = _case_card(doc)
    margin, dcf = card["margin"], card["dcf"]
    if margin["value"] is None or dcf["value"] is None:
        return {"operating_margin_pct_above": None, "diluted_fcf_per_share_above": None}
    return {
        "operating_margin_pct_above": round(margin["value"] * 100 + config.TOLERANCE_OP_MARGIN_PP, 4),
        "diluted_fcf_per_share_above": round(dcf["value"] + config.TOLERANCE_DILUTED_FCF_USD, 4),
        "tolerance_op_margin_pp": config.TOLERANCE_OP_MARGIN_PP,
        "tolerance_diluted_fcf_usd": config.TOLERANCE_DILUTED_FCF_USD,
    }


# Backwards-compatible private aliases (stage 1 call sites).
_counterargument = counterargument
_next_check = next_check


# ---------------------------------------------------------------------------
# Markdown
# ---------------------------------------------------------------------------
def render_markdown(result: dict[str, Any]) -> str:
    L: list[str] = []
    scope = result["scope"]
    L.append("# HD·LOW 공시·가격 기반 기업 발굴 — 2단계 재생 결과")
    L.append("")
    L.append(f"**한 줄 결론:** {_headline(result)}")
    L.append("")
    L.append(
        f"- 대상: {', '.join(scope['universe'])} ({scope['industry']})  "
    )
    for o in scope["observation_dates"]:
        L.append(f"- {o['label']} = {o['as_of']} ({o['note']})")
    L.append(f"- 규칙 {scope['rule_version']} · 수식 {scope['formula_version']} · 스키마 {scope['schema_version']}")
    L.append("- 판정은 표시 반올림 전 원값으로 한다. 경계·동률은 개선으로 세지 않는다.")
    L.append("- 정량 판정과 뮤즈 정성 검토, B 이후 사후 평가는 각각 별도 필드다(서로 덮어쓰지 않는다).")
    L.append("")

    L.append("## 비교표")
    L.append("")
    L.append("| 회사 | 시점 | 최신 회계연도 | 영업이익률 | Δ | FCF | 희석주당 FCF | Δ | 3년 FCF 누적 | 현금전환(3년) | ROIC | 정량 판정 | 정성(뮤즈) | B 종가 | FCF 수익률(B 기준) |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for doc in result["documents"]:
        card = _case_card(doc)
        fcf_sum = card["c3"].get("value")
        ctx = doc.get("price_context") or {}
        review = doc.get("qualitative_review") or {}
        price = (ctx.get("price") or {}).get("value")
        yield_latest = ctx.get("fcf_yield_latest")
        L.append(
            "| {sym} | {label} {date} | {fy} | {m} | {dm} | {fcf} | {dcf} | {dd} | {fsum} | {conv} | {roic} | **{status}** | {qual} | {price} | {yld} |".format(
                sym=doc["symbol"],
                label=doc["as_of_label"],
                date=doc["trading_date"],
                fy=doc["fiscal_period"]["latest_label"],
                m=_show_value(card["margin"]),
                dm=_pp(card["margin"].get("change_detail", {}).get("delta_pp") if card["margin"].get("change_detail") else None),
                fcf=_show_value(card["fcf_rows"][-1]),
                dcf=_show_value(card["dcf"]),
                dd=_usd_share_delta(card["dcf"].get("change_detail", {}).get("delta_usd") if card["dcf"].get("change_detail") else None),
                fsum=_usd(fcf_sum),
                conv=_show_value(card["conv"]),
                roic=_show_value([r for r in doc["metrics"] if r["metric_id"] == "roic"][-1]),
                status=doc["screen_status"],
                qual=(review.get("status") or "—") if review else "—",
                price=("N/A" if price is None else f"${price:,.2f}"),
                yld=("N/A" if yield_latest is None else f"{yield_latest * 100:,.2f}%") + ("*" if doc["as_of_label"] != "B" else ""),
            )
        )
    L.append("")
    L.append("> *FCF 수익률은 각 시점에 알려진 희석주당 FCF ÷ 그 관측일 종가다. "
             "B 열의 종가·수익률을 먼저 보고, A는 3년 평균과 비교하기 위해 병기했다.")
    L.append("")
    L.append("| 회사 | A 판정 | B 판정 | A→B 전이 | 정성(뮤즈, B) | 하나로 읽기 |")
    L.append("|---|---|---|---|---|---|")
    for c in result["comparison"]:
        L.append(f"| {c['symbol']} | {c['status_a']} | {c['status_b']} | {c['transition']} ({c['transition_detail']}) | "
                 f"{c.get('qualitative_status_b') or '—'} | {c.get('combined_label_b') or '—'} |")
    L.append("")
    L.append("> 판정이 모두 비후보인 경우의 전이는 상태를 그대로 유지한 것이며, 후보 승격이 아니다.")
    L.append("")

    L.append("## 사례 카드")
    for doc in result["documents"]:
        card = _case_card(doc)
        L.append("")
        L.append(f"### {doc['symbol']} — {doc['company_name']} · {doc['as_of_label']} ({doc['trading_date']})")
        L.append("")
        L.append(f"**한 줄 결론:** {doc['symbol']} {doc['fiscal_period']['latest_label']} 판정은 **{doc['screen_status']}** — " + "; ".join(doc["screen"]["reasons"]))
        L.append("")
        L.append(f"- 사용 공시: {doc['form']} `{doc['accession']}` (accepted {doc['accepted_at']}, period {doc['fiscal_period']['latest_period_end']})")
        L.append(f"- 원문: {doc['filing_url']}")
        L.append(f"- 최근 3개 회계연도: " + ", ".join(
            f"{h['label']}({h['period_start']}~{h['period_end']}, {h['days']}일)" for h in doc["fiscal_period"]["history"]))
        L.append("")
        L.append("| 지표 | 기간 | 값 | 변화 | 상태 |")
        L.append("|---|---|---|---|---|")
        for rec in _metric_rows(doc):
            chg = ""
            if rec.get("change_detail"):
                if rec["metric_id"] == "operating_margin":
                    chg = _pp(rec["change_detail"].get("delta_pp"))
                elif rec["metric_id"] == "diluted_fcf_per_share":
                    chg = _usd_share_delta(rec["change_detail"].get("delta_usd"))
                elif rec["metric_id"] == "free_cash_flow":
                    chg = _usd(rec["change_detail"].get("delta_usd"))
            elif rec.get("change_vs_prior"):
                chg = rec["change_vs_prior"]
            L.append(f"| {rec['metric_label']} | {rec['fiscal_period']['label']} | {_show_value(rec)} | {chg or '—'} | {rec['metric_status']} |")
        L.append("")
        L.append(f"- **체크:** C1 마진 개선={card['c1']['passed']} ({card['c1']['change']}), "
                 f"C2 희석주당 FCF 개선={card['c2']['passed']} ({card['c2']['change']}), "
                 f"C3 3년 누적 FCF>0={card['c3']['passed']}")
        L.append(f"- **가장 강한 반론:** {_counterargument(doc)}")
        L.append(f"- **다음 공시에서 볼 조건:** {_next_check(doc)}")
        review = doc.get("qualitative_review") or {}
        if review.get("applicable", True) and review.get("status"):
            L.append(f"- **뮤즈 정성 검토 (정량 판정과 별도):** {_qualitative_line(review)}")
        L.append("")

    L.append(_markdown_prices(result))
    L.append(_markdown_qualitative(result))
    L.append(_markdown_outcome(result))

    L.append("## 수식·규칙 (동결)")
    L.append("")
    L.append(f"- 규칙 {scope['rule_version']}: {result['documents'][0]['screen']['rule_statement']}")
    formulas = {
        "영업이익률": "operating_income / revenue (변화는 pp, 반올림 전 판정)",
        "FCF": "operating_cash_flow − abs(capex). 투자활동현금흐름 전체는 차감하지 않는다",
        "희석주당 FCF": "free_cash_flow / weighted_average_diluted_shares_outstanding",
        "현금전환(3년)": "sum(FCF, 최근 3개 회계연도) / sum(순이익, 같은 3개 연도). 분모가 0 이하면 보류",
        "ROIC(보조)": "NOPAT = 영업이익×(1−유효세율); 투자자본 = 자기자본+부채(리스 포함)+운용리스부채−현금; 기초·기말 평균. 음의 자기자본 등 불안정 시 보류",
    }
    for k, v in formulas.items():
        L.append(f"- **{k}**: {v}")
    L.append("")

    L.append("## 한계와 미검증")
    L.append("")
    for lim in result["limitations"]:
        L.append(f"- {lim}")
    for doc in result["documents"]:
        for lim in doc["limitations"][len(config.LIMITATION_STANDING):]:
            L.append(f"- ({doc['symbol']} {doc['as_of_label']}) {lim}")
        for rec in doc["metrics"]:
            for lim in rec["limitations"]:
                L.append(f"- ({doc['symbol']} {doc['as_of_label']} · {rec['metric_label']} {rec['fiscal_period']['label']}) {lim}")
    L.append("")

    L.append("## 부록: as_of 이후 접수되어 배제한 공시")
    L.append("")
    any_excluded = False
    for doc in result["documents"]:
        for ex in doc["excluded_filings"]:
            any_excluded = True
            L.append(f"- ({doc['symbol']} {doc['as_of_label']} 기준) {ex['form']} `{ex['accession']}` accepted {ex['accepted_at']} — {ex['reason']}")
    if not any_excluded:
        L.append("- 없음")
    L.append("")
    return "\n".join(L)


# ---------------------------------------------------------------------------
# Markdown: price / qualitative / outcome sections (stage 2)
def _pct_or_na(v: float | None, digits: int = 2) -> str:
    return "N/A" if v is None else f"{v * 100:,.{digits}f}%"


def _pp_or_na(v: float | None) -> str:
    return "N/A" if v is None else f"{v:+,.2f}pp"


def _qualitative_line(review: dict[str, Any]) -> str:
    if not review:
        return "—"
    status = review.get("status") or "적용 없음"
    basis = "; ".join(review.get("basis") or [])
    return (f"**{status}** — {basis} "
            f"(정량 {review.get('quant_status') or '—'} 유지, 덮어쓰지 않음 · {review.get('reviewer')})")


def _markdown_prices(result: dict[str, Any]) -> str:
    L: list[str] = ["## 가격 지표 — 하워드 막스 관점", ""]
    docs = result["documents"]
    if not any(d.get("price_context") for d in docs):
        L.append("- 가격 데이터가 이 실행에 포함되지 않았다(`--no-prices` 또는 가격 파일 부재). 가격 열은 보류.")
        L.append("")
        return "\n".join(L)
    L.append("| 회사 | 시점 | 종가(USD) | 종가 거래일 | 기준 희석주당 FCF | FCF 수익률 | 3년 평균 수익률 | 평균 대비 | 동종 대비 |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for doc in docs:
        ctx = doc.get("price_context") or {}
        price = ctx.get("price") or {}
        basis = ctx.get("valuation_basis") or {}
        peer = ctx.get("peer") or {}
        L.append(
            "| {sym} | {label} {date} | {price} | {pdate} | ${dcf} ({fy}) | {y} | {avg} | {vs} | {peer} |".format(
                sym=doc["symbol"], label=doc["as_of_label"], date=doc["trading_date"],
                price=("N/A" if price.get("value") is None else f"${price['value']:,.2f}"),
                pdate=price.get("price_date") or "N/A",
                dcf=("N/A" if basis.get("value") is None else f"{basis['value']:,.2f}"),
                fy=basis.get("fiscal_period"),
                y=_pct_or_na(ctx.get("fcf_yield_latest")),
                avg=_pct_or_na(ctx.get("fcf_yield_3y_avg")),
                vs=_pp_or_na(ctx.get("fcf_yield_vs_3y_avg_pp")),
                peer=(f"{peer.get('symbol')} 대비 {peer.get('diff_pp'):+,.2f}pp"
                      if peer.get("diff_pp") is not None else "N/A"),
            )
        )
    L.append("")
    for doc in docs:
        ctx = doc.get("price_context") or {}
        if not ctx:
            continue
        L.append(f"### {doc['symbol']} {doc['as_of_label']} 가격·기대 차이")
        L.append("")
        price = ctx.get("price") or {}
        if price.get("value") is None:
            L.append(f"- 종가: 보류 — {price.get('reason')}")
            L.append("")
            continue
        sources = ", ".join(f"{s['name']} ${s['value']:,.2f}" for s in price.get("sources") or [])
        L.append(f"- 종가: ${price['value']:,.2f} ({price.get('price_date')}, {price.get('kind')}) — 교차 검증: {sources}")
        if price.get("note"):
            L.append(f"- {price['note']}")
        annual = ctx.get("annual_yields") or []
        if annual:
            parts = []
            for a in annual:
                price_txt = "N/A" if not a.get("price") else "$" + format(a["price"], ",.2f")
                parts.append(f"{a['fiscal_period']} {_pct_or_na(a.get('fcf_yield'))} (연도말 종가 {price_txt})")
            L.append("- 연도별 FCF 수익률: " + " · ".join(parts))
        if ctx.get("alternative_explanation"):
            L.append(f"- **기대 차이와 대안 해석:** {ctx['alternative_explanation']}")
        ret = ctx.get("price_return") or {}
        if ret:
            L.append(f"- A→B 가격 변화(배당 조정 종가): {ret['change_pct'] * 100:+,.2f}% "
                     f"({ret['from']['date']} → {ret['to']['date']}) — 서술용 사실, 성과 검증 아님")
        for lim in ctx.get("limitations") or []:
            L.append(f"- (한계) {lim}")
        L.append("")
    return "\n".join(L)


def _markdown_qualitative(result: dict[str, Any]) -> str:
    L: list[str] = ["## 뮤즈 정성 검토 (정량 판정과 별도 필드)", ""]
    rows = [(d["symbol"], d.get("qualitative_review")) for d in result["documents"]]
    rows = [(s, r) for s, r in rows if r and r.get("applicable", True) and r.get("status")]
    if not rows:
        L.append("- 이 실행에는 정성 검토가 포함되지 않았다.")
        L.append("")
        return "\n".join(L)
    L.append("| 회사 | 정량 판정 | 정성 검토 | 하나로 읽기 | 근거(뮤즈) |")
    L.append("|---|---|---|---|---|")
    for symbol, review in rows:
        L.append(f"| {symbol} | {review.get('quant_status')} | {review.get('status')} | "
                 f"{review.get('combined_label') or '—'} | {'; '.join(review.get('basis') or [])} |")
    L.append("")
    for symbol, review in rows:
        L.append(f"- **{symbol}** {review.get('headline')}")
        L.append(f"  - 출처: {review.get('source')}")
        L.append(f"  - 정량에 미치는 영향: {review.get('effect_on_quant')}")
        for item in review.get("unverified_by_pickle") or []:
            L.append(f"  - (미검증) {item}")
    L.append("")
    return "\n".join(L)


def _markdown_outcome(result: dict[str, Any]) -> str:
    L: list[str] = ["## 사후 평가 — B 판정 고정 이후 (분리 레코드)", ""]
    follow = result.get("follow_up")
    if not follow:
        L.append("- 사후 평가가 이 실행에 포함되지 않았다(`--no-follow-up`). B 판정은 그대로다.")
        L.append("")
        return "\n".join(L)
    L.append(f"- 판정 고정: 커밋 `{follow.get('frozen_commit', '')[:7]}` · 규칙 `{follow.get('frozen_rule_version')}`")
    L.append(f"- 후속 관측: {follow['follow_up_observation']['as_of']} — {follow['follow_up_observation']['note']}")
    L.append("- 분리 원칙: 이 섹션의 값은 B 판정·사례 선택·임계치에 어떤 식으로도 되먹이지 않았다. "
             "규칙은 동결본을 그대로 후속 데이터에 적용했다.")
    L.append("")
    L.append("| 회사 | B 정량 | 후속 정량 | 변화 | 영업이익률 | 희석주당 FCF | 3년 현금전환 | 가설 판정 | 원공시 |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for symbol, record in (follow.get("records") or {}).items():
        obs = (record.get("observations") or [{}])[0]
        m = obs.get("metrics") or {}
        verdict = record.get("verdict") or {}
        hyp = record.get("hypothesis") or {}
        L.append("| {sym} | {b} | {f} | {chg} | {m} | {dcf} | {conv} | {hyp} | {url} |".format(
            sym=symbol,
            b=verdict.get("quant_status_b"),
            f=verdict.get("quant_status_follow_up"),
            chg="변화 없음" if not verdict.get("changed") else (verdict.get("transition") or "변화"),
            m=_pct_or_na(m.get("operating_margin")),
            dcf=("N/A" if m.get("diluted_fcf_per_share") is None else f"${m['diluted_fcf_per_share']:,.2f}"),
            conv=_pct_or_na(m.get("cash_conversion_3y"), 1),
            hyp={"supported": "반론 지지", "rejected": "반론 기각",
                 "not_applicable": "해당 없음"}.get(hyp.get("result_code"), hyp.get("result_code")),
            url=((record.get("follow_up") or {}).get("filing_url") or "N/A"),
        ))
    L.append("")
    for symbol, record in (follow.get("records") or {}).items():
        hyp = record.get("hypothesis") or {}
        obs = (record.get("observations") or [{}])[0]
        meta = record.get("follow_up") or {}
        L.append(f"### {symbol} — {meta.get('fiscal_period')} 결과")
        L.append("")
        L.append(f"- 사용 공시: {meta.get('accession')} (accepted {meta.get('accepted_at')}) — {meta.get('filing_url')}")
        L.append(f"- B 카드의 반론 시나리오: {hyp.get('statement')}")
        L.append(f"- 뒤집히는 조건: {hyp.get('falsifier')}")
        L.append(f"- 결과: {hyp.get('result')}")
        for note in obs.get("notes") or []:
            L.append(f"- {note}")
        for lim in record.get("limitations") or []:
            L.append(f"- (한계) {lim}")
        L.append("")
    return "\n".join(L)


# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------
_CSS = """
:root { color-scheme: light dark; }
body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Apple SD Gothic Neo", "Malgun Gothic", sans-serif;
       max-width: 1080px; margin: 32px auto; padding: 0 20px; line-height: 1.55; }
h1 { font-size: 1.55rem; margin-bottom: .3rem; }
h2 { margin-top: 2.2rem; border-bottom: 1px solid #8884; padding-bottom: .25rem; font-size: 1.2rem; }
table { border-collapse: collapse; width: 100%; margin: .8rem 0 1.4rem; font-size: .9rem; }
th, td { border: 1px solid #8883; padding: 6px 8px; text-align: right; vertical-align: top; }
th:first-child, td:first-child, th:nth-child(2), td:nth-child(2) { text-align: left; }
th { background: #8881; font-weight: 600; }
.badge { display: inline-block; padding: 1px 8px; border-radius: 10px; font-weight: 700; font-size: .8rem; }
.b-mixed { background: #f0ad4e33; color: #a06a00; }
.b-watch { background: #6c757d33; color: #444; }
.b-hold { background: #d9534f33; color: #a33; }
.b-cand { background: #28a74533; color: #1b6b2c; }
.headline { font-size: 1.05rem; font-weight: 600; background: #8881; padding: 12px 14px; border-radius: 8px; }
.card { border: 1px solid #8883; border-radius: 10px; padding: 16px 18px; margin: 18px 0; }
.muted { color: #888; font-size: .85rem; }
ul { padding-left: 1.2rem; }
code { background: #8881; padding: 1px 4px; border-radius: 4px; }
"""


def _status_badge(status: str | None) -> str:
    cls = "b-watch"
    if status == config.STATUS_CANDIDATE:
        cls = "b-cand"
    elif status == config.STATUS_MIXED:
        cls = "b-mixed"
    elif status == config.STATUS_HOLD:
        cls = "b-hold"
    return f'<span class="badge {cls}">{html.escape(status or "N/A")}</span>'


def render_html(result: dict[str, Any]) -> str:
    e = html.escape
    scope = result["scope"]
    L: list[str] = []
    L.append("<!doctype html><html lang='ko'><head><meta charset='utf-8'>")
    L.append("<meta name='viewport' content='width=device-width, initial-scale=1'>")
    L.append("<title>HD·LOW 공시·가격 기반 기업 발굴 — 2단계</title>")
    L.append(f"<style>{_CSS}</style></head><body>")
    L.append("<h1>HD·LOW 공시·가격 기반 기업 발굴 — 2단계 재생 결과</h1>")
    L.append(f"<p class='headline'>{e(_headline(result))}</p>")
    L.append("<p class='muted'>" + e(" · ".join(
        f"{o['label']}={o['as_of']}" for o in scope["observation_dates"]))
        + f" · {e(scope['rule_version'])} · {e(scope['formula_version'])}</p>")

    L.append("<h2>비교표</h2><table><tr>"
             "<th>회사</th><th>시점</th><th>최신 회계연도</th><th>영업이익률</th><th>Δ</th>"
             "<th>FCF</th><th>희석주당 FCF</th><th>Δ</th><th>3년 FCF 누적</th>"
             "<th>현금전환</th><th>ROIC</th><th>정량 판정</th><th>정성(뮤즈)</th>"
             "<th>종가</th><th>FCF 수익률</th></tr>")
    for doc in result["documents"]:
        card = _case_card(doc)
        roic = [r for r in doc["metrics"] if r["metric_id"] == "roic"][-1]
        L.append(
            "<tr>"
            f"<td>{e(doc['symbol'])}</td><td>{doc['as_of_label']} {doc['trading_date']}</td>"
            f"<td>{e(doc['fiscal_period']['latest_label'])}</td>"
            f"<td>{_show_value(card['margin'])}</td>"
            f"<td>{_pp(card['margin'].get('change_detail', {}).get('delta_pp') if card['margin'].get('change_detail') else None)}</td>"
            f"<td>{_show_value(card['fcf_rows'][-1])}</td>"
            f"<td>{_show_value(card['dcf'])}</td>"
            f"<td>{_usd_share_delta(card['dcf'].get('change_detail', {}).get('delta_usd') if card['dcf'].get('change_detail') else None)}</td>"
            f"<td>{_usd(card['c3'].get('value'))}</td>"
            f"<td>{_show_value(card['conv'])}</td>"
            f"<td>{_show_value(roic)}</td>"
            f"<td>{_status_badge(doc['screen_status'])}</td>"
            f"<td>{e(((doc.get('qualitative_review') or {}).get('status')) or '—')}</td>"
            f"<td>{(lambda p: 'N/A' if p is None else f'${p:,.2f}')(((doc.get('price_context') or {}).get('price') or {}).get('value'))}</td>"
            f"<td>{(lambda y: 'N/A' if y is None else f'{y * 100:,.2f}%')((doc.get('price_context') or {}).get('fcf_yield_latest'))}</td></tr>"
        )
    L.append("</table>")

    L.append("<table><tr><th>회사</th><th>A</th><th>B</th><th>A→B</th></tr>")
    for c in result["comparison"]:
        L.append(f"<tr><td>{e(c['symbol'])}</td><td>{_status_badge(c['status_a'])}</td>"
                 f"<td>{_status_badge(c['status_b'])}</td>"
                 f"<td style='text-align:left'>{e(c['transition'])} ({e(c['transition_detail'])})<br>"
                 f"<span class='muted'>{e(c['caveat'])}</span></td></tr>")
    L.append("</table>")

    L.append("<h2>사례 카드</h2>")
    for doc in result["documents"]:
        card = _case_card(doc)
        L.append("<div class='card'>")
        L.append(f"<h3>{e(doc['symbol'])} — {e(doc['company_name'] or '')} · {doc['as_of_label']} ({doc['trading_date']})</h3>")
        L.append(f"<p><b>한 줄 결론:</b> {_status_badge(doc['screen_status'])} "
                 + e("; ".join(doc["screen"]["reasons"])) + "</p>")
        L.append(f"<p class='muted'>사용 공시: {e(doc['form'] or '')} <code>{e(doc['accession'] or '')}</code> "
                 f"accepted {e(str(doc['accepted_at']))} · 원문 <a href='{e(doc['filing_url'] or '')}'>SEC EDGAR</a></p>")
        L.append("<table><tr><th>지표</th><th>기간</th><th>값</th><th>변화</th><th>상태</th></tr>")
        for rec in _metric_rows(doc):
            chg = ""
            if rec.get("change_detail"):
                if rec["metric_id"] == "operating_margin":
                    chg = _pp(rec["change_detail"].get("delta_pp"))
                elif rec["metric_id"] == "diluted_fcf_per_share":
                    chg = _usd_share_delta(rec["change_detail"].get("delta_usd"))
                elif rec["metric_id"] == "free_cash_flow":
                    chg = _usd(rec["change_detail"].get("delta_usd"))
            L.append(f"<tr><td>{e(rec['metric_label'])}</td><td>{e(rec['fiscal_period']['label'])}</td>"
                     f"<td>{_show_value(rec)}</td><td>{chg or '—'}</td><td>{e(rec['metric_status'])}</td></tr>")
        L.append("</table>")
        L.append(f"<p><b>체크:</b> C1 마진 개선 {card['c1']['passed']} ({e(str(card['c1']['change']))}) · "
                 f"C2 희석주당 FCF 개선 {card['c2']['passed']} ({e(str(card['c2']['change']))}) · "
                 f"C3 3년 누적 FCF&gt;0 {card['c3']['passed']}</p>")
        L.append(f"<p><b>가장 강한 반론:</b> {e(_counterargument(doc))}</p>")
        L.append(f"<p><b>다음 공시에서 볼 조건:</b> {e(_next_check(doc))}</p>")
        review = doc.get("qualitative_review") or {}
        if review.get("applicable", True) and review.get("status"):
            L.append(f"<p><b>뮤즈 정성 검토(별도 필드):</b> {e(_qualitative_line(review))}</p>")
        L.append("</div>")

    L.append(_html_prices(result))
    L.append(_html_qualitative(result))
    L.append(_html_outcome(result))

    L.append("<h2>한계와 미검증</h2><ul>")
    for lim in result["limitations"]:
        L.append(f"<li>{e(lim)}</li>")
    L.append("</ul>")
    L.append("<p class='muted'>이 보고서는 팀 1차 연구 규칙의 재생 결과이며 투자 권유가 아니다. "
             "가격은 관측일 종가와 단순 FCF 수익률만 쓰고, 할인·역산(DCF)과 시장 컨센서스 비교는 "
             "범위 밖으로 보류다.</p>")
    L.append("</body></html>")
    return "\n".join(L)


def _html_prices(result: dict[str, Any]) -> str:
    e = html.escape
    L: list[str] = ["<h2>가격 지표 — 하워드 막스 관점</h2>"]
    if not any(d.get("price_context") for d in result["documents"]):
        L.append("<p>가격 데이터가 이 실행에 포함되지 않아 가격 열은 보류다.</p>")
        return "\n".join(L)
    L.append("<table><tr><th>회사</th><th>시점</th><th>종가</th><th>거래일</th>"
             "<th>기준 희석주당 FCF</th><th>FCF 수익률</th><th>평균 수익률</th>"
             "<th>평균 대비</th><th>동종 대비</th></tr>")
    for doc in result["documents"]:
        ctx = doc.get("price_context") or {}
        price = ctx.get("price") or {}
        basis = ctx.get("valuation_basis") or {}
        peer = ctx.get("peer") or {}
        pv = price.get("value")
        L.append(
            f"<tr><td>{e(doc['symbol'])}</td><td>{doc['as_of_label']} {doc['trading_date']}</td>"
            f"<td>{'N/A' if pv is None else f'${pv:,.2f}'}</td><td>{e(str(price.get('price_date') or 'N/A'))}</td>"
            f"<td>{'N/A' if basis.get('value') is None else f'${basis['value']:,.2f}'} ({e(str(basis.get('fiscal_period')))})</td>"
            f"<td>{_pct_or_na(ctx.get('fcf_yield_latest'))}</td>"
            f"<td>{_pct_or_na(ctx.get('fcf_yield_3y_avg'))}"
            + (f" ({ctx.get('fcf_yield_avg_years')}년)" if ctx.get("fcf_yield_avg_years") else "")
            + f"</td><td>{_pp_or_na(ctx.get('fcf_yield_vs_3y_avg_pp'))}</td>"
            f"<td>{e(peer.get('symbol') or 'N/A')} {_pp_or_na(peer.get('diff_pp'))}</td></tr>"
        )
    L.append("</table>")
    for doc in result["documents"]:
        ctx = doc.get("price_context") or {}
        if not ctx:
            continue
        price = ctx.get("price") or {}
        L.append(f"<div class='card'><b>{e(doc['symbol'])} {doc['as_of_label']}</b>")
        if price.get("value") is None:
            L.append(f"<p>종가 보류: {e(str(price.get('reason')))}</p></div>")
            continue
        sources = ", ".join(f"{s['name']} ${s['value']:,.2f}" for s in price.get("sources") or [])
        L.append(f"<p>종가 ${price['value']:,.2f} ({e(str(price.get('price_date')))}, {e(str(price.get('kind')))}) "
                 f"— 교차 검증: {e(sources)}</p>")
        if ctx.get("alternative_explanation"):
            L.append(f"<p><b>기대 차이와 대안 해석:</b> {e(ctx['alternative_explanation'])}</p>")
        ret = ctx.get("price_return") or {}
        if ret:
            L.append(f"<p class='muted'>A→B 가격 변화(배당 조정): {ret['change_pct'] * 100:+,.2f}% "
                     f"({e(ret['from']['date'])} → {e(ret['to']['date'])}) — 서술용 사실</p>")
        L.append("</div>")
    return "\n".join(L)


def _html_qualitative(result: dict[str, Any]) -> str:
    e = html.escape
    L: list[str] = ["<h2>뮤즈 정성 검토 (정량 판정과 별도 필드)</h2>"]
    rows = [(d["symbol"], d.get("qualitative_review")) for d in result["documents"]]
    rows = [(s, r) for s, r in rows if r and r.get("applicable", True) and r.get("status")]
    if not rows:
        L.append("<p>이 실행에는 정성 검토가 포함되지 않았다.</p>")
        return "\n".join(L)
    L.append("<table><tr><th>회사</th><th>정량</th><th>정성</th><th>하나로 읽기</th><th>근거</th></tr>")
    for symbol, review in rows:
        L.append(f"<tr><td>{e(symbol)}</td><td>{e(str(review.get('quant_status')))}</td>"
                 f"<td>{e(str(review.get('status')))}</td><td>{e(str(review.get('combined_label')))}</td>"
                 f"<td style='text-align:left'>{e('; '.join(review.get('basis') or []))}</td></tr>")
    L.append("</table>")
    for symbol, review in rows:
        L.append(f"<p><b>{e(symbol)}</b> {e(str(review.get('headline')))}<br>"
                 f"<span class='muted'>출처: {e(str(review.get('source')))} · 정량 영향: {e(str(review.get('effect_on_quant')))}</span></p>")
    return "\n".join(L)


def _html_outcome(result: dict[str, Any]) -> str:
    e = html.escape
    L: list[str] = ["<h2>사후 평가 — B 판정 고정 이후 (분리 레코드)</h2>"]
    follow = result.get("follow_up")
    if not follow:
        L.append("<p>사후 평가가 이 실행에 포함되지 않았다. B 판정은 그대로다.</p>")
        return "\n".join(L)
    L.append(f"<p class='muted'>고정 커밋 {e(str(follow.get('frozen_commit'))[:7])} · 규칙 "
             f"{e(str(follow.get('frozen_rule_version')))} · 후속 관측 "
             f"{e(str(follow['follow_up_observation']['as_of']))}</p>")
    L.append("<table><tr><th>회사</th><th>B 정량</th><th>후속 정량</th><th>영업이익률</th>"
             "<th>희석주당 FCF</th><th>3년 현금전환</th><th>가설 판정</th><th>원공시</th></tr>")
    label = {"supported": "반론 지지", "rejected": "반론 기각", "not_applicable": "해당 없음"}
    for symbol, record in (follow.get("records") or {}).items():
        obs = (record.get("observations") or [{}])[0]
        m = obs.get("metrics") or {}
        verdict = record.get("verdict") or {}
        hyp = record.get("hypothesis") or {}
        dcf = m.get("diluted_fcf_per_share")
        L.append(
            f"<tr><td>{e(symbol)}</td><td>{_status_badge(verdict.get('quant_status_b'))}</td>"
            f"<td>{_status_badge(verdict.get('quant_status_follow_up'))}</td>"
            f"<td>{_pct_or_na(m.get('operating_margin'))}</td>"
            f"<td>{'N/A' if dcf is None else f'${dcf:,.2f}'}</td>"
            f"<td>{_pct_or_na(m.get('cash_conversion_3y'), 1)}</td>"
            f"<td>{e(label.get(hyp.get('result_code'), str(hyp.get('result_code'))))}</td>"
            f"<td><a href='{e(str((record.get('follow_up') or {}).get('filing_url') or ''))}'>10-K</a></td></tr>"
        )
    L.append("</table>")
    for symbol, record in (follow.get("records") or {}).items():
        hyp = record.get("hypothesis") or {}
        obs = (record.get("observations") or [{}])[0]
        L.append(f"<p><b>{e(symbol)}</b> 반론 시나리오: {e(str(hyp.get('statement')))}<br>"
                 f"결과: {e(str(hyp.get('result')))}</p>")
    return "\n".join(L)
