#!/usr/bin/env node
/**
 * v3.3 UI 렌더링 검증 (headless — DOM 스텁 + 실제 API 응답 JSON)
 *
 * 이 샌드박스에는 Chromium 바이너리가 없어 실제 브라우저 렌더는 못 한다. 대신
 *   ① src/api_v3/static/index.html 의 스크립트를 그대로 실행하고(문법·런타임 오류 검출),
 *   ② document/fetch 를 스텁으로 바꿔 실제 /api/* 응답 파일(out/v3_3_*.json, out/v3_*.json)을 먹여
 *   ③ 각 탭 렌더 함수가 만든 HTML 을 검사한다(개수·배지·N/A·이스케이프).
 *
 * 실행: /workspace/.local/lib/python3.12/site-packages/playwright/driver/node scripts/run_v3_3_ui_render_check.js
 * 결과: out/v3_3_ui_render_check.json
 */
"use strict";

const fs = require("fs");
const path = require("path");
const vm = require("vm");

const ROOT = path.resolve(__dirname, "..");
const HTML = fs.readFileSync(path.join(ROOT, "src/api_v3/static/index.html"), "utf8");
const OUT = path.join(ROOT, "out");

function readJson(name) {
  return JSON.parse(fs.readFileSync(path.join(OUT, name), "utf8"));
}

/* ----------------------------- DOM 스텁 ---------------------------------- */
function makeElement(id) {
  const element = {
    id: id,
    innerHTML: "",
    textContent: "",
    className: "",
    value: "",
    checked: false,
    disabled: false,
    style: {},
    classList: { toggle() {}, add() {}, remove() {}, contains() { return false; } },
    addEventListener() {},
    removeEventListener() {},
    setAttribute() {},
    getAttribute() { return null; },
    querySelectorAll() { return []; },
    querySelector() { return null; },
    appendChild() {},
    scrollIntoView() {},
    focus() {}
  };
  return element;
}

const elements = new Map();
function elementFor(id) {
  if (!elements.has(id)) elements.set(id, makeElement(id));
  return elements.get(id);
}

const defaults = {
  "screen-limit": { value: "50" },
  "screen-sort": { value: "score" },
  "screen-refresh": { checked: false },
  "analyze-ticker": { value: "" },
  "analyze-asof": { value: "" },
  "analyze-refresh": { checked: false },
  "journal-ticker": { value: "" },
  "journal-refresh": { checked: false },
  "journal-note": { value: "" },
  "journal-custom": { value: "" },
  "watch-tickers": { value: "" },
  "watch-threshold": { value: "0.05" },
  "watch-force-drift": { checked: false }
};
Object.keys(defaults).forEach(function (id) {
  Object.assign(elementFor(id), defaults[id]);
});

const document = {
  getElementById: elementFor,
  querySelector: function () { return null; },
  querySelectorAll: function () { return []; },
  createElement: function (tag) { return makeElement(tag); },
  addEventListener() {},
  body: makeElement("body"),
  title: "test"
};

/* --------------------------- fetch 스텁 ---------------------------------- */
const responses = {
  "/api/health": readJson("v3_3_health.json"),
  "/api/universe": readJson("v3_3_universe.json"),
  "/api/screen": readJson("v3_3_screen.json"),
  "/api/analyze/HD": readJson("v3_3_analyze_HD.json"),
  "/api/sources/HD": readJson("v3_3_sources_HD.json"),
  "/api/journal": readJson("v3_3_journal.json"),
  "/api/watch/check": readJson("v3_3_watch.json")
};
const calls = [];

function fetchStub(url, init) {
  calls.push({ url: url, method: (init && init.method) || "GET" });
  const bare = String(url).split("?")[0];
  let body = responses[bare];
  let status = 200;
  if (bare === "/api/journal" && init && init.method === "POST") {
    body = readJson("v3_3_journal_post.json");
    status = 201;
  }
  if (!body) {
    body = { error: { code: "HTTP_404", message: "no stub for " + url, detail: {} } };
    status = 404;
  }
  return Promise.resolve({
    ok: status >= 200 && status < 300,
    status: status,
    statusText: "OK",
    text: function () { return Promise.resolve(JSON.stringify(body)); }
  });
}

