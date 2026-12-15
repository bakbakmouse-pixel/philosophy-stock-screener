#!/usr/bin/env bash
# v3.3.1 보안 보강 실동작 검증 — 실제 uvicorn 서버를 띄워 HTTP 로 확인한다.
#
#   bash scripts/run_v3_3_1_sec_check.sh        # → out/v3_3_1_sec_check.json
#
# 확인 항목
#   1) 기본 바인딩 127.0.0.1 · 기본 CORS(로컬만) · GET / 200 HTML · GET /api/health 200
#      · 무인증 POST /api/journal → 403 WRITE_READ_ONLY
#   2) SCREENER_WRITE_TOKEN 설정 서버: 헤더 없음/오타 → 401 WRITE_AUTH_REQUIRED,
#      올바른 Bearer → 201 저장, GET /api/journal 로 저장 확인
#   3) EDGAR_IDENTITY 미설정 상태가 /api/health security.edgar_identity 에 표기되는지
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PORT_A="${PORT_A:-8814}"   # 토큰 없음(읽기 전용)
PORT_B="${PORT_B:-8815}"   # 토큰 설정
TOKEN="${SCREENER_WRITE_TOKEN:-v331-sec-check-token-please-rotate}"
TICKER="${TICKER:-HD}"
OUT="${OUT:-out/v3_3_1_sec_check.json}"
TMP="$(mktemp -d)"
export PYTHONPATH="$ROOT/src"
unset EDGAR_IDENTITY

echo "[sec] 서버 A 기동 (port ${PORT_A}, 토큰 없음 → 읽기 전용)"
PORT="$PORT_A" SCREENER_JOURNAL_PATH="$TMP/journal-a.json" SCREENER_CACHE_DIR="$ROOT/data/v3/cache" \
  bash scripts/start_server.sh > "$TMP/server-a.log" 2>&1 &
PID_A=$!
echo "[sec] 서버 B 기동 (port ${PORT_B}, SCREENER_WRITE_TOKEN 설정)"
PORT="$PORT_B" SCREENER_JOURNAL_PATH="$TMP/journal-b.json" SCREENER_CACHE_DIR="$ROOT/data/v3/cache" \
  SCREENER_WRITE_TOKEN="$TOKEN" \
  bash scripts/start_server.sh > "$TMP/server-b.log" 2>&1 &
PID_B=$!
cleanup() { kill "$PID_A" "$PID_B" 2>/dev/null; wait "$PID_A" "$PID_B" 2>/dev/null; }
trap cleanup EXIT

for _ in $(seq 1 40); do
  curl -s -o /dev/null --max-time 2 "http://127.0.0.1:${PORT_A}/api/health" && break
  sleep 1
done
for _ in $(seq 1 40); do
  curl -s -o /dev/null --max-time 2 "http://127.0.0.1:${PORT_B}/api/health" && break
  sleep 1
done

python3 - "$PORT_A" "$PORT_B" "$TOKEN" "$TICKER" "$OUT" <<'PY'
import json, subprocess, sys, time

port_a, port_b, token, ticker, out_path = sys.argv[1:6]
base_a = f"http://127.0.0.1:{port_a}"
base_b = f"http://127.0.0.1:{port_b}"
results = {}


def curl(args, timeout="280"):
    proc = subprocess.run(["curl", "-s", "-S", "--max-time", timeout] + args,
                          capture_output=True, text=True)
    return proc.stdout


def head(args, timeout="60"):
    raw = curl(["-i"] + args, timeout=timeout).replace("\r\n", "\n")
    head_part, _, body = raw.partition("\n\n")
    lines = head_part.splitlines()
    status = lines[0] if lines else ""
    headers = {}
    for line in lines[1:]:
        if ":" in line:
            key, _, value = line.partition(":")
            headers[key.strip().lower()] = value.strip()
    return status, headers, body


def record(name, **kw):
    results[name] = kw
    print(name, "->", json.dumps(kw, ensure_ascii=False)[:400])


def as_json(text):
    try:
        return json.loads(text)
    except Exception:  # noqa: BLE001
        return None


# ---------------------------------------------------------------- 1) 읽기 전용 서버
status, headers, body = head([base_a + "/"])
record("a_get_root", status=status, content_type=headers.get("content-type"),
       banner=body.count("가설 통과 목록 · DCF 내재가치는 백테스트 전 미검증 가설"),
       has_token_field='id="journal-token"' in body,
       has_write_mode='id="journal-write-mode"' in body,
       bytes=len(body))

status, headers, body = head([base_a + "/api/health"], timeout="120")
health = as_json(body) or {}
security = health.get("security") or {}
record("a_health", status=status, health_status=health.get("status"),
       schema_version=health.get("schema_version"),
       bind=security.get("bind"),
       cors=security.get("cors_allow_origins"),
       write_mode=(security.get("write_protection") or {}).get("mode"),
       edgar=(security.get("edgar_identity") or {}).get("status"),
       warnings=len(security.get("warnings") or []))

