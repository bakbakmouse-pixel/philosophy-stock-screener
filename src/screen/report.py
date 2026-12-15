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
    if rec["metric_id"] in ("free_cash_flow", "owner_earnings_range"):
        return _usd(v)
    if rec["metric_id"] == "diluted_fcf_per_share":
        return _usd_share(v)
    if rec["metric_id"] == "gp_to_assets":
        return "N/A" if v is None else f"{v * 100:,.2f}%"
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

    L.append("## 2분 리뷰 — 두 질문 (자비스 '기업 발굴 노트')")
    L.append("")
    L.append(_markdown_two_questions(result))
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
    L.append(_markdown_v2(result))
    L.append(_markdown_book(result))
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
.qgrid { display: flex; gap: 12px; flex-wrap: wrap; margin: 10px 0 14px; }
.qbox { flex: 1 1 320px; border-radius: 10px; padding: 12px 14px; }
.q1 { background: #28a7451a; border: 1px solid #28a74544; }
.q2 { background: #f0ad4e1a; border: 1px solid #f0ad4e44; }
.qtag { font-weight: 700; font-size: .85rem; opacity: .85; }
.qans { font-size: 1.02rem; font-weight: 600; margin: 4px 0 6px; }
details { margin: 8px 0; } summary { cursor: pointer; padding: 4px 0; }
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

    L.append("<h2>2분 리뷰 — 두 질문 (자비스 '기업 발굴 노트')</h2>")
    L.append(_html_two_questions(result))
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
    L.append(_html_v2(result))
    L.append(_html_book(result))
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


# ---------------------------------------------------------------------------
# 2분 리뷰 — 두 질문 · 근거 세 영역 · v2 보조 지표 · 버핏 책 상태
# ---------------------------------------------------------------------------
def _cards_for(result: dict[str, Any]) -> dict[str, Any]:
    """사례 카드(JSON과 같은 구조)를 화면용으로 재사용한다."""
    try:
        from .case_cards import build_case_cards
        return {c["symbol"]: c for c in build_case_cards(result)["cards"]}
    except Exception:
        return {}


def _usd_b(v: float | None) -> str:
    return "N/A" if v is None else f"${v / 1e9:,.3f}B"


def _markdown_two_questions(result: dict[str, Any]) -> str:
    L: list[str] = []
    cards = _cards_for(result)
    if not cards:
        L.append("- 사례 카드 데이터가 없어 이 섹션을 만들지 못했다.")
        L.append("")
        return "\n".join(L)

    L.append("> 읽는 순서: **① 사업이 좋아졌나?** (왜 이 판정인가 / 다르게 볼 근거) → "
             "**② 주가에 이미 반영됐나?** (실적 대비 가격 / 장기 보유 관점 FCF·Owner Earnings 수익률) "
             "→ **[공시 근거] [반대 근거] [다음 분기 확인]**")
    L.append("")
    L.append("| 회사 | ① 사업이 좋아졌나? | ② 주가에 이미 반영됐나? | 정량 판정 | 해자 방향 | v2 리뷰 |")
    L.append("|---|---|---|---|---|---|")
    for symbol, card in cards.items():
        q1 = card["two_questions"]["q1_business"]
        q2 = card["two_questions"]["q2_price"]
        moat = (card.get("v2_supplementary", {}).get("moat_direction") or {}).get("direction") or "N/A"
        review = (card.get("v2_review") or {}).get("status") or "N/A"
        L.append(f"| **{symbol}** | {q1['answer']} | {q2['answer']} | {q1['quant_label']} | {moat} | {review} |")
    L.append("")

    for symbol, card in cards.items():
        q1 = card["two_questions"]["q1_business"]
        q2 = card["two_questions"]["q2_price"]
        ev = card["evidence_sections"]
        L.append(f"### {symbol} — ① 사업이 좋아졌나?")
        L.append("")
        L.append(f"- **답:** {q1['answer']} (동결 규칙 `{card['verdict']['rule_version']}` 정량 판정 **{q1['quant_label']}**)")
        for item in q1["why_this_verdict"]:
            mark = "통과" if item["passed"] else "미통과"
            L.append(f"  - {item['check']}: {mark} — {item['text']}")
        if q1.get("qualitative_status"):
            L.append(f"  - 뮤즈 정성 검토(별도 필드): {q1['qualitative_status']}")
        L.append(f"- **다르게 볼 근거:** {q1['counter_view']}")
        L.append("")

        L.append(f"### {symbol} — ② 주가에 이미 반영됐나?")
        L.append("")
        L.append(f"- **답:** {q2['answer']}")
        price = q2.get("close")
        L.append(f"- 종가: {'N/A' if price is None else f'${price:,.2f}'} "
                 f"({q2.get('price_date') or 'N/A'}, 교차 검증 {'통과' if q2.get('price_verified') else 'N/A'})")
        if q2.get("fcf_yield") is not None:
            avg = q2.get("fcf_yield_3y_avg")
            vs = q2.get("fcf_yield_vs_3y_avg_pp")
            L.append(f"- FCF 수익률: {q2['fcf_yield'] * 100:,.2f}%"
                     + (f" (3년 평균 {avg * 100:,.2f}% 대비 {vs:+.2f}pp)" if avg is not None and vs is not None else ""))
        oe = q2.get("owner_earnings") or {}
        if oe.get("owner_earnings_yield_low") is not None:
            L.append(f"- Owner Earnings 수익률(구간): {oe['owner_earnings_yield_low'] * 100:,.2f}% ~ "
                     f"{oe['owner_earnings_yield_high'] * 100:,.2f}% "
                     f"(주가/OE {oe['price_to_owner_earnings_low']:,.2f}~{oe['price_to_owner_earnings_high']:,.2f}배)")
        mult = []
        if q2.get("eps_multiple") is not None:
            mult.append(f"파생 EPS {q2['eps_multiple']:,.2f}배")
        if q2.get("fcf_multiple") is not None:
            mult.append(f"주당 FCF {q2['fcf_multiple']:,.2f}배")
        if mult:
            L.append(f"- 배수: {' · '.join(mult)} — 분모(EPS vs 주당 FCF)에 따라 순서가 바뀔 수 있다")
        if q2.get("price_vs_fundamentals"):
            L.append(f"- 실적 대비 가격: {q2['price_vs_fundamentals']}")
        if q2.get("margin_comparison_note"):
            L.append(f"- (비교 제외) {q2['margin_comparison_note']}")
        L.append(f"- 안전마진: 수치 없음 — {q2['margin_of_safety']['reason']}")
        L.append("")

        L.append(f"### {symbol} — 근거 세 영역")
        L.append("")
        L.append("**[공시 근거]**")
        L.append("")
        L.append("| 항목 | 값 | 변화 | 통과 | 근거 성격 |")
        L.append("|---|---|---|---|---|")
        caveat_rows = [i for i in ev["filing_basis"] if str(i.get("area") or "").endswith("추적 주의")]
        for item in ev["filing_basis"]:
            if item in caveat_rows:
                continue
            L.append(f"| {item['item']} | {item.get('value') or '—'} | {item.get('change') or '—'} | "
                     f"{'통과' if item.get('passed') else ('미통과' if item.get('passed') is False else '—')} | "
                     f"{item.get('evidence_kind') or '—'} |")
        L.append("")
        L.append("> 각 항목의 공시 종류·회계기간·접수번호는 `out/case_cards.json`의 "
                 "`filing_basis[].source`와 `filing_basis[].filing`에 있다.")
        L.append("")
        for caveat in caveat_rows:
            L.append(f"> (추적 주의) {caveat['text']}")
        if caveat_rows:
            L.append("")
        L.append("**[반대 근거]**")
        L.append("")
        for item in ev["counter_evidence"]:
            L.append(f"- ({item.get('evidence_kind') or '성격 미표기'}) {item['text']}")
        L.append("")
        L.append("**[다음 분기 확인]**")
        L.append("")
        L.append("| 확인 항목 | 기준/현재 상태 | 종류 | 출처 |")
        L.append("|---|---|---|---|")
        for item in ev["next_quarter_checks"]:
            L.append(f"| {item['check']} | {item['threshold']} | {item['kind']} | {item['source']} |")
        L.append("")
    return "\n".join(L)


def _markdown_v2(result: dict[str, Any]) -> str:
    L: list[str] = ["## v2 철학 가설 보조 지표 (GP/A · Owner Earnings 구간 · 해자 방향 · 반증)", ""]
    cards = _cards_for(result)
    if not cards:
        L.append("- v2 필드가 이 실행에 포함되지 않았다(`with_v2=False`).")
        L.append("")
        return "\n".join(L)
    L.append(f"- 보조 지표 버전: `{config.V2_SUPPLEMENT_VERSION}` · 수식 버전: `{config.FORMULA_VERSION_V2}`")
    L.append("- **GP/A와 Owner Earnings는 보조다.** 1차 게이트(C1·C2·C3)와 `out/decisions.json` 지문은 "
             "v2 도입 전후로 동일하다(테스트로 고정).")
    L.append("")
    L.append("| 회사 | GP/A(최신) | GP/A 변화 | 같은 날 동종 대비 | Owner Earnings 하한 | 상한 | 구간 폭 | 가정 민감 |")
    L.append("|---|---|---|---|---|---|---|---|")
    for symbol, card in cards.items():
        v2 = card.get("v2_supplementary") or {}
        gp = v2.get("gp_to_assets") or {}
        oe = v2.get("owner_earnings_range") or {}
        peer = gp.get("peer") or {}
        L.append("| {sym} | {gp} | {chg} | {peer} | {lo} | {hi} | {w} | {sens} |".format(
            sym=symbol,
            gp=("N/A" if gp.get("value") is None else f"{gp['value'] * 100:,.2f}%"),
            chg=("N/A" if gp.get("change_pp") is None else f"{gp['change_pp']:+.2f}pp"),
            peer=(f"{peer.get('symbol')} 대비 {peer['gap_pp']:+.2f}pp" if peer.get("gap_pp") is not None else "N/A"),
            lo=_usd_b(oe.get("range_low")),
            hi=_usd_b(oe.get("range_high")),
            w=("N/A" if oe.get("width") is None else f"${oe['width'] / 1e6:,.0f}M"),
            sens="민감" if oe.get("assumption_sensitive") else "아니오",
        ))
    L.append("")
    L.append("> Owner Earnings 구간은 **하한 = 영업현금 − 총 CapEx(현행 FCF)**, "
             "**상한 = 영업현금 − 감가상각비(D&A)** 로 계산한다. 단일 점추정으로 쓰지 않고, "
             "할인율을 추정하지 않았으므로 내재가치·안전마진 수치도 만들지 않는다(methodology §6.6·§6.10).")
    L.append("")
    L.append(_markdown_shareholder_return(cards))
    L.append(_markdown_comparable_sales(result))
    for symbol, card in cards.items():
        v2 = card.get("v2_supplementary") or {}
        gp = v2.get("gp_to_assets") or {}
        moat = v2.get("moat_direction") or {}
        triggers = v2.get("falsification_triggers") or []
        review = card.get("v2_review") or {}
        L.append(f"### {symbol} — 해자 방향과 반증")
        L.append("")
        if gp.get("series"):
            series = " · ".join(
                f"{s['fiscal_period']} " + ("N/A" if s["value"] is None else f"{s['value'] * 100:,.2f}%")
                for s in gp["series"])
            L.append(f"- GP/A 연도별: {series}")
        if gp.get("note"):
            L.append(f"- {gp['note']}")
        L.append(f"- **해자 방향(`moat_direction`)**: **{moat.get('direction') or 'N/A'}** — {moat.get('rule_trace') or '—'}")
        for signal in moat.get("signals") or []:
            direction = {"+": "확대 쪽", "-": "축소 쪽", "0": "동률"}.get(signal.get("direction"), "확인 불가")
            L.append(f"  - {signal['input']} ({signal['evidence_kind']}): {direction} — {signal['detail']}")
        if moat.get("unresolved"):
            L.append(f"  - 확인 불가로 남긴 입력: {', '.join(moat['unresolved'])}")
        roic = moat.get("roic") or {}
        if roic.get("note"):
            roic_txt = "N/A" if roic.get("value") is None else f"{roic['value'] * 100:.2f}%"
            L.append(f"  - ROIC: {roic_txt} — {roic['note']}")
        L.append("")
        L.append("| 반증 기준(§6.7) | 근거 성격 | 상태 | 관측 내용 |")
        L.append("|---|---|---|---|")
        for t in triggers:
            L.append(f"| {t['statement']} | {t['evidence_kind']} | **{t['status']}** | {t['detail']} |")
        L.append("")
        L.append(f"- **v2 리뷰 판정: {review.get('status') or 'N/A'}**"
                 + (f" — 미확정 사유: {', '.join(review.get('missing_fields') or [])}" if review.get("missing_fields") else ""))
        for warning in review.get("warnings") or []:
            L.append(f"  - (주의) {warning}")
        L.append("")
    return "\n".join(L)


def _markdown_shareholder_return(cards: dict[str, Any]) -> str:
    L: list[str] = ["### 주주환원율(현금 기준) — 보조 (v2.0.1)", ""]
    L.append("| 회사 | 배당(현금) | 자사주(현금) | 총환원 | FCF(같은 회계연도) | 총환원/FCF | 시총 기준 수익률 |")
    L.append("|---|---|---|---|---|---|---|")
    any_ratio = False
    for symbol, card in cards.items():
        sr = (card.get("v2_supplementary") or {}).get("shareholder_return") or {}
        total = (sr.get("total_return") or {}).get("value")
        fcf = (sr.get("fcf") or {}).get("value")
        dividends = (sr.get("dividends_paid") or {}).get("value")
        buyback = (sr.get("share_repurchase") or {}).get("value")
        ratio = sr.get("ratio_pct")
        yield_block = (sr.get("shareholder_yield_on_market_cap") or {})
        yield_txt = ("N/A — " + (yield_block.get("status") or "보류") if yield_block.get("value") is None
                     else f"{yield_block['value'] * 100:,.2f}%")
        if ratio is not None:
            any_ratio = True
        L.append(
            f"| {symbol} | {_usd_b(dividends)} | {_usd_b(buyback)} | {_usd_b(total)} | {_usd_b(fcf)} | "
            f"{('N/A' if ratio is None else f'{ratio:,.1f}%')} | {yield_txt} |"
        )
    L.append("")
    if any_ratio:
        L.append(f"- **기준:** {config.SHAREHOLDER_RETURN_BASIS}")
        L.append(f"- **FCF 정의:** {config.SHAREHOLDER_RETURN_FCF_DEFINITION}")
        L.append(f"- **원천 태그:** 배당 `{'`, `'.join(config.CONCEPTS['dividends_paid'])}` · "
                 f"자사주 `{'`, `'.join(config.CONCEPTS['share_repurchase'])}` "
                 "(10-K 현금흐름표, undimensioned)")
    for symbol, card in cards.items():
        sr = (card.get("v2_supplementary") or {}).get("shareholder_return") or {}
        alignment = sr.get("period_alignment") or {}
        if alignment.get("note"):
            L.append(f"- **{symbol} 기간 구분:** {alignment['note']}")
        series = sr.get("series") or []
        if series:
            L.append(f"- {symbol} 3개년 추이: " + " · ".join(
                f"{row['fiscal_period']} " + ("N/A" if row.get("ratio_pct") is None
                                              else f"{row['ratio_pct']:,.1f}%")
                for row in series))
        if sr.get("single_year_caution"):
            L.append(f"- **단일 연도 주의:** {sr['single_year_caution']}")
        break
    yield_note = next((((c.get("v2_supplementary") or {}).get("shareholder_return") or {})
                       .get("shareholder_yield_on_market_cap") or {}).get("reason")
                      for c in cards.values()
                      if (((c.get("v2_supplementary") or {}).get("shareholder_return") or {})
                          .get("shareholder_yield_on_market_cap")))
    if yield_note:
        L.append(f"- **시총 기준 수익률 보류 사유:** {yield_note}")
    L.append("")
    return "\n".join(L)


def _markdown_comparable_sales(result: dict[str, Any]) -> str:
    block = (result.get("v2") or {}).get("comparable_sales_definition") or {}
    L: list[str] = ["### comparable sales 정의 차이 — 방향 비교만 허용", ""]
    if not block:
        L.append("- comparable sales 정의 기록이 없다(`data/v2/mda_observations.json`).")
        L.append("")
        return "\n".join(L)
    L.append(f"- 상태: **{block.get('status')}** (`identical={block.get('identical')}`) — "
             f"{block.get('allowed_use')}")
    L.append(f"- HD: {block.get('hd', {}).get('definition')}")
    L.append(f"- LOW: {block.get('low', {}).get('definition')}")
    for diff in block.get("differences") or []:
        L.append(f"  - 차이: {diff}")
    L.append(f"- **F1:** {block.get('f1_status')} — {block.get('f1_note')}")
    L.append("")
    return "\n".join(L)


def _markdown_book(result: dict[str, Any]) -> str:
    v2 = result.get("v2") or {}
    book = v2.get("buffett_book_checklist") or {}
    L: list[str] = ["## 버핏 책 검증 상태 — 직접 확인 예정 (pending_user_verification)", ""]
    if not book or not book.get("available"):
        L.append("- 체크리스트 파일이 없다(`data/v2/buffett_book_checklist.json`).")
        L.append("")
        return "\n".join(L)
    decision = book.get("decision") or {}
    L.append(f"- 상태: **{decision.get('status_label', '직접 확인 예정')}** (`{decision.get('status')}`)")
    L.append(f"- 근거: {decision.get('basis')}")
    L.append(f"- 방법론 표기: {book.get('methodology_note')}")
    L.append("")
    L.append("| # | 확인할 주장 | 인터넷 원문 근거 | 책에서 확인할 것 | 상태 |")
    L.append("|---|---|---|---|---|")
    for item in book.get("items") or []:
        L.append(f"| {item['id']} | {item['claim']} | {item['web_source']} | {item['book_check']} | "
                 f"{item.get('status_label', '직접 확인 예정')} |")
    L.append("")
    return "\n".join(L)


def _html_two_questions(result: dict[str, Any]) -> str:
    e = html.escape
    cards = _cards_for(result)
    if not cards:
        return "<p>사례 카드 데이터가 없어 이 섹션을 만들지 못했다.</p>"
    L: list[str] = ["<p class='muted'>① 사업이 좋아졌나? → ② 주가에 이미 반영됐나? → [공시 근거] [반대 근거] [다음 분기 확인]</p>"]
    for symbol, card in cards.items():
        q1 = card["two_questions"]["q1_business"]
        q2 = card["two_questions"]["q2_price"]
        ev = card["evidence_sections"]
        moat = (card.get("v2_supplementary", {}).get("moat_direction") or {})
        review = card.get("v2_review") or {}
        L.append("<div class='card'>")
        L.append(f"<h3>{e(symbol)} — {e(card.get('company_name') or '')} · B</h3>")
        L.append("<div class='qgrid'>")
        L.append(f"<div class='qbox q1'><div class='qtag'>① 사업이 좋아졌나?</div>"
                 f"<div class='qans'>{e(q1['answer'])}</div>"
                 f"<div class='muted'>정량 판정 {e(q1['quant_label'])} · 해자 방향 {e(moat.get('direction') or 'N/A')}"
                 f" · v2 리뷰 {e(review.get('status') or 'N/A')}</div></div>")
        close_txt = "N/A" if q2.get("close") is None else f"${q2['close']:,.2f}"
        yield_txt = "N/A" if q2.get("fcf_yield") is None else f"{q2['fcf_yield'] * 100:,.2f}%"
        L.append(f"<div class='qbox q2'><div class='qtag'>② 주가에 이미 반영됐나?</div>"
                 f"<div class='qans'>{e(q2['answer'])}</div>"
                 f"<div class='muted'>종가 {close_txt} · FCF 수익률 {yield_txt}</div></div>")
        L.append("</div>")

        L.append("<details open><summary><b>공시 근거</b></summary>")
        L.append("<table><tr><th>항목</th><th>값</th><th>변화</th><th>통과</th><th>근거 성격</th></tr>")
        caveat_rows = [i for i in ev["filing_basis"] if str(i.get("area") or "").endswith("추적 주의")]
        for item in ev["filing_basis"]:
            if item in caveat_rows:
                continue
            L.append(f"<tr><td>{e(str(item['item']))}</td><td>{e(str(item.get('value') or '—'))}</td>"
                     f"<td>{e(str(item.get('change') or '—'))}</td>"
                     f"<td>{'통과' if item.get('passed') else ('미통과' if item.get('passed') is False else '—')}</td>"
                     f"<td>{e(str(item.get('evidence_kind') or '—'))}</td></tr>")
        L.append("</table>")
        for caveat in caveat_rows:
            L.append(f"<p class='muted'>(추적 주의) {e(str(caveat['text']))}</p>")
        L.append("</details>")

        L.append("<details open><summary><b>반대 근거</b></summary><ul>")
        for item in ev["counter_evidence"]:
            L.append(f"<li><span class='muted'>({e(str(item.get('evidence_kind') or '성격 미표기'))})</span> "
                     f"{e(str(item['text']))}</li>")
        L.append("</ul></details>")

        L.append("<details open><summary><b>다음 분기 확인</b></summary>")
        L.append("<table><tr><th>확인 항목</th><th>기준/현재 상태</th><th>종류</th></tr>")
        for item in ev["next_quarter_checks"]:
            L.append(f"<tr><td>{e(str(item['check']))}</td><td>{e(str(item['threshold']))}</td>"
                     f"<td>{e(str(item['kind']))}</td></tr>")
        L.append("</table></details>")
        L.append("</div>")
    return "\n".join(L)


def _html_v2(result: dict[str, Any]) -> str:
    e = html.escape
    cards = _cards_for(result)
    if not cards:
        return "<h2>v2 보조 지표</h2><p>이 실행에 v2 필드가 없다.</p>"
    L: list[str] = ["<h2>v2 철학 가설 보조 지표 (GP/A · Owner Earnings 구간 · 해자 방향 · 반증)</h2>"]
    L.append(f"<p class='muted'>보조 지표 {e(config.V2_SUPPLEMENT_VERSION)} · "
             "GP/A와 Owner Earnings는 보조다. 1차 게이트 판정과 decisions.json 지문은 그대로다.</p>")
    L.append("<table><tr><th>회사</th><th>GP/A</th><th>변화</th><th>동종 대비</th>"
             "<th>Owner Earnings 하한</th><th>상한</th><th>구간 폭</th><th>해자 방향</th><th>v2 리뷰</th></tr>")
    for symbol, card in cards.items():
        v2 = card.get("v2_supplementary") or {}
        gp = v2.get("gp_to_assets") or {}
        oe = v2.get("owner_earnings_range") or {}
        peer = gp.get("peer") or {}
        moat = v2.get("moat_direction") or {}
        review = card.get("v2_review") or {}
        gp_txt = "N/A" if gp.get("value") is None else f"{gp['value'] * 100:,.2f}%"
        gp_chg = "N/A" if gp.get("change_pp") is None else f"{gp['change_pp']:+.2f}pp"
        peer_txt = str(peer.get("symbol") or "N/A")
        if peer.get("gap_pp") is not None:
            peer_txt += f" {peer['gap_pp']:+.2f}pp"
        width_txt = "N/A" if oe.get("width") is None else f"${oe['width'] / 1e6:,.0f}M"
        L.append(
            f"<tr><td>{e(symbol)}</td>"
            f"<td>{gp_txt}</td><td>{gp_chg}</td><td>{peer_txt}</td>"
            f"<td>{e(_usd_b(oe.get('range_low')))}</td><td>{e(_usd_b(oe.get('range_high')))}</td>"
            f"<td>{width_txt}</td>"
            f"<td>{e(str(moat.get('direction') or 'N/A'))}</td>"
            f"<td>{e(str(review.get('status') or 'N/A'))}</td></tr>"
        )
    L.append("</table>")
    L.append("<h3>주주환원율(현금 기준) — 보조 (v2.0.1)</h3>")
    L.append("<table><tr><th>회사</th><th>배당(현금)</th><th>자사주(현금)</th><th>총환원</th>"
             "<th>FCF(같은 회계연도)</th><th>총환원/FCF</th><th>시총 기준 수익률</th></tr>")
    for symbol, card in cards.items():
        sr = (card.get("v2_supplementary") or {}).get("shareholder_return") or {}
        total = (sr.get("total_return") or {}).get("value")
        fcf = (sr.get("fcf") or {}).get("value")
        dividends = (sr.get("dividends_paid") or {}).get("value")
        buyback = (sr.get("share_repurchase") or {}).get("value")
        ratio = sr.get("ratio_pct")
        yield_block = (sr.get("shareholder_yield_on_market_cap") or {})
        yield_txt = ("N/A — " + e(str(yield_block.get("status") or "보류"))
                     if yield_block.get("value") is None else f"{yield_block['value'] * 100:,.2f}%")
        L.append(
            f"<tr><td>{e(symbol)}</td><td>{e(_usd_b(dividends))}</td><td>{e(_usd_b(buyback))}</td>"
            f"<td>{e(_usd_b(total))}</td><td>{e(_usd_b(fcf))}</td>"
            f"<td>{'N/A' if ratio is None else f'{ratio:,.1f}%'}</td><td>{yield_txt}</td></tr>"
        )
    L.append("</table>")
    L.append(f"<p class='muted'>{e(config.SHAREHOLDER_RETURN_BASIS)} — "
             f"{e(config.SHAREHOLDER_RETURN_FCF_DEFINITION)} "
             "단일 회계연도 비율만으로 두 회사의 우열을 단정하지 않는다.</p>")
    for symbol, card in cards.items():
        sr = (card.get("v2_supplementary") or {}).get("shareholder_return") or {}
        if sr.get("single_year_caution"):
            L.append(f"<p class='muted'>{e(str(sr['single_year_caution']))}</p>")
            break
    definition = (result.get("v2") or {}).get("comparable_sales_definition") or {}
    if definition:
        L.append("<h3>comparable sales 정의 차이 — 방향 비교만 허용</h3>")
        L.append(f"<p><b>{e(str(definition.get('status')))}</b> — {e(str(definition.get('allowed_use')))}<br>"
                 f"HD: {e(str((definition.get('hd') or {}).get('definition')))}<br>"
                 f"LOW: {e(str((definition.get('low') or {}).get('definition')))}<br>"
                 f"<b>{e(str(definition.get('f1_status')))}</b> — {e(str(definition.get('f1_note')))}</p>")
    for symbol, card in cards.items():
        v2 = card.get("v2_supplementary") or {}
        moat = v2.get("moat_direction") or {}
        triggers = v2.get("falsification_triggers") or []
        L.append(f"<div class='card'><b>{e(symbol)}</b> — {e(moat.get('rule_trace') or '')}")
        L.append("<ul>")
        for signal in moat.get("signals") or []:
            mark = {"+": "확대 쪽", "-": "축소 쪽", "0": "동률"}.get(signal.get("direction"), "확인 불가")
            L.append(f"<li><b>{e(str(signal['input']))}</b> <span class='muted'>({e(str(signal['evidence_kind']))})</span> "
                     f"{mark} — {e(str(signal['detail']))}</li>")
        L.append("</ul>")
        L.append("<table><tr><th>반증 기준(§6.7)</th><th>근거 성격</th><th>상태</th><th>관측 내용</th></tr>")
        for t in triggers:
            L.append(f"<tr><td>{e(str(t['statement']))}</td><td>{e(str(t['evidence_kind']))}</td>"
                     f"<td><b>{e(str(t['status']))}</b></td><td>{e(str(t['detail']))}</td></tr>")
        L.append("</table></div>")
    return "\n".join(L)


def _html_book(result: dict[str, Any]) -> str:
    e = html.escape
    book = (result.get("v2") or {}).get("buffett_book_checklist") or {}
    L: list[str] = ["<h2>버핏 책 검증 상태 — 직접 확인 예정 (pending_user_verification)</h2>"]
    if not book or not book.get("available"):
        L.append("<p>체크리스트 파일이 없다.</p>")
        return "\n".join(L)
    decision = book.get("decision") or {}
    L.append(f"<p><b>{e(str(decision.get('status_label', '직접 확인 예정')))}</b> "
             f"<span class='muted'>({e(str(decision.get('status')))})</span><br>"
             f"{e(str(decision.get('basis')))}</p>")
    L.append(f"<p class='muted'>{e(str(book.get('methodology_note')))}</p>")
    L.append("<table><tr><th>#</th><th>확인할 주장</th><th>인터넷 원문 근거</th><th>책에서 확인할 것</th><th>상태</th></tr>")
    for item in book.get("items") or []:
        L.append(f"<tr><td>{item['id']}</td><td>{e(str(item['claim']))}</td><td>{e(str(item['web_source']))}</td>"
                 f"<td>{e(str(item['book_check']))}</td><td>{e(str(item.get('status_label')))}</td></tr>")
    L.append("</table>")
    return "\n".join(L)