/* ---------------------- 스크립트 추출·실행 ------------------------------- */
const scriptMatch = HTML.match(/<script>([\s\S]*?)<\/script>/);
if (!scriptMatch) {
  console.error("index.html 에서 <script> 를 찾지 못했습니다");
  process.exit(2);
}
const source = scriptMatch[1] +
  "\n;globalThis.__ui = { renderScreen, renderAnalysis, renderSources, renderJournal, renderWatch, renderWriteMode, writeErrorText, state: state };\n";

const sandbox = {
  document: document,
  fetch: fetchStub,
  window: { addEventListener() {}, location: { href: "http://127.0.0.1/" } },
  setInterval: function () { return 0; },
  setTimeout: setTimeout,
  clearInterval: function () {},
  console: console,
  Math: Math,
  Date: Date,
  JSON: JSON,
  Object: Object,
  String: String,
  Number: Number,
  isFinite: isFinite,
  parseInt: parseInt,
  encodeURIComponent: encodeURIComponent,
  Promise: Promise,
  Error: Error
};
sandbox.globalThis = sandbox;

const results = { checks: {}, errors: [] };
try {
  vm.createContext(sandbox);
  vm.runInContext(source, sandbox, { filename: "index.html#inline", timeout: 20000 });
} catch (error) {
  results.errors.push("script execution: " + error.message);
}

/* --------------------------- 검사 --------------------------------------- */
function check(name, fn) {
  try {
    const value = fn();
    results.checks[name] = value;
  } catch (error) {
    results.checks[name] = "ERROR: " + error.message;
  }
}

function count(haystack, needle) {
  return haystack.split(needle).length - 1;
}

