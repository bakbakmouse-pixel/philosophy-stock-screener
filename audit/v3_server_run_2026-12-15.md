# 피클 v3 서버 실행 확인 (2026-12-15 18:54 KST)

사용자 위험 고지 후 재승인("그래도 실행해봐")을 받아 실행했다.

- 저장소: bakbakmouse-pixel/philosophy-stock-screener
- 브랜치/커밋: v3-realtime-engine / f5119a326c04d132fb566ce54c2b2142fcd12118
- 실행: PYTHONPATH=src uvicorn api_v3.app:app --host 127.0.0.1 --port 8000
  (fastapi 0.168.1, uvicorn 0.57.0을 .venv-test에 설치)
- 서버 로그: Application startup complete, Uvicorn running on http://127.0.0.1:8000

## API 응답 (실측)

- GET / → 200, JSON (service/schema 3.0.0/endpoints 목록). HTML 화면 아님.
- GET /docs → 200, FastAPI Swagger 문서 화면.
- GET /api/health → 200, status ok, schema 3.0.0, formula v3-math-1.1.0,
  universe_preset_size 50, universe_index_size 10348 (SEC company_tickers.json)
- GET /api/universe → 200, 프리셋 50종목
- GET /api/analyze/HD → 200, 3.9초, 40,388 bytes
  - HD HOME DEPOT, INC., 가격 $339.63 (2026-12-14, Yahoo, 지연)
  - TTM(2026-11-01) 매출 $171,222M, 영업이익 $21,148M, 순이익 $14,343M,
    OCF $18,843M, CapEx $3,737M, 오너어닝스 $15,106M
  - 재무상태표 최신 10-Q(2026-11-01): 자기자본 $18,134M, 부채 $52,483M, 현금 $1,968M
  - EV/EBIT 18.38, 오너어닝스 수익률 4.47%, 안전마진 -44.49% (DCF 미검증 가설)
  - 판정 WATCH, 총점 64.08 (품질 88.27, 밸류에이션 7.65), gate PASS, null_fields 없음
- GET /api/screen?limit=20&sort=score → 200, 34.8초, scanned 50, failed 0
  - 상위 20 중 PASS 3 (ADBE 97.63, V 92.44, INTU 92.26), WATCH 14, FAIL 3
  - LOW FAIL 69.92, HD WATCH 64.08
  - disclaimer에 DCF 미검증 가설·단독 투자 판단 금지 명시

## 결론

- 독립 서버(API)는 실제로 구동되고 실데이터로 응답한다. Muse 화면과 별개다.
- 단, GitHub 서버에는 기업 발굴 노트 같은 HTML 화면이 없다. 루트는 JSON, /docs는 Swagger뿐이다.
  화면은 이 API를 호출하는 프론트엔드를 따로 붙여야 한다 (자비스 연동용).
- 서버는 이 VM의 127.0.0.1:8000에서 실행 중이라 외부에서 바로 접속할 수는 없다.
  민준/자비스가 쓰려면 배포(호스팅) 또는 자비스 쪽에서 코드 실행이 필요하다.
- PASS 3종목은 DCF 가설 의존이 커서 후보 확정으로 읽으면 안 된다.
