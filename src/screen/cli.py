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
    )
    paths = replay.write_outputs(result, Path(args.out))
    for key, value in paths.items():
        print(f"{key}: {value}")
    print()
    for c in result["comparison"]:
        print(f"{c['symbol']}: A={c['status_a']} B={c['status_b']} 전이={c['transition']}")
    return 0


def _cmd_verify(args) -> int:
    bundle = json.loads(Path(args.bundle).read_text(encoding="utf-8"))
    result = replay.build(bundle, log=lambda *_: None)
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
        description="HD·LOW 연차공시 재생 스크리너 (1단계)",
    )
    sub = p.add_subparsers(dest="command", required=True)

    b = sub.add_parser("bundle", help="SEC EDGAR에서 10-K 메타데이터·XBRL 사실을 받아 번들 생성")
    b.add_argument("--bundle", default=str(DEFAULT_BUNDLE))
    b.add_argument("--cache", default=str(DEFAULT_BUNDLE.parent / "raw_filings"))
    b.add_argument("--since", default="2022-06-01", help="이 날짜 이후 회계기간의 10-K만 수집")
    b.add_argument("--max-filings", type=int, default=3, help="기업당 최근 N개 10-K만 파싱")
    b.set_defaults(func=_cmd_bundle)

    r = sub.add_parser("replay", help="번들만으로 A·B 재생 (인터넷 불필요)")
    r.add_argument("--bundle", default=str(DEFAULT_BUNDLE))
    r.add_argument("--out", default=str(DEFAULT_OUT))
    r.add_argument("--outcome-dir", default=str(ROOT / "data" / "outcomes"))
    r.add_argument("--with-outcomes", action="store_true", help="후속 실적 outcome 레코드를 함께 읽는다")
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
