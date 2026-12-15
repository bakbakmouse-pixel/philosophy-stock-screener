"""Empirical replay of the real HD/LOW filings (no network: shipped bundle).

These assertions lock the numbers that were read from the actual 10-K filings.
They are deliberately separated from the synthetic rule tests above.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from screen import config, replay

BUNDLE = Path(__file__).resolve().parents[1] / "data" / "bundle" / "hd_low_bundle.json"

pytestmark = pytest.mark.skipif(not BUNDLE.exists(), reason="real-data bundle not present")


@pytest.fixture(scope="module")
def result():
    return replay.build(json.loads(BUNDLE.read_text(encoding="utf-8")), log=lambda *_: None)


def doc(result, symbol, label):
    return next(d for d in result["documents"] if d["symbol"] == symbol and d["as_of_label"] == label)


def metric(d, metric_id, index=-1):
    return [m for m in d["metrics"] if m["metric_id"] == metric_id][index]


def test_uses_the_latest_10k_known_at_each_date(result):
    assert doc(result, "HD", "A")["accession"] == "0000354950-23-000059"   # FY2022, accepted 2023-03-15
    assert doc(result, "HD", "B")["accession"] == "0000354950-24-000062"   # FY2023, accepted 2024-03-13
    assert doc(result, "LOW", "A")["accession"] == "0000060667-23-000034"  # FY2022, accepted 2023-03-27
    assert doc(result, "LOW", "B")["accession"] == "0000060667-24-000033"  # FY2023, accepted 2024-03-25


def test_later_filings_in_the_bundle_are_excluded(result):
    # The bundle also holds each company's FY2024 10-K (accepted 2025-03), i.e. after B.
    excluded = [e["accession"] for e in doc(result, "HD", "B")["excluded_filings"]]
    assert "0000354950-25-000085" in excluded
    used = doc(result, "HD", "B")["accession"]
    assert used not in excluded


def test_hd_fy2022_values_from_the_filing(result):
    d = doc(result, "HD", "A")
    assert d["fiscal_period"]["latest_label"] == "FY2022"
    margin = metric(d, "operating_margin")
    fcf = metric(d, "free_cash_flow")
    dcf = metric(d, "diluted_fcf_per_share")
    assert margin["value"] == pytest.approx(24039000000 / 157403000000)
    assert fcf["value"] == pytest.approx(14615000000 - 3119000000)
    assert dcf["value"] == pytest.approx((14615000000 - 3119000000) / 1025000000)
    assert metric(d, "cash_conversion_3y")["value"] is not None


def test_hd_fy2023_values_from_the_filing(result):
    d = doc(result, "HD", "B")
    assert d["fiscal_period"]["latest_label"] == "FY2023"
    assert metric(d, "operating_margin")["value"] == pytest.approx(21689000000 / 152669000000)
    assert metric(d, "free_cash_flow")["value"] == pytest.approx(21172000000 - 3226000000)
    assert metric(d, "diluted_fcf_per_share")["value"] == pytest.approx((21172000000 - 3226000000) / 1002000000)


def test_low_uses_its_own_capex_tag(result):
    d = doc(result, "LOW", "B")
    fcf = metric(d, "free_cash_flow")
    capex = next(i for i in fcf["inputs"] if i["input_id"] == "capex")
    assert capex["tag"] == "PaymentsToAcquirePropertyPlantAndEquipment"
    assert fcf["value"] == pytest.approx(8140000000 - 1964000000)


def test_statuses_of_the_real_sample(result):
    assert doc(result, "HD", "A")["screen_status"] == config.STATUS_MIXED
    assert doc(result, "HD", "B")["screen_status"] == config.STATUS_MIXED
    assert doc(result, "LOW", "A")["screen_status"] == config.STATUS_WATCH
    assert doc(result, "LOW", "B")["screen_status"] == config.STATUS_MIXED
    assert all(c["status_b"] != config.STATUS_CANDIDATE for c in result["comparison"])


def test_roic_is_held_for_negative_equity_company(result):
    roic = metric(doc(result, "LOW", "B"), "roic")
    assert roic["value"] is None
    assert any("음수" in r for r in roic["reasons"])


def test_rerun_is_deterministic(result):
    again = replay.build(json.loads(BUNDLE.read_text(encoding="utf-8")), log=lambda *_: None)
    assert replay._decision_fingerprint(result) == replay._decision_fingerprint(again)
