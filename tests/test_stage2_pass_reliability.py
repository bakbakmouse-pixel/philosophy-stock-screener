import v3_factories as F
from screener_v3 import math_engine as M

def test_oe_unverified_without_maintenance_evidence():
    ys=F.years(10)
    for r in ys: r.pop("maintenance_capex")
    a=M.analyze(F.company_bundle(ys))
    assert a["valuation"]["dcf"]["reason"]=="OE_UNVERIFIED"
    assert a["verdict"]["label"] in {"HOLD","FAIL"}

def test_ab_and_sensitivities_present():
    a=M.analyze(F.company_bundle())
    d=a["valuation"]["dcf"]
    assert d["cash_flow_inputs"]["proxy_a_fcf_5y_average"] is not None
    assert set(d["sensitivities"])=={"bear","terminal_growth_0","discount_plus_1pp","proxy_ab_low","oe_3y_average","period_10y","proxy_ab_split_20"}

def test_regression_tickers_blocked_without_evidence():
    for ticker in ("V","HSY","INTU","ADBE"):
        ys=F.years(10)
        for r in ys: r["maintenance_working_capital"]=None
        b=F.company_bundle(ys); b["ticker"]=ticker
        a=M.analyze(b)
        assert a["verdict"]["label"]!="PASS", ticker

def test_fail_stays_fail_even_when_blocked():
    v=M.verdict({"status":"FAIL","checks":[],"fail_codes":["X"],"warnings":[]},{"total_score":None,"coverage":0,"notes":[]},{"dcf":{"status":"insufficient","safety_margin":{}}},missing_core_inputs=["roic"])
    assert v["label"]=="FAIL"
