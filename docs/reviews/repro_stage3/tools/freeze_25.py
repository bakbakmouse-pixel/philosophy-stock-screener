#!/usr/bin/env python3
"""§1.2 최종 고정 — 2026-12-16 마감 시가총액 상위 25종목 확정(순위 결과를 보기 전에 고정).

입력: out/universe_steps.json(제외 단계 기록), out/mcap.json(종가·주식수·시총)
출력: out/frozen_25.json, 저장소 커밋용 docs/reviews/stage3_frozen_25.json
"""
from __future__ import annotations

import json
import os

RUN = os.environ.get("STAGE3_RUN", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REPO = os.environ.get("SCREENER_REPO", "/workspace/work/stage2_pickle_impl/repo")
AS_OF = "2026-12-16"
TOP_N = 25
MIN_OUTSIDE_50 = 15

# XBRL 표지·주식수 태그가 없어 공시 원문에서 직접 확인한 값(§근거 기록)
MANUAL = {
    "STZ": {
        "shares": 169224220.0,
        "basis": "10-Q 표지 직접 확인(Class A 169,198,487주 + Class 1 25,733주, 2026-09-30 기준)",
        "accn": "0000016918-26-000040",
        "url": "https://www.sec.gov/Archives/edgar/data/16918/000001691826000040/stz-20260831.htm",
        "note": "companyfacts에 dei:EntityCommonStockSharesOutstanding 자체가 없음(404) → 원문 표지에서 확인",
    },
}

UTZ_EVIDENCE = {
    "ticker": "UTZ",
    "reason": "기준일 종가 조회 실패(엔진 경로: period1/period2 10일 창 빈 응답) + SEC company_tickers.json 미등재로 엔진 티커 해석 불가",
    "price_1y_window": 14.29,
    "shares_fy_diluted": 87773614.0,
    "market_cap_estimate": 14.29 * 87773614.0,
    "rank_estimate": "25위 문턱(INGR 5.25B) 대비 1/4 수준 — 25위 안에 들 수 없음",
    "cik": 1739566,
}


def _basis_period(sh: dict) -> str | None:
    basis = sh.get("basis") or ""
    if basis.startswith("dei_cover"):
        return (sh.get("cover") or {}).get("period_end")
    if basis.startswith("us_gaap"):
        return (sh.get("cso") or {}).get("period_end")
    return (sh.get("diluted_fy") or {}).get("period_end")


def _basis_accn(sh: dict) -> str | None:
    basis = sh.get("basis") or ""
    if basis.startswith("dei_cover"):
        return (sh.get("cover") or {}).get("accn")
    if basis.startswith("us_gaap"):
        return (sh.get("cso") or {}).get("accn")
    return None


def main() -> int:
    steps = json.load(open(f"{RUN}/out/universe_steps.json", encoding="utf-8"))
    mc = {r["ticker"]: r for r in json.load(open(f"{RUN}/out/mcap.json", encoding="utf-8"))["rows"]}
    cand = {r["tickers"][0] if r["tickers"] else None: r for r in steps["candidates"]}
    fifty = set(json.load(open(f"{REPO}/out/v3_3_screen.json", encoding="utf-8"))["universe"])

    rows = []
    for t, r in mc.items():
        if not r.get("market_cap") and t not in MANUAL:
            continue
        c = cand.get(t) or {}
        rows.append({
            "ticker": t, "name": r["name"], "cik": r["cik"],
            "sic": c.get("sic"), "sic_description": c.get("sic_description"),
            "price": r["price"]["price"], "quote_date": r["price"]["quote_date"],
            "price_source_url": r["price"]["url"], "price_observed_at": r["price"]["observed_at"],
            "shares": r["shares"]["value"], "shares_basis": r["shares"]["basis"],
            "shares_period_end": _basis_period(r["shares"]),
            "shares_accn": _basis_accn(r["shares"]),
            "shares_split_adjusted": r["shares"]["basis"] in ("diluted_weighted_avg_fy_split_adjusted",),
            "cover_over_diluted": r["shares"].get("cover_over_diluted"),
            "market_cap": r["market_cap"], "in_50": t in fifty,
            "_needs_manual": not r.get("market_cap"),
        })

    # STZ 수동 근거 반영
    for row in rows:
        if row["ticker"] in MANUAL:
            m = MANUAL[row["ticker"]]
            row.update({"shares": m["shares"], "shares_basis": m["basis"],
                        "shares_period_end": "2026-09-30", "shares_accn": m["accn"],
                        "shares_evidence_url": m["url"], "shares_note": m["note"],
                        "market_cap": m["shares"] * row["price"]})

    rows.sort(key=lambda r: (-r["market_cap"], r["ticker"]))
    for i, r in enumerate(rows, 1):
        r["mcap_rank"] = i

    top = rows[:TOP_N]
    outside = [r for r in top if not r["in_50"]]
    replacement_log = []
    if len(outside) < MIN_OUTSIDE_50:
        # 규칙 4: 기존 50과 겹치는 기업 중 시총 최하위부터 제거하고 차순위 외부 기업으로 교체
        rest = [r for r in rows[TOP_N:] if not r["in_50"]]
        while len(outside) < MIN_OUTSIDE_50 and rest:
            in50 = sorted([r for r in top if r["in_50"]], key=lambda r: r["market_cap"])
            if not in50:
                break
            drop = in50[0]
            add = rest.pop(0)
            top.remove(drop)
            top.append(add)
            replacement_log.append({"removed": drop["ticker"], "removed_rank": drop["mcap_rank"],
                                    "added": add["ticker"], "added_rank": add["mcap_rank"]})
            outside = [r for r in top if not r["in_50"]]

    top.sort(key=lambda r: (-r["market_cap"], r["ticker"]))
    for step, r in enumerate(top, 1):
        r["stage3_rank"] = step
        r["selection_step"] = ("규칙 1~5 통과 · 2026-12-16 시가총액 순위 %d위" % r["mcap_rank"]
                              if not any(x["added"] == r["ticker"] for x in replacement_log) else
                              "규칙 4 교체 편입(시총 순위 %d위)" % r["mcap_rank"])

    out = {
        "as_of": AS_OF,
        "as_of_note": "2026-12-16 미국장 마감 종가(직전 완료 거래일). 2026-12-17 종가는 사용하지 않음.",
        "design_sha": "00d63b135bb9ee0e3115f769b59b2205c3ca5703",
        "base_sha": "d83f3b566c7d65fda1ae6f03a0452bbf59a8c92c",
        "funnel": steps["steps"]["funnel"],
        "sic_rows_total": steps["steps"]["sic_rows_total"],
        "pool_size": len([r for r in steps["candidates"] if r["us_listed"] and not r["exclude_reasons"]]),
        "ranked": len(rows),
        "top_n": TOP_N,
        "top25": top,
        "top25_outside_50_count": len([r for r in top if not r["in_50"]]),
        "replacement_log": replacement_log,
        "near_cutoff": [{"rank": r["mcap_rank"], "ticker": r["ticker"],
                         "market_cap": r["market_cap"], "in_50": r["in_50"]}
                        for r in rows if TOP_N - 2 <= r["mcap_rank"] <= TOP_N + 4],
        "excluded_for_price": [UTZ_EVIDENCE],
        "manual_share_evidence": {k: v for k, v in MANUAL.items()},
        "existing_50_overlap": [r["ticker"] for r in top if r["in_50"]],
        "generated_at": steps["steps"].get("generated_at"),
    }
    json.dump(out, open(f"{RUN}/out/frozen_25.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump({k: v for k, v in out.items() if k != "top25"},
              open(f"{REPO}/docs/reviews/stage3_frozen_25.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    with open(f"{REPO}/docs/reviews/stage3_frozen_25.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    print(f"pool={out['pool_size']} ranked={out['ranked']} top25_outside50={out['top25_outside_50_count']} "
          f"replacements={len(replacement_log)}")
    for r in top:
        print(f"{r['stage3_rank']:2} {r['ticker']:7} {r['market_cap']/1e9:>8.2f}B rank={r['mcap_rank']:2} "
              f"SIC={r['sic']} in50={r['in_50']!s:5} shares={r['shares_basis'][:22]} {r['name'][:34]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
