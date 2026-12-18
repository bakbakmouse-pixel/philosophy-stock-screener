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

        # 운영 진단 — 미인증이므로 공개 링크 0건 · 주소 직접 진입은 차단 안내만(Dot 지적 3건-②)
        assert page.locator('a[href="#/ops"]').count() == 0, "공개 화면에 #/ops 링크가 남아 있음"
        assert page.locator('footer a[data-nav-route="ops"]').count() == 0, "푸터에 운영 진단 링크가 남아 있음"
        page.goto(base_frozen + "/#/ops", wait_until="networkidle")
        page.wait_for_selector("#ops-gate", timeout=15000)
        ops_text = page.inner_text("#view")
        assert "운영 진단" in page.inner_text("#view h1") and "접근 차단" in page.inner_text("#view h1")
        assert "운영자 인증 필요" in ops_text, "차단 안내가 없음"
        assert not SENSITIVE.findall(ops_text), "운영 진단 차단 화면에 이메일 원문 노출"
        assert "/workspace" not in ops_text and "/home/" not in ops_text, "운영 진단 차단 화면에 서버 전체 경로 노출"
        ops_html = page.inner_html("#view")
        for leaked in ("edgar_identity", "write_protection", "schema_version", "server_time", "ops-unlock", "ops-refresh"):
            assert leaked not in ops_html, f"미인증 진입인데 진단 상세('{leaked}')가 렌더됨"
        ov = measure("ops")
        sweep.append({"route": "ops", "h1": page.inner_text("#view h1"), "overflow_x": ov["scrollWidth"] - ov["innerWidth"],
                      "clipped": len(ov["clipped"]), "num_clipped": len(ov["num_clipped"])})
        shot("ops")
        result["checks"]["ops_no_public_link"] = True
        result["checks"]["ops_direct_entry_blocked"] = True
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


