#!/usr/bin/env python3
"""유니버스 배치 스캔 CLI — 캐시 생성 + 콘솔 표 + JSON 저장.

사용
----
    export PYTHONPATH=src
    python scripts/run_batch_screen.py                      # 프리셋 50종목 스캔, 상위 20
    python scripts/run_batch_screen.py --limit 30 --sort safety_margin
    python scripts/run_batch_screen.py --tickers AAPL MSFT COST --refresh
    python scripts/run_batch_screen.py --out out/v3_screen.json

이 스크립트가 만드는 캐시는 `data/v3/cache/` 에 남아 API 가 즉시 응답한다.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from screener_v3 import config, service  # noqa: E402


def _fmt(value, digits: int = 2, pct: bool = False) -> str:
    if value is None:
        return "null"
    if pct:
        return f"{value * 100:.{digits}f}%"
    if isinstance(value, float):
        return f"{value:,.{digits}f}"
    return str(value)


def _fmt_money(value) -> str:
    if value is None:
        return "null"
    if abs(value) >= 1e9:
        return f"{value / 1e9:,.1f}B"
    return f"{value / 1e6:,.0f}M"


def print_table(items: list[dict], title: str) -> None:
    print(f"\n{title}")
    header = (f"{'#':>2} {'Ticker':<6} {'Verdict':<7} {'Total':>6} {'Quality':>7} {'Margin':>8} "
              f"{'ROIC':>7} {'OPM':>7} {'OEyield':>8} {'Price':>10}")
    print(header)
    print("-" * len(header))
    rank = 0
    for row in items:
        placement = "-"
        if row["total_score"] is not None:
            rank += 1
            placement = str(rank)
        print(f"{placement:>2} {row['ticker']:<6} {str(row['label'] or 'null'):<7} "
              f"{_fmt(row['total_score'], 1):>6} {_fmt(row['quality_score'], 1):>7} "
              f"{_fmt(row['safety_margin'], 1, pct=True):>8} {_fmt(row['roic_mean'], 1, pct=True):>7} "
              f"{_fmt(row['opm_mean'], 1, pct=True):>7} {_fmt(row['owner_earnings_yield'], 2, pct=True):>8} "
              f"{_fmt(row['price'], 2):>10}")


def main() -> int:
    parser = argparse.ArgumentParser(description="v3 버핏 스크리너 배치 스캔")
    parser.add_argument("--limit", type=int, default=20, help="출력할 상위 종목 수 (기본 20)")
    parser.add_argument("--sort", default="score",
                        choices=sorted(service.SORT_KEYS), help="정렬 기준 (기본 score)")
    parser.add_argument("--tickers", nargs="*", default=None, help="프리셋 대신 지정 티커")
    parser.add_argument("--refresh", action="store_true", help="캐시 무시하고 원천 재조회")
    parser.add_argument("--out", default=None, help="결과 JSON 저장 경로")
    parser.add_argument("--json", action="store_true", help="표 대신 JSON 만 출력")
    parser.add_argument("--workers", type=int, default=4, help="동시 조회 수 (SEC 초당 8요청 준수)")
    args = parser.parse_args()

    result = service.screen_universe(
        limit=args.limit, sort=args.sort, refresh=args.refresh,
        tickers=args.tickers, max_workers=args.workers,
    )

    if args.out:
        path = Path(args.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"saved: {path}")

    if args.json:
        print(json.dumps({k: result[k] for k in ("generated_at", "scanned", "items")},
                         ensure_ascii=False, indent=2))
        return 0

    print(f"generated_at={result['generated_at']}  scanned={result['scanned']}  "
          f"failed={len(result['failed'])}  cached={result['cached']}")
    print_table(result["items"], f"Top {len(result['items'])} by {args.sort}")
    if result["failed"]:
        print("\n실패/제외:")
        for failure in result["failed"]:
            print(f"  - {failure['ticker']}: {failure['code']} {failure['message']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
