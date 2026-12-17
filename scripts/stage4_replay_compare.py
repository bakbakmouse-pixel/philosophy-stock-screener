#!/usr/bin/env python3
"""4-3 — 고정 입력(3단계 25종목) 재실행으로 **수정 전 vs 수정 후 점수·판정·DCF 완전 동일** 검증.

네트워크를 쓰지 않는다(번들 기록만). 엔진 소스는 지정한 트리의 `src/` 를 그대로 import 한다.

실행
    # 수정 전(d83f3b5) 트리로 실행
    python3 scripts/stage4_replay_compare.py \
        --bundle /path/stage3-frozen-inputs-238ca5d \
        --src /path/repo_before/src --out /tmp/before.json

    # 수정 후(stage4/freshness-timestamps) 트리로 실행 + 비교
    python3 scripts/stage4_replay_compare.py \
        --bundle /path/stage3-frozen-inputs-238ca5d \
        --src src --out out/stage4_after_scores.json \
        --baseline /tmp/before.json --md docs/reviews/stage4_before_after.md

비교 대상(점수·판정·DCF)만 뽑아 비교하며, 실행 시각(observed_at·generated_at·freshness 등)은 뺀다.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from stage4_frozen import (Offline, force_as_of, frozen_as_of, frozen_tickers,  # noqa: E402
                           inputs_preserved, materialize, prepare_workdir, resolve_workdir)

ROOT = Path(__file__).resolve().parents[1]

# 점수·판정·DCF — 표시 변경으로 **절대 바뀌면 안 되는** 값만 고른다.
SCORE_KEYS = (
    "label", "total_score", "quality_score", "valuation_score", "safety_margin",
    "reason_codes", "warnings", "hold_category", "hold_category_label",
    "missing_core_inputs", "core_input_coverage",
)


def analyse_all(src: Path, bundle: Path, work: Path) -> dict[str, Any]:
    """고정 입력으로 25종목 analyze + 유니버스 스캔 결과를 만든다."""
    src = src.resolve()
    if not (src / "screener_v3").is_dir():
        raise SystemExit(f"엔진 src 경로가 아님: {src}")
    os.environ["SCREENER_CACHE_DIR"] = str(work / "cache" / "screener")
    os.environ.setdefault("EDGAR_IDENTITY", "Investment Screener test <noreply@example.com>")
    sys.path.insert(0, str(src))

    from screener_v3 import config, service  # noqa: E402
    try:  # 4단계 이전 트리에는 freshness 모듈이 없다(그 자체가 비교 대상).
        from screener_v3 import freshness as freshness_module
    except Exception:  # noqa: BLE001
        freshness_module = None

    tickers = frozen_tickers(bundle)
    per_ticker: dict[str, Any] = {}
    for ticker in tickers:
        try:
            analysis = service.analyze_ticker(ticker, refresh=True)
        except Exception as exc:  # noqa: BLE001 - 실패도 그대로 남긴다
            per_ticker[ticker] = {"error": f"{type(exc).__name__}: {exc}"}
            continue
        verdict = analysis.get("verdict") or {}
        dcf = (analysis.get("valuation") or {}).get("dcf") or {}
        per_ticker[ticker] = {
            "label": verdict.get("label"),
            "total_score": verdict.get("total_score"),
            "quality_score": verdict.get("quality_score"),
            "valuation_score": verdict.get("valuation_score"),
            "safety_margin": verdict.get("safety_margin"),
            "reason_codes": verdict.get("reason_codes"),
            "warnings": verdict.get("warnings"),
            "hold_category": verdict.get("hold_category"),
            "hold_category_label": verdict.get("hold_category_label"),
            "missing_core_inputs": verdict.get("missing_core_inputs"),
            "core_input_coverage": (verdict.get("core_inputs") or {}).get("coverage"),
            "gate_status": (analysis.get("gate") or {}).get("status"),
            "moat_total": (analysis.get("moat") or {}).get("total_score"),
            "moat_components": {k: (v or {}).get("score")
                                for k, v in ((analysis.get("moat") or {}).get("components") or {}).items()},
            "dcf_status": dcf.get("status"),
            "dcf_intrinsic": dcf.get("intrinsic_value_per_share"),
            "dcf_safety_margin": dcf.get("safety_margin"),
            "market_cap": (analysis.get("metrics") or {}).get("market_cap"),
            "price": (analysis.get("metrics") or {}).get("price"),
            "ev_over_ebit": (analysis.get("metrics") or {}).get("ev_over_ebit"),
            "owner_earnings_yield": (analysis.get("metrics") or {}).get("owner_earnings_yield"),
            "roic_mean": (analysis.get("metrics") or {}).get("roic_mean"),
            "roe_mean": (analysis.get("metrics") or {}).get("roe_mean"),
            # 4단계 확인용(비교에서는 제외) — 새 표시 블록이 실제로 붙었는지.
            "freshness_keys": sorted((analysis.get("freshness") or {}).keys()),
            "price_trade_display": ((analysis.get("freshness") or {}).get("price") or {}).get("trade_display"),
            "compute_display": ((analysis.get("freshness") or {}).get("compute") or {}).get("display"),
            "filing_text": [i.get("source_display")
                            for i in ((analysis.get("freshness") or {}).get("filings") or {}).get("items") or []],
        }

    screen = service.screen_universe(tickers=tickers, limit=len(tickers), sort="score", refresh=True)
    rows = [{k: row.get(k) for k in ("ticker", "label", "total_score", "quality_score",
                                     "valuation_score", "safety_margin", "reason_codes",
                                     "price", "market_cap")}
            for row in screen.get("items") or []]
    return {
        "src": str(src),
        "tickers": tickers,
        "analyze": per_ticker,
        "fixtures": analyse_fixtures(src),
        "screen_rows": rows,
        "screen_generated_at": screen.get("generated_at"),
        "freshness_schema": getattr(freshness_module, "FRESHNESS_SCHEMA", None),
        "formula_version": config.FORMULA_VERSION,
        "schema_version": config.SCHEMA_VERSION,
    }


def analyse_fixtures(src: Path) -> dict[str, Any]:
    """가상 고정 입력(TEST_FIXTURE)으로 점수·판정·DCF 가 실제로 채워지는 경우까지 비교한다.

    3단계 25종목은 1986 OE 근거가 없어 valuation·DCF 가 N/A 이므로, 점수가 끝까지 계산되는
    고정 입력 변형을 따로 돌려 수정 전후 출력이 같은지 확인한다(숫자는 전부 가상).
    """
    sys.path.insert(0, str(ROOT / "tests"))
    import v3_factories as F  # noqa: PLC0415 - 경로가 런타임에 정해진다

    from screener_v3 import math_engine  # noqa: PLC0415

    variants: dict[str, dict[str, Any]] = {
        "default_10y": {},
        "short_5y": {"years_list": F.years(5)},
        "no_price": {"price": None},
        "no_market_cap": {"shares_used": None},
        "risk_free_missing": {"risk_free": None},
    }
    out: dict[str, Any] = {}
    for name, kwargs in variants.items():
        bundle = F.company_bundle(**kwargs)
        if name == "risk_free_missing":
            bundle["market"]["risk_free_10y"] = None
            bundle["status"]["risk_free_10y"]["value"] = None
        analysis = math_engine.analyze(bundle)
        verdict = analysis.get("verdict") or {}
        val = analysis.get("valuation") or {}
        dcf = val.get("dcf") or {}
        out[name] = {
            "label": verdict.get("label"),
            "total_score": verdict.get("total_score"),
            "quality_score": verdict.get("quality_score"),
            "valuation_score": verdict.get("valuation_score"),
            "safety_margin": verdict.get("safety_margin"),
            "reason_codes": verdict.get("reason_codes"),
            "gate_status": (analysis.get("gate") or {}).get("status"),
            "moat_components": {k: (v or {}).get("score")
                                for k, v in ((analysis.get("moat") or {}).get("components") or {}).items()},
            "dcf_status": dcf.get("status"),
            "dcf_intrinsic": dcf.get("intrinsic_value_per_share"),
            "dcf_safety_margin": dcf.get("safety_margin"),
            "ev_over_ebit": (analysis.get("metrics") or {}).get("ev_over_ebit"),
            "owner_earnings_yield": (analysis.get("metrics") or {}).get("owner_earnings_yield"),
            "roic_mean": (analysis.get("metrics") or {}).get("roic_mean"),
        }
    return out


def compare(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """점수·판정·DCF 필드만 1:1 비교한다."""
    diffs: list[dict[str, Any]] = []
    checked = 0
    fixture_diffs: list[dict[str, Any]] = []
    for name, base in (before.get("fixtures") or {}).items():
        now = (after.get("fixtures") or {}).get(name)
        if now is None:
            fixture_diffs.append({"variant": name, "field": "*", "before": "있음", "after": "없음"})
            continue
        for key, value in base.items():
            checked += 1
            if value != now.get(key):
                fixture_diffs.append({"variant": name, "field": key,
                                      "before": value, "after": now.get(key)})
    for ticker, base in (before.get("analyze") or {}).items():
        now = (after.get("analyze") or {}).get(ticker)
        if now is None:
            diffs.append({"ticker": ticker, "field": "*", "before": "있음", "after": "없음"})
            continue
        for key in base:
            if key not in SCORE_KEYS and key not in (
                    "gate_status", "moat_total", "moat_components", "dcf_status",
                    "dcf_intrinsic", "dcf_safety_margin", "market_cap", "price",
                    "ev_over_ebit", "owner_earnings_yield", "roic_mean", "roe_mean"):
                continue
            checked += 1
            if base.get(key) != now.get(key):
                diffs.append({"ticker": ticker, "field": key,
                              "before": base.get(key), "after": now.get(key)})
    screen_diffs: list[dict[str, Any]] = []
    for row_b, row_a in zip(before.get("screen_rows") or [], after.get("screen_rows") or []):
        if row_b != row_a:
            screen_diffs.append({"before": row_b, "after": row_a})
    if len(before.get("screen_rows") or []) != len(after.get("screen_rows") or []):
        screen_diffs.append({"before": len(before.get("screen_rows") or []),
                             "after": len(after.get("screen_rows") or []),
                             "field": "screen_rows_count"})
    return {
        "tickers": len(before.get("analyze") or {}),
        "fields_checked": checked,
        "analyze_diffs": diffs,
        "screen_diffs": screen_diffs,
        "fixture_diffs": fixture_diffs,
        "identical": not diffs and not screen_diffs and not fixture_diffs,
    }


def write_md(result: dict[str, Any], out: Path, before: dict[str, Any], after: dict[str, Any]) -> None:
    lines = [
        "# 4-3 수정 전후 점수·판정 동일성 (고정 입력 재실행)",
        "",
        f"- 수정 전 엔진: `{before.get('src')}` (기준 SHA `d83f3b566c7d65fda1ae6f03a0452bbf59a8c92c`)",
        f"- 수정 후 엔진: `{after.get('src')}`",
        f"- 대상: 3단계 고정 입력 번들의 {result['tickers']}종목 (2026-12-16 종가 스냅샷 · 네트워크 0)",
        f"- 비교 필드: {result['fields_checked']}개 값(라벨·총점·질/밸류 점수·안전마진·게이트·해자 구성점수·"
        "DCF 내재가치·DCF 안전마진·시총·가격·EV/EBIT·OE 수익률·ROIC·ROE·사유/경고 코드)",
        f"- 결과: **{'완전 동일' if result['identical'] else '차이 있음'}**"
        f" (analyze 차이 {len(result['analyze_diffs'])}건 · 스캔 순위 차이 {len(result['screen_diffs'])}건 · "
        f"가상 고정 입력 차이 {len(result['fixture_diffs'])}건)",
        "",
        "| 티커 | 라벨 | 총점 | 안전마진 | DCF 상태 |",
        "|---|---|---|---|---|",
    ]
    for ticker, row in (after.get("analyze") or {}).items():
        if row.get("error"):
            lines.append(f"| {ticker} | (실패) {row['error'][:40]} | - | - | - |")
            continue
        lines.append(f"| {ticker} | {row.get('label')} | {row.get('total_score')} | "
                     f"{row.get('safety_margin')} | {row.get('dcf_status')} |")
    if result["analyze_diffs"]:
        lines += ["", "## 차이", "```json",
                  json.dumps(result["analyze_diffs"], ensure_ascii=False, indent=1), "```"]
    fixtures = after.get("fixtures") or {}
    if fixtures:
        lines += ["", "## 가상 고정 입력(TEST_FIXTURE) — 점수·DCF 가 끝까지 채워지는 경우", "",
                  "| 변형 | 라벨 | 총점 | 안전마진 | DCF 상태 |", "|---|---|---|---|---|"]
        for name, row in fixtures.items():
            lines.append(f"| {name} | {row.get('label')} | {row.get('total_score')} | "
                         f"{row.get('safety_margin')} | {row.get('dcf_status')} |")
        if result["fixture_diffs"]:
            lines += ["", "### 가상 입력 차이", "```json",
                      json.dumps(result["fixture_diffs"], ensure_ascii=False, indent=1), "```"]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="4단계 고정 입력 재실행 + 수정 전후 비교")
    ap.add_argument("--bundle", help="고정 입력 번들 디렉터리 또는 zip")
    ap.add_argument("--src", default=str(ROOT / "src"), help="엔진 src 경로(기본: 이 저장소)")
    ap.add_argument("--out", required=True, type=Path, help="결과 JSON 경로")
    ap.add_argument("--baseline", type=Path, help="비교할 수정 전 결과 JSON")
    ap.add_argument("--md", type=Path, help="비교 결과 마크다운 경로")
    ap.add_argument("--workdir", type=Path, help="실행 디렉터리(기본: out/ 내 임시)")
    args = ap.parse_args(argv[1:])

    if args.bundle:
        src_path = Path(args.src).resolve()
        if not (src_path / "screener_v3").is_dir():
            raise SystemExit(f"엔진 src 경로가 아님: {src_path}")
        sys.path.insert(0, str(src_path))   # Offline.install() 이 엔진 모듈을 패치하므로 먼저 넣는다.
        with tempfile.TemporaryDirectory(prefix="stage4_replay_", dir=str(ROOT)) as tmp:
            tmp_path = Path(tmp)
            work = resolve_workdir(tmp_path, args.workdir)   # 번들 푼 폴더와 분리
            bundle, _ = materialize(args.bundle, tmp_path)
            prepare_workdir(bundle, work)
            # 엔진 config 는 import 시점에 캐시 루트를 고정하므로 **먼저** 환경변수를 넣는다.
            os.environ["SCREENER_CACHE_DIR"] = str(work / "cache" / "screener")
            Offline(bundle).install()
            force_as_of(frozen_as_of(bundle))
            data = analyse_all(Path(args.src), bundle, work)
            Ok = [(t, r.get("label"), r.get("total_score")) for t, r in data["analyze"].items()]
            print(f"analyze: {len(Ok)}종목 · 예: {Ok[:3]}")
            print(f"고정 입력 보존: {inputs_preserved(bundle)} ({bundle})")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"저장: {args.out}")

    if args.baseline:
        before = json.loads(args.baseline.read_text(encoding="utf-8"))
        after = json.loads(args.out.read_text(encoding="utf-8"))
        result = compare(before, after)
        print(json.dumps({k: result[k] for k in ("tickers", "fields_checked", "identical")},
                         ensure_ascii=False))
        print(f"analyze 차이 {len(result['analyze_diffs'])}건 · screen 차이 {len(result['screen_diffs'])}건")
        if args.md:
            write_md(result, args.md, before, after)
            print(f"보고서: {args.md}")
        return 0 if result["identical"] else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