def check_dot_fixes(browser, base_frozen: str, base_fixture: str, out_dir: Path, report: dict) -> dict:
    """Dot 지적 3건 실조작 회귀(PC 1280).

    ① 연간 수치 클릭 → 지표+회계연도 → 그 연도 행만 강조 + accn 없으면 '원공시 미확인'
    ①b 연간·제외된 분기 현금 값이 같은 사례(KDP FY2017-09-30) → 출처 확인 불가 시 링크·배지 내림
    ② 공개 화면 #/ops 링크 0건 · #/ops 직접 진입은 차단 안내만
    ③ 'FCF 대리지표' 표기 + 공시 근거 Owner Earnings / DCF 입력 구분
    """
    result: dict = {"checks": {}, "screenshots": [], "errors": []}
    context, page, errors = new_page(browser, 1280, 800)
    ticker = "ADM"
    sys.path.insert(0, str(ROOT / "tests"))
    import stage5_virtual_inputs as V  # noqa: PLC0415

    def shot(label: str) -> None:
        path = out_dir / f"dotfix_{label}.png"
        page.screenshot(path=str(path))
        result["screenshots"].append(str(path))

    try:
        # ── ① 연간 수치 클릭 → 지표+회계연도 → 그 연도 행만 강조 ──
        page.goto(base_frozen + f"/#/analysis/financials?ticker={ticker}", wait_until="networkidle")
        page.wait_for_selector('#view .metric-btn[data-metric-key="annual_ocf"]', timeout=90000)
        page.wait_for_timeout(300)
        years = page.eval_on_selector_all(
            '#view .metric-btn[data-metric-key="annual_ocf"]',
            "els => els.map(e => e.getAttribute('data-metric-year'))")
        assert len(years) >= 2 and len(set(years)) == len(years), f"연간 OCF 연도 셀 이상: {years}"
        picked = [years[0], years[-1]]
        per_year: dict = {}
        for fy in picked:
            page.locator(f'#view .metric-btn[data-metric-key="annual_ocf"][data-metric-year="{fy}"]').first.click()
            page.wait_for_selector(f'[data-evidence-row="annual_ocf|{fy}"].highlighted', timeout=60000)
            page.wait_for_timeout(300)
            hash_value = page.evaluate("location.hash")
            assert "analysis/evidence" in hash_value and "metric=annual_ocf" in hash_value and f"fy={fy}" in hash_value, hash_value
            assert page.locator(".highlighted").count() == 1, "강조된 행이 1개가 아님"
            focused = page.evaluate("() => document.activeElement ? document.activeElement.getAttribute('data-evidence-row') : null")
            assert focused == f"annual_ocf|{fy}", f"포커스가 해당 연도 행이 아님: {focused}"
            row = page.locator(f'[data-evidence-row="annual_ocf|{fy}"]')
            row_text = row.inner_text()
            assert "원공시 미확인" in row_text and "내렸음" in row_text, f"{fy} 행에 원공시 미확인/내렸음이 없음: {row_text[:140]}"
            assert row.locator("a").count() == 0, "accn 이 없는데 공시 링크가 붙음(최신 분기·TTM 대체 의심)"
            in_view = page.evaluate(
                """(k) => { const el = document.querySelector('[data-evidence-row="' + k + '"]');
                    const r = el.getBoundingClientRect(); return r.top < window.innerHeight && r.bottom > 0; }""",
                f"annual_ocf|{fy}")
            assert in_view, "강조된 연도 행이 화면 안으로 스크롤되지 않음"
            per_year[fy] = {"focused": focused, "row_text": row_text.replace("\n", " ")[:90]}
            if fy == picked[0]:
                shot("annual_ocf_" + fy)
                page.go_back()
                page.wait_for_selector('#view .metric-btn[data-metric-key="annual_ocf"]', timeout=60000)
                page.wait_for_timeout(300)
        assert per_year[picked[0]]["focused"] != per_year[picked[1]]["focused"], "두 연도가 같은 행을 강조"
        result["checks"]["annual_click_year_rows"] = {"ticker": ticker, "rows": per_year}

        # ── ①b 연간 현금과 제외된 분기 현금 값이 같은 사례(출처 확인 불가 시 내림) ──
        with urllib.request.urlopen(base_frozen + "/api/analyze/KDP", timeout=180) as resp:
            kdp = json.loads(resp.read().decode("utf-8"))
        kdp_years = (kdp.get("financials") or {}).get("years") or []

        def _cash_case(y: dict, annual: bool) -> bool:
            form = y.get("cash__form") or ""
            if y.get("cash") is None or not y.get("cash__accn"):
                return False
            if str(y.get("cash__period_end") or "")[:10] != str(y.get("period_end") or "")[:10]:
                return False
            return (form in ("10-K", "10-K/A")) is annual

        non_annual = [y for y in kdp_years if _cash_case(y, annual=False)]
        annual_cases = [y for y in kdp_years if _cash_case(y, annual=True)]
        assert non_annual, "번들에 '연간 값 + 분기(10-Q) 출처 현금' 사례가 없어 회귀 대조 불가"
        assert annual_cases, "번들에 '연간 값 + 연간(10-K) 출처 현금' 대조 사례가 없음"
        fy_bad = str(non_annual[0]["period_end"])[:10]
        fy_ok = str(annual_cases[0]["period_end"])[:10]
        accn_bad = str(non_annual[0]["cash__accn"])
        page.goto(base_frozen + f"/#/analysis/evidence?ticker=KDP&metric=annual_cash&fy={fy_bad}", wait_until="networkidle")
        page.wait_for_selector(f'[data-evidence-row="annual_cash|{fy_bad}"].highlighted', timeout=90000)
        page.wait_for_timeout(300)
        bad_row = page.locator(f'[data-evidence-row="annual_cash|{fy_bad}"]')
        bad_text = bad_row.inner_text()
        assert "원공시 미확인" in bad_text and "내렸음" in bad_text, f"분기 출처 연간 현금에 내림 표시 없음: {bad_text[:160]}"
        assert bad_row.locator("a").count() == 0, "분기 출처인데 연간 현금에 공시 링크가 붙음"
        assert "10-Q" in bad_text, f"내림 사유에 출처 서식이 없음: {bad_text[:160]}"
        ok_row = page.locator(f'[data-evidence-row="annual_cash|{fy_ok}"]')
        ok_text = ok_row.inner_text()
        assert ok_row.locator("a").count() == 1, f"연간(10-K) 출처 현금에 공시 링크가 없음: {ok_text[:160]}"
        assert "공시 연결" in ok_text, f"연간(10-K) 출처 현금에 공시 연결 배지가 없음: {ok_text[:160]}"
        digits = re.sub(r"[^0-9]", "", accn_bad)
        leaked = page.evaluate(
            """(d) => Array.from(document.querySelectorAll('#view [data-evidence-metric="annual_cash"] a')).some(el => (el.getAttribute('href')||'').indexOf(d) >= 0)""",
            digits)
        assert not leaked, "분기(10-Q) 접수번호가 연간 현금 공시 칸에 링크로 남아 있음"
        card_links = page.locator('#view [data-evidence-metric="annual_cash"] a').count()
        assert card_links == len(annual_cases), f"연간 현금 카드 공시 링크 수 {card_links} != 연간(10-K) 출처 연도 수 {len(annual_cases)}"
        shot("annual_cash_kdp_" + fy_bad)
        result["checks"]["annual_cash_source_case"] = {
            "ticker": "KDP", "dropped": {"fy": fy_bad, "form": non_annual[0].get("cash__form"),
                                         "accn": accn_bad},
            "linked": {"fy": fy_ok, "form": annual_cases[0].get("cash__form"),
                       "accn": annual_cases[0].get("cash__accn")},
            "annual_cash_card_links": card_links,
        }

        # ── ② 미인증 운영 진단 — 공개 링크 0건 · 직접 진입은 차단 안내만 ──
        for route in ("discover/new", "analysis/overview", "help/calculations"):
            page.goto(base_frozen + f"/#/{route}?ticker={ticker}", wait_until="networkidle")
            page.wait_for_selector("#view h1", timeout=30000)
            ops_links = page.eval_on_selector_all(
                "a", "els => els.map(e => e.getAttribute('href') || '').filter(h => h.indexOf('ops') >= 0)")
            assert not ops_links, f"{route} 공개 화면에 ops 링크: {ops_links}"
        page.goto(base_frozen + "/#/ops", wait_until="networkidle")
        page.wait_for_selector("#ops-gate", timeout=30000)
        gate_text = page.inner_text("#view")
        gate_html = page.inner_html("#view")
        assert "운영 진단" in page.inner_text("#view h1") and "접근 차단" in page.inner_text("#view h1")
        assert "운영자 인증 필요" in gate_text
        for leaked_token in ("edgar_identity", "write_protection", "schema_version", "server_time",
                             "ops-unlock", "ops-refresh", "워치 대상"):
            assert leaked_token not in gate_html, f"미인증 #/ops 에 진단 상세('{leaked_token}')가 렌더됨"
        shot("ops_gate")
        result["checks"]["ops_unauthenticated"] = {"public_ops_links": 0, "gate_text": gate_text.replace("\n", " ")[:110]}

        # ── ③ FCF 대리지표 / 공시 근거 Owner Earnings / DCF 입력 구분 ──
        page.goto(base_frozen + f"/#/analysis/financials?ticker={ticker}", wait_until="networkidle")
        page.wait_for_selector('#view .metric-btn[data-metric-key="annual_ocf"]', timeout=90000)
        page.wait_for_timeout(300)
        fin_text = page.inner_text("#view")
        for token in ("FCF 대리지표 (OCF − CapEx)", "Owner Earnings (공시 근거)", "DCF 입력", "OCF TTM − CapEx TTM(1986 Owner Earnings 아님)"):
            assert token in fin_text, f"핵심 재무 화면에 '{token}' 없음"
        for wrong in ("Owner Earnings(TTM)", "Owner Earnings (OCF−CapEx)"):
            assert wrong not in fin_text, f"OCF−CapEx 를 '{wrong}' 로 표기"
        shot("fcf_proxy_labels")
        page.goto(base_frozen + f"/#/analysis/price?ticker={ticker}", wait_until="networkidle")
        page.wait_for_selector("#view h1", timeout=60000)
        page.wait_for_timeout(400)
        price_text = page.inner_text("#view")
        assert "OE 수익률" not in price_text and "OE 스프레드" not in price_text, "가격·차트에 OE 약어 표기 잔존"
        assert "FCF 대리지표 수익률" in price_text and "FCF 대리지표 스프레드" in price_text
        # DCF 가 계산되는 고정 입력(fixture FRESH)에서 기준 DCF 입력(1986 OE 5년 평균) vs 참고용 FCF 대리지표 구분을 실제 렌더로 확인
        with urllib.request.urlopen(base_fixture + "/api/analyze/FRESH", timeout=120) as resp:
            fresh = json.loads(resp.read().decode("utf-8"))
        fresh_dcf = (fresh.get("valuation") or {}).get("dcf") or {}
        fresh_oe = (fresh_dcf.get("cash_flow_inputs") or {}).get("oe_1986_5y_average")
        fresh_proxy = (fresh_dcf.get("assumptions") or {}).get("owner_earnings_ttm_proxy_a")
        assert fresh_dcf.get("status") == "ok" and fresh_proxy is not None, "fixture FRESH DCF 입력 없음"
        page.goto(base_fixture + "/#/analysis/price?ticker=FRESH", wait_until="networkidle")
        page.wait_for_function("() => { const h=document.querySelector('#view h1'); return h && h.innerText.includes('가격·차트') && h.innerText.includes('FRESH'); }", timeout=60000)
        page.wait_for_timeout(500)
        dcf_text = page.inner_text("#view")
        assert "기준 DCF 입력: 1986 OE 5년 평균" in dcf_text, "기준 DCF 입력 표기가 없음"
        assert "참고용 FCF 대리지표: OCF−CapEx TTM" in dcf_text, "참고용 FCF 대리지표 표기가 없음"
        assert "valuation.dcf.cash_flow_inputs.oe_1986_5y_average" in dcf_text
        assert "assumptions.owner_earnings_ttm)" not in dcf_text, "없는 구버전 필드를 DCF 입력으로 표시"
        if fresh_oe is not None:
            assert V.js_fmt_money(fresh_oe) in dcf_text, "1986 OE 5년 평균 값이 화면에 없음"
            assert V.js_fmt_money(fresh_proxy) in dcf_text, "OCF−CapEx TTM 값이 화면에 없음"
        shot("dcf_input_label")
        result["checks"]["fcf_proxy_vs_owner_earnings"] = {
            "oe_1986_5y_average": V.js_fmt_money(fresh_oe), "ocf_minus_capex_ttm": V.js_fmt_money(fresh_proxy)}
    except AssertionError as exc:
        result["errors"].append(f"ASSERT: {exc}")
    except Exception as exc:  # noqa: BLE001
        result["errors"].append(f"{type(exc).__name__}: {exc}")
    finally:
        context.close()
    result["console_errors"] = list(errors)
    return result


