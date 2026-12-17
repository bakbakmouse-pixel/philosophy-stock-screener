#!/usr/bin/env python3
"""25종목 차입금 원공시 대조표 생성기 — 10-K 대차대조표(SEC R-file) vs 방식 B 해석기.

- 각 종목·연말 시점에 대해 FY 10-K 의 연결 대차대조표에서 차입금 줄(항목명·태그·값)을 뽑고,
  방식 B 스크립트(`run_method_b.py`)의 해석기 결과·수정 전(`fb73b61`) 사다리 결과와 나란히 놓는다.
- 출력: results/debt_audit_25.json, DEBT_AUDIT_25.md

사용:
    python3 docs/reviews/repro_stage3/tools/audit_debt_25.py \
        --run <번들 풀린 디렉터리 또는 out/·cache/ 가 있는 실행 디렉터리> \
        [--cache <SEC 응답 캐시 디렉터리>]

네트워크: SEC(www.sec.gov)만 사용. `--cache` 에 응답을 저장해 재실행 시 재사용한다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import importlib.util
import json
import os
import re
import sys
import time
import urllib.request
from collections import Counter
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
REPO = Path(os.environ.get("SCREENER_REPO", "/workspace/work/stage2_pickle_impl/repo"))
AS_OF = "2026-12-16"
UA = os.environ.get("SEC_USER_AGENT", "stage3-debt-audit <YOUR_EMAIL>")

NUM = re.compile(r"^\(?\$?\s*-?[\d,]+(\.\d+)?\)?$")
MULT = [("in Thousands", 1_000), ("in Millions", 1_000_000), ("in Billions", 1_000_000_000)]
DEBT_LBL = re.compile(r"(debt|borrowing|notes payable|commercial paper|loans payable)", re.I)
NOT_DEBT = re.compile(r"(receivable|investment|securities|fair value|issuance|capacity|interest expense|"
                      r"repayment|weighted|deferred|liabilities other than|finance lease|right of use)", re.I)
DATE_RE = re.compile(r"([A-Z][a-z]{2})\.?\s+(\d{1,2}),\s*(\d{4})")
MON = {"Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
       "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12}


# ---------------------------------------------------------------------------
# SEC 수집
# ---------------------------------------------------------------------------
def http_get(url: str, cache: Path) -> bytes:
    key = re.sub(r"[^A-Za-z0-9._-]", "_", url.split("://", 1)[1])
    path = cache / key
    if path.exists():
        return path.read_bytes()
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    last = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=45) as r:
                data = r.read()
            path.write_bytes(data)
            time.sleep(0.25)
            return data
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(2 + attempt * 3)
    raise RuntimeError(f"SEC 요청 실패 {url}: {last}")


def parse_report(x: str) -> dict:
    head = re.search(r"<tr[^>]*>(.*?)</tr>", x, re.S)
    titles = []
    if head:
        cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", head.group(1), re.S)
        titles = [html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in cells]
    rows = []
    for m in re.finditer(r"<tr[^>]*>(.*?)</tr>", x, re.S):
        body = m.group(1)
        lm = re.search(r"defref_[A-Za-z0-9_-]+", body)
        tag = lm.group(0)[len("defref_"):] if lm else None
        cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", body, re.S)
        vals = [html.unescape(re.sub(r"<[^>]+>", "", c)).strip().replace("\u00a0", " ") for c in cells]
        if not vals:
            continue
        rows.append({"tag": tag, "label": re.sub(r"\s+", " ", vals[0]).strip(), "cells": vals[1:]})
    return {"titles": titles, "rows": rows}


def balance_sheet(cik: int, accn: str, cache: Path) -> dict:
    base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accn.replace('-', '')}"
    fs = http_get(f"{base}/FilingSummary.xml", cache).decode("utf-8", "replace")
    reps = []
    for m in re.finditer(r"<Report instance[^>]*>(.*?)</Report>", fs, re.S):
        b = m.group(1)

        def g(k):
            mm = re.search(rf"<{k}>(.*?)</{k}>", b, re.S)
            return html.unescape(mm.group(1)).strip() if mm else ""

        reps.append({"file": g("HtmlFileName"), "long": g("LongName"), "short": g("ShortName"),
                     "menu": g("MenuCategory")})
    pat = re.compile(r"(BALANCE SHEET|FINANCIAL POSITION|FINANCIAL CONDITION)", re.I)
    pick = next((r for r in reps if r["menu"] == "Statements" and pat.search(r["short"])
                 and "PARENTHETICAL" not in r["short"].upper()), None)
    if pick is None:
        pick = next((r for r in reps if pat.search(r["short"]) and "PARENTHETICAL" not in r["short"].upper()), None)
    if pick is None:
        return {"error": "balance sheet report not found"}
    page = http_get(f"{base}/{pick['file']}", cache).decode("utf-8", "replace")
    parsed = parse_report(page)
    parsed["url"] = f"{base}/{pick['file']}"
    parsed["report"] = pick["short"]
    return parsed


def parse_num(cell: str):
    c = (cell or "").replace("\u00a0", " ").strip()
    if not c or c in {"-", "—", "–"}:
        return None
    if not NUM.match(c):
        return None
    neg = c.startswith("(")
    c = c.strip("()").replace("$", "").replace(",", "").replace(" ", "")
    try:
        v = float(c)
    except ValueError:
        return None
    return -v if neg else v


def unit_of(title: str) -> int:
    for key, m in MULT:
        if key.lower() in (title or "").lower():
            return m
    return 1


def date_layout(titles: list[str]) -> tuple[int, list[int]]:
    """(내 날짜의 값 열 순번, 값이 채워진 셀 위치 패턴 후보)"""
    out = []
    for t in titles[1:]:
        m = DATE_RE.search(t or "")
        out.append(f"{m.group(3)}-{MON[m.group(1)]:02d}-{int(m.group(2)):02d}" if m else None)
    return len(out), out


def bs_debt_rows(entry: dict, date: str) -> dict:
    """대차대조표에서 차입금 줄 추출(값 열은 표 전체 다수결 패턴으로 매핑)."""
    if entry.get("error"):
        return {"error": entry["error"], "rows": [], "sum": None}
    titles = entry["titles"]
    ndate, dates = date_layout(titles)
    col = dates.index(date) if date in dates else None
    if col is None:
        return {"error": f"대차대조표에 {date} 열 없음({dates})", "rows": [], "sum": None}
    pats = Counter()
    for row in entry["rows"]:
        if row["label"].startswith("- Definition") or row["label"].startswith("+"):
            continue
        idx = tuple(i for i, c in enumerate(row["cells"]) if parse_num(c) is not None)
        if len(idx) == ndate:
            pats[idx] += 1
    lay = pats.most_common(1)[0][0] if pats else None
    mult = unit_of(titles[0])
    rows, seen = [], set()
    for row in entry["rows"]:
        label = row["label"] or ""
        if label.startswith("- Definition") or label.startswith("+"):
            continue
        tag = row["tag"] or ""
        spaced = re.sub(r"(?<!^)(?=[A-Z])", " ", tag)
        if not (DEBT_LBL.search(tag) or DEBT_LBL.search(label)):
            continue
        if NOT_DEBT.search(label) or NOT_DEBT.search(spaced):
            continue
        if lay is None or col >= len(lay) or lay[col] >= len(row["cells"]):
            continue
        val = parse_num(row["cells"][lay[col]])
        if val is None:
            continue
        if (tag, label) in seen:
            continue
        seen.add((tag, label))
        rows.append({"tag": tag.replace("us-gaap_", ""), "label": label, "val": val * mult})
    return {"unit": mult, "rows": rows, "sum": sum(r["val"] for r in rows)}


# ---------------------------------------------------------------------------
# 수정 전(fb73b61) 차입금 사다리 — 비교용
# ---------------------------------------------------------------------------
def old_debt(facts: dict, date: str, as_of: str = AS_OF):
    def inst(tags):
        best = None
        for tag in tags:
            node = ((facts.get("facts") or {}).get("us-gaap") or {}).get(tag) or {}
            got = None
            for unit, rows in (node.get("units") or {}).items():
                if unit != "USD":
                    continue
                for r in rows:
                    if r.get("val") is None or not r.get("end"):
                        continue
                    if r.get("filed") and r["filed"] > as_of:
                        continue
                    if r.get("start") and (dt.date.fromisoformat(r["end"]) -
                                           dt.date.fromisoformat(r["start"])).days > 10:
                        continue
                    if abs((dt.date.fromisoformat(r["end"]) - dt.date.fromisoformat(date)).days) > 5:
                        continue
                    if got is None or (r.get("filed") or "") >= (got.get("filed") or ""):
                        got = {**r, "tag": tag}
            if got is not None:
                return got
        return None

    combined = inst(("DebtLongtermAndShorttermCombinedAmount",))
    ltt = inst(("LongTermDebt",))
    ltn = inst(("LongTermDebtNoncurrent",))
    ltc = inst(("LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent"))
    ltl = inst(("LongTermDebtAndCapitalLeaseObligations",))
    cp = inst(("CommercialPaper",))
    stb = inst(("ShortTermBorrowings", "OtherShortTermBorrowings"))
    dc = inst(("DebtCurrent",))
    if combined is not None:
        return combined["val"], ["DebtLongtermAndShorttermCombinedAmount"], combined.get("accn")
    if ltt is not None:
        st = (cp or stb or {}).get("val") or 0.0
        st_tag = (cp or stb or {}).get("tag")
        return ltt["val"] + st, ["LongTermDebt"] + ([st_tag] if st_tag else []), ltt.get("accn")
    if ltn is not None:
        if ltc is not None:
            st = (cp or stb or {}).get("val") or 0.0
            st_tag = (cp or stb or {}).get("tag")
            return (ltn["val"] + ltc["val"] + st,
                    ["LongTermDebtNoncurrent", ltc["tag"]] + ([st_tag] if st_tag else []),
                    ltn.get("accn"))
        if dc is not None:
            return ltn["val"] + dc["val"], ["LongTermDebtNoncurrent", "DebtCurrent"], ltn.get("accn")
        if ltl is not None:
            return ltl["val"], ["LongTermDebtAndCapitalLeaseObligations"], ltl.get("accn")
        return ltn["val"], ["LongTermDebtNoncurrent"], ltn.get("accn")
    if dc is not None:
        return dc["val"], ["DebtCurrent"], dc.get("accn")
    return 0.0, [], None


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True, help="frozen_25.json·cache/screener/companyfacts 가 있는 디렉터리")
    ap.add_argument("--cache", default=None, help="SEC 응답 캐시(기본: system temp 아래 stage3_debt_audit_cache)")
    ap.add_argument("--out", default=str(TOOLS.parent / "results" / "debt_audit_25.json"))
    ap.add_argument("--md", default=str(TOOLS.parent / "DEBT_AUDIT_25.md"))
    args = ap.parse_args(argv[1:])

    cache = Path(args.cache or Path(os.environ.get("TMPDIR", "/tmp")) / "stage3_debt_audit_cache")
    cache.mkdir(parents=True, exist_ok=True)
    run = Path(args.run).resolve()
    os.environ["STAGE3_RUN"] = str(run)
    os.environ["SCREENER_CACHE_DIR"] = str(run / "cache" / "screener")
    os.environ.setdefault("SEC_USER_AGENT", UA)

    spec = importlib.util.spec_from_file_location("run_method_b", TOOLS / "run_method_b.py")
    mb = importlib.util.module_from_spec(spec)
    sys.modules["run_method_b"] = mb
    spec.loader.exec_module(mb)

    from screener_v3 import edgar  # noqa: E402  (run_method_b 가 sys.path 를 잡아 둔다)

    frozen = json.load(open(run / "out" / "frozen_25.json", encoding="utf-8"))
    result: dict[str, dict] = {}
    for row in frozen["top25"]:
        ticker = row["ticker"]
        facts, _ = edgar.load_company_facts(ticker, as_of=None)
        filtered, _ = edgar.filter_companyfacts_by_filed(facts.companyfacts, AS_OF)
        from screener_v3 import data as sdata
        years = (sdata.extract_financials(filtered).get("years") or [])
        dates = [y["period_end"] for y in years[-4:]]
        if len(dates) < 4:
            result[ticker] = {"dates": dates, "note": "회계연도 4개 미만 — 대조 대상 아님"}
            continue
        per_date = {}
        for date in dates:
            accn = None
            gaap = filtered["facts"]["us-gaap"]
            cands = []
            for tag, node in gaap.items():
                for unit, rows in (node.get("units") or {}).items():
                    for r in rows:
                        if (r.get("form") == "10-K" and r.get("end") == date and r.get("accn")
                                and (r.get("filed") or "") <= AS_OF):
                            cands.append((r["filed"], r["accn"]))
            if cands:
                _, accn = min(cands)
            bs = None
            if accn:
                try:
                    bs = bs_debt_rows(balance_sheet(facts.cik, accn, cache), date)
                except Exception as exc:  # noqa: BLE001
                    bs = {"error": repr(exc), "rows": [], "sum": None}
            inst = mb._instant_debt_values(filtered, date)
            new = mb.resolve_debt(inst)
            old_val, old_tags, _ = old_debt(filtered, date)
            per_date[date] = {
                "accn": accn,
                "bs_url": (bs or {}).get("url"),
                "bs_rows": (bs or {}).get("rows"),
                "bs_sum": (bs or {}).get("sum"),
                "bs_error": (bs or {}).get("error"),
                "old_debt": old_val, "old_tags": old_tags,
                "new_debt": new["debt"], "new_status": new["status"], "new_used": new["used"],
                "new_checks": new["checks"], "new_reason": new["reason"],
            }
            print(f"{ticker:6} {date} old={old_val:>18,.0f} new={' -' if new['debt'] is None else format(new['debt'], ',.0f'):>18} "
                  f"bs={' -' if (bs or {}).get('sum') is None else format(bs['sum'], ',.0f'):>18} {new['status']}")
        result[ticker] = {"cik": facts.cik, "name": facts.entity_name, "dates": dates, "by_date": per_date}

    Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---- markdown 표
    # 요약 집계
    tot = bad_old = bad_new = zero_status = 0
    for ticker, v in result.items():
        for date, d in (v.get("by_date") or {}).items():
            tot += 1
            if d["bs_sum"] is None or d["old_debt"] is None:
                continue
            if abs(d["old_debt"] - d["bs_sum"]) > max(1_000_000, 0.005 * max(abs(d["old_debt"]), abs(d["bs_sum"]))):
                bad_old += 1
            if d["new_debt"] is not None and abs(d["new_debt"] - d["bs_sum"]) > max(
                    1_000_000, 0.005 * max(abs(d["new_debt"]), abs(d["bs_sum"]))):
                bad_new += 1
            if d["new_debt"] == 0:
                zero_status += 1
    NOTES = {
        ("CELH", "2025-12-31"):
            "대차대조표에 유동분 줄이 따로 없어 $7,000,000 유동분이 다른 줄에 포함돼 있다. "
            "`LongTermDebt`(676,926,000) = `LongTermDebtNoncurrent`(669,926,000) + `LongTermDebtCurrent`(7,000,000) "
            "로 확인되므로 676,926,000 을 쓴다(대차대조표 차입금 줄 합 669,926,000 과 1.0% 차이).",
    }
    lines = ["# 25종목 차입금 원공시 대조표 (방식 B · 4개 연말 시점)", "",
             "- 기준: `filed ≤ 2026-12-16`, 대차대조표는 해당 회계연도 10-K 연결 재무상태표(SEC R-file 렌더링, `bs_url`).",
             "- `수정 전` = `fb73b61` 방식 B 사다리, `수정 후` = 현재 해석기(장기비유동+유동분+단기 합산).",
             "- `원공시 항목명` = 10-K 대차대조표 줄 이름과 태그. 값은 달러로 환산.",
             "- **차입금 정의**: 이자부 차입(사채·회사어음(CP)·단기차입·지급어음·장기차입금 유동분). "
             "금융리스부채는 별도 항목이라 제외한다(회사가 차입금 줄에 포함해 공시한 경우는 그대로 반영).",
             "- **판정**: `확인` = 사용 태그와 accession 을 남기고 대차대조표 줄 합과 대조, "
             "`무차입` = 차입금 태그가 전무해 0, `결측` = 태그는 있으나 확정 불가(이 경우 ROIC 결측).",
             "",
             f"**집계**: 25종목 × 4시점 = **{tot}시점**. 수정 전 차입금이 대차대조표와 불일치한 시점 **{bad_old}**, "
             f"수정 후 불일치 **{bad_new}**, 차입금 0(무차입) 시점 **{zero_status}**.", ""]
    for (tk, dt_), note in NOTES.items():
        lines.append(f"- 주석 — {tk} {dt_}: {note}")
    if NOTES:
        lines.append("")
    for ticker, v in result.items():
        if "by_date" not in v:
            continue
        lines += [f"## {ticker} — {v['name']}", "",
                  "| 회계연도 말 | 공시 accession | 원공시 항목명(태그) | 수정 전 | 수정 후 | 판정/비고 |",
                  "|---|---|---|---:|---:|---|"]
        for date, d in v["by_date"].items():
            names = "; ".join(f"{r['label']}({r['tag']}) {r['val']:,.0f}" for r in (d["bs_rows"] or []))
            if not names:
                names = "대차대조표 차입금 줄 없음"
            verdict = []
            if d["new_status"] == "확인":
                verdict.append("확인(0 보고)" if d["new_debt"] == 0 else "확인")
            elif d["new_status"] == "무차입":
                verdict.append("무차입(차입금 태그 전무)")
            else:
                verdict.append(f"결측({d['new_reason']})")
            if d["old_debt"] != (d["new_debt"] or 0):
                verdict.append(f"수정(Δ{(d['new_debt'] or 0) - d['old_debt']:+,.0f})")
            if d["bs_sum"] is not None and d["new_debt"] is not None and d["bs_sum"] != d["new_debt"]:
                verdict.append(f"대차대조표 합 {d['bs_sum']:,.0f} 와 차이")

            lines.append(f"| {date} | {d['accn']} | {names} | {d['old_debt']:,.0f} | "
                         f"{'-' if d['new_debt'] is None else format(d['new_debt'], ',.0f')} | {', '.join(verdict)} |")
        lines.append("")
    Path(args.md).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", args.out, args.md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
