/* Run with Playwright installed: node tests/test_compare_screen.cjs [chromium executable] */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");
const html = fs.readFileSync(process.env.TEST_HTML || path.join(__dirname, "../src/api_v3/static/index.html"), "utf8");
const origin = "http://127.0.0.1:8123";
const screen = {
  universe: ["KO", "PEP", "MNST", "XOM", "Z999", ...Array.from({length:95}, (_, i) => "FIX" + i)], universe_key: "expanded", generated_at: "2026-12-18T00:00:00Z",
  items: ["KO", "PEP", "MNST", "XOM"].map(ticker => ({ticker, company_name: ({KO:"코카콜라",PEP:"펩시코",MNST:"몬스터 베버리지",XOM:"엑슨모빌"})[ticker], label: "HOLD", hold_category:"evidence"})),
  failed: [{ticker: "Z999", code: "UPSTREAM_FAILED", message: "test"}]
};
const annual = {
  KO: [21344, [["2023-12-31", 11599, 1852], ["2024-12-31", 6805, 2064], ["2025-12-31", 7408, 2112]]],
  PEP: [77476, [["2023-12-30", 13442, 5518], ["2024-12-28", 12507, 5318], ["2025-12-27", 12087, 4415]]],
  MNST: [865752, [["2023-12-31", 1717.753, 221.428], ["2024-12-31", 1928.533, 264.074], ["2025-12-31", 2098.177, 132.275]]]
};
async function suite(browser, width, asOf) {
  const page = await browser.newPage({viewport: {width, height: 900}});
  page.setDefaultTimeout(6500);
  const errors = [], calls = [];
  let scans = 0;
  page.on("pageerror", error => {errors.push(error.message); console.error(error.stack);});
  await page.route(origin + "/**", route => {
    const url = new URL(route.request().url());
    const json = (obj, status = 200) => route.fulfill({status, contentType: "application/json", body: JSON.stringify(obj)});
    if (url.pathname === "/") return route.fulfill({contentType: "text/html", body: html});
    if (url.pathname === "/api/screen") { scans++; return json({...screen, as_of: asOf}); }
    if (url.pathname === "/api/universe") return json({tickers: screen.universe});
    if (url.pathname.startsWith("/api/analyze/")) {
      const ticker = url.pathname.split("/").at(-1);
      calls.push([ticker, url.searchParams.get("as_of")]);
      if (ticker === "MNST" && width < 500) return json({error: {code:"UPSTREAM_FAILED",message:"테스트 개별 조회 실패"}}, 502);
      const [cik, series] = annual[ticker];
      const years = series.map(([period_end, ocf, capex]) => ({
        period_end, ocf: ocf * 1e6, capex: width < 500 && ticker === "PEP" && period_end === "2025-12-27" ? null : capex * 1e6,
        ocf__filed:"2026-02-10", capex__filed:"2026-02-10"
      }));
      return json({ticker, cik, generated_at:"2026-12-18T00:01:00Z", meta: {as_of_mode: {requested: url.searchParams.get("as_of")}},
        verdict:{label:"HOLD", hold_reasons:{evidence:[{label:"유지 투자 원공시 미확인"}]},
          reason_codes:[({KO:"OE_UNVERIFIED", PEP:"STALE_SHARES", MNST:"ASSUMPTION_SENSITIVE"})[ticker]]},
        sources_summary:{
          latest_10k:ticker === "KO" ? {form:"10-K", report_date:"2025-12-31", filing_date:width < 500 ? "2026-05-10":"2026-02-10",
            accession:"0001628280-26-010047", sec_url:"https://www.sec.gov/Archives/edgar/data/21344/000162828026010047/ko-20251231.htm"} : null,
          latest_10q:ticker === "PEP" ? {form:"10-Q", report_date:"2025-09-06", filing_date:"2025-10-10",
            accession:"0000077476-25-000011", sec_url:"https://www.sec.gov/Archives/edgar/data/21344/000007747625000011/wrong-cik.htm"} : null
        },
        financials:{years,oe_evidence:{status:"unavailable"},tag_usage:{ocf:{tag:"NetCashProvidedByUsedInOperatingActivities"}}},
        freshness:{compute:{state:"stale"}},
        source_lineage:{fcf_conversion_mean:ticker === "KO" ? [{tag:"NetCashProvidedByUsedInOperatingActivities",period_end:"2025-12-31",
          filed:"2026-02-10",form:"10-K",accn:"0001628280-26-010047"}] : []}
      });
    }
    return json({});
  });
  await page.goto(origin + "/#/discover/results?universe=expanded&limit=20");
  const compare = page.locator("#candidate-compare");
  const cols = page.getByRole("button",{name:"모든 열 보기",exact:true});
  const table = page.locator("#screen-table");
  await table.locator("tbody tr[data-ticker=KO]").waitFor();
  assert.equal(await page.locator("html").evaluate(el => getComputedStyle(el).colorScheme),"light");
  assert.equal(await table.getByRole("columnheader",{name:"안전마진",exact:true}).count(),0);
  assert.equal(await cols.isVisible(),true);
  if (process.env.UI_SCREENSHOTS === "yes") {
    const mark = page.locator("#screen-heading");
    await mark.evaluate(el => { el.textContent += " · 화면 예시"; });
    await page.screenshot({path:"/tmp/clearui/" + width + ".png", fullPage:true});
  }
  await cols.click();
  assert.equal(await table.getByRole("columnheader",{name:"안전마진",exact:true}).isVisible(),true);
  await page.getByRole("button",{name:"간단히 보기",exact:true}).click();
  await page.getByRole("button",{name:"다크 화면",exact:true}).click();
  assert.equal(await page.locator("html").getAttribute("data-theme"),"dark");
  await page.getByRole("button",{name:"라이트 화면",exact:true}).click();
  assert.equal(await page.locator("html").getAttribute("data-theme"),"light");
  assert.equal(await page.locator(".scan-technical").getAttribute("open"),null);
  assert.equal(await page.locator("#compare-fold").getAttribute("open"),null);
  await page.locator("#compare-fold > summary").click();
  await compare.getByRole("heading", {name:"후보 비교"}).waitFor().catch(async err => {console.error((await page.locator("body").innerText()).slice(0,3500), scans, errors); throw err;});
  assert.equal(calls.length, 0);
  assert.equal(await compare.locator('option[value="Z999"]').count(), 0);
  await compare.locator('[data-compare-pick="0"]').selectOption("KO");
  assert.equal(await compare.locator('[data-compare-pick="1"] option[value="XOM"]').count(), 0);
  assert.equal(await compare.locator('[data-compare-pick="1"] option[value="KO"]').count(), 0);
  assert.equal(await compare.getByText("비교 보기").isDisabled(), true);
  await compare.locator('[data-compare-pick="1"]').selectOption("PEP");
  await compare.locator('[data-compare-pick="2"]').selectOption("MNST");
  assert.equal(calls.length, 0);
  await compare.getByText("비교 보기").click();
  await compare.getByRole("link", {name:"OCF 원공시",exact:true}).waitFor();
  assert.deepEqual(calls, [["KO", asOf], ["PEP", asOf], ["MNST",asOf]]);
  assert.equal(scans, 1);
  assert.equal(await compare.getByText(/유지 투자 원공시 미확인/).count(), width < 500 ? 2 : 3);
  const text = await compare.innerText();
  assert.match(text,/유지 투자 근거/);
  assert.match(text,/발행주식수/);
  if (width >= 500) {
    assert.match(text,/가정에 따른 차이/);
    assert.equal(await compare.locator(".compare-next").getByRole("link",{name:/10-K/}).count(),1);
  } else {
    assert.equal(await compare.locator(".compare-next a").count(),0);
  }
  assert.equal(await compare.locator(".compare-next").getByRole("link",{name:/10-Q/}).count(),0);
  assert.equal(await page.evaluate(() => compareNextChecks({verdict:{label:"PASS", reason_codes:["OE_UNVERIFIED"]}})),"");
  assert.match(await page.evaluate(() => compareNextChecks({verdict:{label:"HOLD", reason_codes:["UNKNOWN"]}})),/세부 보류 원인이 확인되지 않아/);

  assert.match(text,/5,296\.0/);
  assert.match(text,/11,365/);
  assert.match(text,/오래됨/);
  if (width < 500) {
    assert.match(text,/개별 분석 조회 실패/);
    assert.match(text,/N\/A/);
    assert.doesNotMatch(text,/회사 발표 FCF 8,200/);
    const sizes = await compare.evaluate(el => [el.scrollWidth, el.clientWidth]);
    assert.ok(sizes[0] <= sizes[1] + 2, sizes.join("/"));
  } else {
    assert.match(text,/설비 매각대금 528/);
    assert.match(text,/1,965\.9/);
    assert.match(text,/7,672\.0/);
  }
  await compare.getByRole("button", {name:"선택 지우기",exact:true}).click();
  assert.equal(await compare.locator(".compare-company").count(), 0);
  assert.equal(calls.length, 3);
  assert.deepEqual(errors, []);
  await page.close();
}
(async () => {
  const browser = await chromium.launch({executablePath:process.argv[2],args:["--no-sandbox"]});
  try {
    await suite(browser,1280,null);
    await suite(browser,390,"2026-04-01");
    console.log("PASS: 1280/390 light-dark, compact-full disclosure, candidate comparison, no extra scan");
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
