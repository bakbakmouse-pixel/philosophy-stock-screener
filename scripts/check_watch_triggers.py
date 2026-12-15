"""조건 발화 워치 CLI — Journal 종목(또는 요청 티커)만 싸게 확인한다 (계약 §17).

실행
----
    export PYTHONPATH=src
    python scripts/check_watch_triggers.py                      # Journal 저장 종목 전체
    python scripts/check_watch_triggers.py --tickers HD,LOW      # 특정 티커
    python scripts/check_watch_triggers.py --price-threshold 0.03 --force-drift
    python scripts/check_watch_triggers.py --json out/v3_2_watch.json

하는 일
------
1. SEC submissions 캐시(6시간)로 저장 시점 이후 새 10-K/10-Q 가 있는지 (`NEW_FILING`)
2. Yahoo 공개 시세(TTL 10분)로 판정 시점 가격 대비 변동률이 임계치를 넘었는지 (`PRICE_MOVE`)
3. 새 공시·가격 변동이 감지된 종목만 현재 분석과 ``drift_check`` 대조 (`DRIFT_STATUS_CHANGE`)

발화한 종목은 ``recommended_action = "REANALYZE"`` 이다. 발화가 없으면 ``NONE``.

종료 코드(스케줄러 연동용)
--------------------------
0 = 발화 있음(재분석 필요) · 3 = 발화 없음 · 2 = 실행 오류
``--always-zero`` 를 주면 결과와 무관하게 0 으로 끝난다.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from screener_v3 import watch  # noqa: E402

EXIT_TRIGGERED = 0
EXIT_ERROR = 2
EXIT_NOTHING = 3


def _print_table(result: dict) -> None:
    items = result.get("items") or []
    if not items:
        print("워치 대상이 없습니다 — Journal 에 저장된 판정이 없고 --tickers 도 주지 않았습니다.")
        return
    width = max((len(item["ticker"]) for item in items), default=6)
    print(f"{'TICKER'.ljust(width)}  {'ACTION':9}  {'TRIGGERS':28}  REASON")
    for item in items:
        codes = ",".join(item["trigger_codes"]) or "-"
        reason = (item["reasons"] or [""])[0]
        print(f"{item['ticker'].ljust(width)}  {item['recommended_action']:9}  {codes:28}  {reason}")
        for check in item["checks"].values():
            if check["status"] in {"unknown", "skipped", "not_applicable"}:
                print(f"{'':{width}}  {'':9}  {'[' + check['code'] + ']':28}  "
                      f"{check['status']}: {check['reason']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="조건 발화 워치 (v3.2 계약 §17)")
    parser.add_argument("--tickers", default=None,
                        help="쉼표로 구분한 티커 목록(없으면 Journal 저장 종목 전체)")
    parser.add_argument("--price-threshold", type=float, default=None,
                        help="가격 변동 임계치 비율 (기본 0.05 = ±5%%)")
    parser.add_argument("--force-drift", action="store_true",
                        help="새 공시·가격 변동이 없어도 전 종목 drift_check 대조")
    parser.add_argument("--json", dest="json_path", default=None,
                        help="결과 JSON 을 남길 경로(예: out/v3_2_watch.json)")
    parser.add_argument("--always-zero", action="store_true",
                        help="결과와 무관하게 종료 코드 0")
    args = parser.parse_args(argv)

    tickers = ([t.strip() for t in args.tickers.split(",") if t.strip()]
               if args.tickers else None)
    try:
        result = watch.check_watch(tickers=tickers, price_threshold=args.price_threshold,
                                   force_drift=args.force_drift)
    except Exception as exc:  # noqa: BLE001 - CLI 는 어떤 실패도 코드로 알린다
        print(f"[ERROR] 워치 실행 실패: {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_ERROR

    _print_table(result)
    summary = result["summary"]
    print(f"\n확인 {summary['checked']}종목 · 발화 {summary['triggered']}종목 "
          f"({', '.join(f'{k}={v}' for k, v in summary['by_code'].items())}) · "
          f"임계치 ±{result['price_threshold']:.2%} · drift {result['drift_check_mode']}")

    if args.json_path:
        path = Path(args.json_path)
        if not path.is_absolute():
            path = ROOT / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"결과 JSON: {path}")

    if args.always_zero:
        return 0
    return EXIT_TRIGGERED if summary["triggered"] else EXIT_NOTHING


if __name__ == "__main__":
    raise SystemExit(main())
