"""Required tests ①-⑥ plus rule-edge tests. All inputs here are synthetic."""
from __future__ import annotations

import json

import factories as fx
from screen import config, replay

SYN = fx.SYMBOL


def docs(result, label=None):
    out = [d for d in result["documents"] if d["symbol"] == SYN]
    return [d for d in out if label is None or d["as_of_label"] == label]


def fingerprint(result):
    return replay._decision_fingerprint(result)


def metric(doc, metric_id, index=-1):
    return [m for m in doc["metrics"] if m["metric_id"] == metric_id][index]


def test_01_future_filing_does_not_change_earlier_result():
    """① 미래 공시(정정·재작성 포함)를 입력해도 이전 판정은 그대로다."""
    base = replay.build(fx.bundle(fx.a_filing(), fx.b_filing()))
    before = fingerprint(base)

    # A later 10-K (accepted 2025-03-13) restates the very same periods.
    restated = {k: dict(v) for k, v in fx.BASE.items()}
    restated[fx.REVENUE]["FY4"] = 999e9
    restated[fx.OP_INCOME]["FY4"] = 1e9
    restated[fx.NET_INCOME]["FY4"] = 0.5e9
    future = fx.filing("SYN-25-000003", "2025-03-13T16:00:00-04:00", fx.PERIODS["FY4"][1],
                       {k: {y: v for y, v in d.items() if y in ("FY2", "FY3", "FY4")}
                        for k, d in restated.items()})
    after_result = replay.build(fx.bundle(fx.a_filing(), fx.b_filing(), future))
    after = fingerprint(after_result)

    for key in ("SYN@A", "SYN@B", "_transitions"):
        assert before[key] == after[key], f"{key} changed after adding a future filing"
    # the future filing is visible in the record as excluded, not used
    excluded = [e["accession"] for e in docs(after_result, "A")[0]["excluded_filings"]]
    assert "SYN-25-000003" in excluded


def test_02_diluted_shares_reported_in_millions():
    """② 주식수를 백만 단위로 보고해도 주당 FCF가 맞게 나온다."""
    millions = {k: dict(v) for k, v in fx.BASE.items()}
    millions[fx.SHARES] = {y: (100.0, "shares_millions") for y in fx.PERIODS}
    result = replay.build(fx.bundle(fx.a_filing(millions), fx.b_filing(millions)))
    dcf_mln = metric(docs(result, "B")[0], "diluted_fcf_per_share")["value"]

    result_raw = replay.build(fx.bundle(fx.a_filing(), fx.b_filing()))
    dcf_raw = metric(docs(result_raw, "B")[0], "diluted_fcf_per_share")["value"]

    assert dcf_mln == dcf_raw
    # FY4: FCF 19e9 / 100e6 shares = 190.0
    assert round(dcf_mln, 6) == 190.0


def test_03_capex_sign_is_normalized_not_flipped_into_fcf():
    """③ 설비투자를 음수로 보고해도 FCF가 부풀지 않는다."""
    negative = {k: dict(v) for k, v in fx.BASE.items()}
    negative[fx.CAPEX] = {y: -2e9 for y in fx.PERIODS}

    neg_doc = docs(replay.build(fx.bundle(fx.a_filing(negative), fx.b_filing(negative))), "B")[0]
    pos_doc = docs(replay.build(fx.bundle(fx.a_filing(), fx.b_filing())), "B")[0]

    neg_fcf = metric(neg_doc, "free_cash_flow")["value"]
    pos_fcf = metric(pos_doc, "free_cash_flow")["value"]
    assert neg_fcf == pos_fcf == 19e9          # 21e9 OCF - 2e9 capex
    rec = metric(neg_doc, "free_cash_flow")
    assert any("정규화" in lim for lim in rec["limitations"])
    capex_input = next(i for i in rec["inputs"] if i["input_id"] == "capex")
    assert capex_input["sign_normalized_from"] == -2e9


def test_04_duplicate_filing_ingestion_is_idempotent():
    """④ 같은 공시를 두 번 넣어도 결과가 같다."""
    a, b = fx.a_filing(), fx.b_filing()
    once = fingerprint(replay.build(fx.bundle(a, b)))
    twice = fingerprint(replay.build(fx.bundle(a, a, b, b)))
    assert once == twice


def test_05_missing_critical_input_holds_the_verdict():
    """⑤ 핵심 입력이 없으면 '보류'."""
    no_income = fx.drop(fx.BASE, fx.OP_INCOME)
    result = replay.build(fx.bundle(fx.a_filing(no_income), fx.b_filing(no_income)))
    doc = docs(result, "B")[0]
    assert doc["screen_status"] == config.STATUS_HOLD
    assert any("영업이익" in m for m in doc["screen"]["missing_inputs"])
    margin = metric(doc, "operating_margin")
    assert margin["value"] is None
    assert margin["metric_status"] == "보류"
    assert any(i.get("value") is None and i["input_id"] == "operating_income"
               for i in margin["inputs"])
    # 결측은 null + reason 으로 남는다
    assert "필수 입력 결측" in " ".join(margin["reasons"])


