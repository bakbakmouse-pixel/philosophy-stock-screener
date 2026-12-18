"""Read-only SEC filing cross-check using the project's pinned EdgarTools.

Checks a single period-end 10-K/10-Q, not the screener's verdict or all debt.
"""
import argparse
from datetime import date
from decimal import Decimal, InvalidOperation
import hashlib
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from lxml import etree, html

from .edgar import _throttle


ORIGIN = "https://www.sec.gov"
USD = "{http://www.xbrl.org/2003/iso4217}USD"
CASH = "CashAndCashEquivalentsAtCarryingValue"
DEBT_PAIRS = (
    ("LongTermDebtAndCapitalLeaseObligationsCurrent", "LongTermDebtAndCapitalLeaseObligations"),
    ("LongTermDebtCurrent", "LongTermDebtNoncurrent"),
)


class Unverified(ValueError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def download(url, identity, maximum):
    _throttle()  # Share the application's process-wide SEC request interval.
    request = Request(url, headers={"User-Agent": identity, "Accept-Encoding": "identity"})
    with build_opener(NoRedirect).open(request, timeout=25) as response:
        payload = response.read(maximum + 1)
    if len(payload) > maximum:
        raise Unverified("SEC document exceeds audit size limit")
    return payload


def instance_url(index, directory):
    matches = set()
    for row in html.fromstring(index).xpath("//tr"):
        cells = row.xpath("./td")
        if len(cells) < 4:
            continue
        description = " ".join(cells[1].text_content().upper().split())
        doc_type = cells[3].text_content().strip()
        if (description, doc_type) == ("EXTRACTED XBRL INSTANCE DOCUMENT", "XML") or doc_type == "EX-101.INS":
            for href in cells[2].xpath(".//a/@href"):
                if href.startswith(directory) and re.fullmatch(r"[A-Za-z0-9_.-]+\.xml", href[len(directory):]):
                    matches.add(href)
    if len(matches) != 1:
        raise Unverified("SEC index did not identify one instance inside the requested accession")
    return ORIGIN + matches.pop()


def context_is_company(context, cik):
    if context is None or context.dimensions or context.nil_dimensions:
        return False
    entity = context.entity
    return entity.get("scheme") in {"http://www.sec.gov/CIK", "https://www.sec.gov/CIK"} and (
        str(entity.get("identifier", "")).lstrip("0") == cik
    )


def inspect_instance(payload, cik, form, period):
    # No external XML entities or DTDs passed to the downstream parser.
    root = etree.fromstring(payload, etree.XMLParser(resolve_entities=False, no_network=True))
    xbrli = "{http://www.xbrl.org/2003/instance}"
    if root.tag != xbrli + "xbrl" or root.getroottree().docinfo.doctype:
        raise Unverified("not a supported SEC instance document")
    # Segment/scenario content can be non-dimensional; do not treat it as consolidated.
    excluded = {
        ctx.get("id") for ctx in root.findall(xbrli + "context")
        if ctx.find(".//" + xbrli + "segment") is not None
        or ctx.find(".//" + xbrli + "scenario") is not None
    }
    from edgar.xbrl import XBRL

    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "filing.xml"
        path.write_bytes(payload)
        xbrl = XBRL.from_files(instance_file=path)

    def facts(concept):
        for row in xbrl.query().by_concept(concept, exact=True).execute():
            ref = row.get("context_ref")
            context = xbrl.contexts.get(ref)
            if ref not in excluded and context_is_company(context, cik) and not row.get("is_nil"):
                yield row, context

    for name, expected in (("DocumentType", form), ("DocumentPeriodEndDate", period), ("EntityCentralIndexKey", cik)):
        values = {str(row["value"]).strip() for row, _ in facts("dei:" + name)}
        if name == "EntityCentralIndexKey":
            values = {v.lstrip("0") for v in values}
        if values != {expected}:
            raise Unverified(f"filing {name} does not match the requested source")

    def amount(name):
        hits = {}
        for row, context in facts("us-gaap:" + name):
            if context.period.get("type") != "instant" or context.period.get("instant") != period:
                continue
            unit = xbrl.units.get(row.get("unit_ref"), {})
            definition = unit.get("definition", {})
            if unit.get("type") != "simple" or definition.get("numerator") != [USD] or definition.get("denominator") != []:
                continue
            try:
                value = Decimal(str(row["value"]))
            except InvalidOperation:
                continue
            if value.is_finite() and value == value.to_integral_value() and value >= 0:
                hits.setdefault(int(value), set()).add(row["context_ref"])
        if len(hits) > 1:
            raise Unverified(f"conflicting consolidated USD facts: {name}")
        if not hits:
            return None
        value, contexts = next(iter(hits.items()))
        return {"tag": "us-gaap:" + name, "usd": value, "contexts": sorted(contexts)}

    def checked_cash():
        cash = amount(CASH)
        if cash is None:
            raise Unverified("no consolidated USD cash fact on the report date")
        return {"usd": cash["usd"], "facts": [cash]}

    def checked_debt():
        complete = []
        has_partial = False
        for short_term, long_term in DEBT_PAIRS:
            current, noncurrent = amount(short_term), amount(long_term)
            if current is not None and noncurrent is not None:
                complete.append((current, noncurrent))
            elif current is not None or noncurrent is not None:
                has_partial = True
        if not complete:
            raise Unverified("no complete same-family current/noncurrent debt pair; missing is not zero")
        if len({(a["usd"], b["usd"]) for a, b in complete}) != 1:
            raise Unverified("the reported debt tag families disagree")
        if has_partial:
            # Don't let a lone conflicting alias silently disappear.
            a, b = complete[0]
            for curr_tag, noncurr_tag in DEBT_PAIRS:
                for tag, expected in [(curr_tag, a["usd"]), (noncurr_tag, b["usd"])]:
                    alias = amount(tag)
                    if alias is not None and alias["usd"] != expected:
                        raise Unverified("partial debt tag family conflicts with the complete pair")
        current, noncurrent = complete[0]
        return {"usd": current["usd"] + noncurrent["usd"], "facts": [current, noncurrent]}

    report = {}
    for name, check in (("cash", checked_cash), ("long_term_debt_current_plus_noncurrent", checked_debt)):
        try:
            report[name] = check()
        except Unverified as exc:
            report[name] = {"reason": str(exc)}
    return report


def read_filing(cik, accession, form, period, filed=None):
    if not re.fullmatch(r"[1-9][0-9]{0,9}", cik) or not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", accession):
        raise Unverified("invalid CIK or accession")
    identity = os.environ.get("EDGAR_IDENTITY", "").strip()
    if not re.fullmatch(r"[^<>\r\n]+ [^@\s<>]+@[^@\s<>]+\.[^@\s<>]+", identity):
        raise Unverified("SEC 연락처(EDGAR_IDENTITY)가 설정되지 않았습니다.")
    directory = f"/Archives/edgar/data/{cik}/{accession.replace('-', '')}/"
    index = ORIGIN + directory + accession + "-index.htm"
    index_body = download(index, identity, 2_000_000)
    if filed is not None:
        archive_filed = html.fromstring(index_body).xpath(
            "//div[@class='infoHead' and normalize-space(.)='Filing Date']/following-sibling::div[1]/text()"
        )
        if [value.strip() for value in archive_filed] != [filed]:
            raise Unverified("SEC 접수일이 분석에 사용된 접수일과 일치하지 않습니다.")
    source = instance_url(index_body, directory)
    payload = download(source, identity, 25_000_000)
    result = inspect_instance(payload, cik, form, period)
    return {"cik": cik, "accession": accession, "form": form, "period": period,
            "filing_index": index, "instance": source, "instance_sha256": hashlib.sha256(payload).hexdigest(),
            "results": result}


def run(args):
    report = read_filing(args.cik.lstrip("0"), args.accession, args.form, args.period.isoformat())
    result = report["results"]
    for field, expected in (("cash", args.cash_usd), ("long_term_debt_current_plus_noncurrent", args.debt_usd)):
        metric = result[field]
        if "usd" not in metric:
            metric["status"] = "unverified"
        elif expected is None:
            metric["status"] = "observed"
        else:
            metric.update(expected_usd=expected, status="match" if metric["usd"] == expected else "mismatch")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cik", required=True)
    parser.add_argument("--accession", required=True)
    parser.add_argument("--form", required=True, choices=["10-K", "10-Q"])
    parser.add_argument("--period", required=True, type=date.fromisoformat)
    parser.add_argument("--cash-usd", type=int)
    parser.add_argument("--debt-usd", type=int)
    try:
        report = run(parser.parse_args())
    except (Unverified, URLError, TimeoutError, etree.LxmlError, OSError, ImportError) as exc:
        print(json.dumps({"status": "unverified", "reason": type(exc).__name__,
                          **({"detail": str(exc)} if isinstance(exc, Unverified) else {})}))
        return 2
    except Exception as exc:
        # Do not claim success when a parser release or document format is unsupported.
        print(json.dumps({"status": "unverified", "reason": type(exc).__name__}))
        return 2
    print(json.dumps(report, indent=2))
    statuses = {m["status"] for m in report["results"].values()}
    return 1 if "mismatch" in statuses else (2 if "unverified" in statuses else 0)


if __name__ == "__main__":
    raise SystemExit(main())
