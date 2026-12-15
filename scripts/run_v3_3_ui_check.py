#!/usr/bin/env python3
"""v3.3 UI 실동작 검증 — uvicorn 을 띄우고 headless Chromium 으로 실제 화면을 조작한다.

확인 항목
* GET / 가 HTML 로 열리고 고정 배너·3탭이 실제로 렌더되는가
* ① 스크리닝: /api/screen 실응답 50종목 표 + PASS/WATCH/FAIL 필터 동작
* ② 분석: HD 티커 입력 → 3대 가설·evidence 9배지·DCF(미검증 가설) 렌더
* ② 원문 인용 보기 → /api/sources/HD 인용 블록 렌더
* ② Journal 저장 → POST /api/journal (임시 Journal 경로, 실제 Journal 은 건드리지 않는다)
* ③ Journal 목록 drift 배지 + 워치 실행 → /api/watch/check 발화 결과 렌더
* 콘솔 오류 0건

결과: out/v3_3_ui_check.json, 스크린샷 downloads/investment-screen-v3.3-ui-screenshots/
실행: python3 scripts/run_v3_3_ui_check.py   (PORT 기본 8812)
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORT = os.environ.get("PORT", "8812")
BASE = f"http://127.0.0.1:{PORT}"
SHOTS = ROOT / "out" / "ui_v3_3"
DOWNLOADS = Path("/workspace/downloads/investment-screen-v3.3-ui-screenshots")
REPORT = ROOT / "out" / "v3_3_ui_check.json"


def http_json(path: str, timeout: float = 280.0):
    with urllib.request.urlopen(BASE + path, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def wait_server(deadline_s: float = 60.0) -> None:
    end = time.time() + deadline_s
    while time.time() < end:
        try:
            http_json("/api/health", timeout=5)
            return
        except Exception:  # noqa: BLE001
            time.sleep(0.5)
    raise RuntimeError("서버가 응답하지 않습니다")


def _chromium_path() -> str | None:
    """이 환경에는 headless_shell 없이 전체 chromium 만 설치돼 있다(있으면 그 경로를 쓴다)."""
    candidates = sorted(Path.home().glob(".cache/ms-playwright/chromium-*/chrome-linux64/chrome"))
    candidates += sorted(Path("/workspace/.cache/ms-playwright").glob("chromium-*/chrome-linux64/chrome"))
    return str(candidates[-1]) if candidates else None


def main() -> int:
    from playwright.sync_api import sync_playwright

    SHOTS.mkdir(parents=True, exist_ok=True)
    report: dict = {"base": BASE, "screenshots": [], "console_errors": [], "checks": {}}

    env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PORT": PORT,
           "SCREENER_JOURNAL_PATH": str(ROOT / "out" / "v3_3_verify_journal.json")}
    journal_file = Path(env["SCREENER_JOURNAL_PATH"])
    if journal_file.exists():
        journal_file.unlink()

    log_path = ROOT / "out" / "v3_3_ui_server.log"
    log = log_path.open("w", encoding="utf-8")
    server = subprocess.Popen(["bash", str(ROOT / "scripts" / "start_server.sh")],
                              cwd=str(ROOT), env=env, stdout=log, stderr=subprocess.STDOUT)
    try:
        wait_server()
        # 캐시 예열: 50종목 스캔은 수십 초~수 분 걸릴 수 있으므로 먼저 한 번 돌린다(화면 로딩 지연 방지).
        start = time.time()
        screen = http_json("/api/screen?limit=50", timeout=280)
        report["checks"]["screen_warm_seconds"] = round(time.time() - start, 1)
        report["checks"]["screen_scanned"] = screen.get("scanned")
        report["checks"]["screen_failed"] = len(screen.get("failed") or [])
        report["checks"]["screen_labels"] = {
            label: sum(1 for row in screen.get("items") or [] if row.get("label") == label)
            for label in ("PASS", "WATCH", "FAIL")
        }

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=_chromium_path())
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            page.on("console", lambda msg: report["console_errors"].append(msg.text)
                    if msg.type == "error" else None)
            page.on("pageerror", lambda exc: report["console_errors"].append(f"pageerror: {exc}"))

            page.goto(BASE + "/", wait_until="domcontentloaded")
            page.wait_for_selector("#screen-body tr", timeout=60000)
            page.wait_for_timeout(500)

            banner = page.locator("#fixed-banner")
            report["checks"]["banner_text"] = banner.inner_text().strip()
            report["checks"]["banner_position"] = banner.evaluate(
                "el => getComputedStyle(el).position")
            report["checks"]["title"] = page.title()
            report["checks"]["screen_rows"] = page.locator("#screen-body tr").count()
            report["checks"]["screen_meta"] = page.locator("#screen-meta").inner_text().strip()
            report["checks"]["server_status"] = page.locator("#server-status").inner_text().strip()
            report["checks"]["first_row"] = page.locator("#screen-body tr").first.inner_text().strip()
            shot = SHOTS / "01_screen.png"
            page.screenshot(path=str(shot), full_page=False)
            report["screenshots"].append(str(shot))

            # WATCH 필터
            page.click('#screen-filters button[data-filter="WATCH"]')
            page.wait_for_timeout(300)
            report["checks"]["watch_filter_rows"] = page.locator("#screen-body tr").count()
            shot = SHOTS / "02_screen_watch_filter.png"
            page.screenshot(path=str(shot), full_page=False)
            report["screenshots"].append(str(shot))

            # ② 분석 탭: 행 클릭으로 티커 전달 + 분석 실행
            page.click('#screen-filters button[data-filter="ALL"]')
            page.wait_for_timeout(200)
            page.click('#screen-body tr:has-text("HD")')
            page.wait_for_selector("text=3대 가설 점수", timeout=120000)
            page.wait_for_timeout(600)
            report["checks"]["analyze_ticker_value"] = page.locator("#analyze-ticker").input_value()
            report["checks"]["analyze_meta"] = page.locator("#analyze-meta").inner_text().strip()
            report["checks"]["hypothesis_cards"] = page.locator(".hypo").count()
            report["checks"]["evidence_cards"] = page.locator(".ev").count()
            report["checks"]["evidence_badges"] = page.locator(".ev .badge").all_inner_texts()
            report["checks"]["dcf_tag"] = page.locator(".tag").first.inner_text().strip()
            report["checks"]["banner_still_top"] = banner.evaluate(
                "el => el.getBoundingClientRect().top")
            page.screenshot(path=str(SHOTS / "03_analyze.png"), full_page=True)
            report["screenshots"].append(str(SHOTS / "03_analyze.png"))

            # 원문 인용 보기
            page.click("#sources-load")
            page.wait_for_selector(".cite blockquote", timeout=180000)
            page.wait_for_timeout(400)
            report["checks"]["citation_blocks"] = page.locator(".cite").count()
            report["checks"]["citation_statuses"] = page.locator(".cite .badge").all_inner_texts()
            report["checks"]["first_excerpt_len"] = len(
                page.locator(".cite blockquote").first.inner_text())
            page.locator("#sources-load").scroll_into_view_if_needed()
            page.screenshot(path=str(SHOTS / "04_sources.png"), full_page=False)
            report["screenshots"].append(str(SHOTS / "04_sources.png"))

            # Journal 저장 (임시 Journal)
            page.fill("#journal-note", "v3.3 UI 검증용 저장(임시 Journal 경로)")
            page.click("#journal-save")
            page.wait_for_selector("text=/entry_id/", timeout=120000)
            page.wait_for_timeout(400)
            report["checks"]["journal_save_status"] = page.locator(
                "#journal-save-status").inner_text().strip().replace("\n", " ")
            page.screenshot(path=str(SHOTS / "05_journal_save.png"), full_page=False)
            report["screenshots"].append(str(SHOTS / "05_journal_save.png"))

            # ③ Journal 탭
            page.click('nav.tabs .tab[data-tab="journal"]')
            page.click("#journal-load")
            page.wait_for_selector("#journal-body tr", timeout=180000)
            page.wait_for_timeout(500)
            report["checks"]["journal_rows"] = page.locator("#journal-body tr").count()
            report["checks"]["journal_summary"] = page.locator(
                "#journal-summary").inner_text().strip().replace("\n", " ")
            page.locator("#journal-body tr").first.click()
            page.wait_for_timeout(400)
            report["checks"]["journal_detail_visible"] = page.locator("#journal-detail .card").count()

            # 워치 실행
            page.click("#watch-run")
            page.wait_for_selector("#watch-body", timeout=180000)
            page.wait_for_timeout(1500)
            report["checks"]["watch_body"] = page.locator(
                "#watch-body").inner_text().strip().replace("\n", " ")[:400]
            page.screenshot(path=str(SHOTS / "06_journal_watch.png"), full_page=True)
            report["screenshots"].append(str(SHOTS / "06_journal_watch.png"))

            browser.close()

        # 스크린샷을 사용자에게 보낼 경로에도 복사
        if DOWNLOADS.exists():
            shutil.rmtree(DOWNLOADS)
        shutil.copytree(SHOTS, DOWNLOADS)
        report["downloads"] = str(DOWNLOADS)
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
        log.close()

    report["ok"] = (not report["console_errors"]
                    and report["checks"].get("banner_position") == "sticky"
                    and report["checks"].get("screen_rows", 0) > 0
                    and report["checks"].get("hypothesis_cards") == 3
                    and report["checks"].get("evidence_cards") == 9
                    and report["checks"].get("citation_blocks", 0) > 0)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
