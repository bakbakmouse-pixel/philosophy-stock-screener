import pytest
from screener_v3 import data, edgar, math_engine, service


def fact(cik, periods):
    rows = [
        {"start": end[:4] + ("-01-01" if form == "10-K" else "-07-01"),
         "end": end, "val": value, "filed": filed, "form": form,
         "accn": f"{cik:010d}-{filed[2:4]}-000001"}
        for end, filed, form, value in periods
    ]
    return {"cik": cik, "facts": {"us-gaap": {
        "NetIncomeLoss": {"units": {"USD": rows}},
        "CashAndCashEquivalentsAtCarryingValue": {"units": {"USD": [
            {k: v for k, v in row.items() if k != "start"} for row in rows
        ]}},
    }}}


@pytest.fixture
def payloads(monkeypatch):
    payloads = {
        34088: fact(34088, [(f"{year}-12-31", f"{year+1}-02-18", "10-K", year)
                            for year in range(2021, 2026)]
                           + [("2026-06-30", "2026-08-01", "10-Q", 99)]),
        2115436: fact(2115436, [("2026-09-30", "2026-10-30", "10-Q", 42)]),
    }
    monkeypatch.setattr(edgar, "resolve_ticker", lambda *a, **kw: ({"cik": 2115436}, {}))
    monkeypatch.setattr(edgar, "fetch_json_cached", lambda url,*a,**kw:
                        edgar.FetchResult(payloads[int(url[-15:-5])], "ok", "SEC", url, None, ""))
    return payloads


def test_successor_reads_annual_and_current_sources_without_false_pass(payloads, monkeypatch):
    orig = data.build_company_data
    monkeypatch.setattr(data, "build_company_data", lambda *args, **kw: orig(*args, **kw, include_market=False))
    result = service._compute_analysis("XOM", refresh=True, as_of=None)
    assert result["cik"] == 2115436
    assert result["periods"]["annual_years"] == 5
    assert result["financials"]["latest_bs"]["as_of"] == "2026-09-30"
    bridge = result["registrant_succession"]
    assert bridge["filing_ciks"]["0000034088-26-000001"] == 34088
    assert "0002115436-26-000001" not in bridge["filing_ciks"]
    assert result["verdict"]["label"] == "HOLD"
    assert result["verdict"]["total_score"] is None


def test_point_in_time_and_wrong_identity(payloads):
    prior = data.build_company_data("XOM", include_market=False, as_of="2026-06-30")
    assert prior["cik"] == 34088
    assert "registrant_succession" not in prior["financials"]
    current = data.build_company_data("XOM", include_market=False, as_of="2026-07-01")
    assert current["cik"] == 2115436
    assert current["financials"]["latest_bs"]["as_of"] is None
    payloads[34088]["cik"] = 11111
    blocked = data.build_company_data("XOM", include_market=False)
    assert not blocked["financials"]["years"]


def test_other_ticker_never_uses_xom_predecessor(payloads):
    unrelated = data.build_company_data("OTHER", include_market=False)
    assert unrelated["cik"] == 2115436
    assert not unrelated["financials"]["years"]
    assert "registrant_succession" not in unrelated["financials"]


def test_analysis_endpoint_returns_bridge(payloads, monkeypatch):
    from fastapi.testclient import TestClient
    from api_v3.app import app
    orig = data.build_company_data
    monkeypatch.setattr(data, "build_company_data", lambda *args, **kw: orig(*args, **kw, include_market=False))
    monkeypatch.setattr(service, "attach_sources_summary", lambda result, **kw: result)
    monkeypatch.setattr(service.cache.analyze_cache, "set", lambda *a: None)
    response = TestClient(app).get("/api/analyze/XOM?refresh=true")
    assert response.status_code == 200
    assert response.json()["registrant_succession"]["predecessor"] == 34088
    assert response.json()["verdict"]["label"] == "HOLD"
