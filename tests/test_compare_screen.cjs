/* Run with Playwright installed: node tests/test_compare_screen.cjs [chromium executable] */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");
const html = fs.readFileSync(process.env.TEST_HTML || path.join(__dirname, "../src/api_v3/static/index.html"), "utf8");
const origin = "http://127.0.0.1:8123";
const screen = {
  universe: ["KO", "PEP", "MNST", "XOM", "Z999", ...Array.from({length:95}, (_, i) => "FIX" + i)], universe_key: "expanded", generated_at: "2026-12-18T00:00:00Z",
  items: ["KO", "PEP", "MNST", "XOM"].map(ticker => ({ticker, company_name: ticker, label: "HOLD"})),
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
        verdict:{label:"HOLD",hold_reasons:{evidence:[{label:"유지 투자 원공시 미확인"}]}},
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
    console.log("PASS: desktop and mobile candidate compare; no implicit requests, distinct periods, partial error, N/A and source checks");
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
