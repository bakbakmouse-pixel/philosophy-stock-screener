# v3 서버 배포 준비 (2026-12-15)

대상: GitHub `bakbakmouse-pixel/philosophy-stock-screener`
브랜치 `v3-realtime-engine`, 커밋 `e399c6a8397d7712768a07b07fd95f2d36488c02`, 스키마 3.2.0.
주의: `main`(`836c6f8`)에는 v3 서버가 없다. 배포는 반드시 `v3-realtime-engine`
브랜치(또는 main 병합 후 그 커밋)로 한다. 이 문서는 코드 확인 기반 정리이며,
실제 배포·도메인 연결은 아직 안 했다.

## 1. 실행 환경

- Python 3.12 계열 (requirements.txt 주석 기준 3.12.16에서 검증).
- 의존성은 `requirements.txt`에 버전 고정: fastapi 0.168.1, uvicorn 0.57.0,
  edgartools 6.6.0, pandas 3.1.2, httpx 0.29.0, pytest 9.2.0.
- 저장소에 Dockerfile·Procfile·render.yaml 같은 배포 설정 파일이 아직 없다.
  PaaS에 올릴 때는 아래 시작 명령을 직접 지정하거나 설정 파일을 추가해야 한다.
- 유료 API 키 없음. 아웃바운드 접속이 필요한 원천:
  `www.sec.gov`, `data.sec.gov` (SEC EDGAR), `query1.finance.yahoo.com` (시세),
  `home.treasury.gov` (10년물 금리 CSV). 방화벽에서 이 도메인들을 허용해야 한다.

## 2. 환경변수

| 변수 | 필수 | 기본값 | 설명 |
|---|---|---|---|
| `EDGAR_IDENTITY` | 권장 | 코드 내 기본 식별자 | SEC 정책상 요청자 식별 User-Agent. `이름 연락이메일` 형식으로 배포 주체(민준/Jarvis) 것으로 설정할 것. 기본값을 그대로 쓰면 SEC 문의가 원래 주소로 간다 |
| `SCREENER_JOURNAL_PATH` | 선택 | `data/v3/journal.json` | 투자 Journal 저장 파일 경로. 영구 볼륨 경로로 지정하면 재배포 후에도 판정 기록이 남는다 |
| `PYTHONPATH` | 필수(실행 방식에 따라) | 없음 | `src`로 설정해야 `api_v3.app`을 찾는다 |
| `PORT` | 플랫폼 의존 | 코드가 읽지 않음 | 앱 `main()`은 8000 고정이다. PaaS가 PORT를 주입하면 시작 명령에서 `--port $PORT`로 넘겨야 한다 |

그 외 비밀키·토큰 환경변수는 없다.

## 3. 실행 명령

로컬/서버 직접 실행:

```bash
git clone -b v3-realtime-engine https://github.com/bakbakmouse-pixel/philosophy-stock-screener.git
cd philosophy-stock-screener
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
export PYTHONPATH=src
export EDGAR_IDENTITY="Jarvis Screener <연락이메일>"
# 선택: export SCREENER_JOURNAL_PATH=/data/journal.json
uvicorn api_v3.app:app --host 0.0.0.0 --port 8000
```

PaaS(Render/Railway/Fly 등) 시작 명령 예시:

```bash
PYTHONPATH=src uvicorn api_v3.app:app --host 0.0.0.0 --port $PORT
```

- 워커는 1개 권장. 캐시와 Journal이 파일 기반이고 SEC 초당 8요청 제한이
  프로세스 안에서 걸리므로, 워커를 늘리면 파일 경합과 원천 과호출이 생긴다.
- 영구 볼륨을 `data/v3/`(또는 `SCREENER_JOURNAL_PATH` 위치)에 붙이는 것을 권장.
  볼륨이 없으면 재배포·재시작 때 Journal과 캐시가 사라진다(캐시는 재생성되지만
  첫 스캔이 느려진다).
- 헬스체크 경로: `GET /api/health`.
- 배포 직후 워밍업: `GET /api/screen?limit=20` 한 번 호출해 50종목 스캔 캐시를
  채워 두면 첫 화면 응답이 빨라진다. 콜드 스캔은 SEC 조회 때문에 오래 걸릴 수 있다.

## 4. CORS와 보안

현재 코드(`src/api_v3/app.py`) 설정:

- `allow_origins=["*"]`, `allow_methods=["GET", "POST"]`, `allow_headers=["*"]`
  — 어느 웹페이지에서든 브라우저로 호출 가능하다. 개발·연동 초기에는 편하다.
