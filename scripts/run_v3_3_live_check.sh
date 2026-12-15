#!/usr/bin/env bash
# v3.3 실동작 검증 — 서버를 띄워 실제 HTTP 로 확인하고 결과를 out/v3_3_live_check.json 에 남긴다.
#
#   bash scripts/run_v3_3_live_check.sh
#
# * v3.3.1(보안 보강) 기준으로 갱신: 기본 CORS 는 로컬 주소만이고 쓰기 API 는 토큰이 필요하다.
#   보안 전용 검증은 scripts/run_v3_3_1_sec_check.sh 를 쓴다.
# * 기본 포트 8812(제한 CORS 서버는 8813), 임시 Journal 사용 — 실제 data/v3/journal.json 은 건드리지 않는다.
# * UI 렌더 검증(scripts/run_v3_3_ui_render_check.js)이 먹을 원본 응답도 out/v3_3_*.json 으로 저장한다.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PORT="${PORT:-8812}"
PORT2="${PORT2:-8813}"
BASE="http://127.0.0.1:${PORT}"
BASE2="http://127.0.0.1:${PORT2}"
OUT="${OUT:-out/v3_3_live_check.json}"
TMPDIR_V="$(mktemp -d)"
export PYTHONPATH="$ROOT/src"
export SCREENER_JOURNAL_PATH="$TMPDIR_V/journal.json"
# 쓰기 API(POST /api/journal)는 토큰이 있어야 저장된다(v3.3.1)
WRITE_TOKEN="${SCREENER_WRITE_TOKEN:-v33-live-check-token-rotate-me}"
export SCREENER_WRITE_TOKEN="$WRITE_TOKEN"

echo "[live] uvicorn 기동 (port ${PORT}, journal ${SCREENER_JOURNAL_PATH})"
PORT="$PORT" SCREENER_WRITE_TOKEN="$WRITE_TOKEN" bash scripts/start_server.sh > "$TMPDIR_V/server.log" 2>&1 &
PID1=$!
# 제한 CORS 서버 (SCREENER_CORS_ORIGINS 지정)
echo "[live] uvicorn 기동 (port ${PORT2}, CORS 목록 지정)"
PORT="$PORT2" SCREENER_CORS_ORIGINS="https://muse.example,https://app.example" \
  bash scripts/start_server.sh > "$TMPDIR_V/server2.log" 2>&1 &
PID2=$!
cleanup() { kill "$PID1" "$PID2" 2>/dev/null; wait "$PID1" "$PID2" 2>/dev/null; }
trap cleanup EXIT

for _ in $(seq 1 40); do
  curl -s -o /dev/null --max-time 2 "${BASE}/api/health" && break
  sleep 1
done
for _ in $(seq 1 40); do
  curl -s -o /dev/null --max-time 2 "${BASE2}/api/health" && break
  sleep 1
done

python3 - "$BASE" "$BASE2" "$OUT" "$WRITE_TOKEN" <<'PY'
import json, subprocess, sys, time

base, base2, out_path, write_token = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
results = {}


def curl(args, timeout="280"):
    proc = subprocess.run(["curl", "-s", "-S", "--max-time", timeout] + args,
                          capture_output=True, text=True)
    return proc.stdout, proc.stderr


def record(name, **kw):
    results[name] = kw
    print(name, "->", json.dumps(kw, ensure_ascii=False)[:500])


