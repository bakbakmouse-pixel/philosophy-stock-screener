"""5단계 PC·모바일 화면 개편 — 정적 UI 계약·라우팅·정직성·사례 카드 API 테스트.

실제 브라우저 조작·넓이 검사는 `scripts/stage5_verify_ui.py`(Playwright)가 담당하고,
이 파일은 pytest 안에서 고정하는 구조 계약만 확인한다(네트워크 없음).
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import api_v3.app as app_module
from api_v3.app import INDEX_FILE, create_app
from screener_v3 import config

ROOT = Path(config.ROOT)
HTML = INDEX_FILE.read_text(encoding="utf-8")

EXPECTED_NAV = [
    ("기업 발굴", ["새 후보 찾기", "스캔 결과", "관심목록"]),
    ("기업 분석", ["한눈에 보기", "핵심 재무·연도별 추세", "가격·차트", "원공시·검산", "반대 근거·다음 확인"]),
    ("판단 기록", ["저장한 투자 논지", "새 공시 이후 달라진 점", "과거 사례 2024 HD·LOW", "2026 Q3 스냅샷"]),
    ("도움말", ["검증 등급", "계산 규칙", "라이선스"]),
]


def _nav_html() -> str:
    match = re.search(r'<nav class="side-nav"[^>]*>(.*?)</nav>', HTML, re.S)
    assert match, "side-nav 가 없습니다"
    return match.group(1)


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_app())


# ---------------------------------------------------------------------------
# 1. 메뉴 구조 — PC 좌측 고정 / 모바일 접는 메뉴, 이름·순서 완전 동일
# ---------------------------------------------------------------------------
def test_side_nav_has_exact_groups_names_and_order():
    nav = _nav_html()
    groups = re.findall(r'<div class="nav-group[^"]*"[^>]*aria-labelledby="([^"]+)">(.*?)</div>', nav, re.S)
    assert [g[0] for g in groups] == ["nav-title-discover", "nav-title-analysis", "nav-title-journal", "nav-title-help"]
    for (_, expected), (_, body) in zip(EXPECTED_NAV, groups):
        labels = re.findall(r'data-nav-route="[^"]+"[^>]*>([^<]+)</a>', body)
        assert labels == expected


def test_routes_in_nav_match_expected_screens():
    nav = _nav_html()
    routes = re.findall(r'data-nav-route="([^"]+)"', nav)
    assert routes == [
        "discover/new", "discover/results", "discover/watchlist",
        "analysis/overview", "analysis/financials", "analysis/price", "analysis/evidence", "analysis/counter",
        "journal/saved", "journal/changes", "journal/case2024", "journal/q3-2026",
        "help/verification", "help/calculations", "help/license",
    ]
    # 14개 세부 화면(발굴3·분석5·기록3·도움말3) + 별도 항목 2026 Q3 스냅샷 = 15항목
    assert len(routes) == 15


def test_help_menu_is_visually_separated_secondary_and_ops_outside_menu():
    nav = _nav_html()
    assert 'class="nav-group nav-help"' in nav
    assert "보조 메뉴" in nav
    # 운영 진단은 14개 메뉴 밖 — 사이드 메뉴에 없다
    assert "ops" not in nav and "운영 진단" not in nav
    # 별도 비메뉴 보조 진입: 푸터 링크
    assert 'class="footer-ops" href="#/ops" data-nav-route="ops"' in HTML


def test_pc_sidebar_and_mobile_drawer_controls_exist():
    assert 'id="side-nav"' in HTML and 'id="menu-toggle"' in HTML
    assert 'id="nav-backdrop"' in HTML
    assert 'aria-controls="side-nav"' in HTML and 'aria-expanded="false"' in HTML
    assert "position: sticky" in HTML          # PC 좌측 고정 메뉴·헤더
    assert "translateX(-105%)" in HTML          # 모바일 접는 드로어(기본 닫힘)
    assert "@media (max-width: 900px)" in HTML
    assert "Esc" in HTML or "Escape" in HTML


def test_old_tab_page_and_fixed_banner_removed():
    # 5단계: 선택한 화면만 표시(긴 페이지 탭 전환 금지), 전역 배너는 도움말>계산 규칙으로 이동(AM-01)
    assert 'id="fixed-banner"' not in HTML
    assert 'data-tab="screen"' not in HTML and 'id="panel-screen"' not in HTML
    assert "가설 통과 목록 · DCF 내재가치는 백테스트 전 미검증 가설" in HTML
    # 선택한 화면만 렌더한다(단일 #view 컨테이너)
    assert re.search(r'<main id="view"[^>]*></main>', HTML)


# ---------------------------------------------------------------------------
# 2. History API 라우팅·뒤로 가기 상태 복원·수치 → 원공시·검산
# ---------------------------------------------------------------------------
def test_history_api_routing_without_browser_storage():
    assert "history.pushState" in HTML and "history.replaceState" in HTML
    assert 'window.addEventListener("popstate"' in HTML
    assert "localStorage" not in HTML and "sessionStorage" not in HTML
    assert "Math.random" not in HTML
    assert "<script src=" not in HTML and "cdn." not in HTML


def test_every_route_is_rendered_in_router():
    route_screens = ["discover/new", "discover/results", "discover/watchlist",
                     "analysis/overview", "analysis/financials", "analysis/price", "analysis/evidence", "analysis/counter",
                     "journal/saved", "journal/changes", "journal/case2024", "journal/q3-2026",
                     "help/verification", "help/calculations", "help/license", "ops"]
    for screen in route_screens:
        assert f'"{screen}"' in HTML, screen
        assert f's === "{screen}"' in HTML or f"'{screen}'" in HTML, screen
    # 모든 화면 제목이 SCREEN_TITLES 에 있다
    for title in ["새 후보 찾기", "스캔 결과", "관심목록", "한눈에 보기", "핵심 재무·연도별 추세", "가격·차트",
                  "원공시·검산", "반대 근거·다음 확인", "저장한 투자 논지", "새 공시 이후 달라진 점",
                  "과거 사례 2024 HD·LOW", "2026 Q3 스냅샷", "검증 등급", "계산 규칙", "라이선스", "운영 진단"]:
        assert title in HTML, title


def test_metric_click_deep_links_to_evidence_and_highlights():
    assert "data-metric-key" in HTML and "data-evidence-metric" in HTML
    assert "function openEvidenceMetric" in HTML and "function highlightMetric" in HTML
    assert 'navigate("analysis/evidence"' in HTML
    # 결과 표 행은 마우스·키보드 모두 연다(Dot 2-② 지적 반영)
    assert 'tabindex="0"' in HTML and 'matches("tr.clickable[data-ticker]")' in HTML
    # 뒤로 가기 복원: 필터·정렬·스크롤·마지막 티커를 history state/resultsView 로 보존
    assert "resultsView" in HTML and "resultsRestoreScroll" in HTML and "fromPop" in HTML
    assert "last-viewed" in HTML


# ---------------------------------------------------------------------------
# 3. 화면 규칙·정직성 (한눈에 보기 4블록, 미연결 N/A, 2026 Q3 분리)
# ---------------------------------------------------------------------------
def test_overview_has_exactly_four_blocks():
    for marker in ["id=\"overview-company\"", "id=\"overview-why\"", "id=\"overview-price\"", "id=\"overview-counter\""]:
        assert marker in HTML, marker
    assert "① 무슨 회사" in HTML and "② 왜 후보/관찰" in HTML
    assert "③ 가격 판단 가능 여부" in HTML and "④ 가장 큰 반론·다음 확인" in HTML
    # 정성 반론·다음 확인은 일반 종목 응답에 없으므로 지어내지 않고 N/A 로 표시
    assert "strongest_counterargument 필드가 없습니다" in HTML
    assert "next_quarter_checks 필드는 일반 종목 응답에 없습니다" in HTML


def test_disconnected_features_are_reported_as_not_connected():
    assert "관심목록 — 미연결(" in HTML
    assert "가격 이력·캔들 차트 — 미연결(" in HTML
    assert "임의 종목 발굴(새 아이디어 탐색)은 서버에 전용 API가 없어" in HTML
    # 연간 공시 accn 미제공도 N/A 로 명시
    assert "accn(접수번호)은 없습니다" in HTML


def test_three_clocks_and_stale_unverified_rules_kept():
    assert "function threeClocksCard" in HTML
    assert "오래됨(stale)" in HTML or "오래됨(stale)은" in HTML
    assert "미확인" in HTML
    assert "가격 시각 미확인" in HTML and "계산 시각 미확인" in HTML
    # 배지 문구는 서버 freshness.badges[].text 를 그대로 렌더한다(하드코딩 아님)
    assert "item && item.text ? item.text" in HTML
    assert "stale_cache" in HTML and "재계산 실패" in HTML
    assert "제출 \" + text.trim() + \" (시각 미제공)" in HTML
    assert "freshBadges" in HTML and "stateBadge" in HTML


def test_q3_snapshot_only_uses_approved_values_and_is_separated():
    # 승인된 10-Q 스냅샷 실측값
    for token in ["43,398M", "22,756M", "5,479M", "2,575M", "12.63%", "11.32%",
                  "12,817M", "7,026M", "996M주", "560M주", "$12.87/주", "$12.55/주",
                  "0001628280-26-075287", "0000060667-26-000130"]:
        assert token in HTML, token
    # 미확인 항목은 표시 대상에서 제외한다고 명시
    assert "비교매출·거래건수/티켓·조정 EPS·연간 가이던스·종가·배수" in HTML
    assert "표시하지 않습니다" in HTML
    # 2024 동결 사례와 분리
    assert "날짜 붙은 별도 스냅샷" in HTML
    assert "2024년 HD·LOW 동결 사례 및 현재 판정과 분리" in HTML


def test_case_2024_screen_uses_single_source_and_marks_frozen_dates():
    assert "/api/case-cards" in HTML
    assert "A(2023-04-28) → B(2024-04-30) 동결 사례" in HTML
    assert "현재 판정이 아닙니다" in HTML
    assert "out/case_cards.json" in HTML
    assert "strongest_counterargument" in HTML and "next_quarter_checks" in HTML


# ---------------------------------------------------------------------------
# 4. 보안·공개 화면 노출 금지
# ---------------------------------------------------------------------------
def test_public_screens_do_not_expose_edgar_contact_or_server_paths():
    # EDGAR_IDENTITY 연락처 원문·서버 절대경로를 공개 화면 텍스트로 넣지 않는다
    assert not re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", HTML)
    assert "/workspace" not in HTML and "/home/" not in HTML
    # 운영 진단에서도 identity 원문은 표시하지 않고 status·warning 만 쓰도록 코드가 명시
    assert "edgar_identity.status" in HTML and "edgar_identity.warning" in HTML
    assert "identity.identity" not in HTML
    # Journal 전체 경로는 마스킹(파일명만)해 진단 화면에도 전체 경로를 표시하지 않는다
    assert "function maskPath" in HTML and "Journal 경로(파일명만)" in HTML
    # 운영 진단은 별도 게이트(비메뉴)
    assert 'id="ops-unlock"' in HTML


def test_legacy_security_ui_contract_kept():
    assert 'id="journal-token"' in HTML and 'type="password"' in HTML
    assert 'id="journal-write-mode"' in HTML
    assert 'headers["Authorization"] = "Bearer " + state.writeToken' in HTML
    for text in ("인증 필요", "읽기 전용", "WRITE_READ_ONLY", "서버 오류", "SCREENER_JOURNAL_PATH", "WRITE_AUTH_REQUIRED"):
        assert text in HTML, text
    assert ".badge.value_present" in HTML
    assert "VERIFICATION_STATUS_LABELS" in HTML and "값 있음·미검증" in HTML
    assert "verificationBadge" in HTML and "value_present" in HTML


# ---------------------------------------------------------------------------
# 5. /api/case-cards — 단일 데이터 원본(out/case_cards.json) 읽기 전용
# ---------------------------------------------------------------------------
def test_case_cards_endpoint_returns_single_source(client: TestClient):
    response = client.get("/api/case-cards")
    assert response.status_code == 200
    body = response.json()
    assert body["schema_version"] == "case-cards-2.0.1"
    assert len(body["cards"]) == 2
    symbols = {card["symbol"] for card in body["cards"]}
    assert symbols == {"HD", "LOW"}
    for card in body["cards"]:
        assert card["observation_dates"]["B"]["trading_date"] == "2024-04-30"
        assert "strongest_counterargument" in card and "next_quarter_checks" in card
    # /api 정보 목록에도 추가된 읽기 전용 엔드포인트가 보인다
    info = client.get("/api").json()
    assert "/api/case-cards" in info["endpoints"]


def test_case_cards_endpoint_404_when_file_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(app_module, "CASE_CARDS_FILE", tmp_path / "missing_case_cards.json")
    with TestClient(create_app()) as test_client:
        response = test_client.get("/api/case-cards")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "CASE_CARDS_NOT_FOUND"


def test_dashboard_is_served_with_stage5_shell(client: TestClient):
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    body = response.text
    for marker in ['id="side-nav"', 'id="company-bar"', 'id="view"', 'id="menu-toggle"', 'id="analyze-ticker"',
                   'id="analyze-asof"', 'id="analyze-run"', 'id="screen-sort"', 'id="screen-limit"',
                   'id="journal-save"', 'id="journal-custom"', 'id="watch-run"', 'id="sources-load"']:
        assert marker in body, marker
