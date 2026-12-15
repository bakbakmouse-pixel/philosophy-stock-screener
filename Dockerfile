# v3 실시간 버핏 스크리너 — 배포 이미지 (Python 3.12-slim)
#
# 빌드:  docker build -t investment-screen:v3.3 .
# 실행:  docker run -p 8000:8000 \
#          -e EDGAR_IDENTITY="<이름> <이메일>" \
#          -e SCREENER_CORS_ORIGINS="https://muse.example" \
#          -v screener-data:/app/data \
#          investment-screen:v3.3
#
# 자세한 환경변수·CORS·엔드포인트 명세는 docs/deploy_v3.md 참고.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    PORT=8000 \
    SCREENER_CACHE_DIR=/app/data/v3/cache \
    SCREENER_JOURNAL_PATH=/app/data/v3/journal.json

WORKDIR /app

# 의존성 먼저 설치(레이어 캐시) — requirements.txt 는 런타임·테스트 핀을 함께 담는다
COPY requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir -r requirements.txt

COPY src ./src
COPY scripts ./scripts
COPY docs ./docs

# 쓰기 가능한 상태 디렉터리(캐시·Journal). 볼륨을 붙이면 재시작해도 유지된다.
RUN mkdir -p /app/data/v3/cache \
 && useradd --create-home --uid 10001 screener \
 && chown -R screener:screener /app/data
USER screener

EXPOSE 8000

# 지연 표시(healthy) — /api/health 가 200 이면 살아 있는 것
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/health' % os.environ.get('PORT','8000'), timeout=4)" || exit 1

CMD ["sh", "-c", "uvicorn api_v3.app:app --host 0.0.0.0 --port ${PORT:-8000}"]
