#!/usr/bin/env python3
"""방식 B — 단순 ROIC·FCF 필터 (`00d63b1` §2.2 그대로).

원칙
- 입력은 SEC XBRL companyfacts, `filed <= 2026-12-16` 만 사용(future 공시 차단).
- 최근 3개 **완료** 회계연도. 재무상태표 시점 4개(3년 전 연말 ~ 최근 연말)가 모두 있어야 ROIC 계산.
- 영업이익은 `us-gaap:OperatingIncomeLoss` **만** 쓴다(세전이익 대체 금지). 없으면 ROIC 결측.
- 결측을 0으로 채우지 않는다. 결측 종목은 순위에서 제외하고 사유를 남긴다.

차입금 처리(수정: `fb73b61` 이후 — '태그 못 찾으면 0' 경로 제거)
- 장기차입금(비유동) + 장기차입금 유동분(current portion) + 단기차입금(상업어음·단기차입·지급어음)을
  대차대조표 줄 단위로 대조해 합산한다(us-gaap 표준 태그 + 회사 고유 네임스페이스 태그 전수 검색).
- 합계 태그(`DebtLongtermAndShorttermCombinedAmount`,
  `LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities`, `LongTermDebt` 등)와
  구성항목은 값이 일치하면 **합계만** 쓴다(이중계상 금지).
- 차입금 태그가 **전무**한 경우에만 무차입(0). 태그는 있는데 장기/유동분/단기 구분이나
  합계 여부를 확정할 수 없으면 **차입금 미확인 → ROIC 결측**.
- 각 연말 시점의 차입금 근거(사용 태그·accession·검증 메모)를 `detail.ic_points` 에 남긴다.

출력: out/method_b.json
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
from itertools import combinations

# 기본 저장소 루트 = 이 파일 기준 docs/reviews/repro_stage3/tools → parents[3]
from pathlib import Path as _Path
_DEFAULT_REPO = str(_Path(__file__).resolve().parents[4])   # tools → repro_stage3 → reviews → docs → repo
REPO = os.environ.get("SCREENER_REPO", _DEFAULT_REPO)
RUN = os.environ.get("STAGE3_RUN", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, f"{REPO}/src")
os.environ.setdefault("SCREENER_CACHE_DIR", f"{RUN}/cache/screener")
os.environ.setdefault("EDGAR_IDENTITY", "<YOUR_NAME> <YOUR_EMAIL>")

from screener_v3 import data as sdata, edgar  # noqa: E402

AS_OF = "2026-12-16"
AS_OF_DATE = dt.date(2026, 12, 16)

# ---------------------------------------------------------------------------
# 차입금 해석기 — 대차대조표 항목 단위 합산(이중계상 금지)
# ---------------------------------------------------------------------------
LT_NC_PRIORITY = (
    "LongTermDebtNoncurrent",
    "LongTermDebtAndCapitalLeaseObligationsNoncurrent",
    "LongTermDebtAndFinanceLeaseObligationsNoncurrent",
    "LongTermDebtAndCapitalLeaseObligations",          # 대차대조표의 비유동 '장기차입금' 줄
    "OtherLongTermDebtNoncurrent",
)
LT_CUR_PRIORITY = (
    "LongTermDebtCurrent",
    "LongTermDebtAndCapitalLeaseObligationsCurrent",
    "LongTermDebtAndFinanceLeaseObligationsCurrent",
)
LT_INCL_PRIORITY = ("LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities",)
ST_PRIORITY = (
    "ShortTermBorrowings",
    "NotesAndLoansPayable",
    "CommercialPaper",
    "OtherShortTermBorrowings",
    "NotesPayableCurrent",
    "LoansPayableCurrent",
    "ShortTermBankLoansAndNotesPayable",
    "LinesOfCreditCurrent",
    "ShortTermNonBankLoansAndNotesPayable",
    "OtherNotesPayableCurrent",
)
DEBT_CURRENT = "DebtCurrent"
LT_TOTAL_PLAIN = "LongTermDebt"
COMBINED = "DebtLongtermAndShorttermCombinedAmount"

DEBTY = re.compile(r"(debt|borrowing|notespayable|commercialpaper|loanspayable)", re.I)
NOT_DEBTY = re.compile(
    r"(fairvalue|maturitiesof|repayment|proceeds|issuance|capacity|weighted|percentage|interest|"
    r"repurchase|extinguishment|covenant|deferred|dropped|converted|conversion|"
    r"receivable|investment|securities|guarantee|collateral|default|ratio|"
    r"liabilitiesotherthan|rightofuse|financeleaseliabilit|financeleaseright|"
    r"assetscarryingamount|transfersaccounted|securitization|fairvalueoption)", re.I)
CANON_ST = re.compile(r"(shorttermborrowings|notesandloanspayable|shorttermdebt|notespayablecurrent|"
                      r"loanspayablecurrent|borrowingsnetof)", re.I)
EQ_TAGS = ("StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest")
CASH_TAGS = ("CashAndCashEquivalentsAtCarryingValue",
             "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents")


def _norm(name: str) -> str:
    base = name.split("_", 1)[-1] if "_" in name else name
    return re.sub(r"[^a-z0-9]", "", base.lower())


def _close(a: float, b: float, rel: float = 0.01, abs_tol: float = 1_000_000.0) -> bool:
    return abs(a - b) <= max(abs_tol, rel * max(abs(a), abs(b)))


def _debt_kind(name: str) -> str | None:
    """태그 이름 → lt_nc | lt_cur | lt_incl | st | dc | ltd | combined | None."""
    n = _norm(name)
    if not DEBTY.search(n) or NOT_DEBTY.search(n):
        return None
    if "combinedamount" in n:
        return "combined"
    if "includingcurrentmaturities" in n:
        return "lt_incl"
    if n == "debtcurrent":
        return "dc"
    if n == "longtermdebt":
        return "ltd"
    if "noncurrent" in n:
        return "lt_nc"
    if "longterm" in n:
        return "lt_cur" if "current" in n else "lt_nc"
    if ("shortterm" in n or "current" in n or "commercialpaper" in n or "notespayable" in n
            or "loanspayable" in n or "borrowings" in n or "bankoverdraft" in n):
        return "st"
    return None


def _instant_debt_values(facts: dict, date: str, window: int = 5) -> dict[str, dict]:
    """모든 네임스페이스의 instant 잔액(±window일, 태그별 filed 최신) — 차입금 후보 수집."""
    as_of = AS_OF_DATE
    out: dict[str, dict] = {}
    for ns, tags in (facts.get("facts") or {}).items():
        if ns == "dei":
            continue
        for tag, node in (tags or {}).items():
            name = f"{ns}_{tag}"
            if _debt_kind(name) is None:
                continue
            best = None
            for unit, rows in ((node or {}).get("units") or {}).items():
                if unit != "USD":
                    continue
                for r in rows:
                    if r.get("val") is None or not r.get("end"):
                        continue
                    if r.get("filed") and dt.date.fromisoformat(r["filed"]) > as_of:
                        continue
                    if r.get("start") and (dt.date.fromisoformat(r["end"]) -
                                           dt.date.fromisoformat(r["start"])).days > 10:
                        continue
                    if abs((dt.date.fromisoformat(r["end"]) - dt.date.fromisoformat(date)).days) > window:
                        continue
                    if best is None or (r.get("filed") or "") >= (best.get("filed") or ""):
                        best = {**r, "name": name}
            if best is not None:
                out[name] = best
    return out


def _debt_groups(inst: dict[str, dict]) -> dict[str, dict[str, dict]]:
    groups: dict[str, dict[str, dict]] = {k: {} for k in
                                          ("lt_nc", "lt_cur", "lt_incl", "st", "dc", "ltd", "combined")}
    for name, row in inst.items():
        kind = _debt_kind(name)
        if kind:
            groups[kind][name] = row
    return groups


def _ordered(group: dict[str, dict], priority: tuple[str, ...]) -> list[tuple[str, dict]]:
    head, tail = [], []
    for name, row in group.items():
        base = name.split("_", 1)[-1]
        if base in priority:
            head.append((priority.index(base), name, row))
        else:
            tail.append((99, name, row))
    head.sort()
    tail.sort(key=lambda x: -abs(x[2]["val"]))
    return [(n, r) for _, n, r in head + tail]


def _absorb(cands: dict[str, dict], notes: list[str]) -> tuple[float, list[str]]:
    """중복 태그·구성항목 정리(같은 줄을 두 번 세지 않게).

    - 값이 같은 두 태그 → 같은 항목으로 보고 하나만.
    - 어떤 태그 값이 '다른 태그 일부의 합'과 같으면 그 태그가 합계 → 구성항목 제외.
    """
    remaining = {n: r["val"] for n, r in cands.items() if r["val"] is not None}
    changed = True
    while changed and len(remaining) > 1:
        changed = False
        names = sorted(remaining, key=lambda k: -abs(remaining[k]))
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                if abs(remaining[a]) >= 1 and _close(remaining[a], remaining[b]):
                    notes.append(f"{a} == {b} (같은 항목) → {a} 만 사용")
                    remaining.pop(b, None)
                    changed = True
                    break
            if changed:
                break
        if changed:
            continue
        for name in sorted(remaining, key=lambda k: -abs(remaining[k])):
            others = {k: v for k, v in remaining.items() if k != name}
            keys = list(others)
            for r in range(len(keys), 0, -1):
                hit = None
                for combo in combinations(keys, r):
                    s = sum(others[c] for c in combo)
                    if abs(s) >= 1 and _close(remaining[name], s):
                        hit = combo
                        break
                if hit:
                    notes.append(f"{name} = {'+'.join(sorted(hit))} (구성합) → {name} 만 사용")
                    for c in hit:
                        remaining.pop(c, None)
                    changed = True
                    break
            if changed:
                break
    return sum(remaining.values()), sorted(remaining)


def resolve_debt(inst: dict[str, dict]) -> dict:
    """연말 차입금 총액. 반환 {debt, status, used, checks, reason}.

    status: '확인'(구성·합계 대조 완료) | '무차입'(차입금 태그 전무) | '결측'(확정 불가)
    """
    g = _debt_groups(inst)
    checks: list[str] = []
    if not any(g[k] for k in g):
        return {"debt": 0.0, "status": "무차입", "used": [],
                "checks": ["차입금 태그 전무(us-gaap·회사 고유 네임스페이스 전수) → 무차입"], "reason": None}

    lt_nc_name, lt_nc = (_ordered(g["lt_nc"], LT_NC_PRIORITY) or [(None, None)])[0]
    lt_cur_name, lt_cur = (_ordered(g["lt_cur"], LT_CUR_PRIORITY) or [(None, None)])[0]
    lt_incl_name, lt_incl = (_ordered(g["lt_incl"], LT_INCL_PRIORITY) or [(None, None)])[0]
    dc_name, dc = (_ordered(g["dc"], (DEBT_CURRENT,)) or [(None, None)])[0]
    ltd_name, ltd = (_ordered(g["ltd"], (LT_TOTAL_PLAIN,)) or [(None, None)])[0]
    comb_name, comb = (_ordered(g["combined"], (COMBINED,)) or [(None, None)])[0]
    st_list = _ordered(g["st"], ST_PRIORITY)
    if len(_ordered(g["lt_nc"], LT_NC_PRIORITY)) > 1:
        checks.append("장기비유동 후보 복수: " + ", ".join(f"{n.split('_', 1)[-1]}={r['val']:,.0f}"
                                                     for n, r in _ordered(g["lt_nc"], LT_NC_PRIORITY)[:4]))

    # ---- 유동(단기) 부분
    current, cur_used, cur_includes_ltcur = 0.0, [], False
    st_total, st_used = _absorb({n: r for n, r in st_list}, checks) if st_list else (0.0, [])
    if len(st_used) > 1:
        canon = [(n, r) for n, r in st_list if n in st_used and CANON_ST.search(_norm(n))]
        if canon:
            big_name, big = max(canon, key=lambda kv: abs(kv[1]["val"]))
            rest = [n for n in st_used if n != big_name]
            rest_sum = sum(r["val"] for n, r in st_list if n in rest)
            if abs(big["val"]) >= rest_sum:
                checks.append(f"{big_name}({big['val']:,.0f}) ≥ 나머지 구성합({rest_sum:,.0f}) "
                              f"→ 구성({' + '.join(rest)})은 총액에 포함된 것으로 보고 총액만 사용")
                st_total, st_used = big["val"], [big_name]
    if lt_cur is not None and lt_cur_name not in st_used:
        st_total += lt_cur["val"]
        st_used = sorted(set(st_used) | {lt_cur_name})
        cur_includes_ltcur = True
    current, cur_used = st_total, st_used
    if dc is not None:
        if not st_used:
            current, cur_used = dc["val"], [dc_name]
            checks.append(f"{dc_name} 단독 사용(구성 태그 없음)")
        elif _close(dc["val"], current):
            cur_includes_ltcur = cur_includes_ltcur or bool(lt_cur_name)
            checks.append(f"{dc_name} = 구성합({current:,.0f}) → 유동 총액으로 사용")
            current, cur_used = dc["val"], [dc_name]
        elif dc["val"] > current:
            cur_includes_ltcur = cur_includes_ltcur or bool(lt_cur_name)
            checks.append(f"{dc_name} > 구성합({current:,.0f}) → 유동 총액으로 사용(구성 일부 미태깅)")
            current, cur_used = dc["val"], [dc_name]
        else:
            return {"debt": None, "status": "결측", "used": cur_used + [dc_name], "checks": checks,
                    "reason": f"{dc_name}({dc['val']:,.0f}) < 구성합({current:,.0f})"
                              f" — 유동분 태그 누락 여부 확정 불가"}

    # ---- 장기 부분
    lt_val, lt_used = 0.0, []
    if lt_nc is not None:
        lt_val, lt_used = lt_nc["val"], [lt_nc_name]
        if lt_cur is not None and not cur_includes_ltcur:
            lt_val += lt_cur["val"]
            lt_used.append(lt_cur_name)
    elif lt_incl is not None:
        lt_val, lt_used = lt_incl["val"], [lt_incl_name]
        if lt_cur is not None and cur_includes_ltcur:
            lt_val -= lt_cur["val"]
            checks.append(f"{lt_incl_name} 는 유동분 포함 총액 → 유동분 차감")
        elif lt_cur is not None:
            checks.append(f"{lt_incl_name} 는 유동분 포함 총액 → 유동분은 단기로 이미 계산")
    elif ltd is not None:
        if lt_cur is not None or dc is not None:
            # LongTermDebt 의 유동분 포함 여부를 구성 태그로 확정할 수 없다 → 추정하지 않는다
            return {"debt": None, "status": "결측", "used": [ltd_name], "checks": checks,
                    "reason": f"{ltd_name} 의 유동분 포함 여부를 구성 태그로 확정 못함"}
        lt_val, lt_used = ltd["val"], [ltd_name]
        checks.append(f"{ltd_name} 단독(장기비유동·유동분 태그 없음)")
    elif current == 0.0:
        return {"debt": None, "status": "결측", "used": [], "checks": checks,
                "reason": "장기·단기 차입금 태그 모두 없음"}

    total = lt_val + current
    used = sorted(set(lt_used) | set(cur_used))

    # ---- 교차검증(합계 태그 ↔ 구성합)
    if lt_incl is not None and lt_nc is not None and lt_cur is not None:
        if not _close(lt_incl["val"], lt_nc["val"] + lt_cur["val"]):
            return {"debt": None, "status": "결측", "used": used, "checks": checks,
                    "reason": f"{lt_incl_name}({lt_incl['val']:,.0f}) ≠ 장기비유동+유동분"
                              f"({lt_nc['val'] + lt_cur['val']:,.0f})"}
        checks.append(f"{lt_incl_name} = 장기비유동+유동분 확인")
    if comb is not None and not _close(comb["val"], total):
        return {"debt": None, "status": "결측", "used": used, "checks": checks,
                "reason": f"합계 태그 {comb_name}({comb['val']:,.0f}) ≠ 구성합({total:,.0f})"}
    if ltd is not None and lt_nc is not None and lt_cur is not None:
        ref = lt_nc["val"] + lt_cur["val"]
        if not _close(ltd["val"], ref, rel=0.02):
            checks.append(f"{ltd_name} 참고값 {ltd['val']:,.0f} (장기비유동+유동분 {ref:,.0f} 와 차이 — 참고)")

    return {"debt": total, "status": "확인", "used": used, "checks": checks, "reason": None}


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
    capex_tag = None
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
        """해당 날짜(±5일)의 잔액 — 태그 우선순위대로 단일 개념을 고른다(개념 혼합 방지)."""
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

    def ic_at(year: dict) -> tuple[float | None, dict]:
        """투하자본 = 총차입금(대차대조표 차입금 줄 합산) + 총자본 − 현금및현금성자산."""
        date = year["period_end"]
        eq = _instant(EQ_TAGS, date)
        cash = _instant(CASH_TAGS, date)
        missing = []
        if eq is None:
            missing.append("자본 없음")
        if cash is None:
            missing.append("현금 없음")
        inst = _instant_debt_values(filtered, date)
        debt = resolve_debt(inst)
        if missing:
            return None, {"missing": missing, "date": date, "debt_basis": debt}
        if debt["debt"] is None:
            return None, {"missing": [f"차입금 미확인: {debt['reason']}"], "date": date, "debt_basis": debt}
        ic = debt["debt"] + eq["val"] - cash["val"]
        return ic, {"date": date, "debt": debt["debt"], "equity": eq["val"], "cash": cash["val"],
                    "equity_tag": eq.get("tag"), "equity_accn": eq.get("accn"),
                    "cash_tag": cash.get("tag"), "cash_accn": cash.get("accn"),
                    "debt_status": debt["status"],
                    "debt_components": {n.split("_", 1)[-1]: n for n in debt["used"]},
                    "debt_accn": {n.split("_", 1)[-1]: (inst.get(n) or {}).get("accn") for n in debt["used"]},
                    "debt_checks": debt["checks"]}

    roic = None
    if not roic_missing:
        ics = []
        for y in [base] + last3:
            ic, info = ic_at(y)
            if ic is None:
                roic_missing.append(f"{y['period_end']} 투하자본 결측: {info.get('missing')}")
                detail.setdefault("ic_points", []).append({k: v for k, v in info.items() if k != "debt_basis"})
                detail.setdefault("debt_basis", {})[y["period_end"]] = info.get("debt_basis")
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
            "ic": "총차입금 + 총자본 − 현금및현금성자산, 연평균=(기초+기말)/2",
            "debt": ("총차입금 = 장기차입금(비유동) + 장기차입금 유동분 + 단기차입금. 대차대조표 줄 단위 합산, "
                     "합계 태그와 구성항목 이중계상 금지, 차입금 태그 전무할 때만 0(무차입), 확정 불가면 결측"),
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