def check_cash_dcf_inputs(browser, base_frozen: str, base_fixture: str, out_dir: Path, report: dict) -> dict:
    """일반 현금 근거 카드 출처 검증 + 기준 DCF 입력(oe_1986_5y_average) 구분 — PC 1280.

    ① 가상 입력: 연간 10-K 현금 300 · 제외된 10-Q 현금 300 (금액 같음) · 실제 채택은 연간인데
       evidence 대표 링크·출처 배열이 제외된 분기(10-Q)를 가리킨다 → 링크 0건·검증 배지 내림·원공시 미확인
    ①b 대조군: 실제 최신 분기(10-Q) 현금이 채택되고 값-출처가 일치 → 링크·검증 배지 유지
    ② 실제 엔진 응답에서 oe_1986_5y_average 와 OCF−CapEx TTM 이 서로 다를 때
       '기준 DCF 입력: 1986 OE 5년 평균' vs '참고용 FCF 대리지표: OCF−CapEx TTM' 을 각각 맞는 값으로 표시
    """
    sys.path.insert(0, str(ROOT / "tests"))
    import stage5_virtual_inputs as V  # noqa: PLC0415

    result: dict = {"checks": {}, "screenshots": [], "errors": []}
    context, page, errors = new_page(browser, 1280, 800)
    mismatched = V.virtual_mismatched_cash_analysis()
    control = V.quarterly_cash_analysis()
    dcf_split = V.fixture_analysis()

    def json_handler(payload: dict):
        def handler(route) -> None:
            route.fulfill(status=200, content_type="application/json",
                          body=json.dumps(payload, ensure_ascii=False))
        return handler

    page.route("**/api/analyze/CASHVIRT*", json_handler(mismatched))
    page.route("**/api/analyze/CASHSNAP*", json_handler(control))
    page.route("**/api/analyze/DCFSPLIT*", json_handler(dcf_split))

    def shot(label: str) -> None:
        path = out_dir / f"cashdcf_{label}.png"
        page.screenshot(path=str(path))
        result["screenshots"].append(str(path))

    def element_shot(locator, label: str) -> None:
        path = out_dir / f"cashdcf_{label}.png"
        locator.screenshot(path=str(path))
        result["screenshots"].append(str(path))

    def dd_texts(label: str) -> list[str]:
        return page.evaluate(
            """(label) => Array.from(document.querySelectorAll('#view .kv dt'))
                 .filter(d => d.textContent.trim() === label)
                 .map(d => d.nextElementSibling ? d.nextElementSibling.textContent.replace(/\\s+/g, ' ').trim() : null)""",
            label)

    def wait_evidence(ticker: str) -> None:
        page.goto(base_fixture + f"/#/analysis/evidence?ticker={ticker}", wait_until="networkidle")
        page.wait_for_selector("#ev-cash", timeout=90000)
        page.wait_for_timeout(350)

    q_digits = re.sub(r"[^0-9]", "", V.Q_ACCN)
    try:
        # ── ① 가상 입력: 금액은 같고(300/300) 채택은 연간, evidence 는 제외된 분기(10-Q) ──
        wait_evidence("CASHVIRT")
        cash = page.locator("#ev-cash")
        text = cash.inner_text()
        card_links = cash.locator("a").count()
        assert card_links == 0, f"채택 출처 불일치인데 현금 카드에 링크가 {card_links}건 남음"
        assert "원공시 미확인" in text, f"원공시 미확인 표시 없음: {text[:200]}"
        assert "내렸음" in text, "내렸음 배지 없음"
        assert "검증됨 (verified)" not in text and "값 있음·미검증 (value_present)" not in text, \
            "검증 배지가 내려지지 않음"
        value_text = V.js_fmt_money(300e6)
        assert value_text in text, f"채택 금액 {value_text} 표시 없음: {text[:200]}"
        assert "10-Q" in text, "내림 사유에 출처 서식(10-Q)이 없음"
        leaked = page.evaluate(
            """(d) => Array.from(document.querySelectorAll('#ev-cash a'))
                 .some(a => ((a.getAttribute('href') || '') + (a.textContent || '')).indexOf(d) >= 0)""",
            q_digits)
        assert not leaked, "제외된 분기(10-Q) 접수번호가 현금 카드 링크로 남음"
        shot("cash_virtual_300_vs_excluded_10q_300")
        element_shot(page.locator("#ev-cash"), "cash_virtual_card")
        result["checks"]["cash_virtual_annual_300_vs_excluded_10q_300"] = {
            "ticker": "CASHVIRT", "value_shown": value_text, "card_links": card_links,
            "adopted_basis": mismatched["evidence"]["metrics"]["cash"]["source_basis"],
            "evidence_form": mismatched["evidence"]["metrics"]["cash"]["form"],
            "evidence_accn": mismatched["evidence"]["metrics"]["cash"]["accn"],
            "card_text": text.replace("\n", " ")[:220],
        }

        # ── ①b 대조군: 최신 분기(10-Q) 현금 채택 + 출처 일치 → 링크·검증 배지 유지 ──
        wait_evidence("CASHSNAP")
        cash = page.locator("#ev-cash")
        text = cash.inner_text()
        # 대표 링크(accn) + 출처 배열 항목 링크 = 2건(모두 같은 분기 접수번호)
        hrefs = cash.locator("a").evaluate_all("els => els.map(e => e.getAttribute('href') || '')")
        assert len(hrefs) == 2, f"출처가 맞는 분기 현금인데 링크가 {len(hrefs)}건: {hrefs}"
        for href in hrefs:
            assert q_digits in re.sub(r"[^0-9]", "", href), f"채택 분기 접수번호 링크가 아님: {href}"
        assert "원공시 미확인" not in text, f"출처가 맞는데 원공시 미확인 표시: {text[:200]}"
        status = control["evidence"]["metrics"]["cash"].get("verification_status")
        status_label = {"verified": "검증됨 (verified)", "value_present": "값 있음·미검증 (value_present)",
                        "mismatch": "불일치 (mismatch)"}.get(status, status)
        assert status_label in text, f"검증 배지({status_label}) 유지 안 됨: {text[:200]}"
        control_value = V.js_fmt_money(control["evidence"]["metrics"]["cash"]["value"])
        assert control_value in text, f"채택 금액 {control_value} 표시 없음"
        shot("cash_control_quarterly_kept")
        element_shot(page.locator("#ev-cash"), "cash_control_card")
        result["checks"]["cash_control_quarterly_source_matches"] = {
            "ticker": "CASHSNAP", "value_shown": control_value, "card_links": len(hrefs),
            "badge": status_label, "hrefs": hrefs,
        }

        # ── ①c 실제 고정 입력 종목의 현금 카드는 링크 유지(과잉 내림 0건) ──
        real_cases = {}
        for real_ticker in ("ADM", "KO", "KDP"):
            page.goto(base_frozen + f"/#/analysis/evidence?ticker={real_ticker}", wait_until="networkidle")
            page.wait_for_selector("#ev-cash", timeout=120000)
            page.wait_for_timeout(350)
            cash = page.locator("#ev-cash")
            text = cash.inner_text()
            links = cash.locator("a").count()
            assert links >= 1, f"{real_ticker} 현금 카드 링크가 사라짐(과잉 내림): {text[:200]}"
            assert "원공시 미확인" not in text, f"{real_ticker} 출처가 맞는 현금 카드가 내려감: {text[:200]}"
            real_cases[real_ticker] = {"links": links, "text": text.replace("\n", " ")[:150]}
        shot("cash_real_frozen_kept")
        result["checks"]["cash_real_cases_kept"] = real_cases

        # ── ② 기준 DCF 입력 vs 참고용 FCF 대리지표 — 값이 다른 실제 엔진 응답 ──
        dcf = dcf_split["valuation"]["dcf"]
        oe_value = dcf["cash_flow_inputs"]["oe_1986_5y_average"]
        proxy_value = dcf["assumptions"]["owner_earnings_ttm_proxy_a"]
        assert oe_value is not None and proxy_value is not None and oe_value != proxy_value
        oe_text = V.js_fmt_money(oe_value)
        proxy_text = V.js_fmt_money(proxy_value)
        assert oe_text != proxy_text, "두 표시값이 같아 구분 검증이 성립하지 않음"

        page.goto(base_fixture + "/#/analysis/price?ticker=DCFSPLIT", wait_until="networkidle")
        page.wait_for_selector("#view h1", timeout=90000)
        page.wait_for_timeout(500)
        h1 = page.inner_text("#view h1")
        assert "가격·차트" in h1 and "DCFSPLIT" in h1, f"가격·차트 진입 실패: {h1}"
        base_dd = dd_texts("기준 DCF 입력: 1986 OE 5년 평균")
        proxy_dd = dd_texts("참고용 FCF 대리지표: OCF−CapEx TTM")
        assert len(base_dd) == 1, f"기준 DCF 입력 행 수 {len(base_dd)}"
        assert len(proxy_dd) == 1, f"참고용 FCF 대리지표 행 수 {len(proxy_dd)}"
        assert oe_text in base_dd[0], f"기준 DCF 입력에 1986 OE 5년 평균 값({oe_text}) 이 없음: {base_dd[0][:200]}"
        assert proxy_text not in base_dd[0], "기준 DCF 입력에 FCF 대리지표 값이 섞임"
        assert proxy_text in proxy_dd[0], f"참고용 FCF 대리지표에 TTM 값({proxy_text}) 이 없음: {proxy_dd[0][:200]}"
        assert oe_text not in proxy_dd[0], "참고용 FCF 대리지표에 1986 OE 값이 섞임"
        assert "valuation.dcf.cash_flow_inputs.oe_1986_5y_average" in base_dd[0]
        assert "assumptions.owner_earnings_ttm_proxy_a" in proxy_dd[0]
        price_text = page.inner_text("#view")
        assert "외부 입력 2개" in price_text and "모델 설정 5개" in price_text and "시나리오" in price_text
        shot("dcf_input_oe1986_vs_fcf_proxy")
        element_shot(page.locator("#view .card").filter(has_text="DCF 내재가치").first, "dcf_card")
        result["checks"]["dcf_input_oe1986_5y_average_vs_fcf_proxy"] = {
            "ticker": "DCFSPLIT", "oe_1986_5y_average": oe_text, "ocf_minus_capex_ttm": proxy_text,
            "base_input_row": base_dd[0][:200], "proxy_row": proxy_dd[0][:200],
        }

        # 네 화면 모두 같은 기준 입력 경로 — 핵심 재무·연도별 추세 / 원공시·검산 / 도움말(계산 규칙)
        page.goto(base_fixture + "/#/analysis/financials?ticker=DCFSPLIT", wait_until="networkidle")
        page.wait_for_selector('#view .metric-btn[data-metric-key="annual_ocf"]', timeout=90000)
        page.wait_for_timeout(300)
        fin_text = page.inner_text("#view")
        for token in ("valuation.dcf.cash_flow_inputs.oe_1986_5y_average", "기준", "참고용 FCF 대리지표",
                      "FCF 대리지표(TTM) · 참고용(DCF 입력 아님)"):
            assert token in fin_text, f"핵심 재무에 '{token}' 없음"
        shot("financials_dcf_input_note")

        wait_evidence("DCFSPLIT")
        ev_text = page.inner_text("#view")
        for token in ("valuation.dcf.cash_flow_inputs.oe_1986_5y_average", "기준 DCF 입력",
                      "참고용 FCF 대리지표(TTM)"):
            assert token in ev_text, f"원공시·검산에 '{token}' 없음"
        assert oe_text in ev_text, "원공시·검산에 1986 OE 5년 평균 값이 없음"
        shot("evidence_dcf_input_row")

        page.goto(base_fixture + "/#/help/calculations", wait_until="networkidle")
        page.wait_for_selector("#view h1", timeout=60000)
        page.wait_for_timeout(300)
        help_text = page.inner_text("#view")
        for token in ("valuation.dcf.cash_flow_inputs.oe_1986_5y_average", "1986 OE 평균",
                      "참고용 FCF 대리지표", "구버전 필드"):
            assert token in help_text, f"도움말(계산 규칙)에 '{token}' 없음"
        shot("help_calculations_dcf_input")
        result["checks"]["dcf_input_path_on_four_screens"] = True
    except AssertionError as exc:
        result["errors"].append(f"ASSERT: {exc}")
    except Exception as exc:  # noqa: BLE001
        result["errors"].append(f"{type(exc).__name__}: {exc}")
    finally:
        context.close()
    result["console_errors"] = list(errors)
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
    # 현금 출처·기준 DCF 입력 회귀 스크린샷
    for src in sorted(out_dir.glob("cashdcf_*.png")):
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
    ap.add_argument("--only", choices=("all", "dot", "cashdcf"), default="all",
                    help="dot = Dot 지적 3건 검사만, cashdcf = 현금 출처·기준 DCF 입력 검사만(디버그·재실행용)")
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
            if args.only == "all":
                for name, width, height in VIEWPORTS:
                    print(f"[viewport] {name} {width}x{height}", flush=True)
                    report["viewports"][name] = check_viewport(browser, base_frozen, base_fixture, name, width, height, out_dir, report)
                print("[fixture] stale/미확인 상태", flush=True)
                report["fixture"] = check_fixture(browser, base_fixture, out_dir, report)
            print("[dot-fixes] ①연간 연도 행 ②미인증 ops ③FCF 대리지표", flush=True)
            report["dot_fixes"] = check_dot_fixes(browser, base_frozen, base_fixture, out_dir, report)
            if args.only in ("all", "cashdcf"):
                print("[cash-dcf] ①현금 출처(가상 300/300)·최신 분기 대조 ②기준 DCF 입력 vs FCF 대리지표", flush=True)
                report["cash_dcf_inputs"] = check_cash_dcf_inputs(browser, base_frozen, base_fixture, out_dir, report)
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
    fixture_ok = not report.get("fixture", {}).get("errors")
    if report.get("fixture") is not None:
        report["fixture"]["ok"] = fixture_ok
    else:
        fixture_ok = True
    dot_ok = not report["dot_fixes"].get("errors") and not report["dot_fixes"]["console_errors"]
    report["dot_fixes"]["ok"] = dot_ok
    cash_dcf = report.get("cash_dcf_inputs")
    cash_dcf_ok = True if cash_dcf is None else (not cash_dcf.get("errors") and not cash_dcf["console_errors"])
    if cash_dcf is not None:
        cash_dcf["ok"] = cash_dcf_ok
    ok = ok and fixture_ok and dot_ok and cash_dcf_ok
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
    summary["dot_fixes"] = {"ok": dot_ok, "errors": report["dot_fixes"].get("errors", [])[:5],
                            "console_errors": report["dot_fixes"]["console_errors"][:3],
                            "checks": report["dot_fixes"].get("checks", {})}
    if cash_dcf is not None:
        summary["cash_dcf_inputs"] = {"ok": cash_dcf_ok, "errors": cash_dcf.get("errors", [])[:5],
                                     "console_errors": cash_dcf["console_errors"][:3],
                                     "checks": cash_dcf.get("checks", {})}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