def test_06_removing_outcome_files_keeps_past_verdict(tmp_path):
    """⑥ 후속 실적 파일을 제거해도 과거 판정이 같다."""
    bundle = fx.bundle(fx.a_filing(), fx.b_filing())
    without = replay.build(bundle)

    outcome_dir = tmp_path / "outcomes"
    outcome_dir.mkdir()
    (outcome_dir / f"{SYN}.json").write_text(json.dumps({
        "symbol": SYN,
        "record_type": "outcome",
        "candidate_as_of": config.OBSERVATION_DATES[1].as_of,
        "observations": [{"kind": "quarterly", "sort_order": 1, "metrics": {"operating_margin": 0.5}}],
    }, ensure_ascii=False), encoding="utf-8")

    with_outcomes = replay.build(bundle, with_outcomes=True, outcome_dir=outcome_dir)
    assert docs(with_outcomes, "B")[0]["outcome"] is not None
    assert docs(without, "B")[0]["outcome"] is None

    for key in ("SYN@A", "SYN@B", "_transitions"):
        assert fingerprint(without)[key] == fingerprint(with_outcomes)[key]


# ---------------------------------------------------------------------------
# rule edges (still synthetic)
# ---------------------------------------------------------------------------
def test_tie_is_not_counted_as_improvement():
    flat = {k: dict(v) for k, v in fx.BASE.items()}
    # FY4 margin identical to FY3: 14/120 = 16/137.14...
    flat[fx.OP_INCOME]["FY4"] = 130e9 * (14e9 / 120e9)
    doc = docs(replay.build(fx.bundle(fx.a_filing(flat), fx.b_filing(flat))), "B")[0]
    margin = metric(doc, "operating_margin")
    assert margin["change_vs_prior"] == config.CHANGE_FLAT
    assert doc["screen_status"] != config.STATUS_CANDIDATE
    assert doc["screen_status"] == config.STATUS_MIXED   # FCF/share still improved


def test_change_inside_rounding_tolerance_is_a_boundary_case():
    edge = {k: dict(v) for k, v in fx.BASE.items()}
    base_margin = 14e9 / 120e9
    edge[fx.OP_INCOME]["FY4"] = 130e9 * (base_margin + 0.00005)   # +0.005pp
    doc = docs(replay.build(fx.bundle(fx.a_filing(edge), fx.b_filing(edge))), "B")[0]
    margin = metric(doc, "operating_margin")
    assert margin["change_vs_prior"] == config.CHANGE_FLAT
    assert "경계" in (margin["boundary_note"] or "")
    assert doc["screen_status"] == config.STATUS_MIXED


def test_both_improved_but_negative_cumulative_fcf_is_mixed():
    shrinking = {k: dict(v) for k, v in fx.BASE.items()}
    shrinking[fx.OCF] = {"FY1": -6e9, "FY2": -5e9, "FY3": -3e9, "FY4": -1e9}
    shrinking[fx.CAPEX] = {y: 0.0 for y in fx.PERIODS}
    doc = docs(replay.build(fx.bundle(fx.a_filing(shrinking), fx.b_filing(shrinking))), "B")[0]
    assert metric(doc, "diluted_fcf_per_share")["change_vs_prior"] == config.CHANGE_IMPROVED
    check_c3 = next(c for c in doc["screen"]["checks"] if c["check_id"].startswith("C3"))
    assert check_c3["passed"] is False
    assert doc["screen_status"] == config.STATUS_MIXED


def test_negative_denominator_holds_cash_conversion():
    losing = {k: dict(v) for k, v in fx.BASE.items()}
    losing[fx.NET_INCOME] = {y: -1e9 for y in fx.PERIODS}
    doc = docs(replay.build(fx.bundle(fx.a_filing(losing), fx.b_filing(losing))), "B")[0]
    conv = metric(doc, "cash_conversion_3y")
    assert conv["value"] is None
    assert conv["metric_status"] == "보류"
    assert any("비양수" in r for r in conv["reasons"])


# ---------------------------------------------------------------------------
# minimum JSON field contract
# ---------------------------------------------------------------------------
REQUIRED_DOC_FIELDS = ("schema_version", "symbol", "as_of", "fiscal_period", "filing_url",
                       "accession", "accepted_at", "screen_status", "reasons",
                       "evidence_refs", "limitations", "metrics")
REQUIRED_METRIC_FIELDS = ("schema_version", "symbol", "as_of", "fiscal_period", "filing_url",
                          "accession", "accepted_at", "metric_id", "value", "unit",
                          "formula_version", "screen_status", "reasons", "evidence_refs",
                          "limitations")


def test_every_record_carries_the_minimum_fields():
    result = replay.build(fx.bundle(fx.a_filing(), fx.b_filing()))
    for doc in result["documents"]:
        for field in REQUIRED_DOC_FIELDS:
            assert field in doc, f"doc missing {field}"
        assert "T" in doc["as_of"] and ("+" in doc["as_of"] or "-0" in doc["as_of"][10:])
        for rec in doc["metrics"]:
            for field in REQUIRED_METRIC_FIELDS:
                assert field in rec, f"{rec.get('metric_id')} missing {field}"
            assert rec["screen_status"] == doc["screen_status"]
            if rec["value"] is None:
                assert rec["reasons"], "null 값에는 사유가 있어야 한다"