- 단, 인증이 전혀 없다. 특히 `POST /api/journal`은 누구나 판정 기록을 쓸 수 있고,
  `?refresh=true` 남용 시 SEC/Yahoo 원천 호출이 늘어난다.
- 공개 배포 전 권장 조치(택1 이상):
  1. `allow_origins`를 자비스/프론트 도메인만으로 제한.
  2. 리버스 프록시(Nginx/Caddy/Cloudflare)에서 인증·rate limit 적용.
  3. 사설망(Tailscale 등) 안에서만 접근 가능하게 두고 공개하지 않기.
- 이 조치는 코드 변경이 필요하므로 피클과 합의 후 반영한다. 지금 상태로
  인터넷에 그대로 공개하는 것은 권장하지 않는다.

## 5. 엔드포인트 목록 (스키마 3.2.0)

| 메서드·경로 | 파라미터 | 설명 |
|---|---|---|
| `GET /` | - | 서비스 정보와 엔드포인트 목록 |
| `GET /docs` | - | FastAPI 자동 문서(Swagger UI) |
| `GET /api/health` | - | 서버 상태, 유니버스 수, 마지막 배치 스캔, Journal 항목 수 |
| `GET /api/universe` | - | 프리셋 유니버스 50종목 목록 |
| `GET /api/analyze/{ticker}` | `refresh`(bool), `as_of`(YYYY-MM-DD) | 임의 티커 실시간 분석. evidence 검증 상태와 경량 `sources_summary` 포함. `as_of`면 그 시점 공시·종가로 재현 |
| `GET /api/screen` | `limit`(1~100, 기본 20), `sort`(score/quality/safety_margin/roic/roe/owner_earnings_yield/ticker), `refresh` | 프리셋 50종목 스캔 후 Top N |
| `POST /api/journal` | 본문: `ticker`(필수), `note`, `custom_disproof`, `as_of`, `refresh` | 판정 스냅샷·반증 조건 고정 저장 (201) |
| `GET /api/journal` | `ticker`, `refresh` | 저장 목록 + 현재 분석 대조(drift_check) |
| `GET /api/journal/{entry_id}` | `refresh` | 항목 하나 + 대조 결과 |
| `GET /api/sources/{ticker}` | `as_of`, `refresh` | SEC 10-K/10-Q 원문 발췌 인용. 오프셋 검증 실패 시 NOT_EVALUABLE |
| `GET /api/watch/check` | `tickers`(쉼표 구분), `price_threshold`(기본 0.05), `force_drift` | 조건 발화(새 공시·가격 변동·판정 악화) 확인. 발화 종목만 REANALYZE |

공통 규칙: 비율은 소수(0.15 = 15%), 결측은 `null`, 오류는
`{"error": {"code": ..., "message": ..., "detail": {...}}}` 형식.
상세 계약은 저장소 `docs/api_v3_contract.md` 참고.

## 6. 배포 후 확인 체크리스트

```bash
curl https://<배포주소>/api/health
curl "https://<배포주소>/api/analyze/HD"
curl "https://<배포주소>/api/screen?limit=5"
curl "https://<배포주소>/api/sources/HD"
curl "https://<배포주소>/api/watch/check?tickers=HD,LOW"
```

- [ ] `/api/health` 200, schema_version 3.2.0
- [ ] HD 분석 응답에 evidence 상태와 sources_summary 존재
- [ ] Journal POST → GET 왕복, 재시작 후에도 항목 유지(볼륨 확인)
- [ ] 프론트(자비스) 도메인에서 브라우저 호출 시 CORS 통과
- [ ] `EDGAR_IDENTITY`가 배포 주체 것으로 설정됨

## 7. 남은 결정 사항

1. 배포 장소: 자비스 서버에 직접 올릴지, PaaS에 올릴지 (민준 결정).
2. CORS 제한·인증 적용 여부와 허용 도메인.
3. Journal 영구 저장 볼륨 사용 여부.
4. main 병합 시점 (현재 main 동결, v3는 브랜치에서만 진행 중).

검증 구분: 엔드포인트·환경변수·CORS는 `e399c6a` 코드 직접 확인.
로컬 구동 응답(health/analyze/screen/docs 200)은 이전 커밋 기준 확인 기록이 있고,
v3.2 실데이터·pytest 220은 피클 측 확인으로, 뮤즈가 배포 환경에서 재현한 것은 아니다.
