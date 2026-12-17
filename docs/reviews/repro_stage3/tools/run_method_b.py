#!/usr/bin/env python3
"""방식 B — 단순 ROIC·FCF 필터 (`00d63b1` §2.2 그대로).

원칙
- 입력은 SEC XBRL companyfacts, `filed <= 2026-12-16` 만 사용(future 공시 차단).
- 최근 3개 **완료** 회계연도. 재무상태표 시점 4개(3년 전 연말 ~ 최근 연말)가 모두 있어야 ROIC 계산.
- 영업이익은 `us-gaap:OperatingIncomeLoss` **만** 쓴다(세전이익 대체 금지). 없으면 ROIC 결측.
- 결측을 0으로 채우지 않는다. 결측 종목은 순위에서 제외하고 사유를 남긴다.

출력: out/method_b.json
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys

REPO = os.environ.get("SCREENER_REPO", "/workspace/work/stage2_pickle_impl/repo")
RUN = os.environ.get("STAGE3_RUN", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, f"{REPO}/src")
os.environ.setdefault("SCREENER_CACHE_DIR", f"{RUN}/cache/screener")
os.environ.setdefault("EDGAR_IDENTITY", "<YOUR_NAME> <YOUR_EMAIL>")

from screener_v3 import data as sdata, edgar  # noqa: E402

AS_OF = "2026-12-16"


def _annual(facts: dict, tag: str, unit: str = "USD") -> dict[str, dict]:
    """연차 흐름(340~380일 구간) — period_end 별로 filed 최신 행을 고른다."""
    node = ((facts.get("facts") or {}).get("us-gaap") or {}).get(tag) or {}
    rows = (node.get("units") or {}).get(unit) or []
    out: dict[str, dict] = {}
    for r in rows:
        if not r.get("start") or not r.get("end") or r.get("val") is None:
            continue
        span = (dt.date.fromisoformat(r["end"]) - dt.date.fromisoformat(r["start"])).days
        if not 340 <= span <= 380:
            continue
        cur = out.get(r["end"])
        if cur is None or (r.get("filed") or "") >= (cur.get("filed") or ""):
            out[r["end"]] = r
    return out


def _tag_present(facts: dict, tag: str) -> bool:
    node = ((facts.get("facts") or {}).get("us-gaap") or {}).get(tag)
    return bool(node and (node.get("units") or {}))


def analyse(ticker: str) -> dict:
    facts, status = edgar.load_company_facts(ticker, as_of=None)
    if facts is None:
        return {"ticker": ticker, "status": "결측", "reason": "companyfacts 없음", "detail": status}
    filtered, fstats = edgar.filter_companyfacts_by_filed(facts.companyfacts, AS_OF)
    fin = sdata.extract_financials(filtered)
    years = fin.get("years") or []
    if len(years) < 3:
        return {"ticker": ticker, "status": "결측", "reason": f"연차 3개 미만({len(years)})",
                "roic_missing": "회계연도 부족", "fcf_missing": "회계연도 부족"}

    op = _annual(filtered, "OperatingIncomeLoss")
    pretax = _annual(filtered, "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest")
    if not pretax:
        pretax = _annual(filtered, "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments")
    tax = _annual(filtered, "IncomeTaxExpenseBenefit")
    ni = _annual(filtered, "NetIncomeLoss")
    if not ni:
        ni = _annual(filtered, "NetIncomeLossAvailableToCommonStockholdersBasic") or _annual(filtered, "ProfitLoss")
    ocf = _annual(filtered, "NetCashProvidedByUsedInOperatingActivities") or _annual(
        filtered, "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations")
    capex = None
    for tag in ("PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets",
                "PaymentsToAcquireOtherPropertyPlantAndEquipment", "PaymentsForCapitalImprovements"):
        got = _annual(filtered, tag)
        if got:
            capex = got
            capex_tag = tag
            break

    # 대상 3개 회계연도: 엔진 연차 레코드의 마지막 3개(기간 연속성 확인)
    last3 = years[-3:]
    gaps = []
    for a, b in zip(last3, last3[1:]):
        gaps.append((dt.date.fromisoformat(b["period_end"]) - dt.date.fromisoformat(a["period_end"])).days)
    consecutive = all(340 <= g <= 400 for g in gaps)
    base = years[-4] if len(years) >= 4 else None
    base_gap = ((dt.date.fromisoformat(last3[0]["period_end"]) -
                 dt.date.fromisoformat(base["period_end"])).days) if base else None

    detail = {"years": [y["period_end"] for y in last3], "gaps": gaps, "consecutive": consecutive,
              "base_year_end": base["period_end"] if base else None, "base_gap_days": base_gap,
              "as_of_filter": fstats}

    # ---- ROIC ----
    roic_missing = []
    if not op:
        roic_missing.append("OperatingIncomeLoss 태그 없음(세전이익 대체 금지)")
    if not pretax:
        roic_missing.append("세전이익 태그 없음")
    if not tax:
        roic_missing.append("법인세비용 태그 없음")
    if not consecutive:
        roic_missing.append(f"최근 3개 회계연도 불연속 gaps={gaps}")
    if base is None or (base_gap is not None and not 340 <= base_gap <= 400):
        roic_missing.append("3년 전 연말 재무상태표 없음(시점 4개 필요)")

    def _instant(tags: tuple[str, ...], date: str) -> dict | None:
        """해당 날짜(±5일)의 잔액 — 태그 우선순위대로 단일 개념을 고른다(개념 혼합·이중계상 방지)."""
        best = None
        for tag in tags:
            node = ((filtered.get("facts") or {}).get("us-gaap") or {}).get(tag) or {}
            for unit, rows in (node.get("units") or {}).items():
                if unit != "USD":
                    continue
                for r in rows:
                    if r.get("val") is None or not r.get("end"):
                        continue
                    if r.get("start") and (dt.date.fromisoformat(r["end"]) -
                                           dt.date.fromisoformat(r["start"])).days > 10:
                        continue
                    if abs((dt.date.fromisoformat(r["end"]) - dt.date.fromisoformat(date)).days) > 5:
                        continue
                    if best is None or (r.get("filed") or "") > (best.get("filed") or ""):
                        best = {**r, "tag": tag}
                if best is not None:
                    break
            if best is not None:
                break
        return best

    def _has_any(tags: tuple[str, ...]) -> bool:
        gaap = (filtered.get("facts") or {}).get("us-gaap") or {}
        return any(t in gaap for t in tags)

    LT_TOTAL = ("LongTermDebt",)
    LT_PAIR = ("LongTermDebtNoncurrent", "LongTermDebtCurrent")
    ST_TAGS = ("CommercialPaper", "ShortTermBorrowings", "OtherShortTermBorrowings")
    EQ_TAGS = ("StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest")
    CASH_TAGS = ("CashAndCashEquivalentsAtCarryingValue",
                 "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents")

    def ic_at(year: dict) -> tuple[float | None, dict]:
        """투하자본 = 총차입금 + 총자본 − 현금 (같은 날짜에서 개념 하나씩만 골라 이중계상 방지).

        차입금 사다리(날짜별): ①장단기 합계 태그 ②LongTermDebt(총액, 유동분 포함) ③LTnc+LTc
        ④LTnc+DebtCurrent ⑤LTnc ⑥차입금 태그 자체가 없는 해는 0(무차입).
        단기: CommercialPaper → ShortTermBorrowings 순서로 하나만.
        """
        date = year["period_end"]
        eq = _instant(EQ_TAGS, date)
        cash = _instant(CASH_TAGS, date)
        missing = []
        if eq is None:
            missing.append("자본 없음")
        if cash is None:
            missing.append("현금 없음")
        combined = _instant(("DebtLongtermAndShorttermCombinedAmount",), date)
        ltt = _instant(("LongTermDebt",), date)
        ltn = _instant(("LongTermDebtNoncurrent",), date)
        ltc = _instant(("LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent"), date)
        ltl = _instant(("LongTermDebtAndCapitalLeaseObligations",), date)
        cp = _instant(("CommercialPaper",), date)
        stb = _instant(("ShortTermBorrowings", "OtherShortTermBorrowings"), date)
        dc = _instant(("DebtCurrent",), date)
        used = {}
        if combined is not None:
            debt = combined["val"]
            used = {"combined": combined}
        elif ltt is not None:
            st = (cp or stb or {}).get("val") or 0.0
            debt = ltt["val"] + st
            used = {"lt_total": ltt, "st": cp or stb}
        elif ltn is not None:
            if ltc is not None:
                st = (cp or stb or {}).get("val") or 0.0
                debt = ltn["val"] + ltc["val"] + st
                used = {"lt_noncurrent": ltn, "lt_current": ltc, "st": cp or stb}
            elif dc is not None:
                debt = ltn["val"] + dc["val"]
                used = {"lt_noncurrent": ltn, "debt_current": dc}
            elif ltl is not None:
                debt = ltl["val"]
                used = {"lt_and_lease": ltl}
            else:
                debt = ltn["val"]
                used = {"lt_noncurrent": ltn}
        elif dc is not None:
            debt = dc["val"]
            used = {"debt_current": dc}
        else:
            debt = 0.0
            used = {"none": True}
        if missing:
            return None, {"missing": missing, "date": date}
        ic = debt + eq["val"] - cash["val"]
        return ic, {"date": date, "debt": debt, "equity": eq["val"], "cash": cash["val"],
                    "debt_components": {k: (v.get("tag") if isinstance(v, dict) else None)
                                        for k, v in used.items()},
                    "accn": {k: (v.get("accn") if isinstance(v, dict) else None) for k, v in used.items()}}

    roic = None
    if not roic_missing:
        ics = []
        for y in [base] + last3:
            ic, info = ic_at(y)
            if ic is None:
                roic_missing.append(f"{y['period_end']} 투하자본 결측: {info.get('missing')}")
                break
            ics.append({"period_end": y["period_end"], "ic": ic, **info})
        if not roic_missing and any(i["equity"] < 0 for i in ics):
            neg = [i["period_end"] for i in ics if i["equity"] < 0]
            roic_missing.append(f"자본 음수 연도 존재 {neg} → 투하자본 결측(설계 §2.2)")
            detail["roic_detail"] = {"ic_points": ics, "negative_equity_years": neg}
        if not roic_missing:
            avg_ics = [(ics[i]["ic"] + ics[i + 1]["ic"]) / 2 for i in range(3)]
            sum_avg = sum(avg_ics)
            nopats = []
            ok = True
            for y in last3:
                pe = y["period_end"]
                oi = (op.get(pe) or {}).get("val")
                pt = (pretax.get(pe) or {}).get("val")
                tx = (tax.get(pe) or {}).get("val")
                if oi is None or pt is None or tx is None:
                    roic_missing.append(f"{pe} 영업이익·세전이익·법인세비용 중 결측")
                    ok = False
                    break
                rate = 0.0 if pt <= 0 else (tx / pt)
                nopats.append({"period_end": pe, "operating_income": oi, "pretax": pt, "tax": tx,
                               "eff_tax_rate": rate, "nopat": oi * (1 - rate)})
            detail["roic_detail"] = {"nopats": nopats, "avg_ics": avg_ics, "sum_avg_ic": sum_avg,
                                     "ic_points": ics}
            if ok and sum_avg > 0:
                roic = sum(n["nopat"] for n in nopats) / sum_avg
            elif ok:
                roic_missing.append(f"Σ평균투하자본 <= 0 ({sum_avg:,.0f})")

    # ---- FCF 전환율 ----
    fcf_missing = []
    if not ocf:
        fcf_missing.append("영업현금흐름 태그 없음")
    if capex is None:
        fcf_missing.append("설비투자(CapEx) 태그 없음")
    if not ni:
        fcf_missing.append("순이익(NetIncomeLoss) 태그 없음")
    fcf = None
    if not fcf_missing:
        sum_fcf = 0.0
        sum_ni = 0.0
        rows = []
        for y in last3:
            pe = y["period_end"]
            o = (ocf.get(pe) or {}).get("val")
            c = (capex.get(pe) or {}).get("val")
            n = (ni.get(pe) or {}).get("val")
            if o is None or c is None or n is None:
                fcf_missing.append(f"{pe} OCF·CapEx·순이익 중 결측")
                rows = []
                break
            rows.append({"period_end": pe, "ocf": o, "capex": c, "fcf": o - c, "net_income": n})
            sum_fcf += o - c
            sum_ni += n
        if rows and sum_ni > 0:
            fcf = sum_fcf / sum_ni
            detail["fcf_detail"] = {"rows": rows, "sum_fcf": sum_fcf, "sum_ni": sum_ni,
                                    "capex_tag": capex_tag}
        elif rows:
            fcf_missing.append(f"Σ순이익 <= 0 ({sum_ni:,.0f})")
            detail["fcf_detail"] = {"rows": rows, "sum_fcf": sum_fcf, "sum_ni": sum_ni}

    status_v = "계산" if (roic is not None and fcf is not None) else "결측"
    return {"ticker": ticker, "status": status_v, "cik": facts.cik, "name": facts.entity_name,
            "roic": roic, "fcf_conversion": fcf,
            "roic_missing": roic_missing, "fcf_missing": fcf_missing,
            "years": detail["years"], "annual_gaps": gaps, "consecutive": consecutive,
            "base_year_end": detail["base_year_end"], "as_of_filter": fstats,
            "detail": detail}


def main() -> int:
    frozen = json.load(open(f"{RUN}/out/frozen_25.json", encoding="utf-8"))
    rows = [analyse(r["ticker"]) for r in frozen["top25"]]
    ranked = [r for r in rows if r["status"] == "계산"]
    ranked.sort(key=lambda r: -r["roic"])
    for i, r in enumerate(ranked, 1):
        r["roic_rank"] = i
    ranked2 = sorted(ranked, key=lambda r: -r["fcf_conversion"])
    for i, r in enumerate(ranked2, 1):
        r["fcf_rank"] = i
    for r in ranked:
        r["rank_sum"] = r["roic_rank"] + r["fcf_rank"]
    ranked.sort(key=lambda r: (r["rank_sum"], -r["roic"], r["ticker"]))
    for i, r in enumerate(ranked, 1):
        r["b_rank"] = i
    out = {
        "method": "B — 단순 ROIC·FCF 필터(00d63b1 §2.2)",
        "as_of": AS_OF,
        "command": "python3 tools/run_method_b.py",
        "formula": {
            "roic": "Σ NOPAT(3년) / Σ 평균 투하자본(3년), NOPAT = OperatingIncomeLoss × (1 − 법인세비용/세전이익)",
            "ic": "총차입금(장기+단기) + 총자본 − 현금및현금성자산, 연평균=(기초+기말)/2",
            "fcf_conversion": "Σ(영업현금흐름 − 설비투자) / Σ 순이익",
            "ranking": "ROIC 순위 + FCF 전환율 순위 합 오름차순(동률: ROIC 높은 순 → 티커 알파벳)",
        },
        "rows": rows,
        "ranked": ranked,
        "missing_count": len([r for r in rows if r["status"] == "결측"]),
        "top5": [r["ticker"] for r in ranked[:5]],
    }
    json.dump(out, open(f"{RUN}/out/method_b.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for r in rows:
        if r["status"] == "계산":
            print(f"{r['ticker']:7} ROIC={r['roic']:.3f} FCF={r['fcf_conversion']:.3f} "
                  f"r{ r['roic_rank']}+f{r['fcf_rank']}={r['rank_sum']} → B#{r['b_rank']}")
        else:
            print(f"{r['ticker']:7} 결측 ROIC[{'; '.join(r['roic_missing'])[:70]}] FCF[{'; '.join(r['fcf_missing'])[:50]}]")
    print("ranked", len(ranked), "missing", out["missing_count"], "top5", out["top5"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
