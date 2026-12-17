#!/usr/bin/env python3
"""4-3 화면 증거용 로컬 FastAPI 서버 — PC/모바일 스크린샷을 이 서버로 찍는다.

두 가지 입력 모드가 있다(모두 **실제 엔진 코드 경로**를 그대로 탄다):

``--mode frozen``
    3단계 고정 입력 번들(2026-12-16 종가 스냅샷 · SEC companyfacts 캐시)을 오프라인 재생.
    실제 25종목 데이터로 ``가격 2026-12-16 16:00 ET (지연/종가)`` · ``기간 …`` ·
    ``제출 … (시각 미제공)`` 이 화면에 렌더된 모습을 찍는다.

``--mode fixture``
    상태별 표시를 한 화면에서 보기 위한 **가상 고정 입력**(TEST_FIXTURE)이다.
    ``가격 오래됨`` / ``가격 시각 미확인`` / ``공시 캐시 오래됨`` / ``계산 결과 오래됨``
    을 실제 코드가 계산하도록 입력(시각·api_status)만 바꿔 넣는다. 실제 시세·공시가 아니다.

실행
    python3 scripts/stage4_demo_server.py --mode fixture --host 127.0.0.1 --port 8011
    python3 scripts/stage4_demo_server.py --mode frozen --bundle /path/stage3-frozen-inputs-238ca5d --port 8011
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from stage4_frozen import Offline, force_as_of, frozen_as_of, frozen_tickers, materialize, prepare_workdir  # noqa: E402

# 상태별 가상 티커 이름(화면에서 상태가 바로 읽히게)
FIXTURE_TICKERS = ("FRESH", "OLDPX", "NOPX", "OLDFL", "STALEC")


def _iso(stamp: dt.datetime) -> str:
    return stamp.astimezone(dt.timezone.utc).isoformat(timespec="seconds")


def _last_friday_close(now: dt.datetime) -> dt.datetime:
    """가장 최근 완료 거래일(평일) 16:00 ET — 실제 코드의 거래일 규칙과 같은 계산."""
    from screener_v3 import freshness
    day = freshness.most_recent_completed_trading_day(now)
    et = dt.datetime.combine(day, dt.time(16, 0), dt.timezone(dt.timedelta(hours=-5)))
    return et.astimezone(dt.timezone.utc)


def build_fixture_bundle(ticker: str, now: dt.datetime) -> dict[str, Any]:
    """가상 고정 입력 번들 하나. 시각·api_status 만 상태에 맞게 바꾼다(점수 로직 불변)."""
    sys.path.insert(0, str(ROOT / "tests"))
    import v3_factories as F  # noqa: PLC0415

    close = _last_friday_close(now)
    bundle = F.company_bundle()
    bundle["ticker"] = ticker
    bundle["company_name"] = f"TEST_FIXTURE {ticker}"
    status = bundle["status"]
    price_as_of = _iso(close)
    observed = _iso(now)

    status["market_price"].update({"api_status": "ok", "observed_at": observed,
                                   "as_of": price_as_of, "is_delayed": True,
                                   "note": "TEST_FIXTURE — 가상 시세(실제 시세 아님)"})
    status["risk_free_10y"].update({"api_status": "ok", "observed_at": observed,
                                    "as_of": close.date().isoformat(),
                                    "quote_date": close.date().isoformat(), "is_delayed": True})
    status["sec_companyfacts"].update({"api_status": "cached", "observed_at": observed,
                                      "fetched_at": _iso(now - dt.timedelta(hours=4)),
                                      "error": None})
    bundle["market"].update({"price": 100.0, "price_currency": "USD",
                             "price_as_of": price_as_of, "price_is_delayed": True,
                             "risk_free_10y": 0.045, "risk_free_as_of": close.date().isoformat()})

    if ticker == "OLDPX":
        old = _iso(close - dt.timedelta(days=10))
        bundle["market"].update({"price_as_of": old, "price_quote_date": old[:10]})
        status["market_price"].update({"as_of": old, "quote_date": old[:10]})
    elif ticker == "NOPX":
        # 거래 시각이 아예 없는 입력 — 조회 시각으로 대체하면 안 되는 경우.
        bundle["market"].update({"price_as_of": None, "price_quote_date": None})
        status["market_price"].update({"as_of": None, "quote_date": None})
    elif ticker == "OLDFL":
        # companyfacts 7일 TTL 경과 후 재조회 실패(stale_cache) — 공시 항목에만 배지.
        status["sec_companyfacts"].update({"api_status": "stale_cache",
                                          "fetched_at": _iso(now - dt.timedelta(days=8)),
                                          "error": "TEST_FIXTURE: 재조회 실패(stale_cache)"})
    return bundle


def install_fixture_mode(now: dt.datetime | None = None) -> dict[str, Any]:
    """가상 입력 5종목을 서비스 계층에 물린다(점수·판정 로직은 건드리지 않는다)."""
    from screener_v3 import cache, config, data, freshness, math_engine, service, sources

    stamp = now or dt.datetime.now(dt.timezone.utc)
    bundles = {ticker: build_fixture_bundle(ticker, stamp) for ticker in FIXTURE_TICKERS}

    def build_company_data(ticker: str, *, refresh: bool = False, force_cache_only: bool = False,
                           include_market: bool = True, as_of: str | None = None) -> dict[str, Any]:
        symbol = (ticker or "").upper()
        if symbol == "STALEC":
            # 재계산이 실패하는 입력(원천 오류) — 서비스는 예전 캐시를 `계산 결과 오래됨`으로 돌려준다.
            failed = {"ticker": symbol, "cik": 999999, "company_name": "TEST_FIXTURE STALEC",
                      "status": {"sec_companyfacts": {"api_status": "error", "source": "TEST_FIXTURE",
                                                      "source_url": "test://fixture", "observed_at": _iso(stamp),
                                                      "fetched_at": None, "is_delayed": False,
                                                      "error": "TEST_FIXTURE: 원천 조회 실패"},
                                 "market_price": {"api_status": "skipped", "observed_at": _iso(stamp)},
                                 "risk_free_10y": {"api_status": "skipped", "observed_at": _iso(stamp)}},
                      "financials": {"years": [], "flows": {}, "instants": {}, "ttm": {}, "shares": {},
                                     "latest_bs": {"status": "unavailable", "as_of": None}},
                      "market": {}, "null_fields": ["financials.years"], "error": "TEST_FIXTURE"}
            return failed
        for key, bundle in bundles.items():
            if key == symbol:
                return json.loads(json.dumps(bundle))
        return bundles["FRESH"]

    data.build_company_data = build_company_data  # type: ignore[assignment]

    def summary_for(ticker: str, cik: int, *, as_of: str | None = None, **kwargs: Any) -> dict[str, Any]:
        # 가상 입력이므로 공시 목록(submissions)은 만들지 않는다 — 없는 값을 지어내지 않는다.
        return {"sources_endpoint": f"/api/sources/{ticker}", "as_of": as_of,
                "latest_10k": None, "latest_10q": None, "citation_count": None,
                "verified_count": None, "not_evaluable_count": None,
                "citations_status": "not_generated", "submissions_api_status": "skipped",
                "submissions_fetched_at": None, "submissions_observed_at": _iso(stamp),
                "submissions_ttl_seconds": config.TTL_SUBMISSIONS,
                "note": "TEST_FIXTURE — 가상 입력이라 SEC submissions 를 조회하지 않는다"}

    sources.summary_for = summary_for  # type: ignore[assignment]

    monkey_edgar(service)
    service.config.UNIVERSE_PRESET = FIXTURE_TICKERS  # type: ignore[assignment]

    # STALEC: 2일 전에 실제로 계산해 둔 결과를 캐시에 넣어 둔다(그 뒤 재계산만 실패).
    seed = math_engine.analyze(json.loads(json.dumps(bundles["FRESH"])))
    seed["ticker"] = "STALEC"
    seed["company_name"] = "TEST_FIXTURE STALEC"
    seed["generated_at"] = _iso(stamp - dt.timedelta(days=2))
    path = config.ANALYZE_CACHE_DIR / "analyze_STALEC.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(seed, ensure_ascii=False), encoding="utf-8")
    cache.analyze_cache._memory.clear()  # noqa: SLF001 - 방금 쓴 파일을 다시 읽게 한다

    return {"mode": "fixture", "tickers": list(FIXTURE_TICKERS),
            "now": _iso(stamp),
            "note": "TEST_FIXTURE — 가상 입력(실제 시세·공시 아님)"}


def monkey_edgar(service_module: Any) -> None:
    """가상 티커를 SEC 조회 없이 해석한다(테스트와 같은 방식)."""
    info = {ticker: {"cik": 900000 + idx, "title": f"TEST_FIXTURE {ticker}"}
            for idx, ticker in enumerate(FIXTURE_TICKERS)}
    service_module.edgar.resolve_ticker = (
        lambda ticker, refresh=False: (info.get(str(ticker).upper()),
                                       {"api_status": "cached", "source": "TEST_FIXTURE",
                                        "fetched_at": None, "observed_at": None}))
    service_module.edgar.load_ticker_index = (
        lambda refresh=False: (info, {"api_status": "cached", "source": "TEST_FIXTURE"}))


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="4단계 화면 증거용 서버")
    ap.add_argument("--mode", choices=("fixture", "frozen"), default="fixture")
    ap.add_argument("--bundle", help="frozen 모드에서 쓸 고정 입력 번들 디렉터리/zip")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8011)
    ap.add_argument("--cache-dir", help="SCREENER_CACHE_DIR (기본: out/stage4_demo_cache/<mode>)")
    args = ap.parse_args(argv[1:])

    cache_dir = Path(args.cache_dir) if args.cache_dir else ROOT / "out" / "stage4_demo_cache" / args.mode
    os.environ.setdefault("EDGAR_IDENTITY", "Investment Screener demo <demo@example.com>")

    info: dict[str, Any]
    if args.mode == "frozen":
        if not args.bundle:
            raise SystemExit("--mode frozen 에는 --bundle 이 필요하다")
        bundle, _tmp = materialize(args.bundle, cache_dir.parent)
        # 고정 입력은 <work>/cache/screener 로 복사하고, 엔진 캐시 루트를 그 아래로 맞춘다.
        prepare_workdir(bundle, cache_dir)
        os.environ["SCREENER_CACHE_DIR"] = str(cache_dir / "cache" / "screener")
        Offline(bundle).install()
        force_as_of(frozen_as_of(bundle))
        from screener_v3 import config, service
        tickers = frozen_tickers(bundle)
        service.config.UNIVERSE_PRESET = tuple(tickers)  # type: ignore[assignment]
        info = {"mode": "frozen", "tickers": tickers, "as_of": frozen_as_of(bundle),
                "bundle": str(bundle), "note": "3단계 고정 입력 오프라인 재생(네트워크 0)"}
    else:
        os.environ["SCREENER_CACHE_DIR"] = str(cache_dir)
        info = install_fixture_mode()

    from screener_v3 import config
    import uvicorn  # noqa: PLC0415
    from api_v3.app import app  # noqa: PLC0415

    print(json.dumps({"server": info, "cache_root": str(config.CACHE_ROOT),
                      "url": f"http://{args.host}:{args.port}/"}, ensure_ascii=False))
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
