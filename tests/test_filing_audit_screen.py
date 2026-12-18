from copy import deepcopy

from fastapi.testclient import TestClient

from api_v3 import app
from screener_v3 import config, filing_audit, sec_xbrl


GEN = "2026-03-04T12:00:00+00:00"
BASE = dict(accn="0000916540-26-000008", form="10-K", period_end="2026-01-03", filed="2026-03-03")


def fixture():
    current, noncurrent = sec_xbrl.DEBT_PAIRS[0]
    fields = {
        "cash": dict(BASE, tag=sec_xbrl.CASH, value=88671000),
        "long_term_debt_current": dict(BASE, tag=current, value=75217000),
        "long_term_debt_noncurrent": dict(BASE, tag=noncurrent, value=3862243000),
    }
    return {
        "ticker": "DAR", "cik": 916540, "generated_at": GEN, "company_name": "Darling Ingredients",
        "formula_version": config.FORMULA_VERSION, "schema_version": config.SCHEMA_VERSION,
        "scores": {"total_score": 42}, "verdict": {"label": "HOLD"},
        "financials": {"latest_bs": {"fields": fields, "as_of": BASE["period_end"], "form": "10-K",
                                    "long_term_debt": 3937460000, "debt_components_used": list(fields)[1:]}},
        "evidence": {"metrics": {"cash": dict(fields["cash"], source_basis="latest_balance_sheet_snapshot",
                                              period=BASE["period_end"], source_lineage=[fields["cash"]])}},
    }


def filing(*args, offset=0, redistribute=0):
    curr, noncurr = sec_xbrl.DEBT_PAIRS[0]
    return {"filing_index": "https://www.sec.gov/",
            "results": {
                "cash": {"usd": 88671000 + offset, "facts": [
                    {"tag": "us-gaap:" + sec_xbrl.CASH, "usd": 88671000 + offset}]},
                "long_term_debt_current_plus_noncurrent": {"usd": 3937460000, "facts": [
                    {"tag": "us-gaap:" + curr, "usd": 75217000 + redistribute},
                    {"tag": "us-gaap:" + noncurr, "usd": 3862243000 - redistribute}]},
            }}


def test_one_exact_filing_and_analysis_unchanged(monkeypatch):
    hits = []
    monkeypatch.setattr(sec_xbrl, "read_filing", lambda *args: hits.append(args) or filing())
    original = fixture()
    before = deepcopy(original)
    rows = filing_audit.compare(original)
    assert len(hits) == 1 and hits[0] == ("916540", BASE["accn"], "10-K", BASE["period_end"], BASE["filed"])
    assert [r["status"] for r in rows] == ["match", "match"]
    assert original == before


def test_equal_cash_with_wrong_source_and_mixed_debt_do_not_fetch(monkeypatch):
    hits = []
    monkeypatch.setattr(sec_xbrl, "read_filing", lambda *args: hits.append(args) or filing())
    data = fixture()
    data["evidence"]["metrics"]["cash"]["form"] = "10-Q"
    data["financials"]["latest_bs"]["fields"]["long_term_debt_current"]["accn"] = "0000916540-26-000009"
    assert [r["status"] for r in filing_audit.compare(data)] == ["unverified", "unverified"]
    assert hits == []


def test_mismatch_even_when_debt_total_identical(monkeypatch):
    monkeypatch.setattr(sec_xbrl, "read_filing", lambda *args: filing(offset=5, redistribute=10))
    rows = filing_audit.compare(fixture())
    assert [r["status"] for r in rows] == ["mismatch", "mismatch"]
    assert rows[1]["analysis_usd"] == rows[1]["filing_usd"]


def test_network_failure_and_historical_filed_cutoff(monkeypatch):
    count = []
    def offline(*args):
        count.append(args)
        raise TimeoutError("private exception never returned")
    monkeypatch.setattr(sec_xbrl, "read_filing", offline)
    assert all(row["status"] == "unverified" for row in filing_audit.compare(fixture(), "2026-01-30"))
    assert not count
    rows = filing_audit.compare(fixture())
    assert len(count) == 1
    assert all(row["status"] == "unverified" and "private" not in row["reason"] for row in rows)


def test_route_same_loaded_snapshot_only_and_local(monkeypatch):
    monkeypatch.delenv("HOST", raising=False)
    monkeypatch.setattr(app.cache.analyze_cache, "get_any", lambda key: (fixture(), 0))
    monkeypatch.setattr(sec_xbrl, "read_filing", filing)
    params = {"generated_at": GEN}
    client = TestClient(app.create_app(), base_url="http://localhost", client=("127.0.0.1", 52000))
    response = client.get("/api/filing-audit/DAR", params=params)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert [r["status"] for r in response.json()["results"]] == ["match", "match"]
    assert client.get("/api/filing-audit/DAR", params={"generated_at": "previous"}).status_code == 409
    outside = TestClient(app.create_app(), base_url="http://localhost", client=("192.0.2.1", 52000))
    assert outside.get("/api/filing-audit/DAR", params=params).status_code == 403
