from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest


spec = spec_from_file_location("audit_sec_xbrl", Path(__file__).parents[1] / "scripts" / "audit_sec_xbrl.py")
audit = module_from_spec(spec)
spec.loader.exec_module(audit)

PERIOD = "2026-01-03"
DIRECTORY = "/Archives/edgar/data/916540/000091654026000008/"
CURRENT, NONCURRENT = audit.DEBT_PAIRS[0]


def instance(*amounts, form="10-K", period=PERIOD):
    def context(name, day, cik="0000916540", extra=""):
        return (
            f'<context id="{name}"><entity><identifier scheme="http://www.sec.gov/CIK">{cik}</identifier>'
            f'{extra}</entity><period><instant>{day}</instant></period></context>'
        )

    body = context("ok", PERIOD) + context("old", "2025-12-31") + context("other", PERIOD, "0000001001")
    body += context("segment", PERIOD, extra='<segment><x:other/></segment>')
    body += f'<dei:DocumentType contextRef="ok">{form}</dei:DocumentType>'
    body += f'<dei:DocumentPeriodEndDate contextRef="ok">{period}</dei:DocumentPeriodEndDate>'
    body += '<dei:EntityCentralIndexKey contextRef="ok">0000916540</dei:EntityCentralIndexKey>'
    body += '<unit id="usd"><measure>iso4217:USD</measure></unit><unit id="wrong"><measure>iso4217:EUR</measure></unit>'
    for tag, value, unit, ctx in amounts:
        body += f'<us-gaap:{tag} contextRef="{ctx}" unitRef="{unit}" decimals="0">{value}</us-gaap:{tag}>'
    return (
        '<xbrl xmlns="http://www.xbrl.org/2003/instance" xmlns:dei="http://xbrl.sec.gov/dei/2025" '
        'xmlns:us-gaap="http://fasb.org/us-gaap/2025" xmlns:x="https://example.org" '
        f'xmlns:iso4217="http://www.xbrl.org/2003/iso4217">{body}</xbrl>'
    ).encode()


def inspect(*facts, **options):
    return audit.inspect_instance(instance(*facts, **options), "916540", "10-K", PERIOD)


def test_debt_and_cash_ignore_prior_period_other_company_segment_and_currency():
    result = inspect((CURRENT, 75, "usd", "ok"), (NONCURRENT, 3862, "usd", "ok"),
                     (CURRENT, 12, "usd", "old"), (CURRENT, 22, "usd", "other"),
                     (CURRENT, 33, "usd", "segment"), (CURRENT, 44, "wrong", "ok"),
                     (audit.CASH, 89, "usd", "ok"), (audit.CASH, 89, "usd", "ok"))
    assert result["long_term_debt_current_plus_noncurrent"]["usd"] == 3937
    assert result["cash"]["usd"] == 89


def test_missing_short_term_not_assumed_zero_and_cash_stays_independent():
    result = inspect((NONCURRENT, 3862, "usd", "ok"), (audit.CASH, 0, "usd", "ok"))
    assert "reason" in result["long_term_debt_current_plus_noncurrent"]
    assert result["cash"]["usd"] == 0


def test_conflicting_duplicates_do_not_confirm_cash():
    result = inspect((audit.CASH, 89, "usd", "ok"), (audit.CASH, 90, "usd", "ok"))
    assert "conflicting" in result["cash"]["reason"]


@pytest.mark.parametrize("kwargs, field", [({"form": "10-Q"}, "DocumentType"),
                                           ({"period": "2025-12-31"}, "DocumentPeriodEndDate")])
def test_same_cash_not_enough_when_form_or_report_date_differs(kwargs, field):
    with pytest.raises(audit.Unverified, match=field):
        inspect((audit.CASH, 89, "usd", "ok"), **kwargs)


def test_index_accepts_only_instance_for_exact_accession():
    def row(path):
        return f'<tr><td>1</td><td><b>EXTRACTED</b> XBRL INSTANCE DOCUMENT</td><td><a href="{path}">x.xml</a></td><td>XML</td></tr>'

    good = row(DIRECTORY + "x.xml")
    assert audit.instance_url(good, DIRECTORY) == audit.ORIGIN + DIRECTORY + "x.xml"
    for bad in [row(DIRECTORY.replace("008", "009") + "x.xml"),
                row("https://elsewhere.example" + DIRECTORY + "x.xml"),
                row(DIRECTORY + "../x.xml"),
                good + row(DIRECTORY + "y.xml")]:
        with pytest.raises(audit.Unverified):
            audit.instance_url(bad, DIRECTORY)