def dump(name, payload):
    with open(f"out/{name}", "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=1)


def get_json(url, name, timeout="280", dump_as=None):
    body, err = curl([url], timeout=timeout)
    try:
        payload = json.loads(body)
    except Exception as exc:  # noqa: BLE001
        record(name, error=f"{type(exc).__name__}: {exc}", body=body[:300], stderr=err.strip())
        return None
    if dump_as:
        dump(dump_as, payload)
    return payload


def cors_headers(raw):
    out = {}
    for line in raw.splitlines():
        if ":" in line:
            key, _, value = line.partition(":")
            if key.strip().lower().startswith("access-control"):
                out[key.strip().lower()] = value.strip()
    return out


# 1. GET / (HTML 대시보드)
body, err = curl(["-w", "\n__META__%{http_code}|%{content_type}", base + "/"], timeout="30")
text, _, meta = body.rpartition("\n__META__")
status, _, ctype = meta.partition("|")
record("get_root", status=status, content_type=ctype,
       banner=text.count("가설 통과 목록 · DCF 내재가치는 백테스트 전 미검증 가설"),
       has_tabs=all(k in text for k in ("실시간 스크리닝", "종목 실시간 분석", "Journal &amp; 워치")),
       api_refs=sorted({p for p in ("/api/screen", "/api/analyze/", "/api/sources/",
                                    "/api/journal", "/api/watch/check") if p in text}),
       bytes=len(text), stderr=err.strip())

# 2. CORS 프리플라이트 — 기본(로컬 주소만) 서버: 로컬 origin 허용 / 외부 origin 차단
raw, _ = curl(["-i", "-X", "OPTIONS", base + "/api/analyze/HD",
               "-H", f"Origin: {base}",
               "-H", "Access-Control-Request-Method: GET",
               "-H", "Access-Control-Request-Headers: content-type"], timeout="30")
record("cors_default_preflight_local", status_line=raw.splitlines()[0] if raw else "",
       headers=cors_headers(raw))
raw, _ = curl(["-i", "-X", "OPTIONS", base + "/api/analyze/HD",
               "-H", "Origin: https://muse.example",
               "-H", "Access-Control-Request-Method: GET"], timeout="30")
record("cors_default_preflight_external", status_line=raw.splitlines()[0] if raw else "",
       headers=cors_headers(raw))

# 3. CORS — 목록 지정 서버 (허용/차단)
raw, _ = curl(["-i", base2 + "/api/universe", "-H", "Origin: https://app.example"], timeout="30")
record("cors_listed_allowed", status_line=raw.splitlines()[0] if raw else "",
       headers=cors_headers(raw))
raw, _ = curl(["-i", base2 + "/api/universe", "-H", "Origin: https://evil.example"], timeout="30")
record("cors_listed_denied", status_line=raw.splitlines()[0] if raw else "",
       headers=cors_headers(raw))
raw, _ = curl(["-i", "-X", "OPTIONS", base2 + "/api/analyze/HD",
               "-H", "Origin: https://evil.example",
               "-H", "Access-Control-Request-Method: GET"], timeout="30")
record("cors_listed_preflight_denied", status_line=raw.splitlines()[0] if raw else "",
       headers=cors_headers(raw))

# 4. /api · /api/health · /api/universe
info = get_json(base + "/api", "api_info", timeout="30")
if info:
    record("api_info", service=info.get("service"), schema_version=info.get("schema_version"),
           ui=info.get("ui"), cors=info.get("cors"))
health = get_json(base + "/api/health", "health", timeout="60", dump_as="v3_3_health.json")
if health:
    record("health", status=health.get("status"), schema_version=health.get("schema_version"),
           formula_version=health.get("formula_version"),
           universe_preset_size=health.get("universe_preset_size"),
           universe_index_size=health.get("universe_index_size"),
           universe_api_status=health.get("universe_api_status"), journal=health.get("journal"))
universe = get_json(base + "/api/universe", "universe", timeout="30", dump_as="v3_3_universe.json")
if universe:
    record("universe", count=universe.get("count"), first=universe.get("tickers", [])[:5])

# 5. /api/screen?limit=50 — 50종목 실시간 스캔(캐시 없으면 수 분)
start = time.time()
screen = get_json(base + "/api/screen?limit=50", "screen", timeout="280", dump_as="v3_3_screen.json")
elapsed = round(time.time() - start, 1)
if screen:
    record("screen", elapsed_s=elapsed, scanned=screen.get("scanned"),
           failed=len(screen.get("failed") or []), items=len(screen.get("items") or []),
           labels={label: sum(1 for r in screen.get("items") or [] if r.get("label") == label)
                   for label in ("PASS", "WATCH", "FAIL")},
           cached=screen.get("cached"))

# 6. /api/analyze/HD — 실제 SEC·Yahoo
start = time.time()
analysis = get_json(base + "/api/analyze/HD", "analyze_HD", timeout="280",
                    dump_as="v3_3_analyze_HD.json")
elapsed = round(time.time() - start, 1)
if analysis:
    record("analyze_HD", elapsed_s=elapsed, label=(analysis.get("verdict") or {}).get("label"),
           total_score=(analysis.get("verdict") or {}).get("total_score"),
           safety_margin=(analysis.get("verdict") or {}).get("safety_margin"),
           components=sorted((analysis.get("moat") or {}).get("components", {})),
           evidence={k: v.get("verification_status")
                     for k, v in ((analysis.get("evidence") or {}).get("metrics") or {}).items()},
           dcf_status=((analysis.get("valuation") or {}).get("dcf") or {}).get("status"),
           intrinsic=((analysis.get("valuation") or {}).get("dcf") or {}).get("intrinsic_value_per_share"),
           citation_count=(analysis.get("sources_summary") or {}).get("citation_count"),
           observed_at=(analysis.get("meta") or {}).get("observed_at"),
           as_of=(analysis.get("meta") or {}).get("as_of"), null_fields=analysis.get("null_fields"))

# 7. /api/sources/HD — SEC 원문 인용
start = time.time()
sources = get_json(base + "/api/sources/HD", "sources_HD", timeout="280",
                   dump_as="v3_3_sources_HD.json")
elapsed = round(time.time() - start, 1)
if sources:
    citations = sources.get("citations") or []
    record("sources_HD", elapsed_s=elapsed, api_status=sources.get("api_status"),
           citation_count=len(citations), statuses=[c.get("status") for c in citations],
           forms=[c.get("form") for c in citations],
           excerpt_lens=[c.get("excerpt_chars") for c in citations],
           offset_checks=[((c.get("verification") or {}).get("offset_matches")) for c in citations])

# 8. Journal — 빈 임시 Journal → HD·LOW 저장 → 목록
journal = get_json(base + "/api/journal", "journal_empty", timeout="60")
if journal:
    record("journal_empty", count=journal.get("count"), journal_path=journal.get("journal_path"))

posted = []
for ticker in ("HD", "LOW"):
    body, err = curl(["-X", "POST", base + "/api/journal",
                      "-H", "Content-Type: application/json",
                      "-H", f"Authorization: Bearer {write_token}",
                      "-d", json.dumps({"ticker": ticker,
                                        "note": f"v3.3 배포 검증용 저장({ticker}, 임시 Journal)",
                                        "custom_disproof": ["검증용 조건: 배포 후 삭제"]},
                                       ensure_ascii=False)], timeout="280")
    try:
        entry = json.loads(body)
        posted.append(entry)
        record(f"journal_post_{ticker}", entry_id=entry.get("entry_id"),
               label=(entry.get("verdict") or {}).get("label"),
               conditions=len(entry.get("disproof_conditions") or []),
               drift=(entry.get("drift_check") or {}).get("status"), error=entry.get("error"))
    except Exception as exc:  # noqa: BLE001
        record(f"journal_post_{ticker}", error=f"{type(exc).__name__}: {exc}", body=body[:300])
if posted:
    dump("v3_3_journal_post.json", posted[-1])

journal = get_json(base + "/api/journal", "journal_list", timeout="280", dump_as="v3_3_journal.json")
if journal:
    record("journal_list", count=journal.get("count"), drift_summary=journal.get("drift_summary"),
           entries=[(e.get("ticker"), (e.get("drift_check") or {}).get("status"))
                    for e in journal.get("entries") or []])

# 9. /api/watch/check
watch = get_json(base + "/api/watch/check?force_drift=true", "watch_check", timeout="280",
                 dump_as="v3_3_watch.json")
if watch:
    record("watch_check", summary=watch.get("summary"), trigger_codes=watch.get("trigger_codes"),
           items=[{"ticker": i.get("ticker"), "codes": i.get("trigger_codes"),
                   "action": i.get("recommended_action")} for i in (watch.get("items") or [])])

# 10. 오류 규격
body, _ = curl([base + "/api/analyze/ZZZZ"], timeout="60")
try:
    record("error_envelope_404", code=(json.loads(body).get("error") or {}).get("code"),
           message=(json.loads(body).get("error") or {}).get("message"))
except Exception as exc:  # noqa: BLE001
    record("error_envelope_404", error=f"{type(exc).__name__}: {exc}")
body, _ = curl([base + "/api/screen?limit=0"], timeout="30")
try:
    record("error_envelope_400", code=(json.loads(body).get("error") or {}).get("code"))
except Exception as exc:  # noqa: BLE001
    record("error_envelope_400", error=f"{type(exc).__name__}: {exc}")

json.dump(results, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("\n[live] 결과 저장:", out_path)
PY

echo "[live] 서버 #1 로그 마지막 12줄"
tail -12 "$TMPDIR_V/server.log"
echo "[live] 서버 #2 로그 마지막 6줄"
tail -6 "$TMPDIR_V/server2.log"
