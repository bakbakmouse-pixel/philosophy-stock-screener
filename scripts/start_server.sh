#!/usr/bin/env bash
# v3 실시간 스크리너 — 로컬/서버 기동 스크립트
#
#   bash scripts/start_server.sh              # PORT 기본 8000
#   PORT=8766 bash scripts/start_server.sh    # 포트 변경
#   HOST=127.0.0.1 bash scripts/start_server.sh
#   bash scripts/start_server.sh --reload     # 개발용 자동 재시작(인자 그대로 uvicorn 에 전달)
#
# 환경변수(SCREENER_*) 기본값과 CORS 범위는 docs/deploy_v3.md 참고.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

HOST="${HOST:-0.0.0.0}"
PORT="${PORT:-8000}"
export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"

CACHE_DIR="${SCREENER_CACHE_DIR:-$ROOT/data/v3/cache}"
JOURNAL_PATH="${SCREENER_JOURNAL_PATH:-$ROOT/data/v3/journal.json}"
CORS_ORIGINS="${SCREENER_CORS_ORIGINS:-*}"

# 캐시·Journal 디렉터리를 미리 만들고 쓰기 가능 여부를 확인한다(없으면 journal 저장이 실패한다)
mkdir -p "$CACHE_DIR"
mkdir -p "$(dirname "$JOURNAL_PATH")"
if [ ! -w "$(dirname "$JOURNAL_PATH")" ]; then
  echo "[start_server] 경고: Journal 경로에 쓸 수 없습니다: $(dirname "$JOURNAL_PATH")" >&2
fi

if [ -z "${EDGAR_IDENTITY:-}" ]; then
  echo "[start_server] 안내: EDGAR_IDENTITY 미설정 — 저장소 기본 식별자를 사용합니다." >&2
  echo "               SEC 정책상 실제 연락 가능한 '이름 이메일'을 넣는 것을 권장합니다." >&2
fi

echo "[start_server] http://${HOST}:${PORT}/  (웹 대시보드)"
echo "[start_server] health  http://127.0.0.1:${PORT}/api/health"
echo "[start_server] cache   ${CACHE_DIR}"
echo "[start_server] journal ${JOURNAL_PATH}"
echo "[start_server] cors    ${CORS_ORIGINS}"

exec python -m uvicorn api_v3.app:app --host "$HOST" --port "$PORT" "$@"
