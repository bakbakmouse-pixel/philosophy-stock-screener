#!/usr/bin/env python3
"""4단계 보수 — 거래소 달력 대조표(공식 NYSE Group 일정 ↔ exchange_calendars XNYS).

공식 일정: NYSE Group 「2024, 2025 and 2026 Holiday and Early Closings Calendar」
(2023-11-10 보도자료, ir.theice.com) + 2025-01-09 임시 휴장 보도자료(2024-12-30).
달력: exchange_calendars 4.11.1 XNYS (Apache-2.0) — `freshness.session_info()` 를 그대로 쓴다.

실행
    python3 scripts/stage4_calendar_audit.py            # 표를 화면에 출력
    python3 scripts/stage4_calendar_audit.py --out docs/reviews/stage4_calendar_audit.md
    python3 scripts/stage4_calendar_audit.py --check    # 불일치가 있으면 종료코드 1
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from screener_v3 import freshness  # noqa: E402

OFFICIAL_HOLIDAYS = {
    2024: ["2024-01-01", "2024-01-15", "2024-02-19", "2024-03-29", "2024-05-27",
           "2024-06-19", "2024-07-04", "2024-09-02", "2024-11-28", "2024-12-25"],
    2025: ["2025-01-01", "2025-01-20", "2025-02-17", "2025-04-18", "2025-05-26",
           "2025-06-19", "2025-07-04", "2025-09-01", "2025-11-27", "2025-12-25"],
    2026: ["2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25",
           "2026-06-19", "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25"],
}
OFFICIAL_HOLIDAY_NAMES = {
    "01-01": "New Year's Day", "01-15": "Martin Luther King, Jr. Day",
    "01-19": "Martin Luther King, Jr. Day", "01-20": "Martin Luther King, Jr. Day",
    "02-16": "Washington's Birthday", "02-17": "Washington's Birthday",
    "02-19": "Washington's Birthday", "03-29": "Good Friday", "04-03": "Good Friday",
    "04-18": "Good Friday", "05-25": "Memorial Day", "05-26": "Memorial Day",
    "05-27": "Memorial Day", "06-19": "Juneteenth National Independence Day",
    "07-03": "Independence Day observed", "07-04": "Independence Day",
    "09-01": "Labor Day", "09-02": "Labor Day", "09-07": "Labor Day",
    "11-26": "Thanksgiving Day", "11-27": "Thanksgiving Day", "11-28": "Thanksgiving Day",
    "12-25": "Christmas Day",
}
OFFICIAL_EARLY_CLOSES = {
    "2024-07-03": "Independence Day 전날",
    "2024-11-29": "추수감사절 다음날",
    "2024-12-24": "크리스마스 이브",
    "2025-07-03": "Independence Day 전날",
    "2025-11-28": "추수감사절 다음날",
    "2025-12-24": "크리스마스 이브",
    "2026-11-27": "추수감사절 다음날",
    "2026-12-24": "크리스마스 이브",
}
AD_HOC_CLOSURES = {"2025-01-09": "카터 전 대통령 국가추도일(2024-12-30 별도 보도자료)"}


def library_view(years: tuple[int, ...]) -> tuple[set[str], set[str], set[str]]:
    holidays, early, sessions = set(), set(), set()
    for year in years:
        day = dt.date(year, 1, 1)
        while day.year == year:
            info = freshness.session_info(day)
            if day.weekday() >= 5:                 # 주말은 휴장일 목록과 비교하지 않는다
                day += dt.timedelta(days=1)
                continue
            if info["status"] == freshness.CALENDAR_HOLIDAY:
                holidays.add(day.isoformat())
            elif info["status"] == freshness.CALENDAR_SESSION:
                sessions.add(day.isoformat())
                if info["early_close"]:
                    early.add(day.isoformat())
            day += dt.timedelta(days=1)
    return holidays, early, sessions


def build_report() -> tuple[str, bool]:
    years = (2024, 2025, 2026)
    holidays, early, sessions = library_view(years)
    official = {day for days in OFFICIAL_HOLIDAYS.values() for day in days}
    missing = sorted(official - holidays)             # 공식 휴장인데 달력이 거래일로 보는 날
    extra = sorted(holidays - official)               # 달력이 추가로 쉬는 날
    early_missing = sorted(set(OFFICIAL_EARLY_CLOSES) - early)
    early_extra = sorted(early - set(OFFICIAL_EARLY_CLOSES))
    ok = (not missing and not early_missing
          and set(extra).issubset(set(AD_HOC_CLOSURES)) and not early_extra)

    lines = [
        "# 거래소 달력 대조표 (공식 NYSE Group 일정 ↔ exchange_calendars 4.11.1 XNYS)",
        "",
        "| 항목 | 값 |",
        "|---|---|",
        f"| 달력 원천 | `{freshness.CALENDAR_SOURCE}` |",
        f"| 라이선스 | {freshness.CALENDAR_LICENSE} (배포본 LICENSE 파일 기준) |",
        f"| 적용 거래소 | {freshness.CALENDAR_MARKET} — NYSE·NYSE American·NYSE Arca·Nasdaq 계열 미국 주식 거래소 |",
        f"| 대조 공식 자료 | NYSE Group 「2024, 2025 and 2026 Holiday and Early Closings Calendar」 (2023-11-10, ir.theice.com) · 2025-01-09 임시 휴장 보도자료(2024-12-30) |",
        f"| 대조 일자 | {freshness.now_dt().astimezone(freshness.KST).strftime('%Y-%m-%d %H:%M')} KST |",
        f"| 결과 | **{'일치' if ok else '불일치 있음'}** (공식 휴장 누락 {len(missing)} · 조기폐장 누락 {len(early_missing)} · 추가 휴장 {len(extra)}) |",
        "",
        "## 1. 휴장일 (2024~2026, 평일만)",
        "",
        "| 날짜 | 요일 | 공식 명칭 | 달력 판정 |",
        "|---|---|---|---|",
    ]
    for year in years:
        for day in OFFICIAL_HOLIDAYS[year]:
            date = dt.date.fromisoformat(day)
            verdict = "휴장" if day in holidays else "**거래일(불일치)**"
            name = OFFICIAL_HOLIDAY_NAMES.get(day[5:], "")
            lines.append(f"| {day} | {date.strftime('%a')} | {name} | {verdict} |")
    lines += ["", "## 2. 조기폐장일 (13:00 ET 마감)", "",
              "| 날짜 | 요일 | 사유 | 공식 | 달력 판정 | 마감 시각 |",
              "|---|---|---|---|---|---|"]
    for day, reason in OFFICIAL_EARLY_CLOSES.items():
        date = dt.date.fromisoformat(day)
        info = freshness.session_info(date)
        close = info["close_et"].strftime("%H:%M") if info.get("close_et") else "N/A"
        verdict = "조기폐장" if day in early else "**불일치**"
        lines.append(f"| {day} | {date.strftime('%a')} | {reason} | 13:00 | {verdict} | {close} ET |")
    lines += ["", "## 3. 공식 연간 일정에 없는 추가 휴장", "",
              "| 날짜 | 사유 | 달력 판정 |", "|---|---|---|"]
    for day in extra:
        lines.append(f"| {day} | {AD_HOC_CLOSURES.get(day, '공식 자료에서 확인하지 못함')} | "
                     f"{'휴장' if day in holidays else '거래일'} |")
    if missing:
        lines += ["", "## 4. 공식 휴장인데 달력이 거래일로 본 날 (불일치)", ""]
        lines += [f"- {day}" for day in missing]
    lines += [
        "",
        "## 5. 한계",
        "",
        "- 달력은 **규칙 기반 예측**을 포함한다. 먼 미래(2028년 이후 등)의 임시 휴장·조기폐장은",
        "  공지 시점에 달력 버전을 올려야 반영된다(고정 버전 `4.11.1` 사용).",
        "- 2025-01-09 같은 임시 휴장은 연간 일정표에 없으므로 위 §3 에 따로 적었다.",
        f"- 달력 일정 범위({freshness.CALENDAR_FIRST}~{freshness.CALENDAR_LAST}) 밖 날짜와",
        "  지원하지 않는 거래소는 앱이 **미확인**으로 남긴다(정상/오래됨을 단정하지 않는다).",
        "- Nasdaq 은 자체 공지 문구를 따로 내지만, NYSE·Nasdaq 의 휴장·조기폐장 일정은 위 공식",
        "  일정과 동일하게 운영된다(미국 주식 거래소 공통).",
        "",
    ]
    return "\n".join(lines), ok


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="거래소 달력 대조표 생성")
    parser.add_argument("--out", type=Path, help="마크다운 저장 경로")
    parser.add_argument("--check", action="store_true", help="불일치가 있으면 종료코드 1")
    args = parser.parse_args(argv[1:])
    text, ok = build_report()
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8")
        print(f"저장: {args.out}")
    else:
        print(text)
    print(f"일치: {ok}")
    return 0 if (ok or not args.check) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
