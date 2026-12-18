#!/usr/bin/env python3
"""5단계 PC·모바일 화면 개편 — Playwright 실제 브라우저 검증.

검증 항목(plan.md §4-2):
  ① 새 후보 찾기 → 후보 선택 → 기업 분석 진입
  ② 뒤로 가기 시 티커·필터·정렬·스크롤 복원
  ③ 수치 클릭 → 원공시·검산 직접 이동(해당 항목 강조·포커스)
  ④ 판단 기록 저장 → 재열람
  ⑤ 가격·공시·계산 시각 분리 및 stale/미확인 표시 유지(fixture 상태 서버)
  ⑥ PC(1280x800)·좁은 PC(1024x768)·모바일(390x844) 가로 넘침·수치 잘림 0건
  ⑦ 콘솔 에러·실패 요청 0건

실행
    LD_LIBRARY_PATH=/workspace/tooling/chrome-deps/usr/lib/x86_64-linux-gnu \\
    TMPDIR=/workspace/tmp \\
    python3 scripts/stage5_verify_ui.py \\
        --bundle /workspace/downloads/stage3-frozen-inputs-238ca5d.zip \\
        --out-dir /workspace/downloads/stage5_ui_screenshots \\
        --docs-dir docs/reviews/stage5_screenshots

두 서버(둘 다 `scripts/stage4_demo_server.py`, 실제 엔진 경로):
  * frozen  — 3단계 고정 입력 25종목 오프라인 재생(2026-12-16 종가 스냅샷, 네트워크 0)
  * fixture — 상태별 표시용 가상 고정 입력(TEST_FIXTURE, 실제 시세·공시 아님)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SENSITIVE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
TOKEN = "stage5-verify-token"

VIEWPORTS = [
    ("pc_1280", 1280, 800),
    ("narrow_1024", 1024, 768),
    ("mobile_390", 390, 844),
]

NAV_ROUTES = [
    ("discover/new", "새 후보 찾기"),
    ("discover/results", "스캔 결과"),
    ("discover/watchlist", "관심목록"),
    ("analysis/overview", "한눈에 보기"),
    ("analysis/financials", "핵심 재무·연도별 추세"),
    ("analysis/price", "가격·차트"),
    ("analysis/evidence", "원공시·검산"),
    ("analysis/counter", "반대 근거·다음 확인"),
    ("journal/saved", "저장한 투자 논지"),
    ("journal/changes", "새 공시 이후 달라진 점"),
    ("journal/case2024", "과거 사례 2024 HD·LOW"),
    ("journal/q3-2026", "2026 Q3 스냅샷"),
    ("help/verification", "검증 등급"),
    ("help/calculations", "계산 규칙"),
    ("help/license", "라이선스"),
]

EXPECTED_NAV_LABELS = [label for _, label in NAV_ROUTES]

DOCS_SHOTS = {
    "pc_1280": ["discover_new", "discover_results", "analysis_overview", "analysis_financials", "analysis_price",
                "analysis_evidence", "analysis_counter", "journal_saved", "journal_changes", "journal_case2024",
                "journal_q3-2026", "help_verification", "help_calculations", "help_license", "ops"],
    "narrow_1024": ["discover_results", "analysis_overview", "analysis_evidence", "journal_case2024"],
    "mobile_390": ["discover_new", "menu_open", "discover_results", "analysis_overview", "analysis_financials",
                   "analysis_evidence", "journal_saved", "journal_case2024", "journal_q3-2026"],
}

OVERFLOW_JS = r"""
() => {
  const doc = document.documentElement;
  const out = { innerWidth: window.innerWidth, scrollWidth: Math.max(doc.scrollWidth, document.body.scrollWidth), clipped: [], num_clipped: [] };
  const inScroller = (el) => {
    let node = el.parentElement;
    while (node && node !== document.body) {
      const st = getComputedStyle(node);
      if (/(auto|scroll)/.test(st.overflowX)) return true;
      node = node.parentElement;
    }
    return false;
  };
  const skip = (el) => {
    if (el.closest('#side-nav') || el.closest('.nav-backdrop')) return true; // 드로어는 열었을 때 따로 검사
    if (inScroller(el)) return true;                                          // 표 스크롤 영역 내부는 별도 검사
    if (el.closest('details:not([open])')) return true;
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) return true;
    return false;
  };
  const selectors = '.clock, .badge, .ts, .kv dd, .kv dt, .section-title, .metric-btn, .screen-h1, .card h2, .ev .val, .hypo .score, .subtab, .bar, footer, pre.json, .case-card h2, .gate h2';
  document.querySelectorAll(selectors).forEach((el) => {
    if (skip(el)) return;
    const r = el.getBoundingClientRect();
    const overflowX = el.scrollWidth - el.clientWidth;
    const outside = r.right > window.innerWidth + 1 || r.left < -1;
    if (overflowX > 1 || outside) {
      out.clipped.push({ sel: el.className || el.tagName, text: (el.textContent || '').slice(0, 60), overflowX: overflowX, right: Math.round(r.right), left: Math.round(r.left) });
    }
  });
  // 표 안의 수치 셀은 표 스크롤은 허용하되 셀 자체에서 잘리면 안 된다.
  document.querySelectorAll('td.num, th.num').forEach((el) => {
    if (el.scrollWidth - el.clientWidth > 1) {
      out.num_clipped.push({ text: (el.textContent || '').slice(0, 50), overflowX: el.scrollWidth - el.clientWidth });
    }
  });
  // 드로어가 열려 있으면 메뉴 링크가 뷰포트 밖으로 잘리지 않는지 확인
  if (document.body.classList.contains('nav-open')) {
    document.querySelectorAll('#side-nav .nav-link').forEach((el) => {
      const r = el.getBoundingClientRect();
      if (r.left < -1 || r.right > window.innerWidth + 1 || el.scrollWidth - el.clientWidth > 1) {
        out.clipped.push({ sel: 'nav-link', text: (el.textContent || '').trim().slice(0, 40), right: Math.round(r.right), left: Math.round(r.left) });
      }
    });
  }
  return out;
}
"""


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def start_server(mode: str, bundle: str | None, port: int, cache_dir: Path, journal_path: Path) -> subprocess.Popen:
    cmd = [sys.executable, str(ROOT / "scripts" / "stage4_demo_server.py"),
           "--mode", mode, "--port", str(port), "--host", "127.0.0.1", "--cache-dir", str(cache_dir)]
    if bundle:
        cmd += ["--bundle", bundle]
    env = dict(os.environ)
    env.setdefault("EDGAR_IDENTITY", "Investment Screener test <noreply@example.com>")
    env["SCREENER_WRITE_TOKEN"] = TOKEN
    env["SCREENER_JOURNAL_PATH"] = str(journal_path)
    if journal_path.exists():
        journal_path.unlink()
    if cache_dir.exists() and mode == "frozen":
        shutil.rmtree(cache_dir)
    proc = subprocess.Popen(cmd, cwd=str(ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    deadline = time.time() + 120
    while time.time() < deadline:
        if proc.poll() is not None:
            raise SystemExit(f"서버({mode}) 종료:\n{proc.stdout.read() if proc.stdout else ''}")
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=3) as resp:
                if resp.status == 200:
                    return proc
        except Exception:  # noqa: BLE001 - 아직 안 떴다
            time.sleep(0.5)
    raise SystemExit(f"서버({mode}) 기동 시간 초과")


def new_page(browser, width: int, height: int):
    context = browser.new_context(viewport={"width": width, "height": height})
    page = context.new_page()
    page.set_default_timeout(45000)
    errors: list[str] = []
    page.on("console", lambda m: errors.append("console: " + m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    page.on("requestfailed", lambda r: errors.append("requestfailed: " + r.url))
    page.on("response", lambda r: errors.append(f"HTTP {r.status} {r.url}") if r.status >= 400 else None)
    return context, page, errors


def body_info(page) -> dict:
    text = page.inner_text("body")
    return {
        "emails": sorted(set(SENSITIVE.findall(text)) - {"demo@example.com", "noreply@example.com"}),
        "workspace_path": "/workspace" in text or "/home/" in text,
        "text_len": len(text),
    }


def check_viewport(browser, base_frozen: str, base_fixture: str | None, name: str, width: int, height: int,
                   out_dir: Path, report: dict) -> dict:
    is_mobile = width <= 900
    context, page, errors = new_page(browser, width, height)
    result: dict = {"viewport": f"{width}x{height}", "checks": {}, "overflow": [], "clipped": [],
                    "console_errors": errors, "sensitive": [], "screenshots": []}
    slug = name
    tag = slug

    def shot(label: str):
        path = out_dir / f"{tag}_{label}.png"
        page.screenshot(path=str(path))
        result["screenshots"].append(str(path))

    def menu_click(route: str):
        if is_mobile:
            page.click("#menu-toggle")
            page.wait_for_timeout(220)
            page.click(f'#side-nav a[data-nav-route="{route}"]')
        else:
            page.click(f'#side-nav a[data-nav-route="{route}"]')

    def measure(screen_id: str):
        ov = page.evaluate(OVERFLOW_JS)
        info = body_info(page)
        entry = {"screen": screen_id, "overflow_x": ov["scrollWidth"] - ov["innerWidth"],
                 "clipped": ov["clipped"], "num_clipped": ov["num_clipped"],
                 "emails": info["emails"], "workspace_path": info["workspace_path"]}
        if entry["overflow_x"] > 1:
            result["overflow"].append(entry)
        if ov["clipped"] or ov["num_clipped"]:
            result["clipped"].append(entry)
        if info["emails"] or info["workspace_path"]:
            result["sensitive"].append({"screen": screen_id, "emails": info["emails"], "workspace_path": info["workspace_path"]})
        return ov

    try:
        # ── 0. 첫 화면(새 후보 찾기)과 메뉴 (PC 좌측 고정 / 모바일 접는 메뉴) ──
        page.goto(base_frozen + "/", wait_until="networkidle")
        page.wait_for_selector("#view h1", timeout=20000)
        assert page.evaluate("location.hash").startswith("#/discover/new"), "첫 화면이 새 후보 찾기가 아님"
        assert "새 후보 찾기" in page.inner_text("#view h1")
        labels = page.eval_on_selector_all("#side-nav .nav-link", "els => els.map(e => e.textContent.trim())")
        assert labels == EXPECTED_NAV_LABELS, f"메뉴 이름·순서 불일치: {labels}"
        result["checks"]["menu_labels_order"] = labels
        box = page.locator("#side-nav").bounding_box()
        if is_mobile:
            assert page.is_visible("#menu-toggle"), "모바일 메뉴 토글이 보이지 않음"
            assert box is None or box["x"] < 0 or box["width"] <= 0 or box["x"] + box["width"] <= 1, f"모바일에서 사이드 메뉴가 열려 있음: {box}"
            page.click("#menu-toggle")
            page.wait_for_timeout(300)
            assert page.get_attribute("#menu-toggle", "aria-expanded") == "true"
            open_box = page.locator("#side-nav").bounding_box()
            assert open_box and open_box["x"] >= -1 and open_box["x"] + open_box["width"] <= width + 1, f"드로어가 화면 밖: {open_box}"
            measure("menu_open")
            shot("menu_open")
            page.keyboard.press("Escape")
            page.wait_for_timeout(250)
            assert page.get_attribute("#menu-toggle", "aria-expanded") == "false"
            result["checks"]["drawer_open_close"] = True
        else:
            assert box and box["x"] >= -1 and box["width"] > 150, f"PC 좌측 메뉴가 보이지 않음: {box}"
            assert not page.is_visible("#menu-toggle"), "PC에서 모바일 메뉴 토글이 보임"
            result["checks"]["pc_fixed_sidebar"] = True
        measure("discover/new")
        shot("discover_new")

        # ── ① 새 후보 찾기 → 스캔 → 후보 선택 → 기업 분석 ──
        page.click("#screen-load")
        page.wait_for_selector("#screen-body tr", timeout=120000)
        assert "discover/results" in page.evaluate("location.hash")
        rows = page.locator("#screen-body tr").count()
        assert rows == 25, f"frozen 25종목 행 수 {rows}"
        result["checks"]["scan_rows"] = rows
        measure("discover/results")
        shot("discover_results")

        # 정렬 변경(재조회) → 필터(HOLD) → 행이 보이게 스크롤한 뒤 그 위치를 저장
        with page.expect_response(lambda r: "/api/screen" in r.url and r.status == 200):
            page.select_option("#screen-sort", "ticker")
        page.wait_for_timeout(500)
        page.click('#screen-filters button[data-filter="HOLD"]')
        page.wait_for_timeout(250)
        hold_rows = page.locator("#screen-body tr").count()
        assert hold_rows > 0, "HOLD 필터 결과 없음"
        first_row = page.locator("#screen-body tr").first
        first_row.scroll_into_view_if_needed()
        page.wait_for_timeout(200)
        saved_scroll = page.evaluate("() => window.scrollY")
        assert saved_scroll > 0, f"스크롤 위치가 0 (행이 이미 화면 안): {saved_scroll}"
        ticker = first_row.get_attribute("data-ticker")
        if not is_mobile and width == 1280:
            # 키보드로 행 열기(Dot 2-② 지적 반영 확인)
            first_row.focus()
            page.keyboard.press("Enter")
        else:
            # 행이 이미 화면 안에 있으므로 클릭이 추가 스크롤을 하지 않는다
            first_row.click()
        page.wait_for_selector("#overview-why", timeout=90000)
        page.wait_for_selector("#three-clocks", timeout=30000)
        h1 = page.inner_text("#view h1")
        assert "한눈에 보기" in h1 and ticker in h1, f"기업 분석 진입 실패: {h1}"
        blocks = [page.locator(sel).count() for sel in ("#overview-company", "#overview-why", "#overview-price", "#overview-counter")]
        assert blocks == [1, 1, 1, 1], f"한눈에 보기 4블록 아님: {blocks}"
        clocks_text = page.inner_text("#three-clocks .clocks")
        assert "가격 · 거래 시각" in clocks_text and "공시 · companyfacts" in clocks_text and "계산 ·" in clocks_text
        result["checks"]["flow1_discover_to_analysis"] = {"ticker": ticker, "h1": h1, "blocks": blocks}
        measure("analysis/overview")
        shot("analysis_overview")
        page.screenshot(path=str(out_dir / f"{tag}_analysis_overview_full.png"), full_page=True)

        # ── ③ 수치 클릭 → 원공시·검산 직접 이동(강조) ──
        metric_btn = page.locator("#overview-why .metric-btn").first
        metric_key = metric_btn.get_attribute("data-metric-key")
        metric_btn.click()
        page.wait_for_selector(f'[data-evidence-metric="{metric_key}"]', timeout=45000)
        page.wait_for_timeout(450)
        assert "analysis/evidence" in page.evaluate("location.hash") and f"metric={metric_key}" in page.evaluate("location.hash")
        highlighted = page.locator(".highlighted").count()
        hl_key = page.locator(".highlighted").first.get_attribute("data-evidence-metric") if highlighted else None
        assert highlighted == 1 and hl_key == metric_key, f"강조 불일치: {highlighted}/{hl_key} vs {metric_key}"
        active_key = page.evaluate("() => document.activeElement ? document.activeElement.getAttribute('data-evidence-metric') : null")
        assert active_key == metric_key, f"포커스가 강조 항목이 아님: {active_key}"
        in_view = page.evaluate("""(k) => { const el = document.querySelector('[data-evidence-metric="' + k + '"]');
            const r = el.getBoundingClientRect(); return r.top < window.innerHeight && r.bottom > 0; }""", metric_key)
        assert in_view, "강조 항목이 화면 안으로 스크롤되지 않음"
        result["checks"]["flow3_metric_to_evidence"] = {"metric": metric_key, "highlighted": hl_key, "focused": active_key}
        measure("analysis/evidence")
        shot("analysis_evidence")
        shot("evidence_highlight_" + metric_key)

        # 기업 분석 내 탭 이동 시 티커 유지
        page.click('#view .subtab[data-nav-route="analysis/financials"]')
        page.wait_for_selector("#view h1", timeout=20000)
        page.wait_for_timeout(400)
        assert ticker in page.inner_text("#view h1") and f"ticker={ticker}" in page.evaluate("location.hash")
        result["checks"]["ticker_preserved_across_tabs"] = True
        measure("analysis/financials")
        shot("analysis_financials")

        # ── ② 뒤로 가기 → 티커·필터·정렬·스크롤 복원 ──
        page.go_back()  # evidence
        page.wait_for_selector("[data-evidence-metric]", timeout=20000)
        assert "analysis/evidence" in page.evaluate("location.hash") and ticker in page.inner_text("#view h1")
        page.go_back()  # overview
        page.wait_for_selector("#overview-why", timeout=20000)
        assert ticker in page.inner_text("#view h1")
        page.go_back()  # results
        page.wait_for_selector("#screen-body tr", timeout=30000)
        page.wait_for_timeout(600)
        active_filter = page.get_attribute("#screen-filters button.active", "data-filter")
        sort_val = page.input_value("#screen-sort")
        restored_scroll = page.evaluate("() => window.scrollY")
        last_viewed = page.locator("tr.last-viewed").count()
        last_viewed_ticker = page.locator("tr.last-viewed").first.get_attribute("data-ticker") if last_viewed else None
        assert active_filter == "HOLD", f"필터 복원 실패: {active_filter}"
        assert sort_val == "ticker", f"정렬 복원 실패: {sort_val}"
        assert abs(restored_scroll - saved_scroll) <= 8, f"스크롤 복원 실패: {restored_scroll} vs {saved_scroll}"
        assert last_viewed == 1 and last_viewed_ticker == ticker, f"마지막 티커 복원 실패: {last_viewed_ticker} vs {ticker}"
        result["checks"]["flow2_back_restore"] = {
            "filter": active_filter, "sort": sort_val, "saved_scroll": saved_scroll,
            "restored_scroll": restored_scroll, "last_viewed_ticker": last_viewed_ticker,
        }

        # S-24: 스캔 결과 행 「상세」 확장 — 미표시 필드(ROE·OPM·GP/A·결측·사유 코드 등) 표시
        page.locator("#screen-body tr [data-row-detail]").first.click()
        page.wait_for_selector("tr.row-detail", timeout=15000)
        detail_row_text = page.inner_text("tr.row-detail")
        for token in ("ROE 평균", "OPM 평균", "GP/A 평균", "핵심 입력 결측", "판정 사유 코드"):
            assert token in detail_row_text, f"행 상세에 '{token}' 없음"
        result["checks"]["s24_row_detail_expand"] = True
        page.locator("#screen-body tr [data-row-detail]").first.click()
        page.wait_for_timeout(150)
        assert page.locator("tr.row-detail").count() == 0

        # ── ③-b 재무(TTM 매출) 수치 클릭 → 원공시·검산 evidence 카드 강조 ──
        page.locator("#screen-body tr").first.click()
        page.wait_for_selector("#overview-why", timeout=60000)
        page.click('#view .subtab[data-nav-route="analysis/financials"]')
        page.wait_for_selector('#view .metric-btn[data-metric-key="revenue"]', timeout=20000)
        page.locator('#view .metric-btn[data-metric-key="revenue"]').first.click()
        page.wait_for_selector('[data-evidence-metric="revenue"].highlighted', timeout=30000)
        page.wait_for_timeout(350)
        assert "analysis/evidence" in page.evaluate("location.hash") and "metric=revenue" in page.evaluate("location.hash")
        assert ticker in page.inner_text("#view h1")
        active_rev = page.evaluate("() => document.activeElement ? document.activeElement.getAttribute('data-evidence-metric') : null")
        assert active_rev == "revenue", f"재무 수치 클릭 후 포커스가 evidence 카드가 아님: {active_rev}"
        result["checks"]["flow3b_financial_metric_to_evidence_card"] = {"metric": "revenue", "highlighted": 1, "focused": active_rev}
        shot("evidence_highlight_revenue")

        # ── ④ 판단 기록 저장 → 재열람 ──
        menu_click("journal/saved")
        page.wait_for_selector("#journal-save-card", timeout=30000)
        assert ticker in page.inner_text("#journal-save-ticker")
        note = f"stage5 검증 메모 {tag} {ticker}"
        if not page.is_visible("#journal-token"):
            page.locator("#journal-save-card details summary").first.click()
        page.fill("#journal-token", TOKEN)
        page.fill("#journal-note", note)
        page.click("#journal-save")
        page.wait_for_function("() => { const e=document.querySelector('#journal-save-status'); return e && e.innerText.includes('저장됨'); }", timeout=45000)
        page.wait_for_timeout(500)
        status_text = page.inner_text("#journal-save-status")
        assert "entry_id" in status_text
        rows_j = page.locator("#journal-body tr").count()
        assert rows_j >= 1, "저장 후 Journal 목록에 행이 없음"
        page.locator("#journal-body tr").first.click()
        page.wait_for_selector("#journal-detail h2", timeout=20000)
        detail_text = page.inner_text("#journal-detail")
        assert note in detail_text and ticker in detail_text, "저장한 메모·티커가 상세에 없음"
        result["checks"]["flow4_journal_save_reopen"] = {"status": status_text.split("\n")[0][:120], "entry_h2": page.inner_text("#journal-detail h2")}
        measure("journal/saved")
        shot("journal_saved")

        # ── ⑥ 전 화면 메뉴 이동·넓이/잘림 검사 ──
        sweep = []
        for route, expected_title in NAV_ROUTES:
            menu_click(route)
            page.wait_for_selector("#view h1", timeout=30000)
            page.wait_for_timeout(450)
            if route == "discover/results":
                page.wait_for_selector("#screen-body tr", timeout=30000)
            if route == "journal/case2024":
                page.wait_for_selector(".case-card", timeout=30000)
            if route == "journal/changes":
                page.wait_for_selector("#changes-entry", timeout=30000)
            h1_text = page.inner_text("#view h1")
            assert expected_title in h1_text, f"{route} 제목 불일치: {h1_text}"
            ov = measure(route)
            sweep.append({"route": route, "h1": h1_text[:70], "overflow_x": ov["scrollWidth"] - ov["innerWidth"],
                          "clipped": len(ov["clipped"]), "num_clipped": len(ov["num_clipped"])})
            shot(route.replace("/", "_"))

        # 운영 진단 (비메뉴)
        page.click('footer a[data-nav-route="ops"]')
        page.wait_for_selector("#ops-unlock", timeout=15000)
        assert "운영 진단" in page.inner_text("#view h1")
        page.click("#ops-unlock")
        page.wait_for_timeout(400)
        ops_text = page.inner_text("#view")
        assert not SENSITIVE.findall(ops_text), "운영 진단에 이메일 원문 노출"
        assert "/workspace" not in ops_text and "/home/" not in ops_text, "운영 진단에 서버 전체 경로 노출"
        assert "edgar_identity.status" in ops_text
        ov = measure("ops")
        sweep.append({"route": "ops", "h1": page.inner_text("#view h1"), "overflow_x": ov["scrollWidth"] - ov["innerWidth"],
                      "clipped": len(ov["clipped"]), "num_clipped": len(ov["num_clipped"])})
        shot("ops")
        result["checks"]["menu_sweep"] = sweep
        result["checks"]["all_screens_no_overflow"] = all(item["overflow_x"] <= 1 for item in sweep)
        result["checks"]["all_screens_no_clipped"] = all(item["clipped"] == 0 and item["num_clipped"] == 0 for item in sweep)

    except AssertionError as exc:
        result["error"] = f"ASSERT: {exc}"
    except Exception as exc:  # noqa: BLE001
        result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        context.close()
    result["console_errors"] = list(errors)
    return result


def check_fixture(browser, base_fixture: str, out_dir: Path, report: dict) -> dict:
    """⑤ 가격·공시·계산 시각 분리 + stale/미확인 표시 유지 (fixture 상태 서버)."""
    result: dict = {"checks": {}, "screenshots": [], "errors": []}
    for vp_name, width, height in (("pc_1280", 1280, 800), ("mobile_390", 390, 844)):
        context, page, errors = new_page(browser, width, height)
        try:
            page.goto(base_fixture + "/", wait_until="networkidle")
            page.click("#screen-load")
            page.wait_for_selector("#screen-body tr", timeout=60000)
            page.wait_for_timeout(400)
            table_text = page.inner_text("#screen-body")
            clocks_text = page.inner_text("#screen-clocks")
            for label in ("가격 오래됨", "가격 시각 미확인", "공시 캐시 오래됨", "계산 결과 오래됨"):
                assert label in table_text, f"스캔 표에 '{label}' 없음"
            assert "가격 · 거래 시각" in clocks_text and "공시 · companyfacts" in clocks_text and "계산 (스캔" in clocks_text
            path = out_dir / f"{vp_name}_fixture_results_states.png"
            page.screenshot(path=str(path))
            result["screenshots"].append(str(path))
            ov = page.evaluate(OVERFLOW_JS)
            assert ov["scrollWidth"] - ov["innerWidth"] <= 1, f"fixture results overflow {vp_name}"

            per_ticker = {}
            for ticker, expected_label, clock_index in (
                ("FRESH", None, None),
                ("OLDPX", "가격 오래됨", 0),
                ("NOPX", "가격 시각 미확인", 0),
                ("OLDFL", "공시 캐시 오래됨", 1),
                ("STALEC", "계산 결과 오래됨", 2),
            ):
                page.fill("#analyze-ticker", ticker)
                page.click("#analyze-run")
                page.wait_for_function(
                    "(t) => { const h = document.querySelector('#view h1'); return h && h.innerText.includes('한눈에 보기') && h.innerText.includes(t) && document.querySelector('#three-clocks'); }",
                    arg=ticker, timeout=60000)
                page.wait_for_timeout(250)
                card_texts = page.eval_on_selector_all("#three-clocks .clock", "els => els.map(e => e.innerText)")
                assert len(card_texts) == 4, f"세 시각 카드 수 {len(card_texts)}"
                labels = ["가격 오래됨", "가격 시각 미확인", "공시 캐시 오래됨", "계산 결과 오래됨"]
                found = [lab for lab in labels if lab in "\n".join(card_texts)]
                if expected_label is None:
                    assert found == [], f"FRESH 에 상태 배지가 있음: {found}"
                else:
                    assert expected_label in card_texts[clock_index], f"{ticker}: {expected_label} 가 {clock_index}번 카드에 없음: {card_texts}"
                    others = [i for i in range(4) if i != clock_index and expected_label in card_texts[i]]
                    assert not others, f"{ticker}: {expected_label} 가 다른 카드에도 붙음 {others}"
                per_ticker[ticker] = {"badges": found, "price_main": page.inner_text("#three-clocks .clock:nth-child(1) .main"),
                                      "clocks_overflow_x": page.evaluate(OVERFLOW_JS)["scrollWidth"] - width}
                if ticker in ("OLDPX", "NOPX", "STALEC") and vp_name == "pc_1280":
                    p = out_dir / f"{vp_name}_fixture_overview_{ticker.lower()}.png"
                    page.screenshot(path=str(p))
                    result["screenshots"].append(str(p))
            # DCF 가 채워지는 fixture(FRESH)에서 가격·차트 DCF 블록·미연결 차트 표시 확인
            if vp_name == "pc_1280":
                page.goto(base_fixture + "/#/analysis/price?ticker=FRESH", wait_until="networkidle")
                page.wait_for_function("() => { const h=document.querySelector('#view h1'); return h && h.innerText.includes('가격·차트') && h.innerText.includes('FRESH'); }", timeout=30000)
                page.wait_for_timeout(500)
                price_text = page.inner_text("#view")
                for token in ("DCF 내재가치 · 안전마진", "외부 입력 2개", "계산값 2개", "모델 설정 5개", "시나리오",
                              "미검증 가설 (백테스트 전)", "가격 이력·캔들 차트 — 미연결("):
                    assert token in price_text, f"fixture 가격·차트에 '{token}' 없음"
                p = out_dir / "pc_1280_fixture_price_dcf.png"
                page.screenshot(path=str(p))
                result["screenshots"].append(str(p))
                result["checks"]["price_dcf_blocks"] = True
            result["checks"][vp_name] = {"results_badges": True, "per_ticker": per_ticker}
        except AssertionError as exc:
            result["errors"].append(f"{vp_name} ASSERT: {exc}")
        except Exception as exc:  # noqa: BLE001
            result["errors"].append(f"{vp_name} {type(exc).__name__}: {exc}")
        finally:
            context.close()
        for e in errors:
            result["errors"].append(f"{vp_name} {e}")
    return result


def copy_docs_screenshots(out_dir: Path, docs_dir: Path) -> list[str]:
    docs_dir.mkdir(parents=True, exist_ok=True)
    copied = []
    for vp, labels in DOCS_SHOTS.items():
        for label in labels:
            src = out_dir / f"{vp}_{label}.png"
            if src.exists():
                dst = docs_dir / src.name
                shutil.copy2(src, dst)
                copied.append(str(dst))
    # fixture 상태 스크린샷도 커밋 증거로 복사
    for src in sorted(out_dir.glob("*_fixture_*.png")):
        dst = docs_dir / src.name
        shutil.copy2(src, dst)
        copied.append(str(dst))
    return copied


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="5단계 UI Playwright 검증")
    ap.add_argument("--bundle", default="/workspace/downloads/stage3-frozen-inputs-238ca5d.zip")
    ap.add_argument("--out-dir", type=Path, default=Path("/workspace/downloads/stage5_ui_screenshots"))
    ap.add_argument("--docs-dir", type=Path, default=ROOT / "docs" / "reviews" / "stage5_screenshots")
    ap.add_argument("--work-dir", type=Path, default=Path("/workspace/tmp/stage5_verify"))
    ap.add_argument("--no-docs-copy", action="store_true")
    args = ap.parse_args(argv[1:])

    out_dir = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    args.work_dir.mkdir(parents=True, exist_ok=True)
    if not Path(args.bundle).exists():
        raise SystemExit(f"고정 입력 번들 없음: {args.bundle}")

    port_frozen = free_port()
    port_fixture = free_port()
    frozen_proc = start_server("frozen", args.bundle, port_frozen, args.work_dir / "frozen_cache",
                               args.work_dir / "journal_frozen.json")
    fixture_proc = start_server("fixture", None, port_fixture, args.work_dir / "fixture_cache",
                                args.work_dir / "journal_fixture.json")
    base_frozen = f"http://127.0.0.1:{port_frozen}"
    base_fixture = f"http://127.0.0.1:{port_fixture}"
    report: dict = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S %Z"),
        "bundle": str(args.bundle), "servers": {"frozen": base_frozen, "fixture": base_fixture},
        "viewports": {}, "fixture": {},
    }
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
            for name, width, height in VIEWPORTS:
                print(f"[viewport] {name} {width}x{height}", flush=True)
                report["viewports"][name] = check_viewport(browser, base_frozen, base_fixture, name, width, height, out_dir, report)
            print("[fixture] stale/미확인 상태", flush=True)
            report["fixture"] = check_fixture(browser, base_fixture, out_dir, report)
            browser.close()
    finally:
        for proc in (frozen_proc, fixture_proc):
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except Exception:  # noqa: BLE001
                proc.kill()

    ok = True
    for name, res in report["viewports"].items():
        good = ("error" not in res) and not res["console_errors"] and not res["overflow"] and not res["clipped"] and not res["sensitive"]
        ok = ok and good
        res["ok"] = good
    fixture_ok = not report["fixture"].get("errors")
    report["fixture"]["ok"] = fixture_ok
    ok = ok and fixture_ok
    report["ok"] = ok
    if ok and not args.no_docs_copy:
        report["docs_screenshots"] = copy_docs_screenshots(out_dir, args.docs_dir)
        report["docs_dir"] = str(args.docs_dir)

    report_path = out_dir / "stage5_ui_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    summary = {"ok": ok, "report": str(report_path)}
    for name, res in report["viewports"].items():
        summary[name] = {"ok": res.get("ok"), "error": res.get("error"),
                         "console_errors": res["console_errors"][:3],
                         "overflow": len(res["overflow"]), "clipped": len(res["clipped"]),
                         "sensitive": len(res["sensitive"]),
                         "checks": sorted(res["checks"].keys())}
    summary["fixture"] = {"ok": fixture_ok, "errors": report["fixture"].get("errors", [])[:5]}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