function run() {
  const ui = sandbox.__ui;
  if (!ui) {
    results.errors.push("__ui 노출 실패 — 스크립트가 끝까지 실행되지 않음");
    return finish();
  }

  /* 시작 경로(loadHealth / loadUniverse / loadScreen) */
  check("startup_fetch_calls", function () {
    return calls.map(function (call) { return call.method + " " + call.url; });
  });
  check("health_line", function () {
    return elementFor("server-status").innerHTML;
  });
  check("version_label", function () {
    return elementFor("version-label").textContent;
  });
  check("universe_datalist_options", function () {
    return count(elementFor("universe-list").innerHTML, "<option");
  });

  /* ① 스크리닝 */
  const screenHtml = elementFor("screen-body").innerHTML;
  check("screen_rows", function () { return count(screenHtml, 'class="clickable"'); });
  check("screen_pass_badge", function () { return count(screenHtml, "badge PASS"); });
  check("screen_watch_badge", function () { return count(screenHtml, "badge WATCH"); });
  check("screen_fail_badge", function () { return count(screenHtml, "badge FAIL"); });
  check("screen_meta", function () { return elementFor("screen-meta").textContent; });
  check("screen_na_cells", function () { return count(screenHtml, ">N/A<"); });
  check("screen_lineage_cells", function () {
    const row = (responses["/api/screen"].items || [])[0] || {};
    const lineage = row.source_lineage || {};
    const entries = (lineage.roic_mean || lineage.owner_earnings_yield || lineage.price || []);
    const first = entries[0] || {};
    return {
      has_lineage_divs: count(screenHtml, 'class="lineage"') > 0,
      tag_shown: first.tag ? screenHtml.indexOf("tag: " + first.tag) >= 0 : null,
      accn_shown: first.accn ? screenHtml.indexOf("accn: " + first.accn) >= 0 : null,
      period_shown: first.period_end ? screenHtml.indexOf("period: " + first.period_end) >= 0 : null,
      representative: first
    };
  });
  check("screen_note_has_disclaimer", function () {
    const text = elementFor("screen-note").innerHTML;
    return { has_disclaimer: text.indexOf("3개 가설을 통과한") >= 0,
             has_as_of_note: text.indexOf("10-K") >= 0,
             has_margin_untested: text.indexOf("미검증 가설") >= 0 };
  });

  check("hold_screen_is_distinct_from_watch_and_total_is_na", function () {
    const originalScreen = ui.state.screen;
    const originalFilter = ui.state.screenFilter;
    try {
      ui.state.screen = { scanned: 2, items: [
        { ticker: "WATCH_FIXTURE", label: "WATCH", total_score: 67.55 },
        { ticker: "HOLD_FIXTURE", label: "HOLD", total_score: null, quality_score: 81.97 }
      ] };
      ui.state.screenFilter = "HOLD";
      ui.renderScreen();
      const html = elementFor("screen-body").innerHTML;
      if (!html.includes("판정 보류") || !html.includes("HOLD_FIXTURE") ||
          html.includes("WATCH_FIXTURE") || !html.includes(">N/A<")) {
        throw new Error("Held row must be separately filterable with a missing total score");
      }
      return true;
    } finally {
      ui.state.screen = originalScreen;
      ui.state.screenFilter = originalFilter;
      ui.renderScreen();
    }
  });

  /* ② 분석 — 실제 HD 응답 */
  const analysis = responses["/api/analyze/HD"];
  ui.renderAnalysis(analysis);
  const analyzeHtml = elementFor("analyze-body").innerHTML;
  check("analyze_hypothesis_cards", function () { return count(analyzeHtml, 'class="hypo"'); });
  check("analyze_evidence_cards", function () { return count(analyzeHtml, 'class="ev"'); });
  check("analyze_evidence_verified_badges", function () { return count(analyzeHtml, "badge verified"); });
  check("analyze_breakdown_rows", function () { return count(analyzeHtml, "<details><summary>산식·기준"); });
  check("analyze_dcf_unverified_tag", function () { return analyzeHtml.indexOf("미검증 가설 (백테스트 전)") >= 0; });
  check("analyze_dcf_intrinsic_shown", function () {
    const base = analysis.valuation.dcf.intrinsic_value_per_share.base;
    return analyzeHtml.indexOf(base.toFixed(2)) >= 0 ? base : "not found";
  });
  check("analyze_reason_codes", function () {
    return analysis.verdict.reason_codes.filter(function (code) {
      return analyzeHtml.indexOf(code) >= 0;
    });
  });
  check("analyze_gate_rows", function () { return analysis.gate.checks.length; });
  check("analyze_meta_text", function () { return elementFor("analyze-meta").textContent; });
  check("analyze_lineage_tag_accn_period", function () {
    const revenue = analysis.evidence.metrics.revenue || {};
    const roicEntries = ((analysis.moat.components || {}).roic || {}).source_lineage || [];
    const first = roicEntries[0] || {};
    const accns = Array.from(new Set(roicEntries.map(function (e) { return e.accn; }).filter(Boolean)));
    const periods = Array.from(new Set(roicEntries.map(function (e) { return e.period_end; }).filter(Boolean)));
    return {
      revenue_tag_shown: revenue.tag ? analyzeHtml.indexOf("tag: " + revenue.tag) >= 0 : null,
      revenue_accn_shown: revenue.accn ? analyzeHtml.indexOf("accn: " + revenue.accn) >= 0 : null,
      revenue_period_shown: revenue.period ? analyzeHtml.indexOf(revenue.period) >= 0 : null,
      roic_latest_tag_shown: first.tag ? analyzeHtml.indexOf(first.tag) >= 0 : null,
      roic_latest_accn_shown: first.accn ? analyzeHtml.indexOf(first.accn) >= 0 : null,
      roic_latest_period_shown: first.period_end ? analyzeHtml.indexOf(first.period_end) >= 0 : null,
      roic_lineage_count: roicEntries.length,
      roic_distinct_accns: accns.length,
      roic_all_accns_shown: accns.length > 0 && accns.every(function (a) { return analyzeHtml.indexOf("accn: " + a) >= 0; }),
      roic_distinct_periods: periods.length,
      roic_all_periods_shown: periods.length > 0 && periods.every(function (p) { return analyzeHtml.indexOf("period: " + p) >= 0; }),
      lineage_block_count: count(analyzeHtml, 'class="lineage"'),
      multi_year_array_label: analyzeHtml.indexOf("연도별") >= 0,
      valuation_price_lineage: !!((analysis.valuation || {}).source_lineage || {}).price
    };
  });
  check("analyze_no_return_guarantee_wording", function () {
    return ["수익 보장", "원금 보장", "확정 수익", "보장 수익"].filter(function (word) {
      return analyzeHtml.indexOf(word) >= 0 || screenHtml.indexOf(word) >= 0;
    });
  });

  /* ② 원문 인용 */
  ui.renderSources(responses["/api/sources/HD"]);
  const sourcesHtml = elementFor("sources-body").innerHTML;
  check("sources_citation_blocks", function () { return count(sourcesHtml, 'class="cite"'); });
  check("sources_blockquotes", function () { return count(sourcesHtml, "<blockquote>"); });
  check("sources_verified_badges", function () { return count(sourcesHtml, "badge verified"); });
  check("sources_meta", function () { return elementFor("sources-meta").textContent; });

  /* ③ Journal */
  ui.renderJournal(responses["/api/journal"]);
  const journalHtml = elementFor("journal-body").innerHTML;
  check("journal_rows", function () { return count(journalHtml, 'class="clickable"'); });
  check("journal_drift_badges", function () {
    return ["badge intact", "badge disproved", "badge warning"].map(function (token) {
      return token + "=" + count(journalHtml, token);
    });
  });
  check("journal_summary", function () {
    return elementFor("journal-summary").innerHTML.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
  });

  /* ③ 워치 */
  ui.renderWatch(responses["/api/watch/check"]);
  const watchHtml = elementFor("watch-body").innerHTML;
  check("watch_rows", function () { return count(watchHtml, "<tr>") - 0; });
  check("watch_trigger_codes", function () {
    return ["NEW_FILING", "PRICE_MOVE", "DRIFT_STATUS_CHANGE"].filter(function (code) {
      return watchHtml.indexOf(code) >= 0;
    });
  });
  check("watch_meta", function () { return elementFor("watch-meta").textContent; });

  /* ② 쓰기 보호 모드 · Journal 오류 안내 (v3.3.1) */
  check("write_mode_read_only", function () {
    ui.state.health = {
      security: {
        write_protection: { mode: "read_only", token_configured: false, env: "SCREENER_WRITE_TOKEN" },
        warnings: ["SCREENER_WRITE_TOKEN 미설정 — 읽기 전용 모드(쓰기 API 403)."]
      }
    };
    ui.renderWriteMode();
    const html = elementFor("journal-write-mode").innerHTML;
    return {
      html: html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim(),
      shows_read_only: html.indexOf("읽기 전용") >= 0,
      shows_403_code: html.indexOf("WRITE_READ_ONLY") >= 0,
      shows_warning: html.indexOf("보안 경고 1건") >= 0
    };
  });
  check("write_mode_token", function () {
    ui.state.health = {
      security: {
        write_protection: { mode: "token", token_configured: true, env: "SCREENER_WRITE_TOKEN" },
        warnings: []
      }
    };
    ui.renderWriteMode();
    const html = elementFor("journal-write-mode").innerHTML;
    return {
      shows_token_required: html.indexOf("토큰 필요") >= 0,
      mentions_bearer: html.indexOf("Authorization: Bearer") >= 0
    };
  });
  check("write_error_guidance", function () {
    const cases = [
      { status: 401, code: "WRITE_AUTH_REQUIRED", message: "인증 필요", detail: {} },
      { status: 403, code: "WRITE_READ_ONLY", message: "읽기 전용", detail: {} },
      { status: 500, code: "INTERNAL_ERROR", message: "boom", detail: {} }
    ];
    return cases.map(function (item) {
      const text = ui.writeErrorText(item);
      return text.indexOf("HTTP " + item.status) >= 0 || text.indexOf(item.code) >= 0;
    });
  });
  check("write_error_texts", function () {
    return {
      auth: ui.writeErrorText({ status: 401, code: "WRITE_AUTH_REQUIRED", message: "m", detail: {} })
        .indexOf("인증 필요") >= 0,
      read_only: ui.writeErrorText({ status: 403, code: "WRITE_READ_ONLY", message: "m", detail: {} })
        .indexOf("읽기 전용") >= 0,
      server: ui.writeErrorText({ status: 500, code: "INTERNAL_ERROR", message: "m", detail: {} })
        .indexOf("서버 오류") >= 0
    };
  });

  /* null → N/A · 이스케이프 */
  const nullCase = JSON.parse(JSON.stringify(analysis));
  nullCase.verdict.safety_margin = null;
  nullCase.verdict.total_score = null;
  nullCase.metrics.roic_mean = null;
  nullCase.company_name = '<img src=x onerror="alert(1)">';
  nullCase.valuation.dcf.status = "unavailable";
  nullCase.valuation.dcf.reason = "MISSING_RISK_FREE";
  delete nullCase.valuation.dcf.intrinsic_value_per_share;
  ui.renderAnalysis(nullCase);
  const nullHtml = elementFor("analyze-body").innerHTML;
  check("null_case_na_count", function () { return count(nullHtml, ">N/A<"); });
  check("null_case_summary_na", function () {
    return {
      total_score: nullHtml.indexOf("<dt>총점</dt><dd>N/A / 100</dd>") >= 0,
      safety_margin: nullHtml.indexOf("<dt>안전마진</dt><dd>N/A</dd>") >= 0,
      roic_measure: nullHtml.indexOf("ROIC 평균: <b>N/A</b>") >= 0
    };
  });
  check("null_case_no_fake_zero_in_summary", function () {
    const start = nullHtml.indexOf('<dl class="kv">');
    const end = nullHtml.indexOf("</dl>", start);
    const summary = nullHtml.slice(start, end);
    return ["0.00%", "-0.00%"].filter(function (token) { return summary.indexOf(token) >= 0; });
  });
  check("null_case_escaped_company_name", function () {
    return nullHtml.indexOf("&lt;img src=x onerror=&quot;alert(1)&quot;&gt;") >= 0;
  });
  check("null_case_dcf_reason_shown", function () {
    return nullHtml.indexOf("MISSING_RISK_FREE") >= 0;
  });
  check("null_case_lineage_na", function () {
    return {
      tag_na_shown: nullHtml.indexOf("tag: N/A") >= 0,
      accn_na_shown: nullHtml.indexOf("accn: N/A") >= 0,
      // 4단계에서 기간·제출일 표기가 "기간 …" / "제출 …" 으로 바뀌었다(시각 누락은 미확인).
      period_na_shown: nullHtml.indexOf("기간 미확인") >= 0 ||
        /기간 \d{4}-\d{2}-\d{2}/.test(nullHtml)
    };
  });

  finish();
}

function finish() {
  results.ok = results.errors.length === 0 && Object.keys(results.checks).every(function (key) {
    const value = results.checks[key];
    if (typeof value === "string") return value.indexOf("ERROR") !== 0;
    return true;
  });
  fs.writeFileSync(path.join(OUT, "v3_3_ui_render_check.json"),
                   JSON.stringify(results, null, 1), "utf8");
  console.log(JSON.stringify(results, null, 1));
  process.exit(results.ok ? 0 : 1);
}

setTimeout(run, 120);
