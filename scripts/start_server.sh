#!/usr/bin/env bash
# v3 실시간 스크리너 — 로컬/서버 기동 스크립트
#
#   bash scripts/start_server.sh              # 127.0.0.1:8000 (기본: 이 기기에서만)
#   PORT=8766 bash scripts/start_server.sh    # 포트 변경
#   HOST=0.0.0.0 bash scripts/start_server.sh # 외부에 열 때만 명시적으로 지정
#   SCREENER_WRITE_TOKEN=<토큰> bash scripts/start_server.sh   # Journal 저장 허용
#   bash scripts/start_server.sh --reload     # 개발용 자동 재시작(인자 그대로 uvicorn 에 전달)
#
# 보안 기본값(v3.3.1)
#   * 바인딩: 127.0.0.1 — 외부 노출은 HOST 를 명시했을 때만.
#   * CORS 허용 origin: 로컬 개발 주소만 — 외부 origin 은 SCREENER_CORS_ORIGINS 로 명시.
#   * 쓰기 API(POST /api/journal): SCREENER_WRITE_TOKEN 미설정 시 읽기 전용(403).
# 환경변수(SCREENER_*) 기본값과 CORS 범위는 docs/deploy_v3.md 참고.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8000}"
# PORT 유효성(1~65535) — 잘못된 값이면 uvicorn 이 알 수 없는 오류로 죽으므로 여기서 멈춘다
if ! [[ "$PORT" =~ ^[0-9]+$ ]] || [ "$PORT" -lt 1 ] || [ "$PORT" -gt 65535 ]; then
  echo "[start_server] 오류: PORT 값이 올바르지 않습니다: '$PORT' (1~65535 정수)" >&2
  exit 2
fi
export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"

CACHE_DIR="${SCREENER_CACHE_DIR:-$ROOT/data/v3/cache}"
JOURNAL_PATH="${SCREENER_JOURNAL_PATH:-$ROOT/data/v3/journal.json}"
CORS_ORIGINS="${SCREENER_CORS_ORIGINS:-http://127.0.0.1:${PORT},http://localhost:${PORT}}"
WRITE_TOKEN="${SCREENER_WRITE_TOKEN:-}"

# 캐시·Journal 디렉터리를 미리 만들고 쓰기 가능 여부를 확인한다(없으면 journal 저장이 실패한다)
mkdir -p "$CACHE_DIR"
mkdir -p "$(dirname "$JOURNAL_PATH")"
if [ ! -w "$(dirname "$JOURNAL_PATH")" ]; then
  echo "[start_server] 경고: Journal 경로에 쓸 수 없습니다: $(dirname "$JOURNAL_PATH")" >&2
fi

if [ -z "${EDGAR_IDENTITY:-}" ]; then
  echo "[start_server] 경고: EDGAR_IDENTITY 미설정 — 저장소 기본 식별자를 사용합니다." >&2
  echo "               SEC 정책상 실제 연락 가능한 '이름 이메일'을 넣는 것을 권장합니다." >&2
elif [[ "${EDGAR_IDENTITY,,}" == *example.com* || "${EDGAR_IDENTITY}" == *"<"* ]]; then
  echo "[start_server] 경고: EDGAR_IDENTITY 가 예시·자리표시자 값으로 보입니다: ${EDGAR_IDENTITY}" >&2
  echo "               SEC 가 요청을 거부할 수 있으니 실제 연락처로 바꾸세요." >&2
fi

if [ -z "$WRITE_TOKEN" ]; then
  echo "[start_server] 안내: SCREENER_WRITE_TOKEN 미설정 — 읽기 전용 모드입니다(POST /api/journal 403)."
elif [ "${#WRITE_TOKEN}" -lt 16 ]; then
  echo "[start_server] 경고: SCREENER_WRITE_TOKEN 이 짧습니다(${#WRITE_TOKEN}자). 16자 이상 난수를 권장합니다." >&2
fi

if [ "$HOST" != "127.0.0.1" ] && [ "$HOST" != "localhost" ]; then
  echo "[start_server] 경고: HOST=$HOST — 루프백 밖으로 바인딩합니다." >&2
  echo "               쓰기 토큰(SCREENER_WRITE_TOKEN)·CORS 목록·방화벽을 함께 확인하세요." >&2
fi

echo "[start_server] http://${HOST}:${PORT}/  (웹 대시보드)"
echo "[start_server] health  http://127.0.0.1:${PORT}/api/health"
echo "[start_server] bind    ${HOST} (기본 127.0.0.1 — 외부 노출은 HOST 로 명시)"
echo "[start_server] cache   ${CACHE_DIR}"
echo "[start_server] journal ${JOURNAL_PATH}"
echo "[start_server] cors    ${CORS_ORIGINS}"
if [ -n "$WRITE_TOKEN" ]; then
  echo "[start_server] write   토큰 필요(Authorization: Bearer <SCREENER_WRITE_TOKEN>)"
else
  echo "[start_server] write   읽기 전용(쓰기 API 403)"
fi

exec python -m uvicorn api_v3.app:app --host "$HOST" --port "$PORT" "$@"
