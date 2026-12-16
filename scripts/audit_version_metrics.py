#!/usr/bin/env python3
"""버전별 50종목 스캔 + 종목별 상세 점수 추출 (수정 전/후 비교용).

사용 (특정 커밋에서 그 커밋의 코드로 50종목 수치를 뽑을 때):
    git worktree add /tmp/wt-7c96c54 7c96c54
    PYTHONPATH=/tmp/wt-7c96c54/src SCREENER_CACHE_DIR=/tmp/cache-7c96c54 \
        python /tmp/wt-7c96c54/scripts/audit_version_metrics.py --out before.json
    # companyfacts 캐시는 재사용(네트워크 최소화), analyze/screen 캐시는 버전 섞임을 막기 위해 분리한다.

service.analyze_ticker 를 50종목에 대해 호출해 스캔과 동일한 입력으로
verdict / moat(components.roic) 수준의 수치를 뽑는다. audit/v3_3_2_before_after_diff.*
가 이 스크립트로 7c96c54(수정 전)와 1e69d6a(수정 후)를 각각 돌린 결과다.
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from screener_v3 import config, service


def num(value):
    return value if isinstance(value, (int, float)) else None


def extract(analysis: dict) -> dict:
    verdict = analysis.get("verdict") or {}
    moat = analysis.get("moat") or {}
    components = moat.get("components") or {}
    roic = components.get("roic") or {}
    roic_raw = roic.get("raw_value") or {}
    metrics = analysis.get("metrics") or {}
    meta = analysis.get("meta") or {}
    return {
        "ticker": analysis.get("ticker"),
        "label": verdict.get("label"),
        "total_score": num(verdict.get("total_score")),
        "quality_score": num(verdict.get("quality_score")),
        "valuation_score": num(verdict.get("valuation_score")),
        "safety_margin": num(verdict.get("safety_margin")),
        "moat_score": num(moat.get("total_score")),
        "moat_max_score": num(moat.get("max_score")),
        "roic_score": num(roic.get("score")),
        "roic_max_score": num(roic.get("max_score")),
        "roic_stdev": num(roic_raw.get("stdev")),
        "roic_mean_moat": num(roic_raw.get("mean")),
        "roic_mean_metrics": num(metrics.get("roic_mean")),
        "coverage": num(verdict.get("coverage", moat.get("coverage"))),
        "coverage_ok": verdict.get("coverage_ok", moat.get("coverage_ok")),
        "min_coverage": num(verdict.get("min_coverage", moat.get("min_coverage"))),
        "low_coverage": verdict.get("low_coverage"),
        "reason_codes": verdict.get("reason_codes") or [],
        "warnings": verdict.get("warnings") or [],
        "price": num(metrics.get("price")),
        "as_of": meta.get("as_of"),
        "formula_version": analysis.get("formula_version"),
        "schema_version": analysis.get("schema_version"),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--tickers", nargs="*", default=None)
    args = ap.parse_args()

    tickers = [t.upper() for t in (args.tickers or config.UNIVERSE_PRESET)]

    def work(symbol):
        try:
            return symbol, service.analyze_ticker(symbol), None
        except Exception as exc:  # noqa: BLE001
            return symbol, None, {
                "ticker": symbol,
                "error": f"{type(exc).__name__}: {exc}",
                "trace": traceback.format_exc(limit=2),
            }

    rows, failures = [], []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for symbol, analysis, failure in pool.map(work, tickers):
            if analysis is None:
                failures.append(failure)
                print(f"FAIL {symbol}: {failure['error']}", file=sys.stderr)
            else:
                rows.append(extract(analysis))
                print(f"ok {symbol}", file=sys.stderr)

    order = {t: i for i, t in enumerate(tickers)}
    rows.sort(key=lambda r: order.get(r["ticker"], 999))

    payload = {
        "extracted_at": __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc).isoformat(timespec="seconds"),
        "code_root": str(Path(config.ROOT)),
        "formula_version": config.FORMULA_VERSION,
        "schema_version": config.SCHEMA_VERSION,
        "rule_versions": {
            "formula": config.FORMULA_VERSION,
            "rule": getattr(config, "RULE_VERSION", None),
            "data": getattr(config, "DATA_VERSION", None),
        },
        "universe": tickers,
        "scanned": len(rows),
        "failed": failures,
        "label_summary": dict(collections.Counter(r["label"] for r in rows)),
        "rows": rows,
    }
    Path(args.out).expanduser().parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"saved {args.out} scanned={len(rows)} failed={len(failures)} "
          f"labels={payload['label_summary']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
