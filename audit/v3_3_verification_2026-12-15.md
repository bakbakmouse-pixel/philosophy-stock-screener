# v3.3 검산 (2026-12-15)

대상: `v3-realtime-engine` head `6df7751cfd318bf9cd05fce977398d3b2355e2de` (원격 list_commits 일치, 직전 e399c6a)

## 확인된 것
- 배포 문서 `docs/deploy_v3.md`: 구동 3방법(uvicorn/start_server.sh/Docker), 환경변수 표(필수 없음, PYTHONPATH 방법별, EDGAR_IDENTITY 권장, SCREENER_JOURNAL_PATH/CACHE_DIR/CORS_ORIGINS/PORT/HOST 기본값·미설정 동작), CORS §4, 엔드포인트 11개 표+탭 매핑, 오류 규격, UI↔API 검증 7단계.
- CORS 코드: `config.cors_settings()` — SCREENER_CORS_ORIGINS 쉼표 파싱, 빈 값→`*`, `*` 포함 시 `["*"]`로 축약, allow_credentials 항상 False, methods GET/POST/OPTIONS, headers 고정 목록. `app.py` CORSMiddleware 적용, `GET /api`가 적용 범위 노출.
- UI 엔드포인트: `GET /` FileResponse(static/index.html), 서비스 JSON은 `GET /api`로 이동. index.html 62,831바이트(out/v3_3_live_check.json bytes와 일치), 외부 http/CDN 참조 0, /api/screen·analyze·sources·journal·watch/check·health·universe 참조 존재, 미검증 가설 배너 문구 존재.
- Dockerfile: python:3.12-slim, 비루트 uid 10001, ENV PYTHONPATH/PORT/캐시/Journal, HEALTHCHECK /api/health, CMD ${PORT:-8000}. .dockerignore가 data/out/.env/tests 제외.
- start_server.sh: PYTHONPATH 자동, 캐시/Journal 디렉터리 생성·쓰기 경고, EDGAR 미설정 안내, 적용값 출력 후 exec uvicorn.
- SCHEMA_VERSION 3.3.0, formula v3-math-1.1.0 유지(계산 변경 없음 주장과 일치).
- 실측 산출물 out/v3_3_live_check.json: GET / 200 text/html, CORS 기본 프리플라이트 200 `*`, 목록 허용 origin 반영, 목록 밖 단순요청 헤더 없음·프리플라이트 400 — 문서 §4-2 표와 일치.

## 주의/후속
1. **CORS 제한은 POST /api/journal 보호가 아님**: CORS는 브라우저만 막는다. curl 등 비브라우저 클라이언트는 origin 목록과 무관하게 무인증 POST 가능. 문서 §4-2가 origin 지정을 권장책으로 제시하는데, 공개 배포 전에는 인증/프록시/rate limit이 별도로 필요함을 명시해야 함.
2. 기본 CORS `*` + 무인증 쓰기 엔드포인트 조합은 로컬/사설망 전제에서만 안전. 배포 시 SCREENER_CORS_ORIGINS 지정 + 네트워크 제한 필수.
3. EDGAR_IDENTITY 기본값이 저장소에 하드코딩된 개인 식별자 — 배포 주체 값으로 교체 권장(문서에도 권장 명시됨).
4. start_server.sh는 PORT 유효성 검증 없음(잘못된 값이면 uvicorn 기동 실패), CACHE/JOURNAL 기본 경로는 스크립트가 export하지 않고 앱 기본값과 일치하는 방식이라 상대경로 지정 시 cwd 의존.
5. Docker 볼륨을 바인드 마운트로 붙이면 비루트 쓰기 권한 문제 가능(named volume 권장 문구 있음).

## 미재현
- pytest 237, live check 스크립트 실행, Docker 이미지 빌드, 실제 브라우저 클릭: 외부 코드 실행이라 재현 안 함(피클 측 확인). 커밋 메시지도 Chromium·docker 부재로 브라우저 클릭·이미지 빌드 N/A 명시.

결론: v3.3 승인 가능. 단 공개 배포 전 1번(인증 부재) 명시·조치가 선행 조건.