status, headers, body = head(["-X", "POST", base_a + "/api/journal",
                              "-H", "Content-Type: application/json",
                              "-d", json.dumps({"ticker": ticker, "note": "무인증 시도"})])
payload = as_json(body) or {}
record("a_journal_post_no_token", status=status,
       code=(payload.get("error") or {}).get("code"),
       message=(payload.get("error") or {}).get("message"))

raw = curl(["-i", "-X", "OPTIONS", base_a + "/api/analyze/HD",
            "-H", "Origin: http://127.0.0.1:8814",
            "-H", "Access-Control-Request-Method: GET"])
record("a_cors_local_preflight", status_line=raw.splitlines()[0] if raw else "",
       allow_origin=[l for l in raw.splitlines() if l.lower().startswith("access-control-allow-origin")])
raw = curl(["-i", "-X", "OPTIONS", base_a + "/api/analyze/HD",
            "-H", "Origin: https://evil.example",
            "-H", "Access-Control-Request-Method: GET"])
record("a_cors_external_preflight", status_line=raw.splitlines()[0] if raw else "",
       allow_origin=[l for l in raw.splitlines() if l.lower().startswith("access-control-allow-origin")])

status, headers, body = head([base_a + "/api/journal"], timeout="120")
record("a_journal_list_readonly_ok", status=status, count=(as_json(body) or {}).get("count"))

# ---------------------------------------------------------------- 2) 토큰 설정 서버
status, headers, body = head(["-X", "POST", base_b + "/api/journal",
                              "-H", "Content-Type: application/json",
                              "-d", json.dumps({"ticker": ticker})])
record("b_journal_post_missing_header", status=status,
       code=((as_json(body) or {}).get("error") or {}).get("code"),
       www_authenticate=headers.get("www-authenticate"))

status, headers, body = head(["-X", "POST", base_b + "/api/journal",
                              "-H", "Content-Type: application/json",
                              "-H", "Authorization: Bearer wrong-token",
                              "-d", json.dumps({"ticker": ticker})])
record("b_journal_post_wrong_token", status=status,
       code=((as_json(body) or {}).get("error") or {}).get("code"))

start = time.time()
status, headers, body = head(["-X", "POST", base_b + "/api/journal",
                              "-H", "Content-Type: application/json",
                              "-H", f"Authorization: Bearer {token}",
                              "-d", json.dumps({"ticker": ticker, "note": "v3.3.1 보안 검증 저장"},
                                               ensure_ascii=False)], timeout="280")
elapsed = round(time.time() - start, 1)
entry = as_json(body) or {}
record("b_journal_post_valid_token", status=status, elapsed_s=elapsed,
       entry_id=entry.get("entry_id"),
       label=(entry.get("verdict") or {}).get("label"),
       total_score=(entry.get("verdict") or {}).get("total_score"),
       conditions=len(entry.get("disproof_conditions") or []),
       drift=(entry.get("drift_check") or {}).get("status"),
       error=entry.get("error"))
json.dump(entry, open("out/v3_3_1_journal_post.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)

status, headers, body = head([base_b + "/api/journal"], timeout="120")
listed = as_json(body) or {}
record("b_journal_list", status=status, count=listed.get("count"),
       entries=[(e.get("ticker"), (e.get("drift_check") or {}).get("status"))
                for e in listed.get("entries") or []])

# 토큰 헤더(X-Screener-Write-Token) 경로도 확인 — 이미 저장된 티커라 201 이면 통과
status, headers, body = head(["-X", "POST", base_b + "/api/journal",
                              "-H", "Content-Type: application/json",
                              "-H", f"X-Screener-Write-Token: {token}",
                              "-d", json.dumps({"ticker": ticker, "note": "X 헤더 경로"})],
                             timeout="280")
record("b_journal_post_x_header", status=status,
       entry_id=(as_json(body) or {}).get("entry_id"))

status, headers, body = head([base_b + "/api"], timeout="60")
info = as_json(body) or {}
record("b_api_info", status=status, cors=(info.get("cors") or {}).get("allow_origins"),
       write_mode=(((info.get("security") or {}).get("write_protection")) or {}).get("mode"),
       bind=((info.get("security") or {}).get("bind") or {}).get("applied"),
       edgar=((info.get("security") or {}).get("edgar_identity") or {}).get("status"))

json.dump(results, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("\n[sec] 결과 저장:", out_path)
PY

echo "[sec] 서버 A 로그 (마지막 10줄)"
tail -10 "$TMP/server-a.log"
echo "[sec] 서버 B 로그 (마지막 6줄)"
tail -6 "$TMP/server-b.log"
