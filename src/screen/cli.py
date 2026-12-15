"""Command line interface: one command replays A and B into table + JSON."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import config, edgar_source, replay, verify

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BUNDLE = ROOT / "data" / "bundle" / "hd_low_bundle.json"
DEFAULT_OUT = ROOT / "out"
DEFAULT_RAW = ROOT / "data" / "raw"
DEFAULT_PRICES = ROOT / "data" / "prices" / "prices_used.json"
DEFAULT_OUTCOME_DIR = ROOT / "data" / "outcomes"


def _cmd_bundle(args) -> int:
    edgar_source.identity()  # fail fast, before any request
    bundle = edgar_source.build_bundle(
        config.COMPANIES,
        since=args.since,
        bundle_path=Path(args.bundle),
        cache_dir=Path(args.cache) if args.cache else None,
        max_filings=args.max_filings,
    )
    n = sum(len(c["filings"]) for c in bundle["companies"].values())
    print(f"bundle written: {args.bundle} (companies={len(bundle['companies'])}, filings={n})")
    return 0


def _cmd_v2_facts(args) -> int:
    """v2 보조 지표(GP/A · Owner Earnings 구간)용 XBRL 사실만 추가 추출한다."""
    from . import v2_facts

    edgar_source.identity()  # fail fast: 네트워크 요청 전에 SEC 식별자 확인
    bundle_path = Path(args.bundle)
    bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    logicals = None
    if args.logicals:
        logicals = [s.strip() for s in args.logicals.split(",") if s.strip()]
        unknown = [s for s in logicals if s not in config.CONCEPTS]
        if unknown:
            print(f"알 수 없는 logical: {unknown} (config.CONCEPTS에 없음)", file=sys.stderr)
            return 2
    summary = v2_facts.extract_all(bundle, cache_dir=Path(args.cache), force=args.force,
                                  logicals=logicals)
    for accession, info in summary.items():
        print(f"  {accession} ({info['ticker']}): {info['tags']}")
    if args.no_merge:
        print("extracted only (--no-merge): bundle not rewritten")
        return 0
    v2_facts.merge_into_bundle(bundle, Path(args.cache))
    v2_facts.write_bundle(bundle, bundle_path)
    print(f"bundle updated additively: {bundle_path}")
    return 0


def _cmd_prices(args) -> int:
    from . import prices

    bundle = json.loads(Path(args.bundle).read_text(encoding="utf-8"))
    book = prices.build_price_book(
        bundle,
        book_path=Path(args.out),
        raw_dir=Path(args.raw_cache),
    )
    ok = sum(1 for sym in book["quotes"].values() for q in sym.values() if q.get("verified"))
    total = sum(len(sym) for sym in book["quotes"].values())
    print(f"price book written: {args.out}")
    print(f"cross-checked quotes: {ok}/{total} (verified), errors={len(book['fetch_errors'])}")
    for err in book["fetch_errors"]:
        print(f"  ! {err['symbol']} {err['source']}: {err['error']}", file=sys.stderr)
    return 0 if ok == total else 1


def _cmd_outcomes(args) -> int:
    from . import outcome

    bundle = json.loads(Path(args.bundle).read_text(encoding="utf-8"))
    payload = outcome.build_outcomes(bundle)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    combined = out_dir / "outcomes.json"
    combined.write_text(
        json.dumps({k: v for k, v in payload.items() if k != "documents"},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    for doc in payload["documents"]:
        (out_dir / f"{doc['symbol']}_{doc['as_of_label']}.json").write_text(
            json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    record_dir = Path(args.record_dir)
    record_dir.mkdir(parents=True, exist_ok=True)
    for symbol, record in payload["records"].items():
        (record_dir / f"{symbol}.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"outcome records: {combined} (+ {record_dir}/<SYMBOL>.json)")
    for symbol, record in payload["records"].items():
        v = record["verdict"]
        print(f"  {symbol}: B={v['quant_status_b']} → {v['quant_status_follow_up']} "
              f"(hypothesis {record['hypothesis']['result_code']})")
    return 0


def _cmd_replay(args) -> int:
    bundle_path = Path(args.bundle)
    if not bundle_path.exists():
        print(f"bundle not found: {bundle_path}\n먼저 `python -m screen.cli bundle`로 생성하세요.", file=sys.stderr)
        return 2
    bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    result = replay.build(
        bundle,
        with_outcomes=args.with_outcomes,
        outcome_dir=Path(args.outcome_dir) if args.outcome_dir else None,
        with_prices=not args.no_prices,
        price_book_path=Path(args.prices) if not args.no_prices else None,
        with_qualitative=not args.no_qualitative,
        with_follow_up=not args.no_follow_up,
    )
    paths = replay.write_outputs(result, Path(args.out))
    for key, value in paths.items():
        print(f"{key}: {value}")
    print()
    for c in result["comparison"]:
        print(f"{c['symbol']}: A={c['status_a']} B={c['status_b']} 전이={c['transition']}"
              + (f" | 정성={c['qualitative_status_b']}" if c.get("qualitative_status_b") else "")
              + (f" | FCF수익률={c['price_b']['fcf_yield_latest'] * 100:.2f}%"
                 if c.get("price_b") and c["price_b"].get("fcf_yield_latest") is not None else ""))
    if result.get("follow_up"):
        print()
        for symbol, record in result["follow_up"]["records"].items():
            v = record["verdict"]
            print(f"outcome {symbol}: B={v['quant_status_b']} → 후속={v['quant_status_follow_up']} "
                  f"({record['follow_up']['fiscal_period']}, 가설 {record['hypothesis']['result_code']})")
    return 0


def _cmd_verify(args) -> int:
    bundle = json.loads(Path(args.bundle).read_text(encoding="utf-8"))
    result = replay.build(bundle, log=lambda *_: None, with_follow_up=False)
    report = verify.cross_check(bundle, Path(args.raw), result)
    out = Path(args.out) / "cross_check.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {k: v for k, v in report.items() if k not in ("rows", "not_found_detail")}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"detail: {out}")
    return 0 if report["mismatched"] == 0 else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m screen.cli",
        description="HD·LOW 연차공시 재생 스크리너 (2단계: 가격·사후평가·사례카드)",
    )
    sub = p.add_subparsers(dest="command", required=True)

    b = sub.add_parser("bundle", help="SEC EDGAR에서 10-K 메타데이터·XBRL 사실을 받아 번들 생성")
    b.add_argument("--bundle", default=str(DEFAULT_BUNDLE))
    b.add_argument("--cache", default=str(DEFAULT_BUNDLE.parent / "raw_filings"))
    b.add_argument("--since", default="2022-06-01", help="이 날짜 이후 회계기간의 10-K만 수집")
    b.add_argument("--max-filings", type=int, default=3, help="기업당 최근 N개 10-K만 파싱")
    b.set_defaults(func=_cmd_bundle)

    v2 = sub.add_parser(
        "v2-facts",
        help="v2 보조 지표용 XBRL 사실(총이익·총자산·감가상각비)만 추가 추출해 번들에 덧붙임 (인터넷 필요)",
    )
    v2.add_argument("--bundle", default=str(DEFAULT_BUNDLE))
    v2.add_argument("--cache", default=str(DEFAULT_BUNDLE.parent / "raw_filings"))
    v2.add_argument("--force", action="store_true", help="캐시를 무시하고 다시 받는다")
    v2.add_argument("--logicals", default="",
                    help=("쉼표로 구분한 logical만 추가 추출한다(예: dividends_paid,share_repurchase). "
                          "비우면 v2 기본 태그 전체. 이미 있는 캐시 사실은 지우지 않고 덧붙인다"))
    v2.add_argument("--no-merge", action="store_true", help="캐시만 만들고 번들은 쓰지 않는다")
    v2.set_defaults(func=_cmd_v2_facts)

    pr = sub.add_parser("prices", help="관측일·회계연도 말 종가를 두 출처에서 받아 교차 검증 (인터넷 필요)")
    pr.add_argument("--bundle", default=str(DEFAULT_BUNDLE))
    pr.add_argument("--out", default=str(DEFAULT_PRICES))
    pr.add_argument("--raw-cache", default=str(ROOT / "data" / "prices" / "raw"))
    pr.set_defaults(func=_cmd_prices)

    oc = sub.add_parser("outcomes", help="B 고정 이후 다음 연차공시로 사후 평가 레코드 생성 (인터넷 불필요)")
    oc.add_argument("--bundle", default=str(DEFAULT_BUNDLE))
    oc.add_argument("--out", default=str(DEFAULT_OUT))
    oc.add_argument("--record-dir", default=str(DEFAULT_OUTCOME_DIR))
    oc.set_defaults(func=_cmd_outcomes)

    r = sub.add_parser("replay", help="번들만으로 A·B 재생 (인터넷 불필요)")
    r.add_argument("--bundle", default=str(DEFAULT_BUNDLE))
    r.add_argument("--out", default=str(DEFAULT_OUT))
    r.add_argument("--prices", default=str(DEFAULT_PRICES))
    r.add_argument("--no-prices", action="store_true", help="가격 컨텍스트를 붙이지 않는다")
    r.add_argument("--no-qualitative", action="store_true", help="뮤즈 정성 검토 필드를 붙이지 않는다")
    r.add_argument("--no-follow-up", action="store_true", help="사후 평가(outcome)를 계산하지 않는다")
    r.add_argument("--outcome-dir", default=str(DEFAULT_OUTCOME_DIR))
    r.add_argument("--with-outcomes", action="store_true",
                   help="data/outcomes/*.json 레코드를 문서에 붙인다(판정에는 영향 없음)")
    r.set_defaults(func=_cmd_replay)

    v = sub.add_parser("verify", help="번들 사실값을 SEC companyfacts 원본과 대조")
    v.add_argument("--bundle", default=str(DEFAULT_BUNDLE))
    v.add_argument("--raw", default=str(DEFAULT_RAW))
    v.add_argument("--out", default=str(DEFAULT_OUT))
    v.set_defaults(func=_cmd_verify)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
