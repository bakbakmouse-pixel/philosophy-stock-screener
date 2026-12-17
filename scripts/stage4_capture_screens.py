#!/usr/bin/env python3
"""4-3 — PC(1280×800) / 모바일(390×844) 화면 증거 캡처.

로컬 FastAPI 서버(`scripts/stage4_demo_server.py`)를 띄우고 headless Chromium(Playwright)으로
실제 렌더된 화면을 찍는다. 스크린샷마다 ① 민감정보(이메일 등) 없음 ② 가로 넘침·잘림 없음
③ 기대 문구가 화면에 실제로 있는지 를 확인해 `capture_report.json` 에 남긴다.

실행
    python3 scripts/stage4_capture_screens.py --mode fixture \
        --out-dir docs/reviews/stage4_screenshots
    python3 scripts/stage4_capture_screens.py --mode frozen \
        --bundle /path/stage3-frozen-inputs-238ca5d --out-dir docs/reviews/stage4_screenshots/frozen

`playwright install chromium` 이 필요하고, 이 샌드박스에서는 시스템 라이브러리가 없어
`LD_LIBRARY_PATH=/workspace/tooling/chrome-deps/usr/lib/x86_64-linux-gnu` 를 함께 준다.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SENSITIVE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")

PC = {"width": 1280, "height": 800}
MOBILE = {"width": 390, "height": 844}


def _rel(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def start_server(mode: str, bundle: str | None, port: int) -> subprocess.Popen:
    cmd = [sys.executable, str(ROOT / "scripts" / "stage4_demo_server.py"),
           "--mode", mode, "--port", str(port), "--host", "127.0.0.1"]
    if bundle:
        cmd += ["--bundle", bundle]
    env = dict(os.environ)
    env.setdefault("EDGAR_IDENTITY", "Investment Screener demo <demo@example.com>")
    proc = subprocess.Popen(cmd, cwd=str(ROOT), env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    deadline = time.time() + 90
    while time.time() < deadline:
        if proc.poll() is not None:
            raise SystemExit(f"서버가 종료됨:\n{proc.stdout.read() if proc.stdout else ''}")
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=3) as resp:
                if resp.status == 200:
                    print(f"server ready: http://127.0.0.1:{port}  (pid {proc.pid})")
                    return proc
        except Exception:  # noqa: BLE001 - 아직 안 떴다
            time.sleep(0.7)
    raise SystemExit("서버 기동 시간 초과")


WATERMARK_JS = """
(args) => {
  const old = document.getElementById('stage4-watermark');
  if (old) old.remove();
  const bar = document.createElement('div');
  bar.id = 'stage4-watermark';
  bar.setAttribute('data-stage4', args.label);
  bar.textContent = args.text;
  const shared = ['background:#3a2c06','color:#ffd479','border-top:1px solid #6b5310',
    'padding:5px 8px','font:11.5px ui-monospace,Menlo,monospace',
    'white-space:pre-wrap','line-height:1.35'];
  if (args.fixed) {
    // 화면(뷰포트) 캡처: 화면 하단에 고정해 항상 보이게 한다.
    bar.style.cssText = ['position:fixed','left:0','right:0','bottom:0','z-index:99999']
      .concat(shared).join(';');
    document.body.appendChild(bar);
  } else {
    // 전체 페이지 캡처: 문서 흐름 맨 위에 넣어 본문을 가리지 않게 한다.
    bar.style.cssText = ['position:relative'].concat(shared).join(';');
    document.body.insertBefore(bar, document.body.firstChild);
  }
  return true;
}
"""

OVERFLOW_JS = """
() => {
  const doc = document.documentElement;
  const out = {
    innerWidth: window.innerWidth,
    scrollWidth: Math.max(doc.scrollWidth, document.body.scrollWidth),
    clocks: [],
    clipped: [],
    table_wrap: []
  };
  // 표(.table-wrap)는 기존 설계상 가로 스크롤 영역이다 — 그 안쪽 요소는 '잘림'으로 세지 않는다.
  const inScroller = (el) => {
    let node = el.parentElement;
    while (node && node !== document.body) {
      const style = getComputedStyle(node);
      if (/(auto|scroll)/.test(style.overflowX)) return true;
      node = node.parentElement;
    }
    return false;
  };
  document.querySelectorAll('.clock, .badge, .ts, .kv dd, .section-title').forEach((el) => {
    const box = el.getBoundingClientRect();
    if (box.width === 0 && box.height === 0) return;
    if (inScroller(el)) return;
    const overflowX = el.scrollWidth - el.clientWidth;
    const outside = box.right > window.innerWidth + 1 || box.left < -1;
    if (overflowX > 1 || outside) {
      out.clipped.push({cls: el.className, text: (el.textContent || '').slice(0, 80),
                        overflowX: overflowX, right: Math.round(box.right)});
    }
  });
  document.querySelectorAll('.clock').forEach((el) => {
    const box = el.getBoundingClientRect();
    out.clocks.push({text: (el.textContent || '').slice(0, 60), width: Math.round(box.width),
                     height: Math.round(box.height)});
  });
  document.querySelectorAll('.table-wrap').forEach((el) => {
    out.table_wrap.push({scrollWidth: el.scrollWidth, clientWidth: el.clientWidth});
  });
  return out;
}
"""


def shot(page, out_dir: Path, name: str, *, full_page: bool, viewport: dict,
         scroll_to: str | None, expect: list[str], js_before: str | None = None) -> dict:
    page.set_viewport_size(viewport)
    page.wait_for_timeout(400)
    if scroll_to:
        locator = page.locator(scroll_to).first
        locator.wait_for(state="visible", timeout=15000)
        locator.scroll_into_view_if_needed()
        page.wait_for_timeout(350)
    else:
        page.evaluate("() => window.scrollTo(0, 0)")
        page.wait_for_timeout(200)
    if js_before:
        page.evaluate(js_before)
        page.wait_for_timeout(300)
    text = page.inner_text("body")
    overflow = page.evaluate(OVERFLOW_JS)
    path = out_dir / f"{name}.png"
    page.screenshot(path=str(path), full_page=full_page)
    missing = [item for item in expect if item not in text]
    emails = sorted(set(SENSITIVE.findall(text)) - {"demo@example.com", "noreply@example.com"})
    return {
        "file": _rel(path),
        "bytes": path.stat().st_size,
        "viewport": f"{viewport['width']}x{viewport['height']}",
        "full_page": full_page,
        "scrolled_to": scroll_to,
        "expected_text_missing": missing,
        "horizontal_overflow": overflow["scrollWidth"] > overflow["innerWidth"] + 1,
        "clipped_elements": overflow["clipped"],
        "clock_cards": overflow["clocks"],
        "table_wrap": overflow.get("table_wrap") or [],
        "sensitive_emails": emails,
        "ok": not missing and not overflow["clipped"] and not emails,
    }


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="4단계 화면 증거 캡처")
    ap.add_argument("--mode", choices=("fixture", "frozen"), default="fixture")
    ap.add_argument("--bundle")
    ap.add_argument("--out-dir", type=Path, default=ROOT / "docs" / "reviews" / "stage4_screenshots")
    ap.add_argument("--port", type=int, default=0)
    args = ap.parse_args(argv[1:])

    from playwright.sync_api import sync_playwright

    out_dir = args.out_dir if args.out_dir.is_absolute() else ROOT / args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    port = args.port or free_port()
    proc = start_server(args.mode, args.bundle, port)
    base = f"http://127.0.0.1:{port}"
    report: dict = {"mode": args.mode, "base_url": base, "shots": [], "dom": {}}

    prefix = "pc_1280_" if args.mode == "fixture" else "pc_1280_"
    shots_file = out_dir / f"capture_report_{args.mode}.json"
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
            page = browser.new_page()
            page.set_default_timeout(20000)

            def open_page(hash_tab: str, ticker: str | None = None) -> None:
                page.goto(base + "/", wait_until="networkidle")
                page.wait_for_timeout(600)
                if ticker:
                    page.click('nav.tabs .tab[data-tab="analyze"]')
                    page.fill("#analyze-ticker", ticker)
                    page.click("#analyze-run")
                    page.wait_for_selector("#analyze-body .clocks", timeout=30000)
                    page.wait_for_timeout(500)
                else:
                    page.click(f'nav.tabs .tab[data-tab="{hash_tab}"]')
                    page.wait_for_timeout(400)

            def mark(label: str, fixed: bool = True) -> None:
                page.evaluate(WATERMARK_JS, {"label": label, "text": label, "fixed": fixed})

            if args.mode == "fixture":
                open_page("screen")
                page.wait_for_selector("#screen-body tr", timeout=30000)
                page.wait_for_timeout(600)
                mark("고정 입력(TEST_FIXTURE) · 가상 시세·공시 아님 — 4-3 화면 증거 · tab① 실시간 스크리닝",
                     fixed=False)
                report["shots"].append(shot(page, out_dir, "pc_1280_screen_states", full_page=True,
                                            viewport=PC, scroll_to=None,
                                            expect=["가격 오래됨", "가격 시각 미확인",
                                                    "공시 캐시 오래됨", "계산 결과 오래됨"]))
                report["shots"].append(shot(page, out_dir, "mobile_390_screen_states", full_page=True,
                                            viewport=MOBILE, scroll_to=None,
                                            expect=["가격 오래됨", "가격 시각 미확인",
                                                    "공시 캐시 오래됨", "계산 결과 오래됨"]))
                report["dom"]["screen_states_text"] = page.inner_text("#screen-clocks")
                # 배지가 붙는 '가격/기준일' 열을 모바일에서 직접 보여 준다.
                page.set_viewport_size(MOBILE)
                mark("고정 입력(TEST_FIXTURE) · 배지가 붙는 가격·기준일 열 — 4-3 화면 증거 · tab①", fixed=True)
                report["shots"].append(shot(page, out_dir, "mobile_390_screen_states_rows", full_page=False,
                                            viewport=MOBILE, scroll_to=None,
                                            expect=["가격 오래됨", "가격 시각 미확인", "공시 캐시 오래됨",
                                                    "계산 결과 오래됨"],
                                            js_before="() => { const cell = document.querySelector('#screen-table tbody tr:nth-child(4) td:nth-child(11)');"
                                                      " cell.scrollIntoView({block: 'center', inline: 'center'}); }"))

                for ticker, label, expect in (
                        ("OLDPX", "가격 오래됨", ["가격 오래됨", "가격 20"]),
                        ("NOPX", "가격 시각 미확인", ["가격 시각 미확인"]),
                        ("OLDFL", "공시 캐시 오래됨", ["공시 캐시 오래됨"]),
                        ("STALEC", "계산 결과 오래됨", ["계산 결과 오래됨"])):
                    open_page("analyze", ticker)
                    mark(f"고정 입력(TEST_FIXTURE) · {ticker} — {label} · 4-3 화면 증거 · tab② 종목 분석")
                    clocks_text = page.inner_text("#analyze-body .clocks")
                    report["dom"][f"clocks_{ticker}"] = clocks_text
                    report["shots"].append(shot(page, out_dir, f"pc_1280_analyze_{ticker.lower()}",
                                                full_page=False, viewport=PC, scroll_to="#analyze-body .clocks",
                                                expect=expect))
                    report["shots"].append(shot(page, out_dir,
                                                f"mobile_390_analyze_{ticker.lower()}",
                                                full_page=False, viewport=MOBILE, scroll_to="#analyze-body .clocks",
                                                expect=expect))
            else:
                open_page("screen")
                page.wait_for_selector("#screen-body tr", timeout=60000)
                page.wait_for_timeout(1000)
                mark("3단계 고정 입력(2026-12-16 종가) 오프라인 재생 · 네트워크 0 — 4-3 화면 증거 · tab①",
                     fixed=False)
                report["shots"].append(shot(page, out_dir, "pc_1280_screen_frozen25", full_page=True,
                                            viewport=PC, scroll_to=None,
                                            expect=["가격 2026-12-16 종가 ET", "기간 20"]))
                # 모바일은 표가 가로 스크롤 영역이라, 상단(세 시각 요약)과 가격 열을 나눠 찍는다.
                report["shots"].append(shot(page, out_dir, "mobile_390_screen_frozen25",
                                            full_page=False, viewport=MOBILE, scroll_to=None,
                                            expect=["가격 2026-12-16 종가 ET", "companyfacts 수신"]))
                report["shots"].append(shot(page, out_dir, "mobile_390_screen_rows_frozen25",
                                            full_page=False, viewport=MOBILE, scroll_to=None,
                                            expect=["가격 2026-12-16 종가 ET"],
                                            js_before="() => { const cell = document.querySelector('#screen-table tbody tr td:nth-child(10)');"
                                                      " cell.scrollIntoView({block: 'center', inline: 'center'}); }"))
                report["dom"]["screen_frozen_text"] = page.inner_text("#screen-clocks")

                open_page("analyze", "KO")
                mark("3단계 고정 입력(2026-12-16 종가) 재생 · KO — 4-3 화면 증거 · tab② 종목 분석")
                report["dom"]["clocks_KO"] = page.inner_text("#analyze-body .clocks")
                report["shots"].append(shot(page, out_dir, "pc_1280_analyze_ko", full_page=False,
                                            viewport=PC, scroll_to="#analyze-body .clocks",
                                            expect=["가격 2026-12-16 종가 ET"]))
                report["shots"].append(shot(page, out_dir, "mobile_390_analyze_ko", full_page=False,
                                            viewport=MOBILE, scroll_to="#analyze-body .clocks",
                                            expect=["가격 2026-12-16 종가 ET"]))
                evidence = page.locator(".ev").first
                evidence.scroll_into_view_if_needed()
                page.wait_for_timeout(400)
                report["dom"]["evidence_first"] = evidence.inner_text()
                report["shots"].append(shot(page, out_dir, "pc_1280_evidence_filing", full_page=False,
                                            viewport=PC, scroll_to=".ev", expect=["(시각 미제공)"]))
                report["shots"].append(shot(page, out_dir, "mobile_390_evidence_filing",
                                            full_page=False, viewport=MOBILE, scroll_to=".ev",
                                            expect=["(시각 미제공)"]))
            browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:  # noqa: BLE001
            proc.kill()

    report["ok"] = all(item["ok"] for item in report["shots"])
    shots_file.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"ok": report["ok"],
                      "shots": [{"file": s["file"], "missing": s["expected_text_missing"],
                                 "overflow": s["horizontal_overflow"],
                                 "clipped": len(s["clipped_elements"]),
                                 "emails": s["sensitive_emails"]} for s in report["shots"]]},
                     ensure_ascii=False, indent=1))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
